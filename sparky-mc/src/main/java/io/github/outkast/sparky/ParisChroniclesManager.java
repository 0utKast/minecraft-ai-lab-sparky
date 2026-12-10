package io.github.outkast.sparky;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.mojang.math.Transformation;
import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.GlobalPos;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.RegistryAccess;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Display;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.ai.attributes.AttributeInstance;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.npc.villager.Villager;
import net.minecraft.world.entity.npc.villager.VillagerData;
import net.minecraft.world.entity.npc.villager.VillagerProfession;
import net.minecraft.world.entity.npc.villager.VillagerType;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.component.CustomData;
import net.minecraft.world.item.component.LodestoneTracker;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import org.joml.Vector3f;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Motor narrativo dirigido por datos para «Crónicas de París» sobre Paris_Monumental.
 * Gestiona NPCs históricos persistentes con bocadillos 3D compactos, brújula ActionBar,
 * /paris ir, diálogo libre con memoria persistente y voz Kokoro por personaje.
 */
public final class ParisChroniclesManager {
	public static final String PARIS_NPC_TAG = "paris_chronicle_npc";
	public static final String PARIS_BUBBLE_TAG = "paris_chronicle_bubble";
	private static final String NPC_ID_TAG_PREFIX = "paris_npc_id_";
	private static final String JOURNAL_TAG = "paris_chronicle_journal";
	private static final String COMPASS_TAG = "paris_chronicle_compass";
	private static final String CLUE_TAG = "paris_chronicle_clue";
	private static final String DEFAULT_CHRONICLE_PATH = "C:\\proyectos_python\\Mods_Minecraft\\paris_notre_dame\\chronicles\\san_bartolome.json";

	private static final int BUBBLE_COLOR_IDLE = 0xAA16120E;
	private static final int BUBBLE_COLOR_SPEAK = 0xD8201812;
	private static final float BUBBLE_SCALE = 0.52f;

	private record NpcDef(
		String id,
		String displayName,
		String roleTitle,
		ChatFormatting color,
		ResourceKey<VillagerProfession> profession,
		ResourceKey<VillagerType> biomeType,
		Item heldItem,
		double x,
		double y,
		double z,
		float yaw,
		String voice,
		double voiceSpeed,
		String idleBubble,
		String greeting,
		List<String> aliases
	) {
	}

	private record StageTarget(
		String npcId,
		String label,
		double x,
		double y,
		double z,
		double tpX,
		double tpZ,
		float tpYaw
	) {
	}

	private record ChronicleDef(
		String id,
		String title,
		double startX,
		double startY,
		double startZ,
		float startYaw,
		float startPitch,
		double proximityX,
		double proximityY,
		double proximityZ,
		double proximityRadius,
		String introTitle,
		String introSubtitle,
		String initialStage,
		Map<String, String> stages,
		Map<String, StageTarget> stageTargets,
		List<NpcDef> npcs
	) {
	}

	private static final class NpcRuntime {
		final NpcDef def;
		Villager entity;
		Display.TextDisplay bubble;
		String speechText = "";
		long bubbleUntilTick = 0L;
		UUID lookingAtPlayer;
		long lookUntilTick = 0L;

		NpcRuntime(NpcDef def) {
			this.def = def;
		}
	}

	private static final class PlayerSession {
		String stage = "stage_0_start";
		String stageObjective = "";
		final Set<String> unlockedClues = new LinkedHashSet<>();
		final Map<String, String> clueSummaries = new LinkedHashMap<>();
		String focusedNpcId;
		long focusedUntilTick = 0L;
		boolean proximityTriggered = false;
	}

	private static final class BellSequence {
		final BlockPos pos;
		int remainingStrikes;
		long nextStrikeTick;

		BellSequence(BlockPos pos, int strikes, long firstTick) {
			this.pos = pos;
			this.remainingStrikes = strikes;
			this.nextStrikeTick = firstTick;
		}
	}

	private final SparkyBrainClient brainClient;
	private final Map<String, NpcRuntime> npcs = new LinkedHashMap<>();
	private final Map<UUID, PlayerSession> sessions = new ConcurrentHashMap<>();
	private final List<BellSequence> bellSequences = new ArrayList<>();
	private ChronicleDef chronicle;
	private boolean active = false;
	private long tickNow = 0L;

	public ParisChroniclesManager(SparkyBrainClient brainClient) {
		this.brainClient = brainClient;
		loadChronicleDefinition();
	}

	// =========================================================================
	// CARGA DECLARATIVA DESDE JSON
	// =========================================================================

	public synchronized boolean reloadFromDisk(ServerPlayer requester) {
		boolean ok = loadChronicleDefinition();
		this.brainClient.sendParisReloadAsync();
		if (ok && requester != null && this.active) {
			spawnOrRebindNpcs(requester.level(), false);
		}
		if (requester != null) {
			sendChronicleBanner(requester, ok
				? "Crónica recargada desde JSON: " + this.chronicle.title() + " (" + this.chronicle.npcs().size() + " testigos)."
				: "No se pudo leer san_bartolome.json; revisa el formato.", ok ? ChatFormatting.GREEN : ChatFormatting.RED);
		}
		return ok;
	}

	private boolean loadChronicleDefinition() {
		Path path = resolveChronicleFile();
		try {
			if (!Files.isRegularFile(path)) {
				SparkyMod.LOGGER.warn("Archivo de crónica de París no encontrado: {}", path);
				return false;
			}
			String raw = Files.readString(path, StandardCharsets.UTF_8);
			JsonObject root = JsonParser.parseString(raw).getAsJsonObject();

			String id = getStr(root, "id", "san_bartolome");
			String title = getStr(root, "title", "Crónicas de París");
			JsonObject sp = root.getAsJsonObject("start_pos");
			double sx = sp != null ? sp.get("x").getAsDouble() : -1244.5;
			double sy = sp != null ? sp.get("y").getAsDouble() : 64.0;
			double sz = sp != null ? sp.get("z").getAsDouble() : -582.5;
			float syaw = sp != null ? sp.get("yaw").getAsFloat() : -90.0f;
			float spitch = sp != null ? sp.get("pitch").getAsFloat() : 0.0f;

			JsonObject pp = root.getAsJsonObject("proximity_pos");
			double px = pp != null ? pp.get("x").getAsDouble() : -1235.5;
			double py = pp != null ? pp.get("y").getAsDouble() : 64.0;
			double pz = pp != null ? pp.get("z").getAsDouble() : -582.5;
			double prad = pp != null ? pp.get("radius").getAsDouble() : 16.0;

			String introTitle = getStr(root, "intro_title", "París · 1572");
			String introSub = getStr(root, "intro_subtitle", title);
			String initialStage = getStr(root, "initial_stage", "stage_0_start");

			Map<String, String> stages = new LinkedHashMap<>();
			if (root.has("stages") && root.get("stages").isJsonObject()) {
				for (Map.Entry<String, JsonElement> e : root.getAsJsonObject("stages").entrySet()) {
					stages.put(e.getKey(), e.getValue().getAsString());
				}
			}

			Map<String, StageTarget> stageTargets = new LinkedHashMap<>();
			if (root.has("stage_targets") && root.get("stage_targets").isJsonObject()) {
				for (Map.Entry<String, JsonElement> e : root.getAsJsonObject("stage_targets").entrySet()) {
					if (!e.getValue().isJsonObject()) {
						continue;
					}
					JsonObject t = e.getValue().getAsJsonObject();
					double tx = t.has("x") ? t.get("x").getAsDouble() : -1235.5;
					double ty = t.has("y") ? t.get("y").getAsDouble() : 64.0;
					double tz = t.has("z") ? t.get("z").getAsDouble() : -582.5;
					stageTargets.put(e.getKey(), new StageTarget(
						getStr(t, "npc_id", "maitre_jacques"),
						getStr(t, "label", "París"),
						tx,
						ty,
						tz,
						t.has("tp_x") ? t.get("tp_x").getAsDouble() : tx - 6.0,
						t.has("tp_z") ? t.get("tp_z").getAsDouble() : tz,
						t.has("tp_yaw") ? t.get("tp_yaw").getAsFloat() : -90.0f
					));
				}
			}

			List<NpcDef> npcDefs = new ArrayList<>();
			if (root.has("npcs") && root.get("npcs").isJsonArray()) {
				for (JsonElement el : root.getAsJsonArray("npcs")) {
					if (!el.isJsonObject()) {
						continue;
					}
					JsonObject o = el.getAsJsonObject();
					JsonObject posObj = o.getAsJsonObject("pos");
					List<String> aliases = new ArrayList<>();
					if (o.has("aliases") && o.get("aliases").isJsonArray()) {
						for (JsonElement ae : o.getAsJsonArray("aliases")) {
							aliases.add(ae.getAsString());
						}
					}
					npcDefs.add(new NpcDef(
						getStr(o, "id", "npc"),
						getStr(o, "display_name", "Testigo"),
						getStr(o, "role_title", "París 1572"),
						parseColor(getStr(o, "color", "GOLD")),
						parseProfession(getStr(o, "profession", "CLERIC")),
						parseBiome(getStr(o, "biome_type", "PLAINS")),
						parseItem(getStr(o, "held_item", "BELL")),
						posObj != null ? posObj.get("x").getAsDouble() : -1235.5,
						posObj != null ? posObj.get("y").getAsDouble() : 64.0,
						posObj != null ? posObj.get("z").getAsDouble() : -582.5,
						posObj != null ? posObj.get("yaw").getAsFloat() : 90.0f,
						getStr(o, "voice", "em_santa"),
						o.has("voice_speed") ? o.get("voice_speed").getAsDouble() : 0.95,
						getStr(o, "idle_bubble", "🔔 Mirando el campanario..."),
						getStr(o, "greeting", "Acercaros, forastero."),
						aliases
					));
				}
			}

			this.chronicle = new ChronicleDef(
				id, title, sx, sy, sz, syaw, spitch,
				px, py, pz, prad, introTitle, introSub, initialStage, stages, stageTargets, npcDefs
			);
			return true;
		} catch (Exception ex) {
			SparkyMod.LOGGER.error("Error parseando crónica de París {}: {}", path, ex.getMessage());
			return false;
		}
	}

	private static Path resolveChronicleFile() {
		String envDir = System.getenv("PARIS_CHRONICLES_DIR");
		if (envDir != null && !envDir.isBlank()) {
			Path cand = Path.of(envDir, "san_bartolome.json");
			if (Files.isRegularFile(cand)) {
				return cand;
			}
		}
		Path rel = Path.of("..", "paris_notre_dame", "chronicles", "san_bartolome.json");
		if (Files.isRegularFile(rel)) {
			return rel.toAbsolutePath().normalize();
		}
		return Path.of(DEFAULT_CHRONICLE_PATH);
	}

	// =========================================================================
	// OBJETOS FÍSICOS DE CRÓNICA (CUADERNO DEL CRONISTA & PISTAS)
	// =========================================================================

	public static boolean isJournal(ItemStack stack) {
		if (stack.isEmpty() || !stack.is(Items.BOOK)) {
			return false;
		}
		CustomData data = stack.get(DataComponents.CUSTOM_DATA);
		return data != null && data.copyTag().getBooleanOr(JOURNAL_TAG, false);
	}

	public static boolean isChronicleCompass(ItemStack stack) {
		if (stack.isEmpty() || !stack.is(Items.COMPASS)) {
			return false;
		}
		CustomData data = stack.get(DataComponents.CUSTOM_DATA);
		return data != null && data.copyTag().getBooleanOr(COMPASS_TAG, false);
	}

	public static boolean ensureJournalInInventory(ServerPlayer player) {
		Inventory inv = player.getInventory();
		if (inv.contains(ParisChroniclesManager::isJournal)) {
			return false;
		}
		ItemStack book = new ItemStack(Items.BOOK);
		book.set(DataComponents.CUSTOM_NAME,
			Component.literal("Cuaderno del Cronista — París 1572").withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD));
		book.set(DataComponents.ENCHANTMENT_GLINT_OVERRIDE, Boolean.TRUE);
		CompoundTag tag = new CompoundTag();
		tag.putBoolean(JOURNAL_TAG, true);
		book.set(DataComponents.CUSTOM_DATA, CustomData.of(tag));
		if (!inv.add(book)) {
			player.spawnAtLocation(player.level(), book);
		}
		return true;
	}

	private static void ensureOrUpdateCompass(ServerPlayer player, StageTarget target) {
		if (target == null) {
			return;
		}
		GlobalPos gPos = GlobalPos.of(player.level().dimension(), BlockPos.containing(target.x(), target.y(), target.z()));
		LodestoneTracker tracker = new LodestoneTracker(Optional.of(gPos), false);
		Component name = Component.literal("Brújula del Cronista — " + target.label()).withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD);

		Inventory inv = player.getInventory();
		for (int i = 0; i < inv.getContainerSize(); i++) {
			ItemStack existing = inv.getItem(i);
			if (isChronicleCompass(existing)) {
				existing.set(DataComponents.CUSTOM_NAME, name);
				existing.set(DataComponents.LODESTONE_TRACKER, tracker);
				return;
			}
		}

		ItemStack compass = new ItemStack(Items.COMPASS);
		compass.set(DataComponents.CUSTOM_NAME, name);
		compass.set(DataComponents.LODESTONE_TRACKER, tracker);
		CompoundTag tag = new CompoundTag();
		tag.putBoolean(COMPASS_TAG, true);
		compass.set(DataComponents.CUSTOM_DATA, CustomData.of(tag));
		if (!inv.add(compass)) {
			player.spawnAtLocation(player.level(), compass);
		}
	}

	public synchronized void onUseCompass(ServerPlayer player) {
		if (this.chronicle == null && !loadChronicleDefinition()) {
			return;
		}
		this.active = true;
		PlayerSession session = getOrCreateSession(player.getUUID());
		StageTarget t = targetForStage(session.stage);
		if (t == null) {
			sendChronicleBanner(player, "Usa /paris iniciar para activar el primer objetivo.", ChatFormatting.YELLOW);
			return;
		}
		ensureOrUpdateCompass(player, t);
		spawnGuideTrail(player.level(), player, t, true);
		player.level().playSound(null, player.blockPosition(), SoundEvents.AMETHYST_BLOCK_CHIME, SoundSource.NEUTRAL, 0.85f, 1.25f);
		double dx = t.x() - player.getX();
		double dz = t.z() - player.getZ();
		double dist = Math.hypot(dx, dz);
		sendChronicleBanner(
			player,
			String.format(Locale.ROOT, "La brújula apunta hacia %s (%.0f m %s). Sigue las chispas doradas o usa /paris ir.",
				t.label(), dist, cardinalDir(dx, dz)),
			ChatFormatting.AQUA
		);
		sendActionBarCompass(player, session);
	}

	private static void giveCluePaper(ServerPlayer player, String clueId, String itemName) {
		Inventory inv = player.getInventory();
		for (int i = 0; i < inv.getContainerSize(); i++) {
			ItemStack st = inv.getItem(i);
			CustomData cd = st.get(DataComponents.CUSTOM_DATA);
			if (cd != null && clueId.equals(cd.copyTag().getStringOr(CLUE_TAG, ""))) {
				return;
			}
		}
		ItemStack note = new ItemStack(Items.PAPER);
		note.set(DataComponents.CUSTOM_NAME,
			Component.literal(itemName).withStyle(ChatFormatting.YELLOW, ChatFormatting.BOLD));
		note.set(DataComponents.ENCHANTMENT_GLINT_OVERRIDE, Boolean.TRUE);
		CompoundTag tag = new CompoundTag();
		tag.putString(CLUE_TAG, clueId);
		note.set(DataComponents.CUSTOM_DATA, CustomData.of(tag));
		if (!inv.add(note)) {
			player.spawnAtLocation(player.level(), note);
		}
	}

	// =========================================================================
	// CICLO DE VIDA, SINCRONIZACIÓN Y COMANDOS (/paris ...)
	// =========================================================================

	public synchronized void onPlayerJoin(ServerPlayer player) {
		if (this.chronicle == null) {
			return;
		}
		syncSessionFromBrain(player, false);
	}

	private void syncSessionFromBrain(ServerPlayer player, boolean showBannerAfter) {
		UUID playerUuid = player.getUUID();
		String playerName = player.getName().getString();
		String chronicleId = this.chronicle.id();
		MinecraftServer server = player.level().getServer();

		this.brainClient.sendParisStateAsync(playerName, chronicleId).thenAccept(st -> server.execute(() -> {
			synchronized (ParisChroniclesManager.this) {
				ServerPlayer livePlayer = server.getPlayerList().getPlayer(playerUuid);
				if (livePlayer == null || this.chronicle == null) {
					return;
				}
				PlayerSession session = getOrCreateSession(playerUuid);
				if (st.connected()) {
					if (!st.stage().isBlank()) {
						session.stage = canonicalStage(st.stage());
					}
					if (!st.stageObjective().isBlank()) {
						session.stageObjective = st.stageObjective();
					}
					for (String cid : st.unlockedClues()) {
						session.unlockedClues.add(cid);
					}
				}
				ensureOrUpdateCompass(livePlayer, targetForStage(session.stage));
				if (showBannerAfter) {
					printStartBanner(livePlayer, session);
				}
			}
		}));
	}

	public synchronized void startQuest(ServerPlayer player, boolean teleportToStart) {
		if (this.chronicle == null && !loadChronicleDefinition()) {
			sendChronicleBanner(player, "No se encontró san_bartolome.json para iniciar Crónicas de París.", ChatFormatting.RED);
			return;
		}
		ServerLevel level = player.level();
		this.active = true;
		ensureJournalInInventory(player);
		PlayerSession session = getOrCreateSession(player.getUUID());
		session.proximityTriggered = true;

		if (teleportToStart) {
			StageTarget t = targetForStage(session.stage);
			if (t != null && !session.stage.equals(this.chronicle.initialStage())) {
				player.connection.teleport(t.tpX(), t.y(), t.tpZ(), t.tpYaw(), 0.0f);
			} else {
				player.connection.teleport(
					this.chronicle.startX(), this.chronicle.startY(), this.chronicle.startZ(),
					this.chronicle.startYaw(), this.chronicle.startPitch()
				);
			}
		}

		spawnOrRebindNpcs(level, false);
		ensureOrUpdateCompass(player, targetForStage(session.stage));
		level.playSound(null, player.blockPosition(), SoundEvents.BELL_BLOCK, SoundSource.NEUTRAL, 0.9f, 0.72f);
		syncSessionFromBrain(player, true);
	}

	public synchronized void teleportToCurrentObjective(ServerPlayer player) {
		if (this.chronicle == null && !loadChronicleDefinition()) {
			return;
		}
		this.active = true;
		ensureJournalInInventory(player);
		PlayerSession session = getOrCreateSession(player.getUUID());
		StageTarget t = targetForStage(session.stage);
		if (t == null) {
			sendChronicleBanner(player, "No hay un destino activo todavía; usa /paris iniciar.", ChatFormatting.YELLOW);
			return;
		}
		player.connection.teleport(t.tpX(), t.y(), t.tpZ(), t.tpYaw(), 0.0f);
		ensureOrUpdateCompass(player, t);
		spawnOrRebindNpcs(player.level(), false);
		player.level().playSound(null, player.blockPosition(), SoundEvents.NOTE_BLOCK_CHIME.value(), SoundSource.NEUTRAL, 0.8f, 1.15f);
		sendChronicleBanner(player, "Destino: " + t.label() + ". " + currentObjectiveText(session), ChatFormatting.AQUA);
		sendActionBarCompass(player, session);
	}

	private void printStartBanner(ServerPlayer player, PlayerSession session) {
		player.sendSystemMessage(Component.literal("==========================================").withStyle(ChatFormatting.GOLD));
		player.sendSystemMessage(Component.literal("📜 " + this.chronicle.title()).withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD));
		player.sendSystemMessage(Component.literal("   " + this.chronicle.introTitle() + " · " + this.chronicle.introSubtitle()).withStyle(ChatFormatting.YELLOW));
		player.sendSystemMessage(Component.literal("   SIGUIENTE PASO: ").withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
			.append(Component.literal(currentObjectiveText(session)).withStyle(ChatFormatting.WHITE)));
		player.sendSystemMessage(Component.literal("   Pulsa LT sobre el testigo cuando lo tengas delante o usa /paris ir para desplazarte al objetivo.")
			.withStyle(ChatFormatting.GRAY));
		player.sendSystemMessage(Component.literal("==========================================").withStyle(ChatFormatting.GOLD));
		sendActionBarCompass(player, session);
	}

	public synchronized void resetQuest(ServerPlayer player) {
		if (this.chronicle == null) {
			loadChronicleDefinition();
		}
		ServerLevel level = player.level();
		discardParisEntities(level);
		this.npcs.clear();
		this.bellSequences.clear();
		this.sessions.remove(player.getUUID());
		if (this.chronicle != null) {
			this.brainClient.sendParisResetAsync(player.getName().getString(), this.chronicle.id());
		}
		startQuest(player, true);
		sendChronicleBanner(player, "Crónica reiniciada (memoria persistente de NPCs limpia para " + player.getName().getString() + ").", ChatFormatting.YELLOW);
	}

	public synchronized void stopQuest(ServerLevel level, ServerPlayer requester) {
		this.active = false;
		this.bellSequences.clear();
		discardParisEntities(level);
		this.npcs.clear();
		if (requester != null) {
			sendChronicleBanner(requester, "Crónica de París pausada y testigos retirados.", ChatFormatting.GRAY);
		}
	}

	public synchronized void showJournal(ServerPlayer player) {
		if (this.chronicle == null) {
			return;
		}
		PlayerSession session = getOrCreateSession(player.getUUID());
		StageTarget t = targetForStage(session.stage);
		player.sendSystemMessage(Component.literal("=== 📖 Cuaderno del Cronista: " + this.chronicle.title() + " ===")
			.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD));
		player.sendSystemMessage(Component.literal("➜ SIGUIENTE PASO: ").withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
			.append(Component.literal(currentObjectiveText(session)).withStyle(ChatFormatting.WHITE)));
		if (t != null) {
			double dist = Math.hypot(t.x() - player.getX(), t.z() - player.getZ());
			player.sendSystemMessage(Component.literal("  🧭 Destino: " + t.label() + String.format(Locale.ROOT, " (%.0f m %s)", dist, cardinalDir(t.x() - player.getX(), t.z() - player.getZ())) + " — escribe /paris ir para ir allí.")
				.withStyle(ChatFormatting.YELLOW));
		}
		if (session.unlockedClues.isEmpty()) {
			player.sendSystemMessage(Component.literal("• Pistas registradas (0): Habla con Maître Jacques e indaga sobre la campana «Marie».")
				.withStyle(ChatFormatting.GRAY));
		} else {
			player.sendSystemMessage(Component.literal("• Pistas registradas (" + session.unlockedClues.size() + "):")
				.withStyle(ChatFormatting.YELLOW, ChatFormatting.BOLD));
			for (String cid : session.unlockedClues) {
				String summary = session.clueSummaries.getOrDefault(cid, cid);
				player.sendSystemMessage(Component.literal("  ✔ " + summary).withStyle(ChatFormatting.GREEN));
			}
		}
		sendActionBarCompass(player, session);
	}

	public synchronized void onServerStopping(MinecraftServer server) {
		this.bellSequences.clear();
		for (ServerLevel level : server.getAllLevels()) {
			discardBubblesOnly(level);
		}
		for (NpcRuntime rt : this.npcs.values()) {
			rt.bubble = null;
			rt.entity = null;
		}
	}

	// =========================================================================
	// INTERACCIÓN, PROXIMIDAD, BRÚJULA Y CHAT EN PROFUNDIDAD
	// =========================================================================

	public synchronized void tick(MinecraftServer server, long serverTick) {
		this.tickNow = serverTick;
		if (this.chronicle == null) {
			return;
		}

		// Auto-descubrimiento orgánico al acercarse a Saint-Germain-l'Auxerrois en París
		if (!this.active && serverTick % 20L == 0L) {
			Vec3 prox = new Vec3(this.chronicle.proximityX(), this.chronicle.proximityY(), this.chronicle.proximityZ());
			double rSq = this.chronicle.proximityRadius() * this.chronicle.proximityRadius();
			for (ServerPlayer player : server.getPlayerList().getPlayers()) {
				PlayerSession session = getOrCreateSession(player.getUUID());
				if (!session.proximityTriggered && player.position().distanceToSqr(prox) <= rSq) {
					session.proximityTriggered = true;
					this.active = true;
					spawnOrRebindNpcs(player.level(), false);
					ensureJournalInInventory(player);
					player.level().playSound(null, BlockPos.containing(prox), SoundEvents.BELL_BLOCK, SoundSource.NEUTRAL, 0.9f, 0.72f);
					sendChronicleBanner(player,
						"Al acercarte a Saint-Germain-l'Auxerrois oyes un tañido lejano. Un anciano sacristán observa el campanario... (LT / clic derecho para hablar)",
						ChatFormatting.GOLD);
					sendActionBarCompass(player, session);
					break;
				}
			}
		}

		if (!this.active) {
			return;
		}

		ServerLevel level = server.overworld();
		// Efectos de campana tocsin
		if (!this.bellSequences.isEmpty()) {
			List<BellSequence> doneBells = new ArrayList<>();
			for (BellSequence seq : this.bellSequences) {
				if (serverTick >= seq.nextStrikeTick) {
					float pitch = (seq.remainingStrikes % 2 == 0) ? 0.76f : 0.94f;
					level.playSound(null, seq.pos, SoundEvents.BELL_BLOCK, SoundSource.RECORDS, 1.8f, pitch);
					level.sendParticles(ParticleTypes.SOUL_FIRE_FLAME, seq.pos.getX() + 0.5, seq.pos.getY() + 2.0, seq.pos.getZ() + 0.5, 6, 1.5, 2.0, 1.5, 0.02);
					seq.remainingStrikes--;
					seq.nextStrikeTick = serverTick + 7L;
					if (seq.remainingStrikes <= 0) {
						doneBells.add(seq);
					}
				}
			}
			this.bellSequences.removeAll(doneBells);
		}

		// Brújula dinámica orientada a la cámara cada 5 ticks + estela de partículas cada 15 ticks
		if (serverTick % 5L == 0L) {
			boolean emitTrail = (serverTick % 15L == 0L);
			for (ServerPlayer player : server.getPlayerList().getPlayers()) {
				PlayerSession session = getOrCreateSession(player.getUUID());
				if (session.proximityTriggered) {
					sendActionBarCompass(player, session);
					if (emitTrail) {
						StageTarget t = targetForStage(session.stage);
						if (t != null) {
							spawnGuideTrail(player.level(), player, t, false);
						}
					}
				}
			}
			if (serverTick % 20L == 0L) {
				spawnOrRebindNpcs(level, false);
			}
			for (NpcRuntime rt : this.npcs.values()) {
				if (rt.entity == null || !rt.entity.isAlive()) {
					continue;
				}
				if (rt.lookingAtPlayer != null && serverTick < rt.lookUntilTick) {
					Entity target = level.getEntity(rt.lookingAtPlayer);
					if (target != null && target.isAlive()) {
						rt.entity.getLookControl().setLookAt(target, 30.0f, 30.0f);
					}
				}
				updateNpcBubble(level, rt);
			}
		}
	}

	public synchronized boolean onPlayerInteractNpc(ServerPlayer player, Entity entity) {
		NpcRuntime rt = findByEntity(entity);
		if (rt == null || this.chronicle == null) {
			return false;
		}
		ensureJournalInInventory(player);

		PlayerSession session = getOrCreateSession(player.getUUID());
		session.focusedNpcId = rt.def.id();
		session.focusedUntilTick = this.tickNow + 20L * 300L; // 5 minutos de foco conversacional

		rt.lookingAtPlayer = player.getUUID();
		rt.lookUntilTick = this.tickNow + 20L * 30L;
		rt.entity.getLookControl().setLookAt(player, 30.0f, 30.0f);
		rt.entity.getNavigation().stop();

		dispatchHistoricalDialogue(player, rt, "__GREET__");
		return true;
	}

	public synchronized boolean tryHandlePlayerChat(ServerPlayer player, String rawMessage) {
		if (!this.active || this.chronicle == null || rawMessage == null) {
			return false;
		}
		String trimmed = rawMessage.trim();
		if (trimmed.isEmpty() || trimmed.startsWith("/")) {
			return false;
		}
		String norm = normalize(trimmed);

		if (norm.contains("sparky") || norm.contains("sparsky") || norm.contains("chispa") || norm.contains("dron")) {
			return false;
		}

		NpcRuntime target = resolveNpcByAlias(norm);
		PlayerSession session = getOrCreateSession(player.getUUID());
		if (target == null && session.focusedNpcId != null && this.tickNow <= session.focusedUntilTick) {
			NpcRuntime focused = this.npcs.get(session.focusedNpcId);
			if (focused != null && focused.entity != null && focused.entity.distanceToSqr(player) <= 28.0 * 28.0) {
				target = focused;
			}
		}
		if (target == null) {
			target = findNearestNpc(player.position(), 12.0);
		}
		if (target == null) {
			return false;
		}

		session.focusedNpcId = target.def.id();
		session.focusedUntilTick = this.tickNow + 20L * 300L;
		dispatchHistoricalDialogue(player, target, trimmed);
		return true;
	}

	public synchronized void handleCommandTalk(ServerPlayer player, String message) {
		if (!this.active) {
			startQuest(player, false);
		}
		PlayerSession session = getOrCreateSession(player.getUUID());
		NpcRuntime target = findNearestNpc(player.position(), 40.0);
		if (target == null && session.focusedNpcId != null) {
			target = this.npcs.get(session.focusedNpcId);
		}
		if (target == null && !this.npcs.isEmpty()) {
			target = this.npcs.values().iterator().next();
		}
		if (target == null) {
			sendChronicleBanner(player, "No hay testigos históricos cargados cerca todavía; prueba /paris ir.", ChatFormatting.RED);
			return;
		}
		session.focusedNpcId = target.def.id();
		session.focusedUntilTick = this.tickNow + 20L * 300L;
		dispatchHistoricalDialogue(player, target, message);
	}

	private void dispatchHistoricalDialogue(ServerPlayer player, NpcRuntime rt, String message) {
		if (!"__GREET__".equals(message)) {
			player.sendSystemMessage(Component.literal("[Tú → " + rt.def.displayName() + "] ")
				.withStyle(ChatFormatting.AQUA)
				.append(Component.literal(message).withStyle(ChatFormatting.GRAY)));
		}

		StageTarget stTarget = targetForStage(getOrCreateSession(player.getUUID()).stage);
		String locLabel = stTarget != null ? stTarget.label() : rt.def.roleTitle();

		JsonObject payload = new JsonObject();
		payload.addProperty("player", player.getName().getString());
		payload.addProperty("chronicle_id", this.chronicle.id());
		payload.addProperty("npc_id", rt.def.id());
		payload.addProperty("message", message);
		payload.addProperty("location", locLabel);
		payload.addProperty("speak", true);

		String npcId = rt.def.id();
		UUID playerUuid = player.getUUID();
		MinecraftServer server = player.level().getServer();

		this.brainClient.sendParisNpcChatAsync(payload).thenAccept(resp -> server.execute(() -> {
			synchronized (ParisChroniclesManager.this) {
				NpcRuntime liveRt = this.npcs.get(npcId);
				ServerPlayer livePlayer = server.getPlayerList().getPlayer(playerUuid);
				if (liveRt == null || livePlayer == null) {
					return;
				}
				ServerLevel level = livePlayer.level();
				PlayerSession session = getOrCreateSession(playerUuid);

				String replyText;
				if (resp.connected() && !resp.reply().isBlank()) {
					replyText = resp.reply();
				} else {
					replyText = "Apenas puedo ordenar mis recuerdos sin la conexión con la crónica.";
					this.brainClient.speakAsync(replyText, liveRt.def.voice(), liveRt.def.voiceSpeed());
				}

				if (liveRt.entity != null) {
					liveRt.lookingAtPlayer = playerUuid;
					liveRt.lookUntilTick = this.tickNow + 20L * 30L;
					liveRt.entity.getLookControl().setLookAt(livePlayer, 30.0f, 30.0f);
				}

				liveRt.speechText = replyText;
				liveRt.bubbleUntilTick = this.tickNow + 140L;
				updateNpcBubble(level, liveRt);

				livePlayer.sendSystemMessage(Component.literal("[" + liveRt.def.displayName() + "] ")
					.withStyle(liveRt.def.color(), ChatFormatting.BOLD)
					.append(Component.literal(replyText).withStyle(ChatFormatting.WHITE)));

				if ("__GREET__".equals(message)) {
					livePlayer.sendSystemMessage(Component.literal("  💬 Escribe libremente en el chat para preguntarle a " + liveRt.def.displayName() + ".")
						.withStyle(ChatFormatting.DARK_AQUA, ChatFormatting.ITALIC));
				}

				if (!resp.stage().isBlank()) {
					session.stage = canonicalStage(resp.stage());
				}
				if (!resp.stageObjective().isBlank()) {
					session.stageObjective = resp.stageObjective();
				}

				if (resp.connected() && !resp.unlockClue().isBlank() && session.unlockedClues.add(resp.unlockClue())) {
					session.clueSummaries.put(resp.unlockClue(), resp.clueSummary().isBlank() ? resp.clueTitle() : resp.clueSummary());
					if (!resp.clueItemName().isBlank()) {
						giveCluePaper(livePlayer, resp.unlockClue(), resp.clueItemName());
					}
					livePlayer.sendSystemMessage(Component.literal("✦ PISTA HISTÓRICA DESBLOQUEADA: ")
						.withStyle(ChatFormatting.YELLOW, ChatFormatting.BOLD)
						.append(Component.literal(resp.clueTitle()).withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)));
					if (!resp.clueSummary().isBlank()) {
						livePlayer.sendSystemMessage(Component.literal("  " + resp.clueSummary()).withStyle(ChatFormatting.GRAY));
					}
					String hint = !resp.nextHint().isBlank() ? resp.nextHint() : currentObjectiveText(session);
					livePlayer.sendSystemMessage(Component.literal("➜ SIGUIENTE PASO: ")
						.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
						.append(Component.literal(hint).withStyle(ChatFormatting.YELLOW)));
					livePlayer.sendSystemMessage(Component.literal("  (Sigue la brújula inferior o escribe /paris ir para viajar al siguiente escenario)")
						.withStyle(ChatFormatting.DARK_AQUA));

					if ("tocsin_bell".equals(resp.triggerEffect())) {
						BlockPos bellPos = BlockPos.containing(liveRt.def.x() + 5.0, liveRt.def.y() + 18.0, liveRt.def.z());
						this.bellSequences.add(new BellSequence(bellPos, 10, this.tickNow));
					} else if ("discovery_chime".equals(resp.triggerEffect()) && liveRt.entity != null) {
						level.playSound(null, liveRt.entity.blockPosition(), SoundEvents.AMETHYST_BLOCK_CHIME, SoundSource.NEUTRAL, 1.2f, 1.0f);
						level.sendParticles(ParticleTypes.END_ROD, liveRt.entity.getX(), liveRt.entity.getY() + 1.8, liveRt.entity.getZ(), 12, 0.5, 0.6, 0.5, 0.03);
					}
				}
				ensureOrUpdateCompass(livePlayer, targetForStage(session.stage));
				sendActionBarCompass(livePlayer, session);
			}
		}));
	}

	// =========================================================================
	// GESTIÓN DE ENTIDADES Y BOCADILLOS 3D COMPACTOS (MC 26.3 VERIFICADO)
	// =========================================================================

	private void spawnOrRebindNpcs(ServerLevel level, boolean forceFresh) {
		if (this.chronicle == null) {
			return;
		}
		for (NpcDef def : this.chronicle.npcs()) {
			BlockPos bp = BlockPos.containing(def.x(), def.y(), def.z());
			if (!level.isLoaded(bp)) {
				continue;
			}
			NpcRuntime rt = this.npcs.computeIfAbsent(def.id(), k -> new NpcRuntime(def));
			String idTag = NPC_ID_TAG_PREFIX + def.id();
			Villager found = null;
			AABB searchBox = new AABB(def.x() - 32.0, 50.0, def.z() - 32.0, def.x() + 32.0, 120.0, def.z() + 32.0);
			if (!forceFresh) {
				List<Villager> matches = level.getEntitiesOfClass(
					Villager.class,
					searchBox,
					v -> v.isAlive() && v.entityTags().contains(idTag)
				);
				if (!matches.isEmpty()) {
					found = matches.get(0);
					for (int i = 1; i < matches.size(); i++) {
						matches.get(i).discard();
					}
				}
			}
			if (found == null) {
				found = EntityTypes.VILLAGER.create(level, EntitySpawnReason.COMMAND);
				if (found == null) {
					continue;
				}
				found.snapTo(def.x(), def.y(), def.z(), def.yaw(), 0.0f);
				level.addFreshEntity(found);
			}
			configureNpcEntity(level, found, def, idTag);
			rt.entity = found;
			if (rt.bubble == null || rt.bubble.isRemoved()) {
				rt.bubble = spawnOrReplaceBubble(level, rt);
			} else {
				updateNpcBubble(level, rt);
			}
		}
	}

	private static void configureNpcEntity(ServerLevel level, Villager v, NpcDef def, String idTag) {
		RegistryAccess access = level.registryAccess();
		HolderLookup.Provider provider = access;
		VillagerData data = v.getVillagerData()
			.withType(provider, def.biomeType())
			.withProfession(provider, def.profession())
			.withLevel(3);
		v.setVillagerData(data);
		v.setVillagerDataFinalized(true);
		v.setVillagerXp(20);
		v.setPermanentlyInvulnerable(true);
		v.setPersistenceRequired();
		v.setCustomName(Component.literal(def.displayName() + " ")
			.withStyle(def.color(), ChatFormatting.BOLD)
			.append(Component.literal("[" + def.roleTitle() + "]").withStyle(ChatFormatting.GRAY)));
		v.setCustomNameVisible(true);
		v.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(def.heldItem()));
		v.addTag(PARIS_NPC_TAG);
		v.addTag(idTag);

		v.getBrain().stopAll(level, v);
		v.getBrain().removeAllBehaviors();
		v.getBrain().clearMemories();

		AttributeInstance followRange = v.getAttribute(Attributes.FOLLOW_RANGE);
		if (followRange != null) {
			followRange.setBaseValue(48.0);
		}
	}

	private Display.TextDisplay spawnOrReplaceBubble(ServerLevel level, NpcRuntime rt) {
		if (rt.bubble != null && !rt.bubble.isRemoved()) {
			rt.bubble.discard();
		}
		if (rt.entity == null) {
			return null;
		}
		Display.TextDisplay display = EntityTypes.TEXT_DISPLAY.create(level, EntitySpawnReason.COMMAND);
		if (display == null) {
			return null;
		}
		display.addTag(PARIS_BUBBLE_TAG);
		display.addTag(PARIS_BUBBLE_TAG + "_" + rt.def.id());
		display.setNoGravity(true);
		display.setPermanentlyInvulnerable(true);
		display.setBillboardConstraints(Display.BillboardConstraints.CENTER);
		display.setLineWidth(145);
		display.setFlags(Display.TextDisplay.FLAG_SHADOW);
		display.setBackgroundColor(BUBBLE_COLOR_IDLE);
		display.setTransformation(new Transformation(null, null, new Vector3f(BUBBLE_SCALE, BUBBLE_SCALE, BUBBLE_SCALE), null));
		display.setText(formatBubbleComponent(rt));
		display.snapTo(rt.entity.getX(), rt.entity.getY() + 2.28, rt.entity.getZ(), 0.0f, 0.0f);
		level.addFreshEntity(display);
		return display;
	}

	private void updateNpcBubble(ServerLevel level, NpcRuntime rt) {
		if (rt.entity == null || !rt.entity.isAlive()) {
			return;
		}
		if (rt.bubble == null || rt.bubble.isRemoved()) {
			rt.bubble = spawnOrReplaceBubble(level, rt);
			return;
		}
		rt.bubble.setPos(rt.entity.getX(), rt.entity.getY() + 2.28, rt.entity.getZ());
		boolean speaking = !rt.speechText.isEmpty() && this.tickNow < rt.bubbleUntilTick;
		if (!speaking && !rt.speechText.isEmpty()) {
			rt.speechText = "";
		}
		rt.bubble.setBackgroundColor(speaking ? BUBBLE_COLOR_SPEAK : BUBBLE_COLOR_IDLE);
		rt.bubble.setText(formatBubbleComponent(rt));
	}

	private Component formatBubbleComponent(NpcRuntime rt) {
		boolean speaking = !rt.speechText.isEmpty() && this.tickNow < rt.bubbleUntilTick;
		if (speaking) {
			String snippet = truncateWords(rt.speechText, 58);
			return Component.literal("💬 " + wrapText(snippet, 24)).withStyle(ChatFormatting.WHITE);
		}
		return Component.literal(rt.def.idleBubble()).withStyle(ChatFormatting.GOLD);
	}

	private void discardParisEntities(ServerLevel level) {
		if (this.chronicle == null) {
			return;
		}
		for (NpcDef def : this.chronicle.npcs()) {
			if (!level.isLoaded(BlockPos.containing(def.x(), def.y(), def.z()))) {
				continue;
			}
			AABB box = new AABB(def.x() - 48.0, 45.0, def.z() - 48.0, def.x() + 48.0, 125.0, def.z() + 48.0);
			for (Villager v : level.getEntitiesOfClass(Villager.class, box, e -> e.entityTags().contains(PARIS_NPC_TAG))) {
				v.discard();
			}
			for (Display.TextDisplay d : level.getEntitiesOfClass(Display.TextDisplay.class, box, e -> e.entityTags().contains(PARIS_BUBBLE_TAG))) {
				d.discard();
			}
		}
	}

	private void discardBubblesOnly(ServerLevel level) {
		if (this.chronicle == null) {
			return;
		}
		for (NpcDef def : this.chronicle.npcs()) {
			if (!level.isLoaded(BlockPos.containing(def.x(), def.y(), def.z()))) {
				continue;
			}
			AABB box = new AABB(def.x() - 48.0, 45.0, def.z() - 48.0, def.x() + 48.0, 125.0, def.z() + 48.0);
			for (Display.TextDisplay d : level.getEntitiesOfClass(Display.TextDisplay.class, box, e -> e.entityTags().contains(PARIS_BUBBLE_TAG))) {
				d.discard();
			}
		}
	}

	// =========================================================================
	// UTILIDADES DE SESIÓN, BRÚJULA Y TEXTO
	// =========================================================================

	private static String canonicalStage(String stage) {
		return "stage_2_marie_revealed".equals(stage) ? "stage_2_notre_dame" : stage;
	}

	private PlayerSession getOrCreateSession(UUID playerId) {
		return this.sessions.computeIfAbsent(playerId, id -> {
			PlayerSession s = new PlayerSession();
			if (this.chronicle != null) {
				s.stage = canonicalStage(this.chronicle.initialStage());
				s.stageObjective = this.chronicle.stages().getOrDefault(s.stage, "");
			}
			return s;
		});
	}

	private StageTarget targetForStage(String stage) {
		if (this.chronicle == null) {
			return null;
		}
		String key = canonicalStage(stage);
		StageTarget t = this.chronicle.stageTargets().get(key);
		if (t == null) {
			t = this.chronicle.stageTargets().get(stage);
		}
		return t;
	}

	private String currentObjectiveText(PlayerSession session) {
		String key = canonicalStage(session.stage);
		if (this.chronicle != null && this.chronicle.stages().containsKey(key)) {
			return this.chronicle.stages().get(key);
		}
		if (session.stageObjective != null && !session.stageObjective.isBlank()) {
			return session.stageObjective;
		}
		return "Explora Saint-Germain-l'Auxerrois.";
	}

	private void sendActionBarCompass(ServerPlayer player, PlayerSession session) {
		StageTarget t = targetForStage(session.stage);
		if (t == null) {
			player.sendSystemMessage(
				Component.literal("📜 ").withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)
					.append(Component.literal(currentObjectiveText(session)).withStyle(ChatFormatting.YELLOW)),
				true
			);
			return;
		}
		double dx = t.x() - player.getX();
		double dz = t.z() - player.getZ();
		double dist = Math.hypot(dx, dz);
		if (dist > 14.0) {
			double rad = Math.toRadians(player.getYRot());
			double lx = -Math.sin(rad);
			double lz = Math.cos(rad);
			double rx = -lz;
			double rz = lx;
			double tx = dx / dist;
			double tz = dz / dist;
			double relDeg = Math.toDegrees(Math.atan2(rx * tx + rz * tz, lx * tx + lz * tz));

			String arrowLabel;
			ChatFormatting arrowCol;
			double absDeg = Math.abs(relDeg);
			if (absDeg <= 22.5) {
				arrowLabel = "⬆ RECTO";
				arrowCol = ChatFormatting.GREEN;
			} else if (relDeg > 22.5 && relDeg <= 67.5) {
				arrowLabel = "⬈ ADELANTE-DER";
				arrowCol = ChatFormatting.YELLOW;
			} else if (relDeg > 67.5 && relDeg <= 112.5) {
				arrowLabel = "➡ DERECHA";
				arrowCol = ChatFormatting.GOLD;
			} else if (relDeg > 112.5 && relDeg <= 157.5) {
				arrowLabel = "⬊ ATRÁS-DER";
				arrowCol = ChatFormatting.GOLD;
			} else if (relDeg < -22.5 && relDeg >= -67.5) {
				arrowLabel = "⬉ ADELANTE-IZQ";
				arrowCol = ChatFormatting.YELLOW;
			} else if (relDeg < -67.5 && relDeg >= -112.5) {
				arrowLabel = "⬅ IZQUIERDA";
				arrowCol = ChatFormatting.GOLD;
			} else if (relDeg < -112.5 && relDeg >= -157.5) {
				arrowLabel = "⬋ ATRÁS-IZQ";
				arrowCol = ChatFormatting.GOLD;
			} else {
				arrowLabel = "⬇ DETRÁS";
				arrowCol = ChatFormatting.RED;
			}

			String rest = String.format(Locale.ROOT, " | %s (%.0f m) · /paris ir", t.label(), dist);
			player.sendSystemMessage(
				Component.literal(arrowLabel).withStyle(arrowCol, ChatFormatting.BOLD)
					.append(Component.literal(rest).withStyle(ChatFormatting.AQUA)),
				true
			);
		} else {
			NpcRuntime targetNpc = this.npcs.get(t.npcId());
			String npcName = targetNpc != null ? targetNpc.def.displayName() : "el testigo";
			player.sendSystemMessage(
				Component.literal("💬 Habla con " + npcName + " (pulsa LT o escribe en el chat)")
					.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD),
				true
			);
		}
	}

	private static void spawnGuideTrail(ServerLevel level, ServerPlayer player, StageTarget t, boolean burst) {
		double dx = t.x() - player.getX();
		double dz = t.z() - player.getZ();
		double dist = Math.hypot(dx, dz);
		if (dist > 14.0) {
			double ux = dx / dist;
			double uz = dz / dist;
			int maxStep = burst ? 20 : 16;
			int step = burst ? 2 : 4;
			for (int d = 4; d <= maxStep; d += step) {
				double px = player.getX() + ux * d;
				double pz = player.getZ() + uz * d;
				double py = player.getY() + 1.35 + (d * 0.03);
				level.sendParticles(player, ParticleTypes.END_ROD, false, false, px, py, pz, burst ? 2 : 1, 0.08, 0.08, 0.08, 0.005);
			}
		}
		if (dist <= 90.0 && dist > 6.0 && level.isLoaded(BlockPos.containing(t.x(), t.y(), t.z()))) {
			for (int dy = 3; dy <= 14; dy += 2) {
				level.sendParticles(player, ParticleTypes.END_ROD, false, false, t.x(), t.y() + dy, t.z(), 1, 0.15, 0.25, 0.15, 0.005);
			}
		}
	}

	private static String cardinalDir(double dx, double dz) {
		double deg = Math.toDegrees(Math.atan2(dz, dx)); // 0=+X(E), 90=+Z(S), -90=-Z(N), +-180=-X(O)
		if (deg < -157.5 || deg >= 157.5) return "O";
		if (deg < -112.5) return "NO";
		if (deg < -67.5) return "N";
		if (deg < -22.5) return "NE";
		if (deg < 22.5) return "E";
		if (deg < 67.5) return "SE";
		if (deg < 112.5) return "S";
		return "SO";
	}

	private static void sendChronicleBanner(ServerPlayer player, String msg, ChatFormatting color) {
		player.sendSystemMessage(Component.literal("[Crónicas de París] ")
			.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)
			.append(Component.literal(msg).withStyle(color)));
	}

	private NpcRuntime findByEntity(Entity entity) {
		for (NpcRuntime rt : this.npcs.values()) {
			if (rt.entity != null && rt.entity.getUUID().equals(entity.getUUID())) {
				return rt;
			}
		}
		return null;
	}

	private NpcRuntime findNearestNpc(Vec3 pos, double maxDist) {
		NpcRuntime best = null;
		double bestSq = maxDist * maxDist;
		for (NpcRuntime rt : this.npcs.values()) {
			if (rt.entity == null || !rt.entity.isAlive()) {
				continue;
			}
			double d = rt.entity.position().distanceToSqr(pos);
			if (d <= bestSq) {
				bestSq = d;
				best = rt;
			}
		}
		return best;
	}

	private NpcRuntime resolveNpcByAlias(String normText) {
		for (NpcRuntime rt : this.npcs.values()) {
			if (normText.contains(normalize(rt.def.displayName()))) {
				return rt;
			}
			for (String alias : rt.def.aliases()) {
				if (normText.contains(normalize(alias))) {
					return rt;
				}
			}
		}
		return null;
	}

	private static String normalize(String s) {
		if (s == null) {
			return "";
		}
		String nfd = Normalizer.normalize(s, Normalizer.Form.NFD);
		return nfd.replaceAll("\\p{M}+", "").toLowerCase(Locale.ROOT).trim();
	}

	private static String truncateWords(String text, int maxLen) {
		String trimmed = (text == null ? "" : text).trim();
		if (trimmed.length() <= maxLen) {
			return trimmed;
		}
		int cut = trimmed.lastIndexOf(' ', maxLen - 3);
		if (cut < maxLen / 2) {
			cut = maxLen - 3;
		}
		return trimmed.substring(0, cut).trim() + "...";
	}

	private static String wrapText(String text, int maxCols) {
		StringBuilder out = new StringBuilder();
		int lineLen = 0;
		for (String word : text.split("\\s+")) {
			if (lineLen > 0 && lineLen + word.length() + 1 > maxCols) {
				out.append('\n');
				lineLen = 0;
			} else if (lineLen > 0) {
				out.append(' ');
				lineLen++;
			}
			out.append(word);
			lineLen += word.length();
		}
		return out.toString();
	}

	private static String getStr(JsonObject obj, String key, String fallback) {
		if (obj == null || !obj.has(key) || obj.get(key).isJsonNull()) {
			return fallback;
		}
		return obj.get(key).getAsString();
	}

	private static ChatFormatting parseColor(String name) {
		return switch (name.toUpperCase(Locale.ROOT)) {
			case "AQUA" -> ChatFormatting.AQUA;
			case "YELLOW" -> ChatFormatting.YELLOW;
			case "GREEN" -> ChatFormatting.GREEN;
			case "BLUE" -> ChatFormatting.BLUE;
			case "RED" -> ChatFormatting.RED;
			case "LIGHT_PURPLE" -> ChatFormatting.LIGHT_PURPLE;
			default -> ChatFormatting.GOLD;
		};
	}

	private static ResourceKey<VillagerProfession> parseProfession(String name) {
		return switch (name.toUpperCase(Locale.ROOT)) {
			case "LIBRARIAN" -> VillagerProfession.LIBRARIAN;
			case "CARTOGRAPHER" -> VillagerProfession.CARTOGRAPHER;
			case "ARMORER" -> VillagerProfession.ARMORER;
			case "WEAPONSMITH" -> VillagerProfession.WEAPONSMITH;
			case "FARMER" -> VillagerProfession.FARMER;
			default -> VillagerProfession.CLERIC;
		};
	}

	private static ResourceKey<VillagerType> parseBiome(String name) {
		return switch (name.toUpperCase(Locale.ROOT)) {
			case "TAIGA" -> VillagerType.TAIGA;
			case "SAVANNA" -> VillagerType.SAVANNA;
			case "SNOW" -> VillagerType.SNOW;
			case "DESERT" -> VillagerType.DESERT;
			default -> VillagerType.PLAINS;
		};
	}

	private static Item parseItem(String name) {
		return switch (name.toUpperCase(Locale.ROOT)) {
			case "BOOK", "WRITTEN_BOOK" -> Items.WRITABLE_BOOK;
			case "PAPER" -> Items.PAPER;
			case "LANTERN" -> Items.LANTERN;
			case "CROSSBOW" -> Items.CROSSBOW;
			default -> Items.BELL;
		};
	}
}
