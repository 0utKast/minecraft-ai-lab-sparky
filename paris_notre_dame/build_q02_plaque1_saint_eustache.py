#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Quartier 2 (Halles) Fase B · Bloque 1:
  Placa #5 «Église Saint-Eustache» (Rue Rambuteau / Jardin Nelson-Mandela)

Reconstrucción escultórica completa de la gran basílica gótico-renacentista (1532–1637):
  - Orientación geodésica real centrada en (-1052.0, -1352.0), eje principal -17.0° (152 x 68 bloques),
    evaluada mediante mapeo inverso continuo (x, z) -> (u, v) sin huecos de rotación:
      * Fachada occidental clásica de Mansart de Jouy (1754–1788): doble columnata, frontón clásico,
        torre norte completa con linterna (Y=123) y torre sur históricamente inacabada (Y=99).
      * Nave central elevada (Y=96..108) con claristorio calado de vitrales, cubierta de pizarra a dos aguas,
        dobles naves laterales escalonadas, capillas radiales y dobles hileras de arbotantes exteriores
        (arcs-boutants) con pináculos.
      * Transepto cruciforme monumental con fachadas norte y sur esculpidas, grandes rosetones (rosaces)
        policromados, hastiales apuntados, torrecillas de esquina y aguja (flèche) de crucero (Y=126).
      * Ábside semicircular (chevet) y Chapelle de la Vierge al este.
      * Interior transitable: Gran Órgano Van den Heuvel dorado, altar mayor, iluminación y suelo ajedrezado.
  - Parvis exterior con escultura monumental «Écoute» (Henri de Miller, 1986) en (-1104, 64, -1293),
    bancos Davioud, farolas Oudry, Pelle Starck en (-1124, 64, -1303) y NPC Maître Pierre Lemercier.

Uso:
  python paris_notre_dame/build_q02_plaque1_saint_eustache.py --dry-run
  python paris_notre_dame/build_q02_plaque1_saint_eustache.py --live
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
DATA_DIR = PARIS_DIR / "data"
ELEVATIONS_PNG = PARIS_DIR / "q02_plaque1_saint_eustache_elevations.png"
ISO_3D_PNG = PARIS_DIR / "q02_plaque1_saint_eustache_iso_3d.png"

sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import audit_quartier as aq  # noqa: E402
import mc_bridge  # noqa: E402
from build_chatelet_hero_upgrade import BLOCK_RGB as _HERO_RGB, NON_SOLID_SET, VALID_BASE_BLOCKS, base_block_id  # noqa: E402
from build_history_plaque_scenes import STARCK_BG, _snbt_str, add_pelle_blocks, build_pelle_starck_nbt  # noqa: E402
from build_q02_halles_phase_a import _scanline_fill_poly  # noqa: E402
from fix_paris_street_signs import OverlayWorld  # noqa: E402
from paris_coords import latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# Centro y orientación geodésica real comprobada contra OSM + IGN
SE_CX, SE_CZ = -1052.0, -1352.0
SE_ANG = math.radians(-17.0)
CA, SA = math.cos(SE_ANG), math.sin(SE_ANG)

VALID_BLOCKS = VALID_BASE_BLOCKS | {
    "minecraft:stone",
    "minecraft:andesite",
    "minecraft:polished_andesite",
    "minecraft:cobblestone",
    "minecraft:stone_bricks",
    "minecraft:chiseled_stone_bricks",
    "minecraft:smooth_stone",
    "minecraft:smooth_stone_slab",
    "minecraft:sandstone",
    "minecraft:cut_sandstone",
    "minecraft:chiseled_sandstone",
    "minecraft:smooth_sandstone",
    "minecraft:smooth_sandstone_slab",
    "minecraft:end_stone_bricks",
    "minecraft:polished_deepslate",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_brick_wall",
    "minecraft:deepslate_tiles",
    "minecraft:gray_concrete",
    "minecraft:dark_prismarine",
    "minecraft:dark_oak_stairs",
    "minecraft:dark_oak_planks",
    "minecraft:dark_oak_slab",
    "minecraft:iron_bars",
    "minecraft:gold_block",
    "minecraft:copper_block",
    "minecraft:waxed_oxidized_copper",
    "minecraft:waxed_weathered_copper",
    "minecraft:blue_stained_glass",
    "minecraft:light_blue_stained_glass",
    "minecraft:yellow_stained_glass",
    "minecraft:red_stained_glass",
    "minecraft:purple_stained_glass",
    "minecraft:white_stained_glass",
    "minecraft:lantern",
    "minecraft:sea_lantern",
}

BLOCK_RGB: dict[str, tuple[int, int, int]] = dict(_HERO_RGB)
BLOCK_RGB.update(
    {
        "minecraft:andesite": (132, 134, 136),
        "minecraft:polished_andesite": (146, 148, 150),
        "minecraft:cobblestone": (118, 118, 120),
        "minecraft:cut_sandstone": (219, 206, 168),
        "minecraft:chiseled_sandstone": (212, 198, 156),
        "minecraft:smooth_sandstone": (224, 212, 174),
        "minecraft:smooth_sandstone_slab": (224, 212, 174),
        "minecraft:end_stone_bricks": (215, 208, 166),
        "minecraft:polished_deepslate": (68, 72, 78),
        "minecraft:deepslate_bricks": (62, 65, 72),
        "minecraft:deepslate_brick_wall": (62, 65, 72),
        "minecraft:deepslate_tiles": (54, 57, 63),
        "minecraft:gray_concrete": (70, 74, 80),
        "minecraft:dark_oak_planks": (74, 50, 32),
        "minecraft:dark_oak_stairs": (76, 52, 34),
        "minecraft:dark_oak_slab": (74, 50, 32),
        "minecraft:gold_block": (236, 196, 62),
        "minecraft:copper_block": (184, 110, 74),
        "minecraft:waxed_oxidized_copper": (82, 154, 132),
        "minecraft:waxed_weathered_copper": (106, 154, 132),
        "minecraft:blue_stained_glass": (64, 108, 206),
        "minecraft:light_blue_stained_glass": (142, 192, 224),
        "minecraft:yellow_stained_glass": (238, 204, 86),
        "minecraft:red_stained_glass": (198, 62, 68),
        "minecraft:purple_stained_glass": (148, 74, 196),
        "minecraft:white_stained_glass": (236, 244, 248),
        "minecraft:lantern": (246, 214, 120),
    }
)


def to_uv(x: float, z: float) -> tuple[float, float]:
    dx = x - SE_CX
    dz = z - SE_CZ
    return dx * CA + dz * SA, -dx * SA + dz * CA


def uv_to_xz(u: float, v: float) -> tuple[int, int]:
    wx = SE_CX + u * CA - v * SA
    wz = SE_CZ + u * SA + v * CA
    return int(round(wx)), int(round(wz))


def _native_plaque_nbt(header: str, title: str, subtitle: str, yaw_deg: float, scale: float = 0.50, tag: str = "paris_saint_eustache_hero") -> str:
    parts = [
        f'{{text:{_snbt_str(header + chr(10))},color:"#F5C85C",bold:1b}}',
        f'{{text:{_snbt_str(title)},color:"white",bold:1b}}',
    ]
    if subtitle:
        parts.append(f'{{text:{_snbt_str(chr(10) + subtitle)},color:"#D4DCE4",bold:0b}}')
    extra_snbt = ",".join(parts)
    return (
        f'{{text:{{text:"",extra:[{extra_snbt}]}},billboard:"fixed",alignment:"center",'
        f'line_width:190,background:{STARCK_BG},brightness:{{block:15,sky:15}},'
        f'shadow:0b,see_through:0b,view_range:0.80f,Rotation:[{yaw_deg:.1f}f,0.0f],'
        f'Tags:["{tag}"],transformation:{{left_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],'
        f'right_rotation:[0f,0f,0f,1f],scale:[{scale:.2f}f,{scale:.2f}f,{scale:.2f}f]}}}}'
    )


class SaintEustacheBuilder:
    """Reconstruye íntegramente l'Église Saint-Eustache, Écoute y su parvis en Les Halles."""

    def __init__(self, world: aq.AnvilWorld) -> None:
        self.world = world
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.current_wave = "Wave0_Demolish_Box"
        self.display_entities: list[dict[str, Any]] = []
        self.bbox = (-1144, -964, -1410, -1290)

    def set_block(self, x: int, y: int, z: int, blk: str) -> None:
        if blk != "minecraft:air" and base_block_id(blk) not in VALID_BLOCKS:
            raise ValueError(f"Bloque no permitido: {blk}")
        pt = (int(x), int(y), int(z))
        self.voxels[pt] = blk
        self.waves.setdefault(self.current_wave, {})[pt] = blk

    def fill_box(self, x0: int, y0: int, z0: int, x1: int, y1: int, z1: int, blk: str) -> None:
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                for z in range(min(z0, z1), max(z0, z1) + 1):
                    self.set_block(x, y, z, blk)

    def _stained_glass(self, u: float, v: float, y: int) -> str:
        palette = (
            "minecraft:blue_stained_glass",
            "minecraft:light_blue_stained_glass",
            "minecraft:yellow_stained_glass",
            "minecraft:red_stained_glass",
            "minecraft:purple_stained_glass",
        )
        idx = int(abs(round(u)) * 3 + abs(round(v)) * 5 + y * 2) % len(palette)
        return palette[idx]

    # ------------------------------------------------------------------
    # WAVE 0: Demolición limpia de la caja provisional Fase A
    # ------------------------------------------------------------------
    def build_wave0_demolish(self) -> int:
        self.current_wave = "Wave0_Demolish_Box"
        feats = json.loads((DATA_DIR / "ign_bdtopo_q02_halles_west.geojson").read_text(encoding="utf-8"))["features"]
        se_ign = next(f for f in feats if str(f.get("id")) == "batiment.28901132")
        g = se_ign["geometry"]
        ring = g["coordinates"][0][0] if g["type"] == "MultiPolygon" else g["coordinates"][0]
        ign_cells = _scanline_fill_poly([latlon_to_mc(p[1], p[0]) for p in ring], self.bbox)

        osm = json.loads((DATA_DIR / "osm_q02_halles_west.json").read_text(encoding="utf-8"))["elements"]
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm if e["type"] == "node"}
        se_osm = next(e for e in osm if e.get("type") == "way" and "Saint-Eustache" in (e.get("tags") or {}).get("name", "") and (e.get("tags") or {}).get("building") == "church")
        osm_cells = _scanline_fill_poly([latlon_to_mc(*nodes[n]) for n in se_osm["nodes"] if n in nodes], self.bbox)

        clear_cells = ign_cells | osm_cells
        x0, x1, z0, z1 = self.bbox
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                u, v = to_uv(x + 0.5, z + 0.5)
                if -77.5 <= u <= 77.5 and -35.5 <= v <= 35.5:
                    clear_cells.add((x, z))

        for x, z in clear_cells:
            self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 2 else "minecraft:smooth_sandstone")
            for y in range(64, 118):
                if self.world.get_block(x, y, z) != "minecraft:air":
                    self.set_block(x, y, z, "minecraft:air")

        # Mantener limpia y bien respaldada la placa existente `RUE DE TURBIGO` en (-1006.5, 67.15, -1328.94)
        self.set_block(-1007, 63, -1330, "minecraft:polished_andesite")
        self.set_block(-1007, 64, -1330, "minecraft:polished_deepslate")
        self.set_block(-1007, 65, -1330, "minecraft:deepslate_brick_wall")
        self.set_block(-1007, 66, -1330, "minecraft:deepslate_brick_wall")
        self.set_block(-1007, 67, -1330, "minecraft:dark_prismarine")
        self.set_block(-1007, 68, -1330, "minecraft:dark_prismarine")
        self.set_block(-1007, 69, -1330, "minecraft:smooth_stone_slab")
        return len(clear_cells)

    # ------------------------------------------------------------------
    # WAVE 1: Reconstrucción escultórica de l'Église Saint-Eustache
    # ------------------------------------------------------------------
    def build_wave1_basilica(self) -> None:
        self.current_wave = "Wave1_Basilica_Saint_Eustache"
        x0, x1, z0, z1 = self.bbox

        # Malla de crujías estructurales (5 tramos nave + 3 tramos coro)
        bay_us = (-58.0, -48.0, -38.0, -28.0, -18.0, 18.0, 28.0, 38.0, 48.0)

        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                u, v = to_uv(x + 0.5, z + 0.5)
                av = abs(v)

                # ---- 1) NAVE + CORO + DOBLES NAVES LATERALES + CAPILLAS (-64..48) ----
                if -64.0 <= u <= 48.0 and (not (-12.5 < u < 12.5)):
                    in_bay_line = min(abs(u - bu) for bu in bay_us) <= 1.05
                    # Suelo interior transitable
                    if av <= 27.5:
                        self.set_block(x, 63, z, "minecraft:smooth_sandstone" if (int(round(u)) + int(round(v))) % 2 == 0 else "minecraft:polished_andesite")

                    # NAVE CENTRAL (|v| <= 11.2, Y=64..108)
                    if av <= 11.2:
                        # Techo abovedado y cubierta inclinada a dos aguas (2 bloques de espesor -> 0 huecos en diagonal)
                        roof_y = int(round(97.0 + (11.2 - av) * 1.0))
                        self.set_block(x, roof_y - 1, z, "minecraft:deepslate_bricks")
                        self.set_block(x, roof_y, z, "minecraft:waxed_oxidized_copper" if av <= 0.8 else "minecraft:deepslate_tiles")
                        if 9.2 <= av <= 11.2:
                            self.set_block(x, 96, z, "minecraft:cut_sandstone")
                            if in_bay_line:
                                # Grandes pilares corintios desde suelo hasta bóveda + lámpara a media altura
                                for y in range(64, 97):
                                    self.set_block(x, y, z, "minecraft:chiseled_sandstone" if y in (76, 82, 95) else "minecraft:smooth_sandstone")
                            else:
                                # Arcos bajos abiertos hacia las naves laterales (y=64..80 transitable)
                                for y in range(79, 83):
                                    self.set_block(x, y, z, "minecraft:cut_sandstone")
                                # Claristorio con vitrales altos (y=83..95)
                                win_u = ((u - 13.0) % 10.0)
                                is_lancet = 2.0 <= win_u <= 8.0 and abs(win_u - 5.0) >= 0.7
                                for y in range(83, 96):
                                    if is_lancet and 84 <= y <= 93 - int(max(0.0, abs(win_u - 5.0) - 1.5)):
                                        self.set_block(x, y, z, self._stained_glass(u, v, y))
                                    else:
                                        self.set_block(x, y, z, "minecraft:smooth_sandstone")

                    # NAVE LATERAL INTERIOR (11.2 < |v| <= 20.5, cubierta Y=84)
                    elif 11.2 < av <= 20.5:
                        self.set_block(x, 84, z, "minecraft:deepslate_tiles")
                        if 18.8 <= av <= 20.5 and in_bay_line:
                            for y in range(64, 84):
                                self.set_block(x, y, z, "minecraft:smooth_sandstone")
                        elif 18.8 <= av <= 20.5:
                            for y in range(78, 84):
                                self.set_block(x, y, z, "minecraft:cut_sandstone")

                    # CAPILLAS EXTERIORES (20.5 < |v| <= 28.0, cubierta Y=77)
                    elif 20.5 < av <= 28.0:
                        self.set_block(x, 77, z, "minecraft:deepslate_bricks")
                        if av >= 26.2:
                            # Muro exterior de capillas con ventanales renacentistas
                            win_u = ((u - 13.0) % 10.0)
                            is_win = (not in_bay_line) and (2.2 <= win_u <= 7.8)
                            for y in range(64, 77):
                                if y in (64, 75, 76):
                                    self.set_block(x, y, z, "minecraft:cut_sandstone")
                                elif is_win and 66 <= y <= 73:
                                    self.set_block(x, y, z, self._stained_glass(u, v, y))
                                else:
                                    self.set_block(x, y, z, "minecraft:smooth_sandstone")

                    # ARBOTANTES EXTERIORES (arcs-boutants) Y PINÁCULOS EN CADA CRUJÍA
                    if in_bay_line and 11.3 <= av <= 30.8:
                        if 26.8 <= av <= 30.8:
                            # Contrafuerte exterior + pináculo calizo (Y=64..100)
                            top_p = 100 if 27.6 <= av <= 29.8 else 94
                            for y in range(64, top_p + 1):
                                self.set_block(x, y, z, "minecraft:chiseled_sandstone" if y in (78, 88, 95, 100) else "minecraft:cut_sandstone")
                        else:
                            # Doble arco aéreo (arbotante inferior y superior saltando sobre la cubierta)
                            t_frac = (27.2 - av) / 16.0  # 0 fuera -> 1 en el claristorio
                            arch_low = int(round(80.0 + 7.5 * t_frac + 1.5 * math.sin(t_frac * math.pi)))
                            arch_hi = int(round(86.5 + 8.5 * t_frac + 1.5 * math.sin(t_frac * math.pi)))
                            self.set_block(x, arch_low, z, "minecraft:smooth_sandstone")
                            self.set_block(x, arch_low + 1, z, "minecraft:cut_sandstone")
                            self.set_block(x, arch_hi, z, "minecraft:smooth_sandstone")
                            self.set_block(x, arch_hi + 1, z, "minecraft:cut_sandstone")

                # ---- 2) FACHADA OCCIDENTAL CLÁSICA Y TORRES ASIMÉTRICAS (-76..-64) ----
                elif -76.5 <= u < -64.0 and av <= 27.5:
                    self.set_block(x, 63, z, "minecraft:smooth_sandstone")
                    in_front_col = (-76.0 <= u <= -73.5) and (min(abs(v - cv) for cv in (-24, -18, -12, -5.5, 5.5, 12, 18, 24)) <= 1.05)
                    in_west_wall = (-73.5 < u <= -64.0)
                    in_north_tower = (-26.5 <= v <= -13.5)
                    in_south_tower = (13.5 <= v <= 26.5)

                    # Portales abiertos transitables (central |v|<=3.8, laterales 10.5<=|v|<=15.0)
                    open_portal = (av <= 3.6) or (10.8 <= av <= 14.5)
                    if in_front_col:
                        col_top = 95 if av <= 14.0 else 80
                        for y in range(64, col_top):
                            self.set_block(x, y, z, "minecraft:chiseled_sandstone" if y in (77, 94) else "minecraft:smooth_sandstone")
                    if in_west_wall:
                        # Altura base clásica
                        if av <= 13.5:
                            # Centro con frontón triangular (Y=94..103)
                            ped_top = int(round(94 + max(0.0, 9.5 - av * 0.72)))
                            for y in range(64, ped_top + 1):
                                if open_portal and y <= 74:
                                    continue
                                if (u <= -71.5 or u >= -65.5 or y >= 92 or y == 75):
                                    self.set_block(x, y, z, "minecraft:cut_sandstone" if y in (75, 93, ped_top) else "minecraft:smooth_sandstone")
                        elif in_north_tower:
                            # TORRE NORTE COMPLETA (Y=64..114 + linterna Y=115..122)
                            is_t_edge = (u <= -72.0 or u >= -65.5 or v <= -24.5 or v >= -15.5)
                            for y in range(64, 114):
                                if open_portal and y <= 72:
                                    continue
                                is_belfry = (97 <= y <= 109) and (abs(u + 68.5) <= 2.2 or abs(v + 20.0) <= 2.2)
                                if y in (76, 94, 112, 113):
                                    self.set_block(x, y, z, "minecraft:cut_sandstone")
                                elif is_t_edge and not is_belfry:
                                    self.set_block(x, y, z, "minecraft:smooth_sandstone")
                            # Linterna octogonal + cúpula cobre + cruz
                            dist_tn = math.hypot(u + 68.5, v + 20.0)
                            if dist_tn <= 3.2:
                                for y in range(114, 119):
                                    if dist_tn >= 2.1:
                                        self.set_block(x, y, z, "minecraft:light_blue_stained_glass" if y in (115, 116) else "minecraft:cut_sandstone")
                                dome_h = int(round(119 + max(0.0, 3.0 - dist_tn)))
                                for y in range(119, dome_h + 1):
                                    self.set_block(x, y, z, "minecraft:waxed_oxidized_copper")
                                if dist_tn <= 0.75:
                                    for y in range(122, 125):
                                        self.set_block(x, y, z, "minecraft:gold_block")
                        elif in_south_tower:
                            # TORRE SUR HISTÓRICAMENTE INACABADA (termina en balaustrada Y=97)
                            is_t_edge = (u <= -72.0 or u >= -65.5 or v >= 24.5 or v <= 15.5)
                            for y in range(64, 97):
                                if open_portal and y <= 72:
                                    continue
                                if y in (76, 95, 96):
                                    self.set_block(x, y, z, "minecraft:cut_sandstone")
                                elif is_t_edge:
                                    self.set_block(x, y, z, "minecraft:smooth_sandstone")
                            if is_t_edge:
                                self.set_block(x, 97, z, "minecraft:iron_bars")
                                if (u <= -72.0 or u >= -65.5) and (v <= 16.0 or v >= 24.0):
                                    self.set_block(x, 97, z, "minecraft:chiseled_sandstone")
                                    self.set_block(x, 98, z, "minecraft:smooth_sandstone_slab")

                # ---- 3) TRANSEPTO CRUCIFORME MONUMENTAL Y ROSETONES (-12.5..12.5) ----
                elif -12.5 <= u <= 12.5 and av <= 34.5:
                    self.set_block(x, 63, z, "minecraft:smooth_sandstone" if (int(round(u)) + int(round(v))) % 2 == 0 else "minecraft:polished_andesite")
                    # Cubierta inclinada del transepto en E–W hacia cresta u=0 + hastiales (pignons) en |v|=32..34
                    tr_ridge_y = int(round(97.0 + (12.5 - abs(u)) * 0.90))
                    is_turret_nw = (-12.5 <= u <= -9.5) and (31.0 <= av <= 34.5)
                    is_turret_ne = (9.5 <= u <= 12.5) and (31.0 <= av <= 34.5)

                    if is_turret_nw or is_turret_ne:
                        # Torrecillas de escalera hexagonales en las 4 esquinas del transepto (Y=64..106)
                        for y in range(64, 103):
                            self.set_block(x, y, z, "minecraft:cut_sandstone" if y in (76, 88, 98, 102) else "minecraft:smooth_sandstone")
                        self.set_block(x, 103, z, "minecraft:waxed_oxidized_copper")
                        self.set_block(x, 104, z, "minecraft:waxed_oxidized_copper")
                        self.set_block(x, 105, z, "minecraft:gold_block")
                    elif 31.5 <= av <= 34.2:
                        # FACHADA TRANSEPTO SUR/NORTE: portal abierto, rosetón gigante (rosace), pignon apuntado
                        gable_top = int(round(96.0 + max(0.0, (11.5 - abs(u)) * 1.05)))
                        dist_rose = math.hypot(u, 86.5)
                        for y in range(64, gable_top + 1):
                            # Portal caminable en planta baja (|u|<=3.8, y<=74)
                            if abs(u) <= 3.8 and y <= 73:
                                continue
                            # Tímpano esculpido sobre el portal
                            if abs(u) <= 4.5 and 74 <= y <= 78:
                                self.set_block(x, y, z, "minecraft:chiseled_sandstone")
                                continue
                            # Gran Rosetón radial en y=86.5, r <= 6.2
                            r_rose = math.hypot(u, y - 86.5)
                            if r_rose <= 6.2:
                                if r_rose >= 5.3 or abs(u) <= 0.6 or abs(y - 86.5) <= 0.6:
                                    self.set_block(x, y, z, "minecraft:cut_sandstone")
                                else:
                                    self.set_block(x, y, z, self._stained_glass(u, y, int(round(r_rose))))
                            elif y in (76, 95):
                                self.set_block(x, y, z, "minecraft:cut_sandstone")
                            elif y >= gable_top - 1:
                                self.set_block(x, y, z, "minecraft:deepslate_tiles")
                            else:
                                self.set_block(x, y, z, "minecraft:smooth_sandstone")
                        if abs(u) <= 0.8:
                            for y in range(gable_top + 1, gable_top + 4):
                                self.set_block(x, y, z, "minecraft:gold_block")
                    else:
                        # Tejado del brazo del transepto (2 bloques de espesor)
                        self.set_block(x, tr_ridge_y - 1, z, "minecraft:deepslate_bricks")
                        self.set_block(x, tr_ridge_y, z, "minecraft:waxed_oxidized_copper" if abs(u) <= 0.8 else "minecraft:deepslate_tiles")
                        # Muros laterales del transepto fuera de los arcos hacia las naves (27.5 <= |v| < 31.5)
                        if 27.5 <= av < 31.5 and abs(u) >= 10.6:
                            for y in range(64, tr_ridge_y):
                                is_tr_win = 82 <= y <= 92 and 28.4 <= av <= 30.6
                                self.set_block(x, y, z, self._stained_glass(u, v, y) if is_tr_win else "minecraft:smooth_sandstone")
                        # Pilares maestros del crucero (4 esquinas del cuadrado central)
                        if 9.5 <= abs(u) <= 12.2 and 9.5 <= av <= 12.2:
                            for y in range(64, 98):
                                self.set_block(x, y, z, "minecraft:chiseled_sandstone" if y % 8 == 0 else "minecraft:smooth_sandstone")

                    # AGUJA / FLÈCHE DEL CRUCERO EN (u=0, v=0, Y=108..126)
                    r_cross = math.hypot(u, v)
                    if r_cross <= 3.0:
                        for y in range(107, 114):
                            if r_cross <= 2.4:
                                self.set_block(x, y, z, "minecraft:waxed_weathered_copper" if y in (107, 113) else "minecraft:dark_oak_planks")
                    if r_cross <= 1.8:
                        for y in range(114, 120):
                            self.set_block(x, y, z, "minecraft:waxed_oxidized_copper")
                    if r_cross <= 0.9:
                        for y in range(120, 127):
                            self.set_block(x, y, z, "minecraft:gold_block" if y >= 123 else "minecraft:waxed_oxidized_copper")

                # ---- 4) ÁBSIDE SEMICIRCULAR (CHEVET) Y CHAPELLE DE LA VIERGE (+48..+76) ----
                elif u > 48.0:
                    r_apse = math.hypot(u - 48.0, v)
                    if r_apse <= 27.5:
                        self.set_block(x, 63, z, "minecraft:smooth_sandstone" if (int(round(u)) + int(round(v))) % 2 == 0 else "minecraft:polished_andesite")
                        ang_a = abs(math.degrees(math.atan2(v, max(0.01, u - 48.0))))
                        in_rad_pier = (ang_a % 22.5) <= 4.5
                        if r_apse <= 11.5:
                            roof_a = int(round(97.0 + (11.5 - r_apse) * 0.95))
                            self.set_block(x, roof_a - 1, z, "minecraft:deepslate_bricks")
                            self.set_block(x, roof_a, z, "minecraft:deepslate_tiles")
                            if 9.5 <= r_apse <= 11.5:
                                if in_rad_pier:
                                    for y in range(64, 97):
                                        self.set_block(x, y, z, "minecraft:smooth_sandstone")
                                else:
                                    for y in range(79, 83):
                                        self.set_block(x, y, z, "minecraft:cut_sandstone")
                                    for y in range(83, 96):
                                        self.set_block(x, y, z, self._stained_glass(u, v, y) if 85 <= y <= 93 else "minecraft:smooth_sandstone")
                        elif 11.5 < r_apse <= 20.5:
                            self.set_block(x, 84, z, "minecraft:deepslate_tiles")
                        elif 20.5 < r_apse <= 27.5:
                            self.set_block(x, 77, z, "minecraft:deepslate_bricks")
                            if r_apse >= 25.4:
                                for y in range(64, 77):
                                    is_a_win = (not in_rad_pier) and 66 <= y <= 73
                                    self.set_block(x, y, z, self._stained_glass(u, v, y) if is_a_win else "minecraft:smooth_sandstone")
                        # Arbotantes radiales del chevet
                        if in_rad_pier and 11.5 < r_apse <= 28.5:
                            if r_apse >= 25.5:
                                for y in range(64, 96):
                                    self.set_block(x, y, z, "minecraft:cut_sandstone")
                            else:
                                t_f = (26.0 - r_apse) / 14.5
                                ay_h = int(round(84.0 + 9.0 * t_f))
                                self.set_block(x, ay_h, z, "minecraft:smooth_sandstone")
                                self.set_block(x, ay_h + 1, z, "minecraft:cut_sandstone")

                    # Capilla axial de la Virgen (Chapelle de la Vierge, u=+66..+76, |v|<=9)
                    elif math.hypot(u - 69.0, v * 1.1) <= 8.5:
                        r_lc = math.hypot(u - 69.0, v * 1.1)
                        self.set_block(x, 63, z, "minecraft:smooth_sandstone")
                        self.set_block(x, int(round(78 + max(0.0, (8.5 - r_lc) * 0.5))), z, "minecraft:deepslate_tiles")
                        if r_lc >= 6.8:
                            for y in range(64, 78):
                                self.set_block(x, y, z, self._stained_glass(u, v, y) if (67 <= y <= 74 and (int(round(v)) % 3 != 0)) else "minecraft:smooth_sandstone")

                # ---- 5) DETALLES INTERIORES TRANSITABLES ----
                # Gran Órgano Van den Heuvel bajo tribuna oeste (u=-62..-57, |v|<=8.5, y=75..92)
                if -62.5 <= u <= -57.5 and av <= 8.5:
                    for y in range(74, 76):
                        self.set_block(x, y, z, "minecraft:dark_oak_planks")
                    if u >= -59.2:
                        for y in range(76, 92):
                            is_pipe = (int(round(v)) % 2 == 0) and y <= (91 - int(abs(v) * 0.7))
                            self.set_block(x, y, z, "minecraft:gold_block" if is_pipe else "minecraft:dark_oak_planks")

                # Altar Mayor y baldaquino dorado en el coro (u=+30..+35, |v|<=3)
                if 30.0 <= u <= 35.0 and av <= 3.0:
                    if 31.5 <= u <= 33.5 and av <= 1.5:
                        self.set_block(x, 64, z, "minecraft:chiseled_sandstone")
                        self.set_block(x, 65, z, "minecraft:gold_block" if av <= 0.7 else "minecraft:smooth_sandstone_slab")
                    if abs(u - 30.2) <= 0.8 and abs(av - 2.4) <= 0.8 or abs(u - 34.8) <= 0.8 and abs(av - 2.4) <= 0.8:
                        for y in range(64, 71):
                            self.set_block(x, y, z, "minecraft:chiseled_sandstone")
                    self.set_block(x, 71, z, "minecraft:gold_block" if av <= 1.2 else "minecraft:dark_oak_slab")

        # Lámparas cálidas interiores en las naves para iluminación viva sin bloquear el paso
        for bu in bay_us:
            for sv in (-8.5, 8.5):
                lx, lz = uv_to_xz(bu, sv)
                self.set_block(lx, 75, lz, "minecraft:lantern")

    # ------------------------------------------------------------------
    # WAVE 2: Parvis, Escultura «Écoute», Pelle Starck, bancos y farolas
    # ------------------------------------------------------------------
    def build_wave2_parvis_and_pelle(self) -> None:
        self.current_wave = "Wave2_Parvis_Ecoute_y_Pelle"

        # 1) Parvis pavimentado delante de la fachada oeste y transepto sur
        for x in range(-1140, -1085):
            for z in range(-1320, -1285):
                if (x, z) in self.voxels:
                    continue
                if any(self.world.get_block(x, yy, z) not in NON_SOLID_SET for yy in range(67, 75)):
                    continue
                blk = "minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:polished_andesite"
                self.set_block(x, 63, z, blk)

        # 2) Monumental escultura «Écoute» (Henri de Miller, 1986) en (-1104, 64..70, -1293)
        ex, ez = -1104, -1293
        self.fill_box(ex - 4, 63, ez - 4, ex + 4, 63, ez + 4, "minecraft:polished_andesite")
        self.fill_box(ex - 3, 64, ez - 3, ex + 3, 64, ez + 3, "minecraft:polished_deepslate")
        # Cabeza tallada mirando al sur/oeste apoyada en mano acopada en piedra caliza
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                for dy in range(65, 70):
                    dist = math.hypot(dx * 0.9, dz * 0.9) + abs(dy - 67) * 0.65
                    if dist <= 3.1:
                        self.set_block(ex + dx, dy, ez + dz, "minecraft:cut_sandstone" if dy == 67 and dz == 2 else "minecraft:smooth_sandstone")
        # Mano acopada lateral en piedra en (ex+2, ez+1..2)
        self.fill_box(ex + 2, 65, ez - 1, ex + 3, 68, ez + 2, "minecraft:chiseled_sandstone")
        # Placa enrasada en la base sur de Écoute (z = ez + 3 + 1.06? z_front de ez+3 es ez+4.06!)
        self.display_entities.append(
            {
                "kind": "sculpture",
                "title": "ÉCOUTE · HENRI DE MILLER (1986)",
                "x": ex + 0.5,
                "y": 64.55,
                "z": ez + 4.06,
                "yaw": 0.0,
                "scale": 0.44,
                "nbt": _native_plaque_nbt(
                    "JARDIN NELSON-MANDELA · 1986",
                    "«ÉCOUTE» (HENRI DE MILLER)",
                    "Sculpture monumentale en grès · Parvis Saint-Eustache",
                    yaw_deg=0.0,
                    scale=0.44,
                ),
            }
        )

        # 3) 4 bancos Davioud + 4 farolas Oudry en el parvis SW
        for bx, bz in [(-1132, -1300), (-1118, -1293), (-1095, -1295), (-1133, -1312)]:
            self.set_block(bx - 1, 64, bz, "minecraft:dark_oak_stairs[facing=north]")
            self.set_block(bx, 64, bz, "minecraft:dark_oak_stairs[facing=north]")
            self.set_block(bx + 1, 64, bz, "minecraft:dark_oak_stairs[facing=north]")
        for lx, lz in [(-1135, -1303), (-1114, -1299), (-1095, -1301), (-1135, -1317)]:
            self.set_block(lx, 64, lz, "minecraft:polished_deepslate")
            self.set_block(lx, 65, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 66, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 67, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 68, lz, "minecraft:lantern")

        # 4) Pelle Starck oficial en (-1124, 64, -1303) mirando al sur (yaw=0.0)
        px, py, pz = -1124, 64, -1303
        pelle_blocks: dict[tuple[int, int, int], str] = {}
        add_pelle_blocks(pelle_blocks, px, py, pz)
        for pt, blk in pelle_blocks.items():
            self.set_block(pt[0], pt[1], pt[2], blk)
        self.fill_box(px - 1, py + 4, pz - 1, px + 1, py + 5, pz + 1, "minecraft:air")
        self.set_block(px, py + 3, pz, "minecraft:gray_concrete")
        self.set_block(px, py + 4, pz, "minecraft:smooth_stone_slab")
        self.display_entities.append(
            {
                "kind": "pelle",
                "title": "ÉGLISE SAINT-EUSTACHE",
                "x": px + 0.5,
                "y": py + 3.45,
                "z": pz + 1.06,
                "yaw": 0.0,
                "scale": 0.80,
                "nbt": build_pelle_starck_nbt(
                    "ÉGLISE SAINT-EUSTACHE",
                    "1er ARR.",
                    "1532–1637 · Chef-d'œuvre gothique-Renaissance",
                    0,
                    scale=0.80,
                ),
            }
        )

    def build_all(self) -> dict[str, int]:
        cleared = self.build_wave0_demolish()
        self.build_wave1_basilica()
        self.build_wave2_parvis_and_pelle()
        return {
            "demolish_cols": cleared,
            "total_voxels": len(self.voxels),
            "displays": len(self.display_entities),
        }

    # ------------------------------------------------------------------
    # Validación 3D offline: BFS peatonal interior/exterior + auditoría 3D
    # ------------------------------------------------------------------
    def _build_overlay(self) -> OverlayWorld:
        ov = OverlayWorld(self.world)
        for (x, y, z), blk in self.voxels.items():
            ov.set_block(x, y, z, base_block_id(blk))
        return ov

    def verify_walkability(self, ov: OverlayWorld) -> tuple[bool, dict[str, Any]]:
        def walkable(x: int, y: int, z: int) -> bool:
            below = base_block_id(ov.get_block(x, y - 1, z))
            b0 = base_block_id(ov.get_block(x, y, z))
            b1 = base_block_id(ov.get_block(x, y + 1, z))
            return below not in NON_SOLID_SET and b0 in NON_SOLID_SET and b1 in NON_SOLID_SET

        start = (-1124, 64, -1300)  # Frente al Pelle Starck en el parvis
        visited: dict[tuple[int, int, int], int] = {}
        if walkable(*start):
            q: deque[tuple[int, int, int]] = deque([start])
            visited[start] = 0
            while q:
                cx, cy, cz = q.popleft()
                d = visited[(cx, cy, cz)]
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, nz = cx + dx, cz + dz
                    if not (self.bbox[0] <= nx <= self.bbox[1] and self.bbox[2] <= nz <= -1280):
                        continue
                    for dy in (0, 1, -1):
                        ny = cy + dy
                        if 63 <= ny <= 67 and (nx, ny, nz) not in visited and walkable(nx, ny, nz):
                            visited[(nx, ny, nz)] = d + 1
                            q.append((nx, ny, nz))
                            break

        west_door = uv_to_xz(-70.0, 0.0)
        south_door = uv_to_xz(0.0, 32.0)
        nave_mid = uv_to_xz(-20.0, 0.0)
        altar = uv_to_xz(28.0, 0.0)
        targets = {
            "pelle_starck": (-1124, 64, -1303),
            "npc_pierre_lemercier": (-1121, 64, -1302),
            "sculpture_ecoute": (-1104, 64, -1288),
            "portal_ouest": (west_door[0], 64, west_door[1]),
            "portal_transept_sud": (south_door[0], 64, south_door[1]),
            "nave_central": (nave_mid[0], 64, nave_mid[1]),
            "alta_mayor_coro": (altar[0], 64, altar[1]),
        }
        res: dict[str, Any] = {}
        all_ok = True
        for name, tgt in targets.items():
            best = None
            for ox in range(-3, 4):
                for oz in range(-3, 4):
                    cand = (tgt[0] + ox, 64, tgt[2] + oz)
                    if cand in visited and (best is None or visited[cand] < best):
                        best = visited[cand]
            ok = best is not None
            if not ok:
                all_ok = False
            res[name] = {"ok": ok, "pos": tgt, "steps": best}
        return all_ok, res

    def verify_3d_signs(self, ov: OverlayWorld) -> tuple[bool, list[dict[str, Any]]]:
        issues: list[dict[str, Any]] = []
        for d in self.display_entities:
            sim = {
                "id": "minecraft:text_display",
                "Pos": [d["x"], d["y"], d["z"]],
                "Rotation": [d["yaw"], 0.0],
                "text": {"text": "", "extra": [{"text": d["title"], "color": "white", "bold": 1}]},
                "Tags": ["paris_saint_eustache_hero"],
                "transformation": {"scale": [d["scale"]] * 3},
            }
            flags = aq.audit_single_text_display_3d(ov, sim).get("flags", [])
            if flags:
                issues.append({"source": "NEW", "pos": sim["Pos"], "flags": flags, "text": d["title"]})

        # Auditar los carteles existentes alrededor del parvis y de Saint-Eustache
        for ent in self.world.iter_entities_in_bbox(self.bbox[0], self.bbox[1], self.bbox[2], self.bbox[3]):
            if ent.get("id") != "minecraft:text_display":
                continue
            flags = aq.audit_single_text_display_3d(ov, ent).get("flags", [])
            if flags:
                issues.append(
                    {
                        "source": "EXISTING",
                        "pos": [round(float(v), 2) for v in ent["Pos"]],
                        "flags": flags,
                        "text": aq.extract_plain_text(ent.get("text", "")),
                    }
                )
        return len(issues) == 0, issues

    def render_elevations(self, ov: OverlayWorld, bfs: dict[str, Any]) -> Path:
        img = Image.new("RGB", (1120, 620), (16, 20, 28))
        draw = ImageDraw.Draw(img)

        # 1) Planta superior con pins BFS (X=-1144..-964, Z=-1410..-1290)
        pw = self.bbox[1] - self.bbox[0] + 1
        ph = self.bbox[3] - self.bbox[2] + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (20, 26, 34)
        for ix, x in enumerate(range(self.bbox[0], self.bbox[1] + 1)):
            for iz, z in enumerate(range(self.bbox[2], self.bbox[3] + 1)):
                for y in range(126, 62, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        rgb = BLOCK_RGB.get(b, (180, 180, 180))
                        shade = min(1.25, 0.70 + max(0, y - 60) * 0.009)
                        top[iz, ix] = tuple(min(255, int(v * shade)) for v in rgb)
                        break
        top_im = Image.fromarray(top).resize((pw * 3, ph * 3), Image.Resampling.NEAREST)
        img.paste(top_im, (24, 60))
        draw.text((24, 38), "Planta Escultórica · Saint-Eustache, Arbotantes, Ábside, Écoute y Parvis", fill=(245, 210, 120))
        for nm, info in bfs.items():
            tx, _, tz = info["pos"]
            px = 24 + (tx - self.bbox[0]) * 3
            pz = 60 + (tz - self.bbox[2]) * 3
            col = (60, 240, 130) if info["ok"] else (255, 65, 65)
            draw.ellipse([px - 5, pz - 5, px + 5, pz + 5], fill=col, outline=(0, 0, 0))
            draw.text((px + 7, pz - 6), nm, fill=(240, 248, 255))

        # 2) Alzado Sur (fachada transepto sur, rosetón, arbotantes, torre sur inacabada)
        sx0, sx1, sy0, sy1 = -1140, -968, 62, 126
        s_arr = np.zeros((sy1 - sy0 + 1, sx1 - sx0 + 1, 3), dtype=np.uint8)
        s_arr[:, :] = (18, 28, 42)
        for ix, x in enumerate(range(sx0, sx1 + 1)):
            for y in range(sy0, sy1 + 1):
                for z in range(-1290, -1395, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        s_arr[sy1 - y, ix] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        s_im = Image.fromarray(s_arr).resize(((sx1 - sx0 + 1) * 3, (sy1 - sy0 + 1) * 2), Image.Resampling.NEAREST)
        img.paste(s_im, (24, 460))
        draw.text((24, 438), "Alzado Sur (desde Jardin Nelson-Mandela): Rosetón Transepto · Arbotantes · Flèche", fill=(245, 210, 120))

        # 3) Alzado Oeste (fachada Mansart de Jouy + torre norte completa vs torre sur inacabada)
        wz0, wz1 = -1404, -1296
        w_arr = np.zeros((sy1 - sy0 + 1, wz1 - wz0 + 1, 3), dtype=np.uint8)
        w_arr[:, :] = (18, 28, 42)
        for iz, z in enumerate(range(wz0, wz1 + 1)):
            for y in range(sy0, sy1 + 1):
                for x in range(-1142, -1060):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        w_arr[sy1 - y, iz] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        w_im = Image.fromarray(w_arr).resize(((wz1 - wz0 + 1) * 4, (sy1 - sy0 + 1) * 3), Image.Resampling.NEAREST)
        img.paste(w_im, (620, 110))
        draw.text((620, 88), "Alzado Oeste (Mansart de Jouy): Torre Norte + Linterna vs Torre Sur Inacabada", fill=(245, 210, 120))

        draw.text((24, 10), "FASE B · BLOQUE 1: ÉGLISE SAINT-EUSTACHE (Q2 HALLES · ESCALA 1.5:1)", fill=(248, 232, 182))
        img.save(ELEVATIONS_PNG)
        return ELEVATIONS_PNG

    def render_isometric_3d(self, ov: OverlayWorld) -> Path:
        """Proyección isométrica SW 3D real del conjunto completo de Saint-Eustache."""
        w_im, h_im = 1120, 680
        canvas = np.full((h_im, w_im, 3), (15, 22, 34), dtype=np.uint8)
        zbuf = np.full((h_im, w_im), -1e9, dtype=np.float32)

        ox, oy = w_im // 2 + 20, 480
        sx, sy, sz = 3.2, 1.8, 3.6
        for (x, y, z), raw_b in sorted(self.voxels.items(), key=lambda kv: (kv[0][0] - kv[0][2], kv[0][1])):
            b = base_block_id(raw_b)
            if b == "minecraft:air" or y < 63:
                continue
            rx = x - SE_CX
            rz = z - SE_CZ
            ry = y - 63
            # Cámara mirando desde SW hacia NE (+X y -Z al frente)
            px = int(round(ox + (rx * 0.86 + rz * 0.50) * sx))
            py = int(round(oy + (rz * 0.86 - rx * 0.50) * sy - ry * sz))
            depth = -(rx * 0.50 - rz * 0.86) + ry * 0.01
            rgb = BLOCK_RGB.get(b, (200, 195, 185))
            shade = min(1.18, 0.76 + max(0, ry) * 0.008)
            col = tuple(min(255, int(v * shade)) for v in rgb)
            for dx in (0, 1, 2):
                for dy in (0, 1, 2):
                    ix, iy = px + dx, py + dy
                    if 0 <= ix < w_im and 0 <= iy < h_im and depth >= zbuf[iy, ix]:
                        zbuf[iy, ix] = depth
                        canvas[iy, ix] = col

        im = Image.fromarray(canvas)
        draw = ImageDraw.Draw(im)
        draw.text((24, 16), "VISTA 3D ISOMÉTRICA (SUROESTE) — ÉGLISE SAINT-EUSTACHE + ÉCOUTE + PARVIS", fill=(248, 232, 182))
        draw.text((24, 38), "Fachada occidental clásica · Torre norte completa / Sur inacabada · Rosetón sur · Arbotantes · Flèche", fill=(135, 220, 250))
        im.save(ISO_3D_PNG)
        return ISO_3D_PNG


def _summon_npc_cmd() -> str:
    custom_name = '{text:"Maître Pierre Lemercier",color:"gold",bold:1b}'
    nbt = (
        f'{{CustomName:{custom_name},CustomNameVisible:1b,'
        f'Silent:1b,Invulnerable:1b,NoAI:1b,PersistenceRequired:1b,'
        f'Rotation:[15.0f,0.0f],'
        f'VillagerData:{{level:5,profession:"minecraft:cleric",type:"minecraft:plains"}},'
        f'Tags:["paris_npc_id_saint_eustache","paris_chronicle_npc"]}}'
    )
    return f"execute unless entity @e[tag=paris_npc_id_saint_eustache] run summon minecraft:villager -1120.50 64.00 -1301.50 {nbt}"


def inject_live(builder: SaintEustacheBuilder, batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    mc_bridge.request_json("/mcp/command", {"command": f"forceload add {builder.bbox[0]} {builder.bbox[2]} {builder.bbox[1]} {builder.bbox[3]}"})
    time.sleep(0.4)

    total_sent = 0
    for wname in ("Wave0_Demolish_Box", "Wave1_Basilica_Saint_Eustache", "Wave2_Parvis_Ecoute_y_Pelle"):
        wmap = builder.waves.get(wname, {})
        if not wmap:
            continue
        items = sorted(wmap.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
        for i in range(0, len(payload), batch_size):
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=60.0)
        total_sent += len(payload)
        print(f"  [Live] {wname:34s}: {len(payload):,} bloques OK", flush=True)

    for cleanup in (
        "kill @e[tag=paris_saint_eustache_hero]",
        "execute positioned -1124 64 -1303 if entity @e[tag=paris_history_plaque,distance=..6] run kill @e[tag=paris_history_plaque,distance=..6]",
    ):
        try:
            mc_bridge.request_json("/mcp/command", {"command": cleanup})
        except mc_bridge.BridgeConnectionError:
            pass

    for d in builder.display_entities:
        res = mc_bridge.request_json(
            "/mcp/command",
            {"command": f"summon minecraft:text_display {d['x']:.2f} {d['y']:.2f} {d['z']:.2f} {d['nbt']}"},
        )
        if not res.get("ok"):
            raise RuntimeError(f"Error al crear cartel {d['title']}: {res}")
    print(f"  [Live] Carteles Pelle + Écoute creados: {len(builder.display_entities)}", flush=True)

    res_npc = mc_bridge.request_json("/mcp/command", {"command": _summon_npc_cmd()})
    print(f"  [Live] Guía NPC Maître Pierre Lemercier (saint_eustache): ok={res_npc.get('ok')}", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== FASE B BLOQUE 1 · SAINT-EUSTACHE EN VIVO ({total_sent:,} bloques + /mcp/save OK) ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="Quartier 2 · Fase B Bloque 1: Église Saint-Eustache")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida BFS 3D interior/exterior, auditoría 3D y genera vistas previas.")
    grp.add_argument("--live", action="store_true", help="Inyecta en Minecraft y guarda con /mcp/save.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    builder = SaintEustacheBuilder(world)
    counts = builder.build_all()
    ov = builder._build_overlay()
    bfs_ok, bfs = builder.verify_walkability(ov)
    signs_ok, sign_issues = builder.verify_3d_signs(ov)
    p_elev = builder.render_elevations(ov, bfs)
    p_iso = builder.render_isometric_3d(ov)

    print("=" * 84)
    print(
        f"SAINT-EUSTACHE VALIDACIÓN | Vóxeles: {counts['total_voxels']:,} | "
        f"Carteles nuevos: {counts['displays']} | Defectos 3D simulados: {len(sign_issues)}"
    )
    print(f"Alzados:  {p_elev}")
    print(f"Vista 3D: {p_iso}")
    for k, info in bfs.items():
        print(f"  BFS {k:24s}: {'OK' if info['ok'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    if sign_issues:
        for iss in sign_issues:
            print(f"  [SIGN ISSUE - {iss['source']}] {iss['flags']} {iss['pos']} -> {iss['text']}")
    print("=" * 84)

    if not bfs_ok:
        raise SystemExit("Fallo de conectividad peatonal BFS 3D en Saint-Eustache.")
    if not signs_ok:
        raise SystemExit(f"Fallo de auditoría 3D: {len(sign_issues)} defectos simulados.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft. Basilica Saint-Eustache verificada al 100%.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
