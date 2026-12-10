package io.github.outkast.sparky;

import com.mojang.blaze3d.platform.InputConstants;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.command.v2.ClientCommandRegistrationCallback;
import net.fabricmc.fabric.api.client.command.v2.ClientCommands;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.keymapping.v1.KeyMappingHelper;
import net.fabricmc.fabric.api.event.player.UseItemCallback;
import net.minecraft.client.KeyMapping;
import net.minecraft.client.Minecraft;
import net.minecraft.client.Screenshot;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.item.ItemStack;

import java.nio.file.Files;
import java.util.concurrent.CompletableFuture;

/**
 * Client entrypoint registering the 1-Click S.P.A.R.K.Y. Command Panel (key K, LT with Communicator, or /panel)
 * and the live viewport screenshot handler for the MCP bridge.
 */
public final class SparkyClientMod implements ClientModInitializer {
	private static KeyMapping panelKeyMapping;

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

		ClientTickEvents.END_CLIENT_TICK.register(client -> {
			while (panelKeyMapping.consumeClick()) {
				if (client.player != null) {
					client.setScreenAndShow(new SparkyCommandScreen());
				}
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

		ClientCommandRegistrationCallback.EVENT.register((dispatcher, registryAccess) ->
			dispatcher.register(ClientCommands.literal("panel").executes(ctx -> {
				Minecraft mc = Minecraft.getInstance();
				mc.execute(() -> mc.setScreenAndShow(new SparkyCommandScreen()));
				return 1;
			}))
		);
	}
}
