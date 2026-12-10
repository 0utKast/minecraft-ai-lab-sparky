#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 7C: Punta Este de la Île de la Cité e Île Saint-Louis Oeste
(Square Jean-XXIII, Fontaine de la Vierge, Quai de l'Archevêché, Square de l'Île-de-France,
Mémorial des Martyrs de la Déportation hundido a nivel del Sena, Pont de l'Archevêché de 3 arcos,
Pont Saint-Louis, Quai aux Fleurs Este, Quai de la Tournelle e inicio de Île Saint-Louis).

Protección estricta de empalme con Fases 1, 3 y 4A:
  - En `Z in [-32, 116]`, permite `X >= 246` para envolver exactamente el ábside de Notre-Dame
    con los jardines y rejas de Square Jean-XXIII sin tocar un solo bloque de la catedral (`X <= 244`).
  - Fuera de `Z in [-32, 116]`, recorta estrictamente a `X >= 286` (respetando Fase 1 y Fase 4A).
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
from build_phase3_paris_surroundings import NON_SOLID, point_in_ring  # noqa: E402
from build_phase4a_arcole_space import interp_z  # noqa: E402
from build_phase7a_marche_fleurs import BLOCK_RGB as _P7A_RGB, VALID_BLOCKS as _P7A_VALID  # noqa: E402
from paris_coords import Y_PARVIS_TOP, Y_SEINE_BED, Y_SEINE_WATER, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VALID_BLOCKS = _P7A_VALID | {"minecraft:quartz_bricks", "minecraft:polished_basalt"}
BLOCK_RGB = {
    **_P7A_RGB,
    "minecraft:quartz_bricks": (236, 232, 224),
    "minecraft:polished_basalt": (72, 74, 82),
}
PREVIEW_PATH = PARIS_DIR / "phase7c_cite_east_preview.png"

F7C_XMIN, F7C_XMAX = 241, 560
F7C_ZMIN, F7C_ZMAX = -240, 235

# Orilla Sur Rive Gauche continua desde Fase 1 (285, 185) hacia Quai de la Tournelle
EAST_RIVE_GAUCHE_BANK = [
    (240.0, 173.0),
    (285.0, 185.0),
    (340.0, 199.0),
    (390.0, 211.0),
    (408.0, 212.0),
    (450.0, 213.0),
    (510.0, 212.0),
    (565.0, 211.0),
]

FONTAINE_X, FONTAINE_Z = 282, 10


def can_edit(x: int, z: int) -> bool:
    """Protege Fases 1/3/4A: dentro del borde Norte/Sur de Notre-Dame exige X>=246, fuera exige X>=286."""
    if not (F7C_XMIN <= x <= F7C_XMAX and F7C_ZMIN <= z <= F7C_ZMAX):
        return False
    if -32 <= z <= 116:
        return x >= 246
    return x >= 286


def on_pont_archeveche(x: int, z: int) -> bool:
    if not (106 <= z <= 214):
        return False
    t = (z - 109.5) / (212.2 - 109.5)
    cx = 404.4 + t * (407.9 - 404.4)
    return abs(x - cx) <= 6.5


def pont_saint_louis_uv(x: float, z: float) -> tuple[float, float]:
    """Proyección (u en 0..L, v transversal) sobre eje Pont Saint-Louis (403.3,-49.2)->(480.8,-121.4)."""
    ax, az = 403.3, -49.2
    bx, bz = 480.8, -121.4
    vx, vz = bx - ax, bz - az
    length = math.hypot(vx, vz)
    ux, uz = vx / length, vz / length
    nx, nz = -uz, ux
    dx, dz = x - ax, z - az
    return dx * ux + dz * uz, dx * nx + dz * nz


class Phase7CCiteEastBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        (
            self.cite_ring,
            self.st_louis_ring,
            self.jean_xxiii_ring,
            self.ile_france_ring,
        ) = self._load_osm_rings()
        self.cite_cells: set[tuple[int, int]] = set()
        self.isl_cells: set[tuple[int, int]] = set()
        self.jean_cells: set[tuple[int, int]] = set()
        self.idf_cells: set[tuple[int, int]] = set()
        self.memorial_cells: set[tuple[int, int]] = set()
        self.bridge_cells: set[tuple[int, int]] = set()
        self.building_footprint: set[tuple[int, int]] = set()
        self.rs_map: dict[int, int] = {
            x: int(round(interp_z(x, EAST_RIVE_GAUCHE_BANK)))
            for x in range(F7C_XMIN - 5, F7C_XMAX + 6)
        }
        self._precompute_zones()
        self.water_cells: set[tuple[int, int]] = {
            (x, z)
            for x in range(286, F7C_XMAX + 1)
            for z in range(F7C_ZMIN, self.rs_map[x] + 1)
            if (x, z) not in self.cite_cells and (x, z) not in self.isl_cells
        }

    @staticmethod
    def _load_osm_rings() -> tuple[
        list[tuple[float, float]],
        list[tuple[float, float]],
        list[tuple[float, float]],
        list[tuple[float, float]],
    ]:
        osm = json.loads((DATA_DIR / "osm_cite_east_tip.json").read_text(encoding="utf-8"))
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}

        def way_pts(wid: int) -> list[tuple[float, float]]:
            w = next(e for e in osm["elements"] if e["type"] == "way" and e["id"] == wid)
            return [latlon_to_mc(*nodes[nid]) for nid in w["nodes"] if nid in nodes]

        return way_pts(55693529), way_pts(55285318), way_pts(20444455), way_pts(20444469)

    def _precompute_zones(self) -> None:
        ign = json.loads((DATA_DIR / "ign_bdtopo_cite_east_tip.geojson").read_text(encoding="utf-8"))
        mem_feat = ign["features"][218]
        mem_geom = mem_feat["geometry"]
        mem_coords = mem_geom["coordinates"][0] if mem_geom["type"] == "Polygon" else mem_geom["coordinates"][0][0]
        mem_ring = [latlon_to_mc(c[1], c[0]) for c in mem_coords]

        for x in range(F7C_XMIN, F7C_XMAX + 1):
            for z in range(F7C_ZMIN, F7C_ZMAX + 1):
                px, pz = x + 0.5, z + 0.5
                if point_in_ring(px, pz, self.cite_ring):
                    self.cite_cells.add((x, z))
                if point_in_ring(px, pz, self.st_louis_ring):
                    self.isl_cells.add((x, z))
                if x >= 246 and point_in_ring(px, pz, self.jean_xxiii_ring):
                    self.jean_cells.add((x, z))
                if point_in_ring(px, pz, self.ile_france_ring):
                    self.idf_cells.add((x, z))
                if point_in_ring(px, pz, mem_ring):
                    self.memorial_cells.add((x, z))

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque invalido: {block}")
        if not can_edit(x, z) or not (45 <= y <= 115):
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
        blk = self.voxels.get((x, y, z))
        if blk is not None:
            return blk
        if (x, z) in self.water_cells:
            if y <= Y_SEINE_BED:
                return "minecraft:gravel"
            if y <= Y_SEINE_WATER:
                return "minecraft:water"
            return "minecraft:air"
        if y <= Y_PARVIS_TOP:
            return "minecraft:grass_block" if y == Y_PARVIS_TOP else "minecraft:stone"
        return "minecraft:air"

    def build_wave1_rivers_quays_and_bridges(self) -> None:
        """Excava confluencia Este + Bras Saint-Louis + Petit Bras, construye muelles, Pont de l'Archevêché y Pont Saint-Louis."""
        w = "Wave1_Confluencia_Este_y_Puentes"

        # 1. Excavación rápida por sub-franjas X=10 estrictamente alineadas dentro de cada forceload X=80
        covered: set[tuple[int, int]] = set()
        for s80 in range(F7C_XMIN, F7C_XMAX + 1, 80):
            s80_end = min(F7C_XMAX, s80 + 79)
            if s80_end < 286:
                continue
            for sx0 in range(max(286, s80), s80_end + 1, 10):
                sx1 = min(s80_end, sx0 + 9)
                for z0_hint, z1_hint in self._common_water_intervals(sx0, sx1):
                    if z1_hint >= z0_hint:
                        self.fill_boxes.append((sx0, 53, z0_hint, sx1, 63, z1_hint, "minecraft:air"))
                        self.fill_boxes.append((sx0, Y_SEINE_BED + 1, z0_hint, sx1, Y_SEINE_WATER, z1_hint, "minecraft:water"))
                        self.fill_boxes.append((sx0, Y_SEINE_BED, z0_hint, sx1, Y_SEINE_BED, z1_hint, "minecraft:gravel"))
                        for rx in range(sx0, sx1 + 1):
                            for rz in range(z0_hint, z1_hint + 1):
                                covered.add((rx, rz))

                for x in range(sx0, sx1 + 1):
                    rs = self.rs_map[x]
                    for z in range(F7C_ZMIN, rs + 1):
                        if (x, z) in self.cite_cells or (x, z) in self.isl_cells or (x, z) in covered:
                            continue
                        for y in range(53, 64):
                            self.set_block(w, x, y, z, "minecraft:air")
                        for y in range(Y_SEINE_BED + 1, Y_SEINE_WATER + 1):
                            self.set_block(w, x, y, z, "minecraft:water")
                        self.set_block(w, x, Y_SEINE_BED, z, "minecraft:gravel")

        # 2. Muelles de contención (Quai de la Tournelle Sur, Île de la Cité Este, Île Saint-Louis Oeste)
        for x in range(286, F7C_XMAX + 1):
            rs = self.rs_map[x]
            for y in range(53, Y_PARVIS_TOP + 1):
                self.set_block(w, x, y, rs, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
            if not on_pont_archeveche(x, rs):
                self.set_block(w, x, 64, rs, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")
            for dw in range(1, 7):
                if rs + dw <= F7C_ZMAX:
                    self.set_block(w, x, Y_PARVIS_TOP, rs + dw, "minecraft:smooth_sandstone" if dw <= 3 else "minecraft:andesite")

        for cells_grp in (self.cite_cells, self.isl_cells):
            for x, z in cells_grp:
                if not can_edit(x, z):
                    continue
                is_edge = any((x + dx, z + dz) not in cells_grp for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                if is_edge:
                    for y in range(53, Y_PARVIS_TOP + 1):
                        self.set_block(w, x, y, z, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                    if not on_pont_archeveche(x, z):
                        self.set_block(w, x, 64, z, "minecraft:sandstone_wall" if (x + z) % 8 else "minecraft:smooth_sandstone")

        # 3. Pont de l'Archevêché (3 arcos de piedra caliza, Way 20444537: (404.4,109.5)->(407.9,212.2))
        arches = [(115, 141), (147, 174), (180, 206)]
        for z in range(106, 216):
            t = (z - 109.5) / (212.2 - 109.5)
            cx = 404.4 + t * (407.9 - 404.4)
            deck_y = 63 if (z <= 112 or z >= 209) else int(round(63 + 2.0 * math.sin(math.pi * max(0.0, min(1.0, (z - 112.0) / 97.0)))))
            arch_under = None
            for za0, za1 in arches:
                if za0 <= z <= za1:
                    zm, hr = 0.5 * (za0 + za1), 0.5 * (za1 - za0)
                    u = (z - zm) / hr
                    arch_under = int(round(53.0 + 9.0 * math.sqrt(max(0.0, 1.0 - u * u))))
                    break
            for x in range(int(cx - 6), int(cx + 7)):
                dx = abs(x - cx)
                if dx > 5.8:
                    continue
                self.bridge_cells.add((x, z))
                is_edge = dx >= 4.6
                is_walk = dx >= 2.8
                blk = "minecraft:smooth_sandstone" if is_edge else ("minecraft:end_stone_bricks" if is_walk else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone"))
                self.set_block(w, x, deck_y, z, blk)
                if is_edge:
                    self.set_block(w, x, deck_y + 1, z, "minecraft:sandstone_wall" if z % 5 else "minecraft:smooth_sandstone")
                    if z % 16 == 0 and 115 <= z <= 205:
                        for ly in range(deck_y + 2, deck_y + 5):
                            self.set_block(w, x, ly, z, "minecraft:sea_lantern" if ly == deck_y + 4 else "minecraft:iron_bars")
                else:
                    self.set_block(w, x, deck_y + 1, z, "minecraft:air")
                if arch_under is None and 112 <= z <= 210:
                    for y in range(Y_SEINE_BED if is_edge else Y_SEINE_WATER, deck_y):
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone" if y >= 59 else "minecraft:stone_bricks")
                elif arch_under is not None:
                    for y in range(arch_under, deck_y):
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if y == arch_under else "minecraft:cut_sandstone")
                    for y in range(Y_SEINE_WATER + 1, arch_under):
                        self.set_block(w, x, y, z, "minecraft:air")

        # 4. Pont Saint-Louis (puente peatonal contemporáneo en arco de acero oscuro entre Cité e Île Saint-Louis)
        st_len = math.hypot(480.8 - 403.3, -121.4 - (-49.2))  # ~105.9
        for x in range(394, 490):
            for z in range(-132, -40):
                u, v = pont_saint_louis_uv(x + 0.5, z + 0.5)
                if -4.0 <= u <= st_len + 4.0 and abs(v) <= 7.8:
                    self.bridge_cells.add((x, z))
                    t = max(0.0, min(1.0, u / st_len))
                    deck_y = int(round(63 + 2.8 * math.sin(math.pi * t)))
                    is_rail = abs(v) >= 6.4
                    is_arch_rib = 4.8 <= abs(v) < 6.4
                    self.set_block(w, x, deck_y, z, "minecraft:polished_basalt" if is_rail else ("minecraft:smooth_sandstone" if (x + z) % 3 == 0 else "minecraft:andesite"))
                    if is_rail:
                        self.set_block(w, x, deck_y + 1, z, "minecraft:iron_bars" if (x + z) % 4 else "minecraft:deepslate_brick_wall")
                        if int(u) % 15 == 0 and 6 < u < st_len - 6:
                            self.set_block(w, x, deck_y + 2, z, "minecraft:deepslate_brick_wall")
                            self.set_block(w, x, deck_y + 3, z, "minecraft:sea_lantern")
                    else:
                        for ay in range(deck_y + 1, deck_y + 4):
                            self.set_block(w, x, ay, z, "minecraft:air")
                    if is_arch_rib and 4 <= u <= st_len - 4:
                        rib_y = int(round(56 + 11.0 * math.sin(math.pi * t)))
                        y_lo, y_hi = min(deck_y - 1, rib_y), max(deck_y, rib_y)
                        for y in range(max(55, y_lo), y_hi + 1):
                            self.set_block(w, x, y, z, "minecraft:deepslate_tiles")
                    elif u <= 5.0 or u >= st_len - 5.0:
                        for y in range(Y_SEINE_WATER, deck_y):
                            self.set_block(w, x, y, z, "minecraft:stone_bricks")

    def _common_water_intervals(self, sx0: int, sx1: int) -> list[tuple[int, int]]:
        """Encuentra rangos Z 100% libres de islas y bancos sur dentro de toda la franja [sx0..sx1]."""
        bad_z: set[int] = set()
        rs_min = min(self.rs_map[x] for x in range(sx0, sx1 + 1))
        for x in range(sx0, sx1 + 1):
            for ix, iz in self.cite_cells:
                if ix == x:
                    bad_z.add(iz)
            for ix, iz in self.isl_cells:
                if ix == x:
                    bad_z.add(iz)
        intervals: list[tuple[int, int]] = []
        cur_start: int | None = None
        for z in range(F7C_ZMIN, rs_min):
            if z not in bad_z:
                if cur_start is None:
                    cur_start = z
            else:
                if cur_start is not None:
                    if z - cur_start >= 3:
                        intervals.append((cur_start, z - 1))
                    cur_start = None
        if cur_start is not None and rs_min - cur_start >= 3:
            intervals.append((cur_start, rs_min - 1))
        return intervals

    def build_wave2_squares_and_memorial(self) -> None:
        """
        Wave 2: Square Jean-XXIII + Fontaine de la Vierge, Quai de l'Archevêché,
        Square de l'Île-de-France y Mémorial des Martyrs de la Déportation hundido.
        """
        w = "Wave2_Squares_y_Memorial"

        # 1. Square Jean-XXIII (detrás de Notre-Dame, X>=246)
        for x, z in self.jean_cells:
            if not can_edit(x, z):
                continue
            is_edge = any((x + dx, z + dz) not in self.jean_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            on_axis = abs(z - FONTAINE_Z) <= 3 or (278 <= x <= 286) or (345 <= x <= 355)
            d_font = math.hypot(x - FONTAINE_X, z - FONTAINE_Z)
            if is_edge:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                # Reja de hierro forjado con puertas abiertas Norte/Sur/Este
                is_gate = (abs(z - 10) <= 4) or (295 <= x <= 303) or (350 <= x <= 356)
                if not is_gate and x > 248:
                    self.set_block(w, x, 64, z, "minecraft:iron_bars" if (x + z) % 4 else "minecraft:deepslate_brick_wall")
                else:
                    self.set_block(w, x, 64, z, "minecraft:air")
            elif on_axis or d_font <= 9.5:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:gravel" if (x + z) % 2 else "minecraft:smooth_sandstone")
            else:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:grass_block")
                if (x * 13 + z * 5) % 17 == 0:
                    self.set_block(w, x, 64, z, ("minecraft:pink_tulip", "minecraft:poppy", "minecraft:cornflower", "minecraft:oxeye_daisy")[(x + z) % 4])

        # Fontaine de la Vierge neogótica (282, 64..76, 10)
        fx, fz = FONTAINE_X, FONTAINE_Z
        for dx in range(-4, 5):
            for dz in range(-4, 5):
                r = math.hypot(dx, dz)
                if 2.6 <= r <= 4.3:
                    self.set_block(w, fx + dx, 64, fz + dz, "minecraft:cut_sandstone")
                elif r < 2.6:
                    self.set_block(w, fx + dx, 64, fz + dz, "minecraft:water")
                if abs(dx) <= 1 and abs(dz) <= 1:
                    for y in range(64, 70):
                        self.set_block(w, fx + dx, y, fz + dz, "minecraft:chiseled_sandstone" if (dx, dz) != (0, 0) else "minecraft:smooth_sandstone")
        for y in range(70, 76):
            self.set_block(w, fx, y, fz, "minecraft:gold_block" if y >= 74 else "minecraft:cut_sandstone")
        for dx, dz in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            self.set_block(w, fx + dx, 71, fz + dz, "minecraft:sandstone_wall")

        # 2. Quai de l'Archevêché (X=395..412, conectando Pont de l'Archevêché al Norte con Pont Saint-Louis)
        for x, z in self.cite_cells:
            if not can_edit(x, z):
                continue
            if 392 <= x <= 415 and -55 <= z <= 112:
                if not any((x + dx, z + dz) not in self.cite_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if x <= 396 or x >= 411 else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone"))
            # Square de l'Île-de-France (césped y gravilla sin pisar Mémorial)
            elif (x, z) in self.idf_cells and (x, z) not in self.memorial_cells:
                on_path = abs(z - 80) <= 3 or (425 <= x <= 432 and 15 <= z <= 95)
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:gravel" if on_path else "minecraft:grass_block")
                if not on_path and (x * 7 + z * 11) % 21 == 0:
                    self.set_block(w, x, 64, z, ("minecraft:dandelion", "minecraft:pink_tulip", "minecraft:azure_bluet")[(x + z) % 3])

        # 3. Mémorial des Martyrs de la Déportation (patio hundido Y=56 walkable, mirador proa Y=56 en (506,90))
        mem_basin = {
            (x, z)
            for (x, z) in self.cite_cells
            if x >= 474 and all((x + dx, z + dz) in self.cite_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1), (2, 0), (0, 2), (0, -2)))
        }
        mem_full = self.memorial_cells | mem_basin
        self.memorial_cells = mem_full
        for x, z in mem_full:
            if not can_edit(x, z):
                continue
            if (x, z) in mem_basin:
                for y in range(57, 66):
                    self.set_block(w, x, y, z, "minecraft:air")
                self.set_block(w, x, 56, z, "minecraft:quartz_bricks" if (x + z) % 3 else "minecraft:smooth_sandstone")
                # Cripta luminosa y obelisco de basalto
                if x == 477 and 82 <= z <= 86:
                    self.set_block(w, x, 58, z, "minecraft:sea_lantern")
                    self.set_block(w, x + 1, 58, z, "minecraft:iron_bars")
                if 489 <= x <= 491 and 82 <= z <= 84:
                    for y in range(57, 62):
                        self.set_block(w, x, y, z, "minecraft:polished_basalt")
            else:
                for y in range(55, 65):
                    self.set_block(w, x, y, z, "minecraft:quartz_bricks" if y >= 61 else "minecraft:smooth_sandstone")

        # Escalinata 1:1 abierta desde Square de l'Île-de-France (X=466, Y=64) al patio del Mémorial (X=474, Y=57)
        for step in range(8):
            sx = 466 + step
            top_y = 63 - step
            for z in range(79, 86):
                on_rail = z in (79, 85)
                for y in range(56, top_y + 1):
                    self.set_block(w, sx, y, z, "minecraft:quartz_bricks" if y == top_y else "minecraft:smooth_sandstone")
                if on_rail:
                    self.set_block(w, sx, top_y + 1, z, "minecraft:sandstone_wall")
                for y in range(top_y + (2 if on_rail else 1), 66):
                    self.set_block(w, sx, y, z, "minecraft:air")
        # Apertura limpia del umbral oeste (X=474..476) y mirador en proa (X=503..508, Z=87..94)
        for x in range(474, 477):
            for z in range(80, 85):
                self.set_block(w, x, 56, z, "minecraft:quartz_bricks")
                for y in range(57, 66):
                    self.set_block(w, x, y, z, "minecraft:air")
        for x in range(503, 510):
            for z in range(87, 95):
                if (x, z) in self.cite_cells:
                    is_prow_rim = not all((x + dx, z + dz) in self.cite_cells for dx, dz in ((1, 0), (0, 1), (0, -1)))
                    self.set_block(w, x, 56, z, "minecraft:quartz_bricks")
                    self.set_block(w, x, 57, z, "minecraft:iron_bars" if is_prow_rim else "minecraft:air")
                    for y in range(58, 66):
                        self.set_block(w, x, y, z, "minecraft:air")

        # Pavimentar Île Saint-Louis Oeste + acceso desde Pont Saint-Louis
        for x, z in self.isl_cells:
            if not can_edit(x, z) or (x, z) in self.bridge_cells:
                continue
            if not any((x + dx, z + dz) not in self.isl_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")

    def build_wave3_ign_buildings_and_vegetation(self) -> dict[str, Any]:
        """Wave 3: Edificios reales IGN en Quai aux Fleurs Este e Île Saint-Louis Oeste + árboles/farolas Open Data."""
        w = "Wave3_Edificios_IGN_Este_y_Vegetacion"
        ign = json.loads((DATA_DIR / "ign_bdtopo_cite_east_tip.geojson").read_text(encoding="utf-8"))
        feats = ign.get("features") or []

        bldg_count = 0
        for f_idx, feat in enumerate(feats):
            props = feat.get("properties") or {}
            nature = str(props.get("nature") or "")
            if f_idx in (218, 254) or nature == "Eglise":
                continue  # No tocar Notre-Dame ni el Mémorial ya modelado en Wave 2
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
                x0, x1 = max(286, int(math.floor(min(xs)))), min(F7C_XMAX, int(math.ceil(max(xs))))
                z0, z1 = max(F7C_ZMIN, int(math.floor(min(zs)))), min(F7C_ZMAX, int(math.ceil(max(zs))))
                if x1 <= x0 or z1 <= z0:
                    continue

                cells: set[tuple[int, int]] = set()
                for x in range(x0, x1 + 1):
                    for z in range(z0, z1 + 1):
                        if not can_edit(x, z):
                            continue
                        if (x, z) in self.jean_cells or (x, z) in self.idf_cells or (x, z) in self.memorial_cells or (x, z) in self.bridge_cells:
                            continue
                        # Mantener libre Quai aux Fleurs (borde norte Cité) y Rue Chanoinesse / Rue des Chantres
                        if any((x + dx, z + dz) not in self.cite_cells and (x + dx, z + dz) not in self.isl_cells and z <= self.rs_map[x] for dx in (-5, 5) for dz in (-5, 5)):
                            if (x, z) in self.cite_cells or (x, z) in self.isl_cells:
                                continue
                        if not point_in_ring(x + 0.5, z + 0.5, outer):
                            continue
                        if any(point_in_ring(x + 0.5, z + 0.5, hole) for hole in holes):
                            continue
                        cells.add((x, z))

                if len(cells) < 30:
                    continue
                bldg_count += 1
                self.building_footprint |= cells

                h_m = h_raw if h_raw >= 6.0 else 18.0
                eave_y = min(98, max(76, int(round(64 + h_m * 1.40))))
                ridge_y = min(108, eave_y + 7)
                wall_blk = ("minecraft:smooth_sandstone", "minecraft:end_stone_bricks", "minecraft:cut_sandstone")[f_idx % 3]
                roof_blk = ("minecraft:deepslate_tiles", "minecraft:gray_terracotta", "minecraft:deepslate_brick_slab")[f_idx % 3]

                for x, z in cells:
                    d = 5
                    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        if (x + dx, z + dz) not in cells:
                            d = 0
                            break
                    if d > 0 and any((x + dx, z + dz) not in cells for dx in (-2, 2) for dz in (-2, 2)):
                        d = 1
                    self.set_block(w, x, min(ridge_y, eave_y + min(d, 5)), z, roof_blk)
                    if d != 0:
                        continue
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                    is_ns = (x, z + 1) not in cells or (x, z - 1) not in cells
                    win_col = ((x if is_ns else z) % 4 in (1, 2))
                    for y in range(64, eave_y + 1):
                        ry = y - 64
                        if y == eave_y or ry in (6, 12, 24):
                            self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                        elif ry <= 5:
                            self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if (win_col and 1 <= ry <= 4) else "minecraft:cut_sandstone")
                        else:
                            fy = (ry - 7) % 6
                            self.set_block(w, x, y, z, "minecraft:cyan_stained_glass" if (win_col and 1 <= fy <= 4) else wall_blk)

        # Pavimentar restos de tierra firme de Île de la Cité Este (sin pisar edificios ni squares)
        top_occupied = {(k[0], k[2]) for k in self.voxels if k[1] == Y_PARVIS_TOP}
        for x, z in self.cite_cells:
            if not can_edit(x, z) or (x, z) in self.building_footprint or (x, z) in self.memorial_cells or (x, z) in self.bridge_cells:
                continue
            if (x, z) not in top_occupied:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")

        # Árboles (paris_trees_cite_east.json) y Farolas (paris_lights_cite_east.json)
        trees_data = json.loads((DATA_DIR / "paris_trees_cite_east.json").read_text(encoding="utf-8")).get("results") or []
        lights_data = json.loads((DATA_DIR / "paris_lights_cite_east.json").read_text(encoding="utf-8")).get("results") or []

        placed_trees: list[tuple[int, int]] = []
        for rec in trees_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            tx, tz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not can_edit(tx, tz) or (tx, tz) in self.building_footprint or (tx, tz) in self.memorial_cells or (tx, tz) in self.bridge_cells:
                continue
            on_land = ((tx, tz) in self.cite_cells) or ((tx, tz) in self.isl_cells) or (tz > self.rs_map[tx] + 2)
            if not on_land or math.hypot(tx - FONTAINE_X, tz - FONTAINE_Z) <= 10.0:
                continue
            if any(math.hypot(tx - ox, tz - oz) < 11.0 for ox, oz in placed_trees):
                continue
            placed_trees.append((tx, tz))
            self.set_block(w, tx, Y_PARVIS_TOP, tz, "minecraft:grass_block")
            for y in range(64, 70):
                self.set_block(w, tx, y, tz, "minecraft:oak_log")
            leaf_blk = "minecraft:flowering_azalea_leaves" if (tx, tz) in self.jean_cells else "minecraft:birch_leaves"
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    for dy in range(0, 3):
                        if dx * dx + dz * dz + dy * dy <= 5 and not (dx == 0 and dz == 0 and dy == 0):
                            self.set_block(w, tx + dx, 70 + dy, tz + dz, leaf_blk)

        placed_lights: list[tuple[int, int]] = []
        for rec in lights_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not can_edit(lx, lz) or (lx, lz) in self.building_footprint or (lx, lz) in self.memorial_cells or (lx, lz) in self.bridge_cells:
                continue
            on_land = ((lx, lz) in self.cite_cells) or ((lx, lz) in self.isl_cells) or (lz > self.rs_map[lx] + 2)
            if not on_land or any(math.hypot(lx - ox, lz - oz) < 17.0 for ox, oz in placed_lights):
                continue
            placed_lights.append((lx, lz))
            self.set_block(w, lx, 64, lz, "minecraft:deepslate_brick_wall")
            self.set_block(w, lx, 65, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 66, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 67, lz, "minecraft:sea_lantern")
            self.set_block(w, lx, 68, lz, "minecraft:deepslate_brick_wall")

        return {"buildings": bldg_count, "trees": len(placed_trees), "lights": len(placed_lights), "total_voxels": len(self.voxels)}

    def build_all(self) -> dict[str, Any]:
        self.build_wave1_rivers_quays_and_bridges()
        self.build_wave2_squares_and_memorial()
        return self.build_wave3_ign_buildings_and_vegetation()

    def _is_walkable_at(self, x: int, feet_y: int, z: int) -> bool:
        if self.get_block(x, feet_y - 1, z) in NON_SOLID:
            return False
        if self.get_block(x, feet_y, z) != "minecraft:air" or self.get_block(x, feet_y + 1, z) != "minecraft:air":
            return False
        return True

    def verify_bfs_3d(self) -> tuple[bool, dict[str, Any]]:
        """BFS 3D peatonal desde Square Jean-XXIII junto al ábside (250, 64, -15) hasta el Mémorial (506, 57, 90) e Île Saint-Louis."""
        start = next(
            ((252, 64, sz) for sz in range(-18, 25) if self._is_walkable_at(252, 64, sz)),
            (252, 64, 10),
        )
        raw_targets = {
            "Square_Jean_XXIII_Fontaine": (275, 64, 10),
            "Square_Ile_de_France_Centro": (438, 64, 35),
            "Memorial_Deportation_Proa": (506, 57, 90),
            "Pont_de_l_Archeveche_Centro": (406, 65, 160),
            "Pont_Saint_Louis_Centro": (442, 66, -85),
            "Quai_aux_Fleurs_Este": (335, 64, -142),
            "Ile_Saint_Louis_Punta": (495, 64, -110),
            "Quai_de_la_Tournelle_Sur": (408, 64, 217),
        }

        targets: dict[str, tuple[int, int, int]] = {}
        for nm, (tx, ty_g, tz) in raw_targets.items():
            chosen = None
            for r in range(0, 6):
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
                if not (F7C_XMIN <= nx <= F7C_XMAX and F7C_ZMIN <= nz <= F7C_ZMAX):
                    continue
                for ny in (y, y - 1, y + 1):
                    if not (55 <= ny <= 68):
                        continue
                    nxt = (nx, ny, nz)
                    if nxt in visited:
                        continue
                    if self._is_walkable_at(nx, ny, nz):
                        visited.add(nxt)
                        q.append((nxt, dist + 1))

        return len(found) == len(targets), {
            "start": start,
            "targets": {nm: {"pos": pos, "reachable": nm in found, "steps": found.get(nm)} for nm, pos in targets.items()},
        }

    def generate_preview_png(self, bfs: dict[str, Any], counts: dict[str, Any]) -> Path:
        w_img, h_img = 1600, 1280
        img = Image.new("RGB", (w_img, h_img), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 16)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 12)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        pw = F7C_XMAX - F7C_XMIN + 1
        ph = F7C_ZMAX - F7C_ZMIN + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (34, 42, 36)
        for x, z in self.water_cells:
            top[z - F7C_ZMIN, x - F7C_XMIN] = (36, 98, 166)
        top_ys: dict[tuple[int, int], tuple[int, str]] = {}
        for (x, y, z), blk in self.voxels.items():
            if blk == "minecraft:air":
                continue
            prev = top_ys.get((x, z))
            if prev is None or y > prev[0]:
                top_ys[(x, z)] = (y, blk)
        for (x, z), (y, blk) in top_ys.items():
            shade = min(1.2, 0.72 + max(0, y - 54) * 0.006)
            c = BLOCK_RGB.get(blk, (185, 185, 185))
            top[z - F7C_ZMIN, x - F7C_XMIN] = tuple(min(255, int(v * shade)) for v in c)

        sc = 2.4
        top_im = Image.fromarray(top).resize((int(pw * sc), int(ph * sc)), Image.Resampling.NEAREST)
        img.paste(top_im, (40, 96))
        draw.rectangle([38, 94, 40 + top_im.width + 2, 96 + top_im.height + 2], outline=(102, 224, 255), width=2)
        for nm, info in bfs["targets"].items():
            tx, _, tz = info["pos"]
            cx_d = int(40 + (tx - F7C_XMIN) * sc)
            cy_d = int(96 + (tz - F7C_ZMIN) * sc)
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 7, cy_d - 7), nm, fill=(245, 250, 255), font=f_sm)

        # Alzado Este de Pont de l'Archevêché (3 arcos, Z=108..214, Y=46..72)
        rz0, rz1, ry0, ry1 = 108, 214, 46, 72
        pa_arr = np.zeros((ry1 - ry0 + 1, rz1 - rz0 + 1, 3), dtype=np.uint8)
        pa_arr[:, :] = (18, 26, 38)
        for z in range(rz0, rz1 + 1):
            for y in range(ry0, ry1 + 1):
                for x in range(398, 415):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        pa_arr[ry1 - y, z - rz0] = BLOCK_RGB.get(blk, (200, 185, 145))
                        break
        pa_im = Image.fromarray(pa_arr).resize(((rz1 - rz0 + 1) * 6, (ry1 - ry0 + 1) * 8), Image.Resampling.NEAREST)
        rx = 40 + top_im.width + 32
        img.paste(pa_im, (rx, 140))
        draw.rectangle([rx - 2, 138, rx + pa_im.width + 2, 140 + pa_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((rx, 114), "Alzado Oeste Pont de l'Archevêché (3 arcos)", fill=(245, 210, 120), font=f_sm)

        draw.text((40, 18), "PARIS MONUMENTAL (1.5:1) — FASE 7C: PUNTA ESTE (JEAN-XXIII, MÉMORIAL, PONT ARCHEVÊCHÉ & PONT SAINT-LOUIS)", fill=(248, 232, 182), font=f_hdr)
        draw.text((40, 48), f"Edificios IGN: {counts['buildings']} | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}", fill=(135, 220, 250), font=f_sub)
        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase7CCiteEastBuilder, batch_size: int = 16384, wave_delay: float = 0.15) -> int:
    mc_bridge.request_json("/mcp/health")
    total_sent = 0
    strip_w = 80
    for sx0 in range(F7C_XMIN, F7C_XMAX + 1, strip_w):
        sx1 = min(F7C_XMAX, sx0 + strip_w - 1)
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} {F7C_ZMIN} {sx1} {F7C_ZMAX}"})
        time.sleep(0.55)

        for x0, y0, z0, x1, y1, z1, blk in (fb for fb in builder.fill_boxes if sx0 <= fb[0] <= sx1):
            dy = abs(y1 - y0) + 1
            dz = abs(z1 - z0) + 1
            max_dx = max(1, 20000 // max(1, dy * dz))
            for fx0 in range(x0, x1 + 1, max_dx):
                fx1 = min(x1, fx0 + max_dx - 1)
                mc_bridge.request_json("/mcp/command", {"command": f"fill {fx0} {y0} {z0} {fx1} {y1} {z1} {blk}"})
                total_sent += (fx1 - fx0 + 1) * dy * dz

        for wname in (
            "Wave1_Confluencia_Este_y_Puentes",
            "Wave2_Squares_y_Memorial",
            "Wave3_Edificios_IGN_Este_y_Vegetacion",
        ):
            items = sorted(((pos, blk) for pos, blk in builder.waves.get(wname, {}).items() if sx0 <= pos[0] <= sx1), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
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
        raise RuntimeError(f"Fallo /mcp/save al final de Fase 7C: {save_res}")
    print(f"=== FASE 7C COMPLETADA EN VIVO: {total_sent:,} bloques (incl. cauce fill) + /mcp/save FLUSH OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 7C: Punta Este e Île Saint-Louis Oeste.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true")
    grp.add_argument("--live", action="store_true")
    args = parser.parse_args()

    builder = Phase7CCiteEastBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)
    print("=" * 80)
    print(f"FASE 7C OFFLINE VALIDADA | Edificios IGN: {counts['buildings']} | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:30s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)
    if not all_ok:
        raise RuntimeError("Fallo BFS 3D en Fase 7C.")
    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
