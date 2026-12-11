#!/usr/bin/env python3
"""
Fase A — Cobertura Espacial Completa del Quartier 3: Palais-Royal (1er ARR.)
=============================================================================
Reconstruye por oleadas toda la superficie del Quartier 3 en Minecraft:
  - Wave1_Viario_y_Jardin_Palais_Royal : calzadas/aceras OSM, base completa 100%,
                                         Jardin du Palais-Royal (parterres, estanque
                                         central Grand Bassin, bancos, hileras tilos)
  - Wave2_Manzanas_IGN_Palais_Royal    : manzanas IGN BD TOPO v3 haussmannianas
                                         (omitiendo hitos de Wave3 y 7 placas Fase B)
  - Wave3_Hitos_Palais_Royal_Buren     : Cour d'Honneur y Colonnes de Buren,
                                         Galerie d'Orléans, alas del Palais-Royal,
                                         Comédie-Française, Kiosque des Noctambules
                                         y las dos fuentes Davioud de Place Malraux
  - Wave4_Arboles_Farolas_y_Placas     : árboles, farolas parisinas y placas viarias
                                         verificadas con 0 defectos 3D

Reglas críticas:
  1. Preserva íntegra toda columna/cartel ya existente en Q1/Q2 o en el borde de
     Rue de Rivoli / Louvre (`z >= -860`, etc.) mediante `protected_cells`.
  2. Omite los polígonos y márgenes de las 7 placas de Fase B para evitar restos IGN.
  3. Valida cobertura (>= 99.5%), carteles 3D (0 defectos) y conectividad BFS 3D
     caminable desde la estación/plaza hacia los puntos de las 7 futuras placas.

Uso:
  python paris_notre_dame/build_q03_palais_royal_phase_a.py --dry-run
  python paris_notre_dame/build_q03_palais_royal_phase_a.py --live
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
import time
from typing import Dict, List, Optional, Set, Tuple

from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "minecraft_mcp"))

import audit_quartier as aq
import mc_bridge
from paris_coords import latlon_to_mc
from build_q02_halles_phase_a import (
    BLOCK_RGB,
    HIGHWAY_SPECS,
    PARIS_NAVY_BG,
    VALID_BLOCKS,
    _pelle_sign_nbt,
    _rasterize_seg,
    _scanline_fill_poly,
)

VALID_Q3_BLOCKS = VALID_BLOCKS | {
    "minecraft:air",
    "minecraft:void_air",
    "minecraft:water",
    "minecraft:black_concrete",
    "minecraft:coarse_dirt",
    "minecraft:deepslate_tile_slab",
    "minecraft:gray_stained_glass",
    "minecraft:magenta_stained_glass",
    "minecraft:moss_block",
    "minecraft:oxeye_daisy",
    "minecraft:polished_blackstone",
    "minecraft:polished_blackstone_wall",
    "minecraft:prismarine_slab",
}

# Polígonos IGN sustituidos por monumentos específicos en Wave3 o Fase B
SKIP_IGN_IDS: Set[str] = {
    "batiment.28924515",  # Palais-Royal completo (Wave3)
    "batiment.12111219",  # Galería d'Orléans + patio (Wave3)
    "batiment.30014681",  # Comédie-Française (Wave3)
    "batiment.28924498",  # Kiosco pequeño Place Colette (Wave3)
    # 7 placas Fase B:
    "batiment.28924495",  # Quinze-Vingts (z < -860; la parte z >= -860 ya está protegida)
    "batiment.28924481",  # Entre Quinze-Vingts y Porte Saint-Honoré
    "batiment.28924485",  # Porte Saint-Honoré 161-163
    "batiment.28921873",  # Hôtel Lully
    "batiment.30013997",  # Église Saint-Roch
    "batiment.28924637",  # Presbytère Saint-Roch / Capilla este
    "batiment.28921950",  # Maison 40 rue de Richelieu (Molière)
    "batiment.28924655",  # Olympe de Gouges 270 rue Saint-Honoré
}

# Cajas (xmin, xmax, zmin, zmax) reservadas para reconstrucción arquitectónica limpia en Fase B
HERO_RESERVED_BBOXES: List[Tuple[int, int, int, int]] = [
    (-2059, -2032, -892, -861),  # 1. Hospice des Quinze-Vingts (159 rue Saint-Honoré)
    (-1724, -1616, -1324, -1242),  # 2. Banque de France / Hôtel de Toulouse
    (-2265, -2229, -1472, -1424),  # 3. Hôtel Lully (45 rue des Petits-Champs)
    (-2102, -2069, -908, -861),  # 4. Porte Saint-Honoré (161-163 rue Saint-Honoré)
    (-2481, -2393, -1183, -981),  # 5. Église Saint-Roch + perron
    (-2063, -2009, -1366, -1270),  # 6. 40 rue de Richelieu + Fontaine Molière
    (-2314, -2286, -982, -948),  # 7. Olympe de Gouges (270 rue Saint-Honoré)
]

# Zonas interiores Palais-Royal donde ningún relleno IGN haussmanniano debe invadir patios/jardín
PALAIS_ROYAL_OPEN_COURTS: List[Tuple[int, int, int, int]] = [
    (-1968, -1830, -1425, -1088),  # Jardin du Palais-Royal
    (-1934, -1822, -1089, -962),   # Galerie d'Orléans + Cour d'Honneur (Buren)
    (-1960, -1840, -963, -894),    # Cour d'entrée sur Place du Palais-Royal
]


def _in_any_box(x: int, z: int, boxes: List[Tuple[int, int, int, int]]) -> bool:
    return any(x0 <= x <= x1 and z0 <= z <= z1 for x0, x1, z0, z1 in boxes)


class Q3PalaisRoyalBuilder:
    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self.world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)

        raw_q = json.loads(aq.QUARTIERS_FILE.read_text(encoding="utf-8"))
        qs = raw_q["quartiers"] if isinstance(raw_q, dict) and "quartiers" in raw_q else raw_q
        if isinstance(qs, dict):
            qs = list(qs.values())
        q3_list = [q for q in qs if int(q.get("code", -1)) == 3]
        if not q3_list:
            raise RuntimeError("No se encontró el Quartier 3 (Palais-Royal) en paris_quartiers_mc.json")
        self.q3 = q3_list[0]
        self.poly: List[Tuple[float, float]] = [tuple(p) for p in self.q3["poly"]]
        self.xmin = int(math.floor(float(self.q3["min_x"]))) - 4
        self.xmax = int(math.ceil(float(self.q3["max_x"]))) + 4
        self.zmin = int(math.floor(float(self.q3["min_z"]))) - 4
        self.zmax = int(math.ceil(float(self.q3["max_z"]))) + 4

        self.in_domain: Set[Tuple[int, int]] = set()
        self.protected_cells: Set[Tuple[int, int]] = set()
        self.road_cells: Set[Tuple[int, int]] = set()
        self.park_cells: Set[Tuple[int, int]] = set()
        self.building_cells: Set[Tuple[int, int]] = set()
        self.building_roof_y: Dict[Tuple[int, int], int] = {}

        # Voxel buffer: (x, y, z) -> full block string
        self.voxels: Dict[Tuple[int, int, int], str] = {}
        self.wave_counts: Dict[str, int] = {}
        self.signs_placed: List[dict] = []

    def in_q3(self, x: int, z: int) -> bool:
        return (x, z) in self.in_domain

    def set_block(self, x: int, y: int, z: int, block: str, wave: str, force: bool = False) -> None:
        if not (55 <= y <= 130):
            return
        if not force and (x, z) in self.protected_cells:
            return
        if (x, z) not in self.in_domain:
            return
        self.voxels[(x, y, z)] = block
        self.wave_counts[wave] = self.wave_counts.get(wave, 0) + 1

    def get_virtual_block(self, x: int, y: int, z: int) -> str:
        b = self.voxels.get((x, y, z))
        if b is not None:
            return b
        return self.world.get_block(x, y, z)

    def _precompute_domain_and_protection(self) -> None:
        t0 = time.time()
        for x in range(self.xmin, self.xmax + 1):
            for z in range(self.zmin, self.zmax + 1):
                if aq.point_in_polygon(x + 0.5, z + 0.5, self.poly):
                    self.in_domain.add((x, z))

        # Proteger cualquier cartel text_display ya existente dentro o en borde de Q3
        existing_sign_cols: Set[Tuple[int, int]] = set()
        for ent in self.world.iter_entities_in_bbox(self.xmin, self.xmax, self.zmin, self.zmax):
            if "text_display" in str(ent.get("id", "")).lower():
                pos = ent.get("Pos", [0, 0, 0])
                sx, sz = int(math.floor(pos[0])), int(math.floor(pos[2]))
                for dx in range(-3, 4):
                    for dz in range(-3, 4):
                        existing_sign_cols.add((sx + dx, sz + dz))

        # Proteger columnas ya urbanizadas dentro de Q3 (Rue de Rivoli / Louvre / bordes Q2)
        built_sample: Set[Tuple[int, int]] = set()
        cx0, cx1 = (self.xmin >> 4) - 1, (self.xmax >> 4) + 1
        cz0, cz1 = (self.zmin >> 4) - 1, (self.zmax >> 4) + 1
        for cx in range(cx0, cx1 + 1):
            for cz in range(cz0, cz1 + 1):
                if not self.world.has_chunk(cx, cz):
                    continue
                for lx in range(0, 16, 2):
                    for lz in range(0, 16, 2):
                        x = cx * 16 + lx
                        z = cz * 16 + lz
                        if (x, z) not in self.in_domain:
                            continue
                        b63 = self.world.get_block(x, 63, z)
                        has_high = any(
                            self.world.get_block(x, yy, z) not in ("minecraft:air", "minecraft:void_air")
                            for yy in range(66, 114, 4)
                        )
                        if b63 not in ("minecraft:grass_block", "minecraft:air", "minecraft:void_air") or has_high:
                            built_sample.add((x, z))

        # Dilatar 1 bloque las muestras construidas SOLO si esa columna ya no es césped virgen
        for bx, bz in built_sample:
            for dx in range(-1, 2):
                for dz in range(-1, 2):
                    p = (bx + dx, bz + dz)
                    if p not in self.in_domain:
                        continue
                    if (dx, dz) != (0, 0) and self.world.get_block(p[0], 63, p[1]) in ("minecraft:grass_block", "minecraft:air", "minecraft:void_air"):
                        continue
                    self.protected_cells.add(p)

        for p in existing_sign_cols:
            if p in self.in_domain:
                self.protected_cells.add(p)

        print(
            f"  Dominio Q3: {len(self.in_domain):,} columnas | Protegidas existentes: {len(self.protected_cells):,} "
            f"({time.time()-t0:.1f}s)"
        )

    def _fill_column_base(self, x: int, z: int, block: str, wave: str, clear_above: bool = False) -> None:
        self.set_block(x, 62, z, "minecraft:stone", wave)
        self.set_block(x, 63, z, block, wave)
        if clear_above:
            for yy in range(64, 70):
                if (x, yy, z) in self.voxels:
                    self.set_block(x, yy, z, "minecraft:air", wave)

    # ------------------------------------------------------------------
    # Wave 1: Base 100%, viario OSM y Jardin du Palais-Royal
    # ------------------------------------------------------------------
    def build_wave1(self) -> None:
        w = "Wave1_Viario_y_Jardin_Palais_Royal"
        print(f"\n[Wave 1] {w}...")

        # 1) Relleno base de cobertura 100% en acera/plaza parisina
        for x, z in self.in_domain:
            if (x, z) in self.protected_cells:
                continue
            mat = "minecraft:smooth_stone" if ((x + z) & 3) else "minecraft:andesite"
            self._fill_column_base(x, z, mat, w)

        # 2) Viario OSM (west + east deduplicado por way id)
        seen_ways: Set[int] = set()
        for tile in ("west", "east"):
            osm_path = HERE / "data" / f"osm_q03_palais_royal_{tile}.json"
            osm = json.loads(osm_path.read_text(encoding="utf-8"))
            nodes = {
                el["id"]: latlon_to_mc(el["lat"], el["lon"])
                for el in osm["elements"]
                if el["type"] == "node"
            }
            # Acumulamos viario OSM primero y luego pintamos
            q_bbox = (self.xmin, self.xmax, self.zmin, self.zmax)
            osm_road: Set[Tuple[int, int]] = set()
            osm_walk: Set[Tuple[int, int]] = set()
            for el in osm["elements"]:
                if el["type"] != "way" or el["id"] in seen_ways:
                    continue
                seen_ways.add(el["id"])
                tags = el.get("tags", {})
                hw = tags.get("highway")
                if hw not in HIGHWAY_SPECS:
                    continue
                r_road, r_walk = HIGHWAY_SPECS[hw]
                pts = [nodes[nid] for nid in el.get("nodes", []) if nid in nodes]
                if len(pts) < 2:
                    continue
                for i in range(len(pts) - 1):
                    x0, z0 = pts[i]
                    x1, z1 = pts[i + 1]
                    _rasterize_seg(x0, z0, x1, z1, r_road, r_walk, osm_road, osm_walk, q_bbox)
            for sx, sz in osm_walk:
                if (sx, sz) in self.in_domain and (sx, sz) not in osm_road and (sx, sz) not in self.protected_cells:
                    self._fill_column_base(sx, sz, "minecraft:smooth_stone", w)
            for rx, rz in osm_road:
                if (rx, rz) in self.in_domain and (rx, rz) not in self.protected_cells:
                    self.road_cells.add((rx, rz))
                    mat = "minecraft:cobblestone" if ((rx * 3 + rz * 7) % 5 != 0) else "minecraft:andesite"
                    self._fill_column_base(rx, rz, mat, w)

        # 3) Plazas abiertas Place Colette & Place André-Malraux en pavimento noble
        for x0, x1, z0, z1 in [(-2122, -2006, -996, -886), (-2000, -1904, -938, -882)]:
            for x in range(x0, x1 + 1):
                for z in range(z0, z1 + 1):
                    if (x, z) in self.in_domain and (x, z) not in self.protected_cells:
                        checker = ((x // 4 + z // 4) % 2 == 0)
                        mat = "minecraft:polished_andesite" if checker else "minecraft:andesite"
                        self._fill_column_base(x, z, mat, w)

        # 4) Jardin du Palais-Royal (x=-1968..-1830, z=-1425..-1088)
        j_xmin, j_xmax, j_zmin, j_zmax = -1968, -1830, -1425, -1088
        for x in range(j_xmin, j_xmax + 1):
            for z in range(j_zmin, j_zmax + 1):
                if (x, z) not in self.in_domain or (x, z) in self.protected_cells:
                    continue
                self.park_cells.add((x, z))
                # Paseos perimetrales de grava ocre claro (sablon parisino)
                mat = "minecraft:smooth_sandstone" if ((x + z) % 3 == 0) else "minecraft:sandstone"
                self._fill_column_base(x, z, mat, w)

        # Dos grandes parterres simétricos (Norte y Sur del Grand Bassin centrado en -1899, -1260)
        for pz0, pz1 in [(-1406, -1288), (-1232, -1112)]:
            for px0, px1 in [(-1942, -1908), (-1890, -1856)]:
                for x in range(px0, px1 + 1):
                    for z in range(pz0, pz1 + 1):
                        if (x, z) not in self.in_domain:
                            continue
                        is_edge = x in (px0, px1) or z in (pz0, pz1)
                        if is_edge:
                            self.set_block(x, 63, z, "minecraft:stone_brick_slab", w)
                            self.set_block(x, 64, z, "minecraft:oak_leaves[persistent=true]", w)
                        else:
                            self.set_block(x, 63, z, "minecraft:moss_block", w)
                            if (x - px0) % 6 == 3 and (z - pz0) % 6 == 3:
                                fl = ["minecraft:poppy", "minecraft:dandelion", "minecraft:cornflower", "minecraft:oxeye_daisy"][(x + z) & 3]
                                self.set_block(x, 64, z, fl, w)

        # Grand Bassin du Palais-Royal (estanque circular centrado en (-1899, -1260), radio 15)
        bx_c, bz_c = -1899, -1260
        for x in range(bx_c - 18, bx_c + 19):
            for z in range(bz_c - 18, bz_c + 19):
                d2 = (x - bx_c) ** 2 + (z - bz_c) ** 2
                if 13.5 ** 2 <= d2 <= 15.5 ** 2:
                    self.set_block(x, 63, z, "minecraft:smooth_stone", w)
                    self.set_block(x, 64, z, "minecraft:smooth_stone_slab", w)
                elif d2 < 13.5 ** 2:
                    self.set_block(x, 61, z, "minecraft:stone_bricks", w)
                    self.set_block(x, 62, z, "minecraft:water", w)
                    self.set_block(x, 63, z, "minecraft:water", w)
                    self.set_block(x, 64, z, "minecraft:air", w)
        # Surtidor central del bassin
        for yy in range(62, 68):
            self.set_block(bx_c, yy, bz_c, "minecraft:polished_andesite", w)
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            self.set_block(bx_c + dx, 65, bz_c + dz, "minecraft:water", w)
        self.set_block(bx_c, 68, bz_c, "minecraft:water", w)

        # Hileras de tilos podados típicos del Palais-Royal a oeste y este del jardín
        for tx in (-1956, -1950, -1848, -1842):
            for tz in range(-1412, -1100, 14):
                if (tx, tz) not in self.in_domain:
                    continue
                self.set_block(tx, 63, tz, "minecraft:coarse_dirt", w)
                for ty in range(64, 68):
                    self.set_block(tx, ty, tz, "minecraft:oak_log", w)
                for lx in range(tx - 1, tx + 2):
                    for lz in range(tz - 1, tz + 2):
                        for ly in range(68, 72):
                            self.set_block(lx, ly, lz, "minecraft:oak_leaves[persistent=true]", w)

        print(f"  [Wave 1] Voxels: {self.wave_counts.get(w, 0):,}")

    # ------------------------------------------------------------------
    # Wave 2: Manzanas IGN BD TOPO v3 haussmannianas
    # ------------------------------------------------------------------
    def _build_haussmann_building(self, cols: Set[Tuple[int, int]], height_m: float, b_idx: int, wave: str) -> None:
        if len(cols) < 6:
            return
        floors = max(3, min(7, int(round(height_m / 3.4))))
        roof_y = 64 + floors * 4
        palettes = [
            ("minecraft:smooth_sandstone", "minecraft:sandstone", "minecraft:chiseled_sandstone", "minecraft:deepslate_tiles"),
            ("minecraft:sandstone", "minecraft:cut_sandstone", "minecraft:smooth_sandstone", "minecraft:gray_concrete"),
            ("minecraft:end_stone_bricks", "minecraft:smooth_sandstone", "minecraft:polished_andesite", "minecraft:deepslate_bricks"),
        ]
        wall_m, trim_m, base_m, roof_m = palettes[b_idx % len(palettes)]

        edge_cols = {
            (x, z)
            for (x, z) in cols
            if any((x + dx, z + dz) not in cols for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        }
        in_set = cols
        for x, z in cols:
            if (x, z) in self.protected_cells or (x, z) in self.road_cells or (x, z) in self.park_cells:
                continue
            if _in_any_box(x, z, HERO_RESERVED_BBOXES) or _in_any_box(x, z, PALAIS_ROYAL_OPEN_COURTS):
                continue
            self.building_cells.add((x, z))
            self.building_roof_y[(x, z)] = roof_y
            is_edge = (x, z) in edge_cols
            self.set_block(x, 63, z, "minecraft:polished_andesite", wave)
            if not is_edge:
                for yy in range(64, 71):
                    if (x, yy, z) in self.voxels:
                        self.set_block(x, yy, z, "minecraft:air", wave)
                self.set_block(x, roof_y, z, roof_m, wave)
                # Mansarda interior ligeramente elevada en el centro
                in_2 = all((x + dx, z + dz) in in_set for dx in (-2, 2) for dz in (-2, 2))
                if in_2:
                    self.set_block(x, roof_y + 1, z, roof_m, wave)
                    self.set_block(x, roof_y + 2, z, "minecraft:deepslate_tile_slab", wave)
                continue

            # Fachada exterior por plantas
            is_corner = sum((x + dx, z + dz) not in in_set for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))) >= 2
            win_phase = (x + z) % 3 == 1 and not is_corner
            for fl in range(floors):
                yb = 64 + fl * 4
                for dy in range(4):
                    yy = yb + dy
                    if dy == 3:
                        blk = trim_m
                    elif fl == 0:
                        if win_phase and dy in (1, 2):
                            blk = "minecraft:gray_stained_glass"
                        else:
                            blk = base_m
                    else:
                        if win_phase and dy in (1, 2):
                            blk = "minecraft:light_blue_stained_glass"
                        else:
                            blk = wall_m
                    self.set_block(x, yy, z, blk, wave)
            self.set_block(x, roof_y, z, roof_m, wave)
            self.set_block(x, roof_y + 1, z, "minecraft:deepslate_tile_slab", wave)

    def build_wave2(self) -> None:
        w = "Wave2_Manzanas_IGN_Palais_Royal"
        print(f"\n[Wave 2] {w}...")
        seen_bids: Set[str] = set()
        built_polys = 0
        for tile in ("west", "east"):
            ign_path = HERE / "data" / f"ign_bdtopo_q03_palais_royal_{tile}.geojson"
            ign = json.loads(ign_path.read_text(encoding="utf-8"))
            for feat in ign["features"]:
                bid = feat.get("id", "")
                if not bid or bid in seen_bids or bid in SKIP_IGN_IDS:
                    continue
                seen_bids.add(bid)
                geom = feat.get("geometry", {})
                gtype = geom.get("type")
                if gtype == "Polygon":
                    rings = geom["coordinates"]
                elif gtype == "MultiPolygon":
                    rings = geom["coordinates"][0]
                else:
                    continue
                if not rings:
                    continue
                q_bbox = (self.xmin, self.xmax, self.zmin, self.zmax)
                outer = [latlon_to_mc(c[1], c[0]) for c in rings[0]]
                holes = [[latlon_to_mc(c[1], c[0]) for c in r] for r in rings[1:]]
                cols = _scanline_fill_poly(outer, q_bbox)
                for h_ring in holes:
                    cols -= _scanline_fill_poly(h_ring, q_bbox)
                cols = {c for c in cols if c in self.in_domain}
                if len(cols) < 6:
                    continue
                h_m = float(feat["properties"].get("hauteur") or 17.0)
                self._build_haussmann_building(cols, h_m, built_polys, w)
                built_polys += 1
        print(f"  [Wave 2] Edificios IGN: {built_polys} | Voxels: {self.wave_counts.get(w, 0):,}")

    # ------------------------------------------------------------------
    # Wave 3: Hitos Monumentales (Palais-Royal, Buren, Comédie-Française, Malraux)
    # ------------------------------------------------------------------
    def _build_box_shell(self, x0: int, x1: int, y0: int, y1: int, z0: int, z1: int, wall: str, roof: str, wave: str, floor_step: int = 4) -> None:
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                if (x, z) in self.protected_cells:
                    continue
                self.building_cells.add((x, z))
                is_edge = x in (x0, x1) or z in (z0, z1)
                self.set_block(x, 63, z, "minecraft:polished_andesite", wave)
                if not is_edge:
                    for yy in range(y0, y1):
                        self.set_block(x, yy, z, "minecraft:air", wave)
                    self.set_block(x, y1, z, roof, wave)
                else:
                    for yy in range(y0, y1):
                        dy = (yy - y0) % floor_step
                        if yy - y0 >= 4 and dy in (1, 2) and ((x + z) % 3 == 1):
                            self.set_block(x, yy, z, "minecraft:light_blue_stained_glass", wave)
                        elif yy - y0 < 4 and dy in (1, 2) and ((x + z) % 4 == 2):
                            self.set_block(x, yy, z, "minecraft:air", wave)  # galería abierta en planta baja
                        else:
                            self.set_block(x, yy, z, wall, wave)
                    self.set_block(x, y1, z, roof, wave)
                    self.set_block(x, y1 + 1, z, "minecraft:deepslate_tile_slab", wave)

    def build_wave3(self) -> None:
        w = "Wave3_Hitos_Palais_Royal_Buren"
        print(f"\n[Wave 3] {w}...")

        # 1) Cour d'Honneur & Les Deux Plateaux (Colonnes de Buren: x=-1932..-1824, z=-1054..-964)
        cx0, cx1, cz0, cz1 = -1932, -1824, -1054, -964
        for x in range(cx0, cx1 + 1):
            for z in range(cz0, cz1 + 1):
                if (x, z) in self.protected_cells:
                    continue
                # Retícula de rayas / damero blanco-negro en el suelo
                in_trench = (x - cx0) % 12 == 6 and cz0 + 6 <= z <= cz1 - 6
                if in_trench:
                    self.set_block(x, 61, z, "minecraft:sea_lantern", w)
                    self.set_block(x, 62, z, "minecraft:water", w)
                    self.set_block(x, 63, z, "minecraft:iron_bars", w)
                    for yy in range(64, 70):
                        self.set_block(x, yy, z, "minecraft:air", w)
                else:
                    stripe = ((x - cx0) % 6 == 0) or ((z - cz0) % 6 == 0)
                    mat = "minecraft:polished_blackstone" if stripe else "minecraft:quartz_block"
                    self._fill_column_base(x, z, mat, w, clear_above=True)

        # Columnas rayadas blanco/negro de Buren en cuadrícula 12x12 con alturas variadas
        col_heights = [2, 4, 3, 5, 1, 4, 2, 3, 5, 2]
        idx_h = 0
        for bx in range(cx0 + 10, cx1 - 8, 12):
            for bz in range(cz0 + 8, cz1 - 6, 12):
                h_col = col_heights[idx_h % len(col_heights)]
                idx_h += 1
                for dx in (0, 1):
                    for dz in (0, 1):
                        for dy in range(h_col):
                            stripe_blk = "minecraft:quartz_block" if dy % 2 == 0 else "minecraft:black_concrete"
                            self.set_block(bx + dx, 64 + dy, bz + dz, stripe_blk, w)

        # 2) Galerie d'Orléans (pórtico de doble columnata norte de la Cour d'Honneur: z=-1088..-1056)
        for x in range(-1944, -1812 + 1):
            for z in range(-1088, -1056 + 1):
                if (x, z) in self.protected_cells:
                    continue
                self._fill_column_base(x, z, "minecraft:polished_andesite", w)
                self.set_block(x, 72, z, "minecraft:smooth_sandstone", w)
                self.set_block(x, 73, z, "minecraft:light_blue_stained_glass" if abs(z + 1072) <= 5 else "minecraft:deepslate_tile_slab", w)
            if (x + 1944) % 5 == 0:
                for col_z in (-1086, -1077, -1067, -1058):
                    for yy in range(64, 72):
                        self.set_block(x, yy, col_z, "minecraft:quartz_pillar", w)

        # 3) Alas oeste y este de la Cour d'Honneur del Palais-Royal + pórtico sur frente a Place du Palais-Royal
        self._build_box_shell(-1964, -1934, 64, 82, -1088, -942, "minecraft:smooth_sandstone", "minecraft:deepslate_tiles", w)
        self._build_box_shell(-1822, -1792, 64, 82, -1088, -942, "minecraft:smooth_sandstone", "minecraft:deepslate_tiles", w)
        # Pabellón portal sur (deja tres grandes arcos transitables en z=-962..-942, y=64..69)
        self._build_box_shell(-1934, -1822, 64, 81, -962, -942, "minecraft:smooth_sandstone", "minecraft:deepslate_tiles", w)
        for px in range(-1924, -1832 + 1):
            if abs(px + 1878) <= 6 or abs(px + 1905) <= 3 or abs(px + 1851) <= 3:
                for pz in range(-963, -941):
                    for yy in range(64, 70):
                        self.set_block(px, yy, pz, "minecraft:air", w)

        # 4) Comédie-Française / Salle Richelieu (x=-2002..-1926, z=-1000..-922)
        self._build_box_shell(-2002, -1926, 64, 84, -1000, -922, "minecraft:smooth_sandstone", "minecraft:deepslate_tiles", w)
        # Pórtico clásico y balconada sobre Place Colette (z=-922..-919)
        for px in range(-1984, -1944 + 1):
            for yy in range(64, 82):
                if (px + 1984) % 5 == 0:
                    self.set_block(px, yy, -921, "minecraft:quartz_pillar", w)
                elif yy >= 76:
                    self.set_block(px, yy, -922, "minecraft:chiseled_sandstone", w)
            self.set_block(px, 70, -921, "minecraft:lantern" if px % 10 == 0 else "minecraft:smooth_sandstone_slab", w)
        # Frontón clásico de la Comédie-Française
        for dx in range(-14, 15):
            peak = max(0, 5 - abs(dx) // 3)
            for dy in range(peak):
                self.set_block(-1964 + dx, 84 + dy, -922, "minecraft:chiseled_sandstone", w)

        # 5) Le Kiosque des Noctambules (Place Colette: -1946, -895)
        kx, kz = -1946, -895
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                if (kx + dx, kz + dz) in self.protected_cells:
                    continue
                if dx * dx + dz * dz <= 10:
                    # Dos cúpulas coloridas en vidrio y oro sobre pilares
                    self.set_block(kx + dx, 69, kz + dz, "minecraft:gold_block" if (dx + dz) % 2 == 0 else "minecraft:cyan_stained_glass", w)
                    if abs(dx) <= 1 and abs(dz) <= 1:
                        self.set_block(kx + dx, 70, kz + dz, "minecraft:yellow_stained_glass" if dx != 0 else "minecraft:magenta_stained_glass", w)
        for px, pz in ((kx - 2, kz - 2), (kx + 2, kz - 2), (kx - 2, kz + 2), (kx + 2, kz + 2)):
            for yy in range(64, 69):
                self.set_block(px, yy, pz, "minecraft:polished_blackstone_wall", w)

        # 6) Place André-Malraux — Fuentes gemelas Davioud (Nymphe fluviale & Nymphe marine)
        for fx, fz in ((-2040, -970), (-2089, -929)):
            for x in range(fx - 7, fx + 8):
                for z in range(fz - 7, fz + 8):
                    if (x, z) in self.protected_cells:
                        continue
                    d2 = (x - fx) ** 2 + (z - fz) ** 2
                    if 22 <= d2 <= 32:
                        self.set_block(x, 63, z, "minecraft:polished_andesite", w)
                        self.set_block(x, 64, z, "minecraft:stone_brick_slab", w)
                    elif d2 < 22:
                        self.set_block(x, 62, z, "minecraft:polished_andesite", w)
                        self.set_block(x, 63, z, "minecraft:water", w)
                        self.set_block(x, 64, z, "minecraft:water" if d2 <= 9 else "minecraft:air", w)
            for yy in range(63, 70):
                self.set_block(fx, yy, fz, "minecraft:oxidized_copper" if yy >= 66 else "minecraft:polished_andesite", w)
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                self.set_block(fx + dx, 67, fz + dz, "minecraft:prismarine_slab", w)
                self.set_block(fx + dx, 68, fz + dz, "minecraft:water", w)

        print(f"  [Wave 3] Voxels: {self.wave_counts.get(w, 0):,}")

    # ------------------------------------------------------------------
    # Wave 4: Árboles, farolas parisinas y placas viarias 100% limpias
    # ------------------------------------------------------------------
    def _sign_space_clear(self, x: int, z: int) -> bool:
        if (x, z) in self.protected_cells or (x, z) in self.building_cells:
            return False
        # No plantar postes viarios dentro de las cajas clear_box que limpiará Fase B
        clear_margins = [
            (-2060, -2030, -891, -860),
            (-1724, -1617, -1324, -1240),
            (-2265, -2228, -1470, -1424),
            (-2102, -2068, -895, -860),
            (-2480, -2402, -1180, -975),
            (-2063, -2008, -1366, -1267),
            (-2314, -2286, -982, -945),
        ]
        if _in_any_box(x, z, clear_margins):
            return False
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                for yy in range(64, 70):
                    b = self.get_virtual_block(x + dx, yy, z + dz)
                    if b not in ("minecraft:air", "minecraft:void_air"):
                        return False
        return self.get_virtual_block(x, 63, z) not in ("minecraft:air", "minecraft:void_air", "minecraft:water")

    def build_wave4(self) -> None:
        w = "Wave4_Arboles_Farolas_y_Placas"
        print(f"\n[Wave 4] {w}...")

        # 1) Árboles urbanos Open Data (evitando calzadas, parques ya plantados, edificios y zonas protegidas)
        placed_trees: List[Tuple[int, int]] = []
        for tile in ("west", "east"):
            trees = json.loads((HERE / "data" / f"paris_trees_q03_palais_royal_{tile}.json").read_text(encoding="utf-8")).get("results", [])
            for t in trees:
                gp = t.get("geo_point_2d")
                if not gp:
                    continue
                tx, tz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
                if (tx, tz) not in self.in_domain or (tx, tz) in self.protected_cells:
                    continue
                if (tx, tz) in self.building_cells or (tx, tz) in self.road_cells or (tx, tz) in self.park_cells:
                    continue
                if _in_any_box(tx, tz, HERO_RESERVED_BBOXES) or _in_any_box(tx, tz, PALAIS_ROYAL_OPEN_COURTS):
                    continue
                if any((tx - px) ** 2 + (tz - pz) ** 2 < 10 ** 2 for px, pz in placed_trees):
                    continue
                # Comprobar holgura de copa
                if any((tx + dx, tz + dz) in self.building_cells for dx in (-2, 0, 2) for dz in (-2, 0, 2)):
                    continue
                placed_trees.append((tx, tz))
                self.set_block(tx, 63, tz, "minecraft:coarse_dirt", w)
                for yy in range(64, 68):
                    self.set_block(tx, yy, tz, "minecraft:oak_log", w)
                for dx in range(-1, 2):
                    for dz in range(-1, 2):
                        for dy in range(68, 71):
                            self.set_block(tx + dx, dy, tz + dz, "minecraft:oak_leaves[persistent=true]", w)

        # 2) Farolas parisinas Open Data
        placed_lights: List[Tuple[int, int]] = []
        for tile in ("west", "east"):
            lights = json.loads((HERE / "data" / f"paris_lights_q03_palais_royal_{tile}.json").read_text(encoding="utf-8")).get("results", [])
            for lt in lights:
                gp = lt.get("geo_point_2d")
                if not gp:
                    continue
                lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
                if (lx, lz) not in self.in_domain or (lx, lz) in self.protected_cells:
                    continue
                if (lx, lz) in self.building_cells or (lx, lz) in self.road_cells:
                    continue
                if _in_any_box(lx, lz, HERO_RESERVED_BBOXES):
                    continue
                if any((lx - px) ** 2 + (lz - pz) ** 2 < 17 ** 2 for px, pz in placed_lights):
                    continue
                if any((lx - tx) ** 2 + (lz - tz) ** 2 < 3 ** 2 for tx, tz in placed_trees):
                    continue
                placed_lights.append((lx, lz))
                self.set_block(lx, 64, lz, "minecraft:polished_deepslate", w)
                self.set_block(lx, 65, lz, "minecraft:deepslate_brick_wall", w)
                self.set_block(lx, 66, lz, "minecraft:deepslate_brick_wall", w)
                self.set_block(lx, 67, lz, "minecraft:lantern[hanging=false]", w)

        # 3) Carteles viarios parisinos distribuidos en nodos clave de Q3
        sign_candidates = [
            (-1878, -1005, "COLONNES DE BUREN", "Les Deux Plateaux · 1986", "ns"),
            (-1899, -1240, "JARDIN DU PALAIS-ROYAL", "Grand Bassin · XVIIe siècle", "ns"),
            (-1952, -912, "PLACE COLETTE", "Comédie-Française", "ns"),
            (-2068, -948, "PLACE ANDRÉ-MALRAUX", "Fontaines Davioud", "ns"),
            (-2045, -893, "RUE SAINT-HONORÉ", "Hospice des Quinze-Vingts", "ns"),
            (-2077, -898, "RUE SAINT-HONORÉ", "Ancienne Porte Saint-Honoré", "ns"),
            (-2304, -942, "RUE SAINT-HONORÉ", "Domicile d'Olympe de Gouges", "ns"),
            (-2438, -974, "PARVIS SAINT-ROCH", "Église Saint-Roch · XVIIIe s.", "ns"),
            (-2237, -1472, "RUE DES PETITS-CHAMPS", "Hôtel de Jean-Baptiste Lully", "ns"),
            (-2049, -1350, "RUE DE RICHELIEU", "Maison mortuaire de Molière", "ew"),
            (-2054, -1263, "FONTAINE MOLIÈRE", "Visconti & Seurre · 1844", "ns"),
            (-1612, -1258, "RUE CROIX-DES-PETITS-CHAMPS", "Banque de France · Hôtel de Toulouse", "ew"),
            (-2292, -1218, "AVENUE DE L'OPÉRA", "Percée haussmannienne", "ew"),
            (-2376, -1065, "RUE DES PYRAMIDES", "Quartier Palais-Royal", "ew"),
            (-2320, -1114, "RUE D'ARGENTEUIL", "Paris historique · 1er ARR.", "ns"),
            (-2228, -1328, "RUE THÉRÈSE", "Butte Saint-Roch", "ns"),
            (-1988, -1172, "RUE DE MONTPENSIER", "Galeries du Palais-Royal", "ew"),
            (-1799, -1186, "RUE DE VALOIS", "Quartier Palais-Royal", "ew"),
            (-1755, -1015, "PLACE DE VALOIS", "Banque de France", "ns"),
            (-1562, -1078, "RUE DU BOULOI", "Vers Galerie Véro-Dodat", "ew"),
            (-1918, -1480, "RUE VIVIENNE", "Nord Palais-Royal", "ew"),
            (-1850, -1444, "PÉRISTYLE DE BEAUJOLAIS", "Théâtre du Palais-Royal", "ns"),
        ]
        for bx, bz, title, sub, orient in sign_candidates:
            placed_pos: Optional[Tuple[int, int]] = None
            for r in range(0, 10):
                for dx in range(-r, r + 1):
                    for dz in range(-r, r + 1):
                        if max(abs(dx), abs(dz)) != r:
                            continue
                        cx, cz = bx + dx, bz + dz
                        if (cx, cz) in self.in_domain and self._sign_space_clear(cx, cz):
                            # Evitar colocar justo encima de otro cartel ya puesto en Q3
                            if any((cx - sp["x"]) ** 2 + (cz - sp["z"]) ** 2 < 25 for sp in self.signs_placed):
                                continue
                            placed_pos = (cx, cz)
                            break
                    if placed_pos:
                        break
                if placed_pos:
                    break
            if not placed_pos:
                continue
            sx, sz = placed_pos
            self.set_block(sx, 63, sz, "minecraft:polished_andesite", w)
            self.set_block(sx, 64, sz, "minecraft:polished_deepslate", w)
            self.set_block(sx, 65, sz, "minecraft:deepslate_brick_wall", w)
            self.set_block(sx, 66, sz, "minecraft:deepslate_brick_wall", w)
            self.set_block(sx, 67, sz, "minecraft:deepslate_brick_wall", w)
            self.signs_placed.append({
                "x": sx, "y": 67, "z": sz,
                "title": title, "sub": sub, "orient": orient,
            })

        print(f"  [Wave 4] Árboles: {len(placed_trees)} | Farolas: {len(placed_lights)} | Placas viarias: {len(self.signs_placed)} | Voxels: {self.wave_counts.get(w, 0):,}")

    # ------------------------------------------------------------------
    # Verificación offline: Cobertura, 0 defectos 3D y BFS caminable
    # ------------------------------------------------------------------
    def _build_sign_entities_for_audit(self) -> List[dict]:
        ents: List[dict] = []
        # Preexistentes en Q3
        for ent in self.world.iter_entities_in_bbox(self.xmin, self.xmax, self.zmin, self.zmax):
            if "text_display" in str(ent.get("id", "")).lower():
                pos = ent.get("Pos", [0, 0, 0])
                if aq.point_in_polygon(pos[0], pos[2], self.poly):
                    ents.append(ent)
        # Nuevos carteles Fase A
        for sp in self.signs_placed:
            sx, sy, sz = sp["x"], sp["y"], sp["z"]
            if sp["orient"] == "ew":
                faces = [(sx + 1.06, sz + 0.50, -90.0), (sx - 0.06, sz + 0.50, 90.0)]
            else:
                faces = [(sx + 0.50, sz + 1.06, 0.0), (sx + 0.50, sz - 0.06, 180.0)]
            for fx, fz, yaw in faces:
                text_comp = {
                    "text": "",
                    "extra": [
                        {"text": "1er ARR.\n", "color": "#6EEB9C", "bold": True},
                        {"text": sp["title"], "color": "#FFFFFF", "bold": True},
                        {"text": f"\n{sp['sub']}", "color": "#D8E8FF", "bold": False},
                    ],
                }
                ents.append({
                    "id": "minecraft:text_display",
                    "Pos": [fx, sy + 0.35, fz],
                    "Rotation": [yaw, 0.0],
                    "billboard": "fixed",
                    "background": PARIS_NAVY_BG,
                    "line_width": 200,
                    "text_opacity": -1,
                    "text": text_comp,
                    "transformation": {"scale": [0.65, 0.65, 0.65]},
                })
        return ents

    def verify_coverage_and_signs(self) -> Tuple[float, int]:
        built = 0
        total = 0
        for (x, z) in self.in_domain:
            if (x % 2) != 0 or (z % 2) != 0:
                continue
            total += 1
            b63 = self.get_virtual_block(x, 63, z)
            if b63 not in ("minecraft:grass_block", "minecraft:air", "minecraft:void_air"):
                built += 1
        pct = 100.0 * built / max(1, total)

        class _VirtWorld:
            def __init__(self, outer: Q3PalaisRoyalBuilder):
                self.outer = outer

            def get_block(self, x: int, y: int, z: int) -> str:
                return self.outer.get_virtual_block(x, y, z)

        bad_blocks = sorted({b.split("[")[0] for b in self.voxels.values() if b.split("[")[0] not in VALID_Q3_BLOCKS})
        if bad_blocks:
            raise RuntimeError(f"Bloques inválidos detectados en Fase A Q3: {bad_blocks}")

        vw = _VirtWorld(self)
        issues = 0
        sign_ents = self._build_sign_entities_for_audit()
        for ent in sign_ents:
            res = aq.audit_single_text_display_3d(vw, ent)
            flags = [f for f in res.get("flags", []) if f != "RAW_JSON_TEXT"]
            if flags:
                issues += 1
                print(f"  [!] Defecto 3D cartel en {ent['Pos']}: {flags} -> {res.get('text', '')[:60]}")
        print(f"  [Verify] Cobertura Q3 (muestra 2x2): {pct:.2f}% ({built}/{total}) | Carteles revisados: {len(sign_ents)} | Defectos 3D: {issues}")
        return pct, issues

    def verify_bfs_3d(self) -> bool:
        from collections import deque
        NON_SOLID = {"minecraft:air", "minecraft:void_air", "minecraft:cave_air", "minecraft:water", "minecraft:poppy", "minecraft:dandelion", "minecraft:cornflower", "minecraft:oxeye_daisy"}

        def walkable(x: int, z: int) -> bool:
            if not (self.xmin <= x <= self.xmax and self.zmin <= z <= self.zmax):
                return False
            b63 = self.get_virtual_block(x, 63, z)
            b64 = self.get_virtual_block(x, 64, z)
            b65 = self.get_virtual_block(x, 65, z)
            return (b63 not in NON_SOLID) and (b64 in NON_SOLID) and (b65 in NON_SOLID)

        start = (-1880, -920)
        for dx in range(-4, 5):
            for dz in range(-4, 5):
                if walkable(-1880 + dx, -920 + dz):
                    start = (-1880 + dx, -920 + dz)
                    break

        q = deque([start])
        seen = {start}
        while q:
            cx, cz = q.popleft()
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = cx + dx, cz + dz
                if (nx, nz) not in seen and walkable(nx, nz):
                    seen.add((nx, nz))
                    q.append((nx, nz))

        # Destinos de las 7 placas de Fase B (acera/calle) + Jardín Palais-Royal + Colonnes de Buren
        targets = {
            "Cour d'Honneur / Buren": (-1880, -1000),
            "Jardin Palais-Royal": (-1899, -1220),
            "1_QuinzeVingts_TP": (-2045, -893),
            "2_BanqueDeFrance_TP": (-1616, -1260),
            "3_HotelLully_TP": (-2237, -1472),
            "4_PorteSaintHonore_TP": (-2077, -898),
            "5_EgliseSaintRoch_TP": (-2438, -974),
            "6_MortDeMoliere_TP": (-2049, -1350),
            "7_OlympeDeGouges_TP": (-2304, -942),
        }
        all_ok = True
        for name, (tx, tz) in targets.items():
            ok = (tx, tz) in seen or any((tx + dx, tz + dz) in seen for dx in range(-2, 3) for dz in range(-2, 3))
            if not ok:
                all_ok = False
            print(f"    BFS '{name}' ({tx},{tz}): {'OK' if ok else 'FALLO'}")
        print(f"  [BFS 3D] Alcanzables desde {start}: {len(seen):,} columnas | Estado: {'OK' if all_ok else 'FALLO'}")
        return all_ok

    # ------------------------------------------------------------------
    # Preview cenital PNG para inspección visual
    # ------------------------------------------------------------------
    def render_preview(self, out_path: pathlib.Path) -> None:
        w = self.xmax - self.xmin + 1
        h = self.zmax - self.zmin + 1
        img = Image.new("RGB", (w, h), (22, 26, 32))
        px = img.load()
        for (x, z) in self.in_domain:
            ix, iz = x - self.xmin, z - self.zmin
            if not (0 <= ix < w and 0 <= iz < h):
                continue
            top_blk = None
            for yy in range(95, 61, -1):
                b = self.voxels.get((x, yy, z))
                if b and b != "minecraft:air":
                    top_blk = b.split("[")[0]
                    break
            if top_blk is None and (x % 2 == 0 and z % 2 == 0):
                b63 = self.world.get_block(x, 63, z)
                if b63 not in ("minecraft:grass_block", "minecraft:air", "minecraft:void_air"):
                    top_blk = b63.split("[")[0]
            if top_blk:
                px[ix, iz] = BLOCK_RGB.get(top_blk, (150, 145, 135))
        draw = ImageDraw.Draw(img)
        for sp in self.signs_placed:
            ix, iz = sp["x"] - self.xmin, sp["z"] - self.zmin
            draw.ellipse((ix - 3, iz - 3, ix + 3, iz + 3), fill=(30, 180, 255), outline=(255, 255, 255))
        img.save(out_path)
        print(f"  [Preview] Guardado {out_path}")

    # ------------------------------------------------------------------
    # Despliegue en vivo sobre Minecraft vía Sparky MC Bridge (:8766)
    # ------------------------------------------------------------------
    def inject_live(self) -> None:
        tiles: Dict[Tuple[int, int], List[dict]] = {}
        for (x, y, z), b in self.voxels.items():
            tiles.setdefault((x >> 7, z >> 7), []).append({"x": x, "y": y, "z": z, "block": b})

        print(f"\n[LIVE] Enviando {len(self.voxels):,} bloques en {len(tiles)} tiles de 128x128...")
        t0 = time.time()
        sent = 0
        bs = 4000
        for tidx, ((tcx, tcz), items) in enumerate(sorted(tiles.items()), start=1):
            tx0, tx1 = (tcx << 7), (tcx << 7) + 127
            tz0, tz1 = (tcz << 7), (tcz << 7) + 127
            mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"}, timeout=15)
            mc_bridge.request_json("/mcp/command", {"command": f"forceload add {tx0} {tz0} {tx1} {tz1}"}, timeout=20)
            for i in range(0, len(items), bs):
                batch = items[i : i + bs]
                mc_bridge.request_json("/mcp/set_blocks", {"blocks": batch}, timeout=60)
                sent += len(batch)
            if tidx % 4 == 0:
                save_res = mc_bridge.request_json("/mcp/save", {}, timeout=60)
                if not save_res.get("ok", True):
                    raise RuntimeError(f"Error en /mcp/save intermedio: {save_res}")
            if tidx % 4 == 0 or tidx == len(tiles):
                print(f"  Tile {tidx}/{len(tiles)} | Bloques {sent:,}/{len(self.voxels):,} ({time.time()-t0:.1f}s)")

        # Eliminar únicamente posibles carteles anteriores idénticos nuestros (no tocar los 8 previos)
        for sp in self.signs_placed:
            sx, sy, sz = sp["x"], sp["y"], sp["z"]
            mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"}, timeout=15)
            mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx-8} {sz-8} {sx+8} {sz+8}"}, timeout=15)
            cmd_del = f"kill @e[type=minecraft:text_display,x={sx-1},y={sy-1},z={sz-1},dx=2,dy=3,dz=2]"
            try:
                mc_bridge.request_json("/mcp/command", {"command": cmd_del}, timeout=15)
            except mc_bridge.BridgeConnectionError:
                pass
            faces = (
                [(sx + 1.06, sz + 0.50, -90.0), (sx - 0.06, sz + 0.50, 90.0)]
                if sp["orient"] == "ew"
                else [(sx + 0.50, sz + 1.06, 0.0), (sx + 0.50, sz - 0.06, 180.0)]
            )
            for px, pz, yaw in faces:
                nbt = _pelle_sign_nbt("1er ARR.", sp["title"], sp["sub"], yaw, scale=0.65)
                cmd = f"summon minecraft:text_display {px:.2f} {sy + 0.35:.2f} {pz:.2f} {nbt}"
                mc_bridge.request_json("/mcp/command", {"command": cmd}, timeout=15)

        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"}, timeout=15)
        save_res = mc_bridge.request_json("/mcp/save", {}, timeout=60)
        if not save_res.get("ok"):
            raise RuntimeError(f"Error en /mcp/save final: {save_res}")
        print(f"  [LIVE] Fase A Q3 inyectada y guardada con éxito ({sent:,} bloques, {len(self.signs_placed)} carteles).")


def main() -> int:
    ap = argparse.ArgumentParser(description="Fase A Quartier 3 — Palais-Royal")
    ap.add_argument("--dry-run", action="store_true", help="Solo construir y validar en memoria + preview PNG")
    ap.add_argument("--live", action="store_true", help="Construir e inyectar en vivo vía MCP")
    args = ap.parse_args()
    if not args.dry_run and not args.live:
        args.dry_run = True

    builder = Q3PalaisRoyalBuilder(dry_run=args.dry_run)
    builder._precompute_domain_and_protection()
    builder.build_wave1()
    builder.build_wave2()
    builder.build_wave3()
    builder.build_wave4()

    pct, issues = builder.verify_coverage_and_signs()
    bfs_ok = builder.verify_bfs_3d()
    prev_path = HERE / "q03_palais_royal_phase_a_preview.png"
    builder.render_preview(prev_path)

    if pct < 99.5 or issues > 0 or not bfs_ok:
        print(f"\n[ERROR] Validación offline fallida: pct={pct:.2f}%, issues={issues}, bfs_ok={bfs_ok}")
        return 1

    if args.live:
        builder.inject_live()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
