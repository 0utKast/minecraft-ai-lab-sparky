package io.github.outkast.sparky;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.RegistryAccess;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvent;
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
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.text.Normalizer;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Deque;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;

/**
 * Sociedad Viva de Villa Costera (v0.11.0): 7 ciudadanos persistentes con oficios,
 * navegación por el grafo peatonal verificado, bocadillos 3D (Display.TextDisplay),
 * diálogos y comercio entre vecinos, memoria episódica, interacción directa con el jugador
 * y puente listo para IA generativa (/npc/chat).
 */
public final class SparkyVillageSociety {
	public static final String CITIZEN_TAG = "sparky_villa_citizen";
	public static final String BUBBLE_TAG = "sparky_villa_bubble";
	private static final String ID_TAG_PREFIX = "sparky_citizen_id_";

	private static final AABB VILLA_BOUNDS = new AABB(138.0, 56.0, -142.0, 228.0, 112.0, -64.0);
	private static final int BUBBLE_COLOR_IDLE = 0xB8101826;
	private static final int BUBBLE_COLOR_SPEAK = 0xE2162238;
	private static final double MOVE_SPEED = 0.56;

	public record Waypoint(String id, String label, int x, int y, int z) {
		Vec3 center() {
			return new Vec3(this.x + 0.5, this.y, this.z + 0.5);
		}
	}

	private record RoutineStop(String waypointId, String taskText, String icon, int workTicks, String workKind) {
	}

	private record CitizenProfile(
		String id,
		String displayName,
		String roleTitle,
		ChatFormatting color,
		ResourceKey<VillagerProfession> profession,
		ResourceKey<VillagerType> biomeType,
		Item workItem,
		Item giftItem,
		String giftLabel,
		String persona,
		List<String> aliases,
		List<RoutineStop> routine
	) {
	}

	private static final class CitizenRuntime {
		final CitizenProfile profile;
		Villager entity;
		Display.TextDisplay bubble;
		int routineIndex = 0;
		String currentWaypointId;
		String targetWaypointId;
		String overrideWaypointId;
		Vec3 overrideExactPos;
		final Deque<String> pathQueue = new ArrayDeque<>();
		String state = "IDLE"; // WALKING, WORKING, TALKING, MEETING, FOLLOWING
		long stateTicks = 0L;
		long workRemainingTicks = 0L;
		long bubbleUntilTick = 0L;
		String speechText = "";
		int speechColor = BUBBLE_COLOR_IDLE;
		int producedCount = 0;
		long lastPlayerGreetTick = -2000L;
		long lastGiftTick = -2000L;
		long lastMoveIssuedTick = 0L;
		Vec3 lastProgressPos = Vec3.ZERO;
		long lastProgressTick = 0L;
		UUID talkingPartnerCitizen = null;
		final Deque<String> memories = new ArrayDeque<>();
		final Map<String, Integer> relationships = new LinkedHashMap<>();

		CitizenRuntime(CitizenProfile profile) {
			this.profile = profile;
			this.currentWaypointId = profile.routine().get(0).waypointId();
			this.targetWaypointId = this.currentWaypointId;
		}

		void addMemory(String line) {
			if (line == null || line.isBlank()) {
				return;
			}
			this.memories.addFirst(line.trim());
			while (this.memories.size() > 8) {
				this.memories.removeLast();
			}
		}

		void bumpRelation(String otherId, int delta) {
			int cur = this.relationships.getOrDefault(otherId, 1);
			this.relationships.put(otherId, Math.max(0, cur + delta));
		}
	}

	private static final class ActiveConversation {
		final String aId;
		final String bId;
		final List<String> lines;
		int turnIndex = 0;
		long nextTurnTick = 0L;
		final String summaryMemory;

		ActiveConversation(String aId, String bId, List<String> lines, String summaryMemory, long startTick) {
			this.aId = aId;
			this.bId = bId;
			this.lines = lines;
			this.summaryMemory = summaryMemory;
			this.nextTurnTick = startTick;
		}
	}

	private static final class TownMeetingState {
		boolean active = false;
		long startedTick = 0L;
		int phase = 0; // 0 = congregating, 1 = speaking
		int speechStep = 0;
		long nextSpeechTick = 0L;
	}

	private static final Map<String, Waypoint> WAYPOINTS = new LinkedHashMap<>();
	private static final Map<String, List<String>> GRAPH = new HashMap<>();
	private static final List<CitizenProfile> PROFILES = new ArrayList<>();
	private static final Map<String, List<List<String>>> PAIR_DIALOGS = new HashMap<>();

	static {
		initGraph();
		initProfiles();
		initPairDialogs();
	}

	private final SparkyBrainClient brainClient;
	private final Map<String, CitizenRuntime> citizens = new LinkedHashMap<>();
	private final Map<String, Long> pairCooldownUntil = new HashMap<>();
	private final List<ActiveConversation> activeConversations = new ArrayList<>();
	private final TownMeetingState townMeeting = new TownMeetingState();
	private boolean active = false;
	private boolean autoJoinChecked = false;
	private boolean chatMirror = true;
	private long tickNow = 0L;
	private int nextConvSeed = 0;

	public SparkyVillageSociety(SparkyBrainClient brainClient) {
		this.brainClient = brainClient;
	}

	// =========================================================================
	// CICLO DE VIDA Y COMANDOS DE SOCIEDAD
	// =========================================================================

	public synchronized void onPlayerJoin(ServerPlayer player) {
		if (this.autoJoinChecked && this.active) {
			return;
		}
		this.autoJoinChecked = true;
		ServerLevel level = player.level();
		List<Villager> existing = level.getEntitiesOfClass(
			Villager.class,
			VILLA_BOUNDS,
			v -> v.isAlive() && v.entityTags().contains(CITIZEN_TAG)
		);
		if (!existing.isEmpty()) {
			rebindOrSpawnAll(level, false);
			this.active = true;
			sendSocietyInfo(player, "Sociedad Viva de Villa Costera reactivada (" + this.citizens.size() + " ciudadanos en activo).");
		}
	}

	public synchronized void start(ServerPlayer requester, boolean resetAll) {
		ServerLevel level = requester.level();
		if (resetAll) {
			discardTaggedEntities(level);
			this.citizens.clear();
		} else {
			cleanupUnnamedVanillaVillagers(level);
		}
		discardBubbles(level);
		this.activeConversations.clear();
		this.townMeeting.active = false;
		rebindOrSpawnAll(level, resetAll);
		this.active = true;
		this.autoJoinChecked = true;

		level.playSound(null, requester.blockPosition(), SoundEvents.BELL_BLOCK, SoundSource.NEUTRAL, 0.85f, 1.05f);
		sendSocietyInfo(requester, "Sociedad Viva iniciada: 7 ciudadanos con tareas, bocadillos 3D e interacción vecinal listos en Villa Costera.");
	}

	public synchronized void stop(ServerLevel level, ServerPlayer requester) {
		this.active = false;
		this.activeConversations.clear();
		this.townMeeting.active = false;
		for (CitizenRuntime rt : this.citizens.values()) {
			if (rt.entity != null && rt.entity.isAlive()) {
				rt.entity.getNavigation().stop();
			}
			if (rt.bubble != null && !rt.bubble.isRemoved()) {
				rt.bubble.discard();
				rt.bubble = null;
			}
		}
		discardBubbles(level);
		if (requester != null) {
			sendSocietyInfo(requester, "Rutinas sociales pausadas y bocadillos 3D ocultados.");
		}
	}

	public synchronized void onServerStopping(MinecraftServer server) {
		this.active = false;
		this.activeConversations.clear();
		this.townMeeting.active = false;
		for (ServerLevel level : server.getAllLevels()) {
			discardBubbles(level);
		}
		for (CitizenRuntime rt : this.citizens.values()) {
			rt.bubble = null;
			rt.entity = null;
		}
	}

	public synchronized void setChatMirror(ServerPlayer player, boolean enabled) {
		this.chatMirror = enabled;
		sendSocietyInfo(player, enabled
			? "Espejo de diálogos vecinales al chat ACTIVADO."
			: "Espejo de diálogos al chat DESACTIVADO (los bocadillos 3D siguen visibles).");
	}

	public synchronized void startTownHallMeeting(ServerLevel level, ServerPlayer requester) {
		ensureStartedForAction(level);
		this.activeConversations.clear();
		this.townMeeting.active = true;
		this.townMeeting.startedTick = this.tickNow;
		this.townMeeting.phase = 0;
		this.townMeeting.speechStep = 0;

		Waypoint plaza = WAYPOINTS.get("PLAZA_FUENTE");
		level.playSound(null, new BlockPos(plaza.x(), plaza.y(), plaza.z()), SoundEvents.BELL_BLOCK, SoundSource.NEUTRAL, 1.4f, 1.0f);

		int idx = 0;
		int total = this.citizens.size();
		for (CitizenRuntime rt : this.citizens.values()) {
			double angle = (2.0 * Math.PI * idx) / Math.max(1, total);
			double sx = plaza.x() + 0.5 + Math.cos(angle) * 3.1;
			double sz = plaza.z() + 0.5 + Math.sin(angle) * 3.1;
			rt.overrideExactPos = new Vec3(sx, plaza.y(), sz);
			routeCitizenTo(rt, "PLAZA_FUENTE", "MEETING", "Acudiendo a la asamblea en la Plaza");
			rt.talkingPartnerCitizen = null;
			idx++;
		}

		CitizenRuntime aurelio = this.citizens.get("aurelio");
		if (aurelio != null) {
			speakCitizen(level, aurelio, "¡Vecinos! Asamblea abierta en la Plaza Mayor. Venid junto a la fuente.", 120, false);
		}
		if (requester != null) {
			sendSocietyInfo(requester, "Campana de asamblea activada: los 7 ciudadanos se reúnen junto a la Fuente de la Plaza Mayor.");
		}
	}

	public synchronized void startMarketWave(ServerLevel level, ServerPlayer requester) {
		ensureStartedForAction(level);
		this.townMeeting.active = false;
		this.activeConversations.clear();

		Map<String, String> dest = Map.of(
			"mateo", "LONJA",
			"elena", "PLAZUELA_HORNO",
			"marta", "TABERNA",
			"aurelio", "PLAZA_MIRADOR",
			"lucas", "PASEO_MARITIMO",
			"sofia", "PLAZUELA_BRISA",
			"tomas", "PLAZA_FUENTE"
		);
		for (CitizenRuntime rt : this.citizens.values()) {
			rt.overrideExactPos = null;
			String wp = dest.getOrDefault(rt.profile.id(), "LONJA");
			routeCitizenTo(rt, wp, "WALKING", "Comercio y entregas en " + waypointLabel(wp));
			rt.addMemory("Salió a la hora de mercado vecinal hacia " + waypointLabel(wp) + ".");
		}
		CitizenRuntime elena = this.citizens.get("elena");
		if (elena != null) {
			speakCitizen(level, elena, "¡Pan recién horneado y pescado fresco! ¡Empieza el mercado en la villa!", 110, false);
		}
		if (requester != null) {
			sendSocietyInfo(requester, "Ola de mercado iniciada: productores y vecinos se dirigen a la Lonja, Taberna y Plazuelas.");
		}
	}

	// =========================================================================
	// TICK PRINCIPAL DE SOCIEDAD
	// =========================================================================

	public synchronized void tick(MinecraftServer server, long serverTick) {
		this.tickNow = serverTick;
		if (!this.active) {
			return;
		}
		ServerLevel level = server.overworld();
		if (level == null || server.getPlayerList().getPlayers().isEmpty()) {
			return;
		}

		// Asegurar entidades válidas cada 2 segundos
		if (serverTick % 40L == 0L) {
			for (CitizenRuntime rt : this.citizens.values()) {
				if (rt.entity == null || !rt.entity.isAlive() || rt.entity.isRemoved()) {
					rebindOrSpawnCitizen(level, rt, false);
				}
				if (rt.bubble == null || !rt.bubble.isAlive() || rt.bubble.isRemoved()) {
					rt.bubble = spawnOrReplaceBubble(level, rt);
				}
			}
		}

		// Actualizar bocadillos 3D cada 2 ticks (10 Hz suave sin saturar)
		if (serverTick % 2L == 0L) {
			for (CitizenRuntime rt : this.citizens.values()) {
				updateBubblePositionAndText(level, rt);
			}
		}

		// Avanzar conversaciones activas
		tickConversations(level);

		// Avanzar asamblea municipal si está activa
		if (this.townMeeting.active) {
			tickTownMeeting(level);
		}

		// Lógica individual cada 5 ticks (4 veces por segundo)
		if (serverTick % 5L == 0L) {
			for (CitizenRuntime rt : this.citizens.values()) {
				tickCitizenBehavior(level, rt);
			}
		}

		// Saludo por proximidad al jugador + búsqueda de encuentros vecinales cada 20 ticks (1 segundo)
		if (serverTick % 20L == 0L) {
			tickPlayerProximity(level);
			if (!this.townMeeting.active) {
				detectSpontaneousEncounters(level);
			}
		}
	}

	private void tickCitizenBehavior(ServerLevel level, CitizenRuntime rt) {
		if (rt.entity == null || !rt.entity.isAlive()) {
			return;
		}
		rt.stateTicks += 5L;

		if ("TALKING".equals(rt.state)) {
			rt.entity.getNavigation().stop();
			if (rt.talkingPartnerCitizen != null) {
				Entity partner = level.getEntity(rt.talkingPartnerCitizen);
				if (partner != null && partner.isAlive()) {
					rt.entity.getLookControl().setLookAt(partner, 30.0f, 30.0f);
				}
			}
			return;
		}

		if ("FOLLOWING".equals(rt.state)) {
			ServerPlayer nearest = findNearestPlayer(level, rt.entity.position(), 36.0);
			if (nearest == null || rt.stateTicks > 20L * 45L) {
				resumeRoutine(rt);
				return;
			}
			double dSq = rt.entity.distanceToSqr(nearest);
			rt.entity.getLookControl().setLookAt(nearest, 30.0f, 30.0f);
			if (dSq > 11.0 && (this.tickNow - rt.lastMoveIssuedTick) >= 15L) {
				rt.entity.getNavigation().moveTo(nearest.getX(), nearest.getY(), nearest.getZ(), 0.65);
				rt.lastMoveIssuedTick = this.tickNow;
			} else if (dSq <= 6.25) {
				rt.entity.getNavigation().stop();
			}
			return;
		}

		if ("WORKING".equals(rt.state)) {
			rt.workRemainingTicks -= 5L;
			RoutineStop stop = currentStop(rt);
			performWorkAtmosphere(level, rt, stop);
			if (rt.workRemainingTicks <= 0L) {
				finishWorkStop(level, rt, stop);
			}
			return;
		}

		// WALKING o MEETING
		Vec3 dest = resolveNextTargetVec(rt);
		if (dest == null) {
			if (!"MEETING".equals(rt.state)) {
				startWorkingAtCurrentStop(rt);
			}
			return;
		}

		double distSq = rt.entity.position().distanceToSqr(dest);
		double arrivalRadiusSq = rt.pathQueue.isEmpty() ? 3.24 : 5.29;
		if (distSq <= arrivalRadiusSq) {
			if (!rt.pathQueue.isEmpty()) {
				rt.currentWaypointId = rt.pathQueue.pollFirst();
				Vec3 nextStep = resolveNextTargetVec(rt);
				if (nextStep != null) {
					issueMoveTo(rt, nextStep);
				}
				return;
			}
			rt.currentWaypointId = rt.targetWaypointId;
			rt.entity.getNavigation().stop();
			if ("MEETING".equals(rt.state)) {
				Waypoint plaza = WAYPOINTS.get("PLAZA_FUENTE");
				if (plaza != null) {
					rt.entity.getLookControl().setLookAt(plaza.x() + 0.5, plaza.y() + 1.2, plaza.z() + 0.5);
				}
			} else {
				startWorkingAtCurrentStop(rt);
			}
			return;
		}

		// Comprobar avance y evitar atascos en escaleras o farolas
		Vec3 curPos = rt.entity.position();
		if (curPos.distanceToSqr(rt.lastProgressPos) >= 0.25) {
			rt.lastProgressPos = curPos;
			rt.lastProgressTick = this.tickNow;
		}
		long stuckTicks = this.tickNow - rt.lastProgressTick;
		if (stuckTicks >= 220L) {
			rt.entity.snapTo(dest.x, dest.y, dest.z, rt.entity.getYRot(), rt.entity.getXRot());
			rt.lastProgressPos = dest;
			rt.lastProgressTick = this.tickNow;
			rt.lastMoveIssuedTick = this.tickNow;
		} else if (rt.entity.getNavigation().isDone() || stuckTicks >= 95L || (this.tickNow - rt.lastMoveIssuedTick) >= 55L) {
			issueMoveTo(rt, dest);
		}
	}

	private void startWorkingAtCurrentStop(CitizenRuntime rt) {
		if (rt.overrideWaypointId != null && rt.overrideWaypointId.equals(rt.currentWaypointId)) {
			rt.overrideWaypointId = null;
			rt.overrideExactPos = null;
			rt.state = "WORKING";
			rt.workRemainingTicks = 160L;
			rt.stateTicks = 0L;
			return;
		}
		RoutineStop stop = currentStop(rt);
		rt.state = "WORKING";
		rt.workRemainingTicks = stop.workTicks();
		rt.stateTicks = 0L;
	}

	private void finishWorkStop(ServerLevel level, CitizenRuntime rt, RoutineStop stop) {
		if (!"walk".equals(stop.workKind())) {
			rt.producedCount++;
			triggerProductionChainEffects(level, rt, stop);
		}
		rt.routineIndex = (rt.routineIndex + 1) % rt.profile.routine().size();
		RoutineStop next = currentStop(rt);
		rt.overrideExactPos = null;
		rt.overrideWaypointId = null;
		routeCitizenTo(rt, next.waypointId(), "WALKING", next.taskText());
	}

	private void triggerProductionChainEffects(ServerLevel level, CitizenRuntime rt, RoutineStop stop) {
		String id = rt.profile.id();
		if ("fish".equals(stop.workKind()) && "mateo".equals(id)) {
			rt.addMemory("Capturó pesca fresca en " + waypointLabel(stop.waypointId()) + " (lote #" + rt.producedCount + ").");
		} else if ("bake".equals(stop.workKind()) && "elena".equals(id)) {
			rt.addMemory("Horneó hogazas en " + waypointLabel(stop.waypointId()) + " (horneado #" + rt.producedCount + ").");
		} else if ("deliver".equals(stop.workKind()) && "mateo".equals(id) && "TABERNA".equals(stop.waypointId())) {
			CitizenRuntime marta = this.citizens.get("marta");
			if (marta != null) {
				marta.producedCount++;
				marta.addMemory("Recibió pescado fresco de Mateo en la Taberna.");
				rt.addMemory("Entregó pescado fresco a Marta en la Taberna.");
				rt.bumpRelation("marta", 1);
				marta.bumpRelation("mateo", 1);
				speakCitizen(level, rt, "Marta, aquí tienes las capturas frescas del pantalán.", 85, false);
			}
		} else if ("deliver".equals(stop.workKind()) && "elena".equals(id) && "LONJA".equals(stop.waypointId())) {
			rt.addMemory("Llevó pan recién hecho al puesto de la Lonja.");
			speakCitizen(level, rt, "Pan crujiente recién bajado del horno para toda la Lonja.", 80, false);
		} else if ("deliver".equals(stop.workKind()) && "sofia".equals(id) && "IGLESIA".equals(stop.waypointId())) {
			CitizenRuntime tomas = this.citizens.get("tomas");
			if (tomas != null) {
				tomas.addMemory("Sofía trajo flores frescas de los parques para el altar.");
				rt.addMemory("Entregó un ramo recién cortado al Padre Tomás.");
				rt.bumpRelation("tomas", 1);
				tomas.bumpRelation("sofia", 1);
				speakCitizen(level, rt, "Padre Tomás, le dejo amapolas y margaritas del Parque del Faro.", 85, false);
			}
		} else if ("lighthouse".equals(stop.workKind()) && "lucas".equals(id)) {
			rt.addMemory("Revisó la óptica del Cabo y la Baliza del Espigón.");
		} else if ("govern".equals(stop.workKind()) && "aurelio".equals(id)) {
			rt.addMemory("Anotó el parte municipal de obras y puerto.");
		} else if ("chronicle".equals(stop.workKind()) && "tomas".equals(id)) {
			rt.addMemory("Escribió una nueva página de la crónica de Villa Costera.");
		}
	}

	private void performWorkAtmosphere(ServerLevel level, CitizenRuntime rt, RoutineStop stop) {
		if (rt.entity == null || (this.tickNow % 30L != 0L)) {
			return;
		}
		Vec3 p = rt.entity.position();
		switch (stop.workKind()) {
			case "fish" -> {
				level.sendParticles(ParticleTypes.SPLASH, p.x, p.y + 0.6, p.z + 0.6, 4, 0.25, 0.15, 0.25, 0.02);
				if (this.tickNow % 90L == 0L) {
					level.playSound(null, rt.entity.blockPosition(), SoundEvents.FISHING_BOBBER_SPLASH, SoundSource.NEUTRAL, 0.35f, 1.15f);
				}
			}
			case "bake" -> level.sendParticles(ParticleTypes.CAMPFIRE_COSY_SMOKE, p.x, p.y + 1.6, p.z, 2, 0.18, 0.2, 0.18, 0.01);
			case "garden" -> level.sendParticles(ParticleTypes.HAPPY_VILLAGER, p.x, p.y + 1.1, p.z, 3, 0.35, 0.25, 0.35, 0.0);
			case "lighthouse" -> {
				level.sendParticles(ParticleTypes.ENCHANT, p.x, p.y + 1.4, p.z, 3, 0.25, 0.3, 0.25, 0.02);
				if (this.tickNow % 120L == 0L) {
					level.playSound(null, rt.entity.blockPosition(), SoundEvents.AMETHYST_BLOCK_CHIME, SoundSource.NEUTRAL, 0.4f, 1.2f);
				}
			}
			case "tavern", "market" -> level.sendParticles(ParticleTypes.NOTE, p.x, p.y + 1.7, p.z, 1, 0.2, 0.1, 0.2, 0.1);
			case "chronicle" -> level.sendParticles(ParticleTypes.ENCHANT, p.x, p.y + 1.3, p.z, 2, 0.2, 0.2, 0.2, 0.01);
			case "govern" -> level.sendParticles(ParticleTypes.END_ROD, p.x, p.y + 1.5, p.z, 1, 0.15, 0.15, 0.15, 0.0);
			default -> {
			}
		}
	}

	// =========================================================================
	// CONVERSACIONES ESPONTÁNEAS ENTRE CIUDADANOS Y ASAMBLEA
	// =========================================================================

	private void detectSpontaneousEncounters(ServerLevel level) {
		if (this.activeConversations.size() >= 2) {
			return;
		}
		List<CitizenRuntime> list = new ArrayList<>(this.citizens.values());
		for (int i = 0; i < list.size(); i++) {
			CitizenRuntime a = list.get(i);
			if (!isAvailableForChat(a)) {
				continue;
			}
			for (int j = i + 1; j < list.size(); j++) {
				CitizenRuntime b = list.get(j);
				if (!isAvailableForChat(b)) {
					continue;
				}
				if (a.entity.distanceToSqr(b.entity) > 30.25) { // 5.5 bloques
					continue;
				}
				String pairKey = sortedPairKey(a.profile.id(), b.profile.id());
				long cd = this.pairCooldownUntil.getOrDefault(pairKey, 0L);
				if (this.tickNow < cd) {
					continue;
				}
				startPairConversation(level, a, b, pairKey);
				return;
			}
		}
	}

	private boolean isAvailableForChat(CitizenRuntime rt) {
		return rt.entity != null
			&& rt.entity.isAlive()
			&& !"TALKING".equals(rt.state)
			&& !"MEETING".equals(rt.state)
			&& !"FOLLOWING".equals(rt.state)
			&& this.tickNow >= rt.bubbleUntilTick + 40L;
	}

	private void startPairConversation(ServerLevel level, CitizenRuntime a, CitizenRuntime b, String pairKey) {
		this.pairCooldownUntil.put(pairKey, this.tickNow + 20L * 75L); // 75s entre encuentros del mismo par

		List<List<String>> scripts = PAIR_DIALOGS.get(pairKey);
		List<String> chosen;
		if (scripts != null && !scripts.isEmpty()) {
			List<String> raw = scripts.get(Math.floorMod(this.nextConvSeed++, scripts.size()));
			// raw está ordenado alfabéticamente [firstId, secondId, firstId]
			String firstId = a.profile.id().compareTo(b.profile.id()) <= 0 ? a.profile.id() : b.profile.id();
			boolean aIsFirst = a.profile.id().equals(firstId);
			chosen = raw;
			if (!aIsFirst && raw.size() >= 3) {
				// mantener correspondencia exacta de turnos: 0=first, 1=second, 2=first
				CitizenRuntime tmp = a;
				a = b;
				b = tmp;
			}
		} else {
			chosen = List.of(
				"¡Hola, " + b.profile.displayName() + "! ¿Cómo va hoy tu faena por " + waypointLabel(a.currentWaypointId) + "?",
				"Muy bien, " + a.profile.displayName() + ". Ya llevo " + b.producedCount + " tareas completadas.",
				"Estupendo, así da gusto ver viva toda Villa Costera."
			);
		}

		a.state = "TALKING";
		b.state = "TALKING";
		a.talkingPartnerCitizen = b.entity.getUUID();
		b.talkingPartnerCitizen = a.entity.getUUID();
		a.entity.getNavigation().stop();
		b.entity.getNavigation().stop();

		String summary = "Charló con " + b.profile.displayName() + " en " + waypointLabel(a.currentWaypointId) + ".";
		String summaryB = "Charló con " + a.profile.displayName() + " en " + waypointLabel(b.currentWaypointId) + ".";
		a.addMemory(summary);
		b.addMemory(summaryB);
		a.bumpRelation(b.profile.id(), 1);
		b.bumpRelation(a.profile.id(), 1);

		this.activeConversations.add(new ActiveConversation(a.profile.id(), b.profile.id(), chosen, summary, this.tickNow));
	}

	private void tickConversations(ServerLevel level) {
		if (this.activeConversations.isEmpty()) {
			return;
		}
		List<ActiveConversation> finished = new ArrayList<>();
		for (ActiveConversation conv : this.activeConversations) {
			if (this.tickNow < conv.nextTurnTick) {
				continue;
			}
			CitizenRuntime a = this.citizens.get(conv.aId);
			CitizenRuntime b = this.citizens.get(conv.bId);
			if (a == null || b == null || conv.turnIndex >= conv.lines.size()) {
				finished.add(conv);
				continue;
			}
			CitizenRuntime speaker = (conv.turnIndex % 2 == 0) ? a : b;
			CitizenRuntime listener = (speaker == a) ? b : a;
			if (speaker.entity != null && listener.entity != null) {
				speaker.entity.getLookControl().setLookAt(listener.entity, 30.0f, 30.0f);
				listener.entity.getLookControl().setLookAt(speaker.entity, 30.0f, 30.0f);
				level.sendParticles(ParticleTypes.HAPPY_VILLAGER,
					(speaker.entity.getX() + listener.entity.getX()) * 0.5,
					speaker.entity.getY() + 1.8,
					(speaker.entity.getZ() + listener.entity.getZ()) * 0.5,
					3, 0.25, 0.2, 0.25, 0.0);
			}
			String line = conv.lines.get(conv.turnIndex);
			speakCitizen(level, speaker, line, 68, true);
			conv.turnIndex++;
			conv.nextTurnTick = this.tickNow + 70L; // 3.5s por turno
		}

		for (ActiveConversation conv : finished) {
			this.activeConversations.remove(conv);
			CitizenRuntime a = this.citizens.get(conv.aId);
			CitizenRuntime b = this.citizens.get(conv.bId);
			if (a != null && "TALKING".equals(a.state)) {
				a.talkingPartnerCitizen = null;
				resumeRoutine(a);
			}
			if (b != null && "TALKING".equals(b.state)) {
				b.talkingPartnerCitizen = null;
				resumeRoutine(b);
			}
		}
	}

	private void tickTownMeeting(ServerLevel level) {
		Waypoint plaza = WAYPOINTS.get("PLAZA_FUENTE");
		if (plaza == null) {
			this.townMeeting.active = false;
			return;
		}
		if (this.townMeeting.phase == 0) {
			int arrived = 0;
			for (CitizenRuntime rt : this.citizens.values()) {
				if (rt.entity != null && rt.entity.position().distanceToSqr(plaza.center()) <= 36.0) {
					arrived++;
				}
			}
			boolean timeout = (this.tickNow - this.townMeeting.startedTick) >= 20L * 28L;
			if (arrived >= 5 || timeout) {
				if (timeout) {
					int idx = 0;
					for (CitizenRuntime rt : this.citizens.values()) {
						if (rt.entity != null && rt.entity.position().distanceToSqr(plaza.center()) > 42.0) {
							double angle = (2.0 * Math.PI * idx) / Math.max(1, this.citizens.size());
							rt.entity.snapTo(plaza.x() + 0.5 + Math.cos(angle) * 3.1, plaza.y(), plaza.z() + 0.5 + Math.sin(angle) * 3.1, 0f, 0f);
							rt.entity.getNavigation().stop();
						}
						idx++;
					}
				}
				this.townMeeting.phase = 1;
				this.townMeeting.speechStep = 0;
				this.townMeeting.nextSpeechTick = this.tickNow;
			}
			return;
		}

		if (this.tickNow < this.townMeeting.nextSpeechTick) {
			return;
		}

		List<String[]> agenda = List.of(
			new String[]{"aurelio", "Gracias por acudir a la Plaza Mayor. ¿Cómo marcha el trabajo en cada barrio?"},
			new String[]{"mateo", "Los siete barcos están amarrados y la Lonja tiene pescado fresco para toda la semana."},
			new String[]{"elena", "El horno de la Plazuela no para: ya abastezco a Marta en la Taberna y a la Lonja."},
			new String[]{"lucas", "La lámpara del Faro y la Baliza del Espigón lucen nítidas incluso con bruma."},
			new String[]{"sofia", "Los dos parques costeros están floridos y los vecinos pasean por el mirador del mar."},
			new String[]{"tomas", "Anoto este gran día en la crónica de Villa Costera. ¡Que siga la buena vecindad!"},
			new String[]{"aurelio", "Asamblea cerrada con éxito. Volvamos a nuestras tareas y saludemos a los visitantes."}
		);

		if (this.townMeeting.speechStep < agenda.size()) {
			String[] item = agenda.get(this.townMeeting.speechStep);
			CitizenRuntime speaker = this.citizens.get(item[0]);
			if (speaker != null) {
				speakCitizen(level, speaker, item[1], 80, false);
				level.sendParticles(ParticleTypes.HAPPY_VILLAGER, plaza.x() + 0.5, plaza.y() + 1.8, plaza.z() + 0.5, 6, 1.5, 0.4, 1.5, 0.0);
			}
			this.townMeeting.speechStep++;
			this.townMeeting.nextSpeechTick = this.tickNow + 85L;
			return;
		}

		level.playSound(null, new BlockPos(plaza.x(), plaza.y(), plaza.z()), SoundEvents.EXPERIENCE_ORB_PICKUP, SoundSource.NEUTRAL, 0.9f, 1.15f);
		this.townMeeting.active = false;
		for (CitizenRuntime rt : this.citizens.values()) {
			rt.overrideExactPos = null;
			rt.addMemory("Participó en la Asamblea de la Plaza Mayor con toda la villa.");
			resumeRoutine(rt);
		}
	}

	// =========================================================================
	// INTERACCIÓN CON EL JUGADOR (PROXIMIDAD, LT, CHAT NATURAL Y IA GENERATIVA)
	// =========================================================================

	private void tickPlayerProximity(ServerLevel level) {
		for (ServerPlayer player : level.players()) {
			for (CitizenRuntime rt : this.citizens.values()) {
				if (rt.entity == null || !rt.entity.isAlive() || !"WORKING".equals(rt.state)) {
					continue;
				}
				if (rt.entity.distanceToSqr(player) <= 17.64 && (this.tickNow - rt.lastPlayerGreetTick) >= 20L * 45L) { // 4.2b
					rt.lastPlayerGreetTick = this.tickNow;
					rt.entity.getLookControl().setLookAt(player, 30.0f, 30.0f);
					String greeting = "¡Hola, " + player.getName().getString() + "! Ahora mismo estoy en "
						+ waypointLabel(rt.currentWaypointId) + ".";
					speakCitizen(level, rt, greeting, 75, true);
					break; // Un saludo por segundo para no solapar
				}
			}
		}
	}

	public synchronized boolean onPlayerInteractCitizen(ServerPlayer player, Entity entity) {
		CitizenRuntime rt = findByEntity(entity);
		if (rt == null) {
			return false;
		}
		ServerLevel level = player.level();
		rt.entity.getLookControl().setLookAt(player, 30.0f, 30.0f);
		rt.entity.getNavigation().stop();

		String lastMem = rt.memories.peekFirst();
		String story = "Soy " + rt.profile.displayName() + " (" + rt.profile.roleTitle() + "). "
			+ currentTaskSummary(rt) + (lastMem != null ? " Último recuerdo: " + lastMem : "");
		speakCitizen(level, rt, story, 110, false);

		if ((this.tickNow - rt.lastGiftTick) >= 20L * 60L) {
			rt.lastGiftTick = this.tickNow;
			ItemStack gift = new ItemStack(rt.profile.giftItem(), 1);
			if (!player.getInventory().add(gift)) {
				player.spawnAtLocation(level, gift);
			}
			level.sendParticles(ParticleTypes.HEART, rt.entity.getX(), rt.entity.getY() + 1.9, rt.entity.getZ(), 4, 0.3, 0.2, 0.3, 0.0);
			level.playSound(null, rt.entity.blockPosition(), SoundEvents.VILLAGER_YES, SoundSource.NEUTRAL, 0.9f, 1.1f);
			player.sendSystemMessage(Component.literal("[" + rt.profile.displayName() + "] ")
				.withStyle(rt.profile.color(), ChatFormatting.BOLD)
				.append(Component.literal("Toma este obsequio del oficio (" + rt.profile.giftLabel() + ").").withStyle(ChatFormatting.YELLOW)));
			rt.addMemory("Regaló " + rt.profile.giftLabel() + " a " + player.getName().getString() + ".");
		}
		return true;
	}

	public synchronized boolean tryHandlePlayerChat(ServerPlayer player, String rawMessage) {
		if (!this.active || rawMessage == null) {
			return false;
		}
		String trimmed = rawMessage.trim();
		if (trimmed.isEmpty() || trimmed.startsWith("/")) {
			return false;
		}
		String norm = normalize(trimmed);

		// Si menciona explícitamente a Sparky o drones, dejar paso al orquestador Sparky
		if (norm.contains("sparky") || norm.contains("sparsky") || norm.contains("sparks") || norm.contains("chispa")
			|| norm.contains("dron") || norm.contains("terraform")) {
			return false;
		}

		// Comandos grupales de sociedad por chat natural
		if (containsAny(norm, "reunion en la plaza", "asamblea en la plaza", "convoca a los vecinos", "todos a la plaza")) {
			startTownHallMeeting(player.level(), player);
			return true;
		}
		if (containsAny(norm, "hora de mercado", "oleada de mercado", "todos a la lonja", "que empiece el mercado")) {
			startMarketWave(player.level(), player);
			return true;
		}

		CitizenRuntime target = resolveCitizenFromText(norm);
		if (target == null) {
			// Si no nombra a ningún vecino concreto pero está muy cerca de uno (<= 6.5b), responderá ese vecino
			CitizenRuntime near = findNearestCitizen(player.level(), player.position(), 6.5);
			if (near == null) {
				return false;
			}
			target = near;
		}

		handleDirectCitizenMessage(player, target, trimmed, norm);
		return true;
	}

	public synchronized void handleCommandTalk(ServerPlayer player, String citizenQuery, String message) {
		ensureStartedForAction(player.level());
		String normQuery = normalize(citizenQuery);
		CitizenRuntime target = resolveCitizenFromText(normQuery);
		if (target == null) {
			player.sendSystemMessage(Component.literal("[Villa Costera] ")
				.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)
				.append(Component.literal("Ciudadano no reconocido. Usa: mateo, elena, aurelio, marta, lucas, sofia o tomas.").withStyle(ChatFormatting.RED)));
			return;
		}
		handleDirectCitizenMessage(player, target, message, normalize(message));
	}

	private void handleDirectCitizenMessage(ServerPlayer player, CitizenRuntime target, String rawMsg, String normMsg) {
		ServerLevel level = player.level();
		if (target.entity != null) {
			target.entity.getLookControl().setLookAt(player, 30.0f, 30.0f);
		}

		// 1. Órdenes deterministas inmediatas por chat
		if (containsAny(normMsg, "ven conmigo", "sigueme", "acompana", "ven aqui")) {
			target.state = "FOLLOWING";
			target.stateTicks = 0L;
			target.talkingPartnerCitizen = null;
			target.addMemory("Acompañó a " + player.getName().getString() + " por el pueblo.");
			speakCitizen(level, target, "¡Voy contigo, " + player.getName().getString() + "! Enséñame hacia dónde caminamos.", 100, false);
			return;
		}
		if (containsAny(normMsg, "vuelve a tu rutina", "sigue trabajando", "a tu faena", "vuelve al trabajo")) {
			resumeRoutine(target);
			speakCitizen(level, target, "Entendido, retomo mi faena habitual ahora mismo.", 90, false);
			return;
		}
		String destWp = resolveWaypointFromText(normMsg);
		if (destWp != null && containsAny(normMsg, "ve a", "vete a", "acercate a", "dirigete a", "pasa por")) {
			target.overrideExactPos = null;
			routeCitizenTo(target, destWp, "WALKING", "Camino a " + waypointLabel(destWp));
			target.addMemory("Fue hacia " + waypointLabel(destWp) + " a petición de " + player.getName().getString() + ".");
			speakCitizen(level, target, "De acuerdo, me pongo en marcha hacia " + waypointLabel(destWp) + ".", 95, false);
			return;
		}

		// 2. Conversación abierta -> Puente IA generativa (/npc/chat) con fallback local inmediato
		JsonObject payload = buildNpcChatPayload(level, target, player.getName().getString(), rawMsg);
		String citizenId = target.profile.id();
		MinecraftServer server = level.getServer();
		this.brainClient.sendNpcChatAsync(payload).thenAccept(resp -> server.execute(() -> {
			synchronized (SparkyVillageSociety.this) {
				CitizenRuntime liveRt = this.citizens.get(citizenId);
				if (liveRt == null) {
					return;
				}
				String replyText = (resp.connected() && !resp.reply().isBlank())
					? resp.reply()
					: buildLocalNpcReply(liveRt, player.getName().getString(), normMsg);
				liveRt.addMemory("Conversó con " + player.getName().getString() + ": \"" + truncate(rawMsg, 36) + "\".");
				speakCitizen(level, liveRt, replyText, 120, false);

				if (!resp.moveTo().isBlank() && WAYPOINTS.containsKey(resp.moveTo())) {
					liveRt.overrideExactPos = null;
					routeCitizenTo(liveRt, resp.moveTo(), "WALKING", "Yendo a " + waypointLabel(resp.moveTo()));
				}
				if ("meeting".equalsIgnoreCase(resp.socialEvent())) {
					startTownHallMeeting(level, player);
				} else if ("market".equalsIgnoreCase(resp.socialEvent())) {
					startMarketWave(level, player);
				}
			}
		}));
	}

	private JsonObject buildNpcChatPayload(ServerLevel level, CitizenRuntime rt, String playerName, String message) {
		JsonObject payload = new JsonObject();
		payload.addProperty("citizen_id", rt.profile.id());
		payload.addProperty("citizen_name", rt.profile.displayName());
		payload.addProperty("role", rt.profile.roleTitle());
		payload.addProperty("persona", rt.profile.persona());
		payload.addProperty("current_task", currentTaskSummary(rt));
		payload.addProperty("location", waypointLabel(rt.currentWaypointId));
		payload.addProperty("produced_count", rt.producedCount);
		payload.addProperty("player", playerName);
		payload.addProperty("message", message);
		payload.addProperty("speak", false);

		JsonArray memArr = new JsonArray();
		for (String m : rt.memories) {
			memArr.add(m);
		}
		payload.add("memories", memArr);

		JsonArray nearArr = new JsonArray();
		if (rt.entity != null) {
			for (CitizenRuntime other : this.citizens.values()) {
				if (other != rt && other.entity != null && other.entity.distanceToSqr(rt.entity) <= 144.0) {
					nearArr.add(other.profile.displayName() + " (" + other.profile.roleTitle() + ")");
				}
			}
		}
		payload.add("nearby_citizens", nearArr);
		return payload;
	}

	private String buildLocalNpcReply(CitizenRuntime rt, String playerName, String normMsg) {
		String lastMem = rt.memories.peekFirst();
		if (containsAny(normMsg, "como estas", "que tal", "como va")) {
			return "¡Muy bien, " + playerName + "! Estoy en " + waypointLabel(rt.currentWaypointId)
				+ " y ya completé " + rt.producedCount + " faenas hoy.";
		}
		if (containsAny(normMsg, "que haces", "en que andas", "cual es tu trabajo", "tarea")) {
			return currentTaskSummary(rt) + " en " + waypointLabel(rt.currentWaypointId) + ".";
		}
		if (containsAny(normMsg, "recuerdas", "vecinos", "pueblo", "noticias", "novedad")) {
			return lastMem != null
				? "Lo último que recuerdo en la villa: " + lastMem
				: "Hoy reina la calma entre el Puerto, la Plaza Mayor y los parques costeros.";
		}
		return "Saludos desde " + waypointLabel(rt.currentWaypointId) + ", " + playerName + ". " + currentTaskSummary(rt) + ".";
	}

	// =========================================================================
	// ESTADO Y CONTROL MCP (/mcp/society/state y /mcp/society/action)
	// =========================================================================

	public synchronized void sendStatusSummary(ServerPlayer player) {
		player.sendSystemMessage(Component.literal("=== Sociedad Viva de Villa Costera (" + (this.active ? "ACTIVA" : "PAUSADA") + ") ===")
			.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD));
		for (CitizenRuntime rt : this.citizens.values()) {
			String posStr = rt.entity != null
				? String.format(Locale.ROOT, "(%.0f, %.0f, %.0f)", rt.entity.getX(), rt.entity.getY(), rt.entity.getZ())
				: "(sin entidad)";
			MutableComponent line = Component.literal(" • " + rt.profile.displayName() + " [" + rt.profile.roleTitle() + "]: ")
				.withStyle(rt.profile.color(), ChatFormatting.BOLD)
				.append(Component.literal(rt.state + " | " + currentTaskSummary(rt) + " | " + waypointLabel(rt.currentWaypointId)
					+ " " + posStr + " | faenas=" + rt.producedCount).withStyle(ChatFormatting.GRAY));
			player.sendSystemMessage(line);
		}
		if (this.citizens.isEmpty()) {
			player.sendSystemMessage(Component.literal("Usa /villa iniciar para despertar a los 7 ciudadanos.").withStyle(ChatFormatting.YELLOW));
		}
	}

	public synchronized JsonObject buildStateJson() {
		JsonObject out = new JsonObject();
		out.addProperty("ok", true);
		out.addProperty("active", this.active);
		out.addProperty("town_meeting_active", this.townMeeting.active);
		out.addProperty("chat_mirror", this.chatMirror);
		out.addProperty("citizen_count", this.citizens.size());

		JsonArray list = new JsonArray();
		for (CitizenRuntime rt : this.citizens.values()) {
			JsonObject c = new JsonObject();
			c.addProperty("id", rt.profile.id());
			c.addProperty("name", rt.profile.displayName());
			c.addProperty("role", rt.profile.roleTitle());
			c.addProperty("state", rt.state);
			c.addProperty("task", currentTaskSummary(rt));
			c.addProperty("waypoint", rt.currentWaypointId);
			c.addProperty("target_waypoint", rt.targetWaypointId);
			c.addProperty("produced_count", rt.producedCount);
			if (rt.entity != null) {
				c.addProperty("x", Math.round(rt.entity.getX() * 100.0) / 100.0);
				c.addProperty("y", Math.round(rt.entity.getY() * 100.0) / 100.0);
				c.addProperty("z", Math.round(rt.entity.getZ() * 100.0) / 100.0);
			}
			JsonArray mem = new JsonArray();
			for (String m : rt.memories) {
				mem.add(m);
			}
			c.add("memories", mem);
			JsonObject rel = new JsonObject();
			for (Map.Entry<String, Integer> e : rt.relationships.entrySet()) {
				rel.addProperty(e.getKey(), e.getValue());
			}
			c.add("relationships", rel);
			list.add(c);
		}
		out.add("citizens", list);
		return out;
	}

	public synchronized JsonObject handleExternalAction(ServerLevel level, ServerPlayer player, JsonObject body) {
		String action = body.has("action") ? body.get("action").getAsString().trim().toLowerCase(Locale.ROOT) : "";
		String citizenId = body.has("citizen") ? body.get("citizen").getAsString().trim() : "";
		String message = body.has("message") ? body.get("message").getAsString().trim() : "";
		String wp = body.has("waypoint") ? body.get("waypoint").getAsString().trim().toUpperCase(Locale.ROOT) : "";
		boolean enabled = !body.has("enabled") || body.get("enabled").getAsBoolean();

		JsonObject out = new JsonObject();
		switch (action) {
			case "start", "iniciar" -> {
				if (player != null) {
					start(player, false);
				} else {
					ensureStartedForAction(level);
				}
				out.addProperty("ok", true);
				out.addProperty("action", "start");
			}
			case "reset", "reiniciar" -> {
				if (player != null) {
					start(player, true);
				} else {
					discardTaggedEntities(level);
					this.citizens.clear();
					rebindOrSpawnAll(level, true);
					this.active = true;
				}
				out.addProperty("ok", true);
				out.addProperty("action", "reset");
			}
			case "stop", "parar" -> {
				stop(level, player);
				out.addProperty("ok", true);
				out.addProperty("action", "stop");
			}
			case "meeting", "reunion" -> {
				startTownHallMeeting(level, player);
				out.addProperty("ok", true);
				out.addProperty("action", "meeting");
			}
			case "market", "mercado" -> {
				startMarketWave(level, player);
				out.addProperty("ok", true);
				out.addProperty("action", "market");
			}
			case "chat_mirror" -> {
				this.chatMirror = enabled;
				out.addProperty("ok", true);
				out.addProperty("chat_mirror", this.chatMirror);
			}
			case "talk", "hablar" -> {
				ensureStartedForAction(level);
				CitizenRuntime rt = resolveCitizenFromText(normalize(citizenId));
				if (rt == null || player == null) {
					out.addProperty("error", "Ciudadano o jugador no encontrado para hablar.");
					return out;
				}
				handleDirectCitizenMessage(player, rt, message, normalize(message));
				out.addProperty("ok", true);
				out.addProperty("citizen", rt.profile.id());
			}
			case "move", "mover" -> {
				ensureStartedForAction(level);
				CitizenRuntime rt = resolveCitizenFromText(normalize(citizenId));
				if (rt == null || !WAYPOINTS.containsKey(wp)) {
					out.addProperty("error", "Indica un ciudadano válido y un waypoint válido.");
					return out;
				}
				rt.overrideExactPos = null;
				routeCitizenTo(rt, wp, "WALKING", "Camino a " + waypointLabel(wp));
				out.addProperty("ok", true);
				out.addProperty("citizen", rt.profile.id());
				out.addProperty("waypoint", wp);
			}
			default -> out.addProperty("error", "Acción de sociedad no reconocida: " + action);
		}
		return out;
	}

	// =========================================================================
	// SPAWN, RE-VINCULACIÓN Y BOCADILLOS 3D (DISPLAY.TEXTDISPLAY)
	// =========================================================================

	private void ensureStartedForAction(ServerLevel level) {
		if (!this.active || this.citizens.isEmpty()) {
			cleanupUnnamedVanillaVillagers(level);
			discardBubbles(level);
			rebindOrSpawnAll(level, false);
			this.active = true;
			this.autoJoinChecked = true;
		}
	}

	private void rebindOrSpawnAll(ServerLevel level, boolean forceFresh) {
		for (CitizenProfile profile : PROFILES) {
			CitizenRuntime rt = this.citizens.computeIfAbsent(profile.id(), id -> new CitizenRuntime(profile));
			rebindOrSpawnCitizen(level, rt, forceFresh);
			rt.bubble = spawnOrReplaceBubble(level, rt);
			if (rt.memories.isEmpty()) {
				rt.addMemory("Comenzó la jornada en " + waypointLabel(rt.currentWaypointId) + ".");
			}
		}
	}

	private void rebindOrSpawnCitizen(ServerLevel level, CitizenRuntime rt, boolean forceFresh) {
		CitizenProfile p = rt.profile;
		String idTag = ID_TAG_PREFIX + p.id();
		Villager found = null;
		if (!forceFresh) {
			List<Villager> matches = level.getEntitiesOfClass(
				Villager.class,
				VILLA_BOUNDS,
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
				return;
			}
			Waypoint home = WAYPOINTS.get(p.routine().get(0).waypointId());
			Vec3 pos = home != null ? home.center() : new Vec3(181.5, 76.0, -110.5);
			found.snapTo(pos.x, pos.y, pos.z, 0.0f, 0.0f);
			level.addFreshEntity(found);
		}

		configureCitizenEntity(level, found, p, idTag);
		rt.entity = found;
		rt.lastProgressPos = found.position();
		rt.lastProgressTick = this.tickNow;
		rt.lastMoveIssuedTick = this.tickNow;
		if (rt.state.equals("IDLE")) {
			startWorkingAtCurrentStop(rt);
		}
	}

	private static void configureCitizenEntity(ServerLevel level, Villager v, CitizenProfile p, String idTag) {
		RegistryAccess access = level.registryAccess();
		HolderLookup.Provider provider = access;
		VillagerData data = v.getVillagerData()
			.withType(provider, p.biomeType())
			.withProfession(provider, p.profession())
			.withLevel(2);
		v.setVillagerData(data);
		v.setVillagerDataFinalized(true);
		v.setVillagerXp(10);
		v.setPermanentlyInvulnerable(true);
		v.setPersistenceRequired();
		v.setCustomName(Component.literal(p.displayName() + " ")
			.withStyle(p.color(), ChatFormatting.BOLD)
			.append(Component.literal("[" + p.roleTitle() + "]").withStyle(ChatFormatting.GRAY)));
		v.setCustomNameVisible(true);
		v.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(p.workItem()));
		v.addTag(CITIZEN_TAG);
		v.addTag(idTag);

		// Desactivar Brain vanilla para evitar que huyan o cambien de empleo solos
		v.getBrain().stopAll(level, v);
		v.getBrain().removeAllBehaviors();
		v.getBrain().clearMemories();

		AttributeInstance followRange = v.getAttribute(Attributes.FOLLOW_RANGE);
		if (followRange != null) {
			followRange.setBaseValue(96.0);
		}
	}

	private Display.TextDisplay spawnOrReplaceBubble(ServerLevel level, CitizenRuntime rt) {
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
		display.addTag(BUBBLE_TAG);
		display.addTag(BUBBLE_TAG + "_" + rt.profile.id());
		display.setNoGravity(true);
		display.setPermanentlyInvulnerable(true);
		display.setBillboardConstraints(Display.BillboardConstraints.CENTER);
		display.setLineWidth(205);
		display.setFlags(Display.TextDisplay.FLAG_SHADOW);
		display.setBackgroundColor(BUBBLE_COLOR_IDLE);
		display.setText(formatBubbleComponent(rt));
		display.snapTo(rt.entity.getX(), rt.entity.getY() + 2.38, rt.entity.getZ(), 0.0f, 0.0f);
		level.addFreshEntity(display);
		return display;
	}

	private void updateBubblePositionAndText(ServerLevel level, CitizenRuntime rt) {
		if (rt.entity == null || !rt.entity.isAlive() || rt.bubble == null || rt.bubble.isRemoved()) {
			return;
		}
		rt.bubble.setPos(rt.entity.getX(), rt.entity.getY() + 2.38, rt.entity.getZ());
		boolean speaking = !rt.speechText.isEmpty() && this.tickNow < rt.bubbleUntilTick;
		if (!speaking && !rt.speechText.isEmpty()) {
			rt.speechText = "";
			rt.speechColor = BUBBLE_COLOR_IDLE;
		}
		rt.bubble.setBackgroundColor(speaking ? BUBBLE_COLOR_SPEAK : BUBBLE_COLOR_IDLE);
		rt.bubble.setText(formatBubbleComponent(rt));
	}

	private Component formatBubbleComponent(CitizenRuntime rt) {
		boolean speaking = !rt.speechText.isEmpty() && this.tickNow < rt.bubbleUntilTick;
		if (speaking) {
			return Component.literal("💬 " + wrapText(rt.speechText, 30)).withStyle(ChatFormatting.WHITE);
		}
		String label = currentTaskSummary(rt);
		String icon = switch (rt.state) {
			case "WORKING" -> "⚙ ";
			case "MEETING" -> "🔔 ";
			case "FOLLOWING" -> "🧭 ";
			case "TALKING" -> "💬 ";
			default -> "🚶 ";
		};
		return Component.literal(icon + label).withStyle(ChatFormatting.AQUA);
	}

	private void speakCitizen(ServerLevel level, CitizenRuntime rt, String text, int durationTicks, boolean ambientOnly) {
		if (rt == null || text == null || text.isBlank()) {
			return;
		}
		rt.speechText = text.trim();
		rt.bubbleUntilTick = this.tickNow + durationTicks;
		rt.speechColor = BUBBLE_COLOR_SPEAK;
		if (rt.bubble != null && !rt.bubble.isRemoved()) {
			rt.bubble.setBackgroundColor(BUBBLE_COLOR_SPEAK);
			rt.bubble.setText(formatBubbleComponent(rt));
		}
		if (rt.entity != null) {
			SoundEvent snd = ambientOnly ? SoundEvents.VILLAGER_AMBIENT : SoundEvents.VILLAGER_YES;
			level.playSound(null, rt.entity.blockPosition(), snd, SoundSource.NEUTRAL, 0.65f, 1.0f);
		}
		if (this.chatMirror) {
			MutableComponent msg = Component.literal("[" + rt.profile.displayName() + "] ")
				.withStyle(rt.profile.color(), ChatFormatting.BOLD)
				.append(Component.literal(text.trim()).withStyle(ChatFormatting.WHITE));
			for (ServerPlayer player : level.players()) {
				if (!ambientOnly || rt.entity == null || rt.entity.distanceToSqr(player) <= 1024.0) {
					player.sendSystemMessage(msg);
				}
			}
		}
	}

	private void cleanupUnnamedVanillaVillagers(ServerLevel level) {
		List<Villager> list = level.getEntitiesOfClass(
			Villager.class,
			VILLA_BOUNDS,
			v -> !v.hasCustomName() && !v.entityTags().contains(CITIZEN_TAG)
		);
		for (Villager v : list) {
			v.discard();
		}
	}

	private void discardTaggedEntities(ServerLevel level) {
		List<Villager> tagged = level.getEntitiesOfClass(
			Villager.class,
			VILLA_BOUNDS,
			v -> v.entityTags().contains(CITIZEN_TAG)
		);
		for (Villager v : tagged) {
			v.discard();
		}
		discardBubbles(level);
	}

	private void discardBubbles(ServerLevel level) {
		List<Display.TextDisplay> bubbles = level.getEntitiesOfClass(
			Display.TextDisplay.class,
			VILLA_BOUNDS,
			d -> d.entityTags().contains(BUBBLE_TAG)
		);
		for (Display.TextDisplay b : bubbles) {
			b.discard();
		}
	}

	// =========================================================================
	// NAVEGACIÓN BFS SOBRE EL GRAFO PEATONAL DE VILLA COSTERA
	// =========================================================================

	private void routeCitizenTo(CitizenRuntime rt, String targetId, String newState, String taskLabel) {
		if (!WAYPOINTS.containsKey(targetId)) {
			return;
		}
		rt.targetWaypointId = targetId;
		rt.state = newState;
		rt.stateTicks = 0L;
		rt.pathQueue.clear();
		String startId = nearestWaypointId(rt.entity != null ? rt.entity.position() : WAYPOINTS.get(rt.currentWaypointId).center());
		List<String> route = findShortestPath(startId, targetId);
		if (route.size() > 1) {
			for (int i = 1; i < route.size(); i++) {
				rt.pathQueue.addLast(route.get(i));
			}
		} else {
			rt.pathQueue.addLast(targetId);
		}
		Vec3 first = resolveNextTargetVec(rt);
		if (first != null && rt.entity != null) {
			issueMoveTo(rt, first);
		}
	}

	private void resumeRoutine(CitizenRuntime rt) {
		rt.overrideExactPos = null;
		rt.overrideWaypointId = null;
		RoutineStop stop = currentStop(rt);
		routeCitizenTo(rt, stop.waypointId(), "WALKING", stop.taskText());
	}

	private Vec3 resolveNextTargetVec(CitizenRuntime rt) {
		if (!rt.pathQueue.isEmpty()) {
			if (rt.pathQueue.size() == 1 && "MEETING".equals(rt.state) && rt.overrideExactPos != null) {
				return rt.overrideExactPos;
			}
			Waypoint wp = WAYPOINTS.get(rt.pathQueue.peekFirst());
			return wp != null ? wp.center() : null;
		}
		if ("MEETING".equals(rt.state) && rt.overrideExactPos != null) {
			return rt.overrideExactPos;
		}
		Waypoint wp = WAYPOINTS.get(rt.targetWaypointId);
		return wp != null ? wp.center() : null;
	}

	private void issueMoveTo(CitizenRuntime rt, Vec3 dest) {
		if (rt.entity == null) {
			return;
		}
		rt.entity.getNavigation().moveTo(dest.x, dest.y, dest.z, MOVE_SPEED);
		rt.lastMoveIssuedTick = this.tickNow;
	}

	private static List<String> findShortestPath(String fromId, String toId) {
		if (fromId.equals(toId)) {
			return List.of(fromId);
		}
		Deque<String> queue = new ArrayDeque<>();
		Map<String, String> parent = new HashMap<>();
		queue.add(fromId);
		parent.put(fromId, "");
		while (!queue.isEmpty()) {
			String cur = queue.pollFirst();
			for (String nxt : GRAPH.getOrDefault(cur, List.of())) {
				if (parent.containsKey(nxt)) {
					continue;
				}
				parent.put(nxt, cur);
				if (nxt.equals(toId)) {
					List<String> path = new ArrayList<>();
					String step = toId;
					while (!step.isEmpty()) {
						path.add(step);
						step = parent.getOrDefault(step, "");
					}
					Collections.reverse(path);
					return path;
				}
				queue.addLast(nxt);
			}
		}
		return List.of(toId);
	}

	private static String nearestWaypointId(Vec3 pos) {
		String bestId = "PLAZA_FUENTE";
		double bestDist = Double.MAX_VALUE;
		for (Waypoint wp : WAYPOINTS.values()) {
			double d = wp.center().distanceToSqr(pos);
			if (d < bestDist) {
				bestDist = d;
				bestId = wp.id();
			}
		}
		return bestId;
	}

	// =========================================================================
	// HELPERS DE BÚSQUEDA Y DATOS ESTÁTICOS DE LA VILLA
	// =========================================================================

	private RoutineStop currentStop(CitizenRuntime rt) {
		List<RoutineStop> list = rt.profile.routine();
		return list.get(Math.floorMod(rt.routineIndex, list.size()));
	}

	private String currentTaskSummary(CitizenRuntime rt) {
		if ("FOLLOWING".equals(rt.state)) {
			return "Acompañando al jugador";
		}
		if ("MEETING".equals(rt.state)) {
			return "Asamblea en Plaza Mayor";
		}
		if ("TALKING".equals(rt.state)) {
			return "Conversando en " + waypointLabel(rt.currentWaypointId);
		}
		RoutineStop stop = currentStop(rt);
		if ("WALKING".equals(rt.state)) {
			return "Camino a " + waypointLabel(rt.targetWaypointId);
		}
		return stop.taskText();
	}

	private CitizenRuntime findByEntity(Entity entity) {
		for (CitizenRuntime rt : this.citizens.values()) {
			if (rt.entity != null && rt.entity.getUUID().equals(entity.getUUID())) {
				return rt;
			}
		}
		return null;
	}

	private CitizenRuntime findNearestCitizen(ServerLevel level, Vec3 pos, double maxDist) {
		CitizenRuntime best = null;
		double bestSq = maxDist * maxDist;
		for (CitizenRuntime rt : this.citizens.values()) {
			if (rt.entity != null && rt.entity.isAlive() && rt.entity.level() == level) {
				double d = rt.entity.position().distanceToSqr(pos);
				if (d <= bestSq) {
					bestSq = d;
					best = rt;
				}
			}
		}
		return best;
	}

	private static ServerPlayer findNearestPlayer(ServerLevel level, Vec3 pos, double maxDist) {
		ServerPlayer best = null;
		double bestSq = maxDist * maxDist;
		for (ServerPlayer p : level.players()) {
			double d = p.position().distanceToSqr(pos);
			if (d <= bestSq) {
				bestSq = d;
				best = p;
			}
		}
		return best;
	}

	private CitizenRuntime resolveCitizenFromText(String normText) {
		for (CitizenRuntime rt : this.citizens.values()) {
			for (String alias : rt.profile.aliases()) {
				if (normText.contains(alias)) {
					return rt;
				}
			}
		}
		return null;
	}

	private static String resolveWaypointFromText(String normText) {
		if (containsAny(normText, "plaza", "fuente", "ayuntamiento")) {
			return normText.contains("ayuntamiento") ? "AYUNTAMIENTO" : "PLAZA_FUENTE";
		}
		if (containsAny(normText, "iglesia", "altar", "parroquia")) {
			return "IGLESIA";
		}
		if (containsAny(normText, "lonja", "mercado")) {
			return "LONJA";
		}
		if (containsAny(normText, "taberna", "ancla")) {
			return "TABERNA";
		}
		if (containsAny(normText, "panaderia", "horno")) {
			return "PANADERIA";
		}
		if (containsAny(normText, "puerto", "muelle", "barco")) {
			return "MUELLE";
		}
		if (containsAny(normText, "pantalan")) {
			return "PANTALAN";
		}
		if (containsAny(normText, "faro", "pozo")) {
			return "PARQUE_FARO_POZO";
		}
		if (containsAny(normText, "espigon", "pergola", "baliza")) {
			return "PARQUE_ESPIGON";
		}
		if (containsAny(normText, "brisa")) {
			return "PLAZUELA_BRISA";
		}
		return null;
	}

	private static String waypointLabel(String id) {
		Waypoint wp = WAYPOINTS.get(id);
		return wp != null ? wp.label() : id;
	}

	private static String sortedPairKey(String a, String b) {
		return a.compareTo(b) <= 0 ? (a + ":" + b) : (b + ":" + a);
	}

	private static void sendSocietyInfo(ServerPlayer player, String message) {
		player.sendSystemMessage(Component.literal("[Villa Costera] ")
			.withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)
			.append(Component.literal(message).withStyle(ChatFormatting.GREEN)));
	}

	private static String truncate(String s, int max) {
		return s.length() <= max ? s : s.substring(0, max - 1) + "…";
	}

	private static String wrapText(String text, int lineLimit) {
		String[] words = text.split("\\s+");
		StringBuilder sb = new StringBuilder();
		int col = 0;
		for (String w : words) {
			if (col > 0 && col + 1 + w.length() > lineLimit) {
				sb.append('\n');
				col = 0;
			} else if (col > 0) {
				sb.append(' ');
				col++;
			}
			sb.append(w);
			col += w.length();
		}
		return sb.toString();
	}

	private static boolean containsAny(String text, String... keys) {
		for (String k : keys) {
			if (text.contains(k)) {
				return true;
			}
		}
		return false;
	}

	private static String normalize(String input) {
		String decomposed = Normalizer.normalize(input, Normalizer.Form.NFD);
		String stripped = decomposed.replaceAll("\\p{InCombiningDiacriticalMarks}+", "");
		return stripped.toLowerCase(Locale.ROOT).trim();
	}

	private static void addWp(String id, String label, int x, int y, int z) {
		WAYPOINTS.put(id, new Waypoint(id, label, x, y, z));
	}

	private static void link(String a, String b) {
		GRAPH.computeIfAbsent(a, k -> new ArrayList<>()).add(b);
		GRAPH.computeIfAbsent(b, k -> new ArrayList<>()).add(a);
	}

	private static void initGraph() {
		addWp("PANTALAN", "Pantalán Pesquero", 179, 65, -80);
		addWp("MUELLE", "Muelle Principal", 188, 65, -77);
		addWp("CAPITANIA", "Capitanía del Puerto", 199, 65, -88);
		addWp("PASEO_MARITIMO", "Paseo Marítimo", 182, 65, -86);
		addWp("PASEO_TABERNA", "Frente a la Taberna", 169, 65, -85);
		addWp("TABERNA", "Taberna El Ancla Dorada", 169, 65, -89);
		addWp("CALA_SUR", "Cala del Puerto", 161, 65, -86);
		addWp("CALA_CENTRO", "Avenida de la Cala", 161, 67, -90);
		addWp("PARQUE_FARO_POZO", "Parque del Faro", 156, 65, -90);
		addWp("PLAZUELA_BRISA", "Plazuela de la Brisa", 166, 69, -95);
		addWp("CASA_MARINERA", "Casa Marinera Azul", 155, 70, -100);
		addWp("RAMPA_OESTE", "Rampa Oeste", 161, 72, -102);
		addWp("ESCALINATA_SUR", "Escalinata de la Plaza", 181, 69, -95);
		addWp("ESCALINATA_ARCO", "Arco Mirador", 181, 73, -103);
		addWp("PLAZA_MIRADOR", "Mirador de la Plaza", 181, 76, -106);
		addWp("PLAZA_FUENTE", "Fuente de la Plaza Mayor", 181, 76, -110);
		addWp("IGLESIA", "Iglesia Santa María del Mar", 166, 76, -116);
		addWp("AYUNTAMIENTO", "Ayuntamiento Costero", 181, 76, -122);
		addWp("LONJA", "Lonja Porticada", 196, 76, -116);
		addWp("RAMPA_ESTE", "Rampa Este", 201, 72, -102);
		addWp("PLAZUELA_HORNO", "Plazuela del Horno", 195, 69, -94);
		addWp("PANADERIA", "Panadería El Horno", 192, 69, -98);
		addWp("CASA_TORREON", "Casa Torreón Terracota", 205, 70, -100);
		addWp("PARQUE_ESPIGON", "Parque Mirador del Espigón", 210, 67, -87);
		addWp("CAMINO_BALIZA", "Camino de la Baliza", 207, 68, -80);

		link("PANTALAN", "PASEO_MARITIMO");
		link("MUELLE", "PASEO_MARITIMO");
		link("PASEO_MARITIMO", "CAPITANIA");
		link("PASEO_MARITIMO", "ESCALINATA_SUR");
		link("PASEO_MARITIMO", "PASEO_TABERNA");
		link("PASEO_MARITIMO", "PLAZUELA_HORNO");
		link("PASEO_TABERNA", "TABERNA");
		link("PASEO_TABERNA", "CALA_SUR");
		link("CALA_SUR", "CALA_CENTRO");
		link("CALA_SUR", "PARQUE_FARO_POZO");
		link("CALA_CENTRO", "PARQUE_FARO_POZO");
		link("CALA_CENTRO", "PLAZUELA_BRISA");
		link("PLAZUELA_BRISA", "CASA_MARINERA");
		link("PLAZUELA_BRISA", "RAMPA_OESTE");
		link("RAMPA_OESTE", "PLAZA_MIRADOR");
		link("RAMPA_OESTE", "IGLESIA");
		link("ESCALINATA_SUR", "ESCALINATA_ARCO");
		link("ESCALINATA_ARCO", "PLAZA_MIRADOR");
		link("PLAZA_MIRADOR", "PLAZA_FUENTE");
		link("PLAZA_MIRADOR", "RAMPA_ESTE");
		link("PLAZA_FUENTE", "IGLESIA");
		link("PLAZA_FUENTE", "AYUNTAMIENTO");
		link("PLAZA_FUENTE", "LONJA");
		link("IGLESIA", "AYUNTAMIENTO");
		link("AYUNTAMIENTO", "LONJA");
		link("LONJA", "RAMPA_ESTE");
		link("RAMPA_ESTE", "PLAZUELA_HORNO");
		link("PLAZUELA_HORNO", "PANADERIA");
		link("PLAZUELA_HORNO", "CASA_TORREON");
		link("PLAZUELA_HORNO", "PARQUE_ESPIGON");
		link("CASA_TORREON", "PARQUE_ESPIGON");
		link("PARQUE_ESPIGON", "CAMINO_BALIZA");
	}

	private static void initProfiles() {
		PROFILES.add(new CitizenProfile(
			"mateo",
			"Capitán Mateo",
			"Pescador",
			ChatFormatting.AQUA,
			VillagerProfession.FISHERMAN,
			VillagerType.PLAINS,
			Items.FISHING_ROD,
			Items.COOKED_COD,
			"bacalao asado del puerto",
			"Viejo lobo de mar amable y práctico; conoce los siete barcos del puerto por su nombre y abastece a la Taberna.",
			List.of("mateo", "capitan", "pescador"),
			List.of(
				new RoutineStop("PANTALAN", "Pescando en el Pantalán", "🎣", 220, "fish"),
				new RoutineStop("MUELLE", "Revisando amarras del Mercante", "⚓", 180, "fish"),
				new RoutineStop("TABERNA", "Entregando pescado fresco a Marta", "🐟", 140, "deliver"),
				new RoutineStop("LONJA", "Vendiendo capturas en la Lonja", "🪙", 180, "market"),
				new RoutineStop("PASEO_MARITIMO", "Patrullando el Paseo Marítimo", "🌊", 140, "walk")
			)
		));

		PROFILES.add(new CitizenProfile(
			"elena",
			"Elena",
			"Panadera",
			ChatFormatting.GOLD,
			VillagerProfession.FARMER,
			VillagerType.SAVANNA,
			Items.BREAD,
			Items.BREAD,
			"hogaza caliente de masa madre",
			"Madrugadora, cálida y muy sociable; dirige la Panadería El Horno y distribuye pan por toda la villa.",
			List.of("elena", "panadera", "horno"),
			List.of(
				new RoutineStop("PANADERIA", "Horneando hogazas en El Horno", "🥖", 240, "bake"),
				new RoutineStop("PLAZUELA_HORNO", "Atendiendo el mostrador exterior", "🔥", 160, "bake"),
				new RoutineStop("LONJA", "Surtiendo pan a la Lonja Porticada", "🧺", 180, "deliver"),
				new RoutineStop("TABERNA", "Llevando pan crujiente a la Taberna", "🍞", 140, "market"),
				new RoutineStop("PLAZA_FUENTE", "Descansando junto a la Fuente", "⛲", 130, "walk")
			)
		));

		PROFILES.add(new CitizenProfile(
			"aurelio",
			"Don Aurelio",
			"Alcalde",
			ChatFormatting.YELLOW,
			VillagerProfession.LIBRARIAN,
			VillagerType.TAIGA,
			Items.WRITABLE_BOOK,
			Items.PAPER,
			"carta oficial de Villa Costera",
			"Alcalde orgulloso de su villa costera; supervisa el puerto, el mantenimiento municipal y escucha siempre a los vecinos.",
			List.of("aurelio", "alcalde", "don aurelio"),
			List.of(
				new RoutineStop("AYUNTAMIENTO", "Despachando en el Ayuntamiento", "📜", 220, "govern"),
				new RoutineStop("PLAZA_MIRADOR", "Inspeccionando la vista al puerto", "👁", 160, "govern"),
				new RoutineStop("CAPITANIA", "Revisando cuentas en Capitanía", "🧭", 180, "govern"),
				new RoutineStop("PLAZUELA_BRISA", "Recorriendo la Plazuela de la Brisa", "🏘", 140, "walk"),
				new RoutineStop("PLAZA_FUENTE", "Atendiendo en la Plaza Mayor", "🏛", 180, "govern")
			)
		));

		PROFILES.add(new CitizenProfile(
			"marta",
			"Marta",
			"Tabernera",
			ChatFormatting.LIGHT_PURPLE,
			VillagerProfession.BUTCHER,
			VillagerType.PLAINS,
			Items.HONEY_BOTTLE,
			Items.HONEY_BOTTLE,
			"hidromiel artesanal del puerto",
			"Anfitriona alegre de la Taberna El Ancla Dorada; conoce todas las historias de marineros y mercaderes.",
			List.of("marta", "tabernera"),
			List.of(
				new RoutineStop("TABERNA", "Cocinando guisos en la Taberna", "🍲", 240, "tavern"),
				new RoutineStop("PLAZUELA_BRISA", "Conversando en Plazuela de la Brisa", "☀", 150, "walk"),
				new RoutineStop("LONJA", "Comprando provisiones en la Lonja", "🛒", 170, "market"),
				new RoutineStop("PASEO_TABERNA", "Preparando la terraza frente al mar", "🏮", 160, "tavern")
			)
		));

		PROFILES.add(new CitizenProfile(
			"lucas",
			"Lucas",
			"Farero",
			ChatFormatting.BLUE,
			VillagerProfession.CARTOGRAPHER,
			VillagerType.SNOW,
			Items.SPYGLASS,
			Items.LANTERN,
			"farol de señales marítimas",
			"Vigilante sereno y observador del mar; cuida la óptica del Faro Oeste, la Baliza del Espigón y los derroteros.",
			List.of("lucas", "farero"),
			List.of(
				new RoutineStop("PARQUE_FARO_POZO", "Revisando señales junto al Parque del Faro", "🔭", 200, "lighthouse"),
				new RoutineStop("CAMINO_BALIZA", "Verificando la Baliza del Espigón", "💡", 200, "lighthouse"),
				new RoutineStop("CAPITANIA", "Anotando rutas en Capitanía", "🗺", 170, "lighthouse"),
				new RoutineStop("PLAZA_MIRADOR", "Oteando el horizonte desde la Plaza", "🌊", 150, "walk")
			)
		));

		PROFILES.add(new CitizenProfile(
			"sofia",
			"Sofía",
			"Jardinera",
			ChatFormatting.GREEN,
			VillagerProfession.SHEPHERD,
			VillagerType.JUNGLE,
			Items.POPPY,
			Items.POPPY,
			"ramillete de flores costeras",
			"Amante de la botánica y los espacios abiertos; mantiene floridos ambos parques costeros y la pérgola mirador.",
			List.of("sofia", "jardinera"),
			List.of(
				new RoutineStop("PARQUE_FARO_POZO", "Cuidando el Parque del Faro y su Pozo", "🌺", 220, "garden"),
				new RoutineStop("PARQUE_ESPIGON", "Podando flores bajo la Pérgola", "🌿", 220, "garden"),
				new RoutineStop("PLAZUELA_HORNO", "Regando parterres del Barrio Este", "🌼", 150, "garden"),
				new RoutineStop("IGLESIA", "Llevando flores frescas a Santa María", "💐", 140, "deliver")
			)
		));

		PROFILES.add(new CitizenProfile(
			"tomas",
			"Padre Tomás",
			"Cronista",
			ChatFormatting.WHITE,
			VillagerProfession.CLERIC,
			VillagerType.DESERT,
			Items.ENCHANTED_BOOK,
			Items.BOOK,
			"cuaderno de crónicas del mar",
			"Párroco y cronista de Villa Costera; registra la historia del pueblo y bendice las salidas al mar.",
			List.of("tomas", "padre", "cronista", "cura"),
			List.of(
				new RoutineStop("IGLESIA", "Redactando crónicas en Santa María", "📖", 220, "chronicle"),
				new RoutineStop("PLAZA_FUENTE", "Paseando por la Plaza Mayor", "🕊", 170, "walk"),
				new RoutineStop("PASEO_MARITIMO", "Bendiciendo los barcos del Puerto", "⛵", 170, "chronicle"),
				new RoutineStop("PARQUE_ESPIGON", "Leyendo bajo la Pérgola del Espigón", "🍃", 160, "chronicle")
			)
		));
	}

	private static void initPairDialogs() {
		// Clave SIEMPRE ordenada alfabéticamente: "first:second", turnos: [first, second, first]
		PAIR_DIALOGS.put("aurelio:mateo", List.of(
			List.of(
				"Capitán Mateo, ¿cómo han resistido los siete barcos la marea de esta mañana?",
				"Firmes como rocas, Don Aurelio. El mercante y los pesqueros están listos en el muelle.",
				"Me alegra oírlo. Villa Costera prospera gracias a ese puerto."
			),
			List.of(
				"Mateo, estoy revisando el censo de descargas de esta semana en la Lonja.",
				"Ya llevamos un ritmo magnífico, Alcalde. La taberna no da abasto con el bacalao.",
				"Excelente, lo dejaré anotado para el acta del Ayuntamiento."
			)
		));

		PAIR_DIALOGS.put("elena:marta", List.of(
			List.of(
				"Marta, te traigo hogazas todavía tibias para acompañar tu guiso marinero.",
				"¡Bendita seas, Elena! El aroma de tu pan atrae a medio barrio a la Taberna.",
				"En un par de horas saco otra tanda de la Plazuela del Horno."
			),
			List.of(
				"¿Necesitas más trigo o pan para el servicio de esta tarde, Marta?",
				"Con dos cestas más cubrimos toda la plaza y la tripulación del bergantín.",
				"Cuenta con ellas antes de que caiga el sol."
			)
		));

		PAIR_DIALOGS.put("marta:mateo", List.of(
			List.of(
				"Capitán, aquí huele a mar abierta. ¿Vienes con capturas del pantalán?",
				"¡Recién sacadas del agua, Marta! Guárdalas en frío para la cena de hoy.",
				"Esta noche habrá caldereta marinera para todo el vecindario."
			)
		));

		PAIR_DIALOGS.put("sofia:tomas", List.of(
			List.of(
				"Padre Tomás, acabo de recoger estas amapolas y margaritas del Parque del Faro.",
				"Muchas gracias, Sofía. Tus jardines han devuelto la alegría a cada rincón del pueblo.",
				"Mañana plantaré más flores azules junto a la Pérgola del Espigón."
			)
		));

		PAIR_DIALOGS.put("aurelio:lucas", List.of(
			List.of(
				"Lucas, desde el mirador del Ayuntamiento la luz del Faro se ve imponente.",
				"Don Aurelio, he ajustado los cristales y comprobado la Baliza del Espigón.",
				"Ningún barco se perderá en nuestra costa contigo de guardia."
			)
		));

		PAIR_DIALOGS.put("elena:sofia", List.of(
			List.of(
				"Sofía, qué bien luce el parque nuevo frente al mar desde mi plazuela.",
				"¡Y qué aroma llega desde tu panadería, Elena! Así da gusto trabajar.",
				"Luego te guardo un bollo dulce para cuando termines en la Pérgola."
			)
		));

		PAIR_DIALOGS.put("aurelio:elena", List.of(
			List.of(
				"Elena, el nuevo diseño abierto de las plazuelas ha dado mucha vida a tu horno.",
				"Es cierto, Alcalde: ahora los vecinos pasan sin agobios hacia la Plaza y el Puerto.",
				"Ese era justo el objetivo de nuestra Villa Costera."
			)
		));

		PAIR_DIALOGS.put("lucas:mateo", List.of(
			List.of(
				"Mateo, el viento rola al norte junto a la bocana del espigón.",
				"Gracias por el aviso, Lucas. Amarramos el falucho y el bonitero en banda segura.",
				"Estupendo, seguiré vigilando desde el Cabo del Faro."
			)
		));
	}
}
