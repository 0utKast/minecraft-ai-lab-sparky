#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 8A: Orilla Derecha Pont Neuf–Châtelet,
La Samaritaine (Magasin 1 triangular + Magasin 2 Art Déco + fachada ondulada Rivoli),
Rue des Bourdonnais (curva real en S OSM), Quai de la Mégisserie / Louvre y Arcades de Rivoli.

Empalmes y protecciones:
  - Este: empalma exacto en `X = -640` con Fase 5 (Châtelet / Rue de Rivoli).
  - Sur: respeta `z < bank_north(x)` (no altera el Sena ni el Pont Neuf de Fases 5–7B).
  - Oeste: `F8A_XMIN = -1128` sobre `Rue de l'Arbre Sec`, conservando 100% de La Samaritaine
    y excluyendo `IGN[28, 350, 677]` (`Saint-Germain-l'Auxerrois`), modelado íntegro en Fase 8B.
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
from build_phase7c_cite_east import BLOCK_RGB as _P7C_RGB, VALID_BLOCKS as _P7C_VALID  # noqa: E402
from paris_coords import Y_PARVIS_TOP, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VALID_BLOCKS = _P7C_VALID | {"minecraft:blue_terracotta", "minecraft:white_stained_glass"}
BLOCK_RGB = {
    **_P7C_RGB,
    "minecraft:blue_terracotta": (74, 59, 91),
    "minecraft:white_stained_glass": (236, 244, 248),
}
PREVIEW_PATH = PARIS_DIR / "phase8a_samaritaine_preview.png"

F8A_XMIN, F8A_XMAX = -1128, -641
F8A_ZMIN, F8A_ZMAX = -860, -450

# Continuidad exacta de orilla Norte Rive Droite entre Fase 7B (-1265..-720) y Fase 5 (-720..-635)
P8A_NORTH_BANK = [
    (-1135.0, -438.0),
    (-1105.0, -445.0),
    (-1066.0, -455.0),
    (-984.0, -462.0),
    (-850.0, -460.0),
    (-720.0, -459.0),
    (-635.0, -459.0),
]

# Índices IGN especiales (La Samaritaine construida a medida + Iglesia excluida para Fase 8B)
SAM_M1_IDX = 322
SAM_M2_IDX = 667
SAM_TOWER_IDX = 676
SAM_RIVOLI_IDX = 9
ST_GERMAIN_IDXS = {28, 350, 677}
HERO_SKIP_IDXS = {SAM_M1_IDX, SAM_M2_IDX, SAM_TOWER_IDX, SAM_RIVOLI_IDX} | ST_GERMAIN_IDXS

# Anchuras realistas de viario OSM en bloques (half_road, half_total_inc_acera)
STREET_SPECS: dict[str, tuple[float, float]] = {
    "Rue de Rivoli": (8.5, 13.0),
    "Quai de la Mégisserie": (7.5, 11.5),
    "Quai du Louvre": (7.5, 11.5),
    "Rue du Pont Neuf": (5.2, 8.2),
    "Rue de la Monnaie": (4.4, 7.0),
    "Rue de l'Arbre Sec": (4.2, 6.8),
    "Rue des Bourdonnais": (3.6, 5.8),
    "Rue Saint-Germain l'Auxerrois": (3.4, 5.5),
    "Rue Bertin Poirée": (3.0, 4.8),
    "Rue Jean Lantier": (3.0, 4.8),
    "Rue Boucher": (3.0, 4.8),
    "Rue Baillet": (3.0, 4.8),
    "Rue des Deux Boules": (3.0, 4.8),
    "Rue des Lavandières Sainte-Opportune": (3.2, 5.0),
    "Rue des Orfèvres": (2.8, 4.5),
    "Rue du Roule": (4.2, 6.8),
    "Place de l'École": (5.5, 8.5),
    "Rue des Déchargeurs": (3.2, 5.0),
}


def _rasterize_segment(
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
    x0 = max(F8A_XMIN, int(math.floor(min(ax, bx) - r_walk - 1)))
    x1 = min(F8A_XMAX, int(math.ceil(max(ax, bx) + r_walk + 1)))
    z0 = max(F8A_ZMIN, int(math.floor(min(az, bz) - r_walk - 1)))
    z1 = min(F8A_ZMAX, int(math.ceil(max(az, bz) + r_walk + 1)))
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


class Phase8ASamaritaineBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.rn_map: dict[int, int] = {
            x: int(round(interp_z(x, P8A_NORTH_BANK)))
            for x in range(F8A_XMIN - 5, F8A_XMAX + 6)
        }
        self.road_cells: set[tuple[int, int]] = set()
        self.walk_cells: set[tuple[int, int]] = set()
        self.rivoli_cells: set[tuple[int, int]] = set()
        self.bourdonnais_cells: set[tuple[int, int]] = set()
        self.hero_cells: set[tuple[int, int]] = set()
        self.building_footprint: set[tuple[int, int]] = set()
        self.ign_features: list[dict[str, Any]] = json.loads(
            (DATA_DIR / "ign_bdtopo_phase8_rive_droite.geojson").read_text(encoding="utf-8")
        ).get("features") or []
        self._precompute_streets()

    def _precompute_streets(self) -> None:
        osm = json.loads((DATA_DIR / "osm_phase8_rive_droite.json").read_text(encoding="utf-8"))
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}

        for el in osm["elements"]:
            if el.get("type") != "way":
                continue
            tags = el.get("tags") or {}
            if not tags.get("highway"):
                continue
            nm = tags.get("name", "")
            spec = STREET_SPECS.get(nm)
            if spec is None:
                continue
            pts = [latlon_to_mc(*nodes[nid]) for nid in el.get("nodes", []) if nid in nodes]
            if len(pts) < 2:
                continue
            r_road, r_walk = spec
            target_riv = self.rivoli_cells if nm == "Rue de Rivoli" else None
            for a, b in zip(pts[:-1], pts[1:]):
                if max(a[0], b[0]) < F8A_XMIN - 20 or min(a[0], b[0]) > F8A_XMAX + 20:
                    continue
                if max(a[1], b[1]) < F8A_ZMIN - 20 or min(a[1], b[1]) > F8A_ZMAX + 20:
                    continue
                _rasterize_segment(a[0], a[1], b[0], b[1], r_road, r_walk, self.road_cells, self.walk_cells, target_riv)
                if nm == "Rue des Bourdonnais":
                    _rasterize_segment(a[0], a[1], b[0], b[1], r_road, r_walk, self.bourdonnais_cells, self.bourdonnais_cells)

        # Franja continua Quai de la Mégisserie / Quai du Louvre inmediatamente al Norte del Sena
        for x in range(F8A_XMIN, F8A_XMAX + 1):
            rn = self.rn_map[x]
            for dz in range(1, 19):
                z = rn - dz
                if F8A_ZMIN <= z <= F8A_ZMAX:
                    if 5 <= dz <= 14:
                        self.road_cells.add((x, z))
                    else:
                        self.walk_cells.add((x, z))

        # Esplanada triangular Place des Trois-Maries (X=-990..-956, Z=-602..-486) frente a la proa sur Samaritaine
        for z in range(-602, -482):
            t = max(0.0, min(1.0, (z - (-602)) / 120.0))
            cx = -975.0 + (-984.0 - (-975.0)) * t
            hw = 17.5 * (1.0 - 0.35 * t)
            for x in range(int(cx - hw), int(cx + hw) + 1):
                if F8A_XMIN <= x <= F8A_XMAX and z < self.rn_map[x]:
                    self.walk_cells.add((x, z))

        self.walk_cells -= self.road_cells

    def _ign_cells(self, f_idx: int, clip_streets: bool = True) -> set[tuple[int, int]]:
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
            x0, x1 = max(F8A_XMIN, int(math.floor(min(xs)))), min(F8A_XMAX, int(math.ceil(max(xs))))
            z0, z1 = max(F8A_ZMIN, int(math.floor(min(zs)))), min(F8A_ZMAX, int(math.ceil(max(zs))))
            for x in range(x0, x1 + 1):
                for z in range(z0, z1 + 1):
                    if z >= self.rn_map[x] - 2:
                        continue
                    if clip_streets and ((x, z) in self.road_cells or (x, z) in self.bourdonnais_cells):
                        continue
                    if not point_in_ring(x + 0.5, z + 0.5, outer):
                        continue
                    if any(point_in_ring(x + 0.5, z + 0.5, hole) for hole in holes):
                        continue
                    cells.add((x, z))
        return cells

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque invalido: {block}")
        if not (F8A_XMIN <= x <= F8A_XMAX and F8A_ZMIN <= z <= F8A_ZMAX and 45 <= y <= 130):
            return
        if z >= self.rn_map.get(x, -459):
            return  # Jamás pisar cauce del Sena ni muro de muelle ya construido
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
        if z >= self.rn_map.get(x, -459):
            return "minecraft:smooth_sandstone" if y <= 64 else "minecraft:air"
        if y <= Y_PARVIS_TOP:
            return "minecraft:cobblestone" if y == Y_PARVIS_TOP else "minecraft:stone"
        return "minecraft:air"

    def build_wave1_streets_rivoli_and_quais(self) -> None:
        """Pavimenta calles OSM (incl. curva en S Rue des Bourdonnais), Rue de Rivoli y Quai de la Mégisserie."""
        w = "Wave1_Calles_Curvas_Rivoli_y_Quais"
        for x, z in self.road_cells:
            if z >= self.rn_map[x]:
                continue
            is_center = ((x, z) in self.rivoli_cells) and ((x + z) % 7 == 0)
            blk = "minecraft:polished_andesite" if is_center else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")
            self.set_block(w, x, Y_PARVIS_TOP, z, blk)

        for x, z in self.walk_cells:
            if z >= self.rn_map[x]:
                continue
            is_curb = any((x + dx, z + dz) in self.road_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:cut_sandstone" if is_curb else ("minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:end_stone_bricks"))

        # Jardineras florales / quioscos botánicos clásicos del Quai de la Mégisserie
        for x in range(-940, -650, 26):
            z_prom = self.rn_map[x] - 2
            if (x, z_prom) in self.walk_cells:
                self.set_block(w, x, Y_PARVIS_TOP, z_prom, "minecraft:grass_block")
                self.set_block(w, x, 64, z_prom, ("minecraft:poppy", "minecraft:dandelion", "minecraft:cornflower")[(x // 26) % 3])

    def build_wave2_la_samaritaine(self) -> None:
        """
        Modela los edificios icónicos de La Samaritaine:
          1. Magasin 1 Triangular (`IGN 322`) entre Rue du Pont-Neuf & Rue de la Monnaie con rotonda y cúpula Art Nouveau.
          2. Magasin 2 Henri Sauvage (`IGN 667` + torre `IGN 676`) frente a Quai du Louvre y Rue de la Monnaie.
          3. Ala Norte Rivoli (`IGN 9`) con la famosa fachada acristalada ondulante hacia Rue de Rivoli.
        """
        w = "Wave2_La_Samaritaine_Hero"

        # 1. MAGASIN 1 TRIANGULAR (IGN 322, proa redondeada al Sur frente a Place des Trois-Maries)
        m1_cells = self._ign_cells(SAM_M1_IDX, clip_streets=False)
        self.hero_cells |= m1_cells
        self.building_footprint |= m1_cells
        prow_cx, prow_cz = -975.0, -603.0
        for x, z in m1_cells:
            d_edge = 0 if any((x + dx, z + dz) not in m1_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))) else (
                1 if any((x + dx, z + dz) not in m1_cells for dx in (-2, 2) for dz in (-2, 2)) else 3
            )
            r_prow = math.hypot(x - prow_cx, z - prow_cz)
            eave_y = 95
            # Tambor octogonal/circular (Y=96..102) + Cúpula Art Nouveau cobre/vidrio apoyada sobre la proa
            if r_prow <= 12.5:
                if r_prow >= 9.0:
                    for dy in range(1, 8):
                        self.set_block(w, x, eave_y + dy, z, "minecraft:gold_block" if dy == 7 else ("minecraft:smooth_quartz" if (x + z) % 3 == 0 else "minecraft:cyan_stained_glass"))
                dome_h = int(round(7 + 8.5 * math.sqrt(max(0.0, 1.0 - (r_prow / 12.5) ** 2))))
                self.set_block(w, x, eave_y + dome_h, z, "minecraft:gold_block" if r_prow <= 2.2 else ("minecraft:light_blue_stained_glass" if int(r_prow) % 2 == 0 else "minecraft:oxidized_copper"))
                if r_prow <= 1.2:
                    for fl in range(1, 5):
                        self.set_block(w, x, eave_y + dome_h + fl, z, "minecraft:gold_block")
            else:
                self.set_block(w, x, min(101, eave_y + min(d_edge, 4)), z, "minecraft:oxidized_copper" if d_edge == 1 else "minecraft:deepslate_tiles")

            if d_edge != 0:
                continue
            self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_quartz")
            # Apertura peatonal amplia en la proa Sur (-981..-969, Z=-606..-597) para entrar a la rotonda
            is_south_door = (-980 <= x <= -970 and z >= -608)
            bay = (x + z) % 5
            for y in range(64, eave_y + 1):
                ry = y - 64
                if is_south_door and ry <= 5:
                    self.set_block(w, x, y, z, "minecraft:air")
                elif ry in (5, 11, 17, 23, 29, 31):
                    # Franjas esmaltadas azul cobalto y dorado Art Nouveau "SAMARITAINE"
                    self.set_block(w, x, y, z, "minecraft:gold_block" if (ry == 11 and bay in (1, 2, 3)) else ("minecraft:blue_terracotta" if ry in (5, 11, 29) else "minecraft:smooth_quartz"))
                elif bay == 0:
                    self.set_block(w, x, y, z, "minecraft:smooth_quartz" if ry <= 24 else "minecraft:oxidized_copper")
                else:
                    self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if ry <= 10 else "minecraft:cyan_stained_glass")

        # Marquise acristalada Art Nouveau alrededor de Magasin 1 en Y=69 + hall interior habitable
        for x, z in m1_cells:
            if -984 <= x <= -966 and -618 <= z <= -601:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_quartz")
                for ay in (64, 65, 66):
                    self.set_block(w, x, ay, z, "minecraft:air")
            if any((x + dx, z + dz) not in m1_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ox, oz = x + dx, z + dz
                    if (ox, oz) not in m1_cells and oz < self.rn_map.get(ox, -459):
                        self.set_block(w, ox, 69, oz, "minecraft:oxidized_copper" if (ox + oz) % 3 == 0 else "minecraft:light_blue_stained_glass")
                        self.set_block(w, ox, 70, oz, "minecraft:air")

        # 2. MAGASIN 2 ART DÉCO (IGN 667 + Torre IGN 676 + Ala Rivoli IGN 9)
        m2_cells = self._ign_cells(SAM_M2_IDX, clip_streets=False)
        tw_cells = self._ign_cells(SAM_TOWER_IDX, clip_streets=False)
        riv_cells = self._ign_cells(SAM_RIVOLI_IDX, clip_streets=False)
        # Limpiar las aceras de Rue de la Monnaie / Rue de l'Arbre Sec si solapan 1 bloque
        m2_cells -= self.road_cells
        riv_cells -= self.road_cells
        self.hero_cells |= m2_cells | tw_cells | riv_cells
        self.building_footprint |= m2_cells | tw_cells | riv_cells

        for cells_grp, eave_base, is_wavy_rivoli in ((m2_cells, 96, False), (riv_cells, 99, True)):
            for x, z in cells_grp:
                d_edge = 0 if any((x + dx, z + dz) not in cells_grp for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))) else (
                    1 if any((x + dx, z + dz) not in cells_grp for dx in (-2, 2) for dz in (-2, 2)) else 3
                )
                in_atrium = (not is_wavy_rivoli) and (-1068 <= x <= -1036 and -630 <= z <= -588)
                roof_y = min(103, eave_base + min(d_edge, 4))
                self.set_block(w, x, roof_y, z, "minecraft:light_blue_stained_glass" if in_atrium else ("minecraft:oxidized_copper" if (x, z) in tw_cells else "minecraft:deepslate_tiles"))
                if d_edge != 0:
                    continue
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_quartz")
                is_quai_entrance = (-1046 <= x <= -1034 and z >= -516)
                is_ns = (x, z + 1) not in cells_grp or (x, z - 1) not in cells_grp
                coord_h = x if is_ns else z
                bay = coord_h % 5
                for y in range(64, eave_base + 1):
                    ry = y - 64
                    if is_quai_entrance and ry <= 5:
                        self.set_block(w, x, y, z, "minecraft:air")
                    elif is_wavy_rivoli and is_ns and z <= -735:
                        # Fachada acristalada ondulada hacia Rue de Rivoli (SANAA)
                        wave_col = ((x + (y // 3)) % 4 == 0)
                        self.set_block(w, x, y, z, "minecraft:white_stained_glass" if wave_col else "minecraft:light_blue_stained_glass")
                    elif ry in (5, 11, 18, 25, 31):
                        self.set_block(w, x, y, z, "minecraft:gold_block" if (ry == 11 and bay in (1, 2)) else ("minecraft:blue_terracotta" if ry in (5, 25) else "minecraft:smooth_quartz"))
                    elif bay == 0:
                        self.set_block(w, x, y, z, "minecraft:smooth_quartz")
                    else:
                        self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if ry <= 11 else "minecraft:cyan_stained_glass")

        # Hall de entrada Quai du Louvre Magasin 2 + linterna cenital IGN 676 (`Y=96..113`)
        for x in range(-1050, -1030):
            for z in range(-524, -508):
                if (x, z) in m2_cells:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_quartz")
                    for ay in range(64, 69):
                        self.set_block(w, x, ay, z, "minecraft:air")

        tcx, tcz = -1042.5, -544.0
        for x, z in tw_cells:
            is_tw_edge = any((x + dx, z + dz) not in tw_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            r_tw = math.hypot((x - tcx) * 0.48, z - tcz)
            h_tw = max(98, int(round(114 - r_tw * 0.9)))
            if is_tw_edge:
                for y in range(96, h_tw + 1):
                    self.set_block(w, x, y, z, "minecraft:gold_block" if y == h_tw else ("minecraft:oxidized_copper" if (x + z + y) % 3 == 0 else "minecraft:cyan_stained_glass"))
            else:
                self.set_block(w, x, h_tw, z, "minecraft:oxidized_copper" if (x + z) % 2 else "minecraft:light_blue_stained_glass")

    def build_wave3_ign_arcades_and_trees(self) -> dict[str, Any]:
        """Extruye manzanas IGN huecas, tallado real de Arcades de Rivoli (Norte) y árboles/farolas Open Data."""
        w = "Wave3_Manzanas_IGN_Arcades_y_Arboles"
        bldg_count = 0

        for f_idx, feat in enumerate(self.ign_features):
            if f_idx in HERO_SKIP_IDXS:
                continue
            props = feat.get("properties") or {}
            h_raw = float(props.get("hauteur") or 0.0)
            if 0.1 < h_raw < 4.5:
                continue
            cells = self._ign_cells(f_idx, clip_streets=True)
            if len(cells) < 28:
                continue

            bldg_count += 1
            self.building_footprint |= cells

            h_m = h_raw if h_raw >= 6.0 else 19.5
            eave_y = min(98, max(78, int(round(64 + h_m * 1.40))))
            ridge_y = min(108, eave_y + 7)
            wall_blk = ("minecraft:smooth_sandstone", "minecraft:end_stone_bricks", "minecraft:cut_sandstone")[f_idx % 3]
            roof_blk = ("minecraft:deepslate_tiles", "minecraft:gray_terracotta", "minecraft:deepslate_brick_slab")[f_idx % 3]

            # Detectar si este bloque está en la acera Norte de Rue de Rivoli para tallar sus Arcades reales
            zs_all = [c[1] for c in cells]
            north_rivoli = any(
                (cx, cz + dz) in self.rivoli_cells
                for (cx, cz) in cells
                for dz in (1, 2, 3)
            ) and min(zs_all) < -782

            for x, z in cells:
                d = 5
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    if (x + dx, z + dz) not in cells:
                        d = 0
                        break
                if d > 0 and any((x + dx, z + dz) not in cells for dx in (-2, 2) for dz in (-2, 2)):
                    d = 1
                self.set_block(w, x, min(ridge_y, eave_y + min(d, 5)), z, roof_blk)

                # Arcades de Rivoli: galería cubierta transitable 4 bloques al Norte de la fachada Rivoli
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
                        # Pilares cada 4 bloques + arcos abiertos bajo Rivoli
                        is_pier = (coord_h % 4 == 0)
                        if is_pier or (ry == 4):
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

        # Rellenar aceras/patios residuales sin edificar hasta la línea de Fase 5 (-641)
        top_occupied = {(k[0], k[2]) for k in self.voxels if k[1] == Y_PARVIS_TOP}
        for x in range(F8A_XMIN, F8A_XMAX + 1):
            rn = self.rn_map[x]
            for z in range(F8A_ZMIN, rn):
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
            if not (F8A_XMIN + 3 <= tx <= F8A_XMAX - 3 and F8A_ZMIN + 3 <= tz <= self.rn_map.get(tx, -459) - 2):
                continue
            if (tx, tz) in self.building_footprint or (tx, tz) in self.road_cells or (tx, tz) in self.bourdonnais_cells:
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
            if not (F8A_XMIN + 2 <= lx <= F8A_XMAX - 2 and F8A_ZMIN + 2 <= lz <= self.rn_map.get(lx, -459) - 2):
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
        self.build_wave1_streets_rivoli_and_quais()
        self.build_wave2_la_samaritaine()
        return self.build_wave3_ign_arcades_and_trees()

    def _is_walkable_at(self, x: int, feet_y: int, z: int) -> bool:
        if self.get_block(x, feet_y - 1, z) in NON_SOLID:
            return False
        if self.get_block(x, feet_y, z) != "minecraft:air" or self.get_block(x, feet_y + 1, z) != "minecraft:air":
            return False
        return True

    def verify_bfs_3d(self) -> tuple[bool, dict[str, Any]]:
        """BFS 3D peatonal desde Quai de la Mégisserie (X=-642) hasta Samaritaine, Bourdonnais en S y Rivoli Arbre-Sec."""
        start = next(
            ((-642, 64, sz) for sz in range(-480, -462) if self._is_walkable_at(-642, 64, sz)),
            (-642, 64, -472),
        )
        raw_targets = {
            "Rivoli_Chatelet_Empalme": (-642, 64, -756),
            "Rue_des_Bourdonnais_Sur": (-876, 64, -520),
            "Rue_des_Bourdonnais_Curva_S": (-846, 64, -688),
            "Rue_des_Bourdonnais_Rivoli": (-828, 64, -764),
            "Samaritaine_Triangular_Proa": (-975, 64, -606),
            "Samaritaine_Magasin2_Quai": (-1040, 64, -514),
            "Rue_du_Pont_Neuf_Centro": (-956, 64, -585),
            "Rivoli_Arbre_Sec_Empalme8B": (-1126, 64, -768),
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
                if not (F8A_XMIN <= nx <= F8A_XMAX and F8A_ZMIN <= nz <= F8A_ZMAX):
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
        w_img, h_img = 1920, 1200
        img = Image.new("RGB", (w_img, h_img), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 16)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 12)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        pw = F8A_XMAX - F8A_XMIN + 1
        ph = F8A_ZMAX - F8A_ZMIN + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (32, 42, 34)
        for x in range(F8A_XMIN, F8A_XMAX + 1):
            rn = self.rn_map[x]
            for z in range(rn, F8A_ZMAX + 1):
                top[z - F8A_ZMIN, x - F8A_XMIN] = (36, 98, 166)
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
            top[z - F8A_ZMIN, x - F8A_XMIN] = tuple(min(255, int(v * shade)) for v in c)

        sc = 2.3
        top_im = Image.fromarray(top).resize((int(pw * sc), int(ph * sc)), Image.Resampling.NEAREST)
        img.paste(top_im, (40, 96))
        draw.rectangle([38, 94, 40 + top_im.width + 2, 96 + top_im.height + 2], outline=(102, 224, 255), width=2)
        for nm, info in bfs["targets"].items():
            tx, _, tz = info["pos"]
            cx_d = int(40 + (tx - F8A_XMIN) * sc)
            cy_d = int(96 + (tz - F8A_ZMIN) * sc)
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 7, cy_d - 7), nm, fill=(245, 250, 255), font=f_sm)

        # Alzado Sur de La Samaritaine (Magasin 2 + Torre + Magasin 1 Triangular, X=-1108..-945, Y=60..116)
        rx0, rx1, ry0, ry1 = -1108, -945, 60, 116
        sam_arr = np.zeros((ry1 - ry0 + 1, rx1 - rx0 + 1, 3), dtype=np.uint8)
        sam_arr[:, :] = (18, 26, 38)
        for x in range(rx0, rx1 + 1):
            for y in range(ry0, ry1 + 1):
                for z in range(-500, -755, -1):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        sam_arr[ry1 - y, x - rx0] = BLOCK_RGB.get(blk, (220, 215, 200))
                        break
        sam_im = Image.fromarray(sam_arr).resize(((rx1 - rx0 + 1) * 4, (ry1 - ry0 + 1) * 6), Image.Resampling.NEAREST)
        rx = 40 + top_im.width + 28
        img.paste(sam_im, (rx, 140))
        draw.rectangle([rx - 2, 138, rx + sam_im.width + 2, 140 + sam_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((rx, 114), "Alzado Sur La Samaritaine (Magasin 2 + Cúpula + Magasin 1 Triangular)", fill=(245, 210, 120), font=f_sm)

        draw.text((40, 18), "PARIS MONUMENTAL (1.5:1) — FASE 8A: LA SAMARITAINE, RUE DE RIVOLI, QUAI DE LA MÉGISSERIE & RUE DES BOURDONNAIS (S)", fill=(248, 232, 182), font=f_hdr)
        draw.text((40, 48), f"Edificios IGN: {counts['buildings']} (+Samaritaine 4 bloques) | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}", fill=(135, 220, 250), font=f_sub)
        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase8ASamaritaineBuilder, batch_size: int = 16384, wave_delay: float = 0.15) -> int:
    mc_bridge.request_json("/mcp/health")
    total_sent = 0
    strip_w = 80
    for sx0 in range(F8A_XMIN, F8A_XMAX + 1, strip_w):
        sx1 = min(F8A_XMAX, sx0 + strip_w - 1)
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} {F8A_ZMIN} {sx1} {F8A_ZMAX}"})
        time.sleep(0.55)
        for wname in (
            "Wave1_Calles_Curvas_Rivoli_y_Quais",
            "Wave2_La_Samaritaine_Hero",
            "Wave3_Manzanas_IGN_Arcades_y_Arboles",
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
        raise RuntimeError(f"Fallo /mcp/save al final de Fase 8A: {save_res}")
    print(f"=== FASE 8A COMPLETADA EN VIVO: {total_sent:,} bloques + /mcp/save FLUSH OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 8A: La Samaritaine, Rivoli y Bourdonnais.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true")
    grp.add_argument("--live", action="store_true")
    args = parser.parse_args()

    builder = Phase8ASamaritaineBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)
    print("=" * 80)
    print(f"FASE 8A OFFLINE VALIDADA | Edificios IGN: {counts['buildings']} | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:30s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)
    if not all_ok:
        raise RuntimeError("Fallo BFS 3D en Fase 8A.")
    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
