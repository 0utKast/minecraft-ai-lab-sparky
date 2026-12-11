#!/usr/bin/env python3
"""
Fase B — Reconstrucción Monumental de las 7 Placas del Quartier 3 (Palais-Royal)
================================================================================
Construye con detalle arquitectónico realista las 7 localizaciones históricas del Q3,
ancla sus Pelles Starck, placas de fachada e invoca sus 7 guías NPC con memoria:
  1. Hospice des Quinze-Vingts (159 rue Saint-Honoré)       -> Frère Guillaume
  2. Banque de France (31 rue Croix-des-Petits-Champs)      -> Jean-Frédéric Perregaux
  3. Hôtel Lully (45 rue des Petits-Champs)                 -> Jean-Baptiste Lully
  4. Porte Saint-Honoré (161-163 rue Saint-Honoré)          -> Jeanne d'Arc
  5. Église Saint-Roch (296 rue Saint-Honoré)               -> Robert de Cotte
  6. La mort de Molière (40 rue de Richelieu + Fontaine)   -> Jean-Baptiste Poquelin (Molière)
  7. Olympe de Gouges (270 rue Saint-Honoré)                -> Olympe de Gouges

Validación offline (--dry-run):
  - Precarga Fase A (Q3PalaisRoyalBuilder) por debajo para auditar el mundo Q3 completo.
  - Verifica 100% IDs vanilla, 0 defectos 3D en TODOS los carteles (existentes + Fase A + Fase B),
    y BFS 3D estricto (radius=0, permitiendo escalones |dy|<=1) hacia TP, Pelles, NPCs e interiores.
  - Renderiza alzados (q03_palais_royal_phase_b_elevations.png) y vistas 3D isométricas
    (q03_palais_royal_phase_b_iso_3d.png) para inspección visual.

Uso:
  python paris_notre_dame/build_q03_palais_royal_phase_b.py --dry-run
  python paris_notre_dame/build_q03_palais_royal_phase_b.py --live
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
import time
from collections import deque
from typing import Dict, Iterable, List, Optional, Set, Tuple

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "minecraft_mcp"))

import audit_quartier as aq
import mc_bridge
from build_q02_plaque7_caisse_vero_oratoire import _native_plaque_nbt
from build_q03_palais_royal_phase_a import (
    BLOCK_RGB,
    PARIS_NAVY_BG,
    Q3PalaisRoyalBuilder,
    VALID_Q3_BLOCKS,
)
from build_history_plaque_scenes import STARCK_BG, _snbt_str, build_pelle_starck_nbt

VALID_PHASE_B_BLOCKS: Set[str] = VALID_Q3_BLOCKS | {
    "minecraft:blue_concrete",
    "minecraft:blue_terracotta",
    "minecraft:bricks",
    "minecraft:cut_sandstone_slab",
    "minecraft:dark_oak_planks",
    "minecraft:dark_oak_slab",
    "minecraft:dark_prismarine",
    "minecraft:glowstone",
    "minecraft:gold_block",
    "minecraft:oak_door",
    "minecraft:oak_planks",
    "minecraft:oak_stairs",
    "minecraft:oxidized_copper",
    "minecraft:polished_blackstone_bricks",
    "minecraft:polished_deepslate",
    "minecraft:quartz_block",
    "minecraft:quartz_pillar",
    "minecraft:quartz_slab",
    "minecraft:quartz_stairs",
    "minecraft:sandstone_stairs",
    "minecraft:sea_lantern",
    "minecraft:smooth_quartz",
    "minecraft:smooth_quartz_stairs",
    "minecraft:smooth_stone_slab",
    "minecraft:stone_brick_stairs",
    "minecraft:white_stained_glass",
    "minecraft:yellow_stained_glass",
    "minecraft:yellow_terracotta",
}

EXTRA_RGB: Dict[str, Tuple[int, int, int]] = {
    "minecraft:blue_concrete": (45, 72, 158),
    "minecraft:blue_terracotta": (58, 70, 118),
    "minecraft:bricks": (150, 92, 76),
    "minecraft:cut_sandstone_slab": (218, 204, 162),
    "minecraft:dark_oak_planks": (68, 44, 24),
    "minecraft:dark_oak_slab": (68, 44, 24),
    "minecraft:dark_prismarine": (54, 92, 82),
    "minecraft:glowstone": (244, 208, 120),
    "minecraft:gold_block": (244, 206, 56),
    "minecraft:oak_planks": (162, 130, 78),
    "minecraft:oxidized_copper": (82, 162, 134),
    "minecraft:polished_blackstone_bricks": (46, 44, 52),
    "minecraft:polished_deepslate": (64, 66, 74),
    "minecraft:quartz_block": (236, 232, 224),
    "minecraft:quartz_pillar": (228, 224, 216),
    "minecraft:quartz_slab": (232, 228, 220),
    "minecraft:quartz_stairs": (232, 228, 220),
    "minecraft:sandstone_stairs": (214, 200, 156),
    "minecraft:sea_lantern": (176, 222, 214),
    "minecraft:smooth_quartz": (238, 234, 226),
    "minecraft:smooth_quartz_stairs": (234, 230, 222),
    "minecraft:smooth_stone_slab": (164, 164, 164),
    "minecraft:stone_brick_stairs": (124, 124, 124),
    "minecraft:white_stained_glass": (230, 236, 242),
    "minecraft:yellow_stained_glass": (236, 214, 88),
    "minecraft:yellow_terracotta": (196, 152, 62),
    "minecraft:smooth_sandstone": (222, 208, 168),
    "minecraft:sandstone": (214, 200, 156),
    "minecraft:cut_sandstone": (218, 204, 162),
    "minecraft:chiseled_sandstone": (210, 196, 152),
    "minecraft:deepslate_tiles": (56, 58, 66),
    "minecraft:deepslate_tile_slab": (58, 60, 68),
    "minecraft:deepslate_bricks": (68, 70, 78),
    "minecraft:polished_andesite": (132, 136, 134),
    "minecraft:andesite": (136, 136, 136),
    "minecraft:smooth_stone": (158, 158, 158),
    "minecraft:iron_bars": (92, 98, 106),
    "minecraft:light_blue_stained_glass": (118, 168, 218),
    "minecraft:gray_stained_glass": (84, 92, 102),
    "minecraft:water": (48, 112, 216),
    "minecraft:lantern": (245, 196, 92),
    "minecraft:polished_blackstone": (44, 42, 50),
}

PELLE_BG = STARCK_BG
PELLE_SPECS: List[dict] = [
    {
        "id": "hospice_quinze_vingts",
        "x": -2045, "y": 64, "z": -887, "yaw": 180.0,
        "title": "HOSPICE DES QUINZE-VINGTS",
        "sub": "159 rue Saint-Honoré · San Luis (1260-1779)",
        "box": (-2062, -2030, -895, -860),
    },
    {
        "id": "banque_de_france",
        "x": -1622, "y": 64, "z": -1260, "yaw": -90.0,
        "title": "BANQUE DE FRANCE",
        "sub": "Hôtel de Toulouse · Mansart 1635 · Galerie Dorée",
        "box": (-1724, -1614, -1324, -1240),
    },
    {
        "id": "hotel_lully",
        "x": -2237, "y": 64, "z": -1466, "yaw": 180.0,
        "title": "HÔTEL DE LULLY",
        "sub": "45 rue des Petits-Champs · Gittard 1671",
        "box": (-2266, -2228, -1474, -1424),
    },
    {
        "id": "porte_saint_honore",
        "x": -2077, "y": 64, "z": -892, "yaw": 180.0,
        "title": "PORTE SAINT-HONORÉ",
        "sub": "Muralla de Carlos V (1380) · Juana de Arco (1429)",
        "box": (-2104, -2068, -908, -860),
    },
    {
        "id": "eglise_saint_roch",
        "x": -2438, "y": 64, "z": -980, "yaw": 180.0,
        "title": "ÉGLISE SAINT-ROCH",
        "sub": "296 rue Saint-Honoré · Robert de Cotte (1738)",
        "box": (-2480, -2404, -1180, -972),
    },
    {
        "id": "mort_de_moliere",
        "x": -2043, "y": 64, "z": -1350, "yaw": 90.0,
        "title": "LA MORT DE MOLIÈRE",
        "sub": "40 rue de Richelieu · 17 de febrero de 1673",
        "box": (-2064, -2008, -1366, -1268),
    },
    {
        "id": "olympe_de_gouges",
        "x": -2304, "y": 64, "z": -950, "yaw": 180.0,
        "title": "OLYMPE DE GOUGES",
        "sub": "270 rue Saint-Honoré · Declaración de 1791",
        "box": (-2314, -2286, -982, -942),
    },
]

FORCELOAD_ZONES: List[Tuple[str, int, int, int, int]] = [
    ("Z1_QuinzeVingts_y_PorteStHonore", -2112, -2030, -912, -858),
    ("Z2_BanqueDeFrance", -1728, -1610, -1328, -1238),
    ("Z3_HotelLully", -2272, -2224, -1480, -1420),
    ("Z4_EgliseSaintRoch", -2484, -2400, -1184, -970),
    ("Z5_Moliere_40_y_Fontaine", -2068, -2006, -1368, -1266),
    ("Z6_OlympeDeGouges", -2320, -2282, -986, -940),
]


class Q3PhaseBBuilder:
    def __init__(self):
        self.voxels: Dict[Tuple[int, int, int], str] = {}
        self.facade_plaques: List[dict] = []
        self.pelle_entities: List[dict] = []
        self.zone_voxels: Dict[str, Dict[Tuple[int, int, int], str]] = {z[0]: {} for z in FORCELOAD_ZONES}

    def _zone_for(self, x: int, z: int) -> str:
        for name, x0, x1, z0, z1 in FORCELOAD_ZONES:
            if x0 <= x <= x1 and z0 <= z <= z1:
                return name
        return FORCELOAD_ZONES[0][0]

    def set(self, x: int, y: int, z: int, block: str, zone: Optional[str] = None) -> None:
        if not (55 <= y <= 128):
            return
        # Seguridad estricta: jamás invadir Rue de Rivoli / Louvre ya construidos (z >= -860)
        if z >= -860:
            return
        self.voxels[(x, y, z)] = block
        zn = zone or self._zone_for(x, z)
        self.zone_voxels.setdefault(zn, {})[(x, y, z)] = block

    def fill(self, x0: int, x1: int, y0: int, y1: int, z0: int, z1: int, block: str, zone: Optional[str] = None) -> None:
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                for z in range(z0, z1 + 1):
                    self.set(x, y, z, block, zone)

    def clear_box(self, x0: int, x1: int, y0: int, y1: int, z0: int, z1: int, zone: Optional[str] = None) -> None:
        self.fill(x0, x1, y0, y1, z0, z1, "minecraft:air", zone)

    def _add_pelle_structure(self, spec: dict, zone: str) -> None:
        px, py, pz, yaw = spec["x"], spec["y"], spec["z"], spec["yaw"]
        # Pedestal limpio sin bloquear el entorno
        self.set(px, 63, pz, "minecraft:polished_andesite", zone)
        self.set(px, py, pz, "minecraft:polished_deepslate", zone)
        self.set(px, py + 1, pz, "minecraft:deepslate_brick_wall", zone)
        self.set(px, py + 2, pz, "minecraft:polished_blackstone_wall", zone)
        rad = math.radians(yaw)
        nx, nz = -math.sin(rad), math.cos(rad)
        sx, sz = px + 0.5 + 0.56 * nx, pz + 0.5 + 0.56 * nz
        self.pelle_entities.append({
            "id": "minecraft:text_display",
            "Pos": [sx, py + 2.35, sz],
            "Rotation": [yaw, 0.0],
            "billboard": "fixed",
            "background": PELLE_BG,
            "line_width": 200,
            "text_opacity": -1,
            "text": {
                "text": "",
                "extra": [
                    {"text": "HISTOIRE DE PARIS\n", "color": "#5CE1E6", "bold": True},
                    {"text": spec["title"], "color": "#FFFFFF", "bold": True},
                    {"text": f"\n{spec['sub']}", "color": "#D8E8FF", "bold": False},
                ],
            },
            "transformation": {"scale": [0.58, 0.58, 0.58]},
            "pelle_spec": spec,
        })

    def _add_facade_plaque(
        self,
        tag_id: str,
        x: float,
        y: float,
        z: float,
        yaw: float,
        title: str,
        subtitle: str,
        scale: float = 0.45,
    ) -> None:
        self.facade_plaques.append({
            "id": "minecraft:text_display",
            "Pos": [x, y, z],
            "Rotation": [yaw, 0.0],
            "billboard": "fixed",
            "background": PARIS_NAVY_BG,
            "line_width": 195,
            "text_opacity": -1,
            "text": {
                "text": "",
                "extra": [
                    {"text": "1er ARR. · HISTOIRE DE PARIS\n", "color": "#6EEB9C", "bold": True},
                    {"text": title, "color": "#FFFFFF", "bold": True},
                    {"text": f"\n{subtitle}", "color": "#D8E8FF", "bold": False},
                ],
            },
            "transformation": {"scale": [scale, scale, scale]},
            "tag": f"paris_q03_plaque_{tag_id}",
            "title": title,
            "sub": subtitle,
        })

    # ------------------------------------------------------------------
    # 1. Hospice des Quinze-Vingts (159 rue Saint-Honoré)
    # ------------------------------------------------------------------
    def build_quinze_vingts(self) -> None:
        zn = "Z1_QuinzeVingts_y_PorteStHonore"
        x0, x1, z0, z1 = -2056, -2034, -885, -861
        self.clear_box(x0 - 2, x1 + 2, 64, 92, z0 - 4, z1, zn)
        self.fill(x0 - 2, x1 + 2, 62, 62, z0 - 4, z1, "minecraft:stone", zn)
        self.fill(x0 - 2, x1 + 2, 63, 63, z0 - 4, z1, "minecraft:polished_andesite", zn)

        # Cuerpo neoclásico 5 niveles + mansarda de pizarra
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                is_edge = x in (x0, x1) or z in (z0, z1)
                if not is_edge:
                    self.set(x, 82, z, "minecraft:deepslate_tiles", zn)
                    if x0 + 2 <= x <= x1 - 2 and z0 + 2 <= z <= z1 - 2:
                        self.set(x, 83, z, "minecraft:deepslate_tiles", zn)
                        self.set(x, 84, z, "minecraft:deepslate_tile_slab", zn)
                    continue
                for yy in range(64, 82):
                    if yy <= 68:
                        # Planta baja almohadillada con arcos
                        if z == z0 and (-2053 <= x <= -2050 or -2040 <= x <= -2037) and yy in (65, 66, 67):
                            blk = "minecraft:gray_stained_glass"
                        elif z == z0 and -2046 <= x <= -2044 and yy in (64, 65, 66):
                            blk = "minecraft:dark_oak_planks" if (x == -2045 and yy in (64, 65)) else "minecraft:cut_sandstone"
                        else:
                            blk = "minecraft:cut_sandstone" if yy % 2 == 0 else "minecraft:smooth_sandstone"
                    elif yy in (71, 75, 79):
                        blk = "minecraft:chiseled_sandstone"
                    elif ((x - x0) % 3 == 1) and ((yy - 69) % 4 in (1, 2)):
                        blk = "minecraft:light_blue_stained_glass"
                    else:
                        blk = "minecraft:smooth_sandstone"
                    self.set(x, yy, z, blk, zn)
                self.set(x, 82, z, "minecraft:deepslate_tiles", zn)
                self.set(x, 83, z, "minecraft:deepslate_tile_slab", zn)

        # Balcones de hierro alejados de la zona de la placa (y >= 72 en alas)
        for bx in list(range(-2054, -2049)) + list(range(-2041, -2035)):
            self.set(bx, 72, z0 - 1, "minecraft:iron_bars", zn)
            self.set(bx, 76, z0 - 1, "minecraft:iron_bars", zn)
        # Cruz/blason de San Luis sobre el portal central
        self.set(-2045, 70, z0, "minecraft:gold_block", zn)
        self.set(-2045, 70, z0 - 1, "minecraft:lantern", zn)

        # Placa en cara norte sobre muro continuo (z=-885, sin balcones debajo y separada de la Pelle -2045)
        self._add_facade_plaque(
            "hospice_quinze_vingts",
            -2039.5, 66.35, z0 - 0.06, 180.0,
            "HOSPICE DES QUINZE-VINGTS",
            "Fundado hacia 1260 por San Luis · 1260-1779",
        )
        self._add_pelle_structure(PELLE_SPECS[0], zn)

    # ------------------------------------------------------------------
    # 2. Banque de France — Hôtel de Toulouse & Galerie Dorée
    # ------------------------------------------------------------------
    def build_banque_de_france(self) -> None:
        zn = "Z2_BanqueDeFrance"
        x0, x1, z0, z1 = -1720, -1624, -1320, -1244
        self.clear_box(x0 - 2, x1 + 6, 64, 96, z0 - 2, z1 + 2, zn)
        self.fill(x0 - 2, x1 + 6, 62, 62, z0 - 2, z1 + 2, "minecraft:stone", zn)
        self.fill(x0 - 2, x1 + 6, 63, 63, z0 - 2, z1 + 2, "minecraft:polished_andesite", zn)

        # Cour d'Honneur abierta en el centro: x=-1698..-1629, z=-1304..-1260
        cx0, cx1, cz0, cz1 = -1698, -1629, -1304, -1260
        for x in range(cx0, cx1 + 1):
            for z in range(cz0, cz1 + 1):
                mat = "minecraft:smooth_stone" if ((x + z) // 3) % 2 == 0 else "minecraft:polished_andesite"
                self.set(x, 63, z, mat, zn)
        # Fuente/medallón central en Cour d'Honneur
        fcx, fcz = -1664, -1282
        for dx in range(-4, 5):
            for dz in range(-4, 5):
                d2 = dx * dx + dz * dz
                if 10 <= d2 <= 17:
                    self.set(fcx + dx, 64, fcz + dz, "minecraft:stone_brick_slab", zn)
                elif d2 < 10:
                    self.set(fcx + dx, 63, fcz + dz, "minecraft:water", zn)
        self.set(fcx, 64, fcz, "minecraft:polished_andesite", zn)
        self.set(fcx, 65, fcz, "minecraft:oxidized_copper", zn)

        # Edificación perimetral U + fachada este 1853
        # Ala Este (frente a Rue Croix-des-Petits-Champs x=-1628..-1624)
        for x in range(-1628, -1623):
            for z in range(z0, z1 + 1):
                in_gate = (-1285 <= z <= -1279)
                for yy in range(64, 83):
                    if in_gate and yy <= 70:
                        self.set(x, yy, z, "minecraft:air", zn)
                        continue
                    is_outer = (x == -1624 or x == -1628 or z in (z0, z1))
                    if not is_outer:
                        continue
                    if yy <= 69:
                        blk = "minecraft:cut_sandstone" if yy % 2 == 0 else "minecraft:smooth_sandstone"
                    elif x == -1624 and ((z - z0) % 6 == 3):
                        blk = "minecraft:quartz_pillar"
                    elif ((z - z0) % 6 in (1, 5)) and (yy - 70) % 4 in (1, 2):
                        blk = "minecraft:light_blue_stained_glass"
                    elif yy in (74, 78, 82):
                        blk = "minecraft:chiseled_sandstone"
                    else:
                        blk = "minecraft:smooth_sandstone"
                    self.set(x, yy, z, blk, zn)
                self.set(x, 83, z, "minecraft:deepslate_tiles", zn)
                if -1627 <= x <= -1625:
                    self.set(x, 84, z, "minecraft:deepslate_tile_slab", zn)

        # Frontón triangular de 1853 sobre la entrada central (x=-1624)
        for dz in range(-10, 11):
            peak = max(0, 5 - abs(dz) // 2)
            for dy in range(peak):
                self.set(-1624, 83 + dy, -1282 + dz, "minecraft:chiseled_sandstone", zn)
        self.set(-1623, 71, -1286, "minecraft:lantern", zn)
        self.set(-1623, 71, -1278, "minecraft:lantern", zn)

        # Alas Norte (-1320..-1305), Sur (-1259..-1244) y Gran Ala Oeste / Galerie Dorée (-1720..-1699)
        for x in range(x0, -1628):
            for z in range(z0, z1 + 1):
                if cx0 <= x <= cx1 and cz0 <= z <= cz1:
                    continue
                is_wall = (
                    x in (x0, -1699)
                    or z in (z0, z1)
                    or (x >= cx0 and z in (cz0 - 1, cz1 + 1))
                )
                in_galerie = (x0 + 2 <= x <= -1701 and z0 + 3 <= z <= z1 - 3)
                # Acceso abierto desde Cour d'Honneur a la Galerie Dorée (-1285..-1279)
                if x == -1699 and -1285 <= z <= -1279:
                    for yy in range(64, 70):
                        self.set(x, yy, z, "minecraft:air", zn)
                    for yy in range(70, 83):
                        self.set(x, yy, z, "minecraft:smooth_sandstone", zn)
                    continue
                if in_galerie:
                    # Interior Galerie Dorée: suelo noble + techos altos dorados + lámparas
                    self.set(x, 63, z, "minecraft:oak_planks" if (x + z) % 2 == 0 else "minecraft:dark_oak_planks", zn)
                    for yy in range(64, 78):
                        self.set(x, yy, z, "minecraft:air", zn)
                    self.set(x, 78, z, "minecraft:gold_block" if (x + z) % 4 == 0 else "minecraft:yellow_terracotta", zn)
                    if (z - z0) % 10 == 5 and x == -1708:
                        self.set(x, 77, z, "minecraft:lantern", zn)
                    self.set(x, 83, z, "minecraft:deepslate_tiles", zn)
                    if x0 + 3 <= x <= -1703:
                        self.set(x, 84, z, "minecraft:deepslate_tiles", zn)
                    continue
                if not is_wall:
                    self.set(x, 83, z, "minecraft:deepslate_tiles", zn)
                    continue
                for yy in range(64, 83):
                    if yy <= 69:
                        blk = "minecraft:cut_sandstone"
                    elif (x + z) % 5 == 0:
                        blk = "minecraft:quartz_pillar"
                    elif (x + z) % 3 == 1 and (yy - 70) % 4 in (1, 2):
                        blk = "minecraft:yellow_stained_glass" if x <= -1699 else "minecraft:light_blue_stained_glass"
                    elif yy in (74, 78, 82):
                        blk = "minecraft:chiseled_sandstone"
                    else:
                        blk = "minecraft:smooth_sandstone"
                    self.set(x, yy, z, blk, zn)
                self.set(x, 83, z, "minecraft:deepslate_tiles", zn)
                self.set(x, 84, z, "minecraft:deepslate_tile_slab", zn)

        # Placa fachada sobre muro este sólido (x=-1624, cara +X -> -1624+1.06=-1622.94, z=-1265.5, yaw=-90)
        self._add_facade_plaque(
            "banque_de_france",
            -1622.94, 66.35, -1265.5, -90.0,
            "BANQUE DE FRANCE",
            "Antiguo Hôtel de Toulouse · F. Mansart (1635)",
        )
        self._add_pelle_structure(PELLE_SPECS[1], zn)

    # ------------------------------------------------------------------
    # 3. Hôtel Lully (45 rue des Petits-Champs)
    # ------------------------------------------------------------------
    def build_hotel_lully(self) -> None:
        zn = "Z3_HotelLully"
        x0, x1, z0, z1 = -2261, -2232, -1464, -1427
        self.clear_box(x0 - 2, x1 + 2, 64, 92, z0 - 4, z1 + 2, zn)
        self.fill(x0 - 2, x1 + 2, 62, 62, z0 - 4, z1 + 2, "minecraft:stone", zn)
        self.fill(x0 - 2, x1 + 2, 63, 63, z0 - 4, z1 + 2, "minecraft:polished_andesite", zn)

        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                is_edge = x in (x0, x1) or z in (z0, z1)
                if not is_edge:
                    self.set(x, 82, z, "minecraft:deepslate_tiles", zn)
                    if x0 + 2 <= x <= x1 - 2 and z0 + 2 <= z <= z1 - 2:
                        self.set(x, 83, z, "minecraft:deepslate_tiles", zn)
                        self.set(x, 84, z, "minecraft:deepslate_tile_slab", zn)
                    continue
                for yy in range(64, 82):
                    if yy <= 69:
                        # Planta baja almohadillada con arcos y claves esculpidas (mascarones)
                        if z == z0 and ((x - x0) % 6 in (2, 3)) and 65 <= yy <= 67:
                            blk = "minecraft:gray_stained_glass"
                        elif z == z0 and ((x - x0) % 6 in (2, 3)) and yy == 68:
                            blk = "minecraft:chiseled_sandstone"  # mascarones
                        else:
                            blk = "minecraft:cut_sandstone" if yy % 2 == 0 else "minecraft:smooth_sandstone"
                    elif (z in (z0, z1) and (x - x0) % 6 == 0) or (x in (x0, x1) and (z - z0) % 6 == 0):
                        # Pilastras colosales corintias atravesando los pisos superiores
                        blk = "minecraft:quartz_pillar"
                    elif yy in (70, 79, 81):
                        blk = "minecraft:chiseled_sandstone"
                    elif ((x - x0) % 6 in (2, 3) and z in (z0, z1) or (z - z0) % 6 in (2, 3) and x in (x0, x1)) and (yy - 70) % 5 in (2, 3):
                        blk = "minecraft:light_blue_stained_glass"
                    else:
                        blk = "minecraft:smooth_sandstone"
                    self.set(x, yy, z, blk, zn)
                self.set(x, 82, z, "minecraft:deepslate_tiles", zn)
                self.set(x, 83, z, "minecraft:deepslate_tile_slab", zn)

        # Rejas negras en ventanas bajas alejadas de la placa (-2244..-2242)
        for rx in (-2258, -2257, -2252, -2251):
            self.set(rx, 65, z0 - 1, "minecraft:iron_bars", zn)
        # Óculos/buhardillas clásicas sobre la cornisa norte
        for ox in range(x0 + 3, x1 - 2, 6):
            self.set(ox, 83, z0, "minecraft:smooth_sandstone", zn)
            self.set(ox, 84, z0, "minecraft:light_blue_stained_glass", zn)
            self.set(ox, 85, z0, "minecraft:deepslate_tile_slab", zn)

        self._add_facade_plaque(
            "hotel_lully",
            -2243.5, 66.35, z0 - 0.06, 180.0,
            "HÔTEL DE JEAN-BAPTISTE LULLY",
            "45 rue des Petits-Champs · Arquitecto D. Gittard",
        )
        self._add_pelle_structure(PELLE_SPECS[2], zn)

    # ------------------------------------------------------------------
    # 4. Porte Saint-Honoré (161-163 rue Saint-Honoré) + Muralla Carlos V
    # ------------------------------------------------------------------
    def build_porte_saint_honore(self) -> None:
        zn = "Z1_QuinzeVingts_y_PorteStHonore"
        x0, x1, z0, z1 = -2098, -2072, -889, -861
        self.clear_box(x0 - 2, x1 + 2, 64, 92, z0 - 4, z1, zn)
        self.fill(x0 - 2, x1 + 2, 62, 62, z0 - 4, z1, "minecraft:stone", zn)
        self.fill(x0 - 2, x1 + 2, 63, 63, z0 - 4, z1, "minecraft:polished_andesite", zn)

        # Trazado histórico rasante en pavimento de la muralla de Carlos V (1380)
        for wx in (-2077, -2076, -2075):
            for wz in range(-906, -889):
                self.set(wx, 63, wz, "minecraft:polished_blackstone_bricks" if wx == -2076 else "minecraft:deepslate_bricks", zn)

        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                is_edge = x in (x0, x1) or z in (z0, z1)
                if not is_edge:
                    self.set(x, 82, z, "minecraft:deepslate_tiles", zn)
                    if x0 + 2 <= x <= x1 - 2 and z0 + 2 <= z <= z1 - 2:
                        self.set(x, 83, z, "minecraft:deepslate_tile_slab", zn)
                    continue
                for yy in range(64, 82):
                    if yy <= 68:
                        if z == z0 and -2090 <= x <= -2087 and yy in (65, 66, 67):
                            blk = "minecraft:gray_stained_glass"
                        elif z == z0 and x == -2084 and yy in (64, 65, 66):
                            blk = "minecraft:dark_oak_planks"
                        else:
                            blk = "minecraft:cut_sandstone"
                    elif yy in (71, 75, 79):
                        blk = "minecraft:chiseled_sandstone"
                    elif ((x - x0) % 4 in (1, 2)) and ((yy - 69) % 4 in (1, 2)):
                        blk = "minecraft:light_blue_stained_glass"
                    else:
                        blk = "minecraft:smooth_sandstone"
                    self.set(x, yy, z, blk, zn)
                self.set(x, 82, z, "minecraft:deepslate_tiles", zn)
                self.set(x, 83, z, "minecraft:deepslate_tile_slab", zn)

        # Medallón / hornacina conmemorativa de Juana de Arco sobre fachada 161-163 + farol doble
        self.fill(-2085, -2083, 69, 71, z0, z0, "minecraft:chiseled_sandstone", zn)
        self.set(-2084, 70, z0, "minecraft:quartz_block", zn)
        self.set(-2083, 68, z0 - 1, "minecraft:lantern", zn)
        self.set(-2085, 68, z0 - 1, "minecraft:lantern", zn)

        self._add_facade_plaque(
            "porte_saint_honore",
            -2081.5, 66.35, z0 - 0.06, 180.0,
            "ANCIENNE PORTE SAINT-HONORÉ",
            "Muralla de Carlos V (1380) · Sitio de 1429",
        )
        self._add_pelle_structure(PELLE_SPECS[3], zn)

    # ------------------------------------------------------------------
    # 5. Église Saint-Roch (296 rue Saint-Honoré)
    # ------------------------------------------------------------------
    def build_eglise_saint_roch(self) -> None:
        zn = "Z4_EgliseSaintRoch"
        # Basílica orientada N-S: fachada y gran escalinata al Sur (pero hacia Rue Saint-Honoré al Norte aquí: z=-990..-982)
        fx0, fx1 = -2458, -2420
        fz_facade = -990
        fz_back = -1172

        self.clear_box(-2476, -2404, 64, 100, -1176, -976, zn)
        self.fill(-2476, -2404, 62, 62, -1176, -976, "minecraft:stone", zn)
        self.fill(-2476, -2404, 63, 63, -1176, -976, "minecraft:polished_andesite", zn)

        # Perron / escalinata exterior amplia en z=-989..-982 (suave y 100% transitable: y=63 en -982..-985, y=64 en -986..-989)
        for x in range(fx0 + 2, fx1 - 1):
            for z in range(-989, -981):
                if z <= -986:
                    self.set(x, 63, z, "minecraft:smooth_stone", zn)
                    self.set(x, 64, z, "minecraft:smooth_stone", zn)
                elif z == -985:
                    self.set(x, 63, z, "minecraft:smooth_stone", zn)
                    self.set(x, 64, z, "minecraft:smooth_stone_slab", zn)
                else:
                    self.set(x, 63, z, "minecraft:smooth_stone", zn)

        # Nave interior y Capilla de la Virgen transitables (x=-2456..-2422, z=-1172..-990)
        for x in range(fx0, fx1 + 1):
            for z in range(fz_back, fz_facade + 1):
                # Estrechamiento elegante en Capilla de la Virgen al fondo norte (z < -1125)
                if z < -1125 and (x < -2452 or x > -2426):
                    continue
                is_wall = (
                    x in (fx0, fx1)
                    or z == fz_facade
                    or (z == fz_back)
                    or (z < -1125 and x in (-2452, -2426))
                )
                in_portal = (z == fz_facade and -2441 <= x <= -2437)
                if in_portal:
                    # Gran portalón central azul oscuro transitable desde atrio (y=64 -> nave y=64)
                    self.set(x, 63, z, "minecraft:smooth_stone", zn)
                    self.set(x, 64, z, "minecraft:smooth_stone", zn)
                    for yy in range(65, 72):
                        self.set(x, yy, z, "minecraft:air", zn)
                    self.set(x, 72, z, "minecraft:blue_terracotta", zn)
                    continue

                if not is_wall:
                    # Suelo interior de mármol ajedrezado a y=64 para fluidez sin escalones desde el atrio
                    self.set(x, 63, z, "minecraft:stone", zn)
                    mat = "minecraft:quartz_block" if ((x + z) % 3 == 0) else "minecraft:polished_blackstone"
                    self.set(x, 64, z, mat, zn)
                    # Bóveda de cañón + cubierta
                    dist_c = abs(x - (-2439))
                    vault_h = 84 - (dist_c // 4)
                    self.set(x, vault_h, z, "minecraft:smooth_sandstone", zn)
                    self.set(x, vault_h + 1, z, "minecraft:deepslate_tiles", zn)
                    # Columnata interior cada 12 bloques
                    if z % 12 == 0 and z > -1120 and x in (-2449, -2429):
                        for yy in range(65, vault_h):
                            self.set(x, yy, z, "minecraft:quartz_pillar", zn)
                    continue

                # Muros laterales y ábside con grandes ventanales arqueados
                for yy in range(64, 83):
                    if z != fz_facade:
                        if 69 <= yy <= 77 and (z % 8 in (2, 3, 4)):
                            blk = "minecraft:white_stained_glass" if yy % 2 else "minecraft:yellow_stained_glass"
                        elif (z % 8 == 0):
                            blk = "minecraft:quartz_pillar"
                        else:
                            blk = "minecraft:smooth_sandstone"
                    else:
                        # Orden inferior dórico (y=64..74): 5 tramos + hornacinas
                        if yy <= 74:
                            if x in (-2454, -2446, -2442, -2436, -2432, -2424):
                                blk = "minecraft:quartz_pillar"
                            elif yy in (68, 69, 70) and x in (-2450, -2428):
                                blk = "minecraft:quartz_block"  # esculturas en hornacinas
                            elif yy == 74:
                                blk = "minecraft:chiseled_sandstone"
                            else:
                                blk = "minecraft:smooth_sandstone"
                        else:
                            blk = "minecraft:smooth_sandstone"
                    self.set(x, yy, z, blk, zn)
                self.set(x, 83, z, "minecraft:deepslate_tiles", zn)

        # Segundo orden corintio central de la fachada de Robert de Cotte (y=75..85)
        for x in range(-2449, -2429 + 1):
            for yy in range(75, 85):
                if x in (-2448, -2443, -2435, -2430):
                    blk = "minecraft:quartz_pillar"
                elif -2441 <= x <= -2437 and 76 <= yy <= 79:
                    blk = "minecraft:white_stained_glass"
                elif -2440 <= x <= -2438 and 81 <= yy <= 83:
                    blk = "minecraft:gold_block" if (x == -2439 and yy == 82) else "minecraft:blue_concrete"  # Reloj SR
                elif yy == 84:
                    blk = "minecraft:chiseled_sandstone"
                else:
                    blk = "minecraft:smooth_sandstone"
                self.set(x, yy, fz_facade, blk, zn)
        # Volutas barrocas laterales uniendo los dos órdenes
        for dx, sx in enumerate((-2450, -2451, -2452, -2453, -2454)):
            for yy in range(75, 81 - dx):
                self.set(sx, yy, fz_facade, "minecraft:sandstone_stairs", zn)
                self.set(-2428 + dx, yy, fz_facade, "minecraft:sandstone_stairs", zn)
        # Frontón triangular y cruz barroca coronando
        for dx in range(-9, 10):
            peak = max(0, 5 - abs(dx) // 2)
            for dy in range(peak):
                self.set(-2439 + dx, 85 + dy, fz_facade, "minecraft:chiseled_sandstone", zn)
        for cy in range(90, 95):
            self.set(-2439, cy, fz_facade, "minecraft:gold_block", zn)
        self.set(-2440, 93, fz_facade, "minecraft:gold_block", zn)
        self.set(-2438, 93, fz_facade, "minecraft:gold_block", zn)

        # Altar mayor dorado y cúpula luminosa de la Capilla de la Virgen al fondo
        self.fill(-2442, -2436, 65, 67, -1085, -1081, "minecraft:quartz_block", zn)
        self.set(-2439, 68, -1083, "minecraft:gold_block", zn)
        self.set(-2439, 69, -1083, "minecraft:lantern", zn)
        for x in range(-2444, -2434 + 1):
            for z in range(-1156, -1146 + 1):
                if (x + 2439) ** 2 + (z + 1151) ** 2 <= 20:
                    self.set(x, 85, z, "minecraft:sea_lantern", zn)
                    self.set(x, 84, z, "minecraft:yellow_stained_glass", zn)
        self.fill(-2441, -2437, 65, 67, -1160, -1156, "minecraft:smooth_quartz", zn)
        self.set(-2439, 68, -1158, "minecraft:quartz_block", zn)

        # Placa en fachada atrio derecho sobre pilar sólido (z=-989, cara +Z -> z=-988.94? No, fachada norte en z=-990 -> z=-990? Hay atrio y=64 en z=-989..-986!)
        # Colocamos la placa sobre el pilar saliente derecho en (-2429, 66, -989) con z=-988.94 o mejor en z=-989? Veamos: atrio tiene z=-989..-986 en y=64!
        # Si ponemos un zócalo/pedestal sólido de la fachada adelantado 1 bloque en (-2430..-2426, 64..74, -990..-989), la cara sur hacia la calle (yaw=0? no! calle está en -974 > -990, luego cara hacia calle es +Z, yaw=0!)
        # ¡ATENCIÓN! Qué buena comprobación de orientación:
        # En Saint-Roch, la iglesia está en z=-1172..-990 y la calle Rue Saint-Honoré / TP (-974) / Pelle (-980) están al SUR (+Z > -990).
        # Así que la cara que mira al visitante/Pelle es +Z (yaw = 0.0)!! En cambio, la Pelle en -980 tiene yaw=180 mirando hacia la fachada? Wait: si la Pelle mira al jugador en -974 (más +Z), yaw=0 mira hacia +Z, mientras yaw=180 mira hacia -Z. Muro sólido detrás de la placa en z=-990, cara en z=-989.94 con yaw=0 mira hacia -980/-974!
        self.fill(-2431, -2427, 65, 72, -990, -990, "minecraft:smooth_sandstone", zn)
        self._add_facade_plaque(
            "eglise_saint_roch",
            -2429.0, 66.35, -988.94, 0.0,
            "ÉGLISE SAINT-ROCH",
            "296 rue Saint-Honoré · Robert de Cotte (1738)",
        )
        self._add_pelle_structure(PELLE_SPECS[4], zn)

    # ------------------------------------------------------------------
    # 6. La mort de Molière (40 rue de Richelieu + Fontaine Molière 1844)
    # ------------------------------------------------------------------
    def build_mort_de_moliere(self) -> None:
        zn = "Z5_Moliere_40_y_Fontaine"
        # A) Maison 40 rue de Richelieu: x=-2038..-2011, z=-1363..-1343 (cara oeste en x=-2038 hacia Rue de Richelieu)
        mx0, mx1, mz0, mz1 = -2038, -2011, -1363, -1343
        self.clear_box(mx0 - 3, mx1 + 2, 64, 90, mz0 - 2, mz1 + 2, zn)
        self.fill(mx0 - 3, mx1 + 2, 62, 62, mz0 - 2, mz1 + 2, "minecraft:stone", zn)
        self.fill(mx0 - 3, mx1 + 2, 63, 63, mz0 - 2, mz1 + 2, "minecraft:polished_andesite", zn)

        for x in range(mx0, mx1 + 1):
            for z in range(mz0, mz1 + 1):
                is_edge = x in (mx0, mx1) or z in (mz0, mz1)
                if not is_edge:
                    self.set(x, 81, z, "minecraft:deepslate_tiles", zn)
                    if mx0 + 2 <= x <= mx1 - 2 and mz0 + 2 <= z <= mz1 - 2:
                        self.set(x, 82, z, "minecraft:deepslate_tile_slab", zn)
                    continue
                for yy in range(64, 81):
                    if yy <= 68:
                        if x == mx0 and -1355 <= z <= -1353 and yy <= 67:
                            blk = "minecraft:dark_oak_planks"  # portalón cochero
                        elif x == mx0 and ((z - mz0) % 4 == 2) and yy in (65, 66):
                            blk = "minecraft:gray_stained_glass"
                        else:
                            blk = "minecraft:cut_sandstone"
                    elif yy in (72, 76, 80):
                        blk = "minecraft:chiseled_sandstone"  # cornisa denticulada
                    elif ((z - mz0) % 4 == 2 or (x - mx0) % 4 == 2) and (yy - 69) % 4 in (1, 2):
                        blk = "minecraft:light_blue_stained_glass"
                    else:
                        blk = "minecraft:smooth_sandstone"
                    self.set(x, yy, z, blk, zn)
                self.set(x, 81, z, "minecraft:deepslate_tiles", zn)
                self.set(x, 82, z, "minecraft:deepslate_tile_slab", zn)

        # 5 buhardillas clásicas de pizarra sobre la cornisa oeste
        for dz in range(mz0 + 2, mz1 - 1, 4):
            self.set(mx0, 82, dz, "minecraft:smooth_sandstone", zn)
            self.set(mx0, 83, dz, "minecraft:light_blue_stained_glass", zn)
            self.set(mx0, 84, dz, "minecraft:deepslate_tile_slab", zn)

        # Placa conmemorativa en cara oeste mirando -X (yaw=90) hacia Rue de Richelieu
        self._add_facade_plaque(
            "mort_de_moliere",
            mx0 - 0.06, 66.35, -1357.5, 90.0,
            "MAISON MORTUAIRE DE MOLIÈRE",
            "40 rue de Richelieu · Falleció el 17 feb. 1673",
        )

        # B) Fontaine Molière (Visconti 1844): x=-2060..-2048, z=-1289..-1271 (frente sur en z=-1274..-1271)
        fx0, fx1, fz0, fz1 = -2060, -2048, -1289, -1271
        self.clear_box(fx0 - 2, fx1 + 2, 64, 92, fz0 - 2, fz1 + 3, zn)
        self.fill(fx0 - 2, fx1 + 2, 62, 62, fz0 - 2, fz1 + 3, "minecraft:stone", zn)
        self.fill(fx0 - 2, fx1 + 2, 63, 63, fz0 - 2, fz1 + 3, "minecraft:polished_andesite", zn)

        # Pilón semicircular sur lleno de agua
        fcx = -2054
        for x in range(fx0, fx1 + 1):
            for z in range(-1277, fz1 + 1):
                d2 = (x - fcx) ** 2 + (z + 1277) ** 2
                if 20 <= d2 <= 36 and z >= -1277:
                    self.set(x, 64, z, "minecraft:smooth_stone_slab", zn)
                elif d2 < 20 and z >= -1277:
                    self.set(x, 63, z, "minecraft:polished_andesite", zn)
                    self.set(x, 64, z, "minecraft:water", zn)

        # Cuerpo monumental Visconti (z=-1289..-1278) con 4 columnas corintias, frontón, Molière en bronce y 2 musas blancas
        self.fill(-2059, -2049, 64, 78, -1288, -1278, "minecraft:smooth_sandstone", zn)
        # Vaciado de la hornacina central avenerada
        self.fill(-2056, -2052, 67, 75, -1280, -1278, "minecraft:air", zn)
        self.fill(-2056, -2052, 65, 67, -1280, -1278, "minecraft:polished_andesite", zn)
        # Estatua sedente en bronce de Molière (oxidized_copper + dark_prismarine)
        for yy in range(68, 73):
            self.set(fcx, yy, -1279, "minecraft:oxidized_copper" if yy >= 69 else "minecraft:dark_prismarine", zn)
        self.set(fcx - 1, 70, -1279, "minecraft:oxidized_copper", zn)
        self.set(fcx + 1, 70, -1279, "minecraft:oxidized_copper", zn)
        # Dos musas blancas laterales (James Pradier)
        for mx in (-2058, -2050):
            self.set(mx, 66, -1277, "minecraft:quartz_block", zn)
            self.set(mx, 67, -1277, "minecraft:quartz_block", zn)
            self.set(mx, 68, -1277, "minecraft:smooth_quartz", zn)
        # 4 Columnas corintias
        for cx in (-2059, -2057, -2051, -2049):
            for yy in range(66, 78):
                self.set(cx, yy, -1278, "minecraft:quartz_pillar", zn)
        # Entablamento y frontón MDCCCXLIV
        self.fill(-2059, -2049, 78, 79, -1288, -1277, "minecraft:chiseled_sandstone", zn)
        for dx in range(-5, 6):
            peak = max(0, 4 - abs(dx))
            for dy in range(peak):
                self.set(fcx + dx, 80 + dy, -1278, "minecraft:smooth_sandstone", zn)
        self.set(fcx, 78, -1276, "minecraft:gold_block", zn)

        self._add_pelle_structure(PELLE_SPECS[5], zn)

    # ------------------------------------------------------------------
    # 7. Olympe de Gouges (270 rue Saint-Honoré)
    # ------------------------------------------------------------------
    def build_olympe_de_gouges(self) -> None:
        zn = "Z6_OlympeDeGouges"
        x0, x1, z0, z1 = -2311, -2289, -981, -953
        self.clear_box(x0 - 2, x1 + 2, 64, 92, z0 - 2, z1 + 7, zn)
        self.fill(x0 - 2, x1 + 2, 62, 62, z0 - 2, z1 + 7, "minecraft:stone", zn)
        self.fill(x0 - 2, x1 + 2, 63, 63, z0 - 2, z1 + 7, "minecraft:polished_andesite", zn)

        # Nota: calle Rue Saint-Honoré está al NORTE (-942 > -951 es SUR? NO! z=-942 es MAYOR que -951 => está al SUR (+Z)!!)
        # Qué crítica verificación de signos Z:
        # En Minecraft +Z es SUR y -Z es NORTE!
        # En Olympe de Gouges: Pelle en z=-950, NPC en z=-950.5, TP en z=-945.5 -> calle está en z=-945 > -951 (+Z)!
        # Por tanto z1=-951 es la fachada que mira a +Z (hacia z=-950 y z=-945), y su cara exterior es z1 + 0.06 con yaw=0.0!
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                is_edge = x in (x0, x1) or z in (z0, z1)
                if not is_edge:
                    self.set(x, 81, z, "minecraft:deepslate_tiles", zn)
                    if x0 + 2 <= x <= x1 - 2 and z0 + 2 <= z <= z1 - 2:
                        self.set(x, 82, z, "minecraft:deepslate_tile_slab", zn)
                    continue
                for yy in range(64, 81):
                    if yy <= 68:
                        if z == z1 and x in (-2301, -2300) and yy <= 67:
                            blk = "minecraft:dark_oak_planks"
                        elif z == z1 and x in (-2308, -2307, -2294, -2293) and yy in (65, 66, 67):
                            blk = "minecraft:gray_stained_glass"
                        else:
                            blk = "minecraft:cut_sandstone"
                    elif yy in (72, 76, 80):
                        blk = "minecraft:chiseled_sandstone"
                    elif ((x - x0) % 4 == 2 or (z - z0) % 4 == 2) and (yy - 69) % 4 in (1, 2):
                        blk = "minecraft:light_blue_stained_glass"
                    else:
                        blk = "minecraft:smooth_sandstone"
                    self.set(x, yy, z, blk, zn)
                self.set(x, 81, z, "minecraft:deepslate_tiles", zn)
                self.set(x, 82, z, "minecraft:deepslate_tile_slab", zn)

        # Chimeneas parisinas de ladrillo
        self.fill(-2308, -2307, 82, 85, -966, -965, "minecraft:bricks", zn)
        self.fill(-2294, -2293, 82, 85, -966, -965, "minecraft:bricks", zn)
        self.set(-2300, 69, z1 + 1, "minecraft:lantern", zn)

        # Placa en cara +Z (z1 + 1.06 = -951.94, yaw=0) mirando hacia la calle (-945) sobre muro sólido z=-953
        self._add_facade_plaque(
            "olympe_de_gouges",
            -2296.5, 66.35, z1 + 1.06, 0.0,
            "OLYMPE DE GOUGES (1748-1793)",
            "270 rue Saint-Honoré · Declaración de 1791",
        )
        self._add_pelle_structure(PELLE_SPECS[6], zn)

    def build_all(self) -> None:
        self.build_quinze_vingts()
        self.build_banque_de_france()
        self.build_hotel_lully()
        self.build_porte_saint_honore()
        self.build_eglise_saint_roch()
        self.build_mort_de_moliere()
        self.build_olympe_de_gouges()

    # ------------------------------------------------------------------
    # Validación combinada offline: Fase A + Fase B en un solo mundo virtual
    # ------------------------------------------------------------------
    def verify_combined_world(self, phase_a: Q3PalaisRoyalBuilder) -> Tuple[int, bool]:
        bad = sorted({b.split("[")[0] for b in self.voxels.values() if b.split("[")[0] not in VALID_PHASE_B_BLOCKS})
        if bad:
            raise RuntimeError(f"Bloques inválidos detectados en Fase B Q3: {bad}")

        combined: Dict[Tuple[int, int, int], str] = dict(phase_a.voxels)
        combined.update(self.voxels)
        world_disk = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)

        class _CombinedWorld:
            def get_block(self, x: int, y: int, z: int) -> str:
                b = combined.get((x, y, z))
                if b is not None:
                    return b
                return world_disk.get_block(x, y, z)

        vw = _CombinedWorld()

        # 1) Auditoría 3D de TODOS los carteles (existentes + Fase A + Pelles + Placas fachada Fase B)
        all_signs = phase_a._build_sign_entities_for_audit() + self.pelle_entities + self.facade_plaques
        issues = 0
        for ent in all_signs:
            res = aq.audit_single_text_display_3d(vw, ent)
            flags = [f for f in res.get("flags", []) if f != "RAW_JSON_TEXT"]
            if flags:
                issues += 1
                print(f"  [!] Defecto 3D cartel en {ent['Pos']}: {flags} -> {res.get('text', '')[:65]}")
        print(f"  [Verify 3D] Carteles totales Q3 revisados: {len(all_signs)} | Defectos 3D: {issues}")

        # 2) BFS 3D con radius=0 (escalones permitidos |ny - cy| <= 1 entre y=63..66)
        NON_SOLID = {
            "minecraft:air", "minecraft:void_air", "minecraft:cave_air",
            "minecraft:water", "minecraft:poppy", "minecraft:dandelion",
            "minecraft:cornflower", "minecraft:oxeye_daisy",
        }

        def stand_y(x: int, z: int) -> Optional[int]:
            if not (phase_a.xmin <= x <= phase_a.xmax and phase_a.zmin <= z <= phase_a.zmax):
                return None
            for sy in (64, 65, 63, 66):
                b_below = vw.get_block(x, sy - 1, z)
                b_feet = vw.get_block(x, sy, z)
                b_head = vw.get_block(x, sy + 1, z)
                if b_below not in NON_SOLID and b_feet in NON_SOLID and b_head in NON_SOLID:
                    return sy
            return None

        start = (-1880, -920)
        sy0 = stand_y(*start)
        assert sy0 is not None, "Inicio Palais-Royal no caminable"
        q = deque([(start[0], start[1], sy0)])
        seen_xz: Dict[Tuple[int, int], int] = {start: sy0}
        while q:
            cx, cz, cy = q.popleft()
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = cx + dx, cz + dz
                if (nx, nz) in seen_xz:
                    continue
                ny = stand_y(nx, nz)
                if ny is not None and abs(ny - cy) <= 1:
                    seen_xz[(nx, nz)] = ny
                    q.append((nx, nz, ny))

        pl = json.loads((HERE / "chronicles" / "placas_historia.json").read_text(encoding="utf-8"))
        q3_ids = {s["id"] for s in PELLE_SPECS}
        checks: List[Tuple[str, int, int]] = []
        for n in pl["npcs"]:
            if n["id"] in q3_ids:
                st = pl["stage_targets"][n["id"]]
                checks.append((f"{n['id']}_TP", int(math.floor(st["tp_x"])), int(math.floor(st["tp_z"]))))
                checks.append((f"{n['id']}_NPC", int(math.floor(n["pos"]["x"])), int(math.floor(n["pos"]["z"]))))
        for sp in PELLE_SPECS:
            rad = math.radians(sp["yaw"])
            # Punto inmediatamente frente a la Pelle
            fx = int(math.floor(sp["x"] - math.sin(rad)))
            fz = int(math.floor(sp["z"] + math.cos(rad)))
            checks.append((f"{sp['id']}_FrentePelle", fx, fz))
        checks.extend([
            ("Banque_CourHonneur", -1664, -1272),
            ("Banque_GalerieDoree", -1708, -1282),
            ("SaintRoch_Atrio", -2439, -988),
            ("SaintRoch_Nave", -2439, -1040),
            ("SaintRoch_CapillaVirgen", -2439, -1148),
            ("Fontaine_Moliere_Sur", -2054, -1269),
            ("Buren_Colonnes", -1880, -1005),
            ("Jardin_PalaisRoyal", -1899, -1220),
        ])

        bfs_ok = True
        for label, tx, tz in checks:
            ok = (tx, tz) in seen_xz  # STRICT radius=0
            if not ok:
                bfs_ok = False
            print(f"    BFS radius=0 '{label}' ({tx},{tz}): {'OK' if ok else 'FALLO'}")
        print(f"  [Verify BFS] Columnas alcanzables (radius=0): {len(seen_xz):,} | Estado: {'OK' if bfs_ok else 'FALLO'}")
        return issues, bfs_ok

    # ------------------------------------------------------------------
    # Renders visuales (Alzados + Vistas 3D Isométricas) para inspección
    # ------------------------------------------------------------------
    def _rgb(self, block: str) -> Tuple[int, int, int]:
        b = block.split("[")[0]
        return EXTRA_RGB.get(b) or BLOCK_RGB.get(b) or (180, 175, 165)

    def render_visual_previews(self) -> Tuple[pathlib.Path, pathlib.Path]:
        # 1) Alzados frontales
        panels = [
            ("1. Quinze-Vingts", -2058, -2032, -885, -875, "z_front", -885, True),
            ("2. Banque de France", -1720, -1624, -1320, -1244, "x_front", -1624, True),
            ("3. Hotel Lully", -2261, -2232, -1464, -1427, "z_front", -1464, True),
            ("4. Porte St-Honore", -2100, -2072, -889, -861, "z_front", -889, True),
            ("5. Eglise Saint-Roch", -2458, -2420, -992, -982, "z_front", -990, True),
            ("6a. 40 Richelieu", -2038, -2011, -1363, -1343, "x_front", -2038, True),
            ("6b. Fontaine Moliere", -2060, -2048, -1289, -1271, "z_front_plus", -1277, True),
            ("7. Olympe de Gouges", -2311, -2289, -979, -951, "z_front_plus", -951, True),
        ]
        cols, rows = 4, 2
        pw, ph = 360, 260
        elev_img = Image.new("RGB", (cols * pw, rows * ph), (28, 34, 46))
        draw = ImageDraw.Draw(elev_img)

        for idx, (title, x0, x1, z0, z1, mode, ref_c, _) in enumerate(panels):
            ox = (idx % cols) * pw
            oy = (idx // cols) * ph
            draw.rectangle((ox + 2, oy + 2, ox + pw - 3, oy + ph - 3), outline=(90, 110, 140))
            draw.text((ox + 12, oy + 8), title, fill=(235, 240, 250))

            u_vals = range(x0, x1 + 1) if "z_" in mode else range(z0, z1 + 1)
            u_list = list(u_vals)
            cell_px = max(3, min(8, (pw - 40) // max(1, len(u_list))))
            start_x = ox + (pw - len(u_list) * cell_px) // 2
            base_y = oy + ph - 22

            for iu, u in enumerate(u_list):
                for yy in range(63, 96):
                    blk = None
                    if mode == "z_front":
                        for dz in range(0, 12):
                            b = self.voxels.get((u, yy, z0 + dz))
                            if b and b != "minecraft:air":
                                blk = b
                                break
                    elif mode == "z_front_plus":
                        for dz in range(0, 12):
                            b = self.voxels.get((u, yy, z1 - dz))
                            if b and b != "minecraft:air":
                                blk = b
                                break
                    elif mode == "x_front":
                        for dx in range(0, 14):
                            cx = x1 - dx if x1 == -1624 else x0 + dx
                            b = self.voxels.get((cx, yy, u))
                            if b and b != "minecraft:air":
                                blk = b
                                break
                    if blk:
                        ry = base_y - (yy - 63) * cell_px
                        rx = start_x + iu * cell_px
                        draw.rectangle((rx, ry - cell_px + 1, rx + cell_px - 1, ry), fill=self._rgb(blk))

        elev_path = HERE / "q03_palais_royal_phase_b_elevations.png"
        elev_img.save(elev_path)

        # 2) Vistas 3D Isométricas de los 6 conjuntos clave
        iso_panels = [
            ("1+4. Quinze-Vingts & Porte St-Honore", -2102, -2032, -894, -860, (1, -1)),
            ("2. Banque de France (Cour & Galerie)", -1722, -1622, -1322, -1242, (1, 1)),
            ("3. Hotel Lully (45 Petits-Champs)", -2263, -2230, -1468, -1425, (1, -1)),
            ("5. Eglise Saint-Roch (Perron & Nave)", -2462, -2418, -1045, -978, (1, 1)),
            ("6. 40 Richelieu & Fontaine Moliere", -2062, -2010, -1364, -1270, (-1, 1)),
            ("7. Olympe de Gouges (270 St-Honore)", -2313, -2287, -981, -946, (1, 1)),
        ]
        iso_cols, iso_rows = 3, 2
        ipw, iph = 420, 320
        iso_img = Image.new("RGB", (iso_cols * ipw, iso_rows * iph), (24, 28, 38))
        idraw = ImageDraw.Draw(iso_img)

        for idx, (title, x0, x1, z0, z1, (sx_dir, sz_dir)) in enumerate(iso_panels):
            ox = (idx % iso_cols) * ipw
            oy = (idx // iso_cols) * iph
            idraw.rectangle((ox + 2, oy + 2, ox + ipw - 3, oy + iph - 3), outline=(85, 105, 135))
            idraw.text((ox + 12, oy + 8), title, fill=(235, 240, 250))

            pts: List[Tuple[int, int, int, Tuple[int, int, int]]] = []
            cx, cz = (x0 + x1) * 0.5, (z0 + z1) * 0.5
            span = max(x1 - x0, z1 - z0) + 12
            sc = max(1.4, min(3.4, 210.0 / span))
            for (x, y, z), b in self.voxels.items():
                if not (x0 <= x <= x1 and z0 <= z <= z1 and b != "minecraft:air"):
                    continue
                dx = (x - cx) * sx_dir
                dz = (z - cz) * sz_dir
                dy = y - 63
                depth = dx + dz - dy * 0.25
                px = int(ox + ipw * 0.5 + (dx - dz) * sc * 0.78)
                py = int(oy + iph * 0.68 + (dx + dz) * sc * 0.36 - dy * sc * 1.15)
                c = self._rgb(b)
                shade = max(0.65, min(1.15, 0.85 + dy * 0.008))
                rgb = (min(255, int(c[0] * shade)), min(255, int(c[1] * shade)), min(255, int(c[2] * shade)))
                pts.append((depth, px, py, rgb))
            pts.sort(key=lambda t: t[0])
            r_dot = max(1, int(sc * 0.65))
            for _, px, py, rgb in pts:
                if ox + 6 <= px <= ox + ipw - 6 and oy + 24 <= py <= oy + iph - 6:
                    idraw.rectangle((px - r_dot, py - r_dot, px + r_dot, py + r_dot), fill=rgb)

        iso_path = HERE / "q03_palais_royal_phase_b_iso_3d.png"
        iso_img.save(iso_path)
        print(f"  [Preview Fase B] Guardados {elev_path} y {iso_path}")
        return elev_path, iso_path

    # ------------------------------------------------------------------
    # Despliegue en vivo en Minecraft vía Sparky MC Bridge (:8766)
    # ------------------------------------------------------------------
    def _npc_summon_cmds(self) -> List[Tuple[str, str]]:
        pl = json.loads((HERE / "chronicles" / "placas_historia.json").read_text(encoding="utf-8"))
        q3_ids = [sp["id"] for sp in PELLE_SPECS]
        by_id = {n["id"]: n for n in pl["npcs"] if n["id"] in q3_ids}
        cmds: List[Tuple[str, str]] = []
        for pid in q3_ids:
            n = by_id[pid]
            px, py, pz = float(n["pos"]["x"]), float(n["pos"]["y"]), float(n["pos"]["z"])
            yaw = float(n["pos"].get("yaw", 0.0))
            prof = str(n.get("profession", "LIBRARIAN")).lower()
            name_nbt = f'{{text:{_snbt_str(n["display_name"])},color:"gold",bold:1b}}'
            nbt = (
                f'{{CustomName:{name_nbt},CustomNameVisible:1b,'
                f'NoAI:1b,Silent:1b,Invulnerable:1b,PersistenceRequired:1b,'
                f'Rotation:[{yaw:.1f}f,0.0f],'
                f'VillagerData:{{profession:"minecraft:{prof}",type:"minecraft:plains",level:5}},'
                f'Tags:["sparky_npc","paris_plaque_{pid}","paris_q03_hero"]}}'
            )
            cmds.append((pid, f"summon minecraft:villager {px:.2f} {py:.2f} {pz:.2f} {nbt}"))
        return cmds

    def inject_live(self) -> None:
        print(f"\n[LIVE Fase B Q3] Inyectando {len(self.voxels):,} bloques en {len(FORCELOAD_ZONES)} zonas...")
        total = 0
        bs = 4000
        for zname, x0, x1, z0, z1 in FORCELOAD_ZONES:
            zv = self.zone_voxels.get(zname, {})
            if not zv:
                continue
            mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"}, timeout=15)
            mc_bridge.request_json("/mcp/command", {"command": f"forceload add {x0} {z0} {x1} {z1}"}, timeout=20)
            items = [{"x": x, "y": y, "z": z, "block": b} for (x, y, z), b in zv.items()]
            for i in range(0, len(items), bs):
                batch = items[i : i + bs]
                mc_bridge.request_json("/mcp/set_blocks", {"blocks": batch}, timeout=60)
                total += len(batch)
            print(f"  Zona {zname}: {len(items):,} bloques enviados")

        # Limpiar únicamente Pelles/placas/NPCs propios de Fase B en cada sitio (preservando Fase A y carteles previos)
        for sp in PELLE_SPECS:
            bx0, bx1, bz0, bz1 = sp["box"]
            mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"}, timeout=15)
            mc_bridge.request_json("/mcp/command", {"command": f"forceload add {bx0} {bz0} {bx1} {bz1}"}, timeout=20)
            dx, dz = bx1 - bx0, bz1 - bz0
            for cmd_del in (
                f"kill @e[type=minecraft:text_display,tag=paris_history_plaque,x={sp['x']-3},y=62,z={sp['z']-3},dx=6,dy=8,dz=6]",
                f"kill @e[type=minecraft:text_display,tag=paris_q03_plaque_{sp['id']},x={bx0},y=62,z={bz0},dx={dx},dy=18,dz={dz}]",
                f"kill @e[type=minecraft:villager,tag=paris_plaque_{sp['id']},x={bx0},y=62,z={bz0},dx={dx},dy=18,dz={dz}]",
            ):
                try:
                    mc_bridge.request_json("/mcp/command", {"command": cmd_del}, timeout=15)
                except mc_bridge.BridgeConnectionError:
                    pass

        # Invocar 7 Pelles + 7 placas de fachada + 7 NPCs cargando zona local
        for ent in self.pelle_entities:
            sp = ent["pelle_spec"]
            mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"}, timeout=15)
            mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sp['x']-8} {sp['z']-8} {sp['x']+8} {sp['z']+8}"}, timeout=15)
            px, py, pz = ent["Pos"]
            nbt = build_pelle_starck_nbt(sp["title"], "1er ARR.", sp["sub"], int(sp["yaw"]), scale=0.58)
            mc_bridge.request_json("/mcp/command", {"command": f"summon minecraft:text_display {px:.2f} {py:.2f} {pz:.2f} {nbt}"}, timeout=15)

        for fp in self.facade_plaques:
            px, py, pz = fp["Pos"]
            yaw = fp["Rotation"][0]
            mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"}, timeout=15)
            mc_bridge.request_json("/mcp/command", {"command": f"forceload add {int(px)-8} {int(pz)-8} {int(px)+8} {int(pz)+8}"}, timeout=15)
            nbt = _native_plaque_nbt("1er ARR. · HISTOIRE DE PARIS", fp["title"], fp["sub"], yaw, scale=0.45, tag=fp["tag"])
            mc_bridge.request_json("/mcp/command", {"command": f"summon minecraft:text_display {px:.2f} {py:.2f} {pz:.2f} {nbt}"}, timeout=15)

        for pid, cmd in self._npc_summon_cmds():
            sp = [s for s in PELLE_SPECS if s["id"] == pid][0]
            mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"}, timeout=15)
            mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sp['x']-8} {sp['z']-8} {sp['x']+8} {sp['z']+8}"}, timeout=15)
            mc_bridge.request_json("/mcp/command", {"command": cmd}, timeout=15)

        try:
            res = mc_bridge.request_json("/mcp/command", {"command": "execute as Prueba_Sparsky run paris recargar"}, timeout=15)
            print(f"  [Live] /paris recargar -> ok={res.get('ok')}")
        except Exception as exc:
            print(f"  [Live] Aviso /paris recargar: {exc}")

        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"}, timeout=15)
        save_res = mc_bridge.request_json("/mcp/save", {}, timeout=60)
        if not save_res.get("ok"):
            raise RuntimeError(f"Error en /mcp/save Fase B Q3: {save_res}")
        print(f"  [LIVE Fase B Q3] Completado ({total:,} bloques, 7 Pelles, 7 placas, 7 NPCs + /mcp/save OK).")


def main() -> int:
    ap = argparse.ArgumentParser(description="Fase B Quartier 3 — 7 Placas Palais-Royal")
    ap.add_argument("--dry-run", action="store_true", help="Valida combinando Fase A + Fase B en memoria + previews")
    ap.add_argument("--live", action="store_true", help="Construye e inyecta Fase B Q3 en Minecraft")
    args = ap.parse_args()
    if not args.dry_run and not args.live:
        args.dry_run = True

    print("=== FASE B QUARTIER 3 (PALAIS-ROYAL) ===")
    pb = Q3PhaseBBuilder()
    pb.build_all()
    print(f"  Monumentos construidos en memoria: {len(pb.voxels):,} voxels | Pelles: {len(pb.pelle_entities)} | Placas fachada: {len(pb.facade_plaques)}")

    pa = Q3PalaisRoyalBuilder(dry_run=True)
    pa._precompute_domain_and_protection()
    pa.build_wave1()
    pa.build_wave2()
    pa.build_wave3()
    pa.build_wave4()

    issues, bfs_ok = pb.verify_combined_world(pa)
    pb.render_visual_previews()

    if issues > 0 or not bfs_ok:
        print(f"\n[ERROR] Validación combinada Fase B fallida: issues={issues}, bfs_ok={bfs_ok}")
        return 1

    if args.live:
        pb.inject_live()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
