package io.github.outkast.sparky;

import net.fabricmc.fabric.api.client.rendering.v1.hud.HudElementRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.hud.VanillaHudElements;
import net.minecraft.client.DeltaTracker;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.network.chat.FormattedText;
import net.minecraft.resources.Identifier;
import net.minecraft.util.FormattedCharSequence;

import java.util.List;

/**
 * Clean, cinema-grade client subtitle overlay rendered cleanly above the hotbar,
 * tracking Kokoro TTS playback in real time without overflowing or mixing HUD text.
 */
public final class SparkySubtitleHud {
	private static final Identifier HUD_LAYER_ID = Identifier.fromNamespaceAndPath("sparky", "paris_subtitles");
	private static final float DIALOGUE_SCALE = 1.05f;
	private static final float NOTICE_SCALE = 0.92f;

	private SparkySubtitleHud() {
	}

	public static void register() {
		HudElementRegistry.attachElementAfter(
			VanillaHudElements.HOTBAR,
			HUD_LAYER_ID,
			SparkySubtitleHud::render
		);
	}

	private static void render(GuiGraphicsExtractor gui, DeltaTracker deltaTracker) {
		Minecraft mc = Minecraft.getInstance();
		if (mc == null || mc.player == null) {
			return;
		}
		SparkySubtitleState.Snapshot snap = SparkySubtitleState.snapshot();
		boolean hideProx = ParisMediaScreen.isViewerOpen();
		if (!snap.dialogueActive() && !snap.noticeActive() && (!snap.proximityActive() || hideProx)) {
			return;
		}

		Font font = mc.font;
		int screenW = gui.guiWidth();
		int screenH = gui.guiHeight();
		if (screenW <= 64 || screenH <= 64) {
			return;
		}

		if (snap.dialogueActive()) {
			renderDialogueBox(gui, font, screenW, screenH, snap);
		} else if (snap.noticeActive()) {
			renderNoticePill(gui, font, screenW, screenH, snap.noticeText(), snap.noticeAccentArgb());
		} else if (snap.proximityActive() && !hideProx) {
			renderNoticePill(gui, font, screenW, screenH, snap.proximityText(), snap.proximityAccentArgb());
		}
	}

	private static void renderDialogueBox(
		GuiGraphicsExtractor gui,
		Font font,
		int screenW,
		int screenH,
		SparkySubtitleState.Snapshot snap
	) {
		int maxBoxW = Math.max(200, Math.min(440, (int) (screenW * 0.68f)));
		int maxTextW = Math.max(120, Math.round((maxBoxW - 18) / DIALOGUE_SCALE));

		String header = snap.role().isBlank() ? snap.speaker() : snap.speaker() + " · " + snap.role();
		List<FormattedCharSequence> lines = font.split(FormattedText.of(snap.displayText()), maxTextW);
		if (lines.isEmpty()) {
			return;
		}

		int widestUnscaled = font.width(header);
		for (FormattedCharSequence line : lines) {
			widestUnscaled = Math.max(widestUnscaled, font.width(line));
		}

		int boxW = Math.max(130, Math.min(maxBoxW, Math.round(widestUnscaled * DIALOGUE_SCALE) + 18));
		int contentH = Math.round((13 + lines.size() * 11) * DIALOGUE_SCALE) + 8;
		int boxX = (screenW - boxW) / 2;
		int boxY = Math.max(8, screenH - 42 - contentH);

		gui.fill(boxX, boxY, boxX + boxW, boxY + contentH, 0xCC0E1117);
		gui.fill(boxX, boxY, boxX + boxW, boxY + 1, 0x26FFFFFF);
		gui.fill(boxX, boxY, boxX + 2, boxY + contentH, snap.accentArgb());

		gui.pose().pushMatrix();
		gui.pose().translate(boxX + 8.0f, boxY + 5.0f);
		gui.pose().scale(DIALOGUE_SCALE, DIALOGUE_SCALE);

		gui.text(font, header, 0, 0, snap.accentArgb(), true);
		int y = 13;
		for (FormattedCharSequence line : lines) {
			gui.text(font, line, 0, y, 0xFFF3F5F8, true);
			y += 11;
		}
		gui.pose().popMatrix();
	}

	private static void renderNoticePill(
		GuiGraphicsExtractor gui,
		Font font,
		int screenW,
		int screenH,
		String notice,
		int accentArgb
	) {
		int maxBoxW = Math.max(180, Math.min(360, (int) (screenW * 0.58f)));
		int maxTextW = Math.max(100, Math.round((maxBoxW - 16) / NOTICE_SCALE));
		List<FormattedCharSequence> lines = font.split(FormattedText.of(notice), maxTextW);
		if (lines.isEmpty()) {
			return;
		}
		int widest = 0;
		for (FormattedCharSequence l : lines) {
			widest = Math.max(widest, font.width(l));
		}
		int boxW = Math.min(maxBoxW, Math.round(widest * NOTICE_SCALE) + 16);
		int boxH = Math.round((lines.size() * 11) * NOTICE_SCALE) + 8;
		int boxX = (screenW - boxW) / 2;
		int boxY = Math.max(8, screenH - 40 - boxH);

		gui.fill(boxX, boxY, boxX + boxW, boxY + boxH, 0xB80E141C);
		gui.fill(boxX, boxY, boxX + 2, boxY + boxH, accentArgb);

		gui.pose().pushMatrix();
		gui.pose().translate(boxX + 8.0f, boxY + 4.0f);
		gui.pose().scale(NOTICE_SCALE, NOTICE_SCALE);
		int y = 0;
		for (FormattedCharSequence l : lines) {
			gui.text(font, l, 0, y, 0xFFE6F4FA, true);
			y += 11;
		}
		gui.pose().popMatrix();
	}
}
