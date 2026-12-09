#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 3: Entorno Urbano Real del Parvis
(Hôtel-Dieu, Préfecture de Police, Quartier du Cloître-Notre-Dame y Rive Gauche).

Generado directamente desde los polígonos y cotas métricas reales de
IGN France BD TOPO® v3 (`ign_bdtopo_buildings.geojson`) + Open Data Paris.

Incluye:
  - Respeto estricto de las zonas ya construidas en Fase 1 (Parvis, Sena, puentes,
    Square Jean-XXIII) y Fase 2 (Catedral de Notre-Dame + Sacristía).
  - Envolventes huecas con arquitectura parisina real (bajos porticados/comerciales
    con toldos, sillería de Lutecia, balcones corridos de hierro forjado, cubiertas
    mansardadas de zinc/pizarra con buhardillas y chimeneas de ladrillo).
  - Pórtico abovedado abierto conectando el Parvis con el patio interior de Hôtel-Dieu.
  - Validación offline (`--dry-run`): BFS 3D peatonal hacia 6 destinos urbanos + preview PNG.
  - Inyección en vivo (`--live`) por oleadas sobre `Paris_Monumental`.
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
from build_phase1_parvis_seine import (  # noqa: E402
    on_bridge_footprint,
    shore_north,
    shore_south,
)
from paris_coords import SCALE, Y_PARVIS_TOP, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

PREVIEW_PATH = PARIS_DIR / "phase3_paris_surroundings_preview.png"

# Dominio urbano de la Fase 3 (enmarcando todo el Parvis, Sena y ambos horizontes)
UX_MIN, UX_MAX = -242, 275
UZ_MIN, UZ_MAX = -180, 238

# Reservas estrictas de Fase 1 y Fase 2
ND_BOX = (36, 245, -32, 92)
PARVIS_BOX = (-147, 39, -47, 108)
SQUARE_BOX = (244, 276, -32, 126)

VALID_BLOCKS = {
    "minecraft:air",
    "minecraft:water",
    "minecraft:smooth_sandstone",
    "minecraft:smooth_sandstone_slab",
    "minecraft:sandstone",
    "minecraft:cut_sandstone",
    "minecraft:end_stone_bricks",
    "minecraft:quartz_block",
    "minecraft:quartz_slab",
    "minecraft:birch_planks",
    "minecraft:andesite",
    "minecraft:polished_andesite",
    "minecraft:cobblestone",
    "minecraft:stone_bricks",
    "minecraft:stone_brick_slab",
    "minecraft:stone_brick_wall",
    "minecraft:polished_deepslate",
    "minecraft:deepslate_tiles",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_brick_wall",
    "minecraft:gray_concrete",
    "minecraft:light_gray_concrete",
    "minecraft:white_concrete",
    "minecraft:bricks",
    "minecraft:dark_oak_planks",
    "minecraft:oak_planks",
    "minecraft:oak_log",
    "minecraft:oak_leaves",
    "minecraft:birch_leaves",
    "minecraft:green_terracotta",
    "minecraft:red_terracotta",
    "minecraft:blue_terracotta",
    "minecraft:iron_bars",
    "minecraft:light_blue_stained_glass",
    "minecraft:cyan_stained_glass",
    "minecraft:tinted_glass",
    "minecraft:glass",
    "minecraft:glowstone",
    "minecraft:ochre_froglight",
    "minecraft:sea_lantern",
    "minecraft:lantern",
    "minecraft:grass_block",
}

NON_SOLID = {"minecraft:air", "minecraft:water", "minecraft:lantern"}

BLOCK_RGB: dict[str, tuple[int, int, int]] = {
    "minecraft:smooth_sandstone": (228, 214, 174),
    "minecraft:smooth_sandstone_slab": (228, 214, 174),
    "minecraft:sandstone": (214, 198, 152),
    "minecraft:cut_sandstone": (222, 206, 162),
    "minecraft:end_stone_bricks": (224, 220, 170),
    "minecraft:quartz_block": (238, 234, 226),
    "minecraft:quartz_slab": (238, 234, 226),
    "minecraft:birch_planks": (204, 184, 134),
    "minecraft:andesite": (132, 134, 138),
    "minecraft:polished_andesite": (146, 148, 152),
    "minecraft:cobblestone": (110, 112, 116),
    "minecraft:stone_bricks": (126, 128, 132),
    "minecraft:stone_brick_slab": (132, 134, 138),
    "minecraft:stone_brick_wall": (122, 124, 128),
    "minecraft:polished_deepslate": (62, 66, 74),
    "minecraft:deepslate_tiles": (54, 58, 66),
    "minecraft:deepslate_bricks": (68, 70, 78),
    "minecraft:deepslate_brick_wall": (60, 62, 70),
    "minecraft:gray_concrete": (88, 92, 98),
    "minecraft:light_gray_concrete": (146, 150, 154),
    "minecraft:white_concrete": (232, 234, 236),
    "minecraft:bricks": (156, 94, 78),
    "minecraft:dark_oak_planks": (72, 48, 28),
    "minecraft:oak_planks": (164, 130, 78),
    "minecraft:oak_log": (104, 78, 48),
    "minecraft:oak_leaves": (74, 146, 68),
    "minecraft:birch_leaves": (92, 156, 78),
    "minecraft:green_terracotta": (68, 98, 56),
    "minecraft:red_terracotta": (152, 64, 54),
    "minecraft:blue_terracotta": (68, 78, 146),
    "minecraft:iron_bars": (42, 46, 54),
    "minecraft:light_blue_stained_glass": (110, 184, 242),
    "minecraft:cyan_stained_glass": (72, 142, 158),
    "minecraft:tinted_glass": (56, 64, 76),
    "minecraft:glass": (182, 224, 242),
    "minecraft:glowstone": (250, 202, 92),
    "minecraft:ochre_froglight": (252, 228, 154),
    "minecraft:sea_lantern": (176, 232, 224),
    "minecraft:lantern": (252, 196, 84),
    "minecraft:grass_block": (98, 148, 72),
    "minecraft:water": (38, 112, 182),
}


def point_in_ring(px: float, pz: float, ring: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, zi = ring[i]
        xj, zj = ring[j]
        if ((zi > pz) != (zj > pz)) and (px < (xj - xi) * (pz - zi) / ((zj - zi) if abs(zj - zi) > 1e-12 else 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def in_protected_zone(x: int, z: int) -> bool:
    # Nunca tocar Notre-Dame/Sacristía, el Parvis central, Square Jean-XXIII, el Sena ni puentes
    if ND_BOX[0] <= x <= ND_BOX[1] and ND_BOX[2] <= z <= ND_BOX[3]:
        return True
    if -200 <= x <= 280:
        zn = shore_north(x) - 3
        zs = shore_south(x) + 3
        if zn <= z <= zs:
            return True
    if PARVIS_BOX[0] <= x <= PARVIS_BOX[1] and PARVIS_BOX[2] <= z <= PARVIS_BOX[3]:
        return True
    if SQUARE_BOX[0] <= x <= SQUARE_BOX[1] and SQUARE_BOX[2] <= z <= SQUARE_BOX[3]:
        return True
    if on_bridge_footprint(x, z):
        return True
    return False


def is_in_phase1_street(x: int, z: int) -> bool:
    # Calles y paseos ya pavimentados por Fase 1 en (-200..276, -58..18)
    if -200 <= x <= 275 and -58 <= z <= -46:
        return True
    if -200 <= x <= -146 and -46 <= z <= shore_north(x):
        return True
    if 38 <= x <= 275 and -46 <= z <= -32:
        return True
    if 38 <= x <= 245 and 91 <= z <= shore_north(x):
        return True
    if -200 <= x <= 275 and shore_south(x) < z <= shore_south(x) + 17:
        return True
    return False


class ParisSurroundingsBuilder:
    def __init__(self) -> None:
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.building_footprint: dict[tuple[int, int], tuple[str, int, str]] = {}  # (x,z) -> (zone, top_y, style)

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
        if y <= 0:
            return "minecraft:bedrock"
        if y <= 56:
            return "minecraft:stone"
        if y <= 62:
            return "minecraft:dirt"
        if y == 63:
            if -200 <= x <= 280 and shore_north(x) <= z <= shore_south(x):
                return "minecraft:water"
            return "minecraft:grass_block"
        return "minecraft:air"

    def _classify_zone(self, cx: float, cz: float) -> str:
        if cz < -45 and -195 <= cx <= 25:
            return "Hotel_Dieu"
        if cx < -185 and -160 <= cz <= 65:
            return "Prefecture"
        if cz < -32 and cx > 25:
            return "Cloitre_NE"
        if cz > 125:
            return "Rive_Gauche"
        return "Other"

    def _load_ign_footprints(self) -> list[dict[str, Any]]:
        ign = json.loads((DATA_DIR / "ign_bdtopo_buildings.geojson").read_text(encoding="utf-8"))
        feats = ign.get("features") or []
        buildings: list[dict[str, Any]] = []

        for f_idx, feat in enumerate(feats):
            props = feat.get("properties") or {}
            h_raw = float(props.get("hauteur") or 0.0)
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
                x0, x1 = max(UX_MIN, int(math.floor(min(xs)))), min(UX_MAX, int(math.ceil(max(xs))))
                z0, z1 = max(UZ_MIN, int(math.floor(min(zs)))), min(UZ_MAX, int(math.ceil(max(zs))))
                if x1 <= x0 or z1 <= z0:
                    continue

                cx = sum(xs) / len(xs)
                cz = sum(zs) / len(zs)
                zone = self._classify_zone(cx, cz)
                # Filtrar anexos minúsculos (p.ej. cobertizos de obra < 4.5 m), manteniendo el pórtico sur de Hôtel-Dieu (IGN 67, 11.1 m)
                if 0.1 < h_raw < 4.5:
                    continue
                if zone == "Other":
                    continue

                h_m = h_raw if h_raw >= 4.5 else 18.0
                # Altura de alero parisino (2/3 muro vertical + 1/3 cubierta mansarda)
                total_h = max(12, min(42, int(round(h_m * SCALE))))
                eave_h = max(9, int(round(total_h * 0.72)))

                cells: set[tuple[int, int]] = set()
                for x in range(x0, x1 + 1):
                    for z in range(z0, z1 + 1):
                        if in_protected_zone(x, z):
                            continue
                        if not point_in_ring(x + 0.5, z + 0.5, outer):
                            continue
                        if any(point_in_ring(x + 0.5, z + 0.5, hole) for hole in holes):
                            continue
                        cells.add((x, z))

                if len(cells) < 35:
                    continue

                buildings.append({
                    "id": f"IGN_{f_idx}_{p_idx}",
                    "zone": zone,
                    "h_m": round(h_m, 1),
                    "total_h": total_h,
                    "eave_y": 64 + eave_h,
                    "ridge_y": 64 + total_h,
                    "cells": cells,
                    "seed": (f_idx * 17 + p_idx * 7),
                })

        return buildings

    def _style_palette(self, zone: str, seed: int) -> dict[str, str]:
        if zone in ("Hotel_Dieu", "Prefecture"):
            return {
                "wall_a": "minecraft:smooth_sandstone",
                "wall_b": "minecraft:cut_sandstone",
                "cornice": "minecraft:end_stone_bricks",
                "roof": "minecraft:polished_deepslate",
                "roof_trim": "minecraft:gray_concrete",
                "glass": "minecraft:light_blue_stained_glass",
                "awning": "minecraft:blue_terracotta",
                "shop": "minecraft:smooth_sandstone",
            }
        variant = seed % 3
        if variant == 0:
            return {
                "wall_a": "minecraft:cut_sandstone",
                "wall_b": "minecraft:smooth_sandstone",
                "cornice": "minecraft:quartz_block",
                "roof": "minecraft:light_gray_concrete",
                "roof_trim": "minecraft:gray_concrete",
                "glass": "minecraft:cyan_stained_glass",
                "awning": "minecraft:red_terracotta",
                "shop": "minecraft:red_terracotta",
            }
        if variant == 1:
            return {
                "wall_a": "minecraft:sandstone",
                "wall_b": "minecraft:birch_planks",
                "cornice": "minecraft:end_stone_bricks",
                "roof": "minecraft:deepslate_tiles",
                "roof_trim": "minecraft:polished_deepslate",
                "glass": "minecraft:tinted_glass",
                "awning": "minecraft:green_terracotta",
                "shop": "minecraft:green_terracotta",
            }
        return {
            "wall_a": "minecraft:smooth_sandstone",
            "wall_b": "minecraft:sandstone",
            "cornice": "minecraft:quartz_slab",
            "roof": "minecraft:gray_concrete",
            "roof_trim": "minecraft:light_gray_concrete",
            "glass": "minecraft:light_blue_stained_glass",
            "awning": "minecraft:blue_terracotta",
            "shop": "minecraft:dark_oak_planks",
        }

    def _render_building(self, wave: str, b: dict[str, Any]) -> None:
        cells: set[tuple[int, int]] = b["cells"]
        zone = b["zone"]
        eave_y = b["eave_y"]
        ridge_y = b["ridge_y"]
        pal = self._style_palette(zone, b["seed"])
        has_shops = zone in ("Cloitre_NE", "Rive_Gauche")

        # Distancia al borde exterior (para pendiente de cubierta mansarda) y detectar paredes
        edge_cells = {
            (x, z) for (x, z) in cells
            if any((x + dx, z + dz) not in cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        }
        # BFS de profundidad desde borde hasta 8 bloques para cubierta
        depth: dict[tuple[int, int], int] = {c: 0 for c in edge_cells}
        dq = deque(edge_cells)
        while dq:
            cx, cz = dq.popleft()
            d = depth[(cx, cz)]
            if d >= 7:
                continue
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nb = (cx + dx, cz + dz)
                if nb in cells and nb not in depth:
                    depth[nb] = d + 1
                    dq.append(nb)

        for (x, z) in cells:
            self.building_footprint[(x, z)] = (zone, ridge_y, pal["wall_a"])
            # Aceras/suelo rasante Y=63 bajo edificio
            self.set_block(wave, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")

            d = depth.get((x, z), 6)
            is_wall = d == 0
            # Cubierta mansardada: borde sube rápido (1..3 bl) y luego terraza plana de zinc/pizarra
            roof_h = min(ridge_y, eave_y + min(d, 5) * max(1, (ridge_y - eave_y) // 4))
            self.set_block(wave, x, roof_h, z, pal["roof_trim"] if (x + z) % 5 == 0 and d >= 4 else pal["roof"])
            if d == 2 and (x + z) % 7 == 0 and roof_h + 1 <= ridge_y + 2:
                # Lucarna (buhardilla parisina iluminada)
                self.set_block(wave, x, roof_h + 1, z, pal["glass"])
                self.set_block(wave, x, roof_h + 2, z, pal["roof_trim"])
            if d == 5 and (x * 13 + z * 19) % 41 == 0:
                # Chimeneas parisinas de terracota/ladrillo con remates claros
                for cy in range(roof_h + 1, roof_h + 5):
                    self.set_block(wave, x, cy, z, "minecraft:bricks" if cy < roof_h + 4 else "minecraft:cut_sandstone")

            if not is_wall:
                continue

            # Fachada vertical desde Y=64 hasta eave_y
            is_corner_pilaster = sum(
                1 for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)) if (x + dx, z + dz) not in cells
            ) >= 2
            coord_hash = (x if ((x + 1, z) not in cells or (x - 1, z) not in cells) else 0) + (
                z if ((x, z + 1) not in cells or (x, z - 1) not in cells) else 0
            )
            win_col = (coord_hash % 4 in (1, 2)) and not is_corner_pilaster

            for y in range(64, eave_y + 1):
                rel_y = y - 64
                if y == eave_y or rel_y in (6, 12, 24):
                    self.set_block(wave, x, y, z, pal["cornice"])
                elif rel_y <= 5:
                    # Planta baja: pórtico / comercio parisino
                    if has_shops:
                        if rel_y == 5:
                            self.set_block(wave, x, y, z, pal["shop"])
                        elif win_col and 1 <= rel_y <= 4:
                            self.set_block(wave, x, y, z, pal["glass"])
                        else:
                            self.set_block(wave, x, y, z, pal["shop"])
                    else:
                        # Arquería clásica en piedra caliza (Hôtel-Dieu / Préfecture)
                        if win_col and 1 <= rel_y <= 4:
                            self.set_block(wave, x, y, z, pal["glass"])
                        else:
                            self.set_block(wave, x, y, z, pal["wall_a"])
                else:
                    # Pisos residenciales/institucionales superiores
                    floor_y = (rel_y - 7) % 6
                    if win_col and floor_y in (1, 2, 3, 4):
                        self.set_block(wave, x, y, z, pal["glass"])
                    else:
                        blk = pal["wall_a"] if (y % 2 == 0) else pal["wall_b"]
                        self.set_block(wave, x, y, z, blk)

            # Balcones corridos de hierro forjado y toldos exteriores en la cara libre
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = x + dx, z + dz
                if (nx, nz) in cells or in_protected_zone(nx, nz):
                    continue
                if has_shops and eave_y >= 74:
                    # Toldo comercial sobre la acera (rel_y = 5 -> Y=69)
                    self.set_block(wave, nx, 69, nz, pal["awning"] if (x + z) % 3 else "minecraft:white_concrete")
                # Balcón continuo en planta 2 (Y=77) y planta 4/5 (Y=89)
                for by in (77, 89):
                    if by < eave_y - 2:
                        self.set_block(wave, nx, by, nz, pal["cornice"] if (x + z) % 2 == 0 else "minecraft:smooth_sandstone_slab")
                        self.set_block(wave, nx, by + 1, nz, "minecraft:iron_bars")
                # Iluminación de escaparates interiores suaves detrás del vidrio en planta baja
                ix, iz = x - dx, z - dz
                if (ix, iz) in cells and has_shops:
                    self.set_block(wave, ix, 68, iz, "minecraft:ochre_froglight" if (x + z) % 4 == 0 else "minecraft:air")

    def _carve_hotel_dieu_courtyard_archway(self, wave: str) -> None:
        """Abre un gran pórtico monumental desde el Parvis Norte hacia el patio de Hôtel-Dieu."""
        # Patio frontal en IGN[184]/IGN[67] queda en X=-92..-72, Z=-116..-84
        # Perforamos el pabellón sur IGN[67] en X=-86..-78, Z=-86..-59 y preparamos el patio ajardinado
        for x in range(-86, -77):
            for z in range(-86, -57):
                self.set_block(wave, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                is_wall = x in (-86, -78)
                for y in range(64, 75):
                    if is_wall:
                        self.set_block(wave, x, y, z, "minecraft:cut_sandstone")
                    elif y <= 71 - max(0, (abs(x - (-82)) - 1)):
                        self.set_block(wave, x, y, z, "minecraft:air")
                    else:
                        self.set_block(wave, x, y, z, "minecraft:smooth_sandstone")
                if not is_wall and z % 8 == 0:
                    self.set_block(wave, x, 70, z, "minecraft:lantern")

        # Patio central monumental de Hôtel-Dieu (X=-104..-66, Z=-124..-85)
        for x in range(-104, -65):
            for z in range(-124, -84):
                if (x, z) in self.building_footprint and not (-86 <= x <= -78):
                    continue
                self.building_footprint.pop((x, z), None)
                on_walk = (-88 <= x <= -76) or (z in (-120, -119, -89, -88)) or (x in (-100, -99, -70, -69))
                self.set_block(wave, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if on_walk else "minecraft:grass_block")
                for y in range(64, 72):
                    self.set_block(wave, x, y, z, "minecraft:air")

        # Liberar también el corredor del pórtico abierto de entrada de self.building_footprint
        for x in range(-85, -78):
            for z in range(-86, -57):
                self.building_footprint.pop((x, z), None)

        # Fuente clásica y cipreses/árboles en el patio
        fx, fz = -82, -104
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                d2 = dx * dx + dz * dz
                if 6 <= d2 <= 12:
                    self.set_block(wave, fx + dx, 64, fz + dz, "minecraft:smooth_sandstone_slab")
                elif d2 < 6:
                    self.set_block(wave, fx + dx, 63, fz + dz, "minecraft:water")
        self.set_block(wave, fx, 64, fz, "minecraft:stone_brick_wall")
        self.set_block(wave, fx, 65, fz, "minecraft:lantern")

    def build_all(self) -> dict[str, Any]:
        buildings = self._load_ign_footprints()
        zone_map = {
            "Hotel_Dieu": "Wave2_Hotel_Dieu_y_Prefecture",
            "Prefecture": "Wave2_Hotel_Dieu_y_Prefecture",
            "Cloitre_NE": "Wave3_Quartier_Cloitre_NE",
            "Rive_Gauche": "Wave4_Rive_Gauche_y_Arbolado",
        }
        zone_counts: dict[str, int] = {}
        for b in buildings:
            wname = zone_map.get(b["zone"], "Wave4_Rive_Gauche_y_Arbolado")
            self._render_building(wname, b)
            zone_counts[b["zone"]] = zone_counts.get(b["zone"], 0) + 1

        # Pórtico + patio transitable de Hôtel-Dieu
        self._carve_hotel_dieu_courtyard_archway("Wave2_Hotel_Dieu_y_Prefecture")

        # Wave1: Calles adoquinadas y aceras claras alrededor de los nuevos edificios
        w1 = "Wave1_Calles_Aceras_Perimetrales"
        for x in range(UX_MIN, UX_MAX + 1):
            for z in range(UZ_MIN, UZ_MAX + 1):
                if in_protected_zone(x, z) or is_in_phase1_street(x, z):
                    continue
                if (x, z) in self.building_footprint:
                    continue
                if -104 <= x <= -65 and -124 <= z <= -84:
                    continue  # Patio de Hôtel-Dieu ya pavimentado/ajardinado
                near_bldg = any(
                    (x + dx, z + dz) in self.building_footprint
                    for dx in range(-3, 4) for dz in range(-3, 4)
                    if abs(dx) + abs(dz) <= 4
                )
                blk = "minecraft:smooth_sandstone" if near_bldg else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")
                self.set_block(w1, x, Y_PARVIS_TOP, z, blk)

        # Árboles y farolas reales en las calles nuevas (Cloître NE y Rive Gauche Sur)
        w4 = "Wave4_Rive_Gauche_y_Arbolado"
        trees_data = json.loads((DATA_DIR / "paris_trees.json").read_text(encoding="utf-8")).get("results") or []
        lights_data = json.loads((DATA_DIR / "paris_lights.json").read_text(encoding="utf-8")).get("results") or []

        extra_trees: list[tuple[int, int]] = []
        for rec in trees_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            tx, tz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (UX_MIN + 4 <= tx <= UX_MAX - 4 and UZ_MIN + 4 <= tz <= UZ_MAX - 4):
                continue
            if -195 <= tx <= 272 and -54 <= tz <= 186:
                continue  # Ya cubierto en Fase 1
            if in_protected_zone(tx, tz) or (tx, tz) in self.building_footprint:
                continue
            if any((tx + dx, tz + dz) in self.building_footprint for dx in range(-3, 4) for dz in range(-3, 4)):
                continue
            if any(math.hypot(tx - ox, tz - oz) < 11.0 for ox, oz in extra_trees):
                continue
            extra_trees.append((tx, tz))
            hm = float(rec.get("hauteurenm") or 10.0)
            top_y = max(70, min(76, int(round(64 + hm * 0.7))))
            self.set_block(w4, tx, Y_PARVIS_TOP, tz, "minecraft:grass_block")
            for y in range(64, top_y - 2):
                self.set_block(w4, tx, y, tz, "minecraft:oak_log")
            cy = top_y - 1
            for dx in range(-3, 4):
                for dz in range(-3, 4):
                    for dy in range(-2, 3):
                        if dx * dx + dz * dz + (dy * 1.3) ** 2 <= 9.0 and not (dx == 0 and dz == 0 and dy < 1):
                            self.set_block(w4, tx + dx, cy + dy, tz + dz, "minecraft:birch_leaves")

        extra_lights: list[tuple[int, int]] = []
        for rec in lights_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (UX_MIN + 2 <= lx <= UX_MAX - 2 and UZ_MIN + 2 <= lz <= UZ_MAX - 2):
                continue
            if -195 <= lx <= 272 and -55 <= lz <= 186:
                continue
            if in_protected_zone(lx, lz) or (lx, lz) in self.building_footprint:
                continue
            if any(math.hypot(lx - ox, lz - oz) < 16.0 for ox, oz in extra_lights):
                continue
            if any(math.hypot(lx - tx, lz - tz) < 4.0 for tx, tz in extra_trees):
                continue
            extra_lights.append((lx, lz))
            self.set_block(w4, lx, 64, lz, "minecraft:deepslate_brick_wall")
            self.set_block(w4, lx, 65, lz, "minecraft:iron_bars")
            self.set_block(w4, lx, 66, lz, "minecraft:iron_bars")
            self.set_block(w4, lx, 67, lz, "minecraft:sea_lantern")
            self.set_block(w4, lx, 68, lz, "minecraft:deepslate_brick_wall")

        return {
            "total_voxels": len(self.voxels),
            "buildings_total": len(buildings),
            "zones": zone_counts,
            "extra_trees": len(extra_trees),
            "extra_lights": len(extra_lights),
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
        """BFS 3D peatonal desde Point Zéro (0,64,0) a 6 destinos clave del entorno urbano."""
        start = (0, 64, 0)
        targets = {
            "Entrada_Hotel_Dieu": (-82, 64, -56),
            "Patio_Hotel_Dieu": (-82, 64, -95),
            "Calle_Prefecture": (-188, 64, -10),
            "Rue_d_Arcole_Norte": (26, 64, -105),
            "Rue_du_Cloitre_NE": (140, 64, -38),
            "Quai_Montebello_Sur": (21, 64, 174),
        }
        # Inyectar virtualmente los puentes de Fase 1 en el mapa de colisión de BFS para cruzar al Sur
        bridge_override: set[tuple[int, int]] = set()
        for z in range(104, 169):
            for x in range(10, 33):
                bridge_override.add((x, z))

        def walk_ok(x: int, fy: int, z: int) -> bool:
            if (x, z) in bridge_override and fy == 64:
                return True
            return self._is_walkable_at(x, fy, z)

        visited: set[tuple[int, int, int]] = {start}
        q = deque([(start, 0)])
        found: dict[str, int] = {}
        lookup = {pos: nm for nm, pos in targets.items()}

        while q and len(found) < len(targets):
            (x, y, z), dist = q.popleft()
            if (x, y, z) in lookup and lookup[(x, y, z)] not in found:
                found[lookup[(x, y, z)]] = dist
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = x + dx, z + dz
                if not (UX_MIN <= nx <= UX_MAX and UZ_MIN <= nz <= UZ_MAX):
                    continue
                nxt = (nx, y, nz)
                if nxt in visited:
                    continue
                if walk_ok(nx, y, nz):
                    visited.add(nxt)
                    q.append((nxt, dist + 1))

        report = {
            nm: {"pos": list(pos), "reachable": nm in found, "steps": found.get(nm)}
            for nm, pos in targets.items()
        }
        return all(v["reachable"] for v in report.values()), {"visited_nodes": len(visited), "targets": report}

    def generate_preview_png(self, bfs: dict[str, Any], counts: dict[str, Any]) -> Path:
        span_x = UX_MAX - UX_MIN + 1
        span_z = UZ_MAX - UZ_MIN + 1
        scale = 4
        W = span_x * scale + 80
        H = span_z * scale + 360
        img = Image.new("RGB", (W, H), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 28)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 18)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 15)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        top = np.full((span_z, span_x, 3), (36, 46, 52), dtype=np.uint8)
        for x in range(UX_MIN, UX_MAX + 1):
            for z in range(UZ_MIN, UZ_MAX + 1):
                if -200 <= x <= 280 and shore_north(x) <= z <= shore_south(x):
                    top[z - UZ_MIN, x - UX_MIN] = (34, 108, 178)
                elif ND_BOX[0] <= x <= ND_BOX[1] and ND_BOX[2] <= z <= ND_BOX[3]:
                    top[z - UZ_MIN, x - UX_MIN] = (232, 206, 144)
                elif PARVIS_BOX[0] <= x <= PARVIS_BOX[1] and PARVIS_BOX[2] <= z <= PARVIS_BOX[3]:
                    top[z - UZ_MIN, x - UX_MIN] = (218, 204, 162)

        top_y: dict[tuple[int, int], tuple[int, str]] = {}
        for (x, y, z), blk in self.voxels.items():
            if not (UX_MIN <= x <= UX_MAX and UZ_MIN <= z <= UZ_MAX) or blk == "minecraft:air":
                continue
            prev = top_y.get((x, z))
            if prev is None or y > prev[0]:
                top_y[(x, z)] = (y, blk)

        for (x, z), (_, blk) in top_y.items():
            top[z - UZ_MIN, x - UX_MIN] = BLOCK_RGB.get(blk, (180, 180, 180))

        top_im = Image.fromarray(top).resize((span_x * scale, span_z * scale), Image.Resampling.NEAREST)
        img.paste(top_im, (40, 96))
        draw.rectangle([38, 94, 40 + top_im.width + 2, 96 + top_im.height + 2], outline=(95, 185, 235), width=2)

        # Destinos BFS
        for nm, info in bfs["targets"].items():
            tx, _, tz = info["pos"]
            px = 40 + (tx - UX_MIN) * scale
            py = 96 + (tz - UZ_MIN) * scale
            col = (80, 245, 135) if info["reachable"] else (255, 70, 70)
            draw.ellipse([px - 6, py - 6, px + 6, py + 6], fill=col, outline=(10, 14, 20), width=2)
            draw.text((px + 9, py - 8), f"{nm} ({info['steps']}b)", fill=col, font=f_sm)

        # Perfil Norte mirando desde Z=-40 hacia -Z (Hôtel-Dieu y Cloître NE)
        hy0, hy1 = 62, 108
        prof = np.full((hy1 - hy0 + 1, span_x, 3), (24, 34, 52), dtype=np.uint8)
        for x in range(UX_MIN, UX_MAX + 1):
            for y in range(hy0, hy1 + 1):
                for z in range(-45, -181, -1):
                    blk = self.get_block(x, y, z)
                    if blk != "minecraft:air":
                        prof[hy1 - y, x - UX_MIN] = BLOCK_RGB.get(blk, (200, 190, 160))
                        break
        prof_im = Image.fromarray(prof).resize((span_x * scale, (hy1 - hy0 + 1) * 4), Image.Resampling.NEAREST)
        py_off = 96 + top_im.height + 44
        img.paste(prof_im, (40, py_off))
        draw.rectangle([38, py_off - 2, 40 + prof_im.width + 2, py_off + prof_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((40, py_off - 24), "Alzado Fachada Norte desde el Parvis (Hotel-Dieu con portico abierto + Quartier du Cloitre)", fill=(245, 210, 120), font=f_sm)

        draw.text(
            (40, 18),
            "PARIS MONUMENTAL (1.5:1) — FASE 3: ENTORNO URBANO REAL (HOTEL-DIEU, PREFECTURE, CLOITRE Y RIVE GAUCHE)",
            fill=(248, 232, 182),
            font=f_hdr,
        )
        draw.text(
            (40, 56),
            f"Edificios IGN reales: {counts['buildings_total']} {counts['zones']} | Vóxeles: {counts['total_voxels']:,} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])} destinos",
            fill=(135, 220, 250),
            font=f_sub,
        )

        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: ParisSurroundingsBuilder, batch_size: int = 16384, wave_delay: float = 0.4) -> int:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2000"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    ordered_waves = [
        "Wave1_Calles_Aceras_Perimetrales",
        "Wave2_Hotel_Dieu_y_Prefecture",
        "Wave3_Quartier_Cloitre_NE",
        "Wave4_Rive_Gauche_y_Arbolado",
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
        {"x": -77, "y": 64, "z": -56, "facing": "south", "lines": ["HOTEL-DIEU", "DE PARIS", "Patio Interior ->", "IGN BD TOPO"]},
    )
    mc_bridge.request_json("/mcp/command", {"command": "save-all"})
    print(f"=== FASE 3 COMPLETADA EN VIVO: {total_sent:,} bloques + save-all OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 3: Entorno Urbano del Parvis.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida bloques, BFS 3D urbano y genera preview PNG.")
    grp.add_argument("--live", action="store_true", help="Inyecta la Fase 3 en directo sobre Minecraft 26.3.")
    parser.add_argument("--batch-size", type=int, default=16384, help="Tamaño de lote para /mcp/set_blocks.")
    parser.add_argument("--wave-delay", type=float, default=0.4, help="Pausa entre oleadas en modo --live.")
    args = parser.parse_args()

    builder = ParisSurroundingsBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)

    print("=" * 80)
    print(f"FASE 3 OFFLINE VALIDADA | Edificios IGN: {counts['buildings_total']} {counts['zones']} | Vóxeles: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:24s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)

    if not all_ok:
        raise RuntimeError("Fallo de conectividad peatonal BFS 3D en uno o más destinos de Fase 3.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return

    inject_live(builder, batch_size=args.batch_size, wave_delay=args.wave_delay)


if __name__ == "__main__":
    main()
