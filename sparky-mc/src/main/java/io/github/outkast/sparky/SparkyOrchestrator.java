package io.github.outkast.sparky;

import net.minecraft.ChatFormatting;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.item.Items;

import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Predicate;

/**
 * Self-healing multi-drone orchestrator assigning parallel gatherers, auto-recovery waves, flattener, and builders.
 */
public final class SparkyOrchestrator {
	private static final int MAX_AUTO_GATHER_RETRIES = 4;

	private enum SessionState {
		PENDING_APPROVAL,
		RUNNING,
		WAITING_FOR_RESOURCES
	}

	public record PlanStep(String action, int amount, String item, boolean parallel, String desc) {
	}

	private static final class OrchestratorSession {
		final String title;
		final List<PlanStep> steps;
		int nextIndex;
		SessionState state;
		boolean currentWaveDispatched;
		int waitTicks;
		int autoGatherRetries;
		int lastObservedResourceTotal = -1;
		boolean awaitingRecoveryDrone;
		int pauseCheckTicks;

		OrchestratorSession(String title, List<PlanStep> steps, SessionState state) {
			this.title = title;
			this.steps = new ArrayList<>(steps);
			this.state = state;
		}
	}

	private final Map<UUID, OrchestratorSession> sessions = new ConcurrentHashMap<>();

	/**
	 * Registers a multi-step plan (or prepends gather waves onto a paused plan waiting for materials).
	 */
	public void submitPlan(
		ServerPlayer player,
		String title,
		List<PlanStep> steps,
		boolean autoStart,
		SparkyDepot depot,
		SparkyShelterBuilder builder,
		SparkyGatherer gatherer,
		SparkyFarmer farmer,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		Predicate<ServerPlayer> isMuted
	) {
		if (steps == null || steps.isEmpty()) {
			return;
		}
		UUID playerId = player.getUUID();
		OrchestratorSession existing = this.sessions.get(playerId);
		if (existing != null
			&& existing.state == SessionState.WAITING_FOR_RESOURCES
			&& existing.nextIndex < existing.steps.size()
			&& steps.stream().allMatch(s -> isGatherAction(s.action()))) {
			List<PlanStep> merged = new ArrayList<>(steps);
			merged.addAll(existing.steps.subList(existing.nextIndex, existing.steps.size()));
			OrchestratorSession mergedSession = new OrchestratorSession(
				existing.title,
				merged,
				autoStart ? SessionState.RUNNING : SessionState.PENDING_APPROVAL
			);
			this.sessions.put(playerId, mergedSession);
			sendMsg(player, ChatFormatting.GREEN,
				"Añado la recolección al plan pausado '" + existing.title + "' y retomaré las obras pendientes al terminar.");
			if (autoStart) {
				dispatchNextWave(player, mergedSession, depot, builder, gatherer, farmer, monitor, brain, isMuted);
			} else {
				sendMsg(player, ChatFormatting.YELLOW, "Plan actualizado. Escribe 'adelante' para continuar o 'cancela el plan' para descartarlo.");
			}
			return;
		}

		String cleanTitle = (title == null || title.isBlank()) ? "Plan de operaciones" : title.trim();
		OrchestratorSession session = new OrchestratorSession(
			cleanTitle,
			steps,
			autoStart ? SessionState.RUNNING : SessionState.PENDING_APPROVAL
		);
		this.sessions.put(playerId, session);

		sendHeader(player, "Plan [" + cleanTitle + "] (" + steps.size() + " pasos):");
		for (int i = 0; i < steps.size(); i++) {
			PlanStep s = steps.get(i);
			String label = (s.desc() != null && !s.desc().isBlank()) ? s.desc() : s.action();
			String tag = s.parallel() ? " [paralelo]" : "";
			player.sendSystemMessage(Component.literal("  [" + (i + 1) + "] " + label + tag).withStyle(ChatFormatting.GRAY));
		}

		if (autoStart) {
			dispatchNextWave(player, session, depot, builder, gatherer, farmer, monitor, brain, isMuted);
		} else {
			sendMsg(player, ChatFormatting.YELLOW, "Plan listo. Escribe 'adelante' para ejecutarlo o 'cancela el plan' para descartarlo.");
		}
	}

	/**
	 * Starts a previously proposed plan or resumes a plan paused for materials.
	 */
	public boolean startPendingPlan(
		ServerPlayer player,
		SparkyDepot depot,
		SparkyShelterBuilder builder,
		SparkyGatherer gatherer,
		SparkyFarmer farmer,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		Predicate<ServerPlayer> isMuted
	) {
		OrchestratorSession session = this.sessions.get(player.getUUID());
		if (session == null) {
			sendMsg(player, ChatFormatting.YELLOW, "No hay ningún plan pendiente esperando confirmación.");
			return false;
		}
		if (session.state == SessionState.RUNNING) {
			sendMsg(player, ChatFormatting.AQUA, "El plan ya está en marcha (" + session.nextIndex + "/" + session.steps.size() + ").");
			return false;
		}
		session.autoGatherRetries = 0;
		session.awaitingRecoveryDrone = false;
		session.lastObservedResourceTotal = -1;
		session.pauseCheckTicks = 0;
		session.state = SessionState.RUNNING;
		dispatchNextWave(player, session, depot, builder, gatherer, farmer, monitor, brain, isMuted);
		return true;
	}

	/**
	 * Cancels the active or paused plan and recalls active gathering drones.
	 */
	public boolean cancelPlan(ServerPlayer player, SparkyGatherer gatherer, SparkyFarmer farmer) {
		OrchestratorSession removed = this.sessions.remove(player.getUUID());
		if (removed == null) {
			sendMsg(player, ChatFormatting.YELLOW, "No hay ningún plan activo ahora mismo.");
			return false;
		}
		if (gatherer != null && gatherer.hasActiveJobs(player.getUUID())) {
			gatherer.stopGather(player, true);
		}
		if (farmer != null && farmer.hasBlockingJob(player.getUUID())) {
			farmer.stopFarmer(player, true);
		}
		sendMsg(player, ChatFormatting.YELLOW, "Plan '" + removed.title + "' cancelado.");
		return true;
	}

	public String describeStatus(UUID playerId) {
		OrchestratorSession session = this.sessions.get(playerId);
		if (session == null) {
			return "sin plan activo";
		}
		String stateLabel = switch (session.state) {
			case RUNNING -> "ejecutando";
			case PENDING_APPROVAL -> "esperando aprobación";
			case WAITING_FOR_RESOURCES -> "pausado por materiales";
		};
		return stateLabel + " '" + session.title + "' paso " + session.nextIndex + "/" + session.steps.size();
	}

	public void sendStatus(ServerPlayer player) {
		sendMsg(player, ChatFormatting.AQUA, "Orquestador: " + describeStatus(player.getUUID()));
	}

	/**
	 * Advances active orchestration plans and auto-resumes paused plans once materials become available.
	 */
	public void tick(
		MinecraftServer server,
		SparkyDepot depot,
		SparkyShelterBuilder builder,
		SparkyGatherer gatherer,
		SparkyFarmer farmer,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		Predicate<ServerPlayer> isMuted
	) {
		Iterator<Map.Entry<UUID, OrchestratorSession>> it = this.sessions.entrySet().iterator();
		while (it.hasNext()) {
			Map.Entry<UUID, OrchestratorSession> entry = it.next();
			UUID playerId = entry.getKey();
			OrchestratorSession session = entry.getValue();
			if (session.state == SessionState.PENDING_APPROVAL) {
				continue;
			}

			ServerPlayer player = server.getPlayerList().getPlayer(playerId);
			if (player == null) {
				it.remove();
				continue;
			}

			boolean busy = builder.hasActiveJob(playerId)
				|| gatherer.hasBlockingJobs(playerId)
				|| (farmer != null && farmer.hasBlockingJob(playerId));
			if (session.state == SessionState.WAITING_FOR_RESOURCES) {
				if (busy) {
					continue;
				}
				session.pauseCheckTicks++;
				if (session.pauseCheckTicks % 20 == 0
					&& session.nextIndex < session.steps.size()
					&& hasResourcesForStep(player, session.steps.get(session.nextIndex), depot, builder)) {
					session.state = SessionState.RUNNING;
					session.autoGatherRetries = 0;
					session.awaitingRecoveryDrone = false;
					session.lastObservedResourceTotal = -1;
					session.pauseCheckTicks = 0;
					sendMsg(player, ChatFormatting.GREEN,
						"¡Materiales listos! Retomando automáticamente '" + session.title
						+ "' en paso [" + (session.nextIndex + 1) + "/" + session.steps.size() + "].");
					dispatchNextWave(player, session, depot, builder, gatherer, farmer, monitor, brain, isMuted);
				}
				continue;
			}

			if (busy) {
				session.waitTicks++;
				if (session.waitTicks % 80 == 0) {
					player.sendOverlayMessage(Component.literal(
						"Orquestador [" + session.nextIndex + "/" + session.steps.size() + "]: trabajando..."
					).withStyle(ChatFormatting.AQUA));
				}
				continue;
			}

			if (session.nextIndex >= session.steps.size()) {
				it.remove();
				player.level().playSound(null, player.blockPosition(), SoundEvents.AMETHYST_BLOCK_CHIME, SoundSource.PLAYERS, 0.9f, 1.25f);
				player.level().sendParticles(ParticleTypes.HAPPY_VILLAGER, player.getX(), player.getY() + 1.5, player.getZ(), 12, 0.5, 0.5, 0.5, 0.05);
				sendMsg(player, ChatFormatting.GOLD, "Plan '" + session.title + "' completado al 100%.");
				player.sendOverlayMessage(Component.literal("Orquestador: Plan completado").withStyle(ChatFormatting.GREEN));
				continue;
			}

			dispatchNextWave(player, session, depot, builder, gatherer, farmer, monitor, brain, isMuted);
		}
	}

	private void dispatchNextWave(
		ServerPlayer player,
		OrchestratorSession session,
		SparkyDepot depot,
		SparkyShelterBuilder builder,
		SparkyGatherer gatherer,
		SparkyFarmer farmer,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		Predicate<ServerPlayer> isMuted
	) {
		session.waitTicks = 0;
		session.currentWaveDispatched = false;
		if (session.nextIndex >= session.steps.size()) {
			return;
		}

		PlanStep first = session.steps.get(session.nextIndex);
		if (!player.isCreative() && handleAutoGatherIfShort(player, session, first, depot, builder, gatherer, monitor, brain, isMuted)) {
			return;
		}

		int waveEnd = session.nextIndex + 1;
		if (first.parallel()) {
			while (waveEnd < session.steps.size()
				&& session.steps.get(waveEnd).parallel()
				&& isGatherAction(first.action())
				&& isGatherAction(session.steps.get(waveEnd).action())
				&& (waveEnd - session.nextIndex) < 3) {
				waveEnd++;
			}
		}

		for (int i = session.nextIndex; i < waveEnd; i++) {
			PlanStep step = session.steps.get(i);
			String label = (step.desc() != null && !step.desc().isBlank()) ? step.desc() : step.action();
			sendMsg(player, ChatFormatting.AQUA,
				"Paso [" + (i + 1) + "/" + session.steps.size() + "]: " + label);
			boolean muted = isMuted != null && isMuted.test(player);
			boolean ok = runSingleStep(player, step, depot, builder, gatherer, farmer, monitor, brain, muted);
			if (!ok && isCriticalBuild(step.action())) {
				session.state = SessionState.WAITING_FOR_RESOURCES;
				session.awaitingRecoveryDrone = false;
				session.pauseCheckTicks = 0;
				sendMsg(player, ChatFormatting.GOLD,
					"Plan en pausa en paso [" + (i + 1) + "] por falta de materiales o espacio. En cuanto los consigas retomaré el plan automáticamente (o di 'cancela el plan').");
				return;
			}
		}

		session.nextIndex = waveEnd;
		session.currentWaveDispatched = true;
	}

	private static boolean handleAutoGatherIfShort(
		ServerPlayer player,
		OrchestratorSession session,
		PlanStep first,
		SparkyDepot depot,
		SparkyShelterBuilder builder,
		SparkyGatherer gatherer,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		Predicate<ServerPlayer> isMuted
	) {
		boolean muted = isMuted != null && isMuted.test(player);
		int woodCost = SparkyShelterBuilder.getPlankCostForAction(first.action());
		if (woodCost > 0) {
			int availWood = depot != null
				? depot.countPlankEquivalentIncludingDepot(player)
				: SparkyShelterBuilder.countPlankEquivalent(player.getInventory());
			if (availWood < woodCost) {
				String label = (first.desc() != null && !first.desc().isBlank()) ? first.desc() : first.action();
				if (gatherer.isGatheringResource(player.getUUID(), SparkyGatherer.ResourceType.WOOD)) {
					session.state = SessionState.WAITING_FOR_RESOURCES;
					session.awaitingRecoveryDrone = false;
					session.pauseCheckTicks = 0;
					sendMsg(player, ChatFormatting.AQUA,
						"Esperando a que el [Dron Leñador] continuo reúna " + woodCost + " tablones para [" + label + "] (actual: " + availWood + ")...");
					return true;
				}
				if ((session.awaitingRecoveryDrone && availWood <= session.lastObservedResourceTotal)
					|| session.autoGatherRetries >= MAX_AUTO_GATHER_RETRIES) {
					session.state = SessionState.WAITING_FOR_RESOURCES;
					session.awaitingRecoveryDrone = false;
					session.pauseCheckTicks = 0;
					sendMsg(player, ChatFormatting.GOLD,
						"Plan en pausa en paso [" + (session.nextIndex + 1) + "/" + session.steps.size() + "]: faltan "
						+ (woodCost - availWood) + " tablones y no quedan árboles accesibles cerca. Acércate a árboles o recoge madera y retomaré el plan automáticamente.");
					return true;
				}
				int missingPlanks = woodCost - availWood;
				int logsToFetch = Math.max(4, Math.min(32, (missingPlanks + 3) / 4 + 2));
				session.autoGatherRetries++;
				session.lastObservedResourceTotal = availWood;
				session.awaitingRecoveryDrone = true;
				sendMsg(player, ChatFormatting.AQUA,
					"Faltan " + missingPlanks + " tablones para [" + label + "]: envío al [Dron Leñador] a por " + logsToFetch + " troncos y retomaré el paso automáticamente.");
				boolean started = gatherer.startGather(player, SparkyGatherer.ResourceType.WOOD, logsToFetch, false, true, monitor, brain, muted);
				if (!started) {
					session.state = SessionState.WAITING_FOR_RESOURCES;
					session.awaitingRecoveryDrone = false;
					session.pauseCheckTicks = 0;
				}
				return true;
			}
			session.autoGatherRetries = 0;
			session.awaitingRecoveryDrone = false;
			session.lastObservedResourceTotal = -1;
			return false;
		}

		if ("flatten_plot".equals(first.action()) || "fill_chasm".equals(first.action())) {
			boolean chasmMode = "fill_chasm".equals(first.action());
			int missingFill = chasmMode
				? builder.estimateMissingFillForChasm(player, first.amount(), false, depot)
				: builder.estimateMissingFillForFlatten(player, first.amount(), false, depot);
			if (missingFill > 0) {
				String label = (first.desc() != null && !first.desc().isBlank()) ? first.desc() : first.action();
				if (gatherer.isGatheringResource(player.getUUID(), SparkyGatherer.ResourceType.STONE)) {
					session.state = SessionState.WAITING_FOR_RESOURCES;
					session.awaitingRecoveryDrone = false;
					session.pauseCheckTicks = 0;
					sendMsg(player, ChatFormatting.AQUA,
						"Esperando a que el [Dron Minero] reúna " + missingFill + " bloques de relleno para [" + label + "]...");
					return true;
				}
				int availFill = countFillBlocks(player, depot);
				if ((session.awaitingRecoveryDrone && availFill <= session.lastObservedResourceTotal)
					|| session.autoGatherRetries >= MAX_AUTO_GATHER_RETRIES) {
					session.state = SessionState.WAITING_FOR_RESOURCES;
					session.awaitingRecoveryDrone = false;
					session.pauseCheckTicks = 0;
					sendMsg(player, ChatFormatting.GOLD,
						"Plan en pausa en paso [" + (session.nextIndex + 1) + "/" + session.steps.size() + "]: faltan "
						+ missingFill + " bloques de tierra o adoquín para nivelar el terreno.");
					return true;
				}
				int stoneToFetch = Math.max(4, Math.min(32, missingFill + 4));
				session.autoGatherRetries++;
				session.lastObservedResourceTotal = availFill;
				session.awaitingRecoveryDrone = true;
				sendMsg(player, ChatFormatting.AQUA,
					"Faltan " + missingFill + " bloques de relleno para [" + label + "]: envío al [Dron Minero] a por " + stoneToFetch + " de piedra.");
				boolean started = gatherer.startGather(player, SparkyGatherer.ResourceType.STONE, stoneToFetch, false, true, monitor, brain, muted);
				if (!started) {
					session.state = SessionState.WAITING_FOR_RESOURCES;
					session.awaitingRecoveryDrone = false;
					session.pauseCheckTicks = 0;
				}
				return true;
			}
			session.autoGatherRetries = 0;
			session.awaitingRecoveryDrone = false;
			session.lastObservedResourceTotal = -1;
		}
		return false;
	}

	private static boolean hasResourcesForStep(
		ServerPlayer player,
		PlanStep step,
		SparkyDepot depot,
		SparkyShelterBuilder builder
	) {
		if (player.isCreative()) {
			return true;
		}
		int woodCost = SparkyShelterBuilder.getPlankCostForAction(step.action());
		if (woodCost > 0) {
			int availWood = depot != null
				? depot.countPlankEquivalentIncludingDepot(player)
				: SparkyShelterBuilder.countPlankEquivalent(player.getInventory());
			return availWood >= woodCost;
		}
		if ("flatten_plot".equals(step.action())) {
			return builder.estimateMissingFillForFlatten(player, step.amount(), false, depot) <= 0;
		}
		if ("fill_chasm".equals(step.action())) {
			return builder.estimateMissingFillForChasm(player, step.amount(), false, depot) <= 0;
		}
		return true;
	}

	private static int countFillBlocks(ServerPlayer player, SparkyDepot depot) {
		if (depot != null) {
			return depot.countItemIncludingDepot(player, Items.DIRT)
				+ depot.countItemIncludingDepot(player, Items.COBBLESTONE);
		}
		int total = 0;
		for (int i = 0; i < player.getInventory().getContainerSize(); i++) {
			var stack = player.getInventory().getItem(i);
			if (!stack.isEmpty() && (stack.is(Items.DIRT) || stack.is(Items.COBBLESTONE))) {
				total += stack.getCount();
			}
		}
		return total;
	}

	private static boolean runSingleStep(
		ServerPlayer player,
		PlanStep step,
		SparkyDepot depot,
		SparkyShelterBuilder builder,
		SparkyGatherer gatherer,
		SparkyFarmer farmer,
		SparkyFleetMonitor monitor,
		SparkyBrainClient brain,
		boolean muted
	) {
		return switch (step.action()) {
			case "setup_depot" -> builder.tryStartSetupDepot(player, false, false, depot, monitor, brain, muted);
			case "setup_depot_demo" -> builder.tryStartSetupDepot(player, true, false, depot, monitor, brain, muted);
			case "expand_depot" -> builder.tryStartExpandDepot(player, false, false, depot, monitor, brain, muted);
			case "expand_depot_demo" -> builder.tryStartExpandDepot(player, true, false, depot, monitor, brain, muted);
			case "gather_wood" -> gatherer.startGather(player, SparkyGatherer.ResourceType.WOOD, step.amount(), false, false, monitor, brain, muted);
			case "gather_wood_continuous" -> gatherer.startGather(player, SparkyGatherer.ResourceType.WOOD, step.amount(), true, false, monitor, brain, muted);
			case "gather_stone" -> gatherer.startGather(player, SparkyGatherer.ResourceType.STONE, step.amount(), false, false, monitor, brain, muted);
			case "gather_stone_continuous" -> gatherer.startGather(player, SparkyGatherer.ResourceType.STONE, step.amount(), true, false, monitor, brain, muted);
			case "gather_coal" -> gatherer.startGather(player, SparkyGatherer.ResourceType.COAL, step.amount(), false, false, monitor, brain, muted);
			case "gather_coal_continuous" -> gatherer.startGather(player, SparkyGatherer.ResourceType.COAL, step.amount(), true, false, monitor, brain, muted);
			case "gather_iron" -> gatherer.startGather(player, SparkyGatherer.ResourceType.IRON, step.amount(), false, false, monitor, brain, muted);
			case "gather_iron_continuous" -> gatherer.startGather(player, SparkyGatherer.ResourceType.IRON, step.amount(), true, false, monitor, brain, muted);
			case "fleet_status" -> {
				if (monitor != null) {
					monitor.sendFleetSummary(player, depot);
				}
				yield true;
			}
			case "craft_item" -> SparkyCrafter.craft(player, step.item(), step.amount(), "craft_and_place_table".equals(step.item()), false);
			case "flatten_plot" -> builder.tryStartFlattenPlot(player, step.amount(), false, false, depot);
			case "flatten_plot_demo" -> builder.tryStartFlattenPlot(player, step.amount(), true, false, depot);
			case "fill_chasm" -> builder.tryStartFillChasm(player, step.amount(), false, false, depot);
			case "fill_chasm_demo" -> builder.tryStartFillChasm(player, step.amount(), true, false, depot);
			case "build_house" -> builder.tryStartHouse(player, false, false, depot);
			case "build_house_demo" -> builder.tryStartHouse(player, true, false, depot);
			case "furnish_living" -> builder.tryStartFurnishLiving(player, false, false, depot);
			case "furnish_living_demo" -> builder.tryStartFurnishLiving(player, true, false, depot);
			case "furnish_bedroom" -> builder.tryStartFurnishBedroom(player, false, false, depot);
			case "furnish_bedroom_demo" -> builder.tryStartFurnishBedroom(player, true, false, depot);
			case "furnish_workshop" -> builder.tryStartFurnishWorkshop(player, false, false, depot);
			case "furnish_workshop_demo" -> builder.tryStartFurnishWorkshop(player, true, false, depot);
			case "build_shelter" -> builder.tryStartShelter(player, false, false, depot);
			case "build_shelter_demo" -> builder.tryStartShelter(player, true, false, depot);
			case "build_tower" -> builder.tryStartTower(player, false, false, depot);
			case "build_tower_demo" -> builder.tryStartTower(player, true, false, depot);
			case "build_bridge" -> builder.tryStartBridge(player, false, false, depot);
			case "build_bridge_demo" -> builder.tryStartBridge(player, true, false, depot);
			case "build_farm" -> builder.tryStartFarm(player, false, false, depot);
			case "build_farm_demo" -> builder.tryStartFarm(player, true, false, depot);
			case "build_greenhouse" -> builder.tryStartGreenhouse(player, false, false, depot);
			case "build_greenhouse_demo" -> builder.tryStartGreenhouse(player, true, false, depot);
			case "build_storage" -> builder.tryStartStorage(player, false, false, depot);
			case "build_storage_demo" -> builder.tryStartStorage(player, true, false, depot);
			case "farm_tend" -> farmer != null && farmer.startFarming(player, false, false);
			case "farm_patrol" -> farmer != null && farmer.startFarming(player, true, false);
			case "stop_farmer" -> farmer != null && farmer.stopFarmer(player, false);
			case "light_area" -> builder.lightArea(player, false, false);
			case "light_area_demo" -> builder.lightArea(player, true, false);
			default -> true;
		};
	}

	private static boolean isGatherAction(String action) {
		return action != null && (action.startsWith("gather_"));
	}

	private static boolean isCriticalBuild(String action) {
		return action != null
			&& (action.startsWith("build_")
				|| action.startsWith("furnish_")
				|| "setup_depot".equals(action)
				|| "expand_depot".equals(action)
				|| "flatten_plot".equals(action)
				|| "fill_chasm".equals(action));
	}

	private static void sendHeader(ServerPlayer player, String msg) {
		player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y. Orquestador] ")
			.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)
			.append(Component.literal(msg).withStyle(ChatFormatting.WHITE)));
	}

	private static void sendMsg(ServerPlayer player, ChatFormatting color, String msg) {
		player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y. Orquestador] ")
			.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)
			.append(Component.literal(msg).withStyle(color)));
	}
}
