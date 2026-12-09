#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 6: Île de la Cité Oeste Monumental
(La Conciergerie + 4 Torres Históricas, Tribunal de Commerce, Boulevard du Palais,
Cour de Mai, Palais de Justice, La Sainte-Chapelle y Pont Saint-Michel).

Empalme continuo al bloque con Fases 1, 3, 4A y 5:
  - Norte (Z = -318..-335): empalma exacto con Pont au Change y Quai de l'Horloge (Fase 5).
  - Este: X <= -243 (para Z < -180, Fase 4A), X <= -221 (-180 <= Z < 60, Fase 3),
          X <= -206 (Z >= 60, Petit Bras Fase 1).
  - Monumentos heroicos fieles (huellas IGN/OSM + alturas reales 1.5:1):
      1) La Conciergerie (`Quai de l'Horloge`): Tour de l'Horloge (reloj 1370, Y=136),
         Tour de César, Tour d'Argent, Tour Bonbec y Salle des Gens d'Armes visitable.
      2) Tribunal de Commerce (`IGN[35,256]`): cúpula octogonal alineada a Sébastopol (Y=136).
      3) Palais de Justice & Grille dorada de la Cour de Mai + Tour Pointue (Y=118).
      4) La Sainte-Chapelle (`IGN[41]`): Chapelle Basse + escalera 1:1 + Chapelle Haute
         con 15 vitrales policromos, rosetón Oeste y Flèche de 75 m (`Y=176`).
      5) Petit Bras Oeste del Sena + Pont Saint-Michel (3 arcos con medallones N).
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
from build_phase4a_arcole_space import interp_z  # noqa: E402
from build_phase3_paris_surroundings import NON_SOLID, point_in_ring  # noqa: E402
from build_phase5_chatelet_rivoli import BLOCK_RGB as _P5_RGB, VALID_BLOCKS as _P5_VALID  # noqa: E402
from paris_coords import Y_PARVIS_TOP, Y_SEINE_BED, Y_SEINE_WATER, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VALID_BLOCKS = _P5_VALID | {
    "minecraft:blue_concrete",
    "minecraft:blue_stained_glass",
    "minecraft:red_stained_glass",
    "minecraft:purple_stained_glass",
    "minecraft:yellow_stained_glass",
    "minecraft:magenta_stained_glass",
}

BLOCK_RGB = {
    **_P5_RGB,
    "minecraft:blue_concrete": (38, 60, 146),
    "minecraft:blue_stained_glass": (48, 86, 212),
    "minecraft:red_stained_glass": (196, 48, 52),
    "minecraft:purple_stained_glass": (146, 56, 186),
    "minecraft:yellow_stained_glass": (244, 208, 62),
    "minecraft:magenta_stained_glass": (192, 68, 170),
}

PREVIEW_PATH = PARIS_DIR / "phase6_cite_west_preview.png"

F6_XMIN, F6_XMAX = -720, -206
F6_ZMIN, F6_ZMAX = -338, 205

# Orillas reales OSM del Petit Bras Oeste (empalman exactas con Fase 1 en X=-206)
PETIT_NORTH_BANK = [
    (-725.0, -24.0),
    (-620.0, 12.0),
    (-460.0, 56.0),
    (-340.0, 65.0),
    (-204.0, 74.5),
]
PETIT_SOUTH_BANK = [
    (-725.0, 95.0),
    (-620.0, 120.0),
    (-464.0, 130.0),
    (-320.0, 124.0),
    (-204.0, 119.0),
]

# Extensión Oeste del Gran Brazo del Sena (solo en X=-720..-641; el resto ya es Fase 4A/5)
GRAND_EXT_NORTH_Z = -459
GRAND_EXT_SOUTH = [(-725.0, -304.0), (-640.0, -320.0)]

# Centros históricos exactos de las 4 torres de La Conciergerie (OSM)
TOWERS_CONCIERGERIE = {
    "horloge": (-456.0, -306.0),  # cuadrada 14x10
    "cesar": (-537.0, -310.0),    # circular R=7.5
    "argent": (-557.0, -311.0),   # circular R=7.5
    "bonbec": (-615.0, -305.0),   # circular R=8.2
}
SAINTE_CHAPELLE_BOX = (-544, -481, -146, -115)  # X=[-544,-481], Z=[-146,-115]

# Índices IGN reservados para monumentos heroicos o pertenencia parcial a Fase 3/4A
IGN_SKIP_INDICES = {21, 35, 39, 41, 236, 256, 273, 279}


def f6_east_limit(z: int) -> int:
    """Límite Este escalonado exacto para empalmar sin solapar con Fases 4A, 3 y 1."""
    if z < -180:
        return -243
    if z < 60:
        return -221
    return -206


def f6_petit_north(x: float) -> int:
    return int(round(interp_z(x, PETIT_NORTH_BANK)))


def f6_petit_south(x: float) -> int:
    return int(round(interp_z(x, PETIT_SOUTH_BANK)))


def x_boulevard_palais(z: float) -> float:
    """Eje real OSM de Boulevard du Palais desde Pont au Change (-426,-318) a Pont Saint-Michel (-460,55)."""
    t = (z - (-318.0)) / (55.0 - (-318.0))
    return -426.0 + t * (-456.0 - (-426.0))


def pont_saint_michel_center_x(z: float) -> float:
    """Eje real OSM de Pont Saint-Michel desde Orilla Norte (-456,50) a Rive Gauche (-468,142)."""
    t = (z - 50.0) / (142.0 - 50.0)
    return -456.0 + t * (-468.0 - (-456.0))


def on_pont_saint_michel(x: int, z: int) -> bool:
    if 46 <= z <= 146:
        return abs(x - pont_saint_michel_center_x(z)) <= 13.5
    return False


def pont_sm_deck_y(z: float) -> int:
    if z <= 52 or z >= 138:
        return 63
    t = (z - 52.0) / 86.0
    return int(round(63 + 2.5 * math.sin(math.pi * t)))


class Phase6CiteWestBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.building_footprint: set[tuple[int, int]] = set()
        self.reserved_cells: set[tuple[int, int]] = set()

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque invalido: {block}")
        if not (F6_XMIN <= x <= f6_east_limit(z) and F6_ZMIN <= z <= F6_ZMAX and 45 <= y <= 180):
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
        if (x, y, z) in self.voxels:
            return self.voxels[(x, y, z)]
        pn, ps = f6_petit_north(x), f6_petit_south(x)
        if pn <= z <= ps:
            if y <= Y_SEINE_BED:
                return "minecraft:gravel"
            if y <= Y_SEINE_WATER:
                return "minecraft:water"
            return "minecraft:air"
        if y <= Y_PARVIS_TOP:
            return "minecraft:grass_block" if y == Y_PARVIS_TOP else "minecraft:stone"
        return "minecraft:air"

    def build_wave1_petit_bras_and_pont_saint_michel(self) -> None:
        """Excava Petit Bras Oeste + extensión O del Gran Brazo, construye muelles y Pont Saint-Michel."""
        w = "Wave1_Petit_Bras_Quais_y_Pont_Saint_Michel"

        # 1. Cajas fill para Petit Bras Oeste
        strip_w = 80
        for sx0 in range(F6_XMIN, F6_XMAX + 1, strip_w):
            sx1 = min(F6_XMAX, sx0 + strip_w - 1)
            z_ns = [f6_petit_north(x) for x in range(sx0, sx1 + 1)]
            z_ss = [f6_petit_south(x) for x in range(sx0, sx1 + 1)]
            zn_max, zs_min = max(z_ns), min(z_ss)
            if zn_max + 1 <= zs_min - 1:
                self.fill_boxes.append((sx0, 53, zn_max + 1, sx1, 63, zs_min - 1, "minecraft:air"))
                self.fill_boxes.append((sx0, Y_SEINE_BED + 1, zn_max + 1, sx1, Y_SEINE_WATER, zs_min - 1, "minecraft:water"))
                self.fill_boxes.append((sx0, Y_SEINE_BED, zn_max + 1, sx1, Y_SEINE_BED, zs_min - 1, "minecraft:gravel"))

            for x in range(sx0, sx1 + 1):
                pn, ps = f6_petit_north(x), f6_petit_south(x)
                edge_zs = list(range(pn, min(ps, zn_max) + 1)) + list(range(max(pn, zs_min), ps + 1))
                for z in edge_zs:
                    if x <= f6_east_limit(z):
                        for y in range(53, 64):
                            self.set_block(w, x, y, z, "minecraft:air")
                        for y in range(Y_SEINE_BED + 1, Y_SEINE_WATER + 1):
                            self.set_block(w, x, y, z, "minecraft:water")
                        self.set_block(w, x, Y_SEINE_BED, z, "minecraft:gravel")

        # 2. Orilla Sur del Gran Brazo en X=-720..-641 (frente a Tour Bonbec) y en [-640..-243, -338..-318]
        for x in range(F6_XMIN, -640):
            gs = int(round(interp_z(x, GRAND_EXT_SOUTH)))
            for z in range(F6_ZMIN, min(gs, -304) + 1):
                for y in range(53, 64):
                    self.set_block(w, x, y, z, "minecraft:air")
                for y in range(Y_SEINE_BED + 1, Y_SEINE_WATER + 1):
                    self.set_block(w, x, y, z, "minecraft:water")
                self.set_block(w, x, Y_SEINE_BED, z, "minecraft:gravel")

        # 3. Muros de muelles Quai des Orfèvres (N) y Quai des Grands Augustins / Saint-Michel (S)
        for x in range(F6_XMIN, F6_XMAX + 1):
            pn, ps = f6_petit_north(x), f6_petit_south(x)
            on_sm_n = abs(x - pont_saint_michel_center_x(pn)) <= 13.5
            on_sm_s = abs(x - pont_saint_michel_center_x(ps)) <= 13.5

            for z in range(pn - 3, pn + 4):
                if z >= pn + 1:
                    self.set_block(w, x, 54, z, "minecraft:cobblestone" if z == pn + 3 else "minecraft:polished_andesite")
                    self.set_block(w, x, 53, z, "minecraft:stone_bricks")
                elif z in (pn - 1, pn):
                    for y in range(53, Y_PARVIS_TOP + 1):
                        self.set_block(w, x, y, z, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                    if not on_sm_n and z == pn:
                        self.set_block(w, x, 64, z, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")
                        if x % 24 == 0:
                            for ly in range(65, 68):
                                self.set_block(w, x, ly, z, "minecraft:sea_lantern" if ly == 67 else "minecraft:iron_bars")

            for z in range(ps - 3, ps + 4):
                if z <= ps - 1:
                    self.set_block(w, x, 54, z, "minecraft:cobblestone" if z == ps - 3 else "minecraft:polished_andesite")
                    self.set_block(w, x, 53, z, "minecraft:stone_bricks")
                elif z in (ps, ps + 1):
                    for y in range(53, Y_PARVIS_TOP + 1):
                        self.set_block(w, x, y, z, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                    if not on_sm_s and z == ps:
                        self.set_block(w, x, 64, z, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")
                        if x % 24 == 0:
                            for ly in range(65, 68):
                                self.set_block(w, x, ly, z, "minecraft:sea_lantern" if ly == 67 else "minecraft:iron_bars")

        # Muro Norte de Île de la Cité en Quai de l'Horloge (Z = -318..-305 en X=-720..-641)
        for x in range(F6_XMIN, -445):
            qz = int(round(interp_z(x, [(-725.0, -304.0), (-640.0, -316.0), (-445.0, -318.0)])))
            if x <= -641:
                self.set_block(w, x, 64, qz, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")
            for y in range(53, Y_PARVIS_TOP + 1):
                self.set_block(w, x, y, qz, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")

        # 4. Pont Saint-Michel (3 arcos de piedra caliza + medallones imperiales N)
        arches = [(55.0, 79.0), (82.0, 108.0), (111.0, 134.0)]
        piers = [80.5, 109.5]
        for z in range(46, 146):
            cx = pont_saint_michel_center_x(z)
            deck_y = pont_sm_deck_y(z)
            arch_under = 56
            for za0, za1 in arches:
                if za0 <= z <= za1:
                    zm = 0.5 * (za0 + za1)
                    hr = 0.5 * (za1 - za0)
                    u = (z - zm) / hr
                    arch_under = int(round(53.0 + 9.5 * math.sqrt(max(0.0, 1.0 - u * u))))
                    break

            for x in range(int(cx - 14), int(cx + 15)):
                dx = x - cx
                if abs(dx) > 13.5:
                    continue
                is_edge = abs(dx) >= 12.0
                is_sidewalk = abs(dx) >= 9.0
                if is_edge:
                    blk = "minecraft:smooth_sandstone"
                elif is_sidewalk:
                    blk = "minecraft:end_stone_bricks" if (x + z) % 2 else "minecraft:smooth_sandstone"
                else:
                    blk = "minecraft:polished_andesite" if abs(dx) <= 0.6 else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")
                self.set_block(w, x, deck_y, z, blk)

                if is_edge:
                    self.set_block(w, x, deck_y + 1, z, "minecraft:smooth_sandstone" if z % 6 == 0 else "minecraft:sandstone_wall")
                    if z % 14 == 0 and 54 <= z <= 136:
                        for ly in range(deck_y + 2, deck_y + 6):
                            self.set_block(w, x, ly, z, "minecraft:sea_lantern" if ly == deck_y + 5 else ("minecraft:iron_bars" if ly == deck_y + 4 else "minecraft:deepslate_brick_wall"))

                if any(abs(z - pz) <= 2.2 for pz in piers) or z <= 55 or z >= 134:
                    y_bot = Y_SEINE_BED if is_edge or abs(dx) % 4 < 1.2 else Y_SEINE_WATER
                    for y in range(y_bot, deck_y):
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone" if y >= 61 else "minecraft:stone_bricks")
                    if is_edge and any(abs(z - pz) <= 1 for pz in piers):
                        self.set_block(w, x, deck_y - 1, z, "minecraft:gold_block")
                else:
                    for y in range(arch_under, deck_y):
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if y == arch_under else "minecraft:cut_sandstone")
                    for y in range(Y_SEINE_WATER + 1, arch_under):
                        self.set_block(w, x, y, z, "minecraft:air")

    def build_wave2_boulevards_quais_and_cour_de_mai(self) -> None:
        """Boulevard du Palais, Quai de l'Horloge, Quai des Orfèvres, Cour de Mai y accesos."""
        w = "Wave2_Boulevard_Palais_Quais_y_Cour_de_Mai"

        # Reservar zonas de los monumentos heroicos
        for x in range(-645, -440):
            for z in range(-320, -245):
                self.reserved_cells.add((x, z))
        for x in range(-405, -305):
            for z in range(-312, -198):
                self.reserved_cells.add((x, z))
        for x in range(-640, -440):
            for z in range(-246, 22):
                self.reserved_cells.add((x, z))

        # 1. Boulevard du Palais (eje norte-sur central de Pont au Change a Pont Saint-Michel)
        for z in range(-322, 65):
            cx = x_boulevard_palais(z)
            for x in range(int(cx - 14), int(cx + 15)):
                dx = abs(x - cx)
                if dx > 13.0:
                    continue
                self.reserved_cells.add((x, z))
                is_sw = dx >= 9.0
                blk = "minecraft:smooth_sandstone" if is_sw else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")
                self.set_block(w, x, Y_PARVIS_TOP, z, blk)
                if is_sw and int(round(dx)) == 11 and z % 18 == 0 and z not in range(-182, -162):
                    # Árboles y farolas a lo largo del Boulevard du Palais sin tapar la puerta Cour de Mai
                    if abs(z + 172) >= 12 and z >= -290:
                        for y in range(64, 70):
                            self.set_block(w, x, y, z, "minecraft:oak_log" if y < 68 else "minecraft:birch_leaves")
                        for adx in (-1, 0, 1):
                            for adz in (-1, 0, 1):
                                if abs(adx) + abs(adz) <= 1 or y == 68:
                                    self.set_block(w, x + adx, 69, z + adz, "minecraft:birch_leaves")

        # 2. Quai de l'Horloge (paseo frontal junto a las 4 torres de la Conciergerie)
        for x in range(-650, -420):
            for z in range(-326, -300):
                self.reserved_cells.add((x, z))
                if z <= -310:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if z % 4 == 0 else "minecraft:andesite")

        # 3. Quai des Orfèvres + conexión a Place Saint-Michel (Sur)
        for x in range(-700, -450):
            pn = f6_petit_north(x)
            for z in range(pn - 14, pn):
                self.reserved_cells.add((x, z))
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if z >= pn - 4 else ("minecraft:cobblestone" if (x + z) % 2 else "minecraft:andesite"))

        for x in range(-540, -206):
            ps = f6_petit_south(x)
            for z in range(ps + 1, min(F6_ZMAX, ps + 60)):
                if on_pont_saint_michel(x, z):
                    continue
                if abs(x - (-472)) <= 16:
                    self.reserved_cells.add((x, z))
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if abs(x + 472) >= 11 else "minecraft:andesite")

        # 4. Ejes trasversales de unión con Fase 3 (Rue de Lutèce, Rue de Harlay, Place Louis Lépine)
        for x in range(-440, -220):
            for z in range(-198, -142):
                if abs(z + 152) <= 7 or (-248 <= x <= -221 and -198 <= z <= -142):
                    self.reserved_cells.add((x, z))
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if abs(z + 152) >= 5 else "minecraft:andesite")

        # 5. Cour de Mai (explanada + famosa reja dorada frente a Boulevard du Palais)
        for x in range(-488, -441):
            for z in range(-202, -142):
                rad = abs(x + 465) == abs(z + 172) or abs(z + 172) <= 2 or abs(x + 465) <= 2
                blk = "minecraft:end_stone_bricks" if rad else ("minecraft:polished_diorite" if (x + z) % 4 == 0 else "minecraft:smooth_sandstone")
                self.set_block(w, x, Y_PARVIS_TOP, z, blk)

        # Reja dorada monumental de la Cour de Mai (en X=-443, Z=-202..-142, gran portal abierto en Z=-178..-166)
        gx = -443
        for z in range(-202, -142):
            dist_c = abs(z + 172)
            if dist_c <= 5:
                # Arco dorado abierto de la Cour de Mai (paso libre Y=64..71)
                if dist_c == 5:
                    for y in range(64, 76):
                        self.set_block(w, gx, y, z, "minecraft:gold_block" if y >= 73 else "minecraft:cut_sandstone")
                else:
                    for y in range(72, 76):
                        if y >= 74 or dist_c >= 4:
                            self.set_block(w, gx, y, z, "minecraft:gold_block" if y == 75 else "minecraft:iron_bars")
                continue
            self.set_block(w, gx, 64, z, "minecraft:cut_sandstone")
            for y in range(65, 69):
                self.set_block(w, gx, y, z, "minecraft:gold_block" if y == 68 and z % 2 == 0 else ("minecraft:cut_sandstone" if z % 10 == 0 else "minecraft:iron_bars"))

        # Gran escalinata de subida en el fondo Oeste de Cour de Mai hacia el Peristilo del Palais (X=-492..-486)
        for step in range(4):
            sx = -486 - step
            for z in range(-194, -150):
                self.set_block(w, sx, 64 + step, z, "minecraft:smooth_quartz")

    def build_wave3_ign_surroundings_and_trees(self) -> dict[str, Any]:
        """Extrude edificios reales IGN exteriores a los monumentos heroicos (piel hueca ligera)."""
        w = "Wave3_Entorno_IGN_y_Arbolado"
        ign = json.loads((DATA_DIR / "ign_bdtopo_cite_west.geojson").read_text(encoding="utf-8"))
        feats = ign.get("features") or []

        bldg_count = 0
        for f_idx, feat in enumerate(feats):
            if f_idx in IGN_SKIP_INDICES:
                continue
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
                x0, x1 = max(F6_XMIN, int(math.floor(min(xs)))), min(F6_XMAX, int(math.ceil(max(xs))))
                z0, z1 = max(F6_ZMIN, int(math.floor(min(zs)))), min(F6_ZMAX, int(math.ceil(max(zs))))
                if x1 <= x0 or z1 <= z0:
                    continue

                cells: set[tuple[int, int]] = set()
                for x in range(x0, x1 + 1):
                    pn, ps = f6_petit_north(x), f6_petit_south(x)
                    for z in range(z0, z1 + 1):
                        if x > f6_east_limit(z):
                            continue
                        if (pn - 3) <= z <= (ps + 3) or z <= -304:
                            continue
                        if (x, z) in self.reserved_cells:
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

                h_m = h_raw if h_raw >= 6.0 else 18.0
                eave_y = min(102, max(76, int(round(64 + h_m * 1.45))))
                ridge_y = min(112, eave_y + 6)
                pal_i = f_idx % 3
                wall_a = ("minecraft:smooth_sandstone", "minecraft:end_stone_bricks", "minecraft:sandstone")[pal_i]
                cornice = ("minecraft:cut_sandstone", "minecraft:smooth_sandstone", "minecraft:cut_sandstone")[pal_i]
                roof = ("minecraft:gray_terracotta", "minecraft:deepslate_brick_slab", "minecraft:cyan_terracotta")[pal_i]
                awning = ("minecraft:red_terracotta", "minecraft:spruce_planks", "minecraft:green_terracotta")[f_idx % 3]
                glass = "minecraft:light_blue_stained_glass" if f_idx % 2 == 0 else "minecraft:cyan_stained_glass"

                for x, z in cells:
                    d = 5
                    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        if (x + dx, z + dz) not in cells:
                            d = 0
                            break
                    if d > 0 and any((x + dx, z + dz) not in cells for dx in (-2, 2) for dz in (-2, 2)):
                        d = 1
                    roof_h = min(ridge_y, eave_y + min(d, 5))
                    self.set_block(w, x, roof_h, z, roof)
                    if d != 0:
                        continue
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                    is_ns = (x, z + 1) not in cells or (x, z - 1) not in cells
                    coord_h = x if is_ns else z
                    win_col = (coord_h % 4 in (1, 2))
                    for y in range(64, eave_y + 1):
                        ry = y - 64
                        if y == eave_y or ry in (6, 12, 24):
                            self.set_block(w, x, y, z, cornice)
                        elif ry <= 5:
                            self.set_block(w, x, y, z, glass if (win_col and 1 <= ry <= 4) else awning)
                        else:
                            fy = (ry - 7) % 6
                            self.set_block(w, x, y, z, glass if (win_col and 1 <= fy <= 4) else wall_a)

        # Pavimentar calles restantes fuera de edificios/río
        for x in range(F6_XMIN, F6_XMAX + 1):
            pn, ps = f6_petit_north(x), f6_petit_south(x)
            for z in range(F6_ZMIN, F6_ZMAX + 1):
                if x > f6_east_limit(z) or (pn - 3) <= z <= (ps + 3) or z <= -316:
                    continue
                if (x, z) in self.building_footprint or (x, z) in self.reserved_cells:
                    continue
                near = any((x + dx, z + dz) in self.building_footprint for dx in (-2, 0, 2) for dz in (-2, 0, 2))
                blk = "minecraft:smooth_sandstone" if near else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")
                self.set_block(w, x, Y_PARVIS_TOP, z, blk)

        # Árboles y farolas reales (paris_trees_cite_west.json & paris_lights_cite_west.json)
        trees_data = json.loads((DATA_DIR / "paris_trees_cite_west.json").read_text(encoding="utf-8")).get("results") or []
        lights_data = json.loads((DATA_DIR / "paris_lights_cite_west.json").read_text(encoding="utf-8")).get("results") or []

        placed_trees: list[tuple[int, int]] = []
        for rec in trees_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            tx, tz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (F6_XMIN + 4 <= tx <= f6_east_limit(tz) - 2 and F6_ZMIN + 15 <= tz <= F6_ZMAX - 4):
                continue
            pn, ps = f6_petit_north(tx), f6_petit_south(tx)
            if (pn - 3) <= tz <= (ps + 3) or tz <= -304 or on_pont_saint_michel(tx, tz):
                continue
            if (tx, tz) in self.building_footprint or (tx, tz) in self.reserved_cells:
                continue
            if any((tx + dx, tz + dz) in self.building_footprint for dx in range(-3, 4) for dz in range(-3, 4)):
                continue
            if any(math.hypot(tx - ox, tz - oz) < 12.0 for ox, oz in placed_trees):
                continue
            placed_trees.append((tx, tz))
            hm = float(rec.get("hauteurenm") or 10.0)
            top_y = max(70, min(75, int(round(64 + hm * 0.7))))
            self.set_block(w, tx, Y_PARVIS_TOP, tz, "minecraft:grass_block")
            for y in range(64, top_y - 2):
                self.set_block(w, tx, y, tz, "minecraft:oak_log")
            cy = top_y - 1
            for dx in range(-3, 4):
                for dz in range(-3, 4):
                    for dy in range(-2, 3):
                        if dx * dx + dz * dz + (dy * 1.3) ** 2 <= 9.0 and not (dx == 0 and dz == 0 and dy < 1):
                            self.set_block(w, tx + dx, cy + dy, tz + dz, "minecraft:birch_leaves")

        placed_lights: list[tuple[int, int]] = []
        for rec in lights_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not (F6_XMIN + 2 <= lx <= f6_east_limit(lz) - 2 and -322 <= lz <= F6_ZMAX - 2):
                continue
            pn, ps = f6_petit_north(lx), f6_petit_south(lx)
            if (pn - 2) <= lz <= (ps + 2) or on_pont_saint_michel(lx, lz):
                continue
            if (lx, lz) in self.building_footprint:
                continue
            if SAINTE_CHAPELLE_BOX[0] - 4 <= lx <= SAINTE_CHAPELLE_BOX[1] + 4 and SAINTE_CHAPELLE_BOX[2] - 4 <= lz <= SAINTE_CHAPELLE_BOX[3] + 4:
                continue
            if any(math.hypot(lx - ox, lz - oz) < 17.0 for ox, oz in placed_lights):
                continue
            if any(math.hypot(lx - tx, lz - tz) < 4.0 for tx, tz in placed_trees):
                continue
            placed_lights.append((lx, lz))
            self.set_block(w, lx, 64, lz, "minecraft:deepslate_brick_wall")
            self.set_block(w, lx, 65, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 66, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 67, lz, "minecraft:sea_lantern")
            self.set_block(w, lx, 68, lz, "minecraft:deepslate_brick_wall")

        return {"buildings": bldg_count, "trees": len(placed_trees), "lights": len(placed_lights)}

    def _build_conciergerie(self, w: str) -> None:
        """
        La Conciergerie sobre Quai de l'Horloge:
          - Tour de l'Horloge cuadrada (`(-456,-306)`, Y=136) con el reloj azul y dorado de 1370 hacia Bvd Palais.
          - Tres torres circulares clásicas: Tour de César (`-537`), Tour d'Argent (`-557`) y Tour Bonbec (`-615`).
          - Fachada gótica en cortina entre torres y Salle des Gens d'Armes abovedada y visitable.
        """
        # 1. Cortina gótica + Salle des Gens d'Armes (X=-625..-454, Z=-308..-268)
        hall_x0, hall_x1 = -625, -454
        hall_z0, hall_z1 = -308, -268
        for x in range(hall_x0, hall_x1 + 1):
            for z in range(hall_z0, hall_z1 + 1):
                is_wall = (x in (hall_x0, hall_x0 + 1, hall_x1 - 1, hall_x1)) or (z in (hall_z0, hall_z0 + 1, hall_z1 - 1, hall_z1))
                # Suelo de piedra noble en la Salle des Gens d'Armes
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_andesite" if (x + z) % 2 else "minecraft:smooth_sandstone")

                # Tejado pizarra a dos aguas sobre cortina (Y=98..107) con lucarnas hacia Quai de l'Horloge
                dz = min(abs(z - hall_z0), abs(z - hall_z1))
                roof_y = min(107, 98 + int(dz * 0.6))
                self.set_block(w, x, roof_y, z, "minecraft:gold_block" if (roof_y == 107 and x % 3 == 0) else "minecraft:deepslate_tiles")
                if z in (hall_z0 + 1, hall_z0 + 2) and (x % 8 in (0, 1)):
                    for ly in range(99, 104):
                        self.set_block(w, x, ly, z, "minecraft:cyan_stained_glass" if 100 <= ly <= 101 else "minecraft:smooth_sandstone")

                if not is_wall:
                    # Columnas góticas + bóvedas de crucería en Salle des Gens d'Armes (Y=64..76)
                    on_col = (x % 12 == 0) and (z in (-294, -282))
                    if on_col:
                        for y in range(64, 76):
                            self.set_block(w, x, y, z, "minecraft:end_stone_bricks" if y == 74 else "minecraft:quartz_pillar")
                        self.set_block(w, x, 75, z, "minecraft:sea_lantern")
                    if x % 12 == 0 or z in (-294, -282):
                        self.set_block(w, x, 76, z, "minecraft:cut_sandstone")
                    else:
                        self.set_block(w, x, 76, z, "minecraft:smooth_sandstone")
                    continue

                # Entrada abierta a la Conciergerie desde Quai de l'Horloge (Z=-308, X=-512..-504 y X=-586..-578)
                on_entry = (z in (hall_z0, hall_z0 + 1)) and ((abs(x + 508) <= 3 or abs(x + 582) <= 3))
                on_bvd_entry = (x in (hall_x1, hall_x1 - 1)) and abs(z + 286) <= 3
                phase = (x if z in (hall_z0, hall_z0 + 1, hall_z1 - 1, hall_z1) else z) % 6
                for y in range(64, 99):
                    if (on_entry or on_bvd_entry) and y <= 71:
                        continue
                    if y in (77, 97, 98):
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                    elif phase == 0:
                        self.set_block(w, x, y, z, "minecraft:end_stone_bricks")
                    elif phase in (2, 3) and ((67 <= y <= 72) or (80 <= y <= 88) or (91 <= y <= 95)):
                        self.set_block(w, x, y, z, "minecraft:cyan_stained_glass")
                    else:
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if (x + y + z) % 5 else "minecraft:sandstone")

        # 2. Tour Carrée de l'Horloge (`X=-463..-449, Z=-311..-298, Y=64..136`) + Reloj 1370 hacia Este (-449)
        for x in range(-464, -448):
            for z in range(-312, -297):
                is_edge = (x in (-464, -463, -450, -449)) or (z in (-312, -311, -298, -297))
                on_east_face = (x >= -450) and (-309 <= z <= -301)
                for y in range(64, 110):
                    if y <= 70 and -308 <= z <= -304 and x >= -450:
                        continue  # Pórtico esquinero abierto en planta baja
                    if not is_edge:
                        continue
                    if on_east_face and 84 <= y <= 98:
                        # Célebre Reloj Azul Real y Oro (1370) mirando a Boulevard du Palais
                        r2 = ((z - (-305)) ** 2) + ((y - 91) ** 2)
                        if r2 <= 20:
                            if 13 <= r2 <= 20:
                                blk = "minecraft:gold_block"
                            elif r2 <= 3:
                                blk = "minecraft:quartz_block"
                            elif z == -305 and 91 <= y <= 93:
                                blk = "minecraft:sea_lantern"
                            else:
                                blk = "minecraft:blue_concrete"
                            self.set_block(w, x, y, z, blk)
                            continue
                    if y in (77, 108, 109):
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                    else:
                        self.set_block(w, x, y, z, "minecraft:end_stone_bricks" if y % 4 == 0 else "minecraft:smooth_sandstone")
                # Cubierta piramidal de pizarra + linterna campanario dorada (Y=110..136)
                du = abs(x - (-456.5)) / 7.5
                dv = abs(z - (-304.5)) / 7.5
                dmax = max(du, dv)
                if dmax <= 1.0:
                    ry = int(round(110 + (1.0 - dmax) * 14))
                    self.set_block(w, x, ry, z, "minecraft:deepslate_tiles")
                if max(abs(x + 456.5), abs(z + 304.5)) <= 2.4:
                    for y in range(123, 137):
                        if y >= 134:
                            self.set_block(w, x, y, z, "minecraft:gold_block")
                        elif y in (126, 127, 128) and abs(x + 456.5) < 1.2 and abs(z + 304.5) < 1.2:
                            self.set_block(w, x, y, z, "minecraft:sea_lantern")
                        elif abs(x + 456.5) >= 1.5 or abs(z + 304.5) >= 1.5 or y >= 130:
                            self.set_block(w, x, y, z, "minecraft:oxidized_copper" if y >= 130 else "minecraft:quartz_pillar")

        # 3. Tres torres circulares clásicas (Tour de César, Tour d'Argent, Tour Bonbec)
        for nm, cx_t, cz_t, rad, top_wall, top_spire in [
            ("cesar", -537.0, -310.0, 7.6, 102, 129),
            ("argent", -557.0, -311.0, 7.6, 102, 129),
            ("bonbec", -615.0, -305.0, 8.3, 100, 126),
        ]:
            x0, x1 = int(cx_t - rad - 1), int(cx_t + rad + 2)
            z0, z1 = int(cz_t - rad - 1), int(cz_t + rad + 2)
            for x in range(x0, x1 + 1):
                for z in range(z0, z1 + 1):
                    d = math.hypot(x + 0.5 - cx_t, z + 0.5 - cz_t)
                    if d > rad + 0.3:
                        continue
                    is_ring = d >= rad - 1.8
                    if is_ring:
                        for y in range(64, top_wall + 1):
                            if nm == "bonbec" and y >= top_wall - 1 and int(round(x + z)) % 2 == 0:
                                continue
                            if y in (top_wall - 4, top_wall - 3):
                                self.set_block(w, x, y, z, "minecraft:gray_terracotta" if y == top_wall - 4 else "minecraft:cut_sandstone")
                            elif (y in (76, 86, 94)) and abs((x + 0.5) - cx_t) <= 1.2 and z < cz_t:
                                self.set_block(w, x, y, z, "minecraft:cyan_stained_glass")
                            else:
                                self.set_block(w, x, y, z, "minecraft:end_stone_bricks" if y % 6 == 0 else "minecraft:smooth_sandstone")
                    # Cubierta cónica maciza y continua en pizarra + pináculo dorado
                    t = max(0.0, 1.0 - d / rad)
                    ry = int(round(top_wall + 1 + t * (top_spire - top_wall)))
                    for yy in range(max(top_wall + 1, ry - 2), ry + 1):
                        blk = "minecraft:gold_block" if (d <= 1.0 and yy >= top_spire - 3) else "minecraft:deepslate_tiles"
                        self.set_block(w, x, yy, z, blk)

    def _build_tribunal_de_commerce(self, w: str) -> None:
        """Tribunal de Commerce de Paris (IGN[35] + IGN[256] cúpula octogonal alineada a Sébastopol)."""
        ign = json.loads((DATA_DIR / "ign_bdtopo_cite_west.geojson").read_text(encoding="utf-8"))
        feats = ign.get("features") or []

        footprint: set[tuple[int, int]] = set()
        coords = feats[35]["geometry"]["coordinates"]
        polys = [coords] if feats[35]["geometry"]["type"] == "Polygon" else coords
        for poly in polys:
            outer = [latlon_to_mc(c[1], c[0]) for c in poly[0] if len(c) >= 2]
            xs = [p[0] for p in outer]; zs = [p[1] for p in outer]
            for x in range(int(min(xs)) - 1, int(max(xs)) + 2):
                for z in range(int(min(zs)) - 1, int(max(zs)) + 2):
                    if point_in_ring(x + 0.5, z + 0.5, outer):
                        footprint.add((x, z))
        self.building_footprint |= footprint

        eave_y = 95
        for x, z in footprint:
            d = 5
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if (x + dx, z + dz) not in footprint:
                    d = 0
                    break
            if d > 0 and any((x + dx, z + dz) not in footprint for dx in (-2, 2) for dz in (-2, 2)):
                d = 1
            if d <= 1:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
            roof_y = min(105, eave_y + d * 2)
            if d <= 5 or (x + z) % 2 == 0:
                self.set_block(w, x, roof_y, z, "minecraft:deepslate_tiles")
            if d != 0:
                continue
            is_ns = (x, z + 1) not in footprint or (x, z - 1) not in footprint
            coord = x if is_ns else z
            phase = coord % 6
            on_west_portal = (x <= -396) and abs(z - (-255)) <= 6
            for y in range(64, eave_y + 2):
                if on_west_portal and y <= 71:
                    continue
                if y == eave_y + 1:
                    self.set_block(w, x, y, z, "minecraft:sandstone_wall" if phase else "minecraft:smooth_quartz_slab")
                elif y in (75, 88, 95):
                    self.set_block(w, x, y, z, "minecraft:smooth_quartz" if y == 95 else "minecraft:cut_sandstone")
                elif phase == 0:
                    self.set_block(w, x, y, z, "minecraft:quartz_pillar" if y >= 76 else "minecraft:end_stone_bricks")
                elif phase in (2, 3) and ((66 <= y <= 72) or (78 <= y <= 86) or (90 <= y <= 93)):
                    self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass")
                else:
                    self.set_block(w, x, y, z, "minecraft:smooth_sandstone")

        # Gran Cúpula Octogonal del Tribunal de Commerce (`IGN[256]`, centro (-374, -256), Y=96..136)
        dcx, dcz = -374.0, -256.0
        for x in range(-387, -361):
            for z in range(-269, -243):
                dx, dz = abs(x + 0.5 - dcx), abs(z + 0.5 - dcz)
                doct = max(dx, dz, (dx + dz) * 0.707)
                # Tambor octogonal con ventanas y pilastras (Y=96..112)
                if 9.2 <= doct <= 11.8:
                    on_rib = abs(dx - dz) <= 1.2 or dx <= 1.2 or dz <= 1.2
                    for y in range(96, 113):
                        if y in (96, 111, 112):
                            self.set_block(w, x, y, z, "minecraft:smooth_quartz")
                        elif on_rib:
                            self.set_block(w, x, y, z, "minecraft:quartz_pillar")
                        elif 100 <= y <= 107:
                            self.set_block(w, x, y, z, "minecraft:cyan_stained_glass")
                        else:
                            self.set_block(w, x, y, z, "minecraft:smooth_sandstone")
                # Casquete curvo de pizarra con nervios blancos y linterna dorada (Y=113..136)
                for y in range(113, 137):
                    if y <= 126:
                        frac = (y - 113) / 13.0
                        rad_y = 11.4 * math.sqrt(max(0.0, 1.0 - frac * frac * 0.86))
                        if rad_y - 1.6 <= doct <= rad_y + 0.5:
                            on_rib = abs(dx - dz) <= 0.9 or dx <= 0.9 or dz <= 0.9
                            self.set_block(w, x, y, z, "minecraft:smooth_quartz" if on_rib else "minecraft:deepslate_tiles")
                    else:
                        # Linterna superior de la cúpula
                        if doct <= 3.2:
                            if y >= 134:
                                self.set_block(w, x, y, z, "minecraft:gold_block")
                            elif 128 <= y <= 131 and doct <= 1.5:
                                self.set_block(w, x, y, z, "minecraft:sea_lantern")
                            elif doct >= 1.8 or y >= 132:
                                self.set_block(w, x, y, z, "minecraft:oxidized_copper" if y >= 132 else "minecraft:quartz_pillar")

    def _build_palais_de_justice_wings(self, w: str) -> None:
        """Alas monumentales del Palais de Justice rodeando Cour de Mai, Sainte-Chapelle y Tour Pointue."""
        # Enmarcar Cour de Mai (-488..-441, -202..-142) con alas clásicas Oeste, Norte y Sur
        wings = [
            (-524, -488, -220, -124, 92, True),   # Cuerpo Peristilo principal Oeste frente a Cour de Mai
            (-615, -445, -242, -203, 90, False),  # Ala Norte (Galería de Harlay / enlace a Conciergerie)
            (-615, -445, -108, -74, 88, False),   # Ala Sur Cour de la Sainte-Chapelle
            (-625, -552, -203, -8, 90, False),    # Ala Oeste / Quai des Orfèvres + Harlay
        ]
        for wx0, wx1, wz0, wz1, ey, is_peristyle in wings:
            for x in range(wx0, wx1 + 1):
                for z in range(wz0, wz1 + 1):
                    # Mantener libre Cour de la Sainte-Chapelle y el edificio de Sainte-Chapelle
                    if -600 <= x <= -468 and -148 <= z <= -74:
                        continue
                    is_edge = (x in (wx0, wx0 + 1, wx1 - 1, wx1)) or (z in (wz0, wz0 + 1, wz1 - 1, wz1))
                    if is_edge:
                        self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                    # Pasaje abierto entre Cour de Mai y Cour de la Sainte-Chapelle (X=-524..-488 en Z=-134..-124 y en Sur)
                    on_cour_passage = is_peristyle and abs(z - (-172)) <= 5
                    on_sc_passage = (-496 <= x <= -482) and (-146 <= z <= -138)
                    on_quai_passage = abs(x + 540) <= 5 and (-74 <= z <= -8)
                    dz = min(abs(z - wz0), abs(z - wz1))
                    dx = min(abs(x - wx0), abs(x - wx1))
                    roof_y = min(ey + 10, ey + min(dx, dz))
                    if min(dx, dz) <= 5 or (x + z) % 2 == 0:
                        self.set_block(w, x, roof_y, z, "minecraft:deepslate_tiles")
                    if not is_edge:
                        continue
                    phase = (z if x in (wx0, wx0 + 1, wx1 - 1, wx1) else x) % 6
                    for y in range(64, ey + 2):
                        if (on_cour_passage or on_sc_passage or on_quai_passage) and y <= 73:
                            continue
                        if is_peristyle and x >= wx1 - 1 and -192 <= z <= -152:
                            # Columnata peristilo corintia mirando hacia la reja Cour de Mai
                            if phase == 0:
                                self.set_block(w, x, y, z, "minecraft:gold_block" if y == ey - 1 else "minecraft:quartz_pillar")
                            elif y <= 67:
                                self.set_block(w, x, y, z, "minecraft:smooth_quartz")
                            elif y in (89, 90, 91):
                                self.set_block(w, x, y, z, "minecraft:smooth_quartz")
                            continue
                        if y == ey + 1:
                            self.set_block(w, x, y, z, "minecraft:sandstone_wall" if phase else "minecraft:smooth_quartz_slab")
                        elif y in (75, ey - 1, ey):
                            self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                        elif phase == 0:
                            self.set_block(w, x, y, z, "minecraft:quartz_pillar" if y >= 76 else "minecraft:end_stone_bricks")
                        elif phase in (2, 3) and ((67 <= y <= 72) or (78 <= y <= 86)):
                            self.set_block(w, x, y, z, "minecraft:cyan_stained_glass")
                        else:
                            self.set_block(w, x, y, z, "minecraft:smooth_sandstone")

        # Camino continuo de acceso limpio entre Cour de Mai (-485,-172), Peristilo y Cour de la Sainte-Chapelle (-548,-130)
        for x in range(-560, -478):
            for z in range(-180, -108):
                if -544 <= x <= -481 and -146 <= z <= -115:
                    continue
                if abs(z + 172) <= 5 or abs(x + 552) <= 5 or abs(z + 130) <= 5:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_diorite" if (x + z) % 2 else "minecraft:smooth_sandstone")
                    for y in range(64, 72):
                        if (x, y, z) in self.voxels and self.voxels[(x, y, z)] != "minecraft:air":
                            self.set_block(w, x, y, z, "minecraft:air")

        # Tour Pointue en Quai des Orfèvres (Way 248809485, (-580, -3), Y=64..118)
        cx_tp, cz_tp = -580.0, -3.0
        for x in range(-589, -571):
            for z in range(-12, 7):
                d = math.hypot(x + 0.5 - cx_tp, z + 0.5 - cz_tp)
                if d <= 7.2:
                    if d >= 5.2:
                        for y in range(64, 100):
                            self.set_block(w, x, y, z, "minecraft:end_stone_bricks" if y % 5 == 0 else "minecraft:smooth_sandstone")
                    ry = int(round(100 + max(0.0, 1.0 - d / 7.2) * 18))
                    for yy in (ry, ry - 1):
                        if yy >= 100:
                            self.set_block(w, x, yy, z, "minecraft:gold_block" if d <= 1.2 and yy >= 115 else "minecraft:deepslate_tiles")

    def _build_sainte_chapelle(self, w: str) -> None:
        """
        La Sainte-Chapelle fiel (`IGN[41]`, X=-544..-481, Z=-146..-115, altura Flèche Y=176):
          - Chapelle Basse (Y=64..73) azul y oro + escalera real 1:1 en esquina NW hasta Y=75.
          - Chapelle Haute (Y=75..107): 15 altos vitrales policromos (azul, rojo, púrpura, oro),
            Rosetón Oeste flamígero y bóveda celeste con estrellas doradas.
          - Cubierta apuntada y Flèche de 75 m (Y=118..176).
        """
        x0, x1, z0, z1 = SAINTE_CHAPELLE_BOX
        zc = -130
        stained = (
            "minecraft:blue_stained_glass",
            "minecraft:red_stained_glass",
            "minecraft:purple_stained_glass",
            "minecraft:yellow_stained_glass",
        )

        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                # Ábside poligonal en el extremo Este (x >= -495)
                in_apse = (x >= -495) and math.hypot((x - (-495)) * 1.0, (z - zc) * 1.0) <= 14.5
                if x >= -495 and not in_apse:
                    continue

                is_wall = (
                    (x in (x0, x0 + 1))
                    or (z in (z0, z0 + 1, z1 - 1, z1))
                    or (x >= -495 and math.hypot(x - (-495), z - zc) >= 12.2)
                )
                is_buttress = ((z in (z0, z1)) or abs(x - (-544)) <= 1) and (x % 6 == 0)

                # Suelo de Chapelle Basse (Y=63) y forjado Chapelle Haute (Y=74) dejando hueco escalera NW
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_diorite" if (x + z) % 2 else "minecraft:blue_concrete")
                stair_hole = (-542 <= x <= -529) and (-143 <= z <= -137)
                if not stair_hole:
                    carpet = abs(z - zc) <= 2 and (-540 <= x <= -490)
                    self.set_block(w, x, 74, z, "minecraft:red_wool" if carpet else "minecraft:smooth_quartz")

                # Cubierta gótica muy inclinada y bóveda celeste (Y=105..122)
                dz = abs(z - zc)
                if not is_wall:
                    # Bóveda estrellada azul y oro en Chapelle Basse (Y=73) y Chapelle Haute (Y=105)
                    star_b = (x + z) % 5 == 0
                    if not stair_hole:
                        self.set_block(w, x, 73, z, "minecraft:gold_block" if star_b else "minecraft:blue_concrete")
                    self.set_block(w, x, 105, z, "minecraft:gold_block" if (x % 6 == 0 or (x + z) % 7 == 0) else "minecraft:blue_concrete")

                roof_y = int(round(122 - dz * 1.15))
                if roof_y >= 106:
                    for yy in (roof_y, roof_y - 1):
                        if yy >= 106:
                            blk = "minecraft:gold_block" if (dz <= 1 and (x % 2 == 0 or yy == 122)) else "minecraft:deepslate_tiles"
                            self.set_block(w, x, yy, z, blk)

                if not is_wall:
                    if x == -492 and abs(z - zc) <= 3:
                        # Ciborio / relicario dorado en el altar de Chapelle Haute
                        for y in range(75, 84):
                            if abs(z - zc) in (0, 3):
                                self.set_block(w, x, y, z, "minecraft:gold_block" if y >= 81 else "minecraft:quartz_pillar")
                        self.set_block(w, x, 84, zc, "minecraft:sea_lantern")
                    continue

                # Muros de Chapelle Basse (Y=64..73) y grandes vitrales de Chapelle Haute (Y=75..105)
                west_portal_low = (x <= x0 + 1) and abs(z - zc) <= 3
                west_portal_high = (x <= x0 + 1) and abs(z - zc) <= 2

                for y in range(64, 107):
                    if west_portal_low and 64 <= y <= 71:
                        continue
                    if west_portal_high and 75 <= y <= 82:
                        continue
                    # Rosetón Oeste flamígero (x <= -543, zc ± 6, Y=89..101)
                    if (x <= x0 + 1) and 89 <= y <= 101 and abs(z - zc) <= 6:
                        r2 = (z - zc) ** 2 + (y - 95) ** 2
                        if r2 <= 34:
                            if 27 <= r2 <= 34:
                                blk = "minecraft:cut_sandstone"
                            elif r2 <= 3:
                                blk = "minecraft:sea_lantern"
                            else:
                                blk = stained[int((abs(z - zc) + y) % len(stained))]
                            self.set_block(w, x, y, z, blk)
                            continue
                    # Vitrales altos en todas las crujías (`Y=77..103`)
                    bay = x % 6
                    if 77 <= y <= 103 and (not is_buttress) and bay in (1, 2, 3, 4):
                        if bay in (2, 3):
                            self.set_block(w, x, y, z, stained[(x // 6 + y // 3) % len(stained)])
                        else:
                            self.set_block(w, x, y, z, "minecraft:cut_sandstone" if y % 8 == 0 else stained[(x // 6 + 1) % len(stained)])
                        continue
                    if y in (74, 105, 106):
                        self.set_block(w, x, y, z, "minecraft:gold_block" if y == 74 and not is_buttress else "minecraft:smooth_quartz")
                    elif is_buttress:
                        self.set_block(w, x, y, z, "minecraft:quartz_pillar" if y >= 98 else "minecraft:end_stone_bricks")
                    else:
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone")

        # Escalera real 1:1 en esquina NW (sube Y=64 -> Y=75 entre X=-541..-530, Z=-143..-138)
        for x in range(-541, -529):
            step_y = 63 + (x - (-541))
            step_y = max(63, min(74, step_y))
            for z in range(-143, -137):
                for y in range(63, step_y + 1):
                    self.set_block(w, x, y, z, "minecraft:smooth_quartz" if y == step_y else "minecraft:sandstone")
                for y in range(step_y + 1, 80):
                    self.set_block(w, x, y, z, "minecraft:air")

        # Flèche gótica calada de 75 metros (`Y=118..176` sobre el crucero X=-512.5, Z=-130.5)
        fx, fz = -512.5, -130.5
        for y in range(118, 177):
            rad = 3.8 if y <= 130 else max(0.65, 3.6 * (176.0 - y) / 46.0)
            for x in range(-517, -507):
                for z in range(-135, -125):
                    d = math.hypot(x + 0.5 - fx, z + 0.5 - fz)
                    if d <= rad and (d >= rad - 1.15 or y >= 165):
                        if y >= 169:
                            blk = "minecraft:gold_block"
                        elif 125 <= y <= 132 and d <= 1.2:
                            blk = "minecraft:sea_lantern"
                        elif y % 8 == 0 or y <= 122:
                            blk = "minecraft:oxidized_copper"
                        else:
                            blk = "minecraft:deepslate_tiles"
                        self.set_block(w, x, y, z, blk)

    def build_wave4_hero_monuments(self) -> None:
        w = "Wave4_Conciergerie_Tribunal_Palais_Sainte_Chapelle"
        self._build_conciergerie(w)
        self._build_tribunal_de_commerce(w)
        self._build_palais_de_justice_wings(w)
        self._build_sainte_chapelle(w)

    def build_all(self) -> dict[str, Any]:
        self.build_wave1_petit_bras_and_pont_saint_michel()
        self.build_wave2_boulevards_quais_and_cour_de_mai()
        u_stats = self.build_wave3_ign_surroundings_and_trees()
        self.build_wave4_hero_monuments()
        return {
            "total_voxels": len(self.voxels),
            "fill_boxes": len(self.fill_boxes),
            **u_stats,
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
        """BFS 3D peatonal desde el desemboque Sur de Pont au Change (-425, 64, -318) hacia 9 destinos."""
        start = (-425, 64, -318)
        raw_targets = {
            "Tour_de_l_Horloge_Coin": (-445, 64, -306),
            "Quai_Horloge_Cesar_Argent": (-547, 64, -320),
            "Tour_Bonbec_Quai": (-615, 64, -318),
            "Conciergerie_Salle_Gens_d_Armes": (-540, 64, -288),
            "Tribunal_de_Commerce_Parvis": (-414, 64, -255),
            "Cour_de_Mai_Palais_Justice": (-465, 64, -172),
            "Sainte_Chapelle_Basse": (-525, 64, -130),
            "Sainte_Chapelle_Haute": (-515, 75, -130),
            "Pont_Saint_Michel_Centro": (-462, 66, 95),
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
                if not (F6_XMIN <= nx <= f6_east_limit(nz) and F6_ZMIN <= nz <= F6_ZMAX):
                    continue
                for ny in (y, y - 1, y + 1):
                    if not (63 <= ny <= 79):
                        continue
                    nxt = (nx, ny, nz)
                    if nxt in visited:
                        continue
                    if self._is_walkable_at(nx, ny, nz):
                        visited.add(nxt)
                        q.append((nxt, dist + 1))

        return len(found) == len(targets), {
            "start": start,
            "visited_cells": len(visited),
            "targets": {
                nm: {"pos": pos, "reachable": nm in found, "steps": found.get(nm)}
                for nm, pos in targets.items()
            },
        }

    def generate_preview_png(self, bfs: dict[str, Any], counts: dict[str, Any]) -> Path:
        """Renderiza planta general + alzados de La Conciergerie, Tribunal de Commerce y Sainte-Chapelle."""
        w_img, h_img = 1920, 1280
        img = Image.new("RGB", (w_img, h_img), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 16)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 12)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        # 1. Planta General Top-Down (X=-720..-206, Z=-338..205)
        pw = F6_XMAX - F6_XMIN + 1
        ph = F6_ZMAX - F6_ZMIN + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (32, 40, 36)
        for x in range(F6_XMIN, F6_XMAX + 1):
            pn, ps = f6_petit_north(x), f6_petit_south(x)
            for z in range(F6_ZMIN, F6_ZMAX + 1):
                if pn <= z <= ps:
                    top[z - F6_ZMIN, x - F6_XMIN] = (36, 98, 166)
        top_ys: dict[tuple[int, int], tuple[int, str]] = {}
        for (x, y, z), blk in self.voxels.items():
            if blk == "minecraft:air":
                continue
            prev = top_ys.get((x, z))
            if prev is None or y > prev[0]:
                top_ys[(x, z)] = (y, blk)
        for (x, z), (y, blk) in top_ys.items():
            shade = min(1.2, 0.72 + max(0, y - 54) * 0.0055)
            c = BLOCK_RGB.get(blk, (185, 185, 185))
            top[z - F6_ZMIN, x - F6_XMIN] = tuple(min(255, int(v * shade)) for v in c)

        sc = 1.9
        top_im = Image.fromarray(top).resize((int(pw * sc), int(ph * sc)), Image.Resampling.NEAREST)
        img.paste(top_im, (36, 96))
        draw.rectangle([34, 94, 36 + top_im.width + 2, 96 + top_im.height + 2], outline=(102, 224, 255), width=2)
        draw.text((36, 72), "Planta General Fase 6 (Conciergerie, Tribunal Commerce, Palais Justice, Sainte-Chapelle y Pont St-Michel)", fill=(135, 220, 250), font=f_sm)

        for nm, info in bfs["targets"].items():
            tx, ty, tz = info["pos"]
            cx_d = int(36 + (tx - F6_XMIN) * sc)
            cy_d = int(96 + (tz - F6_ZMIN) * sc)
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 7, cy_d - 7), f"{nm}", fill=(245, 250, 255), font=f_sm)

        rx = 36 + top_im.width + 36
        # 2. Alzado Norte de La Conciergerie + Tribunal de Commerce (X=-635..-310, Y=62..140, mirando Sur desde Quai de l'Horloge)
        cx0, cx1, cy0, cy1 = -635, -310, 62, 140
        conc = np.zeros((cy1 - cy0 + 1, cx1 - cx0 + 1, 3), dtype=np.uint8)
        conc[:, :] = (18, 26, 38)
        for x in range(cx0, cx1 + 1):
            for y in range(cy0, cy1 + 1):
                for z in range(-325, -240):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        conc[cy1 - y, x - cx0] = BLOCK_RGB.get(blk, (210, 195, 150))
                        break
        conc_im = Image.fromarray(conc).resize(((cx1 - cx0 + 1) * 2 + 120, (cy1 - cy0 + 1) * 4), Image.Resampling.NEAREST)
        img.paste(conc_im, (rx, 96))
        draw.rectangle([rx - 2, 94, rx + conc_im.width + 2, 96 + conc_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((rx, 72), "Alzado Norte Quai de l'Horloge: Bonbec | Argent & César | Tour Horloge | Tribunal de Commerce", fill=(245, 210, 120), font=f_sm)

        # 3. Alzado Sur de La Sainte-Chapelle + Flèche 75 m (X=-550..-478, Y=62..178)
        sx0, sx1, sy0, sy1 = -550, -478, 62, 178
        sc_arr = np.zeros((sy1 - sy0 + 1, sx1 - sx0 + 1, 3), dtype=np.uint8)
        sc_arr[:, :] = (18, 26, 38)
        for x in range(sx0, sx1 + 1):
            for y in range(sy0, sy1 + 1):
                for z in range(-110, -150, -1):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        sc_arr[sy1 - y, x - sx0] = BLOCK_RGB.get(blk, (200, 185, 145))
                        break
        sc_im = Image.fromarray(sc_arr).resize(((sx1 - sx0 + 1) * 6, (sy1 - sy0 + 1) * 6), Image.Resampling.NEAREST)
        img.paste(sc_im, (rx, 460))
        draw.rectangle([rx - 2, 458, rx + sc_im.width + 2, 460 + sc_im.height + 2], outline=(102, 224, 255), width=2)
        draw.text((rx, 436), "La Sainte-Chapelle (Vitrales policromos Chapelle Haute + Flèche 75m hasta Y=176)", fill=(135, 220, 250), font=f_sm)

        draw.text(
            (36, 16),
            "PARIS MONUMENTAL (1.5:1) — FASE 6: LA CONCIERGERIE, SAINTE-CHAPELLE, PALAIS DE JUSTICE & TRIBUNAL DE COMMERCE",
            fill=(248, 232, 182),
            font=f_hdr,
        )
        draw.text(
            (36, 46),
            f"Edificios IGN: {counts['buildings']} | Vóxeles detalle: {counts['total_voxels']:,} | Árboles: {counts['trees']} | Farolas: {counts['lights']} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}",
            fill=(135, 220, 250),
            font=f_sub,
        )

        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase6CiteWestBuilder, batch_size: int = 16384, wave_delay: float = 0.15) -> int:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} ({health.get('version')}) | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2500"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    total_sent = 0
    strip_w = 80
    # Z span = 544 bl (35 chunks); 5 chunks X x 35 chunks Z = 175 chunks < 256 limite vanilla forceload
    for sx0 in range(F6_XMIN, F6_XMAX + 1, strip_w):
        sx1 = min(F6_XMAX, sx0 + strip_w - 1)
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} {F6_ZMIN} {sx1} {F6_ZMAX}"})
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
            "Wave1_Petit_Bras_Quais_y_Pont_Saint_Michel",
            "Wave2_Boulevard_Palais_Quais_y_Cour_de_Mai",
            "Wave3_Entorno_IGN_y_Arbolado",
            "Wave4_Conciergerie_Tribunal_Palais_Sainte_Chapelle",
        ):
            wmap = builder.waves.get(wname, {})
            items = sorted(
                ((pos, blk) for pos, blk in wmap.items() if sx0 <= pos[0] <= sx1),
                key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]),
            )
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
        raise RuntimeError(f"Fallo /mcp/save al final de Fase 6: {save_res}")
    print(f"=== FASE 6 COMPLETADA EN VIVO: {total_sent:,} bloques (incl. cauce fill) + /mcp/save FLUSH OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 6: Conciergerie, Sainte-Chapelle & Palais de Justice.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida bloques, BFS 3D y genera preview PNG.")
    grp.add_argument("--live", action="store_true", help="Construye Fase 6 en directo en Minecraft 26.3.")
    parser.add_argument("--batch-size", type=int, default=16384, help="Tamaño de lote para /mcp/set_blocks.")
    parser.add_argument("--wave-delay", type=float, default=0.15, help="Pausa entre oleadas en modo --live.")
    args = parser.parse_args()

    builder = Phase6CiteWestBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)

    print("=" * 80)
    print(f"FASE 6 OFFLINE VALIDADA | Edificios IGN: {counts['buildings']} | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:34s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)

    if not all_ok:
        raise RuntimeError("Fallo de conectividad peatonal BFS 3D en Fase 6.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return

    inject_live(builder, batch_size=args.batch_size, wave_delay=args.wave_delay)


if __name__ == "__main__":
    main()
