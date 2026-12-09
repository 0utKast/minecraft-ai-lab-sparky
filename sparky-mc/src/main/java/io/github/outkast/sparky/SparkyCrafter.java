package io.github.outkast.sparky;

import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.tags.ItemTags;
import net.minecraft.tags.TagKey;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.item.DyeColor;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;

import java.text.Normalizer;
import java.util.Locale;
import java.util.function.Predicate;

/**
 * Survival-accurate Crafting Drone (Dron Artesano) supporting chained wood-to-planks-to-sticks conversion.
 */
public final class SparkyCrafter {
	private static SparkyFleetMonitor fleetMonitor;
	private static SparkyBrainClient brainClient;
	private static Predicate<ServerPlayer> mutedPredicate;

	public static void attachFleetContext(
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		Predicate<ServerPlayer> isMuted
	) {
		fleetMonitor = monitor;
		brainClient = brain;
		mutedPredicate = isMuted;
	}

	public enum RecipeKind {
		PLANKS("tablones de madera", Items.OAK_PLANKS, 4, 0, 0, 0, 0, 0, 0),
		STICKS("palos", Items.STICK, 4, 2, 0, 0, 0, 0, 0),
		CRAFTING_TABLE("Mesa de crafteo", Items.CRAFTING_TABLE, 1, 4, 0, 0, 0, 0, 0),
		WOODEN_PICKAXE("Pico de madera", Items.WOODEN_PICKAXE, 1, 3, 2, 0, 0, 0, 0),
		WOODEN_AXE("Hacha de madera", Items.WOODEN_AXE, 1, 3, 2, 0, 0, 0, 0),
		WOODEN_SHOVEL("Pala de madera", Items.WOODEN_SHOVEL, 1, 1, 2, 0, 0, 0, 0),
		WOODEN_SWORD("Espada de madera", Items.WOODEN_SWORD, 1, 2, 1, 0, 0, 0, 0),
		STONE_PICKAXE("Pico de piedra", Items.STONE_PICKAXE, 1, 0, 2, 3, 0, 0, 0),
		STONE_AXE("Hacha de piedra", Items.STONE_AXE, 1, 0, 2, 3, 0, 0, 0),
		STONE_SHOVEL("Pala de piedra", Items.STONE_SHOVEL, 1, 0, 2, 1, 0, 0, 0),
		STONE_SWORD("Espada de piedra", Items.STONE_SWORD, 1, 0, 1, 2, 0, 0, 0),
		IRON_PICKAXE("Pico de hierro", Items.IRON_PICKAXE, 1, 0, 2, 0, 3, 0, 0),
		IRON_AXE("Hacha de hierro", Items.IRON_AXE, 1, 0, 2, 0, 3, 0, 0),
		IRON_SHOVEL("Pala de hierro", Items.IRON_SHOVEL, 1, 0, 2, 0, 1, 0, 0),
		IRON_SWORD("Espada de hierro", Items.IRON_SWORD, 1, 0, 1, 0, 2, 0, 0),
		FURNACE("Horno", Items.FURNACE, 1, 0, 0, 8, 0, 0, 0),
		CHEST("Cofre", Items.CHEST, 1, 8, 0, 0, 0, 0, 0),
		TORCHES("Antorchas", Items.TORCH, 4, 0, 1, 0, 0, 1, 0),
		BED("Cama", Items.BED.pick(DyeColor.WHITE), 1, 3, 0, 0, 0, 0, 3);

		final String label;
		final Item outputItem;
		final int outputPerBatch;
		final int planksNeeded;
		final int sticksNeeded;
		final int cobbleNeeded;
		final int ironNeeded;
		final int coalNeeded;
		final int woolNeeded;

		RecipeKind(
			String label,
			Item outputItem,
			int outputPerBatch,
			int planksNeeded,
			int sticksNeeded,
			int cobbleNeeded,
			int ironNeeded,
			int coalNeeded,
			int woolNeeded
		) {
			this.label = label;
			this.outputItem = outputItem;
			this.outputPerBatch = outputPerBatch;
			this.planksNeeded = planksNeeded;
			this.sticksNeeded = sticksNeeded;
			this.cobbleNeeded = cobbleNeeded;
			this.ironNeeded = ironNeeded;
			this.coalNeeded = coalNeeded;
			this.woolNeeded = woolNeeded;
		}
	}

	private SparkyCrafter() {
	}

	/**
	 * Resolves a recipe key or Spanish/English phrase into a supported RecipeKind.
	 */
	public static RecipeKind resolveRecipe(String rawKey) {
		if (rawKey == null || rawKey.isBlank()) {
			return null;
		}
		String k = normalize(rawKey);
		return switch (k) {
			case "planks", "tablones", "tablon" -> RecipeKind.PLANKS;
			case "sticks", "stick", "palos", "palo" -> RecipeKind.STICKS;
			case "crafting_table", "craft_and_place_table", "mesa", "mesa_de_crafteo", "mesa de crafteo" -> RecipeKind.CRAFTING_TABLE;
			case "wooden_pickaxe", "pico_madera", "pico de madera" -> RecipeKind.WOODEN_PICKAXE;
			case "wooden_axe", "hacha_madera", "hacha de madera" -> RecipeKind.WOODEN_AXE;
			case "wooden_shovel", "pala_madera", "pala de madera" -> RecipeKind.WOODEN_SHOVEL;
			case "wooden_sword", "espada_madera", "espada de madera" -> RecipeKind.WOODEN_SWORD;
			case "stone_pickaxe", "pico_piedra", "pico de piedra" -> RecipeKind.STONE_PICKAXE;
			case "stone_axe", "hacha_piedra", "hacha de piedra" -> RecipeKind.STONE_AXE;
			case "stone_shovel", "pala_piedra", "pala de piedra" -> RecipeKind.STONE_SHOVEL;
			case "stone_sword", "espada_piedra", "espada de piedra" -> RecipeKind.STONE_SWORD;
			case "iron_pickaxe", "pico_hierro", "pico de hierro" -> RecipeKind.IRON_PICKAXE;
			case "iron_axe", "hacha_hierro", "hacha de hierro" -> RecipeKind.IRON_AXE;
			case "iron_shovel", "pala_hierro", "pala de hierro" -> RecipeKind.IRON_SHOVEL;
			case "iron_sword", "espada_hierro", "espada de hierro" -> RecipeKind.IRON_SWORD;
			case "furnace", "horno" -> RecipeKind.FURNACE;
			case "chest", "cofre", "cofres" -> RecipeKind.CHEST;
			case "torches", "torch", "antorchas", "antorcha" -> RecipeKind.TORCHES;
			case "bed", "cama" -> RecipeKind.BED;
			default -> resolveFromFreeText(k);
		};
	}

	/**
	 * Crafts the requested item(s) using real inventory ingredients (with chained wood conversion).
	 */
	public static boolean craft(ServerPlayer player, String rawKey, int requestedAmount, boolean placeIfTable, boolean silentVoice) {
		RecipeKind kind = resolveRecipe(rawKey);
		if (kind == null) {
			if (!silentVoice) {
				sendMsg(player, ChatFormatting.YELLOW,
					"No reconozco esa receta. Puedo fabricar: tablones, palos, mesa de crafteo, pico/hacha/pala/espada (madera, piedra o hierro), horno, cofres, antorchas y cama.");
			}
			return false;
		}

		int batches = 1;
		if (requestedAmount > 0) {
			if (kind == RecipeKind.PLANKS || kind == RecipeKind.TORCHES || kind == RecipeKind.STICKS) {
				batches = Math.max(1, Math.min(16, (requestedAmount + kind.outputPerBatch - 1) / kind.outputPerBatch));
			} else {
				batches = Math.max(1, Math.min(8, requestedAmount));
			}
		}

		if (player.isCreative()) {
			int totalOut = batches * kind.outputPerBatch;
			deliverOrPlace(player, kind, totalOut, placeIfTable, silentVoice);
			return true;
		}

		Inventory inv = player.getInventory();
		if (kind == RecipeKind.PLANKS) {
			int logsAvail = countTag(inv, ItemTags.LOGS);
			int logsToConvert = requestedAmount > 0
				? Math.min(logsAvail, Math.max(1, (requestedAmount + 3) / 4))
				: Math.min(logsAvail, 4);
			if (logsToConvert <= 0) {
				if (!silentVoice) {
					sendMsg(player, ChatFormatting.GOLD, "No tienes troncos para convertir en tablones. Puedo enviar al dron recolector a por madera.");
				}
				return false;
			}
			consumeTag(inv, ItemTags.LOGS, logsToConvert);
			deliverOrPlace(player, kind, logsToConvert * 4, false, silentVoice);
			return true;
		}

		// Compute exact ingredient requirements with chained plank -> stick conversion
		int reqSticks = kind.sticksNeeded * batches;
		int existingSticks = countItem(inv, Items.STICK);
		int missingSticks = Math.max(0, reqSticks - existingSticks);
		int stickBatches = (missingSticks + 3) / 4;
		int planksForSticks = stickBatches * 2;

		int reqTotalPlanks = (kind.planksNeeded * batches) + planksForSticks;
		int availPlanks = SparkyShelterBuilder.countPlankEquivalent(inv);
		int reqCobble = kind.cobbleNeeded * batches;
		int availCobble = countItem(inv, Items.COBBLESTONE);
		int reqIron = kind.ironNeeded * batches;
		int availIron = countItem(inv, Items.IRON_INGOT);
		int reqCoal = kind.coalNeeded * batches;
		int availCoal = countTag(inv, ItemTags.COALS);
		int reqWool = kind.woolNeeded * batches;
		int availWool = countTag(inv, ItemTags.WOOL);

		StringBuilder missingMsg = new StringBuilder();
		if (availPlanks < reqTotalPlanks) {
			missingMsg.append(" ").append(reqTotalPlanks - availPlanks).append(" tablones equiv.");
		}
		if (availCobble < reqCobble) {
			missingMsg.append(" ").append(reqCobble - availCobble).append(" de adoquín.");
		}
		if (availIron < reqIron) {
			missingMsg.append(" ").append(reqIron - availIron).append(" lingotes de hierro.");
		}
		if (availCoal < reqCoal) {
			missingMsg.append(" ").append(reqCoal - availCoal).append(" de carbón.");
		}
		if (availWool < reqWool) {
			missingMsg.append(" ").append(reqWool - availWool).append(" de lana.");
		}

		if (!missingMsg.isEmpty()) {
			if (!silentVoice) {
				sendMsg(player, ChatFormatting.GOLD,
					"Para fabricar " + kind.label + " me falta:" + missingMsg + " Puedo mandar al dron recolector si me lo pides.");
				player.level().playSound(null, player.blockPosition(), SparkySounds.BUILD_NEED_RESOURCES, SoundSource.PLAYERS, 0.9f, 1.0f);
			}
			return false;
		}

		// Consume all verified ingredients cleanly
		if (reqTotalPlanks > 0) {
			SparkyShelterBuilder.consumePlankEquivalent(player, reqTotalPlanks);
		}
		int sticksToConsumeFromInv = Math.min(existingSticks, reqSticks);
		if (sticksToConsumeFromInv > 0) {
			consumeItem(inv, Items.STICK, sticksToConsumeFromInv);
		}
		int leftoverSticks = (stickBatches * 4) - missingSticks;
		if (leftoverSticks > 0) {
			giveItemOrDrop(player, Items.STICK, leftoverSticks);
		}
		if (reqCobble > 0) {
			consumeItem(inv, Items.COBBLESTONE, reqCobble);
		}
		if (reqIron > 0) {
			consumeItem(inv, Items.IRON_INGOT, reqIron);
		}
		if (reqCoal > 0) {
			consumeTag(inv, ItemTags.COALS, reqCoal);
		}
		if (reqWool > 0) {
			consumeTag(inv, ItemTags.WOOL, reqWool);
		}

		deliverOrPlace(player, kind, batches * kind.outputPerBatch, placeIfTable, silentVoice);
		return true;
	}

	private static void deliverOrPlace(ServerPlayer player, RecipeKind kind, int totalOut, boolean placeIfTable, boolean silentVoice) {
		ServerLevel level = player.level();
		boolean placedInWorld = false;

		if (kind == RecipeKind.CRAFTING_TABLE && placeIfTable) {
			Direction facing = player.getDirection();
			BlockPos front = player.blockPosition().relative(facing, 2);
			for (int dy = 1; dy >= -1; dy--) {
				BlockPos candidate = front.above(dy);
				if ((level.getBlockState(candidate).isAir() || level.getBlockState(candidate).canBeReplaced())
					&& level.getBlockState(candidate.below()).isSolid()) {
					level.setBlock(candidate, Blocks.CRAFTING_TABLE.defaultBlockState(), Block.UPDATE_ALL);
					placedInWorld = true;
					if (totalOut > 1) {
						giveItemOrDrop(player, kind.outputItem, totalOut - 1);
					}
					break;
				}
			}
		}

		if (!placedInWorld) {
			giveItemOrDrop(player, kind.outputItem, totalOut);
		}
		if (fleetMonitor != null) {
			boolean muted = mutedPredicate != null && mutedPredicate.test(player);
			fleetMonitor.report(player, "artesano", "[Dron Artesano]", "COMPLETADO",
				kind.label, "Fabricó " + totalOut + "x " + kind.label, totalOut, false, brainClient, muted);
		}

		level.playSound(null, player.blockPosition(), SoundEvents.SMITHING_TABLE_USE, SoundSource.PLAYERS, 0.85f, 1.1f);
		level.sendParticles(ParticleTypes.HAPPY_VILLAGER, player.getX(), player.getY() + 1.3, player.getZ(), 8, 0.4, 0.3, 0.4, 0.04);
		level.sendParticles(ParticleTypes.ELECTRIC_SPARK, player.getX(), player.getY() + 1.3, player.getZ(), 6, 0.3, 0.3, 0.3, 0.02);

		String note = placedInWorld
			? "He fabricado y colocado una Mesa de crafteo delante de ti (pulsa LT para usarla)."
			: "He fabricado +" + totalOut + " " + kind.label + " y lo he puesto en tu inventario.";
		if (!silentVoice) {
			sendMsg(player, ChatFormatting.GREEN, note);
		}
		player.sendOverlayMessage(Component.literal("Dron Artesano: +" + totalOut + " " + kind.label).withStyle(ChatFormatting.GREEN));
	}

	private static RecipeKind resolveFromFreeText(String text) {
		boolean isIron = text.contains("hierro") || text.contains("iron");
		boolean isStone = text.contains("piedra") || text.contains("stone");
		if (text.contains("mesa")) {
			return RecipeKind.CRAFTING_TABLE;
		}
		if (text.contains("horno")) {
			return RecipeKind.FURNACE;
		}
		if (text.contains("cofre")) {
			return RecipeKind.CHEST;
		}
		if (text.contains("antorcha")) {
			return RecipeKind.TORCHES;
		}
		if (text.contains("cama")) {
			return RecipeKind.BED;
		}
		if (text.contains("tablon")) {
			return RecipeKind.PLANKS;
		}
		if (text.contains("palo")) {
			return RecipeKind.STICKS;
		}
		if (text.contains("pico")) {
			return isIron ? RecipeKind.IRON_PICKAXE : (isStone ? RecipeKind.STONE_PICKAXE : RecipeKind.WOODEN_PICKAXE);
		}
		if (text.contains("hacha")) {
			return isIron ? RecipeKind.IRON_AXE : (isStone ? RecipeKind.STONE_AXE : RecipeKind.WOODEN_AXE);
		}
		if (text.contains("pala")) {
			return isIron ? RecipeKind.IRON_SHOVEL : (isStone ? RecipeKind.STONE_SHOVEL : RecipeKind.WOODEN_SHOVEL);
		}
		if (text.contains("espada")) {
			return isIron ? RecipeKind.IRON_SWORD : (isStone ? RecipeKind.STONE_SWORD : RecipeKind.WOODEN_SWORD);
		}
		return null;
	}

	private static int countItem(Inventory inv, Item item) {
		int total = 0;
		for (int i = 0; i < inv.getContainerSize(); i++) {
			ItemStack stack = inv.getItem(i);
			if (!stack.isEmpty() && stack.is(item)) {
				total += stack.getCount();
			}
		}
		return total;
	}

	private static int countTag(Inventory inv, TagKey<Item> tag) {
		int total = 0;
		for (int i = 0; i < inv.getContainerSize(); i++) {
			ItemStack stack = inv.getItem(i);
			if (!stack.isEmpty() && stack.is(tag)) {
				total += stack.getCount();
			}
		}
		return total;
	}

	private static void consumeItem(Inventory inv, Item item, int amount) {
		int rem = amount;
		for (int i = 0; i < inv.getContainerSize() && rem > 0; i++) {
			ItemStack stack = inv.getItem(i);
			if (!stack.isEmpty() && stack.is(item)) {
				int take = Math.min(rem, stack.getCount());
				stack.shrink(take);
				rem -= take;
			}
		}
	}

	private static void consumeTag(Inventory inv, TagKey<Item> tag, int amount) {
		int rem = amount;
		for (int i = 0; i < inv.getContainerSize() && rem > 0; i++) {
			ItemStack stack = inv.getItem(i);
			if (!stack.isEmpty() && stack.is(tag)) {
				int take = Math.min(rem, stack.getCount());
				stack.shrink(take);
				rem -= take;
			}
		}
	}

	private static void giveItemOrDrop(ServerPlayer player, Item item, int count) {
		int rem = count;
		while (rem > 0) {
			int n = Math.min(64, rem);
			ItemStack stack = new ItemStack(item, n);
			if (!player.getInventory().add(stack)) {
				player.spawnAtLocation(player.level(), stack);
			}
			rem -= n;
		}
	}

	private static String normalize(String input) {
		String decomposed = Normalizer.normalize(input, Normalizer.Form.NFD);
		String stripped = decomposed.replaceAll("\\p{InCombiningDiacriticalMarks}+", "");
		return stripped.toLowerCase(Locale.ROOT).trim();
	}

	private static void sendMsg(ServerPlayer player, ChatFormatting color, String msg) {
		player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y.] ")
			.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
			.append(Component.literal(msg).withStyle(color)));
	}
}
