package io.github.outkast.sparky;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.BlockTags;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.animal.Animal;
import net.minecraft.world.entity.monster.Monster;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.AABB;

import java.util.Comparator;
import java.util.List;
import java.util.Map;

/**
 * Lightweight environmental scanner reporting nearby mobs, animals, water, trees, and ores.
 */
public final class SparkyWorldScanner {
	private static final Map<String, String> ENTITY_NAMES_ES = Map.ofEntries(
		Map.entry("sheep", "oveja"),
		Map.entry("cow", "vaca"),
		Map.entry("pig", "cerdo"),
		Map.entry("chicken", "pollo"),
		Map.entry("wolf", "lobo"),
		Map.entry("parrot", "loro"),
		Map.entry("ocelot", "ocelote"),
		Map.entry("panda", "panda"),
		Map.entry("horse", "caballo"),
		Map.entry("donkey", "burro"),
		Map.entry("rabbit", "conejo"),
		Map.entry("fox", "zorro"),
		Map.entry("zombie", "zombi"),
		Map.entry("skeleton", "esqueleto"),
		Map.entry("spider", "araña"),
		Map.entry("creeper", "creeper"),
		Map.entry("enderman", "enderman"),
		Map.entry("witch", "bruja"),
		Map.entry("drowned", "ahogado"),
		Map.entry("bogged", "esqueleto pantanoso"),
		Map.entry("slime", "slime")
	);

	private SparkyWorldScanner() {
	}

	/**
	 * Scans entities within 20 blocks and sampled terrain features within 12 blocks around the player.
	 */
	public static JsonObject scanEnvironment(ServerPlayer player) {
		ServerLevel level = player.level();
		BlockPos origin = player.blockPosition();
		AABB box = new AABB(origin).inflate(20.0);

		JsonObject scan = new JsonObject();
		scan.addProperty("facing", directionEs(player.getDirection()));

		ItemStack held = player.getMainHandItem();
		String heldName = held.isEmpty()
			? "ninguno"
			: BuiltInRegistries.ITEM.getKey(held.getItem()).getPath();
		scan.addProperty("held_item", heldName);

		List<Monster> hostiles = level.getEntitiesOfClass(Monster.class, box);
		hostiles.sort(Comparator.comparingDouble(e -> e.distanceToSqr(player)));
		JsonArray hostileArr = new JsonArray();
		for (int i = 0; i < Math.min(5, hostiles.size()); i++) {
			hostileArr.add(describeEntity(player, hostiles.get(i)));
		}
		scan.add("nearby_hostiles", hostileArr);

		List<Animal> animals = level.getEntitiesOfClass(Animal.class, box);
		animals.sort(Comparator.comparingDouble(e -> e.distanceToSqr(player)));
		JsonArray animalArr = new JsonArray();
		for (int i = 0; i < Math.min(5, animals.size()); i++) {
			animalArr.add(describeEntity(player, animals.get(i)));
		}
		scan.add("nearby_animals", animalArr);

		scan.add("nearby_features", scanFeatures(level, origin));
		return scan;
	}

	/**
	 * Sends a concise human-readable scan summary directly in chat for fallback or /sparky escanear.
	 */
	public static void sendScanSummary(ServerPlayer player) {
		JsonObject scan = scanEnvironment(player);
		JsonArray hostiles = scan.getAsJsonArray("nearby_hostiles");
		JsonArray animals = scan.getAsJsonArray("nearby_animals");
		JsonArray features = scan.getAsJsonArray("nearby_features");

		String hostileStr = hostiles.isEmpty() ? "ninguno" : joinArray(hostiles);
		String animalStr = animals.isEmpty() ? "ninguno" : joinArray(animals);
		String featStr = features.isEmpty() ? "terreno estándar" : joinArray(features);

		player.sendSystemMessage(Component.literal("[S.P.A.R.K.Y.] ")
			.withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD)
			.append(Component.literal(
				"Escáner (mirando al " + scan.get("facing").getAsString() + ") -> "
				+ "Enemigos: " + hostileStr
				+ " | Animales: " + animalStr
				+ " | Entorno: " + featStr
			).withStyle(ChatFormatting.GRAY)));
	}

	private static JsonArray scanFeatures(ServerLevel level, BlockPos origin) {
		double bestWaterDist = Double.MAX_VALUE;
		BlockPos bestWaterPos = null;
		double bestTreeDist = Double.MAX_VALUE;
		BlockPos bestTreePos = null;
		double bestCoalDist = Double.MAX_VALUE;
		BlockPos bestCoalPos = null;
		double bestIronDist = Double.MAX_VALUE;
		BlockPos bestIronPos = null;

		BlockPos.MutableBlockPos cursor = new BlockPos.MutableBlockPos();
		for (int dx = -12; dx <= 12; dx += 2) {
			for (int dz = -12; dz <= 12; dz += 2) {
				for (int dy = -6; dy <= 6; dy += 2) {
					cursor.set(origin.getX() + dx, origin.getY() + dy, origin.getZ() + dz);
					BlockState state = level.getBlockState(cursor);
					if (state.isAir()) {
						continue;
					}
					double d2 = (dx * dx) + (dy * dy) + (dz * dz);
					if (state.is(Blocks.WATER) && d2 < bestWaterDist) {
						bestWaterDist = d2;
						bestWaterPos = cursor.immutable();
					} else if (state.is(BlockTags.LOGS) && d2 < bestTreeDist) {
						bestTreeDist = d2;
						bestTreePos = cursor.immutable();
					} else if ((state.is(Blocks.COAL_ORE) || state.is(Blocks.DEEPSLATE_COAL_ORE)) && d2 < bestCoalDist) {
						bestCoalDist = d2;
						bestCoalPos = cursor.immutable();
					} else if ((state.is(Blocks.IRON_ORE) || state.is(Blocks.DEEPSLATE_IRON_ORE)) && d2 < bestIronDist) {
						bestIronDist = d2;
						bestIronPos = cursor.immutable();
					}
				}
			}
		}

		JsonArray features = new JsonArray();
		if (bestWaterPos != null) {
			features.add("agua a " + Math.round(Math.sqrt(bestWaterDist)) + " bloques al " + relativeDirection(origin, bestWaterPos));
		}
		if (bestTreePos != null) {
			features.add("madera/árboles a " + Math.round(Math.sqrt(bestTreeDist)) + " bloques al " + relativeDirection(origin, bestTreePos));
		}
		if (bestCoalPos != null) {
			features.add("mena de carbón a " + Math.round(Math.sqrt(bestCoalDist)) + " bloques al " + relativeDirection(origin, bestCoalPos));
		}
		if (bestIronPos != null) {
			features.add("mena de hierro a " + Math.round(Math.sqrt(bestIronDist)) + " bloques al " + relativeDirection(origin, bestIronPos));
		}
		return features;
	}

	private static String describeEntity(ServerPlayer player, Entity entity) {
		String raw = BuiltInRegistries.ENTITY_TYPE.getKey(entity.getType()).getPath();
		String name = ENTITY_NAMES_ES.getOrDefault(raw, raw.replace('_', ' '));
		long dist = Math.round(Math.sqrt(entity.distanceToSqr(player)));
		String dir = relativeDirection(player.blockPosition(), entity.blockPosition());
		return name + " a " + dist + " bloques al " + dir;
	}

	private static String relativeDirection(BlockPos from, BlockPos to) {
		int dx = to.getX() - from.getX();
		int dz = to.getZ() - from.getZ();
		if (dx == 0 && dz == 0) {
			return "lado";
		}
		if (Math.abs(dz) >= Math.abs(dx) * 2) {
			return dz < 0 ? "norte" : "sur";
		}
		if (Math.abs(dx) >= Math.abs(dz) * 2) {
			return dx > 0 ? "este" : "oeste";
		}
		String ns = dz < 0 ? "norte" : "sur";
		String ew = dx > 0 ? "este" : "oeste";
		return ns + "-" + ew;
	}

	private static String directionEs(Direction dir) {
		return switch (dir) {
			case NORTH -> "norte";
			case SOUTH -> "sur";
			case EAST -> "este";
			case WEST -> "oeste";
			default -> dir.getSerializedName();
		};
	}

	private static String joinArray(JsonArray arr) {
		StringBuilder sb = new StringBuilder();
		for (int i = 0; i < arr.size(); i++) {
			if (i > 0) {
				sb.append(", ");
			}
			sb.append(arr.get(i).getAsString());
		}
		return sb.toString();
	}
}
