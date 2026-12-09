#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 1: Parvis de Notre-Dame, Sena, Puentes,
Cripta Arqueológica, Carlomagno, Arbolado Real y Alumbrado de París.

Características:
  - Origen geoespacial continuo en Point Zéro `(0, 64, 0)`, rotación `+24.5°`.
  - Cauce real del Sena (Bras de la Monnaie) con muelles altos/bajos, escalinatas
    de acceso al río y puestos de bouquinistes.
  - Puentes reales: Pont au Double (arco metálico verdoso) y Petit-Pont (arco pétreo).
  - Pavimento calizo del Parvis con trazas medievales y medallón del Point Zéro.
  - Cripta Arqueológica subterránea visitable bajo el sector oeste del Parvis.
  - Monumento ecuestre de Carlomagno (`X=-35, Z=73`).
  - Árboles (`les-arbres`) y farolas (`eclairage-public`) reales filtrados por espaciado.
  - Validación offline (`--dry-run`): verificación peatonal BFS 3D hacia 8 destinos
    clave + renderizado `phase1_preview.png` (planta + alzado transversal).
  - Inyección en vivo (`--live`): construcción por oleadas en `Paris_Monumental`.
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
from paris_coords import (  # noqa: E402
    Y_CRYPTE_FLOOR,
    Y_PARVIS,
    Y_PARVIS_TOP,
    Y_QUAI_BAS,
    Y_SEINE_BED,
    Y_SEINE_WATER,
    latlon_to_mc,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

PREVIEW_PATH = PARIS_DIR / "phase1_preview.png"

# Dominio maestro de la Fase 1
DX_MIN, DX_MAX = -205, 280
DZ_MIN, DZ_MAX = -60, 195

# Huella exacta de la Catedral de Notre-Dame reservada para Fase 2
ND_XMIN, ND_XMAX = 38, 243
ND_ZMIN, ND_ZMAX = -31, 91

# Polilíneas reales extraídas de OSM (Île de la Cité & Rive Gauche) en coordenadas MC
NORTH_SHORE_PTS = [
    (-210.0, 74.5),
    (-197.0, 75.4),
    (-193.0, 79.1),
    (-160.7, 80.2),
    (-80.0, 94.5),
    (5.8, 108.4),
    (39.0, 112.6),
    (158.0, 123.4),
    (191.0, 124.6),
    (285.0, 132.0),
]
SOUTH_SHORE_PTS = [
    (-210.0, 119.0),
    (-192.1, 119.1),
    (-153.6, 119.6),
    (-82.6, 135.3),
    (-1.4, 156.2),
    (36.4, 160.9),
    (58.3, 163.0),
    (235.1, 180.0),
    (285.0, 185.0),
]

VALID_BLOCKS = {
    "minecraft:air",
    "minecraft:water",
    "minecraft:stone",
    "minecraft:cobblestone",
    "minecraft:andesite",
    "minecraft:polished_andesite",
    "minecraft:gravel",
    "minecraft:clay",
    "minecraft:stone_bricks",
    "minecraft:cracked_stone_bricks",
    "minecraft:mossy_stone_bricks",
    "minecraft:stone_brick_slab",
    "minecraft:stone_brick_stairs",
    "minecraft:stone_brick_wall",
    "minecraft:sandstone",
    "minecraft:smooth_sandstone",
    "minecraft:smooth_sandstone_slab",
    "minecraft:smooth_sandstone_stairs",
    "minecraft:end_stone_bricks",
    "minecraft:polished_deepslate",
    "minecraft:deepslate_tiles",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_brick_wall",
    "minecraft:iron_bars",
    "minecraft:glass",
    "minecraft:oak_log",
    "minecraft:oak_leaves",
    "minecraft:birch_leaves",
    "minecraft:azalea_leaves",
    "minecraft:oak_stairs",
    "minecraft:spruce_planks",
    "minecraft:spruce_trapdoor",
    "minecraft:bookshelf",
    "minecraft:green_terracotta",
    "minecraft:terracotta",
    "minecraft:oxidized_copper",
    "minecraft:weathered_copper",
    "minecraft:cut_copper",
    "minecraft:gold_block",
    "minecraft:lantern",
    "minecraft:sea_lantern",
    "minecraft:glowstone",
    "minecraft:grass_block",
}

NON_SOLID_BLOCKS = {"minecraft:air", "minecraft:water", "minecraft:lantern"}

BLOCK_RGB: dict[str, tuple[int, int, int]] = {
    "minecraft:water": (34, 108, 178),
    "minecraft:stone": (118, 120, 124),
    "minecraft:cobblestone": (106, 108, 112),
    "minecraft:andesite": (132, 134, 138),
    "minecraft:polished_andesite": (144, 146, 150),
    "minecraft:gravel": (126, 122, 118),
    "minecraft:clay": (150, 156, 168),
    "minecraft:stone_bricks": (124, 126, 130),
    "minecraft:cracked_stone_bricks": (112, 114, 118),
    "minecraft:mossy_stone_bricks": (96, 126, 94),
    "minecraft:stone_brick_slab": (134, 136, 140),
    "minecraft:stone_brick_stairs": (130, 132, 136),
    "minecraft:stone_brick_wall": (120, 122, 126),
    "minecraft:sandstone": (216, 200, 156),
    "minecraft:smooth_sandstone": (228, 214, 172),
    "minecraft:smooth_sandstone_slab": (228, 214, 172),
    "minecraft:smooth_sandstone_stairs": (222, 208, 166),
    "minecraft:end_stone_bricks": (224, 218, 168),
    "minecraft:polished_deepslate": (62, 65, 72),
    "minecraft:deepslate_tiles": (54, 57, 64),
    "minecraft:deepslate_bricks": (66, 68, 75),
    "minecraft:deepslate_brick_wall": (58, 60, 68),
    "minecraft:iron_bars": (42, 46, 52),
    "minecraft:glass": (182, 224, 242),
    "minecraft:oak_log": (104, 78, 48),
    "minecraft:oak_leaves": (74, 146, 68),
    "minecraft:birch_leaves": (92, 156, 78),
    "minecraft:azalea_leaves": (68, 138, 62),
    "minecraft:oak_stairs": (156, 122, 74),
    "minecraft:spruce_planks": (118, 84, 50),
    "minecraft:spruce_trapdoor": (112, 78, 44),
    "minecraft:bookshelf": (162, 120, 74),
    "minecraft:green_terracotta": (68, 96, 56),
    "minecraft:terracotta": (154, 96, 72),
    "minecraft:oxidized_copper": (78, 168, 136),
    "minecraft:weathered_copper": (104, 148, 118),
    "minecraft:cut_copper": (188, 110, 82),
    "minecraft:gold_block": (246, 208, 64),
    "minecraft:lantern": (252, 202, 92),
    "minecraft:sea_lantern": (176, 232, 224),
    "minecraft:glowstone": (248, 198, 92),
    "minecraft:grass_block": (98, 148, 72),
}


def interp_poly_z(x: float, pts: list[tuple[float, float]]) -> float:
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            t = (x - x0) / max(1e-6, x1 - x0)
            return z0 + t * (z1 - z0)
    return pts[-1][1]


def shore_north(x: float) -> int:
    return int(round(interp_poly_z(x, NORTH_SHORE_PTS)))


def shore_south(x: float) -> int:
    return int(round(interp_poly_z(x, SOUTH_SHORE_PTS)))


def in_notre_dame_reserve(x: float, z: float, margin: float = 2.0) -> bool:
    return (ND_XMIN - margin) <= x <= (ND_XMAX + margin) and (ND_ZMIN - margin) <= z <= (ND_ZMAX + margin)


def on_bridge_footprint(x: float, z: float) -> bool:
    # Pont au Double: X=6..36, Z=102..172
    if 6 <= x <= 36 and 102 <= z <= 172:
        return True
    # Petit-Pont: X=-186..-156, Z=72..130
    if -186 <= x <= -156 and 72 <= z <= 130:
        return True
    return False


class WorldBuilder:
    """Acumula vóxeles por oleada sobre una rejilla virtual coherente con el mundo extraplano."""

    def __init__(self) -> None:
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.current: dict[tuple[int, int, int], str] = {}

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        pos = (int(x), int(y), int(z))
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque inválido: {block}")
        wmap = self.waves.setdefault(wave, {})
        wmap[pos] = block
        self.current[pos] = block

    def fill_box(self, wave: str, x0: int, y0: int, z0: int, x1: int, y1: int, z1: int, block: str) -> None:
        xa, xb = min(x0, x1), max(x0, x1)
        ya, yb = min(y0, y1), max(y0, y1)
        za, zb = min(z0, z1), max(z0, z1)
        wmap = self.waves.setdefault(wave, {})
        for x in range(xa, xb + 1):
            for y in range(ya, yb + 1):
                for z in range(za, zb + 1):
                    pos = (x, y, z)
                    wmap[pos] = block
                    self.current[pos] = block

    def base_superflat_block(self, y: int) -> str:
        if y <= 0:
            return "minecraft:bedrock"
        if y <= 56:
            return "minecraft:stone"
        if y <= 61:
            return "minecraft:dirt"
        if y <= 63:
            return "minecraft:grass_block"
        return "minecraft:air"

    def get_block(self, x: int, y: int, z: int) -> str:
        pos = (x, y, z)
        if pos in self.current:
            return self.current[pos]
        return self.base_superflat_block(y)

    def build_wave1_seine_and_quais(self) -> list[tuple[int, int, int, int, int, int, str]]:
        """Cauce real del Sena (Bras de la Monnaie), muelle bajo, escalinatas y bouquinistes."""
        w = "Wave1_Sena_y_Muelles"
        fill_cmds: list[tuple[int, int, int, int, int, int, str]] = []

        # Para acelerar la excavación en vivo sin perder precisión por columna Z,
        # agrupamos rectángulos en X usando fills solo donde el canal es continuo.
        for x in range(-200, 281):
            zn = shore_north(x)
            zs = shore_south(x)
            # Muelle bajo norte: zn+1 .. zn+5 at Y=54
            qb_z0 = zn + 1
            qb_z1 = zn + 5
            wat_z0 = qb_z1 + 1
            wat_z1 = zs - 4

            # Excavación de aire sobre la lámina de agua y paseo bajo
            for z in range(zn + 1, zs):
                for y in range(53, 64):
                    if y == 54 and qb_z0 <= z <= qb_z1:
                        self.set_block(w, x, y, z, "minecraft:polished_andesite" if (x + z) % 3 else "minecraft:stone_bricks")
                    elif y == 53 and qb_z0 <= z <= qb_z1:
                        self.set_block(w, x, y, z, "minecraft:stone_bricks")
                    else:
                        self.set_block(w, x, y, z, "minecraft:air")

                # Agua o pared del muelle bajo
                if qb_z0 <= z <= qb_z1:
                    for y in range(46, 53):
                        self.set_block(w, x, y, z, "minecraft:stone_bricks")
                else:
                    # Lecho del Sena
                    bed_blk = "minecraft:clay" if (x * 7 + z * 13) % 9 == 0 else ("minecraft:gravel" if (x + z) % 2 == 0 else "minecraft:stone")
                    self.set_block(w, x, Y_SEINE_BED, z, bed_blk)
                    self.set_block(w, x, 47, z, "minecraft:gravel" if (x * 3 + z) % 4 == 0 else "minecraft:water")
                    for y in range(48, Y_SEINE_WATER + 1):
                        self.set_block(w, x, y, z, "minecraft:water")

            # Muro de contención alto norte (zn) y parapeto parisino (Y=64)
            for y in range(53, 64):
                self.set_block(w, x, y, zn, "minecraft:stone_bricks" if y % 3 else "minecraft:smooth_sandstone")
            # Vereda superior junto al parapeto norte
            for z in range(zn - 5, zn):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")
            # Parapeto norte (abierto en embocadura de puentes y accesos de escaleras)
            in_bridge_gap = (8 <= x <= 34) or (-184 <= x <= -158)
            in_stair_gap = (56 <= x <= 62) or (-114 <= x <= -108)
            if not in_bridge_gap and not in_stair_gap:
                self.set_block(w, x, 64, zn, "minecraft:smooth_sandstone_slab" if x % 8 else "minecraft:smooth_sandstone")

            # Muro de contención sur Rive Gauche (zs) y parapeto
            for y in range(47, 64):
                self.set_block(w, x, y, zs, "minecraft:stone_bricks" if y % 3 else "minecraft:smooth_sandstone")
            for z in range(zs + 1, zs + 18):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite" if z < zs + 6 else "minecraft:cobblestone")
            if not in_bridge_gap:
                self.set_block(w, x, 64, zs, "minecraft:smooth_sandstone_slab" if x % 8 else "minecraft:smooth_sandstone")

        # Escalinatas reales conectando Parvis Alto (Y=63) <-> Muelle Bajo Quai bas (Y=54)
        # Escalinata 1 (Este del Pont au Double, X=56..62) y Escalinata 2 (Oeste, X=-114..-108)
        for sx0, sx1 in [(56, 62), (-114, -108)]:
            # Bajamos en 9 peldaños avanzando hacia el Oeste en el muelle bajo (x va de sx1 hacia sx1+9 o hacia el oeste)
            # La rampa corre paralela al muelle justo junto a zn: z = zn+1 .. zn+4, bajando desde sx0 (Y=63) hasta sx0-9 (Y=54)
            zn_ref = shore_north(sx0)
            # Rampa superior en z = zn_ref .. zn_ref+3 con apertura hacia zn_ref-1
            for step in range(10):
                tx = sx0 + step
                tzn = shore_north(tx)
                top_y = 63 - step  # de 63 bajando hasta 54
                for z in range(tzn, tzn + 4):
                    # Relleno sólido bajo cada peldaño
                    for y in range(53, top_y + 1):
                        self.set_block(w, tx, y, z, "minecraft:stone_bricks")
                    self.set_block(w, tx, top_y, z, "minecraft:smooth_sandstone")
                    for y in range(top_y + 1, 65):
                        self.set_block(w, tx, y, z, "minecraft:air")
            # Despejar entrada superior en sx0-1..sx0 y parapetillo protector en borde de escalera
            for dx in range(-2, 1):
                tx = sx0 + dx
                tzn = shore_north(tx)
                self.set_block(w, tx, 64, tzn, "minecraft:air")
                self.set_block(w, tx, 63, tzn, "minecraft:smooth_sandstone")
            for step in range(1, 9):
                tx = sx0 + step
                tzn = shore_north(tx)
                self.set_block(w, tx, 63 - step + 1, tzn + 4, "minecraft:stone_brick_wall")

        # Puestos verdes clásicos de Bouquinistes en el Quai haut (lado norte junto a Carlomagno / Square y sur Rive Gauche)
        for bx in [-96, -80, -64, 78, 96, 114]:
            bzn = shore_north(bx) - 1
            for dx in range(5):
                self.set_block(w, bx + dx, 64, bzn, "minecraft:green_terracotta")
                self.set_block(w, bx + dx, 65, bzn, "minecraft:bookshelf" if dx in (1, 2, 3) else "minecraft:green_terracotta")
                self.set_block(w, bx + dx, 66, bzn, "minecraft:spruce_trapdoor")
        for bx in [-130, -108, -84, 62, 84, 108]:
            bzs = shore_south(bx) + 1
            for dx in range(5):
                self.set_block(w, bx + dx, 64, bzs, "minecraft:green_terracotta")
                self.set_block(w, bx + dx, 65, bzs, "minecraft:bookshelf" if dx in (1, 2, 3) else "minecraft:green_terracotta")
                self.set_block(w, bx + dx, 66, bzs, "minecraft:spruce_trapdoor")

        return fill_cmds

    def _build_bridge(
        self,
        wave: str,
        x0: int,
        x1: int,
        z0: int,
        z1: int,
        arch_color: str,
        trim_color: str,
    ) -> None:
        z_mid = (z0 + z1) / 2.0
        half_span = max(1.0, (z1 - z0) / 2.0)

        for z in range(z0, z1 + 1):
            t = abs(z - z_mid) / half_span  # 0 en centro, 1 en estribos
            # Tablero arqueado suave: Y=63 en estribos -> Y=65 en centro (pasos de 1 bloque caminables)
            deck_y = 63 + int(round(2.0 * (1.0 - t * t)))
            # Intrados del arco inferior: Y=60 en centro bajando a Y=52 en estribos
            arch_y = 53 + int(round(7.0 * (1.0 - t * t)))

            for x in range(x0, x1 + 1):
                is_edge = x in (x0, x1)
                is_sidewalk = (x <= x0 + 3) or (x >= x1 - 3)
                # Estribos en extremos
                if t > 0.88:
                    for y in range(48, deck_y + 1):
                        self.set_block(wave, x, y, z, "minecraft:stone_bricks")
                else:
                    # Vaciar aire bajo el arco hasta el nivel del agua/quai
                    for y in range(53, arch_y):
                        self.set_block(wave, x, y, z, "minecraft:air")
                    # Arco estructural y enjutas
                    for y in range(arch_y, deck_y):
                        if is_edge:
                            self.set_block(wave, x, y, z, arch_color if y <= arch_y + 1 else trim_color)
                        else:
                            self.set_block(wave, x, y, z, trim_color)

                # Tablero superior transitable (aceras + calzada adoquinada)
                if is_edge:
                    self.set_block(wave, x, deck_y, z, trim_color)
                    self.set_block(wave, x, deck_y + 1, z, "minecraft:iron_bars" if z % 6 else "minecraft:stone_brick_wall")
                    if z % 12 == 0:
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

            # Asegurar acceso fluido en estribos norte y sur hasta Y=63
        for z_ramp in (z0 - 1, z1 + 1):
            for x in range(x0 + 1, x1):
                self.set_block(wave, x, Y_PARVIS_TOP, z_ramp, "minecraft:smooth_sandstone")
                self.set_block(wave, x, 64, z_ramp, "minecraft:air")

    def build_wave2_bridges(self) -> None:
        w = "Wave2_Puentes_Reales"
        # Pont au Double (hierro fundido / cobre oxidado verde parisino)
        self._build_bridge(w, 8, 34, 106, 166, "minecraft:oxidized_copper", "minecraft:smooth_sandstone")
        # Petit-Pont - Cardinal Lustiger (puente de piedra tradicional)
        self._build_bridge(w, -184, -158, 76, 124, "minecraft:stone_bricks", "minecraft:smooth_sandstone")

    def build_wave3_parvis_and_square(self) -> None:
        w = "Wave3_Parvis_Trazas_y_Square"

        # 1. Pavimento de piedra caliza del Parvis (X=-146..37, Z=-46..shore_north(x)-6)
        for x in range(-146, 40):
            zn_edge = shore_north(x) - 5
            for z in range(-46, zn_edge):
                if in_notre_dame_reserve(x, z, margin=0.0):
                    continue
                # Losa caliza de Lutecia con sutil variación de sillería
                blk = "minecraft:end_stone_bricks" if (x % 9 == 0 or z % 9 == 0) else (
                    "minecraft:sandstone" if (x * 11 + z * 7) % 17 == 0 else "minecraft:smooth_sandstone"
                )
                self.set_block(w, x, Y_PARVIS_TOP, z, blk)

        # 2. Trazas medievales históricas oscuras (ref. vídeo rhdqdWVaiyg)
        # Eje longitudinal antiguo Rue Neuve-Notre-Dame: Z=-4..+4 desde X=-135 hasta X=26
        for x in range(-138, 28):
            for z in (-4, -3, 3, 4):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_deepslate")
        # Trazas transversales de manzanas y capilla de Sainte-Geneviève-des-Ardents
        for tx in (-92, -62, -26):
            for z in range(-38, 56):
                for dx in (0, 1):
                    self.set_block(w, tx + dx, Y_PARVIS_TOP, z, "minecraft:deepslate_tiles")
        # Contorno de la antigua iglesia medieval al norte del eje
        for x in range(-58, -32):
            for z in (-26, -12):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_deepslate")
        for z in range(-26, -11):
            for x in (-58, -32):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_deepslate")

        # 3. Calles perimetrales (Parvis Norte hacia Hôtel-Dieu Z=-58..-47, Rue du Cloître X=40..250 Z=-58..-32,
        #    Parvis Oeste X=-200..-147 y Rue d'Arcole hacia Petit-Pont)
        for x in range(-200, 276):
            for z in range(-58, -46):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")
        for x in range(-200, -146):
            zn = shore_north(x) - 5
            for z in range(-46, zn):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite" if (x % 4 == 0 or z % 4 == 0) else "minecraft:polished_andesite")
        for x in range(40, 276):
            for z in range(-46, -32):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")
        # Paseo Sur junto a Notre-Dame (Rue du Cloître-Sud / Quai aux Fleurs sur Z=92..shore_north(x)-5)
        for x in range(38, 245):
            zn = shore_north(x) - 5
            for z in range(91, zn):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:sandstone")

        # 4. Medallón del Point Zéro des Routes de France en (0, 63, 0)
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                d2 = dx * dx + dz * dz
                if d2 == 0:
                    blk = "minecraft:gold_block"
                elif d2 <= 2:
                    blk = "minecraft:cut_copper"
                elif d2 <= 9:
                    blk = "minecraft:polished_deepslate"
                else:
                    continue
                self.set_block(w, dx, Y_PARVIS_TOP, dz, blk)

        # 5. Plataforma de reserva de Notre-Dame (X=38..242, Z=-30..90) + Verja frontal del Parvis (X=35)
        for x in range(ND_XMIN, ND_XMAX + 1):
            for z in range(ND_ZMIN, ND_ZMAX + 1):
                blk = "minecraft:end_stone_bricks" if (x in (ND_XMIN, ND_XMAX) or z in (ND_ZMIN, ND_ZMAX)) else "minecraft:smooth_sandstone"
                self.set_block(w, x, Y_PARVIS_TOP, z, blk)

        # Verja baja negra frente a la fachada oeste (X=35) con 3 amplios portones abiertos
        for z in range(-28, 42):
            open_gate = (-18 <= z <= -12) or (-5 <= z <= 5) or (12 <= z <= 18)
            if not open_gate:
                self.set_block(w, 35, 64, z, "minecraft:deepslate_brick_wall" if z % 5 == 0 else "minecraft:iron_bars")
                if z % 10 == 0:
                    self.set_block(w, 35, 65, z, "minecraft:lantern")

        # 6. Square Jean-XXIII al Este del ábside (X=246..275, Z=-28..shore_north(x)-6)
        for x in range(246, 276):
            zn = shore_north(x) - 5
            for z in range(-28, zn):
                on_path = (256 <= x <= 263) or (-2 <= z <= 6) or (46 <= z <= 53)
                if on_path:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:gravel" if (x + z) % 2 else "minecraft:andesite")
                else:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:grass_block")
                    if x in (248, 273) or z in (-26, zn - 2):
                        self.set_block(w, x, 64, z, "minecraft:azalea_leaves")
        # Fuente gótica sencilla (Fontaine de la Vierge) en Square Jean-XXIII (X=260, Z=20)
        fx, fz = 260, 20
        for dx in range(-4, 5):
            for dz in range(-4, 5):
                d2 = dx * dx + dz * dz
                if 10 <= d2 <= 18:
                    self.set_block(w, fx + dx, 64, fz + dz, "minecraft:smooth_sandstone_slab")
                elif d2 < 10:
                    self.set_block(w, fx + dx, 63, fz + dz, "minecraft:water")
        for y in range(64, 70):
            self.set_block(w, fx, y, fz, "minecraft:smooth_sandstone" if y < 68 else "minecraft:stone_brick_wall")
        self.set_block(w, fx, 70, fz, "minecraft:lantern")

    def build_wave4_crypte_archeologique(self) -> None:
        """Cripta Arqueológica subterránea 100 % visitable bajo X=-129..-92, Z=-14..18."""
        w = "Wave4_Cripta_Arqueologica"
        # Caja subterránea principal: X=-119..-92, Z=-12..16, suelo Y=56, techo Y=62..63
        cx0, cx1 = -119, -92
        cz0, cz1 = -12, 16
        for x in range(cx0, cx1 + 1):
            for z in range(cz0, cz1 + 1):
                is_wall = x in (cx0, cx1) or z in (cz0, cz1)
                self.set_block(w, x, 56, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:stone_bricks")
                for y in range(57, 63):
                    if is_wall:
                        self.set_block(w, x, y, z, "minecraft:stone_bricks")
                    else:
                        self.set_block(w, x, y, z, "minecraft:air")
                # Cubierta al ras del Parvis con lucernarios centrales de cristal
                is_skylight = (-114 <= x <= -98) and (-4 <= z <= 4) and ((x - cx0) % 4 != 0)
                self.set_block(w, x, 63, z, "minecraft:glass" if is_skylight else "minecraft:smooth_sandstone")

        # Columnata de bóveda y muros romanos expositivos internos
        for px in (-114, -106, -98):
            for pz in (-7, 9):
                for y in range(57, 63):
                    self.set_block(w, px, y, pz, "minecraft:smooth_sandstone")
                self.set_block(w, px, 60, pz + (1 if pz < 0 else -1), "minecraft:lantern")

        # Ruinas arqueológicas galorromanas iluminadas en la mitad norte (Z=-10..-3)
        for rx in range(-112, -96):
            h_ruin = 57 if (rx % 3 == 0) else 58
            for y in range(57, h_ruin + 1):
                self.set_block(w, rx, y, -5, "minecraft:mossy_stone_bricks" if rx % 2 else "minecraft:cracked_stone_bricks")
        for rz in range(-9, -4):
            self.set_block(w, -104, 57, rz, "minecraft:terracotta")
            self.set_block(w, -104, 58, rz, "minecraft:cracked_stone_bricks")
        # Barandilla de museo ante las ruinas
        for rx in range(-115, -94):
            self.set_block(w, rx, 57, -2, "minecraft:iron_bars")
        # Iluminación de suelo cálida en las ruinas
        for lx in (-110, -104, -98):
            self.set_block(w, lx, 56, -7, "minecraft:glowstone")

        # Escalinata descendente real desde el acceso oeste (X=-128 -> -119, Z=1..5)
        for step in range(8):
            sx = -127 + step
            floor_y = 63 - step  # de 63 bajando a 56
            for z in range(1, 6):
                is_rail = z in (1, 5)
                if is_rail:
                    self.set_block(w, sx, floor_y + 1, z, "minecraft:stone_brick_wall")
                    if step in (0, 7):
                        self.set_block(w, sx, floor_y + 2, z, "minecraft:lantern")
                else:
                    self.set_block(w, sx, floor_y, z, "minecraft:smooth_sandstone")
                    for cy in range(floor_y + 1, 64):
                        self.set_block(w, sx, cy, z, "minecraft:air")
                    # Despejar entrada del techo para escalera en X=-127..-120
                    self.set_block(w, sx, 63, z, "minecraft:air")
        # Paso franco en muro oeste de la Cripta (X=-119, Z=2..4)
        for y in range(57, 61):
            for z in range(2, 5):
                self.set_block(w, -119, y, z, "minecraft:air")

    def build_wave5_charlemagne(self) -> None:
        """Monumento ecuestre Charlemagne et ses leudes en (X=-35, Z=73)."""
        w = "Wave5_Monumento_Carlomagno"
        cx, cz = -35, 73
        # Parterre ajardinado y verja perimetral (Z=66..80)
        for dx in range(-8, 9):
            for dz in range(-7, 8):
                x, z = cx + dx, cz + dz
                on_border = abs(dx) == 8 or abs(dz) == 7
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if on_border else "minecraft:grass_block")
                if on_border:
                    self.set_block(w, x, 64, z, "minecraft:stone_brick_wall" if (abs(dx) + abs(dz)) % 4 == 0 else "minecraft:iron_bars")
                elif abs(dx) <= 3 and abs(dz) <= 2:
                    self.set_block(w, x, 64, z, "minecraft:stone_bricks")

        # Pedestal neoclásico escalonado (Y=65..69)
        for dx in range(-2, 3):
            for dz in range(-1, 2):
                for y in range(65, 69):
                    self.set_block(w, cx + dx, y, cz + dz, "minecraft:smooth_sandstone" if y < 68 else "minecraft:end_stone_bricks")
        for dx in range(-2, 3):
            self.set_block(w, cx + dx, 69, cz, "minecraft:weathered_copper")

        # Grupo ecuestre en bronce patinado (Carlomagno a caballo + 2 leudes escolta)
        # Cuerpo del caballo y cabeza mirando al Oeste/Parvis
        for dx in (-1, 0, 1):
            self.set_block(w, cx + dx, 70, cz, "minecraft:oxidized_copper")
            self.set_block(w, cx + dx, 71, cz, "minecraft:oxidized_copper")
        self.set_block(w, cx - 2, 72, cz, "minecraft:oxidized_copper")  # Cuello y cabeza caballo
        self.set_block(w, cx - 2, 73, cz, "minecraft:weathered_copper")
        # Jinete Carlomagno
        self.set_block(w, cx, 72, cz, "minecraft:oxidized_copper")
        self.set_block(w, cx, 73, cz, "minecraft:oxidized_copper")
        self.set_block(w, cx, 74, cz, "minecraft:gold_block")  # Corona imperial dorada
        # Escoltas Rolando y Oliveros flanqueando
        for sz in (-1, 1):
            self.set_block(w, cx + 1, 70, cz + sz, "minecraft:weathered_copper")
            self.set_block(w, cx + 1, 71, cz + sz, "minecraft:weathered_copper")

    def build_wave6_trees_and_lights(self) -> tuple[int, int]:
        """Coloca árboles reales (`paris_trees.json`) y farolas (`paris_lights.json`)."""
        w = "Wave6_Arboleda_y_Farolas"
        trees_data = json.loads((DATA_DIR / "paris_trees.json").read_text(encoding="utf-8")).get("results") or []
        lights_data = json.loads((DATA_DIR / "paris_lights.json").read_text(encoding="utf-8")).get("results") or []

        placed_trees: list[tuple[int, int]] = []
        for rec in trees_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            fx, fz = latlon_to_mc(gp["lat"], gp["lon"])
            tx, tz = int(round(fx)), int(round(fz))
            if not (-195 <= tx <= 272 and -54 <= tz <= 186):
                continue
            zn, zs = shore_north(tx), shore_south(tx)
            # Solo en tierra firme fuera del agua, puentes, Notre-Dame, acceso Cripta y Carlomagno
            if (zn - 2) <= tz <= (zs + 2):
                continue
            if in_notre_dame_reserve(tx, tz, margin=4.0):
                continue
            if -132 <= tx <= -88 and -20 <= tz <= 20:
                continue
            if -46 <= tx <= -24 and 62 <= tz <= 84:
                continue
            if on_bridge_footprint(tx, tz):
                continue
            if any(math.hypot(tx - ox, tz - oz) < 10.0 for ox, oz in placed_trees):
                continue

            placed_trees.append((tx, tz))
            hm = float(rec.get("hauteurenm") or 10.0)
            top_y = max(70, min(77, int(round(64 + hm * 0.75))))
            leaf_blk = "minecraft:birch_leaves" if "Tilleul" in str(rec.get("libellefrancais") or "") else "minecraft:oak_leaves"
            # Tronco despejado y caminable por debajo
            self.set_block(w, tx, Y_PARVIS_TOP, tz, "minecraft:grass_block")
            for y in range(64, top_y - 2):
                self.set_block(w, tx, y, tz, "minecraft:oak_log")
            # Copa esférica elegante
            cy = top_y - 1
            for dx in range(-3, 4):
                for dz in range(-3, 4):
                    for dy in range(-2, 3):
                        if dx * dx + dz * dz + (dy * 1.3) ** 2 <= 9.5:
                            if not (dx == 0 and dz == 0 and dy < 1):
                                self.set_block(w, tx + dx, cy + dy, tz + dz, leaf_blk)

        placed_lights: list[tuple[int, int]] = []
        for rec in lights_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            fx, fz = latlon_to_mc(gp["lat"], gp["lon"])
            lx, lz = int(round(fx)), int(round(fz))
            if not (-195 <= lx <= 272 and -55 <= lz <= 186):
                continue
            zn, zs = shore_north(lx), shore_south(lx)
            if (zn - 1) <= lz <= (zs + 1):
                continue
            if in_notre_dame_reserve(lx, lz, margin=3.0):
                continue
            if -130 <= lx <= -118 and 0 <= lz <= 7:
                continue
            if on_bridge_footprint(lx, lz):
                continue
            if any(math.hypot(lx - ox, lz - oz) < 15.0 for ox, oz in placed_lights):
                continue
            if any(math.hypot(lx - tx, lz - tz) < 4.0 for tx, tz in placed_trees):
                continue

            placed_lights.append((lx, lz))
            self.set_block(w, lx, 64, lz, "minecraft:deepslate_brick_wall")
            self.set_block(w, lx, 65, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 66, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 67, lz, "minecraft:sea_lantern")
            self.set_block(w, lx, 68, lz, "minecraft:deepslate_brick_wall")

        return len(placed_trees), len(placed_lights)

    def _is_walkable_at(self, x: int, feet_y: int, z: int) -> bool:
        ground = self.get_block(x, feet_y - 1, z)
        head1 = self.get_block(x, feet_y, z)
        head2 = self.get_block(x, feet_y + 1, z)
        if ground in NON_SOLID_BLOCKS:
            return False
        if head1 not in {"minecraft:air"} or head2 not in {"minecraft:air"}:
            return False
        return True

    def verify_bfs_3d(self) -> tuple[bool, dict[str, Any]]:
        """BFS peatonal real 3D (pasos horizontales y subidas/bajadas de +/-1 bloque) desde Point Zéro."""
        start = (0, 64, 0)
        targets = {
            "Portales_Notre_Dame": (34, 64, 0),
            "Monumento_Carlomagno": (-35, 64, 64),
            "Cripta_Subterranea": (-110, 57, 4),
            "Centro_Pont_au_Double": (21, 66, 136),
            "Rive_Gauche_Sur": (21, 64, 178),
            "Centro_Petit_Pont": (-168, 66, 100),
            "Muelle_Bajo_Sena": (68, 55, 119),
            "Muelle_Bajo_Oeste": (-100, 55, 96),
            "Paseo_Hotel_Dieu": (-40, 64, -50),
        }

        # Asegurar exactitud de cota de pie del destino si hay losa/escalón ±1
        resolved_targets: dict[str, tuple[int, int, int]] = {}
        for name, (tx, ty_guess, tz) in targets.items():
            chosen = None
            for dy in (0, -1, 1, -2, 2):
                if self._is_walkable_at(tx, ty_guess + dy, tz):
                    chosen = (tx, ty_guess + dy, tz)
                    break
            resolved_targets[name] = chosen or (tx, ty_guess, tz)

        visited: set[tuple[int, int, int]] = {start}
        q = deque([(start, 0)])
        found: dict[str, int] = {}
        target_lookup = {pos: name for name, pos in resolved_targets.items()}

        while q and len(found) < len(resolved_targets):
            (x, y, z), dist = q.popleft()
            if (x, y, z) in target_lookup and target_lookup[(x, y, z)] not in found:
                found[target_lookup[(x, y, z)]] = dist
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = x + dx, z + dz
                if not (DX_MIN <= nx <= DX_MAX and DZ_MIN <= nz <= DZ_MAX):
                    continue
                for ny in (y, y - 1, y + 1):
                    if not (50 <= ny <= 72):
                        continue
                    nxt = (nx, ny, nz)
                    if nxt in visited:
                        continue
                    if self._is_walkable_at(nx, ny, nz):
                        visited.add(nxt)
                        q.append((nxt, dist + 1))

        report = {}
        all_ok = True
        for name, pos in resolved_targets.items():
            ok = name in found
            if not ok:
                all_ok = False
            report[name] = {"pos": list(pos), "reachable": ok, "steps": found.get(name)}
        return all_ok, {"visited_nodes": len(visited), "targets": report}

    def generate_preview_png(self, bfs_report: dict[str, Any], counts: dict[str, int]) -> Path:
        W, H = 2200, 1450
        img = Image.new("RGB", (W, H), (14, 18, 25))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 28)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 18)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 15)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        # Planta superior vista cenital (X in [-205..280], Z in [-60..195])
        span_x = DX_MAX - DX_MIN + 1
        span_z = DZ_MAX - DZ_MIN + 1
        top_grid = np.zeros((span_z, span_x, 3), dtype=np.uint8)
        top_grid[:, :] = (88, 134, 66)  # Hierba superplano base

        top_y_map: dict[tuple[int, int], tuple[int, str]] = {}
        for (x, y, z), blk in self.current.items():
            if not (DX_MIN <= x <= DX_MAX and DZ_MIN <= z <= DZ_MAX):
                continue
            if blk == "minecraft:air":
                continue
            prev = top_y_map.get((x, z))
            if prev is None or y > prev[0]:
                top_y_map[(x, z)] = (y, blk)

        for (x, z), (_, blk) in top_y_map.items():
            rgb = BLOCK_RGB.get(blk, (180, 180, 180))
            top_grid[z - DZ_MIN, x - DX_MIN] = rgb

        scale_top = 4
        top_im = Image.fromarray(top_grid, mode="RGB").resize((span_x * scale_top, span_z * scale_top), Image.Resampling.NEAREST)
        img.paste(top_im, (40, 88))
        draw.rectangle([38, 86, 40 + top_im.width + 2, 88 + top_im.height + 2], outline=(90, 175, 220), width=2)

        # Marcadores de destinos BFS en la planta
        for name, info in bfs_report["targets"].items():
            tx, _, tz = info["pos"]
            px = 40 + (tx - DX_MIN) * scale_top
            py = 88 + (tz - DZ_MIN) * scale_top
            col = (80, 245, 135) if info["reachable"] else (255, 70, 70)
            draw.ellipse([px - 6, py - 6, px + 6, py + 6], fill=col, outline=(10, 14, 20), width=2)
            draw.text((px + 9, py - 8), f"{name} ({info['steps']}b)", fill=col, font=f_sm)

        # Corte transversal Norte->Sur en X=21 (Pont au Double sobre el Sena y Parvis)
        sec_z0, sec_z1 = -55, 185
        sec_y0, sec_y1 = 44, 78
        sz_n = sec_z1 - sec_z0 + 1
        sy_n = sec_y1 - sec_y0 + 1
        sec_grid = np.zeros((sy_n, sz_n, 3), dtype=np.uint8)
        sec_grid[:, :] = (24, 34, 52)
        for z in range(sec_z0, sec_z1 + 1):
            for y in range(sec_y0, sec_y1 + 1):
                blk = self.get_block(21, y, z)
                if blk != "minecraft:air":
                    sec_grid[sec_y1 - y, z - sec_z0] = BLOCK_RGB.get(blk, (150, 150, 150))

        sec_im = Image.fromarray(sec_grid, mode="RGB").resize((sz_n * 5, sy_n * 7), Image.Resampling.NEAREST)
        sx_off, sy_off = 40, 1135
        img.paste(sec_im, (sx_off, sy_off))
        draw.rectangle([sx_off - 2, sy_off - 2, sx_off + sec_im.width + 2, sy_off + sec_im.height + 2], outline=(245, 196, 85), width=2)

        draw.text((40, 18), "PARIS MONUMENTAL (1.5:1) — FASE 1 PREVIEW: PARVIS, SENA, PUENTES, CRIPTA Y CARLOMAGNO", fill=(248, 232, 182), font=f_hdr)
        draw.text(
            (40, 56),
            f"Vóxeles totales: {counts['total_voxels']:,} | Árboles reales: {counts['trees']} | Farolas reales: {counts['lights']} | BFS 3D: {sum(1 for t in bfs_report['targets'].values() if t['reachable'])}/{len(bfs_report['targets'])} destinos ({bfs_report['visited_nodes']:,} nodos)",
            fill=(135, 220, 250),
            font=f_sub,
        )
        draw.text((40, 1110), "Corte Transversal en X=21 (Parvis -> Muelle Bajo Y=54 -> Sena Y=46..52 -> Pont au Double -> Rive Gauche)", fill=(245, 210, 120), font=f_sm)

        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH

    def build_all(self) -> dict[str, int]:
        self.build_wave1_seine_and_quais()
        self.build_wave2_bridges()
        self.build_wave3_parvis_and_square()
        self.build_wave4_crypte_archeologique()
        self.build_wave5_charlemagne()
        n_trees, n_lights = self.build_wave6_trees_and_lights()
        return {
            "total_voxels": len(self.current),
            "trees": n_trees,
            "lights": n_lights,
        }


def inject_live(builder: WorldBuilder, batch_size: int = 8000, wave_delay: float = 0.35) -> int:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2000"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    ordered_waves = [
        "Wave1_Sena_y_Muelles",
        "Wave2_Puentes_Reales",
        "Wave3_Parvis_Trazas_y_Square",
        "Wave4_Cripta_Arqueologica",
        "Wave5_Monumento_Carlomagno",
        "Wave6_Arboleda_y_Farolas",
    ]
    total_sent = 0
    for wname in ordered_waves:
        wmap = builder.waves.get(wname, {})
        # Colocamos primero bloques sólidos/excavación y luego agua/detalles para evitar derrames
        items = sorted(wmap.items(), key=lambda kv: (kv[1] in ("minecraft:water", "minecraft:lantern"), kv[0][1], kv[0][0], kv[0][2]))
        payload_list = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
        sent_w = 0
        for i in range(0, len(payload_list), batch_size):
            chunk = payload_list[i : i + batch_size]
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": chunk}, timeout=45.0)
            sent_w += len(chunk)
        total_sent += sent_w
        print(f"  [LIVE] {wname}: {sent_w:,} bloques enviados", flush=True)
        if wave_delay > 0:
            time.sleep(wave_delay)

    # Carteles informativos discretos (Oleada 7)
    signs = [
        (-2, 64, -5, "south", ["POINT ZERO", "Routes de France", "(0, 64, 0)", "Paris 1.5:1"]),
        (-128, 64, 1, "west", ["CRYPTE", "ARCHEOLOGIQUE", "Parvis Notre-Dame", "Bajar ->"]),
        (-35, 65, 65, "north", ["CHARLEMAGNE", "et ses leudes", "Monumento", "Parvis Sur"]),
        (21, 64, 105, "north", ["PONT AU DOUBLE", "La Seine", "Bras de la Monnaie", "-> Rive Gauche"]),
    ]
    for sx, sy, sz, facing, lines in signs:
        mc_bridge.request_json("/mcp/sign", {"x": sx, "y": sy, "z": sz, "facing": facing, "lines": lines})

    mc_bridge.request_json("/mcp/command", {"command": "save-all"})
    print(f"=== FASE 1 COMPLETADA EN VIVO: {total_sent:,} bloques + save-all OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 1: Parvis, Sena, Puentes, Cripta y Carlomagno.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida bloques, ejecuta BFS 3D y genera phase1_preview.png.")
    grp.add_argument("--live", action="store_true", help="Inyecta la Fase 1 por oleadas en Minecraft 26.3.")
    parser.add_argument("--batch-size", type=int, default=16384, help="Tamaño de lote para /mcp/set_blocks (max 32768).")
    parser.add_argument("--wave-delay", type=float, default=0.35, help="Pausa entre oleadas en modo --live.")
    args = parser.parse_args()

    builder = WorldBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)

    print("=" * 80)
    print(f"FASE 1 OFFLINE VALIDADA | Vóxeles: {counts['total_voxels']:,} | Árboles: {counts['trees']} | Farolas: {counts['lights']}")
    print(f"Preview generado: {preview}")
    for name, info in bfs["targets"].items():
        print(f"  BFS {name:22s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)

    if not all_ok:
        raise RuntimeError("Fallo de conectividad peatonal BFS 3D en uno o más destinos de la Fase 1.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return

    inject_live(builder, batch_size=args.batch_size, wave_delay=args.wave_delay)


if __name__ == "__main__":
    main()
