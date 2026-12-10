#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (escala 1.5:1) — Fase 10C:
  1. Sena Sur + Quai Voltaire, Quai Malaquais y Quai de Conti con Bouquinistes verdes ribereños.
  2. Pont du Carrousel (`Z=-239..-32`, 3 grandes arcos + pilonas obelisco) enlazando Fase 9A.
  3. Pont des Arts (`Z=-239..-106`, 7 arcos de hierro fundido oscuro + pasarela de madera y bancos) enlazando Fase 9A.
  4. Institut de France (`X=-1555..-1270, Z=-105..132`): Place de l'Institut semicircular, alas cóncavas barrocas,
     pórtico corintio con frontón dorado y monumental cúpula ovalada acanalada (`La Coupole`, Y=64..103).
  5. École des Beaux-Arts (`X=-1830..-1645, Z=-27..170`) + tejido urbano IGN + empalme exacto Fase 7B (`X=-1260`).

Uso:
  python paris_notre_dame/build_phase10c_institut_pont_arts.py --dry-run
  python paris_notre_dame/build_phase10c_institut_pont_arts.py --live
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

PREVIEW_PATH = PARIS_DIR / "phase10c_institut_preview.png"

F10C_XMIN, F10C_XMAX = -2269, -1261
F10C_ZMIN, F10C_ZMAX = -239, 170

INSTITUT_CX, INSTITUT_CZ = -1450, -46
HERO_SKIP_10C = {26, 30, 99, 100, 226, 296, 373, 374, 375, 376, 428, 429, 430, 433}

STREET_SPECS_10C = {
    "Quai Voltaire": (7.5, 11.5),
    "Quai Malaquais": (7.5, 11.5),
    "Quai de Conti": (7.5, 11.5),
    "Place de l'Institut": (9.0, 14.0),
    "Rue des Saints-Pères": (4.5, 7.2),
    "Rue Bonaparte": (4.8, 7.6),
    "Rue de Seine": (4.5, 7.2),
    "Rue Mazarine": (4.2, 6.8),
    "Rue des Beaux-Arts": (3.8, 6.0),
    "Rue Guénégaud": (3.8, 5.8),
    "Rue de Nevers": (3.2, 5.0),
    "Impasse de Conti": (3.5, 5.5),
    "Rue Jacques Callot": (3.8, 6.0),
}


def pont_arts_cx(z: float) -> float:
    t = (z - (-368.0)) / 226.0
    return -1483.0 + t * 23.0


class Phase10CInstitutBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.rs_map = {x: int(round(interp_z(x, SOUTH_BANK_PTS))) for x in range(F10C_XMIN - 4, F10C_XMAX + 5)}
        self.road_cells: set[tuple[int, int]] = set()
        self.walk_cells: set[tuple[int, int]] = set()
        self.bridge_cells: set[tuple[int, int]] = set()
        self.building_footprint: set[tuple[int, int]] = set()
        self.ign_features: list[dict[str, Any]] = json.loads(
            (DATA_DIR / "ign_bdtopo_phase10c_institut.geojson").read_text(encoding="utf-8")
        ).get("features") or []
        self._precompute_zones()

    def _precompute_zones(self) -> None:
        osm = json.loads((DATA_DIR / "osm_phase10c_institut.json").read_text(encoding="utf-8"))
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}
        for el in osm["elements"]:
            if el.get("type") != "way":
                continue
            tags = el.get("tags") or {}
            if not tags.get("highway"):
                continue
            spec = STREET_SPECS_10C.get(tags.get("name", ""))
            if spec is None:
                continue
            pts = [latlon_to_mc(*nodes[nid]) for nid in el.get("nodes", []) if nid in nodes]
            if len(pts) < 2:
                continue
            for a, b in zip(pts[:-1], pts[1:]):
                if max(a[0], b[0]) < F10C_XMIN - 20 or min(a[0], b[0]) > F10C_XMAX + 20:
                    continue
                if max(a[1], b[1]) < F10C_ZMIN - 20 or min(a[1], b[1]) > F10C_ZMAX + 20:
                    continue
                rasterize_segment(
                    a[0], a[1], b[0], b[1], spec[0], spec[1],
                    self.road_cells, self.walk_cells, F10C_XMIN, F10C_XMAX, F10C_ZMIN, F10C_ZMAX,
                )

        # Paseo continuo Quai Voltaire -> Malaquais -> Conti + Place de l'Institut
        for x in range(F10C_XMIN, F10C_XMAX + 1):
            rs = self.rs_map[x]
            for dz in range(1, 22):
                z = rs + dz
                if F10C_ZMIN <= z <= F10C_ZMAX:
                    if 6 <= dz <= 16:
                        self.road_cells.add((x, z))
                    else:
                        self.walk_cells.add((x, z))
        for x in range(-1535, -1365):
            for z in range(max(self.rs_map[x] + 1, -118), -58):
                self.walk_cells.add((x, z))
        self.walk_cells -= self.road_cells

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque invalido: {block}")
        if not (F10C_XMIN <= x <= F10C_XMAX and F10C_ZMIN <= z <= F10C_ZMAX and 45 <= y <= 130):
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
        rs = self.rs_map.get(x, -80)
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

    def build_wave1_seine_carrousel_and_pont_des_arts(self) -> None:
        """
        Wave 1: Excava el Sena Sur hasta X=-1261 (empalme 7B), construye Quai Voltaire/Malaquais/Conti
        con bouquinistes verdes, Pont du Carrousel (3 grandes arcos) y Pont des Arts (7 arcos hierro/madera).
        """
        w = "Wave1_Sena_Pont_Carrousel_Pont_Arts_y_Bouquinistes"

        for s40 in range(F10C_XMIN, F10C_XMAX + 1, 40):
            s40_end = min(F10C_XMAX, s40 + 39)
            for sx0 in range(s40, s40_end + 1, 10):
                sx1 = min(s40_end, sx0 + 9)
                rs_min = min(self.rs_map[x] for x in range(sx0, sx1 + 1))
                rs_max = max(self.rs_map[x] for x in range(sx0, sx1 + 1))
                if F10C_ZMIN <= rs_min - 1:
                    self.fill_boxes.append((sx0, 53, F10C_ZMIN, sx1, 63, rs_min - 1, "minecraft:air"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED + 1, F10C_ZMIN, sx1, Y_SEINE_WATER, rs_min - 1, "minecraft:water"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED, F10C_ZMIN, sx1, Y_SEINE_BED, rs_min - 1, "minecraft:gravel"))
                if rs_max + 1 <= F10C_ZMAX:
                    self.fill_boxes.append((sx0, Y_PARVIS_TOP, rs_max + 1, sx1, Y_PARVIS_TOP, F10C_ZMAX, "minecraft:cobblestone"))

                for x in range(sx0, sx1 + 1):
                    rs = self.rs_map[x]
                    for z in range(max(F10C_ZMIN, rs_min), rs):
                        for y in range(53, 64):
                            self.set_block(w, x, y, z, "minecraft:air")
                        for y in range(Y_SEINE_BED + 1, Y_SEINE_WATER + 1):
                            self.set_block(w, x, y, z, "minecraft:water")
                        self.set_block(w, x, Y_SEINE_BED, z, "minecraft:gravel")
                    is_bridge_gap = (-1999 <= x <= -1980) or (abs(x - pont_arts_cx(rs)) <= 4.6)
                    for y in range(53, Y_PARVIS_TOP + 1):
                        self.set_block(w, x, y, rs, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                    if not is_bridge_gap:
                        self.set_block(w, x, 64, rs, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")

                    # Puestos verdes de Bouquinistes de París en el pretil ribereño (`X = -2250..-1290`, cada 22 bloques)
                    if not is_bridge_gap and -2250 <= x <= -1290 and (x % 22 in (0, 1, 2)):
                        bz = rs + 1
                        if -2250 <= x and bz <= F10C_ZMAX:
                            self.set_block(w, x, 64, bz, "minecraft:bookshelf" if x % 22 == 1 else "minecraft:green_terracotta")
                            self.set_block(w, x, 65, bz, "minecraft:green_terracotta")

        # 1. PONT DU CARROUSEL (`X = -1999..-1980, Z = -239..-32` enlazando Fase 9A en Z=-240 a Y=64)
        arches_car = [(-236, -184), (-174, -120), (-110, -70)]
        for z in range(F10C_ZMIN, -31):
            deck_y = 64 if z <= -66 else 63
            arch_under = None
            for za0, za1 in arches_car:
                if za0 <= z <= za1:
                    u = (z - 0.5 * (za0 + za1)) / (0.5 * (za1 - za0))
                    arch_under = int(round(53.0 + 9.0 * math.sqrt(max(0.0, 1.0 - u * u))))
                    break
            for x in range(-1999, -1979):
                self.bridge_cells.add((x, z))
                is_edge = x in (-1999, -1980)
                self.set_block(w, x, deck_y, z, "minecraft:smooth_sandstone" if is_edge else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone"))
                self.set_block(w, x, deck_y + 1, z, "minecraft:sandstone_wall" if is_edge else "minecraft:air")
                if z < self.rs_map.get(x, -68):
                    if arch_under is None:
                        for y in range(Y_SEINE_BED if is_edge else Y_SEINE_WATER, deck_y):
                            self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                    else:
                        for y in range(arch_under, deck_y):
                            self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if y == arch_under else "minecraft:cut_sandstone")
            # Cuatro pilonas luminosas características en los estribos Sur del Carrousel
            if z in (-70, -69):
                for px in (-2000, -1979):
                    for py in range(65, 76):
                        self.set_block(w, px, py, z, "minecraft:sea_lantern" if py >= 73 else "minecraft:smooth_quartz")

        # 2. PONT DES ARTS (`Z = -239..-106`, 7 arcos de hierro fundido oscuro + pasarela de madera + bancos + farolas)
        arches_arts = [
            (-238, -221), (-217, -200), (-196, -179),
            (-175, -158), (-154, -137), (-133, -120),
        ]
        for z in range(F10C_ZMIN, -105):
            cx = pont_arts_cx(z)
            # En Z=-240 Fase 9A termina a Y=65; desciende suavemente 65 -> 64 -> 63 al aterrizar en Place de l'Institut
            if z <= -150:
                deck_y = 65
            elif z <= -120:
                deck_y = 64
            else:
                deck_y = 63
            arch_under = None
            for za0, za1 in arches_arts:
                if za0 <= z <= za1:
                    u = (z - 0.5 * (za0 + za1)) / (0.5 * (za1 - za0))
                    arch_under = int(round(54.0 + 9.0 * math.sqrt(max(0.0, 1.0 - u * u))))
                    break
            for x in range(int(cx - 5), int(cx + 6)):
                if abs(x - cx) > 4.6:
                    continue
                self.bridge_cells.add((x, z))
                is_rail = abs(x - cx) >= 3.8
                self.set_block(w, x, deck_y, z, "minecraft:polished_basalt" if is_rail else "minecraft:spruce_planks")
                self.set_block(w, x, deck_y + 1, z, "minecraft:iron_bars" if is_rail else "minecraft:air")
                if z < self.rs_map.get(x, -116):
                    if arch_under is None:
                        # Pilas esbeltas de piedra bajo arcos
                        for y in range(Y_SEINE_BED, deck_y):
                            self.set_block(w, x, y, z, "minecraft:stone_bricks")
                    elif is_rail:
                        # Arcos metálicos oscuros y celosía abierta (`iron_bars` en enjutas)
                        self.set_block(w, x, arch_under, z, "minecraft:deepslate_bricks")
                        for y in range(arch_under + 1, deck_y):
                            self.set_block(w, x, y, z, "minecraft:iron_bars" if (y + z) % 2 else "minecraft:polished_basalt")
            if z % 18 == 0:
                for side in (-4, 4):
                    lx = int(round(cx + side))
                    self.set_block(w, lx, deck_y + 2, z, "minecraft:iron_bars")
                    self.set_block(w, lx, deck_y + 3, z, "minecraft:sea_lantern")

        # Calles y aceras OSM + cuadrícula Place de l'Institut (solo bordillos e Institut sobre base /fill)
        for x, z in self.walk_cells:
            if z <= self.rs_map.get(x, -80):
                continue
            is_curb = any((x + dx, z + dz) in self.road_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if is_curb or (-1555 <= x <= -1350 and z <= -58):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:cut_sandstone" if is_curb else "minecraft:smooth_sandstone")
        for x, z in self.road_cells:
            if z <= self.rs_map.get(x, -80):
                continue
            if (x + z) % 6 == 0:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite")

    def build_wave2_institut_de_france_and_beaux_arts(self) -> None:
        """
        Wave 2:
          - Institut de France (`X=-1555..-1275, Z=-105..132`): alas cóncavas barrocas en semicírculo,
            pabellones de esquina en pizarra, pórtico corintio hexástilo con frontón y La Coupole
            acanalada en pizarra + nervios de oro y linterna (`Y=64..103`) con rotonda interior transitable.
          - École des Beaux-Arts (`X=-1830..-1645, Z=-27..170`): Cour d'Honneur y Palais des Études.
        """
        w = "Wave2_Institut_de_France_La_Coupole_y_Beaux_Arts"

        # 1. INSTITUT DE FRANCE — PLACE DE L'INSTITUT + ROTONDA & LA COUPOLA (`cx=-1450, cz=-46`)
        for x in range(-1555, -1272):
            for z in range(-106, 128):
                # Envolver las alas barrocas reales según el arco de Quai de Conti (Z_wall curva hacia atrás en centro)
                dx = x - INSTITUT_CX
                # Límite norte cóncavo: -66 en centro (`|dx|<=25`), avanzando hacia -98 en flanco Oeste y -102 en flanco Este
                arc_north = -66.0 - min(34.0, (dx * dx) / 260.0)
                if z < arc_north:
                    continue
                if x < -1480 and z > 10:
                    continue
                if x >= -1350 and z > 105:
                    continue
                if abs(dx) > 105 and z > 60:
                    continue
                self.building_footprint.add((x, z))
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if (x % 4 and z % 4) else "minecraft:cut_sandstone")

        # Rotonda / Capilla Mazarino (`La Coupole`, `r <= 18` en centro `(-1450, -46)`)
        for dx in range(-19, 20):
            for dz in range(-19, 20):
                x, z = INSTITUT_CX + dx, INSTITUT_CZ + dz
                r = math.hypot(dx, dz)
                if r > 18.5:
                    continue
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_quartz" if (x + z) % 2 == 0 else "minecraft:polished_andesite")
                is_north_door = (dz <= -11 and abs(dx) <= 4)
                if r <= 12.5 and not is_north_door:
                    # Gradas semicirculares interiores de los Académicos
                    if dz >= 2 and 7.5 <= r <= 11.5:
                        self.set_block(w, x, 64, z, "minecraft:red_terracotta")
                        if r >= 9.8:
                            self.set_block(w, x, 65, z, "minecraft:red_terracotta")
                elif 12.5 < r <= 15.8:
                    # Muro cilíndrico & tambor clásico (`Y=64..88`)
                    for y in range(64, 89):
                        if is_north_door and y <= 72:
                            self.set_block(w, x, y, z, "minecraft:air")
                            continue
                        ang = math.atan2(dz, dx)
                        is_win = (80 <= y <= 85 or 67 <= y <= 73) and (abs(math.sin(ang * 8.0)) > 0.78)
                        self.set_block(w, x, y, z, "minecraft:white_stained_glass" if is_win else ("minecraft:quartz_bricks" if y in (77, 88) else "minecraft:smooth_sandstone"))

                # BÓVEDA OVALADA DE LA COUPOLA (`r <= 14.5, Y=89..99`) + Linterna dorada (`Y=100..104`)
                if r <= 14.2:
                    u = r / 14.2
                    dome_y = int(round(89.0 + 10.0 * math.sqrt(max(0.0, 1.0 - u * u))))
                    ang = math.atan2(dz, dx)
                    is_gold_rib = abs(math.cos(ang * 4.0)) > 0.94 or r <= 2.4
                    self.set_block(w, x, dome_y, z, "minecraft:gold_block" if is_gold_rib else "minecraft:deepslate_bricks")
                if r <= 2.2:
                    for ly in range(99, 104):
                        self.set_block(w, x, ly, z, "minecraft:gold_block" if ly >= 102 or r > 1.2 else "minecraft:sea_lantern")

        # PÓRTICO CORINTIO HEXÁSTILO Y FRONTÓN AL NORTE DE LA COUPOLA (`Z = -69..-62, X = -1468..-1432`)
        portico_xs = [-1465, -1459, -1453, -1447, -1441, -1435]
        for x in range(-1468, -1431):
            for z in range(-69, -61):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_quartz")
                if z in (-68, -67) and any(abs(x - cx_p) == 0 for cx_p in portico_xs):
                    for y in range(64, 78):
                        self.set_block(w, x, y, z, "minecraft:quartz_pillar")
                # Entablamento + Frontón triangular (`Y=78..85`)
                self.set_block(w, x, 78, z, "minecraft:chiseled_sandstone")
                self.set_block(w, x, 79, z, "minecraft:gold_block" if (z == -69 and abs(x - INSTITUT_CX) <= 10) else "minecraft:smooth_sandstone")
        for y in range(80, 86):
            half_p = 19 - (y - 80) * 3
            for z in range(-69, -63):
                for x in range(INSTITUT_CX - half_p, INSTITUT_CX + half_p + 1):
                    on_edge = abs(x - INSTITUT_CX) >= half_p - 1
                    self.set_block(w, x, y, z, "minecraft:smooth_quartz" if on_edge else ("minecraft:gold_block" if (z == -69 and y <= 82 and abs(x - INSTITUT_CX) <= 4) else "minecraft:smooth_sandstone"))

        # ALAS CÓNCAVAS BARROCAS Y PABELLONES DE ESQUINA (`Oeste -1554..-1469` & `Este -1431..-1280`)
        for x in range(-1554, -1280):
            if -1468 <= x <= -1432:
                continue
            dx = x - INSTITUT_CX
            z_front = int(round(-66.0 - min(34.0, (dx * dx) / 260.0)))
            is_pav = (x <= -1518) or (-1355 <= x <= -1315)
            wing_depth = 28 if is_pav else 14
            eave_h = 84 if is_pav else 79
            for z in range(z_front, z_front + wing_depth):
                is_edge = z in (z_front, z_front + wing_depth - 1) or x in (-1554, -1518, -1469, -1431, -1355, -1315, -1281)
                self.set_block(w, x, eave_h, z, "minecraft:deepslate_tiles")
                if is_pav and z_front + 3 <= z <= z_front + wing_depth - 4:
                    self.set_block(w, x, eave_h + 3, z, "minecraft:deepslate_brick_slab")
                if is_edge:
                    for y in range(64, eave_h):
                        ry = y - 64
                        is_win = ry in (2, 3, 4, 9, 10, 11) and ((x + z) % 4 in (1, 2))
                        self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if is_win else ("minecraft:cut_sandstone" if ry in (0, 6, 14) else "minecraft:smooth_sandstone"))

        # 2. ÉCOLE DES BEAUX-ARTS (`X = -1829..-1645, Z = -27..162`)
        for x in range(-1829, -1645):
            for z in range(-27, 162):
                self.building_footprint.add((x, z))
                is_cour = (-1785 <= x <= -1690) and (-20 <= z <= 78)
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if (is_cour or (x + z) % 3) else "minecraft:cut_sandstone")
                if is_cour:
                    # Arco de Gaillon en centro del patio (`Z = 24`)
                    if z == 24 and abs(x - (-1738)) <= 6:
                        for y in range(64, 73):
                            if abs(x - (-1738)) <= 2 and y <= 69:
                                continue
                            self.set_block(w, x, y, z, "minecraft:cut_sandstone" if y != 72 else "minecraft:smooth_quartz")
                    continue
                is_edge = (
                    x in (-1829, -1786, -1689, -1646)
                    or z in (-27, 79, 161)
                )
                is_gate = z == -27 and abs(x - (-1738)) <= 5
                self.set_block(w, x, 80, z, "minecraft:deepslate_tiles" if z >= 80 else "minecraft:gray_terracotta")
                if is_edge and not is_gate:
                    for y in range(64, 80):
                        ry = y - 64
                        is_win = ry in (2, 3, 4, 8, 9, 10) and ((x + z) % 4 in (1, 2))
                        self.set_block(w, x, y, z, "minecraft:white_stained_glass" if is_win else ("minecraft:bricks" if ry in (7, 12) else "minecraft:end_stone_bricks"))

    def build_wave3_ign_surroundings_and_trees(self) -> dict[str, Any]:
        w = "Wave3_Entorno_IGN_Institut_y_Arboles"
        bldgs = extrude_ign_buildings(
            self, w, self.ign_features, HERO_SKIP_10C,
            F10C_XMIN, F10C_XMAX, F10C_ZMIN, 130,
            self.rs_map, self.road_cells, self.building_footprint,
        )
        trees, lights = scatter_trees_and_lights(
            self, w, "paris_trees_phase10c.json", "paris_lights_phase10c.json",
            F10C_XMIN, F10C_XMAX, F10C_ZMIN, F10C_ZMAX,
            self.rs_map, self.road_cells, self.building_footprint,
        )
        return {"buildings": bldgs, "trees": trees, "lights": lights, "total_voxels": len(self.voxels)}

    def build_all(self) -> dict[str, Any]:
        self.build_wave1_seine_carrousel_and_pont_des_arts()
        self.build_wave2_institut_de_france_and_beaux_arts()
        return self.build_wave3_ign_surroundings_and_trees()

    def verify_bfs_3d(self) -> tuple[bool, dict[str, Any]]:
        start = (-1470, 65, -239)  # Empalme Pont des Arts con Fase 9A
        targets = {
            "Pont_des_Arts_Centro": (-1464, 65, -175),
            "Place_de_l_Institut": (-1456, 64, -95),
            "Institut_Coupole_Interior": (-1450, 64, -46),
            "Pont_du_Carrousel_Sur": (-1990, 64, -55),
            "Pont_du_Carrousel_Norte": (-1990, 64, -235),
            "Quai_Voltaire_Empalme10B": (-2260, 64, -48),
            "Ecole_Beaux_Arts_Cour": (-1738, 64, 15),
            "Quai_de_Conti_Empalme7B": (-1265, 64, -94),
        }
        return run_bfs_3d(self, start, targets, F10C_XMIN, F10C_XMAX, F10C_ZMIN, F10C_ZMAX)

    def generate_preview_png(self, bfs: dict[str, Any], counts: dict[str, Any]) -> Path:
        w_b = F10C_XMAX - F10C_XMIN + 1
        h_b = F10C_ZMAX - F10C_ZMIN + 1
        top = np.zeros((h_b, w_b, 3), dtype=np.uint8)
        for z in range(F10C_ZMIN, F10C_ZMAX + 1):
            iz = z - F10C_ZMIN
            for x in range(F10C_XMIN, F10C_XMAX + 1):
                ix = x - F10C_XMIN
                top_rgb = None
                for y in range(106, 62, -1):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        top_rgb = BLOCK_RGB.get(blk, (180, 175, 160))
                        break
                if top_rgb is None:
                    rs = self.rs_map.get(x, -80)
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
        canvas = Image.new("RGB", (top_im.width + 780, max(top_im.height + 150, 920)), (16, 20, 28))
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
            cx_d = 40 + (tx - F10C_XMIN) * 2
            cy_d = 110 + (tz - F10C_ZMIN) * 2
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 7, cy_d - 7), nm, fill=(245, 250, 255), font=f_sm)

        # Alzado Norte de Institut de France (`X=-1555..-1340, Y=62..106`) mostrando La Coupole y alas cóncavas
        rx0, rx1, ry0, ry1 = -1555, -1340, 62, 106
        el = np.zeros((ry1 - ry0 + 1, rx1 - rx0 + 1, 3), dtype=np.uint8)
        el[:, :] = (18, 26, 38)
        for x in range(rx0, rx1 + 1):
            for y in range(ry0, ry1 + 1):
                for z in range(-105, -25):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        el[ry1 - y, x - rx0] = BLOCK_RGB.get(blk, (215, 200, 165))
                        break
        el_im = Image.fromarray(el).resize(((rx1 - rx0 + 1) * 3, (ry1 - ry0 + 1) * 8), Image.Resampling.NEAREST)
        rx = 40 + top_im.width + 30
        canvas.paste(el_im, (rx, 140))
        draw.rectangle([rx - 2, 138, rx + el_im.width + 2, 140 + el_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((rx, 114), "Alzado Norte Institut de France (La Coupole dorada + Pórtico + Alas Cóncavas)", fill=(245, 210, 120), font=f_sm)

        draw.text((40, 18), "PARIS MONUMENTAL (1.5:1) — FASE 10C: PONT DU CARROUSEL, PONT DES ARTS, INSTITUT DE FRANCE & QUAI CONTI", fill=(248, 232, 182), font=f_hdr)
        draw.text((40, 50), f"Edificios IGN: {counts['buildings']} (+Institut/Beaux-Arts) | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}", fill=(135, 220, 250), font=f_sub)
        canvas.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase10CInstitutBuilder) -> int:
    return inject_live_strips(
        builder,
        F10C_XMIN,
        F10C_XMAX,
        F10C_ZMIN,
        F10C_ZMAX,
        (
            "Wave1_Sena_Pont_Carrousel_Pont_Arts_y_Bouquinistes",
            "Wave2_Institut_de_France_La_Coupole_y_Beaux_Arts",
            "Wave3_Entorno_IGN_Institut_y_Arboles",
        ),
        label="FASE 10C",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 10C: Institut de France, Pont des Arts & Carrousel.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true")
    grp.add_argument("--live", action="store_true")
    args = parser.parse_args()

    builder = Phase10CInstitutBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)
    print("=" * 80)
    print(f"FASE 10C OFFLINE VALIDADA | Edificios IGN: {counts['buildings']} | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:30s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)
    if not all_ok:
        raise RuntimeError("Fallo BFS 3D en Fase 10C.")
    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
