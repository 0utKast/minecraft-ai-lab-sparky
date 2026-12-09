package io.github.outkast.sparky;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import net.minecraft.ChatFormatting;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerPlayer;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Central Fleet State & Event Bus shared between all specialized drones and the Orchestrator.
 * Tracks every drone's live status, stop/pause reasons, recent transitions, and triggers proactive spoken alerts.
 */
public final class SparkyFleetMonitor {
	private static final int MAX_RECENT_EVENTS = 10;
	private static final long VOICE_COOLDOWN_MS = 5000L;

	public record DroneReport(
		String roleKey,
		String displayName,
		String state,
		String task,
		String reason,
		int progress,
		long updatedMs
	) {
	}

	public record FleetEvent(String roleKey, String displayName, String state, String reason, long timestampMs) {
	}

	private final Map<UUID, Map<String, DroneReport>> reportsByPlayer = new ConcurrentHashMap<>();
	private final Map<UUID, Deque<FleetEvent>> eventsByPlayer = new ConcurrentHashMap<>();
	private final Map<UUID, Long> lastVoiceAlertMs = new ConcurrentHashMap<>();

	/**
	 * Reports a drone's current state and optionally emits a proactive chat/HUD/voice alert when state or reason changes.
	 */
	public void report(
		ServerPlayer player,
		String roleKey,
		String displayName,
		String state,
		String task,
		String reason,
		int progress,
		boolean proactiveAlert,
		SparkyBrainClient brainClient,
		boolean muted
	) {
		if (player == null || player.isRemoved()) {
			return;
		}
		UUID playerId = player.getUUID();
		Map<String, DroneReport> map = this.reportsByPlayer.computeIfAbsent(playerId, id -> new LinkedHashMap<>());
		DroneReport prev = map.get(roleKey);
		long now = System.currentTimeMillis();
		DroneReport next = new DroneReport(roleKey, displayName, state, task, reason, progress, now);
		map.put(roleKey, next);

		boolean transition = prev == null
			|| !Objects.equals(prev.state(), state)
			|| !Objects.equals(prev.reason(), reason);

		if (transition) {
			Deque<FleetEvent> events = this.eventsByPlayer.computeIfAbsent(playerId, id -> new ArrayDeque<>());
			synchronized (events) {
				events.addFirst(new FleetEvent(roleKey, displayName, state, reason, now));
				while (events.size() > MAX_RECENT_EVENTS) {
					events.removeLast();
				}
			}

			if (proactiveAlert) {
				String cleanReason = (reason != null && !reason.isBlank()) ? reason : task;
				String alertText = displayName + " (" + state + "): " + cleanReason;
				ChatFormatting color = switch (state) {
					case "PAUSADO" -> ChatFormatting.GOLD;
					case "COMPLETADO" -> ChatFormatting.GREEN;
					default -> ChatFormatting.AQUA;
				};
				player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y. Orquestador] ")
					.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)
					.append(Component.literal(alertText).withStyle(color)));
				String shortHud = alertText.length() > 74 ? alertText.substring(0, 71) + "..." : alertText;
				player.sendOverlayMessage(Component.literal(shortHud).withStyle(color));

				if (!muted && brainClient != null) {
					Long lastSpoke = this.lastVoiceAlertMs.get(playerId);
					if (lastSpoke == null || (now - lastSpoke) >= VOICE_COOLDOWN_MS) {
						this.lastVoiceAlertMs.put(playerId, now);
						brainClient.speakAsync(displayName + ": " + cleanReason);
					}
				}
			}
		}
	}

	/**
	 * Builds compact JSON telemetry containing all drones, recent transitions, and depot storage occupancy.
	 */
	public JsonObject buildFleetTelemetry(ServerPlayer player, SparkyDepot depot) {
		JsonObject root = new JsonObject();
		UUID playerId = player.getUUID();

		JsonObject dronesObj = new JsonObject();
		Map<String, DroneReport> map = this.reportsByPlayer.get(playerId);
		if (map != null) {
			for (DroneReport r : map.values()) {
				JsonObject d = new JsonObject();
				d.addProperty("name", r.displayName());
				d.addProperty("state", r.state());
				d.addProperty("task", r.task());
				d.addProperty("reason", r.reason());
				d.addProperty("progress", r.progress());
				dronesObj.add(r.roleKey(), d);
			}
		}
		root.add("drones", dronesObj);

		JsonArray eventsArr = new JsonArray();
		Deque<FleetEvent> events = this.eventsByPlayer.get(playerId);
		if (events != null) {
			synchronized (events) {
				int count = 0;
				for (FleetEvent ev : events) {
					if (count++ >= 6) {
						break;
					}
					JsonObject eObj = new JsonObject();
					eObj.addProperty("drone", ev.displayName());
					eObj.addProperty("state", ev.state());
					eObj.addProperty("reason", ev.reason());
					eventsArr.add(eObj);
				}
			}
		}
		root.add("recent_events", eventsArr);

		JsonObject storageObj = new JsonObject();
		if (depot != null) {
			SparkyDepot.StorageStats stats = depot.getStorageStats(player);
			storageObj.addProperty("configured", stats.configured());
			storageObj.addProperty("chests", stats.chestCount());
			storageObj.addProperty("used_slots", stats.usedSlots());
			storageObj.addProperty("total_slots", stats.totalSlots());
			storageObj.addProperty("free_slots", stats.freeSlots());
		} else {
			storageObj.addProperty("configured", false);
		}
		root.add("storage", storageObj);
		return root;
	}

	/**
	 * Prints a structured fleet and storage occupancy report directly to the player's chat.
	 */
	public void sendFleetSummary(ServerPlayer player, SparkyDepot depot) {
		UUID playerId = player.getUUID();
		Map<String, DroneReport> map = this.reportsByPlayer.get(playerId);
		player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y. Flota] ")
			.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)
			.append(Component.literal("Parte de drones y almacén:").withStyle(ChatFormatting.WHITE)));

		if (depot != null) {
			SparkyDepot.StorageStats stats = depot.getStorageStats(player);
			if (stats.configured()) {
				player.sendSystemMessage(Component.literal("  Almacén base: " + stats.chestCount() + " cofres ("
					+ stats.usedSlots() + "/" + stats.totalSlots() + " huecos usados, "
					+ stats.freeSlots() + " libres)").withStyle(stats.freeSlots() == 0 ? ChatFormatting.GOLD : ChatFormatting.AQUA));
			} else {
				player.sendSystemMessage(Component.literal("  Almacén base: sin estación de cofres aún (usando inventario del jugador).")
					.withStyle(ChatFormatting.GRAY));
			}
		}

		if (map == null || map.isEmpty()) {
			player.sendSystemMessage(Component.literal("  Ningún dron ha registrado actividad en esta sesión todavía.")
				.withStyle(ChatFormatting.GRAY));
			return;
		}
		for (DroneReport r : map.values()) {
			ChatFormatting color = switch (r.state()) {
				case "PAUSADO" -> ChatFormatting.GOLD;
				case "TRABAJANDO", "PATRULLANDO", "VOLVIENDO_A_BASE" -> ChatFormatting.GREEN;
				case "COMPLETADO" -> ChatFormatting.AQUA;
				default -> ChatFormatting.GRAY;
			};
			String line = "  " + r.displayName() + " [" + r.state() + "]: " + r.task()
				+ ((r.reason() != null && !r.reason().isBlank() && !r.reason().equals(r.task())) ? " (" + r.reason() + ")" : "");
			player.sendSystemMessage(Component.literal(line).withStyle(color));
		}
	}

	public void clearPlayer(UUID playerId) {
		this.reportsByPlayer.remove(playerId);
		this.eventsByPlayer.remove(playerId);
		this.lastVoiceAlertMs.remove(playerId);
	}

	public void clearAll() {
		this.reportsByPlayer.clear();
		this.eventsByPlayer.clear();
		this.lastVoiceAlertMs.clear();
	}
}
