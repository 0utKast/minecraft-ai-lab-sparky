package io.github.outkast.sparky;

import com.mojang.blaze3d.platform.InputConstants;
import com.mojang.blaze3d.platform.NativeImage;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.input.KeyEvent;
import net.minecraft.client.renderer.texture.DynamicTexture;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.FormattedText;
import net.minecraft.resources.Identifier;
import net.minecraft.util.FormattedCharSequence;

import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.stream.Stream;

/**
 * In-game museum multimedia viewer displaying real HD photos and animated short video clips
 * of Paris historical monuments directly inside Minecraft 26.3, with controller support (closes with B).
 */
public final class ParisMediaScreen extends Screen {
	private static final Identifier MEDIA_TEX_ID = Identifier.fromNamespaceAndPath("sparky", "paris_media_viewer");
	private static volatile boolean viewerOpen = false;

	public static boolean isViewerOpen() {
		return viewerOpen;
	}

	private final ParisMediaCatalog.PlaqueMedia plaque;
	private int itemIndex = 0;

	private int panelLeft;
	private int panelTop;
	private int panelWidth;
	private int panelHeight;

	private DynamicTexture activeTexture;
	private boolean textureRegistered = false;
	private int imageWidth = 0;
	private int imageHeight = 0;
	private String loadError = "";

	private final List<NativeImage> videoFrames = new ArrayList<>();
	private volatile int clipLoadToken = 0;
	private volatile boolean clipLoading = false;
	private boolean playing = true;
	private int currentFrameIdx = 0;
	private long lastFrameMs = 0L;
	private boolean closed = false;

	private Button prevBtn;
	private Button playPauseBtn;
	private Button nextBtn;
	private Button youtubeBtn;

	public ParisMediaScreen(ParisMediaCatalog.PlaqueMedia plaque) {
		super(Component.literal("Visor Histórico — " + plaque.title()));
		this.plaque = plaque;
	}

	@Override
	public boolean isPauseScreen() {
		return false;
	}

	@Override
	protected void init() {
		viewerOpen = true;
		this.clearWidgets();
		this.panelWidth = Math.min(620, this.width - 20);
		this.panelHeight = Math.min(370, this.height - 16);
		this.panelLeft = (this.width - this.panelWidth) / 2;
		this.panelTop = Math.max(8, (this.height - this.panelHeight) / 2);

		int btnY = this.panelTop + this.panelHeight - 28;
		int gap = 5;
		int avail = this.panelWidth - 24;
		int wPrev = Math.min(78, (avail - gap * 4) / 5);
		int wPlay = Math.min(72, (avail - gap * 4) / 5);
		int wNext = Math.min(78, (avail - gap * 4) / 5);
		int wYt = Math.min(92, (avail - gap * 4) / 5);
		int wClose = Math.min(76, (avail - gap * 4) / 5);
		int totalW = wPrev + wPlay + wNext + wYt + wClose + gap * 4;
		int bx = this.panelLeft + (this.panelWidth - totalW) / 2;

		this.prevBtn = addRenderableWidget(
			Button.builder(Component.literal("◀ Anterior"), btn -> stepItem(-1))
				.bounds(bx, btnY, wPrev, 20)
				.build()
		);
		bx += wPrev + gap;

		this.playPauseBtn = addRenderableWidget(
			Button.builder(Component.literal("⏸ Pausa"), btn -> togglePlay())
				.bounds(bx, btnY, wPlay, 20)
				.build()
		);
		bx += wPlay + gap;

		this.nextBtn = addRenderableWidget(
			Button.builder(Component.literal("Siguiente ▶"), btn -> stepItem(1))
				.bounds(bx, btnY, wNext, 20)
				.build()
		);
		bx += wNext + gap;

		this.youtubeBtn = addRenderableWidget(
			Button.builder(Component.literal("🌐 YouTube"), btn -> openInBrowser())
				.bounds(bx, btnY, wYt, 20)
				.build()
		);
		bx += wYt + gap;

		addRenderableWidget(
			Button.builder(Component.literal("✕ Cerrar (B)"), btn -> onClose())
				.bounds(bx, btnY, wClose, 20)
				.build()
		);

		updateButtonStates();
		if (!this.textureRegistered && !this.clipLoading && this.loadError.isEmpty()) {
			loadCurrentMedia();
		}
	}

	private ParisMediaCatalog.MediaItem currentItem() {
		if (this.plaque.items().isEmpty()) {
			return null;
		}
		int idx = Math.floorMod(this.itemIndex, this.plaque.items().size());
		return this.plaque.items().get(idx);
	}

	private void stepItem(int delta) {
		if (this.plaque.items().isEmpty()) {
			return;
		}
		this.itemIndex = Math.floorMod(this.itemIndex + delta, this.plaque.items().size());
		this.playing = true;
		updateButtonStates();
		loadCurrentMedia();
	}

	private int firstVideoIndex() {
		List<ParisMediaCatalog.MediaItem> items = this.plaque.items();
		for (int i = 0; i < items.size(); i++) {
			if (items.get(i).isVideo()) {
				return i;
			}
		}
		return -1;
	}

	private void togglePlay() {
		ParisMediaCatalog.MediaItem item = currentItem();
		if (item == null || !item.isVideo()) {
			int vidIdx = firstVideoIndex();
			if (vidIdx >= 0 && vidIdx != this.itemIndex) {
				this.itemIndex = vidIdx;
				this.playing = true;
				updateButtonStates();
				loadCurrentMedia();
			}
			return;
		}
		this.playing = !this.playing;
		this.lastFrameMs = System.currentTimeMillis();
		updateButtonStates();
	}

	private void updateButtonStates() {
		int count = this.plaque.items().size();
		if (this.prevBtn != null) {
			this.prevBtn.active = count > 1;
		}
		if (this.nextBtn != null) {
			this.nextBtn.active = count > 1;
		}
		ParisMediaCatalog.MediaItem item = currentItem();
		boolean isVid = item != null && item.isVideo();
		boolean hasAnyVideo = firstVideoIndex() >= 0;
		if (this.playPauseBtn != null) {
			this.playPauseBtn.active = isVid || hasAnyVideo;
			String label = isVid ? (this.playing ? "⏸ Pausa" : "▶ Play") : (hasAnyVideo ? "🎬 Ver vídeo" : "📷 Foto");
			this.playPauseBtn.setMessage(Component.literal(label));
		}
		if (this.youtubeBtn != null) {
			String url = item != null && !item.url().isBlank() ? item.url() : this.plaque.youtubeUrl();
			this.youtubeBtn.active = url != null && !url.isBlank();
		}
	}

	private void loadCurrentMedia() {
		releaseCurrentMedia();
		ParisMediaCatalog.MediaItem item = currentItem();
		if (item == null) {
			this.loadError = "No hay imágenes configuradas para esta placa.";
			return;
		}
		this.loadError = "";

		if (!item.isVideo()) {
			try (InputStream in = Files.newInputStream(item.path())) {
				NativeImage img = NativeImage.read(in);
				this.imageWidth = img.getWidth();
				this.imageHeight = img.getHeight();
				this.activeTexture = new DynamicTexture(() -> "sparky_media_photo", img);
				Minecraft mc = Minecraft.getInstance();
				mc.getTextureManager().register(MEDIA_TEX_ID, this.activeTexture);
				this.textureRegistered = true;
			} catch (Exception e) {
				this.loadError = "No se pudo cargar la foto: " + e.getMessage();
			}
			return;
		}

		// Cargar secuencia de fotogramas PNG en segundo plano para no congelar el hilo gráfico
		final int token = ++this.clipLoadToken;
		this.clipLoading = true;
		Path dir = item.path();
		Thread loader = new Thread(() -> {
			List<NativeImage> decoded = new ArrayList<>();
			try (Stream<Path> stream = Files.list(dir)) {
				List<Path> framePaths = stream
					.filter(p -> p.getFileName().toString().toLowerCase(Locale.ROOT).endsWith(".png"))
					.sorted(Comparator.comparing(p -> p.getFileName().toString()))
					.toList();
				for (Path fp : framePaths) {
					if (token != this.clipLoadToken || this.closed) {
						closeImages(decoded);
						return;
					}
					try (InputStream in = Files.newInputStream(fp)) {
						decoded.add(NativeImage.read(in));
					}
				}
			} catch (Exception e) {
				closeImages(decoded);
				Minecraft.getInstance().execute(() -> {
					if (token == this.clipLoadToken && !this.closed) {
						this.clipLoading = false;
						this.loadError = "Error al cargar el clip de vídeo: " + e.getMessage();
					}
				});
				return;
			}

			Minecraft.getInstance().execute(() -> {
				if (token != this.clipLoadToken || this.closed) {
					closeImages(decoded);
					return;
				}
				attachVideoFrames(decoded);
			});
		}, "sparky-media-loader");
		loader.setDaemon(true);
		loader.start();
	}

	private void attachVideoFrames(List<NativeImage> decoded) {
		this.clipLoading = false;
		if (decoded.isEmpty()) {
			this.loadError = "El clip no contiene fotogramas PNG.";
			return;
		}
		this.videoFrames.addAll(decoded);
		NativeImage first = this.videoFrames.get(0);
		this.imageWidth = first.getWidth();
		this.imageHeight = first.getHeight();
		this.currentFrameIdx = 0;
		this.lastFrameMs = System.currentTimeMillis();

		this.activeTexture = new DynamicTexture(() -> "sparky_media_video", this.imageWidth, this.imageHeight, false);
		NativeImage target = this.activeTexture.getPixels();
		if (target != null) {
			target.copyFrom(first);
		}
		this.activeTexture.upload();
		Minecraft.getInstance().getTextureManager().register(MEDIA_TEX_ID, this.activeTexture);
		this.textureRegistered = true;
	}

	private void tickVideoPlayback(ParisMediaCatalog.MediaItem item) {
		if (!this.textureRegistered || this.activeTexture == null || !item.isVideo() || this.videoFrames.size() <= 1 || !this.playing) {
			return;
		}
		long now = System.currentTimeMillis();
		long framePeriodMs = Math.max(40L, 1000L / Math.max(1, item.fps()));
		if (now - this.lastFrameMs < framePeriodMs) {
			return;
		}
		this.lastFrameMs = now;
		this.currentFrameIdx = (this.currentFrameIdx + 1) % this.videoFrames.size();
		NativeImage src = this.videoFrames.get(this.currentFrameIdx);
		NativeImage dst = this.activeTexture.getPixels();
		if (dst != null && src.getWidth() == dst.getWidth() && src.getHeight() == dst.getHeight()) {
			dst.copyFrom(src);
			this.activeTexture.upload();
		}
	}

	private void releaseCurrentMedia() {
		this.clipLoadToken++;
		this.clipLoading = false;
		if (this.textureRegistered) {
			try {
				Minecraft.getInstance().getTextureManager().release(MEDIA_TEX_ID);
			} catch (Exception ignored) {
			}
			this.textureRegistered = false;
		}
		this.activeTexture = null;
		closeImages(this.videoFrames);
		this.videoFrames.clear();
		this.imageWidth = 0;
		this.imageHeight = 0;
		this.currentFrameIdx = 0;
	}

	private static void closeImages(List<NativeImage> imgs) {
		for (NativeImage img : imgs) {
			try {
				img.close();
			} catch (Exception ignored) {
			}
		}
	}

	private void openInBrowser() {
		ParisMediaCatalog.MediaItem item = currentItem();
		String url = item != null && !item.url().isBlank() ? item.url() : this.plaque.youtubeUrl();
		if (url == null || url.isBlank()) {
			return;
		}
		try {
			String os = System.getProperty("os.name", "").toLowerCase(Locale.ROOT);
			if (os.contains("win")) {
				new ProcessBuilder("rundll32", "url.dll,FileProtocolHandler", url).start();
			} else if (os.contains("mac")) {
				new ProcessBuilder("open", url).start();
			} else {
				new ProcessBuilder("xdg-open", url).start();
			}
			SparkySubtitleState.showNotice("🌐 Abriendo YouTube en el navegador externo...", 0xFF5CE6A0, 3000L);
		} catch (Exception e) {
			SparkySubtitleState.showNotice("No se pudo abrir el navegador: " + e.getMessage(), 0xFFFF4D4D, 3000L);
		}
	}

	@Override
	public void extractRenderState(GuiGraphicsExtractor gui, int mouseX, int mouseY, float partialTick) {
		gui.fill(this.panelLeft - 2, this.panelTop - 2, this.panelLeft + this.panelWidth + 2, this.panelTop + this.panelHeight + 2, 0xFFD9A441);
		gui.fill(this.panelLeft, this.panelTop, this.panelLeft + this.panelWidth, this.panelTop + this.panelHeight, 0xEC0D121B);

		ParisMediaCatalog.MediaItem item = currentItem();
		if (item != null) {
			tickVideoPlayback(item);
		}

		// Cabecera
		String hdr = "HISTOIRE DE PARIS · " + this.plaque.arr() + " — " + this.plaque.title();
		gui.text(this.font, hdr, this.panelLeft + 12, this.panelTop + 9, 0xFFF5C85C, true);

		int total = Math.max(1, this.plaque.items().size());
		String badge = (item != null && item.isVideo() ? "🎬 Vídeo " : "📷 Foto ")
			+ (Math.min(this.itemIndex + 1, total)) + " / " + total;
		int badgeW = this.font.width(badge);
		gui.text(this.font, badge, this.panelLeft + this.panelWidth - badgeW - 12, this.panelTop + 9, 0xFF8BE9FD, true);
		gui.fill(this.panelLeft + 10, this.panelTop + 22, this.panelLeft + this.panelWidth - 10, this.panelTop + 23, 0x44F5C85C);

		// Área de imagen / vídeo
		int viewLeft = this.panelLeft + 12;
		int viewTop = this.panelTop + 28;
		int viewW = this.panelWidth - 24;
		int viewH = Math.max(110, this.panelHeight - 118);
		gui.fill(viewLeft, viewTop, viewLeft + viewW, viewTop + viewH, 0xFF070A10);
		gui.outline(viewLeft, viewTop, viewW, viewH, 0xFF2B3548);

		if (this.textureRegistered && this.imageWidth > 0 && this.imageHeight > 0) {
			float scale = Math.min((viewW - 6) / (float) this.imageWidth, (viewH - 6) / (float) this.imageHeight);
			int drawW = Math.max(1, Math.round(this.imageWidth * scale));
			int drawH = Math.max(1, Math.round(this.imageHeight * scale));
			int drawX = viewLeft + (viewW - drawW) / 2;
			int drawY = viewTop + (viewH - drawH) / 2;
			gui.blit(MEDIA_TEX_ID, drawX, drawY, drawX + drawW, drawY + drawH, 0.0f, 1.0f, 0.0f, 1.0f);

			if (item != null && item.isVideo() && this.videoFrames.size() > 1) {
				float prog = (this.currentFrameIdx + 1) / (float) this.videoFrames.size();
				int barY = drawY + drawH - 2;
				gui.fill(drawX, barY, drawX + drawW, barY + 2, 0x66000000);
				gui.fill(drawX, barY, drawX + Math.max(2, Math.round(drawW * prog)), barY + 2, 0xFFF5C85C);
			}
		} else if (this.clipLoading) {
			gui.centeredText(this.font, "Cargando clip de vídeo real de París...", viewLeft + viewW / 2, viewTop + viewH / 2 - 4, 0xFF8BE9FD);
		} else if (!this.loadError.isEmpty()) {
			gui.centeredText(this.font, this.loadError, viewLeft + viewW / 2, viewTop + viewH / 2 - 4, 0xFFFF6B6B);
		}

		// Pie informativo (título + descripción + fuente)
		int textY = viewTop + viewH + 7;
		if (item != null) {
			gui.text(this.font, item.title(), this.panelLeft + 12, textY, 0xFFFFE082, true);
			textY += 12;
			List<FormattedCharSequence> wrapped = this.font.split(FormattedText.of(item.caption()), this.panelWidth - 24);
			int maxLines = Math.min(3, wrapped.size());
			for (int i = 0; i < maxLines; i++) {
				gui.text(this.font, wrapped.get(i), this.panelLeft + 12, textY, 0xFFE6ECF2, true);
				textY += 10;
			}
			if (!item.credit().isBlank()) {
				gui.text(this.font, item.credit(), this.panelLeft + 12, textY + 2, 0xFF8A95A5, false);
			}
		}

		super.extractRenderState(gui, mouseX, mouseY, partialTick);
	}

	@Override
	public boolean keyPressed(KeyEvent event) {
		int key = event.key();
		if (key == InputConstants.KEY_LEFT || key == InputConstants.KEY_A) {
			stepItem(-1);
			return true;
		}
		if (key == InputConstants.KEY_RIGHT || key == InputConstants.KEY_D) {
			stepItem(1);
			return true;
		}
		if (key == InputConstants.KEY_SPACE) {
			togglePlay();
			return true;
		}
		return super.keyPressed(event);
	}

	@Override
	public void onClose() {
		viewerOpen = false;
		this.closed = true;
		releaseCurrentMedia();
		super.onClose();
	}
}
