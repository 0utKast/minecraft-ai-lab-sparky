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
import net.minecraft.network.chat.ClickEvent;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.HoverEvent;
import net.minecraft.network.chat.MutableComponent;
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
import java.util.Comparator;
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
	private static final String DEFAULT_CHRONICLES_DIR = "C:\\proyectos_python\\Mods_Minecraft\\paris_notre_dame\\chronicles";
	private static final String DEFAULT_QUARTIERS_PATH = "C:\\proyectos_python\\Mods_Minecraft\\paris_notre_dame\\data\\paris_quartiers_mc.json";

	private static final int BUBBLE_COLOR_IDLE = 0xAA16120E;
	private static final int BUBBLE_COLOR_SPEAK = 0xD8201812;
	private static final float BUBBLE_SCALE = 0.34f;

	private record QuartierPoly(
		int code,
		String name,
		String arrLabel,
		double minX,
		double maxX,
		double minZ,
		double maxZ,
		double[] xs,
		double[] zs
	) {
	}

	private record NpcDef(
		String id,
		String displayName,
		String roleTitle,
		String arrondissement,
		String quartier,
		String plaqueTitle,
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
		List<NpcDef> npcs,
		boolean freeGuide
	) {
	}

	private static final class NpcRuntime {
		final NpcDef def;
		Villager entity;
		Display.TextDisplay bubble;
		String speechText = "";
		List<String> speechSentences = List.of();
		long speechStartTick = 0L;
		long bubbleUntilTick = 0L;
		UUID speakingToPlayer;
		UUID lookingAtPlayer;
		long lookUntilTick = 0L;

		NpcRuntime(NpcDef def) {
			this.def = def;
		}

		boolean isSpeakingAt(long tickNow) {
			return !this.speechText.isEmpty() && tickNow < this.bubbleUntilTick;
		}

		String activeSentenceAt(long tickNow) {
			if (!isSpeakingAt(tickNow)) {
				return "";
			}
			if (this.speechSentences.isEmpty()) {
				return this.speechText;
			}
			long total = Math.max(1L, this.bubbleUntilTick - this.speechStartTick);
			long elapsed = Math.max(0L, tickNow - this.speechStartTick);
			int idx = (int) Math.min(this.speechSentences.size() - 1, (elapsed * this.speechSentences.size()) / total);
			return this.speechSentences.get(idx);
		}
	}

	private static final class PlayerSession {
		String stage = "stage_0_start";
		String stageObjective = "";
		final Set<String> unlockedClues = new LinkedHashSet<>();
		final Map<String, String> clueSummaries = new LinkedHashMap<>();
		final Set<String> spokenNpcsSession = new LinkedHashSet<>();
		final Set<String> leftAreaNpcs = new LinkedHashSet<>();
		boolean chatHintShown = false;
		String focusedNpcId;
		long focusedUntilTick = 0L;
		boolean proximityTriggered = false;
		String selectedTargetId = "";
	}

	private static final class PendingClueReveal {
		final UUID playerUuid;
		final String npcId;
		final long triggerTick;
		final String clueId;
		final String clueTitle;
		final String clueSummary;
		final String clueItemName;
		final String nextHint;
		final String triggerEffect;
		final double npcX;
		final double npcY;
		final double npcZ;

		PendingClueReveal(
			UUID playerUuid, String npcId, long triggerTick,
			String clueId, String clueTitle, String clueSummary, String clueItemName,
			String nextHint, String triggerEffect, double npcX, double npcY, double npcZ
		) {
			this.playerUuid = playerUuid;
			this.npcId = npcId;
			this.triggerTick = triggerTick;
			this.clueId = clueId;
			this.clueTitle = clueTitle;
			this.clueSummary = clueSummary;
			this.clueItemName = clueItemName;
			this.nextHint = nextHint;
			this.triggerEffect = triggerEffect;
			this.npcX = npcX;
			this.npcY = npcY;
			this.npcZ = npcZ;
		}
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
	private final List<PendingClueReveal> pendingReveals = new ArrayList<>();
	private final List<QuartierPoly> quartiers = new ArrayList<>();
	private ChronicleDef chronicle;
	private String activeChronicleId = "placas_historia";
	private boolean active = false;
	private long tickNow = 0L;

	public ParisChroniclesManager(SparkyBrainClient brainClient) {
		this.brainClient = brainClient;
		loadQuartiersFromDisk();
		loadChronicleDefinition();
	}

	// =========================================================================
	// CARGA DECLARATIVA DESDE JSON
	// =========================================================================

	public synchronized boolean reloadFromDisk(ServerPlayer requester) {
		loadQuartiersFromDisk();
		boolean ok = loadChronicleDefinition();
		this.brainClient.sendParisReloadAsync();
		if (ok && requester != null && this.active) {
			spawnOrRebindNpcs(requester.level(), false);
		}
		if (requester != null) {
			sendChronicleBanner(requester, ok
				? "Crónica recargada desde JSON: " + this.chronicle.title() + " (" + this.chronicle.npcs().size() + " testigos)."
				: "No se pudo leer " + this.activeChronicleId + ".json; revisa el formato.", ok ? ChatFormatting.GREEN : ChatFormatting.RED);
		}
		return ok;
	}

	public synchronized void switchChronicle(ServerPlayer player, String modeName) {
		String norm = normalize(modeName);
		String resolvedId;
		if (norm.contains("placa") || norm.contains("starck") || norm.contains("historia") || norm.contains("libre")) {
			resolvedId = "placas_historia";
		} else if (norm.contains("bartolome") || norm.contains("san_") || norm.contains("cronica") || norm.contains("mision")) {
			resolvedId = "san_bartolome";
		} else {
			sendChronicleBanner(player, "Modos disponibles: /paris modo placas  o  /paris modo san_bartolome", ChatFormatting.YELLOW);
			return;
		}
		this.activeChronicleId = resolvedId;
		SparkySubtitleState.clearDialogue();
		discardParisEntities(player.level());
		this.npcs.clear();
		this.bellSequences.clear();
		this.pendingReveals.clear();
		this.sessions.clear();
		if (!loadChronicleDefinition()) {
			sendChronicleBanner(player, "No se encontró el archivo JSON de " + resolvedId + ".", ChatFormatting.RED);
			return;
		}
		this.brainClient.sendParisReloadAsync();
		startQuest(player, true);
		sendChronicleBanner(player, "Modo cambiado a: " + this.chronicle.title(), ChatFormatting.GOLD);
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
			boolean freeGuide = "free_guide".equalsIgnoreCase(getStr(root, "mode", "chronicle"));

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
					double nx = posObj != null ? posObj.get("x").getAsDouble() : -1235.5;
					double ny = posObj != null ? posObj.get("y").getAsDouble() : 64.0;
					double nz = posObj != null ? posObj.get("z").getAsDouble() : -582.5;
					float nyaw = posObj != null ? posObj.get("yaw").getAsFloat() : 90.0f;
					QuartierPoly detectedQ = detectQuartierAt(nx, nz);
					String fallbackQ = detectedQ != null ? detectedQ.name() : "París";
					String fallbackArr = detectedQ != null ? detectedQ.arrLabel() : "París";
					npcDefs.add(new NpcDef(
						getStr(o, "id", "npc"),
						getStr(o, "display_name", "Testigo"),
						getStr(o, "role_title", "París 1572"),
						getStr(o, "arrondissement", fallbackArr),
						getStr(o, "quartier", fallbackQ),
						getStr(o, "plaque_title", getStr(o, "role_title", "Placa histórica")),
						parseColor(getStr(o, "color", "GOLD")),
						parseProfession(getStr(o, "profession", "CLERIC")),
						parseBiome(getStr(o, "biome_type", "PLAINS")),
						parseItem(getStr(o, "held_item", "BELL")),
						nx,
						ny,
						nz,
						nyaw,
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
				px, py, pz, prad, introTitle, introSub, initialStage, stages, stageTargets, npcDefs, freeGuide
			);
			return true;
		} catch (Exception ex) {
			SparkyMod.LOGGER.error("Error parseando crónica de París {}: {}", path, ex.getMessage());
			return false;
		}
	}

	private Path resolveChronicleFile() {
		String fileName = this.activeChronicleId + ".json";
		String envDir = System.getenv("PARIS_CHRONICLES_DIR");
		if (envDir != null && !envDir.isBlank()) {
			Path cand = Path.of(envDir, fileName);
			if (Files.isRegularFile(cand)) {
				return cand;
			}
		}
		Path rel = Path.of("..", "paris_notre_dame", "chronicles", fileName);
		if (Files.isRegularFile(rel)) {
			return rel.toAbsolutePath().normalize();
		}
		return Path.of(DEFAULT_CHRONICLES_DIR, fileName);
	}

	private Path resolveQuartiersFile() {
		String envDir = System.getenv("PARIS_CHRONICLES_DIR");
		if (envDir != null && !envDir.isBlank()) {
			Path cand = Path.of(envDir).getParent();
			if (cand != null) {
				Path q = cand.resolve("data").resolve("paris_quartiers_mc.json");
				if (Files.isRegularFile(q)) {
					return q;
				}
			}
		}
		Path rel = Path.of("..", "paris_notre_dame", "data", "paris_quartiers_mc.json");
		if (Files.isRegularFile(rel)) {
			return rel.toAbsolutePath().normalize();
		}
		return Path.of(DEFAULT_QUARTIERS_PATH);
	}

	private void loadQuartiersFromDisk() {
		Path path = resolveQuartiersFile();
		try {
			if (!Files.isRegularFile(path)) {
				SparkyMod.LOGGER.warn("Archivo de quartiers de París no encontrado: {}", path);
				return;
			}
			String raw = Files.readString(path, StandardCharsets.UTF_8);
			JsonObject root = JsonParser.parseString(raw).getAsJsonObject();
			JsonArray arr = root.getAsJsonArray("quartiers");
			if (arr == null) {
				return;
			}
			this.quartiers.clear();
			for (JsonElement el : arr) {
				if (!el.isJsonObject()) {
					continue;
				}
				JsonObject o = el.getAsJsonObject();
				JsonArray poly = o.getAsJsonArray("poly");
				if (poly == null || poly.size() < 3) {
					continue;
				}
				double[] xs = new double[poly.size()];
				double[] zs = new double[poly.size()];
				for (int i = 0; i < poly.size(); i++) {
					JsonArray pt = poly.get(i).getAsJsonArray();
					xs[i] = pt.get(0).getAsDouble();
					zs[i] = pt.get(1).getAsDouble();
				}
				this.quartiers.add(new QuartierPoly(
					o.has("code") ? o.get("code").getAsInt() : 0,
					getStr(o, "name", "París"),
					getStr(o, "arr_label", "París"),
					o.has("min_x") ? o.get("min_x").getAsDouble() : -1e9,
					o.has("max_x") ? o.get("max_x").getAsDouble() : 1e9,
					o.has("min_z") ? o.get("min_z").getAsDouble() : -1e9,
					o.has("max_z") ? o.get("max_z").getAsDouble() : 1e9,
					xs,
					zs
				));
			}
			SparkyMod.LOGGER.info("Cargados {} quartiers oficiales de París desde {}", this.quartiers.size(), path);
		} catch (Exception ex) {
			SparkyMod.LOGGER.warn("Error cargando quartiers de París {}: {}", path, ex.getMessage());
		}
	}

	private static boolean pointInQuartier(double x, double z, QuartierPoly q) {
		if (x < q.minX() || x > q.maxX() || z < q.minZ() || z > q.maxZ()) {
			return false;
		}
		double[] xs = q.xs();
		double[] zs = q.zs();
		int n = xs.length;
		boolean inside = false;
		for (int i = 0, j = n - 1; i < n; j = i++) {
			double xi = xs[i], zi = zs[i];
			double xj = xs[j], zj = zs[j];
			if (((zi > z) != (zj > z)) && (x < (xj - xi) * (z - zi) / ((zj - zi) == 0.0 ? 1e-12 : (zj - zi)) + xi)) {
				inside = !inside;
			}
		}
		return inside;
	}

	private QuartierPoly detectQuartierAt(double x, double z) {
		for (QuartierPoly q : this.quartiers) {
			if (pointInQuartier(x, z, q)) {
				return q;
			}
		}
		return null;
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
		StageTarget t = resolveTarget(player, session);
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
		if (this.chronicle.freeGuide()) {
			SparkySubtitleState.showNotice(
				String.format(Locale.ROOT, "🧭 %s (%.0f m %s)", t.label(), dist, cardinalDir(dx, dz)),
				3500L
			);
			return;
		}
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

	private static void clearCluePapers(ServerPlayer player) {
		Inventory inv = player.getInventory();
		for (int i = 0; i < inv.getContainerSize(); i++) {
			ItemStack st = inv.getItem(i);
			CustomData cd = st.get(DataComponents.CUSTOM_DATA);
			if (cd != null && !cd.copyTag().getStringOr(CLUE_TAG, "").isBlank()) {
				inv.setItem(i, ItemStack.EMPTY);
			}
		}
	}

	// =========================================================================
	// CICLO DE VIDA, SINCRONIZACIÓN Y COMANDOS (/paris ...)
	// =========================================================================

	public synchronized void onPlayerJoin(ServerPlayer player) {
		if (this.chronicle == null) {
			return;
		}
		if (this.chronicle.freeGuide()) {
			this.active = true;
			PlayerSession session = getOrCreateSession(player.getUUID());
			session.proximityTriggered = true;
			spawnOrRebindNpcs(player.level(), false);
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
				ensureOrUpdateCompass(livePlayer, resolveTarget(livePlayer, session));
				if (showBannerAfter) {
					printStartBanner(livePlayer, session);
				}
			}
		}));
	}

	public synchronized void startQuest(ServerPlayer player, boolean teleportToStart) {
		if (this.chronicle == null && !loadChronicleDefinition()) {
			sendChronicleBanner(player, "No se encontró el JSON de Crónicas de París (" + this.activeChronicleId + ").", ChatFormatting.RED);
			return;
		}
		ServerLevel level = player.level();
		this.active = true;
		ensureJournalInInventory(player);
		PlayerSession session = getOrCreateSession(player.getUUID());
		session.proximityTriggered = true;

		if (teleportToStart) {
			StageTarget t = resolveTarget(player, session);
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
		ensureOrUpdateCompass(player, resolveTarget(player, session));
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
		if (this.chronicle.freeGuide() && !this.chronicle.npcs().isEmpty()) {
			List<NpcDef> list = this.chronicle.npcs();
			NpcRuntime near = findNearestNpc(player.position(), 14.0);
			if (near != null) {
				int idx = 0;
				for (int i = 0; i < list.size(); i++) {
					if (list.get(i).id().equals(near.def.id())) {
						idx = (i + 1) % list.size();
						break;
					}
				}
				teleportToPlaque(player, list.get(idx).id());
				return;
			}
			if (session.selectedTargetId != null && !session.selectedTargetId.isBlank()) {
				teleportToPlaque(player, session.selectedTargetId);
				return;
			}
			teleportToPlaque(player, list.get(0).id());
			return;
		}
		StageTarget t = resolveTarget(player, session);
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

	public synchronized void teleportToPlaque(ServerPlayer player, String query) {
		if (this.chronicle == null && !loadChronicleDefinition()) {
			return;
		}
		String q = normalize(query);
		if (q.isBlank()) {
			teleportToCurrentObjective(player);
			return;
		}
		NpcDef matched = null;
		// Pasada 1: coincidencia exacta por id, titulo de placa o alias
		for (NpcDef def : this.chronicle.npcs()) {
			if (normalize(def.id()).equals(q) || normalize(def.plaqueTitle()).equals(q)) {
				matched = def;
				break;
			}
			for (String alias : def.aliases()) {
				if (normalize(alias).equals(q)) {
					matched = def;
					break;
				}
			}
			if (matched != null) {
				break;
			}
		}
		// Pasada 2: subcadena directa en id, titulo de placa, nombre o rol
		if (matched == null) {
			for (NpcDef def : this.chronicle.npcs()) {
				if (normalize(def.id()).contains(q)
					|| normalize(def.plaqueTitle()).contains(q)
					|| normalize(def.displayName()).contains(q)
					|| normalize(def.roleTitle()).contains(q)) {
					matched = def;
					break;
				}
			}
		}
		// Pasada 3: alias por subcadena priorizando el alias mas largo
		if (matched == null) {
			int bestAliasLen = -1;
			for (NpcDef def : this.chronicle.npcs()) {
				for (String alias : def.aliases()) {
					String na = normalize(alias);
					if (!na.isBlank() && (na.contains(q) || q.contains(na)) && na.length() > bestAliasLen) {
						bestAliasLen = na.length();
						matched = def;
					}
				}
			}
		}
		StageTarget t = matched != null ? targetForStage(matched.id()) : null;
		if (t == null) {
			for (Map.Entry<String, StageTarget> e : this.chronicle.stageTargets().entrySet()) {
				if (normalize(e.getKey()).contains(q) || normalize(e.getValue().label()).contains(q)) {
					t = e.getValue();
					break;
				}
			}
		}
		if (t == null) {
			sendChronicleBanner(player, "No encontré ninguna placa con «" + query + "». Usa /paris placas para ver la lista.", ChatFormatting.RED);
			return;
		}
		this.active = true;
		ensureJournalInInventory(player);
		PlayerSession session = getOrCreateSession(player.getUUID());
		session.proximityTriggered = true;
		session.selectedTargetId = t.npcId();
		player.connection.teleport(t.tpX(), t.y(), t.tpZ(), t.tpYaw(), 0.0f);
		ensureOrUpdateCompass(player, t);
		spawnOrRebindNpcs(player.level(), false);
		player.level().playSound(null, player.blockPosition(), SoundEvents.NOTE_BLOCK_CHIME.value(), SoundSource.NEUTRAL, 0.85f, 1.15f);
		if (this.chronicle.freeGuide()) {
			SparkySubtitleState.clearDialogue();
			SparkySubtitleState.showNotice("📍 " + t.label() + " · Pulsa LT para hablar", 3500L);
			return;
		}
		sendChronicleBanner(player, "Placa: " + t.label() + " · Pulsa LT sobre el cronista y pregunta cuanto quieras.", ChatFormatting.AQUA);
		sendActionBarCompass(player, session);
	}

	public synchronized void listPlaques(ServerPlayer player) {
		listPlaques(player, false);
	}

	public synchronized void listPlaques(ServerPlayer player, boolean showAll) {
		if (this.chronicle == null && !loadChronicleDefinition()) {
			return;
		}
		PlayerSession session = getOrCreateSession(player.getUUID());
		List<NpcDef> sorted = new ArrayList<>(this.chronicle.npcs());
		sorted.sort(Comparator.comparingDouble(d -> Math.hypot(d.x() - player.getX(), d.z() - player.getZ())));
		if (sorted.isEmpty()) {
			sendChronicleBanner(player, "No hay placas cargadas.", ChatFormatting.YELLOW);
			return;
		}

		QuartierPoly qNow = detectQuartierAt(player.getX(), player.getZ());
		boolean effectiveAll = showAll || (qNow == null);

		if (!effectiveAll) {
			String targetNorm = normalize(qNow.name());
			List<NpcDef> inQuartier = new ArrayList<>();
			for (NpcDef def : sorted) {
				if (normalize(def.quartier()).equals(targetNorm)) {
					inQuartier.add(def);
				}
			}
			player.sendSystemMessage(Component.literal("=== 📍 Placas en tu quartier: " + qNow.name() + " (" + qNow.arrLabel() + ") ===")
				.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD));
			if (!inQuartier.isEmpty()) {
				for (NpcDef def : inQuartier) {
					player.sendSystemMessage(buildClickablePlaqueLine(player, def));
				}
			} else {
				player.sendSystemMessage(Component.literal("Todavía no hay placas activas en el quartier " + qNow.name() + " (" + qNow.arrLabel() + ").")
					.withStyle(ChatFormatting.GRAY));
				player.sendSystemMessage(Component.literal("Placas más cercanas:").withStyle(ChatFormatting.YELLOW));
				int limit = Math.min(3, sorted.size());
				for (int i = 0; i < limit; i++) {
					player.sendSystemMessage(buildClickablePlaqueLine(player, sorted.get(i)));
				}
			}
			MutableComponent allBtn = Component.literal("[🌍 Ver todas las placas de París (" + sorted.size() + ")]")
				.withStyle(style -> style
					.withColor(ChatFormatting.GOLD)
					.withBold(true)
					.withClickEvent(new ClickEvent.RunCommand("/paris placas todas"))
					.withHoverEvent(new HoverEvent.ShowText(Component.literal("Mostrar las placas de todos los quartiers").withStyle(ChatFormatting.YELLOW))));
			player.sendSystemMessage(allBtn);
			if (!this.chronicle.freeGuide()) {
				sendActionBarCompass(player, session);
			}
			return;
		}

		player.sendSystemMessage(Component.literal("=== 📍 Todas las Placas de Historia de París (" + sorted.size() + ") ===")
			.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD));
		Map<String, List<NpcDef>> grouped = new LinkedHashMap<>();
		for (NpcDef def : sorted) {
			String key = def.quartier() + " (" + def.arrondissement() + ")";
			grouped.computeIfAbsent(key, k -> new ArrayList<>()).add(def);
		}
		for (Map.Entry<String, List<NpcDef>> entry : grouped.entrySet()) {
			player.sendSystemMessage(Component.literal("— " + entry.getKey() + " —").withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD));
			for (NpcDef def : entry.getValue()) {
				player.sendSystemMessage(buildClickablePlaqueLine(player, def));
			}
		}
		MutableComponent localBtn = Component.literal("[📍 Ver solo las de mi quartier]")
			.withStyle(style -> style
				.withColor(ChatFormatting.AQUA)
				.withBold(true)
				.withClickEvent(new ClickEvent.RunCommand("/paris placas"))
				.withHoverEvent(new HoverEvent.ShowText(Component.literal("Filtrar por tu quartier administrativo actual").withStyle(ChatFormatting.GRAY))));
		player.sendSystemMessage(localBtn);
		if (!this.chronicle.freeGuide()) {
			sendActionBarCompass(player, session);
		}
	}

	private Component buildClickablePlaqueLine(ServerPlayer player, NpcDef def) {
		double dist = Math.hypot(def.x() - player.getX(), def.z() - player.getZ());
		String dir = cardinalDir(def.x() - player.getX(), def.z() - player.getZ());
		Component hover = Component.literal("Clic para ir a " + def.plaqueTitle() + " (" + def.quartier() + ", " + def.arrondissement() + ") y hablar con " + def.displayName())
			.withStyle(ChatFormatting.YELLOW);
		MutableComponent btn = Component.literal("[▶ " + def.plaqueTitle() + "]")
			.withStyle(style -> style
				.withColor(ChatFormatting.AQUA)
				.withBold(true)
				.withUnderlined(true)
				.withClickEvent(new ClickEvent.RunCommand("/paris ir " + def.id()))
				.withHoverEvent(new HoverEvent.ShowText(hover)));
		return btn
			.append(Component.literal(" — " + def.displayName() + " ").withStyle(def.color()))
			.append(Component.literal(String.format(Locale.ROOT, "[%.0f m %s]", dist, dir)).withStyle(ChatFormatting.GRAY));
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
		SparkySubtitleState.clearDialogue();
		discardParisEntities(level);
		this.npcs.clear();
		this.bellSequences.clear();
		this.pendingReveals.clear();
		this.sessions.remove(player.getUUID());
		clearCluePapers(player);
		UUID playerUuid = player.getUUID();
		String playerName = player.getName().getString();
		MinecraftServer server = level.getServer();
		if (this.chronicle != null) {
			this.brainClient.sendParisResetAsync(playerName, this.chronicle.id()).whenComplete((ok, err) -> server.execute(() -> {
				synchronized (ParisChroniclesManager.this) {
					ServerPlayer live = server.getPlayerList().getPlayer(playerUuid);
					if (live != null) {
						startQuest(live, true);
						sendChronicleBanner(live, "Crónica reiniciada desde cero (memoria persistente y pistas limpias).", ChatFormatting.YELLOW);
					}
				}
			}));
			return;
		}
		startQuest(player, true);
	}

	public synchronized void stopQuest(ServerLevel level, ServerPlayer requester) {
		this.active = false;
		SparkySubtitleState.clearDialogue();
		this.bellSequences.clear();
		this.pendingReveals.clear();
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
		if (this.chronicle.freeGuide()) {
			listPlaques(player);
			return;
		}
		PlayerSession session = getOrCreateSession(player.getUUID());
		StageTarget t = resolveTarget(player, session);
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

		// Entregar pistas pendientes exactamente al terminar la locución del testigo
		if (!this.pendingReveals.isEmpty()) {
			List<PendingClueReveal> fired = new ArrayList<>();
			for (PendingClueReveal rev : this.pendingReveals) {
				if (serverTick >= rev.triggerTick) {
					fired.add(rev);
					ServerPlayer lp = server.getPlayerList().getPlayer(rev.playerUuid);
					if (lp != null) {
						applyClueReveal(lp, rev);
					}
				}
			}
			this.pendingReveals.removeAll(fired);
		}

		if (serverTick % 10L == 0L && SparkySubtitleState.isDialogueActive()) {
			this.brainClient.fetchTtsStatusAsync().thenAccept(st -> {
				if (st.connected()) {
					SparkySubtitleState.updateFromTts(st.speaking(), st.sentence());
				}
			});
		}

		// Subtítulos sincronizados o brújula dinámica cada 5 ticks + seguimiento de alejamiento cada 20 ticks
		if (serverTick % 5L == 0L) {
			boolean emitTrail = (serverTick % 15L == 0L);
			boolean checkAway = (serverTick % 20L == 0L);
			boolean freeGuideMode = this.chronicle.freeGuide();
			for (ServerPlayer player : server.getPlayerList().getPlayers()) {
				PlayerSession session = getOrCreateSession(player.getUUID());
				if (checkAway) {
					for (String spokenId : session.spokenNpcsSession) {
						NpcRuntime srt = this.npcs.get(spokenId);
						if (srt != null) {
							double dSq = (player.getX() - srt.def.x()) * (player.getX() - srt.def.x())
								+ (player.getZ() - srt.def.z()) * (player.getZ() - srt.def.z());
							if (dSq > 45.0 * 45.0) {
								session.leftAreaNpcs.add(spokenId);
							}
						}
					}
				}
				if (!freeGuideMode) {
					NpcRuntime speakingNpc = findActiveSpeakerFor(player.getUUID(), serverTick);
					if (speakingNpc != null) {
						sendSpeakingActionBar(player, speakingNpc, serverTick);
					} else if (session.proximityTriggered) {
						sendActionBarCompass(player, session);
						if (emitTrail) {
							StageTarget t = resolveTarget(player, session);
							if (t != null) {
								spawnGuideTrail(player.level(), player, t, false);
							}
						}
					}
				}
			}
			if (checkAway) {
				spawnOrRebindNpcs(level, false);
			}
			for (NpcRuntime rt : this.npcs.values()) {
				if (rt.entity == null || !rt.entity.isAlive()) {
					continue;
				}
				double minPlayerDistSq = Double.MAX_VALUE;
				for (ServerPlayer player : server.getPlayerList().getPlayers()) {
					if (player.level() != level) {
						continue;
					}
					double dSq = rt.entity.distanceToSqr(player);
					if (dSq < minPlayerDistSq) {
						minPlayerDistSq = dSq;
					}
				}
				if (minPlayerDistSq < 5.5 * 5.5) {
					rt.entity.setCustomNameVisible(false);
				} else if (minPlayerDistSq >= 6.0 * 6.0) {
					rt.entity.setCustomNameVisible(true);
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

		String npcId = rt.def.id();
		if (session.spokenNpcsSession.contains(npcId)) {
			if (session.leftAreaNpcs.remove(npcId)) {
				dispatchHistoricalDialogue(player, rt, "__RETURN__");
			} else if (this.chronicle.freeGuide()) {
				SparkySubtitleState.showNotice("💬 " + rt.def.displayName() + " te escucha: escribe tu pregunta en el chat", 3200L);
			} else {
				player.sendSystemMessage(
					Component.literal("💬 " + rt.def.displayName() + " te escucha: escribe tu pregunta en el chat.")
						.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD),
					true
				);
			}
		} else {
			session.spokenNpcsSession.add(npcId);
			session.leftAreaNpcs.remove(npcId);
			dispatchHistoricalDialogue(player, rt, "__GREET__");
		}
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
		StageTarget stTarget = resolveTarget(player, getOrCreateSession(player.getUUID()));
		String locLabel = rt.def.roleTitle();
		StageTarget selfTarget = targetForStage(rt.def.id());
		if (selfTarget != null) {
			locLabel = selfTarget.label();
		} else if (stTarget != null) {
			locLabel = stTarget.label();
		}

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

		SparkySubtitleState.clearDialogue();
		SparkySubtitleState.showNotice(
			"⏳ " + rt.def.displayName() + " está preparando su respuesta...",
			colorArgb(rt.def.color()),
			25000L
		);

		this.brainClient.sendParisNpcChatAsync(payload).thenAccept(resp -> server.execute(() -> {
			synchronized (ParisChroniclesManager.this) {
				NpcRuntime liveRt = this.npcs.get(npcId);
				ServerPlayer livePlayer = server.getPlayerList().getPlayer(playerUuid);
				if (liveRt == null || livePlayer == null) {
					return;
				}
				ServerLevel level = livePlayer.level();
				PlayerSession session = getOrCreateSession(playerUuid);
				session.spokenNpcsSession.add(npcId);
				session.leftAreaNpcs.remove(npcId);

				String replyText;
				double speechSecs;
				if (resp.connected() && !resp.reply().isBlank()) {
					replyText = resp.reply();
					speechSecs = resp.speechSeconds() > 2.0 ? resp.speechSeconds() : 8.0;
				} else {
					replyText = "Apenas puedo ordenar mis recuerdos sin la conexión con la crónica.";
					speechSecs = 6.5;
					this.brainClient.speakAsync(replyText, liveRt.def.voice(), liveRt.def.voiceSpeed());
				}

				if (liveRt.entity != null) {
					liveRt.lookingAtPlayer = playerUuid;
					liveRt.lookUntilTick = this.tickNow + 20L * 35L;
					liveRt.entity.getLookControl().setLookAt(livePlayer, 30.0f, 30.0f);
				}

				// Limpiar locuciones previas de otros testigos para no mezclar frases
				for (NpcRuntime other : this.npcs.values()) {
					if (other != liveRt && playerUuid.equals(other.speakingToPlayer)) {
						other.speechText = "";
						other.speechSentences = List.of();
						other.bubbleUntilTick = 0L;
						other.speakingToPlayer = null;
						updateNpcBubble(level, other);
					}
				}

				long durationTicks = Math.max(120L, Math.round(speechSecs * 20.0));
				SparkySubtitleState.showDialogue(
					liveRt.def.displayName(),
					liveRt.def.roleTitle(),
					colorArgb(liveRt.def.color()),
					replyText,
					speechSecs
				);

				if (this.chronicle.freeGuide()) {
					return;
				}

				liveRt.speechText = replyText;
				liveRt.speechSentences = splitSentences(replyText);
				liveRt.speechStartTick = this.tickNow;
				liveRt.bubbleUntilTick = this.tickNow + durationTicks;
				liveRt.speakingToPlayer = playerUuid;
				updateNpcBubble(level, liveRt);
				sendSpeakingActionBar(livePlayer, liveRt, this.tickNow);

				livePlayer.sendSystemMessage(Component.literal("[" + liveRt.def.displayName() + "] ")
					.withStyle(liveRt.def.color(), ChatFormatting.BOLD)
					.append(Component.literal(replyText).withStyle(ChatFormatting.WHITE)));

				if (!session.chatHintShown) {
					session.chatHintShown = true;
					livePlayer.sendSystemMessage(Component.literal("  💬 Escribe libremente en el chat para continuar interrogando.")
						.withStyle(ChatFormatting.DARK_AQUA, ChatFormatting.ITALIC));
				}

				if (!resp.stage().isBlank()) {
					session.stage = canonicalStage(resp.stage());
				}
				if (!resp.stageObjective().isBlank()) {
					session.stageObjective = resp.stageObjective();
				}

				if (resp.connected() && !resp.unlockClue().isBlank() && session.unlockedClues.add(resp.unlockClue())) {
					String summary = resp.clueSummary().isBlank() ? resp.clueTitle() : resp.clueSummary();
					session.clueSummaries.put(resp.unlockClue(), summary);
					this.pendingReveals.add(new PendingClueReveal(
						playerUuid,
						npcId,
						this.tickNow + Math.max(80L, durationTicks - 10L),
						resp.unlockClue(),
						resp.clueTitle(),
						resp.clueSummary(),
						resp.clueItemName(),
						resp.nextHint(),
						resp.triggerEffect(),
						liveRt.def.x(),
						liveRt.def.y(),
						liveRt.def.z()
					));
				}
				ensureOrUpdateCompass(livePlayer, resolveTarget(livePlayer, session));
			}
		}));
	}

	private void applyClueReveal(ServerPlayer player, PendingClueReveal rev) {
		ServerLevel level = player.level();
		PlayerSession session = getOrCreateSession(player.getUUID());
		if (!rev.clueItemName.isBlank()) {
			giveCluePaper(player, rev.clueId, rev.clueItemName);
		}
		player.sendSystemMessage(Component.literal("✦ PISTA HISTÓRICA DESBLOQUEADA: ")
			.withStyle(ChatFormatting.YELLOW, ChatFormatting.BOLD)
			.append(Component.literal(rev.clueTitle).withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)));
		if (!rev.clueSummary.isBlank()) {
			player.sendSystemMessage(Component.literal("  " + rev.clueSummary).withStyle(ChatFormatting.GRAY));
		}
		String hint = !rev.nextHint.isBlank() ? rev.nextHint : currentObjectiveText(session);
		player.sendSystemMessage(Component.literal("➜ SIGUIENTE PASO: ")
			.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
			.append(Component.literal(hint).withStyle(ChatFormatting.YELLOW)));

		if ("tocsin_bell".equals(rev.triggerEffect)) {
			BlockPos bellPos = BlockPos.containing(rev.npcX + 5.0, rev.npcY + 18.0, rev.npcZ);
			this.bellSequences.add(new BellSequence(bellPos, 10, this.tickNow));
		} else if ("discovery_chime".equals(rev.triggerEffect)) {
			BlockPos p = BlockPos.containing(rev.npcX, rev.npcY, rev.npcZ);
			level.playSound(null, p, SoundEvents.AMETHYST_BLOCK_CHIME, SoundSource.NEUTRAL, 1.2f, 1.0f);
			level.sendParticles(ParticleTypes.END_ROD, rev.npcX, rev.npcY + 1.8, rev.npcZ, 12, 0.5, 0.6, 0.5, 0.03);
		}
		ensureOrUpdateCompass(player, resolveTarget(player, session));
		sendActionBarCompass(player, session);
	}

	// =========================================================================
	// GESTIÓN DE ENTIDADES Y BOCADILLOS 3D COMPACTOS (MC 26.3 VERIFICADO)
	// =========================================================================

	private void spawnOrRebindNpcs(ServerLevel level, boolean forceFresh) {
		if (this.chronicle == null) {
			return;
		}
		for (NpcDef def : this.chronicle.npcs()) {
			if (this.chronicle.freeGuide() && !level.players().isEmpty()) {
				double minDistSq = Double.MAX_VALUE;
				for (ServerPlayer p : level.players()) {
					double dSq = (p.getX() - def.x()) * (p.getX() - def.x()) + (p.getZ() - def.z()) * (p.getZ() - def.z());
					if (dSq < minDistSq) {
						minDistSq = dSq;
					}
				}
				if (minDistSq > 220.0 * 220.0) {
					NpcRuntime existingRt = this.npcs.get(def.id());
					if (existingRt != null && existingRt.bubble != null && !existingRt.bubble.isRemoved() && minDistSq > 260.0 * 260.0) {
						existingRt.bubble.discard();
						existingRt.bubble = null;
					}
					continue;
				}
			}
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
			if (this.chronicle.freeGuide()) {
				if (rt.bubble != null && !rt.bubble.isRemoved()) {
					rt.bubble.discard();
				}
				rt.bubble = null;
				for (Display.TextDisplay d : level.getEntitiesOfClass(Display.TextDisplay.class, searchBox, e -> e.entityTags().contains(PARIS_BUBBLE_TAG))) {
					d.discard();
				}
			} else if (rt.bubble == null || rt.bubble.isRemoved()) {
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
		v.setSilent(true);
		v.setPersistenceRequired();
		v.setCustomName(Component.literal(def.displayName())
			.withStyle(def.color(), ChatFormatting.BOLD));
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
		if (rt.entity == null || (this.chronicle != null && this.chronicle.freeGuide())) {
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
		display.setLineWidth(185);
		display.setFlags(Display.TextDisplay.FLAG_SHADOW);
		display.setBackgroundColor(BUBBLE_COLOR_IDLE);
		display.setTransformation(new Transformation(null, null, new Vector3f(BUBBLE_SCALE, BUBBLE_SCALE, BUBBLE_SCALE), null));
		display.setText(formatBubbleComponent(rt));
		display.snapTo(rt.entity.getX(), rt.entity.getY() + 2.22, rt.entity.getZ(), 0.0f, 0.0f);
		level.addFreshEntity(display);
		return display;
	}

	private void updateNpcBubble(ServerLevel level, NpcRuntime rt) {
		if (this.chronicle != null && this.chronicle.freeGuide()) {
			if (rt.bubble != null && !rt.bubble.isRemoved()) {
				rt.bubble.discard();
				rt.bubble = null;
			}
			return;
		}
		if (rt.entity == null || !rt.entity.isAlive()) {
			return;
		}
		if (rt.bubble == null || rt.bubble.isRemoved()) {
			rt.bubble = spawnOrReplaceBubble(level, rt);
			return;
		}
		rt.bubble.setPos(rt.entity.getX(), rt.entity.getY() + 2.22, rt.entity.getZ());
		rt.bubble.setTransformation(new Transformation(null, null, new Vector3f(BUBBLE_SCALE, BUBBLE_SCALE, BUBBLE_SCALE), null));
		boolean speaking = rt.isSpeakingAt(this.tickNow);
		if (!speaking && !rt.speechText.isEmpty()) {
			rt.speechText = "";
			rt.speechSentences = List.of();
			rt.speakingToPlayer = null;
		}
		rt.bubble.setBackgroundColor(speaking ? BUBBLE_COLOR_SPEAK : BUBBLE_COLOR_IDLE);
		rt.bubble.setText(formatBubbleComponent(rt));
	}

	private Component formatBubbleComponent(NpcRuntime rt) {
		if (rt.isSpeakingAt(this.tickNow)) {
			String active = rt.activeSentenceAt(this.tickNow);
			return Component.literal(wrapText(truncateWords(active, 85), 32)).withStyle(ChatFormatting.WHITE);
		}
		return Component.literal(rt.def.idleBubble()).withStyle(ChatFormatting.GOLD);
	}

	private NpcRuntime findActiveSpeakerFor(UUID playerUuid, long serverTick) {
		for (NpcRuntime rt : this.npcs.values()) {
			if (playerUuid.equals(rt.speakingToPlayer) && rt.isSpeakingAt(serverTick)) {
				return rt;
			}
		}
		return null;
	}

	private void sendSpeakingActionBar(ServerPlayer player, NpcRuntime rt, long serverTick) {
		String active = truncateWords(rt.activeSentenceAt(serverTick), 44);
		String shortName = rt.def.displayName();
		int spIdx = shortName.indexOf(' ');
		if (spIdx > 0) {
			shortName = shortName.substring(0, spIdx);
		}
		if (shortName.length() > 12) {
			shortName = shortName.substring(0, 12);
		}
		player.sendSystemMessage(
			Component.literal(shortName + ": ").withStyle(rt.def.color(), ChatFormatting.BOLD)
				.append(Component.literal(active).withStyle(ChatFormatting.WHITE)),
			true
		);
	}

	private static List<String> splitSentences(String text) {
		List<String> out = new ArrayList<>();
		if (text == null || text.isBlank()) {
			return out;
		}
		for (String part : text.trim().split("(?<=[.!?])\\s+")) {
			String t = part.trim();
			if (t.isEmpty()) {
				continue;
			}
			// Dividir frases largas en bloques cortos tipo subtítulo (<= 44 caracteres) para no desbordar el HUD
			StringBuilder line = new StringBuilder();
			for (String word : t.split("\\s+")) {
				if (line.length() > 0 && line.length() + word.length() + 1 > 44) {
					out.add(line.toString());
					line.setLength(0);
				} else if (line.length() > 0) {
					line.append(' ');
				}
				line.append(word);
			}
			if (line.length() > 0) {
				out.add(line.toString());
			}
		}
		if (out.isEmpty()) {
			out.add(text.trim());
		}
		return out;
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

	private StageTarget resolveTarget(ServerPlayer player, PlayerSession session) {
		if (this.chronicle == null) {
			return null;
		}
		if (this.chronicle.freeGuide()) {
			if (session.selectedTargetId != null && !session.selectedTargetId.isBlank()) {
				StageTarget sel = targetForStage(session.selectedTargetId);
				if (sel != null) {
					return sel;
				}
			}
			StageTarget best = null;
			double bestDist = Double.MAX_VALUE;
			for (NpcDef def : this.chronicle.npcs()) {
				double d = Math.hypot(def.x() - player.getX(), def.z() - player.getZ());
				if (d < bestDist) {
					StageTarget cand = targetForStage(def.id());
					if (cand != null) {
						bestDist = d;
						best = cand;
					}
				}
			}
			if (best != null) {
				return best;
			}
		}
		return targetForStage(session.stage);
	}

	private void sendActionBarCompass(ServerPlayer player, PlayerSession session) {
		if (this.chronicle != null && this.chronicle.freeGuide()) {
			NpcRuntime near = findNearestNpc(player.position(), 14.0);
			if (near != null) {
				player.sendSystemMessage(
					Component.literal("💬 " + near.def.displayName() + " (LT / chat)")
						.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD),
					true
				);
				return;
			}
		}
		StageTarget t = resolveTarget(player, session);
		if (t == null) {
			player.sendSystemMessage(
				Component.literal("📜 ").withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)
					.append(Component.literal(truncateWords(currentObjectiveText(session), 38)).withStyle(ChatFormatting.YELLOW)),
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
				arrowLabel = "⬆";
				arrowCol = ChatFormatting.GREEN;
			} else if (relDeg > 22.5 && relDeg <= 67.5) {
				arrowLabel = "⬈ DER";
				arrowCol = ChatFormatting.YELLOW;
			} else if (relDeg > 67.5 && relDeg <= 112.5) {
				arrowLabel = "➡ DER";
				arrowCol = ChatFormatting.GOLD;
			} else if (relDeg > 112.5 && relDeg <= 157.5) {
				arrowLabel = "⬊ ATRÁS";
				arrowCol = ChatFormatting.GOLD;
			} else if (relDeg < -22.5 && relDeg >= -67.5) {
				arrowLabel = "⬉ IZQ";
				arrowCol = ChatFormatting.YELLOW;
			} else if (relDeg < -67.5 && relDeg >= -112.5) {
				arrowLabel = "⬅ IZQ";
				arrowCol = ChatFormatting.GOLD;
			} else if (relDeg < -112.5 && relDeg >= -157.5) {
				arrowLabel = "⬋ ATRÁS";
				arrowCol = ChatFormatting.GOLD;
			} else {
				arrowLabel = "⬇ ATRÁS";
				arrowCol = ChatFormatting.RED;
			}

			String shortLabel = t.label();
			int parIdx = shortLabel.indexOf(" (");
			if (parIdx > 0) {
				shortLabel = shortLabel.substring(0, parIdx);
			}
			shortLabel = truncateWords(shortLabel, 24);
			String rest = String.format(Locale.ROOT, " · %s (%.0fm)", shortLabel, dist);
			player.sendSystemMessage(
				Component.literal(arrowLabel).withStyle(arrowCol, ChatFormatting.BOLD)
					.append(Component.literal(rest).withStyle(ChatFormatting.AQUA)),
				true
			);
		} else {
			NpcRuntime targetNpc = this.npcs.get(t.npcId());
			String npcName = targetNpc != null ? targetNpc.def.displayName() : "el testigo";
			player.sendSystemMessage(
				Component.literal("💬 " + npcName + " (LT / chat)")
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

	private static int colorArgb(ChatFormatting c) {
		if (c == null) {
			return 0xFFFFAA00;
		}
		return switch (c) {
			case GREEN -> 0xFF55FF55;
			case AQUA -> 0xFF55FFFF;
			case LIGHT_PURPLE -> 0xFFFF77FF;
			case YELLOW -> 0xFFFFFF55;
			case RED -> 0xFFFF5555;
			case BLUE -> 0xFF5599FF;
			default -> 0xFFFFAA00;
		};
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
