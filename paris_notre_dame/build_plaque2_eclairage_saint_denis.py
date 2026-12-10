#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Placa #2: «L'éclairage public au XIXe siècle» (2 rue Saint-Denis)
y entorno 3D de La Chambre des Notaires de Paris (1er ARR. · Saint-Germain-l'Auxerrois).

Incluye:
  1. La Chambre des Notaires de Paris [IGN 93, 284] (1855–1857, Pellechet & Rohault de Fleury):
     - Proa ceremonial Sur (3 grandes arcadas con verjas, pilastras corintias pareadas, frontones,
       balaustradas, cornisa saliente y cubierta amansardada continua de pizarra con 5 lucernas).
     - Fachada Oeste sobre 2 rue Saint-Denis (zócalo almohadillado donde reposa la placa oficial).
  2. Manzana Haussmanniana opuesta [IGN 538, 172] (1–3 rue Saint-Denis / Avenue Victoria):
     - Comercios en planta baja, balcones corridos de hierro forjado en pisos 2º y 5º y mansarda.
  3. Museo al aire libre de las 3 Eras del Alumbrado Parisiense en la acera de 2 rue Saint-Denis:
     - 1800 Réverbère suspendido de aceite (Philippe Lebon / termolámpara).
     - 1857 Candélabre Oudry de gas (modelo exacto Marville / Grands Boulevards).
     - 1889–1914 Farola eléctrica Belle Époque (globo eléctrico blanco y CPDE).
  4. Pelle Starck oficial «L'ÉCLAIRAGE PUBLIC AU XIXe SIÈCLE · 2 rue Saint-Denis» en (-465, 64, -665)
     junto al ingeniero Victorien Marchand (-467.5, 64, -664.5) y placa azul de la Rue Saint-Denis.

Uso:
  python paris_notre_dame/build_plaque2_eclairage_saint_denis.py --dry-run
  python paris_notre_dame/build_plaque2_eclairage_saint_denis.py --live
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
from build_chatelet_hero_upgrade import (  # noqa: E402
    BLOCK_RGB as _HERO_RGB,
    NON_SOLID_SET as _HERO_NON_SOLID,
    VALID_BASE_BLOCKS as _HERO_VALID,
    base_block_id,
    merge_cells_to_fill_boxes,
)
from build_history_plaque_scenes import STARCK_BG, _snbt_str, build_pelle_starck_nbt  # noqa: E402
from build_phase3_paris_surroundings import point_in_ring  # noqa: E402
from paris_coords import Y_PARVIS_TOP, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ELEVATIONS_PNG = PARIS_DIR / "plaque2_eclairage_elevations.png"
ISO_3D_PNG = PARIS_DIR / "plaque2_eclairage_iso_3d.png"

VALID_BLOCKS = _HERO_VALID | {
    "minecraft:polished_deepslate",
    "minecraft:deepslate_tile_stairs",
    "minecraft:glowstone",
    "minecraft:gray_concrete",
    "minecraft:green_terracotta",
    "minecraft:red_terracotta",
}

BLOCK_RGB = {
    **_HERO_RGB,
    "minecraft:polished_deepslate": (68, 72, 82),
    "minecraft:deepslate_tile_stairs": (56, 60, 70),
    "minecraft:deepslate_tiles": (56, 60, 70),
    "minecraft:glowstone": (252, 218, 128),
    "minecraft:gray_concrete": (92, 96, 102),
    "minecraft:green_terracotta": (48, 102, 66),
    "minecraft:red_terracotta": (146, 62, 54),
}

NON_SOLID_SET = _HERO_NON_SOLID | {"minecraft:glowstone"}

BLUE_STREET_BG = int.from_bytes(bytes.fromhex("EB143C78"), "big", signed=True)
LAMP_LABEL_BG = int.from_bytes(bytes.fromhex("D8242830"), "big", signed=True)
FRIEZE_BG = int.from_bytes(bytes.fromhex("C02A2622"), "big", signed=True)


def validate_block(spec: str) -> None:
    if base_block_id(spec) not in VALID_BLOCKS:
        raise ValueError(f"Bloque desconocido o inválido: {spec}")
    if "[" in spec and not spec.endswith("]"):
        raise ValueError(f"Sintaxis blockstate inválida: {spec}")


def build_street_sign_nbt(arr_line: str, street_line: str, yaw_deg: int) -> str:
    extra = ",".join(
        [
            f'{{text:{_snbt_str(arr_line + chr(10))},color:"#D9EAFF",bold:1b}}',
            f'{{text:{_snbt_str(street_line)},color:"white",bold:1b}}',
        ]
    )
    return (
        f'{{Tags:["paris_plaque2_hero"],billboard:"fixed",alignment:"center",'
        f'background:{BLUE_STREET_BG},brightness:{{block:15,sky:15}},'
        f'line_width:190,shadow:1b,see_through:0b,'
        f'Rotation:[{yaw_deg}f,0f],'
        f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[0.72f,0.72f,0.72f]}},'
        f'text:{{text:"",extra:[{extra}]}}}}'
    )


def build_lamp_caption_nbt(era: str, desc: str, yaw_deg: int) -> str:
    extra = ",".join(
        [
            f'{{text:{_snbt_str(era + chr(10))},color:"#F5C85C",bold:1b}}',
            f'{{text:{_snbt_str(desc)},color:"#E6ECEF",bold:0b}}',
        ]
    )
    return (
        f'{{Tags:["paris_plaque2_hero"],billboard:"center",alignment:"center",'
        f'background:{LAMP_LABEL_BG},brightness:{{block:15,sky:15}},'
        f'line_width:190,shadow:1b,see_through:0b,'
        f'Rotation:[{yaw_deg}f,0f],'
        f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[0.58f,0.58f,0.58f]}},'
        f'text:{{text:"",extra:[{extra}]}}}}'
    )


def build_local_pelle_nbt(title: str, arr: str, subtitle: str, yaw_deg: int) -> str:
    parts = [
        f'{{text:{_snbt_str("HISTOIRE DE PARIS · " + arr + chr(10))},color:"#F5C85C",bold:1b}}',
        f'{{text:{_snbt_str(title)},color:"white",bold:1b}}',
        f'{{text:{_snbt_str(chr(10) + subtitle)},color:"#C8D0D8",bold:0b}}',
    ]
    return (
        f'{{Tags:["paris_plaque2_hero"],billboard:"fixed",alignment:"center",'
        f'background:{STARCK_BG},brightness:{{block:15,sky:15}},'
        f'line_width:235,shadow:1b,see_through:0b,'
        f'Rotation:[{yaw_deg}f,0f],'
        f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[0.85f,0.85f,0.85f]}},'
        f'text:{{text:"",extra:[{",".join(parts)}]}} }}'
    )


class Plaque2SaintDenisBuilder:
    """Constructor 3D para 2 rue Saint-Denis, Chambre des Notaires y Museo de Iluminación."""

    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.displays: list[tuple[float, float, float, str]] = []
        self.ign_feats = json.loads((DATA_DIR / "ign_bdtopo_chatelet_rivoli.geojson").read_text(encoding="utf-8")).get("features") or []

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        validate_block(block)
        ix, iy, iz = int(x), int(y), int(z)
        if not (-560 <= ix <= -415 and -720 <= iz <= -613 and 55 <= iy <= 125):
            return
        if block == "minecraft:air":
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
    # 1. LA CHAMBRE DES NOTAIRES DE PARIS (IGN[93] + IGN[284])
    # =========================================================================

    def _build_chambre_des_notaires(self, wave: str) -> None:
        fp = self._load_footprint((93, 284))
        if not fp:
            raise RuntimeError("Huella IGN[93,284] vacía para Chambre des Notaires")

        # Limpiar volumen previo exacto sin invadir la calzada ni Place du Châtelet
        self.fill_boxes.extend(merge_cells_to_fill_boxes(fp, 64, 114, "minecraft:air", skip_protected=False))

        # Guardar perfil oeste exacto de la fachada sobre 2 rue Saint-Denis para alinear el réverbère
        self.notaires_west_by_z: dict[int, int] = {}
        for x, z in fp:
            if z not in self.notaires_west_by_z or x < self.notaires_west_by_z[z]:
                self.notaires_west_by_z[z] = x

        edge_depth: dict[tuple[int, int], int] = {}
        for x, z in fp:
            d = 10
            for r in range(1, 10):
                if any((x + dx, z + dz) not in fp for dx in (-r, 0, r) for dz in (-r, 0, r) if abs(dx) + abs(dz) == r):
                    d = r - 1
                    break
            edge_depth[(x, z)] = d

        # Centros de los 3 arcos monumentales de la proa Sur (Z = -630..-633, X = -450..-426)
        prow_bays_x = (-446, -438, -430)
        prow_piers_x = (-450, -442, -434, -426)

        for x, z in fp:
            d = edge_depth[(x, z)]
            on_south_prow = (-636 <= z <= -630) and (-451 <= x <= -425)
            in_vestibule = (-641 <= z <= -630) and (-449 <= x <= -427)

            # Pavimento exterior o vestíbulo noble
            if in_vestibule:
                is_runner = abs(x - (-438)) <= 1
                self.set_block(wave, x, Y_PARVIS_TOP, z, "minecraft:polished_diorite" if is_runner else "minecraft:smooth_quartz")
                if z <= -632:
                    self.set_block(wave, x, 74, z, "minecraft:gold_block" if (x + z) % 5 == 0 else "minecraft:smooth_quartz")
                    if x == -438 and z == -636:
                        self.set_block(wave, x, 73, z, "minecraft:iron_bars")
                        self.set_block(wave, x, 72, z, "minecraft:lantern[hanging=true]")
            elif d <= 1:
                self.set_block(wave, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")

            # Tejado amansardado continuo en pizarra oscura (Y=94..102, 100% sólido sin huecos)
            roof_step = min(4, d)
            if roof_step <= 3:
                ry = 94 + roof_step * 2
                for y_r in range(max(94, ry - 1), ry + 2):
                    self.set_block(wave, x, y_r, z, "minecraft:deepslate_tiles")
            else:
                self.set_block(wave, x, 101, z, "minecraft:light_gray_concrete" if (x + z) % 4 else "minecraft:polished_andesite")

            # Chimeneas de piedra parisienses coronando la mansarda
            if d in (4, 5) and z in (-644, -660, -678) and x in (-442, -434):
                for cy in range(102, 107):
                    self.set_block(wave, x, cy, z, "minecraft:smooth_quartz_slab[type=bottom]" if cy == 106 else "minecraft:smooth_sandstone")

            if d > 1:
                continue

            # Fachada Ceremonial Sur hacia Place du Châtelet / Avenue Victoria
            if on_south_prow and z >= -632:
                near_bay_dx = min(abs(x - bx) for bx in prow_bays_x)
                near_pier_dx = min(abs(x - px) for px in prow_piers_x)

                for y in range(64, 98):
                    if y in (74, 83, 92, 93):
                        if y == 92 and z == -630:
                            self.set_block(wave, x, y, z, "minecraft:smooth_quartz_stairs[facing=north,half=top]")
                        elif y == 74 and z == -630:
                            self.set_block(wave, x, y, z, "minecraft:smooth_sandstone_stairs[facing=north,half=top]")
                        else:
                            self.set_block(wave, x, y, z, "minecraft:smooth_quartz" if y == 93 else "minecraft:cut_sandstone")
                        continue

                    # Mansarda Sur + 5 lucernas con marco de piedra
                    if y >= 94:
                        if z <= -631:
                            is_dormer_c = min(abs(x - dx) for dx in (-446, -442, -438, -434, -430))
                            if is_dormer_c <= 0.6 and 94 <= y <= 96:
                                self.set_block(wave, x, y, z, "minecraft:light_blue_stained_glass")
                            elif is_dormer_c <= 1.2 and 94 <= y <= 97:
                                self.set_block(wave, x, y, z, "minecraft:smooth_quartz" if y == 97 else "minecraft:chiseled_sandstone")
                        elif y == 94 and z == -630:
                            self.set_block(wave, x, y, z, "minecraft:sandstone_wall" if near_pier_dx > 0 else "minecraft:calcite")
                        continue

                    # Planta baja ceremonial (Y=64..73): 3 arcadas de medio punto con verjas
                    if y <= 73:
                        arch_lim = 72.5 - 0.36 * (near_bay_dx * near_bay_dx)
                        if near_bay_dx <= 2.3 and y <= arch_lim:
                            if z == -630:
                                # Dintel y reja artística superior
                                if y >= 70:
                                    self.set_block(wave, x, y, z, "minecraft:iron_bars")
                                elif x == -438 and y >= 68:
                                    self.set_block(wave, x, y, z, "minecraft:iron_bars")
                            continue
                        if y == 73 and x == -438 and z == -630:
                            self.set_block(wave, x, y, z, "minecraft:gold_block")
                        elif near_pier_dx <= 0.8:
                            self.set_block(wave, x, y, z, "minecraft:quartz_pillar" if z == -630 else "minecraft:cut_sandstone")
                        else:
                            self.set_block(wave, x, y, z, "minecraft:end_stone_bricks" if y % 2 == 0 else "minecraft:cut_sandstone")
                        continue

                    # Piso 1 (Y=75..82) y Piso 2 (Y=84..91): pilastras corintias + frontones + balaustradas
                    in_floor2 = y >= 84
                    fy = (y - 84) if in_floor2 else (y - 75)
                    if near_pier_dx <= 0.9:
                        blk = "minecraft:chiseled_sandstone" if fy in (0, 6) else "minecraft:quartz_pillar"
                        self.set_block(wave, x, y, z, blk)
                    elif near_bay_dx <= 1.2 and 1 <= fy <= 5:
                        if fy == 1:
                            self.set_block(wave, x, y, z, "minecraft:sandstone_wall" if z == -630 else "minecraft:smooth_sandstone")
                        elif z == -630:
                            continue
                        else:
                            self.set_block(wave, x, y, z, "minecraft:light_blue_stained_glass")
                    elif in_floor2 and fy == 6 and near_bay_dx <= 1.8 and z == -630:
                        self.set_block(wave, x, y, z, "minecraft:smooth_quartz_slab[type=bottom]")
                    elif (not in_floor2) and fy == 6 and near_bay_dx <= 1.8 and z == -630:
                        self.set_block(wave, x, y, z, "minecraft:smooth_sandstone_stairs[facing=north,half=bottom]")
                    else:
                        self.set_block(wave, x, y, z, "minecraft:smooth_sandstone")
                continue

            # Fachadas Oeste (2 rue Saint-Denis) y Este (Boulevard de Sébastopol)
            bay_z = z % 5
            is_west_face = (x - 1, z) not in fp
            is_east_face = (x + 1, z) not in fp
            stair_face = "east" if is_west_face else ("west" if is_east_face else "south")

            for y in range(64, 98):
                if y in (74, 83, 92, 93):
                    if d == 0 and y == 92:
                        self.set_block(wave, x, y, z, f"minecraft:smooth_quartz_stairs[facing={stair_face},half=top]")
                    else:
                        self.set_block(wave, x, y, z, "minecraft:smooth_quartz" if y == 93 else "minecraft:cut_sandstone")
                    continue

                if y >= 94:
                    # Lucernas en la mansarda cerradas por arriba (d=0 frente saliente, d=1 respaldado por pizarra)
                    if d == 0 and bay_z in (2, 3) and 94 <= y <= 96:
                        self.set_block(wave, x, y, z, "minecraft:light_blue_stained_glass" if y < 96 else "minecraft:smooth_quartz")
                    elif d == 0 and bay_z in (1, 4) and 94 <= y <= 96:
                        self.set_block(wave, x, y, z, "minecraft:smooth_quartz" if y == 96 else "minecraft:smooth_sandstone")
                    continue

                if y <= 73:
                    # Planta baja con zócalo almohadillado en Rue Saint-Denis (igual que la foto de la placa)
                    if bay_z == 0:
                        blk_gf = "minecraft:chiseled_sandstone" if y % 2 == 0 else "minecraft:end_stone_bricks"
                        self.set_block(wave, x, y, z, blk_gf)
                    elif d == 0 and bay_z in (2, 3) and 66 <= y <= 72:
                        self.set_block(wave, x, y, z, "minecraft:iron_bars" if y == 72 else "minecraft:cyan_stained_glass")
                    else:
                        self.set_block(wave, x, y, z, "minecraft:cut_sandstone")
                else:
                    fy = (y - 84) if y >= 84 else (y - 75)
                    if bay_z == 0:
                        self.set_block(wave, x, y, z, "minecraft:chiseled_sandstone" if fy in (0, 6) else "minecraft:quartz_pillar")
                    elif d == 0 and bay_z in (2, 3) and 1 <= fy <= 5:
                        self.set_block(wave, x, y, z, "minecraft:sandstone_wall" if fy == 1 else "minecraft:light_blue_stained_glass")
                    else:
                        self.set_block(wave, x, y, z, "minecraft:smooth_sandstone")

        # Friso escultórico en la proa Sur mirando a Place du Châtelet
        frieze_nbt = (
            f'{{Tags:["paris_plaque2_hero"],billboard:"fixed",alignment:"center",'
            f'background:{FRIEZE_BG},brightness:{{block:15,sky:15}},'
            f'line_width:320,shadow:1b,see_through:0b,'
            f'Rotation:[0f,0f],'
            f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[1.10f,1.10f,1.10f]}},'
            f'text:{{text:"",extra:[{{text:"CHAMBRE DES NOTAIRES DE PARIS",color:"#F5D47A",bold:1b}}]}}}}'
        )
        self.displays.append((-438.0, 91.8, -629.35, frieze_nbt))

    # =========================================================================
    # 2. MANZANA HAUSSMANNIANA OPUESTA (1-3 RUE SAINT-DENIS · IGN[538, 172])
    # =========================================================================

    def _build_haussmann_opposite(self, wave: str) -> None:
        for idx, awning_blk in ((538, "minecraft:green_terracotta"), (172, "minecraft:red_terracotta")):
            fp = self._load_footprint((idx,))
            if not fp:
                continue
            self.fill_boxes.extend(merge_cells_to_fill_boxes(fp, 64, 114, "minecraft:air", skip_protected=False))

            edge_depth: dict[tuple[int, int], int] = {}
            for x, z in fp:
                d = 10
                for r in range(1, 10):
                    if any((x + dx, z + dz) not in fp for dx in (-r, 0, r) for dz in (-r, 0, r) if abs(dx) + abs(dz) == r):
                        d = r - 1
                        break
                edge_depth[(x, z)] = d

            for x, z in fp:
                d = edge_depth[(x, z)]
                if d <= 1:
                    self.set_block(wave, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")

                # Cubierta amansardada continua de pizarra y zinc (cero huecos)
                roof_step = min(4, d)
                if roof_step <= 3:
                    ry = 94 + roof_step * 2
                    for y_r in range(max(94, ry - 1), ry + 2):
                        self.set_block(wave, x, y_r, z, "minecraft:deepslate_tiles")
                else:
                    self.set_block(wave, x, 100, z, "minecraft:light_gray_concrete")

                if d == 4 and (x + z) % 13 == 0:
                    for cy in range(101, 105):
                        self.set_block(wave, x, cy, z, "minecraft:bricks")

                if d > 1:
                    continue

                is_ns = (x, z + 1) not in fp or (x, z - 1) not in fp
                coord = x if is_ns else z
                bay = coord % 5
                for y in range(64, 97):
                    if y in (72, 82, 92, 93):
                        self.set_block(wave, x, y, z, "minecraft:smooth_quartz" if y == 93 else "minecraft:cut_sandstone")
                    elif y >= 94:
                        if d == 0 and bay in (2, 3) and 94 <= y <= 96:
                            self.set_block(wave, x, y, z, "minecraft:light_blue_stained_glass" if y < 96 else "minecraft:smooth_quartz")
                        elif d == 0 and bay in (1, 4) and 94 <= y <= 96:
                            self.set_block(wave, x, y, z, "minecraft:smooth_quartz" if y == 96 else "minecraft:smooth_sandstone")
                    elif y <= 71:
                        # Planta baja comercial con toldo verde/burdeos y escaparates
                        if y == 71:
                            self.set_block(wave, x, y, z, "minecraft:cut_sandstone")
                        elif d == 0 and bay in (1, 2, 3) and 65 <= y <= 70:
                            self.set_block(wave, x, y, z, "minecraft:cyan_stained_glass")
                        else:
                            self.set_block(wave, x, y, z, awning_blk if y >= 68 else "minecraft:end_stone_bricks")
                    else:
                        # Pisos Haussmannianos 2º y 5º con balcones de hierro forjado
                        fy = (y - 73) % 6
                        if d == 0 and y in (74, 86):
                            self.set_block(wave, x, y, z, "minecraft:iron_bars")
                        elif d == 0 and bay in (2, 3) and 1 <= fy <= 4:
                            self.set_block(wave, x, y, z, "minecraft:light_blue_stained_glass")
                        else:
                            self.set_block(wave, x, y, z, "minecraft:smooth_sandstone")

    # =========================================================================
    # 3. CALLE, PELLE STARCK Y 3 ERAS DEL ALUMBRADO DE PARÍS (2 RUE SAINT-DENIS)
    # =========================================================================

    def _build_lighting_showcase_and_street(self, wave: str) -> None:
        # Pavimento limpio en Rue Saint-Denis + plaza triangular al sur de Chambre des Notaires (Z=-695..-614)
        for x in range(-506, -424):
            for z in range(-696, -613):
                # No pisar interiores de edificios ya definidos en voxels
                if (x, 65, z) in self.voxels or (x, 64, z) in self.voxels:
                    continue
                # Calzada de Rue Saint-Denis inclinada siguiendo la fachada oeste de IGN[93]
                x_east_sidewalk = -451.0 - max(0, -633 - z) * 0.30
                near_notaires_south = (-630 <= z <= -614) and (-456 <= x <= -424)
                near_east_curb = abs(x - x_east_sidewalk) <= 6.5 and z <= -628
                near_west_curb = x <= -493 or near_notaires_south
                if near_east_curb or near_west_curb:
                    blk = "minecraft:cut_sandstone" if (x + z) % 7 == 0 else "minecraft:smooth_sandstone"
                else:
                    blk = "minecraft:polished_andesite" if (x % 8 == 0 or z % 8 == 0) else ("minecraft:andesite" if (x + z) % 2 == 0 else "minecraft:cobblestone")
                self.set_block(wave, x, Y_PARVIS_TOP, z, blk)

        # Limpiar volumen sobre la acera de la placa para evitar restos de árboles/farolas viejos
        sidewalk_clear = {
            (x, z)
            for x in range(-474, -460)
            for z in range(-680, -650)
            if (x, 65, z) not in self.voxels
        }
        self.fill_boxes.extend(merge_cells_to_fill_boxes(sidewalk_clear, 64, 72, "minecraft:air", skip_protected=False))

        # A) Pelle Starck oficial «L'éclairage public au XIXe siècle · 2 rue Saint-Denis» en (-465, 64, -665)
        px, py, pz = -465, 64, -665
        self.set_block(wave, px, py, pz, "minecraft:deepslate_brick_wall")
        self.set_block(wave, px, py + 1, pz, "minecraft:iron_bars")
        self.set_block(wave, px, py + 2, pz, "minecraft:deepslate_brick_wall")
        self.set_block(wave, px, py + 3, pz, "minecraft:gray_concrete")
        self.set_block(wave, px, py + 4, pz, "minecraft:stone_brick_slab[type=bottom]")

        # Doble cara (mirando Oeste -X hacia el visitante y Este +X hacia la fachada)
        self.displays.append((px - 0.56, py + 3.45, pz + 0.5, build_local_pelle_nbt("L'ÉCLAIRAGE PUBLIC AU XIXe SIÈCLE", "1er ARR.", "2 rue Saint-Denis · 1800–1914", 90)))
        self.displays.append((px + 0.56, py + 3.45, pz + 0.5, build_local_pelle_nbt("L'ÉCLAIRAGE PUBLIC AU XIXe SIÈCLE", "1er ARR.", "2 rue Saint-Denis · 1800–1914", 270)))

        # B) Era 1 — 1800 Réverbère suspendu (anclado a la fachada real oeste en Z=-657)
        wx_57 = self.notaires_west_by_z.get(-657, -458)
        for bx in range(wx_57 - 3, wx_57):
            self.set_block(wave, bx, 69, -657, "minecraft:iron_bars")
        self.set_block(wave, wx_57 - 1, 68, -657, "minecraft:iron_bars")
        self.set_block(wave, wx_57 - 3, 68, -657, "minecraft:lantern[hanging=true]")
        self.displays.append((wx_57 - 3.0, 66.8, -656.5, build_lamp_caption_nbt("1800 · RÉVERBÈRE À HUILE", "Thermolampe de Philippe Lebon", 90)))

        # C) Era 2 — 1857 Candélabres Oudry de gas (modelo exacto Marville) en (-464, 64, -661) y (-465, 64, -669)
        for idx_c, (cx, cz) in enumerate(((-464, -661), (-465, -669))):
            self.set_block(wave, cx, 64, cz, "minecraft:polished_deepslate")
            self.set_block(wave, cx, 65, cz, "minecraft:deepslate_brick_wall")
            self.set_block(wave, cx, 66, cz, "minecraft:waxed_oxidized_copper")
            self.set_block(wave, cx, 67, cz, "minecraft:iron_bars")
            self.set_block(wave, cx, 68, cz, "minecraft:iron_bars")
            self.set_block(wave, cx, 69, cz, "minecraft:glowstone")
            self.set_block(wave, cx, 70, cz, "minecraft:deepslate_brick_wall")
            if idx_c == 0:
                self.displays.append((cx - 0.85, 67.4, cz + 0.5, build_lamp_caption_nbt("1857 · CANDÉLABRE OUDRY", "Bec de gaz · Grands Boulevards", 90)))

        # D) Era 3 — 1889–1914 Farola eléctrica Belle Époque en (-467, 64, -675)
        ex, ez = -467, -675
        self.set_block(wave, ex, 64, ez, "minecraft:polished_deepslate")
        self.set_block(wave, ex, 65, ez, "minecraft:deepslate_brick_wall")
        self.set_block(wave, ex, 66, ez, "minecraft:iron_bars")
        self.set_block(wave, ex, 67, ez, "minecraft:iron_bars")
        self.set_block(wave, ex, 68, ez, "minecraft:iron_bars")
        self.set_block(wave, ex, 69, ez, "minecraft:sea_lantern")
        self.set_block(wave, ex, 70, ez, "minecraft:smooth_quartz_slab[type=bottom]")
        self.displays.append((ex - 0.85, 67.6, ez + 0.5, build_lamp_caption_nbt("1889–1914 · ÉLECTRICITÉ", "Secteurs & CPDE · Clarté moderne", 90)))

        # E) Banco parisiense Davioud junto a la placa (-466, 64, -668) mirando al Oeste (-X)
        for bz in (-669, -668, -667):
            self.set_block(wave, -464, 64, bz, "minecraft:dark_oak_stairs[facing=east]")
        self.set_block(wave, -464, 64, -670, "minecraft:warped_trapdoor[facing=north,open=true]")
        self.set_block(wave, -464, 64, -666, "minecraft:warped_trapdoor[facing=south,open=true]")

        # F) Placa esmaltada azul oficial «RUE SAINT-DENIS» en la esquina de la Chambre des Notaires
        self.displays.append((-451.4, 68.2, -630.5, build_street_sign_nbt("1er ARR.", "RUE SAINT-DENIS", 90)))
        self.displays.append((-449.5, 68.2, -629.35, build_street_sign_nbt("1er ARR.", "AVENUE VICTORIA", 0)))

    def build_all(self) -> dict[str, int]:
        self._build_chambre_des_notaires("Wave1_Chambre_des_Notaires")
        self._build_haussmann_opposite("Wave2_Haussmann_Saint_Denis")
        self._build_lighting_showcase_and_street("Wave3_Eclairage_Public_y_Calle")
        return {
            "total_voxels": len(self.voxels),
            "fill_boxes": len(self.fill_boxes),
            "displays": len(self.displays),
        }

    # =========================================================================
    # VERIFICACIÓN PEATONAL 3D + RENDERS ORTOGRÁFICOS E ISOMÉTRICO 3D
    # =========================================================================

    def _is_walkable(self, x: int, y: int, z: int) -> bool:
        g = base_block_id(self.get_block(x, y - 1, z))
        h1 = base_block_id(self.get_block(x, y, z))
        h2 = base_block_id(self.get_block(x, y + 1, z))
        return (g not in NON_SOLID_SET) and (h1 == "minecraft:air") and (h2 == "minecraft:air")

    def verify_walkability(self) -> tuple[bool, dict[str, Any]]:
        start = (-474, 64, -616)  # cruce directo desde Place du Châtelet / Avenue Victoria
        targets = {
            "Victoria_Chatelet_Acceso": (-474, 64, -616),
            "Chambre_des_Notaires_Proa": (-438, 64, -627),
            "Victorien_Marchand_NPC": (-468, 64, -664),
            "Candelabre_Oudry_1857": (-466, 64, -661),
            "Farola_Electrica_1914": (-469, 64, -675),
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
                if not (-505 <= nx <= -425 and -695 <= nz <= -614):
                    continue
                if self._is_walkable(nx, y, nz) and (nx, y, nz) not in visited:
                    visited.add((nx, y, nz))
                    q.append(((nx, y, nz), dist + 1))
        return len(found) == len(targets), {
            "visited": len(visited),
            "targets": {k: {"pos": v, "ok": k in found, "steps": found.get(k)} for k, v in targets.items()},
        }

    def render_elevations(self, bfs: dict[str, Any]) -> Path:
        img = Image.new("RGB", (1840, 1120), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 15)
        except Exception:
            f_title = f_sub = ImageFont.load_default()

        # Panel 1: Planta aérea Rue Saint-Denis + Chambre des Notaires (-550..-422, -710..-614)
        ax0, ax1, az0, az1 = -550, -422, -710, -614
        aw, ah = ax1 - ax0 + 1, az1 - az0 + 1
        top = np.full((ah, aw, 3), (44, 48, 56), dtype=np.uint8)
        top_ys: dict[tuple[int, int], tuple[int, str]] = {}
        for (x, y, z), blk in self.voxels.items():
            b = base_block_id(blk)
            if b == "minecraft:air" or not (ax0 <= x <= ax1 and az0 <= z <= az1):
                continue
            prev = top_ys.get((x, z))
            if prev is None or y > prev[0]:
                top_ys[(x, z)] = (y, b)
        for (x, z), (y, b) in top_ys.items():
            shade = min(1.16, 0.78 + max(0, y - 62) * 0.008)
            c = BLOCK_RGB.get(b, (190, 190, 190))
            top[z - az0, x - ax0] = tuple(min(255, int(v * shade)) for v in c)
        sc_a = 4.6
        top_im = Image.fromarray(top).resize((int(aw * sc_a), int(ah * sc_a)), Image.Resampling.NEAREST)
        img.paste(top_im, (36, 92))
        draw.rectangle([34, 90, 36 + top_im.width + 2, 92 + top_im.height + 2], outline=(98, 220, 255), width=2)
        draw.text((36, 68), "Planta General (Rue Saint-Denis · 2 rue Saint-Denis · Chambre des Notaires)", fill=(135, 220, 250), font=f_sub)

        # Panel 2: Proa Ceremonial Sur de la Chambre des Notaires mirando Norte (-454..-424, Y=62..109)
        px0, px1, py0, py1 = -454, -424, 62, 109
        pr_arr = np.full((py1 - py0 + 1, px1 - px0 + 1, 3), (20, 30, 44), dtype=np.uint8)
        for x in range(px0, px1 + 1):
            for y in range(py0, py1 + 1):
                for z in range(-626, -646, -1):
                    b = base_block_id(self.get_block(x, y, z))
                    if b != "minecraft:air":
                        depth_dim = max(0.70, 1.0 - max(0, -630 - z) * 0.022)
                        col = BLOCK_RGB.get(b, (215, 200, 155))
                        pr_arr[py1 - y, x - px0] = tuple(int(v * depth_dim) for v in col)
                        break
        pr_im = Image.fromarray(pr_arr).resize(((px1 - px0 + 1) * 12, (py1 - py0 + 1) * 12), Image.Resampling.NEAREST)
        px2 = 36 + top_im.width + 36
        img.paste(pr_im, (px2, 92))
        draw.rectangle([px2 - 2, 90, px2 + pr_im.width + 2, 92 + pr_im.height + 2], outline=(245, 200, 92), width=2)
        draw.text((px2, 68), "Alzado Proa Sur: Chambre des Notaires de Paris (3 Arcadas + Mansarda)", fill=(248, 224, 150), font=f_sub)

        # Panel 3: Alzado Oeste desde Rue Saint-Denis (-682..-630, Y=62..106) mostrando la placa y las 3 eras de farolas
        wz0, wz1, wy0, wy1 = -682, -630, 62, 106
        w_arr = np.full((wy1 - wy0 + 1, wz1 - wz0 + 1, 3), (20, 30, 44), dtype=np.uint8)
        for z in range(wz0, wz1 + 1):
            for y in range(wy0, wy1 + 1):
                for x in range(-470, -440):
                    b = base_block_id(self.get_block(x, y, z))
                    if b != "minecraft:air":
                        col = BLOCK_RGB.get(b, (210, 195, 160))
                        w_arr[wy1 - y, z - wz0] = col
                        break
        w_im = Image.fromarray(w_arr).resize(((wz1 - wz0 + 1) * 10, (wy1 - wy0 + 1) * 8), Image.Resampling.NEAREST)
        img.paste(w_im, (36, 610))
        draw.rectangle([34, 608, 36 + w_im.width + 2, 610 + w_im.height + 2], outline=(98, 220, 255), width=2)
        draw.text((36, 584), "Alzado 2 rue Saint-Denis (1800 Réverbère · 1857 Oudry · Pelle Starck · 1914 Eléctrica)", fill=(135, 220, 250), font=f_sub)

        ok_cnt = sum(1 for v in bfs["targets"].values() if v["ok"])
        draw.text((36, 16), "PLACA #2 — L'ÉCLAIRAGE PUBLIC AU XIXe SIÈCLE (2 RUE SAINT-DENIS & CHAMBRE DES NOTAIRES)", fill=(248, 232, 182), font=f_title)
        draw.text(
            (36, 44),
            f"Vóxeles: {len(self.voxels):,} | Fill-boxes: {len(self.fill_boxes):,} | Rótulos/Placas: {len(self.displays)} | BFS Peatonal: {ok_cnt}/{len(bfs['targets'])} | Guía: Victorien Marchand (em_alex)",
            fill=(155, 228, 192),
            font=f_sub,
        )
        img.save(ELEVATIONS_PNG, format="PNG")
        return ELEVATIONS_PNG

    def render_isometric_3d(self) -> Path:
        """Vista 3D isométrica real mirando desde el Suroeste (+Z, -X) hacia Rue Saint-Denis y Chambre des Notaires."""
        w_img, h_img = 1800, 1140
        canvas = np.full((h_img, w_img, 3), (15, 21, 30), dtype=np.uint8)
        zbuf = np.full((h_img, w_img), -1e9, dtype=np.float32)

        sx0, sx1, sz0, sz1 = -550, -424, -710, -616
        pts: list[tuple[int, int, int, tuple[int, int, int]]] = []
        for x in range(sx0, sx1 + 1):
            for z in range(sz0, sz1 + 1):
                if (x, Y_PARVIS_TOP, z) not in self.voxels:
                    pts.append((x, Y_PARVIS_TOP, z, (145, 146, 150)))
        for (x, y, z), blk in self.voxels.items():
            b = base_block_id(blk)
            if b == "minecraft:air" or not (sx0 <= x <= sx1 and sz0 <= z <= sz1):
                continue
            pts.append((x, y, z, BLOCK_RGB.get(b, (205, 195, 160))))

        # Cámara en Suroeste (-X, +Z) mirando hacia Noreste (+X, -Z) para ver Rue Saint-Denis completa
        cx, cz = -482.0, -662.0
        ox, oy = 900, 620
        for x, y, z, (r, g, b) in pts:
            rx = x - cx
            rz = z - cz
            ry = y - 63.0
            sx = int(round(ox + (rx + rz * 0.85) * 4.0))
            sy = int(round(oy + (-rx * 0.45 + rz * 0.52) * 2.7 - ry * 4.7))
            depth = (-rx + rz) + ry * 0.35
            if not (2 <= sx < w_img - 5 and 2 <= sy < h_img - 5):
                continue
            shade = min(1.18, 0.80 + ry * 0.008)
            col_top = (min(255, int(r * shade)), min(255, int(g * shade)), min(255, int(b * shade)))
            col_side = (max(0, int(col_top[0] * 0.80)), max(0, int(col_top[1] * 0.80)), max(0, int(col_top[2] * 0.80)))
            for py in range(sy, min(h_img, sy + 5)):
                c_use = col_top if py < sy + 3 else col_side
                for px in range(sx, min(w_img, sx + 5)):
                    if depth > zbuf[py, px]:
                        zbuf[py, px] = depth
                        canvas[py, px] = c_use

        img = Image.fromarray(canvas)
        draw = ImageDraw.Draw(img)
        try:
            f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 23)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 15)
        except Exception:
            f_title = f_sub = ImageFont.load_default()
        draw.text((36, 20), "VISTA 3D ISOMÉTRICA — 2 RUE SAINT-DENIS & CHAMBRE DES NOTAIRES DE PARIS", fill=(248, 232, 182), font=f_title)
        draw.text((36, 50), "Proa Sur hacia Châtelet · Acera 2 rue Saint-Denis con Pelle Starck y farolas de 1800, 1857 y 1889–1914", fill=(140, 222, 250), font=f_sub)
        img.save(ISO_3D_PNG, format="PNG")
        return ISO_3D_PNG


def inject_live(builder: Plaque2SaintDenisBuilder, batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    mc_bridge.request_json("/mcp/command", {"command": "forceload add -560 -720 -415 -610"})
    time.sleep(0.45)

    try:
        mc_bridge.request_json("/mcp/command", {"command": "kill @e[tag=paris_plaque2_hero]"})
    except mc_bridge.BridgeConnectionError:
        pass

    for x0, y0, z0, x1, y1, z1, blk in builder.fill_boxes:
        try:
            mc_bridge.request_json("/mcp/command", {"command": f"fill {x0} {y0} {z0} {x1} {y1} {z1} {blk}"})
        except mc_bridge.BridgeConnectionError as exc:
            msg = str(exc).lower()
            if "no se han rellenado" in msg or "no blocks were filled" in msg:
                continue
            raise
    print(f"  [Live] Limpieza {len(builder.fill_boxes)} cajas OK.", flush=True)

    total_sent = 0
    for wname in (
        "Wave1_Chambre_des_Notaires",
        "Wave2_Haussmann_Saint_Denis",
        "Wave3_Eclairage_Public_y_Calle",
    ):
        wmap = builder.waves.get(wname, {})
        items = sorted(wmap.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        if not items:
            continue
        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
        for i in range(0, len(payload), batch_size):
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=45.0)
        total_sent += len(payload)
        print(f"  [Live] {wname:34s}: {len(payload):,} bloques OK", flush=True)
        time.sleep(0.15)

    for dx, dy, dz, nbt in builder.displays:
        res = mc_bridge.request_json("/mcp/command", {"command": f"summon minecraft:text_display {dx:.2f} {dy:.2f} {dz:.2f} {nbt}"})
        if not res.get("ok"):
            raise RuntimeError(f"Error al crear TextDisplay Placa 2: {res}")

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== PLACA #2 COMPLETA EN VIVO ({total_sent:,} bloques + {len(builder.displays)} placas/carteles + /mcp/save OK) ===")


def main() -> None:
    parser = argparse.ArgumentParser(description="Placa #2: L'éclairage public au XIXe siècle (2 rue Saint-Denis).")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida bloques, BFS 3D y genera renders.")
    grp.add_argument("--live", action="store_true", help="Inyecta la Placa #2 y entorno 3D en Minecraft.")
    args = parser.parse_args()

    builder = Plaque2SaintDenisBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_walkability()
    p_elev = builder.render_elevations(bfs)
    p_iso = builder.render_isometric_3d()

    print("=" * 80)
    print(f"PLACA #2 VALIDADA | Vóxeles: {counts['total_voxels']:,} | Fill-boxes: {counts['fill_boxes']:,} | Displays: {counts['displays']}")
    print(f"Alzados: {p_elev}")
    print(f"Vista 3D: {p_iso}")
    for k, info in bfs["targets"].items():
        print(f"  BFS {k:28s}: {'OK' if info['ok'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)

    if not all_ok:
        raise RuntimeError("Fallo de conectividad peatonal BFS 3D en Placa #2.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft.")
        return

    inject_live(builder)


if __name__ == "__main__":
    main()
