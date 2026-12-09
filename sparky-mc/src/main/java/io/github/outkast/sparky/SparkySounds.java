package io.github.outkast.sparky;

import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.sounds.SoundEvent;

/**
 * Registers self-contained Spanish voice sound events for S.P.A.R.K.Y.
 */
public final class SparkySounds {
	public static final SoundEvent WELCOME = registerEvent("welcome");
	public static final SoundEvent WOOD = registerEvent("wood");
	public static final SoundEvent CRAFTING_TABLE = registerEvent("crafting_table");
	public static final SoundEvent PICKAXE = registerEvent("pickaxe");
	public static final SoundEvent STONE_COAL = registerEvent("stone_coal");
	public static final SoundEvent SHELTER_PREP = registerEvent("shelter_prep");
	public static final SoundEvent DUSK = registerEvent("dusk");
	public static final SoundEvent LOW_HEALTH = registerEvent("low_health");
	public static final SoundEvent LOW_FOOD = registerEvent("low_food");
	public static final SoundEvent BUILD_NEED_RESOURCES = registerEvent("build_need_resources");
	public static final SoundEvent BUILD_START = registerEvent("build_start");
	public static final SoundEvent BUILD_DONE = registerEvent("build_done");
	public static final SoundEvent TOWER_START = registerEvent("tower_start");
	public static final SoundEvent TOWER_DONE = registerEvent("tower_done");

	private SparkySounds() {
	}

	/**
	 * Forces static registration of all sound events during mod initialization.
	 */
	public static void register() {
		SparkyMod.LOGGER.info("Eventos de voz de S.P.A.R.K.Y. registrados.");
	}

	private static SoundEvent registerEvent(String name) {
		Identifier id = Identifier.fromNamespaceAndPath(SparkyMod.MOD_ID, name);
		return Registry.register(BuiltInRegistries.SOUND_EVENT, id, SoundEvent.createVariableRangeEvent(id));
	}
}
