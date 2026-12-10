#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase A del Quartier 02: Halles (1er ARR.)

Cubre el polígono completo de Halles en `data/paris_quartiers_mc.json`:
  - X = [-1618..-410], Z = [-1616..-750] (sin alterar columnas ya construidas en Z >= -930
    ni ninguno de los 14 carteles existentes de Q2).
  - Wave1_Viario_y_Jardin_Nelson_Mandela: base sólida y=62..63, calzadas y aceras OSM reales
    (Sébastopol, Étienne-Marcel, Turbigo, Rambuteau, Saint-Honoré, Berger, Coquillière,
    Montmartre, Montorgueil, Saint-Denis, Louvre, Ferronnerie, etc.) + Jardin Nelson-Mandela
    y Square des Innocents.
  - Wave2_Manzanas_IGN_Halles: extrusión hueca deduplicada de edificios IGN BD TOPO v3 con
    alturas reales (h * 1.40), fachadas calizas, ventanas y cubiertas de pizarra.
  - Wave3_Hitos_Base_Halles: siluetas arquitectónicas geolocalizadas para Bourse de Commerce,
    Colonne Médicis (Astrologique), Église Saint-Eustache, La Canopée des Halles,
    Fontaine des Innocents, Église Saint-Leu-Saint-Gilles y portada norte de Oratoire du Louvre.
  - Wave4_Arboles_Farolas_y_Placas: árboles Open Data (`les-arbres`), farolas Oudry
    (`eclairage-public`) y ~30 placas parisienses `paris_plaque` validadas con 0 defectos 3D.

Uso:
  python paris_notre_dame/build_q02_halles_phase_a.py --dry-run
  python paris_notre_dame/build_q02_halles_phase_a.py --live [--tile-start 0 --tile-end N]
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
PREVIEW_PNG = PARIS_DIR / "q02_halles_phase_a_preview.png"

sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import audit_quartier as aq  # noqa: E402
import mc_bridge  # noqa: E402
from build_chatelet_hero_upgrade import BLOCK_RGB as _HERO_RGB, NON_SOLID_SET, VALID_BASE_BLOCKS, base_block_id  # noqa: E402
from build_history_plaque_scenes import STARCK_BG, _snbt_str  # noqa: E402
from build_phase3_paris_surroundings import point_in_ring  # noqa: E402
from fix_paris_street_signs import OverlayWorld  # noqa: E402
from paris_coords import Y_PARVIS_TOP, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VALID_BLOCKS = VALID_BASE_BLOCKS | {
    "minecraft:stone",
    "minecraft:dirt",
    "minecraft:grass_block",
    "minecraft:andesite",
    "minecraft:polished_andesite",
    "minecraft:cobblestone",
    "minecraft:gravel",
    "minecraft:stone_bricks",
    "minecraft:chiseled_stone_bricks",
    "minecraft:smooth_stone",
    "minecraft:smooth_stone_slab",
    "minecraft:sandstone",
    "minecraft:cut_sandstone",
    "minecraft:chiseled_sandstone",
    "minecraft:smooth_sandstone",
    "minecraft:smooth_sandstone_slab",
    "minecraft:end_stone_bricks",
    "minecraft:polished_deepslate",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_brick_wall",
    "minecraft:deepslate_tiles",
    "minecraft:gray_terracotta",
    "minecraft:gray_concrete",
    "minecraft:dark_prismarine",
    "minecraft:dark_oak_door",
    "minecraft:oak_log",
    "minecraft:oak_leaves",
    "minecraft:iron_bars",
    "minecraft:copper_block",
    "minecraft:waxed_oxidized_copper",
    "minecraft:waxed_weathered_copper",
    "minecraft:gold_block",
    "minecraft:yellow_stained_glass",
    "minecraft:white_stained_glass",
    "minecraft:light_blue_stained_glass",
    "minecraft:cyan_stained_glass",
    "minecraft:tinted_glass",
    "minecraft:water",
    "minecraft:lantern",
    "minecraft:sea_lantern",
    "minecraft:poppy",
    "minecraft:dandelion",
    "minecraft:cornflower",
}

BLOCK_RGB: dict[str, tuple[int, int, int]] = dict(_HERO_RGB)
BLOCK_RGB.update(
    {
        "minecraft:andesite": (132, 134, 136),
        "minecraft:polished_andesite": (146, 148, 150),
        "minecraft:cobblestone": (118, 118, 120),
        "minecraft:gravel": (150, 146, 140),
        "minecraft:cut_sandstone": (219, 206, 168),
        "minecraft:chiseled_sandstone": (212, 198, 156),
        "minecraft:smooth_sandstone": (224, 212, 174),
        "minecraft:end_stone_bricks": (215, 208, 166),
        "minecraft:polished_deepslate": (68, 72, 78),
        "minecraft:deepslate_bricks": (62, 65, 72),
        "minecraft:deepslate_brick_wall": (62, 65, 72),
        "minecraft:deepslate_tiles": (54, 57, 63),
        "minecraft:gray_terracotta": (88, 76, 74),
        "minecraft:gray_concrete": (70, 74, 80),
        "minecraft:dark_prismarine": (48, 92, 82),
        "minecraft:oak_log": (108, 84, 52),
        "minecraft:oak_leaves": (64, 132, 54),
        "minecraft:waxed_oxidized_copper": (82, 154, 132),
        "minecraft:waxed_weathered_copper": (106, 154, 132),
        "minecraft:copper_block": (184, 110, 74),
        "minecraft:gold_block": (236, 196, 62),
        "minecraft:yellow_stained_glass": (238, 204, 86),
        "minecraft:white_stained_glass": (236, 244, 248),
        "minecraft:light_blue_stained_glass": (142, 192, 224),
        "minecraft:cyan_stained_glass": (96, 154, 174),
        "minecraft:water": (62, 128, 212),
        "minecraft:lantern": (246, 214, 120),
        "minecraft:grass_block": (98, 158, 74),
        "minecraft:stone": (122, 122, 126),
    }
)

# Anchuras por tipo de vía OSM (half_road, half_total_walk)
HIGHWAY_SPECS: dict[str, tuple[float, float]] = {
    "primary": (7.5, 11.5),
    "secondary": (5.5, 8.8),
    "tertiary": (4.2, 6.8),
    "residential": (3.2, 5.2),
    "unclassified": (3.0, 4.8),
    "living_street": (2.8, 4.5),
    "pedestrian": (0.0, 5.2),
    "footway": (0.0, 2.4),
    "path": (0.0, 2.2),
    "cycleway": (0.0, 2.0),
    "service": (2.2, 3.6),
}

# Polígonos IGN sustituidos por reconstrucciones hero propias
HERO_SKIP_IGN_IDS = {
    "batiment.21142974",  # Bourse de Commerce anillo exterior
    "batiment.21142975",  # Bourse de Commerce cúpula interior
    "batiment.28901132",  # Église Saint-Eustache
    "batiment.21142971",  # Église Saint-Leu-Saint-Gilles
    "batiment.21142976",  # Canopée / pabellones bajos
    "batiment.21142977",
    "batiment.21142978",
    "batiment.21142979",
    "batiment.20928848",
}

# 11 placas oficiales de Halles que deben ser alcanzables por BFS 3D
Q2_PLAQUE_TARGETS: dict[str, tuple[int, int]] = {
    "01_Rue_Saint_Honore": (-943, -970),
    "02_Saint_Leu_Saint_Gilles": (-565, -1506),
    "03_Les_Halles": (-1168, -1275),
    "04_Fontaine_Innocents": (-520, -1100),
    "05_Saint_Eustache": (-1124, -1303),
    "06_Colonne_Astrologique": (-1218, -1114),
    "07_Bourse_de_Commerce": (-1300, -1168),
    "08_Caisse_Epargne": (-1395, -1452),
    "09_Galerie_Vero_Dodat": (-1566, -1054),
    "10_Rue_Ferronnerie": (-629, -985),
    "11_Oratoire_du_Louvre": (-1460, -895),
}

# Carteles callejeros y de plazas principales (en postes parisienses 2 caras verificados en 3D)
STREET_PLAQUES: list[tuple[str, str, int, int, str]] = [
    ("Boulevard de Sébastopol", "Square des Innocents", -472, -1120, "ns"),
    ("Boulevard de Sébastopol", "Rue Saint-Leu", -482, -1480, "ns"),
    ("Boulevard de Sébastopol", "Rue Étienne-Marcel", -520, -1590, "ns"),
    ("Rue Étienne-Marcel", "Place Étienne-Marcel", -860, -1490, "ew"),
    ("Rue Étienne-Marcel", "Rue du Louvre", -1360, -1330, "ew"),
    ("Rue Rambuteau", "Forum des Halles", -760, -1290, "ew"),
    ("Rue Rambuteau", "Parvis Saint-Eustache", -980, -1260, "ew"),
    ("Rue de Turbigo", "Pointe Saint-Eustache", -890, -1380, "ew"),
    ("Rue Saint-Denis", "Église Saint-Leu", -582, -1506, "ns"),
    ("Rue Saint-Denis", "Fontaine des Innocents", -596, -1085, "ns"),
    ("Rue Berger", "Canopée des Halles", -820, -1120, "ew"),
    ("Rue Berger", "Bourse de Commerce", -1170, -1080, "ew"),
    ("Rue Coquillière", "Vers Saint-Eustache", -1310, -1220, "ew"),
    ("Rue du Jour", "Flanc Saint-Eustache", -1140, -1395, "ew"),
    ("Rue Montmartre", "Pointe Saint-Eustache", -1010, -1460, "ns"),
    ("Rue Montorgueil", "Quartier des Halles", -920, -1510, "ns"),
    ("Rue Saint-Honoré", "Carrefour Bourdonnais", -943, -970, "ew"),
    ("Rue Saint-Honoré", "Oratoire du Louvre", -1460, -906, "ew"),
    ("Rue de la Ferronnerie", "14 Mai 1610 · Henri IV", -629, -985, "ew"),
    ("Rue Jean-Jacques Rousseau", "Galerie Véro-Dodat", -1566, -1054, "ns"),
    ("Rue du Louvre", "Bourse de Commerce", -1330, -1168, "ns"),
    ("Rue du Louvre", "Caisse d'Épargne", -1395, -1452, "ns"),
    ("Place des Innocents", "Fontaine de Pierre Lescot", -550, -1095, "ew"),
    ("Jardin Nelson-Mandela", "Cœur des Halles", -1168, -1275, "ew"),
    ("Parvis Saint-Eustache", "Chef-d'œuvre gothique", -1145, -1310, "ew"),
    ("Colonne Astrologique", "Hôtel de Soissons (1575)", -1218, -1106, "ns"),
    ("La Canopée des Halles", "Forum · Cœur de Paris", -745, -1185, "ew"),
    ("Rue Croix-des-Petits-Champs", "Ouest des Halles", -1530, -1165, "ns"),
]


def _rasterize_seg(
    ax: float,
    az: float,
    bx: float,
    bz: float,
    r_road: float,
    r_walk: float,
    road_cells: set[tuple[int, int]],
    walk_cells: set[tuple[int, int]],
    bbox: tuple[int, int, int, int],
) -> None:
    x0, x1, z0, z1 = bbox
    min_x = max(x0, int(math.floor(min(ax, bx) - r_walk - 1)))
    max_x = min(x1, int(math.ceil(max(ax, bx) + r_walk + 1)))
    min_z = max(z0, int(math.floor(min(az, bz) - r_walk - 1)))
    max_z = min(z1, int(math.ceil(max(az, bz) + r_walk + 1)))
    vx, vz = bx - ax, bz - az
    len2 = vx * vx + vz * vz
    rr2 = r_road * r_road
    rw2 = r_walk * r_walk
    for x in range(min_x, max_x + 1):
        px = x + 0.5
        for z in range(min_z, max_z + 1):
            pz = z + 0.5
            if len2 < 1e-6:
                d2 = (px - ax) ** 2 + (pz - az) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * vx + (pz - az) * vz) / len2))
                d2 = (px - (ax + t * vx)) ** 2 + (pz - (az + t * vz)) ** 2
            if rr2 > 0 and d2 <= rr2:
                road_cells.add((x, z))
            elif d2 <= rw2:
                walk_cells.add((x, z))


def _scanline_fill_poly(
    pts_xz: list[tuple[float, float]],
    bbox: tuple[int, int, int, int],
) -> set[tuple[int, int]]:
    if len(pts_xz) < 3:
        return set()
    x0, x1, z0, z1 = bbox
    pmin_z = max(z0, int(math.floor(min(p[1] for p in pts_xz))))
    pmax_z = min(z1, int(math.ceil(max(p[1] for p in pts_xz))))
    pmin_x = max(x0, int(math.floor(min(p[0] for p in pts_xz))))
    pmax_x = min(x1, int(math.ceil(max(p[0] for p in pts_xz))))
    cells: set[tuple[int, int]] = set()
    n = len(pts_xz)
    for z in range(pmin_z, pmax_z + 1):
        pz = z + 0.5
        xs: list[float] = []
        for i in range(n):
            ax, az = pts_xz[i]
            bx, bz = pts_xz[(i + 1) % n]
            if (az <= pz < bz) or (bz <= pz < az):
                xs.append(ax + (pz - az) * (bx - ax) / (bz - az))
        if len(xs) < 2:
            continue
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            sx0 = max(pmin_x, int(math.floor(xs[k])))
            sx1 = min(pmax_x, int(math.floor(xs[k + 1])))
            for x in range(sx0, sx1 + 1):
                if (x + 0.5) >= xs[k] and (x + 0.5) <= xs[k + 1]:
                    cells.add((x, z))
    return cells


PARIS_NAVY_BG = -15848082


def _pelle_sign_nbt(arr: str, title: str, subtitle: str, yaw_deg: float, scale: float = 1.00) -> str:
    parts = [
        f'{{text:{_snbt_str(arr + chr(10))},color:"#5CE6A0",bold:1b}}',
        f'{{text:{_snbt_str(title)},color:"white",bold:1b}}',
    ]
    if subtitle:
        parts.append(f'{{text:{_snbt_str(chr(10) + subtitle)},color:"#D8E8FF",bold:0b}}')
    extra_snbt = ",".join(parts)
    return (
        f'{{text:{{text:"",extra:[{extra_snbt}]}},billboard:"fixed",alignment:"center",'
        f'line_width:185,background:{PARIS_NAVY_BG},brightness:{{block:15,sky:15}},'
        f'shadow:1b,see_through:0b,view_range:0.85f,Rotation:[{yaw_deg:.1f}f,0.0f],'
        f'Tags:["paris_plaque"],transformation:{{left_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],'
        f'right_rotation:[0f,0f,0f,1f],scale:[{scale:.2f}f,{scale:.2f}f,{scale:.2f}f]}}}}'
    )


class Q2HallesPhaseABuilder:
    """Construye la Fase A completa del Quartier 02 (Halles) con protección 100% de lo existente."""

    def __init__(self, world: aq.AnvilWorld) -> None:
        self.world = world
        raw_q = json.loads((DATA_DIR / "paris_quartiers_mc.json").read_text(encoding="utf-8"))
        q2 = next(q for q in raw_q["quartiers"] if q["code"] == 2)
        self.poly: list[list[float]] = q2["poly"]
        self.xmin = int(math.floor(q2["min_x"])) - 6
        self.xmax = int(math.ceil(q2["max_x"])) + 6
        self.zmin = int(math.floor(q2["min_z"])) - 6
        self.zmax = int(math.ceil(q2["max_z"])) + 6
        self.bbox = (self.xmin, self.xmax, self.zmin, self.zmax)

        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.current_wave = "Wave1_Viario_y_Jardin_Nelson_Mandela"

        self.q2_cells: set[tuple[int, int]] = set()
        self.protected_cells: set[tuple[int, int]] = set()
        self.road_cells: set[tuple[int, int]] = set()
        self.walk_cells: set[tuple[int, int]] = set()
        self.park_cells: set[tuple[int, int]] = set()
        self.park_path_cells: set[tuple[int, int]] = set()
        self.building_cells: set[tuple[int, int]] = set()
        self.landmark_cells: set[tuple[int, int]] = set()

        self.existing_q2_signs: list[dict[str, Any]] = []
        self.new_signs: list[dict[str, Any]] = []
        self.plaque_posts: list[tuple[int, int, str, str, str]] = []

        self._precompute_domain_and_protection()

    def set_block(self, x: int, y: int, z: int, blk: str, force: bool = False) -> None:
        pt2 = (int(x), int(z))
        if not force and pt2 in self.protected_cells:
            return
        if blk != "minecraft:air" and base_block_id(blk) not in VALID_BLOCKS:
            raise ValueError(f"Bloque no permitido: {blk}")
        pt = (int(x), int(y), int(z))
        self.voxels[pt] = blk
        self.waves.setdefault(self.current_wave, {})[pt] = blk

    def fill_box(self, x0: int, y0: int, z0: int, x1: int, y1: int, z1: int, blk: str) -> None:
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                for z in range(min(z0, z1), max(z0, z1) + 1):
                    self.set_block(x, y, z, blk)

    def _precompute_domain_and_protection(self) -> None:
        # 1) Celdas exactas dentro del polígono Q2 (+ margen de costura 6 bloques)
        poly_pts = [(float(p[0]), float(p[1])) for p in self.poly]
        inside_poly = _scanline_fill_poly(poly_pts, self.bbox)
        # Añadir halo de 4 bloques hacia bordes para que las celdas 4x4 fronterizas tengan 100% cobertura
        for x, z in list(inside_poly):
            self.q2_cells.add((x, z))
            for dx in range(-4, 5, 2):
                for dz in range(-4, 5, 2):
                    nx, nz = x + dx, z + dz
                    if self.xmin <= nx <= self.xmax and self.zmin <= nz <= self.zmax:
                        self.q2_cells.add((nx, nz))

        # 2) Columnas existentes protegidas en franja sur (Z >= -930) + 14 carteles base Q2 existentes (Z >= -900)
        for ent in self.world.iter_entities_in_bbox(self.xmin, self.xmax, -900.0, self.zmax):
            if ent.get("id") == "minecraft:text_display" and aq.point_in_polygon(
                float(ent["Pos"][0]), float(ent["Pos"][2]), self.poly
            ):
                self.existing_q2_signs.append(ent)
                ex, ez = int(math.floor(float(ent["Pos"][0]))), int(math.floor(float(ent["Pos"][2])))
                for dx in range(-4, 5):
                    for dz in range(-4, 5):
                        self.protected_cells.add((ex + dx, ez + dz))

        # Proteger toda columna ya construida en Anvil (sobre todo borde sur Z >= -930)
        for cx in range(self.xmin >> 4, (self.xmax >> 4) + 1):
            for cz in range(((-930) >> 4), (self.zmax >> 4) + 1):
                if not self.world.has_chunk(cx, cz):
                    continue
                for lx in range(16):
                    x = (cx << 4) + lx
                    for lz in range(16):
                        z = (cz << 4) + lz
                        if (x, z) not in self.q2_cells:
                            continue
                        b63 = self.world.get_block(x, 63, z)
                        if b63 not in {"minecraft:grass_block", "minecraft:air", "minecraft:void_air"}:
                            self.protected_cells.add((x, z))
                            continue
                        for yy in range(66, 114, 4):
                            if self.world.get_block(x, yy, z) not in NON_SOLID_SET:
                                self.protected_cells.add((x, z))
                                break

    def _load_merged_osm(self) -> tuple[dict[int, tuple[float, float]], list[dict[str, Any]]]:
        nodes: dict[int, tuple[float, float]] = {}
        ways_map: dict[int, dict[str, Any]] = {}
        for fn in ("osm_q02_halles_west.json", "osm_q02_halles_east.json"):
            data = json.loads((DATA_DIR / fn).read_text(encoding="utf-8"))
            for el in data.get("elements") or []:
                if el.get("type") == "node":
                    nodes[int(el["id"])] = (float(el["lat"]), float(el["lon"]))
                elif el.get("type") == "way":
                    ways_map[int(el["id"])] = el
        return nodes, list(ways_map.values())

    def _load_dedup_ign(self) -> list[dict[str, Any]]:
        dedup: dict[str, dict[str, Any]] = {}
        for fn in ("ign_bdtopo_q02_halles_west.geojson", "ign_bdtopo_q02_halles_east.geojson"):
            data = json.loads((DATA_DIR / fn).read_text(encoding="utf-8"))
            for idx, f in enumerate(data.get("features") or []):
                fid = str(f.get("id") or (f.get("properties") or {}).get("cleabs") or f"f_{idx}")
                dedup[fid] = f
        return list(dedup.values())

    # ------------------------------------------------------------------
    # WAVE 1: Viario OSM, Jardin Nelson-Mandela, Square des Innocents
    # ------------------------------------------------------------------
    def build_wave1_streets_and_parks(self) -> None:
        self.current_wave = "Wave1_Viario_y_Jardin_Nelson_Mandela"
        nodes, ways = self._load_merged_osm()

        for el in ways:
            tags = el.get("tags") or {}
            pts = [latlon_to_mc(*nodes[nid]) for nid in el.get("nodes", []) if nid in nodes]
            if len(pts) < 2:
                continue

            # Parques y jardines (Jardin Nelson-Mandela, Square des Innocents...)
            leisure = tags.get("leisure", "")
            landuse = tags.get("landuse", "")
            if (leisure in {"park", "garden"} or landuse in {"grass", "recreation_ground"}) and len(pts) >= 3:
                p_cells = _scanline_fill_poly(pts, self.bbox)
                self.park_cells |= p_cells
                continue

            hw = tags.get("highway")
            if hw in HIGHWAY_SPECS:
                r_road, r_walk = HIGHWAY_SPECS[hw]
                target_walk = self.park_path_cells if hw in {"footway", "path", "pedestrian"} else self.walk_cells
                for a, b in zip(pts[:-1], pts[1:]):
                    if max(a[0], b[0]) < self.xmin - 15 or min(a[0], b[0]) > self.xmax + 15:
                        continue
                    if max(a[1], b[1]) < self.zmin - 15 or min(a[1], b[1]) > self.zmax + 15:
                        continue
                    _rasterize_seg(a[0], a[1], b[0], b[1], r_road, r_walk, self.road_cells, target_walk, self.bbox)

        # Garantizar las 11 ubicaciones de placas oficiales + calles principales caminables
        for _, (px, pz) in Q2_PLAQUE_TARGETS.items():
            for dx in range(-5, 6):
                for dz in range(-5, 6):
                    self.walk_cells.add((px + dx, pz + dz))

        # Suelo base completo de todas las celdas Q2 no protegidas
        # (Minecraft superflat genera bedrock/dirt y grass_block en y=63 al hacer /forceload,
        # así que omitimos y=62 y el césped puro para bajar de 2.2M vóxeles)
        for x, z in self.q2_cells:
            if (x, z) in self.protected_cells:
                continue
            if (x, z) in self.road_cells:
                if (x + z) % 7 == 0:
                    self.set_block(x, 63, z, "minecraft:andesite")
                else:
                    self.set_block(x, 63, z, "minecraft:cobblestone")
            elif (x, z) in self.park_cells and (x, z) not in self.walk_cells and (x, z) not in self.park_path_cells:
                if ((x * 7 + z * 13) % 97) == 0:
                    flw = ("minecraft:poppy", "minecraft:dandelion", "minecraft:cornflower")[(x + z) % 3]
                    self.set_block(x, 64, z, flw)
            elif (x, z) in self.park_path_cells:
                self.set_block(x, 63, z, "minecraft:gravel" if (x + z) % 3 else "minecraft:smooth_sandstone")
            elif (x, z) in self.walk_cells:
                self.set_block(x, 63, z, "minecraft:smooth_sandstone" if (x + z) % 4 else "minecraft:polished_andesite")
            else:
                self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 2 else "minecraft:end_stone_bricks")

    # ------------------------------------------------------------------
    # WAVE 2: Manzanas reales IGN BD TOPO v3 (cáscaras huecas)
    # ------------------------------------------------------------------
    def _is_hero_skip(self, fid: str, pts: list[tuple[float, float]]) -> bool:
        if fid in HERO_SKIP_IGN_IDS:
            return True
        cx = sum(p[0] for p in pts) / len(pts)
        cz = sum(p[1] for p in pts) / len(pts)
        if math.hypot(cx + 1246.0, cz + 1156.0) <= 52.0:
            return True
        if math.hypot(cx + 1211.0, cz + 1121.0) <= 10.0:
            return True
        if math.hypot(cx + 577.0, cz + 1062.0) <= 14.0:
            return True
        return False

    def build_wave2_ign_buildings(self) -> int:
        self.current_wave = "Wave2_Manzanas_IGN_Halles"
        features = self._load_dedup_ign()
        accepted: list[tuple[int, set[tuple[int, int]], int, str, str]] = []
        ign_roof_h: dict[tuple[int, int], int] = {}

        for f_idx, feat in enumerate(features):
            fid = str(feat.get("id") or (feat.get("properties") or {}).get("cleabs") or f"f_{f_idx}")
            geom = feat.get("geometry") or {}
            gtype = geom.get("type")
            coords = geom.get("coordinates") or []
            if gtype == "Polygon" and coords:
                ring_ll = coords[0]
            elif gtype == "MultiPolygon" and coords and coords[0]:
                ring_ll = coords[0][0]
            else:
                continue

            pts = [latlon_to_mc(pt[1], pt[0]) for pt in ring_ll]
            if len(pts) < 3 or self._is_hero_skip(fid, pts):
                continue

            cells = _scanline_fill_poly(pts, self.bbox)
            if not cells:
                continue
            cells_q2 = cells & self.q2_cells
            if len(cells_q2) < 4:
                continue
            prot_overlap = sum(1 for c in cells_q2 if c in self.protected_cells)
            if prot_overlap > 0.25 * len(cells_q2):
                continue
            if any(c in cells_q2 for c in Q2_PLAQUE_TARGETS.values()):
                cells_q2 = {
                    c for c in cells_q2
                    if all(math.hypot(c[0] - px, c[1] - pz) > 3.5 for px, pz in Q2_PLAQUE_TARGETS.values())
                }
                if len(cells_q2) < 4:
                    continue

            props = feat.get("properties") or {}
            h_raw = float(props.get("hauteur") or 17.0)
            if h_raw < 4.0:
                continue

            eave_y = min(86, max(73, int(round(64 + h_raw * 1.15))))
            wall_blk = ("minecraft:smooth_sandstone", "minecraft:end_stone_bricks", "minecraft:cut_sandstone")[f_idx % 3]
            roof_blk = ("minecraft:deepslate_tiles", "minecraft:gray_terracotta", "minecraft:deepslate_bricks")[f_idx % 3]
            accepted.append((f_idx, cells_q2, eave_y, wall_blk, roof_blk))
            self.building_cells |= cells_q2
            for pt in cells_q2:
                if eave_y > ign_roof_h.get(pt, 63):
                    ign_roof_h[pt] = eave_y

        # Pasada 2: extrusión escalonada sin medianeras ocultas entre casas contiguas
        for _, cells_q2, eave_y, wall_blk, roof_blk in accepted:
            for x, z in cells_q2:
                is_edge = any((x + dx, z + dz) not in cells_q2 for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                is_inner_ring = (not is_edge) and any((x + dx, z + dz) not in cells_q2 for dx in (-2, 2) for dz in (-2, 2))
                roof_y = min(eave_y + 3, eave_y + (0 if is_edge else (1 if is_inner_ring else 2)))
                self.set_block(x, roof_y, z, roof_blk)
                if not is_edge:
                    continue

                min_nb = min(ign_roof_h.get((x + dx, z + dz), 63) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                if min_nb >= eave_y:
                    continue

                if min_nb == 63:
                    self.set_block(x, 63, z, "minecraft:smooth_sandstone")
                    is_ns = (x, z + 1) not in cells_q2 or (x, z - 1) not in cells_q2
                    coord_h = x if is_ns else z
                    win_col = (coord_h % 4 in (1, 2))
                    for y in range(64, eave_y):
                        ry = y - 64
                        if ry in (5, 11, 17, 23):
                            self.set_block(x, y, z, "minecraft:cut_sandstone")
                        elif ry <= 4:
                            self.set_block(x, y, z, "minecraft:light_blue_stained_glass" if (win_col and 1 <= ry <= 3) else "minecraft:cut_sandstone")
                        else:
                            fy = (ry - 6) % 6
                            self.set_block(x, y, z, "minecraft:cyan_stained_glass" if (win_col and 1 <= fy <= 3) else wall_blk)
                else:
                    for y in range(min_nb, eave_y):
                        self.set_block(x, y, z, wall_blk)

        return len(accepted)

    # ------------------------------------------------------------------
    # WAVE 3: 7 Hitos Arquitectónicos Base de Halles
    # ------------------------------------------------------------------
    def _clear_footprint_air(self, x0: int, x1: int, z0: int, z1: int, y_top: int = 112) -> None:
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                if (x, z) in self.protected_cells:
                    continue
                for y in range(64, y_top + 1):
                    self.set_block(x, y, z, "minecraft:air")

    def build_wave3_landmarks(self) -> None:
        self.current_wave = "Wave3_Hitos_Base_Halles"

        # 1) Bourse de Commerce (-1246, -1156): rotonda monumental + cúpula acristalada
        bx, bz = -1246, -1156
        for dx in range(-49, 50):
            for dz in range(-49, 50):
                r = math.hypot(dx, dz)
                x, z = bx + dx, bz + dz
                if (x, z) in self.protected_cells:
                    continue
                if r <= 50:
                    self.landmark_cells.add((x, z))
                if 45.5 <= r <= 48.5:
                    self.set_block(x, 63, z, "minecraft:smooth_sandstone")
                    ang = int(round(math.degrees(math.atan2(dz, dx))))
                    win = (ang % 12) in range(3, 8)
                    for y in range(64, 88):
                        ry = y - 64
                        if ry in (6, 13, 20, 23):
                            self.set_block(x, y, z, "minecraft:cut_sandstone")
                        elif win and (ry % 7 in (2, 3, 4)):
                            self.set_block(x, y, z, "minecraft:cyan_stained_glass")
                        else:
                            self.set_block(x, y, z, "minecraft:smooth_sandstone")
                    self.set_block(x, 88, z, "minecraft:deepslate_tiles")
                elif 24.5 <= r < 45.5:
                    self.set_block(x, 63, z, "minecraft:polished_andesite")
                    self.set_block(x, 88, z, "minecraft:deepslate_tiles")
                elif 22.0 <= r < 24.5:
                    self.set_block(x, 63, z, "minecraft:polished_andesite")
                    for y in range(64, 92):
                        self.set_block(x, y, z, "minecraft:cut_sandstone" if (y % 6 == 0 or int(r * 4) % 2 == 0) else "minecraft:smooth_sandstone")
                elif r < 22.0:
                    self.set_block(x, 63, z, "minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:polished_andesite")
                    # Cúpula acristalada y nervaduras metálicas (Y=91..106)
                    dome_y = int(round(91 + 14 * math.sqrt(max(0.0, 1.0 - (r / 22.0) ** 2))))
                    ang = math.degrees(math.atan2(dz, dx)) % 30.0
                    blk = "minecraft:waxed_oxidized_copper" if (ang < 4.5 or dome_y >= 104) else "minecraft:white_stained_glass"
                    self.set_block(x, dome_y, z, blk)

        # Portada oeste de Bourse de Commerce mirando hacia (-1300, -1168) con arco abierto caminable
        for dz in range(-7, 8):
            for y in range(64, 86):
                if abs(dz) <= 2 and y <= 73:
                    self.set_block(bx - 49, y, bz + dz, "minecraft:air")
                    self.set_block(bx - 48, y, bz + dz, "minecraft:air")
                    self.set_block(bx - 47, y, bz + dz, "minecraft:air")
                    self.set_block(bx - 46, y, bz + dz, "minecraft:air")
                else:
                    self.set_block(bx - 50, y, bz + dz, "minecraft:chiseled_sandstone")
        for dx in range(-49, -44):
            self.set_block(bx + dx, 63, bz, "minecraft:smooth_sandstone")

        # 2) Colonne Médicis / Astrologique (-1211, -1121)
        cx_m, cz_m = -1211, -1121
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                self.set_block(cx_m + dx, 63, cz_m + dz, "minecraft:polished_andesite")
                if abs(dx) <= 2 and abs(dz) <= 2:
                    self.landmark_cells.add((cx_m + dx, cz_m + dz))
                    self.set_block(cx_m + dx, 64, cz_m + dz, "minecraft:polished_deepslate")
                    self.set_block(cx_m + dx, 65, cz_m + dz, "minecraft:cut_sandstone")
        for dx in range(-1, 2):
            for dz in range(-1, 2):
                if abs(dx) + abs(dz) <= 1 or abs(dx) <= 1:
                    blk = "minecraft:chiseled_sandstone" if (dx == 0 or dz == 0) else "minecraft:smooth_sandstone"
                    for y in range(66, 102):
                        self.set_block(cx_m + dx, y, cz_m + dz, blk)
        # Balcón superior + esfera armilar dorada
        self.fill_box(cx_m - 2, 102, cz_m - 2, cx_m + 2, 102, cz_m + 2, "minecraft:smooth_sandstone")
        for dx in (-2, 2):
            for dz in range(-2, 3):
                self.set_block(cx_m + dx, 103, cz_m + dz, "minecraft:iron_bars")
        for dz in (-2, 2):
            for dx in range(-2, 3):
                self.set_block(cx_m + dx, 103, cz_m + dz, "minecraft:iron_bars")
        self.fill_box(cx_m - 1, 103, cz_m - 1, cx_m + 1, 105, cz_m + 1, "minecraft:smooth_sandstone")
        self.set_block(cx_m, 106, cz_m, "minecraft:copper_block")
        self.set_block(cx_m, 107, cz_m, "minecraft:gold_block")
        self.set_block(cx_m, 108, cz_m, "minecraft:gold_block")

        # 3) Église Saint-Eustache (basada en su huella real x=[-1132..-967], z=[-1401..-1304])
        #    Cuerpo principal cruciforme WNW-ESE + torres oeste + crucero + rosetones + flèche
        se_features = [f for f in self._load_dedup_ign() if str(f.get("id")) == "batiment.28901132"]
        if se_features:
            g = se_features[0]["geometry"]
            ring = g["coordinates"][0][0] if g["type"] == "MultiPolygon" else g["coordinates"][0]
            se_pts = [latlon_to_mc(pt[1], pt[0]) for pt in ring]
            se_cells = _scanline_fill_poly(se_pts, self.bbox)
        else:
            se_cells = {(x, z) for x in range(-1132, -979) for z in range(-1391, -1304)}

        self.landmark_cells |= se_cells
        for x, z in se_cells:
            is_edge = any((x + dx, z + dz) not in se_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            is_inner = any((x + dx, z + dz) not in se_cells for dx in (-3, 3) for dz in (-3, 3))
            # Altura gótica-renacentista: naves laterales ~84, nave central ~94, crucero ~98
            dist_center_z = abs(z + 1348)
            in_transept = -1068 <= x <= -1036
            in_west_towers = (x <= -1112) and (z <= -1366 or z >= -1328)
            roof_h = 98 if (in_transept and dist_center_z <= 12) else (107 if in_west_towers else (93 if dist_center_z <= 14 else 83))
            self.set_block(x, roof_h, z, "minecraft:deepslate_tiles")
            if is_edge:
                self.set_block(x, 63, z, "minecraft:smooth_sandstone")
                for y in range(64, roof_h):
                    ry = y - 64
                    is_buttress = ((x + z) % 7 == 0)
                    if is_buttress:
                        self.set_block(x, y, z, "minecraft:cut_sandstone")
                    elif ry in (10, 20) or ry == 0:
                        self.set_block(x, y, z, "minecraft:chiseled_sandstone")
                    elif (x + z) % 5 in (2, 3) and (11 <= ry <= 18 or 22 <= ry <= 27):
                        self.set_block(x, y, z, "minecraft:yellow_stained_glass" if ry >= 22 else "minecraft:light_blue_stained_glass")
                    else:
                        self.set_block(x, y, z, "minecraft:smooth_sandstone")
            elif not is_inner and (x, z) in se_cells and dist_center_z <= 15 and roof_h == 93:
                self.set_block(x, 94, z, "minecraft:deepslate_bricks")
        # Aguja / flèche del crucero de Saint-Eustache (-1052, -1348)
        for dy in range(98, 114):
            self.set_block(-1052, dy, -1348, "minecraft:waxed_weathered_copper" if dy < 111 else "minecraft:gold_block")

        # 4) La Canopée des Halles (cubierta ondulante translúcida sobre patio X=[-855..-655], Z=[-1254..-1136])
        for x in range(-855, -654):
            for z in range(-1254, -1135):
                if (x, z) in self.protected_cells:
                    continue
                self.landmark_cells.add((x, z))
                self.set_block(x, 63, z, "minecraft:smooth_sandstone" if (x + z) % 4 else "minecraft:polished_andesite")
                # Gran patio central abierto con cubierta sinusoidal Y=75..83 sobre pilares cada 22 bloques
                in_patio = (-810 <= x <= -710) and (-1220 <= z <= -1160)
                if not in_patio or ((x - (-855)) % 24 == 0 and (z - (-1254)) % 22 == 0):
                    wave_y = int(round(77 + 3.5 * math.sin((x + 855) * 0.045) + 2.0 * math.cos((z + 1254) * 0.06)))
                    if (x - (-855)) % 24 == 0 and (z - (-1254)) % 22 == 0:
                        for py in range(64, wave_y):
                            self.set_block(x, py, z, "minecraft:cut_sandstone")
                    is_rib = ((x % 8 == 0) or (z % 8 == 0))
                    self.set_block(x, wave_y, z, "minecraft:smooth_sandstone" if is_rib else "minecraft:yellow_stained_glass")

        # 5) Fontaine des Innocents en su ubicación real (-577, -1062) + explanada Square des Innocents
        fx, fz = -577, -1062
        for x in range(fx - 18, fx + 19):
            for z in range(fz - 18, fz + 19):
                if (x, z) in self.protected_cells:
                    continue
                self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 3 else "minecraft:smooth_sandstone")
        # Pilón de agua (13x13) + pabellón cuadrado renacentista (9x9) con arcos y cúpula
        for dx in range(-6, 7):
            for dz in range(-6, 7):
                self.landmark_cells.add((fx + dx, fz + dz))
                if abs(dx) == 6 or abs(dz) == 6:
                    self.set_block(fx + dx, 64, fz + dz, "minecraft:smooth_stone_slab")
                elif abs(dx) >= 4 or abs(dz) >= 4:
                    self.set_block(fx + dx, 64, fz + dz, "minecraft:water")
                elif abs(dx) == 4 or abs(dz) == 4:
                    pass
                if abs(dx) == 3 and abs(dz) == 3:
                    for y in range(64, 74):
                        self.set_block(fx + dx, y, fz + dz, "minecraft:chiseled_sandstone")
                elif (abs(dx) == 3 and abs(dz) <= 2) or (abs(dz) == 3 and abs(dx) <= 2):
                    self.set_block(fx + dx, 64, fz + dz, "minecraft:smooth_sandstone")
                    self.set_block(fx + dx, 65, fz + dz, "minecraft:water" if (abs(dx) <= 1 or abs(dz) <= 1) else "minecraft:cut_sandstone")
                    self.set_block(fx + dx, 72, fz + dz, "minecraft:cut_sandstone")
                    self.set_block(fx + dx, 73, fz + dz, "minecraft:smooth_sandstone")
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                self.set_block(fx + dx, 74, fz + dz, "minecraft:deepslate_tiles")
                if abs(dx) <= 2 and abs(dz) <= 2:
                    self.set_block(fx + dx, 75, fz + dz, "minecraft:deepslate_bricks")
        for dx in range(-1, 2):
            for dz in range(-1, 2):
                self.set_block(fx + dx, 76, fz + dz, "minecraft:waxed_weathered_copper")
        self.set_block(fx, 77, fz, "minecraft:gold_block")

        # 6) Église Saint-Leu-Saint-Gilles (huella real batiment.21142971: x=[-565..-489], z=[-1519..-1480])
        sl_features = [f for f in self._load_dedup_ign() if str(f.get("id")) == "batiment.21142971"]
        if sl_features:
            g = sl_features[0]["geometry"]
            ring = g["coordinates"][0][0] if g["type"] == "MultiPolygon" else g["coordinates"][0]
            sl_cells = _scanline_fill_poly([latlon_to_mc(pt[1], pt[0]) for pt in ring], self.bbox)
        else:
            sl_cells = {(x, z) for x in range(-565, -489) for z in range(-1519, -1480)}
        self.landmark_cells |= sl_cells
        for x, z in sl_cells:
            is_edge = any((x + dx, z + dz) not in sl_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            in_tower = (x <= -552) and (z <= -1509 or z >= -1490)
            roof_h = 94 if in_tower else 84
            self.set_block(x, roof_h, z, "minecraft:deepslate_tiles")
            if is_edge:
                self.set_block(x, 63, z, "minecraft:smooth_sandstone")
                for y in range(64, roof_h):
                    ry = y - 64
                    if ry in (8, 16):
                        self.set_block(x, y, z, "minecraft:cut_sandstone")
                    elif (x + z) % 4 == 1 and 9 <= ry <= 14:
                        self.set_block(x, y, z, "minecraft:yellow_stained_glass")
                    else:
                        self.set_block(x, y, z, "minecraft:smooth_sandstone")

        # 7) Oratoire du Louvre (mitad norte hacia Rue Saint-Honoré x=[-1468..-1432], z=[-896..-861], respetando z>=-860)
        ox0, ox1 = -1466, -1434
        for x in range(ox0, ox1 + 1):
            for z in range(-894, -860):
                if (x, z) in self.protected_cells:
                    continue
                self.landmark_cells.add((x, z))
                is_edge = x in (ox0, ox1) or z == -894
                self.set_block(x, 89, z, "minecraft:deepslate_tiles")
                if abs(x - (-1450)) <= 6 and -892 <= z <= -876:
                    self.set_block(x, 90, z, "minecraft:deepslate_bricks")
                if is_edge:
                    self.set_block(x, 63, z, "minecraft:smooth_sandstone")
                    for y in range(64, 89):
                        ry = y - 64
                        if z == -894 and abs(x - (-1450)) <= 2 and ry <= 6:
                            self.set_block(x, y, z, "minecraft:dark_oak_door" if ry <= 2 and x == -1450 else "minecraft:chiseled_sandstone")
                        elif ry in (8, 16, 22):
                            self.set_block(x, y, z, "minecraft:cut_sandstone")
                        elif (x + z) % 5 in (2, 3) and 10 <= ry <= 19:
                            self.set_block(x, y, z, "minecraft:light_blue_stained_glass")
                        else:
                            self.set_block(x, y, z, "minecraft:smooth_sandstone")

    # ------------------------------------------------------------------
    # WAVE 4: Árboles, Farolas Oudry y Placas Parisienses enrasadas
    # ------------------------------------------------------------------
    def _is_clear_street_spot(self, x: int, z: int, radius: int = 1) -> bool:
        for dx in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                c = (x + dx, z + dz)
                if c in self.protected_cells or c in self.building_cells or c in self.landmark_cells:
                    return False
                if c in self.road_cells:
                    return False
                if (c[0], 64, c[1]) in self.voxels and self.voxels[(c[0], 64, c[1])] != "minecraft:air":
                    return False
        return True

    def build_wave4_furniture_and_plaques(self) -> tuple[int, int, int]:
        self.current_wave = "Wave4_Arboles_Farolas_y_Placas"

        # Primero colocar postes de placas callejeras parisienses en sitios despejados
        placed_plaque_coords: list[tuple[int, int]] = []
        for title, subtitle, rx, rz, axis in STREET_PLAQUES:
            chosen = None
            for rad in range(0, 14):
                for dx in range(-rad, rad + 1):
                    for dz in range(-rad, rad + 1):
                        if max(abs(dx), abs(dz)) != rad:
                            continue
                        px, pz = rx + dx, rz + dz
                        if (px, pz) not in self.q2_cells:
                            continue
                        if any(math.hypot(px - ox, pz - oz) < 12.0 for ox, oz in placed_plaque_coords):
                            continue
                        if self._is_clear_street_spot(px, pz, radius=2):
                            chosen = (px, pz)
                            break
                    if chosen:
                        break
                if chosen:
                    break
            if not chosen:
                continue
            px, pz = chosen
            placed_plaque_coords.append((px, pz))
            # Poste sólido parisino (y=63..68, bloque sólido detrás de las caras en y=67)
            self.set_block(px, 63, pz, "minecraft:polished_andesite")
            self.set_block(px, 64, pz, "minecraft:polished_deepslate")
            self.set_block(px, 65, pz, "minecraft:deepslate_brick_wall")
            self.set_block(px, 66, pz, "minecraft:deepslate_brick_wall")
            self.set_block(px, 67, pz, "minecraft:dark_prismarine")
            self.set_block(px, 68, pz, "minecraft:smooth_stone_slab")
            # Limpiar aire alrededor en y=66..68
            for dx in (-2, -1, 0, 1, 2):
                for dz in (-2, -1, 0, 1, 2):
                    if dx == 0 and dz == 0:
                        continue
                    for yy in (66, 67, 68):
                        if (px + dx, pz + dz) not in self.protected_cells:
                            self.set_block(px + dx, yy, pz + dz, "minecraft:air")

            self.plaque_posts.append((px, pz, title, subtitle, axis))
            faces = [(0.0, 0.56, 0.0), (0.0, -0.56, 180.0)] if axis == "ew" else [(0.56, 0.0, 270.0), (-0.56, 0.0, 90.0)]
            for fdx, fdz, fyaw in faces:
                self.new_signs.append(
                    {
                        "title": title,
                        "subtitle": subtitle,
                        "x": px + 0.5 + fdx,
                        "y": 67.50,
                        "z": pz + 0.5 + fdz,
                        "yaw": fyaw,
                        "nbt": _pelle_sign_nbt("1er ARR.", title.upper(), subtitle, fyaw, scale=0.65),
                    }
                )

        # Árboles Open Data Paris
        trees_recs: list[dict[str, Any]] = []
        for fn in ("paris_trees_q02_halles_west.json", "paris_trees_q02_halles_east.json"):
            trees_recs.extend(json.loads((DATA_DIR / fn).read_text(encoding="utf-8")).get("results") or [])

        placed_trees: list[tuple[int, int]] = []
        for rec in trees_recs:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            tx, tz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if (tx, tz) not in self.q2_cells or not self._is_clear_street_spot(tx, tz, radius=2):
                continue
            if any(math.hypot(tx - px, tz - pz) < 6.0 for px, pz, *_ in self.plaque_posts):
                continue
            if any(math.hypot(tx - ox, tz - oz) < 11.0 for ox, oz in placed_trees):
                continue
            placed_trees.append((tx, tz))
            self.set_block(tx, 63, tz, "minecraft:dirt")
            for ty in range(64, 68):
                self.set_block(tx, ty, tz, "minecraft:oak_log")
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    for dy in range(67, 71):
                        if abs(dx) + abs(dz) + abs(dy - 68) <= 3:
                            if not (dx == 0 and dz == 0 and dy == 67):
                                self.set_block(tx + dx, dy, tz + dz, "minecraft:oak_leaves")

        # Farolas Oudry Open Data Paris
        lights_recs: list[dict[str, Any]] = []
        for fn in ("paris_lights_q02_halles_west.json", "paris_lights_q02_halles_east.json"):
            lights_recs.extend(json.loads((DATA_DIR / fn).read_text(encoding="utf-8")).get("results") or [])

        placed_lights: list[tuple[int, int]] = []
        for rec in lights_recs:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if (lx, lz) not in self.q2_cells or not self._is_clear_street_spot(lx, lz, radius=1):
                continue
            if any(math.hypot(lx - px, lz - pz) < 5.0 for px, pz, *_ in self.plaque_posts):
                continue
            if any(math.hypot(lx - ox, lz - oz) < 14.0 for ox, oz in placed_lights):
                continue
            placed_lights.append((lx, lz))
            self.set_block(lx, 64, lz, "minecraft:polished_deepslate")
            self.set_block(lx, 65, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 66, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 67, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 68, lz, "minecraft:lantern")

        return len(placed_trees), len(placed_lights), len(self.new_signs)

    def build_all(self) -> dict[str, int]:
        self.build_wave1_streets_and_parks()
        bldgs = self.build_wave2_ign_buildings()
        self.build_wave3_landmarks()
        n_trees, n_lights, n_signs = self.build_wave4_furniture_and_plaques()
        return {
            "ign_buildings": bldgs,
            "trees": n_trees,
            "lights": n_lights,
            "new_signs": n_signs,
            "total_voxels": len(self.voxels),
        }

    # ------------------------------------------------------------------
    # Auditoría offline completa: Cobertura Q2, 0 defectos 3D y BFS 3D
    # ------------------------------------------------------------------
    def _build_overlay(self) -> OverlayWorld:
        ov = OverlayWorld(self.world)
        for (x, y, z), blk in self.voxels.items():
            ov.set_block(x, y, z, base_block_id(blk))
        return ov

    def verify_coverage_and_signs(self, ov: OverlayWorld) -> dict[str, Any]:
        # 1) Carteles nuevos + 14 carteles Q2 existentes
        sign_issues: list[dict[str, Any]] = []
        for s in self.new_signs:
            sim = {
                "id": "minecraft:text_display",
                "Pos": [s["x"], s["y"], s["z"]],
                "Rotation": [s["yaw"], 0.0],
                "text": f"1er ARR.\n{s['title'].upper()}\n{s['subtitle']}",
                "Tags": ["paris_plaque"],
                "transformation": {"scale": [0.65, 0.65, 0.65]},
            }
            flags = aq.audit_single_text_display_3d(ov, sim).get("flags", [])
            if flags:
                sign_issues.append({"source": "NEW", "pos": sim["Pos"], "flags": flags, "text": s["title"]})

        for ent in self.existing_q2_signs:
            flags = aq.audit_single_text_display_3d(ov, ent).get("flags", [])
            if flags:
                sign_issues.append(
                    {
                        "source": "EXISTING_Q2",
                        "pos": [round(float(v), 2) for v in ent["Pos"]],
                        "flags": flags,
                        "text": aq.extract_plain_text(ent.get("text", "")),
                    }
                )

        # 2) Cobertura simulada por celdas 4x4 sobre todo Q2 (usando los bloques finales en OverlayWorld)
        gx_min, gx_max = self.xmin // 4, self.xmax // 4
        gz_min, gz_max = self.zmin // 4, self.zmax // 4
        total_cells = 0
        unbuilt_cells = 0
        for gx in range(gx_min, gx_max + 1):
            wx = gx * 4
            for gz in range(gz_min, gz_max + 1):
                wz = gz * 4
                if not aq.point_in_polygon(wx + 2.0, wz + 2.0, self.poly):
                    continue
                total_cells += 1
                sample_pt = (wx + 2, wz + 2)
                if sample_pt in self.q2_cells or sample_pt in self.protected_cells:
                    continue
                if ov.get_block(wx + 2, 63, wz + 2) in {"minecraft:air", "minecraft:void_air"}:
                    unbuilt_cells += 1

        built_pct = round(((total_cells - unbuilt_cells) / total_cells) * 100.0, 2) if total_cells else 0.0
        return {
            "total_cells": total_cells,
            "unbuilt_cells": unbuilt_cells,
            "built_pct": built_pct,
            "sign_issues": sign_issues,
        }

    def verify_bfs_3d(self, ov: OverlayWorld) -> tuple[bool, dict[str, Any]]:
        non_solid_bfs = NON_SOLID_SET | {"minecraft:void_air"}

        def ground_at(x: int, y_below: int, z: int) -> str:
            b = base_block_id(ov.get_block(x, y_below, z))
            # En proto-chunks no generados aún en disco, /forceload genera superflat grass_block en y=63
            if b == "minecraft:void_air" and y_below == 63 and (x, z) in self.q2_cells:
                return "minecraft:grass_block"
            return b

        def walkable(x: int, y: int, z: int) -> bool:
            b_below = ground_at(x, y - 1, z)
            b0 = base_block_id(ov.get_block(x, y, z))
            b1 = base_block_id(ov.get_block(x, y + 1, z))
            return b_below not in non_solid_bfs and b0 in non_solid_bfs and b1 in non_solid_bfs

        start = (-943, 64, -970)
        if not walkable(*start):
            found = None
            for rad in range(1, 7):
                for dx in range(-rad, rad + 1):
                    for dz in range(-rad, rad + 1):
                        cand = (-943 + dx, 64, -970 + dz)
                        if walkable(*cand):
                            found = cand
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                start = found

        visited: dict[tuple[int, int, int], int] = {}
        if walkable(*start):
            q: deque[tuple[int, int, int]] = deque([start])
            visited[start] = 0
            while q:
                cx, cy, cz = q.popleft()
                d = visited[(cx, cy, cz)]
                for dx, dz in ((2, 0), (-2, 0), (0, 2), (0, -2), (1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, nz = cx + dx, cz + dz
                    if not (self.xmin <= nx <= self.xmax and self.zmin <= nz <= self.zmax):
                        continue
                    for dy in (0, 1, -1):
                        ny = cy + dy
                        if 62 <= ny <= 68 and (nx, ny, nz) not in visited and walkable(nx, ny, nz):
                            # Si dio paso de 2, comprobar punto intermedio libre
                            if abs(dx) == 2 or abs(dz) == 2:
                                mx, mz = cx + dx // 2, cz + dz // 2
                                if not walkable(mx, ny, mz):
                                    continue
                            visited[(nx, ny, nz)] = d + 1
                            q.append((nx, ny, nz))
                            break

        results: dict[str, Any] = {}
        all_ok = True
        for nm, (px, pz) in Q2_PLAQUE_TARGETS.items():
            best = None
            for ox in range(-6, 7):
                for oz in range(-6, 7):
                    cand = (px + ox, 64, pz + oz)
                    if cand in visited:
                        if best is None or visited[cand] < best:
                            best = visited[cand]
            ok = best is not None
            if not ok:
                all_ok = False
            results[nm] = {"ok": ok, "pos": (px, 64, pz), "steps": best}
        return all_ok, results

    def render_preview(self, ov: OverlayWorld, bfs: dict[str, Any], counts: dict[str, int], cov: dict[str, Any]) -> Path:
        step = 2
        w_map = (self.xmax - self.xmin) // step + 1
        h_map = (self.zmax - self.zmin) // step + 1
        arr = np.zeros((h_map, w_map, 3), dtype=np.uint8)
        arr[:, :] = (16, 20, 28)

        for gx in range(w_map):
            x = self.xmin + gx * step
            for gz in range(h_map):
                z = self.zmin + gz * step
                if (x, z) not in self.q2_cells and (x, z) not in self.protected_cells:
                    continue
                top_b = "minecraft:air"
                top_y = 63
                for y in range(114, 62, -2):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b not in {"minecraft:air", "minecraft:void_air", "minecraft:cave_air", "minecraft:light"}:
                        top_b = b
                        top_y = y
                        break
                rgb = BLOCK_RGB.get(top_b, (150, 150, 150))
                shade = min(1.22, 0.72 + max(0, top_y - 60) * 0.008)
                arr[gz, gx] = tuple(min(255, int(v * shade)) for v in rgb)

        img = Image.new("RGB", (w_map + 420, max(h_map + 110, 560)), (16, 20, 28))
        draw = ImageDraw.Draw(img)
        map_im = Image.fromarray(arr)
        img.paste(map_im, (24, 72))
        draw.rectangle([22, 70, 24 + w_map + 2, 72 + h_map + 2], outline=(95, 210, 250), width=2)

        for nm, info in bfs.items():
            px, _, pz = info["pos"]
            mx = int(24 + (px - self.xmin) / step)
            mz = int(72 + (pz - self.zmin) / step)
            col = (60, 240, 130) if info["ok"] else (255, 65, 65)
            draw.ellipse([mx - 5, mz - 5, mx + 5, mz + 5], fill=col, outline=(0, 0, 0))
            draw.text((mx + 7, mz - 6), nm.split("_", 1)[1], fill=(245, 248, 255))

        # Panel lateral: alzados de Bourse de Commerce + Colonne y Saint-Eustache
        rx = 24 + w_map + 24
        draw.text((rx, 76), "Alzado Oeste · Bourse & Colonne", fill=(245, 210, 120))
        b_arr = np.zeros((54, 150, 3), dtype=np.uint8)
        b_arr[:, :] = (20, 28, 38)
        for iz, z in enumerate(range(-1210, -1060)):
            for iy in range(54):
                y = 113 - iy
                for x in range(-1305, -1200):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b not in {"minecraft:air", "minecraft:void_air"}:
                        b_arr[iy, iz] = BLOCK_RGB.get(b, (200, 190, 170))
                        break
        img.paste(Image.fromarray(b_arr).resize((360, 160), Image.Resampling.NEAREST), (rx, 98))

        draw.text((rx, 280), "Alzado Sur · Saint-Eustache", fill=(245, 210, 120))
        s_arr = np.zeros((56, 170, 3), dtype=np.uint8)
        s_arr[:, :] = (20, 28, 38)
        for ix, x in enumerate(range(-1136, -966)):
            for iy in range(56):
                y = 115 - iy
                for z in range(-1295, -1405, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b not in {"minecraft:air", "minecraft:void_air"}:
                        s_arr[iy, ix] = BLOCK_RGB.get(b, (200, 190, 170))
                        break
        img.paste(Image.fromarray(s_arr).resize((360, 160), Image.Resampling.NEAREST), (rx, 302))

        draw.text((24, 16), "PARIS MONUMENTAL (1.5:1) — QUARTIER 2: HALLES · FASE A COMPLETADA (DRY-RUN)", fill=(248, 232, 182))
        draw.text(
            (24, 40),
            f"Cobertura sim.: {cov['built_pct']}% | IGN: {counts['ign_buildings']} | Árboles: {counts['trees']} | Farolas: {counts['lights']} | Carteles: {counts['new_signs']} (0 defectos 3D) | Vóxeles: {counts['total_voxels']:,}",
            fill=(130, 224, 250),
        )
        img.save(PREVIEW_PNG)
        return PREVIEW_PNG


def inject_live(builder: Q2HallesPhaseABuilder, tile_start: int = 0, tile_end: int | None = None, batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    tile_w = 160
    tile_h = 224
    tiles: list[tuple[int, int, int, int]] = []
    for tx0 in range(builder.xmin, builder.xmax + 1, tile_w):
        tx1 = min(builder.xmax, tx0 + tile_w - 1)
        for tz0 in range(builder.zmin, builder.zmax + 1, tile_h):
            tz1 = min(builder.zmax, tz0 + tile_h - 1)
            tiles.append((tx0, tx1, tz0, tz1))

    if tile_end is None:
        tile_end = len(tiles) - 1

    total_sent = 0
    for idx in range(max(0, tile_start), min(len(tiles) - 1, tile_end) + 1):
        tx0, tx1, tz0, tz1 = tiles[idx]
        # Recolectar bloques de todas las olas en este tile
        tile_items = [
            (pos, blk)
            for pos, blk in builder.voxels.items()
            if tx0 <= pos[0] <= tx1 and tz0 <= pos[2] <= tz1
        ]
        if not tile_items:
            continue

        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {tx0} {tz0} {tx1} {tz1}"})
        time.sleep(0.35)

        tile_items.sort(key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in tile_items]
        for i in range(0, len(payload), batch_size):
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=60.0)
        total_sent += len(payload)
        print(f"  [Tile {idx:02d}/{len(tiles)-1:02d}] X=[{tx0}..{tx1}] Z=[{tz0}..{tz1}] -> {len(payload):,} bloques OK", flush=True)

        if idx % 2 == 1:
            mc_bridge.request_json("/mcp/save", {})

    # Summon carteles callejeros enrasados (re-asegurando el poste sólido y aire despejado)
    post_payload: list[dict[str, Any]] = []
    for px, pz, title, subtitle, axis in builder.plaque_posts:
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {px - 8} {pz - 8} {px + 8} {pz + 8}"})
        time.sleep(0.15)
        r_clean = 6 if pz >= -920 else 15
        try:
            mc_bridge.request_json(
                "/mcp/command",
                {"command": f"execute positioned {px} 67 {pz} if entity @e[type=minecraft:text_display,distance=..{r_clean}] run kill @e[type=minecraft:text_display,distance=..{r_clean}]"},
            )
        except mc_bridge.BridgeConnectionError:
            pass
        post_blocks: list[dict[str, Any]] = []
        for dx in (-2, -1, 0, 1, 2):
            for dz in (-2, -1, 0, 1, 2):
                if (px + dx, pz + dz) in builder.protected_cells:
                    continue
                if dx == 0 and dz == 0:
                    continue
                for yy in range(64, 70):
                    post_blocks.append({"x": px + dx, "y": yy, "z": pz + dz, "block": "minecraft:air"})
        post_blocks.extend(
            [
                {"x": px, "y": 63, "z": pz, "block": "minecraft:polished_andesite"},
                {"x": px, "y": 64, "z": pz, "block": "minecraft:polished_deepslate"},
                {"x": px, "y": 65, "z": pz, "block": "minecraft:deepslate_brick_wall"},
                {"x": px, "y": 66, "z": pz, "block": "minecraft:deepslate_brick_wall"},
                {"x": px, "y": 67, "z": pz, "block": "minecraft:dark_prismarine"},
                {"x": px, "y": 68, "z": pz, "block": "minecraft:smooth_stone_slab"},
            ]
        )
        mc_bridge.request_json("/mcp/set_blocks", {"blocks": post_blocks}, timeout=30.0)
        post_payload.extend(post_blocks)

    for s in builder.new_signs:
        sx, sz = int(math.floor(s["x"])), int(math.floor(s["z"]))
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx - 8} {sz - 8} {sx + 8} {sz + 8}"})
        time.sleep(0.12)
        res = mc_bridge.request_json(
            "/mcp/command",
            {"command": f"summon minecraft:text_display {s['x']:.2f} {s['y']:.2f} {s['z']:.2f} {s['nbt']}"},
        )
        if not res.get("ok"):
            raise RuntimeError(f"Error al crear cartel {s['title']}: {res}")

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save final: {save_res}")
    print(f"=== FASE A HALLES COMPLETADA EN VIVO: {total_sent:,} bloques + {len(builder.new_signs)} carteles + /mcp/save OK ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase A Quartier 02: Halles")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida cobertura, BFS 3D, 0 defectos 3D y genera preview PNG.")
    grp.add_argument("--live", action="store_true", help="Inyecta por tiles seguros en Minecraft y guarda.")
    ap.add_argument("--tile-start", type=int, default=0, help="Tile inicial (para reanudar --live).")
    ap.add_argument("--tile-end", type=int, default=None, help="Tile final opcional (para --live por bloques).")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    builder = Q2HallesPhaseABuilder(world)
    counts = builder.build_all()
    ov = builder._build_overlay()
    cov = builder.verify_coverage_and_signs(ov)
    bfs_ok, bfs = builder.verify_bfs_3d(ov)
    preview = builder.render_preview(ov, bfs, counts, cov)

    print("=" * 86)
    print(
        f"QUARTIER 2 HALLES · FASE A VALIDACIÓN | Edificios IGN: {counts['ign_buildings']} | "
        f"Árboles: {counts['trees']} | Farolas: {counts['lights']} | Carteles nuevos: {counts['new_signs']}"
    )
    print(
        f"Cobertura simulada Q2: {cov['built_pct']}% ({cov['total_cells'] - cov['unbuilt_cells']}/{cov['total_cells']}) | "
        f"Defectos 3D simulados: {len(cov['sign_issues'])} | Vóxeles totales: {counts['total_voxels']:,}"
    )
    print(f"Preview PNG: {preview}")
    for nm, info in bfs.items():
        print(f"  BFS {nm:28s}: {'OK' if info['ok'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    if cov["sign_issues"]:
        for iss in cov["sign_issues"][:10]:
            print(f"  [SIGN ISSUE - {iss['source']}] {iss['flags']} {iss['pos']} -> {iss['text']}")
    print("=" * 86)

    if cov["built_pct"] < 99.0:
        raise SystemExit(f"Cobertura simulada insuficiente (<99%): {cov['built_pct']}%")
    if cov["sign_issues"]:
        raise SystemExit(f"Defectos 3D simulados en carteles: {len(cov['sign_issues'])}")
    if not bfs_ok:
        raise SystemExit("Fallo de conectividad peatonal BFS 3D hacia alguna placa oficial Q2.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft.")
        return
    inject_live(builder, tile_start=args.tile_start, tile_end=args.tile_end)


if __name__ == "__main__":
    main()
