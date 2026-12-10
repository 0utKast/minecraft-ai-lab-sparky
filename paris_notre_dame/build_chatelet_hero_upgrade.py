#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Remodelación 3D Monumental de Place du Châtelet & Pont au Change.

Eleva a nivel arquitectónico museográfico todo el entorno de la primera placa piloto
(«Théâtre du Châtelet» · Quarter Saint-Germain-l'Auxerrois / cruce con Saint-Merri y Notre-Dame):
  1. Teatros Gemelos de Gabriel Davioud (1860–1862): Théâtre du Châtelet [IGN 1,85,261]
     y Théâtre de la Ville [IGN 92] con pabellones de esquina salientes y medallones escultóricos,
     pórtico de 5 arcos, logia corintia abierta y transitable en piso noble, balaustrada de coronación,
     tambor superior con óculos circulares y cúpula abovedada de zinc gris plateado con nervaduras
     (linterna octogonal en Théâtre de la Ville y mástil + crestería dorada en Théâtre du Châtelet).
  2. Fontaine du Palmier / Colonne de la Victoire (-434, -553): doble estanque de piedra,
     4 esfinges egipcias de granito con chorros de agua en arco, 4 estatuas alegóricas clásicas,
     fuste de palmera con 5 anillos dorados imperiales, capitel de palmas de bronce verdigris
     y Victoria alada dorada coronando la columna (Y=109).
  3. Pont au Change (-484..-315): 3 grandes arcos elípticos con dovelas en relieve, 2 tajamares
     semicirculares («avant-becs») con sombrerete cónico, medallones imperiales con la «N» de
     Napoleón III rodeados de laurel en ambas caras, cornisa con dentellones y balaustrada calada.
  4. Place du Châtelet: pavimento radial calizo, bosquetes simétricos de plátanos parisienses,
     bancos Davioud y farolas clásicas, protegiendo intacta la Colonne Morris, la Pelle Starck
     y la posición de Claire Delacroix en (-485..-474, -543..-532).

Uso:
  python paris_notre_dame/build_chatelet_hero_upgrade.py --dry-run
  python paris_notre_dame/build_chatelet_hero_upgrade.py --live
"""

from __future__ import annotations

import argparse
import json
import math
import re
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
from build_phase3_paris_surroundings import BLOCK_RGB as _P3_RGB, VALID_BLOCKS as _P3_VALID, point_in_ring  # noqa: E402
from build_phase5_chatelet_rivoli import (  # noqa: E402
    F5_XMAX,
    F5_XMIN,
    F5_ZMAX,
    F5_ZMIN,
    FONTAINE_X,
    FONTAINE_Z,
    PLACE_CHATELET_BOX,
    VALID_BLOCKS as _P5_VALID,
    BLOCK_RGB as _P5_RGB,
    f5_bank_north,
    f5_bank_south,
    pont_change_center_x,
    pont_change_deck_y,
)
from paris_coords import Y_PARVIS_TOP, Y_SEINE_BED, Y_SEINE_WATER, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ELEVATIONS_PNG = PARIS_DIR / "chatelet_upgrade_elevations.png"
ISO_3D_PNG = PARIS_DIR / "chatelet_upgrade_iso_3d.png"

# Zona protegida: Colonne Morris + Pelle Starck + Claire Delacroix (nunca sobreescribir)
PROTECTED_BOX = (-485, -474, -543, -532)

VALID_BASE_BLOCKS = _P3_VALID | _P5_VALID | {
    "minecraft:calcite",
    "minecraft:tuff",
    "minecraft:light_gray_concrete",
    "minecraft:black_stained_glass",
    "minecraft:tinted_glass",
    "minecraft:light_blue_stained_glass_pane",
    "minecraft:stone_brick_stairs",
    "minecraft:andesite_stairs",
    "minecraft:andesite_wall",
    "minecraft:diorite_wall",
    "minecraft:smooth_sandstone_stairs",
    "minecraft:smooth_sandstone_slab",
    "minecraft:smooth_quartz_stairs",
    "minecraft:stone_slab",
    "minecraft:dark_oak_stairs",
    "minecraft:warped_trapdoor",
    "minecraft:waxed_oxidized_copper",
    "minecraft:waxed_oxidized_cut_copper_stairs",
    "minecraft:azalea_leaves",
    "minecraft:oak_leaves",
    "minecraft:lantern",
    "minecraft:bell",
    "minecraft:bricks",
    "minecraft:lightning_rod",
}

BLOCK_RGB = {
    **_P3_RGB,
    **_P5_RGB,
    "minecraft:calcite": (236, 234, 228),
    "minecraft:tuff": (102, 104, 96),
    "minecraft:light_gray_concrete": (148, 152, 156),
    "minecraft:black_stained_glass": (28, 32, 40),
    "minecraft:tinted_glass": (48, 44, 52),
    "minecraft:light_blue_stained_glass_pane": (128, 206, 245),
    "minecraft:stone_brick_stairs": (136, 138, 142),
    "minecraft:andesite_stairs": (132, 136, 140),
    "minecraft:andesite_wall": (136, 140, 144),
    "minecraft:diorite_wall": (212, 212, 214),
    "minecraft:smooth_sandstone_stairs": (222, 204, 156),
    "minecraft:smooth_sandstone_slab": (224, 206, 158),
    "minecraft:smooth_quartz_stairs": (244, 240, 234),
    "minecraft:stone_slab": (162, 164, 168),
    "minecraft:dark_oak_stairs": (92, 60, 34),
    "minecraft:warped_trapdoor": (46, 132, 112),
    "minecraft:waxed_oxidized_copper": (78, 168, 134),
    "minecraft:waxed_oxidized_cut_copper_stairs": (74, 160, 128),
    "minecraft:azalea_leaves": (74, 138, 62),
    "minecraft:oak_leaves": (66, 128, 54),
    "minecraft:lantern": (250, 210, 102),
    "minecraft:bell": (246, 206, 68),
    "minecraft:bricks": (152, 88, 72),
    "minecraft:lightning_rod": (204, 142, 92),
    "minecraft:smooth_quartz": (244, 240, 234),
    "minecraft:smooth_quartz_slab": (238, 234, 226),
    "minecraft:quartz_pillar": (235, 231, 224),
    "minecraft:gold_block": (246, 204, 62),
    "minecraft:raw_gold_block": (228, 178, 52),
    "minecraft:smooth_sandstone": (222, 204, 156),
    "minecraft:cut_sandstone": (214, 194, 144),
    "minecraft:chiseled_sandstone": (218, 197, 145),
    "minecraft:end_stone_bricks": (212, 206, 156),
    "minecraft:polished_andesite": (132, 136, 140),
    "minecraft:polished_diorite": (212, 212, 214),
    "minecraft:red_wool": (166, 38, 38),
    "minecraft:sea_lantern": (222, 244, 240),
    "minecraft:iron_bars": (136, 144, 152),
    "minecraft:deepslate_brick_wall": (64, 68, 76),
    "minecraft:sandstone_wall": (204, 184, 134),
}

NON_SOLID_SET = {
    "minecraft:air",
    "minecraft:water",
    "minecraft:lantern",
    "minecraft:iron_bars",
    "minecraft:light_blue_stained_glass_pane",
}

CHATELET_FRIEZE_BG = int.from_bytes(bytes.fromhex("B0282622"), "big", signed=True)
MEDALLION_N_BG = int.from_bytes(bytes.fromhex("D8C89E46"), "big", signed=True)


def _snbt_str(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def base_block_id(block_spec: str) -> str:
    return block_spec.split("[", 1)[0].strip()


def validate_block_spec(block_spec: str) -> None:
    base = base_block_id(block_spec)
    if base not in VALID_BASE_BLOCKS:
        raise ValueError(f"Bloque no permitido o desconocido: {block_spec}")
    if "[" in block_spec and not block_spec.endswith("]"):
        raise ValueError(f"Sintaxis de estado inválida: {block_spec}")


def in_protected_zone(x: int, y: int, z: int) -> bool:
    px0, px1, pz0, pz1 = PROTECTED_BOX
    return px0 <= x <= px1 and pz0 <= z <= pz1 and y >= 64


def merge_cells_to_fill_boxes(
    cells: set[tuple[int, int]],
    y0: int,
    y1: int,
    block: str,
    skip_protected: bool = True,
) -> list[tuple[int, int, int, int, int, int, str]]:
    """Agrupa un conjunto arbitrario de celdas (x,z) en franjas contiguas X <= 20k bloques para /fill."""
    if not cells:
        return []
    by_z: dict[int, list[int]] = {}
    for x, z in cells:
        if skip_protected and in_protected_zone(x, max(64, y0), z):
            continue
        by_z.setdefault(z, []).append(x)

    boxes: list[tuple[int, int, int, int, int, int, str]] = []
    dy = abs(y1 - y0) + 1
    max_span = max(1, 20000 // dy)
    for z in sorted(by_z):
        xs = sorted(by_z[z])
        run_s = xs[0]
        run_e = xs[0]
        for x in xs[1:]:
            if x == run_e + 1:
                run_e = x
            else:
                for sx in range(run_s, run_e + 1, max_span):
                    boxes.append((sx, y0, z, min(run_e, sx + max_span - 1), y1, z, block))
                run_s = run_e = x
        for sx in range(run_s, run_e + 1, max_span):
            boxes.append((sx, y0, z, min(run_e, sx + max_span - 1), y1, z, block))
    return boxes


class ChateletHeroBuilder:
    """Constructor arquitectónico 3D de alta precisión para Place du Châtelet y Pont au Change."""

    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.displays: list[tuple[float, float, float, str]] = []
        self.ign_feats = json.loads((DATA_DIR / "ign_bdtopo_chatelet_rivoli.geojson").read_text(encoding="utf-8")).get("features") or []

    def set_block(self, wave: str, x: int, y: int, z: int, block: str, allow_air: bool = False) -> None:
        validate_block_spec(block)
        ix, iy, iz = int(x), int(y), int(z)
        if not (F5_XMIN - 4 <= ix <= F5_XMAX + 4 and F5_ZMIN <= iz <= F5_ZMAX and 48 <= iy <= 150):
            return
        if in_protected_zone(ix, iy, iz):
            return
        if block == "minecraft:air" and not allow_air:
            return
        pos = (ix, iy, iz)
        for wn, wmap in self.waves.items():
            if wn != wave and pos in wmap:
                del wmap[pos]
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
            return "minecraft:smooth_sandstone"
        return "minecraft:air"

    def _load_footprint(self, indices: tuple[int, ...]) -> set[tuple[int, int]]:
        fp: set[tuple[int, int]] = set()
        for idx in indices:
            geom = self.ign_feats[idx].get("geometry") or {}
            coords = geom.get("coordinates") or []
            polys = [coords] if geom.get("type") == "Polygon" else coords
            for poly in polys:
                outer = [latlon_to_mc(c[1], c[0]) for c in poly[0] if len(c) >= 2]
                xs = [p[0] for p in outer]
                zs = [p[1] for p in outer]
                for x in range(int(math.floor(min(xs))) - 1, int(math.ceil(max(xs))) + 2):
                    for z in range(int(math.floor(min(zs))) - 1, int(math.ceil(max(zs))) + 2):
                        if point_in_ring(x + 0.5, z + 0.5, outer):
                            fp.add((x, z))
        return fp

    # =========================================================================
    # 1. TEATROS GEMELOS DE GABRIEL DAVIOUD (CHÂTELET & THÉÂTRE DE LA VILLE)
    # =========================================================================

    def _build_theater_davioud(
        self,
        wave: str,
        ign_indices: tuple[int, ...],
        facing_east: bool,
        title_text: str,
        has_lantern_cupola: bool,
    ) -> None:
        footprint = self._load_footprint(ign_indices)
        if not footprint:
            raise RuntimeError(f"Huella IGN vacía para {title_text}")

        # Limpiar completamente el volumen previo del edificio sin tocar los alrededores
        self.fill_boxes.extend(merge_cells_to_fill_boxes(footprint, 64, 126, "minecraft:air"))

        # Coordenadas locales ortogonales alineadas con la fachada plaza de Davioud:
        # u = profundidad hacia el interior desde la alineación de la logia (0 = columnata)
        # v = posición a lo largo de la fachada (-31 = Norte, 0 = eje simetría, +31 = Sur)
        if facing_east:
            z_center = -552.5
            x_ref = -496.0
            slope = 0.036  # ligero giro real ~2° de Place du Châtelet
            theta = math.atan(slope)
            ct, st = math.cos(theta), math.sin(theta)

            def to_uv(x: int, z: int) -> tuple[float, float]:
                dz = (z + 0.5) - z_center
                dx = (x + 0.5) - (x_ref + dz * slope)
                u = -dx * ct - dz * st
                v = dz * ct - dx * st
                return u, v

            front_facing = "west"   # escalera cuyo frente mira hacia +X (plaza)
            stair_front_out = "east"
            stair_front_in = "west"
        else:
            z_center = -555.0
            x_ref = -374.5
            slope = 0.042
            theta = math.atan(slope)
            ct, st = math.cos(theta), math.sin(theta)

            def to_uv(x: int, z: int) -> tuple[float, float]:
                dz = (z + 0.5) - z_center
                dx = (x + 0.5) - (x_ref + dz * slope)
                u = dx * ct + dz * st
                v = dz * ct - dx * st
                return u, v

            stair_front_out = "west"
            stair_front_in = "east"

        # Precalcular distancia al borde de huella para envolvente lateral y trasera
        edge_depth: dict[tuple[int, int], int] = {}
        for x, z in footprint:
            d = 10
            for r in range(1, 10):
                hit = any(
                    (x + dx, z + dz) not in footprint
                    for dx in (-r, 0, r)
                    for dz in (-r, 0, r)
                    if abs(dx) + abs(dz) == r
                )
                if hit:
                    d = r - 1
                    break
            edge_depth[(x, z)] = d

        # Centros de los 5 vanos del pórtico/logia central: -16, -8, 0, +8, +16 (pilares en ±4, ±12, ±20)
        bay_centers = (-16.0, -8.0, 0.0, 8.0, 16.0)
        pier_centers = (-20.0, -12.0, -4.0, 4.0, 12.0, 20.0)
        drum_oculi_v = (-16.0, -8.0, 0.0, 8.0, 16.0)
        drum_oculi_u = (17.0, 24.0, 31.0, 38.0, 45.0, 52.0)

        # Cota fija de fachada exterior de pabellones vs logia según huella IGN
        pavilion_u_front = -4.2 if facing_east else 0.0
        loggia_u_col = 0.0 if facing_east else 3.2
        loggia_u_back = 5.0 if facing_east else 8.2

        for x, z in footprint:
            u, v = to_uv(x, z)
            d = edge_depth[(x, z)]
            av = abs(v)

            is_pavilion_v = 20.8 <= av <= 32.5
            is_central_v = av < 20.8
            in_front_zone = u <= loggia_u_back + 1.5
            in_foyer = (loggia_u_col + 0.5 <= u <= loggia_u_back + 16.5) and av <= 21.5

            # 1) Pavimentos de planta baja y suelo visitable del Grand Foyer
            if in_foyer:
                if av <= 2.2 or abs(u - (loggia_u_back + 8.0)) <= 1.2:
                    floor_blk = "minecraft:red_wool"
                elif (x + z) % 2 == 0:
                    floor_blk = "minecraft:polished_diorite"
                else:
                    floor_blk = "minecraft:smooth_quartz"
                self.set_block(wave, x, Y_PARVIS_TOP, z, floor_blk)
                if u >= loggia_u_back + 1.2 and u <= loggia_u_back + 15.0:
                    # Techumbre artesonada del vestíbulo interior (Y=74) con lámparas
                    self.set_block(wave, x, 74, z, "minecraft:gold_block" if (x % 6 == 0 or z % 6 == 0) else "minecraft:smooth_quartz")
                    if abs(u - (loggia_u_back + 8.0)) <= 0.7 and any(abs(v - bc) <= 0.7 for bc in (-8.0, 0.0, 8.0)):
                        self.set_block(wave, x, 73, z, "minecraft:iron_bars")
                        self.set_block(wave, x, 72, z, "minecraft:lantern[hanging=true]")
            elif d <= 1 or in_front_zone:
                self.set_block(wave, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")

            # 2) Fachada monumental de Davioud mirando a Place du Châtelet (u <= loggia_u_back + 1)
            if in_front_zone and av <= 33.5:
                if is_pavilion_v:
                    # Pabellones laterales salientes con portal en planta baja, gran ventanal en piso noble
                    # y medallón circular esculpido en el ático (como en grabados y fotos reales)
                    u_rel = u - pavilion_u_front
                    if 0.0 <= u_rel <= 2.2:
                        dv_pav = abs(av - 26.0)
                        for y in range(64, 96):
                            # Cornisas y fajas horizontales
                            if y in (74, 75, 88, 89, 90):
                                if y == 89 and u_rel <= 0.9:
                                    self.set_block(wave, x, y, z, f"minecraft:smooth_quartz_stairs[facing={stair_front_in},half=top]")
                                elif y == 74 and u_rel <= 0.9:
                                    self.set_block(wave, x, y, z, f"minecraft:smooth_sandstone_stairs[facing={stair_front_in},half=top]")
                                else:
                                    self.set_block(wave, x, y, z, "minecraft:smooth_quartz" if y == 90 else "minecraft:cut_sandstone")
                                continue

                            # Ático del pabellón (Y=91..95) con gran medallón circular escultórico + frontón rebajado
                            if y >= 91:
                                if u_rel <= 1.3:
                                    dist_med = math.hypot(av - 26.0, y - 92.8)
                                    if dist_med <= 1.1:
                                        self.set_block(wave, x, y, z, "minecraft:gold_block" if y == 93 else "minecraft:calcite")
                                    elif dist_med <= 2.35:
                                        self.set_block(wave, x, y, z, "minecraft:chiseled_sandstone")
                                    elif y <= 94:
                                        self.set_block(wave, x, y, z, "minecraft:smooth_sandstone")
                                    elif dv_pav <= 4.5:
                                        self.set_block(wave, x, y, z, "minecraft:smooth_quartz_slab[type=bottom]")
                                continue

                            # Portal arqueado planta baja (Y=64..73)
                            if y <= 73:
                                arch_h = 72.6 - 0.24 * (dv_pav * dv_pav)
                                if dv_pav <= 2.8 and y <= arch_h:
                                    if u_rel <= 1.2:
                                        continue
                                    self.set_block(wave, x, y, z, "minecraft:cyan_stained_glass" if dv_pav <= 1.8 else "minecraft:smooth_sandstone")
                                elif u_rel <= 1.1 and dv_pav <= 3.6 and abs(y - arch_h) <= 1.0:
                                    self.set_block(wave, x, y, z, "minecraft:chiseled_sandstone")
                                else:
                                    blk = "minecraft:end_stone_bricks" if (dv_pav >= 4.0 and y % 2 == 0) else "minecraft:cut_sandstone"
                                    self.set_block(wave, x, y, z, blk)
                                continue

                            # Piso noble (Y=76..87): pilastras pareadas + gran ventanal clásico + balcón
                            if dv_pav >= 3.7:
                                self.set_block(wave, x, y, z, "minecraft:quartz_pillar" if u_rel <= 1.1 else "minecraft:smooth_sandstone")
                            elif dv_pav <= 1.9 and 77 <= y <= 85:
                                if u_rel <= 0.8:
                                    if y == 77:
                                        self.set_block(wave, x, y, z, "minecraft:sandstone_wall")
                                    continue
                                self.set_block(wave, x, y, z, "minecraft:light_blue_stained_glass")
                            elif y == 86 and dv_pav <= 2.4 and u_rel <= 1.0:
                                self.set_block(wave, x, y, z, f"minecraft:smooth_quartz_stairs[facing={stair_front_in},half=top]")
                            else:
                                self.set_block(wave, x, y, z, "minecraft:smooth_sandstone")
                        continue

                elif is_central_v:
                    u_rel = u - loggia_u_col
                    nearest_bay_d = min(abs(v - bc) for bc in bay_centers)
                    nearest_pier_d = min(abs(v - pc) for pc in pier_centers)

                    # Piso transitable de la loggia abierta en piso noble (Y=75) y techumbre casetonada (Y=88..90)
                    if -0.2 <= u_rel <= (loggia_u_back - loggia_u_col):
                        self.set_block(wave, x, 75, z, "minecraft:polished_diorite" if u_rel >= 1.2 else "minecraft:smooth_sandstone")
                        self.set_block(wave, x, 88, z, "minecraft:smooth_sandstone")
                        self.set_block(wave, x, 89, z, "minecraft:cut_sandstone")
                        self.set_block(wave, x, 90, z, "minecraft:smooth_quartz")

                    # Columnata exterior de 5 arcos + balaustrada superior (0 <= u_rel <= 1.3)
                    if -0.4 <= u_rel <= 1.3:
                        # Planta baja (Y=64..74): 5 arcos de medio punto abiertos al vestíbulo
                        for y in range(64, 75):
                            if y == 74:
                                blk = f"minecraft:smooth_sandstone_stairs[facing={stair_front_in},half=top]" if u_rel < 0.6 else "minecraft:cut_sandstone"
                                self.set_block(wave, x, y, z, blk)
                            else:
                                arch_lim = 73.2 - 0.25 * (nearest_bay_d * nearest_bay_d)
                                if nearest_bay_d <= 3.15 and y <= arch_lim:
                                    continue
                                if y == 73 and nearest_bay_d <= 0.7:
                                    self.set_block(wave, x, y, z, "minecraft:smooth_quartz")
                                elif y == 69 and nearest_pier_d <= 1.2:
                                    self.set_block(wave, x, y, z, "minecraft:chiseled_sandstone")
                                else:
                                    self.set_block(wave, x, y, z, "minecraft:end_stone_bricks" if y % 2 == 0 else "minecraft:cut_sandstone")

                        # Piso noble (Y=76..88): Loggia corintia abierta con 5 arcos sobre columnas dobles
                        for y in range(76, 89):
                            if y == 76:
                                blk = "minecraft:quartz_pillar" if nearest_pier_d <= 0.9 else "minecraft:sandstone_wall"
                                self.set_block(wave, x, y, z, blk)
                            elif y == 77 and nearest_bay_d > 0.0 and nearest_pier_d > 0.9:
                                # Pasamanos de la balaustrada de la logia
                                self.set_block(wave, x, y, z, "minecraft:smooth_quartz_slab[type=bottom]")
                            else:
                                arch_lim = 86.2 - 0.30 * (nearest_bay_d * nearest_bay_d)
                                if nearest_pier_d <= 0.95 and y <= 84:
                                    blk = "minecraft:chiseled_sandstone" if y in (77, 83, 84) else "minecraft:quartz_pillar"
                                    self.set_block(wave, x, y, z, blk)
                                elif nearest_bay_d <= 3.15 and y <= arch_lim:
                                    continue
                                elif y >= 84 and nearest_pier_d <= 1.2 and abs(y - 86) <= 1.0:
                                    # Escudos ornamentales en las enjutas entre los arcos
                                    self.set_block(wave, x, y, z, "minecraft:gold_block" if y == 86 else "minecraft:chiseled_sandstone")
                                else:
                                    self.set_block(wave, x, y, z, "minecraft:smooth_quartz" if y == 88 else "minecraft:smooth_sandstone")

                        # Cornisa saliente superior (Y=89..90) + balaustrada y copones de azotea (Y=91..92)
                        self.set_block(wave, x, 89, z, f"minecraft:smooth_quartz_stairs[facing={stair_front_in},half=top]")
                        self.set_block(wave, x, 90, z, "minecraft:smooth_quartz")
                        if nearest_pier_d <= 0.7:
                            self.set_block(wave, x, 91, z, "minecraft:smooth_sandstone")
                            self.set_block(wave, x, 92, z, "minecraft:calcite")
                        else:
                            self.set_block(wave, x, 91, z, "minecraft:sandstone_wall")
                            self.set_block(wave, x, 92, z, "minecraft:smooth_quartz_slab[type=bottom]")

                    # Muro de fondo de la loggia (u alrededor de loggia_u_back) con grandes ventanales arqueados
                    if abs(u - loggia_u_back) <= 0.85:
                        for y in range(64, 74):
                            if nearest_bay_d <= 1.4 and y <= 71:
                                continue  # puertas abiertas hacia el Grand Foyer
                            self.set_block(wave, x, y, z, "minecraft:cut_sandstone")
                        for y in range(76, 89):
                            if nearest_bay_d <= 1.7 and 77 <= y <= 86:
                                blk = "minecraft:iron_bars" if (y == 81 or nearest_bay_d <= 0.4) else "minecraft:light_blue_stained_glass"
                                self.set_block(wave, x, y, z, blk)
                            else:
                                self.set_block(wave, x, y, z, "minecraft:smooth_sandstone")

                    # Galería ático retranqueada tras la balaustrada superior (u alrededor de loggia_u_back - 2.0)
                    if abs(u - (loggia_u_back - 2.2)) <= 0.75:
                        for y in range(91, 96):
                            if y == 95:
                                self.set_block(wave, x, y, z, "minecraft:smooth_quartz")
                            elif nearest_bay_d <= 1.1 and 92 <= y <= 94:
                                self.set_block(wave, x, y, z, "minecraft:cyan_stained_glass")
                            else:
                                self.set_block(wave, x, y, z, "minecraft:smooth_sandstone")

            # 3) Muros laterales / traseros del edificio (d <= 1 fuera de la portada central ya tratada)
            if d <= 1 and not (in_front_zone and av <= 33.5 and u <= loggia_u_back + 0.8):
                is_ns = (x, z + 1) not in footprint or (x, z - 1) not in footprint
                coord_side = u if is_ns else v
                bay_s = (coord_side % 6.0)
                for y in range(64, 92):
                    if y in (74, 75, 89, 90):
                        self.set_block(wave, x, y, z, "minecraft:smooth_quartz" if y == 90 else "minecraft:cut_sandstone")
                    elif y == 91:
                        self.set_block(wave, x, y, z, "minecraft:sandstone_wall" if int(round(coord_side)) % 2 else "minecraft:smooth_quartz_slab[type=bottom]")
                    elif d == 0 and 1.8 <= bay_s <= 4.2 and ((65 <= y <= 71) or (77 <= y <= 86)):
                        if y == 77:
                            self.set_block(wave, x, y, z, "minecraft:iron_bars")
                        elif y <= 71:
                            self.set_block(wave, x, y, z, "minecraft:cyan_stained_glass")
                        else:
                            self.set_block(wave, x, y, z, "minecraft:light_blue_stained_glass")
                    elif bay_s <= 0.8 or bay_s >= 5.2:
                        self.set_block(wave, x, y, z, "minecraft:quartz_pillar" if y >= 76 else "minecraft:end_stone_bricks")
                    else:
                        self.set_block(wave, x, y, z, "minecraft:smooth_sandstone" if y >= 76 else "minecraft:cut_sandstone")

            # 4) Tejados bajos inclinados en zinc gris plateado + tambor superior con óculos + cúpula nervada
            # Dominio exacto del tambor de la sala (verificado en fotos reales de ambos teatros):
            drum_u0 = 12.0 if facing_east else 13.0
            drum_u1 = 56.0 if facing_east else 55.0
            drum_v_half = 21.5
            in_drum = (drum_u0 <= u <= drum_u1) and (av <= drum_v_half)

            if not in_drum and not (in_front_zone and is_central_v and u <= loggia_u_back - 2.0):
                # Cubierta inclinada continua de zinc plateado en torno al tambor y ala trasera (sin huecos)
                slope_step = min(6, max(0, d))
                roof_y = 91 + int(round(slope_step * 0.75))
                blk_roof = "minecraft:polished_andesite" if slope_step in (0, 6) else "minecraft:light_gray_concrete"
                self.set_block(wave, x, roof_y, z, blk_roof)
                # Chimeneas de ladrillo parisienses y lucernas en las alas laterales
                if av >= 23.0 and (int(round(u)) % 14 == 0) and abs(av - 26.5) <= 0.8:
                    for cy in range(roof_y + 1, roof_y + 4):
                        self.set_block(wave, x, cy, z, "minecraft:bricks" if cy < roof_y + 3 else "minecraft:smooth_sandstone_slab[type=bottom]")

            if in_drum:
                on_front_drum = abs(u - drum_u0) <= 1.05
                on_rear_drum = abs(u - drum_u1) <= 1.05
                on_side_drum = abs(av - drum_v_half) <= 1.05
                on_drum_wall = on_front_drum or on_rear_drum or on_side_drum

                if on_drum_wall:
                    # Muro calizo con óculos circulares reales (cruz redondeada) y pilastras (Y=96..104)
                    if on_front_drum or on_rear_drum:
                        centers = drum_oculi_v
                        coord_o = v
                    else:
                        centers = drum_oculi_u
                        coord_o = u
                    do_c = min(abs(coord_o - oc) for oc in centers)

                    for y in range(96, 105):
                        if y == 104:
                            self.set_block(wave, x, y, z, "minecraft:smooth_quartz")
                        elif y == 103:
                            self.set_block(wave, x, y, z, "minecraft:cut_sandstone")
                        else:
                            dy_oc = abs(y - 99.5)
                            r_oc = math.hypot(do_c, dy_oc)
                            # Centro en cruz circular (1.35) + marco de piedra redondeado
                            if r_oc <= 1.25 and (do_c + dy_oc) <= 1.75:
                                self.set_block(wave, x, y, z, "minecraft:black_stained_glass")
                            elif r_oc <= 2.1:
                                self.set_block(wave, x, y, z, "minecraft:chiseled_sandstone")
                            elif do_c >= 3.3:
                                self.set_block(wave, x, y, z, "minecraft:quartz_pillar")
                            else:
                                self.set_block(wave, x, y, z, "minecraft:smooth_sandstone")

                # Cúpula abovedada de zinc gris plateado con nervaduras (Y=105..114)
                nu = abs(u - 0.5 * (drum_u0 + drum_u1)) / (0.5 * (drum_u1 - drum_u0))
                nv = av / drum_v_half
                dome_factor = max(0.0, 1.0 - max(nu ** 2.2, nv ** 2.2))
                # Bóveda suave estilo pabellón curvo francés (9 bloques de flecha)
                dome_y = 104 + int(round(9.2 * math.sqrt(dome_factor)))
                is_rib = (abs((u - drum_u0) % 5.0) <= 0.55) or (abs((av) % 5.0) <= 0.55)
                dome_blk = "minecraft:polished_andesite" if is_rib else "minecraft:light_gray_concrete"
                self.set_block(wave, x, dome_y, z, dome_blk)
                if dome_y > 105:
                    self.set_block(wave, x, dome_y - 1, z, "minecraft:light_gray_concrete")

                # Crestería de remate en la cumbre de la bóveda (Y=113..115)
                if nu <= 0.55 and nv <= 0.08:
                    crest_blk = "minecraft:gold_block" if (not has_lantern_cupola and int(round(u)) % 3 == 0) else "minecraft:polished_andesite"
                    self.set_block(wave, x, dome_y + 1, z, crest_blk)

                # Linterna octogonal de zinc en Théâtre de la Ville / Mástil en Théâtre du Châtelet
                u_mid = 0.5 * (drum_u0 + drum_u1)
                rc = math.hypot(u - u_mid, v)
                if has_lantern_cupola:
                    if rc <= 3.6:
                        self.set_block(wave, x, 113, z, "minecraft:polished_andesite")
                        if 2.2 <= rc <= 3.6:
                            for ly in range(114, 117):
                                is_post = (abs(u - u_mid) <= 0.7 or av <= 0.7)
                                self.set_block(wave, x, ly, z, "minecraft:polished_andesite" if is_post else "minecraft:light_blue_stained_glass")
                        if rc <= 3.8:
                            self.set_block(wave, x, 117, z, "minecraft:light_gray_concrete")
                        if rc <= 2.3:
                            self.set_block(wave, x, 118, z, "minecraft:polished_andesite")
                        if rc <= 1.0:
                            self.set_block(wave, x, 119, z, "minecraft:stone_slab[type=bottom]")
                            self.set_block(wave, x, 120, z, "minecraft:iron_bars")
                            self.set_block(wave, x, 121, z, "minecraft:iron_bars")
                else:
                    if rc <= 0.85:
                        self.set_block(wave, x, 114, z, "minecraft:gold_block")
                        for my in range(115, 124):
                            self.set_block(wave, x, my, z, "minecraft:lightning_rod" if my >= 122 else "minecraft:iron_bars")

        # Inscripción arquitectónica dorada sobre el friso del pórtico
        if facing_east:
            fx = x_ref - 0.65
            fz = z_center
            yaw_deg = 270  # mirando +X hacia Place du Châtelet
        else:
            fx = x_ref + 2.55
            fz = z_center
            yaw_deg = 90   # mirando -X hacia Place du Châtelet

        frieze_nbt = (
            f'{{Tags:["paris_chatelet_hero"],billboard:"fixed",alignment:"center",'
            f'background:{CHATELET_FRIEZE_BG},brightness:{{block:15,sky:15}},'
            f'line_width:320,shadow:1b,see_through:0b,'
            f'Rotation:[{yaw_deg}f,0f],'
            f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[1.35f,1.35f,1.35f]}},'
            f'text:{{text:"",extra:[{{text:{_snbt_str(title_text)},color:"#F5D47A",bold:1b}}]}}}}'
        )
        self.displays.append((fx, 89.5, fz, frieze_nbt))

    # =========================================================================
    # 2. FONTAINE DU PALMIER / COLONNE DE LA VICTOIRE (-434, -553)
    # =========================================================================

    def _build_fontaine_du_palmier(self, wave: str) -> None:
        fx, fz = FONTAINE_X, FONTAINE_Z

        # Limpiar volumen previo de la fuente en r<=14, Y=64..112
        clear_cells = {
            (fx + dx, fz + dz)
            for dx in range(-14, 15)
            for dz in range(-14, 15)
            if math.hypot(dx, dz) <= 13.8
        }
        self.fill_boxes.extend(merge_cells_to_fill_boxes(clear_cells, 64, 112, "minecraft:air"))

        # 1) Estanque inferior circular (r <= 11.4), borde biselado y agua cristalina
        for dx in range(-13, 14):
            for dz in range(-13, 14):
                d = math.hypot(dx, dz)
                x, z = fx + dx, fz + dz
                if 9.8 <= d <= 11.4:
                    self.set_block(wave, x, 63, z, "minecraft:polished_andesite")
                    self.set_block(wave, x, 64, z, "minecraft:smooth_sandstone")
                    if d <= 10.7:
                        self.set_block(wave, x, 65, z, "minecraft:smooth_quartz_slab[type=bottom]")
                elif d < 9.8:
                    self.set_block(wave, x, 62, z, "minecraft:polished_andesite")
                    self.set_block(wave, x, 63, z, "minecraft:water")
                    self.set_block(wave, x, 64, z, "minecraft:water")

                # Estanque superior escalonado y pedestal central
                if d <= 5.6:
                    self.set_block(wave, x, 64, z, "minecraft:polished_andesite")
                    self.set_block(wave, x, 65, z, "minecraft:end_stone_bricks")
                if 3.6 <= d <= 4.7:
                    self.set_block(wave, x, 66, z, "minecraft:smooth_sandstone")
                    if d >= 4.1:
                        self.set_block(wave, x, 67, z, "minecraft:smooth_sandstone_slab[type=bottom]")
                elif d < 3.6:
                    self.set_block(wave, x, 66, z, "minecraft:water")

        # 12 bolardos perimetrales de piedra caliza alrededor de la fuente (r=12.7)
        for k in range(12):
            ang = 2.0 * math.pi * k / 12.0
            bx = fx + int(round(12.7 * math.cos(ang)))
            bz = fz + int(round(12.7 * math.sin(ang)))
            self.set_block(wave, bx, 63, bz, "minecraft:polished_andesite")
            self.set_block(wave, bx, 64, bz, "minecraft:andesite_wall")
            if k % 3 == 0:
                self.set_block(wave, bx, 65, bz, "minecraft:iron_bars")
                self.set_block(wave, bx, 66, bz, "minecraft:lantern[hanging=false]")

        # 2) Pedestal cuadrado neoclásico (Y=66..74) con águilas y coronas doradas imperiales
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                for y in range(66, 75):
                    adx, adz = abs(dx), abs(dz)
                    is_corner = adx == 2 and adz == 2
                    is_face = (adx == 2 or adz == 2)
                    if y == 66:
                        blk = "minecraft:polished_andesite"
                    elif y == 67:
                        blk = "minecraft:end_stone_bricks"
                    elif y == 74:
                        blk = "minecraft:smooth_quartz"
                    elif is_face and not is_corner and adx + adz == 2 and y in (70, 71):
                        blk = "minecraft:gold_block" if y == 71 else "minecraft:raw_gold_block"
                    elif is_face and y in (69, 72) and not is_corner:
                        blk = "minecraft:chiseled_sandstone"
                    else:
                        blk = "minecraft:smooth_sandstone"
                    self.set_block(wave, fx + dx, y, fz + dz, blk)

        # Molduras salientes del zócalo y cornisa del pedestal (en cruz cardinal ±3)
        for sx, sz in ((3, 0), (-3, 0), (0, 3), (0, -3)):
            for t in (-1, 0, 1):
                px = fx + sx + (t if sx == 0 else 0)
                pz = fz + sz + (t if sz == 0 else 0)
                self.set_block(wave, px, 67, pz, "minecraft:smooth_sandstone_slab[type=bottom]")
                self.set_block(wave, px, 74, pz, "minecraft:smooth_quartz_slab[type=top]")

        # 3) 4 Esfinges egipcias de granito oscuro en las diagonales (Jacquemart, 1858)
        for sx, sz in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            # Pedestal diagonal saliente en piedra + cuerpo de león + cabeza real + chorro de agua
            for r_step in range(5, 10):
                for side in (-1, 0, 1):
                    px = fx + sx * r_step + (-sz * side if r_step <= 8 else 0)
                    pz = fz + sz * r_step + (sx * side if r_step <= 8 else 0)
                    if r_step <= 8:
                        self.set_block(wave, px, 64, pz, "minecraft:polished_andesite")
                        self.set_block(wave, px, 65, pz, "minecraft:end_stone_bricks")

            # Grupa trasera (r=5), torso (r=6), pecho y patas delanteras (r=7..8)
            for r_step in (5, 6, 7):
                bx, bz = fx + sx * r_step, fz + sz * r_step
                self.set_block(wave, bx, 66, bz, "minecraft:tuff")
                if r_step in (6, 7):
                    self.set_block(wave, bx, 67, bz, "minecraft:polished_andesite")
            # Cabeza con nemes egipcio + uraeus dorado (r=7, Y=68..69)
            hx, hz = fx + sx * 7, fz + sz * 7
            self.set_block(wave, hx, 68, hz, "minecraft:polished_diorite")
            self.set_block(wave, hx, 69, hz, "minecraft:gold_block")
            # Patas delanteras extendidas (r=8)
            self.set_block(wave, fx + sx * 8, 66, fz + sz * 7, "minecraft:tuff")
            self.set_block(wave, fx + sx * 7, 66, fz + sz * 8, "minecraft:tuff")
            # Chorro de agua en arco saliendo hacia el estanque inferior (r=8..9)
            self.set_block(wave, fx + sx * 8, 67, fz + sz * 8, "minecraft:light_blue_stained_glass_pane")
            self.set_block(wave, fx + sx * 9, 66, fz + sz * 9, "minecraft:light_blue_stained_glass_pane")
            self.set_block(wave, fx + sx * 9, 65, fz + sz * 9, "minecraft:light_blue_stained_glass_pane")

        # 4) 4 Estatuas alegóricas clásicas en mármol crema (Vigilancia, Justicia, Fuerza, Prudencia)
        for sx, sz in ((2, 0), (-2, 0), (0, 2), (0, -2)):
            st_x, st_z = fx + sx, fz + sz
            self.set_block(wave, st_x, 75, st_z, "minecraft:calcite")
            self.set_block(wave, st_x, 76, st_z, "minecraft:quartz_pillar")
            self.set_block(wave, st_x, 77, st_z, "minecraft:smooth_quartz")
            self.set_block(wave, st_x, 78, st_z, "minecraft:calcite")
            self.set_block(wave, st_x, 79, st_z, "minecraft:gold_block")

        # 5) Fuste de la Columna de la Palmera (Y=75..97) con 5 anillos dorados de victorias
        gold_rings = {79, 83, 87, 91, 95}
        for y in range(75, 98):
            is_ring = y in gold_rings
            rad = 1.65 if is_ring else (1.55 if y <= 76 else 1.25)
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    d = math.hypot(dx, dz)
                    if d <= rad:
                        if is_ring:
                            blk = "minecraft:gold_block" if d >= 0.9 else "minecraft:raw_gold_block"
                        elif y <= 76:
                            blk = "minecraft:smooth_quartz"
                        elif (abs(dx) + abs(dz) + y) % 2 == 0:
                            blk = "minecraft:chiseled_sandstone"
                        else:
                            blk = "minecraft:smooth_sandstone"
                        self.set_block(wave, fx + dx, y, fz + dz, blk)

        # 6) Capitel abocinado de hojas de palmera en bronce verdigris y oro (Y=97..99)
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)):
            self.set_block(wave, fx + dx, 97, fz + dz, "minecraft:waxed_oxidized_copper")
            self.set_block(wave, fx + dx, 98, fz + dz, "minecraft:gold_block" if dx * dz == 0 else "minecraft:waxed_oxidized_copper")
        for dx, dz, fdir in ((2, 0, "west"), (-2, 0, "east"), (0, 2, "north"), (0, -2, "south")):
            self.set_block(wave, fx + dx, 98, fz + dz, f"minecraft:waxed_oxidized_cut_copper_stairs[facing={fdir},half=top]")
            self.set_block(wave, fx + dx, 99, fz + dz, "minecraft:gold_block")
        self.set_block(wave, fx, 98, fz, "minecraft:gold_block")
        self.set_block(wave, fx, 99, fz, "minecraft:gold_block")

        # 7) Orbe + Victoria Alada dorada coronando la columna (Y=100..109, mirando al Sur / Pont au Change)
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                if abs(dx) + abs(dz) <= 1:
                    self.set_block(wave, fx + dx, 100, fz + dz, "minecraft:raw_gold_block")
                    self.set_block(wave, fx + dx, 101, fz + dz, "minecraft:gold_block")
        # Figura estilizada de la Victoria (Y=102..107) + brazos en alto con coronas de laurel
        for y in range(102, 108):
            self.set_block(wave, fx, y, fz, "minecraft:sea_lantern" if y == 106 else "minecraft:gold_block")
        # Alas desplegadas hacia atrás (Norte, Z-1) y hacia los flancos
        for wx in (-2, -1, 1, 2):
            wy_base = 104 if abs(wx) == 1 else 105
            self.set_block(wave, fx + wx, wy_base, fz - 1, "minecraft:raw_gold_block")
            self.set_block(wave, fx + wx, wy_base + 1, fz - 1, "minecraft:gold_block")
            self.set_block(wave, fx + wx, wy_base + 2, fz - 1, "minecraft:gold_block")
        # Brazos levantados sosteniendo coronas de laurel hacia adelante (+Z) y laterales
        self.set_block(wave, fx - 1, 106, fz + 1, "minecraft:gold_block")
        self.set_block(wave, fx + 1, 106, fz + 1, "minecraft:gold_block")
        self.set_block(wave, fx - 2, 107, fz + 1, "minecraft:raw_gold_block")
        self.set_block(wave, fx + 2, 107, fz + 1, "minecraft:raw_gold_block")
        self.set_block(wave, fx, 108, fz, "minecraft:gold_block")

    # =========================================================================
    # 3. PONT AU CHANGE (3 ARCOS + TAJAMARES + MEDALLONES «N» + BALAUSTRADA)
    # =========================================================================

    def _build_pont_au_change(self, wave: str) -> None:
        # Limpiar volumen superior del puente (Y=55..74) y restaurar lámina del Sena bajo arcos
        clear_bridge: set[tuple[int, int]] = set()
        for z in range(-484, -314):
            cx = pont_change_center_x(z)
            for x in range(int(cx - 19), int(cx + 20)):
                if abs(x - cx) <= 18.2:
                    clear_bridge.add((x, z))
        self.fill_boxes.extend(merge_cells_to_fill_boxes(clear_bridge, 63, 74, "minecraft:air", skip_protected=False))
        water_bridge: set[tuple[int, int]] = {
            (x, z)
            for x, z in clear_bridge
            if f5_bank_north(x) <= z <= f5_bank_south(x)
        }
        self.fill_boxes.extend(merge_cells_to_fill_boxes(water_bridge, 55, Y_SEINE_WATER, "minecraft:water", skip_protected=False))

        arches = [(-472.0, -425.0), (-421.0, -375.0), (-371.0, -324.0)]
        piers_z = (-423.0, -373.0)

        for z in range(-484, -315):
            cx = pont_change_center_x(z)
            deck_y = pont_change_deck_y(z)

            # Cota intradós del arco elíptico
            arch_under = None
            for za0, za1 in arches:
                if za0 <= z <= za1:
                    zm = 0.5 * (za0 + za1)
                    hr = 0.5 * (za1 - za0)
                    u = (z - zm) / hr
                    arch_under = int(round(53.0 + 10.2 * math.sqrt(max(0.0, 1.0 - u * u))))
                    break

            for x in range(int(cx - 19), int(cx + 20)):
                dx = x - cx
                adx = abs(dx)

                # Tajamares semicirculares sobresalientes (avant-becs) en ambas pilas (-423 y -373)
                pier_dist_z = min(abs(z - pz) for pz in piers_z)
                on_cutwater = pier_dist_z <= 2.6 and 13.8 <= adx <= 17.6
                if on_cutwater:
                    nose_dist = math.hypot(pier_dist_z, adx - 13.8)
                    if nose_dist <= 3.6:
                        cap_top = 60 if nose_dist <= 2.2 else 59
                        for y in range(Y_SEINE_BED, cap_top + 1):
                            if y == cap_top:
                                blk = "minecraft:smooth_sandstone_slab[type=bottom]" if nose_dist > 1.8 else "minecraft:smooth_sandstone"
                            elif y >= 57:
                                blk = "minecraft:cut_sandstone"
                            else:
                                blk = "minecraft:stone_bricks"
                            self.set_block(wave, x, y, z, blk)
                    continue

                if adx > 14.5:
                    continue

                is_cornice_edge = adx >= 13.4
                is_parapet = 12.8 <= adx <= 13.8
                is_sidewalk = 9.4 <= adx < 12.8

                # Tablero peatonal y calzada limpia parisiense
                if is_cornice_edge or is_parapet:
                    blk_deck = "minecraft:smooth_sandstone"
                elif is_sidewalk:
                    blk_deck = "minecraft:end_stone_bricks" if (int(x) + z) % 3 == 0 else "minecraft:smooth_sandstone"
                else:
                    if adx <= 0.6:
                        blk_deck = "minecraft:polished_andesite"
                    elif (int(x) + z) % 2 == 0:
                        blk_deck = "minecraft:andesite"
                    else:
                        blk_deck = "minecraft:cobblestone"
                self.set_block(wave, x, deck_y, z, blk_deck)

                # Cornisa saliente + balaustrada calada clásica + pasamanos + farolas de fundición
                if is_cornice_edge:
                    f_dir = "west" if dx > 0 else "east"
                    self.set_block(wave, x, deck_y, z, f"minecraft:smooth_quartz_stairs[facing={f_dir},half=top]")
                    self.set_block(wave, x, deck_y + 1, z, "minecraft:smooth_sandstone")
                    is_pier_pedestal = (pier_dist_z <= 1.2) or (z % 12 == 0)
                    if is_pier_pedestal:
                        self.set_block(wave, x, deck_y + 2, z, "minecraft:smooth_quartz")
                    else:
                        self.set_block(wave, x, deck_y + 2, z, "minecraft:diorite_wall")
                    self.set_block(wave, x, deck_y + 3, z, "minecraft:smooth_quartz_slab[type=bottom]")

                    # Farolas sobre pilas y estribos
                    if (pier_dist_z <= 0.45) or z in (-474, -322):
                        self.set_block(wave, x, deck_y + 3, z, "minecraft:deepslate_brick_wall")
                        self.set_block(wave, x, deck_y + 4, z, "minecraft:iron_bars")
                        self.set_block(wave, x, deck_y + 5, z, "minecraft:iron_bars")
                        self.set_block(wave, x, deck_y + 6, z, "minecraft:sea_lantern")
                        self.set_block(wave, x, deck_y + 7, z, "minecraft:deepslate_brick_wall")

                # Pilas y enjutas hasta el Sena
                is_pier_core = pier_dist_z <= 2.6 or z <= -472 or z >= -324
                if is_pier_core:
                    y_bot = Y_SEINE_BED if (adx >= 11.5 or int(round(adx)) % 4 == 0) else Y_SEINE_WATER
                    for y in range(y_bot, deck_y):
                        # Medallón imperial esculpido con láurea en caras exteriores sobre las dos pilas
                        if adx >= 12.6 and pier_dist_z <= 2.5 and 60 <= y <= 64 and z <= -326 and z >= -470:
                            r_med = math.hypot(pier_dist_z, y - 62.0)
                            if r_med <= 0.9:
                                blk_w = "minecraft:gold_block"
                            elif r_med <= 2.1:
                                blk_w = "minecraft:chiseled_sandstone"
                            else:
                                blk_w = "minecraft:smooth_sandstone"
                            self.set_block(wave, x, y, z, blk_w)
                        else:
                            blk_w = "minecraft:cut_sandstone" if y >= 61 else "minecraft:stone_bricks"
                            self.set_block(wave, x, y, z, blk_w)
                elif arch_under is not None:
                    # Bóveda del arco + anillo de dovelas saliente en caras Este/Oeste
                    for y in range(arch_under, deck_y):
                        is_archivolt = (y <= arch_under + 1) and adx >= 12.6
                        blk_a = "minecraft:smooth_quartz" if is_archivolt else ("minecraft:smooth_sandstone" if adx >= 12.6 else "minecraft:cut_sandstone")
                        self.set_block(wave, x, y, z, blk_a)
                    # Garantizar ojo abierto del arco sobre el río
                    for y in range(Y_SEINE_WATER + 1, arch_under):
                        self.set_block(wave, x, y, z, "minecraft:air", allow_air=True)

        # Medallones limpios con monograma imperial «N» de Napoleón III en ambas caras de cada pila
        for pz in piers_z:
            cx_p = pont_change_center_x(pz)
            for side_sign, yaw_deg in ((1.0, 270), (-1.0, 90)):
                mx = cx_p + side_sign * 14.58
                nbt = (
                    f'{{Tags:["paris_chatelet_hero"],billboard:"fixed",alignment:"center",'
                    f'background:{MEDALLION_N_BG},brightness:{{block:15,sky:15}},'
                    f'line_width:90,shadow:1b,see_through:0b,'
                    f'Rotation:[{yaw_deg}f,0f],'
                    f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[1.25f,1.25f,1.25f]}},'
                    f'text:{{text:"",extra:[{{text:"⚜ N ⚜",color:"#4A3510",bold:1b}}]}}}}'
                )
                self.displays.append((mx, 62.6, pz + 0.5, nbt))

    # =========================================================================
    # 4. PLACE DU CHÂTELET: PAVIMENTO RADIAL, BOSQUETES DE PLÁTANOS Y BANCOS
    # =========================================================================

    def _place_plane_tree(self, wave: str, tx: int, tz: int, height: int = 9) -> None:
        self.set_block(wave, tx, Y_PARVIS_TOP, tz, "minecraft:dirt" if False else "minecraft:grass_block")
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            self.set_block(wave, tx + dx, Y_PARVIS_TOP, tz + dz, "minecraft:polished_andesite")
        for y in range(64, 64 + height - 3):
            self.set_block(wave, tx, y, tz, "minecraft:oak_log")
        cy = 64 + height - 2
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                for dy in range(-2, 3):
                    d2 = dx * dx + dz * dz + (dy * 1.25) ** 2
                    if d2 <= 9.5 and not (dx == 0 and dz == 0 and dy < 0):
                        blk = "minecraft:azalea_leaves" if (dx + dy + dz) % 3 == 0 else "minecraft:oak_leaves"
                        self.set_block(wave, tx + dx, cy + dy, tz + dz, blk)

    def _build_plaza_polish(self) -> None:
        wave = "Wave4_Plaza_Chatelet_y_Arbolado"
        px0, px1, pz0, pz1 = PLACE_CHATELET_BOX

        # Pavimentación radial refinada (evitando zona fuente r<=12 y zona protegida)
        for x in range(px0, px1 + 1):
            bn = f5_bank_north(x)
            for z in range(pz0, min(pz1 + 1, bn - 3)):
                d_f = math.hypot(x - FONTAINE_X, z - FONTAINE_Z)
                if d_f <= 12.2:
                    continue
                on_cross = abs(x - FONTAINE_X) <= 1 or abs(z - FONTAINE_Z) <= 1
                on_diag = abs(abs(x - FONTAINE_X) - abs(z - FONTAINE_Z)) <= 1 and d_f <= 36.0
                on_ring = (17.2 <= d_f <= 18.4) or (29.5 <= d_f <= 30.6)
                if on_ring:
                    blk = "minecraft:end_stone_bricks"
                elif on_cross or on_diag or x % 16 == 0 or z % 16 == 0:
                    blk = "minecraft:polished_andesite"
                elif (x * 7 + z * 11) % 19 == 0:
                    blk = "minecraft:cut_sandstone"
                else:
                    blk = "minecraft:smooth_sandstone"
                self.set_block(wave, x, Y_PARVIS_TOP, z, blk)

        # Bosquetes simétricos de plátanos parisienses flanqueando el sector Norte de la plaza
        # (despejados ante los pórticos de ambos teatros, fuente y Colonne Morris)
        tree_coords = [
            (-470, -596), (-456, -596), (-470, -582), (-456, -582),
            (-412, -596), (-398, -596), (-412, -582), (-398, -582),
        ]
        for tx, tz in tree_coords:
            self._place_plane_tree(wave, tx, tz, height=9)

        # Bancos parisienses Davioud mirando a la Fontaine du Palmier (N, S, E, O a r≈16.5)
        benches = [
            ((-435, -434, -433), -570, "south", "ew"),
            ((-435, -434, -433), -536, "north", "ew"),
            (-417, (-554, -553, -552), "west", "ns"),
            (-451, (-554, -553, -552), "east", "ns"),
        ]
        for bx, bz, facing, axis in benches:
            if axis == "ew":
                for x in bx:
                    self.set_block(wave, x, 64, bz, f"minecraft:dark_oak_stairs[facing={facing}]")
                self.set_block(wave, min(bx) - 1, 64, bz, "minecraft:warped_trapdoor[facing=west,open=true]")
                self.set_block(wave, max(bx) + 1, 64, bz, "minecraft:warped_trapdoor[facing=east,open=true]")
            else:
                for z in bz:
                    self.set_block(wave, bx, 64, z, f"minecraft:dark_oak_stairs[facing={facing}]")
                self.set_block(wave, bx, 64, min(bz) - 1, "minecraft:warped_trapdoor[facing=north,open=true]")
                self.set_block(wave, bx, 64, max(bz) + 1, "minecraft:warped_trapdoor[facing=south,open=true]")

        # Candelabros parisienses elegantes en las cuatro esquinas de Place du Châtelet
        for lx, lz in ((-462, -572), (-406, -572), (-462, -534), (-406, -534), (-452, -496), (-416, -496)):
            self.set_block(wave, lx, 64, lz, "minecraft:deepslate_brick_wall")
            self.set_block(wave, lx, 65, lz, "minecraft:iron_bars")
            self.set_block(wave, lx, 66, lz, "minecraft:iron_bars")
            self.set_block(wave, lx, 67, lz, "minecraft:sea_lantern")
            self.set_block(wave, lx, 68, lz, "minecraft:deepslate_brick_wall")

    def build_all(self) -> dict[str, int]:
        self._build_pont_au_change("Wave1_Pont_au_Change_Hero")
        self._build_fontaine_du_palmier("Wave2_Fontaine_du_Palmier_Hero")
        self._build_theater_davioud(
            "Wave3a_Theatre_du_Chatelet_Hero",
            (1, 85, 261),
            facing_east=True,
            title_text="THÉÂTRE DU CHÂTELET",
            has_lantern_cupola=False,
        )
        self._build_theater_davioud(
            "Wave3b_Theatre_de_la_Ville_Hero",
            (92,),
            facing_east=False,
            title_text="THÉÂTRE DE LA VILLE",
            has_lantern_cupola=True,
        )
        self._build_plaza_polish()
        return {
            "total_voxels": len(self.voxels),
            "fill_boxes": len(self.fill_boxes),
            "displays": len(self.displays),
        }

    # =========================================================================
    # VERIFICACIÓN PEATONAL 3D + RENDERS ORTOGRÁFICO E ISOMÉTRICO 3D
    # =========================================================================

    def _is_walkable(self, x: int, y: int, z: int) -> bool:
        g = base_block_id(self.get_block(x, y - 1, z))
        h1 = base_block_id(self.get_block(x, y, z))
        h2 = base_block_id(self.get_block(x, y + 1, z))
        return (g not in NON_SOLID_SET) and (h1 == "minecraft:air") and (h2 == "minecraft:air")

    def verify_walkability(self) -> tuple[bool, dict[str, Any]]:
        start = (-428, 67, -400)  # centro del Pont au Change
        targets = {
            "Pont_au_Change_Centro": (-428, 67, -400),
            "Fontaine_du_Palmier_Sur": (-434, 64, -536),
            "Claire_Delacroix_Colonne_Morris": (-478, 64, -538),
            "Foyer_Theatre_du_Chatelet": (-504, 64, -552),
            "Foyer_Theatre_de_la_Ville": (-364, 64, -555),
        }
        visited = {start}
        q = deque([(start, 0)])
        found: dict[str, int] = {}
        while q and len(found) < len(targets):
            (x, y, z), dist = q.popleft()
            for nm, (tx, ty, tz) in targets.items():
                if nm not in found and abs(x - tx) <= 2 and abs(y - ty) <= 1 and abs(z - tz) <= 2:
                    found[nm] = dist
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = x + dx, z + dz
                if not (-525 <= nx <= -345 and -615 <= nz <= -318):
                    continue
                for ny in (y, y - 1, y + 1):
                    if 63 <= ny <= 70 and (nx, ny, nz) not in visited and self._is_walkable(nx, ny, nz):
                        visited.add((nx, ny, nz))
                        q.append(((nx, ny, nz), dist + 1))
        return len(found) == len(targets), {
            "visited": len(visited),
            "targets": {k: {"pos": v, "ok": k in found, "steps": found.get(k)} for k, v in targets.items()},
        }

    def render_elevations(self, bfs: dict[str, Any]) -> Path:
        img = Image.new("RGB", (1920, 1180), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 15)
        except Exception:
            f_title = f_sub = ImageFont.load_default()

        # Panel 1: Planta aérea Place du Châtelet + Pont au Change (X=-632..-304, Z=-614..-316)
        ax0, ax1, az0, az1 = -632, -304, -614, -316
        aw, ah = ax1 - ax0 + 1, az1 - az0 + 1
        top = np.full((ah, aw, 3), (38, 44, 52), dtype=np.uint8)
        for x in range(ax0, ax1 + 1):
            bn, bs = f5_bank_north(x), f5_bank_south(x)
            for z in range(az0, az1 + 1):
                if bn <= z <= bs:
                    top[z - az0, x - ax0] = (34, 96, 162)
        top_ys: dict[tuple[int, int], tuple[int, str]] = {}
        for (x, y, z), blk in self.voxels.items():
            b = base_block_id(blk)
            if b == "minecraft:air" or not (ax0 <= x <= ax1 and az0 <= z <= az1):
                continue
            prev = top_ys.get((x, z))
            if prev is None or y > prev[0]:
                top_ys[(x, z)] = (y, b)
        for (x, z), (y, b) in top_ys.items():
            shade = min(1.16, 0.78 + max(0, y - 62) * 0.007)
            c = BLOCK_RGB.get(b, (190, 190, 190))
            top[z - az0, x - ax0] = tuple(min(255, int(v * shade)) for v in c)
        sc_a = 2.15
        top_im = Image.fromarray(top).resize((int(aw * sc_a), int(ah * sc_a)), Image.Resampling.NEAREST)
        img.paste(top_im, (36, 92))
        draw.rectangle([34, 90, 36 + top_im.width + 2, 92 + top_im.height + 2], outline=(98, 220, 255), width=2)
        draw.text((36, 68), "Planta General Aérea (Théâtre du Châtelet · Fontaine · Théâtre de la Ville · Pont au Change)", fill=(135, 220, 250), font=f_sub)

        # Panel 2: Alzado frontal Théâtre du Châtelet mirando desde la plaza hacia el Oeste (Z=-590..-516, Y=62..125)
        cz0, cz1, cy0, cy1 = -590, -516, 62, 125
        ch_arr = np.full((cy1 - cy0 + 1, cz1 - cz0 + 1, 3), (20, 30, 44), dtype=np.uint8)
        for z in range(cz0, cz1 + 1):
            for y in range(cy0, cy1 + 1):
                for x in range(-487, -558, -1):
                    b = base_block_id(self.get_block(x, y, z))
                    if b != "minecraft:air":
                        depth_dim = max(0.68, 1.0 - max(0, -491 - x) * 0.012)
                        col = BLOCK_RGB.get(b, (210, 195, 160))
                        ch_arr[cy1 - y, z - cz0] = tuple(int(v * depth_dim) for v in col)
                        break
        ch_im = Image.fromarray(ch_arr).resize(((cz1 - cz0 + 1) * 7, (cy1 - cy0 + 1) * 7), Image.Resampling.NEAREST)
        px2 = 36 + top_im.width + 36
        img.paste(ch_im, (px2, 92))
        draw.rectangle([px2 - 2, 90, px2 + ch_im.width + 2, 92 + ch_im.height + 2], outline=(245, 200, 92), width=2)
        draw.text((px2, 68), "Alzado Frontal: Théâtre du Châtelet (Pabellones + Logia Corintia + Óculos + Cúpula Zinc)", fill=(248, 224, 150), font=f_sub)

        # Panel 3: Alzado cercano Fontaine du Palmier (X=-449..-419, Y=62..111)
        fx0, fx1, fy0, fy1 = -449, -419, 62, 111
        fp_arr = np.full((fy1 - fy0 + 1, fx1 - fx0 + 1, 3), (20, 30, 44), dtype=np.uint8)
        for x in range(fx0, fx1 + 1):
            for y in range(fy0, fy1 + 1):
                for z in range(-538, -568, -1):
                    b = base_block_id(self.get_block(x, y, z))
                    if b != "minecraft:air":
                        depth_dim = max(0.75, 1.0 - max(0, (-540) - z) * 0.015)
                        col = BLOCK_RGB.get(b, (215, 200, 155))
                        fp_arr[fy1 - y, x - fx0] = tuple(int(v * depth_dim) for v in col)
                        break
        fp_im = Image.fromarray(fp_arr).resize(((fx1 - fx0 + 1) * 10, (fy1 - fy0 + 1) * 10), Image.Resampling.NEAREST)
        img.paste(fp_im, (px2, 575))
        draw.rectangle([px2 - 2, 573, px2 + fp_im.width + 2, 575 + fp_im.height + 2], outline=(245, 200, 92), width=2)
        draw.text((px2, 550), "Fontaine du Palmier (Esfinges + Estatua Victoria Y=109)", fill=(248, 224, 150), font=f_sub)

        # Panel 4: Alzado Lateral Pont au Change mirando desde el Este hacia el Oeste (Z=-484..-316, Y=53..74)
        bz0, bz1, by0, by1 = -484, -316, 53, 74
        br_arr = np.full((by1 - by0 + 1, bz1 - bz0 + 1, 3), (20, 30, 44), dtype=np.uint8)
        for z in range(bz0, bz1 + 1):
            cx = int(round(pont_change_center_x(z)))
            for y in range(by0, by1 + 1):
                for x in range(cx + 19, cx - 1, -1):
                    b = base_block_id(self.get_block(x, y, z))
                    if b != "minecraft:air":
                        col = BLOCK_RGB.get(b, (200, 185, 150))
                        if b == "minecraft:water":
                            col = (34, 96, 162)
                        br_arr[by1 - y, z - bz0] = col
                        break
        br_im = Image.fromarray(br_arr).resize(((bz1 - bz0 + 1) * 4, (by1 - by0 + 1) * 9), Image.Resampling.NEAREST)
        img.paste(br_im, (px2 + 375, 575))
        draw.rectangle([px2 + 373, 573, px2 + 375 + br_im.width + 2, 575 + br_im.height + 2], outline=(98, 220, 255), width=2)
        draw.text((px2 + 375, 550), "Pont au Change (3 Arcos + Tajamares + Medallones N + Balaustrada)", fill=(135, 220, 250), font=f_sub)

        # Panel 5: Alzado frontal Théâtre de la Ville (Z=-590..-520, Y=62..123, mirando desde la plaza hacia el Este)
        tvz0, tvz1, tvy0, tvy1 = -590, -520, 62, 123
        tv_arr = np.full((tvy1 - tvy0 + 1, tvz1 - tvz0 + 1, 3), (20, 30, 44), dtype=np.uint8)
        for z in range(tvz0, tvz1 + 1):
            for y in range(tvy0, tvy1 + 1):
                for x in range(-379, -310):
                    b = base_block_id(self.get_block(x, y, z))
                    if b != "minecraft:air":
                        depth_dim = max(0.70, 1.0 - max(0, x - (-376)) * 0.012)
                        col = BLOCK_RGB.get(b, (210, 195, 160))
                        tv_arr[tvy1 - y, z - tvz0] = tuple(int(v * depth_dim) for v in col)
                        break
        tv_im = Image.fromarray(tv_arr).resize(((tvz1 - tvz0 + 1) * 6, (tvy1 - tvy0 + 1) * 6), Image.Resampling.NEAREST)
        img.paste(tv_im, (36, 770))
        draw.rectangle([34, 768, 36 + tv_im.width + 2, 770 + tv_im.height + 2], outline=(245, 200, 92), width=2)
        draw.text((36, 746), "Alzado Frontal: Théâtre de la Ville (Logia + Cúpula Zinc con Linterna Octogonal)", fill=(248, 224, 150), font=f_sub)

        ok_cnt = sum(1 for v in bfs["targets"].values() if v["ok"])
        draw.text((36, 16), "PLACE DU CHÂTELET & PONT AU CHANGE — REMODELACIÓN 3D MONUMENTAL (GABRIEL DAVIOUD)", fill=(248, 232, 182), font=f_title)
        draw.text(
            (36, 44),
            f"Vóxeles arquitectónicos: {len(self.voxels):,} | Fill-boxes limpieza: {len(self.fill_boxes):,} | Rótulos/Medallones: {len(self.displays)} | BFS Peatonal: {ok_cnt}/{len(bfs['targets'])}",
            fill=(155, 228, 192),
            font=f_sub,
        )
        img.save(ELEVATIONS_PNG, format="PNG")
        return ELEVATIONS_PNG

    def render_isometric_3d(self) -> Path:
        """Renderiza una vista isométrica 3D sombreada real del conjunto Châtelet + Pont au Change."""
        w_img, h_img = 1920, 1200
        canvas = np.full((h_img, w_img, 3), (15, 21, 30), dtype=np.uint8)
        zbuf = np.full((h_img, w_img), -1e9, dtype=np.float32)

        # Incluir suelo de la plaza, agua del Sena y todos los vóxeles del conjunto (-630..-304, -606..-316)
        sx0, sx1, sz0, sz1 = -630, -304, -606, -316
        pts: list[tuple[int, int, int, tuple[int, int, int]]] = []

        # Base rápida de río y suelo fuera de vóxeles sobreescritos
        for x in range(sx0, sx1 + 1):
            bn, bs = f5_bank_north(x), f5_bank_south(x)
            for z in range(sz0, sz1 + 1):
                if (x, 63, z) not in self.voxels:
                    if bn <= z <= bs:
                        pts.append((x, Y_SEINE_WATER, z, (36, 98, 164)))
                    else:
                        pts.append((x, Y_PARVIS_TOP, z, (186, 172, 134)))

        for (x, y, z), blk in self.voxels.items():
            b = base_block_id(blk)
            if b == "minecraft:air" or not (sx0 <= x <= sx1 and sz0 <= z <= sz1):
                continue
            pts.append((x, y, z, BLOCK_RGB.get(b, (205, 195, 160))))

        # Cámara mirando desde Sur-Este (+X, +Z) hacia Nor-Oeste (-X, -Z)
        cx, cz = -445.0, -475.0
        scale_u = 3.2
        scale_v = 1.7
        scale_y = 3.4
        ox, oy = 1040, 680

        for x, y, z, (r, g, b) in pts:
            rx = x - cx
            rz = z - cz
            ry = y - 63.0
            sx = int(round(ox + (rx - rz * 0.85) * scale_u * 0.78))
            sy = int(round(oy + (rx * 0.45 + rz * 0.55) * scale_v - ry * scale_y))
            depth = (rx + rz) + ry * 0.35
            if not (2 <= sx < w_img - 4 and 2 <= sy < h_img - 4):
                continue
            # Iluminación direccional suave por cota y orientación
            shade = min(1.18, 0.78 + ry * 0.008)
            col_top = (min(255, int(r * shade)), min(255, int(g * shade)), min(255, int(b * shade)))
            col_side = (max(0, int(col_top[0] * 0.80)), max(0, int(col_top[1] * 0.80)), max(0, int(col_top[2] * 0.80)))
            for py in range(sy, min(h_img, sy + 4)):
                c_use = col_top if py < sy + 2 else col_side
                for px in range(sx, min(w_img, sx + 4)):
                    if depth > zbuf[py, px]:
                        zbuf[py, px] = depth
                        canvas[py, px] = c_use

        img = Image.fromarray(canvas)
        draw = ImageDraw.Draw(img)
        try:
            f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 24)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 16)
        except Exception:
            f_title = f_sub = ImageFont.load_default()
        draw.text((36, 20), "VISTA 3D ISOMÉTRICA — PLACE DU CHÂTELET, FONTAINE DU PALMIER & PONT AU CHANGE", fill=(248, 232, 182), font=f_title)
        draw.text((36, 52), "Théâtre du Châtelet (izq.) · Fontaine du Palmier (centro, Y=109) · Théâtre de la Ville (dcha.) · Pont au Change (primer plano)", fill=(140, 222, 250), font=f_sub)
        img.save(ISO_3D_PNG, format="PNG")
        return ISO_3D_PNG


def inject_live(builder: ChateletHeroBuilder, batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    strips = [(-640, -525), (-524, -415), (-414, -300)]
    wave_order = (
        "Wave1_Pont_au_Change_Hero",
        "Wave2_Fontaine_du_Palmier_Hero",
        "Wave3a_Theatre_du_Chatelet_Hero",
        "Wave3b_Theatre_de_la_Ville_Hero",
        "Wave4_Plaza_Chatelet_y_Arbolado",
    )
    total_sent = 0
    for sx0, sx1 in strips:
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} -620 {sx1} -310"})
        time.sleep(0.45)

        # Limpiar rótulos arquitectónicos previos en esta franja (nunca toca Pelles Starck `paris_history_plaque`)
        try:
            mc_bridge.request_json("/mcp/command", {"command": "kill @e[tag=paris_chatelet_hero]"})
        except mc_bridge.BridgeConnectionError:
            pass

        # Fase 1: limpieza exacta mediante /fill boxes recortadas a la franja cargada
        strip_fills = [
            (max(sx0, x0), y0, z0, min(sx1, x1), y1, z1, blk)
            for (x0, y0, z0, x1, y1, z1, blk) in builder.fill_boxes
            if x1 >= sx0 and x0 <= sx1
        ]
        for x0, y0, z0, x1, y1, z1, blk in strip_fills:
            try:
                mc_bridge.request_json("/mcp/command", {"command": f"fill {x0} {y0} {z0} {x1} {y1} {z1} {blk}"})
            except mc_bridge.BridgeConnectionError as exc:
                msg = str(exc).lower()
                if "no se han rellenado" in msg or "no blocks were filled" in msg:
                    continue
                raise
        print(f"  [Live Franja {sx0}..{sx1}] Limpieza {len(strip_fills)} cajas OK.", flush=True)

        # Fase 2: inyección de olas arquitectónicas ordenadas dentro de la franja
        for wname in wave_order:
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
            print(f"  [Live Franja {sx0}..{sx1}] {wname:32s}: {len(payload):,} bloques OK", flush=True)
            time.sleep(0.12)

        # Fase 3: TextDisplays arquitectónicos dentro de esta franja
        for dx, dy, dz, nbt in builder.displays:
            if sx0 <= dx <= sx1:
                res = mc_bridge.request_json("/mcp/command", {"command": f"summon minecraft:text_display {dx:.2f} {dy:.2f} {dz:.2f} {nbt}"})
                if not res.get("ok"):
                    raise RuntimeError(f"Error al crear TextDisplay arquitectónico: {res}")

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== CHÂTELET HERO UPGRADE COMPLETADO EN VIVO ({total_sent:,} bloques + {len(builder.displays)} relieves + /mcp/save OK) ===")


def main() -> None:
    parser = argparse.ArgumentParser(description="Remodelación 3D monumental de Place du Châtelet & Pont au Change.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida bloques, conectividad 3D y genera renders.")
    grp.add_argument("--live", action="store_true", help="Inyecta la remodelación 3D en directo en Minecraft.")
    args = parser.parse_args()

    builder = ChateletHeroBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_walkability()
    p_elev = builder.render_elevations(bfs)
    p_iso = builder.render_isometric_3d()

    print("=" * 80)
    print(f"CHÂTELET 3D UPGRADE VALIDADO | Vóxeles: {counts['total_voxels']:,} | Fill-boxes: {counts['fill_boxes']:,} | Displays: {counts['displays']}")
    print(f"Alzados: {p_elev}")
    print(f"Vista 3D: {p_iso}")
    for k, info in bfs["targets"].items():
        print(f"  BFS {k:34s}: {'OK' if info['ok'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)

    if not all_ok:
        raise RuntimeError("Fallo de conectividad peatonal BFS 3D tras la remodelación.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft.")
        return

    inject_live(builder)


if __name__ == "__main__":
    main()
