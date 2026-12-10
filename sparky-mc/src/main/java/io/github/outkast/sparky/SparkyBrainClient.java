package io.github.outkast.sparky;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import net.minecraft.server.level.ServerPlayer;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CompletableFuture;

/**
 * Asynchronous non-blocking HTTP client connecting Minecraft chat to the local Python AI/Kokoro brain.
 */
public final class SparkyBrainClient {
	private static final URI CHAT_URI = URI.create("http://127.0.0.1:8765/chat");
	private static final URI NPC_CHAT_URI = URI.create("http://127.0.0.1:8765/npc/chat");
	private static final URI PARIS_NPC_CHAT_URI = URI.create("http://127.0.0.1:8765/paris/npc/chat");
	private static final String PARIS_BASE_URL = "http://127.0.0.1:8765/paris";
	private static final URI TTS_STATUS_URI = URI.create("http://127.0.0.1:8765/tts/status");
	private static final URI SPEAK_URI = URI.create("http://127.0.0.1:8765/speak");
	private static final Duration CONNECT_TIMEOUT = Duration.ofMillis(1200);
	private static final Duration REQUEST_TIMEOUT = Duration.ofSeconds(30);
	private static final Duration NPC_REQUEST_TIMEOUT = Duration.ofSeconds(12);
	private static final Duration PARIS_REQUEST_TIMEOUT = Duration.ofSeconds(24);

	private final HttpClient httpClient = HttpClient.newBuilder()
		.connectTimeout(CONNECT_TIMEOUT)
		.build();

	public record NpcBrainResponse(
		boolean connected,
		String reply,
		String moveTo,
		String socialEvent,
		boolean spoke
	) {
		public static NpcBrainResponse offline() {
			return new NpcBrainResponse(false, "", "", "", false);
		}
	}

	public record ParisBrainResponse(
		boolean connected,
		String reply,
		String unlockClue,
		String clueTitle,
		String clueSummary,
		String clueItemName,
		String triggerEffect,
		String stage,
		String stageObjective,
		String nextHint,
		double speechSeconds,
		List<String> unlockedClues,
		boolean spoke,
		int memoryTurns
	) {
		public static ParisBrainResponse offline() {
			return new ParisBrainResponse(false, "", "", "", "", "", "", "", "", "", 8.0, List.of(), false, 0);
		}
	}

	public record TtsStatus(
		boolean connected,
		boolean speaking,
		int generation,
		String sentence,
		int index,
		int total
	) {
		public static TtsStatus idle() {
			return new TtsStatus(false, false, 0, "", 0, 0);
		}
	}

	public record ParisStateResponse(
		boolean connected,
		String stage,
		String stageObjective,
		List<String> unlockedClues
	) {
		public static ParisStateResponse offline() {
			return new ParisStateResponse(false, "", "", List.of());
		}
	}

	public record BrainResponse(
		boolean connected,
		String reply,
		String action,
		boolean spoke,
		int amount,
		String item,
		String planTitle,
		boolean autoStart,
		List<SparkyOrchestrator.PlanStep> tasks
	) {
		public static BrainResponse offline() {
			return new BrainResponse(false, "", "none", false, 0, "", "", true, List.of());
		}
	}

	/**
	 * Sends a natural-language player chat message and live world telemetry to the local Python brain.
	 */
	public CompletableFuture<BrainResponse> sendChatAsync(ServerPlayer player, String message, JsonObject telemetry) {
		JsonObject payload = new JsonObject();
		payload.addProperty("player", player.getName().getString());
		payload.addProperty("message", message);
		payload.add("telemetry", telemetry);

		HttpRequest request = HttpRequest.newBuilder(CHAT_URI)
			.timeout(REQUEST_TIMEOUT)
			.header("Content-Type", "application/json; charset=utf-8")
			.POST(HttpRequest.BodyPublishers.ofString(payload.toString(), StandardCharsets.UTF_8))
			.build();

		return this.httpClient.sendAsync(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
			.thenApply(resp -> {
				if (resp.statusCode() < 200 || resp.statusCode() >= 300) {
					return BrainResponse.offline();
				}
				JsonObject json = JsonParser.parseString(resp.body()).getAsJsonObject();
				String reply = getStr(json, "reply", "");
				String action = getStr(json, "action", "none");
				boolean spoke = json.has("spoke") && !json.get("spoke").isJsonNull() && json.get("spoke").getAsBoolean();
				int amount = getInt(json, "amount", 0);
				String item = getStr(json, "item", "");
				String planTitle = getStr(json, "plan_title", "");
				boolean autoStart = !json.has("auto_start") || json.get("auto_start").isJsonNull() || json.get("auto_start").getAsBoolean();

				List<SparkyOrchestrator.PlanStep> tasks = new ArrayList<>();
				if (json.has("tasks") && json.get("tasks").isJsonArray()) {
					JsonArray arr = json.getAsJsonArray("tasks");
					for (JsonElement el : arr) {
						if (!el.isJsonObject()) {
							continue;
						}
						JsonObject t = el.getAsJsonObject();
						String tAction = getStr(t, "action", "");
						if (tAction.isEmpty()) {
							continue;
						}
						int tAmount = getInt(t, "amount", 0);
						String tItem = getStr(t, "item", "");
						boolean tParallel = t.has("parallel") && !t.get("parallel").isJsonNull() && t.get("parallel").getAsBoolean();
						String tDesc = getStr(t, "desc", tAction);
						tasks.add(new SparkyOrchestrator.PlanStep(tAction, tAmount, tItem, tParallel, tDesc));
					}
				}

				return new BrainResponse(true, reply, action, spoke, amount, item, planTitle, autoStart, tasks);
			})
			.exceptionally(ex -> BrainResponse.offline());
	}

	/**
	 * Sends an open-ended citizen conversation request to the local generative NPC brain.
	 */
	public CompletableFuture<NpcBrainResponse> sendNpcChatAsync(JsonObject payload) {
		HttpRequest request = HttpRequest.newBuilder(NPC_CHAT_URI)
			.timeout(NPC_REQUEST_TIMEOUT)
			.header("Content-Type", "application/json; charset=utf-8")
			.POST(HttpRequest.BodyPublishers.ofString(payload.toString(), StandardCharsets.UTF_8))
			.build();

		return this.httpClient.sendAsync(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
			.thenApply(resp -> {
				if (resp.statusCode() < 200 || resp.statusCode() >= 300) {
					return NpcBrainResponse.offline();
				}
				JsonObject json = JsonParser.parseString(resp.body()).getAsJsonObject();
				String reply = getStr(json, "reply", "");
				String moveTo = getStr(json, "move_to", "");
				String socialEvent = getStr(json, "social_event", "");
				boolean spoke = json.has("spoke") && !json.get("spoke").isJsonNull() && json.get("spoke").getAsBoolean();
				return new NpcBrainResponse(true, reply, moveTo, socialEvent, spoke);
			})
			.exceptionally(ex -> NpcBrainResponse.offline());
	}

	public CompletableFuture<ParisBrainResponse> sendParisNpcChatAsync(JsonObject payload) {
		HttpRequest request = HttpRequest.newBuilder(PARIS_NPC_CHAT_URI)
			.timeout(PARIS_REQUEST_TIMEOUT)
			.header("Content-Type", "application/json; charset=utf-8")
			.POST(HttpRequest.BodyPublishers.ofString(payload.toString(), StandardCharsets.UTF_8))
			.build();

		return this.httpClient.sendAsync(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
			.thenApply(resp -> {
				if (resp.statusCode() < 200 || resp.statusCode() >= 300) {
					return ParisBrainResponse.offline();
				}
				JsonObject json = JsonParser.parseString(resp.body()).getAsJsonObject();
				List<String> clues = new ArrayList<>();
				if (json.has("unlocked_clues") && json.get("unlocked_clues").isJsonArray()) {
					for (JsonElement el : json.getAsJsonArray("unlocked_clues")) {
						if (el.isJsonPrimitive()) {
							clues.add(el.getAsString());
						}
					}
				}
				boolean spoke = json.has("spoke") && !json.get("spoke").isJsonNull() && json.get("spoke").getAsBoolean();
				return new ParisBrainResponse(
					true,
					getStr(json, "reply", ""),
					getStr(json, "unlock_clue", ""),
					getStr(json, "clue_title", ""),
					getStr(json, "clue_summary", ""),
					getStr(json, "clue_item_name", ""),
					getStr(json, "trigger_effect", ""),
					getStr(json, "stage", ""),
					getStr(json, "stage_objective", ""),
					getStr(json, "next_hint", ""),
					getDouble(json, "speech_seconds", 8.0),
					clues,
					spoke,
					getInt(json, "memory_turns", 0)
				);
			})
			.exceptionally(ex -> ParisBrainResponse.offline());
	}

	public CompletableFuture<ParisStateResponse> sendParisStateAsync(String playerName, String chronicleId) {
		String encPlayer = java.net.URLEncoder.encode(playerName, StandardCharsets.UTF_8);
		URI uri = URI.create(PARIS_BASE_URL + "/state/" + encPlayer + "?chronicle_id=" + java.net.URLEncoder.encode(chronicleId, StandardCharsets.UTF_8));
		HttpRequest request = HttpRequest.newBuilder(uri)
			.timeout(Duration.ofSeconds(4))
			.GET()
			.build();
		return this.httpClient.sendAsync(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
			.thenApply(resp -> {
				if (resp.statusCode() < 200 || resp.statusCode() >= 300) {
					return ParisStateResponse.offline();
				}
				JsonObject json = JsonParser.parseString(resp.body()).getAsJsonObject();
				List<String> clues = new ArrayList<>();
				if (json.has("unlocked_clues") && json.get("unlocked_clues").isJsonArray()) {
					for (JsonElement el : json.getAsJsonArray("unlocked_clues")) {
						if (el.isJsonPrimitive()) {
							clues.add(el.getAsString());
						}
					}
				}
				return new ParisStateResponse(
					true,
					getStr(json, "stage", ""),
					getStr(json, "stage_objective", ""),
					clues
				);
			})
			.exceptionally(ex -> ParisStateResponse.offline());
	}

	public CompletableFuture<Boolean> sendParisResetAsync(String playerName, String chronicleId) {
		String encPlayer = java.net.URLEncoder.encode(playerName, StandardCharsets.UTF_8);
		URI uri = URI.create(PARIS_BASE_URL + "/reset/" + encPlayer + "?chronicle_id=" + java.net.URLEncoder.encode(chronicleId, StandardCharsets.UTF_8));
		HttpRequest request = HttpRequest.newBuilder(uri)
			.timeout(Duration.ofSeconds(5))
			.POST(HttpRequest.BodyPublishers.noBody())
			.build();
		return this.httpClient.sendAsync(request, HttpResponse.BodyHandlers.discarding())
			.thenApply(resp -> resp.statusCode() >= 200 && resp.statusCode() < 300)
			.exceptionally(ex -> false);
	}

	public CompletableFuture<Boolean> sendParisReloadAsync() {
		URI uri = URI.create(PARIS_BASE_URL + "/reload");
		HttpRequest request = HttpRequest.newBuilder(uri)
			.timeout(Duration.ofSeconds(5))
			.POST(HttpRequest.BodyPublishers.noBody())
			.build();
		return this.httpClient.sendAsync(request, HttpResponse.BodyHandlers.discarding())
			.thenApply(resp -> resp.statusCode() >= 200 && resp.statusCode() < 300)
			.exceptionally(ex -> false);
	}

	public CompletableFuture<TtsStatus> fetchTtsStatusAsync() {
		HttpRequest request = HttpRequest.newBuilder(TTS_STATUS_URI)
			.timeout(Duration.ofMillis(900))
			.GET()
			.build();
		return this.httpClient.sendAsync(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
			.thenApply(resp -> {
				if (resp.statusCode() < 200 || resp.statusCode() >= 300) {
					return TtsStatus.idle();
				}
				JsonObject obj = JsonParser.parseString(resp.body()).getAsJsonObject();
				boolean speaking = obj.has("speaking") && obj.get("speaking").getAsBoolean();
				int gen = getInt(obj, "generation", 0);
				String sentence = getStr(obj, "sentence", "");
				int idx = getInt(obj, "index", 0);
				int total = getInt(obj, "total", 0);
				return new TtsStatus(true, speaking, gen, sentence, idx, total);
			})
			.exceptionally(ex -> TtsStatus.idle());
	}

	/**
	 * Fire-and-forget spoken notification via the local Kokoro voice server.
	 */
	public void speakAsync(String text) {
		speakAsync(text, "", 0.0);
	}

	public void speakAsync(String text, String voice, double speed) {
		if (text == null || text.isBlank()) {
			return;
		}
		JsonObject payload = new JsonObject();
		payload.addProperty("text", text.trim());
		if (voice != null && !voice.isBlank()) {
			payload.addProperty("voice", voice.trim());
		}
		if (speed > 0.1) {
			payload.addProperty("speed", speed);
		}
		HttpRequest request = HttpRequest.newBuilder(SPEAK_URI)
			.timeout(Duration.ofSeconds(4))
			.header("Content-Type", "application/json; charset=utf-8")
			.POST(HttpRequest.BodyPublishers.ofString(payload.toString(), StandardCharsets.UTF_8))
			.build();
		this.httpClient.sendAsync(request, HttpResponse.BodyHandlers.discarding())
			.exceptionally(ex -> null);
	}

	private static String getStr(JsonObject obj, String key, String fallback) {
		if (!obj.has(key) || obj.get(key).isJsonNull()) {
			return fallback;
		}
		return obj.get(key).getAsString().trim();
	}

	private static int getInt(JsonObject obj, String key, int fallback) {
		if (!obj.has(key) || obj.get(key).isJsonNull()) {
			return fallback;
		}
		try {
			return obj.get(key).getAsInt();
		} catch (Exception ex) {
			return fallback;
		}
	}

	private static double getDouble(JsonObject obj, String key, double fallback) {
		if (!obj.has(key) || obj.get(key).isJsonNull()) {
			return fallback;
		}
		try {
			return obj.get(key).getAsDouble();
		} catch (Exception ex) {
			return fallback;
		}
	}
}
