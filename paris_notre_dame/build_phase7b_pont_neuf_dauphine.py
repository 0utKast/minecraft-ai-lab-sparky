#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 7B: Punta Oeste de la Île de la Cité
(Place Dauphine, Casas Enrique IV ladrillo-piedra, Rue de Harlay, Le Pont Neuf
con sus 12 arcos y bastiones semicirculares, Estatua Ecuestre de Henri IV,
y Square du Vert-Galant a nivel del río con escalinata desde el puente).

Empalme continuo al bloque con Fase 6 en `X = -720` (dominio `X = -1260 .. -721`,
`Z = -490 .. +90`):
  - Confluencia Oeste del Sena: excava simultáneamente Brazo Norte, Brazo Sur
    y el lecho unificado al Oeste de `X = -1251` mediante cajas `/fill <= 20,000`.
  - Le Pont Neuf (`X ≈ -1003`, `Z = -480 .. -32`): 12 arcos de piedra caliza con
    sus típicos bastiones semicirculares (*demi-lunes*) y mascarones en cornisa.
  - Statue Équestre d'Henri IV (`(-1041, 64..78, -210)`) mirando al Oeste sobre la proa.
  - Square du Vert-Galant (`X = -1208 .. -1075, Z = -236 .. -194, Y = 55`):
    doble escalinata monumental 1:1 bajando desde el Pont Neuf hasta la punta de proa.
  - Place Dauphine (`(-916,-201) -> (-791,-221) -> (-796,-145)`): triángulo arbolado
    rodeado de casas históricas de Enrique IV en ladrillo rojo y caliza crema.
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

VALID_BLOCKS = _P7A_VALID
BLOCK_RGB = _P7A_RGB
PREVIEW_PATH = PARIS_DIR / "phase7b_pont_neuf_preview.png"

F7B_XMIN, F7B_XMAX = -1260, -721
F7B_ZMIN, F7B_ZMAX = -490, 90

HENRI_X, HENRI_Z = -1041, -210

# Orillas reales OSM Rive Droite (Quai du Louvre / Mégisserie) y Rive Gauche (Quai de Conti / Grands Augustins)
WEST_RIVE_DROITE_BANK = [
    (-1265.0, -410.0),
    (-1105.0, -445.0),
    (-1066.0, -455.0),
    (-984.0, -462.0),
    (-850.0, -460.0),
    (-720.0, -459.0),
]

WEST_RIVE_GAUCHE_BANK = [
    (-1265.0, -102.0),
    (-1124.0, -64.0),
    (-1028.0, -32.0),
    (-920.0, 12.0),
    (-820.0, 52.0),
    (-720.0, 95.0),
]


def pont_neuf_cx(z: float) -> float:
    """Eje oblicuo real OSM de Le Pont Neuf entre Quai du Louvre (-986,-465) y Quai de Conti (-1019,-45)."""
    return -1003.0 + (z - (-210.0)) * (-0.078)


def pont_neuf_half_w(z: float) -> float:
    if -244 <= z <= -186:
        return 26.0  # Terre-plein de la Place du Pont-Neuf (hacia Henri IV)
    return 15.5


def pont_neuf_deck_y(z: float) -> int:
    if z <= -455 or z >= -42 or (-244 <= z <= -186):
        return 63
    if z < -244:
        t = (z - (-455.0)) / (-244.0 - (-455.0))
        return int(round(63 + 2.5 * math.sin(math.pi * t)))
    t = (z - (-186.0)) / (-42.0 - (-186.0))
    return int(round(63 + 2.2 * math.sin(math.pi * t)))


def on_pont_neuf(x: int, z: int) -> bool:
    return -475 <= z <= -25 and abs(x - pont_neuf_cx(z)) <= pont_neuf_half_w(z)


class Phase7BPontNeufDauphineBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.island_ring, self.vert_galant_ring, self.dauphine_ring = self._load_osm_rings()
        self.island_cells: set[tuple[int, int]] = set()
        self.vg_cells: set[tuple[int, int]] = set()
        self.dauphine_cells: set[tuple[int, int]] = set()
        self.building_footprint: set[tuple[int, int]] = set()
        self.rn_map: dict[int, int] = {x: int(round(interp_z(x, WEST_RIVE_DROITE_BANK))) for x in range(F7B_XMIN - 5, F7B_XMAX + 6)}
        self.rs_map: dict[int, int] = {x: int(round(interp_z(x, WEST_RIVE_GAUCHE_BANK))) for x in range(F7B_XMIN - 5, F7B_XMAX + 6)}
        self._precompute_island()
        self.water_cells: set[tuple[int, int]] = {
            (x, z)
            for x in range(F7B_XMIN, F7B_XMAX + 1)
            for z in range(self.rn_map[x], self.rs_map[x] + 1)
            if (x, z) not in self.island_cells and (x, z) not in self.vg_cells
        }

    @staticmethod
    def _load_osm_rings() -> tuple[list[tuple[float, float]], list[tuple[float, float]], list[tuple[float, float]]]:
        osm = json.loads((DATA_DIR / "osm_cite_west_tip.json").read_text(encoding="utf-8"))
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}

        def way_pts(wid: int) -> list[tuple[float, float]]:
            w = next(e for e in osm["elements"] if e["type"] == "way" and e["id"] == wid)
            return [latlon_to_mc(*nodes[nid]) for nid in w["nodes"] if nid in nodes]

        return way_pts(55693529), way_pts(53570787), way_pts(53567907)

    def _precompute_island(self) -> None:
        """Clasifica toda celda dentro del polígono real de la Île de la Cité Oeste, Vert-Galant y Place Dauphine."""
        for x in range(F7B_XMIN, F7B_XMAX + 1):
            for z in range(F7B_ZMIN, F7B_ZMAX + 1):
                if point_in_ring(x + 0.5, z + 0.5, self.vert_galant_ring):
                    self.vg_cells.add((x, z))
                if point_in_ring(x + 0.5, z + 0.5, self.dauphine_ring):
                    self.dauphine_cells.add((x, z))
                if x >= -1080 and point_in_ring(x + 0.5, z + 0.5, self.island_ring):
                    self.island_cells.add((x, z))

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque invalido: {block}")
        if not (F7B_XMIN <= x <= F7B_XMAX and F7B_ZMIN <= z <= F7B_ZMAX and 45 <= y <= 115):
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

    def build_wave1_seine_confluence_and_quais(self) -> None:
        """Excava la confluencia Oeste del Sena (y bajo Square du Vert-Galant) con cajas /fill rápidas."""
        w = "Wave1_Confluencia_Sena_y_Quais"

        # 1. Cajas fill limpias en el canal Norte (Grand Bras), Sur (Petit Bras) y confluencia (-1260..-1212)
        # Usamos sub-franjas X=12 bloques para cubrir el 95% de las curvas con /fill y mantener < 620k voxeles detalle
        strip_w = 10
        covered_river: set[tuple[int, int]] = set()
        for sx0 in range(F7B_XMIN, F7B_XMAX + 1, strip_w):
            sx1 = min(F7B_XMAX, sx0 + strip_w - 1)
            rns = [self.rn_map[x] for x in range(sx0, sx1 + 1)]
            rss = [self.rs_map[x] for x in range(sx0, sx1 + 1)]
            rn_max, rs_min = max(rns), min(rss)

            if sx1 <= -1212:
                if rn_max + 1 <= rs_min - 1:
                    self.fill_boxes.append((sx0, 53, rn_max + 1, sx1, 63, rs_min - 1, "minecraft:air"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED + 1, rn_max + 1, sx1, Y_SEINE_WATER, rs_min - 1, "minecraft:water"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED, rn_max + 1, sx1, Y_SEINE_BED, rs_min - 1, "minecraft:gravel"))
                    for rx in range(sx0, sx1 + 1):
                        for rz in range(rn_max + 1, rs_min):
                            covered_river.add((rx, rz))
            else:
                # Brazo Norte (Z < isla) y Brazo Sur (Z > isla) sin tocar el núcleo sólido de la isla
                iz_vals = [z for (ix, z) in (self.island_cells | self.vg_cells) if sx0 <= ix <= sx1]
                iz_min = min(iz_vals) if iz_vals else -240
                iz_max = max(iz_vals) if iz_vals else -180
                if rn_max + 1 <= iz_min - 2:
                    self.fill_boxes.append((sx0, 53, rn_max + 1, sx1, 63, iz_min - 2, "minecraft:air"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED + 1, rn_max + 1, sx1, Y_SEINE_WATER, iz_min - 2, "minecraft:water"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED, rn_max + 1, sx1, Y_SEINE_BED, iz_min - 2, "minecraft:gravel"))
                    for rx in range(sx0, sx1 + 1):
                        for rz in range(rn_max + 1, iz_min - 1):
                            covered_river.add((rx, rz))
                if iz_max + 2 <= rs_min - 1:
                    self.fill_boxes.append((sx0, 53, iz_max + 2, sx1, 63, rs_min - 1, "minecraft:air"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED + 1, iz_max + 2, sx1, Y_SEINE_WATER, rs_min - 1, "minecraft:water"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED, iz_max + 2, sx1, Y_SEINE_BED, rs_min - 1, "minecraft:gravel"))
                    for rx in range(sx0, sx1 + 1):
                        for rz in range(iz_max + 2, rs_min):
                            covered_river.add((rx, rz))

            # Ajuste exacto solo en los escasos bordes curvos no cubiertos por fill_boxes
            for x in range(sx0, sx1 + 1):
                rn = self.rn_map[x]
                rs = self.rs_map[x]
                in_vg = [z for z in range(rn, rs + 1) if (x, z) in self.vg_cells]
                in_isl = [z for z in range(rn, rs + 1) if (x, z) in self.island_cells]
                min_land = min(in_vg + in_isl) if (in_vg or in_isl) else 9999
                max_land = max(in_vg + in_isl) if (in_vg or in_isl) else -9999
                for z in range(rn, rs + 1):
                    if min_land <= z <= max_land or (x, z) in covered_river:
                        continue
                    for y in range(53, 64):
                        self.set_block(w, x, y, z, "minecraft:air")
                    for y in range(Y_SEINE_BED + 1, Y_SEINE_WATER + 1):
                        self.set_block(w, x, y, z, "minecraft:water")
                    self.set_block(w, x, Y_SEINE_BED, z, "minecraft:gravel")

        # 2. Muros de muelle en Rive Droite (Quai du Louvre), Rive Gauche (Quai de Conti) e Île de la Cité
        for x in range(F7B_XMIN, F7B_XMAX + 1):
            rn = int(round(interp_z(x, WEST_RIVE_DROITE_BANK)))
            rs = int(round(interp_z(x, WEST_RIVE_GAUCHE_BANK)))
            for z_bank, dir_in in ((rn, -1), (rs, 1)):
                on_pn = on_pont_neuf(x, z_bank)
                for y in range(53, Y_PARVIS_TOP + 1):
                    self.set_block(w, x, y, z_bank, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                if not on_pn:
                    self.set_block(w, x, 64, z_bank, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")
                for d_walk in (1, 2, 3):
                    self.set_block(w, x, Y_PARVIS_TOP, z_bank + dir_in * d_walk, "minecraft:smooth_sandstone")

        # Muros de contención de la propia Île de la Cité Oeste (Quai de l'Horloge y Quai des Orfèvres)
        for x, z in self.island_cells:
            if on_pont_neuf(x, z):
                continue
            is_edge = any((x + dx, z + dz) not in self.island_cells and (x + dx, z + dz) not in self.vg_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if is_edge:
                for y in range(53, Y_PARVIS_TOP + 1):
                    self.set_block(w, x, y, z, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                self.set_block(w, x, 64, z, "minecraft:sandstone_wall" if (x + z) % 8 else "minecraft:smooth_sandstone")

    def build_wave2_pont_neuf_and_henri_iv(self) -> None:
        """
        Le Pont Neuf (12 arcos en dos tramos + bastiones semicirculares demi-lunes)
        y Estatua Ecuestre en bronce de Henri IV mirando al Oeste (`(-1041, -210)`).
        """
        w = "Wave2_Le_Pont_Neuf_y_Henri_IV"

        # 7 arcos tramo Norte (-455..-245) + 5 arcos tramo Sur (-185..-42)
        north_arches = [(-452 + i * 29, -452 + i * 29 + 24) for i in range(7)]
        south_arches = [(-182 + i * 28, -182 + i * 28 + 23) for i in range(5)]
        all_arches = north_arches + south_arches
        pier_centers = [za1 + 2.5 for (_, za1) in north_arches[:-1]] + [za1 + 2.5 for (_, za1) in south_arches[:-1]]

        for z in range(-475, -24):
            cx = pont_neuf_cx(z)
            hw = pont_neuf_half_w(z)
            deck_y = pont_neuf_deck_y(z)

            # Verificar si Z cae bajo un arco o bajo un pilar
            arch_under = None
            for za0, za1 in all_arches:
                if za0 <= z <= za1:
                    zm = 0.5 * (za0 + za1)
                    hr = 0.5 * (za1 - za0)
                    u = (z - zm) / hr
                    arch_under = int(round(53.0 + 9.5 * math.sqrt(max(0.0, 1.0 - u * u))))
                    break

            for x in range(int(cx - hw - 6), int(cx + hw + 7)):
                dx = x - cx
                abs_dx = abs(dx)

                # Bastiones semicirculares (demi-lunes) sobre cada pila en las dos caras del puente
                in_bastion = False
                for pz in pier_centers:
                    if abs(z - pz) <= 4.5:
                        d_left = math.hypot(x - (cx - hw), z - pz)
                        d_right = math.hypot(x - (cx + hw), z - pz)
                        if min(d_left, d_right) <= 4.2:
                            in_bastion = True
                            is_bastion_rim = min(d_left, d_right) >= 3.1
                            self.set_block(w, x, deck_y, z, "minecraft:smooth_sandstone")
                            if is_bastion_rim:
                                self.set_block(w, x, deck_y + 1, z, "minecraft:sandstone_wall")
                                self.set_block(w, x, deck_y - 1, z, "minecraft:chiseled_sandstone")
                            for y in range(Y_SEINE_BED, deck_y):
                                self.set_block(w, x, y, z, "minecraft:cut_sandstone" if y >= 59 else "minecraft:stone_bricks")
                            break
                if in_bastion:
                    continue

                if abs_dx > hw:
                    continue

                is_edge = abs_dx >= hw - 1.5
                is_sidewalk = abs_dx >= hw - 5.0
                if is_edge:
                    blk = "minecraft:smooth_sandstone"
                elif is_sidewalk:
                    blk = "minecraft:end_stone_bricks" if (x + z) % 2 else "minecraft:smooth_sandstone"
                else:
                    blk = "minecraft:polished_andesite" if abs_dx <= 0.6 else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")
                self.set_block(w, x, deck_y, z, blk)

                # Cornisa con mascarones (chiseled_sandstone) y parapeto de piedra + farolas clásicas
                if is_edge and not (-244 <= z <= -186 and dx > 0):
                    self.set_block(w, x, deck_y - 1, z, "minecraft:chiseled_sandstone" if z % 4 == 0 else "minecraft:cut_sandstone")
                    self.set_block(w, x, deck_y + 1, z, "minecraft:smooth_sandstone" if z % 6 == 0 else "minecraft:sandstone_wall")
                    if z % 14 == 0 and -455 <= z <= -40:
                        for ly in range(deck_y + 2, deck_y + 6):
                            self.set_block(w, x, ly, z, "minecraft:sea_lantern" if ly == deck_y + 5 else ("minecraft:iron_bars" if ly == deck_y + 4 else "minecraft:deepslate_brick_wall"))

                if -244 <= z <= -186:
                    # Terre-plein de tierra firme entre los dos tramos del Pont Neuf
                    continue

                if arch_under is None:
                    # Pilar sólido con tajamar en el río
                    y_bot = Y_SEINE_BED if (is_edge or abs_dx % 4 < 1.2) else Y_SEINE_WATER
                    for y in range(y_bot, deck_y):
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone" if y >= 59 else "minecraft:stone_bricks")
                else:
                    for y in range(arch_under, deck_y):
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if y == arch_under else "minecraft:cut_sandstone")
                    for y in range(Y_SEINE_WATER + 1, arch_under):
                        self.set_block(w, x, y, z, "minecraft:air")

        # Pavimentar toda la terraza triangular Terre-plein frente a Henri IV (`X=-1075..-1005, Z=-238..-188`)
        for x in range(-1078, -1000):
            for z in range(-240, -186):
                if (x, z) in self.vg_cells or on_pont_neuf(x, z):
                    continue
                if abs(z + 210) <= 24:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:polished_andesite")
                    for y in range(54, Y_PARVIS_TOP):
                        if z in (-236, -188) or x == -1075:
                            self.set_block(w, x, y, z, "minecraft:stone_bricks")

        # Estatua Ecuestre en Bronce de Henri IV (`(-1041, 64..78, -210)`, mirando al Oeste)
        hx, hz = HENRI_X, HENRI_Z
        for dx in range(-6, 7):
            for dz in range(-5, 6):
                if max(abs(dx), abs(dz)) == 5 and (abs(dx) == 5 or abs(dz) == 5):
                    self.set_block(w, hx + dx, 64, hz + dz, "minecraft:iron_bars" if (dx + dz) % 2 else "minecraft:deepslate_brick_wall")
                elif abs(dx) <= 4 and abs(dz) <= 3:
                    self.set_block(w, hx + dx, 64, hz + dz, "minecraft:polished_andesite")
                if abs(dx) <= 3 and abs(dz) <= 2:
                    for y in range(65, 70):
                        if y == 67 and (abs(dx) == 3 or abs(dz) == 2):
                            self.set_block(w, hx + dx, y, hz + dz, "minecraft:oxidized_copper")  # Bajorelieves bronce
                        else:
                            self.set_block(w, hx + dx, y, hz + dz, "minecraft:smooth_quartz" if y == 69 else "minecraft:cut_sandstone")
        # Caballo en bronce (cuerpo X=hx-2..hx+2, patas y cabeza mirando al Oeste `-X`) y rey Henri IV
        for dx, dy in [(-2, 70), (-2, 71), (2, 70), (2, 71)]:
            for dz in (-1, 1):
                self.set_block(w, hx + dx, dy, hz + dz, "minecraft:oxidized_copper")
        for dx in range(-2, 3):
            for dz in (-1, 0, 1):
                for dy in (72, 73):
                    self.set_block(w, hx + dx, dy, hz + dz, "minecraft:oxidized_copper" if (dx + dy) % 2 else "minecraft:weathered_copper")
        # Cuello/cabeza caballo (-X) y figura de Henri IV encima
        for dy in (74, 75):
            self.set_block(w, hx - 3, dy, hz, "minecraft:oxidized_copper")
        self.set_block(w, hx - 4, 75, hz, "minecraft:oxidized_copper")
        for dy in range(74, 78):
            self.set_block(w, hx, dy, hz, "minecraft:gold_block" if dy >= 77 else "minecraft:oxidized_copper")

    def build_wave3_square_vert_galant(self) -> None:
        """Square du Vert-Galant (`Y=55`, parque proa triangular) + doble escalinata 1:1 desde el Pont Neuf."""
        w = "Wave3_Square_du_Vert_Galant"

        # 1. Explanada inferior proa (Y=55 tierra/parque, muralla de piedra Y=53..55 rodeada por el Sena)
        for x, z in self.vg_cells:
            is_edge = any((x + dx, z + dz) not in self.vg_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            on_center_walk = abs(z + 221) <= 3 and x <= -1085
            for y in range(56, 64):
                self.set_block(w, x, y, z, "minecraft:air")
            for y in range(52, 55):
                if is_edge:
                    self.set_block(w, x, y, z, "minecraft:stone_bricks")
            if is_edge:
                self.set_block(w, x, 55, z, "minecraft:smooth_sandstone")
                self.set_block(w, x, 56, z, "minecraft:iron_bars" if (x + z) % 3 else "minecraft:deepslate_brick_wall")
            elif on_center_walk:
                self.set_block(w, x, 55, z, "minecraft:gravel" if (x + z) % 2 else "minecraft:smooth_sandstone")
            else:
                self.set_block(w, x, 55, z, "minecraft:grass_block")
                if (x * 11 + z * 7) % 19 == 0:
                    self.set_block(w, x, 56, z, ("minecraft:poppy", "minecraft:dandelion", "minecraft:azure_bluet")[(x + z) % 3])

        # Sauce llorón y castaños en Square du Vert-Galant (sin tapar la punta ni sendero central)
        for tx, tz in [(-1100, -228), (-1102, -206), (-1135, -226), (-1135, -210), (-1170, -224)]:
            if (tx, tz) in self.vg_cells:
                self.set_block(w, tx, 55, tz, "minecraft:grass_block")
                for y in range(56, 61):
                    self.set_block(w, tx, y, tz, "minecraft:oak_log")
                for dx in range(-2, 3):
                    for dz in range(-2, 3):
                        for dy in range(0, 3):
                            if dx * dx + dz * dz + dy * dy <= 5 and not (dx == 0 and dz == 0 and dy == 0):
                                self.set_block(w, tx + dx, 60 + dy, tz + dz, "minecraft:birch_leaves")

        # 2. Doble escalinata 1:1 bajando de Place du Pont-Neuf (X=-1070, Y=64) al Square du Vert-Galant (X=-1080, Y=55)
        for z_band in ((-232, -227), (-208, -203)):
            for step in range(9):
                sx = -1070 - step
                step_top_y = 63 - step
                for z in range(z_band[0], z_band[1] + 1):
                    on_rail = z in z_band
                    for y in range(55, step_top_y + 1):
                        self.set_block(w, sx, y, z, "minecraft:smooth_sandstone" if y == step_top_y else "minecraft:cut_sandstone")
                    if on_rail:
                        self.set_block(w, sx, step_top_y + 1, z, "minecraft:sandstone_wall")
                    for y in range(step_top_y + (2 if on_rail else 1), 67):
                        self.set_block(w, sx, y, z, "minecraft:air")

    def build_wave4_place_dauphine_and_henri_iv_townhouses(self) -> dict[str, Any]:
        """Place Dauphine triangular y fachadas históricas Enrique IV en ladrillo rojo y caliza."""
        w = "Wave4_Place_Dauphine_y_Casas_Henri_IV"

        # 1. Pavimentar triángulo de Place Dauphine + arbolado + farolas
        for x, z in self.dauphine_cells:
            is_edge = any((x + dx, z + dz) not in self.dauphine_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if is_edge or (x + z) % 8 == 0 else "minecraft:gravel")
        # Conexiones peatonales al Oeste (hacia Henri IV, Z=-206..-196) y al Este (hacia Rue de Harlay)
        for x in range(-1035, -914):
            for z in range(-212, -195):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if abs(z + 203) >= 4 else "minecraft:andesite")
        for x in range(-795, -720):
            for z in range(-290, -75):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if (x + z) % 3 == 0 else "minecraft:cobblestone")

        for tx, tz in [(-880, -198), (-850, -206), (-850, -176), (-820, -210), (-820, -190), (-820, -170)]:
            if (tx, tz) in self.dauphine_cells:
                self.set_block(w, tx, Y_PARVIS_TOP, tz, "minecraft:grass_block")
                for y in range(64, 70):
                    self.set_block(w, tx, y, tz, "minecraft:oak_log")
                for dx in range(-2, 3):
                    for dz in range(-2, 3):
                        for dy in (0, 1, 2):
                            if dx * dx + dz * dz + dy * dy <= 5 and not (dx == 0 and dz == 0 and dy == 0):
                                self.set_block(w, tx + dx, 70 + dy, tz + dz, "minecraft:birch_leaves")

        # 2. Casas Enrique IV en ladrillo rojo y esquinas/dinteles de caliza sobre huellas IGN reales
        ign = json.loads((DATA_DIR / "ign_bdtopo_cite_west_tip.geojson").read_text(encoding="utf-8"))
        feats = ign.get("features") or []

        bldg_count = 0
        for f_idx, feat in enumerate(feats):
            props = feat.get("properties") or {}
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
                x0, x1 = max(F7B_XMIN, int(math.floor(min(xs)))), min(F7B_XMAX, int(math.ceil(max(xs))))
                z0, z1 = max(F7B_ZMIN, int(math.floor(min(zs)))), min(F7B_ZMAX, int(math.ceil(max(zs))))
                if x1 <= x0 or z1 <= z0:
                    continue

                cells: set[tuple[int, int]] = set()
                for x in range(x0, x1 + 1):
                    for z in range(z0, z1 + 1):
                        if on_pont_neuf(x, z) or (x, z) in self.dauphine_cells or (x, z) in self.vg_cells:
                            continue
                        # Mantener abierto el eje peatonal entre Henri IV (-1041,-210) y Place Dauphine (-915,-201) y Rue de Harlay
                        if (-985 <= x <= -910 and -209 <= z <= -198) or (-796 <= x <= -772):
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

                is_henri_iv = (-980 <= sum(c[0] for c in cells) / len(cells) <= -780 and -265 <= sum(c[1] for c in cells) / len(cells) <= -120)
                h_m = h_raw if h_raw >= 6.0 else 19.0
                eave_y = min(98, max(76, int(round(64 + h_m * 1.40))))
                ridge_y = min(108, eave_y + 7)
                wall_blk = "minecraft:bricks" if is_henri_iv else ("minecraft:smooth_sandstone" if f_idx % 2 == 0 else "minecraft:end_stone_bricks")
                quoin_blk = "minecraft:smooth_sandstone" if is_henri_iv else "minecraft:cut_sandstone"
                roof_blk = "minecraft:deepslate_tiles" if is_henri_iv else ("minecraft:gray_terracotta", "minecraft:deepslate_brick_slab")[f_idx % 2]

                for x, z in cells:
                    d = 5
                    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        if (x + dx, z + dz) not in cells:
                            d = 0
                            break
                    if d > 0 and any((x + dx, z + dz) not in cells for dx in (-2, 2) for dz in (-2, 2)):
                        d = 1
                    roof_h = min(ridge_y, eave_y + min(d, 5))
                    self.set_block(w, x, roof_h, z, roof_blk)
                    if d != 0:
                        continue
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                    is_ns = (x, z + 1) not in cells or (x, z - 1) not in cells
                    coord_h = x if is_ns else z
                    win_col = (coord_h % 4 in (1, 2))
                    on_quoin = (coord_h % 4 == 0)
                    for y in range(64, eave_y + 1):
                        ry = y - 64
                        if y == eave_y or ry in (6, 12, 24):
                            self.set_block(w, x, y, z, quoin_blk)
                        elif ry <= 5:
                            self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if (win_col and 1 <= ry <= 4) else quoin_blk)
                        elif on_quoin:
                            self.set_block(w, x, y, z, quoin_blk)
                        else:
                            fy = (ry - 7) % 6
                            self.set_block(w, x, y, z, "minecraft:cyan_stained_glass" if (win_col and 1 <= fy <= 4) else wall_blk)

        # Pavimentar resto de tierra firme de la isla y muelles exteriores (sin pisar edificios/agua)
        top_occupied = {(k[0], k[2]) for k in self.voxels if k[1] == Y_PARVIS_TOP}
        for x, z in self.island_cells:
            if (x, z) in self.building_footprint or (x, z) in self.dauphine_cells or on_pont_neuf(x, z):
                continue
            if (x, z) not in top_occupied:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")

        # Árboles y farolas Open Data Paris (paris_trees_pont_neuf.json & paris_lights_pont_neuf.json)
        trees_data = json.loads((DATA_DIR / "paris_trees_pont_neuf.json").read_text(encoding="utf-8")).get("results") or []
        lights_data = json.loads((DATA_DIR / "paris_lights_pont_neuf.json").read_text(encoding="utf-8")).get("results") or []

        placed_lights: list[tuple[int, int]] = []
        for rec in lights_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (F7B_XMIN + 4 <= lx <= F7B_XMAX - 4 and F7B_ZMIN + 4 <= lz <= F7B_ZMAX - 4):
                continue
            if (lx, lz) in self.building_footprint or on_pont_neuf(lx, lz):
                continue
            # Solo colocar donde haya tierra firme real (en la isla, Dauphine, o muelles Norte/Sur)
            rn = int(round(interp_z(lx, WEST_RIVE_DROITE_BANK)))
            rs = int(round(interp_z(lx, WEST_RIVE_GAUCHE_BANK)))
            on_land = (lz < rn - 1) or (lz > rs + 1) or ((lx, lz) in self.island_cells) or ((lx, lz) in self.vg_cells)
            if not on_land:
                continue
            if math.hypot(lx - HENRI_X, lz - HENRI_Z) <= 12.0:
                continue
            if any(math.hypot(lx - ox, lz - oz) < 18.0 for ox, oz in placed_lights):
                continue
            placed_lights.append((lx, lz))
            yb = 56 if (lx, lz) in self.vg_cells else 64
            self.set_block(w, lx, yb, lz, "minecraft:deepslate_brick_wall")
            self.set_block(w, lx, yb + 1, lz, "minecraft:iron_bars")
            self.set_block(w, lx, yb + 2, lz, "minecraft:iron_bars")
            self.set_block(w, lx, yb + 3, lz, "minecraft:sea_lantern")
            self.set_block(w, lx, yb + 4, lz, "minecraft:deepslate_brick_wall")

        return {"buildings": bldg_count, "lights": len(placed_lights), "total_voxels": len(self.voxels)}

    def build_all(self) -> dict[str, Any]:
        self.build_wave1_seine_confluence_and_quais()
        self.build_wave2_pont_neuf_and_henri_iv()
        self.build_wave3_square_vert_galant()
        return self.build_wave4_place_dauphine_and_henri_iv_townhouses()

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
        """BFS 3D peatonal desde el empalme Fase 6 Quai de l'Horloge (-721, 64, -295) hasta Place Dauphine, Pont Neuf, Henri IV y Vert-Galant Y=56."""
        start = next(
            ((-721, 64, sz) for sz in range(-310, -270) if self._is_walkable_at(-721, 64, sz)),
            (-721, 64, -295),
        )
        raw_targets = {
            "Quai_des_Orfevres_Empalme": (-725, 64, -30),
            "Rue_de_Harlay": (-782, 64, -200),
            "Place_Dauphine_Centro": (-857, 64, -192),
            "Henri_IV_Terre_Plein": (-1032, 64, -210),
            "Pont_Neuf_Grand_Bras_Norte": (-992, 66, -340),
            "Pont_Neuf_Petit_Bras_Sur": (-1012, 66, -110),
            "Quai_du_Louvre_Norte": (-985, 64, -472),
            "Quai_de_Conti_Sur": (-1025, 64, -36),
            "Square_Vert_Galant_Escalera": (-1075, 59, -230),
            "Square_Vert_Galant_Proa_Y56": (-1185, 56, -222),
        }

        targets: dict[str, tuple[int, int, int]] = {}
        for nm, (tx, ty_g, tz) in raw_targets.items():
            chosen = None
            for r in range(0, 5):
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
                if not (F7B_XMIN <= nx <= F7B_XMAX and F7B_ZMIN <= nz <= F7B_ZMAX):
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
        w_img, h_img = 1920, 1280
        img = Image.new("RGB", (w_img, h_img), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 16)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 12)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        pw = F7B_XMAX - F7B_XMIN + 1
        ph = F7B_ZMAX - F7B_ZMIN + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (32, 42, 34)
        for x in range(F7B_XMIN, F7B_XMAX + 1):
            rn = int(round(interp_z(x, WEST_RIVE_DROITE_BANK)))
            rs = int(round(interp_z(x, WEST_RIVE_GAUCHE_BANK)))
            for z in range(F7B_ZMIN, F7B_ZMAX + 1):
                if rn <= z <= rs and (x, z) not in self.island_cells and (x, z) not in self.vg_cells:
                    top[z - F7B_ZMIN, x - F7B_XMIN] = (36, 98, 166)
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
            top[z - F7B_ZMIN, x - F7B_XMIN] = tuple(min(255, int(v * shade)) for v in c)

        sc = 1.9
        top_im = Image.fromarray(top).resize((int(pw * sc), int(ph * sc)), Image.Resampling.NEAREST)
        img.paste(top_im, (40, 96))
        draw.rectangle([38, 94, 40 + top_im.width + 2, 96 + top_im.height + 2], outline=(102, 224, 255), width=2)
        for nm, info in bfs["targets"].items():
            tx, _, tz = info["pos"]
            cx_d = int(40 + (tx - F7B_XMIN) * sc)
            cy_d = int(96 + (tz - F7B_ZMIN) * sc)
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 7, cy_d - 7), nm, fill=(245, 250, 255), font=f_sm)

        # Alzado Oeste del Pont Neuf (12 arcos + bastiones + Henri IV, Z=-470..-35, Y=46..82)
        rz0, rz1, ry0, ry1 = -470, -35, 46, 82
        pn_arr = np.zeros((ry1 - ry0 + 1, rz1 - rz0 + 1, 3), dtype=np.uint8)
        pn_arr[:, :] = (18, 26, 38)
        for z in range(rz0, rz1 + 1):
            for y in range(ry0, ry1 + 1):
                for x in range(-1055, -985):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        pn_arr[ry1 - y, z - rz0] = BLOCK_RGB.get(blk, (200, 185, 145))
                        break
        pn_im = Image.fromarray(pn_arr).resize(((rz1 - rz0 + 1) * 2, (ry1 - ry0 + 1) * 4), Image.Resampling.NEAREST)
        rx = 40 + top_im.width + 30
        img.paste(pn_im, (rx, 140))
        draw.rectangle([rx - 2, 138, rx + pn_im.width + 2, 140 + pn_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((rx, 114), "Alzado Oeste Le Pont Neuf (12 arcos + Bastiones + Estatua Ecuestre Henri IV)", fill=(245, 210, 120), font=f_sm)

        draw.text((40, 18), "PARIS MONUMENTAL (1.5:1) — FASE 7B: PUNTA OESTE (PLACE DAUPHINE, LE PONT NEUF & SQUARE DU VERT-GALANT)", fill=(248, 232, 182), font=f_hdr)
        draw.text((40, 48), f"Casas IGN: {counts['buildings']} | Vóxeles detalle: {counts['total_voxels']:,} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}", fill=(135, 220, 250), font=f_sub)
        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase7BPontNeufDauphineBuilder, batch_size: int = 16384, wave_delay: float = 0.15) -> int:
    mc_bridge.request_json("/mcp/health")
    total_sent = 0
    strip_w = 80
    for sx0 in range(F7B_XMIN, F7B_XMAX + 1, strip_w):
        sx1 = min(F7B_XMAX, sx0 + strip_w - 1)
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} {F7B_ZMIN} {sx1} {F7B_ZMAX}"})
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
            "Wave1_Confluencia_Sena_y_Quais",
            "Wave2_Le_Pont_Neuf_y_Henri_IV",
            "Wave3_Square_du_Vert_Galant",
            "Wave4_Place_Dauphine_y_Casas_Henri_IV",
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
        raise RuntimeError(f"Fallo /mcp/save al final de Fase 7B: {save_res}")
    print(f"=== FASE 7B COMPLETADA EN VIVO: {total_sent:,} bloques (incl. cauce fill) + /mcp/save FLUSH OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 7B: Punta Oeste, Pont Neuf y Square du Vert-Galant.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true")
    grp.add_argument("--live", action="store_true")
    args = parser.parse_args()

    builder = Phase7BPontNeufDauphineBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)
    print("=" * 80)
    print(f"FASE 7B OFFLINE VALIDADA | Casas IGN: {counts['buildings']} | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:30s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)
    if not all_ok:
        raise RuntimeError("Fallo BFS 3D en Fase 7B.")
    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
