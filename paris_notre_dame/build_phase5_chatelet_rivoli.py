#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 5: Rue de Rivoli, Tour Saint-Jacques,
Place du Châtelet, Fontaine du Palmier, Teatros Gemelos (Châtelet & Ville) y Pont au Change.

Empalme continuo al bloque con Fase 4A en `X = -242` (sin tocar `X >= -242`):
  - Dominio Oeste: `X = -640 .. -243`, `Z = -860 .. -260`
  - Monumentos fieles sobre huellas exactas IGN BDTOPO v3 + OSM v0.6:
      1) Tour Saint-Jacques (`IGN[263]`, X≈-304, Z≈-703, altura real 54 m -> Y=145)
         y Square de la Tour Saint-Jacques (`OSM 15895172`) con estatua de Blaise Pascal.
      2) Place du Châtelet + Fontaine du Palmier (`OSM 261092850`, (-434, -553), Y=98).
      3) Théâtre du Châtelet (`IGN[1,85,261]`) y Théâtre de la Ville (`IGN[92]`),
         con pórticos abovedados, columnatas corintias y vestíbulos visitables.
      4) Pont au Change sobre el Gran Brazo del Sena (`3` arcos con medallones N).
      5) Rue de Rivoli con fachadas con arcadas en planta baja, Avenue Victoria y Bvd Sébastopol.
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
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
DATA_DIR = PARIS_DIR / "data"
sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import mc_bridge  # noqa: E402
from build_phase3_paris_surroundings import (  # noqa: E402
    BLOCK_RGB as _P3_RGB,
    NON_SOLID,
    VALID_BLOCKS as _P3_VALID,
    point_in_ring,
)
from build_phase4a_arcole_space import interp_z  # noqa: E402
from paris_coords import Y_PARVIS_TOP, Y_SEINE_BED, Y_SEINE_WATER, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VALID_BLOCKS = _P3_VALID | {
    "minecraft:gravel",
    "minecraft:spruce_trapdoor",
    "minecraft:spruce_planks",
    "minecraft:bookshelf",
    "minecraft:gold_block",
    "minecraft:raw_gold_block",
    "minecraft:oxidized_copper",
    "minecraft:weathered_copper",
    "minecraft:smooth_quartz",
    "minecraft:smooth_quartz_slab",
    "minecraft:quartz_block",
    "minecraft:quartz_pillar",
    "minecraft:polished_diorite",
    "minecraft:deepslate_tiles",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_brick_slab",
    "minecraft:sandstone_wall",
    "minecraft:chiseled_sandstone",
    "minecraft:gray_terracotta",
    "minecraft:cyan_terracotta",
    "minecraft:red_wool",
    "minecraft:red_concrete",
    "minecraft:oak_planks",
    "minecraft:poppy",
    "minecraft:dandelion",
    "minecraft:azure_bluet",
    "minecraft:end_rod",
}

BLOCK_RGB = {
    **_P3_RGB,
    "minecraft:gravel": (132, 126, 120),
    "minecraft:spruce_trapdoor": (112, 78, 44),
    "minecraft:spruce_planks": (114, 84, 48),
    "minecraft:bookshelf": (162, 120, 74),
    "minecraft:gold_block": (246, 204, 62),
    "minecraft:raw_gold_block": (228, 178, 52),
    "minecraft:oxidized_copper": (78, 168, 134),
    "minecraft:weathered_copper": (108, 148, 118),
    "minecraft:smooth_quartz": (244, 240, 234),
    "minecraft:smooth_quartz_slab": (236, 232, 225),
    "minecraft:quartz_block": (242, 238, 232),
    "minecraft:quartz_pillar": (235, 231, 224),
    "minecraft:polished_diorite": (212, 212, 214),
    "minecraft:deepslate_tiles": (56, 60, 70),
    "minecraft:deepslate_bricks": (68, 72, 82),
    "minecraft:deepslate_brick_slab": (72, 76, 86),
    "minecraft:sandstone_wall": (204, 184, 134),
    "minecraft:chiseled_sandstone": (218, 197, 145),
    "minecraft:gray_terracotta": (60, 52, 50),
    "minecraft:cyan_terracotta": (86, 92, 92),
    "minecraft:red_wool": (166, 38, 38),
    "minecraft:red_concrete": (148, 34, 34),
    "minecraft:oak_planks": (166, 132, 82),
    "minecraft:poppy": (214, 54, 48),
    "minecraft:dandelion": (244, 212, 54),
    "minecraft:azure_bluet": (214, 224, 234),
    "minecraft:end_rod": (252, 246, 228),
}

PREVIEW_PATH = PARIS_DIR / "phase5_chatelet_rivoli_preview.png"

# Dominio continuo Oeste de Fase 5 (empalma exacto en X=-242 con Fase 4A)
F5_XMIN, F5_XMAX = -640, -243
F5_ZMIN, F5_ZMAX = -860, -260

# Coordenadas clave verificadas en IGN/OSM
STJ_CX, STJ_CZ = -304.5, -703.0
FONTAINE_X, FONTAINE_Z = -434, -553
PLACE_CHATELET_BOX = (-488, -377, -612, -478)

# Orillas reales OSM del Gran Brazo del Sena Oeste (empalme continuo en X=-242 con Fase 4A)
F5_SOUTH_BANK = [
    (-645.0, -320.0),
    (-558.8, -326.3),
    (-516.2, -323.1),
    (-424.2, -318.9),
    (-404.6, -319.2),
    (-306.1, -320.7),
    (-272.3, -321.2),
    (-240.0, -330.0),
]

F5_NORTH_BANK = [
    (-645.0, -459.0),
    (-523.2, -470.9),
    (-455.1, -472.0),
    (-406.6, -473.1),
    (-338.8, -474.6),
    (-256.7, -476.3),
    (-240.0, -469.5),
]

# Índices IGN de monumentos diseñados a medida en Wave 4
IGN_SKIP_INDICES = {1, 85, 92, 261, 263}


def f5_bank_north(x: float) -> int:
    return int(round(interp_z(x, F5_NORTH_BANK)))


def f5_bank_south(x: float) -> int:
    return int(round(interp_z(x, F5_SOUTH_BANK)))


def z_rivoli(x: float) -> float:
    """Eje real OSM de Rue de Rivoli entre X=-640 y X=-243."""
    return -749.2 + (x + 243.0) * 0.039


def z_victoria(x: float) -> float:
    """Eje real OSM de Avenue Victoria empalmando con Fase 4A en X=-243."""
    return -615.5 + (x + 243.0) * (-0.020)


def x_sebastopol(z: float) -> float:
    """Eje real OSM de Boulevard de Sébastopol entrando al Norte de Place du Châtelet."""
    return -411.0 - (z + 754.0) * 0.135


def pont_change_center_x(z: float) -> float:
    """Eje real OSM de Pont au Change sobre el Gran Brazo del Sena."""
    t = (z - (-482.0)) / (-316.0 - (-482.0))
    return -431.0 + t * (-424.0 - (-431.0))


def on_pont_change(x: int, z: int) -> bool:
    if -484 <= z <= -316:
        return abs(x - pont_change_center_x(z)) <= 14.5
    return False


def pont_change_deck_y(z: float) -> int:
    if z <= -480:
        return 63
    if z >= -320:
        return 63
    t = (z - (-480.0)) / 160.0
    return int(round(63 + 2.8 * math.sin(math.pi * t)))


class Phase5ChateletRivoliBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.building_footprint: set[tuple[int, int]] = set()
        self.reserved_cells: set[tuple[int, int]] = set()
        self.square_ring = self._load_square_ring()

    @staticmethod
    def _load_square_ring() -> list[tuple[float, float]]:
        osm = json.loads((DATA_DIR / "osm_chatelet_rivoli.json").read_text(encoding="utf-8"))
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}
        w = next((e for e in osm["elements"] if e["type"] == "way" and e["id"] == 15895172), None)
        if not w:
            return [(-385, -732), (-243, -732), (-243, -631), (-385, -631)]
        return [latlon_to_mc(*nodes[nid]) for nid in w["nodes"] if nid in nodes]

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque invalido: {block}")
        if not (F5_XMIN <= x <= F5_XMAX and F5_ZMIN <= z <= F5_ZMAX and 45 <= y <= 158):
            return
        pos = (int(x), int(y), int(z))
        old_w = None
        for wn, wmap in self.waves.items():
            if pos in wmap and wn != wave:
                old_w = wn
                break
        if old_w:
            del self.waves[old_w][pos]
        self.waves.setdefault(wave, {})[pos] = block
        self.voxels[pos] = block

    def get_block(self, x: int, y: int, z: int) -> str:
        if (x, y, z) in self.voxels:
            return self.voxels[(x, y, z)]
        bn, bs = f5_bank_north(x), f5_bank_south(x)
        if bn <= z <= bs:
            if y <= Y_SEINE_BED:
                return "minecraft:gravel"
            if y <= Y_SEINE_WATER:
                return "minecraft:water"
            return "minecraft:air"
        if y <= Y_PARVIS_TOP:
            return "minecraft:grass_block" if y == Y_PARVIS_TOP else "minecraft:stone"
        return "minecraft:air"

    def build_wave1_seine_quais_and_pont_au_change(self) -> None:
        """Excava el Gran Brazo del Sena Oeste, construye muelles y el Pont au Change (3 arcos)."""
        w = "Wave1_Sena_Quais_y_Pont_au_Change"

        # 1. Cajas fill en franjas X=80 para excavar rápido el cauce del Sena
        strip_w = 80
        for sx0 in range(F5_XMIN, F5_XMAX + 1, strip_w):
            sx1 = min(F5_XMAX, sx0 + strip_w - 1)
            z_ns = [f5_bank_north(x) for x in range(sx0, sx1 + 1)]
            z_ss = [f5_bank_south(x) for x in range(sx0, sx1 + 1)]
            zn_min, zn_max = min(z_ns), max(z_ns)
            zs_min, zs_max = min(z_ss), max(z_ss)
            self.fill_boxes.append((sx0, 53, zn_max + 1, sx1, 63, zs_min - 1, "minecraft:air"))
            self.fill_boxes.append((sx0, Y_SEINE_BED + 1, zn_max + 1, sx1, Y_SEINE_WATER, zs_min - 1, "minecraft:water"))
            self.fill_boxes.append((sx0, Y_SEINE_BED, zn_max + 1, sx1, Y_SEINE_BED, zs_min - 1, "minecraft:gravel"))

            # Ajuste exacto en bordes curvos de las dos orillas
            for x in range(sx0, sx1 + 1):
                bn, bs = f5_bank_north(x), f5_bank_south(x)
                for z in list(range(zn_min, zn_max + 2)) + list(range(zs_min - 1, zs_max + 1)):
                    if bn <= z <= bs:
                        for y in range(53, 64):
                            self.set_block(w, x, y, z, "minecraft:air")
                        for y in range(Y_SEINE_BED + 1, Y_SEINE_WATER + 1):
                            self.set_block(w, x, y, z, "minecraft:water")
                        self.set_block(w, x, Y_SEINE_BED, z, "minecraft:gravel")

        # 2. Muros de contención de ambos muelles (Quai de la Mégisserie / Gesvres y Quai de l'Horloge)
        for x in range(F5_XMIN, F5_XMAX + 1):
            bn, bs = f5_bank_north(x), f5_bank_south(x)
            on_br_n = abs(x - pont_change_center_x(bn)) <= 14.5
            on_br_s = abs(x - pont_change_center_x(bs)) <= 14.5

            # Orilla Norte (Rive Droite): paseo bajo Y=54 + muro vertical + balaustrada Y=64
            for z in range(bn - 3, bn + 4):
                if z >= bn + 1:
                    self.set_block(w, x, 54, z, "minecraft:cobblestone" if z == bn + 3 else "minecraft:polished_andesite")
                    self.set_block(w, x, 53, z, "minecraft:stone_bricks")
                elif z in (bn - 1, bn):
                    for y in range(53, Y_PARVIS_TOP + 1):
                        self.set_block(w, x, y, z, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                    if not on_br_n and z == bn:
                        self.set_block(w, x, 64, z, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")
                        if x % 24 == 0:
                            for ly in range(65, 68):
                                self.set_block(w, x, ly, z, "minecraft:sea_lantern" if ly == 67 else "minecraft:iron_bars")
                else:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")

            # Orilla Sur (Île de la Cité — Quai de la Corse / Horloge)
            for z in range(bs - 3, bs + 4):
                if z <= bs - 1:
                    self.set_block(w, x, 54, z, "minecraft:cobblestone" if z == bs - 3 else "minecraft:polished_andesite")
                    self.set_block(w, x, 53, z, "minecraft:stone_bricks")
                elif z in (bs, bs + 1):
                    for y in range(53, Y_PARVIS_TOP + 1):
                        self.set_block(w, x, y, z, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                    if not on_br_s and z == bs:
                        self.set_block(w, x, 64, z, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")
                        if x % 24 == 0:
                            for ly in range(65, 68):
                                self.set_block(w, x, ly, z, "minecraft:sea_lantern" if ly == 67 else "minecraft:iron_bars")
                else:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")

        # 3. Pont au Change (3 grandes arcos de piedra caliza con medallones dorados N)
        # Arcos centrados en Z = -448, -398, -348 (cada uno luz ~42 bl, dos tajamares en -423 y -373)
        arches = [(-472.0, -425.0), (-421.0, -375.0), (-371.0, -324.0)]
        piers_z = [-423.0, -373.0]
        for z in range(-484, -315):
            cx = pont_change_center_x(z)
            deck_y = pont_change_deck_y(z)
            # Cota inferior del arco debajo del tablero
            arch_under = 56
            for za0, za1 in arches:
                if za0 <= z <= za1:
                    zm = 0.5 * (za0 + za1)
                    hr = 0.5 * (za1 - za0)
                    u = (z - zm) / hr
                    arch_under = int(round(53.0 + 10.5 * math.sqrt(max(0.0, 1.0 - u * u))))
                    break

            for x in range(int(cx - 15), int(cx + 16)):
                dx = x - cx
                if abs(dx) > 14.5:
                    continue
                is_edge = abs(dx) >= 13.0
                is_sidewalk = abs(dx) >= 9.5

                # Tablero peatonal + calzada empedrada
                if is_edge:
                    blk = "minecraft:smooth_sandstone"
                elif is_sidewalk:
                    blk = "minecraft:end_stone_bricks" if (int(x) + z) % 2 else "minecraft:smooth_sandstone"
                else:
                    blk = "minecraft:polished_andesite" if abs(dx) <= 0.6 else ("minecraft:andesite" if (int(x) + z) % 2 else "minecraft:cobblestone")
                self.set_block(w, x, deck_y, z, blk)

                # Balaustrada + farolas cada 16 bloques
                if is_edge:
                    self.set_block(w, x, deck_y + 1, z, "minecraft:smooth_sandstone" if z % 8 == 0 else "minecraft:sandstone_wall")
                    if z % 16 == 0 and -476 <= z <= -324:
                        for ly in range(deck_y + 2, deck_y + 6):
                            if ly == deck_y + 5:
                                self.set_block(w, x, ly, z, "minecraft:sea_lantern")
                            elif ly == deck_y + 4:
                                self.set_block(w, x, ly, z, "minecraft:iron_bars")
                            else:
                                self.set_block(w, x, ly, z, "minecraft:deepslate_brick_wall")

                # Enjutas y tajamares hasta el agua / lecho
                if abs(z - (-423)) <= 2.5 or abs(z - (-373)) <= 2.5 or z <= -472 or z >= -324:
                    y_bot = Y_SEINE_BED if is_edge or abs(dx) % 5 < 1.2 else Y_SEINE_WATER
                    for y in range(y_bot, deck_y):
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone" if y >= 61 else "minecraft:stone_bricks")
                    # Tajamar triangular sobresaliente en las pilas
                    if is_edge and (abs(z - (-423)) <= 1.2 or abs(z - (-373)) <= 1.2):
                        ox = x + (1 if dx > 0 else -1)
                        for y in range(Y_SEINE_BED, deck_y):
                            self.set_block(w, ox, y, z, "minecraft:gold_block" if y == deck_y - 2 else "minecraft:end_stone_bricks")
                else:
                    for y in range(arch_under, deck_y):
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if y == arch_under else "minecraft:cut_sandstone")
                    # Despejar ojo de arco bajo la bóveda para paso de barcazas
                    for y in range(Y_SEINE_WATER + 1, arch_under):
                        self.set_block(w, x, y, z, "minecraft:air")

                # Medallones N dorados en los tímpanos de los dos tajamares
                if is_edge and any(abs(z - pz) <= 1 for pz in piers_z):
                    self.set_block(w, x, deck_y - 1, z, "minecraft:gold_block")

    def build_wave2_squares_fontaine_and_avenues(self) -> None:
        """Place du Châtelet, Fontaine du Palmier (1808), Square Tour Saint-Jacques y grandes ejes."""
        w = "Wave2_Plazas_Fontaine_Square_y_Ejes"

        # 1. Reservar todas las huellas especiales (monumentos, plazas y grandes vías)
        ign = json.loads((DATA_DIR / "ign_bdtopo_chatelet_rivoli.geojson").read_text(encoding="utf-8"))
        feats = ign.get("features") or []
        for idx in IGN_SKIP_INDICES:
            if idx >= len(feats):
                continue
            geom = feats[idx].get("geometry") or {}
            coords = geom.get("coordinates") or []
            polys = [coords] if geom.get("type") == "Polygon" else coords
            for poly in polys:
                outer = [latlon_to_mc(c[1], c[0]) for c in poly[0] if len(c) >= 2]
                xs = [p[0] for p in outer]; zs = [p[1] for p in outer]
                for x in range(max(F5_XMIN, int(min(xs)) - 3), min(F5_XMAX, int(max(xs)) + 4)):
                    for z in range(max(F5_ZMIN, int(min(zs)) - 3), min(F5_ZMAX, int(max(zs)) + 4)):
                        if point_in_ring(x + 0.5, z + 0.5, outer):
                            self.reserved_cells.add((x, z))

        # 2. Place du Châtelet (X=-488..-377, Z=-612..bank_north) + Fontaine du Palmier
        px0, px1, pz0, pz1 = PLACE_CHATELET_BOX
        for x in range(px0, px1 + 1):
            bn = f5_bank_north(x)
            for z in range(pz0, min(pz1 + 1, bn - 3)):
                self.reserved_cells.add((x, z))
                d_f = math.hypot(x - FONTAINE_X, z - FONTAINE_Z)
                on_rad = abs(x - FONTAINE_X) <= 1 or abs(z - FONTAINE_Z) <= 1 or abs(abs(x - FONTAINE_X) - abs(z - FONTAINE_Z)) <= 1
                if 13.0 <= d_f <= 14.5:
                    blk = "minecraft:end_stone_bricks"
                elif on_rad or x % 16 == 0 or z % 16 == 0:
                    blk = "minecraft:polished_andesite"
                else:
                    blk = "minecraft:smooth_sandstone" if (x * 5 + z * 7) % 13 else "minecraft:sandstone"
                self.set_block(w, x, Y_PARVIS_TOP, z, blk)

        # Fontaine du Palmier / Fontaine de la Victoire (centro exacto OSM (-434, -553), altura Y=98)
        fx, fz = FONTAINE_X, FONTAINE_Z
        for dx in range(-11, 12):
            for dz in range(-11, 12):
                d = math.hypot(dx, dz)
                if 9.5 <= d <= 11.2:
                    self.set_block(w, fx + dx, 63, fz + dz, "minecraft:polished_andesite")
                    self.set_block(w, fx + dx, 64, fz + dz, "minecraft:smooth_sandstone_slab")
                elif d < 9.5:
                    self.set_block(w, fx + dx, 63, fz + dz, "minecraft:water")
                    self.set_block(w, fx + dx, 62, fz + dz, "minecraft:polished_andesite")
                if d <= 5.2:
                    self.set_block(w, fx + dx, 64, fz + dz, "minecraft:polished_andesite")
                if d <= 4.0:
                    self.set_block(w, fx + dx, 65, fz + dz, "minecraft:end_stone_bricks")
                if d <= 3.0:
                    for y in range(66, 69):
                        self.set_block(w, fx + dx, y, fz + dz, "minecraft:polished_andesite" if y < 68 else "minecraft:smooth_quartz")
        # 4 Esfinges de bronce/cobre patinado en las diagonales del pedestal
        for sx, sz in [(-4, -4), (4, -4), (-4, 4), (4, 4)]:
            self.set_block(w, fx + sx, 64, fz + sz, "minecraft:polished_andesite")
            self.set_block(w, fx + sx, 65, fz + sz, "minecraft:oxidized_copper")
            self.set_block(w, fx + sx, 66, fz + sz, "minecraft:weathered_copper")
            self.set_block(w, fx + sx + (1 if sx > 0 else -1), 65, fz + sz + (1 if sz > 0 else -1), "minecraft:oxidized_copper")
        # Fuste de la columna con anillos dorados y capitel de palmera (Y=69..91)
        for y in range(69, 92):
            rad = 1.6 if y <= 73 else (1.1 if y <= 88 else 1.8)
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    if math.hypot(dx, dz) <= rad:
                        if y in (74, 79, 84, 89, 91):
                            blk = "minecraft:gold_block"
                        elif y >= 89:
                            blk = "minecraft:end_stone_bricks"
                        else:
                            blk = "minecraft:quartz_pillar" if (abs(dx) + abs(dz) <= 1) else "minecraft:smooth_sandstone"
                        self.set_block(w, fx + dx, y, fz + dz, blk)
        # Estatua alada dorada de la Victoria en la cima (Y=92..98)
        for y in range(92, 99):
            self.set_block(w, fx, y, fz, "minecraft:sea_lantern" if y == 96 else "minecraft:gold_block")
        for dx, dz in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            self.set_block(w, fx + dx, 94, fz + dz, "minecraft:gold_block")
            self.set_block(w, fx + dx, 95, fz + dz, "minecraft:raw_gold_block")

        # 3. Square de la Tour Saint-Jacques (OSM 15895172) con senderos, verja parisiense, flores y praderas
        sq_xs = [p[0] for p in self.square_ring]; sq_zs = [p[1] for p in self.square_ring]
        sx0, sx1 = max(F5_XMIN, int(min(sq_xs)) - 1), min(F5_XMAX, int(max(sq_xs)) + 1)
        sz0, sz1 = max(F5_ZMIN, int(min(sq_zs)) - 1), min(F5_ZMAX, int(max(sq_zs)) + 1)
        sq_cells: set[tuple[int, int]] = set()
        for x in range(sx0, sx1 + 1):
            for z in range(sz0, sz1 + 1):
                if point_in_ring(x + 0.5, z + 0.5, self.square_ring):
                    sq_cells.add((x, z))
                    self.reserved_cells.add((x, z))

        flowers = ("minecraft:poppy", "minecraft:dandelion", "minecraft:azure_bluet")
        for x, z in sq_cells:
            is_edge = any((x + dx, z + dz) not in sq_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            on_cross_path = abs(x - STJ_CX) <= 4.0 or abs(z - STJ_CZ) <= 4.0
            d_stj = math.hypot(x - STJ_CX, z - STJ_CZ)
            on_ring_path = 18.0 <= d_stj <= 22.5 or d_stj <= 15.5
            on_gate = on_cross_path or abs(x - (sx0 + 18)) <= 3 or abs(x - (sx1 - 18)) <= 3

            if is_edge and not on_gate:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:cut_sandstone")
                self.set_block(w, x, 64, z, "minecraft:deepslate_brick_wall" if (x + z) % 8 == 0 else "minecraft:iron_bars")
                self.set_block(w, x, 65, z, "minecraft:iron_bars" if (x + z) % 8 else "minecraft:deepslate_brick_wall")
            elif on_cross_path or on_ring_path:
                blk = "minecraft:smooth_sandstone" if (x + z) % 5 == 0 else "minecraft:gravel"
                self.set_block(w, x, Y_PARVIS_TOP, z, blk)
            else:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:grass_block")
                if d_stj >= 24.0 and (x * 13 + z * 17) % 23 == 0:
                    self.set_block(w, x, 64, z, flowers[(x + z) % 3])

        # Árboles ornamentales dentro del Square (sin invadir senderos ni tapar la torre)
        for tx, tz in [
            (-365, -714), (-340, -716), (-268, -714), (-254, -692),
            (-368, -682), (-342, -654), (-272, -652), (-254, -662),
            (-364, -648), (-336, -680), (-272, -682), (-320, -650),
        ]:
            if (tx, tz) in sq_cells and math.hypot(tx - STJ_CX, tz - STJ_CZ) >= 25.0:
                self._place_tree(w, tx, tz, height=7)

        # 4. Ejes viarios limpios: Rue de Rivoli, Avenue Victoria, Boulevard de Sébastopol
        for x in range(F5_XMIN, F5_XMAX + 1):
            zr = z_rivoli(x)
            zv = z_victoria(x)
            for z in range(F5_ZMIN, F5_ZMAX + 1):
                bn, bs = f5_bank_north(x), f5_bank_south(x)
                if (bn - 3) <= z <= (bs + 3):
                    continue
                on_rivoli = abs(z - zr) <= 11.5
                on_victoria = abs(z - zv) <= 7.5
                on_sebastopol = z <= -608 and abs(x - x_sebastopol(z)) <= 12.5
                if on_rivoli or on_victoria or on_sebastopol:
                    self.reserved_cells.add((x, z))
                    if (x, z) in sq_cells:
                        continue
                    is_sidewalk = (
                        (on_rivoli and abs(z - zr) >= 8.0)
                        or (on_victoria and abs(z - zv) >= 5.0)
                        or (on_sebastopol and abs(x - x_sebastopol(z)) >= 8.5)
                    )
                    blk = "minecraft:smooth_sandstone" if is_sidewalk else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")
                    self.set_block(w, x, Y_PARVIS_TOP, z, blk)

    def _place_tree(self, wave: str, tx: int, tz: int, height: int = 8) -> None:
        self.set_block(wave, tx, Y_PARVIS_TOP, tz, "minecraft:grass_block")
        for y in range(64, 64 + height - 2):
            self.set_block(wave, tx, y, tz, "minecraft:oak_log")
        cy = 64 + height - 2
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                for dy in range(-2, 3):
                    if dx * dx + dz * dz + (dy * 1.3) ** 2 <= 9.0 and not (dx == 0 and dz == 0 and dy < 1):
                        self.set_block(wave, tx + dx, cy + dy, tz + dz, "minecraft:birch_leaves")

    def build_wave3_ign_urban_and_rivoli_arcades(self) -> dict[str, Any]:
        """Extrude los edificios reales IGN con fachadas con arcadas en Rue de Rivoli, calles y arbolado."""
        w = "Wave3_Entorno_IGN_Rivoli_y_Arbolado"
        ign = json.loads((DATA_DIR / "ign_bdtopo_chatelet_rivoli.geojson").read_text(encoding="utf-8"))
        feats = ign.get("features") or []

        bldg_count = 0
        for f_idx, feat in enumerate(feats):
            if f_idx in IGN_SKIP_INDICES:
                continue
            props = feat.get("properties") or {}
            h_raw = float(props.get("hauteur") or 0.0)
            if 0.1 < h_raw < 4.5:
                continue
            geom = feat.get("geometry") or {}
            coords = geom.get("coordinates") or []
            polys = [coords] if geom.get("type") == "Polygon" else (coords if geom.get("type") == "MultiPolygon" else [])

            for poly in polys:
                if not poly or len(poly[0]) < 3:
                    continue
                outer = [latlon_to_mc(c[1], c[0]) for c in poly[0] if len(c) >= 2]
                holes = [[latlon_to_mc(c[1], c[0]) for c in r if len(c) >= 2] for r in poly[1:] if len(r) >= 3]
                xs = [p[0] for p in outer]; zs = [p[1] for p in outer]
                x0, x1 = max(F5_XMIN, int(math.floor(min(xs)))), min(F5_XMAX, int(math.ceil(max(xs))))
                z0, z1 = max(F5_ZMIN, int(math.floor(min(zs)))), min(F5_ZMAX, int(math.ceil(max(zs))))
                if x1 <= x0 or z1 <= z0:
                    continue

                cells: set[tuple[int, int]] = set()
                for x in range(x0, x1 + 1):
                    bn, bs = f5_bank_north(x), f5_bank_south(x)
                    for z in range(z0, z1 + 1):
                        if (bn - 3) <= z <= (bs + 3) or (x, z) in self.reserved_cells:
                            continue
                        if not point_in_ring(x + 0.5, z + 0.5, outer):
                            continue
                        if any(point_in_ring(x + 0.5, z + 0.5, hole) for hole in holes):
                            continue
                        cells.add((x, z))

                if len(cells) < 35:
                    continue
                bldg_count += 1
                self.building_footprint |= cells

                h_m = h_raw if h_raw >= 6.0 else (16.0 + (f_idx % 5) * 2.5)
                eave_y = min(104, max(74, int(round(64 + h_m * 1.45))))
                ridge_y = min(114, eave_y + 7)
                pal_i = f_idx % 3
                wall_a = ("minecraft:smooth_sandstone", "minecraft:end_stone_bricks", "minecraft:sandstone")[pal_i]
                cornice = ("minecraft:cut_sandstone", "minecraft:smooth_sandstone", "minecraft:cut_sandstone")[pal_i]
                roof = ("minecraft:gray_terracotta", "minecraft:deepslate_brick_slab", "minecraft:cyan_terracotta")[pal_i]
                awning = ("minecraft:red_terracotta", "minecraft:spruce_planks", "minecraft:green_terracotta")[f_idx % 3]
                glass = "minecraft:light_blue_stained_glass" if f_idx % 2 == 0 else "minecraft:cyan_stained_glass"

                # Borde exterior de espesor 1..2 + galería porticada de Rue de Rivoli
                edge_depth: dict[tuple[int, int], int] = {}
                for x, z in cells:
                    d = 6
                    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        if (x + dx, z + dz) not in cells:
                            d = 0
                            break
                    if d > 0:
                        for dx, dz in ((2, 0), (-2, 0), (0, 2), (0, -2), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                            if (x + dx, z + dz) not in cells:
                                d = 1
                                break
                    edge_depth[(x, z)] = d

                for x, z in cells:
                    d = edge_depth[(x, z)]
                    # Evitar colocar suelo redundante en el núcleo ciego interior (d >= 2) para agilizar la inyección
                    if d <= 1:
                        self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                    roof_h = min(ridge_y, eave_y + min(d, 5))
                    if d <= 5 or (x + z) % 2 == 0:
                        self.set_block(w, x, roof_h, z, roof)
                    if d != 0:
                        continue

                    near_rivoli = abs(z - z_rivoli(x)) <= 16.5
                    is_ns_wall = (x, z + 1) not in cells or (x, z - 1) not in cells
                    coord_h = x if is_ns_wall else z
                    win_col = (coord_h % 4 in (1, 2))
                    arch_pier = (coord_h % 6 == 0)

                    for y in range(64, eave_y + 1):
                        ry = y - 64
                        if near_rivoli and ry <= 7:
                            # Auténticas arcadas abiertas en la planta baja de Rue de Rivoli
                            if ry == 7 or arch_pier or (ry >= 5 and coord_h % 6 in (1, 5)):
                                self.set_block(w, x, y, z, "minecraft:cut_sandstone" if ry >= 5 else "minecraft:end_stone_bricks")
                            continue
                        if y == eave_y or ry in (6, 12, 24):
                            self.set_block(w, x, y, z, cornice)
                        elif ry <= 5:
                            self.set_block(w, x, y, z, glass if (win_col and 1 <= ry <= 4) else awning)
                        else:
                            fy = (ry - 7) % 6
                            self.set_block(w, x, y, z, glass if (win_col and 1 <= fy <= 4) else wall_a)

        # Pavimentar calles restantes fuera de edificios/río/plazas
        for x in range(F5_XMIN, F5_XMAX + 1):
            bn, bs = f5_bank_north(x), f5_bank_south(x)
            for z in range(F5_ZMIN, F5_ZMAX + 1):
                if (bn - 3) <= z <= (bs + 3) or (x, z) in self.building_footprint or (x, z) in self.reserved_cells:
                    continue
                near = any((x + dx, z + dz) in self.building_footprint for dx in (-2, 0, 2) for dz in (-2, 0, 2))
                blk = "minecraft:smooth_sandstone" if near else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")
                self.set_block(w, x, Y_PARVIS_TOP, z, blk)

        # Arbolado y farolas reales de Paris Open Data (sin invadir monumentos ni ejes centrales)
        trees_data = json.loads((DATA_DIR / "paris_trees_chatelet.json").read_text(encoding="utf-8")).get("results") or []
        lights_data = json.loads((DATA_DIR / "paris_lights_chatelet.json").read_text(encoding="utf-8")).get("results") or []

        placed_trees: list[tuple[int, int]] = []
        for rec in trees_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            tx, tz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (F5_XMIN + 4 <= tx <= F5_XMAX - 4 and F5_ZMIN + 4 <= tz <= F5_ZMAX - 4):
                continue
            bn, bs = f5_bank_north(tx), f5_bank_south(tx)
            if (bn - 3) <= tz <= (bs + 3) or on_pont_change(tx, tz):
                continue
            if (tx, tz) in self.building_footprint or (tx, tz) in self.reserved_cells:
                continue
            if any((tx + dx, tz + dz) in self.building_footprint for dx in range(-3, 4) for dz in range(-3, 4)):
                continue
            if any(math.hypot(tx - ox, tz - oz) < 12.0 for ox, oz in placed_trees):
                continue
            placed_trees.append((tx, tz))
            hm = float(rec.get("hauteurenm") or 10.0)
            self._place_tree(w, tx, tz, height=max(6, min(11, int(round(hm * 0.75)))))

        placed_lights: list[tuple[int, int]] = []
        for rec in lights_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (F5_XMIN + 2 <= lx <= F5_XMAX - 2 and F5_ZMIN + 2 <= lz <= F5_ZMAX - 2):
                continue
            bn, bs = f5_bank_north(lx), f5_bank_south(lx)
            if (bn - 2) <= lz <= (bs + 2) or on_pont_change(lx, lz):
                continue
            if (lx, lz) in self.building_footprint or point_in_ring(lx + 0.5, lz + 0.5, self.square_ring):
                continue
            if math.hypot(lx - FONTAINE_X, lz - FONTAINE_Z) <= 18.0:
                continue
            if abs(lx - STJ_CX) <= 15.0 and abs(lz - STJ_CZ) <= 15.0:
                continue
            if any(math.hypot(lx - ox, lz - oz) < 17.0 for ox, oz in placed_lights):
                continue
            if any(math.hypot(lx - tx, lz - tz) < 4.0 for tx, tz in placed_trees):
                continue
            placed_lights.append((lx, lz))
            self.set_block(w, lx, 64, lz, "minecraft:deepslate_brick_wall")
            self.set_block(w, lx, 65, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 66, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 67, lz, "minecraft:sea_lantern")
            self.set_block(w, lx, 68, lz, "minecraft:deepslate_brick_wall")

        return {"buildings": bldg_count, "trees": len(placed_trees), "lights": len(placed_lights)}

    def _build_tour_saint_jacques(self, w: str) -> None:
        """
        Tour Saint-Jacques fiel (altura real 54 m -> Y=64..145 sobre IGN[263]):
          - Planta baja abovedada abierta por 4 arcos ojivales + estatua de Blaise Pascal.
          - Fuste gótico flamígero con contrafuertes en esquina, tracería ojival y gárgolas.
          - Balaustrada calada, pináculos de los Evangelistas y tourelle NO hasta Y=145.
        """
        theta = math.radians(2.8)
        ct, st = math.cos(theta), math.sin(theta)

        def uv(x: float, z: float) -> tuple[float, float]:
            dx, dz = x - STJ_CX, z - STJ_CZ
            return dx * ct - dz * st, dx * st + dz * ct

        for x in range(-319, -289):
            for z in range(-718, -688):
                u, v = uv(x + 0.5, z + 0.5)
                au, av = abs(u), abs(v)
                in_core = au <= 9.8 and av <= 9.8
                in_buttress = (6.8 <= au <= 11.4 and 7.2 <= av <= 11.4) and not (au > 10.2 and av > 10.2)
                in_tourelle = (u <= -6.2 and v <= -6.2) and math.hypot(u - (-8.6), v - (-8.6)) <= 3.6
                if not (in_core or in_buttress or in_tourelle):
                    continue

                # Suelo interior de piedra caliza bajo la bóveda de Tour Saint-Jacques
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_diorite" if math.hypot(u, v) <= 5.5 else "minecraft:smooth_sandstone")

                is_outer_core = in_core and (au >= 7.8 or av >= 7.8)
                is_tourelle_shell = in_tourelle and math.hypot(u - (-8.6), v - (-8.6)) >= 2.1

                # Altura máxima según cuerpo
                top_y = 144 if in_tourelle else (139 if in_buttress else 135)

                for y in range(64, top_y + 1):
                    # Bóveda de entrada planta baja (Y=64..76): 4 grandes arcos ojivales abiertos
                    if y <= 76:
                        on_arch_opening = (au <= 4.6 and av >= 7.6) or (av <= 4.6 and au >= 7.6)
                        if on_arch_opening:
                            arch_lim = 75.5 - 0.35 * ((au if av >= 7.6 else av) ** 2)
                            if y <= arch_lim:
                                continue
                        # Bóveda interior en crucería (Y=74..76)
                        if not is_outer_core and not in_buttress and not in_tourelle:
                            if y in (75, 76):
                                on_rib = abs(au - av) <= 1.0 or au <= 0.8 or av <= 0.8
                                self.set_block(w, x, y, z, "minecraft:chiseled_sandstone" if on_rib else "minecraft:smooth_sandstone")
                            continue

                    # Piso hueco en Y=77..132 (sólo paredes exteriores, contrafuertes y tourelle)
                    if not (is_outer_core or in_buttress or is_tourelle_shell):
                        if y in (131, 132):
                            self.set_block(w, x, y, z, "minecraft:smooth_sandstone")
                        continue

                    # Tourelle de escalera en esquina NO subiendo por encima del terrado con chapitel afilado
                    if in_tourelle:
                        rt = math.hypot(u + 8.6, v + 8.6)
                        if y >= 140:
                            rad_cap = max(0.7, 3.0 * (145.5 - y) / 6.0)
                            if rt <= rad_cap:
                                blk = "minecraft:gold_block" if y >= 143 else ("minecraft:smooth_quartz" if y >= 141 else "minecraft:quartz_pillar")
                                self.set_block(w, x, y, z, blk)
                        elif y in (136, 137, 138, 139) and rt >= 2.1 and (int(round(u + v)) % 2 == 0):
                            self.set_block(w, x, y, z, "minecraft:cyan_stained_glass")
                        else:
                            blk = "minecraft:end_stone_bricks" if y % 4 == 0 else "minecraft:smooth_sandstone"
                        if y < 140:
                            self.set_block(w, x, y, z, blk)
                        continue

                    # Pináculos de esquina (Y=133..139) y balaustrada calada (Y=133..135)
                    if y >= 133:
                        if in_buttress:
                            if y == 139 and (au >= 8.4 and av >= 8.4):
                                self.set_block(w, x, y, z, "minecraft:gold_block")
                            elif au >= 8.0 and av >= 8.0:
                                self.set_block(w, x, y, z, "minecraft:quartz_pillar" if y >= 136 else "minecraft:end_stone_bricks")
                        elif y <= 135:
                            blk = "minecraft:smooth_quartz_slab" if y == 135 else ("minecraft:sandstone_wall" if (int(round(u + v)) % 2 == 0) else "minecraft:cut_sandstone")
                            self.set_block(w, x, y, z, blk)
                        continue

                    # Gárgolas salientes en esquina a altura de cornisa Y=131 y fajas horizontales
                    if y in (77, 94, 112, 130, 131, 132):
                        if y == 131 and in_buttress and au >= 9.6 and av >= 9.6:
                            self.set_block(w, x, y, z, "minecraft:quartz_pillar")
                        else:
                            self.set_block(w, x, y, z, "minecraft:smooth_quartz" if y in (131, 132) else "minecraft:chiseled_sandstone")
                        continue

                    # Hornacinas en contrafuertes con santos (Y=79..87 y Y=97..105)
                    if in_buttress and ((79 <= y <= 87) or (97 <= y <= 105)) and (8.6 <= max(au, av) <= 10.6):
                        self.set_block(w, x, y, z, "minecraft:quartz_pillar" if (80 <= y <= 84 or 98 <= y <= 102) else "minecraft:gray_terracotta")
                        continue

                    # Dos grandes ventanales ojivales por cara con tracería gótica y remate apuntado (Y=80..127)
                    tang = av if au >= 7.8 else au
                    on_lancet = (1.6 <= tang <= 4.4)
                    in_tier = (80 <= y <= 92) or (97 <= y <= 109) or (114 <= y <= 127)
                    if is_outer_core and not in_buttress and on_lancet and in_tier:
                        mullion = abs(tang - 3.0) <= 0.45
                        pointed_tip = (y in (92, 109, 127)) and abs(tang - 3.0) >= 0.8
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone" if (mullion or pointed_tip) else "minecraft:cyan_stained_glass")
                    else:
                        blk = "minecraft:end_stone_bricks" if (in_buttress and y % 3 == 0) else "minecraft:smooth_sandstone"
                        self.set_block(w, x, y, z, blk)

        # Estatua central de Blaise Pascal bajo la bóveda de Tour Saint-Jacques
        px, pz = int(round(STJ_CX)), int(round(STJ_CZ))
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                self.set_block(w, px + dx, 64, pz + dz, "minecraft:polished_andesite")
        self.set_block(w, px, 65, pz, "minecraft:polished_diorite")
        self.set_block(w, px, 66, pz, "minecraft:quartz_pillar")
        self.set_block(w, px, 67, pz, "minecraft:smooth_quartz")
        self.set_block(w, px, 68, pz, "minecraft:sea_lantern")

    def _build_theater_hero(self, w: str, ign_indices: tuple[int, ...], facing_east: bool) -> None:
        """
        Construye fielmente cualquiera de los dos teatros gemelos de Gabriel Davioud en Place du Châtelet:
          - Théâtre du Châtelet (IGN[1, 85, 261], fachada Este mirando a Fontaine du Palmier).
          - Théâtre de la Ville (IGN[92], fachada Oeste mirando a Fontaine du Palmier).
        Incluye pórtico de 5 arcos, logia corintia superior, tejado amansardado, cúpula y vestíbulo visitable.
        """
        ign = json.loads((DATA_DIR / "ign_bdtopo_chatelet_rivoli.geojson").read_text(encoding="utf-8"))
        feats = ign.get("features") or []

        footprint: set[tuple[int, int]] = set()
        for idx in ign_indices:
            geom = feats[idx].get("geometry") or {}
            coords = geom.get("coordinates") or []
            polys = [coords] if geom.get("type") == "Polygon" else coords
            for poly in polys:
                outer = [latlon_to_mc(c[1], c[0]) for c in poly[0] if len(c) >= 2]
                xs = [p[0] for p in outer]; zs = [p[1] for p in outer]
                for x in range(int(math.floor(min(xs))) - 1, int(math.ceil(max(xs))) + 2):
                    for z in range(int(math.floor(min(zs))) - 1, int(math.ceil(max(zs))) + 2):
                        if point_in_ring(x + 0.5, z + 0.5, outer):
                            footprint.add((x, z))

        if not footprint:
            return
        self.building_footprint |= footprint

        xs = [p[0] for p in footprint]; zs = [p[1] for p in footprint]
        z_mid = 0.5 * (min(zs) + max(zs))
        # Fachada exacta por cada Z mirando hacia Place du Châtelet
        front_x_by_z: dict[int, int] = {}
        for x, z in footprint:
            if z not in front_x_by_z or (facing_east and x > front_x_by_z[z]) or ((not facing_east) and x < front_x_by_z[z]):
                front_x_by_z[z] = x

        edge_depth: dict[tuple[int, int], int] = {}
        for x, z in footprint:
            d = 8
            for r in range(1, 8):
                hit = any((x + dx, z + dz) not in footprint for dx in (-r, r, 0) for dz in (-r, r, 0) if abs(dx) + abs(dz) == r)
                if hit:
                    d = r - 1
                    break
            edge_depth[(x, z)] = d

        for x, z in footprint:
            d = edge_depth[(x, z)]
            dist_from_front = abs(x - front_x_by_z[z])
            on_showcase = dist_from_front <= 2.5 and abs(z - z_mid) <= 32.0
            in_foyer = dist_from_front <= 18.0 and abs(z - z_mid) <= 20.0
            on_portal_bay = abs(z - z_mid) <= 17.0

            # Suelo del vestíbulo (sólo piel exterior + vestíbulo para aligerar vóxeles)
            if in_foyer:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:red_wool" if abs(z - z_mid) <= 3.0 else "minecraft:polished_diorite")
                if not on_showcase and dist_from_front >= 2.5:
                    self.set_block(w, x, 74, z, "minecraft:gold_block" if (x + z) % 6 == 0 else "minecraft:smooth_quartz")
                    if abs(dist_from_front - 10.0) <= 1.5 and abs(z - z_mid) <= 1.5:
                        self.set_block(w, x, 73, z, "minecraft:sea_lantern")
            elif d <= 1:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")

            # Tejados amansardados y linterna de cúpula teatral (Y=91..106)
            eave_y = 90
            if in_foyer and dist_from_front <= 22.0 and abs(z - z_mid) <= 22.0:
                roof_y = min(105, eave_y + min(d, 7) + int(max(0, 18 - dist_from_front) * 0.25))
            else:
                roof_y = min(101, eave_y + min(d, 7))
            if d <= 7 or (x + z) % 2 == 0:
                for yy in (roof_y, roof_y - 1):
                    if yy >= eave_y:
                        crest = yy >= 103
                        blk = "minecraft:gold_block" if (crest and (x + z) % 3 == 0) else ("minecraft:oxidized_copper" if crest else "minecraft:deepslate_tiles")
                        self.set_block(w, x, yy, z, blk)

            if d > 1:
                continue

            # Fachadas exteriores (portada monumental Davioud hacia Place du Châtelet + muros laterales)
            is_ns = (x, z + 1) not in footprint or (x, z - 1) not in footprint
            coord = x if is_ns else z
            phase = int(round(coord - z_mid)) % 6

            for y in range(64, eave_y + 2):
                if y == 91:
                    self.set_block(w, x, y, z, "minecraft:smooth_quartz_slab" if phase == 0 else "minecraft:sandstone_wall")
                    continue
                if y in (75, 89, 90):
                    self.set_block(w, x, y, z, "minecraft:smooth_quartz" if y == 90 else "minecraft:cut_sandstone")
                    continue

                if on_showcase and on_portal_bay:
                    if y <= 73 and phase != 0:
                        if y <= 71 or phase in (2, 3, 4):
                            continue
                    if 76 <= y <= 87:
                        if phase == 0:
                            self.set_block(w, x, y, z, "minecraft:gold_block" if y == 87 else "minecraft:quartz_pillar")
                        elif y == 76:
                            self.set_block(w, x, y, z, "minecraft:sandstone_wall")
                        elif dist_from_front <= 1.2:
                            continue
                        else:
                            self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass")
                        continue

                if phase == 0:
                    self.set_block(w, x, y, z, "minecraft:quartz_pillar" if y >= 76 else "minecraft:end_stone_bricks")
                elif phase in (2, 3) and ((66 <= y <= 72) or (78 <= y <= 86)):
                    self.set_block(w, x, y, z, "minecraft:cyan_stained_glass")
                else:
                    self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if y >= 76 else "minecraft:cut_sandstone")

        # Frontón escultórico central y esculturas alegóricas exactamente sobre la portada de Place du Châtelet
        for dz in range(-10, 11):
            z_pos = int(round(z_mid + dz))
            if z_pos not in front_x_by_z:
                continue
            fx_wall = front_x_by_z[z_pos]
            peak = 97 - abs(dz) // 2
            for y in range(91, peak + 1):
                blk = "minecraft:gold_block" if (abs(dz) <= 2 and 92 <= y <= 94) else ("minecraft:smooth_quartz" if y == peak else "minecraft:smooth_sandstone")
                self.set_block(w, fx_wall, y, z_pos, blk)

    def build_wave4_hero_monuments(self) -> None:
        w = "Wave4_Monumentos_Chatelet_y_Saint_Jacques"
        self._build_tour_saint_jacques(w)
        # Théâtre du Châtelet (Oeste de Place du Châtelet, fachada Este)
        self._build_theater_hero(w, (1, 85, 261), facing_east=True)
        # Théâtre de la Ville (Este de Place du Châtelet, fachada Oeste)
        self._build_theater_hero(w, (92,), facing_east=False)

    def build_all(self) -> dict[str, Any]:
        self.build_wave1_seine_quais_and_pont_au_change()
        self.build_wave2_squares_fontaine_and_avenues()
        u_stats = self.build_wave3_ign_urban_and_rivoli_arcades()
        self.build_wave4_hero_monuments()
        return {
            "total_voxels": len(self.voxels),
            "fill_boxes": len(self.fill_boxes),
            **u_stats,
        }

    def _is_walkable_at(self, x: int, feet_y: int, z: int) -> bool:
        ground = self.get_block(x, feet_y - 1, z)
        h1 = self.get_block(x, feet_y, z)
        h2 = self.get_block(x, feet_y + 1, z)
        if ground in NON_SOLID:
            return False
        if h1 != "minecraft:air" or h2 != "minecraft:air":
            return False
        return True

    def verify_bfs_3d(self) -> tuple[bool, dict[str, Any]]:
        """BFS 3D peatonal desde el empalme Fase 4A en Avenue Victoria (-243, 64, -616) hacia los 8 destinos."""
        start = (-243, 64, -616)
        raw_targets = {
            "Square_Tour_Saint_Jacques": (-280, 64, -680),
            "Base_Tour_Saint_Jacques_Pascal": (-304, 64, -700),
            "Rue_de_Rivoli_x_Sebastopol": (-411, 64, -756),
            "Rue_de_Rivoli_Oeste": (-580, 64, -762),
            "Place_du_Chatelet_Fontaine": (-434, 64, -568),
            "Foyer_Theatre_du_Chatelet": (-504, 64, -553),
            "Foyer_Theatre_de_la_Ville": (-364, 64, -553),
            "Pont_au_Change_Centro": (-428, 66, -400),
        }

        targets: dict[str, tuple[int, int, int]] = {}
        for nm, (tx, ty_g, tz) in raw_targets.items():
            chosen = None
            for r in range(0, 5):
                for dx in range(-r, r + 1):
                    for dz in range(-r, r + 1):
                        for dy in (0, 1, -1, 2):
                            if self._is_walkable_at(tx + dx, ty_g + dy, tz + dz):
                                chosen = (tx + dx, ty_g + dy, tz + dz)
                                break
                        if chosen:
                            break
                    if chosen:
                        break
                if chosen:
                    break
            targets[nm] = chosen or (tx, ty_g, tz)

        visited: set[tuple[int, int, int]] = {start}
        q = deque([(start, 0)])
        found: dict[str, int] = {}
        lookup: dict[tuple[int, int, int], list[str]] = {}
        for nm, pos in targets.items():
            lookup.setdefault(pos, []).append(nm)

        while q and len(found) < len(targets):
            (x, y, z), dist = q.popleft()
            if (x, y, z) in lookup:
                for nm in lookup[(x, y, z)]:
                    if nm not in found:
                        found[nm] = dist
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = x + dx, z + dz
                if not (F5_XMIN <= nx <= F5_XMAX and F5_ZMIN <= nz <= F5_ZMAX):
                    continue
                for ny in (y, y - 1, y + 1):
                    if not (63 <= ny <= 69):
                        continue
                    nxt = (nx, ny, nz)
                    if nxt in visited:
                        continue
                    if self._is_walkable_at(nx, ny, nz):
                        visited.add(nxt)
                        q.append((nxt, dist + 1))

        return len(found) == len(targets), {
            "start": start,
            "visited_cells": len(visited),
            "targets": {
                nm: {"pos": pos, "reachable": nm in found, "steps": found.get(nm)}
                for nm, pos in targets.items()
            },
        }

    def generate_preview_png(self, bfs: dict[str, Any], counts: dict[str, Any]) -> Path:
        """Renderiza planta general con BFS 3D y alzados de Tour Saint-Jacques + Place du Châtelet."""
        w_img, h_img = 1920, 1280
        img = Image.new("RGB", (w_img, h_img), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 23)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 17)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 13)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        # 1. Planta General Top-Down (X=-640..-243, Z=-860..-260) a escala 1.85x
        pw = F5_XMAX - F5_XMIN + 1
        ph = F5_ZMAX - F5_ZMIN + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (32, 42, 34)
        for x in range(F5_XMIN, F5_XMAX + 1):
            bn, bs = f5_bank_north(x), f5_bank_south(x)
            for z in range(F5_ZMIN, F5_ZMAX + 1):
                if bn <= z <= bs:
                    top[z - F5_ZMIN, x - F5_XMIN] = (36, 98, 166)
        top_ys: dict[tuple[int, int], tuple[int, str]] = {}
        for (x, y, z), blk in self.voxels.items():
            if blk == "minecraft:air":
                continue
            prev = top_ys.get((x, z))
            if prev is None or y > prev[0]:
                top_ys[(x, z)] = (y, blk)
        for (x, z), (y, blk) in top_ys.items():
            shade = min(1.18, 0.72 + max(0, y - 54) * 0.0065)
            c = BLOCK_RGB.get(blk, (185, 185, 185))
            top[z - F5_ZMIN, x - F5_XMIN] = tuple(min(255, int(v * shade)) for v in c)

        sc = 1.85
        top_im = Image.fromarray(top).resize((int(pw * sc), int(ph * sc)), Image.Resampling.NEAREST)
        img.paste(top_im, (40, 96))
        draw.rectangle([38, 94, 40 + top_im.width + 2, 96 + top_im.height + 2], outline=(102, 224, 255), width=2)
        draw.text((40, 72), "Planta General Fase 5 (X=-640..-243, Z=-860..-260) + Marcadores BFS 3D", fill=(135, 220, 250), font=f_sm)

        for nm, info in bfs["targets"].items():
            tx, ty, tz = info["pos"]
            cx_d = int(40 + (tx - F5_XMIN) * sc)
            cy_d = int(96 + (tz - F5_ZMIN) * sc)
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 7, cy_d - 7), f"{nm}", fill=(245, 250, 255), font=f_sm)

        # 2. Alzado Sur de Tour Saint-Jacques (X=-320..-288, Y=62..148)
        ex0, ex1, ey0, ey1 = -322, -286, 62, 148
        stj_arr = np.zeros((ey1 - ey0 + 1, ex1 - ex0 + 1, 3), dtype=np.uint8)
        stj_arr[:, :] = (18, 26, 38)
        for x in range(ex0, ex1 + 1):
            for y in range(ey0, ey1 + 1):
                for z in range(-686, -720, -1):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        stj_arr[ey1 - y, x - ex0] = BLOCK_RGB.get(blk, (210, 195, 150))
                        break
        stj_im = Image.fromarray(stj_arr).resize(((ex1 - ex0 + 1) * 7, (ey1 - ey0 + 1) * 7), Image.Resampling.NEAREST)
        rx_off = 40 + top_im.width + 44
        img.paste(stj_im, (rx_off, 96))
        draw.rectangle([rx_off - 2, 94, rx_off + stj_im.width + 2, 96 + stj_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((rx_off, 72), "Alzado Tour Saint-Jacques (Y=64..145 | Tourelle NO + Estatua Pascal)", fill=(245, 210, 120), font=f_sm)

        # 3. Corte Transversal Place du Châtelet (X=-520..-350, Y=62..108, mirando N por Z=-553)
        cx0, cx1, cy0, cy1 = -520, -350, 62, 108
        ch_arr = np.zeros((cy1 - cy0 + 1, cx1 - cx0 + 1, 3), dtype=np.uint8)
        ch_arr[:, :] = (18, 26, 38)
        for x in range(cx0, cx1 + 1):
            for y in range(cy0, cy1 + 1):
                for z in range(-550, -562, -1):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        ch_arr[cy1 - y, x - cx0] = BLOCK_RGB.get(blk, (200, 185, 145))
                        break
        ch_im = Image.fromarray(ch_arr).resize(((cx1 - cx0 + 1) * 6, (cy1 - cy0 + 1) * 6), Image.Resampling.NEAREST)
        img.paste(ch_im, (rx_off, 740))
        draw.rectangle([rx_off - 2, 738, rx_off + ch_im.width + 2, 740 + ch_im.height + 2], outline=(102, 224, 255), width=2)
        draw.text((rx_off, 716), "Corte Place du Châtelet: Théâtre du Châtelet <- Fontaine du Palmier (Y=98) -> Théâtre de la Ville", fill=(135, 220, 250), font=f_sm)

        draw.text(
            (40, 16),
            "PARIS MONUMENTAL (1.5:1) — FASE 5: RUE DE RIVOLI, TOUR SAINT-JACQUES, PLACE DU CHATELET & PONT AU CHANGE",
            fill=(248, 232, 182),
            font=f_hdr,
        )
        draw.text(
            (40, 46),
            f"Edificios IGN: {counts['buildings']} | Vóxeles detalle: {counts['total_voxels']:,} | Árboles: {counts['trees']} | Farolas: {counts['lights']} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}",
            fill=(135, 220, 250),
            font=f_sub,
        )

        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase5ChateletRivoliBuilder, batch_size: int = 16384, wave_delay: float = 0.20) -> int:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} ({health.get('version')}) | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2500"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    total_sent = 0
    strip_w = 80
    # Procesar por franjas X=80 (<= 6x39 = 234 chunks < 256 limite vanilla forceload)
    for sx0 in range(F5_XMIN, F5_XMAX + 1, strip_w):
        sx1 = min(F5_XMAX, sx0 + strip_w - 1)
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} {F5_ZMIN} {sx1} {F5_ZMAX}"})
        time.sleep(0.55)

        for x0, y0, z0, x1, y1, z1, blk in (fb for fb in builder.fill_boxes if sx0 <= fb[0] <= sx1):
            # Subdividir en subcajas <= 20,000 bloques para cumplir límite estricto vanilla /fill (32,768)
            dy = abs(y1 - y0) + 1
            dz = abs(z1 - z0) + 1
            max_dx = max(1, 20000 // max(1, dy * dz))
            for fx0 in range(x0, x1 + 1, max_dx):
                fx1 = min(x1, fx0 + max_dx - 1)
                mc_bridge.request_json("/mcp/command", {"command": f"fill {fx0} {y0} {z0} {fx1} {y1} {z1} {blk}"})
                total_sent += (fx1 - fx0 + 1) * dy * dz

        for wname in (
            "Wave1_Sena_Quais_y_Pont_au_Change",
            "Wave2_Plazas_Fontaine_Square_y_Ejes",
            "Wave3_Entorno_IGN_Rivoli_y_Arbolado",
            "Wave4_Monumentos_Chatelet_y_Saint_Jacques",
        ):
            wmap = builder.waves.get(wname, {})
            items = sorted(
                ((pos, blk) for pos, blk in wmap.items() if sx0 <= pos[0] <= sx1),
                key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]),
            )
            if not items:
                continue
            payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
            for i in range(0, len(payload), batch_size):
                mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=45.0)
            total_sent += len(payload)
            print(f"  [LIVE Franja {sx0}..{sx1}] {wname}: {len(payload):,} bloques", flush=True)
            if wave_delay > 0:
                time.sleep(wave_delay)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Fallo /mcp/save al final de Fase 5: {save_res}")
    print(f"=== FASE 5 COMPLETADA EN VIVO: {total_sent:,} bloques (incl. cauce fill) + /mcp/save FLUSH OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 5: Rue de Rivoli, Tour Saint-Jacques & Châtelet.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida bloques, BFS 3D y genera preview PNG.")
    grp.add_argument("--live", action="store_true", help="Construye Fase 5 en directo en Minecraft 26.3.")
    parser.add_argument("--batch-size", type=int, default=16384, help="Tamaño de lote para /mcp/set_blocks.")
    parser.add_argument("--wave-delay", type=float, default=0.20, help="Pausa entre oleadas en modo --live.")
    args = parser.parse_args()

    builder = Phase5ChateletRivoliBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)

    print("=" * 80)
    print(f"FASE 5 OFFLINE VALIDADA | Edificios IGN: {counts['buildings']} | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:32s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)

    if not all_ok:
        raise RuntimeError("Fallo de conectividad peatonal BFS 3D en Fase 5.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return

    inject_live(builder, batch_size=args.batch_size, wave_delay=args.wave_delay)


if __name__ == "__main__":
    main()
