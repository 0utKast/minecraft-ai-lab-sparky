#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (escala 1.5:1) — Fase 10B:
  1. Sena Sur + Port de Solférino (`Y=55` con escalera ribereña) + Quai Anatole France / Valéry Giscard d'Estaing.
  2. Passerelle Léopold-Sédar-Senghor (`Z=-229..-48`): arcos gemelos en acero oscuro sin pilares centrales,
     tablero de madera superior y enlace con el muelle inferior (`Y=55`), empalmando con Fase 9B.
  3. Palais de la Légion d'Honneur (`X=-2983..-2876, Z=-35..90`): rotonda al Sena y Cour d'Honneur.
  4. Musée d'Orsay (`X=-2824..-2541, Z=-35..82`): Parvis con esculturas, fachada Beaux-Arts con 2 relojes dorados,
     bóveda acristalada de hierro y vidrio, y Gran Nave interior transitable con pedestal de esculturas y reloj central.
  5. Pont Royal (`Z=-229..-42`): puente de 5 arcos de caliza uniendo Fase 9B con Quai Voltaire.

Uso:
  python paris_notre_dame/build_phase10b_orsay_senghor.py --dry-run
  python paris_notre_dame/build_phase10b_orsay_senghor.py --live
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PARIS_DIR = Path(__file__).resolve().parent
DATA_DIR = PARIS_DIR / "data"
sys.path.insert(0, str(PARIS_DIR))

from build_phase3_paris_surroundings import NON_SOLID  # noqa: E402
from build_phase4a_arcole_space import interp_z  # noqa: E402
from build_phase9a_louvre_pyramide import BLOCK_RGB, VALID_BLOCKS  # noqa: E402
from build_phase10a_bourbon_concorde import (  # noqa: E402
    SOUTH_BANK_PTS,
    extrude_ign_buildings,
    inject_live_strips,
    rasterize_segment,
    run_bfs_3d,
    scatter_trees_and_lights,
)
from paris_coords import Y_PARVIS_TOP, Y_SEINE_BED, Y_SEINE_WATER, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

PREVIEW_PATH = PARIS_DIR / "phase10b_orsay_preview.png"

F10B_XMIN, F10B_XMAX = -3079, -2270
F10B_ZMIN, F10B_ZMAX = -229, 160

HERO_SKIP_10B = {158, 260, 322, 366}

STREET_SPECS_10B = {
    "Quai Anatole France": (7.5, 11.5),
    "Quai Valéry Giscard d'Estaing": (7.5, 11.5),
    "Quai Voltaire": (7.5, 11.5),
    "Rue de Solférino": (4.5, 7.0),
    "Rue de la Légion d'Honneur": (5.0, 8.0),
    "Rue de Lille": (4.0, 6.2),
    "Rue de Bellechasse": (4.0, 6.2),
    "Rue du Bac": (4.5, 7.2),
    "Rue des Saints-Pères": (4.5, 7.2),
    "Rue de Beaune": (3.8, 5.8),
}


def pont_royal_cx(z: float) -> float:
    return -2355.0 + (z + 258.0) * 0.05


class Phase10BOrsayBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.rs_map = {x: int(round(interp_z(x, SOUTH_BANK_PTS))) for x in range(F10B_XMIN - 4, F10B_XMAX + 5)}
        self.road_cells: set[tuple[int, int]] = set()
        self.walk_cells: set[tuple[int, int]] = set()
        self.bridge_cells: set[tuple[int, int]] = set()
        self.building_footprint: set[tuple[int, int]] = set()
        self.ign_features: list[dict[str, Any]] = json.loads(
            (DATA_DIR / "ign_bdtopo_phase10b_orsay.geojson").read_text(encoding="utf-8")
        ).get("features") or []
        self._precompute_zones()

    def _precompute_zones(self) -> None:
        osm = json.loads((DATA_DIR / "osm_phase10b_orsay.json").read_text(encoding="utf-8"))
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}
        for el in osm["elements"]:
            if el.get("type") != "way":
                continue
            tags = el.get("tags") or {}
            if not tags.get("highway"):
                continue
            spec = STREET_SPECS_10B.get(tags.get("name", ""))
            if spec is None:
                continue
            pts = [latlon_to_mc(*nodes[nid]) for nid in el.get("nodes", []) if nid in nodes]
            if len(pts) < 2:
                continue
            for a, b in zip(pts[:-1], pts[1:]):
                if max(a[0], b[0]) < F10B_XMIN - 20 or min(a[0], b[0]) > F10B_XMAX + 20:
                    continue
                if max(a[1], b[1]) < F10B_ZMIN - 20 or min(a[1], b[1]) > F10B_ZMAX + 20:
                    continue
                rasterize_segment(
                    a[0], a[1], b[0], b[1], spec[0], spec[1],
                    self.road_cells, self.walk_cells, F10B_XMIN, F10B_XMAX, F10B_ZMIN, F10B_ZMAX,
                )

        # Paseo ribereño continuo + Parvis del Musée d'Orsay (`Z=-64..-35`)
        for x in range(F10B_XMIN, F10B_XMAX + 1):
            rs = self.rs_map[x]
            for dz in range(1, 22):
                z = rs + dz
                if F10B_ZMIN <= z <= F10B_ZMAX:
                    if 6 <= dz <= 16:
                        self.road_cells.add((x, z))
                    else:
                        self.walk_cells.add((x, z))
        for x in range(-2828, -2538):
            for z in range(-63, -34):
                self.walk_cells.add((x, z))
        self.walk_cells -= self.road_cells

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque invalido: {block}")
        if not (F10B_XMIN <= x <= F10B_XMAX and F10B_ZMIN <= z <= F10B_ZMAX and 45 <= y <= 130):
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
        rs = self.rs_map.get(x, -66)
        if z < rs and (x, z) not in self.bridge_cells:
            if y <= Y_SEINE_BED:
                return "minecraft:gravel"
            if y <= Y_SEINE_WATER:
                return "minecraft:water"
            return "minecraft:air"
        if y <= Y_PARVIS_TOP:
            return "minecraft:cobblestone" if y == Y_PARVIS_TOP else "minecraft:stone"
        return "minecraft:air"

    def is_walkable_at(self, x: int, feet_y: int, z: int) -> bool:
        if self.get_block(x, feet_y - 1, z) in NON_SOLID:
            return False
        return self.get_block(x, feet_y, z) == "minecraft:air" and self.get_block(x, feet_y + 1, z) == "minecraft:air"

    def build_wave1_seine_senghor_and_pont_royal(self) -> None:
        """Excava el Sena, construye Port de Solférino, Passerelle Léopold-Sédar-Senghor (acero/madera) y Pont Royal (5 arcos)."""
        w = "Wave1_Sena_Passerelle_Senghor_y_Pont_Royal"

        for s40 in range(F10B_XMIN, F10B_XMAX + 1, 40):
            s40_end = min(F10B_XMAX, s40 + 39)
            for sx0 in range(s40, s40_end + 1, 10):
                sx1 = min(s40_end, sx0 + 9)
                rs_min = min(self.rs_map[x] for x in range(sx0, sx1 + 1))
                rs_max = max(self.rs_map[x] for x in range(sx0, sx1 + 1))
                if F10B_ZMIN <= rs_min - 1:
                    self.fill_boxes.append((sx0, 53, F10B_ZMIN, sx1, 63, rs_min - 1, "minecraft:air"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED + 1, F10B_ZMIN, sx1, Y_SEINE_WATER, rs_min - 1, "minecraft:water"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED, F10B_ZMIN, sx1, Y_SEINE_BED, rs_min - 1, "minecraft:gravel"))
                if rs_max + 1 <= F10B_ZMAX:
                    self.fill_boxes.append((sx0, Y_PARVIS_TOP, rs_max + 1, sx1, Y_PARVIS_TOP, F10B_ZMAX, "minecraft:cobblestone"))

                for x in range(sx0, sx1 + 1):
                    rs = self.rs_map[x]
                    for z in range(max(F10B_ZMIN, rs_min), rs):
                        for y in range(53, 64):
                            self.set_block(w, x, y, z, "minecraft:air")
                        for y in range(Y_SEINE_BED + 1, Y_SEINE_WATER + 1):
                            self.set_block(w, x, y, z, "minecraft:water")
                        self.set_block(w, x, Y_SEINE_BED, z, "minecraft:gravel")
                    # Port de Solférino inferior (`Y=55`) hasta X=-2440
                    if x <= -2440:
                        for dz in range(1, 9):
                            pz = rs - dz
                            self.set_block(w, x, 54, pz, "minecraft:stone_bricks")
                            self.set_block(w, x, 55, pz, "minecraft:smooth_sandstone" if dz == 8 else "minecraft:andesite")
                    is_bridge_gap = (-2996 <= x <= -2987) or (abs(x - pont_royal_cx(rs)) <= 6.5)
                    for y in range(53, Y_PARVIS_TOP + 1):
                        self.set_block(w, x, y, rs, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                    if not is_bridge_gap:
                        self.set_block(w, x, 64, rs, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")

        # 1. PASSERELLE LÉOPOLD-SÉDAR-SENGHOR (`X=-2996..-2987, Z=-229..-48`, arco sin pilar central)
        for z in range(F10B_ZMIN, -47):
            # Fase 9B termina en Z=-230 a Y=65. Sube a Y=67 en centro Z=-150 y desciende a Y=63 en Quai (-68..-48)
            if z <= -88:
                u = (z - (-158.0)) / 72.0
                deck_y = int(round(65.0 + 2.0 * max(0.0, 1.0 - u * u)))
            elif z <= -66:
                t = (-66 - z) / 22.0
                deck_y = int(round(63.0 + 2.0 * t))
            else:
                deck_y = 63
            # Arcos gemelos laterales de acero oscuro (`Y = 54 .. 70`, más altos a mitad del vano)
            arch_top = int(round(56.0 + 13.0 * max(0.0, math.sin(max(0.0, min(math.pi, (z - (-245.0)) / 180.0 * math.pi))))))
            arch_bot = max(54, arch_top - 2)
            for x in range(-2997, -2986):
                self.bridge_cells.add((x, z))
                is_rib = x in (-2997, -2987)
                is_edge = x in (-2996, -2988)
                if is_rib:
                    if -230 <= z <= -70:
                        for ay in range(arch_bot, arch_top + 1):
                            self.set_block(w, x, ay, z, "minecraft:deepslate_bricks")
                    continue
                self.set_block(w, x, deck_y, z, "minecraft:polished_basalt" if is_edge else "minecraft:spruce_planks")
                self.set_block(w, x, deck_y + 1, z, "minecraft:iron_bars" if is_edge else "minecraft:air")
                if z % 24 == 0 and is_edge:
                    self.set_block(w, x, deck_y + 2, z, "minecraft:lantern")
            # Rampa inferior de madera hacia Port de Solférino (`Y=55`, en flanco Este `X=-2986..-2984, Z=-116..-72`)
            if -116 <= z <= -72:
                ry = int(round(55.0 + (z - (-116)) / 44.0 * (deck_y - 55.0)))
                for rx in (-2986, -2985):
                    self.bridge_cells.add((rx, z))
                    self.set_block(w, rx, ry, z, "minecraft:spruce_planks")
                    self.set_block(w, rx, ry + 1, z, "minecraft:air")

        # 2. PONT ROYAL (`Z=-229..-42`, 5 arcos reales de caliza dorada + tajamares triangulares)
        arches_pr = [(-228, -198), (-190, -158), (-150, -118), (-110, -80), (-74, -67)]
        for z in range(F10B_ZMIN, -41):
            cx = pont_royal_cx(z)
            deck_y = 64 if z <= -66 else 63
            arch_under = None
            for za0, za1 in arches_pr:
                if za0 <= z <= za1:
                    u = (z - 0.5 * (za0 + za1)) / (0.5 * (za1 - za0))
                    arch_under = int(round(53.0 + 9.0 * math.sqrt(max(0.0, 1.0 - u * u))))
                    break
            for x in range(int(cx - 8), int(cx + 9)):
                if abs(x - cx) > 6.5:
                    continue
                self.bridge_cells.add((x, z))
                is_edge = abs(x - cx) >= 5.2
                self.set_block(w, x, deck_y, z, "minecraft:smooth_sandstone" if is_edge else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone"))
                self.set_block(w, x, deck_y + 1, z, "minecraft:sandstone_wall" if is_edge else "minecraft:air")
                if z < self.rs_map.get(x, -66):
                    if arch_under is None:
                        for y in range(Y_SEINE_BED if is_edge else Y_SEINE_WATER, deck_y):
                            self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                    else:
                        for y in range(arch_under, deck_y):
                            self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if y == arch_under else "minecraft:cut_sandstone")

        # Calles y aceras OSM
        for x, z in self.walk_cells:
            if z <= self.rs_map.get(x, -66):
                continue
            is_curb = any((x + dx, z + dz) in self.road_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if is_curb or (x + z) % 4 == 0:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:cut_sandstone" if is_curb else "minecraft:smooth_sandstone")
        for x, z in self.road_cells:
            if z <= self.rs_map.get(x, -66):
                continue
            if (x + z) % 3 == 0:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite")

    def build_wave2_musee_orsay_and_legion_honneur(self) -> None:
        """
        Wave 2:
          - Palais de la Légion d'Honneur (`X=-2983..-2876, Z=-35..90`) con rotonda fluvial y Cour d'Honneur.
          - Musée d'Orsay (`X=-2824..-2541, Z=-35..82`): fachada estación Beaux-Arts,
            dos relojes gigantes dorados (`X=-2746` y `X=-2618`), bóveda acristalada semicircular
            (`Y=82..94`) y Gran Nave abierta transitable con esculturas y reloj interior.
        """
        w = "Wave2_Musee_Orsay_y_Legion_Honneur"

        # 1. PALAIS DE LA LÉGION D'HONNEUR (`X=-2983..-2876, Z=-34..88`)
        for x in range(-2983, -2875):
            for z in range(-34, 89):
                self.building_footprint.add((x, z))
                dx = x - (-2930)
                in_rotonda = (-34 <= z <= -12) and (dx * dx + (z - (-12)) ** 2 <= 18 * 18)
                in_main = (-12 <= z <= 78) and (abs(dx) <= 44)
                in_cour = (-4 <= z <= 52) and (abs(dx) <= 22)
                if not (in_rotonda or in_main):
                    continue
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if (x + z) % 2 else "minecraft:quartz_bricks")
                if in_cour:
                    continue
                is_edge = (
                    (in_rotonda and dx * dx + (z - (-12)) ** 2 >= 16 * 16)
                    or (in_main and (abs(dx) in (43, 44) or z in (-12, 78)))
                    or (abs(dx) == 23 and -4 <= z <= 52)
                )
                is_gate = z in (52, 78) and abs(dx) <= 4
                self.set_block(w, x, 79, z, "minecraft:deepslate_tiles")
                if is_edge and not is_gate:
                    for y in range(64, 79):
                        ry = y - 64
                        is_win = ry in (2, 3, 4, 8, 9, 10) and ((x + z) % 4 in (1, 2))
                        self.set_block(w, x, y, z, "minecraft:white_stained_glass" if is_win else ("minecraft:quartz_bricks" if ry in (0, 6, 14) else "minecraft:smooth_sandstone"))

        # 2. PARVIS DEL MUSÉE D'ORSAY + 6 ESTATUAS DE LOS CONTINENTES / ANIMALES (`Z=-48`)
        for x in range(-2824, -2540):
            for z in range(-62, -34):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if (x % 8 and z % 8) else "minecraft:cut_sandstone")
        for sx in (-2790, -2746, -2702, -2662, -2618, -2574):
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    self.set_block(w, sx + dx, 64, -48 + dz, "minecraft:polished_basalt")
                    self.set_block(w, sx + dx, 65, -48 + dz, "minecraft:cut_sandstone")
            for y in range(66, 70):
                self.set_block(w, sx, y, -48, "minecraft:gold_block" if sx in (-2702, -2662) else "minecraft:oxidized_copper")

        # 3. MUSÉE D'ORSAY (`X=-2824..-2541, Z=-35..82`, 284x118 bloques a escala 1.5:1)
        OX0, OX1 = -2824, -2541
        OZ0, OZ1 = -34, 80
        for x in range(OX0, OX1 + 1):
            for z in range(OZ0, OZ1 + 1):
                self.building_footprint.add((x, z))
                is_west_pav = (x <= -2790)
                is_east_pav = (x >= -2574)
                in_nave = (-2789 <= x <= -2575) and (-24 <= z <= 34)
                is_perimeter = x in (OX0, OX1) or z in (OZ0, OZ1)
                is_door_north = z == OZ0 and (abs(x - (-2798)) <= 5 or abs(x - (-2682)) <= 6 or abs(x - (-2566)) <= 5)
                is_door_west = x == OX0 and (8 <= z <= 22)

                # Suelo interior de la Gran Nave (`smooth_sandstone` + pasillo esculturas central)
                if z == 4 and (-2778 <= x <= -2586):
                    floor_blk = "minecraft:quartz_bricks"
                elif in_nave:
                    floor_blk = "minecraft:smooth_sandstone" if (x % 6 and z % 6) else "minecraft:cut_sandstone"
                else:
                    floor_blk = "minecraft:smooth_sandstone"
                self.set_block(w, x, Y_PARVIS_TOP, z, floor_blk)

                # Fachadas exteriores de estación Beaux-Arts (`Y = 64..88`)
                eave_h = 90 if (is_west_pav or is_east_pav) else 87
                if is_perimeter:
                    for y in range(64, eave_h + 1):
                        ry = y - 64
                        if (is_door_north or is_door_west) and ry <= 7:
                            self.set_block(w, x, y, z, "minecraft:air")
                            continue
                        # Ventanales monumentales en arco de la estación (`Z=OZ0` mirando al Sena)
                        bay_pos = (x - OX0) % 14
                        in_arch_col = (4 <= bay_pos <= 10) if z in (OZ0, OZ1) else ((z - OZ0) % 12 in range(3, 9))
                        arch_dx = abs(bay_pos - 7)
                        is_arch_win = in_arch_col and (4 <= ry <= int(18 - arch_dx * arch_dx * 0.6))
                        if ry in (0, 1, 20, eave_h - 64):
                            self.set_block(w, x, y, z, "minecraft:chiseled_sandstone")
                        elif is_arch_win:
                            self.set_block(w, x, y, z, "minecraft:tinted_glass" if ry >= 14 else "minecraft:light_blue_stained_glass")
                        else:
                            self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if (ry % 3) else "minecraft:cut_sandstone")

                # Cubierta: Bóveda semicircular de hierro y cristal sobre la Gran Nave (`Z=-24..34`)
                if in_nave:
                    u = (z - 5.0) / 29.0  # -1 .. +1
                    vault_y = int(round(84.0 + 11.0 * math.sqrt(max(0.0, 1.0 - u * u))))
                    is_rib = (x - (-2788)) % 14 in (0, 1)
                    if is_rib:
                        self.set_block(w, x, vault_y, z, "minecraft:deepslate_bricks")
                        self.set_block(w, x, vault_y - 1, z, "minecraft:polished_basalt")
                    else:
                        self.set_block(w, x, vault_y, z, "minecraft:white_stained_glass")
                    if x % 28 == 0 and abs(z - 5) <= 6 and vault_y >= 94:
                        self.set_block(w, x, vault_y - 1, z, "minecraft:sea_lantern")
                elif z <= OZ1:
                    # Techos de mansarda en los pabellones y crujías laterales
                    roof_y = 92 if (is_west_pav or is_east_pav) else 86
                    if is_west_pav or is_east_pav or z >= 35 or z <= -25:
                        dist_e = min(abs(x - OX0), abs(x - OX1), abs(z - OZ0), abs(z - OZ1))
                        dy_r = min(5, dist_e // 2)
                        self.set_block(w, x, min(97, roof_y + dy_r), z, "minecraft:gold_block" if (dy_r == 5 and (x + z) % 4 == 0) else "minecraft:deepslate_tiles")

        # DOS RELOJES GIGANTES DORADOS EN LA FACHADA DEL SENA (`X=-2746` y `X=-2618`, `Z=-35..-34, Y=78..88`)
        for clk_x in (-2746, -2618):
            cy = 82
            for dx in range(-6, 7):
                for dy in range(-6, 7):
                    r = math.hypot(dx, dy)
                    if 4.6 <= r <= 6.2:
                        self.set_block(w, clk_x + dx, cy + dy, OZ0 - 1, "minecraft:gold_block")
                    elif r < 4.6:
                        is_hand = (dx == 0 and dy >= 0) or (dy == 0 and dx >= 0)
                        self.set_block(
                            w, clk_x + dx, cy + dy, OZ0 - 1,
                            "minecraft:polished_basalt" if is_hand else ("minecraft:sea_lantern" if r <= 1.2 else "minecraft:smooth_quartz"),
                        )

        # INTERIOR DE LA GRAN NAVE: Plintos con esculturas de mármol y bronce (`Z=-2..10`) + Reloj interior (`X=-2682`)
        for sx in range(-2776, -2586, 16):
            for dz in (-4, 12):
                for px in (-1, 0, 1):
                    for pz in (-1, 0, 1):
                        self.set_block(w, sx + px, 64, dz + pz, "minecraft:quartz_bricks")
                self.set_block(w, sx, 65, dz, "minecraft:smooth_quartz" if (sx // 16) % 2 else "minecraft:oxidized_copper")
                self.set_block(w, sx, 66, dz, "minecraft:smooth_quartz")
        # Reloj suspendido central de la estación en testero Este (`X=-2582, Y=82, Z=5`)
        for dy in range(-4, 5):
            for dz in range(-4, 5):
                r = math.hypot(dy, dz)
                if 3.4 <= r <= 4.6:
                    self.set_block(w, -2580, 82 + dy, 5 + dz, "minecraft:gold_block")
                elif r < 3.4:
                    self.set_block(w, -2580, 82 + dy, 5 + dz, "minecraft:polished_basalt" if (dy == 0 and dz >= 0) or (dz == 0 and dy >= 0) else "minecraft:glowstone")

    def build_wave3_ign_surroundings_and_trees(self) -> dict[str, Any]:
        w = "Wave3_Entorno_IGN_Orsay_y_Arboles"
        bldgs = extrude_ign_buildings(
            self, w, self.ign_features, HERO_SKIP_10B,
            F10B_XMIN, F10B_XMAX, F10B_ZMIN, F10B_ZMAX,
            self.rs_map, self.road_cells, self.building_footprint,
        )
        trees, lights = scatter_trees_and_lights(
            self, w, "paris_trees_phase10b.json", "paris_lights_phase10b.json",
            F10B_XMIN, F10B_XMAX, F10B_ZMIN, F10B_ZMAX,
            self.rs_map, self.road_cells, self.building_footprint,
        )
        return {"buildings": bldgs, "trees": trees, "lights": lights, "total_voxels": len(self.voxels)}

    def build_all(self) -> dict[str, Any]:
        self.build_wave1_seine_senghor_and_pont_royal()
        self.build_wave2_musee_orsay_and_legion_honneur()
        return self.build_wave3_ign_surroundings_and_trees()

    def verify_bfs_3d(self) -> tuple[bool, dict[str, Any]]:
        start = (-2992, 65, -229)  # Empalme Passerelle Senghor con Fase 9B
        targets = {
            "Passerelle_Senghor_Centro": (-2992, 67, -150),
            "Passerelle_Senghor_RiveGauche": (-2992, 64, -52),
            "Legion_Honneur_Cour": (-2930, 64, 25),
            "Orsay_Parvis_Estatuas": (-2682, 64, -46),
            "Orsay_Gran_Nave_Interior": (-2682, 64, 4),
            "Orsay_Este_Quai": (-2555, 64, -46),
            "Pont_Royal_RiveGauche": (-2345, 64, -55),
            "Pont_Royal_Norte_Empalme": (-2354, 64, -225),
        }
        return run_bfs_3d(self, start, targets, F10B_XMIN, F10B_XMAX, F10B_ZMIN, F10B_ZMAX)

    def generate_preview_png(self, bfs: dict[str, Any], counts: dict[str, Any]) -> Path:
        w_b = F10B_XMAX - F10B_XMIN + 1
        h_b = F10B_ZMAX - F10B_ZMIN + 1
        top = np.zeros((h_b, w_b, 3), dtype=np.uint8)
        for z in range(F10B_ZMIN, F10B_ZMAX + 1):
            iz = z - F10B_ZMIN
            for x in range(F10B_XMIN, F10B_XMAX + 1):
                ix = x - F10B_XMIN
                top_rgb = None
                for y in range(106, 62, -1):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        top_rgb = BLOCK_RGB.get(blk, (180, 175, 160))
                        break
                if top_rgb is None:
                    rs = self.rs_map.get(x, -66)
                    if z < rs and (x, z) not in self.bridge_cells:
                        top_rgb = (24, 62, 108)
                    elif (x, z) in self.road_cells:
                        top_rgb = (88, 92, 98)
                    elif (x, z) in self.walk_cells:
                        top_rgb = (182, 168, 138)
                    else:
                        top_rgb = (128, 126, 118)
                top[iz, ix] = top_rgb

        top_im = Image.fromarray(top).resize((w_b * 2, h_b * 2), Image.Resampling.NEAREST)
        canvas = Image.new("RGB", (top_im.width + 760, max(top_im.height + 150, 920)), (16, 20, 28))
        canvas.paste(top_im, (40, 110))
        draw = ImageDraw.Draw(canvas)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 24)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 17)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 14)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        draw.rectangle([38, 108, 40 + top_im.width + 2, 110 + top_im.height + 2], outline=(90, 140, 195), width=2)
        for nm, info in bfs["targets"].items():
            tx, _, tz = info["pos"]
            cx_d = 40 + (tx - F10B_XMIN) * 2
            cy_d = 110 + (tz - F10B_ZMIN) * 2
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 7, cy_d - 7), nm, fill=(245, 250, 255), font=f_sm)

        # Alzado Norte de Musée d'Orsay (`X=-2826..-2540, Y=62..100`) mostrando los 2 relojes gigantes y bóveda
        rx0, rx1, ry0, ry1 = -2826, -2540, 62, 100
        el = np.zeros((ry1 - ry0 + 1, rx1 - rx0 + 1, 3), dtype=np.uint8)
        el[:, :] = (18, 26, 38)
        for x in range(rx0, rx1 + 1):
            for y in range(ry0, ry1 + 1):
                for z in range(-36, 15):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        el[ry1 - y, x - rx0] = BLOCK_RGB.get(blk, (215, 200, 165))
                        break
        el_im = Image.fromarray(el).resize(((rx1 - rx0 + 1) * 2, (ry1 - ry0 + 1) * 8), Image.Resampling.NEAREST)
        rx = 40 + top_im.width + 30
        canvas.paste(el_im, (rx, 140))
        draw.rectangle([rx - 2, 138, rx + el_im.width + 2, 140 + el_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((rx, 114), "Alzado Norte Musée d'Orsay (2 Relojes Dorados + Bóveda + Pabellones)", fill=(245, 210, 120), font=f_sm)

        draw.text((40, 18), "PARIS MONUMENTAL (1.5:1) — FASE 10B: PASSERELLE SENGHOR, LÉGION D'HONNEUR, MUSÉE D'ORSAY & PONT ROYAL", fill=(248, 232, 182), font=f_hdr)
        draw.text((40, 50), f"Edificios IGN: {counts['buildings']} (+Orsay/Légion) | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}", fill=(135, 220, 250), font=f_sub)
        canvas.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase10BOrsayBuilder) -> int:
    return inject_live_strips(
        builder,
        F10B_XMIN,
        F10B_XMAX,
        F10B_ZMIN,
        F10B_ZMAX,
        (
            "Wave1_Sena_Passerelle_Senghor_y_Pont_Royal",
            "Wave2_Musee_Orsay_y_Legion_Honneur",
            "Wave3_Entorno_IGN_Orsay_y_Arboles",
        ),
        label="FASE 10B",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 10B: Passerelle Senghor, Musée d'Orsay & Pont Royal.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true")
    grp.add_argument("--live", action="store_true")
    args = parser.parse_args()

    builder = Phase10BOrsayBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)
    print("=" * 80)
    print(f"FASE 10B OFFLINE VALIDADA | Edificios IGN: {counts['buildings']} | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:30s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)
    if not all_ok:
        raise RuntimeError("Fallo BFS 3D en Fase 10B.")
    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
