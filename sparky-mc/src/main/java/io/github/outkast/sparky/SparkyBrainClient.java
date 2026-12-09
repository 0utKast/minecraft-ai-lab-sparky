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
	private static final URI SPEAK_URI = URI.create("http://127.0.0.1:8765/speak");
	private static final Duration CONNECT_TIMEOUT = Duration.ofMillis(1200);
	private static final Duration REQUEST_TIMEOUT = Duration.ofSeconds(30);
	private static final Duration NPC_REQUEST_TIMEOUT = Duration.ofSeconds(12);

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

	/**
	 * Fire-and-forget spoken notification via the local Kokoro voice server.
	 */
	public void speakAsync(String text) {
		if (text == null || text.isBlank()) {
			return;
		}
		JsonObject payload = new JsonObject();
		payload.addProperty("text", text.trim());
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
}
