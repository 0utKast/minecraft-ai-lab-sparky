package io.github.outkast.sparky;

import com.mojang.blaze3d.platform.InputConstants;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.input.KeyEvent;
import net.minecraft.client.multiplayer.ClientPacketListener;
import net.minecraft.network.chat.Component;

import java.util.List;

/**
 * Controller- and mouse-friendly 1-Click Command Panel sending natural-language orders or slash commands to S.P.A.R.K.Y.
 */
public final class SparkyCommandScreen extends Screen {
	private record PresetAction(String label, String payload) {
	}

	private record TabCategory(String title, String subtitle, List<PresetAction> presets) {
	}

	private static final List<TabCategory> TABS = List.of(
		new TabCategory(
			"Arranque y Flota",
			"Extracción continua hasta 128 bloques, replantado automático y parte del Orquestador",
			List.of(
				new PresetAction(
					"Arranque 1-Click: Leñador + 4 Cofres",
					"Sparky, pon al dron leñador en modo continuo y en cuanto haya madera que el dron constructor monte el almacén con 4 cofres dobles."
				),
				new PresetAction(
					"Leñador Continuo (128m + replanta)",
					"Sparky, pon al dron leñador en modo continuo para talar y replantar."
				),
				new PresetAction(
					"Minero Piedra Continuo",
					"Sparky, pon al dron minero en modo continuo para sacar piedra."
				),
				new PresetAction(
					"Minero Carbón y Hierro",
					"Sparky, manda al dron minero a recoger carbón y hierro."
				),
				new PresetAction(
					"Consultar Parte de Flota y Cofres",
					"/sparky flota"
				),
				new PresetAction(
					"Detener Drones Extractores",
					"Sparky, para de recoger."
				)
			)
		),
		new TabCategory(
			"Almacén y Terreno",
			"Dron Constructor (cofres escalables) y Dron Terraformador desde tu posición actual",
			List.of(
				new PresetAction(
					"Montar Almacén (Mesa + 4 Cofres Dobles)",
					"Sparky, construye la estación de almacén con mesa y 4 cofres dobles delante de mí."
				),
				new PresetAction(
					"Ampliar Almacén (+2 Cofres Dobles)",
					"Sparky, amplía los cofres de la base con 2 cofres dobles más."
				),
				new PresetAction(
					"Terraformador: Aplanar 15x15 Aquí",
					"Sparky, pide al terraformador que aplane un solar de 15x15 delante de mí."
				),
				new PresetAction(
					"Terraformador: Aplanar 31x31 Aquí",
					"Sparky, pide al terraformador que aplane un solar de 31x31 delante de mí."
				),
				new PresetAction(
					"Terraformador: Aplanar 41x41 (Máx)",
					"Sparky, pide al terraformador que aplane un solar de 41x41 delante de mí."
				),
				new PresetAction(
					"Iluminar Alrededor con Antorchas",
					"Sparky, ilumina mi zona alrededor con antorchas."
				),
				new PresetAction(
					"Rellenar Simas 25x25 Aquí",
					"Sparky, pide al terraformador que rellene las simas y hundimientos en 25x25 delante de mí."
				),
				new PresetAction(
					"Rellenar Simas 41x41 (Máx)",
					"Sparky, pide al terraformador que rellene las simas y hundimientos en 41x41 delante de mí."
				)
			)
		),
		new TabCategory(
			"Vivienda y Obras",
			"Edificios y amueblado con el Dron Constructor usando la madera de tus cofres",
			List.of(
				new PresetAction(
					"Construir Vivienda Grande 9x9",
					"Sparky, construye la vivienda principal delante de mí."
				),
				new PresetAction(
					"Amueblar Todo (Salón+Dorm.+Taller)",
					"Sparky, amuebla el salón, el dormitorio y el taller de la casa."
				),
				new PresetAction(
					"Amueblar Solo el Salón",
					"Sparky, amuebla el salón de la casa."
				),
				new PresetAction(
					"Construir Torre de Vigilancia",
					"Sparky, construye una torre de vigilancia delante de mí."
				),
				new PresetAction(
					"Construir Puente de Madera",
					"Sparky, construye un puente delante de mí."
				),
				new PresetAction(
					"Deshacer Última Construcción",
					"/sparky deshacer"
				)
			)
		),
		new TabCategory(
			"Cultivos y Útiles",
			"Invernadero 11x9, Dron Agricultor en patrulla continua y herramientas del Artesano",
			List.of(
				new PresetAction(
					"Invernadero 11x9 + Agricultor Patrulla",
					"Sparky, construye el invernadero delante de mí y deja al dron agricultor en patrulla continua."
				),
				new PresetAction(
					"Construir Huerto Vallado 7x7",
					"Sparky, construye un huerto vallado delante de mí."
				),
				new PresetAction(
					"Agricultor Patrulla Continua",
					"Sparky, manda al dron agricultor en patrulla continua sobre los cultivos."
				),
				new PresetAction(
					"Detener Dron Agricultor",
					"Sparky, para al dron agricultor."
				),
				new PresetAction(
					"Fabricar Pico y Hacha de Piedra",
					"Sparky, fabrica un pico de piedra y un hacha de piedra."
				),
				new PresetAction(
					"Velocidad/Salto: Cambiar Modo",
					"/sparky velocidad"
				)
			)
		)
	);

	private int selectedTab = 0;
	private EditBox customInput;
	private int panelLeft;
	private int panelTop;
	private int panelWidth;
	private int panelHeight;

	public SparkyCommandScreen() {
		super(Component.literal("S.P.A.R.K.Y. — Panel de Mando"));
	}

	@Override
	public boolean isPauseScreen() {
		return false;
	}

	@Override
	protected void init() {
		this.clearWidgets();
		this.panelWidth = Math.min(440, this.width - 24);
		this.panelHeight = 252;
		this.panelLeft = (this.width - this.panelWidth) / 2;
		this.panelTop = Math.max(14, (this.height - this.panelHeight) / 2);

		int gap = 6;
		int tabWidth = (this.panelWidth - 24 - (gap * 3)) / 4;
		int tabY = this.panelTop + 34;
		for (int i = 0; i < TABS.size(); i++) {
			final int idx = i;
			String prefix = (i == this.selectedTab) ? "> " : "";
			addRenderableWidget(
				Button.builder(Component.literal(prefix + TABS.get(i).title()), btn -> {
					this.selectedTab = idx;
					this.init();
				})
					.bounds(this.panelLeft + 12 + i * (tabWidth + gap), tabY, tabWidth, 20)
					.build()
			);
		}

		List<PresetAction> presets = TABS.get(this.selectedTab).presets();
		int colW = (this.panelWidth - 24 - gap) / 2;
		int gridTop = this.panelTop + 78;
		for (int i = 0; i < presets.size(); i++) {
			PresetAction preset = presets.get(i);
			int col = i % 2;
			int row = i / 2;
			int x = this.panelLeft + 12 + col * (colW + gap);
			int y = gridTop + row * 28;
			addRenderableWidget(
				Button.builder(Component.literal(preset.label()), btn -> dispatchAndClose(preset.payload()))
					.bounds(x, y, colW, 22)
					.build()
			);
		}

		int bottomY = this.panelTop + this.panelHeight - 34;
		int sendW = 60;
		int closeW = 54;
		int inputW = this.panelWidth - 24 - sendW - closeW - (gap * 2);
		this.customInput = new EditBox(
			this.font,
			this.panelLeft + 12,
			bottomY,
			inputW,
			20,
			Component.literal("Orden libre para Sparky")
		);
		this.customInput.setMaxLength(240);
		this.customInput.setHint(Component.literal("Escribe orden libre para Qwen 4..."));
		addRenderableWidget(this.customInput);

		addRenderableWidget(
			Button.builder(Component.literal("Enviar"), btn -> {
				String text = this.customInput != null ? this.customInput.getValue().trim() : "";
				if (!text.isEmpty()) {
					dispatchAndClose(text);
				}
			})
				.bounds(this.panelLeft + 12 + inputW + gap, bottomY, sendW, 20)
				.build()
		);

		addRenderableWidget(
			Button.builder(Component.literal("Cerrar"), btn -> this.onClose())
				.bounds(this.panelLeft + 12 + inputW + gap + sendW + gap, bottomY, closeW, 20)
				.build()
		);
	}

	@Override
	public void extractRenderState(GuiGraphicsExtractor graphics, int mouseX, int mouseY, float a) {
		graphics.fill(this.panelLeft - 2, this.panelTop - 2, this.panelLeft + this.panelWidth + 2, this.panelTop + this.panelHeight + 2, 0xFF28B5E8);
		graphics.fill(this.panelLeft, this.panelTop, this.panelLeft + this.panelWidth, this.panelTop + this.panelHeight, 0xE6101824);
		graphics.centeredText(
			this.font,
			"S.P.A.R.K.Y. v0.9.3 — Panel de Mando (1 Click)",
			this.panelLeft + this.panelWidth / 2,
			this.panelTop + 10,
			0xFF5EEAD4
		);
		graphics.centeredText(
			this.font,
			TABS.get(this.selectedTab).subtitle(),
			this.panelLeft + this.panelWidth / 2,
			this.panelTop + 60,
			0xFFCBD5E1
		);
		super.extractRenderState(graphics, mouseX, mouseY, a);
	}

	@Override
	public boolean keyPressed(KeyEvent event) {
		if ((event.key() == InputConstants.KEY_RETURN || event.key() == InputConstants.KEY_NUMPADENTER)
			&& this.customInput != null && this.customInput.isFocused()) {
			String text = this.customInput.getValue().trim();
			if (!text.isEmpty()) {
				dispatchAndClose(text);
				return true;
			}
		}
		return super.keyPressed(event);
	}

	private void dispatchAndClose(String payload) {
		if (payload == null || payload.isBlank()) {
			return;
		}
		Minecraft mc = Minecraft.getInstance();
		ClientPacketListener conn = mc.getConnection();
		if (conn != null) {
			String clean = payload.trim();
			if (clean.startsWith("/")) {
				conn.sendCommand(clean.substring(1));
			} else {
				conn.sendChat(clean);
			}
		}
		this.onClose();
	}
}
