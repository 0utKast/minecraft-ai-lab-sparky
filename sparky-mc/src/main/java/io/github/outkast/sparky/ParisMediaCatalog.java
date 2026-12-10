package io.github.outkast.sparky;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import net.minecraft.core.BlockPos;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Loads the curated local HD photo & short-clip catalog for Paris historical plaques
 * (`paris_notre_dame/media/media_catalog.json`) so players can inspect real-world imagery
 * directly inside Minecraft by pressing LT on any Pelle Starck or running /visor.
 */
public final class ParisMediaCatalog {
	private static final List<Path> CATALOG_CANDIDATES = List.of(
		Path.of("paris_notre_dame", "media", "media_catalog.json"),
		Path.of("..", "paris_notre_dame", "media", "media_catalog.json"),
		Path.of("c:\\proyectos_python\\Mods_Minecraft\\paris_notre_dame\\media\\media_catalog.json")
	);

	public record MediaItem(
		String type,
		String title,
		String caption,
		String credit,
		Path path,
		int fps,
		String url
	) {
		public boolean isVideo() {
			return "video_frames".equalsIgnoreCase(this.type);
		}
	}

	public record PlaqueMedia(
		String id,
		String title,
		String arr,
		String location,
		int pelleX,
		int pelleY,
		int pelleZ,
		String youtubeUrl,
		List<MediaItem> items
	) {
	}

	private ParisMediaCatalog() {
	}

	public static List<PlaqueMedia> loadAll() {
		Path path = resolveCatalogPath();
		if (path == null) {
			return List.of();
		}
		try {
			String raw = Files.readString(path, StandardCharsets.UTF_8);
			JsonObject root = JsonParser.parseString(raw).getAsJsonObject();
			JsonArray arr = root.has("plaques") && root.get("plaques").isJsonArray()
				? root.getAsJsonArray("plaques")
				: new JsonArray();

			List<PlaqueMedia> out = new ArrayList<>(arr.size());
			for (JsonElement elem : arr) {
				if (!elem.isJsonObject()) {
					continue;
				}
				JsonObject obj = elem.getAsJsonObject();
				String id = getStr(obj, "id", "");
				String title = getStr(obj, "title", id);
				String arrStr = getStr(obj, "arr", "");
				String location = getStr(obj, "location", "");
				String ytUrl = getStr(obj, "youtube_url", "");

				int px = 0, py = 64, pz = 0;
				if (obj.has("pelle_pos") && obj.get("pelle_pos").isJsonArray()) {
					JsonArray pa = obj.getAsJsonArray("pelle_pos");
					if (pa.size() >= 3) {
						px = pa.get(0).getAsInt();
						py = pa.get(1).getAsInt();
						pz = pa.get(2).getAsInt();
					}
				}

				List<MediaItem> items = new ArrayList<>();
				if (obj.has("items") && obj.get("items").isJsonArray()) {
					for (JsonElement ie : obj.getAsJsonArray("items")) {
						if (!ie.isJsonObject()) {
							continue;
						}
						JsonObject io = ie.getAsJsonObject();
						String itemPathRaw = getStr(io, "path", "");
						if (itemPathRaw.isBlank()) {
							continue;
						}
						Path itemPath = Path.of(itemPathRaw);
						if (!Files.exists(itemPath)) {
							continue;
						}
						items.add(new MediaItem(
							getStr(io, "type", "image"),
							getStr(io, "title", title),
							getStr(io, "caption", ""),
							getStr(io, "credit", ""),
							itemPath,
							Math.max(1, getInt(io, "fps", 10)),
							getStr(io, "url", ytUrl)
						));
					}
				}
				if (!id.isBlank() && !items.isEmpty()) {
					out.add(new PlaqueMedia(id, title, arrStr, location, px, py, pz, ytUrl, List.copyOf(items)));
				}
			}
			return out;
		} catch (Exception e) {
			SparkyMod.LOGGER.warn("No se pudo leer el catálogo multimedia de París: {}", e.getMessage());
			return List.of();
		}
	}

	public static PlaqueMedia findByPelleBlock(BlockPos pos) {
		if (pos == null) {
			return null;
		}
		for (PlaqueMedia pm : loadAll()) {
			int dx = Math.abs(pos.getX() - pm.pelleX());
			int dz = Math.abs(pos.getZ() - pm.pelleZ());
			int y = pos.getY();
			if (dx <= 1 && dz <= 1 && y >= pm.pelleY() - 1 && y <= pm.pelleY() + 5) {
				return pm;
			}
		}
		return null;
	}

	public static PlaqueMedia findNearest(double x, double z, double maxDist) {
		PlaqueMedia best = null;
		double bestDistSq = maxDist * maxDist;
		for (PlaqueMedia pm : loadAll()) {
			double dSq = (pm.pelleX() + 0.5 - x) * (pm.pelleX() + 0.5 - x)
				+ (pm.pelleZ() + 0.5 - z) * (pm.pelleZ() + 0.5 - z);
			if (dSq <= bestDistSq) {
				bestDistSq = dSq;
				best = pm;
			}
		}
		return best;
	}

	public static PlaqueMedia findByQuery(String rawQuery) {
		String q = norm(rawQuery);
		if (q.isBlank()) {
			return null;
		}
		for (PlaqueMedia pm : loadAll()) {
			if (norm(pm.id()).equals(q) || norm(pm.title()).contains(q) || norm(pm.location()).contains(q)) {
				return pm;
			}
		}
		return null;
	}

	private static Path resolveCatalogPath() {
		for (Path cand : CATALOG_CANDIDATES) {
			if (Files.isRegularFile(cand)) {
				return cand;
			}
		}
		return null;
	}

	private static String getStr(JsonObject o, String k, String def) {
		return o.has(k) && !o.get(k).isJsonNull() ? o.get(k).getAsString() : def;
	}

	private static int getInt(JsonObject o, String k, int def) {
		return o.has(k) && !o.get(k).isJsonNull() ? o.get(k).getAsInt() : def;
	}

	private static String norm(String s) {
		if (s == null) {
			return "";
		}
		String nfd = Normalizer.normalize(s.toLowerCase(Locale.ROOT).trim(), Normalizer.Form.NFD);
		return nfd.replaceAll("\\p{M}+", "");
	}
}
