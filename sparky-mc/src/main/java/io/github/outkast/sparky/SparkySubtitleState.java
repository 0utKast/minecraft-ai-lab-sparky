package io.github.outkast.sparky;

/**
 * Shared thread-safe subtitle & brief toast state rendered smoothly by the client HUD
 * in real-time synchronization with Kokoro TTS playback.
 */
public final class SparkySubtitleState {
	public record Snapshot(
		boolean dialogueActive,
		String speaker,
		String role,
		int accentArgb,
		String displayText,
		boolean noticeActive,
		String noticeText,
		int noticeAccentArgb,
		boolean proximityActive,
		String proximityText,
		int proximityAccentArgb
	) {
	}

	private static final Object LOCK = new Object();

	private static boolean dialogueActive = false;
	private static String speakerName = "";
	private static String roleTitle = "";
	private static int accentColorArgb = 0xFFFFAA00;
	private static String fullText = "";
	private static String activeSentence = "";
	private static long minUntilMs = 0L;
	private static long maxUntilMs = 0L;
	private static boolean ttsStartedSpeaking = false;
	private static long holdUntilMs = 0L;

	private static boolean noticeActive = false;
	private static String noticeText = "";
	private static int noticeAccentArgb = 0xFF5CE6A0;
	private static long noticeUntilMs = 0L;

	private static String proximityHintText = "";
	private static int proximityHintAccentArgb = 0xFFF5C85C;

	private SparkySubtitleState() {
	}

	public static void showDialogue(String speaker, String role, int accentArgb, String text, double estSeconds) {
		long now = System.currentTimeMillis();
		String clean = text == null ? "" : text.trim();
		String initial = extractFirstSentence(clean);
		long estMs = Math.max(8000L, Math.round(estSeconds * 1000.0));
		long capMs = Math.max(estMs + 22000L, 48000L);
		synchronized (LOCK) {
			dialogueActive = !clean.isEmpty();
			speakerName = speaker == null ? "" : speaker.trim();
			roleTitle = role == null ? "" : role.trim();
			accentColorArgb = accentArgb;
			fullText = clean;
			activeSentence = initial.isEmpty() ? clean : initial;
			minUntilMs = now + estMs;
			maxUntilMs = now + capMs;
			ttsStartedSpeaking = false;
			holdUntilMs = 0L;
			noticeActive = false;
		}
	}

	public static void updateFromTts(boolean speaking, String sentence) {
		long now = System.currentTimeMillis();
		synchronized (LOCK) {
			if (!dialogueActive) {
				return;
			}
			if (speaking) {
				ttsStartedSpeaking = true;
				holdUntilMs = 0L;
				if (sentence != null && !sentence.isBlank()) {
					activeSentence = sentence.trim();
				}
			} else if (ttsStartedSpeaking || now >= minUntilMs) {
				if (holdUntilMs == 0L) {
					holdUntilMs = now + 1600L;
				}
			}
		}
	}

	public static boolean isDialogueActive() {
		synchronized (LOCK) {
			if (!dialogueActive) {
				return false;
			}
			long now = System.currentTimeMillis();
			if ((holdUntilMs > 0L && now >= holdUntilMs) || now >= maxUntilMs) {
				clearLocked();
				return false;
			}
			return true;
		}
	}

	public static void showNotice(String text, long durationMs) {
		showNotice(text, 0xFF5CE6A0, durationMs);
	}

	public static void showNotice(String text, int accentArgb, long durationMs) {
		long now = System.currentTimeMillis();
		String clean = text == null ? "" : text.trim();
		synchronized (LOCK) {
			if (clean.isEmpty()) {
				noticeActive = false;
				noticeText = "";
				return;
			}
			noticeActive = true;
			noticeText = clean;
			noticeAccentArgb = accentArgb;
			noticeUntilMs = now + Math.max(1200L, durationMs);
		}
	}

	public static void clearDialogue() {
		synchronized (LOCK) {
			clearLocked();
			noticeActive = false;
			noticeText = "";
		}
	}

	public static void setProximityHint(String text, int accentArgb) {
		String clean = text == null ? "" : text.trim();
		synchronized (LOCK) {
			proximityHintText = clean;
			proximityHintAccentArgb = accentArgb;
		}
	}

	public static Snapshot snapshot() {
		long now = System.currentTimeMillis();
		synchronized (LOCK) {
			if (dialogueActive) {
				if ((holdUntilMs > 0L && now >= holdUntilMs) || now >= maxUntilMs) {
					clearLocked();
				}
			}
			if (noticeActive && now >= noticeUntilMs) {
				noticeActive = false;
				noticeText = "";
			}
			String shown = activeSentence.isEmpty() ? fullText : activeSentence;
			boolean showNotice = !dialogueActive && noticeActive;
			boolean showProx = !dialogueActive && !showNotice && !proximityHintText.isEmpty();
			return new Snapshot(
				dialogueActive,
				speakerName,
				roleTitle,
				accentColorArgb,
				shown,
				showNotice,
				noticeText,
				noticeAccentArgb,
				showProx,
				proximityHintText,
				proximityHintAccentArgb
			);
		}
	}

	private static void clearLocked() {
		dialogueActive = false;
		speakerName = "";
		roleTitle = "";
		fullText = "";
		activeSentence = "";
		ttsStartedSpeaking = false;
		holdUntilMs = 0L;
	}

	private static String extractFirstSentence(String text) {
		if (text == null || text.isBlank()) {
			return "";
		}
		for (int i = 0; i < text.length(); i++) {
			char ch = text.charAt(i);
			if ((ch == '.' || ch == '!' || ch == '?') && i + 1 < text.length() && Character.isWhitespace(text.charAt(i + 1))) {
				return text.substring(0, i + 1).trim();
			}
		}
		return text.trim();
	}
}
