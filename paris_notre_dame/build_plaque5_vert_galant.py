#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase B Placa #5:
  «Square du Vert-Galant» (Punta occidental de la Île de la Cité & Terre-plein d'Henri IV)

Incluye:
  1. Wave1_Square_Vert_Galant_Jardin (Y=55..69):
     - Paseo perimetral en piedra sobre la proa triangular del Sena (contorno real de AnvilWorld).
     - Gran parterre elíptico central 1884 rodeado de avenida de grava con bordillos, 6 bancos Davioud y 6 farolas Oudry.
     - El célebre sauce llorón («Saule pleureur») en la punta oeste (-1198, -227) mirando al Louvre, más 4 árboles nobles.
     - Muro de contención oeste del Terre-plein con arcos ciegos moldeados, estela y placa templaria
       «18 MARS 1314 · JACQUES DE MOLAY».
  2. Wave2_Escalier_Terre_Plein_y_Henri_IV (X=-1080..-1032, Y=55..80):
     - Escalinata doble monumental de bajada Terre-plein (Y=63) -> Jardín (Y=55) con balaustrada limpia.
     - Refinamiento escultórico del monumento ecuestre de Enrique IV en bronce oxidado (-1041, -210).
     - Renovación de Pelle Starck «SQUARE DU VERT-GALANT» (-1118, 56, -214) + garantía de Gaspard Delorme.

Validación estricta `--dry-run`:
  - BFS peatonal continuo: Terre-plein Henri IV (Y=64) -> Escalinata -> Memorial Templario -> Pelle Starck -> Mirador del Saule pleureur.
  - Simulación `OverlayWorld` + `audit_single_text_display_3d` -> 0 defectos 3D.
  - Alzados + vista 3D isométrica PNG.

Uso:
  python paris_notre_dame/build_plaque5_vert_galant.py --dry-run
  python paris_notre_dame/build_plaque5_vert_galant.py --live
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
CHRONICLE_FILE = PARIS_DIR / "chronicles" / "placas_historia.json"
ELEVATIONS_PNG = PARIS_DIR / "plaque5_vert_galant_elevations.png"
ISO_3D_PNG = PARIS_DIR / "plaque5_vert_galant_iso_3d.png"

sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import audit_quartier as aq  # noqa: E402
import mc_bridge  # noqa: E402
from build_chatelet_hero_upgrade import BLOCK_RGB as _HERO_RGB, NON_SOLID_SET, VALID_BASE_BLOCKS, base_block_id  # noqa: E402
from build_history_plaque_scenes import STARCK_BG, _snbt_str, add_pelle_blocks, build_pelle_starck_nbt  # noqa: E402
from fix_paris_street_signs import OverlayWorld  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HENRI_X, HENRI_Z = -1041, -210

VALID_BLOCKS = VALID_BASE_BLOCKS | {
    "minecraft:dirt",
    "minecraft:grass_block",
    "minecraft:chiseled_stone_bricks",
    "minecraft:dark_prismarine",
    "minecraft:moss_block",
    "minecraft:azalea",
    "minecraft:flowering_azalea",
    "minecraft:azalea_leaves",
    "minecraft:flowering_azalea_leaves",
    "minecraft:oak_log",
    "minecraft:oak_wood",
    "minecraft:oak_leaves",
    "minecraft:vine",
    "minecraft:poppy",
    "minecraft:dandelion",
    "minecraft:cornflower",
    "minecraft:peony",
    "minecraft:rose_bush",
    "minecraft:dark_oak_stairs",
    "minecraft:warped_trapdoor",
    "minecraft:spruce_trapdoor",
    "minecraft:smooth_sandstone_stairs",
    "minecraft:smooth_sandstone_slab",
    "minecraft:sandstone_stairs",
    "minecraft:polished_deepslate",
    "minecraft:gray_concrete",
    "minecraft:waxed_oxidized_cut_copper_stairs",
    "minecraft:waxed_oxidized_cut_copper_slab",
    "minecraft:weathered_copper",
    "minecraft:gold_block",
    "minecraft:sea_lantern",
    "minecraft:lantern",
}

BLOCK_RGB = {
    **_HERO_RGB,
    "minecraft:moss_block": (76, 128, 56),
    "minecraft:azalea": (64, 134, 62),
    "minecraft:flowering_azalea": (146, 98, 138),
    "minecraft:azalea_leaves": (66, 134, 60),
    "minecraft:flowering_azalea_leaves": (152, 102, 146),
    "minecraft:oak_log": (108, 82, 52),
    "minecraft:oak_wood": (108, 82, 52),
    "minecraft:oak_leaves": (62, 122, 48),
    "minecraft:vine": (54, 114, 48),
    "minecraft:poppy": (212, 56, 56),
    "minecraft:dandelion": (236, 208, 64),
    "minecraft:cornflower": (78, 122, 224),
    "minecraft:peony": (222, 132, 186),
    "minecraft:rose_bush": (196, 52, 68),
    "minecraft:dark_oak_stairs": (74, 48, 30),
    "minecraft:warped_trapdoor": (48, 126, 118),
    "minecraft:smooth_sandstone_stairs": (222, 206, 158),
    "minecraft:smooth_sandstone_slab": (222, 206, 158),
    "minecraft:sandstone_stairs": (212, 194, 146),
    "minecraft:polished_deepslate": (68, 72, 82),
    "minecraft:gray_concrete": (90, 95, 104),
    "minecraft:waxed_oxidized_cut_copper_stairs": (82, 156, 132),
    "minecraft:waxed_oxidized_cut_copper_slab": (82, 156, 132),
    "minecraft:weathered_copper": (108, 154, 116),
    "minecraft:gold_block": (238, 196, 62),
    "minecraft:sea_lantern": (210, 242, 238),
    "minecraft:lantern": (255, 205, 110),
}


class Plaque5VertGalantBuilder:
    def __init__(self, world: aq.AnvilWorld) -> None:
        self.world = world
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.display_entities: list[dict[str, Any]] = []
        self.prow_cells = self._scan_prow_cells()

    def _scan_prow_cells(self) -> set[tuple[int, int]]:
        cells: set[tuple[int, int]] = set()
        for x in range(-1208, -1078):
            for z in range(-246, -180):
                b55 = self.world.get_block(x, 55, z)
                b54 = self.world.get_block(x, 54, z)
                if b55 not in {"minecraft:air", "minecraft:water"} or b54 not in {"minecraft:air", "minecraft:water"}:
                    cells.add((x, z))
        return cells

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        base = base_block_id(block)
        if base not in VALID_BLOCKS and block != "minecraft:air":
            raise ValueError(f"Bloque inválido: {block}")
        pos = (int(x), int(y), int(z))
        for wn, wmap in self.waves.items():
            if wn != wave and pos in wmap:
                del wmap[pos]
        self.waves.setdefault(wave, {})[pos] = block
        self.voxels[pos] = block

    def get_sim_block(self, x: int, y: int, z: int) -> str:
        blk = self.voxels.get((x, y, z))
        if blk is not None:
            return base_block_id(blk)
        return self.world.get_block(x, y, z)

    def _add_davioud_bench(self, wave: str, x0: int, y: int, z: int, facing: str) -> None:
        for dx in range(3):
            self.set_block(wave, x0 + dx, y, z, f"minecraft:dark_oak_stairs[facing={facing}]")
        self.set_block(wave, x0 - 1, y, z, "minecraft:warped_trapdoor[facing=west,open=true]")
        self.set_block(wave, x0 + 3, y, z, "minecraft:warped_trapdoor[facing=east,open=true]")

    def _add_oudry_lamp(self, wave: str, x: int, y: int, z: int) -> None:
        self.set_block(wave, x, y, z, "minecraft:polished_deepslate")
        self.set_block(wave, x, y + 1, z, "minecraft:deepslate_brick_wall")
        self.set_block(wave, x, y + 2, z, "minecraft:iron_bars")
        self.set_block(wave, x, y + 3, z, "minecraft:iron_bars")
        self.set_block(wave, x, y + 4, z, "minecraft:sea_lantern")
        self.set_block(wave, x, y + 5, z, "minecraft:stone_brick_slab[type=bottom]")

    def _add_park_tree(self, wave: str, tx: int, tz: int, height: int = 6, flowering: bool = False) -> None:
        self.set_block(wave, tx, 55, tz, "minecraft:dirt")
        for y in range(56, 56 + height):
            self.set_block(wave, tx, y, tz, "minecraft:oak_wood")
        top_y = 56 + height - 1
        leaf_main = "minecraft:flowering_azalea_leaves[persistent=true]" if flowering else "minecraft:oak_leaves[persistent=true]"
        leaf_alt = "minecraft:azalea_leaves[persistent=true]"
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                for dy in range(-1, 4):
                    d2 = dx * dx + dz * dz + (dy * 1.35) ** 2
                    if d2 <= 9.5:
                        yy = top_y + dy
                        if yy <= 58 and (dx != 0 or dz != 0):
                            continue  # Mantener gálibo peatonal libre bajo la copa
                        if dx == 0 and dz == 0 and dy <= 0:
                            continue
                        self.set_block(wave, tx + dx, yy, tz + dz, leaf_main if (dx + dy + dz) % 3 == 0 else leaf_alt)

    def _build_weeping_willow_prow(self, wave: str, tx: int = -1196, tz: int = -227) -> None:
        """El famoso Saule pleureur en la proa exacta del Square du Vert-Galant mirando al Louvre."""
        self.set_block(wave, tx, 55, tz, "minecraft:dirt")
        # Tronco ligeramente inclinado hacia el Oeste (-X) sobre la confluencia
        trunk_pts = [
            (tx, 56, tz), (tx, 57, tz), (tx, 58, tz),
            (tx - 1, 59, tz), (tx - 1, 60, tz), (tx - 1, 61, tz), (tx - 2, 62, tz),
        ]
        for bx, by, bz in trunk_pts:
            self.set_block(wave, bx, by, bz, "minecraft:oak_wood")
        # Ramas principales
        for bdx, bdz in ((-1, -1), (-1, 1), (1, 0), (0, -2), (0, 2)):
            self.set_block(wave, tx - 1 + bdx, 62, tz + bdz, "minecraft:oak_wood")

        # Copa ancha en cúpula + cortinas lloronas cayendo hasta Y=58..59 en los bordes
        cx, cy, cz = tx - 1, 64, tz
        for dx in range(-5, 6):
            for dz in range(-5, 6):
                r2 = dx * dx + dz * dz
                if r2 > 26:
                    continue
                for dy in range(-2, 4):
                    if r2 + (dy * 1.5) ** 2 <= 25:
                        blk = "minecraft:oak_leaves[persistent=true]" if (dx + dy + dz) % 3 else "minecraft:azalea_leaves[persistent=true]"
                        self.set_block(wave, cx + dx, cy + dy, cz + dz, blk)
                # Cortinas colgantes en la periferia del sauce llorón
                if 13 <= r2 <= 25 and (abs(dx) + abs(dz)) % 2 == 0:
                    drop = 2 + ((abs(dx * 3 + dz * 5)) % 3)
                    for d_y in range(1, drop + 1):
                        yy = (cy - 2) - d_y
                        if yy >= 58:
                            self.set_block(wave, cx + dx, yy, cz + dz, "minecraft:oak_leaves[persistent=true]")

    def build_wave1_square_vert_galant_jardin(self) -> None:
        w = "Wave1_Square_Vert_Galant_Jardin"

        # 1. Limpiar árboles viejos y mobiliario previo en la proa (-1208..-1079, Y=56..67)
        for (x, z) in self.prow_cells:
            for y in range(56, 68):
                b = self.world.get_block(x, y, z)
                if b not in {"minecraft:air", "minecraft:cave_air", "minecraft:light"}:
                    self.set_block(w, x, y, z, "minecraft:air")

        # 2. Clasificar borde del paseo de piedra (2 bloques de ancho) y trazado elíptico del jardín
        shore_outer: set[tuple[int, int]] = set()
        shore_inner: set[tuple[int, int]] = set()
        for (x, z) in self.prow_cells:
            if any((x + dx, z + dz) not in self.prow_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                shore_outer.add((x, z))
        for (x, z) in self.prow_cells:
            if (x, z) not in shore_outer and any((x + dx, z + dz) in shore_outer for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                shore_inner.add((x, z))

        # Eje central desde la escalera (-1082, -230) hacia el centro (-1125, -217) y la proa (-1198, -226)
        def centerline_z(x: float) -> float:
            if x >= -1125:
                t = (-1082 - x) / float(-1082 - (-1125))
                return -229.0 + t * (-217.5 - (-229.0))
            t = (-1125 - x) / float(-1125 - (-1202))
            return -217.5 + t * (-226.5 - (-217.5))

        for (x, z) in self.prow_cells:
            if (x, z) in shore_outer:
                for y in range(52, 55):
                    self.set_block(w, x, y, z, "minecraft:stone_bricks")
                self.set_block(w, x, 55, z, "minecraft:smooth_sandstone")
                # Barandilla histórica ligera mirando al agua (dejando huecos de mirador en punta oeste)
                if (x + z) % 7 == 0:
                    self.set_block(w, x, 56, z, "minecraft:deepslate_brick_wall")
                else:
                    self.set_block(w, x, 56, z, "minecraft:iron_bars")
                continue
            if (x, z) in shore_inner:
                self.set_block(w, x, 55, z, "minecraft:smooth_sandstone" if (x + z) % 2 == 0 else "minecraft:polished_andesite")
                continue

            cz = centerline_z(x)
            dist_c = abs(z - cz)
            # Gran parterre elíptico central (X=-1154..-1104, alrededor de Z=-217)
            e_val = ((x + 1129.0) / 24.0) ** 2 + ((z + 216.5) / 8.5) ** 2
            in_parterre = e_val <= 1.0
            in_parterre_path = 1.0 < e_val <= 1.55

            # Eje paseo principal + camino hacia Pelle Starck (-1118, -214) + Memorial Templario (-1080, -216)
            on_stairs_plaza = (-1088 <= x <= -1079 and -234 <= z <= -202)
            on_templar_walk = (-1088 <= x <= -1079 and -224 <= z <= -210)
            on_prow_belvedere = x <= -1190
            on_gravel_walk = (dist_c <= 2.4) or in_parterre_path or on_stairs_plaza or on_templar_walk or on_prow_belvedere

            if in_parterre:
                # Dejar pasillo alrededor de la Pelle Starck (-1118, -214) y Gaspard Delorme (-1115.5, -216.5)
                if math.hypot(x + 1117.0, z + 215.0) <= 3.8:
                    self.set_block(w, x, 55, z, "minecraft:gravel" if (x + z) % 2 else "minecraft:smooth_sandstone")
                elif e_val >= 0.86:
                    self.set_block(w, x, 55, z, "minecraft:smooth_sandstone")
                    if (x + z) % 3 != 0:
                        self.set_block(w, x, 56, z, "minecraft:iron_bars")
                else:
                    self.set_block(w, x, 55, z, "minecraft:moss_block" if (x + z) % 4 == 0 else "minecraft:grass_block")
                    h_code = (abs(x * 13 + z * 7)) % 17
                    if h_code == 0:
                        self.set_block(w, x, 56, z, "minecraft:flowering_azalea")
                    elif h_code == 3:
                        self.set_block(w, x, 56, z, "minecraft:azalea")
                    elif h_code in (5, 9):
                        self.set_block(w, x, 56, z, ("minecraft:poppy", "minecraft:cornflower", "minecraft:dandelion")[h_code % 3])
                    elif h_code == 12:
                        self.set_block(w, x, 56, z, "minecraft:peony" if (x % 2 == 0) else "minecraft:rose_bush")
            elif on_gravel_walk:
                if abs(dist_c - 2.4) < 0.7 and not on_stairs_plaza and not on_prow_belvedere:
                    self.set_block(w, x, 55, z, "minecraft:smooth_sandstone")
                elif on_prow_belvedere:
                    self.set_block(w, x, 55, z, "minecraft:polished_andesite" if (x + z) % 3 == 0 else "minecraft:smooth_sandstone")
                else:
                    self.set_block(w, x, 55, z, "minecraft:gravel" if (x + z) % 3 else "minecraft:polished_andesite")
            else:
                self.set_block(w, x, 55, z, "minecraft:grass_block")
                if (abs(x * 11 + z * 5)) % 21 == 0:
                    self.set_block(w, x, 56, z, ("minecraft:poppy", "minecraft:dandelion", "minecraft:cornflower")[(x + z) % 3])

        # 3. Arbolado histórico: Saule pleureur en la punta oeste + 4 árboles ornamentales
        self._build_weeping_willow_prow(w, -1196, -227)
        self._add_park_tree(w, -1098, -231, height=6, flowering=False)
        self._add_park_tree(w, -1100, -203, height=6, flowering=True)
        self._add_park_tree(w, -1138, -229, height=5, flowering=True)
        self._add_park_tree(w, -1138, -208, height=5, flowering=False)

        # 4. Seis bancos Davioud y seis farolas Oudry a lo largo del jardín
        benches = [
            (-1182, 56, -226, "south"),
            (-1164, 56, -224, "south"),
            (-1142, 56, -221, "south"),
            (-1120, 56, -210, "north"),
            (-1096, 56, -224, "south"),
            (-1096, 56, -208, "north"),
        ]
        for bx, by, bz, facing in benches:
            self._add_davioud_bench(w, bx, by, bz, facing)

        lamps = [
            (-1192, 56, -224),
            (-1168, 56, -219),
            (-1145, 56, -216),
            (-1118, 56, -221),
            (-1090, 56, -225),
            (-1090, 56, -206),
        ]
        for lx, ly, lz in lamps:
            self._add_oudry_lamp(w, lx, ly, lz)

    def build_wave2_escalier_terre_plein_y_henri_iv(self) -> None:
        w = "Wave2_Escalier_Terre_Plein_y_Henri_IV"

        # 1. Muro de contención oeste bajo el Terre-plein (X=-1079..-1076, Z=-226..-209) entre las dos escalinatas
        for z in range(-226, -208):
            is_arch_center = z in (-222, -217, -212)
            for y in range(55, 64):
                if y == 63:
                    self.set_block(w, -1077, y, z, "minecraft:smooth_sandstone")
                    self.set_block(w, -1077, 64, z, "minecraft:sandstone_wall" if z % 2 else "minecraft:smooth_sandstone")
                elif is_arch_center and 57 <= y <= 60:
                    self.set_block(w, -1077, y, z, "minecraft:chiseled_sandstone" if y == 60 else "minecraft:cut_sandstone")
                else:
                    self.set_block(w, -1077, y, z, "minecraft:smooth_sandstone" if y == 62 else "minecraft:stone_bricks")

            # Estela Templaria de Jacques de Molay (18 de marzo de 1314) de 3 bloques de ancho (-218..-216)
            if z in (-218, -217, -216):
                self.set_block(w, -1079, 55, z, "minecraft:polished_andesite")
                self.set_block(w, -1078, 56, z, "minecraft:chiseled_stone_bricks")
                self.set_block(w, -1078, 57, z, "minecraft:stone_bricks" if z != -217 else "minecraft:chiseled_sandstone")
                self.set_block(w, -1078, 58, z, "minecraft:cut_sandstone" if z != -217 else "minecraft:smooth_sandstone")
                self.set_block(w, -1078, 59, z, "minecraft:smooth_sandstone_slab[type=bottom]" if z != -217 else "minecraft:smooth_sandstone")

        # 2. Refinar las dos escalinatas de bajada del Terre-plein (Z=-232..-227 y Z=-208..-203)
        for z_band in ((-232, -227), (-208, -203)):
            for step in range(9):
                sx = -1070 - step
                step_top_y = 63 - step
                for z in range(z_band[0], z_band[1] + 1):
                    on_rail = z in z_band
                    for y in range(55, step_top_y + 1):
                        if y == step_top_y and not on_rail:
                            self.set_block(w, sx, y, z, "minecraft:smooth_sandstone_stairs[facing=east]" if step > 0 else "minecraft:smooth_sandstone")
                        else:
                            self.set_block(w, sx, y, z, "minecraft:smooth_sandstone" if y == step_top_y else "minecraft:cut_sandstone")
                    if on_rail:
                        self.set_block(w, sx, step_top_y + 1, z, "minecraft:sandstone_wall")
                    for y in range(step_top_y + (2 if on_rail else 1), 67):
                        self.set_block(w, sx, y, z, "minecraft:air")

        # 3. Refinamiento escultórico del monumento ecuestre de Henri IV (-1041, 64..79, -210)
        hx, hz = HENRI_X, HENRI_Z
        # Limpiar volumen de la estatua para rehacerla esculpida limpiamente (sin tocar poste STATUE D'HENRI IV en -1032, -210)
        for dx in range(-6, 7):
            for dz in range(-5, 6):
                for y in range(64, 80):
                    self.set_block(w, hx + dx, y, hz + dz, "minecraft:air")

        for dx in range(-5, 6):
            for dz in range(-4, 5):
                is_fence = abs(dx) == 5 or abs(dz) == 4
                if is_fence:
                    if abs(dx) == 5 and abs(dz) == 4:
                        # Farolillos bajos en las 4 esquinas de la verja
                        self.set_block(w, hx + dx, 64, hz + dz, "minecraft:polished_deepslate")
                        self.set_block(w, hx + dx, 65, hz + dz, "minecraft:deepslate_brick_wall")
                        self.set_block(w, hx + dx, 66, hz + dz, "minecraft:lantern")
                    elif (dx + dz) % 2 == 0:
                        self.set_block(w, hx + dx, 64, hz + dz, "minecraft:deepslate_brick_wall")
                    else:
                        self.set_block(w, hx + dx, 64, hz + dz, "minecraft:iron_bars")
                else:
                    self.set_block(w, hx + dx, 64, hz + dz, "minecraft:polished_andesite" if (dx + dz) % 2 else "minecraft:smooth_sandstone")

        # Pedestal neoclásico de Lemot (1818) con bajorrelieves de bronce
        for dx in range(-3, 4):
            for dz in range(-2, 3):
                for y in range(65, 70):
                    if y == 65:
                        self.set_block(w, hx + dx, y, hz + dz, "minecraft:smooth_quartz")
                    elif y == 67 and (abs(dx) == 3 or abs(dz) == 2):
                        self.set_block(w, hx + dx, y, hz + dz, "minecraft:oxidized_copper" if (dx + dz) % 2 == 0 else "minecraft:weathered_copper")
                    elif y == 69:
                        self.set_block(w, hx + dx, y, hz + dz, "minecraft:smooth_quartz")
                    else:
                        self.set_block(w, hx + dx, y, hz + dz, "minecraft:cut_sandstone")

        # Caballo en bronce oxidado mirando al Oeste (-X, hacia Square du Vert-Galant y Louvre)
        for dx, dz, dy0, dy1 in [
            (-2, -1, 70, 71), (-2, 1, 70, 71),
            (2, -1, 70, 71), (2, 1, 70, 71),
        ]:
            for y in range(dy0, dy1 + 1):
                self.set_block(w, hx + dx, y, hz + dz, "minecraft:oxidized_copper")
        # Casco delantero levantado al paso real
        self.set_block(w, hx - 3, 71, hz - 1, "minecraft:waxed_oxidized_cut_copper_slab[type=bottom]")

        # Grupa y torso del caballo
        for dx in range(-2, 3):
            for dz in (-1, 0, 1):
                for dy in (72, 73):
                    if abs(dz) == 1 and dx in (-2, 2) and dy == 72:
                        self.set_block(w, hx + dx, dy, hz + dz, "minecraft:waxed_oxidized_cut_copper_stairs[facing=west,half=top]" if dx < 0 else "minecraft:waxed_oxidized_cut_copper_stairs[facing=east,half=top]")
                    else:
                        self.set_block(w, hx + dx, dy, hz + dz, "minecraft:oxidized_copper" if (dx + dy) % 2 == 0 else "minecraft:weathered_copper")
        # Cola del caballo (+X)
        self.set_block(w, hx + 3, 72, hz, "minecraft:waxed_oxidized_cut_copper_stairs[facing=west,half=top]")
        self.set_block(w, hx + 3, 71, hz, "minecraft:oxidized_copper")
        # Cuello y cabeza real (-X)
        self.set_block(w, hx - 3, 74, hz, "minecraft:oxidized_copper")
        self.set_block(w, hx - 3, 75, hz, "minecraft:oxidized_copper")
        self.set_block(w, hx - 4, 75, hz, "minecraft:waxed_oxidized_cut_copper_stairs[facing=east,half=top]")
        self.set_block(w, hx - 4, 76, hz, "minecraft:waxed_oxidized_cut_copper_slab[type=bottom]")
        # Rey Enrique IV a caballo + penacho / corona
        self.set_block(w, hx, 74, hz, "minecraft:weathered_copper")
        self.set_block(w, hx, 75, hz, "minecraft:oxidized_copper")
        self.set_block(w, hx, 76, hz, "minecraft:oxidized_copper")
        self.set_block(w, hx - 1, 75, hz, "minecraft:dark_prismarine")  # Riendas / manto
        self.set_block(w, hx, 77, hz, "minecraft:gold_block")  # Penacho blanco/dorado de Ivry
        self.set_block(w, hx, 78, hz, "minecraft:waxed_oxidized_cut_copper_slab[type=bottom]")

        # 4. Renovación de la Pelle Starck «SQUARE DU VERT-GALANT» en (-1118, 56, -214)
        px, py, pz = -1118, 56, -214
        add_pelle_blocks(self.waves.setdefault(w, {}), px, py, pz)
        for pos, blk in self.waves[w].items():
            self.voxels[pos] = blk

        for facing, vx, yaw in (("west", -1, 90), ("east", 1, 270)):
            sx = px + 0.5 + vx * 0.56
            sz = pz + 0.5
            sy = py + 3.45
            nbt = build_pelle_starck_nbt("SQUARE DU VERT-GALANT", "1er ARR.", "Île de la Cité · 1314–1884", yaw)
            nbt = nbt.replace('Tags:["paris_history_plaque"]', 'Tags:["paris_vert_galant_hero"]')
            self.display_entities.append(
                {
                    "tag": "paris_vert_galant_hero",
                    "x": sx,
                    "y": sy,
                    "z": sz,
                    "yaw": yaw,
                    "title": "SQUARE DU VERT-GALANT",
                    "arr": "1er ARR.",
                    "subtitle": "Île de la Cité · 1314–1884",
                    "nbt": nbt,
                }
            )

        # Placa conmemorativa templaria de Jacques de Molay mirando al Oeste (+0.06 fuera del muro -1078)
        t_x, t_y, t_z = -1078.06, 58.15, -216.50
        t_extra = ",".join(
            [
                f'{{text:{_snbt_str("ORDRE DU TEMPLE · 18 MARS 1314" + chr(10))},color:"#F5C85C",bold:1b}}',
                f'{{text:{_snbt_str("JACQUES DE MOLAY")},color:"white",bold:1b}}',
                f'{{text:{_snbt_str(chr(10) + "Dernier Grand Maître · Îlot des Templiers")},color:"#C8D0D8",bold:0b}}',
            ]
        )
        t_nbt = (
            f'{{Tags:["paris_vert_galant_hero"],billboard:"fixed",alignment:"center",'
            f'background:{STARCK_BG},brightness:{{block:15,sky:15}},'
            f'line_width:230,shadow:1b,see_through:0b,'
            f'Rotation:[90f,0f],'
            f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[0.62f,0.62f,0.62f]}},'
            f'text:{{text:"",extra:[{t_extra}]}}}}'
        )
        self.display_entities.append(
            {
                "tag": "paris_vert_galant_hero",
                "x": t_x,
                "y": t_y,
                "z": t_z,
                "yaw": 90,
                "title": "JACQUES DE MOLAY",
                "arr": "1314",
                "subtitle": "Dernier Grand Maître",
                "scale": 0.62,
                "nbt": t_nbt,
            }
        )

    def build_all(self) -> None:
        self.build_wave1_square_vert_galant_jardin()
        self.build_wave2_escalier_terre_plein_y_henri_iv()

    def verify_walkability(self) -> tuple[bool, dict[str, Any]]:
        start = (-1052, 64, -216)  # Terre-plein junto a Henri IV
        targets = {
            "Terre_Plein_Henri_IV": (-1048, 64, -210),
            "Escalier_Descente_Base": (-1080, 56, -230),
            "Memorial_Templario_1314": (-1080, 56, -216),
            "Vert_Galant_Gaspard_NPC": (-1115, 56, -216),
            "Vert_Galant_Pelle_Starck": (-1117, 56, -214),
            "Mirador_Saule_Pleureur": (-1193, 56, -226),
        }

        def walkable(x: int, y: int, z: int) -> bool:
            g = self.get_sim_block(x, y - 1, z)
            if g in NON_SOLID_SET or g == "minecraft:water":
                return False
            h1 = self.get_sim_block(x, y, z)
            h2 = self.get_sim_block(x, y + 1, z)
            return h1 in NON_SOLID_SET and h2 in NON_SOLID_SET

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
                if not (-1208 <= nx <= -1035 and -246 <= nz <= -184):
                    continue
                for ny in (y, y + 1, y - 1):
                    if walkable(nx, ny, nz) and (nx, ny, nz) not in visited:
                        visited.add((nx, ny, nz))
                        q.append(((nx, ny, nz), dist + 1))
                        break

        return len(found) == len(targets), {
            "visited": len(visited),
            "targets": {k: {"pos": v, "ok": k in found, "steps": found.get(k)} for k, v in targets.items()},
        }

    def verify_3d_signs(self) -> tuple[bool, list[dict[str, Any]]]:
        ov = OverlayWorld(self.world)
        for (x, y, z), blk in self.voxels.items():
            ov.set_block(x, y, z, base_block_id(blk))

        issues: list[dict[str, Any]] = []
        for d in self.display_entities:
            sc = float(d.get("scale", 0.85))
            sim_ent = {
                "id": "minecraft:text_display",
                "Pos": [d["x"], d["y"], d["z"]],
                "Rotation": [float(d["yaw"]), 0.0],
                "Tags": [d["tag"]],
                "billboard": "fixed",
                "transformation": {"scale": [sc, sc, sc]},
                "text": f"HISTOIRE DE PARIS · {d['arr']}\n{d['title']}\n{d['subtitle']}",
            }
            res = aq.audit_single_text_display_3d(ov, sim_ent)
            if res["flags"]:
                res["source"] = "NEW_SIGN"
                issues.append(res)

        for e in self.world.iter_entities_in_bbox(-1160, -1025, -248, -180):
            if e.get("id") != "minecraft:text_display":
                continue
            tags = [str(t) for t in (e.get("Tags") or [])]
            if "paris_history_plaque" in tags and abs(float(e["Pos"][2]) + 213.5) < 3.0:
                continue  # Reemplazada por Pelle Starck renovada
            res = aq.audit_single_text_display_3d(ov, e)
            if res["flags"]:
                res["source"] = "EXISTING_NEARBY"
                issues.append(res)

        return len(issues) == 0, issues

    def render_elevations(self, bfs: dict[str, Any]) -> Path:
        img = Image.new("RGB", (1840, 1080), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 15)
        except Exception:
            f_title = f_sub = ImageFont.load_default()

        # Panel 1: Planta general Vert-Galant + Terre-plein (-1208..-1032, -246..-182)
        ax0, ax1, az0, az1 = -1208, -1032, -246, -182
        aw, ah = ax1 - ax0 + 1, az1 - az0 + 1
        top = np.full((ah, aw, 3), (34, 62, 104), dtype=np.uint8)
        for x in range(ax0, ax1 + 1):
            for z in range(az0, az1 + 1):
                for y in range(80, 50, -1):
                    b = self.get_sim_block(x, y, z)
                    if b == "minecraft:air":
                        continue
                    c = BLOCK_RGB.get(b, (185, 185, 185))
                    shade = min(1.18, 0.80 + max(0, y - 55) * 0.012)
                    top[z - az0, x - ax0] = tuple(min(255, int(v * shade)) for v in c)
                    break
        sc_a = 9.5
        top_im = Image.fromarray(top).resize((int(aw * sc_a), int(ah * sc_a)), Image.Resampling.NEAREST)
        img.paste(top_im, (36, 92))
        draw.rectangle([34, 90, 36 + top_im.width + 2, 92 + top_im.height + 2], outline=(98, 220, 255), width=2)
        draw.text((36, 68), "Planta: Proa Vert-Galant (Saule pleureur, parterre 1884, doble escalinata, Henri IV)", fill=(135, 220, 250), font=f_sub)

        # Panel 2: Perfil longitudinal Sur mirando al Norte (-1208..-1034, Y=52..80)
        sx0, sx1, sy0, sy1 = -1208, -1034, 52, 80
        side = np.full((sy1 - sy0 + 1, sx1 - sx0 + 1, 3), (20, 30, 44), dtype=np.uint8)
        for x in range(sx0, sx1 + 1):
            for y in range(sy0, sy1 + 1):
                for z in range(-190, -245, -1):
                    b = self.get_sim_block(x, y, z)
                    if b != "minecraft:air":
                        side[sy1 - y, x - sx0] = BLOCK_RGB.get(b, (200, 195, 170))
                        break
        s_im = Image.fromarray(side).resize(((sx1 - sx0 + 1) * 9, (sy1 - sy0 + 1) * 10), Image.Resampling.NEAREST)
        img.paste(s_im, (36, 738))
        draw.rectangle([34, 736, 36 + s_im.width + 2, 738 + s_im.height + 2], outline=(245, 200, 92), width=2)
        draw.text((36, 714), "Alzado Sur: Saule pleureur (-1196) · Parterre & Pelle (-1118) · Escalinata & Estatua Enrique IV (-1041)", fill=(248, 224, 150), font=f_sub)

        ok_cnt = sum(1 for v in bfs["targets"].values() if v["ok"])
        draw.text((36, 16), "PLACA #5 — SQUARE DU VERT-GALANT & MONUMENTO ENRIQUE IV (SAINT-GERMAIN-L'AUXERROIS)", fill=(248, 232, 182), font=f_title)
        draw.text(
            (36, 44),
            f"Vóxeles: {len(self.voxels):,} | Carteles: {len(self.display_entities)} | BFS Peatonal 3D: {ok_cnt}/{len(bfs['targets'])} | Guía: Gaspard Delorme (em_alex)",
            fill=(155, 228, 192),
            font=f_sub,
        )
        img.save(ELEVATIONS_PNG, format="PNG")
        return ELEVATIONS_PNG

    def render_isometric_3d(self) -> Path:
        w_img, h_img = 1800, 1120
        canvas = np.full((h_img, w_img, 3), (15, 21, 30), dtype=np.uint8)
        zbuf = np.full((h_img, w_img), -1e9, dtype=np.float32)

        sx0, sx1, sz0, sz1 = -1208, -1033, -245, -182
        pts: list[tuple[int, int, int, tuple[int, int, int]]] = []
        for (x, y, z), blk in self.voxels.items():
            b = base_block_id(blk)
            if b == "minecraft:air" or not (sx0 <= x <= sx1 and sz0 <= z <= sz1):
                continue
            pts.append((x, y, z, BLOCK_RGB.get(b, (205, 195, 160))))
        for x in range(sx0 - 4, sx1 + 1, 2):
            for z in range(sz0 - 4, sz1 + 5, 2):
                if (x, 52, z) not in self.voxels and self.world.get_block(x, 52, z) == "minecraft:water":
                    pts.append((x, 52, z, (44, 106, 180)))

        cx, cz = -1120.0, -216.0
        ox, oy = 900, 620
        for x, y, z, (r, g, b) in pts:
            rx = x - cx
            rz = z - cz
            ry = y - 55.0
            sx = int(round(ox + (rx + rz * 0.65) * 6.0))
            sy = int(round(oy + (-rx * 0.35 + rz * 0.55) * 3.8 - ry * 5.2))
            depth = (-rx + rz) + ry * 0.35
            if not (2 <= sx < w_img - 5 and 2 <= sy < h_img - 5):
                continue
            shade = min(1.18, 0.80 + ry * 0.012)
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
        draw.text((36, 20), "VISTA 3D ISOMÉTRICA — SQUARE DU VERT-GALANT & TERRE-PLEIN D'HENRI IV", fill=(248, 232, 182), font=f_title)
        draw.text((36, 50), "Punta oeste con Saule pleureur · Parterre 1884 · Bancos Davioud · Estela Templaria 1314 · Escalinata & Enrique IV", fill=(140, 222, 250), font=f_sub)
        img.save(ISO_3D_PNG, format="PNG")
        return ISO_3D_PNG


def _summon_gaspard_cmd() -> str | None:
    if not CHRONICLE_FILE.is_file():
        return None
    chron = json.loads(CHRONICLE_FILE.read_text(encoding="utf-8"))
    npcs = {n["id"]: n for n in chron.get("npcs", []) if isinstance(n, dict) and n.get("id")}
    cfg = npcs.get("vert_galant")
    if not cfg:
        return None
    pos = cfg["pos"]
    x, y, z = float(pos["x"]), float(pos["y"]), float(pos["z"])
    yaw = float(pos.get("yaw", -90.0))
    prof = str(cfg.get("profession", "CARTOGRAPHER")).lower()
    biome = str(cfg.get("biome_type", "PLAINS")).lower()
    color = str(cfg.get("color", "aqua")).lower()
    dname = str(cfg.get("display_name", "Gaspard Delorme"))
    nbt = (
        f'{{CustomName:{{text:{_snbt_str(dname)},color:{_snbt_str(color)},bold:1b}},'
        f'CustomNameVisible:1b,NoAI:1b,Invulnerable:1b,Silent:1b,PersistenceRequired:1b,'
        f'Rotation:[{yaw:.1f}f,0.0f],'
        f'VillagerData:{{profession:"minecraft:{prof}",type:"minecraft:{biome}",level:3}},'
        f'Tags:["paris_npc_id_vert_galant","paris_chronicle_npc"]}}'
    )
    return f"execute unless entity @e[tag=paris_npc_id_vert_galant] run summon minecraft:villager {x:.2f} {y:.2f} {z:.2f} {nbt}"


def inject_live(builder: Plaque5VertGalantBuilder, batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    mc_bridge.request_json("/mcp/command", {"command": "forceload add -1216 -256 -1024 -176"})
    time.sleep(0.4)

    total_sent = 0
    for wname in ("Wave1_Square_Vert_Galant_Jardin", "Wave2_Escalier_Terre_Plein_y_Henri_IV"):
        wmap = builder.waves.get(wname, {})
        if not wmap:
            continue
        items = sorted(wmap.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
        for i in range(0, len(payload), batch_size):
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=60.0)
        total_sent += len(payload)
        print(f"  [Live] {wname:40s}: {len(payload):,} bloques OK", flush=True)

    for cleanup in (
        "execute positioned -1118 56 -214 if entity @e[tag=paris_history_plaque,distance=..6] run kill @e[tag=paris_history_plaque,distance=..6]",
        "kill @e[tag=paris_vert_galant_hero]",
    ):
        try:
            mc_bridge.request_json("/mcp/command", {"command": cleanup})
        except mc_bridge.BridgeConnectionError:
            pass

    for d in builder.display_entities:
        res = mc_bridge.request_json(
            "/mcp/command",
            {"command": f"summon minecraft:text_display {d['x']:.2f} {d['y']:.2f} {d['z']:.2f} {d['nbt']}"},
        )
        if not res.get("ok"):
            raise RuntimeError(f"Error al crear cartel {d['title']}: {res}")
    print(f"  [Live] Carteles Pelle + Placa Templaria creados: {len(builder.display_entities)}", flush=True)

    gcmd = _summon_gaspard_cmd()
    if gcmd:
        res_g = mc_bridge.request_json("/mcp/command", {"command": gcmd})
        print(f"  [Live] Guía NPC Gaspard Delorme (vert_galant): ok={res_g.get('ok')}", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== FASE B SQUARE DU VERT-GALANT EN VIVO ({total_sent:,} bloques + /mcp/save OK) ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="Fase B Placa #5: Square du Vert-Galant & Henri IV")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida BFS 3D, auditoría 3D y genera vistas previas.")
    grp.add_argument("--live", action="store_true", help="Inyecta en Minecraft y guarda con /mcp/save.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    builder = Plaque5VertGalantBuilder(world)
    builder.build_all()
    bfs_ok, bfs = builder.verify_walkability()
    signs_ok, sign_issues = builder.verify_3d_signs()
    p_elev = builder.render_elevations(bfs)
    p_iso = builder.render_isometric_3d()

    print("=" * 84)
    print(
        f"PLACA #5 VERT-GALANT VALIDACIÓN | Vóxeles: {len(builder.voxels):,} | "
        f"Carteles: {len(builder.display_entities)} | Defectos 3D simulados: {len(sign_issues)}"
    )
    print(f"Alzados:  {p_elev}")
    print(f"Vista 3D: {p_iso}")
    for k, info in bfs["targets"].items():
        print(f"  BFS {k:28s}: {'OK' if info['ok'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    if sign_issues:
        for iss in sign_issues:
            print(f"  [SIGN 3D ISSUE - {iss['source']}] {iss['flags']} {iss['pos']} -> {iss['text']}")
    print("=" * 84)

    if not bfs_ok:
        raise SystemExit("Fallo de conectividad peatonal BFS 3D en Square du Vert-Galant.")
    if not signs_ok:
        raise SystemExit(f"Fallo de auditoría 3D: {len(sign_issues)} defectos simulados.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft. BFS y Auditoría 3D al 100%.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
