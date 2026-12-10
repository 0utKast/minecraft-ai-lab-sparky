package io.github.outkast.sparky;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Holder;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.tags.ItemTags;
import net.minecraft.world.Difficulty;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.biome.Biome;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Contextual early-game survival advisor (Stage 0) with hybrid voice playback and telemetry.
 */
public final class SparkyAdvisor {
	private static final int ALERT_COOLDOWN_EVALS = 60;
	private static final Map<String, String> BIOME_NAMES_ES = Map.ofEntries(
		Map.entry("plains", "Llanura"),
		Map.entry("sunflower_plains", "Llanura de girasoles"),
		Map.entry("forest", "Bosque"),
		Map.entry("flower_forest", "Bosque floral"),
		Map.entry("birch_forest", "Bosque de abedules"),
		Map.entry("old_growth_birch_forest", "Bosque antiguo de abedules"),
		Map.entry("dark_forest", "Bosque oscuro"),
		Map.entry("pale_garden", "Jardín pálido"),
		Map.entry("taiga", "Taiga"),
		Map.entry("snowy_taiga", "Taiga nevada"),
		Map.entry("meadow", "Pradera"),
		Map.entry("cherry_grove", "Cerezal"),
		Map.entry("savanna", "Sabana"),
		Map.entry("desert", "Desierto"),
		Map.entry("jungle", "Jungla"),
		Map.entry("swamp", "Pantano"),
		Map.entry("mangrove_swamp", "Manglar"),
		Map.entry("river", "Río"),
		Map.entry("beach", "Playa"),
		Map.entry("snowy_plains", "Llanura nevada"),
		Map.entry("windswept_hills", "Colinas ventosas"),
		Map.entry("stony_peaks", "Picos rocosos"),
		Map.entry("jagged_peaks", "Picos escarpados")
	);

	private final Map<UUID, SparkyPlayerState> states = new ConcurrentHashMap<>();

	/**
	 * Initializes session state and grants the S.P.A.R.K.Y. Communicator when a player joins.
	 */
	public void onPlayerJoin(ServerPlayer player) {
		SparkyPlayerState state = this.states.computeIfAbsent(player.getUUID(), id -> new SparkyPlayerState());
		syncProgressFromInventory(player.getInventory(), state);
		if (player.isCreative()) {
			state.greeted = true;
			state.joinDelayTicks = 0;
			return;
		}
		if (!state.greeted) {
			state.joinDelayTicks = 2;
		}
		SparkyCommunicator.ensureInInventory(player);
	}

	/**
	 * Evaluates player inventory, biome, time of day, and vitals once per second.
	 */
	public void tickPlayer(ServerPlayer player) {
		SparkyPlayerState state = this.states.computeIfAbsent(player.getUUID(), id -> new SparkyPlayerState());
		if (player.isCreative()) {
			state.greeted = true;
			return;
		}

		if (!state.greeted) {
			if (state.joinDelayTicks > 0) {
				state.joinDelayTicks--;
				return;
			}
			state.greeted = true;
			sendWelcome(player);
			return;
		}

		if (state.muted) {
			return;
		}

		if (state.lowHealthCooldownTicks > 0) {
			state.lowHealthCooldownTicks--;
		}
		if (state.lowFoodCooldownTicks > 0) {
			state.lowFoodCooldownTicks--;
		}

		checkMilestones(player, state);
		checkDuskWarning(player, state);
		checkVitals(player, state);
	}

	/**
	 * Marks the starter shelter milestone complete after the automated builder finishes.
	 */
	public void markShelterBuilt(ServerPlayer player) {
		SparkyPlayerState state = this.states.computeIfAbsent(player.getUUID(), id -> new SparkyPlayerState());
		state.gotWood = true;
		state.gotCraftingTable = true;
		state.gotPickaxe = true;
		state.gotStoneOrCoal = true;
		state.gotShelterPrep = true;
	}

	/**
	 * Returns true if proactive voice/notifications are muted for the player.
	 */
	public boolean isMuted(ServerPlayer player) {
		SparkyPlayerState state = this.states.get(player.getUUID());
		return state != null && state.muted;
	}

	/**
	 * Builds a compact JSON telemetry snapshot of the player's world, depot chests, fleet, and inventory.
	 */
	public JsonObject buildTelemetryJson(
		ServerPlayer player,
		SparkyGatherer gatherer,
		SparkyDepot depot,
		SparkyOrchestrator orchestrator,
		SparkyShelterBuilder builder,
		SparkyFarmer farmer,
		SparkyFleetMonitor fleetMonitor
	) {
		SparkyPlayerState state = this.states.computeIfAbsent(player.getUUID(), id -> new SparkyPlayerState());
		syncProgressFromInventory(player.getInventory(), state);

		ServerLevel level = player.level();
		BlockPos pos = player.blockPosition();
		long dayTime = Math.floorMod(level.getOverworldClockTime(), 24000L);
		int totalWood = depot != null
			? depot.countPlankEquivalentIncludingDepot(player)
			: SparkyShelterBuilder.countPlankEquivalent(player.getInventory());

		JsonObject root = new JsonObject();
		root.addProperty("player", player.getName().getString());
		root.addProperty("biome", formatBiomeName(level, pos));
		root.addProperty("time_phase", formatTimePhase(dayTime));
		root.addProperty("health", Math.round(player.getHealth()));
		root.addProperty("max_health", Math.round(player.getMaxHealth()));
		root.addProperty("food", player.getFoodData().getFoodLevel());
		root.addProperty("gamemode", player.gameMode.getGameModeForPlayer().name().toLowerCase());
		root.addProperty("wood_planks", totalWood);
		root.addProperty("shelter_cost", SparkyShelterBuilder.REQUIRED_PLANKS);
		root.addProperty("tower_cost", SparkyShelterBuilder.REQUIRED_TOWER_PLANKS);
		root.addProperty("bridge_cost", SparkyShelterBuilder.REQUIRED_BRIDGE_PLANKS);
		root.addProperty("farm_cost", SparkyShelterBuilder.REQUIRED_FARM_PLANKS);
		root.addProperty("greenhouse_cost", SparkyShelterBuilder.REQUIRED_GREENHOUSE_PLANKS);
		root.addProperty("storage_cost", SparkyShelterBuilder.REQUIRED_STORAGE_PLANKS);
		root.addProperty("house_cost", SparkyShelterBuilder.REQUIRED_HOUSE_PLANKS);
		root.addProperty("depot_cost", SparkyDepot.DEPOT_COST_PLANKS);
		root.addProperty("expand_depot_cost", SparkyDepot.EXPAND_DEPOT_COST_PLANKS);
		root.addProperty("has_house_anchor", builder != null && builder.hasHouseAnchor(player));
		root.addProperty("muted", state.muted);
		root.addProperty("gatherer_status", gatherer != null ? gatherer.describeStatus(player.getUUID()) : "inactivo");
		root.addProperty("farmer_status", farmer != null ? farmer.describeStatus(player.getUUID()) : "inactivo");
		root.addProperty("orchestrator_status", orchestrator != null ? orchestrator.describeStatus(player.getUUID()) : "sin plan activo");
		if (depot != null) {
			root.add("depot", depot.buildDepotTelemetry(player));
		}
		if (fleetMonitor != null) {
			root.add("fleet", fleetMonitor.buildFleetTelemetry(player, depot));
		}
		root.add("nearby_scan", SparkyWorldScanner.scanEnvironment(player));

		JsonObject posObj = new JsonObject();
		posObj.addProperty("x", pos.getX());
		posObj.addProperty("y", pos.getY());
		posObj.addProperty("z", pos.getZ());
		root.add("pos", posObj);

		JsonObject milestones = new JsonObject();
		milestones.addProperty("wood", state.gotWood);
		milestones.addProperty("crafting_table", state.gotCraftingTable);
		milestones.addProperty("pickaxe", state.gotPickaxe);
		milestones.addProperty("stone_or_coal", state.gotStoneOrCoal);
		milestones.addProperty("shelter_prep", state.gotShelterPrep);
		root.add("milestones", milestones);

		Inventory inv = player.getInventory();
		int cobbleCount = 0;
		int coalCount = 0;
		int ironCount = 0;
		int sticksCount = 0;
		int dirtCount = 0;
		for (int i = 0; i < inv.getContainerSize(); i++) {
			ItemStack stack = inv.getItem(i);
			if (stack.isEmpty()) {
				continue;
			}
			if (stack.is(Items.COBBLESTONE)) {
				cobbleCount += stack.getCount();
			} else if (stack.is(ItemTags.COALS)) {
				coalCount += stack.getCount();
			} else if (stack.is(Items.IRON_INGOT)) {
				ironCount += stack.getCount();
			} else if (stack.is(Items.STICK)) {
				sticksCount += stack.getCount();
			} else if (stack.is(Items.DIRT)) {
				dirtCount += stack.getCount();
			}
		}
		root.addProperty("cobble_count", cobbleCount);
		root.addProperty("coal_count", coalCount);
		root.addProperty("iron_ingot_count", ironCount);
		root.addProperty("sticks_count", sticksCount);
		root.addProperty("dirt_count", dirtCount);

		Map<String, Integer> counts = new LinkedHashMap<>();
		for (int i = 0; i < inv.getContainerSize(); i++) {
			ItemStack stack = inv.getItem(i);
			if (stack.isEmpty() || SparkyCommunicator.isCommunicator(stack)) {
				continue;
			}
			String itemKey = BuiltInRegistries.ITEM.getKey(stack.getItem()).getPath();
			counts.merge(itemKey, stack.getCount(), Integer::sum);
		}
		JsonArray invArr = new JsonArray();
		int limit = 0;
		for (Map.Entry<String, Integer> entry : counts.entrySet()) {
			if (limit++ >= 12) {
				break;
			}
			invArr.add(entry.getKey() + "x" + entry.getValue());
		}
		root.add("inventory", invArr);

		return root;
	}

	/**
	 * Displays a dynamic AI reply already spoken by the local Kokoro TTS engine.
	 */
	public void sendSpokenReply(ServerPlayer player, String reply) {
		if (reply == null || reply.isBlank()) {
			return;
		}
		sendSparkyLine(player, ChatFormatting.AQUA, reply);
		String shortHud = reply.length() > 72 ? reply.substring(0, 69) + "..." : reply;
		player.sendOverlayMessage(Component.literal("S.P.A.R.K.Y.: " + shortHud).withStyle(ChatFormatting.AQUA));
	}

	/**
	 * Prints the player's current world context and Stage 0 checklist.
	 */
	public void sendStatus(ServerPlayer player) {
		SparkyPlayerState state = this.states.computeIfAbsent(player.getUUID(), id -> new SparkyPlayerState());
		syncProgressFromInventory(player.getInventory(), state);
		ServerLevel level = player.level();
		BlockPos pos = player.blockPosition();
		long dayTime = Math.floorMod(level.getOverworldClockTime(), 24000L);
		int woodPlanks = SparkyShelterBuilder.countPlankEquivalent(player.getInventory());

		sendSparkyLine(player, ChatFormatting.AQUA,
			"Estado -> Bioma: " + formatBiomeName(level, pos)
			+ " | Pos: " + pos.getX() + ", " + pos.getY() + ", " + pos.getZ()
			+ " | Fase: " + formatTimePhase(dayTime)
			+ " | Salud: " + Math.round(player.getHealth()) + "/" + Math.round(player.getMaxHealth())
			+ " | Hambre: " + player.getFoodData().getFoodLevel() + "/20"
			+ " | Madera refugio: " + woodPlanks + "/" + SparkyShelterBuilder.REQUIRED_PLANKS
			+ (state.muted ? " | Avisos: SILENCIADOS" : ""));

		String checklist = "Progreso Etapa 0: "
			+ mark(state.gotWood) + " Madera  "
			+ mark(state.gotCraftingTable) + " Mesa  "
			+ mark(state.gotPickaxe) + " Pico  "
			+ mark(state.gotStoneOrCoal) + " Piedra/Carbón  "
			+ mark(state.gotShelterPrep) + " Refugio";
		player.sendSystemMessage(Component.literal(checklist).withStyle(ChatFormatting.GRAY));
	}

	/**
	 * Speaks and prints the next contextual tip based on current Stage 0 progress.
	 */
	public void sendCurrentTip(ServerPlayer player) {
		sendCurrentTip(player, false);
	}

	/**
	 * Prints the next contextual tip, optionally suppressing canned audio when AI already spoke.
	 */
	public void sendCurrentTip(ServerPlayer player, boolean silentVoice) {
		SparkyPlayerState state = this.states.computeIfAbsent(player.getUUID(), id -> new SparkyPlayerState());
		syncProgressFromInventory(player.getInventory(), state);

		if (!state.gotWood) {
			speak(player, silentVoice ? null : SparkySounds.WELCOME, ChatFormatting.GREEN,
				"Primer paso: tala 4 o 5 troncos de árbol usando RT con el mando. Pulsa D-Pad arriba para abrir el chat cuando quieras hablarme.",
				"S.P.A.R.K.Y.: Tala troncos con RT");
		} else if (!state.gotCraftingTable) {
			speak(player, silentVoice ? null : SparkySounds.WOOD, ChatFormatting.GREEN,
				"Pulsa Y para abrir el inventario, convierte los troncos en tablones y fabrica una Mesa de crafteo.",
				"S.P.A.R.K.Y.: Pulsa Y y fabrica Mesa de crafteo");
		} else if (!state.gotPickaxe) {
			speak(player, silentVoice ? null : SparkySounds.CRAFTING_TABLE, ChatFormatting.GREEN,
				"Pon la Mesa de crafteo en tu barra con Y, selecciónala con LB o RB, colócala en el suelo con LT y craftea un Pico de madera.",
				"S.P.A.R.K.Y.: Coloca la Mesa con LT y haz Pico");
		} else if (!state.gotStoneOrCoal) {
			speak(player, silentVoice ? null : SparkySounds.PICKAXE, ChatFormatting.GREEN,
				"Pica adoquín con RT y busca carbón para antorchas. Con 24 tablones pídeme por chat que construya tu refugio.",
				"S.P.A.R.K.Y.: Pica piedra y carbón con RT");
		} else if (!state.gotShelterPrep) {
			int wood = SparkyShelterBuilder.countPlankEquivalent(player.getInventory());
			speak(player, silentVoice ? null : SparkySounds.STONE_COAL, ChatFormatting.GREEN,
				"Tienes " + wood + "/24 tablones equivalentes. Pídemelo por chat o agáchate + LT para desplegar tu refugio inicial.",
				"S.P.A.R.K.Y.: Madera " + wood + "/24 para refugio");
		} else {
			speak(player, silentVoice ? null : SparkySounds.SHELTER_PREP, ChatFormatting.GOLD,
				"Etapa 0 completada. Siguiente meta: picar hierro en cuevas, fundir lingotes y fabricar escudo y pico de hierro.",
				"S.P.A.R.K.Y.: Busca hierro y fabrica escudo");
		}
	}

	/**
	 * Resets Stage 0 milestones for the player and replays the welcome prompt.
	 */
	public void resetPlayer(ServerPlayer player) {
		SparkyPlayerState state = this.states.computeIfAbsent(player.getUUID(), id -> new SparkyPlayerState());
		state.resetProgress();
		sendSparkyLine(player, ChatFormatting.YELLOW, "Guía de Etapa 0 reiniciada. Evaluando entorno de nuevo...");
	}

	/**
	 * Toggles proactive alerts on or off for the player.
	 */
	public void toggleMute(ServerPlayer player) {
		SparkyPlayerState state = this.states.computeIfAbsent(player.getUUID(), id -> new SparkyPlayerState());
		setMuted(player, !state.muted, false);
	}

	/**
	 * Sets proactive alert mute state explicitly.
	 */
	public void setMuted(ServerPlayer player, boolean muted, boolean silentVoice) {
		SparkyPlayerState state = this.states.computeIfAbsent(player.getUUID(), id -> new SparkyPlayerState());
		state.muted = muted;
		if (!silentVoice) {
			String text = state.muted
				? "Avisos proactivos silenciados. Puedes hablarme por chat normal o usar el Comunicador."
				: "Avisos proactivos reactivados.";
			sendSparkyLine(player, ChatFormatting.YELLOW, text);
		}
	}

	private void sendWelcome(ServerPlayer player) {
		SparkyPlayerState state = this.states.computeIfAbsent(player.getUUID(), id -> new SparkyPlayerState());
		syncProgressFromInventory(player.getInventory(), state);
		state.proactiveCooldownEvals = 8;

		ServerLevel level = player.level();
		BlockPos pos = player.blockPosition();
		long dayTime = Math.floorMod(level.getOverworldClockTime(), 24000L);
		int woodPlanks = SparkyShelterBuilder.countPlankEquivalent(player.getInventory());

		sendSparkyLine(player, ChatFormatting.AQUA,
			"En línea, " + player.getName().getString()
			+ ". Bioma: " + formatBiomeName(level, pos)
			+ " (" + pos.getX() + ", " + pos.getY() + ", " + pos.getZ() + ")"
			+ " | " + formatTimePhase(dayTime)
			+ " | Madera: " + woodPlanks + " tablones.");

		if (!state.gotWood) {
			speak(player, SparkySounds.WELCOME, ChatFormatting.WHITE,
				"Pulsa D-Pad arriba para abrir el chat y escribirme normal, o usa el Comunicador (LT).",
				"S.P.A.R.K.Y.: En línea — D-Pad arriba para chat o LT");
		} else {
			player.sendOverlayMessage(Component.literal("S.P.A.R.K.Y.: En línea (" + formatBiomeName(level, pos) + ")")
				.withStyle(ChatFormatting.AQUA));
			level.playSound(null, pos, SoundEvents.AMETHYST_BLOCK_CHIME, SoundSource.PLAYERS, 0.7f, 1.15f);
		}
	}

	private void checkMilestones(ServerPlayer player, SparkyPlayerState state) {
		if (state.proactiveCooldownEvals > 0) {
			state.proactiveCooldownEvals--;
			return;
		}
		Inventory inv = player.getInventory();

		if (!state.gotWood && (inv.contains(ItemTags.LOGS) || inv.contains(ItemTags.PLANKS))) {
			state.gotWood = true;
			state.proactiveCooldownEvals = 8;
			speak(player, SparkySounds.WOOD, ChatFormatting.GREEN,
				"Bien, ya tienes madera. Pulsa Y para convertir troncos en tablones y hacer una Mesa de crafteo.",
				"S.P.A.R.K.Y.: Fabrica una Mesa de crafteo");
		} else if (!state.gotCraftingTable && inv.contains(stack -> stack.is(Items.CRAFTING_TABLE))) {
			state.gotWood = true;
			state.gotCraftingTable = true;
			state.proactiveCooldownEvals = 8;
			speak(player, SparkySounds.CRAFTING_TABLE, ChatFormatting.GREEN,
				"Mesa de crafteo lista. Selecciónala con LB/RB, colócala con LT y fabrica un Pico de madera.",
				"S.P.A.R.K.Y.: Craftea un Pico de madera");
		} else if (!state.gotPickaxe && inv.contains(ItemTags.PICKAXES)) {
			state.gotWood = true;
			state.gotCraftingTable = true;
			state.gotPickaxe = true;
			state.proactiveCooldownEvals = 8;
			speak(player, SparkySounds.PICKAXE, ChatFormatting.GREEN,
				"Ya tienes pico. Pica adoquín con RT para mejorar herramientas y busca carbón para antorchas.",
				"S.P.A.R.K.Y.: Pica piedra y carbón");
		} else if (!state.gotStoneOrCoal && (inv.contains(stack -> stack.is(Items.COBBLESTONE)) || inv.contains(ItemTags.COALS))) {
			state.gotWood = true;
			state.gotCraftingTable = true;
			state.gotPickaxe = true;
			state.gotStoneOrCoal = true;
			state.proactiveCooldownEvals = 8;
			speak(player, SparkySounds.STONE_COAL, ChatFormatting.GREEN,
				"Buen botín. Con 24 tablones equivalentes, pídeme construir un refugio por chat o agáchate + LT.",
				"S.P.A.R.K.Y.: Pide tu refugio por chat o LT");
		} else if (!state.gotShelterPrep && (inv.contains(stack -> stack.is(Items.TORCH) || stack.is(Items.FURNACE)) || inv.contains(ItemTags.BEDS))) {
			state.gotWood = true;
			state.gotCraftingTable = true;
			state.gotPickaxe = true;
			state.gotStoneOrCoal = true;
			state.gotShelterPrep = true;
			state.proactiveCooldownEvals = 8;
			speak(player, SparkySounds.SHELTER_PREP, ChatFormatting.GOLD,
				"Asentamiento inicial encaminado (Etapa 0 completada). Siguiente objetivo: conseguir hierro y escudo.",
				"S.P.A.R.K.Y.: Etapa 0 completada");
		}
	}

	private void syncProgressFromInventory(Inventory inv, SparkyPlayerState state) {
		if (inv.contains(ItemTags.LOGS) || inv.contains(ItemTags.PLANKS)) {
			state.gotWood = true;
		}
		if (inv.contains(stack -> stack.is(Items.CRAFTING_TABLE))) {
			state.gotWood = true;
			state.gotCraftingTable = true;
		}
		if (inv.contains(ItemTags.PICKAXES)) {
			state.gotWood = true;
			state.gotCraftingTable = true;
			state.gotPickaxe = true;
		}
		if (inv.contains(stack -> stack.is(Items.COBBLESTONE)) || inv.contains(ItemTags.COALS)) {
			state.gotWood = true;
			state.gotCraftingTable = true;
			state.gotPickaxe = true;
			state.gotStoneOrCoal = true;
		}
		if (inv.contains(stack -> stack.is(Items.TORCH) || stack.is(Items.FURNACE)) || inv.contains(ItemTags.BEDS)) {
			state.gotWood = true;
			state.gotCraftingTable = true;
			state.gotPickaxe = true;
			state.gotStoneOrCoal = true;
			state.gotShelterPrep = true;
		}
	}

	private void checkDuskWarning(ServerPlayer player, SparkyPlayerState state) {
		ServerLevel level = player.level();
		if (level.getDifficulty() == Difficulty.PEACEFUL) {
			return;
		}
		long dayTime = Math.floorMod(level.getOverworldClockTime(), 24000L);
		boolean eveningOrNight = (dayTime >= 11800L && dayTime < 23000L) || level.isDarkOutside();

		if (eveningOrNight && !state.warnedDusk) {
			state.warnedDusk = true;
			speak(player, SparkySounds.DUSK, ChatFormatting.YELLOW,
				"Cae la tarde: en la oscuridad aparecen monstruos. Ilumina tu zona con antorchas o cúbrete en un refugio.",
				"S.P.A.R.K.Y.: Cae la noche, busca refugio");
		} else if (!eveningOrNight && dayTime < 6000L) {
			state.warnedDusk = false;
		}
	}

	private void checkVitals(ServerPlayer player, SparkyPlayerState state) {
		if (player.isCreative() || player.isSpectator()) {
			return;
		}
		if (player.getHealth() <= 8.0f && state.lowHealthCooldownTicks == 0) {
			state.lowHealthCooldownTicks = ALERT_COOLDOWN_EVALS;
			speak(player, SparkySounds.LOW_HEALTH, ChatFormatting.RED,
				"Alerta de salud baja (" + Math.round(player.getHealth()) + " PV). Aléjate del peligro y asegúrate de tener comida.",
				"S.P.A.R.K.Y.: Salud baja");
		}
		if (player.getFoodData().getFoodLevel() <= 6 && state.lowFoodCooldownTicks == 0) {
			state.lowFoodCooldownTicks = ALERT_COOLDOWN_EVALS;
			speak(player, SparkySounds.LOW_FOOD, ChatFormatting.GOLD,
				"Nivel de hambre bajo (" + player.getFoodData().getFoodLevel() + "/20). Come algo para poder regenerar salud.",
				"S.P.A.R.K.Y.: Nivel de hambre bajo");
		}
	}

	private static String formatBiomeName(ServerLevel level, BlockPos pos) {
		Holder<Biome> holder = level.getBiome(pos);
		return holder.unwrapKey()
			.map(ResourceKey::identifier)
			.map(Identifier::getPath)
			.map(path -> BIOME_NAMES_ES.getOrDefault(path, path.replace('_', ' ')))
			.orElse("desconocido");
	}

	private static String formatTimePhase(long dayTime) {
		if (dayTime < 1000L) {
			return "Amanecer";
		}
		if (dayTime < 11800L) {
			return "Día";
		}
		if (dayTime < 13500L) {
			return "Atardecer";
		}
		return "Noche";
	}

	private static String mark(boolean done) {
		return done ? "[OK]" : "[ ]";
	}

	private static void speak(ServerPlayer player, SoundEvent voice, ChatFormatting bodyColor, String chatMessage, String overlayText) {
		sendSparkyLine(player, bodyColor, chatMessage);
		player.sendOverlayMessage(Component.literal(overlayText).withStyle(bodyColor));
		if (voice != null) {
			player.level().playSound(null, player.blockPosition(), voice, SoundSource.PLAYERS, 1.0f, 1.0f);
		}
	}

	private static void sendSparkyLine(ServerPlayer player, ChatFormatting bodyColor, String message) {
		Component line = Component.literal("[S.P.A.R.K.Y.] ")
			.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
			.append(Component.literal(message).withStyle(bodyColor));
		player.sendSystemMessage(line);
	}
}
