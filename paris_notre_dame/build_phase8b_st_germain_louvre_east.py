#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 8B: Place du Louvre, Église Saint-Germain-l'Auxerrois,
Le Beffroi (Campanile), Mairie du 1er Arrondissement ("gemelo" arquitectónico),
Rue de l'Arbre Sec, Rue de l'Amiral-de-Coligny, Rue du Louvre y Rue de Rivoli (hasta el Louvre).

Empalmes y protecciones:
  - Este: empalma exacto en `X = -1128` con Fase 8A (`Rue de l'Arbre Sec`), conservando íntegro
    el ábside de Saint-Germain-l'Auxerrois hasta `X = -1104` sin tocar La Samaritaine.
  - Oeste: traza `Rue de l'Amiral-de-Coligny` y `Rue du Louvre` al completo y se detiene justo antes
    de la Columnata del Louvre, dejando el Palacio del Louvre reservado limpio para Fase 9.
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
from build_phase8a_samaritaine_bourdonnais import BLOCK_RGB as _P8A_RGB, VALID_BLOCKS as _P8A_VALID  # noqa: E402
from paris_coords import Y_PARVIS_TOP, Y_SEINE_BED, Y_SEINE_WATER, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VALID_BLOCKS = _P8A_VALID | {"minecraft:purple_stained_glass", "minecraft:yellow_stained_glass"}
BLOCK_RGB = {
    **_P8A_RGB,
    "minecraft:purple_stained_glass": (140, 74, 186),
    "minecraft:yellow_stained_glass": (244, 214, 72),
}
PREVIEW_PATH = PARIS_DIR / "phase8b_st_germain_preview.png"

F8B_XMIN, F8B_XMAX = -1358, -1102
F8B_SEAM_X = -1129  # A partir de X > -1129 solo se coloca el ábside de Saint-Germain-l'Auxerrois
F8B_ZMIN, F8B_ZMAX = -910, -400

# Continuidad de orilla Norte Rive Droite al Oeste de Fase 7B (-1265,-410) hacia Quai François Mitterrand
P8B_NORTH_BANK = [
    (-1370.0, -385.0),
    (-1314.5, -398.0),
    (-1265.0, -410.0),
    (-1105.0, -445.0),
]

# Índices IGN monumentos Place du Louvre
STG_PORCH_IDX = 677
STG_NAVE_IDX = 28
STG_AISLES_IDX = 350
BEFFROI_IDX = 678
MAIRIE_APRON_IDX = 681
MAIRIE_MAIN_IDX = 682
MAIRIE_ANNEX_IDX = 331
HERO_SKIP_IDXS = {
    STG_PORCH_IDX,
    STG_NAVE_IDX,
    STG_AISLES_IDX,
    BEFFROI_IDX,
    MAIRIE_APRON_IDX,
    MAIRIE_MAIN_IDX,
    MAIRIE_ANNEX_IDX,
}

STREET_SPECS_8B: dict[str, tuple[float, float]] = {
    "Rue de Rivoli": (8.5, 13.0),
    "Quai du Louvre": (7.5, 11.5),
    "Quai François Mitterrand": (7.5, 11.5),
    "Rue de l'Amiral de Coligny": (6.2, 9.8),
    "Rue du Louvre": (6.5, 10.2),
    "Rue de l'Arbre Sec": (4.2, 6.8),
    "Rue Perrault": (3.8, 6.0),
    "Rue des Prêtres Saint-Germain l'Auxerrois": (3.8, 6.0),
    "Rue Bailleul": (3.4, 5.4),
    "Rue Jean Tison": (3.0, 4.8),
    "Place de l'École": (5.5, 8.5),
    "Place du Louvre": (5.5, 9.0),
}


def coligny_louvre_west_x(z: float) -> float:
    """Límite occidental exterior de Rue de l'Amiral-de-Coligny / Rue du Louvre (protege el Palacio del Louvre)."""
    if z >= -776.1:
        cx = -1316.5 + (z - (-776.1)) * (35.6 / 336.1)
    else:
        cx = -1316.5 - (-776.1 - z) * (16.1 / 151.8)
    return cx - 10.5


def _rasterize_seg(
    ax: float,
    az: float,
    bx: float,
    bz: float,
    r_road: float,
    r_walk: float,
    road_cells: set[tuple[int, int]],
    walk_cells: set[tuple[int, int]],
    rivoli_cells: set[tuple[int, int]] | None = None,
) -> None:
    x0 = max(F8B_XMIN, int(math.floor(min(ax, bx) - r_walk - 1)))
    x1 = min(F8B_SEAM_X, int(math.ceil(max(ax, bx) + r_walk + 1)))
    z0 = max(F8B_ZMIN, int(math.floor(min(az, bz) - r_walk - 1)))
    z1 = min(F8B_ZMAX, int(math.ceil(max(az, bz) + r_walk + 1)))
    vx, vz = bx - ax, bz - az
    seg_len2 = vx * vx + vz * vz
    rr2 = r_road * r_road
    rw2 = r_walk * r_walk
    for x in range(x0, x1 + 1):
        px = x + 0.5
        for z in range(z0, z1 + 1):
            pz = z + 0.5
            if seg_len2 < 1e-6:
                d2 = (px - ax) ** 2 + (pz - az) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * vx + (pz - az) * vz) / seg_len2))
                d2 = (px - (ax + t * vx)) ** 2 + (pz - (az + t * vz)) ** 2
            if d2 <= rr2:
                road_cells.add((x, z))
                if rivoli_cells is not None:
                    rivoli_cells.add((x, z))
            elif d2 <= rw2:
                walk_cells.add((x, z))
                if rivoli_cells is not None:
                    rivoli_cells.add((x, z))


class Phase8BStGermainLouvreBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.rn_map: dict[int, int] = {
            x: int(round(interp_z(x, P8B_NORTH_BANK)))
            for x in range(F8B_XMIN - 5, F8B_XMAX + 6)
        }
        self.road_cells: set[tuple[int, int]] = set()
        self.walk_cells: set[tuple[int, int]] = set()
        self.rivoli_cells: set[tuple[int, int]] = set()
        self.place_louvre_cells: set[tuple[int, int]] = set()
        self.stg_zone_cells: set[tuple[int, int]] = set()
        self.building_footprint: set[tuple[int, int]] = set()
        self.ign_features: list[dict[str, Any]] = json.loads(
            (DATA_DIR / "ign_bdtopo_phase8_rive_droite.geojson").read_text(encoding="utf-8")
        ).get("features") or []
        self._precompute_zones()

    def _ign_cells(self, f_idx: int, clip_west_louvre: bool = True) -> set[tuple[int, int]]:
        feat = self.ign_features[f_idx]
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or []
        polys = [coords] if geom.get("type") == "Polygon" else (coords if geom.get("type") == "MultiPolygon" else [])
        cells: set[tuple[int, int]] = set()
        for poly in polys:
            if not poly or len(poly[0]) < 3:
                continue
            outer = [latlon_to_mc(c[1], c[0]) for c in poly[0] if len(c) >= 2]
            holes = [[latlon_to_mc(c[1], c[0]) for c in r if len(c) >= 2] for r in poly[1:] if len(r) >= 3]
            xs = [p[0] for p in outer]
            zs = [p[1] for p in outer]
            x0, x1 = max(F8B_XMIN, int(math.floor(min(xs)))), min(F8B_XMAX, int(math.ceil(max(xs))))
            z0, z1 = max(F8B_ZMIN, int(math.floor(min(zs)))), min(F8B_ZMAX, int(math.ceil(max(zs))))
            for x in range(x0, x1 + 1):
                for z in range(z0, z1 + 1):
                    if z >= self.rn_map[x] - 2:
                        continue
                    if clip_west_louvre and x < coligny_louvre_west_x(z) + 2.0 and z > -745:
                        continue
                    if not point_in_ring(x + 0.5, z + 0.5, outer):
                        continue
                    if any(point_in_ring(x + 0.5, z + 0.5, hole) for hole in holes):
                        continue
                    cells.add((x, z))
        return cells

    def _precompute_zones(self) -> None:
        osm = json.loads((DATA_DIR / "osm_phase8_rive_droite.json").read_text(encoding="utf-8"))
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}

        for el in osm["elements"]:
            if el.get("type") != "way":
                continue
            tags = el.get("tags") or {}
            if not tags.get("highway"):
                continue
            nm = tags.get("name", "")
            spec = STREET_SPECS_8B.get(nm)
            if spec is None:
                continue
            pts = [latlon_to_mc(*nodes[nid]) for nid in el.get("nodes", []) if nid in nodes]
            if len(pts) < 2:
                continue
            r_road, r_walk = spec
            target_riv = self.rivoli_cells if nm == "Rue de Rivoli" else None
            for a, b in zip(pts[:-1], pts[1:]):
                if max(a[0], b[0]) < F8B_XMIN - 20 or min(a[0], b[0]) > F8B_SEAM_X + 20:
                    continue
                if max(a[1], b[1]) < F8B_ZMIN - 20 or min(a[1], b[1]) > F8B_ZMAX + 20:
                    continue
                _rasterize_seg(a[0], a[1], b[0], b[1], r_road, r_walk, self.road_cells, self.walk_cells, target_riv)

        # Franja continua Quai du Louvre / François Mitterrand al Norte de P8B_NORTH_BANK
        for x in range(F8B_XMIN, F8B_SEAM_X + 1):
            rn = self.rn_map[x]
            for dz in range(1, 20):
                z = rn - dz
                if F8B_ZMIN <= z <= F8B_ZMAX:
                    if 5 <= dz <= 14:
                        self.road_cells.add((x, z))
                    else:
                        self.walk_cells.add((x, z))

        # Explanada rectangular Place du Louvre entre Coligny (-1296) y las fachadas (-1224), Z=-712..-548
        for x in range(-1295, -1221):
            for z in range(-712, -546):
                if x >= coligny_louvre_west_x(z) + 12.0 and z < self.rn_map[x] - 18:
                    self.place_louvre_cells.add((x, z))
                    self.walk_cells.add((x, z))

        self.walk_cells -= self.road_cells
        self.stg_zone_cells = self._ign_cells(STG_PORCH_IDX, False) | self._ign_cells(STG_NAVE_IDX, False) | self._ign_cells(STG_AISLES_IDX, False)

    def can_edit(self, x: int, z: int) -> bool:
        if not (F8B_XMIN <= x <= F8B_XMAX and F8B_ZMIN <= z <= F8B_ZMAX):
            return False
        if z >= self.rn_map[x]:
            return x <= -1261  # En [-1358..-1261] podemos completar orilla/río al Oeste de Fase 7B
        if x > F8B_SEAM_X:
            return (x, z) in self.stg_zone_cells
        # Proteger Palacio del Louvre al Oeste de Rue de l'Amiral-de-Coligny / Rue du Louvre (salvo Rue de Rivoli)
        if x < coligny_louvre_west_x(z) and (x, z) not in self.rivoli_cells:
            return False
        return True

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque invalido: {block}")
        if not (45 <= y <= 135) or not self.can_edit(x, z):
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
        if z >= self.rn_map.get(x, -410):
            if y <= Y_SEINE_BED:
                return "minecraft:gravel"
            if y <= Y_SEINE_WATER:
                return "minecraft:water"
            return "minecraft:air"
        if y <= Y_PARVIS_TOP:
            return "minecraft:cobblestone" if y == Y_PARVIS_TOP else "minecraft:stone"
        return "minecraft:air"

    def build_wave1_streets_place_du_louvre_and_quai(self) -> None:
        """Pavimenta Place du Louvre, Rue de Rivoli hasta Rue du Louvre, Amiral de Coligny y orilla del Sena Oeste (-1358..-1261)."""
        w = "Wave1_Calles_Place_du_Louvre_y_Rivoli"

        # 1. Continuidad de río y muro de muelle Oeste (`X=-1358..-1261`, sin tocar Fase 7B `>=-1260`)
        for x in range(F8B_XMIN, -1260):
            rn = self.rn_map[x]
            for y in range(53, Y_PARVIS_TOP + 1):
                self.set_block(w, x, y, rn, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
            self.set_block(w, x, 64, rn, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")
            for z in range(rn + 1, F8B_ZMAX + 1):
                for y in range(53, 64):
                    self.set_block(w, x, y, z, "minecraft:air")
                for y in range(Y_SEINE_BED + 1, Y_SEINE_WATER + 1):
                    self.set_block(w, x, y, z, "minecraft:water")
                self.set_block(w, x, Y_SEINE_BED, z, "minecraft:gravel")

        # 2. Calzadas y aceras OSM (Rue de Rivoli, Coligny, Rue du Louvre, Arbre Sec, Perrault)
        for x, z in self.road_cells:
            if z >= self.rn_map[x]:
                continue
            is_center = ((x, z) in self.rivoli_cells) and ((x + z) % 7 == 0)
            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_andesite" if is_center else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone"))

        for x, z in self.walk_cells:
            if z >= self.rn_map[x]:
                continue
            is_curb = any((x + dx, z + dz) in self.road_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if (x, z) in self.place_louvre_cells:
                # Place du Louvre: geométrico caliza-pórfido + 2 parterres simétricos de césped frente al Trío
                in_south_lawn = (-1276 <= x <= -1242 and -610 <= z <= -560)
                in_north_lawn = (-1276 <= x <= -1242 and -696 <= z <= -638)
                is_lawn_walk = abs(x + 1259) <= 2 or abs(z + 585) <= 2 or abs(z + 667) <= 2
                if (in_south_lawn or in_north_lawn) and not is_lawn_walk:
                    is_rim = x in (-1276, -1242) or z in (-610, -560, -696, -638)
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if is_rim else "minecraft:grass_block")
                    if not is_rim and (x * 7 + z * 11) % 19 == 0:
                        self.set_block(w, x, 64, z, ("minecraft:poppy", "minecraft:cornflower", "minecraft:dandelion")[(x + z) % 3])
                else:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:cut_sandstone" if ((x - (-1260)) % 8 == 0 or (z - (-620)) % 8 == 0 or is_curb) else "minecraft:smooth_sandstone")
            else:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:cut_sandstone" if is_curb else ("minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:end_stone_bricks"))

    def build_wave2_trio_place_du_louvre(self) -> None:
        """
        Modela el Trío monumental frente a la Place du Louvre:
          1. Église Saint-Germain-l'Auxerrois (`IGN 677` porche 5 arcos + `IGN 28/350` nave gótica + rosetón + aguja).
          2. Le Beffroi (`IGN 678` campanile neogótico central con reloj dorado, campanas y chapitel Y=124).
          3. Mairie du 1er Arrondissement (`IGN 682/681/331` fachada gemela neogótica con rosetón y patio).
        """
        w = "Wave2_Trio_Place_du_Louvre_Hero"

        # 1. ÉGLISE SAINT-GERMAIN-L'AUXERROIS
        porch = self._ign_cells(STG_PORCH_IDX, clip_west_louvre=False)
        nave = self._ign_cells(STG_NAVE_IDX, clip_west_louvre=False)
        aisles = self._ign_cells(STG_AISLES_IDX, clip_west_louvre=False) - nave - porch
        self.building_footprint |= porch | nave | aisles

        # 1A. Porche Flamboyant (5 tramos abovedados abiertos y transitables, Y=64..77)
        for x, z in porch:
            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_andesite" if (x + z) % 2 else "minecraft:smooth_sandstone")
            for ay in range(64, 75):
                self.set_block(w, x, ay, z, "minecraft:air")
            is_west = (x - 1, z) not in porch
            is_east = (x + 1, z) not in porch
            is_side = (x, z - 1) not in porch or (x, z + 1) not in porch
            # 5 arcos oeste (espaciado 6.5 en Z)
            arch_u = abs(((z - (-573.0)) % 7.0) - 3.5) / 3.5
            is_pier = ((z - (-573)) % 7 in (0, 6))
            if is_west:
                for y in range(64, 77):
                    if is_pier or y >= int(round(75 - 2.5 * (1.0 - arch_u * arch_u))):
                        self.set_block(w, x, y, z, "minecraft:chiseled_sandstone" if y in (70, 76) else "minecraft:smooth_sandstone")
            elif is_side and not is_east:
                for y in range(64, 77):
                    self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if (y >= 72 or z % 4 == 0) else "minecraft:stained_glass" if False else "minecraft:cut_sandstone")
            # Techo bóveda y balaustrada calada superior
            self.set_block(w, x, 75, z, "minecraft:smooth_sandstone")
            self.set_block(w, x, 76, z, "minecraft:deepslate_tiles")
            if is_west or is_side:
                self.set_block(w, x, 77, z, "minecraft:sandstone_wall")

        # 1B. Naves laterales / girola (`IGN 350`) + Nave central gótica (`IGN 28`)
        # Naves laterales bajas (Y=64..79) con lancetas y contrafuertes
        for x, z in aisles:
            is_edge = any((x + dx, z + dz) not in (aisles | nave | porch) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_andesite" if (x + z) % 2 else "minecraft:smooth_quartz")
            for ay in range(64, 78):
                self.set_block(w, x, ay, z, "minecraft:air")
            self.set_block(w, x, 79, z, "minecraft:deepslate_tiles")
            if is_edge:
                bay = ((x + z) % 5 in (1, 2, 3))
                for y in range(64, 79):
                    if (x, z) in porch or (-576 <= z <= -570 and x <= -1210 and y <= 69):
                        continue
                    is_buttress = ((x + z) % 5 == 0)
                    if is_buttress or y <= 67 or y >= 77:
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone" if y in (67, 78) else "minecraft:smooth_sandstone")
                    else:
                        self.set_block(w, x, y, z, ("minecraft:purple_stained_glass", "minecraft:blue_terracotta", "minecraft:light_blue_stained_glass")[(x + y) % 3] if bay else "minecraft:smooth_sandstone")

        # Nave central gótica + Fachada Rosetón Oeste + Cubierta a dos aguas + Aguja
        for x, z in nave:
            is_edge = any((x + dx, z + dz) not in nave for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            dz_mid = abs(z - (-581.0))
            roof_y = max(91, min(103, int(round(103 - dz_mid * 0.48))))
            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_quartz" if (x + z) % 2 else "minecraft:polished_andesite")
            for ay in range(64, 88):
                self.set_block(w, x, ay, z, "minecraft:air")
            self.set_block(w, x, roof_y, z, "minecraft:deepslate_tiles" if (x + z) % 3 else "minecraft:deepslate_bricks")
            if roof_y == 103:
                self.set_block(w, x, 104, z, "minecraft:oxidized_copper" if x % 3 == 0 else "minecraft:gold_block")

            # Muros laterales de nave con arbotantes / ventanales góticos altos + Puerta Oeste abierta desde Porche
            if is_edge:
                is_west_fac = (x <= -1209)
                for y in range(64, roof_y):
                    if is_west_fac and -577 <= z <= -569 and y <= 70:
                        self.set_block(w, x, y, z, "minecraft:air")  # Portal abierto del Porche a la Nave
                    elif is_west_fac and -578 <= z <= -568 and 77 <= y <= 87:
                        # Rosetón gótico Oeste Saint-Germain
                        dr = math.hypot(z - (-573.0), y - 82.0)
                        if dr <= 4.3:
                            self.set_block(w, x, y, z, "minecraft:gold_block" if dr <= 1.2 else ("minecraft:purple_stained_glass" if (z + y) % 2 else "minecraft:cyan_stained_glass"))
                        else:
                            self.set_block(w, x, y, z, "minecraft:chiseled_sandstone")
                    elif x % 6 == 0 or y <= 74 or y >= 89:
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if y % 5 else "minecraft:cut_sandstone")
                    else:
                        self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if 76 <= y <= 86 else "minecraft:smooth_sandstone")

        # Interior transitable: Altar Mayor al Este (`X=-1132, Z=-573`) y candelabros colgantes
        for ax in range(-1136, -1131):
            for az in range(-576, -570):
                self.set_block(w, ax, 64, az, "minecraft:smooth_quartz")
        self.set_block(w, -1133, 65, -573, "minecraft:gold_block")
        for cx in range(-1196, -1140, 14):
            for ly in range(79, 86):
                self.set_block(w, cx, ly, -573, "minecraft:sea_lantern" if ly == 79 else "minecraft:iron_bars")

        # Aguja / Flèche gótica central sobre el crucero (`X=-1172, Z=-573, Y=103..120`) + torre Sudeste (`X=-1160, Z=-558`)
        scx, scz = -1172, -573
        for y in range(103, 121):
            rad = max(0, int(round(3.5 - (y - 103) * 0.21)))
            for dx in range(-rad, rad + 1):
                for dz in range(-rad, rad + 1):
                    if max(abs(dx), abs(dz)) == rad:
                        blk = "minecraft:gold_block" if y >= 118 else ("minecraft:oxidized_copper" if y >= 109 else "minecraft:cut_sandstone")
                        self.set_block(w, scx + dx, y, scz + dz, blk)
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                if max(abs(dx), abs(dz)) == 3:
                    for y in range(79, 102):
                        self.set_block(w, -1160 + dx, y, -558 + dz, "minecraft:cut_sandstone" if (y < 97 or (dx + dz) % 2 == 0) else "minecraft:deepslate_tiles")

        # 2. LE BEFFROI NEOGÓTICO CENTRAL (`IGN 678`, `X=-1234..-1219, Z=-626..-608, Y=64..124`)
        bef_cells = self._ign_cells(BEFFROI_IDX, clip_west_louvre=False)
        self.building_footprint |= bef_cells
        bcx = sum(c[0] for c in bef_cells) / max(1, len(bef_cells))
        bcz = sum(c[1] for c in bef_cells) / max(1, len(bef_cells))
        for x, z in bef_cells:
            is_edge = any((x + dx, z + dz) not in bef_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_andesite")
            for ay in range(64, 71):
                self.set_block(w, x, ay, z, "minecraft:air")
            # Pasadizo peatonal abovedado en la base (`Y=64..69`)
            in_gate_ew = abs(z - bcz) <= 2.4
            in_gate_ns = abs(x - bcx) <= 2.4
            if is_edge:
                for y in range(64, 109):
                    if y <= 69 and (in_gate_ew or in_gate_ns):
                        self.set_block(w, x, y, z, "minecraft:air")
                    elif 93 <= y <= 98 and (abs(z - bcz) <= 2.2 or abs(x - bcx) <= 2.2):
                        # Esfera de reloj dorado parisiense en las 4 caras
                        is_center_dial = (abs(z - bcz) <= 0.9 or abs(x - bcx) <= 0.9) and (95 <= y <= 96)
                        self.set_block(w, x, y, z, "minecraft:sea_lantern" if is_center_dial else ("minecraft:gold_block" if y in (93, 98) else "minecraft:blue_terracotta"))
                    elif 100 <= y <= 106 and (abs(z - bcz) <= 2.5 or abs(x - bcx) <= 2.5):
                        self.set_block(w, x, y, z, "minecraft:iron_bars" if (x + z) % 2 else "minecraft:air")
                    elif y in (71, 80, 91, 99, 108):
                        self.set_block(w, x, y, z, "minecraft:chiseled_sandstone")
                    else:
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if (x + z + y) % 3 else "minecraft:cut_sandstone")
            # Campana dorada colgante en el campanario (Y=101..104)
            if abs(x - bcx) <= 1.2 and abs(z - bcz) <= 1.2:
                for y in range(101, 105):
                    self.set_block(w, x, y, z, "minecraft:gold_block")

        # Chapitel neogótico afilado del Beffroi (`Y=109..124`) + 4 pináculos de esquina
        ibcx, ibcz = int(round(bcx)), int(round(bcz))
        for y in range(109, 125):
            rad = max(0, int(round(6.0 * (1.0 - (y - 109) / 15.0))))
            for dx in range(-rad, rad + 1):
                for dz in range(-rad, rad + 1):
                    if max(abs(dx), abs(dz)) == rad:
                        self.set_block(w, ibcx + dx, y, ibcz + dz, "minecraft:gold_block" if y >= 122 else ("minecraft:oxidized_copper" if y % 4 == 0 else "minecraft:deepslate_tiles"))

        # 3. MAIRIE DU 1ER ARRONDISSEMENT (Fachada gemela a Saint-Germain + patio interior, IGN 682/681/331)
        mairie_cells = (self._ign_cells(MAIRIE_MAIN_IDX, False) | self._ign_cells(MAIRIE_ANNEX_IDX, False)) - bef_cells
        apron_cells = self._ign_cells(MAIRIE_APRON_IDX, False)
        self.building_footprint |= mairie_cells
        mcx_west = min(c[0] for c in mairie_cells) if mairie_cells else -1224
        mcz_mid = -667.0
        for x, z in apron_cells:
            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
            self.set_block(w, x, 64, z, "minecraft:cut_sandstone" if x <= mcx_west + 2 else "minecraft:air")

        for x, z in mairie_cells:
            d = 0 if any((x + dx, z + dz) not in mairie_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))) else (
                1 if any((x + dx, z + dz) not in mairie_cells for dx in (-2, 2) for dz in (-2, 2)) else 3
            )
            eave_y = 89
            roof_y = min(98, eave_y + min(d, 5) * 2)
            # Cubierta pizarra + frontón gemelo mirando al Oeste sobre mcz_mid
            is_gable_wing = (x <= mcx_west + 12 and abs(z - mcz_mid) <= 9.0)
            if is_gable_wing:
                roof_y = max(roof_y, int(round(99 - abs(z - mcz_mid) * 0.9)))
            self.set_block(w, x, roof_y, z, "minecraft:deepslate_tiles" if (x + z) % 2 else "minecraft:deepslate_bricks")
            if d != 0:
                continue
            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
            is_west_twin = (x <= mcx_west + 3)
            bay = ((z if is_west_twin else x) % 4 in (1, 2))
            for y in range(64, roof_y + 1):
                ry = y - 64
                if is_west_twin and abs(z - mcz_mid) <= 3.0 and y <= 69:
                    self.set_block(w, x, y, z, "minecraft:air")  # Pórtico central abierto
                elif is_west_twin and abs(z - mcz_mid) <= 5.0 and 77 <= y <= 86:
                    # Rosetón neorrenacentista gemelo de la Mairie du 1er
                    dr = math.hypot(z - mcz_mid, y - 81.5)
                    if dr <= 4.0:
                        self.set_block(w, x, y, z, "minecraft:gold_block" if dr <= 1.1 else ("minecraft:light_blue_stained_glass" if (z + y) % 2 else "minecraft:cyan_stained_glass"))
                    else:
                        self.set_block(w, x, y, z, "minecraft:chiseled_sandstone")
                elif y == eave_y or ry in (6, 13, 20):
                    self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                elif ry <= 5:
                    # Arcos de planta baja + ventanas gemelas
                    self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if (bay and 1 <= ry <= 4) else "minecraft:cut_sandstone")
                elif y > eave_y:
                    self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if is_gable_wing else "minecraft:deepslate_tiles")
                else:
                    fy = (ry - 7) % 6
                    self.set_block(w, x, y, z, "minecraft:cyan_stained_glass" if (bay and 1 <= fy <= 4) else "minecraft:smooth_sandstone")

    def build_wave3_ign_arcades_and_trees(self) -> dict[str, Any]:
        """Extruye bloques urbanos IGN al Este de Rue de l'Amiral-de-Coligny / Rue du Louvre, Arcades Rivoli y arbolado."""
        w = "Wave3_Manzanas_IGN_Arcades_Rivoli_y_Arboles"
        bldg_count = 0

        for f_idx, feat in enumerate(self.ign_features):
            if f_idx in HERO_SKIP_IDXS:
                continue
            props = feat.get("properties") or {}
            h_raw = float(props.get("hauteur") or 0.0)
            if 0.1 < h_raw < 4.5:
                continue
            cells = self._ign_cells(f_idx, clip_west_louvre=True)
            cells = {(x, z) for (x, z) in cells if x <= F8B_SEAM_X and (x, z) not in self.road_cells and (x, z) not in self.place_louvre_cells}
            if len(cells) < 28:
                continue

            # Descartar polígonos pertenecientes al Palacio del Louvre (centroide al Oeste de Coligny)
            cx_avg = sum(c[0] for c in cells) / len(cells)
            cz_avg = sum(c[1] for c in cells) / len(cells)
            if cx_avg < coligny_louvre_west_x(cz_avg) + 8.0 and cz_avg > -780:
                continue

            bldg_count += 1
            self.building_footprint |= cells

            h_m = h_raw if h_raw >= 6.0 else 19.5
            eave_y = min(98, max(78, int(round(64 + h_m * 1.40))))
            ridge_y = min(108, eave_y + 7)
            wall_blk = ("minecraft:smooth_sandstone", "minecraft:end_stone_bricks", "minecraft:cut_sandstone")[f_idx % 3]
            roof_blk = ("minecraft:deepslate_tiles", "minecraft:gray_terracotta", "minecraft:deepslate_brick_slab")[f_idx % 3]

            north_rivoli = any((cx, cz + dz) in self.rivoli_cells for (cx, cz) in cells for dz in (1, 2, 3)) and min(c[1] for c in cells) < -782

            for x, z in cells:
                d = 5
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    if (x + dx, z + dz) not in cells:
                        d = 0
                        break
                if d > 0 and any((x + dx, z + dz) not in cells for dx in (-2, 2) for dz in (-2, 2)):
                    d = 1
                self.set_block(w, x, min(ridge_y, eave_y + min(d, 5)), z, roof_blk)

                in_arcade_band = north_rivoli and any((x, z + dz) in self.rivoli_cells for dz in range(1, 6))
                if in_arcade_band and d != 0:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                    for ay in range(64, 69):
                        self.set_block(w, x, ay, z, "minecraft:air")
                    self.set_block(w, x, 69, z, "minecraft:sea_lantern" if (x % 8 == 0 and (x, z + 3) in self.rivoli_cells) else "minecraft:smooth_sandstone")
                    continue

                if d != 0:
                    continue

                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                is_ns = (x, z + 1) not in cells or (x, z - 1) not in cells
                coord_h = x if is_ns else z
                win_col = (coord_h % 4 in (1, 2))
                for y in range(64, eave_y + 1):
                    ry = y - 64
                    if in_arcade_band and ry <= 4:
                        if (coord_h % 4 == 0) or (ry == 4):
                            self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                        else:
                            self.set_block(w, x, y, z, "minecraft:air")
                    elif y == eave_y or ry in (6, 12, 24):
                        self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                    elif ry <= 5:
                        self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if (win_col and 1 <= ry <= 4) else "minecraft:cut_sandstone")
                    else:
                        fy = (ry - 7) % 6
                        self.set_block(w, x, y, z, "minecraft:cyan_stained_glass" if (win_col and 1 <= fy <= 4) else wall_blk)

        # Pavimentar huecos residuales al Este de Coligny / Louvre (sin pisar el futuro Louvre)
        top_occupied = {(k[0], k[2]) for k in self.voxels if k[1] == Y_PARVIS_TOP}
        for x in range(F8B_XMIN, F8B_SEAM_X + 1):
            rn = self.rn_map[x]
            for z in range(F8B_ZMIN, rn):
                if not self.can_edit(x, z):
                    continue
                if (x, z) not in top_occupied and (x, z) not in self.building_footprint:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if (x + z) % 2 else "minecraft:end_stone_bricks")

        # Árboles y Farolas Paris Open Data
        trees_data = json.loads((DATA_DIR / "paris_trees_phase8.json").read_text(encoding="utf-8")).get("results") or []
        lights_data = json.loads((DATA_DIR / "paris_lights_phase8.json").read_text(encoding="utf-8")).get("results") or []

        placed_trees: list[tuple[int, int]] = []
        for rec in trees_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            tx, tz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not self.can_edit(tx, tz) or tx > F8B_SEAM_X - 2 or tz >= self.rn_map.get(tx, -410) - 2:
                continue
            if (tx, tz) in self.building_footprint or (tx, tz) in self.road_cells:
                continue
            if any(math.hypot(tx - ox, tz - oz) < 12.0 for ox, oz in placed_trees):
                continue
            placed_trees.append((tx, tz))
            self.set_block(w, tx, Y_PARVIS_TOP, tz, "minecraft:grass_block")
            for y in range(64, 70):
                self.set_block(w, tx, y, tz, "minecraft:oak_log")
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    for dy in range(0, 3):
                        if dx * dx + dz * dz + dy * dy <= 5 and not (dx == 0 and dz == 0 and dy == 0):
                            self.set_block(w, tx + dx, 70 + dy, tz + dz, "minecraft:birch_leaves")

        placed_lights: list[tuple[int, int]] = []
        for rec in lights_data:
            gp = rec.get("geo_point_2d")
            if not gp:
                continue
            lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
            if not self.can_edit(lx, lz) or lx > F8B_SEAM_X - 2 or lz >= self.rn_map.get(lx, -410) - 2:
                continue
            if (lx, lz) in self.building_footprint or (lx, lz) in self.road_cells:
                continue
            if any(math.hypot(lx - ox, lz - oz) < 18.0 for ox, oz in placed_lights):
                continue
            placed_lights.append((lx, lz))
            self.set_block(w, lx, 64, lz, "minecraft:deepslate_brick_wall")
            self.set_block(w, lx, 65, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 66, lz, "minecraft:iron_bars")
            self.set_block(w, lx, 67, lz, "minecraft:sea_lantern")
            self.set_block(w, lx, 68, lz, "minecraft:deepslate_brick_wall")

        return {"buildings": bldg_count, "trees": len(placed_trees), "lights": len(placed_lights), "total_voxels": len(self.voxels)}

    def build_all(self) -> dict[str, Any]:
        self.build_wave1_streets_place_du_louvre_and_quai()
        self.build_wave2_trio_place_du_louvre()
        return self.build_wave3_ign_arcades_and_trees()

    def _is_walkable_at(self, x: int, feet_y: int, z: int) -> bool:
        if self.get_block(x, feet_y - 1, z) in NON_SOLID:
            return False
        if self.get_block(x, feet_y, z) != "minecraft:air" or self.get_block(x, feet_y + 1, z) != "minecraft:air":
            return False
        return True

    def verify_bfs_3d(self) -> tuple[bool, dict[str, Any]]:
        """BFS 3D peatonal desde empalme Fase 8A (`-1129, 64, -768`) por Place du Louvre, Saint-Germain, Beffroi, Mairie y cruce Louvre-Rivoli."""
        start = next(
            ((F8B_SEAM_X, 64, sz) for sz in range(-776, -756) if self._is_walkable_at(F8B_SEAM_X, 64, sz)),
            (F8B_SEAM_X, 64, -766),
        )
        raw_targets = {
            "Quai_du_Louvre_Oeste": (-1265, 64, -445),
            "Rue_de_l_Arbre_Sec": (-1134, 64, -785),
            "Place_du_Louvre_Centro": (-1260, 64, -622),
            "St_Germain_Porche_Interior": (-1182, 64, -573),
            "Le_Beffroi_Base": (-1226, 64, -617),
            "Mairie_1er_Fachada": (-1226, 64, -667),
            "Rue_Amiral_de_Coligny": (-1302, 64, -620),
            "Cruce_Rivoli_Rue_du_Louvre": (-1322, 64, -782),
        }

        targets: dict[str, tuple[int, int, int]] = {}
        for nm, (tx, ty_g, tz) in raw_targets.items():
            chosen = None
            for r in range(0, 6):
                for dx in range(-r, r + 1):
                    for dz in range(-r, r + 1):
                        if self._is_walkable_at(tx + dx, ty_g, tz + dz):
                            chosen = (tx + dx, ty_g, tz + dz)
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
                if not (F8B_XMIN <= nx <= F8B_XMAX and F8B_ZMIN <= nz <= F8B_ZMAX):
                    continue
                for ny in (y, y - 1, y + 1):
                    if not (62 <= ny <= 67):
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

        pw = F8B_XMAX - F8B_XMIN + 1
        ph = F8B_ZMAX - F8B_ZMIN + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (32, 42, 34)
        for x in range(F8B_XMIN, F8B_XMAX + 1):
            rn = self.rn_map[x]
            for z in range(rn, F8B_ZMAX + 1):
                top[z - F8B_ZMIN, x - F8B_XMIN] = (36, 98, 166)
        top_ys: dict[tuple[int, int], tuple[int, str]] = {}
        for (x, y, z), blk in self.voxels.items():
            if blk == "minecraft:air":
                continue
            prev = top_ys.get((x, z))
            if prev is None or y > prev[0]:
                top_ys[(x, z)] = (y, blk)
        for (x, z), (y, blk) in top_ys.items():
            shade = min(1.22, 0.72 + max(0, y - 58) * 0.006)
            c = BLOCK_RGB.get(blk, (185, 185, 185))
            top[z - F8B_ZMIN, x - F8B_XMIN] = tuple(min(255, int(v * shade)) for v in c)

        sc = 2.2
        top_im = Image.fromarray(top).resize((int(pw * sc), int(ph * sc)), Image.Resampling.NEAREST)
        img.paste(top_im, (40, 96))
        draw.rectangle([38, 94, 40 + top_im.width + 2, 96 + top_im.height + 2], outline=(102, 224, 255), width=2)
        for nm, info in bfs["targets"].items():
            tx, _, tz = info["pos"]
            cx_d = int(40 + (tx - F8B_XMIN) * sc)
            cy_d = int(96 + (tz - F8B_ZMIN) * sc)
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 7, cy_d - 7), nm, fill=(245, 250, 255), font=f_sm)

        # Alzado Oeste del Trío Place du Louvre (Z=-715..-545, Y=60..126, mirando desde Place du Louvre hacia +X)
        rz0, rz1, ry0, ry1 = -715, -545, 60, 126
        trio_arr = np.zeros((ry1 - ry0 + 1, rz1 - rz0 + 1, 3), dtype=np.uint8)
        trio_arr[:, :] = (18, 26, 38)
        for z in range(rz0, rz1 + 1):
            for y in range(ry0, ry1 + 1):
                for x in range(-1240, -1105):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        trio_arr[ry1 - y, z - rz0] = BLOCK_RGB.get(blk, (215, 200, 165))
                        break
        trio_im = Image.fromarray(trio_arr).resize(((rz1 - rz0 + 1) * 6, (ry1 - ry0 + 1) * 7), Image.Resampling.NEAREST)
        rx = 40 + top_im.width + 30
        img.paste(trio_im, (rx, 140))
        draw.rectangle([rx - 2, 138, rx + trio_im.width + 2, 140 + trio_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((rx, 114), "Alzado Oeste Trío Place du Louvre: Mairie du 1er (N) | Le Beffroi | St-Germain-l'Auxerrois (S)", fill=(245, 210, 120), font=f_sm)

        draw.text((40, 18), "PARIS MONUMENTAL (1.5:1) — FASE 8B: PLACE DU LOUVRE, ST-GERMAIN-L'AUXERROIS, LE BEFFROI, MAIRIE 1ER & RIVOLI", fill=(248, 232, 182), font=f_hdr)
        draw.text((40, 48), f"Edificios IGN: {counts['buildings']} (+Trío Place du Louvre) | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}", fill=(135, 220, 250), font=f_sub)
        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase8BStGermainLouvreBuilder, batch_size: int = 16384, wave_delay: float = 0.15) -> int:
    mc_bridge.request_json("/mcp/health")
    total_sent = 0
    strip_w = 80
    for sx0 in range(F8B_XMIN, F8B_XMAX + 1, strip_w):
        sx1 = min(F8B_XMAX, sx0 + strip_w - 1)
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} {F8B_ZMIN} {sx1} {F8B_ZMAX}"})
        time.sleep(0.55)
        for wname in (
            "Wave1_Calles_Place_du_Louvre_y_Rivoli",
            "Wave2_Trio_Place_du_Louvre_Hero",
            "Wave3_Manzanas_IGN_Arcades_Rivoli_y_Arboles",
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
        raise RuntimeError(f"Fallo /mcp/save al final de Fase 8B: {save_res}")
    print(f"=== FASE 8B COMPLETADA EN VIVO: {total_sent:,} bloques + /mcp/save FLUSH OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 8B: Place du Louvre, Saint-Germain-l'Auxerrois, Beffroi y Mairie 1er.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true")
    grp.add_argument("--live", action="store_true")
    args = parser.parse_args()

    builder = Phase8BStGermainLouvreBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)
    print("=" * 80)
    print(f"FASE 8B OFFLINE VALIDADA | Edificios IGN: {counts['buildings']} | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:30s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)
    if not all_ok:
        raise RuntimeError("Fallo BFS 3D en Fase 8B.")
    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
