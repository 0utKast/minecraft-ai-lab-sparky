#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 2: Catedral de Notre-Dame de Paris
(Exterior Monumental + Interior Restaurado 2025 100 % Visitable).

Dimensiones reales escaladas 1.5x sobre huella OSM:
  - Longitud Oeste -> Este : X = 39 .. 240 (~202 bloques)
  - Anchura Nave/Transepto : Z = -29 .. +45 (75 bloques; eje central CZ = +8)
  - Sacristía Sur          : X = 160 .. 204, Z = 47 .. 88
  - Altura Cubierta Plomo  : Y = 114 .. 132 (68 bl sobre el Parvis)
  - Altura Torres Gemelas  : Y = 64  .. 167 (103 bl sobre el Parvis)
  - Altura Aguja + Gallo   : Y = 132 .. 208 (144 bl sobre el Parvis)

Validación offline (`--dry-run`):
  - Verificación peatonal BFS 3D desde Point Zéro `(0, 64, 0)` hasta 8 destinos
    interiores y exteriores (Atrio, Nave, Crucero/Altar, Naves laterales,
    Deambulatorio/Relicario Dorado y Transeptos Norte/Sur).
  - Renderizado `phase2_notre_dame_preview.png` con 4 vistas (Alzado Oeste,
    Alzado Sur, Corte Transversal Interior y Planta Interior Y=66).
"""

from __future__ import annotations

import argparse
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
sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import mc_bridge  # noqa: E402
from paris_coords import Y_PARVIS_TOP  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

PREVIEW_PATH = PARIS_DIR / "phase2_notre_dame_preview.png"

CZ = 8  # Eje central longitudinal exacto de Notre-Dame en coordenadas MC
FLOOR_Y = 64  # Suelo interior (+1 respecto a Parvis Y=63)

VALID_BLOCKS = {
    "minecraft:air",
    "minecraft:water",
    "minecraft:smooth_sandstone",
    "minecraft:smooth_sandstone_slab",
    "minecraft:smooth_sandstone_stairs",
    "minecraft:sandstone",
    "minecraft:sandstone_wall",
    "minecraft:cut_sandstone",
    "minecraft:chiseled_sandstone",
    "minecraft:end_stone_bricks",
    "minecraft:birch_planks",
    "minecraft:quartz_block",
    "minecraft:quartz_pillar",
    "minecraft:stone_bricks",
    "minecraft:stone_brick_wall",
    "minecraft:stone_brick_slab",
    "minecraft:polished_andesite",
    "minecraft:andesite",
    "minecraft:cobblestone",
    "minecraft:polished_deepslate",
    "minecraft:deepslate_tiles",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_brick_wall",
    "minecraft:deepslate_brick_slab",
    "minecraft:gray_concrete",
    "minecraft:light_gray_concrete",
    "minecraft:dark_oak_planks",
    "minecraft:dark_oak_fence",
    "minecraft:oak_planks",
    "minecraft:oak_stairs",
    "minecraft:spruce_planks",
    "minecraft:gold_block",
    "minecraft:raw_gold_block",
    "minecraft:cut_copper",
    "minecraft:copper_block",
    "minecraft:oxidized_copper",
    "minecraft:weathered_copper",
    "minecraft:iron_bars",
    "minecraft:glowstone",
    "minecraft:sea_lantern",
    "minecraft:ochre_froglight",
    "minecraft:lantern",
    "minecraft:candle",
    "minecraft:blue_stained_glass",
    "minecraft:light_blue_stained_glass",
    "minecraft:red_stained_glass",
    "minecraft:yellow_stained_glass",
    "minecraft:purple_stained_glass",
    "minecraft:orange_stained_glass",
    "minecraft:blue_terracotta",
    "minecraft:red_terracotta",
    "minecraft:lapis_block",
    "minecraft:grass_block",
    "minecraft:azalea_leaves",
}

NON_SOLID = {"minecraft:air", "minecraft:water", "minecraft:lantern", "minecraft:candle"}

BLOCK_RGB: dict[str, tuple[int, int, int]] = {
    "minecraft:smooth_sandstone": (228, 214, 174),
    "minecraft:smooth_sandstone_slab": (228, 214, 174),
    "minecraft:smooth_sandstone_stairs": (224, 210, 168),
    "minecraft:sandstone": (214, 198, 152),
    "minecraft:sandstone_wall": (214, 198, 152),
    "minecraft:cut_sandstone": (222, 206, 162),
    "minecraft:chiseled_sandstone": (218, 200, 154),
    "minecraft:end_stone_bricks": (224, 220, 170),
    "minecraft:birch_planks": (204, 184, 134),
    "minecraft:quartz_block": (238, 234, 226),
    "minecraft:quartz_pillar": (235, 231, 224),
    "minecraft:stone_bricks": (128, 130, 134),
    "minecraft:stone_brick_wall": (122, 124, 128),
    "minecraft:stone_brick_slab": (132, 134, 138),
    "minecraft:polished_andesite": (146, 148, 152),
    "minecraft:andesite": (134, 136, 140),
    "minecraft:cobblestone": (110, 112, 116),
    "minecraft:polished_deepslate": (64, 68, 76),
    "minecraft:deepslate_tiles": (56, 60, 68),
    "minecraft:deepslate_bricks": (68, 70, 78),
    "minecraft:deepslate_brick_wall": (60, 62, 70),
    "minecraft:deepslate_brick_slab": (66, 68, 76),
    "minecraft:gray_concrete": (88, 92, 98),
    "minecraft:light_gray_concrete": (144, 148, 152),
    "minecraft:dark_oak_planks": (72, 48, 28),
    "minecraft:dark_oak_fence": (72, 48, 28),
    "minecraft:oak_planks": (164, 130, 78),
    "minecraft:oak_stairs": (158, 124, 74),
    "minecraft:spruce_planks": (118, 84, 50),
    "minecraft:gold_block": (248, 210, 62),
    "minecraft:raw_gold_block": (228, 178, 52),
    "minecraft:cut_copper": (190, 108, 78),
    "minecraft:copper_block": (194, 108, 80),
    "minecraft:oxidized_copper": (78, 170, 136),
    "minecraft:weathered_copper": (106, 148, 118),
    "minecraft:iron_bars": (42, 46, 54),
    "minecraft:glowstone": (250, 202, 92),
    "minecraft:sea_lantern": (176, 232, 224),
    "minecraft:ochre_froglight": (252, 228, 154),
    "minecraft:lantern": (252, 196, 84),
    "minecraft:candle": (246, 226, 168),
    "minecraft:blue_stained_glass": (48, 88, 208),
    "minecraft:light_blue_stained_glass": (108, 182, 242),
    "minecraft:red_stained_glass": (196, 48, 52),
    "minecraft:yellow_stained_glass": (238, 202, 54),
    "minecraft:purple_stained_glass": (146, 58, 198),
    "minecraft:orange_stained_glass": (228, 128, 38),
    "minecraft:blue_terracotta": (68, 78, 146),
    "minecraft:red_terracotta": (152, 66, 58),
    "minecraft:lapis_block": (38, 78, 176),
    "minecraft:grass_block": (98, 148, 72),
    "minecraft:azalea_leaves": (68, 138, 62),
    "minecraft:water": (38, 112, 182),
}


def rose_glass_color(dx: int, dy: int, r_max: float) -> str:
    r = math.hypot(dx, dy)
    ang = (math.degrees(math.atan2(dy, dx)) + 360.0) % 360.0
    if r <= 1.6:
        return "minecraft:yellow_stained_glass"
    if abs(dx) == 0 or abs(dy) == 0 or abs(abs(dx) - abs(dy)) <= 1 and r > r_max * 0.45:
        return "minecraft:smooth_sandstone" if int(r) % 3 == 0 else "minecraft:purple_stained_glass"
    if r > r_max * 0.82:
        return "minecraft:smooth_sandstone"
    sector = int(ang // 30.0) % 4
    return (
        "minecraft:blue_stained_glass",
        "minecraft:red_stained_glass",
        "minecraft:light_blue_stained_glass",
        "minecraft:purple_stained_glass",
    )[sector]


class NotreDameBuilder:
    def __init__(self) -> None:
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.voxels: dict[tuple[int, int, int], str] = {}

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque inválido: {block}")
        pos = (int(x), int(y), int(z))
        self.waves.setdefault(wave, {})[pos] = block
        self.voxels[pos] = block

    def fill(self, wave: str, x0: int, y0: int, z0: int, x1: int, y1: int, z1: int, block: str) -> None:
        xa, xb = min(x0, x1), max(x0, x1)
        ya, yb = min(y0, y1), max(y0, y1)
        za, zb = min(z0, z1), max(z0, z1)
        wmap = self.waves.setdefault(wave, {})
        for x in range(xa, xb + 1):
            for y in range(ya, yb + 1):
                for z in range(za, zb + 1):
                    pos = (x, y, z)
                    wmap[pos] = block
                    self.voxels[pos] = block

    def stone_var(self, x: int, y: int, z: int) -> str:
        h = (x * 73 + y * 37 + z * 19) % 17
        if h == 0:
            return "minecraft:sandstone"
        if h == 1:
            return "minecraft:cut_sandstone"
        return "minecraft:smooth_sandstone"

    def get_block(self, x: int, y: int, z: int) -> str:
        pos = (x, y, z)
        if pos in self.voxels:
            return self.voxels[pos]
        if y <= 0:
            return "minecraft:bedrock"
        if y <= 56:
            return "minecraft:stone"
        if y <= 62:
            return "minecraft:dirt"
        if y == 63:
            return "minecraft:smooth_sandstone" if (38 <= x <= 243 and -31 <= z <= 91) else "minecraft:grass_block"
        return "minecraft:air"

    def _carve_pointed_arch(
        self,
        wave: str,
        x0: int,
        x1: int,
        zc: int,
        half_w: int,
        y_base: int,
        y_spring: int,
        y_apex: int,
        fill_block: str = "minecraft:air",
        arch_frame: str | None = "minecraft:end_stone_bricks",
    ) -> None:
        """Talla un arco ojival gótico en el plano YZ para longitudes X=[x0..x1]."""
        for y in range(y_base, y_apex + 1):
            if y <= y_spring:
                lim = half_w
            else:
                t = (y - y_spring) / max(1.0, y_apex - y_spring)
                lim = int(round(half_w * (1.0 - t * t)))
            for dz in range(-lim, lim + 1):
                for x in range(x0, x1 + 1):
                    self.set_block(wave, x, y, zc + dz, fill_block)
            if arch_frame and y > y_spring and lim >= 0:
                for dz_edge in (-lim - 1, lim + 1):
                    for x in range(x0, x1 + 1):
                        if x in (x0, x1):
                            self.set_block(wave, x, y, zc + dz_edge, arch_frame)

    def build_wave1_plinth_and_floor(self) -> None:
        """Solado interior ajedrezado, escalinatas de acceso y ajuste de verja X=35."""
        w = "Wave1_Basamento_y_Suelo"

        # Alinear verja frontal del Parvis en X=35 con las 3 puertas exactas (Z=-14, Z=8, Z=30)
        for z in range(-29, 46):
            open_gate = (-18 <= z <= -10) or (3 <= z <= 13) or (26 <= z <= 34)
            if open_gate:
                self.set_block(w, 35, 64, z, "minecraft:air")
                self.set_block(w, 35, 65, z, "minecraft:air")
            else:
                self.set_block(w, 35, 64, z, "minecraft:deepslate_brick_wall" if z % 6 == 0 else "minecraft:iron_bars")
                self.set_block(w, 35, 65, z, "minecraft:lantern" if z % 12 == 0 else "minecraft:air")

        # Escalón ceremonial de entrada en el atrio Oeste (X=38..40, Z=-27..43)
        for z in range(-27, 44):
            self.set_block(w, 38, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
            self.set_block(w, 39, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
            self.set_block(w, 39, FLOOR_Y, z, "minecraft:smooth_sandstone_slab")

        # Suelo interior de piedra caliza y mármol ajedrezado en toda la planta (Y=64)
        # Nave/Crucero/Coro rectangular X=40..196, Z=-27..43
        for x in range(40, 197):
            for z in range(-27, 44):
                on_center_axis = abs(z - CZ) <= 2
                if on_center_axis:
                    blk = "minecraft:quartz_block" if (x + z) % 2 == 0 else "minecraft:polished_deepslate"
                else:
                    blk = "minecraft:birch_planks" if ((x // 2 + z // 2) % 2 == 0) else "minecraft:smooth_sandstone"
                self.set_block(w, x, FLOOR_Y, z, blk)

        # Ábside semicircular Este (centro X=196, Z=8, radio exterior R=38)
        for x in range(196, 238):
            for z in range(CZ - 38, CZ + 39):
                if (x - 196) ** 2 + (z - CZ) ** 2 <= 38 ** 2:
                    blk = "minecraft:quartz_block" if ((x + z) % 2 == 0 and abs(z - CZ) <= 3) else (
                        "minecraft:birch_planks" if (x // 2 + z // 2) % 2 == 0 else "minecraft:smooth_sandstone"
                    )
                    self.set_block(w, x, FLOOR_Y, z, blk)

        # Estrado ceremonial elevado del Crucero/Altar (+1 bloque at Y=65, X=138..154, Z=1..15)
        for x in range(138, 155):
            for z in range(1, 16):
                self.set_block(w, x, FLOOR_Y + 1, z, "minecraft:quartz_block" if (x in (138, 154) or z in (1, 15)) else "minecraft:end_stone_bricks")

    def build_wave2_west_facade(self) -> None:
        """Fachada Oeste monumental: 4 contrafuertes, 3 portales, 28 Reyes, Galería Virgen y Rosetón."""
        w = "Wave2_Fachada_Oeste_Portales_y_Reyes"

        # Bloque estructural frontal X=40..44, Z=-28..44, Y=64..114
        for x in range(40, 45):
            for z in range(-28, 45):
                for y in range(64, 115):
                    self.set_block(w, x, y, z, self.stone_var(x, y, z))

        # 4 Contrafuertes escalonados monumentales en Z = -28..-25, -3..0, +16..+19, +41..+44
        buttress_bands = [(-28, -25), (-3, 0), (16, 19), (41, 44)]
        for z0, z1 in buttress_bands:
            for z in range(z0, z1 + 1):
                for y in range(64, 115):
                    proj_x = 38 if y < 86 else (39 if y < 106 else 40)
                    for x in range(proj_x, 42):
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone" if y in (85, 92, 105) else self.stone_var(x, y, z))

        # Cornisas horizontales de lectura gótica (Y=84, Y=92, Y=114)
        for y in (84, 92, 114):
            for z in range(-28, 45):
                self.set_block(w, 39, y, z, "minecraft:end_stone_bricks")

        # 3 Portales abocinados con arcos escalonados y puertas transitables
        portals = [
            (-14, 4, 72, 79, False),  # Portal de la Virgen (Norte)
            (CZ, 5, 74, 82, True),    # Portal del Juicio Final (Centro)
            (30, 4, 72, 79, False),   # Portal de Santa Ana (Sur)
        ]
        for zc, hw, y_sp, y_ap, is_center in portals:
            # Arco exterior abocinado (profundidad X=39..44)
            for depth, shrink in [(39, 0), (40, 1), (41, 2)]:
                self._carve_pointed_arch(
                    w, depth, depth, zc, max(1, hw - shrink), 65, y_sp - shrink, y_ap - shrink,
                    fill_block="minecraft:air", arch_frame="minecraft:chiseled_sandstone"
                )
            # Dintel y tímpano esculpido (Y=71..74), dejando vano libre Y=65..70 hasta interior X=44
            self._carve_pointed_arch(
                w, 42, 44, zc, max(1, hw - 2), 65, 69, 71, fill_block="minecraft:air", arch_frame=None
            )
            # Puertas de roble oscuro abiertas en las jambas laterales del portal
            door_hw = hw - 2
            for y in range(65, 71):
                self.set_block(w, 42, y, zc - door_hw, "minecraft:dark_oak_planks")
                self.set_block(w, 42, y, zc + door_hw, "minecraft:dark_oak_planks")
            if is_center:
                # Parteluz del Beau Dieu al centro (deja paso franco de 3 bl a izquierda Z=5..7 y derecha Z=9..11)
                for y in range(65, 72):
                    self.set_block(w, 42, y, zc, "minecraft:quartz_pillar")
            # Tímpano esculpido sobre dintel
            for dz in range(-(hw - 2), (hw - 2) + 1):
                self.set_block(w, 41, 72, zc + dz, "minecraft:chiseled_sandstone")
                self.set_block(w, 41, 73, zc + dz, "minecraft:quartz_block" if dz == 0 else "minecraft:cut_sandstone")
                if abs(dz) <= 1:
                    self.set_block(w, 41, 74, zc + dz, "minecraft:gold_block" if (is_center and dz == 0) else "minecraft:chiseled_sandstone")

        # Galería de los 28 Reyes (Y=85..91, Z=-27..43 en fachada X=39..41)
        for idx, z in enumerate(range(-26, 43, 2)):
            if idx >= 28 and z > 42:
                break
            # Columnilla gótica alternada + estatua real en nicho
            self.set_block(w, 39, 85, z, "minecraft:chiseled_sandstone")
            for y in range(86, 90):
                self.set_block(w, 40, y, z, "minecraft:quartz_block" if y < 89 else "minecraft:gold_block")
            self.set_block(w, 39, 90, z, "minecraft:smooth_sandstone_slab")
            if z + 1 <= 43:
                for y in range(85, 92):
                    self.set_block(w, 39, y, z + 1, "minecraft:sandstone_wall")

        # Nivel del Gran Rosetón Oeste (centro X=40..44, Y=103, Z=CZ=8, radio=8 -> diámetro 17 bl)
        rc_y, rc_z, r_west = 103, CZ, 8
        for dy in range(-r_west - 2, r_west + 3):
            for dz in range(-r_west - 2, r_west + 3):
                dist = math.hypot(dy, dz)
                if dist <= r_west:
                    blk = rose_glass_color(dz, dy, r_west)
                    self.set_block(w, 40, rc_y + dy, rc_z + dz, "minecraft:air")
                    self.set_block(w, 41, rc_y + dy, rc_z + dz, "minecraft:air")
                    self.set_block(w, 42, rc_y + dy, rc_z + dz, blk)
                    self.set_block(w, 43, rc_y + dy, rc_z + dz, blk)
                    self.set_block(w, 44, rc_y + dy, rc_z + dz, "minecraft:air")
                elif dist <= r_west + 1.5:
                    self.set_block(w, 39, rc_y + dy, rc_z + dz, "minecraft:chiseled_sandstone")
                    self.set_block(w, 40, rc_y + dy, rc_z + dz, "minecraft:end_stone_bricks")
        # Galería de la Virgen delante del rosetón (Y=93..96)
        for z in range(-1, 18):
            self.set_block(w, 39, 93, z, "minecraft:end_stone_bricks")
        for y in range(94, 98):
            self.set_block(w, 39, y, CZ, "minecraft:quartz_block" if y < 97 else "minecraft:gold_block")

        # Ventanales gemelos ojivales iluminados en torres bajo galería (Z=-14 y Z=30, Y=95..109)
        for zc in (-14, 30):
            for z_win in (zc - 4, zc + 4):
                self._carve_pointed_arch(
                    w, 41, 44, z_win, 2, 95, 105, 109,
                    fill_block="minecraft:light_blue_stained_glass", arch_frame="minecraft:chiseled_sandstone"
                )
                for y in range(95, 108):
                    self.set_block(w, 41, y, z_win, "minecraft:air")
                    self.set_block(w, 44, y, z_win, "minecraft:air")
                    self.set_block(w, 42, y, z_win, "minecraft:blue_stained_glass" if y % 2 else "minecraft:light_blue_stained_glass")

    def build_wave3_nave_aisles_transepts_apse(self) -> None:
        """5 naves interiores, columnatas claras 2025, capillas policromas, deambulatorio y transeptos."""
        w = "Wave3_Naves_Columnas_Capillas_y_Transeptos"

        # 1. Columnatas principales entre nave central (Z=-3 y Z=+19) y entre colaterales (Z=-15 y Z=+31)
        bay_xs = [68, 79, 90, 101, 112, 123, 134, 156, 167, 178, 189, 196]
        main_piers_z = [CZ - 11, CZ + 11]  # Z = -3, 19
        mid_piers_z = [CZ - 23, CZ + 23]   # Z = -15, 31
        outer_wall_z = [CZ - 36, CZ + 36]  # Z = -28, 44

        # Arcadas y claristorio longitudinal (X=45..196) en ambos lados del eje central
        for side_z in main_piers_z:
            # Muros altos de tribuna + claristorio (Y=80..111) sobre las arcadas bajas (Y=65..79)
            for x in range(45, 197):
                is_pier_col = any(abs(x - bx) <= 1 for bx in bay_xs) or (134 <= x <= 156)
                for y in range(65, 112):
                    if y <= 78 and not (134 <= x <= 156):
                        # Grandes arcadas bajas entre pilares (abiertas y transitables)
                        local_x = min(abs(x - bx) for bx in bay_xs if bx < 134 or bx >= 156)
                        if is_pier_col or y > 74 + max(0, 4 - local_x):
                            self.set_block(w, x, y, side_z, self.stone_var(x, y, side_z))
                    elif 135 <= x <= 155 and y <= 98:
                        # Crucero abierto hacia brazos del transepto
                        continue
                    elif 81 <= y <= 88:
                        # Galería de tribunas con triple arquería calada
                        if is_pier_col or (x % 3 == 0) or y >= 87:
                            self.set_block(w, x, y, side_z, self.stone_var(x, y, side_z))
                    elif 93 <= y <= 107:
                        # Claristorio alto con vidrieras de colores iluminadas
                        if is_pier_col or (x % 11 in (0, 1, 10)):
                            self.set_block(w, x, y, side_z, self.stone_var(x, y, side_z))
                        elif 95 <= y <= 105:
                            col = (
                                "minecraft:blue_stained_glass" if (x + y) % 3 == 0 else
                                ("minecraft:red_stained_glass" if (x + y) % 5 == 0 else "minecraft:yellow_stained_glass")
                            )
                            self.set_block(w, x, y, side_z, col)
                        else:
                            self.set_block(w, x, y, side_z, self.stone_var(x, y, side_z))
                    else:
                        self.set_block(w, x, y, side_z, self.stone_var(x, y, side_z))

        # Pilares cilíndricos reforzados en nave central (Y=65..80) y colaterales
        for bx in bay_xs:
            for pz in main_piers_z + mid_piers_z:
                top_y = 111 if (bx in (134, 156) and pz in main_piers_z) else 80
                for y in range(65, top_y + 1):
                    for dx in (-1, 0, 1):
                        for dz in (-1, 0, 1):
                            if abs(dx) + abs(dz) <= 1 or y in (65, 79, top_y):
                                blk = "minecraft:end_stone_bricks" if y in (65, 79) else "minecraft:smooth_sandstone"
                                self.set_block(w, bx + dx, y, pz + dz, blk)

        # Arcadas intermedias colaterales + cubierta de tribunas (Y=81)
        for mz in mid_piers_z:
            for x in range(68, 197):
                if 135 <= x <= 155:
                    continue
                is_pier_col = any(abs(x - bx) <= 1 for bx in bay_xs)
                local_x = min(abs(x - bx) for bx in bay_xs)
                for y in range(65, 93):
                    if y <= 78:
                        if is_pier_col or y > 74 + max(0, 4 - local_x):
                            self.set_block(w, x, y, mz, self.stone_var(x, y, mz))
                    elif y >= 91:
                        self.set_block(w, x, y, mz, self.stone_var(x, y, mz))
        # Techo de madera/plomo inclinado sobre naves laterales internas y tribunas (X=68..196)
        for x in range(68, 197):
            if 135 <= x <= 155:
                continue
            for dz_off in range(11, 24):
                # De Y=94 junto a nave central bajando a Y=88 junto al colateral medio
                roof_y = 94 - int((dz_off - 11) * 0.45)
                for side in (-1, 1):
                    self.set_block(w, x, roof_y, CZ + side * dz_off, "minecraft:polished_deepslate")

        # 2. Muros exteriores y Capillas Laterales Policromas Restauradas 2025 (X=68..196, Z=-28 y Z=44)
        for side_idx, wz in enumerate(outer_wall_z):
            inward = 1 if side_idx == 0 else -1
            for x in range(68, 197):
                if 134 <= x <= 156:
                    continue
                is_pier = any(abs(x - bx) <= 1 for bx in bay_xs)
                for y in range(64, 83):
                    if y == 82:
                        self.set_block(w, x, y, wz, "minecraft:polished_deepslate")
                    elif is_pier or y <= 67 or y >= 80:
                        self.set_block(w, x, y, wz, self.stone_var(x, y, wz))
                    else:
                        # Vidriera de capilla lateral
                        col = "minecraft:blue_stained_glass" if (x + y) % 2 == 0 else (
                            "minecraft:red_stained_glass" if y % 4 == 0 else "minecraft:light_blue_stained_glass"
                        )
                        self.set_block(w, x, y, wz, col)
                # Tejadillo de capillas (Z entre 24 y 36 desde CZ)
                for dz_off in range(23, 36):
                    cy = 88 - int((dz_off - 23) * 0.5)
                    self.set_block(w, x, cy, CZ + (-1 if side_idx == 0 else 1) * dz_off, "minecraft:polished_deepslate")

                # Tabiques de separación entre capillas con pintura mural azul/oro/rojo (estilo Viollet-le-Duc)
                if x in bay_xs and x not in (68, 134, 156, 196):
                    for d_cap in range(2, 11):
                        cz_cap = wz + inward * d_cap
                        for y in range(65, 79):
                            if d_cap <= 8:
                                mural = (
                                    "minecraft:gold_block" if (y == 72 and d_cap % 2 == 0) else
                                    ("minecraft:blue_terracotta" if (y + d_cap) % 3 == 0 else "minecraft:red_terracotta")
                                )
                                self.set_block(w, x, y, cz_cap, mural if y <= 75 else "minecraft:smooth_sandstone")
                # Altar + velas doradas dentro de cada capilla
                if any(x == bx + 5 for bx in bay_xs if bx not in (134, 145, 196)):
                    az = wz + inward * 3
                    self.set_block(w, x, 65, az, "minecraft:quartz_block")
                    self.set_block(w, x, 66, az, "minecraft:gold_block")
                    self.set_block(w, x - 1, 65, az, "minecraft:candle")
                    self.set_block(w, x + 1, 65, az, "minecraft:candle")

        # 3. Transeptos Norte y Sur (X=134..156, Z=-29..+45) con sus 2 Rosetones Monumentales
        for side_idx, tz in enumerate((CZ - 37, CZ + 37)):  # Z = -29 y Z = +45
            inward = 1 if side_idx == 0 else -1
            # Muros laterales del brazo de transepto (X=134 y X=156)
            for tx in (134, 156):
                z_start = CZ + (-37 if side_idx == 0 else 12)
                z_end = CZ + (-12 if side_idx == 0 else 37)
                for z in range(z_start, z_end + 1):
                    is_rib = z in (z_start, z_end, (z_start + z_end) // 2)
                    for y in range(64, 113):
                        if is_rib or y <= 68 or y in (81, 91, 111, 112):
                            self.set_block(w, tx, y, z, self.stone_var(tx, y, z))
                        elif 93 <= y <= 107:
                            self.set_block(w, tx, y, z, "minecraft:blue_stained_glass" if (z + y) % 2 else "minecraft:yellow_stained_glass")
                        else:
                            self.set_block(w, tx, y, z, self.stone_var(tx, y, z))

            # Fachada frontal del transepto en Z=tz (X=133..157, gablete hasta Y=128)
            for x in range(133, 158):
                # Torres octogonales de esquina del transepto (X=133..135 y 155..157)
                is_turret = x <= 135 or x >= 155
                top_y = 123 if is_turret else min(130, 112 + (12 - abs(x - 145)) * 18 // 12)
                for y in range(64, top_y + 1):
                    self.set_block(w, x, y, tz, self.stone_var(x, y, tz))
                    self.set_block(w, x, y, tz + inward, self.stone_var(x, y, tz))

            # Puerta abierta transitable del transepto (X=142..148, Y=65..74)
            for x in range(142, 149):
                hw = 3
                dist_x = abs(x - 145)
                arch_top = 74 - dist_x * dist_x // 2
                for y in range(65, arch_top + 1):
                    if y == 65 and x in (142, 148):
                        self.set_block(w, x, y, tz, "minecraft:dark_oak_planks")
                    else:
                        self.set_block(w, x, y, tz, "minecraft:air")
                        self.set_block(w, x, y, tz + inward, "minecraft:air")
            self.set_block(w, 145, 76, tz, "minecraft:gold_block")

            # Gran Rosetón del Transepto (centro X=145, Y=92, Z=tz, diámetro 19 bl -> r=9)
            r_tr = 9
            for dx in range(-r_tr, r_tr + 1):
                for dy in range(-r_tr, r_tr + 1):
                    dist = math.hypot(dx, dy)
                    if dist <= r_tr:
                        blk = rose_glass_color(dx, dy, r_tr)
                        self.set_block(w, 145 + dx, 92 + dy, tz, blk)
                        self.set_block(w, 145 + dx, 92 + dy, tz + inward, "minecraft:air")
                    elif dist <= r_tr + 1.2:
                        self.set_block(w, 145 + dx, 92 + dy, tz, "minecraft:chiseled_sandstone")

        # 4. Ábside / Chevet semicircular Este (centro C = (196, CZ=8), X >= 196)
        # Deambulatorio doble con 3 anillos concéntricos + capilla axial del Relicario Dorado
        cx_a, cz_a = 196, CZ
        for x in range(cx_a, 240):
            for z in range(cz_a - 37, cz_a + 38):
                dx = x - cx_a
                dz = z - cz_a
                r = math.hypot(dx, dz)
                ang_deg = math.degrees(math.atan2(dz, dx))
                # Muro exterior semicircular del ábside (R in [35.5, 37.5]) con 5 capillas radiantes
                if 35.2 <= r <= 37.5:
                    sector = abs(((ang_deg + 15.0) % 30.0) - 15.0)
                    is_chapel_win = sector < 7.5
                    for y in range(65, 83):
                        if y == 82:
                            self.set_block(w, x, y, z, "minecraft:polished_deepslate")
                        elif is_chapel_win and 69 <= y <= 79:
                            self.set_block(w, x, y, z, "minecraft:blue_stained_glass" if y % 2 else "minecraft:red_stained_glass")
                        else:
                            self.set_block(w, x, y, z, self.stone_var(x, y, z))
                # Claristorio semicircular del coro alto (R in [10.5, 12.2]) desde Y=80..111
                elif 10.4 <= r <= 12.2:
                    is_pier_ang = any(abs(ang_deg - target_a) < 5.5 for target_a in (-72, -45, -18, 18, 45, 72))
                    for y in range(65, 112):
                        if y <= 78 and not is_pier_ang:
                            continue  # Arcada abierta hacia el deambulatorio
                        elif is_pier_ang or y in (79, 80, 91, 92, 109, 110, 111):
                            self.set_block(w, x, y, z, self.stone_var(x, y, z))
                        elif 82 <= y <= 88 and int(ang_deg) % 10 != 0:
                            continue
                        elif 94 <= y <= 106:
                            self.set_block(w, x, y, z, "minecraft:blue_stained_glass" if (x + z + y) % 2 else "minecraft:yellow_stained_glass")
                        else:
                            self.set_block(w, x, y, z, self.stone_var(x, y, z))
                # Anillo intermedio de columnas del doble deambulatorio (R ~ 23)
                elif 22.3 <= r <= 23.7:
                    if any(abs(ang_deg - ta) < 4.5 for ta in (-75, -50, -25, 0, 25, 50, 75)):
                        for y in range(65, 81):
                            self.set_block(w, x, y, z, "minecraft:smooth_sandstone")
                # Cubierta inclinada del deambulatorio semicircular (R in [12..35])
                if 12.0 <= r <= 35.5:
                    cy = 93 - int((r - 12.0) * 0.45)
                    self.set_block(w, x, cy, z, "minecraft:polished_deepslate")

    def build_wave4_vaults_organ_and_furniture_2025(self) -> None:
        """Bóvedas de crucería iluminadas, Gran Órgano, mobiliario 2025 y Relicario Dorado."""
        w = "Wave4_Bovedas_Organo_y_Mobiliario_2025"

        # 1. Bóvedas de crucería de la nave central y coro (X=45..196, Z=-3..19, ápice Y=111)
        for x in range(45, 197):
            bay_pos = ((x - 45) % 11) / 11.0  # 0..1 dentro de cada tramo
            is_arch_rib = (x - 45) % 11 in (0, 10)
            for z in range(-3, 20):
                dz_norm = abs(z - CZ) / 11.0  # 0 en centro, 1 en muro
                vault_y = 111 - int(round(9.0 * (dz_norm ** 1.7)))
                if abs(bay_pos - 0.5) > 0.32 and not is_arch_rib:
                    vault_y -= 1
                is_diag_rib = abs(abs(bay_pos - 0.5) - dz_norm * 0.48) < 0.09
                blk = "minecraft:end_stone_bricks" if (is_arch_rib or is_diag_rib or z == CZ) else "minecraft:smooth_sandstone"
                self.set_block(w, x, vault_y, z, blk)

        # Bóveda del crucero y brazos del transepto (X=134..156, Z=-28..44)
        for z in range(-28, 45):
            for x in range(135, 156):
                dx_norm = abs(x - 145) / 10.5
                vy = 111 - int(round(9.0 * (dx_norm ** 1.7)))
                blk = "minecraft:end_stone_bricks" if (z % 11 == 0 or x == 145) else "minecraft:smooth_sandstone"
                self.set_block(w, x, vy, z, blk)

        # Bóvedas más bajas de los colaterales interiores (Y=79..80)
        for x in range(45, 197):
            if 135 <= x <= 155:
                continue
            for dz_off in range(12, 23):
                for s in (-1, 1):
                    vy = 80 if 15 <= dz_off <= 19 else 79
                    self.set_block(w, x, vy, CZ + s * dz_off, "minecraft:smooth_sandstone")

        # 2. Arañas doradas suspendidas en la nave central (estilo exacto de RFGl-R1LEHc #03)
        for lx in (62, 84, 106, 128, 162, 184):
            for z in (CZ - 6, CZ + 6):
                for y in range(88, 108):
                    self.set_block(w, lx, y, z, "minecraft:iron_bars")
                for dx in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        if abs(dx) + abs(dz) <= 1:
                            self.set_block(w, lx + dx, 87, z + dz, "minecraft:gold_block")
                            self.set_block(w, lx + dx, 86, z + dz, "minecraft:ochre_froglight" if (dx == 0 and dz == 0) else "minecraft:lantern")

        # 3. Gran Órgano sobre tribuna interior Oeste (X=45..49, Z=0..16, Y=82..94)
        for z in range(1, 16):
            for y in range(82, 87):
                self.set_block(w, 46, y, z, "minecraft:dark_oak_planks")
                self.set_block(w, 47, y, z, "minecraft:dark_oak_planks")
            pipe_top = 90 + (3 - abs(z - CZ) // 3)
            for y in range(87, pipe_top):
                self.set_block(w, 47, y, z, "minecraft:light_gray_concrete" if z % 2 else "minecraft:gold_block")

        # 4. Sillas de roble ordenadas en la nave con amplio pasillo central (X=64..128, pasillo Z=5..11 libre)
        for x in range(64, 127, 3):
            for z in list(range(-1, 5)) + list(range(12, 18)):
                self.set_block(w, x, FLOOR_Y + 1, z, "minecraft:oak_stairs")

        # 5. Altar moderno 2025, Ambón y Sillería del Coro (Crucero X=145, Z=8 y Coro X=160..192)
        for dx in range(-1, 2):
            for dz in range(-2, 3):
                self.set_block(w, 145 + dx, FLOOR_Y + 2, CZ + dz, "minecraft:polished_deepslate")
        self.set_block(w, 145, FLOOR_Y + 3, CZ, "minecraft:gold_block")
        self.set_block(w, 145, FLOOR_Y + 3, CZ - 2, "minecraft:candle")
        self.set_block(w, 145, FLOOR_Y + 3, CZ + 2, "minecraft:candle")

        # Cerramiento histórico tallado del Coro (X=160..192 en Z=-3 y Z=19, Y=65..67)
        for x in range(160, 193):
            if x % 8 in (0, 1):  # Puertas abiertas al deambulatorio
                continue
            for sz in (-3, 19):
                self.set_block(w, x, FLOOR_Y + 1, sz, "minecraft:chiseled_sandstone")
                self.set_block(w, x, FLOOR_Y + 2, sz, "minecraft:dark_oak_planks")

        # 6. Relicario dorado circular de la Corona de Espinas (capilla axial Este X=230, Z=8, ref. #08)
        rx, ry_c, rz_c = 230, 71, CZ
        for dz in range(-3, 4):
            for dy in range(-3, 4):
                d = math.hypot(dz, dy)
                if d <= 3.3:
                    if d <= 1.2:
                        blk = "minecraft:glowstone"
                    else:
                        blk = "minecraft:gold_block"
                    self.set_block(w, rx, ry_c + dy, rz_c + dz, blk)
        for y in range(65, 68):
            self.set_block(w, rx, y, rz_c, "minecraft:polished_deepslate")

    def build_wave5_flying_buttresses_and_sacristy(self) -> None:
        """Arbotantes góticos de doble salto con pináculos y Sacristía Sur."""
        w = "Wave5_Arbotantes_y_Sacristia"

        # 1. Arbotantes en los tramos rectos de la Nave y Coro
        buttress_xs = [79, 90, 101, 112, 123, 167, 178, 189]
        for bx in buttress_xs:
            for side in (-1, 1):
                # Estribo exterior sólido Z_off = 35..37 (Z=-27..-29 y Z=43..45) con pináculo
                z_pier = CZ + side * 36
                for y in range(65, 105):
                    for dz in (-1, 0, 1):
                        self.set_block(w, bx, y, z_pier + dz, self.stone_var(bx, y, z_pier + dz))
                # Pináculo gótico aguzado (Y=105..112)
                for y in range(105, 113):
                    self.set_block(w, bx, y, z_pier, "minecraft:end_stone_bricks" if y < 111 else "minecraft:sandstone_wall")

                # Dos arcos volados inclinados desde Z_off=35 hasta el muro alto del claristorio Z_off=12
                for dz_off in range(12, 36):
                    t = (35 - dz_off) / 23.0  # 0 fuera -> 1 dentro
                    y_low = int(round(82 + t * 14))   # Salto inferior Y=82 -> 96
                    y_high = int(round(92 + t * 16))  # Salto superior Y=92 -> 108
                    z_pos = CZ + side * dz_off
                    self.set_block(w, bx, y_low, z_pos, "minecraft:smooth_sandstone")
                    self.set_block(w, bx, y_low + 1, z_pos, "minecraft:smooth_sandstone_slab")
                    self.set_block(w, bx, y_high, z_pos, "minecraft:smooth_sandstone")
                    self.set_block(w, bx, y_high + 1, z_pos, "minecraft:end_stone_bricks")

        # Arbotantes radiales del Ábside semicircular
        cx_a, cz_a = 196, CZ
        for ang_deg in (-68, -42, -16, 16, 42, 68):
            rad = math.radians(ang_deg)
            for r in range(13, 39):
                px = int(round(cx_a + r * math.cos(rad)))
                pz = int(round(cz_a + r * math.sin(rad)))
                if r >= 36:
                    for y in range(65, 108):
                        self.set_block(w, px, y, pz, "minecraft:smooth_sandstone" if y < 102 else "minecraft:sandstone_wall")
                else:
                    t = (36 - r) / 23.0
                    y_arch = int(round(88 + t * 18))
                    self.set_block(w, px, y_arch, pz, "minecraft:smooth_sandstone")
                    self.set_block(w, px, y_arch + 1, pz, "minecraft:end_stone_bricks")

        # 2. Sacristía neogótica Sur (OSM X=160..204, Z=47..88) con claustro interior ajardinado
        sx0, sx1 = 160, 204
        sz0, sz1 = 47, 88
        for x in range(sx0, sx1 + 1):
            for z in range(sz0, sz1 + 1):
                in_cloister = (169 <= x <= 195) and (54 <= z <= 80)
                if in_cloister:
                    on_path = (x in (170, 194) or z in (55, 79))
                    self.set_block(w, x, 63, z, "minecraft:smooth_sandstone" if on_path else "minecraft:grass_block")
                    if x == 182 and z == 67:
                        self.set_block(w, x, 64, z, "minecraft:stone_brick_wall")
                        self.set_block(w, x, 65, z, "minecraft:lantern")
                    continue

                # Alas edificadas de la Sacristía (suelo Y=64, muros Y=65..78, tejado pizarra Y=79..87)
                self.set_block(w, x, 64, z, "minecraft:smooth_sandstone")
                is_wall = x in (sx0, sx1, 168, 196) or z in (sz0, sz1, 53, 81)
                if is_wall:
                    for y in range(65, 79):
                        is_win = (y in (68, 69, 70, 71, 74, 75)) and ((x + z) % 5 in (2, 3))
                        self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if is_win else self.stone_var(x, y, z))
                # Cubierta inclinada a dos aguas
                dist_edge = min(
                    min(abs(x - sx0), abs(x - 168)) if x <= 168 else (min(abs(x - 196), abs(x - sx1)) if x >= 196 else 9),
                    min(abs(z - sz0), abs(z - 53)) if z <= 53 else (min(abs(z - 81), abs(z - sz1)) if z >= 81 else 9),
                )
                roof_h = 79 + min(7, dist_edge)
                for y in range(79, roof_h + 1):
                    if y == roof_h:
                        self.set_block(w, x, y, z, "minecraft:polished_deepslate")
        # Galería de enlace Sacristía <-> Deambulatorio Sur (X=178..184, Z=45..47)
        for x in range(178, 185):
            for z in range(44, 48):
                self.set_block(w, x, 64, z, "minecraft:smooth_sandstone")
                for y in range(65, 72):
                    if x in (178, 184):
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone")
                    else:
                        self.set_block(w, x, y, z, "minecraft:air")
                self.set_block(w, x, 72, z, "minecraft:polished_deepslate")

    def build_wave6_roof_and_chimeras(self) -> None:
        """Galería de las Quimeras en fachada y Gran Cubierta inclinada de plomo con crestería."""
        w = "Wave6_Cubierta_Plomo_y_Galerias_Altas"

        # 1. Galería calada de las Quimeras en Fachada Oeste (X=40..44, Y=115..127, Z=-28..44)
        for z in range(-28, 45):
            is_col = (z % 3 == 0) or z <= -1 or z >= 17  # Torres laterales siguen subiendo; centro calado
            for y in range(115, 128):
                if z < -1 or z > 17:
                    continue  # Las torres gemelas construyen esta zona en Wave 7
                if y == 115 or y == 127 or z in (-1, 17):
                    self.set_block(w, 40, y, z, "minecraft:end_stone_bricks")
                    self.set_block(w, 41, y, z, "minecraft:smooth_sandstone")
                elif is_col:
                    self.set_block(w, 40, y, z, "minecraft:sandstone_wall")
            # Gárgolas y quimeras salientes sobre la cornisa superior Y=127
            if z % 8 == 0 and z in range(-24, 41, 8):
                self.set_block(w, 38, 127, z, "minecraft:stone_brick_wall")
                self.set_block(w, 37, 128, z, "minecraft:polished_andesite")

        # 2. Gran cubierta inclinada de plomo gris de la Nave y Coro (X=68..196, Z=-3..19, Y=113..132)
        for x in range(68, 197):
            for z in range(-3, 20):
                dz = abs(z - CZ)
                ry = 132 - int(round(dz * 19.0 / 11.0))
                for y in range(113, ry + 1):
                    if y == ry:
                        blk = "minecraft:gray_concrete" if (x % 4 == 0) else "minecraft:light_gray_concrete"
                        self.set_block(w, x, y, z, blk)
                    elif x in (68, 196) or (x == 134 or x == 156):
                        self.set_block(w, x, y, z, "minecraft:polished_deepslate")
            # Crestería ornamental dorada sobre el caballete (Z=CZ=8, Y=133)
            self.set_block(w, x, 133, CZ, "minecraft:gold_block" if x % 3 == 0 else "minecraft:cut_copper")

        # 3. Cubierta de plomo de los brazos del Transepto (X=134..156, Z=-28..44)
        for z in range(-28, 45):
            if -2 <= z <= 18:
                continue
            for x in range(134, 157):
                dx = abs(x - 145)
                ry = 132 - int(round(dx * 19.0 / 11.0))
                self.set_block(w, x, ry, z, "minecraft:gray_concrete" if z % 4 == 0 else "minecraft:light_gray_concrete")
            self.set_block(w, 145, 133, z, "minecraft:gold_block" if z % 3 == 0 else "minecraft:cut_copper")

        # 4. Cubierta cónica de plomo del Ábside semicircular (centro (196, CZ), R=12, Y=113..132)
        for x in range(196, 210):
            for z in range(CZ - 12, CZ + 13):
                r = math.hypot(x - 196, z - CZ)
                if r <= 12.2:
                    ry = 132 - int(round(r * 19.0 / 12.0))
                    self.set_block(w, x, ry, z, "minecraft:gray_concrete" if int(r) % 3 == 0 else "minecraft:light_gray_concrete")
        self.set_block(w, 200, 132, CZ, "minecraft:gold_block")

    def build_wave7_twin_towers(self) -> None:
        """Torres gemelas Norte y Sur (69 m * 1.5 -> Y=167): fuste inferior 64..114 + campanarios 115..167."""
        w = "Wave7_Torres_Gemelas_Oeste"
        towers = [
            ("Tour_Nord", -28, -1, False),
            ("Tour_Sud", 17, 44, True),
        ]
        tx0, tx1 = 40, 68

        for _, z0, z1, has_bell in towers:
            zc = (z0 + z1) // 2
            xc = (tx0 + tx1) // 2
            is_north = z1 < CZ

            # 0. Fuste inferior sólido de cada torre (X=44..68, Y=64..114) para eliminar cualquier voladizo
            # manteniendo abiertos por dentro los pasillos hacia colaterales y capillas.
            outer_z = z0 if is_north else z1
            inner_z = z1 if is_north else z0
            for x in range(44, tx1 + 1):
                is_rib = x in (44, 52, 60, 68)
                for y in range(64, 115):
                    # Muro exterior Norte (Z=-28) o Sur (Z=+44) completo hasta Y=114
                    if y in (83, 84, 92, 114):
                        self.set_block(w, x, y, outer_z, "minecraft:end_stone_bricks")
                    elif not is_rib and (69 <= y <= 79 or 95 <= y <= 109) and (x in (47, 48, 49, 55, 56, 57, 63, 64, 65)):
                        col = "minecraft:blue_stained_glass" if (x + y) % 2 else "minecraft:light_blue_stained_glass"
                        self.set_block(w, x, y, outer_z, col)
                    else:
                        self.set_block(w, x, y, outer_z, self.stone_var(x, y, outer_z))

                    # Contrafuerte/muro alto de torre interior junto a la nave central (Z=-1 / Z=+17, X=45..68)
                    # Deja arcada abierta abajo (Y=65..78) entre pilares de las naves y cierra de Y=80..114
                    if y >= 80 or is_rib:
                        self.set_block(w, x, y, inner_z, self.stone_var(x, y, inner_z))
                        self.set_block(w, x, y, inner_z + (1 if is_north else -1), self.stone_var(x, y, inner_z))

            # Muro posterior de las torres (X=67..68) bajando sobre los arcos colaterales (Y=81..114)
            for z in range(z0, z1 + 1):
                is_pillar_z = z in (z0, z0 + 1, zc - 2, zc + 2, z1 - 1, z1) or abs(z - (CZ - 23)) <= 1 or abs(z - (CZ + 23)) <= 1
                for y in range(65, 115):
                    if y >= 81 or is_pillar_z:
                        self.set_block(w, tx1 - 1, y, z, self.stone_var(tx1 - 1, y, z))
                        self.set_block(w, tx1, y, z, self.stone_var(tx1, y, z))

            for y in range(115, 168):
                is_cornice = y in (127, 128, 165, 166)
                for x in range(tx0, tx1 + 1):
                    for z in range(z0, z1 + 1):
                        on_x_edge = x in (tx0, tx0 + 1, tx1 - 1, tx1)
                        on_z_edge = z in (z0, z0 + 1, z1 - 1, z1)
                        if not (on_x_edge or on_z_edge) and y < 166:
                            continue
                        # Contrafuertes en las 4 esquinas de la torre
                        in_corner = (abs(x - xc) >= 10 and abs(z - zc) >= 10)
                        if is_cornice:
                            self.set_block(w, x, y, z, "minecraft:end_stone_bricks")
                        elif y == 167:
                            # Balaustrada perimetral calada en la terraza
                            if (x + z) % 2 == 0 or in_corner:
                                self.set_block(w, x, y, z, "minecraft:sandstone_wall" if not in_corner else "minecraft:smooth_sandstone")
                        elif 131 <= y <= 160 and not in_corner:
                            # Dos altos ventanales ojivales por cara con lamas de madera/pizarra
                            dx = abs(x - xc)
                            dz = abs(z - zc)
                            in_pair_z = on_x_edge and (2 <= abs(dz - 6) <= 5 or abs(dz - 5) <= 3)
                            in_pair_x = on_z_edge and (2 <= abs(dx - 6) <= 5 or abs(dx - 5) <= 3)
                            is_arch_window = (
                                (in_pair_z and (4 <= abs(z - zc) <= 9)) or
                                (in_pair_x and (4 <= abs(x - xc) <= 9))
                            )
                            is_mullion = (
                                (on_x_edge and abs(z - zc) in (0, 1, 6)) or
                                (on_z_edge and abs(x - xc) in (0, 1, 6))
                            )
                            if is_arch_window and not is_mullion and y <= 158:
                                # Lamas inclinadas oscuras alternadas
                                if y % 3 == 0 and (x in (tx0, tx1) or z in (z0, z1)):
                                    self.set_block(w, x, y, z, "minecraft:dark_oak_planks")
                                else:
                                    self.set_block(w, x, y, z, "minecraft:air")
                            else:
                                self.set_block(w, x, y, z, self.stone_var(x, y, z))
                        else:
                            self.set_block(w, x, y, z, self.stone_var(x, y, z))

                # Terraza superior de la torre a Y=166
                if y == 166:
                    for x in range(tx0 + 2, tx1 - 1):
                        for z in range(z0 + 2, z1 - 1):
                            self.set_block(w, x, 166, z, "minecraft:polished_andesite")

            # Pilastras verticales frontales (X=39) continuando los 4 contrafuertes hasta Y=166
            for pz in (z0, z0 + 1, z1 - 1, z1):
                for y in range(115, 167):
                    self.set_block(w, tx0 - 1, y, pz, "minecraft:cut_sandstone" if y in (127, 145, 165) else "minecraft:smooth_sandstone")

            # Campana monumental Emmanuel en Torre Sur (Y=144..152) + iluminación interior tenue
            if has_bell:
                for dx in range(-2, 3):
                    for dz in range(-2, 3):
                        self.set_block(w, xc + dx, 152, zc + dz, "minecraft:dark_oak_planks")
                for y in range(145, 151):
                    r_bell = 2.6 if y <= 146 else (1.8 if y <= 149 else 1.2)
                    for dx in range(-3, 4):
                        for dz in range(-3, 4):
                            if math.hypot(dx, dz) <= r_bell:
                                self.set_block(w, xc + dx, y, zc + dz, "minecraft:raw_gold_block" if y % 2 else "minecraft:cut_copper")
                self.set_block(w, xc, 144, zc, "minecraft:gold_block")

    def build_wave8_spire_restored(self) -> None:
        """Aguja de Viollet-le-Duc restaurada sobre el Crucero (X=145, Z=8, Y=132..208)."""
        w = "Wave8_Aguja_Restaurada"
        sx, sz = 145, CZ

        # 1. Dos cuerpos octogonales calados (Y=132..162) con pináculos y 12 apóstoles en cobre verdoso
        for y in range(132, 163):
            r_oct = 6.2 if y < 147 else 4.6
            for dx in range(-7, 8):
                for dz in range(-7, 8):
                    d_oct = max(abs(dx), abs(dz), (abs(dx) + abs(dz)) * 0.72)
                    if r_oct - 1.2 <= d_oct <= r_oct:
                        is_pillar = (abs(dx) == abs(dz)) or dx == 0 or dz == 0 or y in (132, 146, 147, 162)
                        if is_pillar:
                            blk = "minecraft:gray_concrete" if y in (146, 162) else "minecraft:polished_deepslate"
                            self.set_block(w, sx + dx, y, sz + dz, blk)
                    # Pináculos diagonales en esquinas + 12 Apóstoles patinados
                    if y in range(133, 145) and abs(dx) == 6 and abs(dz) == 6:
                        self.set_block(w, sx + dx, y, sz + dz, "minecraft:oxidized_copper" if y <= 137 else "minecraft:weathered_copper")
                    if y in range(148, 156) and ((abs(dx) == 5 and dz == 0) or (dx == 0 and abs(dz) == 5)):
                        self.set_block(w, sx + dx, y, sz + dz, "minecraft:oxidized_copper")

        # 2. Aguja octogonal esbelta (Y=163..202) afinándose de r=4.0 hasta r=0.8
        for y in range(163, 203):
            t = (y - 163) / 40.0
            r_sp = max(0.7, 3.8 * (1.0 - t) + 0.5 * t)
            rng = int(math.ceil(r_sp)) + 1
            for dx in range(-rng, rng + 1):
                for dz in range(-rng, rng + 1):
                    d_oct = max(abs(dx), abs(dz), (abs(dx) + abs(dz)) * 0.72)
                    if d_oct <= r_sp:
                        # Aristas iluminadas y ganchos góticos (crochets) alternos
                        is_edge = abs(dx) == abs(dz) or d_oct > r_sp - 0.9
                        blk = "minecraft:gray_concrete" if (is_edge and y % 4 == 0) else "minecraft:polished_deepslate"
                        self.set_block(w, sx + dx, y, sz + dz, blk)

        # 3. Cruz ornamental y Gallo Dorado en la cúspide (Y=203..208 = 144 bl sobre Parvis)
        for y in range(203, 209):
            self.set_block(w, sx, y, sz, "minecraft:gold_block")
        self.set_block(w, sx, 206, sz - 1, "minecraft:gold_block")
        self.set_block(w, sx, 206, sz + 1, "minecraft:gold_block")
        self.set_block(w, sx - 1, 208, sz, "minecraft:gold_block")  # Cola/crestas del gallo dorado mirando al Oeste

    def build_all(self) -> dict[str, int]:
        self.build_wave1_plinth_and_floor()
        self.build_wave2_west_facade()
        self.build_wave3_nave_aisles_transepts_apse()
        self.build_wave4_vaults_organ_and_furniture_2025()
        self.build_wave5_flying_buttresses_and_sacristy()
        self.build_wave6_roof_and_chimeras()
        self.build_wave7_twin_towers()
        self.build_wave8_spire_restored()
        return {
            "total_voxels": len(self.voxels),
            "non_air_voxels": sum(1 for b in self.voxels.values() if b != "minecraft:air"),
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
        """BFS peatonal real desde Point Zéro (0,64,0) atravesando portales hasta todo el interior."""
        start = (0, 64, 0)
        targets = {
            "Atrio_Portal_Central": (37, 64, CZ),
            "Nave_Central": (84, 65, CZ),
            "Crucero_Altar": (142, 66, CZ),
            "Nave_Lateral_Norte": (95, 65, CZ - 17),
            "Nave_Lateral_Sur": (95, 65, CZ + 17),
            "Deambulatorio_Relicario": (224, 65, CZ),
            "Transepto_Norte_Puerta": (145, 65, -26),
            "Transepto_Sur_Puerta": (145, 65, 42),
        }

        visited: set[tuple[int, int, int]] = {start}
        q = deque([(start, 0)])
        found: dict[str, int] = {}
        lookup = {pos: name for name, pos in targets.items()}

        while q and len(found) < len(targets):
            (x, y, z), dist = q.popleft()
            if (x, y, z) in lookup and lookup[(x, y, z)] not in found:
                found[lookup[(x, y, z)]] = dist
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = x + dx, z + dz
                if not (-4 <= nx <= 245 and -34 <= nz <= 50):
                    continue
                for ny in (y, y - 1, y + 1):
                    if not (63 <= ny <= 67):
                        continue
                    nxt = (nx, ny, nz)
                    if nxt in visited:
                        continue
                    if self._is_walkable_at(nx, ny, nz):
                        visited.add(nxt)
                        q.append((nxt, dist + 1))

        report = {
            nm: {"pos": list(pos), "reachable": nm in found, "steps": found.get(nm)}
            for nm, pos in targets.items()
        }
        return all(v["reachable"] for v in report.values()), {"visited_nodes": len(visited), "targets": report}

    def generate_preview_png(self, bfs: dict[str, Any], counts: dict[str, int]) -> Path:
        W, H = 2400, 1600
        img = Image.new("RGB", (W, H), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 28)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 18)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 15)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        # 1. Alzado Oeste (mirando en +X desde Parvis: Z=-32..+48, Y=62..210)
        z0_w, z1_w = -32, 48
        y0_w, y1_w = 62, 210
        west_arr = np.full((y1_w - y0_w + 1, z1_w - z0_w + 1, 3), (26, 38, 60), dtype=np.uint8)
        for z in range(z0_w, z1_w + 1):
            for y in range(y0_w, y1_w + 1):
                for x in range(36, 152):
                    blk = self.get_block(x, y, z)
                    if blk not in ("minecraft:air",):
                        west_arr[y1_w - y, z - z0_w] = BLOCK_RGB.get(blk, (200, 190, 160))
                        break
        w_im = Image.fromarray(west_arr).resize((west_arr.shape[1] * 6, west_arr.shape[0] * 6), Image.Resampling.NEAREST)
        img.paste(w_im, (40, 110))
        draw.rectangle([38, 108, 40 + w_im.width + 2, 110 + w_im.height + 2], outline=(95, 185, 235), width=2)
        draw.text((40, 84), "1. ALZADO FACHADA OESTE + TORRES (Y=167) + AGUJA AL FONDO (Y=208)", fill=(245, 216, 130), font=f_sm)

        # 2. Alzado Lateral Sur (mirando hacia -Z desde el Sena: X=34..242, Y=62..210)
        x0_s, x1_s = 34, 242
        south_arr = np.full((y1_w - y0_w + 1, x1_s - x0_s + 1, 3), (26, 38, 60), dtype=np.uint8)
        for x in range(x0_s, x1_s + 1):
            for y in range(y0_w, y1_w + 1):
                for z in range(89, -32, -1):
                    blk = self.get_block(x, y, z)
                    if blk != "minecraft:air":
                        south_arr[y1_w - y, x - x0_s] = BLOCK_RGB.get(blk, (200, 190, 160))
                        break
        s_im = Image.fromarray(south_arr).resize((south_arr.shape[1] * 6, south_arr.shape[0] * 4), Image.Resampling.NEAREST)
        img.paste(s_im, (600, 110))
        draw.rectangle([598, 108, 600 + s_im.width + 2, 110 + s_im.height + 2], outline=(95, 185, 235), width=2)
        draw.text((600, 84), "2. ALZADO LATERAL SUR (Arbotantes, Transepto, Sacristia, Cubierta y Aguja Y=208)", fill=(245, 216, 130), font=f_sm)

        # 3. Planta Interior horizontal en Y=66 (nave, columnas, capillas policromas, ábside y BFS)
        z0_p, z1_p = -32, 90
        plan_arr = np.full((z1_p - z0_p + 1, x1_s - x0_s + 1, 3), (38, 44, 52), dtype=np.uint8)
        for x in range(x0_s, x1_s + 1):
            for z in range(z0_p, z1_p + 1):
                b66 = self.get_block(x, 66, z)
                b64 = self.get_block(x, 64, z)
                if b66 != "minecraft:air":
                    plan_arr[z - z0_p, x - x0_s] = BLOCK_RGB.get(b66, (210, 200, 160))
                elif b64 != "minecraft:air":
                    c = BLOCK_RGB.get(b64, (190, 180, 140))
                    plan_arr[z - z0_p, x - x0_s] = (c[0] // 2, c[1] // 2, c[2] // 2)
        p_im = Image.fromarray(plan_arr).resize((plan_arr.shape[1] * 6, plan_arr.shape[0] * 6), Image.Resampling.NEAREST)
        img.paste(p_im, (600, 760))
        draw.rectangle([598, 758, 600 + p_im.width + 2, 760 + p_im.height + 2], outline=(85, 225, 140), width=2)
        draw.text((600, 734), "3. PLANTA INTERIOR VISITABLE Y=66 (Naves, Columnas, Capillas, Deambulatorio y Sacristia)", fill=(135, 240, 165), font=f_sm)

        # Destinos BFS sobre planta
        for nm, info in bfs["targets"].items():
            tx, _, tz = info["pos"]
            px = 600 + (tx - x0_s) * 6
            py = 760 + (tz - z0_p) * 6
            col = (80, 245, 140) if info["reachable"] else (255, 70, 70)
            draw.ellipse([px - 6, py - 6, px + 6, py + 6], fill=col, outline=(10, 14, 20), width=2)
            draw.text((px + 9, py - 8), f"{nm} ({info['steps']}b)", fill=col, font=f_sm)

        # 4. Corte transversal interior en X=101 (Arbotantes + Bóvedas + Tribunas + Capillas)
        y0_c, y1_c = 62, 136
        cross_arr = np.full((y1_c - y0_c + 1, z1_w - z0_w + 1, 3), (22, 26, 34), dtype=np.uint8)
        for z in range(z0_w, z1_w + 1):
            for y in range(y0_c, y1_c + 1):
                blk = self.get_block(101, y, z)
                if blk != "minecraft:air":
                    cross_arr[y1_c - y, z - z0_w] = BLOCK_RGB.get(blk, (210, 200, 160))
        c_im = Image.fromarray(cross_arr).resize((cross_arr.shape[1] * 6, cross_arr.shape[0] * 6), Image.Resampling.NEAREST)
        img.paste(c_im, (40, 1055))
        draw.rectangle([38, 1053, 40 + c_im.width + 2, 1055 + c_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((40, 1028), "4. CORTE TRANSVERSAL NAVE X=101 (Bovedas Y=111, Tribunas, Capillas y Arbotantes)", fill=(245, 216, 130), font=f_sm)

        draw.text(
            (40, 18),
            "PARIS MONUMENTAL (1.5:1) — FASE 2: CATEDRAL DE NOTRE-DAME DE PARIS (EXTERIOR + INTERIOR 2025)",
            fill=(248, 232, 182),
            font=f_hdr,
        )
        draw.text(
            (40, 52),
            f"Vóxeles totales: {counts['total_voxels']:,} ({counts['non_air_voxels']:,} sólidos) | Aguja Y=208 | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])} destinos ({bfs['visited_nodes']:,} nodos)",
            fill=(135, 220, 250),
            font=f_sub,
        )

        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: NotreDameBuilder, batch_size: int = 12000, wave_delay: float = 0.45) -> int:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2000"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    ordered_waves = [
        "Wave1_Basamento_y_Suelo",
        "Wave2_Fachada_Oeste_Portales_y_Reyes",
        "Wave3_Naves_Columnas_Capillas_y_Transeptos",
        "Wave4_Bovedas_Organo_y_Mobiliario_2025",
        "Wave5_Arbotantes_y_Sacristia",
        "Wave6_Cubierta_Plomo_y_Galerias_Altas",
        "Wave7_Torres_Gemelas_Oeste",
        "Wave8_Aguja_Restaurada",
    ]
    total_sent = 0
    for wname in ordered_waves:
        wmap = builder.waves.get(wname, {})
        items = sorted(wmap.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
        sent_w = 0
        for i in range(0, len(payload), batch_size):
            chunk = payload[i : i + batch_size]
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": chunk}, timeout=45.0)
            sent_w += len(chunk)
        total_sent += sent_w
        print(f"  [LIVE] {wname}: {sent_w:,} bloques enviados", flush=True)
        if wave_delay > 0:
            time.sleep(wave_delay)

    mc_bridge.request_json(
        "/mcp/sign",
        {
            "x": 37,
            "y": 64,
            "z": 1,
            "facing": "west",
            "lines": ["NOTRE-DAME", "DE PARIS", "Escala 1.5:1", "Interior Visitable"],
        },
    )
    mc_bridge.request_json("/mcp/command", {"command": "save-all"})
    print(f"=== FASE 2 COMPLETADA EN VIVO: {total_sent:,} bloques + save-all OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 2: Catedral de Notre-Dame de Paris.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida bloques, BFS 3D interior y genera preview PNG.")
    grp.add_argument("--live", action="store_true", help="Construye Notre-Dame por oleadas en directo sobre Minecraft 26.3.")
    parser.add_argument("--batch-size", type=int, default=12000, help="Tamaño de lote para /mcp/set_blocks.")
    parser.add_argument("--wave-delay", type=float, default=0.45, help="Pausa entre oleadas en modo --live.")
    args = parser.parse_args()

    builder = NotreDameBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)

    print("=" * 80)
    print(f"FASE 2 OFFLINE VALIDADA | Vóxeles: {counts['total_voxels']:,} ({counts['non_air_voxels']:,} sólidos)")
    print(f"Preview generado: {preview}")
    for name, info in bfs["targets"].items():
        print(f"  BFS {name:26s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)

    if not all_ok:
        raise RuntimeError("Fallo de conectividad peatonal BFS 3D en Notre-Dame.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return

    inject_live(builder, batch_size=args.batch_size, wave_delay=args.wave_delay)


if __name__ == "__main__":
    main()
