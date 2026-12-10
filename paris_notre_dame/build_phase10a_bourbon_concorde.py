#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (escala 1.5:1) — Fase 10A:
Rive Gauche Oeste:
  1. Sena Sur + Promenade des Berges / Port de Solférino (`Y=55`) + Quai d'Orsay & Quai Anatole France.
  2. Mitad Sur del Pont de la Concorde (`Z=-229..-45`, 3 arcos meridionales + empalme exacto Fase 9C).
  3. Palais Bourbon (Assemblée Nationale): Escalinata monumental, peristilo corintio de 12 columnas,
     frontón esculpido, Salón decorado, Hemiciclo transitable con hemiciclo rojo y lucernario oval,
     Cour d'Honneur + Place du Palais Bourbon.
  4. Hôtel de Lassay y tejido urbano IGN BD TOPO v3 + arbolado y farolas Open Data Paris.

Uso:
  python paris_notre_dame/build_phase10a_bourbon_concorde.py --dry-run
  python paris_notre_dame/build_phase10a_bourbon_concorde.py --live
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
from build_phase9a_louvre_pyramide import BLOCK_RGB, VALID_BLOCKS  # noqa: E402
from paris_coords import Y_PARVIS_TOP, Y_SEINE_BED, Y_SEINE_WATER, latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

PREVIEW_PATH = PARIS_DIR / "phase10a_bourbon_preview.png"

F10A_XMIN, F10A_XMAX = -3845, -3080
F10A_ZMIN, F10A_ZMAX = -229, 280

# Curva continua real OSM del muro de encauzamiento Rive Gauche (X=-3860 .. -1265 donde empalma con Fase 7B)
SOUTH_BANK_PTS = [
    (-3860.0, -35.0),
    (-3765.0, -62.0),
    (-3612.0, -66.0),  # Estribo Sur Pont de la Concorde
    (-3490.0, -64.0),
    (-3140.0, -66.0),
    (-2992.0, -68.0),  # Estribo Sur Passerelle Léopold-Sédar-Senghor
    (-2804.0, -68.0),  # Fachada Oeste Musée d'Orsay
    (-2542.0, -64.0),  # Fachada Este Musée d'Orsay
    (-2346.0, -66.0),  # Estribo Sur Pont Royal
    (-2100.0, -62.0),
    (-1990.0, -68.0),  # Estribo Sur Pont du Carrousel
    (-1710.0, -78.0),
    (-1565.0, -118.0),
    (-1458.0, -116.0),  # Estribo Sur Pont des Arts -> Place de l'Institut
    (-1350.0, -138.0),
    (-1265.0, -102.0),  # Empalme exacto con WEST_RIVE_GAUCHE_BANK de Fase 7B
]

# Eje de Palais Bourbon (`IGN[104]` peristilo norte + `IGN[214]` hemiciclo) y Hôtel de Lassay (`IGN[152]`)
BOURBON_CX = -3616
HEMI_CZ = 95
HERO_SKIP_10A = {2, 5, 53, 81, 104, 152, 214, 234}

STREET_SPECS_10A = {
    "Quai d'Orsay": (7.5, 11.5),
    "Quai Anatole France": (7.5, 11.5),
    "Boulevard Saint-Germain": (8.5, 12.5),
    "Rue de l'Université": (4.5, 7.5),
    "Rue de Bourgogne": (4.0, 6.5),
    "Place du Palais Bourbon": (9.0, 14.0),
    "Rue Aristide Briand": (4.5, 7.0),
    "Rue de Solférino": (4.5, 7.0),
    "Rue Robert Esnault-Pelterie": (5.0, 8.0),
}


def concorde_cx(z: float) -> float:
    return -3608.0 + (z + 296.0) * (-0.06)


def rasterize_segment(
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    r_road: float,
    r_walk: float,
    road_cells: set[tuple[int, int]],
    walk_cells: set[tuple[int, int]],
    xmin: int,
    xmax: int,
    zmin: int,
    zmax: int,
) -> None:
    dx, dz = x1 - x0, z1 - z0
    seg_len = math.hypot(dx, dz)
    steps = max(2, int(math.ceil(seg_len * 2.0)))
    ir = int(math.ceil(r_walk))
    for i in range(steps + 1):
        t = i / steps
        px, pz = x0 + dx * t, z0 + dz * t
        cx, cz = int(round(px)), int(round(pz))
        for ox in range(-ir, ir + 1):
            xx = cx + ox
            if not (xmin <= xx <= xmax):
                continue
            for oz in range(-ir, ir + 1):
                zz = cz + oz
                if not (zmin <= zz <= zmax):
                    continue
                d = math.hypot(xx - px, zz - pz)
                if d <= r_road:
                    road_cells.add((xx, zz))
                elif d <= r_walk:
                    walk_cells.add((xx, zz))


def ign_cells_clipped(
    feat: dict[str, Any],
    xmin: int,
    xmax: int,
    zmin: int,
    zmax: int,
    rs_map: dict[int, int],
) -> set[tuple[int, int]]:
    geom = feat.get("geometry") or {}
    coords = geom.get("coordinates") or []
    polys = [coords] if geom.get("type") == "Polygon" else (coords if geom.get("type") == "MultiPolygon" else [])
    cells: set[tuple[int, int]] = set()
    for poly in polys:
        if not poly or len(poly[0]) < 3:
            continue
        outer = [latlon_to_mc(c[1], c[0]) for c in poly[0] if len(c) >= 2]
        holes = [[latlon_to_mc(c[1], c[0]) for c in r if len(c) >= 2] for r in poly[1:] if len(r) >= 3]
        xs, zs = [p[0] for p in outer], [p[1] for p in outer]
        x0, x1 = max(xmin, int(math.floor(min(xs)))), min(xmax, int(math.ceil(max(xs))))
        z0, z1 = max(zmin, int(math.floor(min(zs)))), min(zmax, int(math.ceil(max(zs))))
        for x in range(x0, x1 + 1):
            rs = rs_map.get(x, -64)
            for z in range(max(z0, rs + 4), z1 + 1):
                if not point_in_ring(x + 0.5, z + 0.5, outer):
                    continue
                if any(point_in_ring(x + 0.5, z + 0.5, hole) for hole in holes):
                    continue
                cells.add((x, z))
    return cells


def extrude_ign_buildings(
    builder: Any,
    wave: str,
    ign_features: list[dict[str, Any]],
    skip_idxs: set[int],
    xmin: int,
    xmax: int,
    zmin: int,
    zmax: int,
    rs_map: dict[int, int],
    road_cells: set[tuple[int, int]],
    building_footprint: set[tuple[int, int]],
    exclude_fn: Any = None,
) -> int:
    bldg_count = 0
    for f_idx, feat in enumerate(ign_features):
        if f_idx in skip_idxs:
            continue
        props = feat.get("properties") or {}
        h_raw = float(props.get("hauteur") or 0.0)
        if 0.1 < h_raw < 4.5:
            continue
        cells = ign_cells_clipped(feat, xmin, xmax, zmin, zmax, rs_map)
        cells = {
            (x, z)
            for (x, z) in cells
            if (x, z) not in road_cells
            and (x, z) not in building_footprint
            and (exclude_fn is None or not exclude_fn(x, z))
        }
        if len(cells) < 32:
            continue
        bldg_count += 1
        building_footprint |= cells
        h_m = h_raw if h_raw >= 6.0 else 18.0
        eave_y = min(96, max(76, int(round(64 + h_m * 1.25))))
        ridge_y = min(105, eave_y + 6)
        wall_blk = ("minecraft:smooth_sandstone", "minecraft:end_stone_bricks", "minecraft:cut_sandstone")[f_idx % 3]
        roof_blk = ("minecraft:deepslate_tiles", "minecraft:gray_terracotta", "minecraft:deepslate_brick_slab")[f_idx % 3]
        for x, z in cells:
            d = 4
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if (x + dx, z + dz) not in cells:
                    d = 0
                    break
            if d > 0 and any((x + dx, z + dz) not in cells for dx in (-2, 2) for dz in (-2, 2)):
                d = 1
            builder.set_block(wave, x, min(ridge_y, eave_y + min(d, 4)), z, roof_blk)
            if d != 0:
                continue
            builder.set_block(wave, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
            is_ns = (x, z + 1) not in cells or (x, z - 1) not in cells
            coord_h = x if is_ns else z
            win_col = (coord_h % 4 in (1, 2))
            for y in range(64, eave_y + 1):
                ry = y - 64
                if y == eave_y or ry in (6, 12, 24):
                    builder.set_block(wave, x, y, z, "minecraft:cut_sandstone")
                elif ry <= 5:
                    builder.set_block(wave, x, y, z, "minecraft:light_blue_stained_glass" if (win_col and 1 <= ry <= 4) else "minecraft:cut_sandstone")
                else:
                    fy = (ry - 7) % 6
                    builder.set_block(wave, x, y, z, "minecraft:cyan_stained_glass" if (win_col and 1 <= fy <= 4) else wall_blk)
    return bldg_count


def scatter_trees_and_lights(
    builder: Any,
    wave: str,
    trees_file: str,
    lights_file: str,
    xmin: int,
    xmax: int,
    zmin: int,
    zmax: int,
    rs_map: dict[int, int],
    road_cells: set[tuple[int, int]],
    building_footprint: set[tuple[int, int]],
) -> tuple[int, int]:
    trees_data = json.loads((DATA_DIR / trees_file).read_text(encoding="utf-8")).get("results") or []
    lights_data = json.loads((DATA_DIR / lights_file).read_text(encoding="utf-8")).get("results") or []

    placed_trees: list[tuple[int, int]] = []
    for rec in trees_data:
        gp = rec.get("geo_point_2d")
        if not gp:
            continue
        tx, tz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
        if not (xmin + 3 <= tx <= xmax - 3 and rs_map.get(tx, -64) + 1 <= tz <= zmax - 3):
            continue
        if (tx, tz) in building_footprint or (tx, tz) in road_cells:
            continue
        if any(math.hypot(tx - ox, tz - oz) < 14.0 for ox, oz in placed_trees):
            continue
        placed_trees.append((tx, tz))
        builder.set_block(wave, tx, Y_PARVIS_TOP, tz, "minecraft:grass_block")
        for y in range(64, 70):
            builder.set_block(wave, tx, y, tz, "minecraft:oak_log")
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                for dy in range(0, 3):
                    if dx * dx + dz * dz + dy * dy <= 5 and not (dx == 0 and dz == 0 and dy == 0):
                        builder.set_block(wave, tx + dx, 70 + dy, tz + dz, "minecraft:oak_leaves" if (tx + tz) % 2 else "minecraft:birch_leaves")

    placed_lights: list[tuple[int, int]] = []
    for rec in lights_data:
        gp = rec.get("geo_point_2d")
        if not gp:
            continue
        lx, lz = [int(round(v)) for v in latlon_to_mc(gp["lat"], gp["lon"])]
        if not (xmin + 2 <= lx <= xmax - 2 and rs_map.get(lx, -64) + 2 <= lz <= zmax - 2):
            continue
        if (lx, lz) in building_footprint or (lx, lz) in road_cells:
            continue
        if any(math.hypot(lx - ox, lz - oz) < 22.0 for ox, oz in placed_lights):
            continue
        placed_lights.append((lx, lz))
        builder.set_block(wave, lx, 64, lz, "minecraft:deepslate_brick_wall")
        builder.set_block(wave, lx, 65, lz, "minecraft:iron_bars")
        builder.set_block(wave, lx, 66, lz, "minecraft:iron_bars")
        builder.set_block(wave, lx, 67, lz, "minecraft:sea_lantern")
        builder.set_block(wave, lx, 68, lz, "minecraft:deepslate_brick_wall")

    return len(placed_trees), len(placed_lights)


def run_bfs_3d(
    builder: Any,
    start: tuple[int, int, int],
    raw_targets: dict[str, tuple[int, int, int]],
    xmin: int,
    xmax: int,
    zmin: int,
    zmax: int,
    max_nodes: int = 350000,
) -> tuple[bool, dict[str, Any]]:
    def find_walkable(x0: int, y0: int, z0: int) -> tuple[int, int, int] | None:
        for dy in (0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6):
            if builder.is_walkable_at(x0, y0 + dy, z0):
                return (x0, y0 + dy, z0)
        for rad in range(1, 14):
            for dx in range(-rad, rad + 1):
                for dz in range(-rad, rad + 1):
                    if max(abs(dx), abs(dz)) != rad:
                        continue
                    for dy in (0, 1, -1, 2, -2, 3, -3):
                        if builder.is_walkable_at(x0 + dx, y0 + dy, z0 + dz):
                            return (x0 + dx, y0 + dy, z0 + dz)
        return None

    s_node = find_walkable(*start) or start
    targets: dict[str, tuple[int, int, int]] = {}
    for k, pos in raw_targets.items():
        targets[k] = find_walkable(*pos) or pos

    q = deque([(s_node, 0)])
    visited: dict[tuple[int, int, int], int] = {s_node: 0}
    target_set = set(targets.values())
    found: set[tuple[int, int, int]] = set()
    if s_node in target_set:
        found.add(s_node)

    while q and len(visited) < max_nodes:
        (x, y, z), steps = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = x + dx, z + dz
            if not (xmin <= nx <= xmax and zmin <= nz <= zmax):
                continue
            for dy in (0, 1, -1):
                ny = y + dy
                if not (54 <= ny <= 95):
                    continue
                nxt = (nx, ny, nz)
                if nxt in visited:
                    continue
                if builder.is_walkable_at(nx, ny, nz):
                    visited[nxt] = steps + 1
                    if nxt in target_set:
                        found.add(nxt)
                    q.append((nxt, steps + 1))
                    break
        if len(found) == len(target_set):
            break

    res = {
        nm: {"pos": pos, "reachable": pos in visited, "steps": visited.get(pos)}
        for nm, pos in targets.items()
    }
    return all(v["reachable"] for v in res.values()), {"start": s_node, "visited_count": len(visited), "targets": res}


def inject_live_strips(
    builder: Any,
    xmin: int,
    xmax: int,
    zmin: int,
    zmax: int,
    wave_order: tuple[str, ...],
    batch_size: int = 16384,
    wave_delay: float = 0.15,
    label: str = "FASE",
) -> int:
    mc_bridge.request_json("/mcp/health")
    total_sent = 0
    strip_w = 40
    for sx0 in range(xmin, xmax + 1, strip_w):
        sx1 = min(xmax, sx0 + strip_w - 1)
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} {zmin} {sx1} {zmax}"})
        time.sleep(0.55)

        for x0, y0, z0, x1, y1, z1, blk in (fb for fb in builder.fill_boxes if sx0 <= fb[0] <= sx1):
            dy = abs(y1 - y0) + 1
            dz = abs(z1 - z0) + 1
            max_dx = max(1, 20000 // max(1, dy * dz))
            for fx0 in range(x0, x1 + 1, max_dx):
                fx1 = min(x1, fx0 + max_dx - 1)
                mc_bridge.request_json("/mcp/command", {"command": f"fill {fx0} {y0} {z0} {fx1} {y1} {z1} {blk}"})
                total_sent += (fx1 - fx0 + 1) * dy * dz

        for wname in wave_order:
            items = sorted(
                ((pos, blk) for pos, blk in builder.waves.get(wname, {}).items() if sx0 <= pos[0] <= sx1),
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
        raise RuntimeError(f"Fallo /mcp/save al final de {label}: {save_res}")
    print(f"=== {label} COMPLETADA EN VIVO: {total_sent:,} bloques + /mcp/save FLUSH OK ===")
    return total_sent


class Phase10ABourbonBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.fill_boxes: list[tuple[int, int, int, int, int, int, str]] = []
        self.rs_map = {x: int(round(interp_z(x, SOUTH_BANK_PTS))) for x in range(F10A_XMIN - 4, F10A_XMAX + 5)}
        self.road_cells: set[tuple[int, int]] = set()
        self.walk_cells: set[tuple[int, int]] = set()
        self.bridge_cells: set[tuple[int, int]] = set()
        self.building_footprint: set[tuple[int, int]] = set()
        self.ign_features: list[dict[str, Any]] = json.loads(
            (DATA_DIR / "ign_bdtopo_phase10a_bourbon.geojson").read_text(encoding="utf-8")
        ).get("features") or []
        self._precompute_zones()

    def _precompute_zones(self) -> None:
        osm = json.loads((DATA_DIR / "osm_phase10a_bourbon.json").read_text(encoding="utf-8"))
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}
        for el in osm["elements"]:
            if el.get("type") != "way":
                continue
            tags = el.get("tags") or {}
            if not tags.get("highway"):
                continue
            spec = STREET_SPECS_10A.get(tags.get("name", ""))
            if spec is None:
                continue
            pts = [latlon_to_mc(*nodes[nid]) for nid in el.get("nodes", []) if nid in nodes]
            if len(pts) < 2:
                continue
            for a, b in zip(pts[:-1], pts[1:]):
                if max(a[0], b[0]) < F10A_XMIN - 20 or min(a[0], b[0]) > F10A_XMAX + 20:
                    continue
                if max(a[1], b[1]) < F10A_ZMIN - 20 or min(a[1], b[1]) > F10A_ZMAX + 20:
                    continue
                rasterize_segment(
                    a[0], a[1], b[0], b[1], spec[0], spec[1],
                    self.road_cells, self.walk_cells, F10A_XMIN, F10A_XMAX, F10A_ZMIN, F10A_ZMAX,
                )

        # Bulevar ribereño continuo Quai d'Orsay / Quai Anatole France junto al muro Rive Gauche
        for x in range(F10A_XMIN, F10A_XMAX + 1):
            rs = self.rs_map[x]
            for dz in range(1, 22):
                z = rs + dz
                if F10A_ZMIN <= z <= F10A_ZMAX:
                    if 6 <= dz <= 16:
                        self.road_cells.add((x, z))
                    else:
                        self.walk_cells.add((x, z))
        # Explanada Norte del Palais Bourbon (`Z = 0..27, X = -3670..-3560`) + Place du Palais Bourbon
        for x in range(-3680, -3545):
            for z in range(-12, 30):
                self.walk_cells.add((x, z))
        for x in range(-3598, -3505):
            for z in range(250, F10A_ZMAX + 1):
                self.walk_cells.add((x, z))
        self.walk_cells -= self.road_cells

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque invalido: {block}")
        if not (F10A_XMIN <= x <= F10A_XMAX and F10A_ZMIN <= z <= F10A_ZMAX and 45 <= y <= 130):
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
        rs = self.rs_map.get(x, -64)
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

    def build_wave1_seine_quai_and_pont_concorde(self) -> None:
        """Excava el Sena Sur con /fill 40x10, muelle ribereño, Port de Solférino y tramos Sur de Pont de la Concorde."""
        w = "Wave1_Sena_Quai_Orsay_y_Pont_Concorde_Sur"

        for s40 in range(F10A_XMIN, F10A_XMAX + 1, 40):
            s40_end = min(F10A_XMAX, s40 + 39)
            for sx0 in range(s40, s40_end + 1, 10):
                sx1 = min(s40_end, sx0 + 9)
                rs_min = min(self.rs_map[x] for x in range(sx0, sx1 + 1))
                rs_max = max(self.rs_map[x] for x in range(sx0, sx1 + 1))
                # Cauce principal del Sena norte respecto a rs_min
                if F10A_ZMIN <= rs_min - 1:
                    self.fill_boxes.append((sx0, 53, F10A_ZMIN, sx1, 63, rs_min - 1, "minecraft:air"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED + 1, F10A_ZMIN, sx1, Y_SEINE_WATER, rs_min - 1, "minecraft:water"))
                    self.fill_boxes.append((sx0, Y_SEINE_BED, F10A_ZMIN, sx1, Y_SEINE_BED, rs_min - 1, "minecraft:gravel"))

                # Pavimento rápido terrestre (`Y=63`) en franjas al Sur de rs_max+1
                if rs_max + 1 <= F10A_ZMAX:
                    self.fill_boxes.append((sx0, Y_PARVIS_TOP, rs_max + 1, sx1, Y_PARVIS_TOP, F10A_ZMAX, "minecraft:cobblestone"))

                # Borde ribereño exacto + Port de Solférino inferior (`Y=55` para X >= -3560)
                for x in range(sx0, sx1 + 1):
                    rs = self.rs_map[x]
                    for z in range(max(F10A_ZMIN, rs_min), rs):
                        for y in range(53, 64):
                            self.set_block(w, x, y, z, "minecraft:air")
                        for y in range(Y_SEINE_BED + 1, Y_SEINE_WATER + 1):
                            self.set_block(w, x, y, z, "minecraft:water")
                        self.set_block(w, x, Y_SEINE_BED, z, "minecraft:gravel")
                    # Promenade Port de Solférino (`Y=55`, 8 bloques bajo el muelle desde X=-3560 hacia el Este)
                    if x >= -3560:
                        for dz in range(1, 9):
                            pz = rs - dz
                            self.set_block(w, x, 54, pz, "minecraft:stone_bricks")
                            self.set_block(w, x, 55, pz, "minecraft:smooth_sandstone" if dz == 8 else "minecraft:andesite")
                    # Pretil vertical de granito / caliza Rive Gauche en z=rs
                    is_concorde = (-3627 <= x <= -3598)
                    for y in range(53, Y_PARVIS_TOP + 1):
                        self.set_block(w, x, y, rs, "minecraft:stone_bricks" if (x + y) % 5 else "minecraft:end_stone_bricks")
                    if not is_concorde:
                        self.set_block(w, x, 64, rs, "minecraft:sandstone_wall" if x % 8 else "minecraft:smooth_sandstone")

        # Pont de la Concorde (tramo Sur `Z = -229 .. -45` enlazando con Fase 9C `Z = -230`)
        arches = [(-228, -196), (-188, -152), (-144, -108), (-100, -72)]
        for z in range(F10A_ZMIN, -44):
            cx = concorde_cx(z)
            # Empalme a cota Y=65 en Z=-229 bajando suavemente hacia Y=63 al sur en Quai d'Orsay (`Z >= -65`)
            if z <= -100:
                deck_y = 65
            elif z <= -66:
                t = (-66 - z) / 34.0
                deck_y = int(round(63.0 + 2.0 * t))
            else:
                deck_y = 63
            arch_under = None
            for za0, za1 in arches:
                if za0 <= z <= za1:
                    u = (z - 0.5 * (za0 + za1)) / (0.5 * (za1 - za0))
                    arch_under = int(round(53.0 + 9.0 * math.sqrt(max(0.0, 1.0 - u * u))))
                    break
            for x in range(int(cx - 12), int(cx + 13)):
                if abs(x - cx) > 11.5:
                    continue
                self.bridge_cells.add((x, z))
                is_edge = abs(x - cx) >= 10.2
                self.set_block(w, x, deck_y, z, "minecraft:smooth_sandstone" if is_edge else ("minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone"))
                self.set_block(w, x, deck_y + 1, z, "minecraft:sandstone_wall" if is_edge else "minecraft:air")
                if z < self.rs_map.get(x, -66):
                    if arch_under is None:
                        for y in range(Y_SEINE_BED if is_edge else Y_SEINE_WATER, deck_y):
                            self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                    else:
                        for y in range(arch_under, deck_y):
                            self.set_block(w, x, y, z, "minecraft:smooth_sandstone" if y == arch_under else "minecraft:cut_sandstone")
            # Farolas neoclásicas sobre pilares del puente
            if z in (-192, -148, -104):
                for side in (-10, 10):
                    lx = int(round(cx + side))
                    self.set_block(w, lx, deck_y + 2, z, "minecraft:iron_bars")
                    self.set_block(w, lx, deck_y + 3, z, "minecraft:sea_lantern")

        # Calles y aceras OSM (detalles sobre suelo cobblestone)
        for x, z in self.walk_cells:
            if z <= self.rs_map.get(x, -64):
                continue
            is_curb = any((x + dx, z + dz) in self.road_cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if is_curb or (x + z) % 4 == 0:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:cut_sandstone" if is_curb else "minecraft:smooth_sandstone")
        for x, z in self.road_cells:
            if z <= self.rs_map.get(x, -64):
                continue
            if (x + z) % 3 == 0:
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:andesite")

    def build_wave2_palais_bourbon_and_lassay(self) -> None:
        """
        Wave 2: Palais Bourbon (Assemblée Nationale) a escala 1.5:1 con escalinata al Sena,
        peristilo corintio de 12 columnas, frontón triangular, Salón de Pasos Perdidos y
        Hemiciclo transitable con bancadas carmesí + Hôtel de Lassay al Oeste.
        """
        w = "Wave2_Palais_Bourbon_y_Hotel_de_Lassay"

        # Marcar footprint completo de Palais Bourbon + Hôtel de Lassay para que Wave 3 no los pise
        for x in range(-3806, -3544):
            for z in range(8, 255):
                if (-3690 <= x <= -3544 and z >= 8) or (-3806 <= x <= -3660 and 65 <= z <= 145):
                    self.building_footprint.add((x, z))

        # 1. ESCALINATA MONUMENTAL NORTE DE PALAIS BOURBON (`Z = 14..28, X = -3646..-3586`)
        for z in range(14, 29):
            step_h = min(7, 1 + (z - 14) // 2)  # Sube suavemente 64 -> 70 (1 bloque cada 2 de Z)
            for x in range(-3646, -3585):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                is_cheek = x <= -3643 or x >= -3589
                for y in range(64, 64 + step_h):
                    if is_cheek and y == 63 + step_h + 1:
                        self.set_block(w, x, y, z, "minecraft:smooth_quartz")
                    elif not is_cheek:
                        self.set_block(w, x, y, z, "minecraft:smooth_quartz" if y == 63 + step_h else "minecraft:cut_sandstone")
                    else:
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone")
                if is_cheek and z in (15, 21, 27):
                    # Basamentos con estatuas allegóricas (Themis / Minerva / Sully)
                    top_y = 64 + step_h
                    self.set_block(w, x, top_y, z, "minecraft:quartz_bricks")
                    self.set_block(w, x, top_y + 1, z, "minecraft:smooth_quartz")
                    self.set_block(w, x, top_y + 2, z, "minecraft:gold_block")

        # Rampa interior desde plataforma `Y=70` hacia el Salón (`Y=64`) detrás del peristilo (`Z=34..46`)
        for z in range(29, 46):
            for x in range(-3646, -3585):
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                for y in range(64, 71):
                    self.set_block(w, x, y, z, "minecraft:smooth_quartz" if (z <= 34 or (abs(x - BOURBON_CX) > 7 and z <= 38)) else "minecraft:air")
                if abs(x - BOURBON_CX) <= 6 and 35 <= z <= 41:
                    ramp_y = 70 - (z - 35)
                    for ry in range(64, ramp_y + 1):
                        self.set_block(w, x, ry, z, "minecraft:smooth_quartz" if ry == ramp_y else "minecraft:cut_sandstone")

        # 2. PERISTILO CORINTIO DE 12 COLUMNAS + FRONTÓN TRIANGULAR (`Z = 29..36, X = -3648..-3584`)
        col_xs = [-3644 + i * 5 for i in range(12)]  # 12 columnas simétricas (-3644 .. -3589)
        for z in range(29, 38):
            for x in range(-3648, -3583):
                # 12 columnas gigantes en Z=30..31
                if z in (30, 31) and any(abs(x - cx_c) == 0 for cx_c in col_xs):
                    self.set_block(w, x, 70, z, "minecraft:quartz_bricks")
                    for y in range(71, 84):
                        self.set_block(w, x, y, z, "minecraft:chiseled_sandstone" if y == 83 else "minecraft:quartz_bricks")
                # Entablamento neoclásico + friso tricolor azul/blanco/rojo (`Y=84..86`)
                for y in range(84, 87):
                    if y == 85 and z == 29 and -3624 <= x <= -3608:
                        blk = "minecraft:blue_terracotta" if x < -3619 else ("minecraft:smooth_quartz" if x <= -3613 else "minecraft:red_terracotta")
                    else:
                        blk = "minecraft:chiseled_sandstone" if y == 84 else "minecraft:smooth_sandstone"
                    self.set_block(w, x, y, z, blk)

        # Frontón triangular esculpido (`Y=87..95, Z=29..39`)
        for z in range(29, 40):
            for y in range(87, 96):
                dy = y - 87
                half_span = 33 - dy * 4
                if half_span <= 0:
                    continue
                for x in range(BOURBON_CX - half_span, BOURBON_CX + half_span + 1):
                    on_slope = abs(x - BOURBON_CX) >= half_span - 2
                    is_front = z == 29
                    if on_slope:
                        self.set_block(w, x, y, z, "minecraft:smooth_quartz")
                    elif is_front and dy <= 5 and abs(x - BOURBON_CX) % 4 == 0:
                        self.set_block(w, x, y, z, "minecraft:gold_block")
                    else:
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone")

        # 3. HEMICICLO DE LA ASSEMBLÉE NATIONALE (`X=-3652..-3580, Z=44..132`) — interior transitable
        for x in range(-3652, -3579):
            for z in range(44, 134):
                dx, dz = x - BOURBON_CX, z - HEMI_CZ
                r = math.hypot(dx, dz)
                is_wall = x in (-3652, -3580) or z in (44, 133)
                is_north_gate = z == 44 and abs(dx) <= 6
                is_south_gate = z == 133 and abs(dx) <= 5
                # Suelo damero mármol en vestíbulo & alfombra carmesí en Hemiciclo
                if z < 66:
                    floor_blk = "minecraft:smooth_quartz" if (x + z) % 2 == 0 else "minecraft:polished_andesite"
                elif r <= 12:
                    floor_blk = "minecraft:red_terracotta" if r > 4 else "minecraft:smooth_quartz"
                else:
                    floor_blk = "minecraft:smooth_sandstone"
                self.set_block(w, x, Y_PARVIS_TOP, z, floor_blk)

                if is_wall and not ((is_north_gate or is_south_gate)):
                    for y in range(64, 86):
                        ry = y - 64
                        is_win = (ry in range(3, 8) or ry in range(12, 17)) and ((x + z) % 5 in (1, 2))
                        self.set_block(w, x, y, z, "minecraft:white_stained_glass" if is_win else ("minecraft:cut_sandstone" if ry in (0, 9, 19, 21) else "minecraft:smooth_sandstone"))
                elif is_north_gate or is_south_gate:
                    for y in range(64, 73):
                        self.set_block(w, x, y, z, "minecraft:air")
                    for y in range(73, 86):
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone")
                elif dz >= 0 and 14 <= r <= 30:
                    # Gradas semicirculares del Hemiciclo en rojo parlamentario (`Y=64..69`)
                    tier = min(5, int((r - 14) // 3))
                    for y in range(64, 65 + tier):
                        self.set_block(w, x, y, z, "minecraft:red_terracotta" if (int(r) % 3 != 0) else "minecraft:spruce_planks")
                elif abs(dx) <= 4 and 68 <= z <= 75:
                    # Tribuna de Oradores & Presidencia frente al semicírculo
                    for y in range(64, 67):
                        self.set_block(w, x, y, z, "minecraft:spruce_planks" if y < 66 else "minecraft:gold_block")

                # Cubierta abovedada + lucernario central transparente sobre Hemiciclo (`Y=86..91`)
                dome_y = 86 + (4 if r <= 24 else (2 if r <= 33 else 0))
                is_sky = r <= 20 and z >= 62
                self.set_block(w, x, dome_y, z, "minecraft:white_stained_glass" if is_sky else "minecraft:deepslate_tiles")
                if z % 12 == 0 and r <= 32 and dome_y == 90:
                    self.set_block(w, x, 89, z, "minecraft:sea_lantern")

        # 4. ALAS LATERALES DE COUR D'HONNEUR (`Z=134..248`) & PORTAL SUR (`Place du Palais Bourbon`)
        for x in range(-3662, -3568):
            for z in range(134, 249):
                is_wing = x <= -3646 or x >= -3584 or (z == 248 and abs(x - BOURBON_CX) > 7)
                self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if (x + z) % 4 else "minecraft:cut_sandstone")
                if not is_wing:
                    continue
                is_edge = x in (-3662, -3646, -3584, -3569) or z in (134, 248)
                self.set_block(w, x, 79, z, "minecraft:deepslate_tiles")
                if is_edge:
                    for y in range(64, 79):
                        is_w = (y - 64) in (2, 3, 4, 8, 9, 10) and ((x + z) % 4 in (1, 2))
                        self.set_block(w, x, y, z, "minecraft:light_blue_stained_glass" if is_w else "minecraft:smooth_sandstone")

        # 5. HÔTEL DE LASSAY (`X=-3802..-3660, Z=67..134`)
        for x in range(-3802, -3660):
            for z in range(67, 135):
                is_edge = x in (-3802, -3661) or z in (67, 134)
                is_gate = z == 67 and abs(x - (-3730)) <= 4
                self.set_block(w, x, 80, z, "minecraft:deepslate_tiles")
                if z in (68, 133) and not is_edge:
                    self.set_block(w, x, 82, z, "minecraft:deepslate_brick_slab")
                if is_edge and not is_gate:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone")
                    for y in range(64, 80):
                        is_w = (y - 64) in (2, 3, 4, 9, 10, 11) and ((x + z) % 5 in (1, 2))
                        self.set_block(w, x, y, z, "minecraft:white_stained_glass" if is_w else "minecraft:end_stone_bricks")

        # Banderas tricolor Francia en antepecho Norte del Palais Bourbon & Cour d'Honneur
        for fx in (-3634, -3622, -3610, -3598):
            for y in range(64, 72):
                self.set_block(w, fx, y, 12, "minecraft:iron_bars")
            self.set_block(w, fx - 1, 71, 12, "minecraft:blue_terracotta")
            self.set_block(w, fx, 71, 12, "minecraft:smooth_quartz")
            self.set_block(w, fx + 1, 71, 12, "minecraft:red_terracotta")

    def build_wave3_ign_surroundings_and_trees(self) -> dict[str, Any]:
        w = "Wave3_Entorno_IGN_Bourbon_y_Arboles"
        bldgs = extrude_ign_buildings(
            self, w, self.ign_features, HERO_SKIP_10A,
            F10A_XMIN, F10A_XMAX, F10A_ZMIN, F10A_ZMAX,
            self.rs_map, self.road_cells, self.building_footprint,
        )
        trees, lights = scatter_trees_and_lights(
            self, w, "paris_trees_phase10a.json", "paris_lights_phase10a.json",
            F10A_XMIN, F10A_XMAX, F10A_ZMIN, F10A_ZMAX,
            self.rs_map, self.road_cells, self.building_footprint,
        )
        return {"buildings": bldgs, "trees": trees, "lights": lights, "total_voxels": len(self.voxels)}

    def build_all(self) -> dict[str, Any]:
        self.build_wave1_seine_quai_and_pont_concorde()
        self.build_wave2_palais_bourbon_and_lassay()
        return self.build_wave3_ign_surroundings_and_trees()

    def verify_bfs_3d(self) -> tuple[bool, dict[str, Any]]:
        start = (-3612, 65, -229)  # Empalme exacto con Pont de la Concorde (Fase 9C)
        targets = {
            "Pont_Concorde_Sur_Quai": (-3622, 64, -55),
            "Palais_Bourbon_Escalinata": (-3616, 70, 29),
            "Palais_Bourbon_Hemiciclo": (-3616, 64, 90),
            "Place_du_Palais_Bourbon": (-3555, 64, 265),
            "Hotel_de_Lassay_Fachada": (-3725, 64, 58),
            "Quai_d_Orsay_Oeste": (-3825, 64, 5),
            "Quai_Anatole_France_Est": (-3095, 64, -48),
        }
        return run_bfs_3d(self, start, targets, F10A_XMIN, F10A_XMAX, F10A_ZMIN, F10A_ZMAX)

    def generate_preview_png(self, bfs: dict[str, Any], counts: dict[str, Any]) -> Path:
        w_b = F10A_XMAX - F10A_XMIN + 1
        h_b = F10A_ZMAX - F10A_ZMIN + 1
        top = np.zeros((h_b, w_b, 3), dtype=np.uint8)
        for z in range(F10A_ZMIN, F10A_ZMAX + 1):
            iz = z - F10A_ZMIN
            for x in range(F10A_XMIN, F10A_XMAX + 1):
                ix = x - F10A_XMIN
                top_rgb = None
                for y in range(106, 62, -1):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        top_rgb = BLOCK_RGB.get(blk, (180, 175, 160))
                        break
                if top_rgb is None:
                    rs = self.rs_map.get(x, -64)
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
        canvas = Image.new("RGB", (top_im.width + 780, max(top_im.height + 150, 960)), (16, 20, 28))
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
            cx_d = 40 + (tx - F10A_XMIN) * 2
            cy_d = 110 + (tz - F10A_ZMIN) * 2
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 7, cy_d - 7), nm, fill=(245, 250, 255), font=f_sm)

        # Alzado Norte de Palais Bourbon (`X=-3665..-3565, Y=62..98, Z=12..60`)
        rx0, rx1, ry0, ry1 = -3665, -3565, 62, 98
        el = np.zeros((ry1 - ry0 + 1, rx1 - rx0 + 1, 3), dtype=np.uint8)
        el[:, :] = (18, 26, 38)
        for x in range(rx0, rx1 + 1):
            for y in range(ry0, ry1 + 1):
                for z in range(12, 65):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        el[ry1 - y, x - rx0] = BLOCK_RGB.get(blk, (215, 200, 165))
                        break
        el_im = Image.fromarray(el).resize(((rx1 - rx0 + 1) * 6, (ry1 - ry0 + 1) * 8), Image.Resampling.NEAREST)
        rx = 40 + top_im.width + 30
        canvas.paste(el_im, (rx, 140))
        draw.rectangle([rx - 2, 138, rx + el_im.width + 2, 140 + el_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((rx, 114), "Alzado Norte Palais Bourbon (Peristilo 12 cols + Frontón + Escalinata)", fill=(245, 210, 120), font=f_sm)

        draw.text((40, 18), "PARIS MONUMENTAL (1.5:1) — FASE 10A: PONT DE LA CONCORDE SUR, PALAIS BOURBON & QUAI D'ORSAY", fill=(248, 232, 182), font=f_hdr)
        draw.text((40, 50), f"Edificios IGN: {counts['buildings']} (+Bourbon/Lassay) | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,} | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}", fill=(135, 220, 250), font=f_sub)
        canvas.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase10ABourbonBuilder) -> int:
    return inject_live_strips(
        builder,
        F10A_XMIN,
        F10A_XMAX,
        F10A_ZMIN,
        F10A_ZMAX,
        (
            "Wave1_Sena_Quai_Orsay_y_Pont_Concorde_Sur",
            "Wave2_Palais_Bourbon_y_Hotel_de_Lassay",
            "Wave3_Entorno_IGN_Bourbon_y_Arboles",
        ),
        label="FASE 10A",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 10A: Palais Bourbon & Pont de la Concorde Sur.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true")
    grp.add_argument("--live", action="store_true")
    args = parser.parse_args()

    builder = Phase10ABourbonBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)
    print("=" * 80)
    print(f"FASE 10A OFFLINE VALIDADA | Edificios IGN: {counts['buildings']} | Árboles: {counts['trees']} | Vóxeles detalle: {counts['total_voxels']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:30s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)
    if not all_ok:
        raise RuntimeError("Fallo BFS 3D en Fase 10A.")
    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
