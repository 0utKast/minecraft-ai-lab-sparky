package io.github.outkast.sparky;

import net.minecraft.ChatFormatting;
import net.minecraft.core.Holder;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.ai.attributes.Attribute;
import net.minecraft.world.entity.ai.attributes.AttributeInstance;
import net.minecraft.world.entity.ai.attributes.AttributeModifier;
import net.minecraft.world.entity.ai.attributes.Attributes;

import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Transient player mobility enhancements (movement speed, jump strength, auto-step, safe fall distance).
 */
public final class SparkyMobility {
	private static final Identifier SPEED_ID = Identifier.fromNamespaceAndPath(SparkyMod.MOD_ID, "mobility_speed");
	private static final Identifier JUMP_ID = Identifier.fromNamespaceAndPath(SparkyMod.MOD_ID, "mobility_jump");
	private static final Identifier STEP_ID = Identifier.fromNamespaceAndPath(SparkyMod.MOD_ID, "mobility_step");
	private static final Identifier SAFE_FALL_ID = Identifier.fromNamespaceAndPath(SparkyMod.MOD_ID, "mobility_safe_fall");

	public enum Tier {
		NORMAL("normal", "Normal", 0.0, 0.0, 0.0, 0.0),
		RAPIDO("rapido", "Rápido (+55% vel/salto + paso 1 bloque)", 0.55, 0.55, 0.6, 7.0),
		TURBO("turbo", "Turbo (+110% vel, +90% salto)", 1.10, 0.90, 0.6, 15.0);

		final String key;
		final String description;
		final double speedMul;
		final double jumpMul;
		final double stepBonus;
		final double safeFallBonus;

		Tier(String key, String description, double speedMul, double jumpMul, double stepBonus, double safeFallBonus) {
			this.key = key;
			this.description = description;
			this.speedMul = speedMul;
			this.jumpMul = jumpMul;
			this.stepBonus = stepBonus;
			this.safeFallBonus = safeFallBonus;
		}
	}

	private final Map<UUID, Tier> playerTiers = new ConcurrentHashMap<>();

	public Tier getTier(UUID playerId) {
		return this.playerTiers.getOrDefault(playerId, Tier.RAPIDO);
	}

	public void onPlayerJoin(ServerPlayer player) {
		Tier tier = this.playerTiers.computeIfAbsent(player.getUUID(), id -> Tier.RAPIDO);
		applyTier(player, tier);
	}

	public void ensureApplied(ServerPlayer player) {
		Tier tier = getTier(player.getUUID());
		if (tier == Tier.NORMAL) {
			return;
		}
		AttributeInstance speedAttr = player.getAttribute(Attributes.MOVEMENT_SPEED);
		if (speedAttr != null && !speedAttr.hasModifier(SPEED_ID)) {
			applyTier(player, tier);
		}
	}

	public void setTier(ServerPlayer player, Tier tier, boolean silent) {
		this.playerTiers.put(player.getUUID(), tier);
		applyTier(player, tier);
		if (!silent) {
			ChatFormatting color = tier == Tier.NORMAL ? ChatFormatting.YELLOW : ChatFormatting.GREEN;
			player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y.] ")
				.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
				.append(Component.literal("Movilidad: " + tier.description + ".").withStyle(color)));
			player.sendOverlayMessage(Component.literal("Movilidad: " + tier.key.toUpperCase()).withStyle(color));
		}
	}

	public void cycleTier(ServerPlayer player) {
		Tier current = getTier(player.getUUID());
		Tier next = switch (current) {
			case RAPIDO -> Tier.TURBO;
			case TURBO -> Tier.NORMAL;
			case NORMAL -> Tier.RAPIDO;
		};
		setTier(player, next, false);
	}

	public void onPlayerDisconnect(ServerPlayer player) {
		this.playerTiers.remove(player.getUUID());
	}

	public void clearAll() {
		this.playerTiers.clear();
	}

	private static void applyTier(ServerPlayer player, Tier tier) {
		setModifier(player, Attributes.MOVEMENT_SPEED, SPEED_ID, tier.speedMul, AttributeModifier.Operation.ADD_MULTIPLIED_BASE);
		setModifier(player, Attributes.JUMP_STRENGTH, JUMP_ID, tier.jumpMul, AttributeModifier.Operation.ADD_MULTIPLIED_BASE);
		setModifier(player, Attributes.STEP_HEIGHT, STEP_ID, tier.stepBonus, AttributeModifier.Operation.ADD_VALUE);
		setModifier(player, Attributes.SAFE_FALL_DISTANCE, SAFE_FALL_ID, tier.safeFallBonus, AttributeModifier.Operation.ADD_VALUE);
	}

	private static void setModifier(
		ServerPlayer player,
		Holder<Attribute> attribute,
		Identifier id,
		double amount,
		AttributeModifier.Operation operation
	) {
		AttributeInstance instance = player.getAttribute(attribute);
		if (instance == null) {
			return;
		}
		if (amount <= 0.0) {
			instance.removeModifier(id);
		} else {
			instance.addOrUpdateTransientModifier(new AttributeModifier(id, amount, operation));
		}
	}
}
