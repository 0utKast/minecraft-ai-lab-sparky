#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 9A: Palais du Louvre, La Pyramide,
Cour Carrée (Columnata de Perrault + Pavillon de l'Horloge), Cour Napoléon,
Arc de Triomphe du Carrousel, Pont des Arts (Norte), Pont du Carrousel (Norte) y Rue de Rivoli.

Empalmes y protecciones:
  - Este: respeta estrictamente el borde Oeste de Fase 8B (`coligny_louvre_west_x(z)`).
  - Sur: excava el canal del Sena al Sur de `Port du Louvre / Quai François Mitterrand` con cajas `/fill`.
  - Oeste: empalma limpio en `X = -2335` con Fase 9B (Jardín de las Tullerías).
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
from build_phase8b_st_germain_louvre_east import (  # noqa: E402
    BLOCK_RGB as _P8B_RGB,
    VALID_BLOCKS as _P8B_VALID,
    coligny_louvre_west_x,
)
from paris_coords import Y_PARVIS_TOP, Y_SEINE_BED, Y_SEINE_WATER, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VALID_BLOCKS = _P8B_VALID | {"minecraft:cut_red_sandstone", "minecraft:oak_leaves"}
BLOCK_RGB = {
    **_P8B_RGB,
    "minecraft:cut_red_sandstone": (182, 102, 74),
    "minecraft:oak_leaves": (74, 132, 62),
}
PREVIEW_PATH = PARIS_DIR / "phase9a_louvre_preview.png"

F9A_XMIN, F9A_XMAX = -2335, -1285
F9A_ZMIN, F9A_ZMAX = -950, -240

# Orilla Norte real OSM (`Port du Louvre`): empalma exacto en X=-1358 con Fase 8B
P9A_NORTH_BANK = [
    (-2340.0, -253.0),
    (-2326.2, -252.8),
    (-2219.6, -250.4),
    (-2160.5, -257.0),
    (-2052.1, -276.1),
    (-1961.9, -283.8),
    (-1842.0, -294.0),
    (-1711.1, -309.2),
    (-1491.8, -364.1),
    (-1405.8, -373.4),
    (-1359.2, -385.3),
    (-1280.0, -405.0),
]

# Índices IGN de héroes del Louvre y Carrousel
LOUVRE_WINGS_IDXS = {77, 2, 360, 72, 73, 0, 1, 5, 355, 356, 357, 358, 359}
CARROUSEL_IDXS = {91, 92}
PYRAMIDE_IGN_IDX = 93
HERO_SKIP_IDXS = LOUVRE_WINGS_IDXS | CARROUSEL_IDXS | {PYRAMIDE_IGN_IDX, 380, 386, 388}

PYR_CX, PYR_CZ = -1820, -564
PYR_HALF = 28  # Base 57x57 bloques (~40 m reales)
CAR_CX, CAR_CZ = -2165, -539

STREET_SPECS_9A: dict[str, tuple[float, float]] = {
    "Rue de Rivoli": (8.5, 13.0),
    "Quai François Mitterrand": (7.5, 11.5),
    "Rue Saint-Honoré": (5.0, 8.0),
    "Rue de l'Échelle": (4.5, 7.2),
    "Rue de Rohan": (4.5, 7.2),
    "Rue de Richelieu": (5.0, 8.0),
    "Rue de Valois": (3.8, 6.0),
    "Rue de Marengo": (3.8, 6.0),
    "Rue de l'Oratoire": (3.6, 5.8),
    "Rue Jean-Jacques Rousseau": (3.8, 6.0),
    "Rue Croix des Petits Champs": (4.2, 6.8),
    "Rue des Bons Enfants": (3.4, 5.4),
    "Place du Carrousel": (5.0, 8.5),
    "Allée du Carrousel": (4.5, 7.5),
    "Allée de Rivoli": (4.5, 7.5),
    "Place André Malraux": (6.0, 9.5),
    "Place Colette": (5.5, 8.5),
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
    x0 = max(F9A_XMIN, int(math.floor(min(ax, bx) - r_walk - 1)))
    x1 = min(F9A_XMAX, int(math.ceil(max(ax, bx) + r_walk + 1)))
    z0 = max(F9A_ZMIN, int(math.floor(min(az, bz) - r_walk - 1)))
    z1 = min(F9A_ZMAX, int(math.ceil(max(az, bz) + r_walk + 1)))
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


class Phase9ALouvreBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.rn_map: dict[int, int] = {
            x: int(round(interp_z(x, P9A_NORTH_BANK)))
            for x in range(F9A_XMIN - 5, F9A_XMAX + 6)
        }
        self.road_cells: set[tuple[int, int]] = set()
        self.walk_cells: set[tuple[int, int]] = set()
        self.rivoli_cells: set[tuple[int, int]] = set()
        self.cour_cells: set[tuple[int, int]] = set()
        self.pool_cells: set[tuple[int, int]] = set()
        self.bridge_cells: set[tuple[int, int]] = set()
        self.building_footprint: set[tuple[int, int]] = set()
        self.ign_features: list[dict[str, Any]] = json.loads(
            (DATA_DIR / "ign_bdtopo_phase9a_louvre.geojson").read_text(encoding="utf-8")
        ).get("features") or []
        self._precompute_zones()

    def can_edit(self, x: int, z: int) -> bool:
        if not (F9A_XMIN <= x <= F9A_XMAX and F9A_ZMIN <= z <= F9A_ZMAX):
            return False
        # Proteger Fase 8B (`X > coligny_louvre_west_x(z)`): no tocar Place du Louvre ni Rivoli Este
        if x > coligny_louvre_west_x(z):
            return False
        return True

    def _precompute_zones(self) -> None:
        osm = json.loads((DATA_DIR / "osm_phase9a_louvre.json").read_text(encoding="utf-8"))
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}

        pool_rings: list[list[tuple[float, float]]] = []
        for el in osm["elements"]:
            if el.get("type") != "way":
                continue
            tags = el.get("tags") or {}
            pts = [latlon_to_mc(*nodes[nid]) for nid in el.get("nodes", []) if nid in nodes]
            if len(pts) < 2:
                continue
            if el["id"] in {53815251, 53815252, 53815253, 53815254, 53815255, 53815256, 53815258, 53818012}:
                pool_rings.append(pts)
                continue
            if not tags.get("highway"):
                continue
            nm = tags.get("name", "")
            spec = STREET_SPECS_9A.get(nm)
            if spec is None:
                continue
            r_road, r_walk = spec
            target_riv = self.rivoli_cells if nm == "Rue de Rivoli" else None
            for a, b in zip(pts[:-1], pts[1:]):
                if max(a[0], b[0]) < F9A_XMIN - 20 or min(a[0], b[0]) > F9A_XMAX + 20:
                    continue
                if max(a[1], b[1]) < F9A_ZMIN - 20 or min(a[1], b[1]) > F9A_ZMAX + 20:
                    continue
                _rasterize_seg(a[0], a[1], b[0], b[1], r_road, r_walk, self.road_cells, self.walk_cells, target_riv)

        # Estanques triangulares alrededor de la Pyramide y fuente de la Cour Carrée
        for ring in pool_rings:
            xs, zs = [p[0] for p in ring], [p[1] for p in ring]
            x0, x1 = max(F9A_XMIN, int(math.floor(min(xs)))), min(F9A_XMAX, int(math.ceil(max(xs))))
            z0, z1 = max(F9A_ZMIN, int(math.floor(min(zs)))), min(F9A_ZMAX, int(math.ceil(max(zs))))
            for x in range(x0, x1 + 1):
                for z in range(z0, z1 + 1):
                    if point_in_ring(x + 0.5, z + 0.5, ring):
                        self.pool_cells.add((x, z))

        # Explanada Cour Napoléon + Cour Carrée + Place du Carrousel (X=-2335..-1375, Z=-740..-350)
        for x in range(F9A_XMIN, -1368):
            for z in range(-735, min(self.rn_map[x], -310)):
                if self.can_edit(x, z):
                    self.cour_cells.add((x, z))
                    self.walk_cells.add((x, z))

        # Paseo continuo Quai François Mitterrand justo al Norte de P9A_NORTH_BANK
        for x in range(F9A_XMIN, F9A_XMAX + 1):
            if not self.can_edit(x, -450):
                continue
            rn = self.rn_map[x]
            for dz in range(1, 20):
                z = rn - dz
                if self.can_edit(x, z):
                    if 5 <= dz <= 14:
                        self.road_cells.add((x, z))
                    else:
                        self.walk_cells.add((x, z))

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
            x0, x1 = max(F9A_XMIN, int(math.floor(min(xs)))), min(F9A_XMAX, int(math.ceil(max(xs))))
            z0, z1 = max(F9A_ZMIN, int(math.floor(min(zs)))), min(F9A_ZMAX, int(math.ceil(max(zs))))
            for x in range(x0, x1 + 1):
                for z in range(z0, z1 + 1):
                    if not self.can_edit(x, z) or z >= self.rn_map[x] - 2:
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
        if not (45 <= y <= 135) or not self.can_edit(x, z):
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
        if z >= self.rn_map.get(x, -260) and (x, z) not in self.bridge_cells:
            if y <= Y_SEINE_BED:
                return "minecraft:gravel"
            if y <= Y_SEINE_WATER:
                return "minecraft:water"
            return "minecraft:air"
        if y <= Y_PARVIS_TOP:
            return "minecraft:smooth_sandstone" if (y == Y_PARVIS_TOP and -735 <= z <= -365 and x <= -1372) else ("minecraft:cobblestone" if y == Y_PARVIS_TOP else "minecraft:stone")
        return "minecraft:air"

    def build_wave1_seine_quai_rivoli_and_cour(self) -> None:
        """Excava el Sena con cajas /fill alineadas (strip_w=10), construye muelles, Pont des Arts/Carrousel Norte y pavimenta patios y calles."""
        w = "Wave1_Sena_Quai_Rivoli_y_Cour"

        # 1. Excavación rápida del Sena Sur (`z > rn_map[x] .. -240`) con sub-franjas X=10 dentro de cada forceload X=80
        covered: set[tuple[int, int]] = set()
        for s80 in range(F9A_XMIN, F9A_XMAX + 1, 80):
            s80_end = min(F9A_XMAX, s80 + 79)
            for sx0 in range(s80, s80_end + 1, 10):
                sx1 = min(s80_end, sx0 + 9)
                # Saltar celdas protegidas de Fase 8B en el extremo este
                rn_max = max(self.rn_map[x] for x in range(sx0, sx1 + 1))
                x_cut_ok = sx1 <= min(coligny_louvre_west_x(-240), coligny_louvre_west_x(rn_max))
                if x_cut_ok and rn_max + 1 <= F9A_ZMAX:
                    self.fill_boxes.append((sx0, 53, rn_max + 1, sx1, 63, F9A_ZMAX, "minecraft:air"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED + 1, rn_max + 1, sx1, Y_SEINE_WATER, F9A_ZMAX, "minecraft:water"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED, rn_max + 1, sx1, Y_SEINE_BED, F9A_ZMAX, "minecraft:gravel"))
                    for rx in range(sx0, sx1 + 1):
                        for rz in range(rn_max + 1, F9A_ZMAX + 1):
                            covered.add((rx, rz))

                for x in range(sx0, sx1 + 1):
                    rn = self.rn_map[x]
                    if self.can_edit(x, rn):
                        for y in range(53, Y_PARVIS_TOP + 1):
                            self.set_block(w, x, y, rn, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                        self.set_block(w, x, 64, rn, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")
                    for z in range(rn + 1, F9A_ZMAX + 1):
                        if not self.can_edit(x, z) or (x, z) in covered:
                            continue
                        for y in range(53, 64):
                            self.set_block(w, x, y, z, "minecraft:air")
                        for y in range(Y_SEINE_BED + 1, Y_SEINE_WATER + 1):
                            self.set_block(w, x, y, z, "minecraft:water")
                        self.set_block(w, x, Y_SEINE_BED, z, "minecraft:gravel")

        # 2. Tramos Norte de Pont des Arts (peatonal madera/acero) y Pont du Carrousel (piedra)
        # Pont des Arts (`(-1483,-368) -> (-1468,-240)`)
        for z in range(-368, F9A_ZMAX + 1):
            t = (z - (-368.0)) / (226.0)
            cx = -1483.0 + t * 23.0
            deck_y = 63 if z <= -360 else int(round(63 + 1.8 * math.sin(min(math.pi / 2, (z + 360) * 0.015))))
            for x in range(int(cx - 5), int(cx + 6)):
                if abs(x - cx) > 4.6:
                    continue
                self.bridge_cells.add((x, z))
                is_rail = abs(x - cx) >= 3.8
                self.set_block(w, x, deck_y, z, "minecraft:spruce_planks" if not is_rail else "minecraft:polished_basalt")
                self.set_block(w, x, deck_y + 1, z, "minecraft:iron_bars" if is_rail else "minecraft:air")
                if z % 28 == 0:
                    for y in range(Y_SEINE_BED, deck_y):
                        self.set_block(w, x, y, z, "minecraft:stone_bricks")

        # Pont du Carrousel (`X ~ -1990`, `Z = -290..-240`)
        for z in range(-292, F9A_ZMAX + 1):
            for x in range(-1999, -1980):
                self.bridge_cells.add((x, z))
                is_edge = x in (-1999, -1980)
                self.set_block(w, x, 63 if z <= -280 else 64, z, "minecraft:smooth_sandstone" if is_edge else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone"))
                self.set_block(w, x, 64 if z <= -280 else 65, z, "minecraft:sandstone_wall" if is_edge else "minecraft:air")
                if z >= -280 and (z % 24 in (0, 1, 2) or is_edge):
                    for y in range(Y_SEINE_WATER, 64):
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone")

        # 1B. Pavimento base (Cour Carrée / Napoléon / Rivoli) con cajas /fill X=10 alineadas en X=80
        cour_fill_xs: set[tuple[int, int]] = set()
        riv_fill_xs: set[tuple[int, int]] = set()
        for s80 in range(F9A_XMIN, F9A_XMAX + 1, 80):
            s80_end = min(F9A_XMAX, s80 + 79)
            for sx0 in range(s80, s80_end + 1, 10):
                sx1 = min(s80_end, sx0 + 9)
                if sx1 <= coligny_louvre_west_x(-850):
                    z_bot = min(self.rn_map[x] for x in range(sx0, sx1 + 1)) - 2
                    if -860 <= z_bot:
                        self.fill_boxes.append((sx0, Y_PARVIS_TOP, -860, sx1, Y_PARVIS_TOP, z_bot, "minecraft:smooth_sandstone"))
                        for rx in range(sx0, sx1 + 1):
                            for rz in range(-860, z_bot + 1):
                                cour_fill_xs.add((rx, rz))
                    # Calzada principal Rue de Rivoli con fill rápido (`andesite`)
                    z_r0 = max(-828, min(c[1] for c in self.rivoli_cells if sx0 <= c[0] <= sx1) + 4) if any(sx0 <= c[0] <= sx1 for c in self.rivoli_cells) else -818
                    z_r1 = min(-790, max(c[1] for c in self.rivoli_cells if sx0 <= c[0] <= sx1) - 4) if any(sx0 <= c[0] <= sx1 for c in self.rivoli_cells) else -795
                    if z_r1 >= z_r0:
                        self.fill_boxes.append((sx0, Y_PARVIS_TOP, z_r0, sx1, Y_PARVIS_TOP, z_r1, "minecraft:andesite"))
                        for rx in range(sx0, sx1 + 1):
                            for rz in range(z_r0, z_r1 + 1):
                                if (rx, rz) in self.road_cells:
                                    riv_fill_xs.add((rx, rz))

        # 3. Calles OSM + Explanada geométrica Cour Carrée / Cour Napoléon / Jardin du Carrousel (limpiar ejes traseros > -860)
        for x, z in self.road_cells:
            if z < -860 or not self.can_edit(x, z) or z >= self.rn_map[x]:
                continue
            is_center = ((x, z) in self.rivoli_cells) and ((x + z) % 7 == 0)
            if is_center:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_andesite")
            elif (x, z) not in riv_fill_xs:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")

        for x, z in self.walk_cells:
            if z < -860 or not self.can_edit(x, z) or z >= self.rn_map[x]:
                continue
            if (x, z) in self.cour_cells:
                # Parterres verdes del Jardin du Carrousel (X=-2325..-2190 y -2140..-1995)
                in_west_parterre = (-2325 <= x <= -2195) and (45 <= abs(z - CAR_CZ) <= 135)
                in_east_parterre = (-2135 <= x <= -2025) and (35 <= abs(z - CAR_CZ) <= 125)
                is_path = (abs(z - CAR_CZ) <= 14) or (abs(x - (-2260)) <= 4) or (abs(x - (-2080)) <= 4)
                if (in_west_parterre or in_east_parterre) and not is_path:
                    is_box = x in (-2325, -2195, -2135, -2025) or abs(z - CAR_CZ) in (35, 45, 125, 135)
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:grass_block")
                    if is_box:
                        self.set_block(w, x, 64, z, "minecraft:oak_leaves")
                    elif (x * 7 + z * 13) % 23 == 0:
                        self.set_block(w, x, 64, z, ("minecraft:poppy", "minecraft:cornflower", "minecraft:dandelion")[(x + z) % 3])
                else:
                    # Cuadrícula imperial francesa (solo líneas y acentos; relleno plano cubierto por fill_boxes)
                    is_grid = (x % 16 == 0) or (z % 16 == 0)
                    if is_grid:
                        self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:cut_sandstone")
                    elif (x, z) not in cour_fill_xs:
                        self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:end_stone_bricks")
            else:
                is_curb = any((x + dx, z + dz) in self.road_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                if is_curb:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:cut_sandstone")
                elif (x, z) not in cour_fill_xs:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:end_stone_bricks")

        # Estanques de agua reflectantes alrededor de la Pyramide (`pool_cells`) y fuente Cour Carrée
        for x, z in self.pool_cells:
            if not self.can_edit(x, z):
                continue
            is_rim = any((x + dx, z + dz) not in self.pool_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if is_rim:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_quartz")
                self.set_block(w, x, 64, z, "minecraft:smooth_quartz_slab")
            else:
                self.set_block(w, x, 62, z, "minecraft:polished_andesite")
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:water")

    def build_wave2_palais_du_louvre_and_pyramide(self) -> None:
        """
        Wave 2: Palais du Louvre completo (Cour Carrée + Columnata de Perrault + Pavillon de l'Horloge +
        alas Richelieu y Denon con Guichets transitables), La Pyramide + 3 mini-pirámides y Arc du Carrousel.
        """
        w = "Wave2_Palais_du_Louvre_y_Pyramide"

        # 1. ALAS DEL PALAIS DU LOUVRE SOBRE SUS POLÍGONOS IGN REALES
        for f_idx in sorted(LOUVRE_WINGS_IDXS):
            feat = self.ign_features[f_idx]
            h_raw = float((feat.get("properties") or {}).get("hauteur") or 26.0)
            cells = self._ign_cells(f_idx)
            if not cells:
                continue
            self.building_footprint |= cells

            is_cour_carree = (f_idx == 77)
            eave_y = min(92, max(80, int(round(64 + h_raw * 1.00))))
            ridge_y = min(104, eave_y + 8)

            for x, z in cells:
                # Pasajes transitables (Guichets reales de París + 4 ejes de la Cour Carrée)
                in_colonnade_pass = is_cour_carree and (-1425 <= x <= -1366 and -596 <= z <= -582)
                in_horloge_pass = is_cour_carree and (-1650 <= x <= -1600 and -596 <= z <= -582)
                in_cc_ns_pass = is_cour_carree and (-1514 <= x <= -1500 and (z <= -675 or z >= -500))
                in_richelieu_pass = (-1828 <= x <= -1812 and -790 <= z <= -640)
                in_carrousel_pass = (-2002 <= x <= -1982 and -795 <= z <= -290)
                in_tunnel = in_colonnade_pass or in_horloge_pass or in_cc_ns_pass or in_richelieu_pass or in_carrousel_pass

                d = 0 if any((x + dx, z + dz) not in cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))) else (
                    1 if any((x + dx, z + dz) not in cells for dx in (-2, 2) for dz in (-2, 2)) else 3
                )
                is_colonnade_east = is_cour_carree and (-1375 <= x <= -1368 and -725 <= z <= -455)
                # Techo mansarda pizarra + lucernarios / cúpula Pavillon de l'Horloge
                in_horloge_pav = (-1644 <= x <= -1616 and -606 <= z <= -572)
                in_flore_pav = (f_idx == 385) or (-2364 <= x <= -2338 and -335 <= z <= -302)
                roof_y = ridge_y + (9 if (in_horloge_pav or in_flore_pav) else (0 if d >= 2 else -4))
                self.set_block(w, x, roof_y, z, "minecraft:gold_block" if (in_horloge_pav and abs(z + 589) <= 2 and abs(x + 1630) <= 2) else ("minecraft:deepslate_tiles" if (x + z) % 2 else "minecraft:deepslate_bricks"))

                if in_tunnel:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_andesite" if (x + z) % 2 else "minecraft:smooth_sandstone")
                    self.set_block(w, x, 74, z, "minecraft:sea_lantern" if ((x + z) % 10 == 0) else "minecraft:cut_sandstone")
                    if d != 0:
                        continue
                    # Parte superior del muro encima del túnel abovedado
                    for y in range(75, eave_y + 1):
                        ry = y - 64
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone" if (y == eave_y or ry in (15, 22)) else ("minecraft:cyan_stained_glass" if (x + z) % 4 in (1, 2) else "minecraft:smooth_sandstone"))
                    continue

                if d != 0:
                    continue

                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                is_ns = (x, z + 1) not in cells or (x, z - 1) not in cells
                coord_h = x if is_ns else z
                win_col = (coord_h % 4 in (1, 2))
                for y in range(64, eave_y + 1):
                    ry = y - 64
                    if is_colonnade_east and (8 <= ry <= 21) and (z % 4 in (1, 2)):
                        # Columnata pareada de Perrault con galería sombreada atrás
                        self.set_block(w, x, y, z, "minecraft:air" if x >= -1371 else "minecraft:smooth_sandstone")
                    elif y == eave_y or ry in (7, 15, 23):
                        self.set_block(w, x, y, z, "minecraft:chiseled_sandstone" if y == eave_y else "minecraft:cut_sandstone")
                    elif ry <= 6:
                        self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if (win_col and 1 <= ry <= 5) else "minecraft:cut_sandstone")
                    else:
                        fy = (ry - 8) % 7
                        self.set_block(w, x, y, z, "minecraft:cyan_stained_glass" if (win_col and 1 <= fy <= 5) else "minecraft:smooth_sandstone")

        # 2. LA PYRAMIDE DU LOUVRE (`(-1820, -564)`, base 57x57 bloques, vértice Y=92) + 3 MINI-PIRÁMIDES
        self.building_footprint.add((PYR_CX, PYR_CZ))
        for dx in range(-PYR_HALF, PYR_HALF + 1):
            for dz in range(-PYR_HALF, PYR_HALF + 1):
                x, z = PYR_CX + dx, PYR_CZ + dz
                # Suelo interior transitable del vestíbulo bajo la Pyramide
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_quartz" if (dx + dz) % 4 == 0 else "minecraft:polished_andesite")
                layer = max(abs(dx), abs(dz))
                h_shell = PYR_HALF - layer  # 0 en borde -> 28 en vértice (Y=64..92)
                shell_y = 64 + h_shell
                # Puerta Este abierta hacia Cour Carrée (`dx == PYR_HALF` y `|dz| <= 4`, `shell_y <= 70`)
                if dx >= PYR_HALF - 4 and abs(dz) <= 4 and shell_y <= 69:
                    self.set_block(w, x, shell_y, z, "minecraft:air")
                else:
                    is_rib = (abs(dx) == abs(dz)) or (dx % 4 == 0) or (dz % 4 == 0) or (h_shell == 0)
                    blk = "minecraft:gold_block" if h_shell >= PYR_HALF else ("minecraft:smooth_quartz" if h_shell == 0 else ("minecraft:iron_bars" if is_rib else "minecraft:light_blue_stained_glass"))
                    self.set_block(w, x, shell_y, z, blk)

        # Iluminación interior nocturna bajo la Pyramide
        for lx, lz in ((-1828, -572), (-1812, -572), (-1828, -556), (-1812, -556)):
            self.set_block(w, lx, 64, lz, "minecraft:sea_lantern")

        # 3 Mini-pirámides alrededor (`(-1838,-518)`, `(-1842,-610)`, `(-1782,-564)`)
        for mx, mz in ((-1840, -522), (-1840, -606), (-1782, -564)):
            for dx in range(-4, 5):
                for dz in range(-4, 5):
                    ml = max(abs(dx), abs(dz))
                    self.set_block(w, mx + dx, 64 + (4 - ml), mz + dz, "minecraft:smooth_quartz" if ml == 4 else "minecraft:light_blue_stained_glass")

        # 3. ARC DE TRIOMPHE DU CARROUSEL (`(-2165, -539)`, 3 arcos E-O transitables + cuadriga dorada)
        for dx in range(-8, 9):
            for dz in range(-14, 15):
                x, z = CAR_CX + dx, CAR_CZ + dz
                self.building_footprint.add((x, z))
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                in_main_arch = abs(dz) <= 3
                in_side_arch = (7 <= abs(dz) <= 10)
                in_trans_arch = abs(dx) <= 2
                for y in range(64, 83):
                    ry = y - 64
                    open_main = in_main_arch and (ry <= 10 - (dz * dz) * 0.25)
                    open_side = in_side_arch and (ry <= 7 - ((abs(dz) - 8.5) ** 2) * 0.4)
                    open_trans = in_trans_arch and (ry <= 8 - (dx * dx) * 0.35)
                    if open_main or open_side or open_trans:
                        self.set_block(w, x, y, z, "minecraft:air")
                    elif ry == 13 or ry == 18:
                        self.set_block(w, x, y, z, "minecraft:chiseled_sandstone")
                    elif abs(dx) == 8 and abs(dz) in (5, 12) and 2 <= ry <= 12:
                        # 8 columnas de mármol rosado corintio + estatuas
                        self.set_block(w, x, y, z, "minecraft:smooth_quartz" if ry == 12 else "minecraft:cut_red_sandstone")
                    else:
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone" if ry >= 14 else "minecraft:smooth_sandstone")
        # Cuadriga de bronce y oro sobre el ático del Carrousel (`Y=83..89`)
        for dx in range(-2, 3):
            for dz in range(-4, 5):
                if (dx + dz) % 2 == 0 or abs(dz) <= 1:
                    self.set_block(w, CAR_CX + dx, 83, CAR_CZ + dz, "minecraft:oxidized_copper")
        for dy in range(84, 88):
            self.set_block(w, CAR_CX, dy, CAR_CZ, "minecraft:gold_block")
            for hz in (-3, -1, 1, 3):
                if dy <= 86:
                    self.set_block(w, CAR_CX - 2, dy, CAR_CZ + hz, "minecraft:gold_block")

    def build_wave3_rivoli_arcades_and_trees(self) -> dict[str, Any]:
        """Extruye bloques urbanos IGN al Norte de Rue de Rivoli (Arcades de Rivoli continuas) y arbolado Open Data."""
        w = "Wave3_Rivoli_Arcades_PalaisRoyal_y_Arboles"
        bldg_count = 0

        for f_idx, feat in enumerate(self.ign_features):
            if f_idx in HERO_SKIP_IDXS:
                continue
            props = feat.get("properties") or {}
            h_raw = float(props.get("hauteur") or 0.0)
            if 0.1 < h_raw < 4.5:
                continue
            cells = self._ign_cells(f_idx)
            # Limitar Wave 3 al frente urbano de las Arcades de Rivoli (`Z >= -828`) para mantener <= 680k vóxeles detalle
            cells = {
                (x, z)
                for (x, z) in cells
                if z >= -828
                and (x, z) not in self.road_cells
                and (x, z) not in self.cour_cells
                and (x, z) not in self.building_footprint
            }
            if len(cells) < 28:
                continue

            bldg_count += 1
            self.building_footprint |= cells
            h_m = h_raw if h_raw >= 6.0 else 20.0
            eave_y = min(98, max(78, int(round(64 + h_m * 1.35))))
            ridge_y = min(108, eave_y + 7)
            wall_blk = ("minecraft:smooth_sandstone", "minecraft:end_stone_bricks", "minecraft:cut_sandstone")[f_idx % 3]
            roof_blk = ("minecraft:deepslate_tiles", "minecraft:gray_terracotta", "minecraft:deepslate_brick_slab")[f_idx % 3]

            north_rivoli = any((cx, cz + dz) in self.rivoli_cells for (cx, cz) in cells for dz in (1, 2, 3)) and min(c[1] for c in cells) < -805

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
        trees_data = json.loads((DATA_DIR / "paris_trees_phase9a.json").read_text(encoding="utf-8")).get("results") or []
        lights_data = json.loads((DATA_DIR / "paris_lights_phase9a.json").read_text(encoding="utf-8")).get("results") or []

        placed_trees: list[tuple[int, int]] = []
        for rec in trees_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            tx, tz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not self.can_edit(tx, tz) or tz < -835 or tz >= self.rn_map.get(tx, -260) - 2:
                continue
            if (tx, tz) in self.building_footprint or (tx, tz) in self.road_cells or (tx, tz) in self.pool_cells:
                continue
            if abs(tx - PYR_CX) <= 35 and abs(tz - PYR_CZ) <= 35:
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
                            self.set_block(w, tx + dx, 70 + dy, tz + dz, "minecraft:birch_leaves")

        placed_lights: list[tuple[int, int]] = []
        for rec in lights_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not self.can_edit(lx, lz) or lz < -840 or lz >= self.rn_map.get(lx, -260) - 2:
                continue
            if (lx, lz) in self.building_footprint or (lx, lz) in self.road_cells or (lx, lz) in self.pool_cells:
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
        self.build_wave1_seine_quai_rivoli_and_cour()
        self.build_wave2_palais_du_louvre_and_pyramide()
        return self.build_wave3_rivoli_arcades_and_trees()

    def _is_walkable_at(self, x: int, feet_y: int, z: int) -> bool:
        if self.get_block(x, feet_y - 1, z) in NON_SOLID:
            return False
        if self.get_block(x, feet_y, z) != "minecraft:air" or self.get_block(x, feet_y + 1, z) != "minecraft:air":
            return False
        return True

    def verify_bfs_3d(self) -> tuple[bool, dict[str, Any]]:
        """BFS 3D peatonal desde el empalme Fase 8B (-1322, 64, -782) atravesando Columnata, Cour Carrée, Pyramide y Carrousel."""
        start = (-1322, 64, -782)
        if not self._is_walkable_at(*start):
            start = (-1340, 64, -782)
        raw_targets = {
            "Colonnade_Arco_Este": (-1372, 64, -589),
            "Cour_Carree_Centro": (-1486, 64, -589),
            "Pyramide_Interior": (PYR_CX, 64, PYR_CZ),
            "Guichet_Rivoli_Norte": (-1820, 64, -760),
            "Arc_du_Carrousel": (CAR_CX, 64, CAR_CZ),
            "Jardin_Carrousel_Oeste": (-2330, 64, -550),
            "Quai_Francois_Mitterrand": (-1840, 64, -304),
            "Rivoli_Empalme_9B": (-2333, 64, -814),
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
                if not (F9A_XMIN <= nx <= F9A_XMAX and F9A_ZMIN <= nz <= F9A_ZMAX):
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
        w_img, h_img = 2100, 1180
        img = Image.new("RGB", (w_img, h_img), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 16)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 12)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        pw = F9A_XMAX - F9A_XMIN + 1
        ph = F9A_ZMAX - F9A_ZMIN + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (32, 42, 34)
        for x in range(F9A_XMIN, F9A_XMAX + 1):
            rn = self.rn_map[x]
            for z in range(rn, F9A_ZMAX + 1):
                top[z - F9A_ZMIN, x - F9A_XMIN] = (36, 98, 166)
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
            top[z - F9A_ZMIN, x - F9A_XMIN] = tuple(min(255, int(v * shade)) for v in c)

        sc = 1.25
        top_im = Image.fromarray(top).resize((int(pw * sc), int(ph * sc)), Image.Resampling.NEAREST)
        img.paste(top_im, (40, 96))
        draw.rectangle([38, 94, 40 + top_im.width + 2, 96 + top_im.height + 2], outline=(102, 224, 255), width=2)
        for nm, info in bfs["targets"].items():
            tx, _, tz = info["pos"]
            cx_d = int(40 + (tx - F9A_XMIN) * sc)
            cy_d = int(96 + (tz - F9A_ZMIN) * sc)
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 7, cy_d - 7), nm, fill=(245, 250, 255), font=f_sm)

        # Alzado Sur del Eje Histórico en Cour Napoléon: Arc du Carrousel + Pyramide + Pavillon Horloge (-2200..-1600)
        rx0, rx1, ry0, ry1 = -2200, -1600, 62, 118
        ax_arr = np.zeros((ry1 - ry0 + 1, rx1 - rx0 + 1, 3), dtype=np.uint8)
        ax_arr[:, :] = (18, 26, 38)
        for x in range(rx0, rx1 + 1):
            for y in range(ry0, ry1 + 1):
                for z in range(-515, -620, -1):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        ax_arr[ry1 - y, x - rx0] = BLOCK_RGB.get(blk, (215, 200, 165))
                        break
        ax_im = Image.fromarray(ax_arr).resize((min(680, rx1 - rx0 + 1), (ry1 - ry0 + 1) * 4), Image.Resampling.NEAREST)
        rx = 40 + top_im.width + 26
        img.paste(ax_im, (rx, 140))
        draw.rectangle([rx - 2, 138, rx + ax_im.width + 2, 140 + ax_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((rx, 114), "Perfil Axe Historique: Arc du Carrousel -> La Pyramide -> Cour Carrée", fill=(245, 210, 120), font=f_sm)

        draw.text((40, 18), "PARIS MONUMENTAL (1.5:1) — FASE 9A: PALAIS DU LOUVRE, COUR CARRÉE, LA PYRAMIDE, ARC DU CARROUSEL & RIVOLI", fill=(248, 232, 182), font=f_hdr)
        draw.text((40, 48), f"Edificios IGN: {counts['buildings']} (+Palais du Louvre 13 cuerpos) | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}", fill=(135, 220, 250), font=f_sub)
        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase9ALouvreBuilder, batch_size: int = 16384, wave_delay: float = 0.15) -> int:
    mc_bridge.request_json("/mcp/health")
    total_sent = 0
    strip_w = 40
    for sx0 in range(F9A_XMIN, F9A_XMAX + 1, strip_w):
        sx1 = min(F9A_XMAX, sx0 + strip_w - 1)
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} {F9A_ZMIN} {sx1} {F9A_ZMAX}"})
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
            "Wave1_Sena_Quai_Rivoli_y_Cour",
            "Wave2_Palais_du_Louvre_y_Pyramide",
            "Wave3_Rivoli_Arcades_PalaisRoyal_y_Arboles",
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
        raise RuntimeError(f"Fallo /mcp/save al final de Fase 9A: {save_res}")
    print(f"=== FASE 9A COMPLETADA EN VIVO: {total_sent:,} bloques (incl. cauce fill) + /mcp/save FLUSH OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 9A: Palais du Louvre, La Pyramide y Carrousel.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true")
    grp.add_argument("--live", action="store_true")
    args = parser.parse_args()

    builder = Phase9ALouvreBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)
    print("=" * 80)
    print(f"FASE 9A OFFLINE VALIDADA | Edificios IGN: {counts['buildings']} | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:30s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)
    if not all_ok:
        raise RuntimeError("Fallo BFS 3D en Fase 9A.")
    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
