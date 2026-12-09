#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 4A: Extensión Espacial Norte
(Rue d'Arcole -> Gran Brazo del Sena -> Pont d'Arcole y Pont Notre-Dame ->
Place de l'Hôtel de Ville, Fuentes, Entorno IGN y Reserva del Palais Hôtel de Ville).

Empalme continuo al bloque con Fase 3 en `Z = -180` (sin modificar `Z >= -179`).
Deja la parcela exacta del Palais de l'Hôtel de Ville (`IGN[20]`, X=94..237, Z=-742..-517)
pavimentada y delimitada para su reconstrucción arquitectónica fiel en Fase 4B.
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
from paris_coords import SCALE, Y_PARVIS_TOP, Y_SEINE_BED, Y_SEINE_WATER, latlon_to_mc  # noqa: E402

VALID_BLOCKS = _P3_VALID | {
    "minecraft:gravel",
    "minecraft:spruce_trapdoor",
    "minecraft:bookshelf",
    "minecraft:gold_block",
    "minecraft:oxidized_copper",
    "minecraft:weathered_copper",
}
BLOCK_RGB = {
    **_P3_RGB,
    "minecraft:gravel": (126, 122, 118),
    "minecraft:spruce_trapdoor": (112, 78, 44),
    "minecraft:bookshelf": (162, 120, 74),
    "minecraft:gold_block": (246, 208, 64),
    "minecraft:oxidized_copper": (78, 170, 136),
    "minecraft:weathered_copper": (106, 148, 118),
}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

PREVIEW_PATH = PARIS_DIR / "phase4a_space_preview.png"

# Dominio continuo Norte de Fase 4A (empalma exacto en Z=-180 con Fase 3)
F4_XMIN, F4_XMAX = -242, 285
F4_ZMIN, F4_ZMAX = -760, -180

# Parcela exacta reservada del Palais de l'Hôtel de Ville (IGN feature 20)
HDV_PALACE_IGN_IDX = 20
HDV_RESERVE_BOX = (94, 237, -742, -517)

# Esplanade Place de l'Hôtel de Ville
PLACE_HDV_BOX = (-15, 93, -744, -490)

# Polilíneas reales OSM del Gran Brazo del Sena (Île de la Cité Norte vs Rive Droite Sur)
GRAND_SEINE_SOUTH_BANK = [
    (-245.0, -330.0),
    (-225.2, -333.7),
    (-195.8, -335.6),
    (-183.2, -334.8),
    (-89.9, -344.0),
    (-54.3, -346.1),
    (13.9, -334.4),
    (51.3, -333.3),
    (57.4, -326.8),
    (97.5, -323.9),
    (139.0, -305.2),
    (168.1, -297.9),
    (177.9, -290.5),
    (269.3, -232.2),
    (288.0, -214.0),
]

GRAND_SEINE_NORTH_BANK = [
    (-245.0, -469.5),
    (-194.1, -470.9),
    (-142.3, -465.9),
    (-89.4, -459.8),
    (-58.0, -457.7),
    (24.1, -457.0),
    (53.0, -455.4),
    (109.6, -438.9),
    (123.9, -436.1),
    (215.0, -424.7),
    (228.0, -410.1),
    (255.0, -406.3),
    (288.0, -395.0),
]


def interp_z(x: float, pts: list[tuple[float, float]]) -> float:
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            t = (x - x0) / max(1e-6, x1 - x0)
            return z0 + t * (z1 - z0)
    return pts[-1][1]


def bank_north_of_river(x: float) -> int:
    """Borde Rive Droite del Gran Brazo (valores más negativos de Z)."""
    return int(round(interp_z(x, GRAND_SEINE_NORTH_BANK)))


def bank_south_of_river(x: float) -> int:
    """Borde Île de la Cité del Gran Brazo (valores menos negativos de Z)."""
    return int(round(interp_z(x, GRAND_SEINE_SOUTH_BANK)))


def on_f4_bridge(x: int, z: int) -> bool:
    if 14 <= x <= 52 and -466 <= z <= -328:
        return True  # Pont d'Arcole
    if -228 <= x <= -190 and -478 <= z <= -328:
        return True  # Pont Notre-Dame
    return False


class Phase4ASpaceBuilder:
    def __init__(self) -> None:
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.building_footprint: dict[tuple[int, int], tuple[int, str]] = {}
        self.hdv_palace_cells: set[tuple[int, int]] = set()

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque inválido: {block}")
        pos = (int(x), int(y), int(z))
        self.waves.setdefault(wave, {})[pos] = block
        self.voxels[pos] = block

    def get_block(self, x: int, y: int, z: int) -> str:
        pos = (x, y, z)
        if pos in self.voxels:
            return self.voxels[pos]
        if F4_XMIN <= x <= F4_XMAX and F4_ZMIN <= z <= F4_ZMAX:
            zn = bank_north_of_river(x)
            zs = bank_south_of_river(x)
            if (zn + 5) <= z <= (zs - 5):
                if y == 46:
                    return "minecraft:gravel" if (x + z) % 2 == 0 else "minecraft:stone"
                if 47 <= y <= 52:
                    return "minecraft:water"
                if 53 <= y <= 63:
                    return "minecraft:air"
        if y <= 0:
            return "minecraft:bedrock"
        if y <= 56:
            return "minecraft:stone"
        if y <= 61:
            return "minecraft:dirt"
        if y <= 63:
            return "minecraft:grass_block"
        return "minecraft:air"

    def build_wave1_grand_bras_and_quais(self) -> None:
        """Gran Brazo del Sena: canal navegable (fills rápidos), muelle bajo Y=54, escaleras y bouquinistes."""
        w = "Wave1_Grand_Bras_Seine_y_Quais"

        # Agrupamos la masa interior del canal en tiras X de 16 bloques para usar ~99 fills nativos ultrarrápidos
        for gx0 in range(F4_XMIN, F4_XMAX + 1, 16):
            gx1 = min(F4_XMAX, gx0 + 15)
            z_in_n = max(bank_north_of_river(x) + 5 for x in range(gx0, gx1 + 1))
            z_in_s = min(bank_south_of_river(x) - 5 for x in range(gx0, gx1 + 1))
            if z_in_s >= z_in_n:
                self.fill_boxes.append((gx0, 53, z_in_n, gx1, 63, z_in_s, "minecraft:air"))
                self.fill_boxes.append((gx0, 47, z_in_n, gx1, 52, z_in_s, "minecraft:water"))
                self.fill_boxes.append((gx0, 46, z_in_n, gx1, 46, z_in_s, "minecraft:gravel"))

            # Borde curvo fino que queda fuera de la caja inscrita -> Wave1 set_blocks
            for x in range(gx0, gx1 + 1):
                z_ch0 = bank_north_of_river(x) + 5
                z_ch1 = bank_south_of_river(x) - 5
                for z in range(z_ch0, z_ch1 + 1):
                    if z_in_s >= z_in_n and z_in_n <= z <= z_in_s:
                        continue
                    self.set_block(w, x, 46, z, "minecraft:gravel")
                    for y in range(47, 53):
                        self.set_block(w, x, y, z, "minecraft:water")
                    for y in range(53, 64):
                        self.set_block(w, x, y, z, "minecraft:air")

        # Franjas X de detalle de orillas, muelles bajos, muros y parapetos
        for x in range(F4_XMIN, F4_XMAX + 1):
            zn = bank_north_of_river(x)  # Rive Droite (-470..-395)
            zs = bank_south_of_river(x)  # Ile de la Cite (-346..-214)

            # Muelle bajo norte (Rive Droite Berges zn+1..zn+4, Y=54) y muro alto zn
            for z in range(zn + 1, zn + 5):
                for y in range(55, 64):
                    self.set_block(w, x, y, z, "minecraft:air")
                self.set_block(w, x, 54, z, "minecraft:polished_andesite" if (x + z) % 3 else "minecraft:stone_bricks")
                self.set_block(w, x, 53, z, "minecraft:stone_bricks")
                self.set_block(w, x, 52, z, "minecraft:stone_bricks")
            # Muelle bajo sur (Ile de la Cite zs-4..zs-1, Y=54)
            for z in range(zs - 4, zs):
                for y in range(55, 64):
                    self.set_block(w, x, y, z, "minecraft:air")
                self.set_block(w, x, 54, z, "minecraft:polished_andesite" if (x + z) % 3 else "minecraft:stone_bricks")
                self.set_block(w, x, 53, z, "minecraft:stone_bricks")
                self.set_block(w, x, 52, z, "minecraft:stone_bricks")

            # Muros de contención y parapetos altos Y=64 (abiertos en puentes)
            in_bridge = (16 <= x <= 50) or (-226 <= x <= -192)
            in_stair_n = (64 <= x <= 74)
            in_stair_s = (-14 <= x <= -4)
            for y in range(53, 64):
                self.set_block(w, x, y, zn, "minecraft:stone_bricks" if y % 3 else "minecraft:smooth_sandstone")
                self.set_block(w, x, y, zs, "minecraft:stone_bricks" if y % 3 else "minecraft:smooth_sandstone")
            if not in_bridge and not in_stair_n:
                self.set_block(w, x, 64, zn, "minecraft:smooth_sandstone_slab" if x % 8 else "minecraft:smooth_sandstone")
            if not in_bridge and not in_stair_s:
                self.set_block(w, x, 64, zs, "minecraft:smooth_sandstone_slab" if x % 8 else "minecraft:smooth_sandstone")

            # Aceras altas ribereñas (Quai de Gesvres / Quai aux Fleurs)
            for z in range(zn - 6, zn):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if z >= zn - 3 else "minecraft:andesite")
            for z in range(zs + 1, zs + 7):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if z <= zs + 3 else "minecraft:andesite")

        # Escalinatas practicables bajando a los Berges de Seine (Norte X=64..73, Sur X=-14..-5)
        for step in range(10):
            # Norte: baja avanzando en +X por z = bank_north + 1..4
            tx = 64 + step
            bzn = bank_north_of_river(tx)
            top_y = 63 - step
            for z in range(bzn, bzn + 4):
                for y in range(53, top_y + 1):
                    self.set_block(w, tx, y, z, "minecraft:stone_bricks")
                self.set_block(w, tx, top_y, z, "minecraft:smooth_sandstone")
                for y in range(top_y + 1, 65):
                    self.set_block(w, tx, y, z, "minecraft:air")
            # Sur: baja avanzando en +X por z = bank_south - 3..0
            sx = -14 + step
            bzs = bank_south_of_river(sx)
            for z in range(bzs - 3, bzs + 1):
                for y in range(53, top_y + 1):
                    self.set_block(w, sx, y, z, "minecraft:stone_bricks")
                self.set_block(w, sx, top_y, z, "minecraft:smooth_sandstone")
                for y in range(top_y + 1, 65):
                    self.set_block(w, sx, y, z, "minecraft:air")

        # Puestos verdes de Bouquinistes en Quai aux Fleurs (Sur) y Quai de l'Hôtel de Ville (Norte)
        for bx in [-115, -90, -65, -40, 82, 108]:
            bzs = bank_south_of_river(bx) + 1
            for dx in range(5):
                self.set_block(w, bx + dx, 64, bzs, "minecraft:green_terracotta")
                self.set_block(w, bx + dx, 65, bzs, "minecraft:bookshelf" if 1 <= dx <= 3 else "minecraft:green_terracotta")
                self.set_block(w, bx + dx, 66, bzs, "minecraft:spruce_trapdoor")
        for bx in [-140, -110, -80, 90, 120]:
            bzn = bank_north_of_river(bx) - 1
            for dx in range(5):
                self.set_block(w, bx + dx, 64, bzn, "minecraft:green_terracotta")
                self.set_block(w, bx + dx, 65, bzn, "minecraft:bookshelf" if 1 <= dx <= 3 else "minecraft:green_terracotta")
                self.set_block(w, bx + dx, 66, bzn, "minecraft:spruce_trapdoor")

    def _build_grand_bridge(
        self,
        wave: str,
        x0: int,
        x1: int,
        z0: int,
        z1: int,
        is_metal_single_arch: bool,
    ) -> None:
        z_mid = (z0 + z1) / 2.0
        half_span = max(1.0, (z1 - z0) / 2.0)

        for z in range(z0, z1 + 1):
            t = abs(z - z_mid) / half_span
            # Tablero suavemente arqueado: Y=63 en estribos -> Y=66 en centro (pasos de 1 bl)
            deck_y = 63 + int(round(3.0 * (1.0 - t * t)))
            if is_metal_single_arch:
                # Pont d'Arcole: único gran arco metálico rebajado de extremo a extremo
                arch_y = 54 + int(round(9.0 * (1.0 - t * t)))
                in_pier = t > 0.92
            else:
                # Pont Notre-Dame: 3 arcos clásicos con 2 pilas en el río
                phase = abs(((t * 1.5) % 1.0) - 0.5) * 2.0  # 3 arcos
                in_pier = (0.31 <= t <= 0.37) or (t > 0.92)
                arch_y = 53 if in_pier else 56 + int(round(6.0 * (1.0 - phase * phase)))

            for x in range(x0, x1 + 1):
                is_edge = x in (x0, x1)
                is_sidewalk = (x <= x0 + 4) or (x >= x1 - 4)
                if in_pier:
                    for y in range(47, deck_y + 1):
                        self.set_block(wave, x, y, z, "minecraft:stone_bricks" if y < 61 else "minecraft:smooth_sandstone")
                else:
                    for y in range(53, arch_y):
                        self.set_block(wave, x, y, z, "minecraft:air")
                    for y in range(arch_y, deck_y):
                        if is_edge:
                            blk = "minecraft:oxidized_copper" if is_metal_single_arch else "minecraft:smooth_sandstone"
                            self.set_block(wave, x, y, z, blk)
                        else:
                            blk = "minecraft:polished_deepslate" if is_metal_single_arch else "minecraft:stone_bricks"
                            self.set_block(wave, x, y, z, blk)

                if is_edge:
                    self.set_block(wave, x, deck_y, z, "minecraft:smooth_sandstone")
                    self.set_block(wave, x, deck_y + 1, z, "minecraft:iron_bars" if z % 8 else "minecraft:stone_brick_wall")
                    if z % 16 == 0:
                        self.set_block(wave, x, deck_y + 2, z, "minecraft:deepslate_brick_wall")
                        self.set_block(wave, x, deck_y + 3, z, "minecraft:lantern")
                elif is_sidewalk:
                    self.set_block(wave, x, deck_y, z, "minecraft:smooth_sandstone")
                    for cy in range(deck_y + 1, deck_y + 5):
                        self.set_block(wave, x, cy, z, "minecraft:air")
                else:
                    self.set_block(wave, x, deck_y, z, "minecraft:andesite" if (x + z) % 2 == 0 else "minecraft:cobblestone")
                    for cy in range(deck_y + 1, deck_y + 5):
                        self.set_block(wave, x, cy, z, "minecraft:air")

        # Rampa limpia en ambos estribos (Y=63)
        for z_end in (z0 - 1, z1 + 1):
            for x in range(x0 + 1, x1):
                self.set_block(wave, x, Y_PARVIS_TOP, z_end, "minecraft:smooth_sandstone")
                self.set_block(wave, x, 64, z_end, "minecraft:air")

    def build_wave2_bridges(self) -> None:
        w = "Wave2_Pont_d_Arcole_y_Pont_Notre_Dame"
        self._build_grand_bridge(w, 16, 50, -460, -332, is_metal_single_arch=True)     # Pont d'Arcole
        self._build_grand_bridge(w, -226, -192, -472, -332, is_metal_single_arch=False)  # Pont Notre-Dame

    def build_wave3_streets_place_hdv_and_reserve(self) -> None:
        """Pavimenta Place de l'Hôtel de Ville, 2 fuentes monumentales y reserva exacta del Palais."""
        w = "Wave3_Calles_Place_HDV_y_Reserva_Palais"

        # 1. Cargar polígono exacto IGN[20] del Palais de l'Hôtel de Ville
        ign = json.loads((DATA_DIR / "ign_bdtopo_hotel_de_ville.geojson").read_text(encoding="utf-8"))
        feats = ign.get("features") or []
        f_hdv = feats[HDV_PALACE_IGN_IDX]
        coords = f_hdv["geometry"]["coordinates"]
        poly = coords if f_hdv["geometry"]["type"] == "Polygon" else coords[0]
        outer = [latlon_to_mc(c[1], c[0]) for c in poly[0] if len(c) >= 2]
        for x in range(HDV_RESERVE_BOX[0], HDV_RESERVE_BOX[1] + 1):
            for z in range(HDV_RESERVE_BOX[2], HDV_RESERVE_BOX[3] + 1):
                if point_in_ring(x + 0.5, z + 0.5, outer):
                    self.hdv_palace_cells.add((x, z))
                    # Plataforma limpia de reserva Y=63
                    is_edge = not point_in_ring(x + 1.5, z + 0.5, outer) or not point_in_ring(x - 0.5, z + 0.5, outer) or not point_in_ring(x + 0.5, z + 1.5, outer) or not point_in_ring(x + 0.5, z - 0.5, outer)
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:end_stone_bricks" if is_edge else "minecraft:smooth_sandstone")

        # 2. Gran Explanada de Place de l'Hôtel de Ville (X=-15..93, Z=-744..bank_north)
        px0, px1, pz0, pz1 = PLACE_HDV_BOX
        for x in range(px0, px1 + 1):
            bn = bank_north_of_river(x)
            for z in range(pz0, min(pz1 + 1, bn - 5)):
                if (x, z) in self.hdv_palace_cells:
                    continue
                on_grid = (x % 16 == 0) or (z % 16 == 0)
                on_axis = (-634 <= z <= -622) or (34 <= x <= 44 and z <= -490)
                if on_axis:
                    blk = "minecraft:end_stone_bricks" if (x + z) % 2 else "minecraft:smooth_sandstone"
                elif on_grid:
                    blk = "minecraft:polished_andesite"
                else:
                    blk = "minecraft:smooth_sandstone" if (x * 7 + z * 11) % 19 else "minecraft:sandstone"
                self.set_block(w, x, Y_PARVIS_TOP, z, blk)

        # Dos grandes fuentes monumentales en la Place de l'Hôtel de Ville (X=52, Z=-688 y Z=-568)
        for fx, fz in [(52, -688), (52, -568)]:
            for dx in range(-7, 8):
                for dz in range(-7, 8):
                    d = math.hypot(dx, dz)
                    if 5.6 <= d <= 7.0:
                        self.set_block(w, fx + dx, 64, fz + dz, "minecraft:smooth_sandstone_slab")
                        self.set_block(w, fx + dx, 63, fz + dz, "minecraft:polished_andesite")
                    elif d < 5.6:
                        self.set_block(w, fx + dx, 63, fz + dz, "minecraft:water")
            # Vaso central en bronce patinado + iluminacion
            for y in range(64, 69):
                rng = 2 if y <= 65 else 1
                for dx in range(-rng, rng + 1):
                    for dz in range(-rng, rng + 1):
                        if abs(dx) + abs(dz) <= rng:
                            self.set_block(w, fx + dx, y, fz + dz, "minecraft:oxidized_copper" if y >= 66 else "minecraft:polished_andesite")
            self.set_block(w, fx, 69, fz, "minecraft:sea_lantern")
            self.set_block(w, fx, 70, fz, "minecraft:gold_block")

    def build_wave4_ign_surroundings_and_trees(self) -> dict[str, Any]:
        """Extrude edificios IGN reales al norte de Z=-180 (excluyendo Palais Hôtel de Ville), calles, árboles y farolas."""
        w = "Wave4_Entorno_IGN_y_Arbolado"
        ign = json.loads((DATA_DIR / "ign_bdtopo_hotel_de_ville.geojson").read_text(encoding="utf-8"))
        feats = ign.get("features") or []

        bldg_count = 0
        for f_idx, feat in enumerate(feats):
            if f_idx == HDV_PALACE_IGN_IDX:
                continue  # Reservado limpio para Fase 4B
            props = feat.get("properties") or {}
            h_raw = float(props.get("hauteur") or 0.0)
            if 0.1 < h_raw < 4.5:
                continue
            geom = feat.get("geometry") or {}
            gtype = geom.get("type")
            coords = geom.get("coordinates") or []
            polys = [coords] if gtype == "Polygon" and coords else (coords if gtype == "MultiPolygon" else [])

            for p_idx, poly in enumerate(polys):
                if not poly or len(poly[0]) < 3:
                    continue
                outer = [latlon_to_mc(c[1], c[0]) for c in poly[0] if len(c) >= 2]
                holes = [[latlon_to_mc(c[1], c[0]) for c in r if len(c) >= 2] for r in poly[1:] if len(r) >= 3]
                xs = [p[0] for p in outer]
                zs = [p[1] for p in outer]
                x0, x1 = max(F4_XMIN, int(math.floor(min(xs)))), min(F4_XMAX, int(math.ceil(max(xs))))
                z0, z1 = max(F4_ZMIN, int(math.floor(min(zs)))), min(F4_ZMAX, int(math.ceil(max(zs))))
                if x1 <= x0 or z1 <= z0:
                    continue

                cells: set[tuple[int, int]] = set()
                for x in range(x0, x1 + 1):
                    bn = bank_north_of_river(x)
                    bs = bank_south_of_river(x)
                    for z in range(z0, z1 + 1):
                        if (bn - 3) <= z <= (bs + 3):
                            continue
                        if on_f4_bridge(x, z) or (x, z) in self.hdv_palace_cells:
                            continue
                        if PLACE_HDV_BOX[0] <= x <= PLACE_HDV_BOX[1] and PLACE_HDV_BOX[2] <= z <= PLACE_HDV_BOX[3]:
                            continue
                        if not point_in_ring(x + 0.5, z + 0.5, outer):
                            continue
                        if any(point_in_ring(x + 0.5, z + 0.5, hole) for hole in holes):
                            continue
                        cells.add((x, z))

                if len(cells) < 35:
                    continue
                bldg_count += 1
                h_m = h_raw if h_raw >= 4.5 else 18.0
                total_h = max(12, min(40, int(round(h_m * SCALE))))
                eave_y = 64 + max(9, int(round(total_h * 0.72)))
                ridge_y = 64 + total_h

                # Paleta parisina alternada
                var = (f_idx + p_idx) % 3
                wall_a = ("minecraft:smooth_sandstone", "minecraft:cut_sandstone", "minecraft:sandstone")[var]
                cornice = ("minecraft:end_stone_bricks", "minecraft:quartz_block", "minecraft:end_stone_bricks")[var]
                roof = ("minecraft:polished_deepslate", "minecraft:light_gray_concrete", "minecraft:gray_concrete")[var]
                glass = ("minecraft:light_blue_stained_glass", "minecraft:cyan_stained_glass", "minecraft:tinted_glass")[var]
                awning = ("minecraft:blue_terracotta", "minecraft:red_terracotta", "minecraft:green_terracotta")[var]

                edge = {
                    (x, z) for (x, z) in cells
                    if any((x + dx, z + dz) not in cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                }
                depth: dict[tuple[int, int], int] = {c: 0 for c in edge}
                dq = deque(edge)
                while dq:
                    cx, cz = dq.popleft()
                    d = depth[(cx, cz)]
                    if d >= 6:
                        continue
                    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        nb = (cx + dx, cz + dz)
                        if nb in cells and nb not in depth:
                            depth[nb] = d + 1
                            dq.append(nb)

                for (x, z) in cells:
                    self.building_footprint[(x, z)] = (ridge_y, wall_a)
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                    d = depth.get((x, z), 6)
                    roof_h = min(ridge_y, eave_y + min(d, 5) * max(1, (ridge_y - eave_y) // 4))
                    self.set_block(w, x, roof_h, z, roof)
                    if d == 2 and (x + z) % 8 == 0 and roof_h + 1 <= ridge_y + 1:
                        self.set_block(w, x, roof_h + 1, z, glass)
                    if d != 0:
                        continue
                    coord_h = (x if ((x + 1, z) not in cells or (x - 1, z) not in cells) else 0) + (
                        z if ((x, z + 1) not in cells or (x, z - 1) not in cells) else 0
                    )
                    win_col = (coord_h % 4 in (1, 2))
                    for y in range(64, eave_y + 1):
                        ry = y - 64
                        if y == eave_y or ry in (6, 12, 24):
                            self.set_block(w, x, y, z, cornice)
                        elif ry <= 5:
                            self.set_block(w, x, y, z, glass if (win_col and 1 <= ry <= 4) else awning)
                        else:
                            fy = (ry - 7) % 6
                            self.set_block(w, x, y, z, glass if (win_col and 1 <= fy <= 4) else wall_a)

                    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        nx, nz = x + dx, z + dz
                        if (nx, nz) in cells or on_f4_bridge(nx, nz):
                            continue
                        if eave_y >= 74:
                            self.set_block(w, nx, 69, nz, awning if (x + z) % 3 else "minecraft:white_concrete")
                        for by in (77, 89):
                            if by < eave_y - 2:
                                self.set_block(w, nx, by, nz, cornice if (x + z) % 2 == 0 else "minecraft:smooth_sandstone_slab")
                                self.set_block(w, nx, by + 1, nz, "minecraft:iron_bars")

        # Pavimentado urbano de calles (Rue d'Arcole, Quais, Avenue Victoria, Rue de Rivoli sur)
        for x in range(F4_XMIN, F4_XMAX + 1):
            bn = bank_north_of_river(x)
            bs = bank_south_of_river(x)
            for z in range(F4_ZMIN, F4_ZMAX + 1):
                if (bn - 3) <= z <= (bs + 3) or on_f4_bridge(x, z):
                    continue
                if (x, z) in self.building_footprint or (x, z) in self.hdv_palace_cells:
                    continue
                if PLACE_HDV_BOX[0] <= x <= PLACE_HDV_BOX[1] and PLACE_HDV_BOX[2] <= z <= PLACE_HDV_BOX[3]:
                    continue
                near = any((x + dx, z + dz) in self.building_footprint for dx in range(-3, 4) for dz in range(-3, 4) if abs(dx) + abs(dz) <= 4)
                blk = "minecraft:smooth_sandstone" if near else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")
                self.set_block("Wave3_Calles_Place_HDV_y_Reserva_Palais", x, Y_PARVIS_TOP, z, blk)

        # Árboles y farolas reales (paris_trees_hdv.json y paris_lights_hdv.json)
        trees_data = json.loads((DATA_DIR / "paris_trees_hdv.json").read_text(encoding="utf-8")).get("results") or []
        lights_data = json.loads((DATA_DIR / "paris_lights_hdv.json").read_text(encoding="utf-8")).get("results") or []

        placed_trees: list[tuple[int, int]] = []
        for rec in trees_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            tx, tz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (F4_XMIN + 4 <= tx <= F4_XMAX - 4 and F4_ZMIN + 4 <= tz <= F4_ZMAX - 4):
                continue
            bn, bs = bank_north_of_river(tx), bank_south_of_river(tx)
            if (bn - 3) <= tz <= (bs + 3) or on_f4_bridge(tx, tz):
                continue
            if (tx, tz) in self.building_footprint or (tx, tz) in self.hdv_palace_cells:
                continue
            if any((tx + dx, tz + dz) in self.building_footprint for dx in range(-3, 4) for dz in range(-3, 4)):
                continue
            # Mantener libre eje central visual de Place de l'Hôtel de Ville y fuentes
            if 26 <= tx <= 64 and -710 <= tz <= -540:
                continue
            if any(math.hypot(tx - ox, tz - oz) < 11.0 for ox, oz in placed_trees):
                continue
            placed_trees.append((tx, tz))
            hm = float(rec.get("hauteurenm") or 10.0)
            top_y = max(70, min(76, int(round(64 + hm * 0.7))))
            self.set_block(w, tx, Y_PARVIS_TOP, tz, "minecraft:grass_block")
            for y in range(64, top_y - 2):
                self.set_block(w, tx, y, tz, "minecraft:oak_log")
            cy = top_y - 1
            for dx in range(-3, 4):
                for dz in range(-3, 4):
                    for dy in range(-2, 3):
                        if dx * dx + dz * dz + (dy * 1.3) ** 2 <= 9.0 and not (dx == 0 and dz == 0 and dy < 1):
                            self.set_block(w, tx + dx, cy + dy, tz + dz, "minecraft:birch_leaves")

        placed_lights: list[tuple[int, int]] = []
        for rec in lights_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (F4_XMIN + 2 <= lx <= F4_XMAX - 2 and F4_ZMIN + 2 <= lz <= F4_ZMAX - 2):
                continue
            bn, bs = bank_north_of_river(lx), bank_south_of_river(lx)
            if (bn - 1) <= lz <= (bs + 1) or on_f4_bridge(lx, lz):
                continue
            if (lx, lz) in self.building_footprint or (lx, lz) in self.hdv_palace_cells:
                continue
            if any(math.hypot(lx - ox, lz - oz) < 16.0 for ox, oz in placed_lights):
                continue
            if any(math.hypot(lx - tx, lz - tz) < 4.0 for tx, tz in placed_trees):
                continue
            placed_lights.append((lx, lz))
            self.set_block(w, lx, 64, lz, "minecraft:deepslate_brick_wall")
            self.set_block(w, lx, 65, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 66, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 67, lz, "minecraft:sea_lantern")
            self.set_block(w, lx, 68, lz, "minecraft:deepslate_brick_wall")

        return {
            "total_voxels": len(self.voxels),
            "buildings": bldg_count,
            "hdv_palace_pad_cells": len(self.hdv_palace_cells),
            "trees": len(placed_trees),
            "lights": len(placed_lights),
        }

    def build_all(self) -> dict[str, Any]:
        self.build_wave1_grand_bras_and_quais()
        self.build_wave2_bridges()
        self.build_wave3_streets_place_hdv_and_reserve()
        return self.build_wave4_ign_surroundings_and_trees()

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
        """BFS 3D peatonal desde el empalme de Fase 3 en Rue d'Arcole (26, 64, -180)."""
        start = (26, 64, -180)
        targets = {
            "Acceso_Sur_Pont_d_Arcole": (33, 64, -329),
            "Centro_Pont_d_Arcole": (33, 67, -396),
            "Centro_Place_Hotel_de_Ville": (40, 64, -628),
            "Frente_Reserva_Hotel_de_Ville": (90, 64, -628),
            "Centro_Pont_Notre_Dame": (-209, 66, -402),
            "Quai_de_Gesvres_Rive_Droite": (-50, 64, -475),
        }
        resolved: dict[str, tuple[int, int, int]] = {}
        for nm, (tx, ty_g, tz) in targets.items():
            chosen = None
            for dy in (0, -1, 1, -2, 2):
                if self._is_walkable_at(tx, ty_g + dy, tz):
                    chosen = (tx, ty_g + dy, tz)
                    break
            resolved[nm] = chosen or (tx, ty_g, tz)

        visited: set[tuple[int, int, int]] = {start}
        q = deque([(start, 0)])
        found: dict[str, int] = {}
        lookup = {pos: nm for nm, pos in resolved.items()}

        while q and len(found) < len(resolved):
            (x, y, z), dist = q.popleft()
            if (x, y, z) in lookup and lookup[(x, y, z)] not in found:
                found[lookup[(x, y, z)]] = dist
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = x + dx, z + dz
                if not (F4_XMIN <= nx <= F4_XMAX and F4_ZMIN <= nz <= F4_ZMAX):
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

        report = {
            nm: {"pos": list(pos), "reachable": nm in found, "steps": found.get(nm)}
            for nm, pos in resolved.items()
        }
        return all(v["reachable"] for v in report.values()), {"visited_nodes": len(visited), "targets": report}

    def generate_preview_png(self, bfs: dict[str, Any], counts: dict[str, Any]) -> Path:
        span_x = F4_XMAX - F4_XMIN + 1
        span_z = F4_ZMAX - F4_ZMIN + 1
        sc = 3
        W = span_x * sc + 80
        H = span_z * sc + 330
        img = Image.new("RGB", (W, H), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 26)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 17)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 14)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        top = np.full((span_z, span_x, 3), (62, 66, 72), dtype=np.uint8)
        for x in range(F4_XMIN, F4_XMAX + 1):
            bn, bs = bank_north_of_river(x), bank_south_of_river(x)
            for z in range(bn + 5, bs - 4):
                if F4_ZMIN <= z <= F4_ZMAX:
                    top[z - F4_ZMIN, x - F4_XMIN] = (34, 108, 178)

        top_y: dict[tuple[int, int], tuple[int, str]] = {}
        for (x, y, z), blk in self.voxels.items():
            if not (F4_XMIN <= x <= F4_XMAX and F4_ZMIN <= z <= F4_ZMAX) or blk == "minecraft:air":
                continue
            prev = top_y.get((x, z))
            if prev is None or y > prev[0]:
                top_y[(x, z)] = (y, blk)
        for (x, z), (_, blk) in top_y.items():
            top[z - F4_ZMIN, x - F4_XMIN] = BLOCK_RGB.get(blk, (185, 185, 185))

        top_im = Image.fromarray(top).resize((span_x * sc, span_z * sc), Image.Resampling.NEAREST)
        img.paste(top_im, (40, 92))
        draw.rectangle([38, 90, 40 + top_im.width + 2, 92 + top_im.height + 2], outline=(95, 185, 235), width=2)

        for nm, info in bfs["targets"].items():
            tx, _, tz = info["pos"]
            px = 40 + (tx - F4_XMIN) * sc
            py = 92 + (tz - F4_ZMIN) * sc
            col = (80, 245, 135) if info["reachable"] else (255, 70, 70)
            draw.ellipse([px - 6, py - 6, px + 6, py + 6], fill=col, outline=(10, 14, 20), width=2)
            draw.text((px + 8, py - 8), f"{nm} ({info['steps']}b)", fill=col, font=f_sm)

        # Corte transversal en X=33 sobre Gran Brazo del Sena y Pont d'Arcole (Z=-500..-310)
        sz0, sz1 = -500, -310
        sy0, sy1 = 44, 74
        sec = np.full((sy1 - sy0 + 1, sz1 - sz0 + 1, 3), (24, 34, 52), dtype=np.uint8)
        for z in range(sz0, sz1 + 1):
            for y in range(sy0, sy1 + 1):
                blk = self.get_block(33, y, z)
                if blk != "minecraft:air":
                    sec[sy1 - y, z - sz0] = BLOCK_RGB.get(blk, (165, 165, 165))
        sec_im = Image.fromarray(sec).resize(((sz1 - sz0 + 1) * 5, (sy1 - sy0 + 1) * 5), Image.Resampling.NEAREST)
        sy_off = 92 + top_im.height + 40
        img.paste(sec_im, (40, sy_off))
        draw.rectangle([38, sy_off - 2, 40 + sec_im.width + 2, sy_off + sec_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((40, sy_off - 22), "Corte Transversal en X=33 (Gran Brazo del Sena + Pont d'Arcole Z=-500..-310)", fill=(245, 210, 120), font=f_sm)

        draw.text(
            (40, 18),
            "PARIS MONUMENTAL (1.5:1) — FASE 4A: RUE D'ARCOLE, PONT D'ARCOLE, PLACE & RESERVA HOTEL DE VILLE",
            fill=(248, 232, 182),
            font=f_hdr,
        )
        draw.text(
            (40, 54),
            f"Edificios IGN: {counts['buildings']} | Reserva Palais HDV: {counts['hdv_palace_pad_cells']:,} bl | Vóxeles detalle: {counts['total_voxels']:,} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}",
            fill=(135, 220, 250),
            font=f_sub,
        )

        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase4ASpaceBuilder, batch_size: int = 16384, wave_delay: float = 0.35) -> int:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2000"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    total_sent = 0
    # Procesar por franjas X de 80 bloques (<= 6x37 = 222 chunks < 256 limite vanilla forceload)
    strip_w = 80
    for sx0 in range(F4_XMIN, F4_XMAX + 1, strip_w):
        sx1 = min(F4_XMAX, sx0 + strip_w - 1)
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} {F4_ZMIN} {sx1} {F4_ZMAX}"})
        time.sleep(0.6)

        # 1. Fills rápidos del cauce del Gran Brazo dentro de esta franja
        strip_fills = [fb for fb in builder.fill_boxes if sx0 <= fb[0] <= sx1]
        for x0, y0, z0, x1, y1, z1, blk in strip_fills:
            mc_bridge.request_json("/mcp/command", {"command": f"fill {x0} {y0} {z0} {x1} {y1} {z1} {blk}"})
            total_sent += (abs(x1 - x0) + 1) * (abs(y1 - y0) + 1) * (abs(z1 - z0) + 1)

        # 2. Oleadas de detalle dentro de la franja cargada
        for wname in (
            "Wave1_Grand_Bras_Seine_y_Quais",
            "Wave2_Pont_d_Arcole_y_Pont_Notre_Dame",
            "Wave3_Calles_Place_HDV_y_Reserva_Palais",
            "Wave4_Entorno_IGN_y_Arbolado",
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
                time.sleep(wave_delay * 0.5)

    # Carteles discretos y limpieza de forceload
    mc_bridge.request_json("/mcp/command", {"command": "forceload add 20 -650 96 -320"})
    time.sleep(0.4)
    mc_bridge.request_json(
        "/mcp/sign",
        {"x": 33, "y": 64, "z": -330, "facing": "south", "lines": ["PONT D'ARCOLE", "Grand Bras Seine", "-> Place HDV", "Paris 1.5:1"]},
    )
    mc_bridge.request_json(
        "/mcp/sign",
        {"x": 91, "y": 64, "z": -628, "facing": "west", "lines": ["RESERVA FASE 4B", "HOTEL DE VILLE", "DE PARIS", "Huella IGN 25.2m"]},
    )
    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    mc_bridge.request_json("/mcp/command", {"command": "save-all"})
    print(f"=== FASE 4A COMPLETADA EN VIVO: {total_sent:,} bloques (incl. cauce fill) + save-all OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 4A: Espacio Rue d'Arcole -> Place & Reserva Hôtel de Ville.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida bloques, BFS 3D y genera preview PNG.")
    grp.add_argument("--live", action="store_true", help="Construye Fase 4A en directo en Minecraft 26.3.")
    parser.add_argument("--batch-size", type=int, default=16384, help="Tamaño de lote para /mcp/set_blocks.")
    parser.add_argument("--wave-delay", type=float, default=0.35, help="Pausa entre oleadas en modo --live.")
    args = parser.parse_args()

    builder = Phase4ASpaceBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)

    print("=" * 80)
    print(f"FASE 4A OFFLINE VALIDADA | Edificios IGN: {counts['buildings']} | Reserva Palais: {counts['hdv_palace_pad_cells']:,} bl | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:30s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)

    if not all_ok:
        raise RuntimeError("Fallo de conectividad peatonal BFS 3D en Fase 4A.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return

    inject_live(builder, batch_size=args.batch_size, wave_delay=args.wave_delay)


if __name__ == "__main__":
    main()
