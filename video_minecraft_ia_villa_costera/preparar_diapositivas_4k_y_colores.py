"""Construye la secuencia curada de 28 diapositivas 4K en selected_slides_4k/ y curated_slide_colors.json.

Combina:
  - 14 láminas seleccionadas de las 4 presentaciones NotebookLM (D1..D4) a 3840x2160.
  - 14 infografías técnicas 4K nativas con la misma paleta oscura pizarra/oro/cian sobrio
    para cubrir investigación IA + Minecraft, arquitectura MCP, plano urbano 2D,
    Sociedad Viva, puente generativo /npc/chat y cierre en videotutoriales.com.
  - Muestreo automático de colores nativos de acento (curated_slide_colors.json).
  - Hojas de calibración 4K con rejilla de coordenadas en scratch.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont

VIDEO_DIR = Path(__file__).resolve().parent
REPO_ROOT = VIDEO_DIR.parent
OUT_SLIDES = VIDEO_DIR / "selected_slides_4k"
OUT_COLORS = VIDEO_DIR / "curated_slide_colors.json"
PLAN_2D_PNG = REPO_ROOT / "villa_costera" / "plan_urbano_barrios_v2.png"
SCRATCH = Path(
    r"C:\Users\educa\.gemini\antigravity\brain\360d33ad-87ec-4f79-8e26-e30f274d8c0d\scratch\calib_villa_costera"
)

W, H = 3840, 2160

DECKS = {
    "d1": "El_Nuevo_Telescopio.pdf",
    "d2": "El_Telescopio_Digital.pdf",
    "d3": "El_Telescopio_y_el_Lienzo.pdf",
    "d4": "Mirar_por_el_telescopio.pdf",
}

PDF_SLIDE_PLAN = [
    ("slide_01_portada_telescopio.png",     "d1", 1),
    ("slide_02_paradoja_era.png",           "d1", 2),
    ("slide_03_falsa_guerra_oligarcas.png", "d1", 3),
    ("slide_04_utilidad_practica.png",      "d1", 5),
    ("slide_05_histeria_digital.png",       "d1", 4),
    ("slide_06_complejo_galileo.png",       "d1", 6),
    ("slide_07_negativa_a_mirar.png",       "d1", 8),
    ("slide_08_opera_unreal.png",           "d2", 7),
    ("slide_09_gorriones_digitales.png",    "d1", 11),
    ("slide_10_minecraft_mcp_caso.png",     "d3", 13),
    ("slide_11_director_orquesta.png",      "d2", 11),
    ("slide_12_prueba_algodon_basura.png",  "d4", 15),
    ("slide_14_ecosistema_abierto.png",     "d1", 16),
    ("slide_27_paradigma_creativo.png",     "d1", 17),
]

# Paleta sobria pizarra/oro/cian armónica con D1 y D2
BG_DARK = (11, 16, 26)
CARD_BG = (19, 27, 42)
CARD_BG_ALT = (24, 34, 52)
GOLD = (212, 162, 86)
CYAN = (96, 198, 216)
TEAL = (84, 194, 152)
CORAL = (206, 114, 88)
TEXT_MAIN = (234, 238, 244)
TEXT_MUTED = (166, 178, 196)
BORDER_SUBTLE = (52, 68, 94)


def load_font(name: str, size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        Path("C:/Windows/Fonts") / name,
        Path("C:/Windows/Fonts/segoeuib.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf"),
    ]
    for p in candidates:
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


F_TITLE = load_font("segoeuib.ttf", 104)
F_SUB = load_font("segoeui.ttf", 48)
F_KICKER = load_font("consolab.ttf", 38)
F_H2 = load_font("segoeuib.ttf", 58)
F_BODY = load_font("segoeui.ttf", 44)
F_SMALL = load_font("segoeui.ttf", 36)
F_CODE = load_font("consolab.ttf", 38)
F_BIG_NUM = load_font("segoeuib.ttf", 112)


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        test = (cur + " " + w).strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_wrapped(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
    max_w: int,
    line_gap: int = 12,
) -> int:
    cur_y = y
    for line in wrap_lines(draw, text, font, max_w):
        draw.text((x, cur_y), line, font=font, fill=fill)
        bbox = draw.textbbox((0, 0), line, font=font)
        cur_y += (bbox[3] - bbox[1]) + line_gap
    return cur_y


def new_canvas(kicker: str, title: str, subtitle: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGB", (W, H), BG_DARK)
    dr = ImageDraw.Draw(im)
    # Rejilla arquitectónica tenue de fondo
    for gx in range(0, W, 240):
        dr.line([(gx, 0), (gx, H)], fill=(18, 25, 38), width=2)
    for gy in range(0, H, 240):
        dr.line([(0, gy), (W, gy)], fill=(18, 25, 38), width=2)
    # Barra superior sutil
    dr.rectangle([160, 96, 320, 108], fill=GOLD)
    dr.text((345, 80), kicker.upper(), font=F_KICKER, fill=GOLD)
    dr.text((160, 134), title, font=F_TITLE, fill=TEXT_MAIN)
    dr.text((160, 260), subtitle, font=F_SUB, fill=CYAN)
    dr.line([(160, 342), (W - 160, 342)], fill=BORDER_SUBTLE, width=3)
    return im, dr


def draw_card(
    dr: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    title: str,
    body_lines: list[str],
    accent: tuple[int, int, int] = CYAN,
    tag: str = "",
    big_stat: str = "",
) -> None:
    x1, y1, x2, y2 = box
    dr.rounded_rectangle([x1, y1, x2, y2], radius=24, fill=CARD_BG, outline=accent, width=4)
    dr.rounded_rectangle([x1 + 4, y1 + 4, x2 - 4, y1 + 16], radius=8, fill=accent)
    inner_w = (x2 - x1) - 84
    cy = y1 + 42
    if tag:
        dr.text((x1 + 42, cy), tag, font=F_KICKER, fill=accent)
        cy += 54
    if big_stat:
        dr.text((x1 + 42, cy), big_stat, font=F_BIG_NUM, fill=accent)
        cy += 132
    cy = draw_wrapped(dr, x1 + 42, cy, title, F_H2, TEXT_MAIN, inner_w, line_gap=10) + 22
    for para in body_lines:
        cy = draw_wrapped(dr, x1 + 42, cy, para, F_BODY, TEXT_MUTED, inner_w, line_gap=14) + 18


def save_slide(im: Image.Image, filename: str) -> None:
    im.save(OUT_SLIDES / filename, optimize=False)


def build_infographics() -> None:
    # 13. Drones reactivos -> Laboratorio IA + Orquestador MCP
    im, dr = new_canvas(
        "BLOQUE 02 · EVOLUCIÓN DEL CANAL",
        "De Drones Reactivos al Laboratorio Vivo de IA",
        "El salto desde órdenes puntuales dentro de la partida hasta la orquestación externa completa",
    )
    draw_card(
        dr,
        (160, 400, 1740, 1780),
        "Enfoque Inicial: Asistencia Dentro del Juego",
        [
            "• Dron Leñador, Minero, Constructor, Agricultor y Terraformador.",
            "• Interacción por chat o panel dentro de una partida cerrada.",
            "• Útil para jugar asistido, pero limitado a comandos locales y planos predefinidos.",
            "• El entorno seguía operando como un videojuego aislado.",
        ],
        accent=TEXT_MUTED,
        tag="V0.9 · FASE ANTERIOR",
    )
    # Flecha central
    dr.polygon([(1800, 1050), (1990, 1050), (1990, 990), (2090, 1090), (1990, 1190), (1990, 1130), (1800, 1130)], fill=GOLD)
    draw_card(
        dr,
        (2130, 400, 3680, 1780),
        "Nuevo Paradigma: Laboratorio Externo + MCP",
        [
            "• Orquestador externo coordinando Blender 5.3, Python, modelos locales y Minecraft en vivo.",
            "• Inspección de alturas, voxelización multicolor exacta y validación peatonal BFS 3D.",
            "• Arquitectura urbana iterativa y primeras comunidades multi-agente persistentes.",
            "• Base reproducible para probar líneas científicas reales en escritorio.",
        ],
        accent=GOLD,
        tag="V0.11 · SALTO ACTUAL",
    )
    dr.text((160, 1920), "Disparador del cambio: análisis de Dream-Cubed (NYU & Sakana AI, Tom's Hardware) + protocolo MCP", font=F_CODE, fill=TEAL)
    save_slide(im, "slide_13_drones_a_laboratorio.png")

    # 15. Radar de los 5 Proyectos de Investigación (2024-2026)
    im, dr = new_canvas(
        "BLOQUE 03 · RADAR CIENTÍFICO 2024–2026",
        "5 Líneas de Investigación IA + Minecraft y Cómo Probarlas",
        "Cada enfoque experimental conectado a una ruta concreta en nuestro PC local",
    )
    radar_items = [
        ("01 · DIFUSIÓN 3D VÓXEL", "Dream-Cubed (NYU & Sakana AI)", "Bloques 32×32×32 (MD4 / DDPM). Prueba local: pesos Hugging Face + inyección HTTP.", GOLD),
        ("02 · WORLD MODELS", "Oasis & Oasis 3 (Decart)", "Predicción fotograma a fotograma vs. nuestra memoria geométrica persistente en bloques.", CORAL),
        ("03 · AGENTES Y ARQUITECTOS", "Voyager · MC-Bench · BuilderGPT", "Librerías de habilidades y diseño por texto. Prueba local: Qwen 4 / Ollama + topografía.", CYAN),
        ("04 · URBANISMO Y TEXT-TO-3D", "GDMC · TRELLIS.2 · Blender 5.3", "Pueblos adaptados al relieve + escultura 3D voxelizada fielmente (Villa Costera).", TEAL),
        ("05 · SOCIEDADES MULTI-AGENTE", "Project Sid (Altera / PIANO) · Civ50", "De 10 a 1.000 agentes con oficios y normas. Base viva hoy con 7 ciudadanos y /npc/chat.", GOLD),
    ]
    y_cur = 390
    for tag, ttl, desc, col in radar_items:
        dr.rounded_rectangle([160, y_cur, W - 160, y_cur + 285], radius=20, fill=CARD_BG, outline=col, width=3)
        dr.rounded_rectangle([185, y_cur + 30, 860, y_cur + 96], radius=12, fill=col)
        dr.text((210, y_cur + 42), tag, font=F_KICKER, fill=BG_DARK)
        dr.text((900, y_cur + 28), ttl, font=F_H2, fill=TEXT_MAIN)
        draw_wrapped(dr, 900, y_cur + 112, desc, F_BODY, TEXT_MUTED, W - 1100)
        y_cur += 322
    save_slide(im, "slide_15_radar_5_proyectos.png")

    # 16. Dream-Cubed
    im, dr = new_canvas(
        "LÍNEA 1 · GENERACIÓN NATIVA DE BLOQUES",
        "Dream-Cubed: Difusión 3D Discreta y Continua",
        "Universidad de Nueva York (NYU) & Sakana AI — Publicado en NeurIPS (Código y pesos abiertos)",
    )
    draw_card(dr, (160, 410, 1280, 1520), "Resolución Real en Bloques", [
        "• Opera directamente sobre decenas de miles de millones de vóxeles (no píxeles 2D).",
        "• Volúmenes nativos de 32 × 32 × 32 bloques.",
        "• Modelos públicos en Hugging Face: DreamCubedDP4, DP2 y CP2.",
    ], accent=GOLD, tag="ARQUITECTURA", big_stat="32³")
    draw_card(dr, (1360, 410, 2480, 1520), "Inpainting y Outpainting 3D", [
        "• Seleccionas o vacías una zona del mundo real y el modelo completa terreno o estructuras coherentes con el bioma.",
        "• Combina difusión discreta MD4 y continua DDPM / DiT.",
    ], accent=CYAN, tag="CAPACIDADES")
    draw_card(dr, (2560, 410, 3680, 1520), "Cómo Probarlo en Tu PC", [
        "1. Clonar SakanaAI/DreamCubed en Python.",
        "2. Cargar checkpoint DP4/CP2 en nuestra GPU local.",
        "3. Inyectar el chunk 32³ generado directamente al mundo vivo vía puerto HTTP 8766.",
    ], accent=TEAL, tag="RUTA LOCAL")
    dr.text((160, 1660), "Repositorio oficial: github.com/SakanaAI/DreamCubed  |  Frente al vídeo efímero, genera geometría real.", font=F_CODE, fill=GOLD)
    save_slide(im, "slide_16_dream_cubed.png")

    # 17. Oasis World Models vs Memoria Geométrica
    im, dr = new_canvas(
        "LÍNEA 2 · WORLD MODELS VS. GEOMETRÍA PERSISTENTE",
        "Oasis / Oasis 3 (Decart) frente a Mundo en Vóxeles Reales",
        "Por qué elegimos preservar el estado físico en Minecraft frente a la alucinación cuadro a cuadro",
    )
    draw_card(dr, (160, 420, 1840, 1740), "World Models en Tiempo Real (Oasis / Oasis 3)", [
        "• Prescinden por completo del motor clásico del juego.",
        "• Predicen el siguiente fotograma píxel a píxel a partir de teclado y ratón.",
        "• Gran avance para robótica e investigación de baja latencia.",
        "• Limitación clave: sin memoria geométrica, el entorno muta al girar la cámara.",
    ], accent=CORAL, tag="PREDICCIÓN DE PÍXELES")
    draw_card(dr, (1980, 420, 3680, 1740), "Nuestro Enfoque: Modelos + Memoria Geométrica", [
        "• Los modelos y agentes operan sobre coordenadas reales y BlockStates persistentes.",
        "• Cada puerto, barco, plaza y edificio permanece exactamente igual al día siguiente.",
        "• Historial de deshacer (undo) y validación física real dentro del servidor Fabric.",
    ], accent=TEAL, tag="PERSISTENCIA REAL EN MINECRAFT")
    save_slide(im, "slide_17_oasis_world_models.png")

    # 18. Voyager & MC-Bench
    im, dr = new_canvas(
        "LÍNEA 3 · AGENTES Y ARQUITECTOS POR TEXTO LIBRE",
        "Voyager, MC-Bench y BuilderGPT en Escritorio Local",
        "De librerías automáticas de habilidades a diseño paramétrico guiado por topografía",
    )
    draw_card(dr, (160, 420, 1840, 1740), "Referentes Científicos", [
        "• Voyager (NVIDIA, Caltech y Stanford): agente de aprendizaje continuo que acumula habilidades verificadas.",
        "• MC-Bench & BuilderGPT: traducción de lenguaje natural libre a estructuras espaciales inéditas sin plantillas rígidas.",
    ], accent=CYAN, tag="VOYAGER · MC-BENCH")
    draw_card(dr, (1980, 420, 3680, 1740), "Prueba Directa con Qwen 4 y Ollama", [
        "• Extraemos la matriz topográfica de alturas reales alrededor del jugador.",
        "• Qwen 4 u Ollama proponen geometría paramétrica o primitivas adaptadas a la cota exacta.",
        "• Validación matemática de colisiones antes de colocar un solo bloque.",
    ], accent=GOLD, tag="EJECUCIÓN LOCAL")
    save_slide(im, "slide_18_voyager_mcbench.png")

    # 19. GDMC + TRELLIS.2 + Blender
    im, dr = new_canvas(
        "LÍNEA 4 · URBANISMO ORGÁNICO Y ESCULTURA 3D",
        "GDMC, TRELLIS.2 y Pipeline Blender 5.3 → Vóxel Exacto",
        "Romper el cubo repetitivo respetando la costa, la pendiente y el color de cada material",
    )
    draw_card(dr, (160, 420, 1280, 1720), "Urbanismo Orgánico (GDMC)", [
        "• Analiza costas, pendientes y calas en lugar de aplanar rectángulos artificiales.",
        "• Integra el asentamiento con el relieve natural.",
    ], accent=TEAL, tag="GDMC")
    draw_card(dr, (1360, 420, 2480, 1720), "Escultura Text-to-3D (TRELLIS.2)", [
        "• Generación abierta bajo licencia MIT desde texto o imagen a malla tridimensional.",
        "• Ideal para encargar monumentos, estatuas o navíos inéditos.",
    ], accent=CYAN, tag="TEXT-TO-3D")
    draw_card(dr, (2560, 420, 3680, 1720), "Blender 5.3 + Voxelización", [
        "• Materiales nombrados como mc_stone_bricks o mc_oxidized_copper.",
        "• Fidelidad cromática exacta en la conversión a bloques de Villa Costera.",
    ], accent=GOLD, tag="EN PRODUCCIÓN HOY")
    save_slide(im, "slide_19_gdmc_trellis_blender.png")

    # 20. Project Sid / PIANO / Civ50
    im, dr = new_canvas(
        "LÍNEA 5 · CIVILIZACIONES MULTI-AGENTE EMERGENTES",
        "Project Sid (Altera / PIANO), Smallville y Civ50",
        "Cuando decenas o cientos de agentes dejan de ser decorado mudo para formar sociedad",
    )
    draw_card(dr, (160, 420, 1840, 1740), "Hitos en Investigación Multi-Agente", [
        "• Evolución desde Smallville (Stanford) hasta Project Sid con la arquitectura PIANO (Parallel Information Aggregation via Neural Orchestration).",
        "• Pruebas de entre 10 y 1.000 agentes autónomos repartiendo oficios, comerciando y redactando leyes.",
        "• Evaluaciones recientes como Civ50 miden su capacidad de cooperación sostenida.",
    ], accent=GOLD, tag="PROJECT SID & PIANO")
    draw_card(dr, (1980, 420, 3680, 1740), "Aterrizaje Práctico en Villa Costera", [
        "• Desactivamos el comportamiento errático estándar para dotar de agenda e identidad a 7 vecinos.",
        "• Entregas entre oficios, encuentros con memoria episódica e interacción real con el jugador.",
        "• Primer peldaño abierto hacia respuestas generativas en vivo.",
    ], accent=TEAL, tag="NUESTRO LABORATORIO")
    save_slide(im, "slide_20_project_sid_piano.png")

    # 21. Arquitectura Orquestador del Orquestador
    im, dr = new_canvas(
        "BLOQUE 04 · ARQUITECTURA DE CONTROL",
        "El Orquestador del Orquestador sobre Minecraft 26.3",
        "Capas conectadas desde Antigravity hasta el hilo principal de Fabric y los modelos locales",
    )
    layers = [
        ("CAPA 4 · ORQUESTADOR EXTERNO", "Antigravity + Memoria Persistente en 4 Capas + Blender 5.3 + Validación Python", GOLD),
        ("CAPA 3 · MODEL CONTEXT PROTOCOL", "Servidor MCP de Minecraft: 17 herramientas directas (relieve, bloques, vóxel, sociedad)", CYAN),
        ("CAPA 2 · PUENTE HTTP EN FABRIC", "SparkyMod v0.11.0 (puerto 8766): lotes de 32.768 bloques, pila undo, cámara y ciudadanos", TEAL),
        ("CAPA 1 · CEREBRO LOCAL PYTHON", "Servidor en puerto 8765: Qwen 4 (llama-server) + Ollama + voz Kokoro + ruta /npc/chat", CORAL),
    ]
    y_l = 410
    for l_tag, l_desc, col in layers:
        dr.rounded_rectangle([220, y_l, W - 220, y_l + 295], radius=22, fill=CARD_BG, outline=col, width=4)
        dr.text((280, y_l + 38), l_tag, font=F_KICKER, fill=col)
        draw_wrapped(dr, 280, y_l + 106, l_desc, F_H2, TEXT_MAIN, W - 560, line_gap=10)
        y_l += 342
    dr.text((220, 1840), "Referencias O'Reilly: Kyle Stratis (AI Agents with MCP) · Mehmet Ozkaya (Agentic AI Architectures with MCP)", font=F_CODE, fill=GOLD)
    save_slide(im, "slide_21_arquitectura_orquestador.png")

    # 22. Tres Pilares de Ingeniería
    im, dr = new_canvas(
        "BLOQUE 04 · RIGOR TÉCNICO ANTES DE INYECTAR",
        "Tres Pilares Frente a la Improvisación",
        "Por qué ningún edificio de Villa Costera se envía a ciegas al mundo en vivo",
    )
    draw_card(dr, (160, 420, 1280, 1740), "1. Blender 5.3 + Exactitud mc_*", [
        "• Cada material lleva su identificador real de Minecraft.",
        "• Exportación estándar OBJ+MTL convertida en vóxeles con conservación cromática real.",
    ], accent=GOLD, tag="DISEÑO 3D", big_stat="01")
    draw_card(dr, (1360, 420, 2480, 1740), "2. Simulación y BFS Peatonal 3D", [
        "• Pruebas fuera de línea sin llamadas HTTP previas.",
        "• Cero colisiones entre fases y rutas peatonales 100 % conectadas sin zanjas.",
    ], accent=CYAN, tag="VERIFICACIÓN", big_stat="02")
    draw_card(dr, (2560, 420, 3680, 1740), "3. Memoria Persistente 4 Capas", [
        "• Registro reproducible de APIs de Minecraft 26.3 verificadas.",
        "• Lecciones reales de captura y rendimiento conservadas entre sesiones.",
    ], accent=TEAL, tag="MEMORIA", big_stat="03")
    save_slide(im, "slide_22_tres_pilares_ingenieria.png")

    # 23. Plano Urbano 2D Barrios-Jardín + Métricas 81% abierto
    im, dr = new_canvas(
        "BLOQUE 07 · DISEÑO ESPACIAL ANTES DE CONSTRUIR",
        "Barrios-Jardín Costeros: 81 % Espacio Abierto",
        "Diseñar primero sobre plano 2D evitó tapar el puerto y devolvió la fluidez peatonal",
    )
    if PLAN_2D_PNG.exists():
        with Image.open(PLAN_2D_PNG) as p2d:
            pw, ph = p2d.size
            target_h = 1360
            target_w = int(round(pw * (target_h / ph)))
            if target_w > 2240:
                target_w = 2240
                target_h = int(round(ph * (target_w / pw)))
            resized = p2d.convert("RGB").resize((target_w, target_h), Image.Resampling.LANCZOS)
            px, py = 180, 420 + (1420 - target_h) // 2
            dr.rounded_rectangle([px - 12, py - 12, px + target_w + 12, py + target_h + 12], radius=20, fill=CARD_BG, outline=GOLD, width=4)
            im.paste(resized, (px, py))
    draw_card(dr, (2500, 420, 3680, 880), "Espacio Verde y Calles", [
        "• 40,5 % Parques costeros (Parque del Faro + Mirador del Espigón).",
        "• 40,5 % Plazuelas y avenidas anchas.",
    ], accent=TEAL, big_stat="81,0 %")
    draw_card(dr, (2500, 930, 3680, 1380), "Edificios de Altura Baja (8–12b)", [
        "• Solo 19,0 % del suelo en 4 piezas: Casa Marinera, Taberna, Panadería y Casa Torreón.",
    ], accent=GOLD, big_stat="19,0 %")
    draw_card(dr, (2500, 1430, 3680, 1850), "Verificación BFS 3D Completa", [
        "• 15 de 15 destinos (incluidos interiores) accesibles a pie · 1.593 celdas en barrios y puerto.",
    ], accent=CYAN, big_stat="15 / 15")
    save_slide(im, "slide_23_plano_urbano_2d_v2.png")

    # 24. Sociedad Viva 7 Ciudadanos
    im, dr = new_canvas(
        "BLOQUE 08 · SOCIEDAD VIVA (SPARKYMOD V0.11.0)",
        "7 Ciudadanos Autónomos, Grafo Peatonal y Memoria",
        "Referencias: An Illustrated Guide to AI Agents (Grootendorst & Alammar) · Design Multi-Agent AI Systems (Sayfan)",
    )
    citizens = [
        ("Capitán Mateo", "Pescador", "Pantalán y Muelle → entrega pescado a Marta y la Lonja", CYAN),
        ("Elena", "Panadera", "Panadería El Horno → abastece Lonja, Taberna y Plaza", GOLD),
        ("Don Aurelio", "Alcalde", "Ayuntamiento y Capitanía → supervisa obras y preside asamblea", TEAL),
        ("Marta", "Tabernera", "Taberna El Ancla Dorada → cocina guisos y compra en Lonja", CORAL),
        ("Lucas", "Farero", "Parque del Faro y Baliza del Espigón → vigila óptica y costa", CYAN),
        ("Sofía", "Jardinera", "Parques Oeste/Este → poda flores y lleva ramos a Santa María", TEAL),
        ("Padre Tomás", "Cronista", "Iglesia y Paseo Marítimo → crónica y bendición de la flota", GOLD),
    ]
    f_cit_name = load_font("segoeuib.ttf", 48)
    f_cit_duty = load_font("segoeui.ttf", 38)
    cy = 400
    for name, role, duty, col in citizens:
        dr.rounded_rectangle([160, cy, 2400, cy + 174], radius=16, fill=CARD_BG, outline=col, width=3)
        dr.text((205, cy + 24), f"{name}  [{role}]", font=f_cit_name, fill=col)
        dr.text((205, cy + 96), duty, font=f_cit_duty, fill=TEXT_MAIN)
        cy += 198
    draw_card(dr, (2480, 400, 3680, 1750), "Mecánicas Sociales Reales", [
        "• Comportamiento estándar desactivado + grafo de 25 waypoints.",
        "• Bocadillos 3D flotantes en tiempo real sobre cada cabeza.",
        "• Diálogos de 3 turnos al cruzarse, afinidad y 8 recuerdos episódicos.",
        "• Botón LT del mando: historia, recuerdo y regalo del oficio.",
        "• Comandos de mercado y Asamblea Municipal en la Plaza.",
    ], accent=GOLD, tag="SISTEMA INTERACTIVO")
    save_slide(im, "slide_24_sociedad_viva_7_ciudadanos.png")

    # 25. Puente Generativo /npc/chat
    im, dr = new_canvas(
        "BLOQUE 09 · PUENTE HACIA LA IA GENERATIVA",
        "Conversación Abierta con Contexto Real y Memoria",
        "Cada diálogo del jugador viaja con estado vivo hacia Qwen 4 u Ollama (con respaldo instantáneo)",
    )
    draw_card(dr, (160, 430, 1280, 1680), "1. Contexto Enviado desde el Mod", [
        "• Identidad y personalidad del vecino.",
        "• Ubicación exacta y faena en curso.",
        "• Vecinos cercanos y últimos recuerdos episódicos.",
    ], accent=CYAN, tag="PAYLOAD EN VIVO")
    draw_card(dr, (1360, 430, 2480, 1680), "2. Razonamiento Qwen 4 / Ollama", [
        "• Nueva ruta neuronal en el servidor local de Python.",
        "• Respuesta breve en personaje con ortografía española correcta.",
        "• Respaldo local instantáneo si los modelos están apagados.",
    ], accent=GOLD, tag="INFERENCIA LOCAL")
    draw_card(dr, (2560, 430, 3680, 1680), "3. Acciones y Cambios en el Mundo", [
        "• Respuesta directa en el bocadillo 3D y chat.",
        "• Capacidad para desplazarse a otro barrio o convocar asamblea.",
    ], accent=TEAL, tag="IMPACTO EN MINECRAFT")
    save_slide(im, "slide_25_puente_generativo_npc.png")

    # 26. Hoja de Ruta de Próximos Experimentos
    im, dr = new_canvas(
        "BLOQUE 09 · HOJA DE RUTA DEL LABORATORIO",
        "Próximos Experimentos Sobre Esta Misma Infraestructura",
        "Todo queda preparado para probar paso a paso cada línea de investigación en próximos vídeos",
    )
    draw_card(dr, (160, 420, 1860, 1080), "1. Dream-Cubed 32³ en RTX Local", [
        "Rellenar y expandir terrenos o estructuras dentro del mundo mediante difusión 3D generativa real.",
    ], accent=GOLD, tag="FASE EXPERIMENTAL A")
    draw_card(dr, (1980, 420, 3680, 1080), "2. TRELLIS.2: Del Texto al Bloque en Segundos", [
        "Esculpir monumentos, navíos o reliquias con Text-to-3D abierto y voxelizarlas sin modelado manual.",
    ], accent=CYAN, tag="FASE EXPERIMENTAL B")
    draw_card(dr, (160, 1140, 1860, 1800), "3. Urbanismo Orgánico GDMC Puro", [
        "Adaptar senderos, puentes y barrios a montañas y valles naturales siguiendo curvas de nivel.",
    ], accent=TEAL, tag="FASE EXPERIMENTAL C")
    draw_card(dr, (1980, 1140, 3680, 1800), "4. Civilización Autónoma con Normas", [
        "Escalar Villa Costera para que negocien inventarios en cofres, voten normas y reaccionen al jugador.",
    ], accent=CORAL, tag="FASE EXPERIMENTAL D")
    save_slide(im, "slide_26_hoja_ruta_experimentos.png")

    # 28. Cierre Portal Central
    im, dr = new_canvas(
        "BLOQUE 10 · CREACIÓN ABIERTA Y COMUNIDAD",
        "Todas las Herramientas, Guías y Lanzamientos",
        "Filosofía Open Modding: criterio humano, código abierto y sin dependencias cerradas",
    )
    draw_card(dr, (420, 500, W - 420, 1340), "Portal Central: https://videotutoriales.com/", [
        "• Noticias bilingües de cada lanzamiento, mods abiertos, artículos en profundidad y seguimiento completo de los experimentos con Minecraft e IA.",
        "• Cuéntame en los comentarios qué experimento te gustaría ver primero o qué nuevo oficio sumarías a Villa Costera.",
    ], accent=GOLD, tag="OUTKAST DISPATCH · LA CENTRAL", big_stat="videotutoriales.com")
    dr.text((420, 1520), "Lecturas citadas: Stratis (AI Agents with MCP) · Sayfan · Grootendorst & Alammar · Ozkaya", font=F_CODE, fill=CYAN)
    save_slide(im, "slide_28_cierre_portal_central.png")


def render_pdf_4k(doc: pymupdf.Document, page_1based: int, out_path: Path) -> None:
    page = doc[page_1based - 1]
    pix = page.get_pixmap(
        matrix=pymupdf.Matrix(W / float(page.rect.width), H / float(page.rect.height)),
        alpha=False,
    )
    im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    if im.size != (W, H):
        im = im.resize((W, H), Image.Resampling.LANCZOS)
    im.save(out_path, optimize=False)


def sample_native_accent_colors(img_path: Path) -> dict[str, Any]:
    with Image.open(img_path) as im:
        small = im.convert("RGB").resize((480, 270), Image.Resampling.LANCZOS)
    arr = np.asarray(small, dtype=np.float32)
    flat = arr.reshape(-1, 3)
    bg_rgb = np.median(flat, axis=0)
    bg_luma = float(0.299 * bg_rgb[0] + 0.587 * bg_rgb[1] + 0.114 * bg_rgb[2])

    cmax = flat.max(axis=1)
    cmin = flat.min(axis=1)
    sat = (cmax - cmin) / np.maximum(cmax, 1.0)
    dist_bg = np.linalg.norm(flat - bg_rgb, axis=1)

    if bg_luma > 160:
        mask = (sat >= 0.18) & (dist_bg >= 52.0) & (cmax <= 212.0)
    else:
        mask = (sat >= 0.22) & (dist_bg >= 52.0) & (cmax >= 115.0) & (cmax <= 228.0)

    cands = flat[mask]
    if len(cands) < 20:
        return {
            "bg_luma": round(bg_luma, 1),
            "colors": [{"rgb01": [0.823529, 0.619608, 0.341176], "hex": "#d29e57"}],
        }

    bins: dict[tuple[int, int, int], list[np.ndarray]] = {}
    for px in cands[::2]:
        key = (int(px[0] // 24), int(px[1] // 24), int(px[2] // 24))
        bins.setdefault(key, []).append(px)

    ranked = sorted(bins.values(), key=len, reverse=True)
    chosen: list[np.ndarray] = []
    for cluster in ranked:
        med = np.median(np.vstack(cluster), axis=0)
        if all(np.linalg.norm(med - prev) >= 58.0 for prev in chosen):
            chosen.append(med)
        if len(chosen) >= 5:
            break

    colors_out = []
    for c in chosen:
        r, g, b = [int(round(v)) for v in c]
        colors_out.append(
            {
                "rgb01": [round(r / 255.0, 6), round(g / 255.0, 6), round(b / 255.0, 6)],
                "hex": f"#{r:02x}{g:02x}{b:02x}",
            }
        )
    return {"bg_luma": round(bg_luma, 1), "colors": colors_out}


def write_calibration_sheets(slide_paths: list[Path]) -> None:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    tw, th = 1280, 720
    cols = 2
    font_b = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 22)
    font_g = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 14)

    tiles: list[Image.Image] = []
    for p in slide_paths:
        with Image.open(p) as im:
            tile = im.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        dr = ImageDraw.Draw(tile)
        sx, sy = tw / float(W), th / float(H)
        for gx in range(200, W, 200):
            x = int(round(gx * sx))
            col = (0, 180, 210) if gx % 400 == 0 else (110, 130, 150)
            dr.line([(x, 0), (x, th)], fill=col, width=1)
            if gx % 400 == 0:
                dr.rectangle([x + 2, 34, x + 52, 52], fill=(0, 0, 0))
                dr.text((x + 4, 35), str(gx), fill=(83, 246, 250), font=font_g)
        for gy in range(200, H, 200):
            y = int(round(gy * sy))
            col = (0, 180, 210) if gy % 400 == 0 else (110, 130, 150)
            dr.line([(0, y), (tw, y)], fill=col, width=1)
            if gy % 400 == 0:
                dr.rectangle([2, y + 2, 52, y + 20], fill=(0, 0, 0))
                dr.text((4, y + 3), str(gy), fill=(83, 246, 250), font=font_g)
        dr.rectangle([0, 0, 720, 30], fill=(0, 0, 0))
        dr.text((8, 4), p.name, fill=(80, 240, 190), font=font_b)
        tiles.append(tile)

    per_sheet = 8
    for idx_s in range(math.ceil(len(tiles) / per_sheet)):
        batch = tiles[idx_s * per_sheet : (idx_s + 1) * per_sheet]
        rows = math.ceil(len(batch) / cols)
        canvas = Image.new("RGB", (tw * cols, th * rows), (12, 16, 22))
        for i, t in enumerate(batch):
            canvas.paste(t, ((i % cols) * tw, (i // cols) * th))
        out_jpg = SCRATCH / f"calib_slides_{idx_s + 1}.jpg"
        canvas.save(out_jpg, quality=88)
        print(f"[CALIB] {out_jpg.name}: {len(batch)} paneles")


def main() -> None:
    OUT_SLIDES.mkdir(parents=True, exist_ok=True)
    docs = {did: pymupdf.open(str(VIDEO_DIR / fname)) for did, fname in DECKS.items()}
    try:
        for fname, deck_id, page_1based in PDF_SLIDE_PLAN:
            render_pdf_4k(docs[deck_id], page_1based, OUT_SLIDES / fname)
    finally:
        for d in docs.values():
            d.close()

    build_infographics()

    all_slides = sorted(OUT_SLIDES.glob("slide_*.png"))
    colors_map: dict[str, dict[str, Any]] = {}
    for p in all_slides:
        with Image.open(p) as im:
            assert im.size == (W, H), f"Dimension invalida {p.name}: {im.size}"
        colors_map[p.name] = sample_native_accent_colors(p)

    OUT_COLORS.write_text(json.dumps(colors_map, ensure_ascii=False, indent=2), encoding="utf-8")
    write_calibration_sheets(all_slides)
    print(f"[SLIDES 4K OK] {len(all_slides)} slides -> {OUT_SLIDES} | {OUT_COLORS.name}")


if __name__ == "__main__":
    main()
