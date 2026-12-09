# -*- coding: utf-8 -*-
"""
Constructor maestro Camtasia 10.0 (3840x2160 @ 60 fps) — Vídeo 007:
Minecraft como Laboratorio de IA: Orquestador MCP, Blender 5.3, Villa Costera y Sociedad Viva (ES).

REGLA DE ORO DE PRODUCCION (DC-EP-002):
  Este script se ejecuta UNA SOLA VEZ con `--force-reset-from-scratch` tras validar
  las hojas de prueba con `--dry-run-proofs`. Una vez entregado `.tscproj`, queda
  bloqueado contra sobreescrituras para preservar las ediciones manuales en Track 1/3/4.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import pathlib
import subprocess
import sys
from datetime import datetime
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

EDIT_RATE = 705600000
FPS = 60
TICKS_PER_FRAME = EDIT_RATE // FPS  # 11760000
W, H = 3840, 2160

TRANS_WIPE_TICKS = int(round(0.50 * FPS)) * TICKS_PER_FRAME  # 352800000
DRAW_FADE_TICKS = int(round(0.80 * FPS)) * TICKS_PER_FRAME   # 564480000
FADE_OUT_TICKS = int(round(1.40 * FPS)) * TICKS_PER_FRAME    # 987840000

INTRO_S = 10.05  # Intro musical limpia (603 frames exactos)
TAIL_S = 1.50    # Cola musical de salida tras finalizar locución

VIDEO_DIR = pathlib.Path(__file__).resolve().parent
CAM_DIR = pathlib.Path(r"C:\Videotutoriales\DesarrolloCursos\007MinecraftIALaboratorio\007MinecraftIALaboratorio.tscproj")
OUT_TSCPROJ = CAM_DIR / "007MinecraftIALaboratorio.tscproj"
TEMPLATE_TSCPROJ = pathlib.Path(
    r"C:\proyectos_python\Mods_Fallout\cronicas_refugio_13\KIT_CAMTASIA_TRAILER_V2_ES\CronicasRefugio13_v2_Trailer_ES.tscproj"
)
SVG_PATH = pathlib.Path(r"C:\Program Files\TechSmith\Camtasia\Media\Studio\Callouts\anim_drawnperfectrectangle.svg")

SCRATCH_DIR = pathlib.Path(
    r"C:\Users\educa\.gemini\antigravity\brain\360d33ad-87ec-4f79-8e26-e30f274d8c0d\scratch\calib_villa_costera"
)
COLORS_JSON = VIDEO_DIR / "curated_slide_colors.json"
SCRIBE_WORDS_JSON = VIDEO_DIR / "es_minecraft_ia_villa_costera_scribe_words.json"

OUT_WORD_AUDIT = SCRATCH_DIR / "es_minecraft_ia_callout_word_audit.txt"
OUT_PROOF_1 = SCRATCH_DIR / "callout_villa_proof_1.jpg"
OUT_PROOF_2 = SCRATCH_DIR / "callout_villa_proof_2.jpg"
OUT_PROOF_3 = SCRATCH_DIR / "callout_villa_proof_3.jpg"
OUT_PROOF_4 = SCRATCH_DIR / "callout_villa_proof_4.jpg"

AUDIO_VO = "locucion_minecraft_ia_villa_costera_jesus_conde_completa.mp3"
AUDIO_BG = "Nuclear Baby.mp3"


def s2t(seconds: float) -> int:
    return int(round(seconds * FPS)) * TICKS_PER_FRAME


def t2s(ticks: int) -> float:
    return ticks / float(EDIT_RATE)


def probe_media(path: pathlib.Path) -> dict[str, Any]:
    cmd = ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)]
    data = json.loads(subprocess.check_output(cmd, text=True))
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    dur = float(data["format"]["duration"]) if "duration" in data["format"] else 0.0
    return {"video": v, "audio": a, "duration": dur}


def pick_contrasting_slide_color(
    img_cache: dict[str, np.ndarray],
    slide_colors: dict[str, Any],
    slide_name: str,
    rect_4k: list[int],
    rank: int = 0,
) -> tuple[float, float, float]:
    cands = [c["rgb01"] for c in slide_colors.get(slide_name, {}).get("colors", [])]
    if not cands:
        return (0.823529, 0.619608, 0.341176)

    if slide_name not in img_cache:
        with Image.open(CAM_DIR / slide_name) as im:
            img_cache[slide_name] = np.asarray(im.convert("RGB"), dtype=np.float32)

    arr = img_cache[slide_name]
    x1, y1, x2, y2 = [max(0, min(lim, v)) for v, lim in zip(rect_4k, (W - 1, H - 1, W - 1, H - 1))]
    pad = 14
    ox1, oy1 = max(0, x1 - pad), max(0, y1 - pad)
    ox2, oy2 = min(W, x2 + pad), min(H, y2 + pad)

    samples = []
    if oy1 < y1:
        samples.append(arr[oy1:y1, ox1:ox2].reshape(-1, 3))
    if y2 < oy2:
        samples.append(arr[y2:oy2, ox1:ox2].reshape(-1, 3))
    if ox1 < x1:
        samples.append(arr[oy1:oy2, ox1:x1].reshape(-1, 3))
    if x2 < ox2:
        samples.append(arr[oy1:oy2, x2:ox2].reshape(-1, 3))

    ring_rgb = np.median(np.vstack(samples), axis=0) if samples else np.array([128.0, 128.0, 128.0])

    scored: list[tuple[int, float, tuple[float, float, float]]] = []
    for idx, rgb01 in enumerate(cands):
        rgb255 = np.array([c * 255.0 for c in rgb01], dtype=np.float32)
        dist = float(np.linalg.norm(rgb255 - ring_rgb))
        sat = (max(rgb01) - min(rgb01)) / max(max(rgb01), 1e-4)
        pref_bonus = 1 if idx == (rank % len(cands)) else 0
        ok_dist = 1 if dist >= 48.0 else 0
        scored.append((ok_dist * 10 + pref_bonus, dist + sat * 25.0, (float(rgb01[0]), float(rgb01[1]), float(rgb01[2]))))

    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    chosen = list(scored[0][2])
    m = max(chosen)
    if m > 0.90:
        fac = 0.88 / m
        chosen = [round(v * fac, 6) for v in chosen]
    return float(chosen[0]), float(chosen[1]), float(chosen[2])


class IdGen:
    def __init__(self, start: int = 1) -> None:
        self.val = start

    def next(self) -> int:
        v = self.val
        self.val += 1
        return v


def build_source_bin(ids: IdGen, media_files: list[str]) -> tuple[list[dict], dict[str, dict]]:
    sb: list[dict] = []
    meta_map: dict[str, dict] = {}
    for fname in media_files:
        fpath = CAM_DIR / fname
        assert fpath.exists(), f"Falta archivo en carpeta Camtasia: {fpath}"
        ext = fpath.suffix.lower()
        sid = ids.next()
        mtime = datetime.fromtimestamp(fpath.stat().st_mtime).strftime("%Y%m%dT%H%M%S")

        if ext == ".png":
            with Image.open(fpath) as im:
                assert im.size == (W, H), f"Dimension invalida en {fname}: {im.size}"
            sb.append(
                {
                    "id": sid,
                    "src": fname,
                    "rect": [0, 0, W, H],
                    "lastMod": mtime,
                    "loudnessNormalization": True,
                    "sourceTracks": [
                        {
                            "range": [0, 1],
                            "type": 1,
                            "editRate": 10000000,
                            "trackRect": [0, 0, W, H],
                            "sampleRate": 0,
                            "bitDepth": 32,
                            "numChannels": 0,
                            "integratedLUFS": 100.0,
                            "peakLevel": -1.0,
                            "tag": 0,
                            "metaData": f"{fname};",
                            "parameters": {},
                        }
                    ],
                    "metadata": {"timeAdded": datetime.now().strftime("%Y%m%dT%H%M%S.000000")},
                }
            )
            meta_map[fname] = {"id": sid, "type": "png", "duration": 0.0, "channels": 0}
        elif ext == ".mp3":
            info = probe_media(fpath)
            dur = info["duration"]
            a = info["audio"]
            sr, ch = int(a["sample_rate"]), int(a["channels"])
            rng_end = int(math.floor(dur * 10000000))
            sb.append(
                {
                    "id": sid,
                    "src": fname,
                    "rect": [0, 0, 0, 0],
                    "lastMod": mtime,
                    "loudnessNormalization": True,
                    "sourceTracks": [
                        {
                            "range": [0, rng_end],
                            "type": 2,
                            "editRate": 10000000,
                            "trackRect": [0, 0, 0, 0],
                            "sampleRate": sr,
                            "bitDepth": 0,
                            "numChannels": ch,
                            "integratedLUFS": -19.2,
                            "peakLevel": 0.87,
                            "tag": 0,
                            "metaData": f"{fname};",
                            "parameters": {},
                        }
                    ],
                    "metadata": {"timeAdded": datetime.now().strftime("%Y%m%dT%H%M%S.000000")},
                }
            )
            meta_map[fname] = {"id": sid, "type": "mp3", "duration": dur, "channels": ch}
        elif ext == ".mp4":
            info = probe_media(fpath)
            dur = info["duration"]
            v, a = info["video"], info["audio"]
            vw, vh = int(v["width"]), int(v["height"])
            assert (vw, vh) == (W, H), f"{fname} no es 4K: {vw}x{vh}"
            rate_str = str(v.get("r_frame_rate", "30/1"))
            ms_end = int(math.floor(dur * 1000))
            sr = int(a["sample_rate"]) if a else 48000
            ch = int(a["channels"]) if a else 2
            sb.append(
                {
                    "id": sid,
                    "src": fname,
                    "rect": [0, 0, W, H],
                    "lastMod": mtime,
                    "loudnessNormalization": True,
                    "sourceTracks": [
                        {
                            "range": [0, ms_end],
                            "type": 0,
                            "editRate": 1000,
                            "trackRect": [0, 0, W, H],
                            "sampleRate": rate_str,
                            "bitDepth": 24,
                            "numChannels": 0,
                            "integratedLUFS": 100.0,
                            "peakLevel": -1.0,
                            "tag": 0,
                            "metaData": f"{fname};",
                            "parameters": {},
                        },
                        {
                            "range": [0, ms_end],
                            "type": 2,
                            "editRate": 1000,
                            "trackRect": [0, 0, 0, 0],
                            "sampleRate": sr,
                            "bitDepth": 16,
                            "numChannels": ch,
                            "integratedLUFS": -70.0,
                            "peakLevel": 0.0,
                            "tag": 0,
                            "metaData": f"{fname};",
                            "parameters": {},
                        },
                    ],
                    "metadata": {"timeAdded": datetime.now().strftime("%Y%m%dT%H%M%S.000000")},
                }
            )
            meta_map[fname] = {"id": sid, "type": "mp4", "duration": dur, "channels": ch}
        else:
            raise ValueError(f"Tipo de medio no soportado: {fname}")

    return sb, meta_map


def make_gradient_wipe(left_id: int | None = None, right_id: int | None = None, dur: int = TRANS_WIPE_TICKS) -> dict:
    tr: dict[str, Any] = {
        "name": "GradientWipe",
        "duration": dur,
        "attributes": {
            "Angle": 0.0,
            "Width": 0.2,
            "bypass": False,
            "reverse": False,
            "trivial": False,
            "useAudioPreRoll": True,
            "useVisualPreRoll": True,
        },
    }
    if left_id is not None:
        tr["leftMedia"] = left_id
    if right_id is not None:
        tr["rightMedia"] = right_id
    return tr


def make_rect_callout(
    ids: IdGen,
    svg_xml: str,
    label: str,
    start_s: float,
    end_s: float,
    rect_4k: list[int],
    rgb01: tuple[float, float, float],
    border_w: float = 12.0,
) -> dict:
    x1, y1, x2, y2 = rect_4k
    assert 0 <= x1 < x2 <= W and 0 <= y1 < y2 <= H, f"Rect fuera de 4K ({label}): {rect_4k}"
    st, en = s2t(start_s), s2t(end_s)
    dur = en - st
    assert dur >= 15 * TICKS_PER_FRAME, f"Callout demasiado corto ({label}): {dur/EDIT_RATE:.2f}s"
    tx = (x1 + x2) / 2.0 - 1920.0
    ty = 1080.0 - (y1 + y2) / 2.0
    sx = (x2 - x1) / 960.0
    sy = (y2 - y1) / 540.0
    r, g, b = rgb01
    assert max(r, g, b) <= 0.905, f"Color fuera de techo armonico ({label}): {rgb01}"

    return {
        "id": ids.next(),
        "_type": "Callout",
        "def": {
            "kind": "TypeWinSVG",
            "shape": "",
            "style": "",
            "DrawTime": 1.0,
            "borderColorBlue": round(b, 6),
            "borderColorGreen": round(g, 6),
            "borderColorRed": round(r, 6),
            "borderWidth": border_w,
            "corner-radius": 6.0,
            "enable-ligatures": 0.0,
            "flipOnXAxis": 0.0,
            "flipOnYAxis": 0.0,
            "height": 540.0,
            "width": 960.0,
            "filename": str(SVG_PATH),
            "name": "",
            "resize-behavior": "resizeCallout",
            "xmlContent": svg_xml,
        },
        "attributes": {"ident": label, "autoRotateText": True},
        "parameters": {
            "translation0": round(tx, 6),
            "translation1": round(ty, 6),
            "scale0": round(sx, 6),
            "scale1": round(sy, 6),
            "geometryCrop0": 0.0,
            "geometryCrop1": 0.0,
            "geometryCrop2": 0.0,
            "geometryCrop3": 0.0,
        },
        "leftEdgeMods": [
            {
                "group": "DrawPercentageFade",
                "duration": min(DRAW_FADE_TICKS, max(15 * TICKS_PER_FRAME, (dur // 3 // TICKS_PER_FRAME) * TICKS_PER_FRAME)),
                "parameters": [{"name": "DrawTime", "func": "FadeInFunc"}],
            }
        ],
        "effects": [],
        "start": st,
        "duration": dur,
        "mediaStart": 0,
        "mediaDuration": dur,
        "scalar": 1,
        "metadata": {
            "audiateLinkedSession": "",
            "clipSpeedAttribute": {"type": "bool", "value": False},
            "colorAttribute": {"type": "color", "value": [0, 0, 0, 0]},
            "default-anchor0": {"type": "double", "value": 0.0},
            "default-anchor1": {"type": "double", "value": 0.0},
            "default-anchor2": {"type": "double", "value": 0.0},
            "default-height": {"type": "double", "value": 540.0},
            "default-rotation0": {"type": "double", "value": 0.0},
            "default-rotation1": {"type": "double", "value": 0.0},
            "default-rotation2": {"type": "double", "value": 0.0},
            "default-scale0": {"type": "double", "value": 1.0},
            "default-scale1": {"type": "double", "value": 1.0},
            "default-scale2": {"type": "double", "value": 1.0},
            "default-shear0": {"type": "double", "value": 0.0},
            "default-shear1": {"type": "double", "value": 0.0},
            "default-shear2": {"type": "double", "value": 0.0},
            "default-stroke-color-blue": {"type": "double", "value": 0.0},
            "default-stroke-color-green": {"type": "double", "value": 0.0},
            "default-stroke-color-red": {"type": "double", "value": 1.0},
            "default-stroke-width": {"type": "double", "value": 5.0},
            "default-translation0": {"type": "double", "value": 0.0},
            "default-translation1": {"type": "double", "value": 0.0},
            "default-translation2": {"type": "double", "value": 0.0},
            "default-width": {"type": "double", "value": 960.0},
        },
        "animationTracks": {},
    }


def make_text_badge(ids: IdGen, text: str, start_s: float, end_s: float, rect_4k: list[int]) -> dict:
    x1, y1, x2, y2 = rect_4k
    st, en = s2t(start_s), s2t(end_s)
    dur = en - st
    tx = (x1 + x2) / 2.0 - 1920.0
    ty = 1080.0 - (y1 + y2) / 2.0
    bw = max(1920.0, float(x2 - x1))
    bh = max(200.0, float(y2 - y1))
    n_utf8 = len(text.encode("utf-8"))

    return {
        "id": ids.next(),
        "_type": "Callout",
        "def": {
            "kind": "remix",
            "shape": "text",
            "style": "basic",
            "corner-radius": 8.0,
            "enable-ligatures": 1.0,
            "height": bh,
            "line-spacing": 0.0,
            "text-stroke-alignment": 2.0,
            "text-stroke-color-alpha": 1.0,
            "text-stroke-color-blue": 0.12,
            "text-stroke-color-green": 0.09,
            "text-stroke-color-red": 0.06,
            "text-stroke-width": 6.0,
            "width": bw,
            "word-wrap": 1.0,
            "horizontal-alignment": "center",
            "resize-behavior": "resizeText",
            "text": text,
            "vertical-alignment": "center",
            "font": {
                "color-blue": 0.98,
                "color-green": 0.96,
                "color-red": 0.33,
                "size": 48.0,
                "tracking": 0.0,
                "name": "Montserrat",
                "weight": "Bold",
            },
            "textAttributes": {
                "type": "textAttributeList",
                "keyframes": [
                    {
                        "endTime": 0,
                        "time": 0,
                        "duration": 0,
                        "value": [
                            {"name": "fontSize", "rangeStart": 0, "rangeEnd": n_utf8, "value": 48.0, "valueType": "double"},
                            {"name": "fontName", "rangeStart": 0, "rangeEnd": n_utf8, "value": "Montserrat", "valueType": "string"},
                            {"name": "underline", "rangeStart": 0, "rangeEnd": n_utf8, "value": 0, "valueType": "int"},
                            {"name": "kerning", "rangeStart": 0, "rangeEnd": n_utf8, "value": 0.0, "valueType": "double"},
                            {"name": "strikethrough", "rangeStart": 0, "rangeEnd": n_utf8, "value": 0, "valueType": "int"},
                            {"name": "fgColor", "rangeStart": 0, "rangeEnd": n_utf8, "value": "(83,246,250,255)", "valueType": "color"},
                            {"name": "fontItalic", "rangeStart": 0, "rangeEnd": n_utf8, "value": 0, "valueType": "int"},
                            {"name": "fontWeight", "rangeStart": 0, "rangeEnd": n_utf8, "value": 700, "valueType": "int"},
                        ],
                    }
                ],
            },
        },
        "attributes": {"ident": text.replace("\r", " "), "autoRotateText": True},
        "parameters": {
            "translation0": round(tx, 6),
            "translation1": round(ty, 6),
            "geometryCrop0": 0.0,
            "geometryCrop1": 0.0,
            "geometryCrop2": 0.0,
            "geometryCrop3": 0.0,
        },
        "effects": [],
        "start": st,
        "duration": dur,
        "mediaStart": 0,
        "mediaDuration": dur,
        "scalar": 1,
        "metadata": {
            "audiateLinkedSession": "",
            "clipSpeedAttribute": {"type": "bool", "value": False},
            "colorAttribute": {"type": "color", "value": [0, 0, 0, 0]},
            "default-anchor0": {"type": "double", "value": 0.0},
            "default-anchor1": {"type": "double", "value": 0.0},
            "default-anchor2": {"type": "double", "value": 0.0},
            "default-height": {"type": "double", "value": bh},
            "default-width": {"type": "double", "value": bw},
        },
        "animationTracks": {},
    }


def build_track2_slots(video_end_s: float) -> list[tuple[str, float, float, float]]:
    return [
        # Intro + Bloque 1: Galileo, Unreal Engine y Gorriones Digitales (0.00..359.60)
        ("slide_01_portada_telescopio.png",       0.00,   20.50,  0.00),
        ("slide_02_paradoja_era.png",            20.50,   31.00,  0.00),
        ("slide_03_falsa_guerra_oligarcas.png",  31.00,   52.50,  0.00),
        ("slide_04_utilidad_practica.png",       52.50,   82.00,  0.00),
        ("slide_05_histeria_digital.png",        82.00,  108.50,  0.00),
        ("slide_06_complejo_galileo.png",       108.50,  152.00,  0.00),
        ("slide_07_negativa_a_mirar.png",       152.00,  183.30,  0.00),
        ("slide_08_opera_unreal.png",           183.30,  235.00,  0.00),
        ("slide_09_gorriones_digitales.png",    235.00,  269.50,  0.00),
        ("slide_10_minecraft_mcp_caso.png",     269.50,  293.00,  0.00),
        ("slide_11_director_orquesta.png",      293.00,  326.50,  0.00),
        ("slide_12_prueba_algodon_basura.png",  326.50,  346.00,  0.00),
        ("slide_14_ecosistema_abierto.png",     346.00,  359.60,  0.00),
        # Bloque 2: Drones al Laboratorio de IA (359.60..421.20)
        ("slide_13_drones_a_laboratorio.png",   359.60,  421.20,  0.00),
        # Bloque 3: Mapa 5 Proyectos IA + Minecraft y cómo probarlos (421.20..655.50)
        ("slide_15_radar_5_proyectos.png",      421.20,  436.50,  0.00),
        ("slide_16_dream_cubed.png",            436.50,  491.00,  0.00),
        ("slide_17_oasis_world_models.png",     491.00,  532.10,  0.00),
        ("slide_18_voyager_mcbench.png",        532.10,  575.00,  0.00),
        ("slide_19_gdmc_trellis_blender.png",   575.00,  616.10,  0.00),
        ("slide_20_project_sid_piano.png",      616.10,  655.50,  0.00),
        # Bloque 4: Orquestador del Orquestador MCP (655.50..780.10)
        ("slide_21_arquitectura_orquestador.png", 655.50, 708.50, 0.00),
        ("clip_02_antigravity_mcp.mp4",         708.50,  737.80, 20.00),  # 29.30s + 20.00s <= 54.3s (Antigravity IDE en vivo)
        ("slide_22_tres_pilares_ingenieria.png", 737.80, 780.10,  0.00),
        # Bloque 5: Fases 1 y 2 en vivo — Relieve, Puerto, Faro y 7 Barcos (780.10..875.50)
        ("clip_01_fase1_terreno.mp4",           780.10,  805.50,  2.00),  # 25.40s + 2.00s <= 33.7s
        ("clip_03_fase2_puerto_faro.mp4",       805.50,  822.10, 15.00),  # 16.60s + 15.00s <= 94.8s
        ("clip_05_flota_7_barcos.mp4",          822.10,  839.00,  0.50),  # 16.90s + 0.50s <= 18.3s
        ("clip_03_fase2_puerto_faro.mp4",       839.00,  875.50, 45.00),  # 36.50s + 45.00s <= 94.8s
        # Bloque 6: Fase 3 en vivo — Plaza v1 -> Plaza Mayor v2 en U (875.50..946.00)
        ("clip_06_plaza_v1_antes.mp4",          875.50,  902.10, 12.00),  # 26.60s + 12.00s <= 113.5s
        ("clip_07_plaza_v2_abierta.mp4",        902.10,  946.00, 15.00),  # 43.90s + 15.00s <= 87.0s
        # Bloque 7: Fase 4 en vivo — Barrio v1 -> Plano 2D -> Barrios-Jardín 81% abierto (946.00..1023.90)
        ("clip_08_barrio_v1_antes.mp4",         946.00,  964.30, 20.00),  # 18.30s + 20.00s <= 135.1s
        ("slide_23_plano_urbano_2d_v2.png",     964.30,  992.00,  0.00),
        ("clip_09_barrios_jardin_v2.mp4",       992.00, 1023.90, 25.00),  # 31.90s + 25.00s <= 179.8s
        # Bloque 8: Fase 5 en vivo — Sociedad Viva (1023.90..1159.80)
        ("slide_24_sociedad_viva_7_ciudadanos.png", 1023.90, 1055.50, 0.00),
        ("clip_10_sociedad_viva_p1.mp4",       1055.50, 1100.00, 18.00),  # 44.50s + 18.00s <= 169.1s
        ("clip_11_sociedad_viva_p2.mp4",       1100.00, 1159.80, 35.00),  # 59.80s + 35.00s <= 250.2s
        # Bloque 9: Puente generativo y Próximos Experimentos (1159.80..1234.60)
        ("slide_25_puente_generativo_npc.png", 1159.80, 1195.50,  0.00),
        ("slide_26_hoja_ruta_experimentos.png", 1195.50, 1234.60, 0.00),
        # Bloque 10: Cierre y Portal Central (1234.60..video_end_s)
        ("slide_27_paradigma_creativo.png",    1234.60, 1250.80,  0.00),
        ("slide_28_cierre_portal_central.png", 1250.80, video_end_s, 0.00),
    ]


def build_callout_specs(
    slide_colors: dict[str, Any],
    img_cache: dict[str, np.ndarray],
    video_end_s: float,
) -> tuple[list[tuple[str, float, float, list[int], tuple[float, float, float], str]], list[tuple]]:
    def sc(slide: str, rect: list[int], rank: int = 0) -> tuple[float, float, float]:
        return pick_contrasting_slide_color(img_cache, slide_colors, slide, rect, rank)

    raw_t3 = [
        # Bloque 1
        ("slide_01_portada_telescopio.png",       10.10,  19.90, [ 160,  760, 3680, 1340], 0, "Portada: El Nuevo Telescopio — IA Generativa y Creacion"),
        ("slide_03_falsa_guerra_oligarcas.png",  31.60,  51.90, [ 140, 1260, 3680, 1780], 0, "Tecnooligarcas vs. Retrooligarcas: cuentas de resultados"),
        ("slide_04_utilidad_practica.png",        53.10,  81.40, [1240,  480, 2600, 1860], 0, "Supervivencia y usos practicos utiles del dia a dia"),
        ("slide_05_histeria_digital.png",         82.60, 107.90, [2020,  420, 3720, 2020], 0, "Usarla a lo zorrito vs. criticarla sin haberla tocado"),
        ("slide_06_complejo_galileo.png",        109.10, 151.40, [1080, 1640, 3280, 2060], 0, "Galileo vs. Aristoteles y la perfeccion del telescopio"),
        ("slide_07_negativa_a_mirar.png",        152.60, 182.70, [1140, 1060, 2700, 1390], 0, "Se niegan a mirar por el telescopio: hazmerreir historico"),
        ("slide_08_opera_unreal.png",            183.90, 234.40, [2620, 1560, 3760, 2060], 0, "Unreal Engine: complejidad real y decadas de trabajo humano"),
        ("slide_09_gorriones_digitales.png",     235.60, 268.90, [2240, 1160, 3740, 1900], 0, "Secta de gorriones digitales destruyendo su propio futuro"),
        ("slide_10_minecraft_mcp_caso.png",      270.10, 292.40, [ 680,  700, 3160, 1420], 0, "Caso practico: Minecraft + Model Context Protocol (MCP)"),
        ("slide_11_director_orquesta.png",       293.60, 325.90, [ 160,  620, 1800, 1340], 0, "Iteracion humana directa sobre el pueblo costero"),
        ("slide_12_prueba_algodon_basura.png",   327.10, 345.40, [ 140,  120, 3700,  640], 0, "Alguien puede llamar a esto basura frente al trabajo manual"),

        # Bloque 2
        ("slide_13_drones_a_laboratorio.png",    360.20, 392.00, [ 160,  400, 1740, 1780], 0, "Fase anterior: drones reactivos dentro de la partida"),
        ("slide_13_drones_a_laboratorio.png",    393.50, 420.60, [2130,  400, 3680, 1780], 1, "Salto actual: Laboratorio IA + Orquestador MCP + Blender"),

        # Bloque 3
        ("slide_16_dream_cubed.png",             437.10, 490.40, [ 160,  410, 3680, 1520], 0, "Dream-Cubed (NYU & Sakana AI): 32^3 voxeles + inpainting 3D"),
        ("slide_17_oasis_world_models.png",      491.60, 531.50, [1980,  420, 3680, 1740], 0, "Oasis (pixeles) vs. Memoria geometrica real persistente"),
        ("slide_18_voyager_mcbench.png",         532.70, 574.40, [1980,  420, 3680, 1740], 0, "Voyager + MC-Bench probados en local con Qwen 4 / Ollama"),
        ("slide_19_gdmc_trellis_blender.png",    575.60, 615.50, [ 160,  420, 3680, 1720], 0, "GDMC + TRELLIS.2 + Blender 5.3 -> Voxelizacion Exacta"),
        ("slide_20_project_sid_piano.png",       616.70, 654.90, [ 160,  420, 3680, 1740], 0, "Project Sid / PIANO (Altera) -> base viva en Villa Costera"),

        # Bloque 4
        ("slide_21_arquitectura_orquestador.png", 656.10, 685.50, [ 220,  410, 3620, 1750], 0, "4 Capas: Antigravity -> MCP 17 herramientas -> SparkyMod :8766"),
        ("slide_21_arquitectura_orquestador.png", 686.00, 707.90, [ 200, 1810, 3080, 1920], 1, "Cita Impresa O'Reilly: Kyle Stratis y Mehmet Ozkaya"),
        ("slide_22_tres_pilares_ingenieria.png",  738.40, 779.50, [ 160,  420, 3680, 1740], 0, "3 Pilares: Blender mc_* + BFS 3D offline + Memoria L0-L3"),

        # Bloque 7
        ("slide_23_plano_urbano_2d_v2.png",      964.90, 991.40, [2500,  420, 3680, 1850], 0, "Presupuesto 2D: 81% abierto (Parques+Plazas) / 19% casas"),

        # Bloque 8
        ("slide_24_sociedad_viva_7_ciudadanos.png", 1024.50, 1037.00, [ 140,  235, 3680,  330], 1, "Cita Impresa: Grootendorst, Alammar y Gigi Sayfan"),
        ("slide_24_sociedad_viva_7_ciudadanos.png", 1037.50, 1054.90, [ 160,  400, 2400, 1775], 0, "Los 7 ciudadanos persistentes y su red de oficios"),

        # Bloque 9
        ("slide_25_puente_generativo_npc.png",   1160.40, 1194.90, [ 160,  430, 3680, 1680], 0, "Puente generativo POST /npc/chat -> Qwen 4 / Ollama"),
        ("slide_26_hoja_ruta_experimentos.png",  1196.10, 1234.00, [ 160,  420, 3680, 1800], 0, "4 experimentos listos para probar sobre esta base"),

        # Bloque 10
        ("slide_27_paradigma_creativo.png",      1235.20, 1250.20, [ 320,  420, 1740, 1860], 0, "El director humano especializado dirige la lente IA"),
        ("slide_28_cierre_portal_central.png",   1251.40, video_end_s - 0.65, [ 420,  500, 3420, 1340], 0, "Portal central: https://videotutoriales.com/"),
    ]
    t3 = [(slide, s0, s1, rect, sc(slide, rect, rank), lbl) for (slide, s0, s1, rect, rank, lbl) in raw_t3]

    # Track 4: Rotulo final de portal central (las citas O'Reilly van impresas y enmarcadas en slide_21 y slide_24)
    t4 = [
        ("badge", "slide_28_cierre_portal_central.png", 1253.00, video_end_s - 0.80, "Todo el proyecto y próximos experimentos en:\rhttps://videotutoriales.com/", [1880, 1780, 3780, 2040]),
    ]
    return t3, t4


def validate_all_tracks(tracks: list[dict], video_end_ticks: int) -> None:
    assert len(tracks) == 5, f"Se esperaban 5 pistas, hay {len(tracks)}"
    for ti, tr in enumerate(tracks):
        ms = sorted(tr["medias"], key=lambda m: m["start"])
        prev_end = 0
        for mi, m in enumerate(ms):
            st, du = m["start"], m["duration"]
            assert st % TICKS_PER_FRAME == 0, f"Track {ti}[{mi}] start no multiplo de frame: {st}"
            assert du % TICKS_PER_FRAME == 0 and du > 0, f"Track {ti}[{mi}] dur invalida: {du}"
            assert st >= prev_end, f"Track {ti}[{mi}] solape ({t2s(st):.2f}s < {t2s(prev_end):.2f}s)"
            if ti == 2 and mi > 0:
                assert st == prev_end, f"Track 2 hueco en clip {mi}: {st} != {prev_end}"
            prev_end = st + du
            assert prev_end <= video_end_ticks + TICKS_PER_FRAME, f"Track {ti} desborda fin de video"

    t2m = sorted(tracks[2]["medias"], key=lambda m: m["start"])
    assert t2m[0]["start"] == 0, f"Track 2 no arranca en 0: {t2m[0]['start']}"
    assert t2m[-1]["start"] + t2m[-1]["duration"] == video_end_ticks

    min_margin = s2t(0.28)
    for ti in (3, 4):
        for m in tracks[ti]["medias"]:
            st, en = m["start"], m["start"] + m["duration"]
            ok = any(p["start"] + min_margin <= st and en <= p["start"] + p["duration"] - min_margin for p in t2m)
            assert ok, f"Track {ti} '{m['attributes'].get('ident')}' [{t2s(st):.2f}..{t2s(en):.2f}] fuera/cerca borde de Track 2"


def generate_word_audit(tracks: list[dict]) -> None:
    words_data = json.loads(SCRIBE_WORDS_JSON.read_text(encoding="utf-8"))
    words = [w for w in words_data.get("words", []) if w.get("type") == "word"]
    lines = ["# Auditoria Semantica Scribe <-> Callouts (Minecraft Lab + Villa Costera)", ""]
    for ti in (3, 4):
        lines.append(f"## Track {ti} ({len(tracks[ti]['medias'])} elementos)")
        for m in tracks[ti]["medias"]:
            s0, s1 = t2s(m["start"]), t2s(m["start"] + m["duration"])
            spoken = [w["text"] for w in words if (w["start"] + INTRO_S) >= s0 - 0.15 and (w["end"] + INTRO_S) <= s1 + 0.15]
            lines.append(f"- [{s0:7.2f}..{s1:7.2f}] {m['attributes'].get('ident')} -> {' '.join(spoken[:28])}")
        lines.append("")
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    OUT_WORD_AUDIT.write_text("\n".join(lines), encoding="utf-8")
    print(f"[AUDIT TXT] {OUT_WORD_AUDIT.name} escrito ({sum(len(tracks[ti]['medias']) for ti in (3, 4))} callouts)")


def cam_callout_to_rect(m: dict) -> list[int]:
    p, d = m["parameters"], m["def"]
    cx = p["translation0"] + 1920.0
    cy = 1080.0 - p["translation1"]
    bw = d["width"] * p.get("scale0", 1.0)
    bh = d["height"] * p.get("scale1", 1.0)
    return [int(round(cx - bw / 2)), int(round(cy - bh / 2)), int(round(cx + bw / 2)), int(round(cy + bh / 2))]


def render_proof_sheets(tracks: list[dict], src_by_id: dict[int, str]) -> None:
    t2m = tracks[2]["medias"]
    c3, c4 = tracks[3]["medias"], tracks[4]["medias"]
    font_b = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 22)
    font_s = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 14)

    def draw_callout_overlay(dr: ImageDraw.ImageDraw, c: dict, sx: float, sy: float, cw: int) -> None:
        r4k = cam_callout_to_rect(c)
        rx1, ry1, rx2, ry2 = [int(round(r4k[0] * sx)), int(round(r4k[1] * sy)), int(round(r4k[2] * sx)), int(round(r4k[3] * sy))]
        if c["def"].get("kind") == "TypeWinSVG":
            col = tuple(int(round(255 * c["def"][k])) for k in ("borderColorRed", "borderColorGreen", "borderColorBlue"))
            dr.rectangle([rx1, ry1, rx2, ry2], outline=col, width=4)
            dr.rectangle([rx1, max(0, ry1 - 20), min(cw, rx1 + 430), ry1], fill=(10, 14, 20))
            dr.text((rx1 + 4, max(0, ry1 - 18)), c["attributes"]["ident"][:48], fill=col, font=font_s)
        else:
            dr.rectangle([rx1, ry1, rx2, ry2], outline=(83, 246, 250), fill=(16, 24, 34), width=3)
            dr.text((rx1 + 10, ry1 + 10), c["def"]["text"].replace("\r", "\n"), fill=(83, 246, 250), font=font_s)

    def make_tile(clip: dict) -> Image.Image:
        cw, ch = 1280, 720
        is_vid = clip.get("_type") == "UnifiedMedia"
        sid = clip["video"]["src"] if is_vid else clip["src"]
        fname = src_by_id[sid]
        if is_vid:
            tmp_jpg = SCRATCH_DIR / f"_tmp_proof_{clip['id']}.jpg"
            mid_s = t2s(clip["mediaStart"] + clip["duration"] // 2)
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{mid_s:.2f}", "-i", str(CAM_DIR / fname), "-vframes", "1", "-q:v", "3", str(tmp_jpg)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            with Image.open(tmp_jpg) as im:
                tile = im.convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS)
            tmp_jpg.unlink(missing_ok=True)
        else:
            with Image.open(CAM_DIR / fname) as im:
                tile = im.convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS)

        dr = ImageDraw.Draw(tile)
        sx, sy = cw / float(W), ch / float(H)
        st0, en0 = clip["start"], clip["start"] + clip["duration"]
        for c in c3 + c4:
            cst, cen = c["start"], c["start"] + c["duration"]
            if cen <= st0 or cst >= en0:
                continue
            draw_callout_overlay(dr, c, sx, sy, cw)
        dr.rectangle([0, 0, 720, 30], fill=(0, 0, 0))
        tag = "[VIDEO 4K] " if is_vid else ""
        dr.text((8, 4), f"{tag}{fname[:34]} [{t2s(st0):.1f}-{t2s(en0):.1f}s]", fill=(80, 240, 190), font=font_b)
        return tile

    def save_tiles(tiles: list[Image.Image], out_path: pathlib.Path, cols: int = 2) -> None:
        cw, ch = 1280, 720
        rows = math.ceil(len(tiles) / cols)
        canvas = Image.new("RGB", (cw * cols, ch * rows), (12, 16, 22))
        for idx, tile in enumerate(tiles):
            canvas.paste(tile, ((idx % cols) * cw, (idx // cols) * ch))
        canvas.save(out_path, quality=88)
        print(f"[PROOF] {out_path.name}: {len(tiles)} paneles")

    save_tiles([make_tile(cl) for cl in t2m[:10]], OUT_PROOF_1, cols=2)
    save_tiles([make_tile(cl) for cl in t2m[10:20]], OUT_PROOF_2, cols=2)
    save_tiles([make_tile(cl) for cl in t2m[20:30]], OUT_PROOF_3, cols=2)
    save_tiles([make_tile(cl) for cl in t2m[30:]], OUT_PROOF_4, cols=2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Construir proyecto Camtasia 10.0 007MinecraftIALaboratorio.tscproj (ES).")
    parser.add_argument("--dry-run-proofs", action="store_true", help="Valida pistas y genera hojas de prueba sin escribir el .tscproj.")
    parser.add_argument("--force-reset-from-scratch", action="store_true", help="Requerido para escribir/reemplazar .tscproj desde cero.")
    args = parser.parse_args()

    if not args.dry_run_proofs:
        if OUT_TSCPROJ.exists() and not args.force_reset_from_scratch:
            raise SystemExit(
                f"BLOQUEO DE SEGURIDAD: {OUT_TSCPROJ} ya existe y puede contener ediciones manuales "
                "del usuario en Camtasia. Queda prohibido regenerarlo desde cero; aplica parches JSON quirurgicos."
            )
        if not args.force_reset_from_scratch:
            print("[ABORTADO] Ejecuta primero --dry-run-proofs y luego pasa --force-reset-from-scratch para escritura unica.")
            sys.exit(2)

    assert TEMPLATE_TSCPROJ.exists(), f"Falta plantilla Camtasia: {TEMPLATE_TSCPROJ}"
    assert SVG_PATH.exists(), f"Falta SVG Camtasia: {SVG_PATH}"
    tpl = json.loads(TEMPLATE_TSCPROJ.read_text(encoding="utf-8"))
    svg_xml = SVG_PATH.read_text(encoding="utf-8")
    slide_colors = json.loads(COLORS_JSON.read_text(encoding="utf-8"))
    img_cache: dict[str, np.ndarray] = {}

    vo_info = probe_media(CAM_DIR / AUDIO_VO)
    vo_dur_s = vo_info["duration"]
    vo_ticks = int(math.floor(vo_dur_s * FPS)) * TICKS_PER_FRAME
    intro_ticks = s2t(INTRO_S)
    video_end_ticks = int(round((INTRO_S + vo_dur_s + TAIL_S) * FPS)) * TICKS_PER_FRAME
    video_end_s = t2s(video_end_ticks)

    t2_plan = build_track2_slots(video_end_s)
    ids = IdGen(1)
    unique_media = [AUDIO_VO, AUDIO_BG]
    seen = set(unique_media)
    for fname, _, _, _ in t2_plan:
        if fname not in seen:
            unique_media.append(fname)
            seen.add(fname)

    source_bin, meta_map = build_source_bin(ids, unique_media)
    src_by_id = {m["id"]: name for name, m in meta_map.items()}

    # Track 0: Nuclear Baby.mp3 en bucles continuos + fade-out final 1.40s
    t0_medias: list[dict] = []
    bg_meta = meta_map[AUDIO_BG]
    bg_src_id = bg_meta["id"]
    nb_full_t = int(math.floor((bg_meta["duration"] - 0.05) * FPS)) * TICKS_PER_FRAME
    cur_t = 0
    while cur_t < video_end_ticks:
        rem = video_end_ticks - cur_t
        seg_dur = min(nb_full_t, rem)
        is_last = (cur_t + seg_dur) >= video_end_ticks
        params: dict[str, Any] = {}
        if is_last:
            fade_t = min(FADE_OUT_TICKS, max(TICKS_PER_FRAME, seg_dur // 3))
            params = {
                "volume": {
                    "type": "double",
                    "keyframes": [
                        {"endTime": 0, "time": 0, "value": 1.0, "duration": 0},
                        {"endTime": seg_dur - fade_t, "time": seg_dur - fade_t, "value": 1.0, "duration": 0},
                        {"endTime": seg_dur, "time": seg_dur, "value": 0.0, "duration": 0},
                    ],
                }
            }
        t0_medias.append(
            {
                "id": ids.next(),
                "_type": "AMFile",
                "src": bg_src_id,
                "trackNumber": 0,
                "attributes": {"ident": "Nuclear Baby", "gain": 1.0, "mixToMono": False, "loudnessNormalization": True, "sourceFileOffset": 0},
                "channelNumber": "0,1",
                "parameters": params,
                "effects": [],
                "start": cur_t,
                "duration": seg_dur,
                "mediaStart": 0,
                "mediaDuration": seg_dur,
                "scalar": 1,
                "metadata": {"audiateLinkedSession": "", "clipSpeedAttribute": {"type": "bool", "value": False}, "colorAttribute": {"type": "color", "value": [0, 0, 0, 0]}},
                "animationTracks": {},
            }
        )
        cur_t += seg_dur

    # Track 1: Locucion Jesus Conde (WinCompression + Emphasize 0.98)
    vo_meta = meta_map[AUDIO_VO]
    vo_ch = "0" if vo_meta["channels"] == 1 else "0,1"
    t1_medias = [
        {
            "id": ids.next(),
            "_type": "AMFile",
            "src": vo_meta["id"],
            "trackNumber": 0,
            "attributes": {"ident": pathlib.Path(AUDIO_VO).stem, "gain": 1.0, "mixToMono": False, "loudnessNormalization": True, "sourceFileOffset": 0},
            "channelNumber": vo_ch,
            "parameters": {},
            "effects": [
                {
                    "effectName": "WinCompression",
                    "bypassed": False,
                    "category": "categoryAudioEffects",
                    "parameters": {"ratio": 10.0, "threshold": -20.0, "gain": 9.0, "attack": 0.0, "release": 3500.0, "preset": 1},
                    "metadata": {"presetName": "Compresión de audio"},
                },
                {
                    "effectName": "Emphasize",
                    "bypassed": False,
                    "category": "categoryAudioEffects",
                    "parameters": {"emphasizeAmount": 0.98, "emphasizeRampPosition": 0, "emphasizeRampInTime": 705600000, "emphasizeRampOutTime": 705600000},
                    "metadata": {"default-Emphasize_emphasizeAmount": {"type": "double", "value": 0.8}, "presetName": "Enfatizar"},
                },
            ],
            "start": intro_ticks,
            "duration": vo_ticks,
            "mediaStart": 0,
            "mediaDuration": vo_ticks,
            "scalar": 1,
            "metadata": {"audiateLinkedSession": "", "clipSpeedAttribute": {"type": "bool", "value": False}, "colorAttribute": {"type": "color", "value": [0, 0, 0, 0]}},
            "animationTracks": {},
        }
    ]

    # Track 2: 39 Segmentos Continuos 4K + GradientWipe
    t2_medias: list[dict] = []
    t2_trans: list[dict] = []
    for fname, s0, s1, ms0 in t2_plan:
        st, en, mst = s2t(s0), s2t(s1), s2t(ms0)
        dur = en - st
        m_info = meta_map[fname]
        if m_info["type"] == "png":
            item = {
                "id": ids.next(),
                "_type": "IMFile",
                "src": m_info["id"],
                "trackNumber": 0,
                "trimStartSum": 0,
                "attributes": {"ident": pathlib.Path(fname).stem},
                "parameters": {"geometryCrop0": 0.0, "geometryCrop1": 0.0, "geometryCrop2": 0.0, "geometryCrop3": 0.0},
                "effects": [],
                "start": st,
                "duration": dur,
                "mediaStart": 0,
                "mediaDuration": 1,
                "scalar": 1,
                "metadata": {"audiateLinkedSession": "", "clipSpeedAttribute": {"type": "bool", "value": False}, "colorAttribute": {"type": "color", "value": [0, 0, 0, 0]}},
                "animationTracks": {},
            }
        else:
            clip_max_ticks = int(math.floor(m_info["duration"] * FPS)) * TICKS_PER_FRAME
            assert mst + dur <= clip_max_ticks, (
                f"Clip {fname} insuficiente: necesita {t2s(mst + dur):.2f}s > fichero {t2s(clip_max_ticks):.2f}s"
            )
            item = {
                "id": ids.next(),
                "_type": "UnifiedMedia",
                "video": {
                    "id": ids.next(),
                    "_type": "VMFile",
                    "src": m_info["id"],
                    "trackNumber": 0,
                    "attributes": {"ident": pathlib.Path(fname).stem},
                    "parameters": {"geometryCrop0": 0.0, "geometryCrop1": 0.0, "geometryCrop2": 0.0, "geometryCrop3": 0.0},
                    "effects": [],
                    "start": st,
                    "duration": dur,
                    "mediaStart": mst,
                    "mediaDuration": dur,
                    "scalar": 1,
                    "animationTracks": {},
                },
                "audio": {
                    "id": ids.next(),
                    "_type": "AMFile",
                    "src": m_info["id"],
                    "trackNumber": 1,
                    "attributes": {"ident": "", "gain": 0.0, "mixToMono": False, "loudnessNormalization": True, "sourceFileOffset": 0},
                    "channelNumber": "0,1",
                    "parameters": {},
                    "effects": [],
                    "start": st,
                    "duration": dur,
                    "mediaStart": mst,
                    "mediaDuration": dur,
                    "scalar": 1,
                    "animationTracks": {},
                },
                "effects": [],
                "start": st,
                "duration": dur,
                "mediaStart": mst,
                "mediaDuration": dur,
                "scalar": 1,
                "metadata": {
                    "audiateLinkedSession": "",
                    "clipSpeedAttribute": {"type": "bool", "value": False},
                    "colorAttribute": {"type": "color", "value": [0, 0, 0, 0]},
                    "default-anchor0": {"type": "double", "value": 0.0},
                    "default-anchor1": {"type": "double", "value": 0.0},
                    "default-anchor2": {"type": "double", "value": 0.0},
                    "default-height": {"type": "double", "value": float(H)},
                    "default-rotation0": {"type": "double", "value": 0.0},
                    "default-rotation1": {"type": "double", "value": 0.0},
                    "default-rotation2": {"type": "double", "value": 0.0},
                    "default-scale0": {"type": "double", "value": 1.0},
                    "default-scale1": {"type": "double", "value": 1.0},
                    "default-scale2": {"type": "double", "value": 1.0},
                    "default-shear0": {"type": "double", "value": 0.0},
                    "default-shear1": {"type": "double", "value": 0.0},
                    "default-shear2": {"type": "double", "value": 0.0},
                    "default-translation0": {"type": "double", "value": 0.0},
                    "default-translation1": {"type": "double", "value": 0.0},
                    "default-translation2": {"type": "double", "value": 0.0},
                    "default-width": {"type": "double", "value": float(W)},
                },
                "animationTracks": {},
            }
        t2_medias.append(item)

    for left_m, right_m in zip(t2_medias, t2_medias[1:]):
        if left_m.get("_type") == "IMFile" or right_m.get("_type") == "IMFile":
            t2_trans.append(make_gradient_wipe(left_id=left_m["id"], right_id=right_m["id"], dur=TRANS_WIPE_TICKS))

    t3_specs, t4_specs = build_callout_specs(slide_colors, img_cache, video_end_s)
    t3_medias = [make_rect_callout(ids, svg_xml, lbl, s0, s1, rect, col, border_w=12.5) for (_, s0, s1, rect, col, lbl) in t3_specs]

    t4_medias: list[dict] = []
    t4_trans: list[dict] = []
    for item in t4_specs:
        _, _, s0, s1, txt, rect = item
        badge = make_text_badge(ids, txt, s0, s1, rect)
        t4_medias.append(badge)
        t4_trans.append(make_gradient_wipe(right_id=badge["id"], dur=TRANS_WIPE_TICKS))
        t4_trans.append(make_gradient_wipe(left_id=badge["id"], dur=TRANS_WIPE_TICKS))

    tracks = [
        {"trackIndex": 0, "medias": t0_medias, "parameters": {}},
        {"trackIndex": 1, "medias": t1_medias, "parameters": {}},
        {"trackIndex": 2, "medias": t2_medias, "transitions": t2_trans, "parameters": {}},
        {"trackIndex": 3, "medias": t3_medias, "parameters": {}},
        {"trackIndex": 4, "medias": t4_medias, "transitions": t4_trans, "parameters": {}},
    ]

    validate_all_tracks(tracks, video_end_ticks)
    generate_word_audit(tracks)
    render_proof_sheets(tracks, src_by_id)

    if args.dry_run_proofs:
        print(
            f"[DRY-RUN OK] Validacion matematica y pruebas visuales OK "
            f"(dur={video_end_s:.2f}s, Track0={len(t0_medias)}, Track2={len(t2_medias)}, T3={len(t3_medias)}, T4={len(t4_medias)}). "
            f"NO se ha escrito {OUT_TSCPROJ.name}."
        )
        return

    project = copy.deepcopy(tpl)
    project["sourceBin"] = source_bin
    project["timeline"]["sceneTrack"]["scenes"][0]["csml"]["tracks"] = tracks
    project["timeline"]["trackAttributes"] = [
        {
            "ident": name,
            "audioMuted": False,
            "videoHidden": False,
            "magnetic": False,
            "matte": 0,
            "solo": False,
            "metadata": {"IsLocked": "False", "WinTrackHeight": "78"},
        }
        for name in [
            "Musica de Fondo",
            "Locucion Jesus Conde",
            "Visuales 4K y Clips",
            "Marcadores Primarios",
            "Citas y Portales",
        ]
    ]
    if "metadata" in project:
        project["metadata"]["Title"] = "007MinecraftIALaboratorio"
        project["metadata"]["Language"] = "ESN"
        project["metadata"]["ProjectThumbnail"] = ""

    CAM_DIR.mkdir(parents=True, exist_ok=True)
    OUT_TSCPROJ.write_text(json.dumps(project, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[BUILD OK] {OUT_TSCPROJ} escrito ({OUT_TSCPROJ.stat().st_size:,} bytes) | "
        f"dur={video_end_s:.2f}s | Track0={len(t0_medias)} | Track2={len(t2_medias)} ({len(t2_trans)} wipes) | "
        f"T3={len(t3_medias)} | T4={len(t4_medias)}"
    )


if __name__ == "__main__":
    main()
