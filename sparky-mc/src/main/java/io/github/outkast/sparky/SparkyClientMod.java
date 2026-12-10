package io.github.outkast.sparky;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.mojang.blaze3d.platform.InputConstants;
import com.mojang.brigadier.arguments.StringArgumentType;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.command.v2.ClientCommandRegistrationCallback;
import net.fabricmc.fabric.api.client.command.v2.ClientCommands;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.keymapping.v1.KeyMappingHelper;
import net.fabricmc.fabric.api.event.player.UseBlockCallback;
import net.fabricmc.fabric.api.event.player.UseItemCallback;
import net.minecraft.client.KeyMapping;
import net.minecraft.client.Minecraft;
import net.minecraft.client.Screenshot;
import net.minecraft.client.multiplayer.ClientPacketListener;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.npc.villager.Villager;
import net.minecraft.world.item.ItemStack;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.time.Duration;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Client entrypoint registering the 1-Click S.P.A.R.K.Y. Command Panel (key K, LT with Communicator, or /panel),
 * push-to-talk Spanish voice capture (Xbox B / key V or /voz), clean cinema subtitles HUD,
 * and the live viewport screenshot handler for the MCP bridge.
 */
public final class SparkyClientMod implements ClientModInitializer {
	private static final URI STT_TOGGLE_URI = URI.create("http://127.0.0.1:8765/stt/toggle");
	private static final URI STT_STATUS_URI = URI.create("http://127.0.0.1:8765/stt/status");
	private static final HttpClient STT_HTTP = HttpClient.newBuilder()
		.connectTimeout(Duration.ofMillis(1200))
		.build();

	private static KeyMapping panelKeyMapping;
	private static KeyMapping voiceKeyMapping;

	private static final AtomicBoolean POLL_IN_FLIGHT = new AtomicBoolean(false);
	private static volatile boolean voiceSessionActive = false;
	private static volatile int lastConsumedVoiceId = 0;
	private static int tickCounter = 0;
	private static List<ParisMediaCatalog.PlaqueMedia> cachedPlaques = List.of();
	private static int lastCatalogRefreshTick = -999;

	@Override
	public void onInitializeClient() {
		SparkyMcpBridge.registerScreenshotHandler(outputPath -> {
			CompletableFuture<String> future = new CompletableFuture<>();
			Minecraft mc = Minecraft.getInstance();
			mc.execute(() -> {
				try {
					Screenshot.takeScreenshot(mc.gameRenderer.mainRenderTarget(), nativeImage -> {
						try (nativeImage) {
							if (outputPath.getParent() != null) {
								Files.createDirectories(outputPath.getParent());
							}
							nativeImage.writeToFile(outputPath);
							future.complete(outputPath.toAbsolutePath().toString());
						} catch (Exception e) {
							future.completeExceptionally(e);
						}
					});
				} catch (Exception e) {
					future.completeExceptionally(e);
				}
			});
			return future;
		});

		SparkySubtitleHud.register();

		panelKeyMapping = KeyMappingHelper.registerKeyMapping(
			new KeyMapping("key.sparky.panel", InputConstants.KEY_K, KeyMapping.Category.MISC)
		);
		voiceKeyMapping = KeyMappingHelper.registerKeyMapping(
			new KeyMapping("key.sparky.voice", InputConstants.KEY_V, KeyMapping.Category.MISC)
		);

		ClientTickEvents.END_CLIENT_TICK.register(client -> {
			tickCounter++;
			while (panelKeyMapping.consumeClick()) {
				if (client.player != null) {
					client.setScreenAndShow(new SparkyCommandScreen());
				}
			}
			while (voiceKeyMapping.consumeClick()) {
				if (client.player != null) {
					toggleVoiceCapture(client);
				}
			}
			if (voiceSessionActive && (tickCounter % 6 == 0) && client.player != null) {
				pollVoiceStatus(client);
			}
			if (tickCounter % 6 == 0) {
				updateProximityHint(client);
			}
		});

		UseItemCallback.EVENT.register((player, level, hand) -> {
			ItemStack stack = player.getItemInHand(hand);
			if (!level.isClientSide() || !SparkyCommunicator.isCommunicator(stack) || player.isShiftKeyDown()) {
				return InteractionResult.PASS;
			}
			Minecraft mc = Minecraft.getInstance();
			mc.execute(() -> {
				if (mc.player != null) {
					mc.setScreenAndShow(new SparkyCommandScreen());
				}
			});
			return InteractionResult.SUCCESS;
		});

		UseBlockCallback.EVENT.register((player, level, hand, hitResult) -> {
			if (!level.isClientSide() || hand != InteractionHand.MAIN_HAND || hitResult == null) {
				return InteractionResult.PASS;
			}
			ParisMediaCatalog.PlaqueMedia plaque = ParisMediaCatalog.findByPelleBlock(hitResult.getBlockPos());
			if (plaque == null) {
				return InteractionResult.PASS;
			}
			Minecraft mc = Minecraft.getInstance();
			mc.execute(() -> {
				if (mc.player != null) {
					mc.setScreenAndShow(new ParisMediaScreen(plaque));
				}
			});
			return InteractionResult.SUCCESS;
		});

		ClientCommandRegistrationCallback.EVENT.register((dispatcher, registryAccess) -> {
			dispatcher.register(ClientCommands.literal("panel").executes(ctx -> {
				Minecraft mc = Minecraft.getInstance();
				mc.execute(() -> mc.setScreenAndShow(new SparkyCommandScreen()));
				return 1;
			}));
			dispatcher.register(ClientCommands.literal("voz").executes(ctx -> {
				Minecraft mc = Minecraft.getInstance();
				mc.execute(() -> toggleVoiceCapture(mc));
				return 1;
			}));
			dispatcher.register(ClientCommands.literal("visor")
				.executes(ctx -> {
					Minecraft mc = Minecraft.getInstance();
					mc.execute(() -> openMediaViewer(mc, ""));
					return 1;
				})
				.then(ClientCommands.argument("lugar", StringArgumentType.greedyString())
					.executes(ctx -> {
						String q = StringArgumentType.getString(ctx, "lugar");
						Minecraft mc = Minecraft.getInstance();
						mc.execute(() -> openMediaViewer(mc, q));
						return 1;
					})));
		});
	}

	private static void openMediaViewer(Minecraft mc, String query) {
		if (mc.player == null) {
			return;
		}
		ParisMediaCatalog.PlaqueMedia plaque = (query == null || query.isBlank())
			? ParisMediaCatalog.findNearest(mc.player.getX(), mc.player.getZ(), 45.0)
			: ParisMediaCatalog.findByQuery(query);
		if (plaque == null) {
			SparkySubtitleState.showNotice(
				"🖼 Acércate a una placa Pelle Starck (LT) o usa /visor chatelet / eclairage",
				0xFFFFC857,
				3800L
			);
			return;
		}
		mc.setScreenAndShow(new ParisMediaScreen(plaque));
	}

	private static void updateProximityHint(Minecraft client) {
		if (client.player == null || client.level == null || ParisMediaScreen.isViewerOpen()) {
			SparkySubtitleState.setProximityHint("", 0xFFF5C85C);
			return;
		}
		if (cachedPlaques.isEmpty() || (tickCounter - lastCatalogRefreshTick) >= 100) {
			cachedPlaques = ParisMediaCatalog.loadAll();
			lastCatalogRefreshTick = tickCounter;
		}

		double px = client.player.getX();
		double py = client.player.getY();
		double pz = client.player.getZ();

		Villager nearestNpc = null;
		double bestNpcSq = 6.5 * 6.5;
		List<Villager> villagers = client.level.getEntitiesOfClass(
			Villager.class,
			client.player.getBoundingBox().inflate(6.5),
			v -> v.isAlive() && v.hasCustomName()
		);
		for (Villager v : villagers) {
			double dSq = v.distanceToSqr(client.player);
			if (dSq < bestNpcSq) {
				bestNpcSq = dSq;
				nearestNpc = v;
			}
		}

		ParisMediaCatalog.PlaqueMedia nearestPlaque = null;
		double bestPlaqueSq = 5.5 * 5.5;
		for (ParisMediaCatalog.PlaqueMedia pm : cachedPlaques) {
			if (Math.abs(py - pm.pelleY()) > 4.5) {
				continue;
			}
			double dx = (pm.pelleX() + 0.5) - px;
			double dz = (pm.pelleZ() + 0.5) - pz;
			double dSq = dx * dx + dz * dz;
			if (dSq < bestPlaqueSq) {
				bestPlaqueSq = dSq;
				nearestPlaque = pm;
			}
		}

		if (nearestNpc != null && nearestPlaque != null) {
			String npcName = nearestNpc.getCustomName() != null ? nearestNpc.getCustomName().getString() : "Guía";
			SparkySubtitleState.setProximityHint(
				"💬 " + npcName + ": [B] Hablar · [↑] Escribir   |   🖼 Placa: [LT] Fotos y vídeo",
				0xFFF5C85C
			);
		} else if (nearestPlaque != null) {
			SparkySubtitleState.setProximityHint(
				"🖼 " + nearestPlaque.title() + " · Pulsa [LT] sobre la placa para ver fotos y vídeo",
				0xFFF5C85C
			);
		} else if (nearestNpc != null) {
			String npcName = nearestNpc.getCustomName() != null ? nearestNpc.getCustomName().getString() : "Guía";
			SparkySubtitleState.setProximityHint(
				"💬 " + npcName + " · Pulsa [B] para hablar por voz o [↑] para escribir",
				0xFF7CE8FF
			);
		} else {
			SparkySubtitleState.setProximityHint("", 0xFFF5C85C);
		}
	}

	private static void toggleVoiceCapture(Minecraft mc) {
		if (!voiceSessionActive) {
			SparkySubtitleState.clearDialogue();
			SparkySubtitleState.showNotice("🎙 Abriendo micrófono...", 0xFFFF4D4D, 5000L);
			voiceSessionActive = true;
		}
		HttpRequest req = HttpRequest.newBuilder(STT_TOGGLE_URI)
			.timeout(Duration.ofSeconds(3))
			.POST(HttpRequest.BodyPublishers.noBody())
			.build();
		STT_HTTP.sendAsync(req, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
			.thenAccept(resp -> {
				if (resp.statusCode() >= 200 && resp.statusCode() < 300) {
					handleSttJson(resp.body(), mc);
				} else {
					voiceSessionActive = false;
					SparkySubtitleState.showNotice("🎙 Reinicia Sparky MC Brain para activar el micrófono.", 0xFFFF4D4D, 3500L);
				}
			})
			.exceptionally(ex -> {
				voiceSessionActive = false;
				SparkySubtitleState.showNotice("🎙 No hay conexión con el micrófono (Sparky MC Brain).", 0xFFFF4D4D, 3500L);
				return null;
			});
	}

	private static void pollVoiceStatus(Minecraft mc) {
		if (!POLL_IN_FLIGHT.compareAndSet(false, true)) {
			return;
		}
		HttpRequest req = HttpRequest.newBuilder(STT_STATUS_URI)
			.timeout(Duration.ofSeconds(2))
			.GET()
			.build();
		STT_HTTP.sendAsync(req, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
			.thenAccept(resp -> {
				if (resp.statusCode() >= 200 && resp.statusCode() < 300) {
					handleSttJson(resp.body(), mc);
				}
			})
			.whenComplete((ok, err) -> POLL_IN_FLIGHT.set(false));
	}

	private static void handleSttJson(String body, Minecraft mc) {
		try {
			JsonObject obj = JsonParser.parseString(body).getAsJsonObject();
			String state = obj.has("state") && !obj.get("state").isJsonNull() ? obj.get("state").getAsString().trim() : "idle";
			int id = obj.has("id") && !obj.get("id").isJsonNull() ? obj.get("id").getAsInt() : 0;
			String text = obj.has("text") && !obj.get("text").isJsonNull() ? obj.get("text").getAsString().trim() : "";
			String err = obj.has("error") && !obj.get("error").isJsonNull() ? obj.get("error").getAsString().trim() : "";

			switch (state) {
				case "listening" -> {
					SparkySubtitleState.clearDialogue();
					SparkySubtitleState.showNotice("🎙 Escuchando... habla en español (pulsa B / V o haz pausa)", 0xFFFF4D4D, 20000L);
				}
				case "transcribing" -> {
					SparkySubtitleState.clearDialogue();
					SparkySubtitleState.showNotice("🎙 Transcribiendo tu pregunta...", 0xFFFFC857, 10000L);
				}
				case "ready" -> {
					if (id > lastConsumedVoiceId) {
						voiceSessionActive = false;
						lastConsumedVoiceId = id;
						if (!text.isBlank()) {
							SparkySubtitleState.showNotice("🎙 «" + text + "»", 0xFF5CE6A0, 2600L);
							mc.execute(() -> {
								ClientPacketListener conn = mc.getConnection();
								if (conn != null) {
									String lo = text.toLowerCase(Locale.ROOT);
									if (lo.contains("sparky") || lo.contains("sparsky") || lo.contains("chispa") || lo.contains("dron")) {
										conn.sendChat(text);
									} else {
										conn.sendCommand("paris hablar " + text);
									}
								}
							});
						} else {
							SparkySubtitleState.showNotice("🎙 No te he oído bien; pulsa B o V para intentarlo de nuevo.", 0xFFFFC857, 2500L);
						}
					}
				}
				case "error" -> {
					voiceSessionActive = false;
					SparkySubtitleState.showNotice(
						"🎙 Error de micrófono: " + (err.isBlank() ? "revisa Sparky MC Brain" : err),
						0xFFFF4D4D,
						3500L
					);
				}
				default -> voiceSessionActive = false;
			}
		} catch (Exception ignored) {
			voiceSessionActive = false;
		}
	}
}
