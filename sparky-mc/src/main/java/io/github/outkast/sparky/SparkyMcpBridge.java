package io.github.outkast.sparky;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import net.minecraft.commands.CommandSource;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.arguments.blocks.BlockStateParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Holder;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.DyeColor;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.entity.SignBlockEntity;
import net.minecraft.world.level.block.entity.SignText;
import net.minecraft.world.level.block.entity.SignTextSlot;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.Heightmap;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/**
 * Localhost HTTP/JSON bridge (127.0.0.1:8766) exposing live Minecraft world reading,
 * block/architecture placement with undo history, S.P.A.R.K.Y. drone control, and client view capture
 * to the external Python MCP server (minecraft_sparky).
 */
public final class SparkyMcpBridge {
	public static final int DEFAULT_PORT = 8766;
	private static final int MAX_BLOCKS_PER_BATCH = 32768;
	private static final int MAX_UNDO_BATCHES = 6;
	private static final int MAX_UNDO_RECORD_BLOCKS = 4096;
	private static final DateTimeFormatter TS_FORMAT = DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss");
	private static final Gson GSON = new GsonBuilder().disableHtmlEscaping().create();

	@FunctionalInterface
	public interface ScreenshotHandler {
		CompletableFuture<String> capture(Path outputPath);
	}

	@FunctionalInterface
	public interface SparkyOrderDispatcher {
		JsonObject dispatch(ServerPlayer player, String action, int amount, String item, String message);
	}

	private record SavedBlock(BlockPos pos, BlockState state) {
	}

	private record McpUndoBatch(ServerLevel level, String label, List<SavedBlock> originals) {
	}

	private static volatile ScreenshotHandler screenshotHandler;

	public static void registerScreenshotHandler(ScreenshotHandler handler) {
		screenshotHandler = handler;
	}

	private final SparkyAdvisor advisor;
	private final SparkyGatherer gatherer;
	private final SparkyDepot depot;
	private final SparkyOrchestrator orchestrator;
	private final SparkyShelterBuilder shelterBuilder;
	private final SparkyFarmer farmer;
	private final SparkyFleetMonitor fleetMonitor;
	private final SparkyVillageSociety villageSociety;
	private final SparkyOrderDispatcher orderDispatcher;
	private final Deque<McpUndoBatch> undoStack = new ArrayDeque<>();
	private final int port;

	private volatile MinecraftServer activeServer;
	private HttpServer httpServer;
	private ExecutorService executor;

	public SparkyMcpBridge(
		SparkyAdvisor advisor,
		SparkyGatherer gatherer,
		SparkyDepot depot,
		SparkyOrchestrator orchestrator,
		SparkyShelterBuilder shelterBuilder,
		SparkyFarmer farmer,
		SparkyFleetMonitor fleetMonitor,
		SparkyVillageSociety villageSociety,
		SparkyOrderDispatcher orderDispatcher
	) {
		this.advisor = advisor;
		this.gatherer = gatherer;
		this.depot = depot;
		this.orchestrator = orchestrator;
		this.shelterBuilder = shelterBuilder;
		this.farmer = farmer;
		this.fleetMonitor = fleetMonitor;
		this.villageSociety = villageSociety;
		this.orderDispatcher = orderDispatcher;
		int configured = DEFAULT_PORT;
		String prop = System.getProperty("sparky.mcp.port");
		if (prop != null && !prop.isBlank()) {
			try {
				configured = Integer.parseInt(prop.trim());
			} catch (NumberFormatException ignored) {
				configured = DEFAULT_PORT;
			}
		}
		this.port = configured;
	}

	public void start(MinecraftServer server) {
		stop();
		this.activeServer = server;
		try {
			InetSocketAddress bindAddr = new InetSocketAddress(InetAddress.getLoopbackAddress(), this.port);
			this.httpServer = HttpServer.create(bindAddr, 0);
			this.executor = Executors.newFixedThreadPool(2, r -> {
				Thread t = new Thread(r, "sparky-mcp-bridge");
				t.setDaemon(true);
				return t;
			});
			this.httpServer.setExecutor(this.executor);

			this.httpServer.createContext("/mcp/health", ex -> handleRoute(ex, false, this::handleHealth));
			this.httpServer.createContext("/mcp/state", ex -> handleRoute(ex, false, this::handleState));
			this.httpServer.createContext("/mcp/heightmap", ex -> handleRoute(ex, true, this::handleHeightmap));
			this.httpServer.createContext("/mcp/read_blocks", ex -> handleRoute(ex, true, this::handleReadBlocks));
			this.httpServer.createContext("/mcp/set_blocks", ex -> handleRoute(ex, true, this::handleSetBlocks));
			this.httpServer.createContext("/mcp/undo", ex -> handleRoute(ex, true, this::handleUndo));
			this.httpServer.createContext("/mcp/command", ex -> handleRoute(ex, true, this::handleCommand));
			this.httpServer.createContext("/mcp/save", ex -> handleRoute(ex, true, this::handleSave));
			this.httpServer.createContext("/mcp/teleport", ex -> handleRoute(ex, true, this::handleTeleport));
			this.httpServer.createContext("/mcp/sign", ex -> handleRoute(ex, true, this::handleSign));
			this.httpServer.createContext("/mcp/sparky_order", ex -> handleRoute(ex, true, this::handleSparkyOrder));
			this.httpServer.createContext("/mcp/screenshot", ex -> handleRoute(ex, true, this::handleScreenshot));
			this.httpServer.createContext("/mcp/society/state", ex -> handleRoute(ex, false, this::handleSocietyState));
			this.httpServer.createContext("/mcp/society/action", ex -> handleRoute(ex, true, this::handleSocietyAction));

			this.httpServer.start();
			SparkyMod.LOGGER.info("Puente MCP local de S.P.A.R.K.Y. escuchando en http://127.0.0.1:{}", this.port);
		} catch (IOException e) {
			SparkyMod.LOGGER.error("No se pudo iniciar el puente HTTP MCP en el puerto {}: {}", this.port, e.getMessage());
		}
	}

	public void stop() {
		this.activeServer = null;
		this.undoStack.clear();
		if (this.httpServer != null) {
			this.httpServer.stop(0);
			this.httpServer = null;
		}
		if (this.executor != null) {
			this.executor.shutdownNow();
			this.executor = null;
		}
	}

	@FunctionalInterface
	private interface RouteHandler {
		JsonObject handle(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception;
	}

	private void handleRoute(HttpExchange exchange, boolean postOnly, RouteHandler handler) throws IOException {
		try {
			String method = exchange.getRequestMethod().toUpperCase(Locale.ROOT);
			if (postOnly && !"POST".equals(method)) {
				sendJson(exchange, 405, errorObj("Método no permitido; usa POST."));
				return;
			}
			MinecraftServer server = this.activeServer;
			if (server == null) {
				sendJson(exchange, 503, errorObj("El servidor de Minecraft aún no está activo."));
				return;
			}
			JsonObject body = "POST".equals(method) ? readJsonBody(exchange) : new JsonObject();
			JsonObject result = handler.handle(exchange, body, server);
			int status = result.has("error") ? 400 : 200;
			sendJson(exchange, status, result);
		} catch (Exception e) {
			String msg = e.getMessage() != null ? e.getMessage() : e.getClass().getSimpleName();
			sendJson(exchange, 500, errorObj(msg));
		}
	}

	private JsonObject handleHealth(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		return runOnServer(server, () -> {
			JsonObject out = new JsonObject();
			out.addProperty("ok", true);
			out.addProperty("version", "0.11.2");
			out.addProperty("mc_version", "26.3");
			out.addProperty("port", this.port);
			JsonArray players = new JsonArray();
			for (ServerPlayer p : server.getPlayerList().getPlayers()) {
				players.add(p.getName().getString());
			}
			out.add("players", players);
			out.addProperty("screenshot_available", screenshotHandler != null);
			out.addProperty("undo_depth", this.undoStack.size());
			return out;
		});
	}

	private JsonObject handleState(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		String queryPlayer = parseQueryParam(exchange.getRequestURI().getRawQuery(), "player");
		return runOnServer(server, () -> {
			ServerPlayer player = resolvePlayer(server, queryPlayer);
			if (player == null) {
				return errorObj("No hay ningún jugador conectado en el mundo todavía.");
			}
			ServerLevel level = player.level();
			BlockPos pos = player.blockPosition();
			JsonObject out = new JsonObject();
			out.addProperty("ok", true);
			out.addProperty("player", player.getName().getString());
			out.addProperty("x", round2(player.getX()));
			out.addProperty("y", round2(player.getY()));
			out.addProperty("z", round2(player.getZ()));
			out.addProperty("block_x", pos.getX());
			out.addProperty("block_y", pos.getY());
			out.addProperty("block_z", pos.getZ());
			out.addProperty("yaw", round2(player.getYRot()));
			out.addProperty("pitch", round2(player.getXRot()));
			out.addProperty("facing", player.getDirection().getSerializedName());
			out.addProperty("dimension", level.dimension().identifier().toString());
			out.addProperty("time_of_day", Math.floorMod(level.getOverworldClockTime(), 24000L));
			out.addProperty("is_raining", level.isRaining());
			out.add("telemetry", this.advisor.buildTelemetryJson(
				player, this.gatherer, this.depot, this.orchestrator, this.shelterBuilder, this.farmer, this.fleetMonitor
			));
			return out;
		});
	}

	private JsonObject handleHeightmap(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		String requestedPlayer = getString(body, "player", "");
		int requestedRadius = getInt(body, "radius", 24);
		boolean hasCx = body.has("cx");
		boolean hasCz = body.has("cz");
		int reqCx = getInt(body, "cx", 0);
		int reqCz = getInt(body, "cz", 0);

		return runOnServer(server, () -> {
			ServerPlayer player = resolvePlayer(server, requestedPlayer);
			if (player == null) {
				return errorObj("No hay ningún jugador conectado en el mundo.");
			}
			ServerLevel level = player.level();
			int radius = Math.max(1, Math.min(48, requestedRadius));
			int cx = hasCx ? reqCx : player.blockPosition().getX();
			int cz = hasCz ? reqCz : player.blockPosition().getZ();
			int originX = cx - radius;
			int originZ = cz - radius;
			int size = radius * 2 + 1;

			int minY = Integer.MAX_VALUE;
			int maxY = Integer.MIN_VALUE;
			long sumY = 0L;
			int validCount = 0;
			int waterCount = 0;
			Map<String, Integer> biomeCounts = new LinkedHashMap<>();

			JsonArray heightsRows = new JsonArray();
			JsonArray blocksRows = new JsonArray();
			BlockPos.MutableBlockPos cursor = new BlockPos.MutableBlockPos();

			for (int dz = -radius; dz <= radius; dz++) {
				JsonArray hRow = new JsonArray();
				JsonArray bRow = new JsonArray();
				int z = cz + dz;
				for (int dx = -radius; dx <= radius; dx++) {
					int x = cx + dx;
					cursor.set(x, player.blockPosition().getY(), z);
					if (!level.isLoaded(cursor)) {
						hRow.add(level.getMinY() - 1);
						bRow.add("unloaded");
						continue;
					}
					int groundY = level.getHeight(Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, x, z) - 1;
					int surfaceY = level.getHeight(Heightmap.Types.WORLD_SURFACE, x, z) - 1;
					int sampleY = Math.max(groundY, level.getMinY());
					cursor.set(x, sampleY, z);
					BlockState topState = level.getBlockState(cursor);
					if (topState.isAir() && surfaceY > groundY) {
						cursor.set(x, surfaceY, z);
						topState = level.getBlockState(cursor);
						sampleY = surfaceY;
					}
					String blockPath = BuiltInRegistries.BLOCK.getKey(topState.getBlock()).getPath();
					if ("water".equals(blockPath) || !topState.getFluidState().isEmpty()) {
						waterCount++;
					}
					hRow.add(sampleY);
					bRow.add(blockPath);

					minY = Math.min(minY, sampleY);
					maxY = Math.max(maxY, sampleY);
					sumY += sampleY;
					validCount++;

					if ((dx & 3) == 0 && (dz & 3) == 0) {
						String biomeId = resolveBiomeId(level, cursor);
						biomeCounts.merge(biomeId, 1, Integer::sum);
					}
				}
				heightsRows.add(hRow);
				blocksRows.add(bRow);
			}

			JsonObject out = new JsonObject();
			out.addProperty("ok", true);
			out.addProperty("cx", cx);
			out.addProperty("cz", cz);
			out.addProperty("radius", radius);
			out.addProperty("origin_x", originX);
			out.addProperty("origin_z", originZ);
			out.addProperty("size", size);
			out.addProperty("player_x", player.blockPosition().getX());
			out.addProperty("player_y", player.blockPosition().getY());
			out.addProperty("player_z", player.blockPosition().getZ());
			out.addProperty("min_y", validCount > 0 ? minY : 0);
			out.addProperty("max_y", validCount > 0 ? maxY : 0);
			out.addProperty("avg_y", validCount > 0 ? Math.round((double) sumY / validCount * 10.0) / 10.0 : 0.0);
			out.addProperty("water_count", waterCount);
			out.add("biomes", GSON.toJsonTree(biomeCounts));
			out.add("heights", heightsRows);
			out.add("surface_blocks", blocksRows);
			return out;
		});
	}

	private JsonObject handleReadBlocks(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		if (!body.has("x1") || !body.has("y1") || !body.has("z1") || !body.has("x2") || !body.has("y2") || !body.has("z2")) {
			return errorObj("Se requieren x1, y1, z1, x2, y2, z2.");
		}
		int x1 = body.get("x1").getAsInt();
		int y1 = body.get("y1").getAsInt();
		int z1 = body.get("z1").getAsInt();
		int x2 = body.get("x2").getAsInt();
		int y2 = body.get("y2").getAsInt();
		int z2 = body.get("z2").getAsInt();
		boolean includeAir = getBool(body, "include_air", false);
		String requestedPlayer = getString(body, "player", "");

		int minX = Math.min(x1, x2);
		int minY = Math.min(y1, y2);
		int minZ = Math.min(z1, z2);
		int maxX = Math.max(x1, x2);
		int maxY = Math.max(y1, y2);
		int maxZ = Math.max(z1, z2);
		long volume = (long) (maxX - minX + 1) * (maxY - minY + 1) * (maxZ - minZ + 1);
		if (volume > MAX_BLOCKS_PER_BATCH) {
			return errorObj("El volumen solicitado (" + volume + ") supera el límite de " + MAX_BLOCKS_PER_BATCH + " bloques.");
		}

		return runOnServer(server, () -> {
			ServerPlayer player = resolvePlayer(server, requestedPlayer);
			ServerLevel level = player != null ? player.level() : server.overworld();
			Map<String, Integer> paletteIndex = new LinkedHashMap<>();
			JsonArray palette = new JsonArray();
			JsonArray blocks = new JsonArray();
			BlockPos.MutableBlockPos cursor = new BlockPos.MutableBlockPos();

			for (int y = minY; y <= maxY; y++) {
				for (int z = minZ; z <= maxZ; z++) {
					for (int x = minX; x <= maxX; x++) {
						cursor.set(x, y, z);
						if (!level.isLoaded(cursor)) {
							continue;
						}
						BlockState state = level.getBlockState(cursor);
						if (!includeAir && state.isAir()) {
							continue;
						}
						String serialized = BlockStateParser.serialize(state);
						Integer idx = paletteIndex.get(serialized);
						if (idx == null) {
							idx = palette.size();
							paletteIndex.put(serialized, idx);
							palette.add(serialized);
						}
						JsonArray entry = new JsonArray();
						entry.add(x - minX);
						entry.add(y - minY);
						entry.add(z - minZ);
						entry.add(idx);
						blocks.add(entry);
					}
				}
			}

			JsonObject bounds = new JsonObject();
			bounds.addProperty("min_x", minX);
			bounds.addProperty("min_y", minY);
			bounds.addProperty("min_z", minZ);
			bounds.addProperty("max_x", maxX);
			bounds.addProperty("max_y", maxY);
			bounds.addProperty("max_z", maxZ);

			JsonObject out = new JsonObject();
			out.addProperty("ok", true);
			out.add("bounds", bounds);
			out.add("palette", palette);
			out.add("blocks", blocks);
			out.addProperty("block_count", blocks.size());
			return out;
		});
	}

	private JsonObject handleSetBlocks(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		if (!body.has("blocks") || !body.get("blocks").isJsonArray()) {
			return errorObj("Se requiere el array 'blocks' con objetos {x, y, z, block}.");
		}
		JsonArray rawBlocks = body.getAsJsonArray("blocks");
		if (rawBlocks.size() > MAX_BLOCKS_PER_BATCH) {
			return errorObj("Lote demasiado grande (" + rawBlocks.size() + " bloques; máximo " + MAX_BLOCKS_PER_BATCH + ").");
		}
		String label = getString(body, "label", "Obra MCP");
		String mode = getString(body, "mode", "instant");
		String requestedPlayer = getString(body, "player", "");
		boolean recordUndo = getBool(body, "record_undo", rawBlocks.size() <= MAX_UNDO_RECORD_BLOCKS);

		return runOnServer(server, () -> {
			ServerPlayer player = resolvePlayer(server, requestedPlayer);
			ServerLevel level = player != null ? player.level() : server.overworld();
			HolderLookup<Block> blockLookup = server.registryAccess().lookupOrThrow(Registries.BLOCK);

			List<BlockPos> positions = new ArrayList<>(rawBlocks.size());
			List<BlockState> states = new ArrayList<>(rawBlocks.size());
			JsonArray errors = new JsonArray();
			long sumX = 0L;
			long sumY = 0L;
			long sumZ = 0L;

			for (JsonElement elem : rawBlocks) {
				if (!elem.isJsonObject()) {
					continue;
				}
				JsonObject obj = elem.getAsJsonObject();
				if (!obj.has("x") || !obj.has("y") || !obj.has("z") || !obj.has("block")) {
					continue;
				}
				int x = obj.get("x").getAsInt();
				int y = obj.get("y").getAsInt();
				int z = obj.get("z").getAsInt();
				String blockSpec = obj.get("block").getAsString();
				try {
					BlockState parsed = parseBlockState(blockLookup, blockSpec);
					positions.add(new BlockPos(x, y, z));
					states.add(parsed);
					sumX += x;
					sumY += y;
					sumZ += z;
				} catch (CommandSyntaxException ex) {
					if (errors.size() < 10) {
						errors.add(blockSpec + " -> " + ex.getMessage());
					}
				}
			}

			if (positions.isEmpty()) {
				JsonObject out = errorObj("Ningún bloque válido para colocar.");
				out.add("errors", errors);
				return out;
			}

			if ("drone".equalsIgnoreCase(mode) && player != null) {
				boolean started = this.shelterBuilder.tryStartCustomPlacements(player, positions, states, label);
				JsonObject out = new JsonObject();
				out.addProperty("ok", started);
				out.addProperty("mode", "drone");
				out.addProperty("queued", positions.size());
				out.addProperty("undo_depth", this.undoStack.size());
				if (errors.size() > 0) {
					out.add("errors", errors);
				}
				return out;
			}

			int updateFlags = positions.size() > 2048
				? (Block.UPDATE_CLIENTS | Block.UPDATE_KNOWN_SHAPE)
				: Block.UPDATE_ALL;
			List<SavedBlock> originals = recordUndo ? new ArrayList<>(positions.size()) : null;
			for (int i = 0; i < positions.size(); i++) {
				BlockPos pos = positions.get(i);
				if (originals != null) {
					originals.add(new SavedBlock(pos, level.getBlockState(pos)));
				}
				level.setBlock(pos, states.get(i), updateFlags);
			}
			if (originals != null) {
				pushUndoBatch(new McpUndoBatch(level, label, originals));
			}

			double cx = (double) sumX / positions.size() + 0.5;
			double cy = (double) sumY / positions.size() + 0.5;
			double cz = (double) sumZ / positions.size() + 0.5;
			level.sendParticles(ParticleTypes.HAPPY_VILLAGER, cx, cy + 1.0, cz, 16, 2.0, 1.5, 2.0, 0.05);
			if (player != null) {
				player.sendOverlayMessage(Component.literal("[MCP]: " + label + " (" + positions.size() + " bloques)"));
			}

			JsonObject out = new JsonObject();
			out.addProperty("ok", true);
			out.addProperty("mode", "instant");
			out.addProperty("placed", positions.size());
			out.addProperty("undo_depth", this.undoStack.size());
			if (errors.size() > 0) {
				out.add("errors", errors);
			}
			return out;
		});
	}

	private JsonObject handleUndo(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		int requestedCount = Math.max(1, Math.min(20, getInt(body, "count", 1)));
		return runOnServer(server, () -> {
			if (this.undoStack.isEmpty()) {
				return errorObj("No hay operaciones MCP en la pila de deshacer.");
			}
			int reverted = 0;
			int restoredBlocks = 0;
			JsonArray labels = new JsonArray();
			while (reverted < requestedCount && !this.undoStack.isEmpty()) {
				McpUndoBatch batch = this.undoStack.pop();
				for (int i = batch.originals().size() - 1; i >= 0; i--) {
					SavedBlock saved = batch.originals().get(i);
					batch.level().setBlock(saved.pos(), saved.state(), Block.UPDATE_ALL);
					restoredBlocks++;
				}
				labels.add(batch.label());
				reverted++;
			}
			JsonObject out = new JsonObject();
			out.addProperty("ok", true);
			out.addProperty("reverted_batches", reverted);
			out.addProperty("restored_blocks", restoredBlocks);
			out.add("labels", labels);
			out.addProperty("undo_depth", this.undoStack.size());
			return out;
		});
	}

	private JsonObject handleCommand(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		String rawCmd = getString(body, "command", "").trim();
		if (rawCmd.isEmpty()) {
			return errorObj("Falta el parámetro 'command'.");
		}
		String cmd = rawCmd.startsWith("/") ? rawCmd.substring(1).trim() : rawCmd;
		return runOnServer(server, () -> {
			List<String> messages = new ArrayList<>();
			CommandSource captureSource = new CommandSource() {
				@Override
				public void sendSystemMessage(Component component) {
					messages.add(component.getString());
				}

				@Override
				public boolean acceptsSuccess() {
					return true;
				}

				@Override
				public boolean acceptsFailure() {
					return true;
				}

				@Override
				public boolean shouldInformAdmins() {
					return false;
				}
			};
			CommandSourceStack source = server.createCommandSourceStack().withSource(captureSource);
			JsonObject out = new JsonObject();
			out.addProperty("command", cmd);
			try {
				int result = server.getCommands().getDispatcher().execute(cmd, source);
				out.addProperty("ok", true);
				out.addProperty("result", result);
			} catch (CommandSyntaxException e) {
				out.addProperty("ok", false);
				out.addProperty("error", e.getMessage());
			}
			JsonArray msgArr = new JsonArray();
			for (String m : messages) {
				msgArr.add(m);
			}
			out.add("messages", msgArr);
			return out;
		});
	}

	private JsonObject handleSave(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		return runOnServer(server, () -> {
			boolean saved = server.saveEverything(false, true, true);
			JsonObject out = new JsonObject();
			out.addProperty("ok", saved);
			out.addProperty("saved", saved);
			out.addProperty("flushed", true);
			return out;
		});
	}

	private JsonObject handleTeleport(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		if (!body.has("x") || !body.has("y") || !body.has("z")) {
			return errorObj("Se requieren x, y, z para teletransportar.");
		}
		double x = body.get("x").getAsDouble();
		double y = body.get("y").getAsDouble();
		double z = body.get("z").getAsDouble();
		boolean hasYaw = body.has("yaw");
		boolean hasPitch = body.has("pitch");
		float reqYaw = hasYaw ? body.get("yaw").getAsFloat() : 0.0f;
		float reqPitch = hasPitch ? body.get("pitch").getAsFloat() : 0.0f;
		String requestedPlayer = getString(body, "player", "");

		return runOnServer(server, () -> {
			ServerPlayer player = resolvePlayer(server, requestedPlayer);
			if (player == null) {
				return errorObj("No hay ningún jugador conectado.");
			}
			JsonObject previous = new JsonObject();
			previous.addProperty("x", round2(player.getX()));
			previous.addProperty("y", round2(player.getY()));
			previous.addProperty("z", round2(player.getZ()));
			previous.addProperty("yaw", round2(player.getYRot()));
			previous.addProperty("pitch", round2(player.getXRot()));

			float yaw = hasYaw ? reqYaw : player.getYRot();
			float pitch = hasPitch ? reqPitch : player.getXRot();
			player.connection.teleport(x, y, z, yaw, pitch);

			JsonObject out = new JsonObject();
			out.addProperty("ok", true);
			out.add("previous", previous);
			out.addProperty("x", round2(x));
			out.addProperty("y", round2(y));
			out.addProperty("z", round2(z));
			out.addProperty("yaw", round2(yaw));
			out.addProperty("pitch", round2(pitch));
			return out;
		});
	}

	private JsonObject handleSign(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		if (!body.has("x") || !body.has("y") || !body.has("z")) {
			return errorObj("Se requieren x, y, z para colocar el cartel.");
		}
		int x = body.get("x").getAsInt();
		int y = body.get("y").getAsInt();
		int z = body.get("z").getAsInt();
		String blockSpec = getString(body, "block", "minecraft:oak_sign[rotation=0]");
		boolean glowing = getBool(body, "glowing", false);
		List<String> frontRaw = extractStringList(body, "front");
		List<String> backRaw = extractStringList(body, "back");
		String requestedPlayer = getString(body, "player", "");

		return runOnServer(server, () -> {
			ServerPlayer player = resolvePlayer(server, requestedPlayer);
			ServerLevel level = player != null ? player.level() : server.overworld();
			HolderLookup<Block> blockLookup = server.registryAccess().lookupOrThrow(Registries.BLOCK);
			BlockPos pos = new BlockPos(x, y, z);
			BlockState prev = level.getBlockState(pos);
			BlockState signState = parseBlockState(blockLookup, blockSpec);

			level.setBlock(pos, signState, Block.UPDATE_ALL);
			pushUndoBatch(new McpUndoBatch(level, "Cartel MCP", List.of(new SavedBlock(pos, prev))));

			boolean textApplied = false;
			if (level.getBlockEntity(pos) instanceof SignBlockEntity sign) {
				if (!frontRaw.isEmpty()) {
					List<Component> lines = toSignComponents(frontRaw);
					sign.setText(new SignText(lines, lines, DyeColor.BLACK, glowing), SignTextSlot.FRONT);
					textApplied = true;
				}
				if (!backRaw.isEmpty()) {
					List<Component> lines = toSignComponents(backRaw);
					sign.setText(new SignText(lines, lines, DyeColor.BLACK, glowing), SignTextSlot.BACK);
					textApplied = true;
				}
				sign.setChanged();
				level.sendBlockUpdated(pos, signState, signState, Block.UPDATE_ALL);
			}

			JsonObject out = new JsonObject();
			out.addProperty("ok", true);
			out.addProperty("text_applied", textApplied);
			out.addProperty("x", x);
			out.addProperty("y", y);
			out.addProperty("z", z);
			out.addProperty("block", BlockStateParser.serialize(signState));
			return out;
		});
	}

	private JsonObject handleSparkyOrder(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		String action = getString(body, "action", "");
		int amount = getInt(body, "amount", 0);
		String item = getString(body, "item", "");
		String message = getString(body, "message", "");
		String requestedPlayer = getString(body, "player", "");
		if (action.isEmpty() && message.isEmpty()) {
			return errorObj("Debes indicar 'action' (ej. gather_wood_continuous, flatten_plot, fill_chasm) o 'message'.");
		}
		return runOnServer(server, () -> {
			ServerPlayer player = resolvePlayer(server, requestedPlayer);
			if (player == null) {
				return errorObj("No hay ningún jugador conectado.");
			}
			return this.orderDispatcher.dispatch(player, action, amount, item, message);
		});
	}

	private JsonObject handleScreenshot(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		ScreenshotHandler handler = screenshotHandler;
		if (handler == null) {
			return errorObj("El manejador de captura de cliente no está registrado (¿servidor dedicado?).");
		}
		String rawOut = getString(body, "output_path", "");
		Path outPath;
		if (!rawOut.isEmpty()) {
			outPath = Path.of(rawOut);
		} else {
			String ts = LocalDateTime.now().format(TS_FORMAT);
			outPath = Path.of("c:\\proyectos_python\\Mods_Minecraft\\screenshots\\mcp_" + ts + ".png");
		}
		CompletableFuture<String> fut = handler.capture(outPath);
		String writtenPath = fut.get(8, TimeUnit.SECONDS);
		Path verified = Path.of(writtenPath);
		long sizeBytes = Files.exists(verified) ? Files.size(verified) : 0L;

		JsonObject out = new JsonObject();
		out.addProperty("ok", true);
		out.addProperty("path", verified.toAbsolutePath().toString());
		out.addProperty("size_bytes", sizeBytes);
		return out;
	}

	private JsonObject handleSocietyState(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		return runOnServer(server, () -> this.villageSociety.buildStateJson());
	}

	private JsonObject handleSocietyAction(HttpExchange exchange, JsonObject body, MinecraftServer server) throws Exception {
		String requestedPlayer = getString(body, "player", "");
		return runOnServer(server, () -> {
			ServerPlayer player = resolvePlayer(server, requestedPlayer);
			ServerLevel level = player != null ? player.level() : server.overworld();
			return this.villageSociety.handleExternalAction(level, player, body);
		});
	}

	private void pushUndoBatch(McpUndoBatch batch) {
		this.undoStack.push(batch);
		while (this.undoStack.size() > MAX_UNDO_BATCHES) {
			this.undoStack.removeLast();
		}
	}

	private static BlockState parseBlockState(HolderLookup<Block> lookup, String raw) throws CommandSyntaxException {
		String s = raw == null ? "minecraft:air" : raw.trim();
		if (s.isEmpty()) {
			s = "minecraft:air";
		}
		int bracketIdx = s.indexOf('[');
		String head = bracketIdx >= 0 ? s.substring(0, bracketIdx) : s;
		if (!head.contains(":")) {
			s = "minecraft:" + s;
		}
		return BlockStateParser.parseForBlock(lookup, s, false).blockState();
	}

	private static String resolveBiomeId(ServerLevel level, BlockPos pos) {
		Holder<Biome> holder = level.getBiome(pos);
		return holder.unwrapKey()
			.map(ResourceKey::identifier)
			.map(Identifier::getPath)
			.orElse("unknown");
	}

	private static List<Component> toSignComponents(List<String> lines) {
		List<Component> result = new ArrayList<>(4);
		for (int i = 0; i < 4; i++) {
			String text = i < lines.size() && lines.get(i) != null ? lines.get(i) : "";
			result.add(Component.literal(text));
		}
		return result;
	}

	private static List<String> extractStringList(JsonObject obj, String key) {
		List<String> out = new ArrayList<>();
		if (!obj.has(key) || !obj.get(key).isJsonArray()) {
			return out;
		}
		for (JsonElement el : obj.getAsJsonArray(key)) {
			out.add(el.isJsonNull() ? "" : el.getAsString());
		}
		return out;
	}

	private static ServerPlayer resolvePlayer(MinecraftServer server, String requestedName) {
		if (requestedName != null && !requestedName.isBlank()) {
			ServerPlayer named = server.getPlayerList().getPlayerByName(requestedName.trim());
			if (named != null) {
				return named;
			}
		}
		List<ServerPlayer> all = server.getPlayerList().getPlayers();
		return all.isEmpty() ? null : all.get(0);
	}

	private static JsonObject runOnServer(MinecraftServer server, Callable<JsonObject> task) throws Exception {
		if (server.isSameThread()) {
			return task.call();
		}
		CompletableFuture<JsonObject> future = new CompletableFuture<>();
		server.execute(() -> {
			try {
				future.complete(task.call());
			} catch (Throwable t) {
				future.completeExceptionally(t);
			}
		});
		return future.get(15, TimeUnit.SECONDS);
	}

	private static JsonObject readJsonBody(HttpExchange exchange) throws IOException {
		byte[] bytes;
		try (InputStream in = exchange.getRequestBody()) {
			bytes = in.readAllBytes();
		}
		if (bytes.length == 0) {
			return new JsonObject();
		}
		String raw = new String(bytes, StandardCharsets.UTF_8).trim();
		if (raw.isEmpty()) {
			return new JsonObject();
		}
		JsonElement parsed = JsonParser.parseString(raw);
		return parsed.isJsonObject() ? parsed.getAsJsonObject() : new JsonObject();
	}

	private static void sendJson(HttpExchange exchange, int status, JsonObject payload) throws IOException {
		byte[] bytes = GSON.toJson(payload).getBytes(StandardCharsets.UTF_8);
		exchange.getResponseHeaders().set("Content-Type", "application/json; charset=utf-8");
		exchange.sendResponseHeaders(status, bytes.length);
		try (OutputStream out = exchange.getResponseBody()) {
			out.write(bytes);
		}
	}

	private static JsonObject errorObj(String message) {
		JsonObject obj = new JsonObject();
		obj.addProperty("ok", false);
		obj.addProperty("error", message);
		return obj;
	}

	private static String parseQueryParam(String rawQuery, String key) {
		if (rawQuery == null || rawQuery.isBlank()) {
			return "";
		}
		for (String part : rawQuery.split("&")) {
			int eq = part.indexOf('=');
			if (eq > 0 && part.substring(0, eq).equals(key)) {
				return java.net.URLDecoder.decode(part.substring(eq + 1), StandardCharsets.UTF_8);
			}
		}
		return "";
	}

	private static String getString(JsonObject obj, String key, String fallback) {
		return obj.has(key) && !obj.get(key).isJsonNull() ? obj.get(key).getAsString() : fallback;
	}

	private static int getInt(JsonObject obj, String key, int fallback) {
		return obj.has(key) && !obj.get(key).isJsonNull() ? obj.get(key).getAsInt() : fallback;
	}

	private static boolean getBool(JsonObject obj, String key, boolean fallback) {
		return obj.has(key) && !obj.get(key).isJsonNull() ? obj.get(key).getAsBoolean() : fallback;
	}

	private static double round2(double v) {
		return Math.round(v * 100.0) / 100.0;
	}
}
