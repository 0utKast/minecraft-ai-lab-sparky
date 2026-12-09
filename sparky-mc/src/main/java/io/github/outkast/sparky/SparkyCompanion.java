package io.github.outkast.sparky;

import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.animal.allay.Allay;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Manages the floating visual S.P.A.R.K.Y. Allay companion per player.
 */
public final class SparkyCompanion {
	private static final String TAG_PREFIX = "sparky_companion_";
	private final Map<UUID, Allay> companions = new ConcurrentHashMap<>();

	/**
	 * Ensures the player has an active floating S.P.A.R.K.Y. companion beside them.
	 */
	public Allay ensureCompanion(ServerPlayer player) {
		UUID playerId = player.getUUID();
		ServerLevel level = player.level();
		Allay existing = this.companions.get(playerId);
		if (existing != null && existing.isAlive() && !existing.isRemoved() && existing.level() == level) {
			return existing;
		}
		if (existing != null && !existing.isRemoved()) {
			existing.discard();
		}

		String tag = TAG_PREFIX + playerId;
		List<Allay> stale = level.getEntitiesOfClass(
			Allay.class,
			new AABB(player.blockPosition()).inflate(48.0),
			entity -> entity.entityTags().contains(tag)
		);
		for (Allay old : stale) {
			old.discard();
		}

		Allay allay = EntityTypes.ALLAY.create(level, EntitySpawnReason.COMMAND);
		if (allay == null) {
			return null;
		}

		Vec3 spawnPos = computeShoulderTarget(player, 0L);
		allay.setPermanentlyInvulnerable(true);
		allay.setNoAi(true);
		allay.setNoGravity(true);
		allay.setSilent(true);
		allay.setPersistenceRequired();
		allay.setCustomName(Component.literal("S.P.A.R.K.Y.").withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD));
		allay.setCustomNameVisible(true);
		allay.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(Items.AMETHYST_SHARD));
		allay.addTag(tag);
		allay.snapTo(spawnPos.x, spawnPos.y, spawnPos.z, player.getYRot(), 0.0f);

		level.addFreshEntity(allay);
		this.companions.put(playerId, allay);
		return allay;
	}

	/**
	 * Smoothly updates companion hovering beside the player or orbiting an active build site.
	 */
	public void tickPlayer(ServerPlayer player, BlockPos buildFocus, long serverTick) {
		Allay companion = ensureCompanion(player);
		if (companion == null) {
			return;
		}

		ServerLevel level = player.level();
		Vec3 target;
		float targetYaw;
		if (buildFocus != null) {
			double angle = serverTick * 0.08;
			target = new Vec3(
				buildFocus.getX() + 0.5 + Math.cos(angle) * 2.6,
				buildFocus.getY() + 3.2 + 0.2 * Math.sin(serverTick * 0.15),
				buildFocus.getZ() + 0.5 + Math.sin(angle) * 2.6
			);
			targetYaw = (float) Math.toDegrees(Math.atan2(
				(buildFocus.getZ() + 0.5) - target.z,
				(buildFocus.getX() + 0.5) - target.x
			)) - 90.0f;
			if (serverTick % 4L == 0L) {
				level.sendParticles(
					ParticleTypes.ELECTRIC_SPARK,
					companion.getX(),
					companion.getY() + 0.25,
					companion.getZ(),
					2,
					0.12,
					0.12,
					0.12,
					0.01
				);
			}
		} else {
			target = computeShoulderTarget(player, serverTick);
			targetYaw = player.getYRot();
			if (serverTick % 12L == 0L) {
				level.sendParticles(
					ParticleTypes.END_ROD,
					companion.getX(),
					companion.getY() + 0.25,
					companion.getZ(),
					1,
					0.05,
					0.05,
					0.05,
					0.0
				);
			}
		}

		double distSq = companion.position().distanceToSqr(target);
		if (distSq > 196.0) {
			companion.snapTo(target.x, target.y, target.z, targetYaw, 0.0f);
		} else {
			Vec3 next = companion.position().lerp(target, 0.22);
			companion.setPos(next.x, next.y, next.z);
			companion.setYRot(targetYaw);
			companion.setYHeadRot(targetYaw);
		}
	}

	/**
	 * Removes the player's companion when they disconnect.
	 */
	public void onPlayerDisconnect(ServerPlayer player) {
		Allay companion = this.companions.remove(player.getUUID());
		if (companion != null && !companion.isRemoved()) {
			companion.discard();
		}
	}

	/**
	 * Removes all active companions cleanly on server shutdown.
	 */
	public void clearAll() {
		for (Allay companion : this.companions.values()) {
			if (companion != null && !companion.isRemoved()) {
				companion.discard();
			}
		}
		this.companions.clear();
	}

	private static Vec3 computeShoulderTarget(ServerPlayer player, long serverTick) {
		double yawRad = Math.toRadians(player.getYRot());
		double forwardX = -Math.sin(yawRad);
		double forwardZ = Math.cos(yawRad);
		double rightX = -forwardZ;
		double rightZ = forwardX;

		double bob = 0.14 * Math.sin(serverTick * 0.12);
		double x = player.getX() + rightX * 1.15 - forwardX * 0.35;
		double y = player.getY() + 1.65 + bob;
		double z = player.getZ() + rightZ * 1.15 - forwardZ * 0.35;
		return new Vec3(x, y, z);
	}
}
