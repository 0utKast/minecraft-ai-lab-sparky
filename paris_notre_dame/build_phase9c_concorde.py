#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 9C: Place de la Concorde, Obélisque de Louxor,
Fontaine des Fleuves (Norte), Fontaine des Mers (Sur), 8 Pavillons des Villes de France,
Hôtel de la Marine, Hôtel de Crillon, Pont de la Concorde, Rue Royale y entrada Champs-Élysées.

Empalmes:
  - Este: empalma exacto en `X = -3415` con Fase 9B (Jardín de las Tullerías y Rue de Rivoli).
  - Sur: excava el canal del Sena al Sur de `Port de la Concorde` + construye el `Pont de la Concorde`.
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
PREVIEW_PATH = PARIS_DIR / "phase9c_concorde_preview.png"

F9C_XMIN, F9C_XMAX = -3845, -3416
F9C_ZMIN, F9C_ZMAX = -980, -230

P9C_NORTH_BANK = [
    (-3850.0, -296.0),
    (-3757.3, -296.0),
    (-3635.4, -291.8),
    (-3409.2, -288.3),
]

OBELISK_C = (-3602, -570)
FONT_FLEUVES_C = (-3600, -666)
FONT_MERS_C = (-3605, -475)
MARLY_COORDS = [(-3765, -598), (-3766, -550)]
VILLES_COORDS = [
    (-3497, -749),
    (-3471, -699),
    (-3477, -437),
    (-3504, -387),
    (-3708, -392),
    (-3733, -442),
    (-3727, -704),
    (-3700, -754),
]

MARINE_IDXS = {31}
CRILLON_IDXS = {25, 26, 60}
HERO_MONUMENT_IDXS = {6, 21, 22, 23, 24, 28, 30, 57, 58, 59, 78, 89, 90}
HERO_SKIP_IDXS = MARINE_IDXS | CRILLON_IDXS | HERO_MONUMENT_IDXS

STREET_SPECS_9C: dict[str, tuple[float, float]] = {
    "Place de la Concorde": (9.0, 14.0),
    "Rue Royale": (10.5, 16.0),
    "Avenue des Champs-Élysées": (14.0, 22.0),
    "Rue de Rivoli": (8.5, 13.0),
    "Cours la Reine": (8.5, 13.0),
    "Quai des Tuileries": (7.5, 11.5),
    "Rue Saint-Florentin": (4.5, 7.2),
    "Rue Boissy d'Anglas": (4.5, 7.2),
    "Avenue Gabriel": (6.5, 10.0),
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
) -> None:
    x0 = max(F9C_XMIN, int(math.floor(min(ax, bx) - r_walk - 1)))
    x1 = min(F9C_XMAX, int(math.ceil(max(ax, bx) + r_walk + 1)))
    z0 = max(F9C_ZMIN, int(math.floor(min(az, bz) - r_walk - 1)))
    z1 = min(F9C_ZMAX, int(math.ceil(max(az, bz) + r_walk + 1)))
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
            elif d2 <= rw2:
                walk_cells.add((x, z))


class Phase9CConcordeBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.rn_map: dict[int, int] = {
            x: int(round(interp_z(x, P9C_NORTH_BANK)))
            for x in range(F9C_XMIN - 5, F9C_XMAX + 6)
        }
        self.road_cells: set[tuple[int, int]] = set()
        self.walk_cells: set[tuple[int, int]] = set()
        self.plaza_cells: set[tuple[int, int]] = set()
        self.fountain_cells: set[tuple[int, int]] = set()
        self.bridge_cells: set[tuple[int, int]] = set()
        self.building_footprint: set[tuple[int, int]] = set()
        self.ign_features: list[dict[str, Any]] = json.loads(
            (DATA_DIR / "ign_bdtopo_phase9c_concorde.geojson").read_text(encoding="utf-8")
        ).get("features") or []
        self._precompute_zones()

    def _precompute_zones(self) -> None:
        osm = json.loads((DATA_DIR / "osm_phase9c_concorde.json").read_text(encoding="utf-8"))
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}

        for el in osm["elements"]:
            if el.get("type") != "way":
                continue
            tags = el.get("tags") or {}
            if not tags.get("highway"):
                continue
            nm = tags.get("name", "")
            spec = STREET_SPECS_9C.get(nm)
            if spec is None:
                continue
            pts = [latlon_to_mc(*nodes[nid]) for nid in el.get("nodes", []) if nid in nodes]
            if len(pts) < 2:
                continue
            r_road, r_walk = spec
            for a, b in zip(pts[:-1], pts[1:]):
                if max(a[0], b[0]) < F9C_XMIN - 20 or min(a[0], b[0]) > F9C_XMAX + 20:
                    continue
                if max(a[1], b[1]) < F9C_ZMIN - 20 or min(a[1], b[1]) > F9C_ZMAX + 20:
                    continue
                _rasterize_seg(a[0], a[1], b[0], b[1], r_road, r_walk, self.road_cells, self.walk_cells)

        # Paseo Quai Tuileries / Cours la Reine justo al Norte del río
        for x in range(F9C_XMIN, F9C_XMAX + 1):
            rn = self.rn_map[x]
            for dz in range(1, 20):
                z = rn - dz
                if F9C_ZMIN <= z <= F9C_ZMAX:
                    if 5 <= dz <= 14:
                        self.road_cells.add((x, z))
                    else:
                        self.walk_cells.add((x, z))

        # Explanada Octogonal central de la Place de la Concorde (`X=-3765..-3440, Z=-795..-345`)
        for x in range(-3775, -3430):
            for z in range(-810, min(self.rn_map[x] - 2, -335)):
                self.plaza_cells.add((x, z))
                dx, dz = abs(x - OBELISK_C[0]), abs(z - OBELISK_C[1])
                if dx <= 72 and dz <= 165 and (dx + dz * 0.55) <= 135:
                    self.walk_cells.add((x, z))  # Isla peatonal central Obelisco + 2 Fuentes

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
            x0, x1 = max(F9C_XMIN, int(math.floor(min(xs)))), min(F9C_XMAX, int(math.ceil(max(xs))))
            z0, z1 = max(F9C_ZMIN, int(math.floor(min(zs)))), min(F9C_ZMAX, int(math.ceil(max(zs))))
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
        if not (F9C_XMIN <= x <= F9C_XMAX and F9C_ZMIN <= z <= F9C_ZMAX and 45 <= y <= 130):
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
        if z >= self.rn_map.get(x, -294) and (x, z) not in self.bridge_cells:
            if y <= Y_SEINE_BED:
                return "minecraft:gravel"
            if y <= Y_SEINE_WATER:
                return "minecraft:water"
            return "minecraft:air"
        if y <= Y_PARVIS_TOP:
            return "minecraft:smooth_sandstone" if (y == Y_PARVIS_TOP and -820 <= z <= -320) else ("minecraft:cobblestone" if y == Y_PARVIS_TOP else "minecraft:stone")
        return "minecraft:air"

    def build_wave1_seine_concorde_octagon_and_pont(self) -> None:
        """Excava el Sena, pavimenta Concorde con /fill, construye Pont de la Concorde (5 arcos) y abre Champs-Élysées / Rue Royale."""
        w = "Wave1_Sena_Concorde_Octogono_y_Ejes"

        covered_river: set[tuple[int, int]] = set()
        plaza_fill_xs: set[tuple[int, int]] = set()
        for s80 in range(F9C_XMIN, F9C_XMAX + 1, 80):
            s80_end = min(F9C_XMAX, s80 + 79)
            for sx0 in range(s80, s80_end + 1, 10):
                sx1 = min(s80_end, sx0 + 9)
                rn_max = max(self.rn_map[x] for x in range(sx0, sx1 + 1))
                rn_min = min(self.rn_map[x] for x in range(sx0, sx1 + 1))
                if rn_max + 1 <= F9C_ZMAX:
                    self.fill_boxes.append((sx0, 53, rn_max + 1, sx1, 63, F9C_ZMAX, "minecraft:air"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED + 1, rn_max + 1, sx1, Y_SEINE_WATER, F9C_ZMAX, "minecraft:water"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED, rn_max + 1, sx1, Y_SEINE_BED, F9C_ZMAX, "minecraft:gravel"))
                    for rx in range(sx0, sx1 + 1):
                        for rz in range(rn_max + 1, F9C_ZMAX + 1):
                            covered_river.add((rx, rz))

                # Explanada Concorde base (`smooth_sandstone`) en /fill
                if -830 <= rn_min - 2:
                    self.fill_boxes.append((sx0, Y_PARVIS_TOP, -830, sx1, Y_PARVIS_TOP, rn_min - 2, "minecraft:smooth_sandstone"))
                    for rx in range(sx0, sx1 + 1):
                        for rz in range(-830, rn_min - 1):
                            plaza_fill_xs.add((rx, rz))

                for x in range(sx0, sx1 + 1):
                    rn = self.rn_map[x]
                    for y in range(53, Y_PARVIS_TOP + 1):
                        self.set_block(w, x, y, rn, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                    if not (-3624 <= x <= -3594):
                        self.set_block(w, x, 64, rn, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")
                    for z in range(rn + 1, F9C_ZMAX + 1):
                        if (x, z) in covered_river:
                            continue
                        for y in range(53, 64):
                            self.set_block(w, x, y, z, "minecraft:air")
                        for y in range(Y_SEINE_BED + 1, Y_SEINE_WATER + 1):
                            self.set_block(w, x, y, z, "minecraft:water")
                        self.set_block(w, x, Y_SEINE_BED, z, "minecraft:gravel")

        # Pont de la Concorde (calzada y arcos hacia el Sur desde Z=-294 hasta Z=-230)
        arches = [(-286, -264), (-258, -234)]
        for z in range(-296, F9C_ZMAX + 1):
            cx = -3608.0 + (z + 296.0) * (-0.06)
            deck_y = 63 if z <= -290 else int(round(63 + 2.0 * math.sin(min(math.pi / 2, (z + 290.0) * 0.02))))
            arch_under = None
            for za0, za1 in arches:
                if za0 <= z <= za1:
                    u = (z - 0.5 * (za0 + za1)) / (0.5 * (za1 - za0))
                    arch_under = int(round(53.0 + 9.0 * math.sqrt(max(0.0, 1.0 - u * u))))
                    break
            for x in range(int(cx - 12), int(cx + 13)):
                if abs(x - cx) > 11.5:
                    continue
                self.bridge_cells.add((x, z))
                is_edge = abs(x - cx) >= 10.2
                self.set_block(w, x, deck_y, z, "minecraft:smooth_sandstone" if is_edge else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone"))
                self.set_block(w, x, deck_y + 1, z, "minecraft:sandstone_wall" if is_edge else "minecraft:air")
                if z >= -288:
                    if arch_under is None:
                        for y in range(Y_SEINE_BED if is_edge else Y_SEINE_WATER, deck_y):
                            self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                    else:
                        for y in range(arch_under, deck_y):
                            self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if y == arch_under else "minecraft:cut_sandstone")

        # Avenidas, Rue Royale, Champs-Élysées y anillo rodado alrededor del óvalo central
        for x, z in self.road_cells:
            if z >= self.rn_map[x]:
                continue
            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")

        for x, z in self.walk_cells:
            if z >= self.rn_map[x]:
                continue
            if (x, z) not in plaza_fill_xs or (x % 16 == 0 or z % 16 == 0):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:cut_sandstone" if (x % 16 == 0 or z % 16 == 0) else "minecraft:smooth_sandstone")

    def build_wave2_obelisk_fountains_and_gabriel_palaces(self) -> None:
        """
        Wave 2: Obélisque de Louxor en piedra rosa y piramidión de oro,
        Fontaine des Fleuves & Fontaine des Mers, 8 Pavillons des Villes + Chevaux de Marly,
        Hôtel de la Marine y Hôtel de Crillon (palacios gemelos de Gabriel flanqueando Rue Royale).
        """
        w = "Wave2_Obelisque_Fontaines_y_Palacios_Gabriel"

        # 1. OBÉLISQUE DE LOUXOR (`(-3602, 64..106, -570)`)
        ox, oz = OBELISK_C
        for dx in range(-6, 7):
            for dz in range(-6, 7):
                if max(abs(dx), abs(dz)) == 6:
                    self.set_block(w, ox + dx, 64, oz + dz, "minecraft:iron_bars" if (dx + dz) % 2 else "minecraft:deepslate_brick_wall")
                elif max(abs(dx), abs(dz)) <= 4:
                    for y in range(64, 73):
                        if max(abs(dx), abs(dz)) <= (4 if y <= 66 else 3):
                            blk = "minecraft:gold_block" if (y == 70 and max(abs(dx), abs(dz)) == 3) else ("minecraft:cut_red_sandstone" if y >= 71 else "minecraft:polished_andesite")
                            self.set_block(w, ox + dx, y, oz + dz, blk)
        # Fuste afilado de granito rosa (`Y=73..101`) + Piramidión dorado (`Y=102..106`)
        for y in range(73, 107):
            rad = 2 if y <= 84 else (1 if y <= 101 else 0)
            for dx in range(-rad, rad + 1):
                for dz in range(-rad, rad + 1):
                    if y >= 102:
                        self.set_block(w, ox + dx, y, oz + dz, "minecraft:gold_block")
                    elif dx == 0 or dz == 0 or max(abs(dx), abs(dz)) == rad:
                        blk = "minecraft:gold_block" if (y % 7 == 0 and (dx == 0 or dz == 0)) else ("minecraft:cut_red_sandstone" if (dx + dz + y) % 3 else "minecraft:smooth_sandstone")
                        self.set_block(w, ox + dx, y, oz + dz, blk)

        # 2. FONTAINE DES FLEUVES (`(-3600, -666)`) & FONTAINE DES MERS (`(-3605, -475)`)
        for fcx, fcz in (FONT_FLEUVES_C, FONT_MERS_C):
            r_out = 12.0
            for dx in range(-13, 14):
                for dz in range(-13, 14):
                    x, z = fcx + dx, fcz + dz
                    r = math.hypot(dx, dz)
                    if r <= r_out:
                        self.fountain_cells.add((x, z))
                        if r >= r_out - 1.5:
                            self.set_block(w, x, 64, z, "minecraft:smooth_quartz")
                            self.set_block(w, x, 65, z, "minecraft:smooth_quartz_slab")
                        else:
                            self.set_block(w, x, 63, z, "minecraft:polished_andesite")
                            self.set_block(w, x, 64, z, "minecraft:water")
                    # Pila inferior en bronce/cobre oxidado + oro (`r <= 5.5, Y=65..69`) y copa superior (`r <= 3.5, Y=70..75`)
                    if 4.0 <= r <= 5.6:
                        self.set_block(w, x, 65, z, "minecraft:oxidized_copper")
                        self.set_block(w, x, 69, z, "minecraft:gold_block" if (dx + dz) % 2 else "minecraft:oxidized_copper")
                    if 2.2 <= r <= 3.6:
                        self.set_block(w, x, 73, z, "minecraft:oxidized_copper")
                        self.set_block(w, x, 74, z, "minecraft:water" if r <= 2.8 else "minecraft:gold_block")
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    if abs(dx) + abs(dz) <= 2:
                        for y in range(64, 74):
                            self.set_block(w, fcx + dx, y, fcz + dz, "minecraft:sea_lantern" if y == 68 else "minecraft:oxidized_copper")
            for y in range(74, 78):
                self.set_block(w, fcx, y, fcz, "minecraft:water" if y >= 76 else "minecraft:gold_block")

        # 3. 8 PAVILLONS DES VILLES DE FRANCE + CHEVAUX DE MARLY + COLUMNAS ROSTRALES
        for px, pz in VILLES_COORDS + MARLY_COORDS:
            for dx in range(-4, 5):
                for dz in range(-4, 5):
                    if max(abs(dx), abs(dz)) <= 3:
                        for y in range(64, 70):
                            self.set_block(w, px + dx, y, pz + dz, "minecraft:chiseled_sandstone" if y in (65, 69) else "minecraft:smooth_sandstone")
                    if max(abs(dx), abs(dz)) <= 1:
                        for y in range(70, 75):
                            self.set_block(w, px + dx, y, pz + dz, "minecraft:smooth_quartz" if y < 74 else "minecraft:gold_block")

        # Columnas rostrales doradas/verdes en el perímetro de las balaustradas
        for rx, rz in [(-3545, -755), (-3462, -625), (-3462, -515), (-3545, -385), (-3660, -385), (-3742, -515), (-3742, -625), (-3660, -755)]:
            for y in range(64, 72):
                self.set_block(w, rx, y, rz, "minecraft:gold_block" if y == 71 else ("minecraft:sea_lantern" if y == 70 else "minecraft:oxidized_copper"))

        # 4. HÔTEL DE LA MARINE (`IGN 31`) & HÔTEL DE CRILLON (`IGN 25, 60, 26`) — Palacios Gemelos de Gabriel
        for grp_idxs, name_p in ((MARINE_IDXS, "Marine"), (CRILLON_IDXS, "Crillon")):
            all_cells: set[tuple[int, int]] = set()
            for idx in grp_idxs:
                all_cells |= self._ign_cells(idx)
            if not all_cells:
                continue
            self.building_footprint |= all_cells
            cx_avg = sum(c[0] for c in all_cells) / len(all_cells)
            z_south = max(c[1] for c in all_cells)

            for x, z in all_cells:
                d = 0 if any((x + dx, z + dz) not in all_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))) else (
                    1 if any((x + dx, z + dz) not in all_cells for dx in (-2, 2) for dz in (-2, 2)) else 3
                )
                is_south_colonnade = (z >= z_south - 3)
                is_pediment = is_south_colonnade and abs(x - cx_avg) <= 18
                eave_y = 89
                roof_y = eave_y + (5 - min(5, int(abs(x - cx_avg) // 3)) if is_pediment else min(d, 4))
                self.set_block(w, x, roof_y, z, "minecraft:deepslate_tiles" if not is_pediment else "minecraft:smooth_sandstone")
                if d != 0:
                    continue
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                is_ns = (x, z + 1) not in all_cells or (x, z - 1) not in all_cells
                coord_h = x if is_ns else z
                win_col = (coord_h % 4 in (1, 2))
                for y in range(64, eave_y + 1):
                    ry = y - 64
                    if is_south_colonnade and ry <= 5 and (coord_h % 4 != 0):
                        self.set_block(w, x, y, z, "minecraft:air")  # Logia abierta en planta baja
                    elif is_south_colonnade and (7 <= ry <= 20):
                        # Columnata corintia monumental de Gabriel
                        self.set_block(w, x, y, z, "minecraft:smooth_quartz" if (coord_h % 4 == 0 or ry in (7, 20)) else "minecraft:cyan_stained_glass")
                    elif y == eave_y or ry in (6, 14, 21):
                        self.set_block(w, x, y, z, "minecraft:chiseled_sandstone")
                    elif ry <= 5:
                        self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if (win_col and 1 <= ry <= 4) else "minecraft:cut_sandstone")
                    else:
                        self.set_block(w, x, y, z, "minecraft:cyan_stained_glass" if (win_col and ry % 6 in (1, 2, 3, 4)) else "minecraft:smooth_sandstone")

    def build_wave3_ign_surroundings_and_trees(self) -> dict[str, Any]:
        """Extruye el entorno urbano IGN en Rue Royale / Rivoli / Boissy d'Anglas + arbolado Champs-Élysées / Concorde."""
        w = "Wave3_Entorno_IGN_y_Arboles"
        bldg_count = 0

        for f_idx, feat in enumerate(self.ign_features):
            if f_idx in HERO_SKIP_IDXS:
                continue
            props = feat.get("properties") or {}
            h_raw = float(props.get("hauteur") or 0.0)
            if 0.1 < h_raw < 4.5:
                continue
            cells = self._ign_cells(f_idx)
            cells = {
                (x, z)
                for (x, z) in cells
                if (x, z) not in self.road_cells
                and (x, z) not in self.plaza_cells
                and (x, z) not in self.building_footprint
            }
            if len(cells) < 28:
                continue

            bldg_count += 1
            self.building_footprint |= cells
            h_m = h_raw if h_raw >= 6.0 else 20.0
            eave_y = min(94, max(78, int(round(64 + h_m * 1.15))))
            ridge_y = min(104, eave_y + 7)
            wall_blk = ("minecraft:smooth_sandstone", "minecraft:end_stone_bricks", "minecraft:cut_sandstone")[f_idx % 3]
            roof_blk = ("minecraft:deepslate_tiles", "minecraft:gray_terracotta", "minecraft:deepslate_brick_slab")[f_idx % 3]

            for x, z in cells:
                d = 0 if any((x + dx, z + dz) not in cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))) else (
                    1 if any((x + dx, z + dz) not in cells for dx in (-2, 2) for dz in (-2, 2)) else 3
                )
                self.set_block(w, x, min(ridge_y, eave_y + min(d, 5)), z, roof_blk)
                if d != 0:
                    continue
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                is_ns = (x, z + 1) not in cells or (x, z - 1) not in cells
                coord_h = x if is_ns else z
                win_col = (coord_h % 4 in (1, 2))
                for y in range(64, eave_y + 1):
                    ry = y - 64
                    if y == eave_y or ry in (6, 12, 24):
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                    elif ry <= 5:
                        self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if (win_col and 1 <= ry <= 4) else "minecraft:cut_sandstone")
                    else:
                        fy = (ry - 7) % 6
                        self.set_block(w, x, y, z, "minecraft:cyan_stained_glass" if (win_col and 1 <= fy <= 4) else wall_blk)

        # Arbolado Champs-Élysées / Cours la Reine & Farolas monumentales Concorde
        trees_data = json.loads((DATA_DIR / "paris_trees_phase9c.json").read_text(encoding="utf-8")).get("results") or []
        lights_data = json.loads((DATA_DIR / "paris_lights_phase9c.json").read_text(encoding="utf-8")).get("results") or []

        placed_trees: list[tuple[int, int]] = []
        for rec in trees_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            tx, tz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (F9C_XMIN + 3 <= tx <= F9C_XMAX - 3 and F9C_ZMIN + 3 <= tz <= self.rn_map.get(tx, -294) - 2):
                continue
            if (tx, tz) in self.building_footprint or (tx, tz) in self.road_cells or (tx, tz) in self.plaza_cells or (tx, tz) in self.fountain_cells:
                continue
            if any(math.hypot(tx - ox, tz - oz) < 13.0 for ox, oz in placed_trees):
                continue
            placed_trees.append((tx, tz))
            self.set_block(w, tx, Y_PARVIS_TOP, tz, "minecraft:grass_block")
            for y in range(64, 70):
                self.set_block(w, tx, y, tz, "minecraft:oak_log")
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    for dy in range(0, 3):
                        if dx * dx + dz * dz + dy * dy <= 5 and not (dx == 0 and dz == 0 and dy == 0):
                            self.set_block(w, tx + dx, 70 + dy, tz + dz, "minecraft:oak_leaves" if (tx + tz) % 2 else "minecraft:birch_leaves")

        placed_lights: list[tuple[int, int]] = []
        for rec in lights_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (F9C_XMIN + 2 <= lx <= F9C_XMAX - 2 and F9C_ZMIN + 2 <= lz <= self.rn_map.get(lx, -294) - 2):
                continue
            if (lx, lz) in self.building_footprint or (lx, lz) in self.road_cells or (lx, lz) in self.fountain_cells:
                continue
            if any(math.hypot(lx - ox, lz - oz) < 22.0 for ox, oz in placed_lights):
                continue
            placed_lights.append((lx, lz))
            self.set_block(w, lx, 64, lz, "minecraft:deepslate_brick_wall")
            self.set_block(w, lx, 65, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 66, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 67, lz, "minecraft:sea_lantern")
            self.set_block(w, lx, 68, lz, "minecraft:deepslate_brick_wall")

        return {"buildings": bldg_count, "trees": len(placed_trees), "lights": len(placed_lights), "total_voxels": len(self.voxels)}

    def build_all(self) -> dict[str, Any]:
        self.build_wave1_seine_concorde_octagon_and_pont()
        self.build_wave2_obelisk_fountains_and_gabriel_palaces()
        return self.build_wave3_ign_surroundings_and_trees()

    def _is_walkable_at(self, x: int, feet_y: int, z: int) -> bool:
        if self.get_block(x, feet_y - 1, z) in NON_SOLID:
            return False
        if self.get_block(x, feet_y, z) != "minecraft:air" or self.get_block(x, feet_y + 1, z) != "minecraft:air":
            return False
        return True

    def verify_bfs_3d(self) -> tuple[bool, dict[str, Any]]:
        """BFS 3D peatonal desde el empalme Fase 9B (-3417, 64, -570) hasta Obelisco, ambas Fuentes, Marine, Crillon, Champs-Élysées y Pont de la Concorde."""
        start = (-3417, 64, -570)
        raw_targets = {
            "Obelisque_de_Louxor": (-3594, 64, -570),
            "Fontaine_des_Fleuves_Norte": (-3585, 64, -666),
            "Fontaine_des_Mers_Sur": (-3590, 64, -475),
            "Hotel_de_la_Marine": (-3510, 64, -834),
            "Hotel_de_Crillon": (-3685, 64, -838),
            "Rue_Royale_Norte": (-3593, 64, -950),
            "Champs_Elysees_Entrada": (-3835, 64, -575),
            "Pont_de_la_Concorde": (-3610, 65, -245),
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
                if not (F9C_XMIN <= nx <= F9C_XMAX and F9C_ZMIN <= nz <= F9C_ZMAX):
                    continue
                for ny in (y, y - 1, y + 1):
                    if not (62 <= ny <= 67):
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
        w_img, h_img = 1920, 1320
        img = Image.new("RGB", (w_img, h_img), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 16)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 12)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        pw = F9C_XMAX - F9C_XMIN + 1
        ph = F9C_ZMAX - F9C_ZMIN + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (32, 42, 34)
        for x in range(F9C_XMIN, F9C_XMAX + 1):
            rn = self.rn_map[x]
            for z in range(-830, rn - 1):
                top[z - F9C_ZMIN, x - F9C_XMIN] = (176, 165, 138)
            for z in range(rn, F9C_ZMAX + 1):
                top[z - F9C_ZMIN, x - F9C_XMIN] = (36, 98, 166)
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
            top[z - F9C_ZMIN, x - F9C_XMIN] = tuple(min(255, int(v * shade)) for v in c)

        sc = 1.55
        top_im = Image.fromarray(top).resize((int(pw * sc), int(ph * sc)), Image.Resampling.NEAREST)
        img.paste(top_im, (40, 96))
        draw.rectangle([38, 94, 40 + top_im.width + 2, 96 + top_im.height + 2], outline=(102, 224, 255), width=2)
        for nm, info in bfs["targets"].items():
            tx, _, tz = info["pos"]
            cx_d = int(40 + (tx - F9C_XMIN) * sc)
            cy_d = int(96 + (tz - F9C_ZMIN) * sc)
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 7, cy_d - 7), nm, fill=(245, 250, 255), font=f_sm)

        # Alzado Este de Place de la Concorde (Fontaine des Fleuves + Obélisque + Fontaine des Mers, Z=-700..-440, Y=62..110)
        rz0, rz1, ry0, ry1 = -700, -440, 62, 110
        el_arr = np.zeros((ry1 - ry0 + 1, rz1 - rz0 + 1, 3), dtype=np.uint8)
        el_arr[:, :] = (18, 26, 38)
        for z in range(rz0, rz1 + 1):
            for y in range(ry0, ry1 + 1):
                for x in range(-3625, -3580):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        el_arr[ry1 - y, z - rz0] = BLOCK_RGB.get(blk, (215, 200, 165))
                        break
        el_im = Image.fromarray(el_arr).resize(((rz1 - rz0 + 1) * 4, (ry1 - ry0 + 1) * 8), Image.Resampling.NEAREST)
        rx = 40 + top_im.width + 30
        img.paste(el_im, (rx, 140))
        draw.rectangle([rx - 2, 138, rx + el_im.width + 2, 140 + el_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((rx, 114), "Alzado Oeste Concorde: Fontaine Fleuves (N) | Obélisque de Louxor | Fontaine Mers (S)", fill=(245, 210, 120), font=f_sm)

        draw.text((40, 18), "PARIS MONUMENTAL (1.5:1) — FASE 9C: PLACE DE LA CONCORDE, OBÉLISQUE DE LOUXOR, 2 FONTAINES & HÔTELS GABRIEL", fill=(248, 232, 182), font=f_hdr)
        draw.text((40, 48), f"Edificios IGN: {counts['buildings']} (+Marine/Crillon/8 Villes) | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}", fill=(135, 220, 250), font=f_sub)
        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase9CConcordeBuilder, batch_size: int = 16384, wave_delay: float = 0.15) -> int:
    mc_bridge.request_json("/mcp/health")
    total_sent = 0
    strip_w = 80
    for sx0 in range(F9C_XMIN, F9C_XMAX + 1, strip_w):
        sx1 = min(F9C_XMAX, sx0 + strip_w - 1)
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} {F9C_ZMIN} {sx1} {F9C_ZMAX}"})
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
            "Wave1_Sena_Concorde_Octogono_y_Ejes",
            "Wave2_Obelisque_Fontaines_y_Palacios_Gabriel",
            "Wave3_Entorno_IGN_y_Arboles",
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
        raise RuntimeError(f"Fallo /mcp/save al final de Fase 9C: {save_res}")
    print(f"=== FASE 9C COMPLETADA EN VIVO: {total_sent:,} bloques (incl. cauce/plaza fill) + /mcp/save FLUSH OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 9C: Place de la Concorde.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true")
    grp.add_argument("--live", action="store_true")
    args = parser.parse_args()

    builder = Phase9CConcordeBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)
    print("=" * 80)
    print(f"FASE 9C OFFLINE VALIDADA | Edificios IGN: {counts['buildings']} | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:30s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)
    if not all_ok:
        raise RuntimeError("Fallo BFS 3D en Fase 9C.")
    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
