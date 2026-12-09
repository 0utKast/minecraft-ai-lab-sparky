package io.github.outkast.sparky;

import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.ItemTags;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.animal.allay.Allay;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.item.DyeColor;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.BedBlock;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.ChestBlock;
import net.minecraft.world.level.block.DoorBlock;
import net.minecraft.world.level.block.FenceGateBlock;
import net.minecraft.world.level.block.FurnaceBlock;
import net.minecraft.world.level.block.LadderBlock;
import net.minecraft.world.level.block.StairBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BedPart;
import net.minecraft.world.level.block.state.properties.ChestType;
import net.minecraft.world.level.block.state.properties.DoubleBlockHalf;
import net.minecraft.world.level.block.state.properties.Half;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.Queue;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Consumer;
import java.util.function.Predicate;

/**
 * Physical [Dron Constructor] and parallel [Dron Terraformador] driving all structures,
 * expandable depots (4 double chests + expansions), 41x41 flattening, 11x9 Greenhouse, and 9x9 House + Furniture.
 */
public final class SparkyShelterBuilder {
	private static final String TAG_CONSTRUCTOR_PREFIX = "sparky_constructor_";
	private static final String TAG_TERRAFORMER_PREFIX = "sparky_terraformer_";
	public static final int REQUIRED_PLANKS = 24;
	public static final int REQUIRED_TOWER_PLANKS = 20;
	public static final int REQUIRED_BRIDGE_PLANKS = 12;
	public static final int REQUIRED_FARM_PLANKS = 16;
	public static final int REQUIRED_GREENHOUSE_PLANKS = 32;
	public static final int REQUIRED_STORAGE_PLANKS = 20;
	public static final int REQUIRED_HOUSE_PLANKS = 48;
	public static final int REQUIRED_FURNISH_LIVING_PLANKS = 12;
	public static final int REQUIRED_FURNISH_BEDROOM_PLANKS = 10;
	public static final int REQUIRED_FURNISH_WORKSHOP_PLANKS = 12;
	private static final int BLOCKS_PER_TICK = 3;

	public enum StructureKind {
		SHELTER("el refugio", "Refugio inicial", "Construyendo refugio...", REQUIRED_PLANKS, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 3),
		TOWER("la torre de vigilancia", "Torre de vigilancia", "Construyendo torre...", REQUIRED_TOWER_PLANKS, SparkySounds.TOWER_START, SparkySounds.TOWER_DONE, 3),
		BRIDGE("el puente", "Puente de madera", "Construyendo puente...", REQUIRED_BRIDGE_PLANKS, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 4),
		FARM("el huerto vallado", "Huerto vallado", "Preparando huerto...", REQUIRED_FARM_PLANKS, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 4),
		GREENHOUSE("el invernadero de cristal", "Invernadero de cristal 11x9", "Construyendo invernadero...", REQUIRED_GREENHOUSE_PLANKS, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 6),
		STORAGE("el taller con cofres y horno", "Taller de almacenamiento", "Montando taller...", REQUIRED_STORAGE_PLANKS, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 4),
		HOUSE("la vivienda principal", "Vivienda principal 9x9", "Construyendo vivienda...", REQUIRED_HOUSE_PLANKS, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 6),
		FURNISH_LIVING("el mobiliario del salón", "Salón amueblado", "Amueblando salón...", REQUIRED_FURNISH_LIVING_PLANKS, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 3),
		FURNISH_BEDROOM("el dormitorio", "Dormitorio equipado", "Amueblando dormitorio...", REQUIRED_FURNISH_BEDROOM_PLANKS, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 3),
		FURNISH_WORKSHOP("el taller interior", "Taller interior", "Instalando taller...", REQUIRED_FURNISH_WORKSHOP_PLANKS, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 3),
		SETUP_DEPOT("la estación de 4 cofres dobles", "Estación base (4 cofres dobles)", "Construyendo almacén...", SparkyDepot.DEPOT_COST_PLANKS, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 5),
		EXPAND_DEPOT("la ampliación de 2 cofres dobles", "Ampliación (+2 cofres dobles)", "Ampliando cofres...", SparkyDepot.EXPAND_DEPOT_COST_PLANKS, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 5),
		FLATTEN("el solar plano", "Solar aplanado", "Aplanando solar...", 0, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 14),
		FILL_CHASM("el relleno de simas y hundimientos", "Simas y hundimientos rellenados", "Rellenando simas...", 0, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 18),
		CUSTOM_MCP("la estructura arquitectónica MCP", "Estructura MCP", "Construyendo diseño MCP...", 0, SparkySounds.BUILD_START, SparkySounds.BUILD_DONE, 24);

		final String labelLower;
		final String labelTitle;
		final String hudText;
		final int costPlanks;
		final SoundEvent startSound;
		final SoundEvent doneSound;
		final int defaultSpeed;

		StructureKind(String labelLower, String labelTitle, String hudText, int costPlanks, SoundEvent startSound, SoundEvent doneSound, int defaultSpeed) {
			this.labelLower = labelLower;
			this.labelTitle = labelTitle;
			this.hudText = hudText;
			this.costPlanks = costPlanks;
			this.startSound = startSound;
			this.doneSound = doneSound;
			this.defaultSpeed = defaultSpeed;
		}
	}

	private static final long HOUSE_SCAN_COOLDOWN_MS = 5000L;

	private final Map<UUID, BuildJob> activeConstructorJobs = new ConcurrentHashMap<>();
	private final Map<UUID, BuildJob> activeTerraformerJobs = new ConcurrentHashMap<>();
	private final Map<UUID, UndoSnapshot> lastBuilds = new ConcurrentHashMap<>();
	private final Map<UUID, HouseAnchor> houseAnchors = new ConcurrentHashMap<>();
	private final Map<UUID, Long> lastHouseScanMs = new ConcurrentHashMap<>();
	private SparkyFleetMonitor fleetMonitor;
	private SparkyBrainClient brainClient;
	private Predicate<ServerPlayer> mutedPredicate;

	public void attachFleetContext(
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		Predicate<ServerPlayer> isMuted
	) {
		this.fleetMonitor = monitor;
		this.brainClient = brain;
		this.mutedPredicate = isMuted;
	}

	public static int countPlankEquivalent(Inventory inv) {
		int total = 0;
		for (int i = 0; i < inv.getContainerSize(); i++) {
			ItemStack stack = inv.getItem(i);
			if (stack.isEmpty()) {
				continue;
			}
			if (stack.is(ItemTags.PLANKS)) {
				total += stack.getCount();
			} else if (stack.is(ItemTags.LOGS)) {
				total += stack.getCount() * 4;
			}
		}
		return total;
	}

	public static boolean consumePlankEquivalent(ServerPlayer player, int required) {
		Inventory inv = player.getInventory();
		if (countPlankEquivalent(inv) < required) {
			return false;
		}
		int remaining = required;

		for (int i = 0; i < inv.getContainerSize() && remaining > 0; i++) {
			ItemStack stack = inv.getItem(i);
			if (!stack.isEmpty() && stack.is(ItemTags.PLANKS)) {
				int take = Math.min(remaining, stack.getCount());
				stack.shrink(take);
				remaining -= take;
			}
		}

		for (int i = 0; i < inv.getContainerSize() && remaining > 0; i++) {
			ItemStack stack = inv.getItem(i);
			if (!stack.isEmpty() && stack.is(ItemTags.LOGS)) {
				int logsNeeded = (remaining + 3) / 4;
				int takeLogs = Math.min(logsNeeded, stack.getCount());
				stack.shrink(takeLogs);
				int providedPlanks = takeLogs * 4;
				if (providedPlanks >= remaining) {
					int change = providedPlanks - remaining;
					remaining = 0;
					if (change > 0) {
						givePlanksOrDrop(player, change);
					}
				} else {
					remaining -= providedPlanks;
				}
			}
		}

		return remaining == 0;
	}

	public boolean hasActiveJob(UUID playerId) {
		return this.activeConstructorJobs.containsKey(playerId) || this.activeTerraformerJobs.containsKey(playerId);
	}

	public boolean hasActiveConstructorJob(UUID playerId) {
		return this.activeConstructorJobs.containsKey(playerId);
	}

	public boolean hasActiveTerraformerJob(UUID playerId) {
		return this.activeTerraformerJobs.containsKey(playerId);
	}

	public boolean hasHouseAnchor(ServerPlayer player) {
		return resolveHouseAnchor(player, false) != null;
	}

	private HouseAnchor resolveHouseAnchor(ServerPlayer player, boolean forceScan) {
		UUID playerId = player.getUUID();
		ServerLevel level = player.level();
		HouseAnchor existing = this.houseAnchors.get(playerId);
		if (existing != null && existing.level() == level
			&& isGrandHouseAt(level, existing.center(), existing.facing(), existing.right())) {
			return existing;
		}
		if (existing != null) {
			this.houseAnchors.remove(playerId);
		}

		long now = System.currentTimeMillis();
		Long lastScan = this.lastHouseScanMs.get(playerId);
		if (!forceScan && lastScan != null && (now - lastScan) < HOUSE_SCAN_COOLDOWN_MS) {
			return null;
		}
		this.lastHouseScanMs.put(playerId, now);

		BlockPos origin = player.blockPosition();
		BlockPos.MutableBlockPos cursor = new BlockPos.MutableBlockPos();
		HouseAnchor bestAnchor = null;
		double bestDistSq = Double.MAX_VALUE;

		for (int dx = -24; dx <= 24; dx++) {
			for (int dz = -24; dz <= 24; dz++) {
				for (int dy = -6; dy <= 8; dy++) {
					cursor.set(origin.getX() + dx, origin.getY() + dy, origin.getZ() + dz);
					if (!level.isLoaded(cursor)) {
						continue;
					}
					BlockState state = level.getBlockState(cursor);
					if (!state.is(Blocks.OAK_DOOR) || state.getValue(DoorBlock.HALF) != DoubleBlockHalf.LOWER) {
						continue;
					}
					Direction facing = state.getValue(DoorBlock.FACING);
					if (!facing.getAxis().isHorizontal()) {
						continue;
					}
					Direction right = facing.getClockWise();
					BlockPos candidateCenter = cursor.below(1).relative(facing, 4);
					double distSq = candidateCenter.distSqr(origin);
					if (distSq >= bestDistSq) {
						continue;
					}
					if (isGrandHouseAt(level, candidateCenter, facing, right)) {
						bestDistSq = distSq;
						bestAnchor = new HouseAnchor(level, candidateCenter, facing, right);
					}
				}
			}
		}

		if (bestAnchor != null) {
			this.houseAnchors.put(playerId, bestAnchor);
		}
		return bestAnchor;
	}

	private static boolean isGrandHouseAt(ServerLevel level, BlockPos center, Direction facing, Direction right) {
		BlockPos[] corners = new BlockPos[] {
			offset(center, right, facing, -4, 1, -4),
			offset(center, right, facing, 4, 1, -4),
			offset(center, right, facing, -4, 1, 4),
			offset(center, right, facing, 4, 1, 4)
		};
		for (BlockPos corner : corners) {
			if (!level.isLoaded(corner) || !level.getBlockState(corner).is(Blocks.OAK_LOG)) {
				return false;
			}
		}
		BlockPos chimney = offset(center, right, facing, -3, 2, 3);
		return level.isLoaded(chimney) && level.getBlockState(chimney).is(Blocks.STONE_BRICKS);
	}

	/**
	 * Returns the Survival plank cost for a given orchestrator build/furnish/depot action.
	 */
	public static int getPlankCostForAction(String action) {
		if (action == null) {
			return 0;
		}
		return switch (action) {
			case "setup_depot" -> SparkyDepot.DEPOT_COST_PLANKS;
			case "expand_depot" -> SparkyDepot.EXPAND_DEPOT_COST_PLANKS;
			case "build_shelter" -> REQUIRED_PLANKS;
			case "build_tower" -> REQUIRED_TOWER_PLANKS;
			case "build_bridge" -> REQUIRED_BRIDGE_PLANKS;
			case "build_farm" -> REQUIRED_FARM_PLANKS;
			case "build_greenhouse" -> REQUIRED_GREENHOUSE_PLANKS;
			case "build_storage" -> REQUIRED_STORAGE_PLANKS;
			case "build_house" -> REQUIRED_HOUSE_PLANKS;
			case "furnish_living" -> REQUIRED_FURNISH_LIVING_PLANKS;
			case "furnish_bedroom" -> REQUIRED_FURNISH_BEDROOM_PLANKS;
			case "furnish_workshop" -> REQUIRED_FURNISH_WORKSHOP_PLANKS;
			default -> 0;
		};
	}

	/**
	 * Estimates how many dirt or cobblestone blocks are missing to flatten the requested plot.
	 */
	public int estimateMissingFillForFlatten(ServerPlayer player, int requestedSize, boolean demoMode, SparkyDepot depot) {
		if (demoMode || player.isCreative()) {
			return 0;
		}
		int size = normalizePlotSize(requestedSize, 15);
		int radius = size / 2;
		Direction facing = player.getDirection();
		Direction right = facing.getClockWise();
		BlockPos center = computeTerraformCenter(player, facing, radius);
		FlattenPlan plan = buildFlattenQueue(player.level(), center, facing, right, radius);
		if (plan.queue.isEmpty()) {
			return 0;
		}
		int netDirtNeeded = (plan.fillCount > plan.excavatedCount)
			? Math.min(32, (plan.fillCount - plan.excavatedCount + 3) / 4)
			: 0;
		return computeMissingFill(player, depot, netDirtNeeded);
	}

	/**
	 * Estimates how many dirt or cobblestone blocks are missing to fill open chasms and sinkholes ahead.
	 */
	public int estimateMissingFillForChasm(ServerPlayer player, int requestedSize, boolean demoMode, SparkyDepot depot) {
		if (demoMode || player.isCreative()) {
			return 0;
		}
		int size = normalizePlotSize(requestedSize, 25);
		int radius = size / 2;
		Direction facing = player.getDirection();
		Direction right = facing.getClockWise();
		BlockPos center = computeTerraformCenter(player, facing, radius);
		FlattenPlan plan = buildFillChasmQueue(player.level(), center, facing, right, radius);
		if (plan.queue.isEmpty() || plan.fillCount <= 0) {
			return 0;
		}
		int netFillNeeded = Math.min(32, (plan.fillCount + 15) / 16);
		return computeMissingFill(player, depot, netFillNeeded);
	}

	private static int normalizePlotSize(int requestedSize, int defaultSize) {
		int rawSize = requestedSize > 0 ? Math.max(7, Math.min(41, requestedSize)) : defaultSize;
		return (rawSize % 2 == 0) ? Math.min(41, rawSize + 1) : rawSize;
	}

	private static BlockPos computeTerraformCenter(ServerPlayer player, Direction facing, int radius) {
		BlockPos ahead = player.blockPosition().relative(facing, radius + 1);
		return new BlockPos(ahead.getX(), player.blockPosition().getY() - 1, ahead.getZ());
	}

	private static int computeMissingFill(ServerPlayer player, SparkyDepot depot, int needed) {
		if (needed <= 0) {
			return 0;
		}
		int availDirt = depot != null
			? depot.countItemIncludingDepot(player, Items.DIRT)
			: countItem(player.getInventory(), Items.DIRT);
		int availCobble = depot != null
			? depot.countItemIncludingDepot(player, Items.COBBLESTONE)
			: countItem(player.getInventory(), Items.COBBLESTONE);
		return Math.max(0, needed - (availDirt + availCobble));
	}

	public boolean tryStartBuild(ServerPlayer player, boolean demoMode) {
		return tryStartShelter(player, demoMode, false, null);
	}

	public boolean tryStartShelter(ServerPlayer player, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		return startStructureBuild(player, demoMode, silentVoice, StructureKind.SHELTER, depot);
	}

	public boolean tryStartTower(ServerPlayer player, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		return startStructureBuild(player, demoMode, silentVoice, StructureKind.TOWER, depot);
	}

	public boolean tryStartBridge(ServerPlayer player, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		return startStructureBuild(player, demoMode, silentVoice, StructureKind.BRIDGE, depot);
	}

	public boolean tryStartFarm(ServerPlayer player, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		return startStructureBuild(player, demoMode, silentVoice, StructureKind.FARM, depot);
	}

	public boolean tryStartGreenhouse(ServerPlayer player, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		return startStructureBuild(player, demoMode, silentVoice, StructureKind.GREENHOUSE, depot);
	}

	public boolean tryStartStorage(ServerPlayer player, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		return startStructureBuild(player, demoMode, silentVoice, StructureKind.STORAGE, depot);
	}

	public boolean tryStartHouse(ServerPlayer player, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		return startStructureBuild(player, demoMode, silentVoice, StructureKind.HOUSE, depot);
	}

	public boolean tryStartFurnishLiving(ServerPlayer player, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		return startStructureBuild(player, demoMode, silentVoice, StructureKind.FURNISH_LIVING, depot);
	}

	public boolean tryStartFurnishBedroom(ServerPlayer player, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		return startStructureBuild(player, demoMode, silentVoice, StructureKind.FURNISH_BEDROOM, depot);
	}

	public boolean tryStartFurnishWorkshop(ServerPlayer player, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		return startStructureBuild(player, demoMode, silentVoice, StructureKind.FURNISH_WORKSHOP, depot);
	}

	public boolean tryStartSetupDepot(ServerPlayer player, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		boolean muted = this.mutedPredicate != null && this.mutedPredicate.test(player);
		return tryStartSetupDepot(player, demoMode, silentVoice, depot, this.fleetMonitor, this.brainClient, muted);
	}

	/**
	 * Deploys [Dron Constructor] to build the scalable Base Depot (Crafting Table + 4 Double Chests = 216 slots).
	 */
	public boolean tryStartSetupDepot(
		ServerPlayer player,
		boolean demoMode,
		boolean silentVoice,
		SparkyDepot depot,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		boolean muted
	) {
		UUID playerId = player.getUUID();
		if (this.activeConstructorJobs.containsKey(playerId)) {
			sendSparkyMsg(player, ChatFormatting.YELLOW, "El [Dron Constructor] ya está ejecutando una obra, espera unos segundos.");
			return false;
		}
		if (!checkAndConsumePlanks(player, demoMode, silentVoice, StructureKind.SETUP_DEPOT, depot)) {
			return false;
		}
		int spentPlanks = (demoMode || player.isCreative()) ? 0 : StructureKind.SETUP_DEPOT.costPlanks;

		ServerLevel level = player.level();
		Direction facing = player.getDirection();
		Direction right = facing.getClockWise();
		BlockPos center = player.blockPosition().relative(facing, 4);

		Queue<BlockPlacement> queue = new ArrayDeque<>();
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

		addFoundation(level, queue, center, facing, right, -3, 3, -2, 2, 3, cobble);
		for (int dx = -3; dx <= 3; dx++) {
			for (int dz = -2; dz <= 2; dz++) {
				for (int y = 1; y <= 3; y++) {
					queue.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), air, Block.UPDATE_ALL));
				}
				queue.add(new BlockPlacement(offset(center, right, facing, dx, 0, dz), cobble, Block.UPDATE_ALL));
			}
		}

		BlockPos tablePos = offset(center, right, facing, 0, 1, 0);
		queue.add(new BlockPlacement(tablePos, table, Block.UPDATE_ALL));

		List<BlockPos> chestList = new ArrayList<>();
		int[][] pairs = new int[][] {{-3, 0}, {2, 0}, {-3, 2}, {2, 2}};
		for (int[] pair : pairs) {
			BlockPos rightHalf = offset(center, right, facing, pair[0], 1, pair[1]);
			BlockPos leftHalf = offset(center, right, facing, pair[0] + 1, 1, pair[1]);
			queue.add(new BlockPlacement(rightHalf, chestRight, Block.UPDATE_ALL));
			queue.add(new BlockPlacement(leftHalf, chestLeft, Block.UPDATE_ALL));
			chestList.add(rightHalf);
			chestList.add(leftHalf);
		}
		queue.add(new BlockPlacement(offset(center, right, facing, -3, 1, -2), torch, Block.UPDATE_ALL));
		queue.add(new BlockPlacement(offset(center, right, facing, 3, 1, -2), torch, Block.UPDATE_ALL));
		queue.add(new BlockPlacement(offset(center, right, facing, 0, 1, 2), torch, Block.UPDATE_ALL));

		Allay drone = spawnBuildDrone(level, center.above(2), playerId, false);
		BuildJob job = new BuildJob(playerId, level, center, queue, silentVoice, StructureKind.SETUP_DEPOT, spentPlanks, StructureKind.SETUP_DEPOT.defaultSpeed, drone);
		job.depotTablePos = tablePos;
		job.depotChestPositions = List.copyOf(chestList);
		this.activeConstructorJobs.put(playerId, job);

		if (monitor != null) {
			monitor.report(player, "constructor", "[Dron Constructor]", "TRABAJANDO",
				"Montar almacén base (4 cofres dobles)", "Construyendo mesa y 4 cofres dobles", 0, false, brain, muted);
		}
		if (!silentVoice) {
			sendSparkyMsg(player, ChatFormatting.GREEN,
				"[Dron Constructor] desplegado: construyendo estación con mesa y 4 cofres dobles (216 huecos).");
			level.playSound(null, player.blockPosition(), StructureKind.SETUP_DEPOT.startSound, SoundSource.PLAYERS, 1.0f, 1.0f);
		}
		player.sendOverlayMessage(Component.literal("[Dron Constructor]: Construyendo almacén base...").withStyle(ChatFormatting.AQUA));
		return true;
	}

	public boolean tryStartExpandDepot(ServerPlayer player, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		boolean muted = this.mutedPredicate != null && this.mutedPredicate.test(player);
		return tryStartExpandDepot(player, demoMode, silentVoice, depot, this.fleetMonitor, this.brainClient, muted);
	}

	/**
	 * Deploys [Dron Constructor] to append +2 Double Chests (+108 slots) aligned to the existing Base Depot.
	 */
	public boolean tryStartExpandDepot(
		ServerPlayer player,
		boolean demoMode,
		boolean silentVoice,
		SparkyDepot depot,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		boolean muted
	) {
		UUID playerId = player.getUUID();
		if (this.activeConstructorJobs.containsKey(playerId)) {
			sendSparkyMsg(player, ChatFormatting.YELLOW, "El [Dron Constructor] ya está ejecutando una obra, espera unos segundos.");
			return false;
		}
		BlockPos tablePos = depot != null ? depot.getDepotDropoffPos(player) : null;
		if (tablePos == null) {
			if (!silentVoice) {
				sendSparkyMsg(player, ChatFormatting.GOLD,
					"No hay estación de cofres base cerca. Construye primero el almacén con 4 cofres dobles.");
			}
			return false;
		}
		if (!checkAndConsumePlanks(player, demoMode, silentVoice, StructureKind.EXPAND_DEPOT, depot)) {
			return false;
		}
		int spentPlanks = (demoMode || player.isCreative()) ? 0 : StructureKind.EXPAND_DEPOT.costPlanks;

		ServerLevel level = player.level();
		Direction chestFacing = detectDepotChestFacing(level, tablePos, player.getDirection().getOpposite());
		Direction facing = chestFacing.getOpposite();
		Direction right = facing.getClockWise();
		BlockPos baseFloor = tablePos.below(1);

		int chosenDz = 4;
		for (int dzCandidate : new int[] {4, 6, 8, -2, -4}) {
			if (isRowClearForChests(level, baseFloor, facing, right, dzCandidate)) {
				chosenDz = dzCandidate;
				break;
			}
		}

		Queue<BlockPlacement> queue = new ArrayDeque<>();
		BlockState air = Blocks.AIR.defaultBlockState();
		BlockState cobble = Blocks.COBBLESTONE.defaultBlockState();
		BlockState chestRight = Blocks.CHEST.defaultBlockState()
			.setValue(ChestBlock.FACING, chestFacing)
			.setValue(ChestBlock.TYPE, ChestType.RIGHT);
		BlockState chestLeft = Blocks.CHEST.defaultBlockState()
			.setValue(ChestBlock.FACING, chestFacing)
			.setValue(ChestBlock.TYPE, ChestType.LEFT);
		BlockState torch = Blocks.TORCH.defaultBlockState();

		for (int dx = -3; dx <= 3; dx++) {
			for (int dzOff = -1; dzOff <= 0; dzOff++) {
				int dz = chosenDz + dzOff;
				for (int depth = 1; depth <= 3; depth++) {
					BlockPos under = offset(baseFloor, right, facing, dx, -depth, dz);
					BlockState st = level.getBlockState(under);
					if (st.isAir() || st.canBeReplaced()) {
						queue.add(new BlockPlacement(under, cobble, Block.UPDATE_ALL));
					} else {
						break;
					}
				}
				queue.add(new BlockPlacement(offset(baseFloor, right, facing, dx, 0, dz), cobble, Block.UPDATE_ALL));
				for (int y = 1; y <= 3; y++) {
					BlockPos clearPos = offset(baseFloor, right, facing, dx, y, dz);
					BlockState cur = level.getBlockState(clearPos);
					if (!cur.is(Blocks.CHEST) && !cur.is(Blocks.CRAFTING_TABLE)) {
						queue.add(new BlockPlacement(clearPos, air, Block.UPDATE_ALL));
					}
				}
			}
		}

		List<BlockPos> newChests = new ArrayList<>();
		for (int pairX : new int[] {-3, 2}) {
			BlockPos rightHalf = offset(baseFloor, right, facing, pairX, 1, chosenDz);
			BlockPos leftHalf = offset(baseFloor, right, facing, pairX + 1, 1, chosenDz);
			queue.add(new BlockPlacement(rightHalf, chestRight, Block.UPDATE_ALL));
			queue.add(new BlockPlacement(leftHalf, chestLeft, Block.UPDATE_ALL));
			newChests.add(rightHalf);
			newChests.add(leftHalf);
		}
		queue.add(new BlockPlacement(offset(baseFloor, right, facing, -3, 1, chosenDz - 1), torch, Block.UPDATE_ALL));
		queue.add(new BlockPlacement(offset(baseFloor, right, facing, 3, 1, chosenDz - 1), torch, Block.UPDATE_ALL));

		Allay drone = spawnBuildDrone(level, tablePos.above(2), playerId, false);
		BuildJob job = new BuildJob(playerId, level, tablePos, queue, silentVoice, StructureKind.EXPAND_DEPOT, spentPlanks, StructureKind.EXPAND_DEPOT.defaultSpeed, drone);
		job.depotTablePos = tablePos;
		job.depotChestPositions = List.copyOf(newChests);
		this.activeConstructorJobs.put(playerId, job);

		if (monitor != null) {
			monitor.report(player, "constructor", "[Dron Constructor]", "TRABAJANDO",
				"Ampliar almacén (+2 cofres dobles)", "Colocando 2 cofres dobles extra", 0, false, brain, muted);
		}
		if (!silentVoice) {
			sendSparkyMsg(player, ChatFormatting.GREEN,
				"[Dron Constructor] ampliando la estación con +2 cofres dobles (+108 huecos).");
			level.playSound(null, player.blockPosition(), StructureKind.EXPAND_DEPOT.startSound, SoundSource.PLAYERS, 1.0f, 1.0f);
		}
		player.sendOverlayMessage(Component.literal("[Dron Constructor]: Ampliando cofres...").withStyle(ChatFormatting.AQUA));
		return true;
	}

	private static Direction detectDepotChestFacing(ServerLevel level, BlockPos tablePos, Direction fallback) {
		BlockPos.MutableBlockPos cursor = new BlockPos.MutableBlockPos();
		for (int cx = -4; cx <= 4; cx++) {
			for (int cy = -1; cy <= 1; cy++) {
				for (int cz = -4; cz <= 4; cz++) {
					cursor.set(tablePos.getX() + cx, tablePos.getY() + cy, tablePos.getZ() + cz);
					if (level.isLoaded(cursor)) {
						BlockState st = level.getBlockState(cursor);
						if (st.is(Blocks.CHEST) && st.hasProperty(ChestBlock.FACING)) {
							return st.getValue(ChestBlock.FACING);
						}
					}
				}
			}
		}
		return fallback;
	}

	private static boolean isRowClearForChests(ServerLevel level, BlockPos baseFloor, Direction facing, Direction right, int dz) {
		for (int pairX : new int[] {-3, -2, 2, 3}) {
			BlockPos p = offset(baseFloor, right, facing, pairX, 1, dz);
			if (!level.isLoaded(p)) {
				return false;
			}
			BlockState st = level.getBlockState(p);
			if (st.is(Blocks.CHEST) || st.is(Blocks.CRAFTING_TABLE)) {
				return false;
			}
		}
		return true;
	}

	private boolean checkAndConsumePlanks(
		ServerPlayer player,
		boolean demoMode,
		boolean silentVoice,
		StructureKind kind,
		SparkyDepot depot
	) {
		if (demoMode || player.isCreative()) {
			return true;
		}
		int available = depot != null
			? depot.countPlankEquivalentIncludingDepot(player)
			: countPlankEquivalent(player.getInventory());
		if (available < kind.costPlanks) {
			int missing = kind.costPlanks - available;
			String msg = "Faltan materiales para " + kind.labelLower + ": tienes " + available + "/" + kind.costPlanks
				+ " tablones equivalentes (faltan " + missing + "; 1 tronco = 4 tablones).";
			sendSparkyMsg(player, ChatFormatting.GOLD, msg);
			player.sendOverlayMessage(Component.literal("S.P.A.R.K.Y.: Madera " + available + "/" + kind.costPlanks + " tablones").withStyle(ChatFormatting.GOLD));
			if (!silentVoice) {
				player.level().playSound(null, player.blockPosition(), SparkySounds.BUILD_NEED_RESOURCES, SoundSource.PLAYERS, 1.0f, 1.0f);
			}
			return false;
		}
		if (depot != null) {
			depot.consumePlankEquivalentIncludingDepot(player, kind.costPlanks);
		} else {
			consumePlankEquivalent(player, kind.costPlanks);
		}
		return true;
	}

	/**
	 * Flattens a square building plot (7x7 up to 41x41) ahead of the player and fills chasms/water ponds.
	 */
	public boolean tryStartFlattenPlot(ServerPlayer player, int requestedSize, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		UUID playerId = player.getUUID();
		if (this.activeTerraformerJobs.containsKey(playerId)) {
			sendSparkyMsg(player, ChatFormatting.YELLOW, "El [Dron Terraformador] ya está trabajando en el terreno, espera unos segundos.");
			return false;
		}

		int size = normalizePlotSize(requestedSize, 15);
		int radius = size / 2;

		Direction facing = player.getDirection();
		Direction right = facing.getClockWise();
		BlockPos center = computeTerraformCenter(player, facing, radius);
		ServerLevel level = player.level();

		FlattenPlan plan = buildFlattenQueue(level, center, facing, right, radius);
		if (plan.queue.isEmpty()) {
			if (!silentVoice) {
				sendSparkyMsg(player, ChatFormatting.GREEN, "Ese solar de " + size + "x" + size + " ya está prácticamente plano.");
			}
			return true;
		}

		boolean free = demoMode || player.isCreative();
		int netDirtNeeded = (!free && plan.fillCount > plan.excavatedCount)
			? Math.min(32, (plan.fillCount - plan.excavatedCount + 3) / 4)
			: 0;
		if (!consumeTerrainFill(player, depot, netDirtNeeded, silentVoice, "huecos y agua de ese solar")) {
			return false;
		}

		int speed = Math.max(size > 21 ? 24 : 14, Math.min(80, plan.queue.size() / 60));
		Allay drone = spawnBuildDrone(level, center.above(2), playerId, true);
		this.activeTerraformerJobs.put(playerId,
			new BuildJob(playerId, level, center, plan.queue, silentVoice, StructureKind.FLATTEN, 0, speed, drone));
		if (this.fleetMonitor != null) {
			boolean muted = this.mutedPredicate != null && this.mutedPredicate.test(player);
			this.fleetMonitor.report(player, "terraformador", "[Dron Terraformador]", "TRABAJANDO",
				"Aplanar solar " + size + "x" + size, "Nivelando parcela " + size + "x" + size, 0, false, this.brainClient, muted);
		}
		if (!silentVoice) {
			sendSparkyMsg(player, ChatFormatting.GREEN,
				"[Dron Terraformador] desplegado: preparando solar plano de " + size + "x" + size + " delante de ti.");
			level.playSound(null, player.blockPosition(), SparkySounds.BUILD_START, SoundSource.PLAYERS, 0.9f, 1.0f);
		}
		player.sendOverlayMessage(Component.literal("[Dron Terraformador]: Aplanando " + size + "x" + size + "...").withStyle(ChatFormatting.GOLD));
		return true;
	}

	/**
	 * Seals deep chasms, ravines, and sinkholes (up to 32 blocks deep) ahead without cutting hills or trees.
	 */
	public boolean tryStartFillChasm(ServerPlayer player, int requestedSize, boolean demoMode, boolean silentVoice, SparkyDepot depot) {
		UUID playerId = player.getUUID();
		if (this.activeTerraformerJobs.containsKey(playerId)) {
			sendSparkyMsg(player, ChatFormatting.YELLOW, "El [Dron Terraformador] ya está trabajando en el terreno, espera unos segundos.");
			return false;
		}

		int size = normalizePlotSize(requestedSize, 25);
		int radius = size / 2;

		Direction facing = player.getDirection();
		Direction right = facing.getClockWise();
		BlockPos center = computeTerraformCenter(player, facing, radius);
		ServerLevel level = player.level();

		FlattenPlan plan = buildFillChasmQueue(level, center, facing, right, radius);
		if (plan.queue.isEmpty()) {
			if (!silentVoice) {
				sendSparkyMsg(player, ChatFormatting.GREEN, "No hay simas ni hundimientos abiertos en " + size + "x" + size + " delante de ti.");
			}
			return true;
		}

		boolean free = demoMode || player.isCreative();
		int netFillNeeded = (!free && plan.fillCount > 0)
			? Math.min(32, (plan.fillCount + 15) / 16)
			: 0;
		if (!consumeTerrainFill(player, depot, netFillNeeded, silentVoice, "esas simas y hundimientos")) {
			return false;
		}

		int speed = Math.max(size > 21 ? 24 : 16, Math.min(80, plan.queue.size() / 60));
		Allay drone = spawnBuildDrone(level, center.above(2), playerId, true);
		this.activeTerraformerJobs.put(playerId,
			new BuildJob(playerId, level, center, plan.queue, silentVoice, StructureKind.FILL_CHASM, 0, speed, drone));
		if (this.fleetMonitor != null) {
			boolean muted = this.mutedPredicate != null && this.mutedPredicate.test(player);
			this.fleetMonitor.report(player, "terraformador", "[Dron Terraformador]", "TRABAJANDO",
				"Rellenar simas " + size + "x" + size, "Sellando simas y hundimientos " + size + "x" + size, 0, false, this.brainClient, muted);
		}
		if (!silentVoice) {
			sendSparkyMsg(player, ChatFormatting.GREEN,
				"[Dron Terraformador] desplegado: rellenando simas y hundimientos en " + size + "x" + size + " delante de ti.");
			level.playSound(null, player.blockPosition(), SparkySounds.BUILD_START, SoundSource.PLAYERS, 0.9f, 1.0f);
		}
		player.sendOverlayMessage(Component.literal("[Dron Terraformador]: Rellenando simas " + size + "x" + size + "...").withStyle(ChatFormatting.GOLD));
		return true;
	}

	private static boolean consumeTerrainFill(
		ServerPlayer player,
		SparkyDepot depot,
		int needed,
		boolean silentVoice,
		String contextLabel
	) {
		if (needed <= 0) {
			return true;
		}
		int availDirt = depot != null
			? depot.countItemIncludingDepot(player, Items.DIRT)
			: countItem(player.getInventory(), Items.DIRT);
		int availCobble = depot != null
			? depot.countItemIncludingDepot(player, Items.COBBLESTONE)
			: countItem(player.getInventory(), Items.COBBLESTONE);
		int availFill = availDirt + availCobble;
		if (availFill < needed) {
			if (!silentVoice) {
				sendSparkyMsg(player, ChatFormatting.GOLD,
					"Para rellenar " + contextLabel + " necesito " + needed
					+ " bloques de tierra o adoquín (tienes " + availFill + "). Pídemelo en modo demo o recoge piedra.");
				player.level().playSound(null, player.blockPosition(), SparkySounds.BUILD_NEED_RESOURCES, SoundSource.PLAYERS, 1.0f, 1.0f);
			}
			return false;
		}
		int takeDirt = Math.min(needed, availDirt);
		if (takeDirt > 0) {
			if (depot != null) {
				depot.consumeItemIncludingDepot(player, Items.DIRT, takeDirt);
			} else {
				consumeItem(player.getInventory(), Items.DIRT, takeDirt);
			}
		}
		int remCobble = needed - takeDirt;
		if (remCobble > 0) {
			if (depot != null) {
				depot.consumeItemIncludingDepot(player, Items.COBBLESTONE, remCobble);
			} else {
				consumeItem(player.getInventory(), Items.COBBLESTONE, remCobble);
			}
		}
		return true;
	}

	public boolean lightArea(ServerPlayer player, boolean demoMode, boolean silentVoice) {
		ServerLevel level = player.level();
		BlockPos origin = player.blockPosition();
		boolean free = demoMode || player.isCreative();

		int torchesAvailable = free ? 4 : countItem(player.getInventory(), Items.TORCH);
		if (!free && torchesAvailable <= 0) {
			if (!silentVoice) {
				sendSparkyMsg(player, ChatFormatting.GOLD,
					"No llevas antorchas en el inventario para iluminar la zona (puedes pedirmelo en modo demo).");
				level.playSound(null, origin, SparkySounds.BUILD_NEED_RESOURCES, SoundSource.PLAYERS, 1.0f, 1.0f);
			}
			return false;
		}

		BlockPos[] offsets = new BlockPos[] {
			origin.north(4), origin.south(4), origin.east(4), origin.west(4)
		};
		int maxPlace = Math.min(4, torchesAvailable);
		int placed = 0;

		for (BlockPos col : offsets) {
			if (placed >= maxPlace) {
				break;
			}
			for (int dy = 2; dy >= -2; dy--) {
				BlockPos candidate = col.above(dy);
				BlockState at = level.getBlockState(candidate);
				BlockState below = level.getBlockState(candidate.below());
				if ((at.isAir() || at.canBeReplaced()) && below.isSolid()) {
					level.setBlock(candidate, Blocks.TORCH.defaultBlockState(), Block.UPDATE_ALL);
					level.sendParticles(ParticleTypes.ELECTRIC_SPARK,
						candidate.getX() + 0.5, candidate.getY() + 0.5, candidate.getZ() + 0.5,
						5, 0.15, 0.15, 0.15, 0.02);
					placed++;
					break;
				}
			}
		}

		if (placed > 0 && !free) {
			consumeItem(player.getInventory(), Items.TORCH, placed);
		}
		if (!silentVoice) {
			String msg = placed > 0
				? "Zona iluminada con " + placed + " antorchas alrededor de tu posición."
				: "No encontré suelo firme despejado alrededor para colocar antorchas.";
			sendSparkyMsg(player, placed > 0 ? ChatFormatting.GREEN : ChatFormatting.YELLOW, msg);
		}
		return placed > 0;
	}

	public boolean undoLastBuild(ServerPlayer player, boolean silentVoice) {
		UUID playerId = player.getUUID();
		if (hasActiveJob(playerId)) {
			sendSparkyMsg(player, ChatFormatting.YELLOW, "Espera a que terminen los drones de obra antes de deshacer.");
			return false;
		}
		UndoSnapshot snapshot = this.lastBuilds.remove(playerId);
		if (snapshot == null || snapshot.level != player.level()) {
			if (!silentVoice) {
				sendSparkyMsg(player, ChatFormatting.YELLOW, "No tengo ninguna construcción reciente tuya para deshacer en este mundo.");
			}
			return false;
		}

		for (int i = snapshot.originals.size() - 1; i >= 0; i--) {
			OriginalBlock orig = snapshot.originals.get(i);
			snapshot.level.setBlock(orig.pos(), orig.state(), Block.UPDATE_CLIENTS);
		}
		if (snapshot.refundedPlanks > 0) {
			givePlanksOrDrop(player, snapshot.refundedPlanks);
		}
		snapshot.level.playSound(null, player.blockPosition(), SoundEvents.WOOD_BREAK, SoundSource.BLOCKS, 0.8f, 0.9f);
		if (!silentVoice) {
			String refundNote = snapshot.refundedPlanks > 0
				? " y te he devuelto " + snapshot.refundedPlanks + " tablones de roble"
				: "";
			sendSparkyMsg(player, ChatFormatting.GREEN,
				"He deshecho " + snapshot.label + refundNote + ".");
		}
		player.sendOverlayMessage(Component.literal("S.P.A.R.K.Y.: Construcción deshecha").withStyle(ChatFormatting.YELLOW));
		return true;
	}

	/**
	 * Queues an arbitrary MCP-designed block placement list onto [Dron Constructor].
	 */
	public boolean tryStartCustomPlacements(
		ServerPlayer player,
		List<BlockPos> positions,
		List<BlockState> states,
		String label
	) {
		if (positions == null || states == null || positions.isEmpty() || positions.size() != states.size()) {
			return false;
		}
		UUID playerId = player.getUUID();
		if (this.activeConstructorJobs.containsKey(playerId)) {
			sendSparkyMsg(player, ChatFormatting.YELLOW, "El [Dron Constructor] ya está ejecutando una obra, espera unos segundos.");
			return false;
		}
		Queue<BlockPlacement> queue = new ArrayDeque<>(positions.size());
		long sumX = 0L;
		long sumY = 0L;
		long sumZ = 0L;
		for (int i = 0; i < positions.size(); i++) {
			BlockPos pos = positions.get(i);
			queue.add(new BlockPlacement(pos, states.get(i), Block.UPDATE_ALL));
			sumX += pos.getX();
			sumY += pos.getY();
			sumZ += pos.getZ();
		}
		BlockPos center = new BlockPos(
			(int) (sumX / positions.size()),
			(int) (sumY / positions.size()),
			(int) (sumZ / positions.size())
		);
		ServerLevel level = player.level();
		int speed = Math.max(24, Math.min(80, queue.size() / 40));
		Allay drone = spawnBuildDrone(level, center.above(2), playerId, false);
		this.activeConstructorJobs.put(playerId,
			new BuildJob(playerId, level, center, queue, true, StructureKind.CUSTOM_MCP, 0, speed, drone));
		String cleanLabel = (label != null && !label.isBlank()) ? label : StructureKind.CUSTOM_MCP.labelTitle;
		if (this.fleetMonitor != null) {
			boolean muted = this.mutedPredicate != null && this.mutedPredicate.test(player);
			this.fleetMonitor.report(player, "constructor", "[Dron Constructor]", "TRABAJANDO",
				cleanLabel, "Construyendo " + cleanLabel + " (" + positions.size() + " bloques)", 0, false, this.brainClient, muted);
		}
		sendSparkyMsg(player, ChatFormatting.GREEN,
			"[Dron Constructor] desplegado para obra MCP '" + cleanLabel + "' (" + positions.size() + " bloques).");
		player.sendOverlayMessage(Component.literal("[Dron Constructor]: " + cleanLabel).withStyle(ChatFormatting.AQUA));
		return true;
	}

	private boolean startStructureBuild(
		ServerPlayer player,
		boolean demoMode,
		boolean silentVoice,
		StructureKind kind,
		SparkyDepot depot
	) {
		if (kind == StructureKind.SETUP_DEPOT) {
			return tryStartSetupDepot(player, demoMode, silentVoice, depot);
		}
		if (kind == StructureKind.EXPAND_DEPOT) {
			return tryStartExpandDepot(player, demoMode, silentVoice, depot);
		}
		UUID playerId = player.getUUID();
		if (this.activeConstructorJobs.containsKey(playerId)) {
			sendSparkyMsg(player, ChatFormatting.YELLOW, "El [Dron Constructor] ya está levantando una construcción, espera unos segundos.");
			return false;
		}

		boolean freeBuild = demoMode || player.isCreative();
		if (!checkAndConsumePlanks(player, demoMode, silentVoice, kind, depot)) {
			return false;
		}
		int spentPlanks = freeBuild ? 0 : kind.costPlanks;

		ServerLevel level = player.level();
		Direction facing = player.getDirection();
		Direction right = facing.getClockWise();
		BlockPos center;

		if (kind == StructureKind.FURNISH_LIVING || kind == StructureKind.FURNISH_BEDROOM || kind == StructureKind.FURNISH_WORKSHOP) {
			HouseAnchor anchor = resolveHouseAnchor(player, true);
			if (anchor != null) {
				center = anchor.center();
				facing = anchor.facing();
				right = anchor.right();
			} else {
				center = player.blockPosition().relative(facing, 4);
			}
		} else {
			int forwardOffset = switch (kind) {
				case BRIDGE -> 7;
				case FARM -> 5;
				case GREENHOUSE -> 7;
				case HOUSE -> 8;
				default -> 4;
			};
			center = player.blockPosition().relative(facing, forwardOffset);
		}

		if (kind == StructureKind.HOUSE) {
			this.houseAnchors.put(playerId, new HouseAnchor(level, center, facing, right));
		}

		Queue<BlockPlacement> queue = switch (kind) {
			case SHELTER -> buildCabinQueue(level, center, facing, right);
			case TOWER -> buildTowerQueue(level, center, facing, right);
			case BRIDGE -> buildBridgeQueue(level, player.blockPosition().relative(facing, 2), facing, right);
			case FARM -> buildFarmQueue(level, center, facing, right);
			case GREENHOUSE -> buildGreenhouseQueue(level, center, facing, right);
			case STORAGE -> buildStorageQueue(level, center, facing, right);
			case HOUSE -> buildGrandHouseQueue(level, center, facing, right);
			case FURNISH_LIVING -> buildFurnishLivingQueue(center, facing, right);
			case FURNISH_BEDROOM -> buildFurnishBedroomQueue(center, facing, right);
			case FURNISH_WORKSHOP -> buildFurnishWorkshopQueue(center, facing, right);
			default -> buildFlattenQueue(level, center, facing, right, 7).queue;
		};

		Allay drone = spawnBuildDrone(level, center.above(2), playerId, false);
		this.activeConstructorJobs.put(playerId,
			new BuildJob(playerId, level, center, queue, silentVoice, kind, spentPlanks, kind.defaultSpeed, drone));
		if (this.fleetMonitor != null) {
			boolean muted = this.mutedPredicate != null && this.mutedPredicate.test(player);
			this.fleetMonitor.report(player, "constructor", "[Dron Constructor]", "TRABAJANDO",
				kind.labelTitle, "Construyendo " + kind.labelLower, 0, false, this.brainClient, muted);
		}

		if (!silentVoice) {
			String startMsg = freeBuild
				? "Modo demo activo: [Dron Constructor] desplegando " + kind.labelLower + " delante de ti."
				: "Materiales recibidos (" + kind.costPlanks + " tablones). [Dron Constructor] levantando " + kind.labelLower + ".";
			sendSparkyMsg(player, ChatFormatting.GREEN, startMsg);
			level.playSound(null, player.blockPosition(), kind.startSound, SoundSource.PLAYERS, 1.0f, 1.0f);
		}
		player.sendOverlayMessage(Component.literal("[Dron Constructor]: " + kind.hudText).withStyle(ChatFormatting.AQUA));
		return true;
	}

	public void tick(MinecraftServer server, Consumer<ServerPlayer> onComplete) {
		tick(server, onComplete, null, this.fleetMonitor, this.brainClient, this.mutedPredicate);
	}

	/**
	 * Ticks both [Dron Constructor] and [Dron Terraformador] in parallel.
	 */
	public void tick(
		MinecraftServer server,
		Consumer<ServerPlayer> onComplete,
		SparkyDepot depot,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		Predicate<ServerPlayer> isMuted
	) {
		tickJobMap(this.activeConstructorJobs, "constructor", "[Dron Constructor]", server, onComplete, depot, monitor, brain, isMuted);
		tickJobMap(this.activeTerraformerJobs, "terraformador", "[Dron Terraformador]", server, onComplete, depot, monitor, brain, isMuted);
	}

	private void tickJobMap(
		Map<UUID, BuildJob> map,
		String roleKey,
		String displayName,
		MinecraftServer server,
		Consumer<ServerPlayer> onComplete,
		SparkyDepot depot,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		Predicate<ServerPlayer> isMuted
	) {
		Iterator<Map.Entry<UUID, BuildJob>> it = map.entrySet().iterator();
		while (it.hasNext()) {
			BuildJob job = it.next().getValue();
			ServerPlayer player = server.getPlayerList().getPlayer(job.playerId);
			if (player == null || player.level() != job.level) {
				if (job.drone != null && !job.drone.isRemoved()) {
					job.drone.discard();
				}
				it.remove();
				continue;
			}

			BlockPlacement nextPreview = job.queue.peek();
			if (nextPreview != null && job.drone != null && !job.drone.isRemoved()) {
				Vec3 hoverDest = new Vec3(
					nextPreview.pos().getX() + 0.5,
					nextPreview.pos().getY() + 1.9,
					nextPreview.pos().getZ() + 0.5
				);
				moveDroneTowards(job.drone, hoverDest, 0.85);
			}

			for (int i = 0; i < job.blocksPerTick && !job.queue.isEmpty(); i++) {
				BlockPlacement step = job.queue.poll();
				job.originals.add(new OriginalBlock(step.pos(), job.level.getBlockState(step.pos())));
				job.level.setBlock(step.pos(), step.state(), step.flags());
				job.placedCount++;
				if (job.placedCount % 4 == 0 && !step.state().isAir()) {
					job.level.playSound(null, step.pos(),
						job.kind == StructureKind.FLATTEN ? SoundEvents.GRASS_PLACE : SoundEvents.WOOD_PLACE,
						SoundSource.BLOCKS, 0.4f, 1.05f);
					job.level.sendParticles(
						ParticleTypes.ELECTRIC_SPARK,
						step.pos().getX() + 0.5,
						step.pos().getY() + 0.5,
						step.pos().getZ() + 0.5,
						2,
						0.25,
						0.25,
						0.25,
						0.02
					);
				}
			}

			if (job.queue.isEmpty()) {
				if (job.drone != null && !job.drone.isRemoved()) {
					job.drone.discard();
				}
				it.remove();
				if (job.kind == StructureKind.SETUP_DEPOT && depot != null && job.depotTablePos != null) {
					depot.registerDepot(player, job.depotTablePos, job.depotChestPositions);
				} else if (job.kind == StructureKind.EXPAND_DEPOT && depot != null) {
					depot.refreshDepotChests(player);
				}
				this.lastBuilds.put(job.playerId, new UndoSnapshot(job.level, job.originals, job.spentPlanks, job.kind.labelLower));
				sendSparkyMsg(player, ChatFormatting.GOLD, displayName + ": " + job.kind.labelTitle + " completado.");
				player.sendOverlayMessage(Component.literal(displayName + ": " + job.kind.labelTitle + " listo").withStyle(ChatFormatting.GREEN));
				if (!job.silentVoice) {
					job.level.playSound(null, player.blockPosition(), job.kind.doneSound, SoundSource.PLAYERS, 1.0f, 1.0f);
				}
				if (monitor != null) {
					boolean muted = isMuted != null && isMuted.test(player);
					monitor.report(player, roleKey, displayName, "COMPLETADO",
						job.kind.labelTitle, job.kind.labelTitle + " terminado.", job.placedCount, true, brain, muted);
				}
				if ((job.kind == StructureKind.SHELTER || job.kind == StructureKind.HOUSE) && onComplete != null) {
					onComplete.accept(player);
				}
			}
		}
	}

	public BlockPos getActiveBuildCenter(UUID playerId) {
		BuildJob c = this.activeConstructorJobs.get(playerId);
		if (c != null) {
			return c.center;
		}
		BuildJob t = this.activeTerraformerJobs.get(playerId);
		return t != null ? t.center : null;
	}

	public void onPlayerDisconnect(ServerPlayer player) {
		UUID playerId = player.getUUID();
		BuildJob c = this.activeConstructorJobs.remove(playerId);
		if (c != null && c.drone != null && !c.drone.isRemoved()) {
			c.drone.discard();
		}
		BuildJob t = this.activeTerraformerJobs.remove(playerId);
		if (t != null && t.drone != null && !t.drone.isRemoved()) {
			t.drone.discard();
		}
	}

	public void clearAll() {
		for (BuildJob job : this.activeConstructorJobs.values()) {
			if (job.drone != null && !job.drone.isRemoved()) {
				job.drone.discard();
			}
		}
		for (BuildJob job : this.activeTerraformerJobs.values()) {
			if (job.drone != null && !job.drone.isRemoved()) {
				job.drone.discard();
			}
		}
		this.activeConstructorJobs.clear();
		this.activeTerraformerJobs.clear();
	}

	private static Allay spawnBuildDrone(ServerLevel level, BlockPos nearPos, UUID playerId, boolean terraformer) {
		String tag = (terraformer ? TAG_TERRAFORMER_PREFIX : TAG_CONSTRUCTOR_PREFIX) + playerId;
		List<Allay> stale = level.getEntitiesOfClass(
			Allay.class,
			new AABB(nearPos).inflate(128.0),
			entity -> entity.entityTags().contains(tag)
		);
		for (Allay old : stale) {
			old.discard();
		}

		Allay drone = EntityTypes.ALLAY.create(level, EntitySpawnReason.COMMAND);
		if (drone == null) {
			return null;
		}
		drone.setPermanentlyInvulnerable(true);
		drone.setNoAi(true);
		drone.setNoGravity(true);
		drone.setSilent(true);
		drone.setPersistenceRequired();
		String name = terraformer ? "[Dron Terraformador]" : "[Dron Constructor]";
		ChatFormatting color = terraformer ? ChatFormatting.GOLD : ChatFormatting.AQUA;
		drone.setCustomName(Component.literal(name).withStyle(color, ChatFormatting.BOLD));
		drone.setCustomNameVisible(true);
		drone.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(terraformer ? Items.IRON_SHOVEL : Items.OAK_PLANKS));
		drone.addTag(tag);
		drone.snapTo(nearPos.getX() + 0.5, nearPos.getY() + 0.5, nearPos.getZ() + 0.5, 0.0f, 0.0f);
		level.addFreshEntity(drone);
		return drone;
	}

	private static void moveDroneTowards(Allay drone, Vec3 dest, double speed) {
		Vec3 current = drone.position();
		Vec3 delta = dest.subtract(current);
		double dist = delta.length();
		if (dist <= speed || dist < 0.25) {
			drone.setPos(dest.x, dest.y, dest.z);
			return;
		}
		Vec3 next = current.add(delta.scale(speed / dist));
		float yaw = (float) Math.toDegrees(Math.atan2(delta.z, delta.x)) - 90.0f;
		drone.setPos(next.x, next.y, next.z);
		drone.setYRot(yaw);
		drone.setYHeadRot(yaw);
	}

	private static Queue<BlockPlacement> buildGrandHouseQueue(ServerLevel level, BlockPos center, Direction facing, Direction right) {
		Queue<BlockPlacement> q = new ArrayDeque<>();
		BlockState air = Blocks.AIR.defaultBlockState();
		BlockState stoneBricks = Blocks.STONE_BRICKS.defaultBlockState();
		BlockState planks = Blocks.OAK_PLANKS.defaultBlockState();
		BlockState log = Blocks.OAK_LOG.defaultBlockState();
		BlockState glass = Blocks.GLASS_PANE.defaultBlockState();
		BlockState fence = Blocks.OAK_FENCE.defaultBlockState();
		BlockState slab = Blocks.OAK_SLAB.defaultBlockState();
		BlockState lantern = Blocks.LANTERN.defaultBlockState();
		BlockState stairLeft = Blocks.SPRUCE_STAIRS.defaultBlockState()
			.setValue(StairBlock.FACING, right)
			.setValue(StairBlock.HALF, Half.BOTTOM);
		BlockState stairRight = Blocks.SPRUCE_STAIRS.defaultBlockState()
			.setValue(StairBlock.FACING, right.getOpposite())
			.setValue(StairBlock.HALF, Half.BOTTOM);

		// 1. Stone brick foundation under 9x11 footprint (porch + house)
		addFoundation(level, q, center, facing, right, -4, 4, -6, 4, 4, stoneBricks);

		// 2. Clear volume
		for (int y = 1; y <= 11; y++) {
			for (int dx = -5; dx <= 5; dx++) {
				for (int dz = -6; dz <= 5; dz++) {
					q.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), air, Block.UPDATE_ALL));
				}
			}
		}

		// 3. Floor (y = 0) and front entry step
		for (int dx = -4; dx <= 4; dx++) {
			for (int dz = -6; dz <= 4; dz++) {
				boolean isBorder = Math.abs(dx) == 4 || dz == 4 || dz == -4 || dz == -6;
				q.add(new BlockPlacement(offset(center, right, facing, dx, 0, dz), isBorder ? stoneBricks : planks, Block.UPDATE_ALL));
			}
		}
		q.add(new BlockPlacement(offset(center, right, facing, 0, 0, -7), stoneBricks, Block.UPDATE_ALL));

		// 4. Porch pillars & fence railings (dz = -6..-5)
		q.add(new BlockPlacement(offset(center, right, facing, -4, 1, -6), log, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -4, 2, -6), log, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -4, 3, -6), log, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -4, 4, -6), log, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 4, 1, -6), log, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 4, 2, -6), log, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 4, 3, -6), log, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 4, 4, -6), log, Block.UPDATE_ALL));
		for (int dx = -3; dx <= 3; dx++) {
			if (Math.abs(dx) <= 1) {
				continue;
			}
			q.add(new BlockPlacement(offset(center, right, facing, dx, 1, -6), fence, Block.UPDATE_ALL));
		}
		q.add(new BlockPlacement(offset(center, right, facing, -4, 1, -5), fence, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 4, 1, -5), fence, Block.UPDATE_ALL));

		// 5. Main house walls (y = 1..4, dx = -4..4, dz = -4..4)
		for (int y = 1; y <= 4; y++) {
			for (int dx = -4; dx <= 4; dx++) {
				for (int dz = -4; dz <= 4; dz++) {
					if (Math.abs(dx) != 4 && Math.abs(dz) != 4) {
						continue;
					}
					if (dx == 0 && dz == -4 && (y == 1 || y == 2)) {
						continue;
					}
					boolean isCorner = Math.abs(dx) == 4 && Math.abs(dz) == 4;
					boolean isSideWindow = Math.abs(dx) == 4 && Math.abs(dz) <= 1 && (y == 2 || y == 3);
					boolean isBackWindow = dz == 4 && Math.abs(dx) <= 1 && (y == 2 || y == 3);
					boolean isFrontWindow = dz == -4 && Math.abs(dx) == 2 && (y == 2 || y == 3);
					BlockState state = isCorner
						? log
						: (y == 1 && !isFrontWindow ? stoneBricks : ((isSideWindow || isBackWindow || isFrontWindow) ? glass : planks));
					q.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), state, Block.UPDATE_ALL));
				}
			}
		}

		// 6. Gable wall triangles at dz = -6 (porch facade), dz = -4 (house front), dz = +4 (back)
		for (int k = 0; k <= 4; k++) {
			int y = 5 + k;
			int maxAbsX = 4 - k;
			for (int dx = -maxAbsX; dx <= maxAbsX; dx++) {
				q.add(new BlockPlacement(offset(center, right, facing, dx, y, -4), planks, Block.UPDATE_ALL));
				q.add(new BlockPlacement(offset(center, right, facing, dx, y, 4), planks, Block.UPDATE_ALL));
				if (k == 0) {
					q.add(new BlockPlacement(offset(center, right, facing, dx, y, -6), planks, Block.UPDATE_ALL));
				}
			}
		}

		// 7. Pitched spruce-stair gable roof across dz = -6..5
		for (int dz = -6; dz <= 5; dz++) {
			for (int k = 0; k <= 4; k++) {
				int y = 5 + k;
				q.add(new BlockPlacement(offset(center, right, facing, -5 + k, y, dz), stairLeft, Block.UPDATE_ALL));
				q.add(new BlockPlacement(offset(center, right, facing, 5 - k, y, dz), stairRight, Block.UPDATE_ALL));
			}
			q.add(new BlockPlacement(offset(center, right, facing, 0, 10, dz), slab, Block.UPDATE_ALL));
		}

		// 8. Stone brick chimney on back-left corner (-3, y, +3)
		for (int y = 1; y <= 11; y++) {
			q.add(new BlockPlacement(offset(center, right, facing, -3, y, 3), stoneBricks, Block.UPDATE_ALL));
		}

		// 9. Door & warm lanterns (porch + interior)
		addDoor(q, offset(center, right, facing, 0, 1, -4), offset(center, right, facing, 0, 2, -4), facing);
		q.add(new BlockPlacement(offset(center, right, facing, -2, 2, -6), lantern, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 2, 2, -6), lantern, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -3, 1, -3), lantern, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 3, 1, -3), lantern, Block.UPDATE_ALL));
		return q;
	}

	private static Queue<BlockPlacement> buildFurnishLivingQueue(BlockPos center, Direction facing, Direction right) {
		Queue<BlockPlacement> q = new ArrayDeque<>();
		BlockState sofaSide = Blocks.SPRUCE_STAIRS.defaultBlockState().setValue(StairBlock.FACING, right.getOpposite()).setValue(StairBlock.HALF, Half.BOTTOM);
		BlockState sofaFront = Blocks.SPRUCE_STAIRS.defaultBlockState().setValue(StairBlock.FACING, facing).setValue(StairBlock.HALF, Half.BOTTOM);
		BlockState redCarpet = Blocks.CARPET.pick(DyeColor.RED).defaultBlockState();
		BlockState fence = Blocks.OAK_FENCE.defaultBlockState();
		BlockState pressurePlate = Blocks.OAK_PRESSURE_PLATE.defaultBlockState();
		BlockState bookshelf = Blocks.BOOKSHELF.defaultBlockState();
		BlockState lantern = Blocks.LANTERN.defaultBlockState();
		BlockState flowerPot = Blocks.FLOWER_POT.defaultBlockState();
		BlockState campfire = Blocks.CAMPFIRE.defaultBlockState();

		q.add(new BlockPlacement(offset(center, right, facing, -3, 1, 2), campfire, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -1, 1, 1), sofaSide, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -1, 1, 2), sofaSide, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -2, 1, 0), sofaFront, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -2, 1, 2), fence, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -2, 2, 2), pressurePlate, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -2, 1, 1), redCarpet, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -3, 1, 1), redCarpet, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -3, 1, -1), bookshelf, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -3, 2, -1), bookshelf, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -3, 3, -1), lantern, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -1, 2, 2), flowerPot, Block.UPDATE_ALL));
		return q;
	}

	private static Queue<BlockPlacement> buildFurnishBedroomQueue(BlockPos center, Direction facing, Direction right) {
		Queue<BlockPlacement> q = new ArrayDeque<>();
		Block bedBlock = Blocks.BED.pick(DyeColor.RED);
		BlockState bedFoot = bedBlock.defaultBlockState()
			.setValue(BedBlock.FACING, facing)
			.setValue(BedBlock.PART, BedPart.FOOT);
		BlockState bedHead = bedBlock.defaultBlockState()
			.setValue(BedBlock.FACING, facing)
			.setValue(BedBlock.PART, BedPart.HEAD);
		BlockState barrel = Blocks.BARREL.defaultBlockState();
		BlockState bookshelf = Blocks.BOOKSHELF.defaultBlockState();
		BlockState blueCarpet = Blocks.CARPET.pick(DyeColor.BLUE).defaultBlockState();
		BlockState lantern = Blocks.LANTERN.defaultBlockState();

		q.add(new BlockPlacement(offset(center, right, facing, 2, 1, 2), bedFoot, Block.UPDATE_CLIENTS));
		q.add(new BlockPlacement(offset(center, right, facing, 2, 1, 3), bedHead, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 3, 1, 3), barrel, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 3, 2, 3), lantern, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 1, 1, 3), bookshelf, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 1, 2, 3), bookshelf, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 2, 1, 1), blueCarpet, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 3, 1, 1), blueCarpet, Block.UPDATE_ALL));
		return q;
	}

	private static Queue<BlockPlacement> buildFurnishWorkshopQueue(BlockPos center, Direction facing, Direction right) {
		Queue<BlockPlacement> q = new ArrayDeque<>();
		Direction inward = right.getOpposite();
		BlockState chest = Blocks.CHEST.defaultBlockState().setValue(ChestBlock.FACING, inward);
		BlockState table = Blocks.CRAFTING_TABLE.defaultBlockState();
		BlockState furnace = Blocks.FURNACE.defaultBlockState().setValue(FurnaceBlock.FACING, inward);
		BlockState barrel = Blocks.BARREL.defaultBlockState();
		BlockState lantern = Blocks.LANTERN.defaultBlockState();

		q.add(new BlockPlacement(offset(center, right, facing, 3, 1, -2), chest, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 3, 1, -1), table, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 3, 1, 0), furnace, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 3, 2, -1), barrel, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 3, 2, 0), lantern, Block.UPDATE_ALL));
		return q;
	}

	private static Queue<BlockPlacement> buildCabinQueue(ServerLevel level, BlockPos center, Direction facing, Direction right) {
		Queue<BlockPlacement> q = new ArrayDeque<>();
		BlockState air = Blocks.AIR.defaultBlockState();
		BlockState cobble = Blocks.COBBLESTONE.defaultBlockState();
		BlockState planks = Blocks.OAK_PLANKS.defaultBlockState();
		BlockState log = Blocks.OAK_LOG.defaultBlockState();
		BlockState glass = Blocks.GLASS_PANE.defaultBlockState();
		BlockState table = Blocks.CRAFTING_TABLE.defaultBlockState();
		BlockState torch = Blocks.TORCH.defaultBlockState();

		addFoundation(level, q, center, facing, right, -2, 2, -2, 2, 4, cobble);

		for (int y = 1; y <= 5; y++) {
			for (int dx = -2; dx <= 2; dx++) {
				for (int dz = -2; dz <= 2; dz++) {
					q.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), air, Block.UPDATE_ALL));
				}
			}
		}
		for (int y = 1; y <= 3; y++) {
			for (int dz = -4; dz <= -3; dz++) {
				for (int dx = -1; dx <= 1; dx++) {
					q.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), air, Block.UPDATE_ALL));
				}
			}
		}

		for (int dx = -2; dx <= 2; dx++) {
			for (int dz = -2; dz <= 2; dz++) {
				boolean isCorner = Math.abs(dx) == 2 && Math.abs(dz) == 2;
				q.add(new BlockPlacement(offset(center, right, facing, dx, 0, dz), isCorner ? log : planks, Block.UPDATE_ALL));
			}
		}
		q.add(new BlockPlacement(offset(center, right, facing, 0, 0, -3), cobble, Block.UPDATE_ALL));

		for (int y = 1; y <= 3; y++) {
			for (int dx = -2; dx <= 2; dx++) {
				for (int dz = -2; dz <= 2; dz++) {
					if (Math.abs(dx) != 2 && Math.abs(dz) != 2) {
						continue;
					}
					if (dx == 0 && dz == -2 && (y == 1 || y == 2)) {
						continue;
					}
					boolean isCorner = Math.abs(dx) == 2 && Math.abs(dz) == 2;
					boolean isWindow = y == 2 && !isCorner && (
						(dx == 0 && dz == 2) || (dz == 0 && Math.abs(dx) == 2)
					);
					q.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), isCorner ? log : (isWindow ? glass : planks), Block.UPDATE_ALL));
				}
			}
		}

		for (int dx = -2; dx <= 2; dx++) {
			for (int dz = -2; dz <= 2; dz++) {
				q.add(new BlockPlacement(offset(center, right, facing, dx, 4, dz), planks, Block.UPDATE_ALL));
			}
		}
		for (int dx = -1; dx <= 1; dx++) {
			for (int dz = -1; dz <= 1; dz++) {
				q.add(new BlockPlacement(offset(center, right, facing, dx, 5, dz), planks, Block.UPDATE_ALL));
			}
		}

		addDoor(q, offset(center, right, facing, 0, 1, -2), offset(center, right, facing, 0, 2, -2), facing);
		q.add(new BlockPlacement(offset(center, right, facing, -1, 1, 1), table, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 1, 1, 1), torch, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -1, 1, -1), torch, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 1, 1, -3), torch, Block.UPDATE_ALL));
		return q;
	}

	private static Queue<BlockPlacement> buildTowerQueue(ServerLevel level, BlockPos center, Direction facing, Direction right) {
		Queue<BlockPlacement> q = new ArrayDeque<>();
		BlockState air = Blocks.AIR.defaultBlockState();
		BlockState cobble = Blocks.COBBLESTONE.defaultBlockState();
		BlockState planks = Blocks.OAK_PLANKS.defaultBlockState();
		BlockState log = Blocks.OAK_LOG.defaultBlockState();
		BlockState glass = Blocks.GLASS_PANE.defaultBlockState();
		BlockState fence = Blocks.OAK_FENCE.defaultBlockState();
		BlockState torch = Blocks.TORCH.defaultBlockState();
		BlockState ladder = Blocks.LADDER.defaultBlockState().setValue(LadderBlock.FACING, facing.getOpposite());

		addFoundation(level, q, center, facing, right, -1, 1, -1, 1, 4, cobble);

		for (int y = 1; y <= 11; y++) {
			int r = (y >= 7) ? 2 : 1;
			for (int dx = -r; dx <= r; dx++) {
				for (int dz = -r; dz <= r; dz++) {
					q.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), air, Block.UPDATE_ALL));
				}
			}
		}
		for (int y = 1; y <= 3; y++) {
			q.add(new BlockPlacement(offset(center, right, facing, 0, y, -2), air, Block.UPDATE_ALL));
		}

		for (int dx = -1; dx <= 1; dx++) {
			for (int dz = -1; dz <= 1; dz++) {
				q.add(new BlockPlacement(offset(center, right, facing, dx, 0, dz), cobble, Block.UPDATE_ALL));
			}
		}
		q.add(new BlockPlacement(offset(center, right, facing, 0, 0, -2), cobble, Block.UPDATE_ALL));

		for (int y = 1; y <= 6; y++) {
			for (int dx = -1; dx <= 1; dx++) {
				for (int dz = -1; dz <= 1; dz++) {
					if ((dx == 0 && dz == 0) || (dx == 0 && dz == -1 && (y == 1 || y == 2))) {
						continue;
					}
					boolean isCorner = Math.abs(dx) == 1 && Math.abs(dz) == 1;
					boolean isWindow = (y == 3 || y == 5) && Math.abs(dx) == 1 && dz == 0;
					q.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), isCorner ? log : (isWindow ? glass : planks), Block.UPDATE_ALL));
				}
			}
		}

		addDoor(q, offset(center, right, facing, 0, 1, -1), offset(center, right, facing, 0, 2, -1), facing);

		for (int dx = -2; dx <= 2; dx++) {
			for (int dz = -2; dz <= 2; dz++) {
				if (dx == 0 && dz == 0) {
					continue;
				}
				boolean isOuterCorner = Math.abs(dx) == 2 && Math.abs(dz) == 2;
				q.add(new BlockPlacement(offset(center, right, facing, dx, 7, dz), isOuterCorner ? log : planks, Block.UPDATE_ALL));
			}
		}

		for (int y = 1; y <= 7; y++) {
			q.add(new BlockPlacement(offset(center, right, facing, 0, y, 0), ladder, Block.UPDATE_ALL));
		}

		for (int dx = -2; dx <= 2; dx++) {
			for (int dz = -2; dz <= 2; dz++) {
				if (Math.abs(dx) != 2 && Math.abs(dz) != 2) {
					continue;
				}
				q.add(new BlockPlacement(offset(center, right, facing, dx, 8, dz), fence, Block.UPDATE_ALL));
				if (Math.abs(dx) == 2 && Math.abs(dz) == 2) {
					q.add(new BlockPlacement(offset(center, right, facing, dx, 9, dz), fence, Block.UPDATE_ALL));
					q.add(new BlockPlacement(offset(center, right, facing, dx, 10, dz), fence, Block.UPDATE_ALL));
				}
			}
		}
		for (int dx = -2; dx <= 2; dx++) {
			for (int dz = -2; dz <= 2; dz++) {
				q.add(new BlockPlacement(offset(center, right, facing, dx, 11, dz), planks, Block.UPDATE_ALL));
			}
		}

		q.add(new BlockPlacement(offset(center, right, facing, 1, 1, -2), torch, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -1, 8, -1), torch, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 1, 8, 1), torch, Block.UPDATE_ALL));
		return q;
	}

	private static Queue<BlockPlacement> buildBridgeQueue(ServerLevel level, BlockPos start, Direction facing, Direction right) {
		Queue<BlockPlacement> q = new ArrayDeque<>();
		BlockState air = Blocks.AIR.defaultBlockState();
		BlockState cobble = Blocks.COBBLESTONE.defaultBlockState();
		BlockState planks = Blocks.OAK_PLANKS.defaultBlockState();
		BlockState log = Blocks.OAK_LOG.defaultBlockState();
		BlockState fence = Blocks.OAK_FENCE.defaultBlockState();
		BlockState torch = Blocks.TORCH.defaultBlockState();

		for (int dz : new int[] {0, 11}) {
			for (int dx = -1; dx <= 1; dx++) {
				for (int depth = 1; depth <= 6; depth++) {
					BlockPos p = offset(start, right, facing, dx, -depth, dz);
					BlockState existing = level.getBlockState(p);
					if (existing.isAir() || existing.canBeReplaced()) {
						q.add(new BlockPlacement(p, cobble, Block.UPDATE_ALL));
					} else {
						break;
					}
				}
			}
		}

		for (int dz = 0; dz < 12; dz++) {
			for (int dx = -1; dx <= 1; dx++) {
				for (int y = 1; y <= 3; y++) {
					q.add(new BlockPlacement(offset(start, right, facing, dx, y, dz), air, Block.UPDATE_ALL));
				}
				boolean isEdge = (dz == 0 || dz == 11) && Math.abs(dx) == 1;
				q.add(new BlockPlacement(offset(start, right, facing, dx, 0, dz), isEdge ? log : planks, Block.UPDATE_ALL));
			}
			q.add(new BlockPlacement(offset(start, right, facing, -1, 1, dz), fence, Block.UPDATE_ALL));
			q.add(new BlockPlacement(offset(start, right, facing, 1, 1, dz), fence, Block.UPDATE_ALL));
			if (dz == 1 || dz == 5 || dz == 10) {
				q.add(new BlockPlacement(offset(start, right, facing, -1, 2, dz), torch, Block.UPDATE_ALL));
				q.add(new BlockPlacement(offset(start, right, facing, 1, 2, dz), torch, Block.UPDATE_ALL));
			}
		}
		return q;
	}

	private static Queue<BlockPlacement> buildFarmQueue(ServerLevel level, BlockPos center, Direction facing, Direction right) {
		Queue<BlockPlacement> q = new ArrayDeque<>();
		BlockState air = Blocks.AIR.defaultBlockState();
		BlockState cobble = Blocks.COBBLESTONE.defaultBlockState();
		BlockState dirt = Blocks.DIRT.defaultBlockState();
		BlockState farmland = Blocks.FARMLAND.defaultBlockState();
		BlockState water = Blocks.WATER.defaultBlockState();
		BlockState fence = Blocks.OAK_FENCE.defaultBlockState();
		BlockState gate = Blocks.OAK_FENCE_GATE.defaultBlockState().setValue(FenceGateBlock.FACING, facing);
		BlockState log = Blocks.OAK_LOG.defaultBlockState();
		BlockState torch = Blocks.TORCH.defaultBlockState();

		addFoundation(level, q, center, facing, right, -3, 3, -3, 3, 4, cobble);

		for (int y = 1; y <= 3; y++) {
			for (int dx = -3; dx <= 3; dx++) {
				for (int dz = -3; dz <= 3; dz++) {
					q.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), air, Block.UPDATE_ALL));
				}
			}
		}

		q.add(new BlockPlacement(offset(center, right, facing, 0, -1, 0), cobble, Block.UPDATE_ALL));
		for (int dx = -3; dx <= 3; dx++) {
			for (int dz = -3; dz <= 3; dz++) {
				boolean onPerimeter = Math.abs(dx) == 3 || Math.abs(dz) == 3;
				if (dx == 0 && dz == 0) {
					q.add(new BlockPlacement(offset(center, right, facing, 0, 0, 0), water, Block.UPDATE_ALL));
				} else if (onPerimeter) {
					boolean isCorner = Math.abs(dx) == 3 && Math.abs(dz) == 3;
					q.add(new BlockPlacement(offset(center, right, facing, dx, 0, dz), isCorner ? log : dirt, Block.UPDATE_ALL));
					if (dx == 0 && dz == -3) {
						q.add(new BlockPlacement(offset(center, right, facing, dx, 1, dz), gate, Block.UPDATE_ALL));
					} else {
						q.add(new BlockPlacement(offset(center, right, facing, dx, 1, dz), fence, Block.UPDATE_ALL));
					}
					if (isCorner) {
						q.add(new BlockPlacement(offset(center, right, facing, dx, 2, dz), torch, Block.UPDATE_ALL));
					}
				} else {
					q.add(new BlockPlacement(offset(center, right, facing, dx, 0, dz), farmland, Block.UPDATE_ALL));
				}
			}
		}
		return q;
	}

	private static Queue<BlockPlacement> buildGreenhouseQueue(ServerLevel level, BlockPos center, Direction facing, Direction right) {
		Queue<BlockPlacement> q = new ArrayDeque<>();
		BlockState air = Blocks.AIR.defaultBlockState();
		BlockState stoneBricks = Blocks.STONE_BRICKS.defaultBlockState();
		BlockState planks = Blocks.OAK_PLANKS.defaultBlockState();
		BlockState log = Blocks.OAK_LOG.defaultBlockState();
		BlockState slab = Blocks.OAK_SLAB.defaultBlockState();
		BlockState glass = Blocks.GLASS.defaultBlockState();
		BlockState farmland = Blocks.FARMLAND.defaultBlockState();
		BlockState water = Blocks.WATER.defaultBlockState();
		BlockState fence = Blocks.OAK_FENCE.defaultBlockState();
		BlockState lantern = Blocks.LANTERN.defaultBlockState();
		BlockState composter = Blocks.COMPOSTER.defaultBlockState();

		addFoundation(level, q, center, facing, right, -5, 5, -4, 4, 4, stoneBricks);

		for (int y = 1; y <= 6; y++) {
			for (int dx = -5; dx <= 5; dx++) {
				for (int dz = -4; dz <= 4; dz++) {
					q.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), air, Block.UPDATE_ALL));
				}
			}
		}

		// Floor (y = 0): perimeter stone bricks/logs, central stone aisle, 2 hydrated farmland beds (54 tiles)
		q.add(new BlockPlacement(offset(center, right, facing, -2, -1, 0), stoneBricks, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 2, -1, 0), stoneBricks, Block.UPDATE_ALL));
		for (int dx = -5; dx <= 5; dx++) {
			for (int dz = -4; dz <= 4; dz++) {
				boolean isCorner = Math.abs(dx) == 5 && Math.abs(dz) == 4;
				boolean isPerimeter = Math.abs(dx) == 5 || Math.abs(dz) == 4;
				BlockState floorBlock;
				if (isCorner) {
					floorBlock = log;
				} else if (isPerimeter || dx == 0) {
					floorBlock = stoneBricks;
				} else if ((dx == -2 || dx == 2) && dz == 0) {
					floorBlock = water;
				} else {
					floorBlock = farmland;
				}
				q.add(new BlockPlacement(offset(center, right, facing, dx, 0, dz), floorBlock, Block.UPDATE_ALL));
			}
		}
		q.add(new BlockPlacement(offset(center, right, facing, 0, 0, -5), stoneBricks, Block.UPDATE_ALL));

		// Glazed walls (y = 1..4)
		for (int y = 1; y <= 4; y++) {
			for (int dx = -5; dx <= 5; dx++) {
				for (int dz = -4; dz <= 4; dz++) {
					if (Math.abs(dx) != 5 && Math.abs(dz) != 4) {
						continue;
					}
					if (dx == 0 && dz == -4 && (y == 1 || y == 2)) {
						continue;
					}
					boolean isCorner = Math.abs(dx) == 5 && Math.abs(dz) == 4;
					BlockState wallState = isCorner
						? log
						: (y == 1 ? stoneBricks : (y == 4 ? planks : glass));
					q.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), wallState, Block.UPDATE_ALL));
				}
			}
		}

		// Glass skylight roof + oak slab rim (y = 5)
		for (int dx = -5; dx <= 5; dx++) {
			for (int dz = -4; dz <= 4; dz++) {
				boolean isRim = Math.abs(dx) == 5 || Math.abs(dz) == 4;
				q.add(new BlockPlacement(offset(center, right, facing, dx, 5, dz), isRim ? slab : glass, Block.UPDATE_ALL));
			}
		}

		// Door + composter + lamp posts over water sources
		addDoor(q, offset(center, right, facing, 0, 1, -4), offset(center, right, facing, 0, 2, -4), facing);
		q.add(new BlockPlacement(offset(center, right, facing, 0, 1, 3), composter, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 0, 2, 3), lantern, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -2, 1, 0), fence, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -2, 2, 0), lantern, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 2, 1, 0), fence, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 2, 2, 0), lantern, Block.UPDATE_ALL));
		return q;
	}

	private static Queue<BlockPlacement> buildStorageQueue(ServerLevel level, BlockPos center, Direction facing, Direction right) {
		Queue<BlockPlacement> q = new ArrayDeque<>();
		BlockState air = Blocks.AIR.defaultBlockState();
		BlockState cobble = Blocks.COBBLESTONE.defaultBlockState();
		BlockState planks = Blocks.OAK_PLANKS.defaultBlockState();
		BlockState log = Blocks.OAK_LOG.defaultBlockState();
		BlockState table = Blocks.CRAFTING_TABLE.defaultBlockState();
		BlockState furnace = Blocks.FURNACE.defaultBlockState().setValue(FurnaceBlock.FACING, facing.getOpposite());
		BlockState chest = Blocks.CHEST.defaultBlockState().setValue(ChestBlock.FACING, facing.getOpposite());
		BlockState torch = Blocks.TORCH.defaultBlockState();

		addFoundation(level, q, center, facing, right, -2, 2, -1, 2, 4, cobble);

		for (int y = 1; y <= 4; y++) {
			for (int dx = -2; dx <= 2; dx++) {
				for (int dz = -1; dz <= 2; dz++) {
					q.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), air, Block.UPDATE_ALL));
				}
			}
		}

		for (int dx = -2; dx <= 2; dx++) {
			for (int dz = -1; dz <= 2; dz++) {
				boolean isCorner = (dx == -2 || dx == 2) && (dz == -1 || dz == 2);
				q.add(new BlockPlacement(offset(center, right, facing, dx, 0, dz), isCorner ? log : cobble, Block.UPDATE_ALL));
				if (isCorner) {
					for (int y = 1; y <= 3; y++) {
						q.add(new BlockPlacement(offset(center, right, facing, dx, y, dz), log, Block.UPDATE_ALL));
					}
				}
				q.add(new BlockPlacement(offset(center, right, facing, dx, 4, dz), planks, Block.UPDATE_ALL));
			}
		}

		for (int dx = -1; dx <= 1; dx++) {
			for (int y = 1; y <= 3; y++) {
				q.add(new BlockPlacement(offset(center, right, facing, dx, y, 2), planks, Block.UPDATE_ALL));
			}
		}

		q.add(new BlockPlacement(offset(center, right, facing, -1, 1, 1), table, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 0, 1, 1), furnace, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 1, 1, 1), chest, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 1, 2, 1), chest, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, -1, 1, 0), torch, Block.UPDATE_ALL));
		q.add(new BlockPlacement(offset(center, right, facing, 1, 1, 0), torch, Block.UPDATE_ALL));
		return q;
	}

	private static FlattenPlan buildFlattenQueue(ServerLevel level, BlockPos center, Direction facing, Direction right, int radius) {
		Queue<BlockPlacement> q = new ArrayDeque<>();
		BlockState air = Blocks.AIR.defaultBlockState();
		BlockState grass = Blocks.GRASS_BLOCK.defaultBlockState();
		BlockState dirt = Blocks.DIRT.defaultBlockState();
		BlockState stone = Blocks.STONE.defaultBlockState();
		int excavated = 0;
		int filled = 0;

		for (int dx = -radius; dx <= radius; dx++) {
			for (int dz = -radius; dz <= radius; dz++) {
				for (int dy = 16; dy >= 1; dy--) {
					BlockPos p = offset(center, right, facing, dx, dy, dz);
					BlockState st = level.getBlockState(p);
					if (!st.isAir() && !isProtectedPlayerBlock(st)) {
						q.add(new BlockPlacement(p, air, Block.UPDATE_ALL));
						if (st.isSolid()) {
							excavated++;
						}
					}
				}

				List<Integer> fillableDepths = new ArrayList<>();
				for (int depth = 1; depth <= 24; depth++) {
					BlockPos under = offset(center, right, facing, dx, -depth, dz);
					if (under.getY() < level.getMinY()) {
						break;
					}
					BlockState underState = level.getBlockState(under);
					if (isFillableVoid(underState)) {
						fillableDepths.add(depth);
					} else {
						break;
					}
				}
				for (int i = fillableDepths.size() - 1; i >= 0; i--) {
					int depth = fillableDepths.get(i);
					BlockPos under = offset(center, right, facing, dx, -depth, dz);
					q.add(new BlockPlacement(under, depth >= 3 ? stone : dirt, Block.UPDATE_ALL));
					filled++;
				}

				BlockPos top = offset(center, right, facing, dx, 0, dz);
				BlockState topState = level.getBlockState(top);
				if (!isProtectedPlayerBlock(topState) && !topState.is(Blocks.GRASS_BLOCK)) {
					if (isFillableVoid(topState)) {
						filled++;
					}
					q.add(new BlockPlacement(top, grass, Block.UPDATE_ALL));
				}
			}
		}

		return new FlattenPlan(q, excavated, filled);
	}

	private static FlattenPlan buildFillChasmQueue(ServerLevel level, BlockPos center, Direction facing, Direction right, int radius) {
		Queue<BlockPlacement> q = new ArrayDeque<>();
		BlockState air = Blocks.AIR.defaultBlockState();
		BlockState grass = Blocks.GRASS_BLOCK.defaultBlockState();
		BlockState dirt = Blocks.DIRT.defaultBlockState();
		BlockState stone = Blocks.STONE.defaultBlockState();
		int filled = 0;

		for (int dx = -radius; dx <= radius; dx++) {
			for (int dz = -radius; dz <= radius; dz++) {
				BlockPos top = offset(center, right, facing, dx, 0, dz);
				BlockState topState = level.getBlockState(top);
				if (!isFillableVoid(topState)) {
					continue;
				}

				List<Integer> fillableDepths = new ArrayList<>();
				for (int depth = 1; depth <= 32; depth++) {
					BlockPos under = offset(center, right, facing, dx, -depth, dz);
					if (under.getY() < level.getMinY()) {
						break;
					}
					BlockState underState = level.getBlockState(under);
					if (isFillableVoid(underState)) {
						fillableDepths.add(depth);
					} else {
						break;
					}
				}
				for (int i = fillableDepths.size() - 1; i >= 0; i--) {
					int depth = fillableDepths.get(i);
					BlockPos under = offset(center, right, facing, dx, -depth, dz);
					q.add(new BlockPlacement(under, depth >= 3 ? stone : dirt, Block.UPDATE_ALL));
					filled++;
				}

				q.add(new BlockPlacement(top, grass, Block.UPDATE_ALL));
				filled++;

				BlockPos above = top.above();
				BlockState aboveState = level.getBlockState(above);
				if (!aboveState.isAir() && aboveState.canBeReplaced() && !isProtectedPlayerBlock(aboveState)) {
					q.add(new BlockPlacement(above, air, Block.UPDATE_ALL));
				}
			}
		}

		return new FlattenPlan(q, 0, filled);
	}

	private static boolean isFillableVoid(BlockState state) {
		if (isProtectedPlayerBlock(state)) {
			return false;
		}
		return state.isAir() || state.canBeReplaced() || !state.isSolid() || state.is(BlockTags.LEAVES);
	}

	private static boolean isProtectedPlayerBlock(BlockState state) {
		return state.is(Blocks.OAK_PLANKS)
			|| state.is(Blocks.SPRUCE_STAIRS)
			|| state.is(Blocks.STONE_BRICKS)
			|| state.is(Blocks.GLASS_PANE)
			|| state.is(Blocks.GLASS)
			|| state.is(Blocks.OAK_DOOR)
			|| state.is(Blocks.OAK_FENCE)
			|| state.is(Blocks.OAK_FENCE_GATE)
			|| state.is(Blocks.CRAFTING_TABLE)
			|| state.is(Blocks.CHEST)
			|| state.is(Blocks.FURNACE)
			|| state.is(Blocks.BARREL)
			|| state.is(Blocks.BOOKSHELF)
			|| state.is(Blocks.TORCH)
			|| state.is(Blocks.LANTERN)
			|| state.is(Blocks.LADDER)
			|| state.is(Blocks.FARMLAND)
			|| state.is(Blocks.COMPOSTER)
			|| state.is(Blocks.WHEAT)
			|| state.is(Blocks.CARROTS)
			|| state.is(Blocks.POTATOES)
			|| state.is(Blocks.BEETROOTS);
	}

	private static void addFoundation(
		ServerLevel level,
		Queue<BlockPlacement> q,
		BlockPos center,
		Direction facing,
		Direction right,
		int minX,
		int maxX,
		int minZ,
		int maxZ,
		int maxDepth,
		BlockState material
	) {
		for (int dx = minX; dx <= maxX; dx++) {
			for (int dz = minZ; dz <= maxZ; dz++) {
				for (int depth = 1; depth <= maxDepth; depth++) {
					BlockPos p = offset(center, right, facing, dx, -depth, dz);
					BlockState existing = level.getBlockState(p);
					if (existing.isAir() || existing.canBeReplaced()) {
						q.add(new BlockPlacement(p, material, Block.UPDATE_ALL));
					} else {
						break;
					}
				}
			}
		}
	}

	private static void addDoor(Queue<BlockPlacement> q, BlockPos bottom, BlockPos top, Direction facing) {
		BlockState lowerDoor = Blocks.OAK_DOOR.defaultBlockState()
			.setValue(DoorBlock.FACING, facing)
			.setValue(DoorBlock.HALF, DoubleBlockHalf.LOWER)
			.setValue(DoorBlock.OPEN, false);
		BlockState upperDoor = Blocks.OAK_DOOR.defaultBlockState()
			.setValue(DoorBlock.FACING, facing)
			.setValue(DoorBlock.HALF, DoubleBlockHalf.UPPER)
			.setValue(DoorBlock.OPEN, false);
		q.add(new BlockPlacement(bottom, lowerDoor, Block.UPDATE_CLIENTS));
		q.add(new BlockPlacement(top, upperDoor, Block.UPDATE_ALL));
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

	private static void consumeItem(Inventory inv, Item item, int count) {
		int remaining = count;
		for (int i = 0; i < inv.getContainerSize() && remaining > 0; i++) {
			ItemStack stack = inv.getItem(i);
			if (!stack.isEmpty() && stack.is(item)) {
				int take = Math.min(remaining, stack.getCount());
				stack.shrink(take);
				remaining -= take;
			}
		}
	}

	private static void givePlanksOrDrop(ServerPlayer player, int amount) {
		int remaining = amount;
		while (remaining > 0) {
			int stackSize = Math.min(64, remaining);
			ItemStack refund = new ItemStack(Items.OAK_PLANKS, stackSize);
			if (!player.getInventory().add(refund)) {
				player.spawnAtLocation(player.level(), refund);
			}
			remaining -= stackSize;
		}
	}

	private static void sendSparkyMsg(ServerPlayer player, ChatFormatting color, String message) {
		player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y.] ")
			.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
			.append(Component.literal(message).withStyle(color)));
	}

	private static BlockPos offset(BlockPos origin, Direction right, Direction forward, int dx, int dy, int dz) {
		return origin.relative(right, dx).relative(forward, dz).above(dy);
	}

	private record BlockPlacement(BlockPos pos, BlockState state, int flags) {
	}

	private record OriginalBlock(BlockPos pos, BlockState state) {
	}

	private record UndoSnapshot(ServerLevel level, List<OriginalBlock> originals, int refundedPlanks, String label) {
	}

	private record FlattenPlan(Queue<BlockPlacement> queue, int excavatedCount, int fillCount) {
	}

	private record HouseAnchor(ServerLevel level, BlockPos center, Direction facing, Direction right) {
	}

	private static final class BuildJob {
		final UUID playerId;
		final ServerLevel level;
		final BlockPos center;
		final Queue<BlockPlacement> queue;
		final boolean silentVoice;
		final StructureKind kind;
		final int spentPlanks;
		final int blocksPerTick;
		final Allay drone;
		final List<OriginalBlock> originals = new ArrayList<>();
		BlockPos depotTablePos;
		List<BlockPos> depotChestPositions = List.of();
		int placedCount;

		BuildJob(
			UUID playerId,
			ServerLevel level,
			BlockPos center,
			Queue<BlockPlacement> queue,
			boolean silentVoice,
			StructureKind kind,
			int spentPlanks,
			int blocksPerTick,
			Allay drone
		) {
			this.playerId = playerId;
			this.level = level;
			this.center = center;
			this.queue = queue;
			this.silentVoice = silentVoice;
			this.kind = kind;
			this.spentPlanks = spentPlanks;
			this.blocksPerTick = blocksPerTick;
			this.drone = drone;
		}
	}
}
