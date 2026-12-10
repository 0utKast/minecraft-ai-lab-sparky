#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 9B: Jardin des Tuileries, Grand Bassin Rond & Octogonal,
Terrasse des Feuillants, Terrasse du Bord-de-l'Eau, Musée de l'Orangerie, Jeu de Paume,
Place des Pyramides (Jeanne d'Arc), Pont Royal, Passerelle Senghor y Rue de Rivoli (Arcades).

Empalmes y protecciones:
  - Este: empalma exacto en `X = -2335` con Fase 9A (Jardin du Carrousel y Rivoli).
  - Sur: excava el canal del Sena al Sur de `Port des Tuileries` con cajas `/fill`.
  - Oeste: empalma exacto en `X = -3415` con Fase 9C (Place de la Concorde).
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
from build_phase9a_louvre_pyramide import BLOCK_RGB as _P9A_RGB, VALID_BLOCKS as _P9A_VALID  # noqa: E402
from paris_coords import Y_PARVIS_TOP, Y_SEINE_BED, Y_SEINE_WATER, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VALID_BLOCKS = _P9A_VALID
BLOCK_RGB = _P9A_RGB
PREVIEW_PATH = PARIS_DIR / "phase9b_tuileries_preview.png"

F9B_XMIN, F9B_XMAX = -3415, -2336
F9B_ZMIN, F9B_ZMAX = -960, -230

P9B_NORTH_BANK = [
    (-3420.0, -292.5),
    (-3314.1, -289.5),
    (-3046.9, -277.0),
    (-2692.5, -267.0),
    (-2375.5, -255.1),
    (-2330.0, -253.0),
]

ORANGERIE_IDX = 34
JEU_PAUME_IDX = 249
JEANNE_ARC_POS = (-2386, -832)
BASSIN_ROND_C = (-2606, -548)
BASSIN_OCTO_C = (-3236, -563)

HERO_SKIP_IDXS = {ORANGERIE_IDX, JEU_PAUME_IDX}

STREET_SPECS_9B: dict[str, tuple[float, float]] = {
    "Rue de Rivoli": (8.5, 13.0),
    "Quai des Tuileries": (7.5, 11.5),
    "Quai Aimé Césaire": (7.5, 11.5),
    "Rue de Castiglione": (6.0, 9.5),
    "Rue des Pyramides": (5.2, 8.2),
    "Place des Pyramides": (8.0, 12.0),
    "Rue Saint-Roch": (3.8, 6.0),
    "Rue d'Alger": (3.6, 5.8),
    "Rue du 29 Juillet": (3.6, 5.8),
    "Rue Rouget de Lisle": (3.6, 5.8),
    "Rue Cambon": (4.0, 6.4),
    "Rue de Mondovi": (3.4, 5.4),
    "Avenue du Général Lemonnier": (6.5, 10.0),
}


def _rasterize_seg(
    ax: float,
    az: float,
    bx: float,
    bz: float,
    r_road: float,
    r_walk: float,
    road_cells: set[tuple[int, int]],
    walk_cells: set[tuple[int, int]],
    rivoli_cells: set[tuple[int, int]] | None = None,
) -> None:
    x0 = max(F9B_XMIN, int(math.floor(min(ax, bx) - r_walk - 1)))
    x1 = min(F9B_XMAX, int(math.ceil(max(ax, bx) + r_walk + 1)))
    z0 = max(F9B_ZMIN, int(math.floor(min(az, bz) - r_walk - 1)))
    z1 = min(F9B_ZMAX, int(math.ceil(max(az, bz) + r_walk + 1)))
    vx, vz = bx - ax, bz - az
    seg_len2 = vx * vx + vz * vz
    rr2 = r_road * r_road
    rw2 = r_walk * r_walk
    for x in range(x0, x1 + 1):
        px = x + 0.5
        for z in range(z0, z1 + 1):
            pz = z + 0.5
            if seg_len2 < 1e-6:
                d2 = (px - ax) ** 2 + (pz - az) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * vx + (pz - az) * vz) / seg_len2))
                d2 = (px - (ax + t * vx)) ** 2 + (pz - (az + t * vz)) ** 2
            if d2 <= rr2:
                road_cells.add((x, z))
                if rivoli_cells is not None:
                    rivoli_cells.add((x, z))
            elif d2 <= rw2:
                walk_cells.add((x, z))
                if rivoli_cells is not None:
                    rivoli_cells.add((x, z))


class Phase9BTuileriesBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.rn_map: dict[int, int] = {
            x: int(round(interp_z(x, P9B_NORTH_BANK)))
            for x in range(F9B_XMIN - 5, F9B_XMAX + 6)
        }
        self.road_cells: set[tuple[int, int]] = set()
        self.walk_cells: set[tuple[int, int]] = set()
        self.rivoli_cells: set[tuple[int, int]] = set()
        self.garden_cells: set[tuple[int, int]] = set()
        self.terrace_north_cells: set[tuple[int, int]] = set()
        self.terrace_south_cells: set[tuple[int, int]] = set()
        self.bridge_cells: set[tuple[int, int]] = set()
        self.basin_cells: set[tuple[int, int]] = set()
        self.building_footprint: set[tuple[int, int]] = set()
        self.ign_features: list[dict[str, Any]] = json.loads(
            (DATA_DIR / "ign_bdtopo_phase9b_tuileries.geojson").read_text(encoding="utf-8")
        ).get("features") or []
        self._precompute_zones()

    def _precompute_zones(self) -> None:
        osm = json.loads((DATA_DIR / "osm_phase9b_tuileries.json").read_text(encoding="utf-8"))
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}

        for el in osm["elements"]:
            if el.get("type") != "way":
                continue
            tags = el.get("tags") or {}
            if not tags.get("highway"):
                continue
            nm = tags.get("name", "")
            spec = STREET_SPECS_9B.get(nm)
            if spec is None:
                continue
            pts = [latlon_to_mc(*nodes[nid]) for nid in el.get("nodes", []) if nid in nodes]
            if len(pts) < 2:
                continue
            r_road, r_walk = spec
            target_riv = self.rivoli_cells if nm == "Rue de Rivoli" else None
            for a, b in zip(pts[:-1], pts[1:]):
                if max(a[0], b[0]) < F9B_XMIN - 20 or min(a[0], b[0]) > F9B_XMAX + 20:
                    continue
                if max(a[1], b[1]) < F9B_ZMIN - 20 or min(a[1], b[1]) > F9B_ZMAX + 20:
                    continue
                _rasterize_seg(a[0], a[1], b[0], b[1], r_road, r_walk, self.road_cells, self.walk_cells, target_riv)

        # Paseo continuo Quai des Tuileries / Quai Aimé Césaire al Norte del río
        for x in range(F9B_XMIN, F9B_XMAX + 1):
            rn = self.rn_map[x]
            for dz in range(1, 22):
                z = rn - dz
                if F9B_ZMIN <= z <= F9B_ZMAX:
                    if 5 <= dz <= 15:
                        self.road_cells.add((x, z))
                    else:
                        self.walk_cells.add((x, z))

        # Dominio continuo del Jardin des Tuileries (`X = -3415 .. -2400`, `Z = -796 .. -310`)
        for x in range(F9B_XMIN, -2396):
            rn = self.rn_map[x]
            for z in range(-795, rn - 24):
                self.garden_cells.add((x, z))
                if -795 <= z <= -735:
                    self.terrace_north_cells.add((x, z))
                elif z >= -408:
                    self.terrace_south_cells.add((x, z))

        self.walk_cells -= self.road_cells

    def _ign_cells(self, f_idx: int) -> set[tuple[int, int]]:
        feat = self.ign_features[f_idx]
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or []
        polys = [coords] if geom.get("type") == "Polygon" else (coords if geom.get("type") == "MultiPolygon" else [])
        cells: set[tuple[int, int]] = set()
        for poly in polys:
            if not poly or len(poly[0]) < 3:
                continue
            outer = [latlon_to_mc(c[1], c[0]) for c in poly[0] if len(c) >= 2]
            holes = [[latlon_to_mc(c[1], c[0]) for c in r if len(c) >= 2] for r in poly[1:] if len(r) >= 3]
            xs, zs = [p[0] for p in outer], [p[1] for p in outer]
            x0, x1 = max(F9B_XMIN, int(math.floor(min(xs)))), min(F9B_XMAX, int(math.ceil(max(xs))))
            z0, z1 = max(F9B_ZMIN, int(math.floor(min(zs)))), min(F9B_ZMAX, int(math.ceil(max(zs))))
            for x in range(x0, x1 + 1):
                for z in range(z0, z1 + 1):
                    if z >= self.rn_map[x] - 2:
                        continue
                    if not point_in_ring(x + 0.5, z + 0.5, outer):
                        continue
                    if any(point_in_ring(x + 0.5, z + 0.5, hole) for hole in holes):
                        continue
                    cells.add((x, z))
        return cells

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque invalido: {block}")
        if not (F9B_XMIN <= x <= F9B_XMAX and F9B_ZMIN <= z <= F9B_ZMAX and 45 <= y <= 130):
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
        if z >= self.rn_map.get(x, -280) and (x, z) not in self.bridge_cells:
            if y <= Y_SEINE_BED:
                return "minecraft:gravel"
            if y <= Y_SEINE_WATER:
                return "minecraft:water"
            return "minecraft:air"
        if (x, z) in self.terrace_north_cells or (x, z) in self.terrace_south_cells:
            if y <= 66:
                return "minecraft:smooth_sandstone"
            return "minecraft:air"
        if y <= Y_PARVIS_TOP:
            return "minecraft:gravel" if (y == Y_PARVIS_TOP and (x, z) in self.garden_cells) else ("minecraft:cobblestone" if y == Y_PARVIS_TOP else "minecraft:stone")
        return "minecraft:air"

    def build_wave1_seine_rivoli_and_tuileries_axes(self) -> None:
        """Excava el Sena, pavimenta con /fill la base arenosa de las Tullerías y Rue de Rivoli, y construye Pont Royal y Passerelle Senghor."""
        w = "Wave1_Sena_Rivoli_y_Trazado_Tuileries"

        covered_river: set[tuple[int, int]] = set()
        riv_fill_xs: set[tuple[int, int]] = set()
        for s80 in range(F9B_XMIN, F9B_XMAX + 1, 80):
            s80_end = min(F9B_XMAX, s80 + 79)
            for sx0 in range(s80, s80_end + 1, 10):
                sx1 = min(s80_end, sx0 + 9)
                rn_max = max(self.rn_map[x] for x in range(sx0, sx1 + 1))
                rn_min = min(self.rn_map[x] for x in range(sx0, sx1 + 1))
                if rn_max + 1 <= F9B_ZMAX:
                    self.fill_boxes.append((sx0, 53, rn_max + 1, sx1, 63, F9B_ZMAX, "minecraft:air"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED + 1, rn_max + 1, sx1, Y_SEINE_WATER, F9B_ZMAX, "minecraft:water"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED, rn_max + 1, sx1, Y_SEINE_BED, F9B_ZMAX, "minecraft:gravel"))
                    for rx in range(sx0, sx1 + 1):
                        for rz in range(rn_max + 1, F9B_ZMAX + 1):
                            covered_river.add((rx, rz))

                # Base arena Tuileries (`Y_PARVIS_TOP`, `Z=-795 .. rn_min - 24`) + Calzada Rivoli (`-832..-804`) en /fill
                if sx1 <= -2400:
                    self.fill_boxes.append((sx0, Y_PARVIS_TOP, -795, sx1, Y_PARVIS_TOP, rn_min - 24, "minecraft:gravel"))
                self.fill_boxes.append((sx0, Y_PARVIS_TOP, -834, sx1, Y_PARVIS_TOP, -804, "minecraft:andesite"))
                for rx in range(sx0, sx1 + 1):
                    for rz in range(-834, -803):
                        if (rx, rz) in self.road_cells:
                            riv_fill_xs.add((rx, rz))

                for x in range(sx0, sx1 + 1):
                    rn = self.rn_map[x]
                    for y in range(53, Y_PARVIS_TOP + 1):
                        self.set_block(w, x, y, rn, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                    self.set_block(w, x, 64, rn, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")
                    for z in range(rn + 1, F9B_ZMAX + 1):
                        if (x, z) in covered_river:
                            continue
                        for y in range(53, 64):
                            self.set_block(w, x, y, z, "minecraft:air")
                        for y in range(Y_SEINE_BED + 1, Y_SEINE_WATER + 1):
                            self.set_block(w, x, y, z, "minecraft:water")
                        self.set_block(w, x, Y_SEINE_BED, z, "minecraft:gravel")

        # Pont Royal (X ~ -2355, Z=-256..-230) y Passerelle Senghor (X ~ -2992, Z=-275..-230)
        for z in range(-258, F9B_ZMAX + 1):
            cx = -2355.0 + (z + 258.0) * 0.05
            for x in range(int(cx - 7), int(cx + 8)):
                if abs(x - cx) > 6.5:
                    continue
                self.bridge_cells.add((x, z))
                is_edge = abs(x - cx) >= 5.2
                self.set_block(w, x, 63 if z <= -250 else 64, z, "minecraft:smooth_sandstone" if is_edge else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone"))
                self.set_block(w, x, 64 if z <= -250 else 65, z, "minecraft:sandstone_wall" if is_edge else "minecraft:air")
                if z >= -248 and (z % 20 in (0, 1) or is_edge):
                    for y in range(Y_SEINE_WATER, 64):
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone")

        for z in range(-278, F9B_ZMAX + 1):
            for x in range(-2996, -2987):
                self.bridge_cells.add((x, z))
                is_edge = x in (-2996, -2988)
                self.set_block(w, x, 63 if z <= -270 else 65, z, "minecraft:polished_basalt" if is_edge else "minecraft:spruce_planks")
                self.set_block(w, x, 64 if z <= -270 else 66, z, "minecraft:iron_bars" if is_edge else "minecraft:air")

        # Calles exteriores + Quai des Tuileries
        for x, z in self.road_cells:
            if z < -875 or z >= self.rn_map[x]:
                continue
            is_center = ((x, z) in self.rivoli_cells) and ((x + z) % 7 == 0)
            if is_center:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_andesite")
            elif (x, z) not in riv_fill_xs:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")

        for x, z in self.walk_cells:
            if z < -875 or z >= self.rn_map[x] or (x, z) in self.garden_cells:
                continue
            is_curb = any((x + dx, z + dz) in self.road_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:cut_sandstone" if is_curb else ("minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:end_stone_bricks"))

        # Borde de piedra de la Grande Allée Centrale (`Z=-568..-542`) en las Tullerías (centro graba `/fill`)
        for x in range(F9B_XMIN, -2400):
            for zb in (-568, -542):
                self.set_block(w, x, Y_PARVIS_TOP, zb, "minecraft:smooth_sandstone")

    def build_wave2_tuileries_bassins_terraces_and_museums(self) -> None:
        """
        Wave 2: Grand Bassin Rond, Grand Bassin Octogonal, Viviers, Grand Couvert arbolado,
        Terrasse des Feuillants / Bord-de-l'Eau elevadas (`Y=66`) con rampas/escaleras 1:1,
        Musée de l'Orangerie, Jeu de Paume y Estatua de Jeanne d'Arc.
        """
        w = "Wave2_Tuileries_Bassins_Terrazas_Orangerie_JeuDePaume"

        # 1. Estanques reales (`Grand Bassin Rond`, `Grand Bassin Octogonal`, `Vivier Nord`, `Vivier Sud`)
        for cx, cz, r_pool, is_oct in (
            (BASSIN_ROND_C[0], BASSIN_ROND_C[1], 28.0, False),
            (BASSIN_OCTO_C[0], BASSIN_OCTO_C[1], 45.0, True),
            (-2495, -641, 16.0, False),
            (-2499, -444, 16.0, False),
        ):
            r_int = int(math.ceil(r_pool)) + 2
            for dx in range(-r_int, r_int + 1):
                for dz in range(-r_int, r_int + 1):
                    x, z = cx + dx, cz + dz
                    dist = max(abs(dx), abs(dz), (abs(dx) + abs(dz)) * 0.7071) if is_oct else math.hypot(dx, dz)
                    if dist <= r_pool:
                        self.basin_cells.add((x, z))
                        if dist >= r_pool - 2.0:
                            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_quartz")
                            self.set_block(w, x, 64, z, "minecraft:smooth_quartz_slab")
                        else:
                            self.set_block(w, x, 62, z, "minecraft:polished_andesite")
                            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:water")
            # Fuente central con chorro de agua y piedra tallada
            for fdx in (-2, -1, 0, 1, 2):
                for fdz in (-2, -1, 0, 1, 2):
                    if fdx * fdx + fdz * fdz <= 4:
                        self.set_block(w, cx + fdx, 64, cz + fdz, "minecraft:chiseled_sandstone")
            for fy in range(65, 70):
                self.set_block(w, cx, fy, cz, "minecraft:water" if fy >= 67 else "minecraft:cut_sandstone")

        # 2. Grand Couvert y Parterres del Jardin des Tuileries (X=-3180..-2680 y -2560..-2420)
        # Parterres florales entre Carrousel (`-2400`) y Grand Couvert (`-2680`)
        for x in range(-2560, -2420):
            for z in range(-720, -415):
                if (x, z) in self.basin_cells or abs(z + 555) <= 20:
                    continue
                if 28 <= abs(z + 555) <= 135 and (abs(x + 2490) >= 8):
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:grass_block")
                    if x in (-2560, -2420) or abs(z + 555) in (28, 135):
                        self.set_block(w, x, 64, z, "minecraft:oak_leaves")
                    elif (x * 11 + z * 7) % 27 == 0:
                        self.set_block(w, x, 64, z, ("minecraft:poppy", "minecraft:cornflower", "minecraft:dandelion")[(x + z) % 3])

        # Arboledas simétricas del Grand Couvert (`-3170..-2675`, dejando Allée Centrale + Allée sous couvert abiertas)
        for z_grove0, z_grove1 in ((-725, -605), (-500, -415)):
            for x in range(-3168, -2675, 16):
                if abs(x + 2800) <= 14 or abs(x + 2980) <= 14:  # Calzadas transversales Allée Castiglione / Diane
                    continue
                for z in range(z_grove0, z_grove1, 16):
                    if abs(z + 651) <= 9 or abs(z + 454) <= 9:  # Pasillos abiertos bajo árboles
                        continue
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:grass_block")
                    for y in range(64, 71):
                        self.set_block(w, x, y, z, "minecraft:oak_log")
                    for dx in range(-2, 3):
                        for dz in range(-2, 3):
                            for dy in range(0, 3):
                                if dx * dx + dz * dz + dy * dy <= 6 and not (dx == 0 and dz == 0 and dy == 0):
                                    self.set_block(w, x + dx, 71 + dy, z + dz, "minecraft:oak_leaves" if (x + z) % 3 else "minecraft:birch_leaves")

        # 3. Terrazas elevadas (`Y=66`, `Terrasse des Feuillants` Norte & `Terrasse du Bord-de-l'Eau` Sur) con /fill + muros + escaleras 1:1
        for s80 in range(F9B_XMIN, F9B_XMAX + 1, 80):
            s80_end = min(F9B_XMAX, s80 + 79)
            for sx0 in range(s80, min(-2399, s80_end) + 1, 10):
                sx1 = min(-2400, min(s80_end, sx0 + 9))
                if sx1 < sx0:
                    continue
                self.fill_boxes.append((sx0, 64, -795, sx1, 66, -736, "minecraft:smooth_sandstone"))
                rn_min = min(self.rn_map[x] for x in range(sx0, sx1 + 1))
                if -408 <= rn_min - 25:
                    self.fill_boxes.append((sx0, 64, -408, sx1, 66, rn_min - 25, "minecraft:smooth_sandstone"))

        # Balaustradas de las terrazas + Escaleras 1:1 abiertas al jardín (`X=-2548..-2538`, `-2948..-2938`, `-3345..-3330`)
        stair_bands = [(-2548, -2538), (-2948, -2938), (-3345, -3330)]
        for x in range(F9B_XMIN, -2396):
            on_stair = any(x0 <= x <= x1 for x0, x1 in stair_bands)
            if not on_stair:
                self.set_block(w, x, 67, -736, "minecraft:sandstone_wall" if x % 5 else "minecraft:smooth_sandstone")
                self.set_block(w, x, 67, -408, "minecraft:sandstone_wall" if x % 5 else "minecraft:smooth_sandstone")
            else:
                # 3 escalones bajando desde Y=66 hacia Y=63 del jardín
                for step, sy in ((0, 66), (1, 65), (2, 64)):
                    self.set_block(w, x, sy, -736 + step, "minecraft:smooth_sandstone")
                    for ay in range(sy + 1, 69):
                        self.set_block(w, x, ay, -736 + step, "minecraft:air")
                    self.set_block(w, x, sy, -408 - step, "minecraft:smooth_sandstone")
                    for ay in range(sy + 1, 69):
                        self.set_block(w, x, ay, -408 - step, "minecraft:air")

        # 4. MUSÉE DE L'ORANGERIE (`IGN 34`, sobre Terrasse Sur Y=67) & JEU DE PAUME (`IGN 249`, sobre Terrasse Norte Y=67)
        for m_idx, name_tag in ((ORANGERIE_IDX, "Orangerie"), (JEU_PAUME_IDX, "JeuPaume")):
            cells = self._ign_cells(m_idx)
            if not cells:
                continue
            self.building_footprint |= cells
            cx_m = sum(c[0] for c in cells) / len(cells)
            cz_m = sum(c[1] for c in cells) / len(cells)
            base_y = 66
            eave_y = 80
            ridge_y = 86
            for x, z in cells:
                d = 0 if any((x + dx, z + dz) not in cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))) else (
                    1 if any((x + dx, z + dz) not in cells for dx in (-2, 2) for dz in (-2, 2)) else 3
                )
                roof_y = min(ridge_y, eave_y + min(d, 4) * 2)
                self.set_block(w, x, roof_y, z, "minecraft:deepslate_tiles" if (x + z) % 2 else "minecraft:deepslate_bricks")
                if d != 0:
                    continue
                self.set_block(w, x, base_y, z, "minecraft:smooth_sandstone")
                is_ns = (x, z + 1) not in cells or (x, z - 1) not in cells
                coord_h = x if is_ns else z
                win_col = (coord_h % 4 in (1, 2))
                is_portico = (abs(z - cz_m) <= 4.0 and x >= cx_m + 35) or (abs(x - cx_m) <= 4.0)
                for y in range(base_y + 1, eave_y + 1):
                    ry = y - base_y
                    if is_portico and ry <= 5:
                        self.set_block(w, x, y, z, "minecraft:air")
                    elif y == eave_y or ry in (6, 13):
                        self.set_block(w, x, y, z, "minecraft:chiseled_sandstone")
                    elif 1 <= ry <= 5 or 8 <= ry <= 12:
                        self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if win_col else "minecraft:smooth_sandstone")
                    else:
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone")

        # 5. Estatua Ecuestre Dorada de Jeanne d'Arc (`Place des Pyramides`, `(-2386, -832)`)
        jx, jz = JEANNE_ARC_POS
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                self.set_block(w, jx + dx, 64, jz + dz, "minecraft:cut_sandstone")
                if abs(dx) <= 1 and abs(dz) <= 1:
                    for y in range(65, 69):
                        self.set_block(w, jx + dx, y, jz + dz, "minecraft:smooth_sandstone")
        for y in range(69, 75):
            self.set_block(w, jx, y, jz, "minecraft:gold_block")

    def build_wave3_rivoli_arcades_and_trees(self) -> dict[str, Any]:
        """Extruye fachadas IGN al Norte de Rue de Rivoli (Arcades continuas) + árboles y farolas Open Data."""
        w = "Wave3_Rivoli_Arcades_Castiglione_y_Arboles"
        bldg_count = 0

        for f_idx, feat in enumerate(self.ign_features):
            if f_idx in HERO_SKIP_IDXS:
                continue
            props = feat.get("properties") or {}
            h_raw = float(props.get("hauteur") or 0.0)
            if 0.1 < h_raw < 4.5:
                continue
            cells = self._ign_cells(f_idx)
            # Mantener foco urbano Rivoli / Castiglione / Pyramides (`Z >= -872`) para quedar <= 650k vóxeles
            cells = {
                (x, z)
                for (x, z) in cells
                if z >= -872
                and (x, z) not in self.road_cells
                and (x, z) not in self.garden_cells
                and (x, z) not in self.building_footprint
            }
            if len(cells) < 28:
                continue

            bldg_count += 1
            self.building_footprint |= cells
            h_m = h_raw if h_raw >= 6.0 else 20.5
            eave_y = min(94, max(80, int(round(64 + h_m * 1.15))))
            ridge_y = min(104, eave_y + 7)
            wall_blk = ("minecraft:smooth_sandstone", "minecraft:end_stone_bricks", "minecraft:cut_sandstone")[f_idx % 3]
            roof_blk = ("minecraft:deepslate_tiles", "minecraft:gray_terracotta", "minecraft:deepslate_brick_slab")[f_idx % 3]

            north_rivoli = any((cx, cz + dz) in self.rivoli_cells for (cx, cz) in cells for dz in (1, 2, 3)) and min(c[1] for c in cells) < -828

            for x, z in cells:
                d = 5
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    if (x + dx, z + dz) not in cells:
                        d = 0
                        break
                if d > 0 and any((x + dx, z + dz) not in cells for dx in (-2, 2) for dz in (-2, 2)):
                    d = 1
                self.set_block(w, x, min(ridge_y, eave_y + min(d, 5)), z, roof_blk)

                in_arcade_band = north_rivoli and any((x, z + dz) in self.rivoli_cells for dz in range(1, 6))
                if in_arcade_band and d != 0:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                    for ay in range(64, 69):
                        self.set_block(w, x, ay, z, "minecraft:air")
                    self.set_block(w, x, 69, z, "minecraft:sea_lantern" if (x % 8 == 0 and (x, z + 3) in self.rivoli_cells) else "minecraft:smooth_sandstone")
                    continue

                if d != 0:
                    continue

                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                is_ns = (x, z + 1) not in cells or (x, z - 1) not in cells
                coord_h = x if is_ns else z
                win_col = (coord_h % 4 in (1, 2))
                for y in range(64, eave_y + 1):
                    ry = y - 64
                    if in_arcade_band and ry <= 4:
                        if (coord_h % 4 == 0) or (ry == 4):
                            self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                        else:
                            self.set_block(w, x, y, z, "minecraft:air")
                    elif y == eave_y or ry in (6, 12, 24):
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                    elif ry <= 5:
                        self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if (win_col and 1 <= ry <= 4) else "minecraft:cut_sandstone")
                    else:
                        fy = (ry - 7) % 6
                        self.set_block(w, x, y, z, "minecraft:cyan_stained_glass" if (win_col and 1 <= fy <= 4) else wall_blk)

        # Árboles y Farolas Paris Open Data
        trees_data = json.loads((DATA_DIR / "paris_trees_phase9b.json").read_text(encoding="utf-8")).get("results") or []
        lights_data = json.loads((DATA_DIR / "paris_lights_phase9b.json").read_text(encoding="utf-8")).get("results") or []

        placed_trees: list[tuple[int, int]] = []
        for rec in trees_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            tx, tz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (F9B_XMIN + 3 <= tx <= F9B_XMAX - 3 and -875 <= tz <= self.rn_map.get(tx, -280) - 2):
                continue
            if (tx, tz) in self.building_footprint or (tx, tz) in self.road_cells or (tx, tz) in self.basin_cells:
                continue
            if abs(tz + 555) <= 22:
                continue
            if any(math.hypot(tx - ox, tz - oz) < 14.0 for ox, oz in placed_trees):
                continue
            placed_trees.append((tx, tz))
            yb = 66 if ((tx, tz) in self.terrace_north_cells or (tx, tz) in self.terrace_south_cells) else Y_PARVIS_TOP
            self.set_block(w, tx, yb, tz, "minecraft:grass_block")
            for y in range(yb + 1, yb + 7):
                self.set_block(w, tx, y, tz, "minecraft:oak_log")
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    for dy in range(0, 3):
                        if dx * dx + dz * dz + dy * dy <= 5 and not (dx == 0 and dz == 0 and dy == 0):
                            self.set_block(w, tx + dx, yb + 7 + dy, tz + dz, "minecraft:birch_leaves")

        placed_lights: list[tuple[int, int]] = []
        for rec in lights_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (F9B_XMIN + 2 <= lx <= F9B_XMAX - 2 and -875 <= lz <= self.rn_map.get(lx, -280) - 2):
                continue
            if (lx, lz) in self.building_footprint or (lx, lz) in self.road_cells or (lx, lz) in self.basin_cells:
                continue
            if any(math.hypot(lx - ox, lz - oz) < 22.0 for ox, oz in placed_lights):
                continue
            placed_lights.append((lx, lz))
            yb = 67 if ((lx, lz) in self.terrace_north_cells or (lx, lz) in self.terrace_south_cells) else 64
            self.set_block(w, lx, yb, lz, "minecraft:deepslate_brick_wall")
            self.set_block(w, lx, yb + 1, lz, "minecraft:iron_bars")
            self.set_block(w, lx, yb + 2, lz, "minecraft:iron_bars")
            self.set_block(w, lx, yb + 3, lz, "minecraft:sea_lantern")
            self.set_block(w, lx, yb + 4, lz, "minecraft:deepslate_brick_wall")

        return {"buildings": bldg_count, "trees": len(placed_trees), "lights": len(placed_lights), "total_voxels": len(self.voxels)}

    def build_all(self) -> dict[str, Any]:
        self.build_wave1_seine_rivoli_and_tuileries_axes()
        self.build_wave2_tuileries_bassins_terraces_and_museums()
        return self.build_wave3_rivoli_arcades_and_trees()

    def _is_walkable_at(self, x: int, feet_y: int, z: int) -> bool:
        if self.get_block(x, feet_y - 1, z) in NON_SOLID:
            return False
        if self.get_block(x, feet_y, z) != "minecraft:air" or self.get_block(x, feet_y + 1, z) != "minecraft:air":
            return False
        return True

    def verify_bfs_3d(self) -> tuple[bool, dict[str, Any]]:
        """BFS 3D peatonal desde el empalme 9A (`-2337, 64, -555`) hasta Bassin Rond, Octogonal, Terrazas Y=67, Orangerie, Jeu de Paume y Concorde."""
        start = (-2337, 64, -555)
        raw_targets = {
            "Grand_Bassin_Rond": (-2574, 64, -548),
            "Grande_Allee_Centro": (-2830, 64, -555),
            "Terrasse_Feuillants_Y67": (-2944, 67, -750),
            "Place_des_Pyramides_Rivoli": (-2386, 64, -818),
            "Grand_Bassin_Octogonal": (-3188, 64, -563),
            "Orangerie_Terrasse": (-3245, 67, -380),
            "Jeu_de_Paume_Terrasse": (-3260, 67, -756),
            "Umbral_Concorde_Empalme_9C": (-3413, 64, -570),
        }

        targets: dict[str, tuple[int, int, int]] = {}
        for nm, (tx, ty_g, tz) in raw_targets.items():
            chosen = None
            for r in range(0, 6):
                for dx in range(-r, r + 1):
                    for dz in range(-r, r + 1):
                        if self._is_walkable_at(tx + dx, ty_g, tz + dz):
                            chosen = (tx + dx, ty_g, tz + dz)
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
                if not (F9B_XMIN <= nx <= F9B_XMAX and F9B_ZMIN <= nz <= F9B_ZMAX):
                    continue
                for ny in (y, y - 1, y + 1):
                    if not (62 <= ny <= 70):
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
        w_img, h_img = 1920, 1080
        img = Image.new("RGB", (w_img, h_img), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 16)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 12)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        pw = F9B_XMAX - F9B_XMIN + 1
        ph = F9B_ZMAX - F9B_ZMIN + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (32, 42, 34)
        for x in range(F9B_XMIN, F9B_XMAX + 1):
            rn = self.rn_map[x]
            for z in range(-795, rn - 23):
                if x <= -2400:
                    top[z - F9B_ZMIN, x - F9B_XMIN] = (146, 140, 128)
            for z in range(rn, F9B_ZMAX + 1):
                top[z - F9B_ZMIN, x - F9B_XMIN] = (36, 98, 166)
        top_ys: dict[tuple[int, int], tuple[int, str]] = {}
        for (x, y, z), blk in self.voxels.items():
            if blk == "minecraft:air":
                continue
            prev = top_ys.get((x, z))
            if prev is None or y > prev[0]:
                top_ys[(x, z)] = (y, blk)
        for (x, z), (y, blk) in top_ys.items():
            shade = min(1.22, 0.72 + max(0, y - 58) * 0.006)
            c = BLOCK_RGB.get(blk, (185, 185, 185))
            top[z - F9B_ZMIN, x - F9B_XMIN] = tuple(min(255, int(v * shade)) for v in c)

        sc = 1.68
        top_im = Image.fromarray(top).resize((int(pw * sc), int(ph * sc)), Image.Resampling.NEAREST)
        img.paste(top_im, (40, 96))
        draw.rectangle([38, 94, 40 + top_im.width + 2, 96 + top_im.height + 2], outline=(102, 224, 255), width=2)
        for nm, info in bfs["targets"].items():
            tx, _, tz = info["pos"]
            cx_d = int(40 + (tx - F9B_XMIN) * sc)
            cy_d = int(96 + (tz - F9B_ZMIN) * sc)
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 7, cy_d - 7), nm, fill=(245, 250, 255), font=f_sm)

        draw.text((40, 18), "PARIS MONUMENTAL (1.5:1) — FASE 9B: JARDIN DES TUILERIES, BASSINS, ORANGERIE, JEU DE PAUME & RUE DE RIVOLI", fill=(248, 232, 182), font=f_hdr)
        draw.text((40, 48), f"Edificios IGN Rivoli: {counts['buildings']} (+Orangerie/Jeu de Paume) | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}", fill=(135, 220, 250), font=f_sub)
        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase9BTuileriesBuilder, batch_size: int = 16384, wave_delay: float = 0.15) -> int:
    mc_bridge.request_json("/mcp/health")
    total_sent = 0
    strip_w = 40
    for sx0 in range(F9B_XMIN, F9B_XMAX + 1, strip_w):
        sx1 = min(F9B_XMAX, sx0 + strip_w - 1)
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} {F9B_ZMIN} {sx1} {F9B_ZMAX}"})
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
            "Wave1_Sena_Rivoli_y_Trazado_Tuileries",
            "Wave2_Tuileries_Bassins_Terrazas_Orangerie_JeuDePaume",
            "Wave3_Rivoli_Arcades_Castiglione_y_Arboles",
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
        raise RuntimeError(f"Fallo /mcp/save al final de Fase 9B: {save_res}")
    print(f"=== FASE 9B COMPLETADA EN VIVO: {total_sent:,} bloques (incl. cauce/grava fill) + /mcp/save FLUSH OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 9B: Jardin des Tuileries y Rue de Rivoli.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true")
    grp.add_argument("--live", action="store_true")
    args = parser.parse_args()

    builder = Phase9BTuileriesBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)
    print("=" * 80)
    print(f"FASE 9B OFFLINE VALIDADA | Edificios IGN: {counts['buildings']} | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:30s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)
    if not all_ok:
        raise RuntimeError("Fallo BFS 3D en Fase 9B.")
    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
