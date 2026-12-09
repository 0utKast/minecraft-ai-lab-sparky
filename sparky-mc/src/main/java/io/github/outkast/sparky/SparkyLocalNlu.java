package io.github.outkast.sparky;

import java.text.Normalizer;
import java.util.Locale;

/**
 * Zero-dependency Spanish natural-language fallback when the external Python AI brain is offline.
 */
public final class SparkyLocalNlu {

	public enum LocalIntent {
		BUILD_SHELTER,
		BUILD_SHELTER_DEMO,
		BUILD_TOWER,
		BUILD_TOWER_DEMO,
		BUILD_BRIDGE,
		BUILD_BRIDGE_DEMO,
		BUILD_FARM,
		BUILD_FARM_DEMO,
		BUILD_GREENHOUSE,
		BUILD_GREENHOUSE_DEMO,
		BUILD_STORAGE,
		BUILD_STORAGE_DEMO,
		SETUP_DEPOT,
		SETUP_DEPOT_DEMO,
		BUILD_HOUSE,
		BUILD_HOUSE_DEMO,
		EXPAND_DEPOT,
		EXPAND_DEPOT_DEMO,
		FURNISH_LIVING,
		FURNISH_LIVING_DEMO,
		FURNISH_BEDROOM,
		FURNISH_BEDROOM_DEMO,
		FURNISH_WORKSHOP,
		FURNISH_WORKSHOP_DEMO,
		START_PLAN,
		CANCEL_PLAN,
		PLAN_STATUS,
		FLATTEN_PLOT,
		FLATTEN_PLOT_DEMO,
		FILL_CHASM,
		FILL_CHASM_DEMO,
		CRAFT_ITEM,
		LIGHT_AREA,
		LIGHT_AREA_DEMO,
		UNDO_BUILD,
		GATHER_WOOD,
		GATHER_WOOD_CONTINUOUS,
		GATHER_STONE,
		GATHER_STONE_CONTINUOUS,
		GATHER_COAL,
		GATHER_COAL_CONTINUOUS,
		GATHER_IRON,
		GATHER_IRON_CONTINUOUS,
		STOP_GATHER,
		FARM_TEND,
		FARM_PATROL,
		STOP_FARMER,
		FLEET_STATUS,
		MOBILITY_NORMAL,
		MOBILITY_FAST,
		MOBILITY_TURBO,
		SCAN,
		STATUS,
		ADVICE,
		SUMMON,
		MUTE,
		UNMUTE,
		RESET,
		CHAT_HELP
	}

	private SparkyLocalNlu() {
	}

	/**
	 * Returns true if the chat message should be routed to S.P.A.R.K.Y.
	 */
	public static boolean isAddressedToSparky(String rawMessage, boolean singleplayer) {
		if (rawMessage == null) {
			return false;
		}
		String trimmed = rawMessage.trim();
		if (trimmed.isEmpty() || trimmed.startsWith("/")) {
			return false;
		}
		if (singleplayer) {
			return true;
		}
		String norm = normalize(trimmed);
		return norm.contains("sparky")
			|| norm.contains("sparsky")
			|| norm.contains("sparks")
			|| norm.contains("chispa")
			|| norm.startsWith("@s ");
	}

	/**
	 * Infers the most likely intent from a Spanish natural-language chat message.
	 */
	public static LocalIntent parse(String rawMessage) {
		String text = normalize(rawMessage);
		boolean isDemo = containsAny(text, "demo", "gratis", "prueba", "sin recursos", "sin madera");
		boolean wantsBuild = containsAny(text,
			"construye", "construyeme", "hazme", "haz ", "levanta", "levantame",
			"despliega", "crea ", "creame", "edifica", "monta", "montame", "ponme");

		if (containsAny(text, "flota", "como van los drones", "estado de los drones", "por que se ha parado", "que hacen los drones")) {
			return LocalIntent.FLEET_STATUS;
		}

		if (containsAny(text, "velocidad normal", "desactiva velocidad", "salto normal", "quita velocidad", "modo normal")) {
			return LocalIntent.MOBILITY_NORMAL;
		}
		if (containsAny(text, "velocidad turbo", "modo turbo", "super velocidad", "salto turbo")) {
			return LocalIntent.MOBILITY_TURBO;
		}
		if (containsAny(text, "mas rapido", "aumenta velocidad", "aumenta salto", "modo rapido", "velocidad rapida")) {
			return LocalIntent.MOBILITY_FAST;
		}

		if (containsAny(text, "para de recoger", "deten el dron", "vuelve dron", "para dron", "cancela recoleccion")) {
			return LocalIntent.STOP_GATHER;
		}

		if (containsAny(text, "para al dron agricultor", "deten el agricultor", "para agricultor", "vuelve agricultor", "para de cultivar")) {
			return LocalIntent.STOP_FARMER;
		}

		if (containsAny(text, "dron agricultor", "agricultor") || (containsAny(text, "siembra", "sembrar", "cosecha", "cosechar", "patrulla el huerto", "cuida el huerto", "cuida los cultivos") && !wantsBuild)) {
			if (containsAny(text, "patrulla", "continuo", "continua", "siempre", "cuida")) {
				return LocalIntent.FARM_PATROL;
			}
			return LocalIntent.FARM_TEND;
		}

		boolean continuousGather = containsAny(text, "continuo", "continua", "bucle", "sin parar", "no desaparezca", "patrulla", "siempre");
		if (containsAny(text, "recoge", "recolecta", "mina", "tala", "robot", "dron", "consigue", "busca")) {
			if (containsAny(text, "madera", "tronco", "arbol")) {
				return continuousGather ? LocalIntent.GATHER_WOOD_CONTINUOUS : LocalIntent.GATHER_WOOD;
			}
			if (containsAny(text, "carbon")) {
				return continuousGather ? LocalIntent.GATHER_COAL_CONTINUOUS : LocalIntent.GATHER_COAL;
			}
			if (containsAny(text, "hierro")) {
				return continuousGather ? LocalIntent.GATHER_IRON_CONTINUOUS : LocalIntent.GATHER_IRON;
			}
			if (containsAny(text, "piedra", "roca", "adoquin")) {
				return continuousGather ? LocalIntent.GATHER_STONE_CONTINUOUS : LocalIntent.GATHER_STONE;
			}
		}

		if (containsAny(text, "cancela el plan", "cancelar plan", "anula el plan", "deten el plan")) {
			return LocalIntent.CANCEL_PLAN;
		}

		if (text.equals("adelante") || containsAny(text, "ejecuta el plan", "empieza el plan", "inicia el plan")) {
			return LocalIntent.START_PLAN;
		}

		if (containsAny(text, "como va el plan", "estado del plan", "progreso del plan")) {
			return LocalIntent.PLAN_STATUS;
		}

		if (containsAny(text, "amplia cofres", "ampliar cofres", "mas cofres", "amplia almacen", "ampliar almacen", "anade cofres")) {
			return isDemo ? LocalIntent.EXPAND_DEPOT_DEMO : LocalIntent.EXPAND_DEPOT;
		}

		if (containsAny(text, "estacion de cofres", "cofres de base", "almacen de base", "mesa y cofres", "cofres dobles")) {
			return isDemo ? LocalIntent.SETUP_DEPOT_DEMO : LocalIntent.SETUP_DEPOT;
		}

		if (containsAny(text, "amuebla", "muebles", "equipa la casa")) {
			if (containsAny(text, "dormitorio", "cama", "habitacion")) {
				return isDemo ? LocalIntent.FURNISH_BEDROOM_DEMO : LocalIntent.FURNISH_BEDROOM;
			}
			if (containsAny(text, "taller", "horno", "cofres")) {
				return isDemo ? LocalIntent.FURNISH_WORKSHOP_DEMO : LocalIntent.FURNISH_WORKSHOP;
			}
			return isDemo ? LocalIntent.FURNISH_LIVING_DEMO : LocalIntent.FURNISH_LIVING;
		}

		if (containsAny(text, "vivienda", "casa grande", "chalet", "casona", "casa principal") && (wantsBuild || isDemo)) {
			return isDemo ? LocalIntent.BUILD_HOUSE_DEMO : LocalIntent.BUILD_HOUSE;
		}

		if (containsAny(text, "sima", "simas", "hundimiento", "hundimientos", "barranco", "grieta", "grietas", "hueco", "huecos", "agujero", "agujeros", "boquete", "pozo", "crater")
			&& containsAny(text, "rellen", "tapa", "cubre", "cubra", "cierra", "sella", "terraform")) {
			return isDemo ? LocalIntent.FILL_CHASM_DEMO : LocalIntent.FILL_CHASM;
		}

		if (containsAny(text, "aplana", "nivela", "terraplena", "solar", "parcela", "rellena el agua", "tapa el agua")) {
			return isDemo ? LocalIntent.FLATTEN_PLOT_DEMO : LocalIntent.FLATTEN_PLOT;
		}

		if (containsAny(text, "fabrica", "craftea", "produce")
			|| (containsAny(text, "hazme", "crea ", "quiero") && containsAny(text, "pico", "hacha", "pala", "espada", "horno", "cofre", "antorcha", "palos", "tablones", "mesa de crafteo", "cama"))) {
			if (SparkyCrafter.resolveRecipe(text) != null) {
				return LocalIntent.CRAFT_ITEM;
			}
		}

		if (containsAny(text, "deshaz", "deshacer", "quita la construccion", "borra el ultimo", "undo", "devuelve")) {
			return LocalIntent.UNDO_BUILD;
		}

		if (containsAny(text, "ilumina", "antorcha", "oscuro", "pon luz", "alumbra")) {
			return isDemo ? LocalIntent.LIGHT_AREA_DEMO : LocalIntent.LIGHT_AREA;
		}

		if (containsAny(text, "escan", "alrededor", "animales", "enemigos", "peligro", "agua", "minerales", "que hay cerca")) {
			return LocalIntent.SCAN;
		}

		if (containsAny(text, "puente", "pasarela", "cruzar") && (wantsBuild || isDemo || containsAny(text, "necesito", "quiero"))) {
			return isDemo ? LocalIntent.BUILD_BRIDGE_DEMO : LocalIntent.BUILD_BRIDGE;
		}

		if (containsAny(text, "invernadero", "cultivo cubierto") && (wantsBuild || isDemo || containsAny(text, "necesito", "quiero"))) {
			return isDemo ? LocalIntent.BUILD_GREENHOUSE_DEMO : LocalIntent.BUILD_GREENHOUSE;
		}

		if (containsAny(text, "huerto", "granja", "cultivo", "sembrar") && (wantsBuild || isDemo || containsAny(text, "necesito", "quiero"))) {
			return isDemo ? LocalIntent.BUILD_FARM_DEMO : LocalIntent.BUILD_FARM;
		}

		if (containsAny(text, "taller", "almacen", "cofres", "horno", "forja") && (wantsBuild || isDemo || containsAny(text, "necesito", "quiero"))) {
			return isDemo ? LocalIntent.BUILD_STORAGE_DEMO : LocalIntent.BUILD_STORAGE;
		}

		if (containsAny(text, "torre", "mirador", "atalaya", "vigilancia", "orientarme") && (wantsBuild || isDemo || containsAny(text, "necesito", "quiero"))) {
			return isDemo ? LocalIntent.BUILD_TOWER_DEMO : LocalIntent.BUILD_TOWER;
		}

		if (containsAny(text, "refugio", "cabana", "casa", "caseta", "base", "techo", "guarida")
			&& (wantsBuild || isDemo || containsAny(text, "necesito", "quiero"))) {
			return isDemo ? LocalIntent.BUILD_SHELTER_DEMO : LocalIntent.BUILD_SHELTER;
		}

		if (wantsBuild && isDemo) {
			return LocalIntent.BUILD_SHELTER_DEMO;
		}

		if (containsAny(text, "silencia", "callate", "no me avises", "mutear", "mute", "apaga avisos")) {
			return LocalIntent.MUTE;
		}

		if (containsAny(text, "activa avisos", "reactiva", "desmutear", "vuelve a hablar", "hablame")) {
			return LocalIntent.UNMUTE;
		}

		if (containsAny(text, "reinicia", "empezar de nuevo", "resetea", "reset")) {
			return LocalIntent.RESET;
		}

		if (containsAny(text, "ven", "invoca", "aparece", "comunicador", "donde estas", "acercate")) {
			return LocalIntent.SUMMON;
		}

		if (containsAny(text,
			"estado", "madera", "cuanta", "cuanto", "inventario", "bioma",
			"donde estoy", "coordenadas", "salud", "hambre", "hora", "checklist", "progreso")) {
			return LocalIntent.STATUS;
		}

		if (containsAny(text,
			"consejo", "que hago", "que toca", "siguiente paso", "ayuda",
			"recomiendas", "explica", "como empiezo", "guia")) {
			return LocalIntent.ADVICE;
		}

		return LocalIntent.CHAT_HELP;
	}

	private static boolean containsAny(String text, String... keywords) {
		for (String kw : keywords) {
			if (text.contains(kw)) {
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
}
