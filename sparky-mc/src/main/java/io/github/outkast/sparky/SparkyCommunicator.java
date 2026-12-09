package io.github.outkast.sparky;

import net.minecraft.ChatFormatting;
import net.minecraft.core.component.DataComponents;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.component.CustomData;

/**
 * Controller-friendly S.P.A.R.K.Y. Communicator item (Echo Shard with custom metadata).
 */
public final class SparkyCommunicator {
	private static final String TAG_KEY = "sparky_communicator";

	private SparkyCommunicator() {
	}

	/**
	 * Creates a fresh S.P.A.R.K.Y. Communicator item stack.
	 */
	public static ItemStack createStack() {
		ItemStack stack = new ItemStack(Items.ECHO_SHARD);
		stack.set(DataComponents.CUSTOM_NAME,
			Component.literal("Comunicador S.P.A.R.K.Y.").withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD));
		stack.set(DataComponents.ENCHANTMENT_GLINT_OVERRIDE, Boolean.TRUE);

		CompoundTag tag = new CompoundTag();
		tag.putBoolean(TAG_KEY, true);
		stack.set(DataComponents.CUSTOM_DATA, CustomData.of(tag));
		return stack;
	}

	/**
	 * Checks whether an item stack is the S.P.A.R.K.Y. Communicator.
	 */
	public static boolean isCommunicator(ItemStack stack) {
		if (stack.isEmpty() || !stack.is(Items.ECHO_SHARD)) {
			return false;
		}
		CustomData data = stack.get(DataComponents.CUSTOM_DATA);
		return data != null && data.copyTag().getBooleanOr(TAG_KEY, false);
	}

	/**
	 * Ensures the player has a S.P.A.R.K.Y. Communicator in their inventory.
	 */
	public static boolean ensureInInventory(ServerPlayer player) {
		Inventory inv = player.getInventory();
		if (inv.contains(SparkyCommunicator::isCommunicator)) {
			return false;
		}
		ItemStack communicator = createStack();
		if (!inv.add(communicator)) {
			player.spawnAtLocation(player.level(), communicator);
		}
		return true;
	}
}
