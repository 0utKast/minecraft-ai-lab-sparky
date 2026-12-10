package io.github.outkast.sparky;

import com.google.gson.JsonObject;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.context.CommandContext;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.event.player.UseEntityCallback;
import net.fabricmc.fabric.api.event.player.UseItemCallback;
import net.fabricmc.fabric.api.message.v1.ServerMessageEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.minecraft.ChatFormatting;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.npc.villager.Villager;
import net.minecraft.world.item.ItemStack;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Consumer;

/**
 * Main Fabric entrypoint for S.P.A.R.K.Y. Assistant v0.9.0 (Fleet Monitor + Continuous 128m Extractors + Constructor + Terraformer + 1-Click Panel).
 */
public final class SparkyMod implements ModInitializer {
	public static final String MOD_ID = "sparky";
	public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

	private final SparkyAdvisor advisor = new SparkyAdvisor();
	private final SparkyCompanion companion = new SparkyCompanion();
	private final SparkyDepot depot = new SparkyDepot();
	private final SparkyFleetMonitor fleetMonitor = new SparkyFleetMonitor();
	private final SparkyShelterBuilder shelterBuilder = new SparkyShelterBuilder();
	private final SparkyGatherer gatherer = new SparkyGatherer();
	private final SparkyFarmer farmer = new SparkyFarmer();
	private final SparkyOrchestrator orchestrator = new SparkyOrchestrator();
	private final SparkyMobility mobility = new SparkyMobility();
	private final SparkyBrainClient brainClient = new SparkyBrainClient();
	private final SparkyVillageSociety villageSociety = new SparkyVillageSociety(this.brainClient);
	private final ParisChroniclesManager parisChronicles = new ParisChroniclesManager(this.brainClient);
	private final SparkyMcpBridge mcpBridge = new SparkyMcpBridge(
		this.advisor,
		this.gatherer,
		this.depot,
		this.orchestrator,
		this.shelterBuilder,
		this.farmer,
		this.fleetMonitor,
		this.villageSociety,
		this::dispatchExternalMcpOrder
	);
	private final Map<UUID, Long> communicatorCooldownUntil = new ConcurrentHashMap<>();
	private long tickCounter = 0L;

	@Override
	public void onInitialize() {
		LOGGER.info("Inicializando S.P.A.R.K.Y. Assistant v0.11.0 (Sociedad Viva de Villa Costera) para Minecraft 26.3");
		SparkySounds.register();
		this.shelterBuilder.attachFleetContext(this.fleetMonitor, this.brainClient, this.advisor::isMuted);
		this.farmer.attachFleetContext(this.fleetMonitor, this.brainClient, this.advisor::isMuted);
		SparkyCrafter.attachFleetContext(this.fleetMonitor, this.brainClient, this.advisor::isMuted);

		ServerPlayConnectionEvents.JOIN.register((handler, sender, server) -> {
			ServerPlayer player = handler.getPlayer();
			this.advisor.onPlayerJoin(player);
			this.companion.ensureCompanion(player);
			this.mobility.onPlayerJoin(player);
			this.villageSociety.onPlayerJoin(player);
			this.parisChronicles.onPlayerJoin(player);
		});

		ServerPlayConnectionEvents.DISCONNECT.register((handler, server) -> {
			ServerPlayer player = handler.getPlayer();
			this.companion.onPlayerDisconnect(player);
			this.gatherer.onPlayerDisconnect(player);
			this.farmer.onPlayerDisconnect(player);
			this.shelterBuilder.onPlayerDisconnect(player);
			this.mobility.onPlayerDisconnect(player);
			this.fleetMonitor.clearPlayer(player.getUUID());
			this.communicatorCooldownUntil.remove(player.getUUID());
		});

		ServerLifecycleEvents.SERVER_STARTED.register(this.mcpBridge::start);

		ServerLifecycleEvents.SERVER_STOPPING.register(server -> {
			this.mcpBridge.stop();
			this.villageSociety.onServerStopping(server);
			this.parisChronicles.onServerStopping(server);
			this.companion.clearAll();
			this.gatherer.clearAll();
			this.farmer.clearAll();
			this.shelterBuilder.clearAll();
			this.mobility.clearAll();
			this.fleetMonitor.clearAll();
		});

		ServerTickEvents.END_SERVER_TICK.register(server -> {
			this.tickCounter++;
			this.shelterBuilder.tick(server, this.advisor::markShelterBuilt, this.depot, this.fleetMonitor, this.brainClient, this.advisor::isMuted);
			this.gatherer.tick(server, this.depot, this.fleetMonitor, this.brainClient, this.advisor::isMuted);
			this.farmer.tick(server, this.depot);
			this.orchestrator.tick(server, this.depot, this.shelterBuilder, this.gatherer, this.farmer, this.fleetMonitor, this.brainClient, this.advisor::isMuted);
			this.villageSociety.tick(server, this.tickCounter);
			this.parisChronicles.tick(server, this.tickCounter);

			boolean runAdvisor = (this.tickCounter % 20L == 0L);
			for (ServerPlayer player : server.getPlayerList().getPlayers()) {
				BlockPos buildFocus = this.shelterBuilder.getActiveBuildCenter(player.getUUID());
				this.companion.tickPlayer(player, buildFocus, this.tickCounter);
				if (runAdvisor) {
					this.advisor.tickPlayer(player);
					this.mobility.ensureApplied(player);
				}
			}
		});

		ServerMessageEvents.CHAT_MESSAGE.register((message, sender, params) -> {
			String text = message.signedContent().trim();
			if (this.parisChronicles.tryHandlePlayerChat(sender, text)) {
				return;
			}
			if (this.villageSociety.tryHandlePlayerChat(sender, text)) {
				return;
			}
			MinecraftServer server = sender.level().getServer();
			if (!SparkyLocalNlu.isAddressedToSparky(text, server.getPlayerCount() <= 1)) {
				return;
			}
			JsonObject telemetry = this.advisor.buildTelemetryJson(sender, this.gatherer, this.depot, this.orchestrator, this.shelterBuilder, this.farmer, this.fleetMonitor);
			this.brainClient.sendChatAsync(sender, text, telemetry)
				.thenAccept(response -> server.execute(() -> handleNaturalResponse(sender, text, response)));
		});

		UseEntityCallback.EVENT.register((player, level, hand, entity, hitResult) -> {
			if (level.isClientSide()) {
				if (entity instanceof Villager && entity.hasCustomName()) {
					return InteractionResult.SUCCESS;
				}
				return InteractionResult.PASS;
			}
			if (player instanceof ServerPlayer sp && hand == InteractionHand.MAIN_HAND) {
				if (entity.entityTags().contains(ParisChroniclesManager.PARIS_NPC_TAG)
					&& this.parisChronicles.onPlayerInteractNpc(sp, entity)) {
					return InteractionResult.SUCCESS;
				}
				if (entity.entityTags().contains(SparkyVillageSociety.CITIZEN_TAG)
					&& this.villageSociety.onPlayerInteractCitizen(sp, entity)) {
					return InteractionResult.SUCCESS;
				}
			}
			return InteractionResult.PASS;
		});

		UseItemCallback.EVENT.register((player, level, hand) -> {
			ItemStack stack = player.getItemInHand(hand);
			if (ParisChroniclesManager.isJournal(stack)) {
				if (level.isClientSide() || !(player instanceof ServerPlayer sp)) {
					return InteractionResult.PASS;
				}
				this.parisChronicles.showJournal(sp);
				return InteractionResult.SUCCESS;
			}
			if (ParisChroniclesManager.isChronicleCompass(stack)) {
				if (level.isClientSide() || !(player instanceof ServerPlayer sp)) {
					return InteractionResult.PASS;
				}
				this.parisChronicles.onUseCompass(sp);
				return InteractionResult.SUCCESS;
			}
			if (!SparkyCommunicator.isCommunicator(stack)) {
				return InteractionResult.PASS;
			}
			if (level.isClientSide() || !(player instanceof ServerPlayer sp)) {
				return InteractionResult.PASS;
			}
			long now = this.tickCounter;
			Long until = this.communicatorCooldownUntil.get(sp.getUUID());
			if (until != null && now < until) {
				return InteractionResult.SUCCESS;
			}
			this.communicatorCooldownUntil.put(sp.getUUID(), now + 30L);

			if (sp.isShiftKeyDown()) {
				this.shelterBuilder.tryStartShelter(sp, false, false, this.depot);
			} else {
				this.companion.ensureCompanion(sp);
			}
			return InteractionResult.SUCCESS;
		});

		CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) -> {
			dispatcher.register(Commands.literal("sparky")
				.executes(ctx -> withPlayer(ctx, this.advisor::sendCurrentTip))
				.then(Commands.literal("consejo")
					.executes(ctx -> withPlayer(ctx, this.advisor::sendCurrentTip)))
				.then(Commands.literal("estado")
					.executes(ctx -> withPlayer(ctx, this.advisor::sendStatus)))
				.then(Commands.literal("flota")
					.executes(ctx -> withPlayer(ctx, player -> this.fleetMonitor.sendFleetSummary(player, this.depot))))
				.then(Commands.literal("velocidad")
					.executes(ctx -> withPlayer(ctx, this.mobility::cycleTier))
					.then(Commands.literal("normal")
						.executes(ctx -> withPlayer(ctx, player -> this.mobility.setTier(player, SparkyMobility.Tier.NORMAL, false))))
					.then(Commands.literal("rapido")
						.executes(ctx -> withPlayer(ctx, player -> this.mobility.setTier(player, SparkyMobility.Tier.RAPIDO, false))))
					.then(Commands.literal("turbo")
						.executes(ctx -> withPlayer(ctx, player -> this.mobility.setTier(player, SparkyMobility.Tier.TURBO, false)))))
				.then(Commands.literal("escanear")
					.executes(ctx -> withPlayer(ctx, SparkyWorldScanner::sendScanSummary)))
				.then(Commands.literal("deshacer")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.undoLastBuild(player, false))))
				.then(Commands.literal("reiniciar")
					.executes(ctx -> withPlayer(ctx, this.advisor::resetPlayer)))
				.then(Commands.literal("silencio")
					.executes(ctx -> withPlayer(ctx, this.advisor::toggleMute)))
				.then(Commands.literal("invocar")
					.executes(ctx -> withPlayer(ctx, player -> {
						SparkyCommunicator.ensureInInventory(player);
						this.companion.ensureCompanion(player);
						player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y.] ")
							.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
							.append(Component.literal("Asistente y Comunicador listos junto a ti.").withStyle(ChatFormatting.GREEN)));
					})))
				.then(Commands.literal("base")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartSetupDepot(player, false, false, this.depot)))
					.then(Commands.literal("demo")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartSetupDepot(player, true, false, this.depot)))))
				.then(Commands.literal("ampliar")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartExpandDepot(player, false, false, this.depot)))
					.then(Commands.literal("demo")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartExpandDepot(player, true, false, this.depot)))))
				.then(Commands.literal("casa")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartHouse(player, false, false, this.depot)))
					.then(Commands.literal("demo")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartHouse(player, true, false, this.depot)))))
				.then(Commands.literal("amueblar")
					.then(Commands.literal("salon")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartFurnishLiving(player, false, false, this.depot)))
						.then(Commands.literal("demo")
							.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartFurnishLiving(player, true, false, this.depot)))))
					.then(Commands.literal("dormitorio")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartFurnishBedroom(player, false, false, this.depot)))
						.then(Commands.literal("demo")
							.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartFurnishBedroom(player, true, false, this.depot)))))
					.then(Commands.literal("taller")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartFurnishWorkshop(player, false, false, this.depot)))
						.then(Commands.literal("demo")
							.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartFurnishWorkshop(player, true, false, this.depot))))))
				.then(Commands.literal("plan")
					.then(Commands.literal("adelante")
						.executes(ctx -> withPlayer(ctx, player -> this.orchestrator.startPendingPlan(player, this.depot, this.shelterBuilder, this.gatherer, this.farmer, this.fleetMonitor, this.brainClient, this.advisor::isMuted))))
					.then(Commands.literal("cancelar")
						.executes(ctx -> withPlayer(ctx, player -> this.orchestrator.cancelPlan(player, this.gatherer, this.farmer))))
					.then(Commands.literal("estado")
						.executes(ctx -> withPlayer(ctx, this.orchestrator::sendStatus))))
				.then(Commands.literal("construir")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartShelter(player, false, false, this.depot)))
					.then(Commands.literal("demo")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartShelter(player, true, false, this.depot)))))
				.then(Commands.literal("torre")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartTower(player, false, false, this.depot)))
					.then(Commands.literal("demo")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartTower(player, true, false, this.depot)))))
				.then(Commands.literal("puente")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartBridge(player, false, false, this.depot)))
					.then(Commands.literal("demo")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartBridge(player, true, false, this.depot)))))
				.then(Commands.literal("huerto")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartFarm(player, false, false, this.depot)))
					.then(Commands.literal("demo")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartFarm(player, true, false, this.depot)))))
				.then(Commands.literal("invernadero")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartGreenhouse(player, false, false, this.depot)))
					.then(Commands.literal("demo")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartGreenhouse(player, true, false, this.depot)))))
				.then(Commands.literal("agricultor")
					.executes(ctx -> withPlayer(ctx, player -> this.farmer.startFarming(player, false, false)))
					.then(Commands.literal("patrulla")
						.executes(ctx -> withPlayer(ctx, player -> this.farmer.startFarming(player, true, false))))
					.then(Commands.literal("parar")
						.executes(ctx -> withPlayer(ctx, player -> this.farmer.stopFarmer(player, false)))))
				.then(Commands.literal("taller")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartStorage(player, false, false, this.depot)))
					.then(Commands.literal("demo")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartStorage(player, true, false, this.depot)))))
				.then(Commands.literal("aplanar")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartFlattenPlot(player, 15, false, false, this.depot)))
					.then(Commands.literal("demo")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartFlattenPlot(player, 15, true, false, this.depot)))))
				.then(Commands.literal("rellenar")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartFillChasm(player, 25, false, false, this.depot)))
					.then(Commands.literal("demo")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.tryStartFillChasm(player, 25, true, false, this.depot)))))
				.then(Commands.literal("fabricar")
					.then(Commands.argument("item", StringArgumentType.greedyString())
						.executes(ctx -> withPlayer(ctx, player -> {
							String raw = StringArgumentType.getString(ctx, "item");
							boolean place = raw.toLowerCase().contains("coloca");
							SparkyCrafter.craft(player, raw, 0, place, false);
						}))))
				.then(Commands.literal("iluminar")
					.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.lightArea(player, false, false)))
					.then(Commands.literal("demo")
						.executes(ctx -> withPlayer(ctx, player -> this.shelterBuilder.lightArea(player, true, false)))))
				.then(Commands.literal("recoger")
					.then(Commands.literal("madera")
						.executes(ctx -> withPlayer(ctx, player -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.WOOD, 0, false, false, this.fleetMonitor, this.brainClient, this.advisor.isMuted(player))))
						.then(Commands.literal("continuo")
							.executes(ctx -> withPlayer(ctx, player -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.WOOD, 0, true, false, this.fleetMonitor, this.brainClient, this.advisor.isMuted(player))))))
					.then(Commands.literal("piedra")
						.executes(ctx -> withPlayer(ctx, player -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.STONE, 0, false, false, this.fleetMonitor, this.brainClient, this.advisor.isMuted(player))))
						.then(Commands.literal("continuo")
							.executes(ctx -> withPlayer(ctx, player -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.STONE, 0, true, false, this.fleetMonitor, this.brainClient, this.advisor.isMuted(player))))))
					.then(Commands.literal("carbon")
						.executes(ctx -> withPlayer(ctx, player -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.COAL, 0, false, false, this.fleetMonitor, this.brainClient, this.advisor.isMuted(player))))
						.then(Commands.literal("continuo")
							.executes(ctx -> withPlayer(ctx, player -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.COAL, 0, true, false, this.fleetMonitor, this.brainClient, this.advisor.isMuted(player))))))
					.then(Commands.literal("hierro")
						.executes(ctx -> withPlayer(ctx, player -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.IRON, 0, false, false, this.fleetMonitor, this.brainClient, this.advisor.isMuted(player))))
						.then(Commands.literal("continuo")
							.executes(ctx -> withPlayer(ctx, player -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.IRON, 0, true, false, this.fleetMonitor, this.brainClient, this.advisor.isMuted(player))))))
					.then(Commands.literal("parar")
						.executes(ctx -> withPlayer(ctx, player -> this.gatherer.stopGather(player, false)))))
			);

			dispatcher.register(Commands.literal("villa")
				.executes(ctx -> withPlayer(ctx, this.villageSociety::sendStatusSummary))
				.then(Commands.literal("iniciar")
					.executes(ctx -> withPlayer(ctx, player -> this.villageSociety.start(player, false))))
				.then(Commands.literal("reiniciar")
					.executes(ctx -> withPlayer(ctx, player -> this.villageSociety.start(player, true))))
				.then(Commands.literal("parar")
					.executes(ctx -> withPlayer(ctx, player -> this.villageSociety.stop(player.level(), player))))
				.then(Commands.literal("estado")
					.executes(ctx -> withPlayer(ctx, this.villageSociety::sendStatusSummary)))
				.then(Commands.literal("reunion")
					.executes(ctx -> withPlayer(ctx, player -> this.villageSociety.startTownHallMeeting(player.level(), player))))
				.then(Commands.literal("mercado")
					.executes(ctx -> withPlayer(ctx, player -> this.villageSociety.startMarketWave(player.level(), player))))
				.then(Commands.literal("chat")
					.then(Commands.literal("on")
						.executes(ctx -> withPlayer(ctx, player -> this.villageSociety.setChatMirror(player, true))))
					.then(Commands.literal("off")
						.executes(ctx -> withPlayer(ctx, player -> this.villageSociety.setChatMirror(player, false)))))
				.then(Commands.literal("hablar")
					.then(Commands.argument("ciudadano", StringArgumentType.word())
						.then(Commands.argument("mensaje", StringArgumentType.greedyString())
							.executes(ctx -> withPlayer(ctx, player -> this.villageSociety.handleCommandTalk(
								player,
								StringArgumentType.getString(ctx, "ciudadano"),
								StringArgumentType.getString(ctx, "mensaje")
							))))))
			);

			dispatcher.register(Commands.literal("paris")
				.executes(ctx -> withPlayer(ctx, this.parisChronicles::showJournal))
				.then(Commands.literal("iniciar")
					.executes(ctx -> withPlayer(ctx, player -> this.parisChronicles.startQuest(player, true))))
				.then(Commands.literal("placas")
					.executes(ctx -> withPlayer(ctx, player -> this.parisChronicles.listPlaques(player, false)))
					.then(Commands.literal("todas")
						.executes(ctx -> withPlayer(ctx, player -> this.parisChronicles.listPlaques(player, true)))))
				.then(Commands.literal("lista")
					.executes(ctx -> withPlayer(ctx, player -> this.parisChronicles.listPlaques(player, false)))
					.then(Commands.literal("todas")
						.executes(ctx -> withPlayer(ctx, player -> this.parisChronicles.listPlaques(player, true)))))
				.then(Commands.literal("ir")
					.executes(ctx -> withPlayer(ctx, this.parisChronicles::teleportToCurrentObjective))
					.then(Commands.argument("destino", StringArgumentType.greedyString())
						.executes(ctx -> withPlayer(ctx, player -> this.parisChronicles.teleportToPlaque(
							player,
							StringArgumentType.getString(ctx, "destino")
						)))))
				.then(Commands.literal("modo")
					.then(Commands.argument("nombre", StringArgumentType.word())
						.executes(ctx -> withPlayer(ctx, player -> this.parisChronicles.switchChronicle(
							player,
							StringArgumentType.getString(ctx, "nombre")
						)))))
				.then(Commands.literal("diario")
					.executes(ctx -> withPlayer(ctx, this.parisChronicles::showJournal)))
				.then(Commands.literal("pistas")
					.executes(ctx -> withPlayer(ctx, this.parisChronicles::showJournal)))
				.then(Commands.literal("reiniciar")
					.executes(ctx -> withPlayer(ctx, this.parisChronicles::resetQuest)))
				.then(Commands.literal("parar")
					.executes(ctx -> withPlayer(ctx, player -> this.parisChronicles.stopQuest(player.level(), player))))
				.then(Commands.literal("recargar")
					.executes(ctx -> withPlayer(ctx, this.parisChronicles::reloadFromDisk)))
				.then(Commands.literal("hablar")
					.then(Commands.argument("mensaje", StringArgumentType.greedyString())
						.executes(ctx -> withPlayer(ctx, player -> this.parisChronicles.handleCommandTalk(
							player,
							StringArgumentType.getString(ctx, "mensaje")
						)))))
			);
		});
	}

	private void handleNaturalResponse(ServerPlayer player, String rawText, SparkyBrainClient.BrainResponse response) {
		if (player.isRemoved()) {
			return;
		}
		if (response.connected()) {
			this.advisor.sendSpokenReply(player, response.reply());
			if (("run_plan".equals(response.action()) || "propose_plan".equals(response.action())) && !response.tasks().isEmpty()) {
				boolean startNow = "run_plan".equals(response.action()) && response.autoStart();
				this.orchestrator.submitPlan(player, response.planTitle(), response.tasks(), startNow, this.depot, this.shelterBuilder, this.gatherer, this.farmer, this.fleetMonitor, this.brainClient, this.advisor::isMuted);
				return;
			}
			executeAction(player, response.action(), response.spoke(), response.amount(), response.item(), rawText);
			return;
		}

		SparkyLocalNlu.LocalIntent intent = SparkyLocalNlu.parse(rawText);
		boolean muted = this.advisor.isMuted(player);
		switch (intent) {
			case SETUP_DEPOT -> this.shelterBuilder.tryStartSetupDepot(player, false, false, this.depot, this.fleetMonitor, this.brainClient, muted);
			case SETUP_DEPOT_DEMO -> this.shelterBuilder.tryStartSetupDepot(player, true, false, this.depot, this.fleetMonitor, this.brainClient, muted);
			case EXPAND_DEPOT -> this.shelterBuilder.tryStartExpandDepot(player, false, false, this.depot, this.fleetMonitor, this.brainClient, muted);
			case EXPAND_DEPOT_DEMO -> this.shelterBuilder.tryStartExpandDepot(player, true, false, this.depot, this.fleetMonitor, this.brainClient, muted);
			case BUILD_HOUSE -> this.shelterBuilder.tryStartHouse(player, false, false, this.depot);
			case BUILD_HOUSE_DEMO -> this.shelterBuilder.tryStartHouse(player, true, false, this.depot);
			case FURNISH_LIVING -> this.shelterBuilder.tryStartFurnishLiving(player, false, false, this.depot);
			case FURNISH_LIVING_DEMO -> this.shelterBuilder.tryStartFurnishLiving(player, true, false, this.depot);
			case FURNISH_BEDROOM -> this.shelterBuilder.tryStartFurnishBedroom(player, false, false, this.depot);
			case FURNISH_BEDROOM_DEMO -> this.shelterBuilder.tryStartFurnishBedroom(player, true, false, this.depot);
			case FURNISH_WORKSHOP -> this.shelterBuilder.tryStartFurnishWorkshop(player, false, false, this.depot);
			case FURNISH_WORKSHOP_DEMO -> this.shelterBuilder.tryStartFurnishWorkshop(player, true, false, this.depot);
			case START_PLAN -> this.orchestrator.startPendingPlan(player, this.depot, this.shelterBuilder, this.gatherer, this.farmer, this.fleetMonitor, this.brainClient, this.advisor::isMuted);
			case CANCEL_PLAN -> this.orchestrator.cancelPlan(player, this.gatherer, this.farmer);
			case PLAN_STATUS -> this.orchestrator.sendStatus(player);
			case BUILD_SHELTER -> this.shelterBuilder.tryStartShelter(player, false, false, this.depot);
			case BUILD_SHELTER_DEMO -> this.shelterBuilder.tryStartShelter(player, true, false, this.depot);
			case BUILD_TOWER -> this.shelterBuilder.tryStartTower(player, false, false, this.depot);
			case BUILD_TOWER_DEMO -> this.shelterBuilder.tryStartTower(player, true, false, this.depot);
			case BUILD_BRIDGE -> this.shelterBuilder.tryStartBridge(player, false, false, this.depot);
			case BUILD_BRIDGE_DEMO -> this.shelterBuilder.tryStartBridge(player, true, false, this.depot);
			case BUILD_FARM -> this.shelterBuilder.tryStartFarm(player, false, false, this.depot);
			case BUILD_FARM_DEMO -> this.shelterBuilder.tryStartFarm(player, true, false, this.depot);
			case BUILD_GREENHOUSE -> this.shelterBuilder.tryStartGreenhouse(player, false, false, this.depot);
			case BUILD_GREENHOUSE_DEMO -> this.shelterBuilder.tryStartGreenhouse(player, true, false, this.depot);
			case BUILD_STORAGE -> this.shelterBuilder.tryStartStorage(player, false, false, this.depot);
			case BUILD_STORAGE_DEMO -> this.shelterBuilder.tryStartStorage(player, true, false, this.depot);
			case FLATTEN_PLOT -> this.shelterBuilder.tryStartFlattenPlot(player, 15, false, false, this.depot);
			case FLATTEN_PLOT_DEMO -> this.shelterBuilder.tryStartFlattenPlot(player, 15, true, false, this.depot);
			case FILL_CHASM -> this.shelterBuilder.tryStartFillChasm(player, 25, false, false, this.depot);
			case FILL_CHASM_DEMO -> this.shelterBuilder.tryStartFillChasm(player, 25, true, false, this.depot);
			case CRAFT_ITEM -> SparkyCrafter.craft(player, rawText, 0, rawText.toLowerCase().contains("coloca"), false);
			case LIGHT_AREA -> this.shelterBuilder.lightArea(player, false, false);
			case LIGHT_AREA_DEMO -> this.shelterBuilder.lightArea(player, true, false);
			case UNDO_BUILD -> this.shelterBuilder.undoLastBuild(player, false);
			case GATHER_WOOD -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.WOOD, 0, false, false, this.fleetMonitor, this.brainClient, muted);
			case GATHER_WOOD_CONTINUOUS -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.WOOD, 0, true, false, this.fleetMonitor, this.brainClient, muted);
			case GATHER_STONE -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.STONE, 0, false, false, this.fleetMonitor, this.brainClient, muted);
			case GATHER_STONE_CONTINUOUS -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.STONE, 0, true, false, this.fleetMonitor, this.brainClient, muted);
			case GATHER_COAL -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.COAL, 0, false, false, this.fleetMonitor, this.brainClient, muted);
			case GATHER_COAL_CONTINUOUS -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.COAL, 0, true, false, this.fleetMonitor, this.brainClient, muted);
			case GATHER_IRON -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.IRON, 0, false, false, this.fleetMonitor, this.brainClient, muted);
			case GATHER_IRON_CONTINUOUS -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.IRON, 0, true, false, this.fleetMonitor, this.brainClient, muted);
			case STOP_GATHER -> this.gatherer.stopGather(player, false);
			case FARM_TEND -> this.farmer.startFarming(player, false, false);
			case FARM_PATROL -> this.farmer.startFarming(player, true, false);
			case STOP_FARMER -> this.farmer.stopFarmer(player, false);
			case FLEET_STATUS -> this.fleetMonitor.sendFleetSummary(player, this.depot);
			case MOBILITY_NORMAL -> this.mobility.setTier(player, SparkyMobility.Tier.NORMAL, false);
			case MOBILITY_FAST -> this.mobility.setTier(player, SparkyMobility.Tier.RAPIDO, false);
			case MOBILITY_TURBO -> this.mobility.setTier(player, SparkyMobility.Tier.TURBO, false);
			case SCAN -> SparkyWorldScanner.sendScanSummary(player);
			case STATUS -> this.advisor.sendStatus(player);
			case ADVICE -> this.advisor.sendCurrentTip(player, false);
			case SUMMON -> {
				SparkyCommunicator.ensureInInventory(player);
				this.companion.ensureCompanion(player);
				player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y.] ")
					.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
					.append(Component.literal("Aquí estoy contigo. Dime qué necesitas.").withStyle(ChatFormatting.GREEN)));
			}
			case MUTE -> this.advisor.setMuted(player, true, false);
			case UNMUTE -> this.advisor.setMuted(player, false, false);
			case RESET -> this.advisor.resetPlayer(player);
			case CHAT_HELP -> this.advisor.sendCurrentTip(player, false);
		}
	}

	private void executeAction(
		ServerPlayer player,
		String action,
		boolean silentVoice,
		int amount,
		String item,
		String rawText
	) {
		if (action == null) {
			return;
		}
		boolean muted = this.advisor.isMuted(player);
		switch (action) {
			case "setup_depot" -> this.shelterBuilder.tryStartSetupDepot(player, false, silentVoice, this.depot, this.fleetMonitor, this.brainClient, muted);
			case "setup_depot_demo" -> this.shelterBuilder.tryStartSetupDepot(player, true, silentVoice, this.depot, this.fleetMonitor, this.brainClient, muted);
			case "expand_depot" -> this.shelterBuilder.tryStartExpandDepot(player, false, silentVoice, this.depot, this.fleetMonitor, this.brainClient, muted);
			case "expand_depot_demo" -> this.shelterBuilder.tryStartExpandDepot(player, true, silentVoice, this.depot, this.fleetMonitor, this.brainClient, muted);
			case "build_house" -> this.shelterBuilder.tryStartHouse(player, false, silentVoice, this.depot);
			case "build_house_demo" -> this.shelterBuilder.tryStartHouse(player, true, silentVoice, this.depot);
			case "furnish_living" -> this.shelterBuilder.tryStartFurnishLiving(player, false, silentVoice, this.depot);
			case "furnish_living_demo" -> this.shelterBuilder.tryStartFurnishLiving(player, true, silentVoice, this.depot);
			case "furnish_bedroom" -> this.shelterBuilder.tryStartFurnishBedroom(player, false, silentVoice, this.depot);
			case "furnish_bedroom_demo" -> this.shelterBuilder.tryStartFurnishBedroom(player, true, silentVoice, this.depot);
			case "furnish_workshop" -> this.shelterBuilder.tryStartFurnishWorkshop(player, false, silentVoice, this.depot);
			case "furnish_workshop_demo" -> this.shelterBuilder.tryStartFurnishWorkshop(player, true, silentVoice, this.depot);
			case "start_plan" -> this.orchestrator.startPendingPlan(player, this.depot, this.shelterBuilder, this.gatherer, this.farmer, this.fleetMonitor, this.brainClient, this.advisor::isMuted);
			case "cancel_plan" -> this.orchestrator.cancelPlan(player, this.gatherer, this.farmer);
			case "plan_status" -> this.orchestrator.sendStatus(player);
			case "build_shelter" -> this.shelterBuilder.tryStartShelter(player, false, silentVoice, this.depot);
			case "build_shelter_demo" -> this.shelterBuilder.tryStartShelter(player, true, silentVoice, this.depot);
			case "build_tower" -> this.shelterBuilder.tryStartTower(player, false, silentVoice, this.depot);
			case "build_tower_demo" -> this.shelterBuilder.tryStartTower(player, true, silentVoice, this.depot);
			case "build_bridge" -> this.shelterBuilder.tryStartBridge(player, false, silentVoice, this.depot);
			case "build_bridge_demo" -> this.shelterBuilder.tryStartBridge(player, true, silentVoice, this.depot);
			case "build_farm" -> this.shelterBuilder.tryStartFarm(player, false, silentVoice, this.depot);
			case "build_farm_demo" -> this.shelterBuilder.tryStartFarm(player, true, silentVoice, this.depot);
			case "build_greenhouse" -> this.shelterBuilder.tryStartGreenhouse(player, false, silentVoice, this.depot);
			case "build_greenhouse_demo" -> this.shelterBuilder.tryStartGreenhouse(player, true, silentVoice, this.depot);
			case "build_storage" -> this.shelterBuilder.tryStartStorage(player, false, silentVoice, this.depot);
			case "build_storage_demo" -> this.shelterBuilder.tryStartStorage(player, true, silentVoice, this.depot);
			case "flatten_plot" -> this.shelterBuilder.tryStartFlattenPlot(player, amount, false, silentVoice, this.depot);
			case "flatten_plot_demo" -> this.shelterBuilder.tryStartFlattenPlot(player, amount, true, silentVoice, this.depot);
			case "fill_chasm" -> this.shelterBuilder.tryStartFillChasm(player, amount, false, silentVoice, this.depot);
			case "fill_chasm_demo" -> this.shelterBuilder.tryStartFillChasm(player, amount, true, silentVoice, this.depot);
			case "craft_item" -> {
				String key = (item != null && !item.isBlank()) ? item : rawText;
				boolean placeTable = "craft_and_place_table".equals(key) || rawText.toLowerCase().contains("coloca");
				SparkyCrafter.craft(player, key, amount, placeTable, false);
			}
			case "light_area" -> this.shelterBuilder.lightArea(player, false, silentVoice);
			case "light_area_demo" -> this.shelterBuilder.lightArea(player, true, silentVoice);
			case "undo_build" -> this.shelterBuilder.undoLastBuild(player, silentVoice);
			case "gather_wood" -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.WOOD, amount, false, silentVoice, this.fleetMonitor, this.brainClient, muted);
			case "gather_wood_continuous" -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.WOOD, amount, true, silentVoice, this.fleetMonitor, this.brainClient, muted);
			case "gather_stone" -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.STONE, amount, false, silentVoice, this.fleetMonitor, this.brainClient, muted);
			case "gather_stone_continuous" -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.STONE, amount, true, silentVoice, this.fleetMonitor, this.brainClient, muted);
			case "gather_coal" -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.COAL, amount, false, silentVoice, this.fleetMonitor, this.brainClient, muted);
			case "gather_coal_continuous" -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.COAL, amount, true, silentVoice, this.fleetMonitor, this.brainClient, muted);
			case "gather_iron" -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.IRON, amount, false, silentVoice, this.fleetMonitor, this.brainClient, muted);
			case "gather_iron_continuous" -> this.gatherer.startGather(player, SparkyGatherer.ResourceType.IRON, amount, true, silentVoice, this.fleetMonitor, this.brainClient, muted);
			case "stop_gather" -> this.gatherer.stopGather(player, silentVoice);
			case "farm_tend" -> this.farmer.startFarming(player, false, silentVoice);
			case "farm_patrol" -> this.farmer.startFarming(player, true, silentVoice);
			case "stop_farmer" -> this.farmer.stopFarmer(player, silentVoice);
			case "fleet_status" -> this.fleetMonitor.sendFleetSummary(player, this.depot);
			case "mobility_normal" -> this.mobility.setTier(player, SparkyMobility.Tier.NORMAL, silentVoice);
			case "mobility_fast" -> this.mobility.setTier(player, SparkyMobility.Tier.RAPIDO, silentVoice);
			case "mobility_turbo" -> this.mobility.setTier(player, SparkyMobility.Tier.TURBO, silentVoice);
			case "mobility_cycle" -> this.mobility.cycleTier(player);
			case "scan" -> SparkyWorldScanner.sendScanSummary(player);
			case "status" -> this.advisor.sendStatus(player);
			case "advice" -> this.advisor.sendCurrentTip(player, silentVoice);
			case "summon" -> {
				SparkyCommunicator.ensureInInventory(player);
				this.companion.ensureCompanion(player);
			}
			case "mute" -> this.advisor.setMuted(player, true, silentVoice);
			case "unmute" -> this.advisor.setMuted(player, false, silentVoice);
			case "reset" -> this.advisor.resetPlayer(player);
			default -> {
				// Conversational or save_waypoint reply only; nothing to trigger in-world.
			}
		}
	}

	private JsonObject dispatchExternalMcpOrder(ServerPlayer player, String action, int amount, String item, String message) {
		JsonObject out = new JsonObject();
		if (action != null && !action.isBlank()) {
			executeAction(player, action.trim(), false, amount, item == null ? "" : item.trim(), message == null ? "" : message);
			out.addProperty("ok", true);
			out.addProperty("mode", "direct_action");
			out.addProperty("action", action.trim());
			out.addProperty("amount", amount);
			return out;
		}
		String prompt = message == null ? "" : message.trim();
		MinecraftServer server = player.level().getServer();
		JsonObject telemetry = this.advisor.buildTelemetryJson(player, this.gatherer, this.depot, this.orchestrator, this.shelterBuilder, this.farmer, this.fleetMonitor);
		this.brainClient.sendChatAsync(player, prompt, telemetry)
			.thenAccept(response -> server.execute(() -> handleNaturalResponse(player, prompt, response)));
		out.addProperty("ok", true);
		out.addProperty("mode", "natural_language_async");
		out.addProperty("message", prompt);
		return out;
	}

	private static int withPlayer(CommandContext<CommandSourceStack> ctx, Consumer<ServerPlayer> action) {
		ServerPlayer player = ctx.getSource().getPlayer();
		if (player == null) {
			ctx.getSource().sendFailure(Component.literal("Este comando debe ejecutarlo un jugador dentro del mundo."));
			return 0;
		}
		action.accept(player);
		return 1;
	}
}
