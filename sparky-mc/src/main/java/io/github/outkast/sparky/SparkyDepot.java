package io.github.outkast.sparky;

import com.google.gson.JsonObject;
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
import net.minecraft.world.Container;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.ChestBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.ChestType;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Shared Base Logistics Depot (Crafting Table + 4 Double Chests, expandable) used by all drones and builders.
 */
public final class SparkyDepot {
	public static final int DEPOT_COST_PLANKS = 64;
	public static final int EXPAND_DEPOT_COST_PLANKS = 32;
	private static final int MAX_DEPOT_CHESTS = 24;
	private static final long AUTO_DISCOVER_COOLDOWN_MS = 5000L;

	public record DepotLocation(ServerLevel level, BlockPos center, List<BlockPos> chestPositions) {
	}

	public record StorageStats(boolean configured, int chestCount, int usedSlots, int totalSlots, int freeSlots) {
	}

	private final Map<UUID, DepotLocation> depots = new ConcurrentHashMap<>();
	private final Map<UUID, Long> lastAutoDiscoverMs = new ConcurrentHashMap<>();

	/**
	 * Registers or updates the player's Logistics Depot after the Constructor Drone finishes building/expanding it.
	 */
	public void registerDepot(ServerPlayer player, BlockPos tablePos, List<BlockPos> knownChests) {
		ServerLevel level = player.level();
		List<BlockPos> scanned = scanChestsAroundTable(level, tablePos);
		List<BlockPos> merged = scanned.isEmpty() ? List.copyOf(knownChests) : scanned;
		this.depots.put(player.getUUID(), new DepotLocation(level, tablePos, merged));
	}

	/**
	 * Re-scans around the existing depot's Crafting Table to detect newly added or expanded chests.
	 */
	public void refreshDepotChests(ServerPlayer player) {
		DepotLocation loc = this.depots.get(player.getUUID());
		if (loc == null || loc.level() != player.level()) {
			return;
		}
		List<BlockPos> scanned = scanChestsAroundTable(loc.level(), loc.center());
		if (!scanned.isEmpty()) {
			this.depots.put(player.getUUID(), new DepotLocation(loc.level(), loc.center(), scanned));
		}
	}

	/**
	 * Fallback instantaneous depot setup (7x5 pad, Crafting Table, 4 Double Chests = 216 slots).
	 */
	public boolean setupDepot(ServerPlayer player, boolean demoMode, boolean silentVoice) {
		boolean free = demoMode || player.isCreative();
		if (!free) {
			int available = countPlankEquivalentIncludingDepot(player);
			if (available < DEPOT_COST_PLANKS) {
				if (!silentVoice) {
					sendMsg(player, ChatFormatting.GOLD,
						"Para montar la estación de 4 cofres dobles necesito " + DEPOT_COST_PLANKS + " tablones equivalentes (tienes " + available + ").");
					player.level().playSound(null, player.blockPosition(), SparkySounds.BUILD_NEED_RESOURCES, SoundSource.PLAYERS, 1.0f, 1.0f);
				}
				return false;
			}
			consumePlankEquivalentIncludingDepot(player, DEPOT_COST_PLANKS);
		}

		Direction facing = player.getDirection();
		Direction right = facing.getClockWise();
		ServerLevel level = player.level();
		BlockPos center = player.blockPosition().relative(facing, 4);

		BlockState air = Blocks.AIR.defaultBlockState();
		BlockState cobble = Blocks.COBBLESTONE.defaultBlockState();
		BlockState table = Blocks.CRAFTING_TABLE.defaultBlockState();
		Direction chestFacing = facing.getOpposite();
		BlockState chestRight = Blocks.CHEST.defaultBlockState()
			.setValue(ChestBlock.FACING, chestFacing)
			.setValue(ChestBlock.TYPE, ChestType.RIGHT);
		BlockState chestLeft = Blocks.CHEST.defaultBlockState()
			.setValue(ChestBlock.FACING, chestFacing)
			.setValue(ChestBlock.TYPE, ChestType.LEFT);
		BlockState torch = Blocks.TORCH.defaultBlockState();

		for (int dx = -3; dx <= 3; dx++) {
			for (int dz = -2; dz <= 2; dz++) {
				for (int depth = 1; depth <= 3; depth++) {
					BlockPos under = offset(center, right, facing, dx, -depth, dz);
					BlockState st = level.getBlockState(under);
					if (st.isAir() || st.canBeReplaced()) {
						level.setBlock(under, cobble, Block.UPDATE_ALL);
					} else {
						break;
					}
				}
				level.setBlock(offset(center, right, facing, dx, 0, dz), cobble, Block.UPDATE_ALL);
				for (int y = 1; y <= 3; y++) {
					level.setBlock(offset(center, right, facing, dx, y, dz), air, Block.UPDATE_ALL);
				}
			}
		}

		BlockPos tablePos = offset(center, right, facing, 0, 1, 0);
		level.setBlock(tablePos, table, Block.UPDATE_ALL);

		List<BlockPos> chestList = new ArrayList<>();
		int[][] pairs = new int[][] {{-3, 0}, {2, 0}, {-3, 2}, {2, 2}};
		for (int[] pair : pairs) {
			BlockPos rightHalf = offset(center, right, facing, pair[0], 1, pair[1]);
			BlockPos leftHalf = offset(center, right, facing, pair[0] + 1, 1, pair[1]);
			level.setBlock(rightHalf, chestRight, Block.UPDATE_ALL);
			level.setBlock(leftHalf, chestLeft, Block.UPDATE_ALL);
			chestList.add(rightHalf);
			chestList.add(leftHalf);
		}
		level.setBlock(offset(center, right, facing, -3, 1, -2), torch, Block.UPDATE_ALL);
		level.setBlock(offset(center, right, facing, 3, 1, -2), torch, Block.UPDATE_ALL);
		level.setBlock(offset(center, right, facing, 0, 1, 2), torch, Block.UPDATE_ALL);

		this.depots.put(player.getUUID(), new DepotLocation(level, tablePos, List.copyOf(chestList)));

		level.playSound(null, tablePos, SoundEvents.WOOD_PLACE, SoundSource.BLOCKS, 0.9f, 1.0f);
		level.sendParticles(ParticleTypes.HAPPY_VILLAGER, tablePos.getX() + 0.5, tablePos.getY() + 1.0, tablePos.getZ() + 0.5, 12, 0.8, 0.4, 0.8, 0.05);

		if (!silentVoice) {
			sendMsg(player, ChatFormatting.GREEN,
				"Estación de almacén (4 cofres dobles = 216 huecos) lista en (" + tablePos.getX() + ", " + tablePos.getY() + ", " + tablePos.getZ() + ").");
		}
		player.sendOverlayMessage(Component.literal("S.P.A.R.K.Y.: Almacén base listo (216 huecos)").withStyle(ChatFormatting.GREEN));
		return true;
	}

	/**
	 * Returns whether depot chests have free space (empty slot or partial stack) for the given item.
	 */
	public boolean hasSpaceForItem(ServerPlayer player, Item item) {
		refreshDepotChests(player);
		DepotLocation loc = getValidDepot(player);
		if (loc == null) {
			return false;
		}
		ItemStack sample = new ItemStack(item);
		for (BlockPos chestPos : loc.chestPositions()) {
			if (!(loc.level().getBlockEntity(chestPos) instanceof Container container)) {
				continue;
			}
			for (int i = 0; i < container.getContainerSize(); i++) {
				ItemStack slot = container.getItem(i);
				if (slot.isEmpty() || (ItemStack.isSameItemSameComponents(slot, sample) && slot.getCount() < slot.getMaxStackSize())) {
					return true;
				}
			}
		}
		return false;
	}

	/**
	 * Returns whether the player's 36 main inventory slots have room for the given item.
	 */
	public static boolean playerHasSpaceForItem(ServerPlayer player, Item item) {
		ItemStack sample = new ItemStack(item);
		var inv = player.getInventory();
		int mainSlots = Math.min(36, inv.getContainerSize());
		for (int i = 0; i < mainSlots; i++) {
			ItemStack slot = inv.getItem(i);
			if (slot.isEmpty() || (ItemStack.isSameItemSameComponents(slot, sample) && slot.getCount() < slot.getMaxStackSize())) {
				return true;
			}
		}
		return false;
	}

	/**
	 * Computes live chest count and used/total slot occupancy for the player's Base Depot.
	 */
	public StorageStats getStorageStats(ServerPlayer player) {
		refreshDepotChests(player);
		DepotLocation loc = getValidDepot(player);
		if (loc == null) {
			return new StorageStats(false, 0, 0, 0, 0);
		}
		int chests = 0;
		int used = 0;
		int total = 0;
		for (BlockPos chestPos : loc.chestPositions()) {
			if (!(loc.level().getBlockEntity(chestPos) instanceof Container container)) {
				continue;
			}
			chests++;
			int size = container.getContainerSize();
			total += size;
			for (int i = 0; i < size; i++) {
				if (!container.getItem(i).isEmpty()) {
					used++;
				}
			}
		}
		return new StorageStats(true, chests, used, total, Math.max(0, total - used));
	}

	/**
	 * Returns the registered drop-off position if the depot exists in the player's current world.
	 */
	public BlockPos getDepotDropoffPos(ServerPlayer player) {
		DepotLocation loc = getValidDepot(player);
		return loc != null ? loc.center() : null;
	}

	/**
	 * Inserts an ItemStack into registered depot chests, returning any leftover stack that didn't fit.
	 */
	public ItemStack depositToDepot(ServerPlayer player, ItemStack incoming) {
		if (incoming.isEmpty()) {
			return ItemStack.EMPTY;
		}
		DepotLocation loc = getValidDepot(player);
		if (loc == null) {
			return incoming;
		}
		ItemStack remaining = incoming.copy();

		for (BlockPos chestPos : loc.chestPositions()) {
			if (remaining.isEmpty()) {
				break;
			}
			if (!(loc.level().getBlockEntity(chestPos) instanceof Container container)) {
				continue;
			}
			// Pass 1: merge with matching partial stacks
			for (int i = 0; i < container.getContainerSize() && !remaining.isEmpty(); i++) {
				ItemStack slot = container.getItem(i);
				if (!slot.isEmpty() && ItemStack.isSameItemSameComponents(slot, remaining)) {
					int space = slot.getMaxStackSize() - slot.getCount();
					if (space > 0) {
						int add = Math.min(space, remaining.getCount());
						slot.grow(add);
						remaining.shrink(add);
						container.setChanged();
					}
				}
			}
			// Pass 2: fill empty slots
			for (int i = 0; i < container.getContainerSize() && !remaining.isEmpty(); i++) {
				ItemStack slot = container.getItem(i);
				if (slot.isEmpty()) {
					int add = Math.min(remaining.getMaxStackSize(), remaining.getCount());
					container.setItem(i, remaining.copyWithCount(add));
					remaining.shrink(add);
					container.setChanged();
				}
			}
		}

		return remaining;
	}

	/**
	 * Counts plank equivalents across both player inventory and registered depot chests.
	 */
	public int countPlankEquivalentIncludingDepot(ServerPlayer player) {
		int total = SparkyShelterBuilder.countPlankEquivalent(player.getInventory());
		DepotLocation loc = getValidDepot(player);
		if (loc == null) {
			return total;
		}
		for (BlockPos chestPos : loc.chestPositions()) {
			if (loc.level().getBlockEntity(chestPos) instanceof Container container) {
				total += countPlanksInContainer(container);
			}
		}
		return total;
	}

	/**
	 * Consumes plank equivalents from depot chests first, then player inventory, refunding exact change.
	 */
	public boolean consumePlankEquivalentIncludingDepot(ServerPlayer player, int required) {
		if (countPlankEquivalentIncludingDepot(player) < required) {
			return false;
		}
		int remaining = required;
		DepotLocation loc = getValidDepot(player);

		if (loc != null) {
			for (BlockPos chestPos : loc.chestPositions()) {
				if (remaining <= 0) {
					break;
				}
				if (loc.level().getBlockEntity(chestPos) instanceof Container container) {
					remaining = consumePlanksFromContainer(player, container, remaining, loc);
				}
			}
		}

		if (remaining > 0) {
			return SparkyShelterBuilder.consumePlankEquivalent(player, remaining);
		}
		return true;
	}

	/**
	 * Counts a specific item across player inventory and depot chests.
	 */
	public int countItemIncludingDepot(ServerPlayer player, Item item) {
		int total = 0;
		for (int i = 0; i < player.getInventory().getContainerSize(); i++) {
			ItemStack s = player.getInventory().getItem(i);
			if (!s.isEmpty() && s.is(item)) {
				total += s.getCount();
			}
		}
		DepotLocation loc = getValidDepot(player);
		if (loc != null) {
			for (BlockPos chestPos : loc.chestPositions()) {
				if (loc.level().getBlockEntity(chestPos) instanceof Container container) {
					for (int i = 0; i < container.getContainerSize(); i++) {
						ItemStack s = container.getItem(i);
						if (!s.isEmpty() && s.is(item)) {
							total += s.getCount();
						}
					}
				}
			}
		}
		return total;
	}

	/**
	 * Consumes a specific item from depot chests first, then player inventory.
	 */
	public void consumeItemIncludingDepot(ServerPlayer player, Item item, int count) {
		int rem = count;
		DepotLocation loc = getValidDepot(player);
		if (loc != null) {
			for (BlockPos chestPos : loc.chestPositions()) {
				if (rem <= 0) {
					break;
				}
				if (loc.level().getBlockEntity(chestPos) instanceof Container container) {
					for (int i = 0; i < container.getContainerSize() && rem > 0; i++) {
						ItemStack s = container.getItem(i);
						if (!s.isEmpty() && s.is(item)) {
							int take = Math.min(rem, s.getCount());
							s.shrink(take);
							rem -= take;
							container.setChanged();
						}
					}
				}
			}
		}
		for (int i = 0; i < player.getInventory().getContainerSize() && rem > 0; i++) {
			ItemStack s = player.getInventory().getItem(i);
			if (!s.isEmpty() && s.is(item)) {
				int take = Math.min(rem, s.getCount());
				s.shrink(take);
				rem -= take;
			}
		}
	}

	/**
	 * Builds a concise JSON summary of the Depot contents for Qwen 4 telemetry.
	 */
	public JsonObject buildDepotTelemetry(ServerPlayer player) {
		JsonObject obj = new JsonObject();
		DepotLocation loc = getValidDepot(player);
		if (loc == null) {
			obj.addProperty("configured", false);
			return obj;
		}
		obj.addProperty("configured", true);
		obj.addProperty("x", loc.center().getX());
		obj.addProperty("y", loc.center().getY());
		obj.addProperty("z", loc.center().getZ());

		int planks = 0;
		int cobble = 0;
		int coal = 0;
		int rawIron = 0;
		int wheat = 0;
		int seeds = 0;
		for (BlockPos chestPos : loc.chestPositions()) {
			if (!(loc.level().getBlockEntity(chestPos) instanceof Container container)) {
				continue;
			}
			planks += countPlanksInContainer(container);
			for (int i = 0; i < container.getContainerSize(); i++) {
				ItemStack s = container.getItem(i);
				if (s.isEmpty()) {
					continue;
				}
				if (s.is(Items.COBBLESTONE)) {
					cobble += s.getCount();
				} else if (s.is(ItemTags.COALS)) {
					coal += s.getCount();
				} else if (s.is(Items.RAW_IRON) || s.is(Items.IRON_INGOT)) {
					rawIron += s.getCount();
				} else if (s.is(Items.WHEAT) || s.is(Items.CARROT) || s.is(Items.POTATO) || s.is(Items.BEETROOT)) {
					wheat += s.getCount();
				} else if (s.is(Items.WHEAT_SEEDS) || s.is(Items.BEETROOT_SEEDS)) {
					seeds += s.getCount();
				}
			}
		}
		obj.addProperty("wood_planks", planks);
		obj.addProperty("cobble", cobble);
		obj.addProperty("coal", coal);
		obj.addProperty("iron", rawIron);
		obj.addProperty("wheat", wheat);
		obj.addProperty("seeds", seeds);
		StorageStats stats = getStorageStats(player);
		obj.addProperty("chest_count", stats.chestCount());
		obj.addProperty("used_slots", stats.usedSlots());
		obj.addProperty("total_slots", stats.totalSlots());
		obj.addProperty("free_slots", stats.freeSlots());
		return obj;
	}

	private DepotLocation getValidDepot(ServerPlayer player) {
		DepotLocation loc = this.depots.get(player.getUUID());
		if (loc == null || loc.level() != player.level()) {
			return tryAutoDiscoverDepot(player);
		}
		for (BlockPos chestPos : loc.chestPositions()) {
			if (loc.level().getBlockEntity(chestPos) instanceof Container) {
				return loc;
			}
		}
		this.depots.remove(player.getUUID());
		return tryAutoDiscoverDepot(player);
	}

	private DepotLocation tryAutoDiscoverDepot(ServerPlayer player) {
		UUID playerId = player.getUUID();
		long now = System.currentTimeMillis();
		Long last = this.lastAutoDiscoverMs.get(playerId);
		if (last != null && (now - last) < AUTO_DISCOVER_COOLDOWN_MS) {
			return null;
		}
		this.lastAutoDiscoverMs.put(playerId, now);

		ServerLevel level = player.level();
		BlockPos origin = player.blockPosition();
		BlockPos.MutableBlockPos tableCursor = new BlockPos.MutableBlockPos();
		BlockPos.MutableBlockPos chestCursor = new BlockPos.MutableBlockPos();

		BlockPos bestTable = null;
		List<BlockPos> bestChests = List.of();
		double bestDistSq = Double.MAX_VALUE;

		for (int dx = -32; dx <= 32; dx++) {
			for (int dz = -32; dz <= 32; dz++) {
				for (int dy = -6; dy <= 8; dy++) {
					tableCursor.set(origin.getX() + dx, origin.getY() + dy, origin.getZ() + dz);
					if (!level.isLoaded(tableCursor) || !level.getBlockState(tableCursor).is(Blocks.CRAFTING_TABLE)) {
						continue;
					}
					double distSq = tableCursor.distSqr(origin);
					if (distSq >= bestDistSq) {
						continue;
					}
					List<BlockPos> chests = scanChestsAroundTable(level, tableCursor);
					if (!chests.isEmpty()) {
						bestDistSq = distSq;
						bestTable = tableCursor.immutable();
						bestChests = chests;
					}
				}
			}
		}

		if (bestTable != null && !bestChests.isEmpty()) {
			DepotLocation discovered = new DepotLocation(level, bestTable, bestChests);
			this.depots.put(playerId, discovered);
			return discovered;
		}
		return null;
	}

	private static List<BlockPos> scanChestsAroundTable(ServerLevel level, BlockPos tablePos) {
		List<BlockPos> chests = new ArrayList<>();
		BlockPos.MutableBlockPos chestCursor = new BlockPos.MutableBlockPos();
		for (int cx = -6; cx <= 6 && chests.size() < MAX_DEPOT_CHESTS; cx++) {
			for (int cy = -1; cy <= 2 && chests.size() < MAX_DEPOT_CHESTS; cy++) {
				for (int cz = -6; cz <= 6 && chests.size() < MAX_DEPOT_CHESTS; cz++) {
					chestCursor.set(tablePos.getX() + cx, tablePos.getY() + cy, tablePos.getZ() + cz);
					if (level.isLoaded(chestCursor)
						&& level.getBlockState(chestCursor).is(Blocks.CHEST)
						&& level.getBlockEntity(chestCursor) instanceof Container) {
						chests.add(chestCursor.immutable());
					}
				}
			}
		}
		return List.copyOf(chests);
	}

	private static int countPlanksInContainer(Container container) {
		int total = 0;
		for (int i = 0; i < container.getContainerSize(); i++) {
			ItemStack s = container.getItem(i);
			if (s.isEmpty()) {
				continue;
			}
			if (s.is(ItemTags.PLANKS)) {
				total += s.getCount();
			} else if (s.is(ItemTags.LOGS)) {
				total += s.getCount() * 4;
			}
		}
		return total;
	}

	private int consumePlanksFromContainer(ServerPlayer player, Container container, int required, DepotLocation loc) {
		int remaining = required;
		for (int i = 0; i < container.getContainerSize() && remaining > 0; i++) {
			ItemStack s = container.getItem(i);
			if (!s.isEmpty() && s.is(ItemTags.PLANKS)) {
				int take = Math.min(remaining, s.getCount());
				s.shrink(take);
				remaining -= take;
				container.setChanged();
			}
		}
		for (int i = 0; i < container.getContainerSize() && remaining > 0; i++) {
			ItemStack s = container.getItem(i);
			if (!s.isEmpty() && s.is(ItemTags.LOGS)) {
				int logsNeeded = (remaining + 3) / 4;
				int takeLogs = Math.min(logsNeeded, s.getCount());
				s.shrink(takeLogs);
				container.setChanged();
				int provided = takeLogs * 4;
				if (provided >= remaining) {
					int change = provided - remaining;
					remaining = 0;
					if (change > 0) {
						ItemStack leftover = depositToDepot(player, new ItemStack(Items.OAK_PLANKS, change));
						if (!leftover.isEmpty() && !player.getInventory().add(leftover)) {
							player.spawnAtLocation(loc.level(), leftover);
						}
					}
				} else {
					remaining -= provided;
				}
			}
		}
		return remaining;
	}

	private static BlockPos offset(BlockPos origin, Direction right, Direction forward, int dx, int dy, int dz) {
		return origin.relative(right, dx).relative(forward, dz).above(dy);
	}

	private static void sendMsg(ServerPlayer player, ChatFormatting color, String msg) {
		player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y.] ")
			.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
			.append(Component.literal(msg).withStyle(color)));
	}
}
