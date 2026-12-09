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
import net.minecraft.tags.BlockTags;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.animal.allay.Allay;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Predicate;

/**
 * Specialized extraction fleet ([Dron Lenador] & [Dron Minero]) supporting up to 128-block incremental
 * scanning anchored to the Base Depot, continuous non-despawning loops, automatic tree replanting,
 * zero-drop storage pause/resume, and real-time Fleet Monitor event reporting.
 */
public final class SparkyGatherer {
	private static final String TAG_PREFIX = "sparky_gatherer_";
	private static final int MAX_CONCURRENT_PER_PLAYER = 3;
	private static final int MAX_WOOD_RADIUS_XZ = 128;
	private static final int MAX_MINERAL_RADIUS_XZ = 64;
	private static final int MINERAL_SEARCH_RADIUS_Y = 24;
	private static final int RINGS_PER_TICK = 4;

	public enum Mode {
		ONE_SHOT,
		CONTINUOUS
	}

	public enum ResourceType {
		WOOD("madera", "[Dron Leñador]", "lenador", ChatFormatting.GOLD, Items.IRON_AXE, Items.OAK_LOG, 16),
		STONE("piedra", "[Dron Minero]", "minero", ChatFormatting.YELLOW, Items.IRON_PICKAXE, Items.COBBLESTONE, 24),
		COAL("carbón", "[Dron Minero]", "minero", ChatFormatting.AQUA, Items.IRON_PICKAXE, Items.COAL, 12),
		IRON("hierro", "[Dron Minero]", "minero", ChatFormatting.WHITE, Items.IRON_PICKAXE, Items.RAW_IRON, 12);

		final String label;
		final String droneName;
		final String roleKey;
		final ChatFormatting color;
		final Item tool;
		final Item defaultDropItem;
		final int defaultAmount;

		ResourceType(
			String label,
			String droneName,
			String roleKey,
			ChatFormatting color,
			Item tool,
			Item defaultDropItem,
			int defaultAmount
		) {
			this.label = label;
			this.droneName = droneName;
			this.roleKey = roleKey;
			this.color = color;
			this.tool = tool;
			this.defaultDropItem = defaultDropItem;
			this.defaultAmount = defaultAmount;
		}
	}

	private enum Phase {
		SEARCHING,
		MOVING_TO_BLOCK,
		MINING,
		RETURNING,
		WAITING_FOR_SPACE,
		WAITING_FOR_REGROWTH
	}

	private final Map<UUID, List<GatherJob>> jobs = new ConcurrentHashMap<>();

	public boolean startGather(ServerPlayer player, ResourceType type, int requestedAmount, boolean silentVoice) {
		return startGather(player, type, requestedAmount, false, silentVoice, null, null, false);
	}

	/**
	 * Launches or upgrades a gathering drone in ONE_SHOT or CONTINUOUS mode.
	 */
	public boolean startGather(
		ServerPlayer player,
		ResourceType type,
		int requestedAmount,
		boolean continuous,
		boolean silentVoice,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		boolean muted
	) {
		UUID playerId = player.getUUID();
		List<GatherJob> playerJobs = this.jobs.computeIfAbsent(playerId, id -> new ArrayList<>());

		for (GatherJob active : playerJobs) {
			if (active.type == type) {
				if (!active.stopping && continuous && active.mode == Mode.ONE_SHOT) {
					active.mode = Mode.CONTINUOUS;
					if (!silentVoice) {
						sendMsg(player, ChatFormatting.GREEN,
							active.type.droneName + " pasa a modo continuo sobre " + type.label + " (radio máx. 128).");
					}
					reportFleet(monitor, player, active, "TRABAJANDO", "Extracción continua de " + type.label, false, brain, muted);
					return true;
				}
				if (!silentVoice) {
					sendMsg(player, ChatFormatting.YELLOW,
						active.type.droneName + " ya está trabajando en " + type.label + " ahora mismo.");
				}
				return false;
			}
		}

		if (playerJobs.size() >= MAX_CONCURRENT_PER_PLAYER) {
			if (!silentVoice) {
				sendMsg(player, ChatFormatting.YELLOW,
					"Ya hay " + MAX_CONCURRENT_PER_PLAYER + " drones recolectores activos. Detén uno antes o di 'para de recoger'.");
			}
			return false;
		}

		int targetAmount = requestedAmount > 0
			? Math.max(4, Math.min(32, requestedAmount))
			: type.defaultAmount;

		ServerLevel level = player.level();
		if (playerJobs.isEmpty()) {
			cleanupStaleDrones(player);
		}

		Allay drone = EntityTypes.ALLAY.create(level, EntitySpawnReason.COMMAND);
		if (drone == null) {
			return false;
		}

		double sideOffset = (playerJobs.size() - 1) * 0.9;
		Vec3 spawnPos = new Vec3(player.getX() + sideOffset, player.getY() + 1.9, player.getZ());
		drone.setPermanentlyInvulnerable(true);
		drone.setNoAi(true);
		drone.setNoGravity(true);
		drone.setSilent(true);
		drone.setPersistenceRequired();
		drone.setCustomName(Component.literal(type.droneName).withStyle(type.color, ChatFormatting.BOLD));
		drone.setCustomNameVisible(true);
		drone.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(type.tool));
		drone.addTag(TAG_PREFIX + playerId);
		drone.snapTo(spawnPos.x, spawnPos.y, spawnPos.z, player.getYRot(), 0.0f);
		level.addFreshEntity(drone);

		Mode mode = continuous ? Mode.CONTINUOUS : Mode.ONE_SHOT;
		GatherJob job = new GatherJob(playerId, level, drone, type, targetAmount, mode);
		playerJobs.add(job);

		if (!silentVoice) {
			String modeNote = continuous
				? (type == ResourceType.WOOD
					? " en modo continuo (replantando árboles y pausando si se llena el almacén)"
					: " en modo continuo (pausando automáticamente si se llena el almacén)")
				: " (lote de " + targetAmount + ")";
			sendMsg(player, ChatFormatting.GREEN,
				type.droneName + " desplegado para " + type.label + modeNote + ".");
		}
		reportFleet(monitor, player, job, "TRABAJANDO",
			(continuous ? "Recolección continua de " : "Lote de ") + type.label, false, brain, muted);
		updateProgressOverlay(player, playerJobs);
		return true;
	}

	/**
	 * Stops all active gathering drones for the player.
	 */
	public boolean stopGather(ServerPlayer player, boolean silentVoice) {
		List<GatherJob> playerJobs = this.jobs.get(player.getUUID());
		if (playerJobs == null || playerJobs.isEmpty()) {
			if (!silentVoice) {
				sendMsg(player, ChatFormatting.YELLOW, "No hay ningún dron extractor activo ahora mismo.");
			}
			return false;
		}
		for (GatherJob job : playerJobs) {
			job.stopping = true;
			job.targetBlock = null;
			job.phase = Phase.RETURNING;
			job.phaseTicks = 0;
		}
		if (!silentVoice) {
			sendMsg(player, ChatFormatting.YELLOW, "Llamando a los drones extractores de vuelta para guardar carga.");
		}
		return true;
	}

	/**
	 * Stops only the gathering drone matching the given resource type.
	 */
	public boolean stopGatherResource(ServerPlayer player, ResourceType type, boolean silentVoice) {
		List<GatherJob> playerJobs = this.jobs.get(player.getUUID());
		if (playerJobs == null || playerJobs.isEmpty()) {
			if (!silentVoice) {
				sendMsg(player, ChatFormatting.YELLOW, "Ese dron extractor no está activo.");
			}
			return false;
		}
		boolean found = false;
		for (GatherJob job : playerJobs) {
			if (job.type == type) {
				job.stopping = true;
				job.targetBlock = null;
				job.phase = Phase.RETURNING;
				job.phaseTicks = 0;
				found = true;
			}
		}
		if (!silentVoice) {
			sendMsg(player, found ? ChatFormatting.YELLOW : ChatFormatting.GRAY,
				found ? "Deteniendo al " + type.droneName + " (" + type.label + ")." : "No hay dron activo recogiendo " + type.label + ".");
		}
		return found;
	}

	/**
	 * Returns true if any active job is finite ONE_SHOT (continuous drones never block the Orchestrator).
	 */
	public boolean hasBlockingJobs(UUID playerId) {
		List<GatherJob> list = this.jobs.get(playerId);
		if (list == null) {
			return false;
		}
		for (GatherJob job : list) {
			if (job.mode == Mode.ONE_SHOT) {
				return true;
			}
		}
		return false;
	}

	/**
	 * Returns true if any active extractor is currently actively gathering the specified resource without pause.
	 */
	public boolean isGatheringResource(UUID playerId, ResourceType type) {
		List<GatherJob> list = this.jobs.get(playerId);
		if (list == null) {
			return false;
		}
		for (GatherJob job : list) {
			if (job.type == type
				&& !job.stopping
				&& job.phase != Phase.WAITING_FOR_SPACE
				&& job.phase != Phase.WAITING_FOR_REGROWTH) {
				return true;
			}
		}
		return false;
	}

	public boolean hasActiveJobs(UUID playerId) {
		List<GatherJob> list = this.jobs.get(playerId);
		return list != null && !list.isEmpty();
	}

	public void tick(
		MinecraftServer server,
		SparkyDepot depot,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		Predicate<ServerPlayer> isMuted
	) {
		for (UUID playerId : List.copyOf(this.jobs.keySet())) {
			List<GatherJob> playerJobs = this.jobs.get(playerId);
			if (playerJobs == null || playerJobs.isEmpty()) {
				this.jobs.remove(playerId);
				continue;
			}

			ServerPlayer player = server.getPlayerList().getPlayer(playerId);
			boolean muted = player != null && isMuted != null && isMuted.test(player);
			Iterator<GatherJob> it = playerJobs.iterator();

			while (it.hasNext()) {
				GatherJob job = it.next();
				if (player == null || player.level() != job.level || job.drone.isRemoved() || !job.drone.isAlive()) {
					if (!job.drone.isRemoved()) {
						job.drone.discard();
					}
					it.remove();
					continue;
				}

				job.ticksAlive++;
				job.cycleTicks++;
				if (job.cycleTicks > 3600 && job.phase != Phase.RETURNING && job.phase != Phase.WAITING_FOR_SPACE && job.phase != Phase.WAITING_FOR_REGROWTH) {
					job.phase = Phase.RETURNING;
					job.phaseTicks = 0;
				}

				BlockPos depotPos = depot != null ? depot.getDepotDropoffPos(player) : null;
				BlockPos searchAnchor = depotPos != null ? depotPos : player.blockPosition();
				int maxCap = job.type == ResourceType.WOOD ? MAX_WOOD_RADIUS_XZ : MAX_MINERAL_RADIUS_XZ;
				int effectiveMaxRadius = Math.min(maxCap, Math.max(48, server.getPlayerList().getViewDistance() * 16 - 8));

				switch (job.phase) {
					case SEARCHING -> handleSearching(player, job, searchAnchor, effectiveMaxRadius, monitor, brain, muted);
					case MOVING_TO_BLOCK -> handleMovingToBlock(job);
					case MINING -> handleMining(job, player, playerJobs);
					case RETURNING -> {
						if (handleReturning(player, job, depot, depotPos, monitor, brain, muted)) {
							it.remove();
						}
					}
					case WAITING_FOR_SPACE -> handleWaitingForSpace(player, job, depot, depotPos, monitor, brain, muted);
					case WAITING_FOR_REGROWTH -> handleWaitingForRegrowth(player, job, searchAnchor, monitor, brain, muted);
				}
			}

			if (playerJobs.isEmpty()) {
				this.jobs.remove(playerId);
			}
		}
	}

	private static void handleSearching(
		ServerPlayer player,
		GatherJob job,
		BlockPos anchor,
		int effectiveMaxRadius,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		boolean muted
	) {
		if (job.collected >= job.targetAmount) {
			job.phase = Phase.RETURNING;
			job.phaseTicks = 0;
			reportFleet(monitor, player, job, "VOLVIENDO_A_BASE", "Lote de " + job.collected + " listo para descargar", false, brain, muted);
			return;
		}

		int endRing = Math.min(effectiveMaxRadius, job.scanRing + RINGS_PER_TICK - 1);
		BlockPos found = findTargetInRingRange(job.level, anchor, job.drone.blockPosition(), job.type, job.scanRing, endRing);
		if (found != null) {
			job.scanRing = 1;
			job.targetBlock = found;
			job.phase = Phase.MOVING_TO_BLOCK;
			job.phaseTicks = 0;
			return;
		}

		job.scanRing = endRing + 1;
		if (job.scanRing > effectiveMaxRadius) {
			if (!job.cargo.isEmpty()) {
				job.scanRing = 1;
				job.phase = Phase.RETURNING;
				job.phaseTicks = 0;
				return;
			}
			if (job.mode == Mode.CONTINUOUS && !job.stopping) {
				job.scanRing = 1;
				job.phase = Phase.WAITING_FOR_REGROWTH;
				job.phaseTicks = 0;
				reportFleet(monitor, player, job, "PAUSADO",
					"Sin " + job.type.label + " natural en " + effectiveMaxRadius + " bloques; esperando rebrote.", true, brain, muted);
			} else {
				job.scanRing = 1;
				job.phase = Phase.RETURNING;
				job.phaseTicks = 0;
			}
		}
	}

	private static void handleMovingToBlock(GatherJob job) {
		if (job.targetBlock == null || !job.level.isLoaded(job.targetBlock) || !isValidTarget(job.level, job.targetBlock, job.type)) {
			job.phase = Phase.SEARCHING;
			job.scanRing = 1;
			return;
		}
		Vec3 dest = new Vec3(job.targetBlock.getX() + 0.5, job.targetBlock.getY() + 0.85, job.targetBlock.getZ() + 0.5);
		boolean arrived = moveTowards(job.drone, dest, 0.9);
		if (job.ticksAlive % 3 == 0) {
			job.level.sendParticles(ParticleTypes.END_ROD, job.drone.getX(), job.drone.getY() + 0.25, job.drone.getZ(), 1, 0.05, 0.05, 0.05, 0.0);
		}
		job.phaseTicks++;
		if (arrived || job.phaseTicks > 220) {
			job.phase = Phase.MINING;
			job.phaseTicks = 0;
		}
	}

	private void handleMining(GatherJob job, ServerPlayer player, List<GatherJob> playerJobs) {
		if (job.targetBlock == null || !job.level.isLoaded(job.targetBlock) || !isValidTarget(job.level, job.targetBlock, job.type)) {
			job.phase = Phase.SEARCHING;
			job.scanRing = 1;
			return;
		}
		job.phaseTicks++;
		if (job.phaseTicks % 3 == 0) {
			job.level.sendParticles(
				ParticleTypes.ELECTRIC_SPARK,
				job.targetBlock.getX() + 0.5,
				job.targetBlock.getY() + 0.5,
				job.targetBlock.getZ() + 0.5,
				4,
				0.25,
				0.25,
				0.25,
				0.02
			);
		}
		if (job.phaseTicks >= 8) {
			harvestBlock(job, player, playerJobs);
			job.targetBlock = null;
			job.phase = (job.collected >= job.targetAmount) ? Phase.RETURNING : Phase.SEARCHING;
			job.phaseTicks = 0;
		}
	}

	private static boolean handleReturning(
		ServerPlayer player,
		GatherJob job,
		SparkyDepot depot,
		BlockPos depotPos,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		boolean muted
	) {
		Vec3 dropDest = depotPos != null
			? new Vec3(depotPos.getX() + 0.5, depotPos.getY() + 1.35, depotPos.getZ() + 0.5)
			: new Vec3(player.getX(), player.getY() + 1.5, player.getZ());
		boolean arrived = moveTowards(job.drone, dropDest, 1.0);
		job.phaseTicks++;
		if (!arrived && job.phaseTicks <= 220) {
			return false;
		}

		Map<Item, Integer> leftoverMap = new LinkedHashMap<>();
		int storedInChest = 0;
		int deliveredToPlayer = 0;

		for (Map.Entry<Item, Integer> entry : job.cargo.entrySet()) {
			int remaining = entry.getValue();
			while (remaining > 0) {
				int stackCount = Math.min(64, remaining);
				ItemStack stack = new ItemStack(entry.getKey(), stackCount);
				remaining -= stackCount;

				if (depot != null && depotPos != null) {
					ItemStack rem = depot.depositToDepot(player, stack);
					storedInChest += (stackCount - rem.getCount());
					if (!rem.isEmpty()) {
						if (job.stopping) {
							deliveredToPlayer += rem.getCount();
							if (!player.getInventory().add(rem)) {
								player.spawnAtLocation(player.level(), rem);
							}
						} else {
							leftoverMap.merge(rem.getItem(), rem.getCount(), Integer::sum);
						}
					}
				} else {
					int inserted = insertIntoPlayerNoDrop(player, stack);
					deliveredToPlayer += inserted;
					int remCount = stackCount - inserted;
					if (remCount > 0) {
						if (job.stopping) {
							ItemStack drop = new ItemStack(entry.getKey(), remCount);
							deliveredToPlayer += remCount;
							player.spawnAtLocation(player.level(), drop);
						} else {
							leftoverMap.merge(entry.getKey(), remCount, Integer::sum);
						}
					}
				}
			}
		}

		job.cargo.clear();
		job.cargo.putAll(leftoverMap);
		job.totalDelivered += (storedInChest + deliveredToPlayer);

		int cycleItems = storedInChest + deliveredToPlayer;
		if (cycleItems > 0) {
			Vec3 fxPos = depotPos != null
				? new Vec3(depotPos.getX() + 0.5, depotPos.getY() + 1.1, depotPos.getZ() + 0.5)
				: new Vec3(player.getX(), player.getY() + 1.4, player.getZ());
			job.level.playSound(null, player.blockPosition(), SoundEvents.ITEM_PICKUP, SoundSource.PLAYERS, 0.85f, 1.15f);
			job.level.sendParticles(ParticleTypes.HAPPY_VILLAGER, fxPos.x, fxPos.y, fxPos.z, 10, 0.45, 0.4, 0.45, 0.05);

			String replantNote = job.replantedCount > 0 ? " (replantados " + job.replantedCount + " brotes)" : "";
			String destLabel = depotPos != null
				? "ha guardado " + storedInChest + " de " + job.type.label + " en los cofres de la base" + replantNote
				: "te ha entregado " + deliveredToPlayer + " de " + job.type.label + replantNote;
			sendMsg(player, ChatFormatting.GREEN, job.type.droneName + " " + destLabel + ".");
			player.sendOverlayMessage(Component.literal(job.type.droneName + ": +" + cycleItems + " " + job.type.label)
				.withStyle(ChatFormatting.GREEN));
		}

		if (!job.cargo.isEmpty() && !job.stopping) {
			job.phase = Phase.WAITING_FOR_SPACE;
			job.phaseTicks = 0;
			String fullReason;
			if (depot != null && depotPos != null) {
				SparkyDepot.StorageStats stats = depot.getStorageStats(player);
				fullReason = "Cofres de la base llenos (" + stats.usedSlots() + "/" + stats.totalSlots()
					+ " huecos). Amplía cofres o vacía espacio.";
			} else {
				fullReason = "Inventario lleno y sin estación de cofres. Monta la estación o vacía espacio.";
			}
			reportFleet(monitor, player, job, "PAUSADO", fullReason, true, brain, muted);
			return false;
		}

		if (job.mode == Mode.ONE_SHOT || job.stopping) {
			String doneReason = job.stopping
				? "Detenido por el jugador (total guardado: " + job.totalDelivered + ")"
				: "Entregó " + cycleItems + " de " + job.type.label;
			reportFleet(monitor, player, job, job.stopping ? "INACTIVO" : "COMPLETADO", doneReason, false, brain, muted);
			if (!job.drone.isRemoved()) {
				job.drone.discard();
			}
			return true;
		}

		job.collected = 0;
		job.replantedCount = 0;
		job.cycleTicks = 0;
		job.scanRing = 1;

		if (!hasDestinationSpace(player, job.type.defaultDropItem, depot, depotPos)) {
			job.phase = Phase.WAITING_FOR_SPACE;
			job.phaseTicks = 0;
			String fullReason = (depot != null && depotPos != null)
				? "Cofres de la base llenos (" + depot.getStorageStats(player).usedSlots() + "/" + depot.getStorageStats(player).totalSlots() + " huecos)."
				: "Inventario lleno y sin estación de cofres.";
			reportFleet(monitor, player, job, "PAUSADO", fullReason, true, brain, muted);
			return false;
		}

		job.phase = Phase.SEARCHING;
		job.phaseTicks = 0;
		reportFleet(monitor, player, job, "TRABAJANDO", "Buscando siguiente lote de " + job.type.label, false, brain, muted);
		return false;
	}

	private static void handleWaitingForSpace(
		ServerPlayer player,
		GatherJob job,
		SparkyDepot depot,
		BlockPos depotPos,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		boolean muted
	) {
		Vec3 hoverTarget = depotPos != null
			? new Vec3(depotPos.getX() + 0.5, depotPos.getY() + 2.3 + Math.sin(job.ticksAlive * 0.09) * 0.2, depotPos.getZ() + 0.5)
			: new Vec3(player.getX(), player.getY() + 2.3 + Math.sin(job.ticksAlive * 0.09) * 0.2, player.getZ());
		moveTowards(job.drone, hoverTarget, 0.45);
		job.phaseTicks++;
		if (job.phaseTicks % 40 != 0) {
			return;
		}

		Item checkItem = job.cargo.isEmpty()
			? job.type.defaultDropItem
			: job.cargo.keySet().iterator().next();
		if (hasDestinationSpace(player, checkItem, depot, depotPos)) {
			reportFleet(monitor, player, job, "TRABAJANDO",
				"Espacio libre detectado; reanudando extracción de " + job.type.label + ".", true, brain, muted);
			job.phaseTicks = 0;
			if (!job.cargo.isEmpty()) {
				job.phase = Phase.RETURNING;
			} else {
				job.collected = 0;
				job.cycleTicks = 0;
				job.scanRing = 1;
				job.phase = Phase.SEARCHING;
			}
		}
	}

	private static void handleWaitingForRegrowth(
		ServerPlayer player,
		GatherJob job,
		BlockPos anchor,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		boolean muted
	) {
		Vec3 hoverTarget = new Vec3(
			anchor.getX() + Math.cos(job.ticksAlive * 0.05) * 1.4,
			anchor.getY() + 2.5 + Math.sin(job.ticksAlive * 0.09) * 0.2,
			anchor.getZ() + Math.sin(job.ticksAlive * 0.05) * 1.4
		);
		moveTowards(job.drone, hoverTarget, 0.45);
		job.phaseTicks++;
		if (job.phaseTicks >= 200) {
			job.phaseTicks = 0;
			job.scanRing = 1;
			job.phase = Phase.SEARCHING;
			reportFleet(monitor, player, job, "TRABAJANDO", "Escaneando rebrote de " + job.type.label, false, brain, muted);
		}
	}

	public String describeStatus(UUID playerId) {
		List<GatherJob> list = this.jobs.get(playerId);
		if (list == null || list.isEmpty()) {
			return "inactivo";
		}
		StringBuilder sb = new StringBuilder();
		for (int i = 0; i < list.size(); i++) {
			GatherJob job = list.get(i);
			if (i > 0) {
				sb.append(" | ");
			}
			sb.append(job.type.droneName).append(" ").append(job.type.label)
				.append(job.mode == Mode.CONTINUOUS ? " [continuo]" : "")
				.append(" (").append(job.phase.name()).append(" ")
				.append(job.collected).append("/").append(job.targetAmount).append(")");
		}
		return sb.toString();
	}

	public void onPlayerDisconnect(ServerPlayer player) {
		List<GatherJob> list = this.jobs.remove(player.getUUID());
		if (list != null) {
			for (GatherJob job : list) {
				if (!job.drone.isRemoved()) {
					job.drone.discard();
				}
			}
		}
	}

	public void clearAll() {
		for (List<GatherJob> list : this.jobs.values()) {
			for (GatherJob job : list) {
				if (!job.drone.isRemoved()) {
					job.drone.discard();
				}
			}
		}
		this.jobs.clear();
	}

	private void harvestBlock(GatherJob job, ServerPlayer player, List<GatherJob> playerJobs) {
		BlockState state = job.level.getBlockState(job.targetBlock);
		Item dropItem = switch (job.type) {
			case WOOD -> state.getBlock().asItem();
			case STONE -> Items.COBBLESTONE;
			case COAL -> Items.COAL;
			case IRON -> Items.RAW_IRON;
		};

		BlockState replacement = Blocks.AIR.defaultBlockState();
		boolean replanted = false;
		if (job.type == ResourceType.WOOD && isPlantableSoil(job.level.getBlockState(job.targetBlock.below()))) {
			Block sapling = saplingForLog(state.getBlock());
			if (sapling != null) {
				replacement = sapling.defaultBlockState();
				replanted = true;
			}
		}

		job.level.setBlock(job.targetBlock, replacement, Block.UPDATE_ALL);
		job.level.playSound(
			null,
			job.targetBlock,
			job.type == ResourceType.WOOD ? SoundEvents.WOOD_BREAK : SoundEvents.STONE_BREAK,
			SoundSource.BLOCKS,
			0.7f,
			1.05f
		);
		if (replanted) {
			job.replantedCount++;
			job.level.playSound(null, job.targetBlock, SoundEvents.CROP_PLANTED, SoundSource.BLOCKS, 0.6f, 1.15f);
			job.level.sendParticles(ParticleTypes.HAPPY_VILLAGER,
				job.targetBlock.getX() + 0.5, job.targetBlock.getY() + 0.4, job.targetBlock.getZ() + 0.5,
				4, 0.2, 0.2, 0.2, 0.02);
		}
		if (dropItem != Items.AIR) {
			job.cargo.merge(dropItem, 1, Integer::sum);
		}
		job.collected++;
		updateProgressOverlay(player, playerJobs);
	}

	private static boolean isPlantableSoil(BlockState state) {
		return state.is(Blocks.GRASS_BLOCK)
			|| state.is(Blocks.DIRT)
			|| state.is(Blocks.PODZOL)
			|| state.is(Blocks.COARSE_DIRT)
			|| state.is(Blocks.ROOTED_DIRT)
			|| state.is(Blocks.MOSS_BLOCK);
	}

	private static Block saplingForLog(Block logBlock) {
		if (logBlock == Blocks.BIRCH_LOG || logBlock == Blocks.STRIPPED_BIRCH_LOG) {
			return Blocks.BIRCH_SAPLING;
		}
		if (logBlock == Blocks.SPRUCE_LOG || logBlock == Blocks.STRIPPED_SPRUCE_LOG) {
			return Blocks.SPRUCE_SAPLING;
		}
		if (logBlock == Blocks.JUNGLE_LOG || logBlock == Blocks.STRIPPED_JUNGLE_LOG) {
			return Blocks.JUNGLE_SAPLING;
		}
		if (logBlock == Blocks.ACACIA_LOG || logBlock == Blocks.STRIPPED_ACACIA_LOG) {
			return Blocks.ACACIA_SAPLING;
		}
		if (logBlock == Blocks.DARK_OAK_LOG || logBlock == Blocks.STRIPPED_DARK_OAK_LOG) {
			return Blocks.DARK_OAK_SAPLING;
		}
		if (logBlock == Blocks.CHERRY_LOG || logBlock == Blocks.STRIPPED_CHERRY_LOG) {
			return Blocks.CHERRY_SAPLING;
		}
		if (logBlock == Blocks.PALE_OAK_LOG || logBlock == Blocks.STRIPPED_PALE_OAK_LOG) {
			return Blocks.PALE_OAK_SAPLING;
		}
		return Blocks.OAK_SAPLING;
	}

	private static boolean hasDestinationSpace(ServerPlayer player, Item item, SparkyDepot depot, BlockPos depotPos) {
		if (depot != null && depotPos != null) {
			return depot.hasSpaceForItem(player, item);
		}
		return SparkyDepot.playerHasSpaceForItem(player, item);
	}

	private static int insertIntoPlayerNoDrop(ServerPlayer player, ItemStack incoming) {
		var inv = player.getInventory();
		int mainSlots = Math.min(36, inv.getContainerSize());
		int remaining = incoming.getCount();
		for (int i = 0; i < mainSlots && remaining > 0; i++) {
			ItemStack slot = inv.getItem(i);
			if (!slot.isEmpty() && ItemStack.isSameItemSameComponents(slot, incoming)) {
				int space = slot.getMaxStackSize() - slot.getCount();
				if (space > 0) {
					int add = Math.min(space, remaining);
					slot.grow(add);
					remaining -= add;
				}
			}
		}
		for (int i = 0; i < mainSlots && remaining > 0; i++) {
			ItemStack slot = inv.getItem(i);
			if (slot.isEmpty()) {
				int add = Math.min(incoming.getMaxStackSize(), remaining);
				inv.setItem(i, incoming.copyWithCount(add));
				remaining -= add;
			}
		}
		return incoming.getCount() - remaining;
	}

	private static void updateProgressOverlay(ServerPlayer player, List<GatherJob> playerJobs) {
		StringBuilder sb = new StringBuilder();
		for (int i = 0; i < playerJobs.size(); i++) {
			GatherJob j = playerJobs.get(i);
			if (i > 0) {
				sb.append(" | ");
			}
			sb.append(j.type.label).append(" ").append(j.collected).append("/").append(j.targetAmount);
		}
		player.sendOverlayMessage(Component.literal("Flota: " + sb).withStyle(ChatFormatting.GOLD));
	}

	private static BlockPos findTargetInRingRange(
		ServerLevel level,
		BlockPos anchor,
		BlockPos dronePos,
		ResourceType type,
		int startRing,
		int endRing
	) {
		BlockPos.MutableBlockPos cursor = new BlockPos.MutableBlockPos();
		for (int r = Math.max(1, startRing); r <= endRing; r++) {
			BlockPos bestInRing = null;
			double bestDistSq = Double.MAX_VALUE;

			for (int dx = -r; dx <= r; dx++) {
				for (int dz = -r; dz <= r; dz++) {
					if (Math.abs(dx) < r && Math.abs(dz) < r) {
						continue;
					}
					int x = anchor.getX() + dx;
					int z = anchor.getZ() + dz;
					cursor.set(x, anchor.getY(), z);
					if (!level.isLoaded(cursor)) {
						continue;
					}

					if (type == ResourceType.WOOD) {
						int topY = level.getHeight(Heightmap.Types.WORLD_SURFACE, x, z);
						if (topY < anchor.getY() - 28 || topY > anchor.getY() + 42) {
							continue;
						}
						int minY = Math.max(level.getMinY(), topY - 20);
						for (int y = topY; y >= minY; y--) {
							cursor.set(x, y, z);
							if (!level.isLoaded(cursor) || !isValidTarget(level, cursor, type)) {
								continue;
							}
							double distSq = cursor.distSqr(dronePos);
							if (distSq < bestDistSq) {
								bestDistSq = distSq;
								bestInRing = cursor.immutable();
							}
						}
					} else {
						for (int dy = -MINERAL_SEARCH_RADIUS_Y; dy <= 12; dy++) {
							cursor.set(x, anchor.getY() + dy, z);
							if (!level.isLoaded(cursor) || !isValidTarget(level, cursor, type)) {
								continue;
							}
							double distSq = cursor.distSqr(dronePos);
							if (distSq < bestDistSq) {
								bestDistSq = distSq;
								bestInRing = cursor.immutable();
							}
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

	private static boolean isValidTarget(ServerLevel level, BlockPos pos, ResourceType type) {
		BlockState state = level.getBlockState(pos);
		if (state.isAir()) {
			return false;
		}
		return switch (type) {
			case WOOD -> state.is(BlockTags.LOGS) && !isNearPlayerStructure(level, pos);
			case STONE -> state.is(Blocks.STONE)
				|| state.is(Blocks.DEEPSLATE)
				|| state.is(Blocks.ANDESITE)
				|| state.is(Blocks.DIORITE)
				|| state.is(Blocks.GRANITE);
			case COAL -> state.is(Blocks.COAL_ORE) || state.is(Blocks.DEEPSLATE_COAL_ORE);
			case IRON -> state.is(Blocks.IRON_ORE) || state.is(Blocks.DEEPSLATE_IRON_ORE);
		};
	}

	private static boolean isNearPlayerStructure(ServerLevel level, BlockPos pos) {
		BlockPos.MutableBlockPos check = new BlockPos.MutableBlockPos();
		for (int dx = -2; dx <= 2; dx++) {
			for (int dy = -2; dy <= 2; dy++) {
				for (int dz = -2; dz <= 2; dz++) {
					check.set(pos.getX() + dx, pos.getY() + dy, pos.getZ() + dz);
					BlockState neighbor = level.getBlockState(check);
					if (neighbor.is(Blocks.OAK_PLANKS)
						|| neighbor.is(Blocks.SPRUCE_STAIRS)
						|| neighbor.is(Blocks.STONE_BRICKS)
						|| neighbor.is(Blocks.GLASS_PANE)
						|| neighbor.is(Blocks.OAK_DOOR)
						|| neighbor.is(Blocks.OAK_FENCE)
						|| neighbor.is(Blocks.OAK_FENCE_GATE)
						|| neighbor.is(Blocks.CRAFTING_TABLE)
						|| neighbor.is(Blocks.CHEST)
						|| neighbor.is(Blocks.FURNACE)
						|| neighbor.is(Blocks.TORCH)
						|| neighbor.is(Blocks.LANTERN)
						|| neighbor.is(Blocks.LADDER)) {
						return true;
					}
				}
			}
		}
		return false;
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
			new AABB(player.blockPosition()).inflate(160.0),
			entity -> entity.entityTags().contains(tag)
		);
		for (Allay old : stale) {
			old.discard();
		}
	}

	private static void reportFleet(
		SparkyFleetMonitor monitor,
		ServerPlayer player,
		GatherJob job,
		String state,
		String reason,
		boolean proactive,
		SparkyBrainClient brain,
		boolean muted
	) {
		if (monitor == null) {
			return;
		}
		String roleKey = job.type == ResourceType.WOOD ? "lenador" : ("minero_" + job.type.name().toLowerCase());
		monitor.report(player, roleKey, job.type.droneName + " (" + job.type.label + ")",
			state, job.mode == Mode.CONTINUOUS ? "Continuo " + job.type.label : "Lote " + job.type.label,
			reason, job.totalDelivered + job.collected, proactive, brain, muted);
	}

	private static void sendMsg(ServerPlayer player, ChatFormatting color, String msg) {
		player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y.] ")
			.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
			.append(Component.literal(msg).withStyle(color)));
	}

	private static final class GatherJob {
		final UUID playerId;
		final ServerLevel level;
		final Allay drone;
		final ResourceType type;
		final int targetAmount;
		final Map<Item, Integer> cargo = new LinkedHashMap<>();
		Mode mode;
		Phase phase = Phase.SEARCHING;
		BlockPos targetBlock;
		int scanRing = 1;
		int collected;
		int replantedCount;
		int totalDelivered;
		int phaseTicks;
		int ticksAlive;
		int cycleTicks;
		boolean stopping;

		GatherJob(UUID playerId, ServerLevel level, Allay drone, ResourceType type, int targetAmount, Mode mode) {
			this.playerId = playerId;
			this.level = level;
			this.drone = drone;
			this.type = type;
			this.targetAmount = targetAmount;
			this.mode = mode;
		}
	}
}
