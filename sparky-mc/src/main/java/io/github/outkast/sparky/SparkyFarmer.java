package io.github.outkast.sparky;

import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.animal.allay.Allay;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.CropBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.properties.DoubleBlockHalf;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Predicate;

/**
 * Autonomous Farmer Drone ([Dron Agricultor]): forages seeds from tall grass, plants empty farmland,
 * harvests mature crops, replants immediately, and stores yields in Base Depot chests.
 */
public final class SparkyFarmer {
	private static final String TAG_PREFIX = "sparky_farmer_";
	private static final int FARM_RADIUS_XZ = 32;
	private static final int FARM_RADIUS_Y = 8;
	private static final int GRASS_RADIUS_XZ = 48;
	private static final int PATROL_RESCAN_TICKS = 100;

	public enum Mode {
		ONE_SHOT,
		PATROL
	}

	private enum Phase {
		SCAN_FARM,
		MOVE_TO_TASK,
		HARVESTING,
		PLANTING,
		FORAGE_GRASS,
		RETURNING,
		WAITING_FOR_SPACE,
		IDLE_PATROL
	}

	private enum TaskKind {
		HARVEST,
		PLANT,
		FORAGE_GRASS
	}

	private final Map<UUID, FarmerJob> jobs = new ConcurrentHashMap<>();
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

	/**
	 * Deploys the Farmer Drone near nearby farmland in either one-shot cycle or continuous patrol mode.
	 */
	public boolean startFarming(ServerPlayer player, boolean patrolMode, boolean silentVoice) {
		UUID playerId = player.getUUID();
		Mode desiredMode = patrolMode ? Mode.PATROL : Mode.ONE_SHOT;
		FarmerJob existing = this.jobs.get(playerId);
		if (existing != null) {
			if (existing.mode == desiredMode && !existing.stopping) {
				if (!silentVoice) {
					sendMsg(player, ChatFormatting.YELLOW,
						"[Dron Agricultor] ya está trabajando en tu huerto (" + (patrolMode ? "patrulla" : "ciclo") + ").");
				}
				return false;
			}
			existing.mode = desiredMode;
			existing.stopping = false;
			if (existing.phase == Phase.IDLE_PATROL) {
				existing.phase = Phase.SCAN_FARM;
				existing.phaseTicks = 0;
			}
			if (!silentVoice) {
				sendMsg(player, ChatFormatting.GREEN,
					patrolMode
						? "[Dron Agricultor] pasa a modo patrulla continua sobre tus cultivos."
						: "[Dron Agricultor] completará este ciclo y volverá a base.");
			}
			return true;
		}

		ServerLevel level = player.level();
		BlockPos farmCenter = findFarmCenter(level, player.blockPosition());
		if (farmCenter == null) {
			if (!silentVoice) {
				sendMsg(player, ChatFormatting.GOLD,
					"No encuentro tierra de cultivo cerca (32 bloques). Construye primero un huerto o un invernadero.");
			}
			return false;
		}

		cleanupStaleDrones(player);
		Allay drone = EntityTypes.ALLAY.create(level, EntitySpawnReason.COMMAND);
		if (drone == null) {
			return false;
		}

		Vec3 spawnPos = new Vec3(player.getX() + 0.8, player.getY() + 1.9, player.getZ() + 0.8);
		drone.setPermanentlyInvulnerable(true);
		drone.setNoAi(true);
		drone.setNoGravity(true);
		drone.setSilent(true);
		drone.setPersistenceRequired();
		drone.setCustomName(Component.literal("[Dron Agricultor]").withStyle(ChatFormatting.GREEN, ChatFormatting.BOLD));
		drone.setCustomNameVisible(true);
		drone.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(Items.IRON_HOE));
		drone.addTag(TAG_PREFIX + playerId);
		drone.snapTo(spawnPos.x, spawnPos.y, spawnPos.z, player.getYRot(), 0.0f);
		level.addFreshEntity(drone);

		FarmerJob created = new FarmerJob(playerId, level, drone, farmCenter, desiredMode);
		this.jobs.put(playerId, created);
		reportFleet(player, created, patrolMode ? "PATRULLANDO" : "TRABAJANDO",
			patrolMode ? "Patrulla continua sobre cultivos" : "Ciclo de siembra y cosecha", false);
		if (!silentVoice) {
			sendMsg(player, ChatFormatting.GREEN, patrolMode
				? "[Dron Agricultor] desplegado en patrulla continua: sembrará, cosechará y guardará todo en los cofres."
				: "[Dron Agricultor] desplegado: revisará cultivos, conseguirá semillas si faltan y sembrará las parcelas.");
		}
		player.sendOverlayMessage(Component.literal("[Dron Agricultor]: Escaneando cultivos...")
			.withStyle(ChatFormatting.GREEN));
		return true;
	}

	/**
	 * Stops any active Farmer Drone after returning and depositing any carried harvest.
	 */
	public boolean stopFarmer(ServerPlayer player, boolean silentVoice) {
		FarmerJob job = this.jobs.get(player.getUUID());
		if (job == null) {
			if (!silentVoice) {
				sendMsg(player, ChatFormatting.YELLOW, "El [Dron Agricultor] no está activo ahora mismo.");
			}
			return false;
		}
		job.stopping = true;
		job.targetPos = null;
		job.phase = Phase.RETURNING;
		job.phaseTicks = 0;
		if (!silentVoice) {
			sendMsg(player, ChatFormatting.YELLOW, "Llamando al [Dron Agricultor] de vuelta a la base.");
		}
		return true;
	}

	/**
	 * Returns true only for finite ONE_SHOT farming so continuous PATROL never stalls the Orchestrator.
	 */
	public boolean hasBlockingJob(UUID playerId) {
		FarmerJob job = this.jobs.get(playerId);
		return job != null && job.mode == Mode.ONE_SHOT;
	}

	public boolean hasActiveJob(UUID playerId) {
		return this.jobs.containsKey(playerId);
	}

	public String describeStatus(UUID playerId) {
		FarmerJob job = this.jobs.get(playerId);
		if (job == null) {
			return "inactivo";
		}
		String modeLabel = job.mode == Mode.PATROL ? "patrulla" : "ciclo";
		return modeLabel + " (cosechados=" + job.totalHarvested + ", sembrados=" + job.totalPlanted + ")";
	}

	public void onPlayerDisconnect(ServerPlayer player) {
		FarmerJob removed = this.jobs.remove(player.getUUID());
		if (removed != null && !removed.drone.isRemoved()) {
			removed.drone.discard();
		}
	}

	public void clearAll() {
		for (FarmerJob job : this.jobs.values()) {
			if (!job.drone.isRemoved()) {
				job.drone.discard();
			}
		}
		this.jobs.clear();
	}

	/**
	 * Ticks all active Farmer Drones across scanning, foraging, planting, harvesting, depositing, and patrolling.
	 */
	public void tick(MinecraftServer server, SparkyDepot depot) {
		for (UUID playerId : List.copyOf(this.jobs.keySet())) {
			FarmerJob job = this.jobs.get(playerId);
			if (job == null) {
				continue;
			}
			ServerPlayer player = server.getPlayerList().getPlayer(playerId);
			if (player == null || player.level() != job.level || job.drone.isRemoved() || !job.drone.isAlive()) {
				if (!job.drone.isRemoved()) {
					job.drone.discard();
				}
				this.jobs.remove(playerId);
				continue;
			}

			job.ticksAlive++;
			job.cycleTicks++;
			if (job.mode == Mode.ONE_SHOT && job.cycleTicks > 3600 && job.phase != Phase.RETURNING) {
				job.stopping = true;
				job.phase = Phase.RETURNING;
				job.phaseTicks = 0;
			}

			switch (job.phase) {
				case SCAN_FARM -> handleScan(player, job, depot);
				case MOVE_TO_TASK -> handleMoveToTask(job);
				case HARVESTING -> handleHarvest(job, player);
				case PLANTING -> handlePlant(job, player, depot);
				case FORAGE_GRASS -> handleForageGrass(job);
				case RETURNING -> {
					if (handleReturning(player, job, depot)) {
						this.jobs.remove(playerId);
					}
				}
				case WAITING_FOR_SPACE -> handleWaitingForSpace(player, job, depot);
				case IDLE_PATROL -> handleIdlePatrol(job);
			}
		}
	}

	private void reportFleet(ServerPlayer player, FarmerJob job, String state, String reason, boolean proactive) {
		if (this.fleetMonitor == null) {
			return;
		}
		boolean muted = this.mutedPredicate != null && this.mutedPredicate.test(player);
		this.fleetMonitor.report(
			player,
			"agricultor",
			"[Dron Agricultor]",
			state,
			job.mode == Mode.PATROL ? "Patrulla de cultivos" : "Ciclo agrícola",
			reason,
			job.totalHarvested + job.totalPlanted,
			proactive,
			this.brainClient,
			muted
		);
	}

	private void handleScan(ServerPlayer player, FarmerJob job, SparkyDepot depot) {
		if (!job.level.isLoaded(job.farmCenter)) {
			job.phase = Phase.IDLE_PATROL;
			job.phaseTicks = 0;
			return;
		}
		Vec3 dronePos = job.drone.position();
		BlockPos matureCrop = findNearestMatureCrop(job.level, job.farmCenter, dronePos);
		if (matureCrop != null) {
			job.targetPos = matureCrop;
			job.taskKind = TaskKind.HARVEST;
			job.phase = Phase.MOVE_TO_TASK;
			job.phaseTicks = 0;
			job.drone.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(Items.IRON_HOE));
			return;
		}

		BlockPos emptySoil = findNearestEmptyFarmland(job.level, job.farmCenter, dronePos);
		if (emptySoil != null) {
			if (hasAnySeedAvailable(player, job, depot)) {
				job.targetPos = emptySoil;
				job.taskKind = TaskKind.PLANT;
				job.phase = Phase.MOVE_TO_TASK;
				job.phaseTicks = 0;
				job.drone.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(Items.WHEAT_SEEDS));
				return;
			}
			BlockPos grass = findNearestNaturalGrass(job.level, job.farmCenter, dronePos);
			if (grass != null) {
				job.targetPos = grass;
				job.taskKind = TaskKind.FORAGE_GRASS;
				job.phase = Phase.MOVE_TO_TASK;
				job.phaseTicks = 0;
				job.drone.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(Items.IRON_HOE));
				return;
			}
		}

		if (!job.cargo.isEmpty() || !job.seedReserve.isEmpty() || job.harvestedCycle > 0 || job.plantedCycle > 0) {
			job.drone.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(Items.WHEAT));
			job.phase = Phase.RETURNING;
			job.phaseTicks = 0;
			return;
		}

		if (job.mode == Mode.PATROL && !job.stopping) {
			job.drone.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(Items.IRON_HOE));
			job.phase = Phase.IDLE_PATROL;
			job.phaseTicks = 0;
			reportFleet(player, job, "PATRULLANDO", "Vigilando cultivos en el huerto", false);
			return;
		}

		reportFleet(player, job, "COMPLETADO", "Parcelas revisadas y sembradas", false);
		sendMsg(player, ChatFormatting.GREEN,
			"[Dron Agricultor] ha revisado el huerto: todas las parcelas disponibles están sembradas.");
		if (!job.drone.isRemoved()) {
			job.drone.discard();
		}
		this.jobs.remove(player.getUUID());
	}

	private static void handleMoveToTask(FarmerJob job) {
		if (job.targetPos == null || !job.level.isLoaded(job.targetPos)) {
			job.phase = Phase.SCAN_FARM;
			return;
		}
		Vec3 dest = new Vec3(job.targetPos.getX() + 0.5, job.targetPos.getY() + 0.85, job.targetPos.getZ() + 0.5);
		boolean arrived = moveTowards(job.drone, dest, 0.85);
		if (job.ticksAlive % 4 == 0) {
			job.level.sendParticles(ParticleTypes.HAPPY_VILLAGER,
				job.drone.getX(), job.drone.getY() + 0.2, job.drone.getZ(), 1, 0.08, 0.08, 0.08, 0.0);
		}
		job.phaseTicks++;
		if (arrived || job.phaseTicks > 140) {
			job.phaseTicks = 0;
			job.phase = switch (job.taskKind) {
				case HARVEST -> Phase.HARVESTING;
				case PLANT -> Phase.PLANTING;
				case FORAGE_GRASS -> Phase.FORAGE_GRASS;
			};
		}
	}

	private static void handleHarvest(FarmerJob job, ServerPlayer player) {
		if (job.targetPos == null || !isMatureCropAt(job.level, job.targetPos)) {
			job.phase = Phase.SCAN_FARM;
			return;
		}
		job.phaseTicks++;
		if (job.phaseTicks < 6) {
			return;
		}
		BlockPos pos = job.targetPos;
		BlockState state = job.level.getBlockState(pos);
		if (state.getBlock() instanceof CropBlock crop && crop.isMaxAge(state)) {
			if (state.is(Blocks.WHEAT)) {
				job.cargo.merge(Items.WHEAT, 1, Integer::sum);
				job.seedReserve.merge(Items.WHEAT_SEEDS, 1, Integer::sum);
			} else if (state.is(Blocks.CARROTS)) {
				job.cargo.merge(Items.CARROT, 2, Integer::sum);
			} else if (state.is(Blocks.POTATOES)) {
				job.cargo.merge(Items.POTATO, 2, Integer::sum);
			} else if (state.is(Blocks.BEETROOTS)) {
				job.cargo.merge(Items.BEETROOT, 1, Integer::sum);
				job.seedReserve.merge(Items.BEETROOT_SEEDS, 1, Integer::sum);
			}
			// Replant at age 0 immediately after harvesting
			job.level.setBlock(pos, crop.getStateForAge(0), Block.UPDATE_ALL);
			job.level.playSound(null, pos, SoundEvents.CROP_BREAK, SoundSource.BLOCKS, 0.7f, 1.05f);
			job.level.playSound(null, pos, SoundEvents.CROP_PLANTED, SoundSource.BLOCKS, 0.55f, 1.1f);
			job.level.sendParticles(ParticleTypes.HAPPY_VILLAGER,
				pos.getX() + 0.5, pos.getY() + 0.4, pos.getZ() + 0.5, 4, 0.2, 0.2, 0.2, 0.02);
			job.harvestedCycle++;
			job.totalHarvested++;
			updateOverlay(player, job);
		}
		job.targetPos = null;
		job.phase = Phase.SCAN_FARM;
		job.phaseTicks = 0;
	}

	private static void handlePlant(FarmerJob job, ServerPlayer player, SparkyDepot depot) {
		if (job.targetPos == null || !isEmptyFarmlandSpot(job.level, job.targetPos)) {
			job.phase = Phase.SCAN_FARM;
			return;
		}
		job.phaseTicks++;
		if (job.phaseTicks < 4) {
			return;
		}
		Item seed = consumeOneSeed(player, job, depot);
		if (seed != null) {
			Block cropBlock = cropBlockForSeed(seed);
			job.level.setBlock(job.targetPos, cropBlock.defaultBlockState(), Block.UPDATE_ALL);
			job.level.playSound(null, job.targetPos, SoundEvents.CROP_PLANTED, SoundSource.BLOCKS, 0.65f, 1.0f);
			job.level.sendParticles(ParticleTypes.HAPPY_VILLAGER,
				job.targetPos.getX() + 0.5, job.targetPos.getY() + 0.3, job.targetPos.getZ() + 0.5,
				3, 0.15, 0.15, 0.15, 0.02);
			job.plantedCycle++;
			job.totalPlanted++;
			updateOverlay(player, job);
		}
		job.targetPos = null;
		job.phase = Phase.SCAN_FARM;
		job.phaseTicks = 0;
	}

	private static void handleForageGrass(FarmerJob job) {
		if (job.targetPos == null || !isForageableGrass(job.level, job.targetPos)) {
			job.phase = Phase.SCAN_FARM;
			return;
		}
		job.phaseTicks++;
		if (job.phaseTicks < 4) {
			return;
		}
		BlockPos pos = job.targetPos;
		BlockState state = job.level.getBlockState(pos);
		if (state.is(Blocks.TALL_GRASS)) {
			if (state.hasProperty(BlockStateProperties.DOUBLE_BLOCK_HALF)
				&& state.getValue(BlockStateProperties.DOUBLE_BLOCK_HALF) == DoubleBlockHalf.UPPER) {
				job.level.setBlock(pos, Blocks.AIR.defaultBlockState(), Block.UPDATE_ALL);
				if (job.level.getBlockState(pos.below()).is(Blocks.TALL_GRASS)) {
					job.level.setBlock(pos.below(), Blocks.AIR.defaultBlockState(), Block.UPDATE_ALL);
				}
			} else {
				if (job.level.getBlockState(pos.above()).is(Blocks.TALL_GRASS)) {
					job.level.setBlock(pos.above(), Blocks.AIR.defaultBlockState(), Block.UPDATE_ALL);
				}
				job.level.setBlock(pos, Blocks.AIR.defaultBlockState(), Block.UPDATE_ALL);
			}
		} else {
			job.level.setBlock(pos, Blocks.AIR.defaultBlockState(), Block.UPDATE_ALL);
		}
		job.level.playSound(null, pos, SoundEvents.GRASS_BREAK, SoundSource.BLOCKS, 0.6f, 1.15f);
		job.seedReserve.merge(Items.WHEAT_SEEDS, 1, Integer::sum);
		job.foragedSeedsCycle++;
		job.targetPos = null;
		job.phase = Phase.SCAN_FARM;
		job.phaseTicks = 0;
	}

	private boolean handleReturning(ServerPlayer player, FarmerJob job, SparkyDepot depot) {
		BlockPos depotPos = depot != null ? depot.getDepotDropoffPos(player) : null;
		Vec3 dest = depotPos != null
			? new Vec3(depotPos.getX() + 0.5, depotPos.getY() + 1.35, depotPos.getZ() + 0.5)
			: new Vec3(player.getX(), player.getY() + 1.5, player.getZ());
		boolean arrived = moveTowards(job.drone, dest, 0.95);
		job.phaseTicks++;
		if (!arrived && job.phaseTicks <= 150) {
			return false;
		}

		// Merge any unused seed reserve into cargo for tidy base storage
		for (Map.Entry<Item, Integer> entry : job.seedReserve.entrySet()) {
			job.cargo.merge(entry.getKey(), entry.getValue(), Integer::sum);
		}
		job.seedReserve.clear();

		Map<Item, Integer> leftoverMap = new LinkedHashMap<>();
		int storedInChest = 0;
		int givenToPlayer = 0;
		for (Map.Entry<Item, Integer> entry : job.cargo.entrySet()) {
			int remaining = entry.getValue();
			while (remaining > 0) {
				int stackCount = Math.min(64, remaining);
				ItemStack stack = new ItemStack(entry.getKey(), stackCount);
				remaining -= stackCount;
				if (depot != null && depotPos != null) {
					ItemStack leftover = depot.depositToDepot(player, stack);
					storedInChest += (stackCount - leftover.getCount());
					if (!leftover.isEmpty()) {
						if (job.stopping) {
							givenToPlayer += leftover.getCount();
							if (!player.getInventory().add(leftover)) {
								player.spawnAtLocation(player.level(), leftover);
							}
						} else {
							leftoverMap.merge(leftover.getItem(), leftover.getCount(), Integer::sum);
						}
					}
				} else {
					givenToPlayer += stackCount;
					if (!player.getInventory().add(stack)) {
						player.spawnAtLocation(player.level(), stack);
					}
				}
			}
		}
		job.cargo.clear();
		job.cargo.putAll(leftoverMap);

		int totalItems = storedInChest + givenToPlayer;
		if (totalItems > 0 || job.plantedCycle > 0 || job.harvestedCycle > 0) {
			Vec3 fxPos = depotPos != null
				? new Vec3(depotPos.getX() + 0.5, depotPos.getY() + 1.1, depotPos.getZ() + 0.5)
				: new Vec3(player.getX(), player.getY() + 1.4, player.getZ());
			job.level.playSound(null, player.blockPosition(), SoundEvents.ITEM_PICKUP, SoundSource.PLAYERS, 0.85f, 1.15f);
			job.level.sendParticles(ParticleTypes.HAPPY_VILLAGER, fxPos.x, fxPos.y, fxPos.z, 10, 0.45, 0.35, 0.45, 0.05);

			StringBuilder summary = new StringBuilder("[Dron Agricultor]");
			if (job.harvestedCycle > 0) {
				summary.append(" cosechó ").append(job.harvestedCycle).append(" cultivos");
			}
			if (job.plantedCycle > 0) {
				summary.append(job.harvestedCycle > 0 ? "," : "").append(" sembró ").append(job.plantedCycle).append(" parcelas");
			}
			if (totalItems > 0) {
				summary.append(storedInChest > 0
					? " y guardó " + storedInChest + " objetos en el cofre de la base"
					: " y te entregó " + givenToPlayer + " objetos");
			}
			summary.append(".");
			sendMsg(player, ChatFormatting.GREEN, summary.toString());
			player.sendOverlayMessage(Component.literal("[Dron Agricultor]: +" + totalItems + " cosecha | " + job.plantedCycle + " sembrados")
				.withStyle(ChatFormatting.GREEN));
		}

		if (!job.cargo.isEmpty() && !job.stopping) {
			job.phase = Phase.WAITING_FOR_SPACE;
			job.phaseTicks = 0;
			reportFleet(player, job, "PAUSADO", "Cofres llenos para guardar la cosecha.", true);
			return false;
		}

		job.harvestedCycle = 0;
		job.plantedCycle = 0;
		job.foragedSeedsCycle = 0;
		job.cycleTicks = 0;

		if (job.stopping || job.mode == Mode.ONE_SHOT) {
			reportFleet(player, job, job.stopping ? "INACTIVO" : "COMPLETADO",
				job.stopping ? "Detenido por el jugador" : "Ciclo agrícola completado", false);
			if (!job.drone.isRemoved()) {
				job.drone.discard();
			}
			return true;
		}

		job.drone.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(Items.IRON_HOE));
		job.phase = Phase.IDLE_PATROL;
		job.phaseTicks = 0;
		reportFleet(player, job, "PATRULLANDO", "Patrullando cultivos tras guardar cosecha", false);
		return false;
	}

	private void handleWaitingForSpace(ServerPlayer player, FarmerJob job, SparkyDepot depot) {
		BlockPos depotPos = depot != null ? depot.getDepotDropoffPos(player) : null;
		Vec3 hoverTarget = depotPos != null
			? new Vec3(depotPos.getX() + 0.5, depotPos.getY() + 2.3 + Math.sin(job.ticksAlive * 0.09) * 0.2, depotPos.getZ() + 0.5)
			: new Vec3(player.getX(), player.getY() + 2.3 + Math.sin(job.ticksAlive * 0.09) * 0.2, player.getZ());
		moveTowards(job.drone, hoverTarget, 0.45);
		job.phaseTicks++;
		if (job.phaseTicks % 40 != 0) {
			return;
		}
		Item checkItem = job.cargo.isEmpty() ? Items.WHEAT : job.cargo.keySet().iterator().next();
		if (depot != null && depotPos != null && depot.hasSpaceForItem(player, checkItem)) {
			reportFleet(player, job, "TRABAJANDO", "Espacio libre en cofres; guardando cosecha", true);
			job.phase = Phase.RETURNING;
			job.phaseTicks = 0;
		}
	}

	private static void handleIdlePatrol(FarmerJob job) {
		double angle = job.ticksAlive * 0.06;
		Vec3 hoverTarget = new Vec3(
			job.farmCenter.getX() + 0.5 + Math.cos(angle) * 1.6,
			job.farmCenter.getY() + 3.1 + Math.sin(job.ticksAlive * 0.1) * 0.25,
			job.farmCenter.getZ() + 0.5 + Math.sin(angle) * 1.6
		);
		moveTowards(job.drone, hoverTarget, 0.45);
		job.phaseTicks++;
		if (job.phaseTicks >= PATROL_RESCAN_TICKS) {
			job.phase = Phase.SCAN_FARM;
			job.phaseTicks = 0;
		}
	}

	private static void updateOverlay(ServerPlayer player, FarmerJob job) {
		player.sendOverlayMessage(Component.literal(
			"[Dron Agricultor] Sembrados: " + job.totalPlanted + " | Cosechados: " + job.totalHarvested
		).withStyle(ChatFormatting.GREEN));
	}

	private static boolean hasAnySeedAvailable(ServerPlayer player, FarmerJob job, SparkyDepot depot) {
		Item[] seeds = new Item[] {Items.WHEAT_SEEDS, Items.CARROT, Items.POTATO, Items.BEETROOT_SEEDS};
		for (Item seed : seeds) {
			if (job.seedReserve.getOrDefault(seed, 0) > 0) {
				return true;
			}
			int avail = depot != null
				? depot.countItemIncludingDepot(player, seed)
				: countPlayerItem(player, seed);
			if (avail > 0) {
				return true;
			}
		}
		return false;
	}

	private static Item consumeOneSeed(ServerPlayer player, FarmerJob job, SparkyDepot depot) {
		Item[] seeds = new Item[] {Items.WHEAT_SEEDS, Items.CARROT, Items.POTATO, Items.BEETROOT_SEEDS};
		for (Item seed : seeds) {
			int inReserve = job.seedReserve.getOrDefault(seed, 0);
			if (inReserve > 0) {
				if (inReserve == 1) {
					job.seedReserve.remove(seed);
				} else {
					job.seedReserve.put(seed, inReserve - 1);
				}
				return seed;
			}
			if (depot != null && depot.countItemIncludingDepot(player, seed) > 0) {
				depot.consumeItemIncludingDepot(player, seed, 1);
				return seed;
			}
			if (depot == null && consumeOnePlayerItem(player, seed)) {
				return seed;
			}
		}
		return null;
	}

	private static Block cropBlockForSeed(Item seed) {
		if (seed == Items.CARROT) {
			return Blocks.CARROTS;
		}
		if (seed == Items.POTATO) {
			return Blocks.POTATOES;
		}
		if (seed == Items.BEETROOT_SEEDS) {
			return Blocks.BEETROOTS;
		}
		return Blocks.WHEAT;
	}

	private static int countPlayerItem(ServerPlayer player, Item item) {
		int total = 0;
		for (int i = 0; i < player.getInventory().getContainerSize(); i++) {
			ItemStack stack = player.getInventory().getItem(i);
			if (!stack.isEmpty() && stack.is(item)) {
				total += stack.getCount();
			}
		}
		return total;
	}

	private static boolean consumeOnePlayerItem(ServerPlayer player, Item item) {
		for (int i = 0; i < player.getInventory().getContainerSize(); i++) {
			ItemStack stack = player.getInventory().getItem(i);
			if (!stack.isEmpty() && stack.is(item)) {
				stack.shrink(1);
				return true;
			}
		}
		return false;
	}

	private static BlockPos findFarmCenter(ServerLevel level, BlockPos origin) {
		BlockPos.MutableBlockPos cursor = new BlockPos.MutableBlockPos();
		long sumX = 0;
		long sumY = 0;
		long sumZ = 0;
		int count = 0;
		for (int dx = -FARM_RADIUS_XZ; dx <= FARM_RADIUS_XZ; dx++) {
			for (int dz = -FARM_RADIUS_XZ; dz <= FARM_RADIUS_XZ; dz++) {
				for (int dy = -FARM_RADIUS_Y; dy <= FARM_RADIUS_Y; dy++) {
					cursor.set(origin.getX() + dx, origin.getY() + dy, origin.getZ() + dz);
					if (level.isLoaded(cursor) && level.getBlockState(cursor).is(Blocks.FARMLAND)) {
						sumX += cursor.getX();
						sumY += cursor.getY();
						sumZ += cursor.getZ();
						count++;
					}
				}
			}
		}
		if (count == 0) {
			return null;
		}
		return new BlockPos((int) (sumX / count), (int) (sumY / count), (int) (sumZ / count));
	}

	private static BlockPos findNearestMatureCrop(ServerLevel level, BlockPos center, Vec3 dronePos) {
		BlockPos best = null;
		double bestDistSq = Double.MAX_VALUE;
		BlockPos.MutableBlockPos cursor = new BlockPos.MutableBlockPos();
		for (int dx = -FARM_RADIUS_XZ; dx <= FARM_RADIUS_XZ; dx++) {
			for (int dz = -FARM_RADIUS_XZ; dz <= FARM_RADIUS_XZ; dz++) {
				for (int dy = -FARM_RADIUS_Y; dy <= FARM_RADIUS_Y; dy++) {
					cursor.set(center.getX() + dx, center.getY() + dy, center.getZ() + dz);
					if (!level.isLoaded(cursor) || !level.getBlockState(cursor).is(Blocks.FARMLAND)) {
						continue;
					}
					BlockPos cropPos = cursor.above();
					if (!isMatureCropAt(level, cropPos)) {
						continue;
					}
					double dSq = dronePos.distanceToSqr(cropPos.getX() + 0.5, cropPos.getY() + 0.5, cropPos.getZ() + 0.5);
					if (dSq < bestDistSq) {
						bestDistSq = dSq;
						best = cropPos.immutable();
					}
				}
			}
		}
		return best;
	}

	private static BlockPos findNearestEmptyFarmland(ServerLevel level, BlockPos center, Vec3 dronePos) {
		BlockPos best = null;
		double bestDistSq = Double.MAX_VALUE;
		BlockPos.MutableBlockPos cursor = new BlockPos.MutableBlockPos();
		for (int dx = -FARM_RADIUS_XZ; dx <= FARM_RADIUS_XZ; dx++) {
			for (int dz = -FARM_RADIUS_XZ; dz <= FARM_RADIUS_XZ; dz++) {
				for (int dy = -FARM_RADIUS_Y; dy <= FARM_RADIUS_Y; dy++) {
					cursor.set(center.getX() + dx, center.getY() + dy, center.getZ() + dz);
					if (!level.isLoaded(cursor) || !level.getBlockState(cursor).is(Blocks.FARMLAND)) {
						continue;
					}
					BlockPos cropPos = cursor.above();
					if (!level.getBlockState(cropPos).isAir()) {
						continue;
					}
					double dSq = dronePos.distanceToSqr(cropPos.getX() + 0.5, cropPos.getY() + 0.5, cropPos.getZ() + 0.5);
					if (dSq < bestDistSq) {
						bestDistSq = dSq;
						best = cropPos.immutable();
					}
				}
			}
		}
		return best;
	}

	private static BlockPos findNearestNaturalGrass(ServerLevel level, BlockPos center, Vec3 dronePos) {
		BlockPos.MutableBlockPos cursor = new BlockPos.MutableBlockPos();
		for (int r = 1; r <= GRASS_RADIUS_XZ; r++) {
			BlockPos bestInRing = null;
			double bestDistSq = Double.MAX_VALUE;
			for (int dx = -r; dx <= r; dx++) {
				for (int dz = -r; dz <= r; dz++) {
					if (Math.abs(dx) < r && Math.abs(dz) < r) {
						continue;
					}
					int x = center.getX() + dx;
					int z = center.getZ() + dz;
					cursor.set(x, center.getY(), z);
					if (!level.isLoaded(cursor)) {
						continue;
					}
					int topY = level.getHeight(Heightmap.Types.WORLD_SURFACE, x, z);
					if (topY < center.getY() - 12 || topY > center.getY() + 18) {
						continue;
					}
					for (int y = topY; y >= Math.max(level.getMinY(), topY - 4); y--) {
						cursor.set(x, y, z);
						if (!level.isLoaded(cursor) || !isForageableGrass(level, cursor)) {
							continue;
						}
						double dSq = dronePos.distanceToSqr(cursor.getX() + 0.5, cursor.getY() + 0.5, cursor.getZ() + 0.5);
						if (dSq < bestDistSq) {
							bestDistSq = dSq;
							bestInRing = cursor.immutable();
						}
					}
				}
			}
			if (bestInRing != null) {
				return bestInRing;
			}
		}
		return null;
	}

	private static boolean isMatureCropAt(ServerLevel level, BlockPos cropPos) {
		if (!level.isLoaded(cropPos)) {
			return false;
		}
		BlockState state = level.getBlockState(cropPos);
		return state.getBlock() instanceof CropBlock crop && crop.isMaxAge(state);
	}

	private static boolean isEmptyFarmlandSpot(ServerLevel level, BlockPos cropPos) {
		if (!level.isLoaded(cropPos) || !level.isLoaded(cropPos.below())) {
			return false;
		}
		return level.getBlockState(cropPos.below()).is(Blocks.FARMLAND)
			&& level.getBlockState(cropPos).isAir();
	}

	private static boolean isForageableGrass(ServerLevel level, BlockPos pos) {
		if (!level.isLoaded(pos)) {
			return false;
		}
		BlockState state = level.getBlockState(pos);
		return state.is(Blocks.SHORT_GRASS)
			|| state.is(Blocks.TALL_GRASS)
			|| state.is(Blocks.FERN);
	}

	private static boolean moveTowards(Allay drone, Vec3 dest, double speed) {
		Vec3 current = drone.position();
		Vec3 delta = dest.subtract(current);
		double dist = delta.length();
		if (dist <= speed || dist < 0.25) {
			drone.setPos(dest.x, dest.y, dest.z);
			return true;
		}
		Vec3 next = current.add(delta.scale(speed / dist));
		float yaw = (float) Math.toDegrees(Math.atan2(delta.z, delta.x)) - 90.0f;
		drone.setPos(next.x, next.y, next.z);
		drone.setYRot(yaw);
		drone.setYHeadRot(yaw);
		return false;
	}

	private static void cleanupStaleDrones(ServerPlayer player) {
		String tag = TAG_PREFIX + player.getUUID();
		List<Allay> stale = player.level().getEntitiesOfClass(
			Allay.class,
			new AABB(player.blockPosition()).inflate(64.0),
			entity -> entity.entityTags().contains(tag)
		);
		for (Allay old : stale) {
			old.discard();
		}
	}

	private static void sendMsg(ServerPlayer player, ChatFormatting color, String msg) {
		player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y.] ")
			.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
			.append(Component.literal(msg).withStyle(color)));
	}

	private static final class FarmerJob {
		final UUID playerId;
		final ServerLevel level;
		final Allay drone;
		final BlockPos farmCenter;
		final Map<Item, Integer> cargo = new LinkedHashMap<>();
		final Map<Item, Integer> seedReserve = new LinkedHashMap<>();
		Mode mode;
		Phase phase = Phase.SCAN_FARM;
		TaskKind taskKind = TaskKind.HARVEST;
		BlockPos targetPos;
		int phaseTicks;
		int ticksAlive;
		int cycleTicks;
		int harvestedCycle;
		int plantedCycle;
		int foragedSeedsCycle;
		int totalHarvested;
		int totalPlanted;
		boolean stopping;

		FarmerJob(UUID playerId, ServerLevel level, Allay drone, BlockPos farmCenter, Mode mode) {
			this.playerId = playerId;
			this.level = level;
			this.drone = drone;
			this.farmCenter = farmCenter;
			this.mode = mode;
		}
	}
}
