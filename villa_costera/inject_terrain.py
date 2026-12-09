#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Phase 1 Injector & Urban Masterplan Map Renderer.
1) Renders annotated villa_costera/zoning_map.png using Pillow/NumPy.
2) Generates multi-strata geological columns (seabed, golden cove beach, stratified cliffs,
   terraced soil, natural vegetation & outer cypress/pine grove, plus zone beacons).
3) Streams batches safely via SparkyMcpBridge (127.0.0.1:8766/mcp/set_blocks).
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "minecraft_mcp"))
import mc_bridge  # noqa: E402

PLAN_PATH = Path(__file__).resolve().parent / "terrain_plan.json"
MAP_PNG_PATH = Path(__file__).resolve().parent / "zoning_map.png"
BATCH_SIZE = 20000


def render_zoning_map(plan: dict[str, Any]) -> Path:
    size = int(plan["size"])
    sea = int(plan["sea_level"])
    origin_x = int(plan["origin_x"])
    origin_z = int(plan["origin_z"])
    heights = np.array(plan["heights"], dtype=np.int32)
    zones = plan["zones"]

    rgb = np.zeros((size, size, 3), dtype=np.uint8)
    for iz in range(size):
        for ix in range(size):
            h = int(heights[iz, ix])
            zn = zones[iz][ix]
            # Detect cliff steepness for contour shading
            h_n = int(heights[max(0, iz - 1), ix])
            h_w = int(heights[iz, max(0, ix - 1)])
            slope = max(abs(h - h_n), abs(h - h_w))

            if h < sea:
                depth = min(1.0, (sea - h) / 7.0)
                rgb[iz, ix] = (int(42 - 18 * depth), int(128 - 44 * depth), int(222 - 48 * depth))
            elif zn == "sand_beach":
                rgb[iz, ix] = (232, 212, 148)
            elif zn == "plaza_acropolis":
                rgb[iz, ix] = (178, 178, 184)
            elif zn == "harbor_quay":
                rgb[iz, ix] = (146, 144, 152)
            elif zn == "faro_headland":
                rgb[iz, ix] = (196, 140, 82)
            elif zn == "town_terrace":
                rgb[iz, ix] = (116, 168, 86)
            elif slope >= 2:
                rgb[iz, ix] = (112, 108, 102)
            else:
                t = max(0.0, min(1.0, (h - sea) / 28.0))
                rgb[iz, ix] = (int(66 + 44 * t), int(134 + 28 * t), int(64 + 18 * t))

    scale = 7
    map_px = size * scale
    header_h = 52
    pad = 28
    canvas = Image.new("RGB", (map_px + pad * 2, map_px + header_h + pad), (15, 19, 27))
    img_scaled = Image.fromarray(rgb, mode="RGB").resize((map_px, map_px), Image.Resampling.NEAREST)
    canvas.paste(img_scaled, (pad, header_h))

    draw = ImageDraw.Draw(canvas)
    title = (
        f"PROYECTO VILLA COSTERA ({size}x{size}) | Centro ({plan['center_x']}, {plan['center_z']}) | "
        f"Mar Y={sea} | Y min={int(heights.min())} max={int(heights.max())}"
    )
    draw.text((pad, 16), title, fill=(130, 236, 215))

    # Draw grid & landmark labels
    for step in range(0, size + 1, 16):
        px = pad + step * scale
        py = header_h + step * scale
        draw.line([(px, header_h), (px, header_h + map_px)], fill=(255, 255, 255), width=1)
        draw.line([(pad, py), (pad + map_px, py)], fill=(255, 255, 255), width=1)

    short_labels = {
        "PLAZA_MAYOR": "PLAZA MAYOR (Y=75)",
        "IGLESIA": "IGLESIA",
        "AYUNTAMIENTO": "AYUNTAMIENTO",
        "FARO": "FARO (Y=74)",
        "PUNTA_MUELLE": "ESPIGON",
        "PUERTO": "PUERTO (Y=64)",
        "PLAYA": "PLAYA",
        "BARRIO_OESTE": "BARRIO OESTE",
        "BARRIO_ESTE": "BARRIO ESTE",
    }
    for key, info in plan["landmarks"].items():
        px = pad + (int(info["x"]) - origin_x) * scale
        pz = header_h + (int(info["z"]) - origin_z) * scale
        draw.ellipse([(px - 4, pz - 4), (px + 4, pz + 4)], fill=(255, 78, 78), outline=(255, 255, 255))
        lbl = short_labels.get(key, key)
        draw.rectangle([(px + 6, pz - 7), (px + 10 + len(lbl) * 6, pz + 6)], fill=(12, 16, 24))
        draw.text((px + 8, pz - 5), lbl, fill=(255, 240, 175))

    canvas.save(MAP_PNG_PATH, format="PNG")
    return MAP_PNG_PATH


def add_coastal_tree(grid: dict[tuple[int, int, int], str], x: int, y: int, z: int, rng: random.Random) -> None:
    """Builds a sculpted Mediterranean coastal pine/cypress tree."""
    trunk_h = rng.randint(4, 6)
    for dy in range(1, trunk_h + 1):
        grid[(x, y + dy, z)] = "minecraft:spruce_log"
    top_y = y + trunk_h
    layers = [(top_y - 2, 2), (top_y - 1, 2), (top_y, 1), (top_y + 1, 1)]
    for ly, rad in layers:
        for dz in range(-rad, rad + 1):
            for dx in range(-rad, rad + 1):
                if abs(dx) == rad and abs(dz) == rad and rng.random() < 0.65:
                    continue
                if dx == 0 and dz == 0 and ly <= top_y:
                    continue
                grid[(x + dx, ly, z + dz)] = "minecraft:spruce_leaves[persistent=true]"
    grid[(x, top_y + 2, z)] = "minecraft:spruce_leaves[persistent=true]"


def build_strata_blocks(plan: dict[str, Any]) -> list[dict[str, Any]]:
    size = int(plan["size"])
    sea = int(plan["sea_level"])
    origin_x = int(plan["origin_x"])
    origin_z = int(plan["origin_z"])
    center_x = int(plan["center_x"])
    center_z = int(plan["center_z"])
    heights = plan["heights"]
    zones = plan["zones"]

    rng = random.Random(202612)
    grid: dict[tuple[int, int, int], str] = {}
    tree_spots: list[tuple[int, int, int]] = []

    for iz in range(size):
        for ix in range(size):
            wx = origin_x + ix
            wz = origin_z + iz
            dx = wx - center_x
            dz = wz - center_z
            dist_c = math.hypot(dx, dz)

            h = int(heights[iz][ix])
            zn = zones[iz][ix]

            # Leave far untouched outer sea corners completely native to Minecraft ocean
            if dist_c > 53.0 and h < sea:
                continue

            nb_h = []
            for nx, nz in ((ix - 1, iz), (ix + 1, iz), (ix, iz - 1), (ix, iz + 1)):
                if 0 <= nx < size and 0 <= nz < size:
                    nb_h.append(int(heights[nz][nx]))
                else:
                    nb_h.append(56)
            min_nb = min(nb_h)
            slope = max(abs(h - nh) for nh in nb_h)

            if h < sea:
                # Seabed + sheltered harbor water column
                grid[(wx, h - 1, wz)] = "minecraft:stone"
                grid[(wx, h, wz)] = "minecraft:sand" if (zn == "sand_beach" or h >= sea - 3) else "minecraft:gravel"
                for wy in range(h + 1, sea + 1):
                    grid[(wx, wy, wz)] = "minecraft:water"
                for ay in range(sea + 1, sea + 5):
                    grid[(wx, ay, wz)] = "minecraft:air"
                continue

            # Land column: solid geological seal down to min(58, min_nb - 2)
            base_y = max(53, min(58, min_nb - 2))
            for sy in range(base_y, h + 1):
                if sy < 59:
                    grid[(wx, sy, wz)] = "minecraft:deepslate"
                elif zn == "sand_beach":
                    if sy >= h - 1:
                        grid[(wx, sy, wz)] = "minecraft:sand"
                    elif sy >= h - 3:
                        grid[(wx, sy, wz)] = "minecraft:sandstone"
                    else:
                        grid[(wx, sy, wz)] = "minecraft:stone"
                elif slope >= 2 or (zn == "north_ridge" and h >= 82 and slope >= 1):
                    # Stratified coastal cliff geology
                    band = sy % 5
                    if sy == h and slope <= 2 and rng.random() < 0.45:
                        grid[(wx, sy, wz)] = "minecraft:moss_block"
                    elif band == 0:
                        grid[(wx, sy, wz)] = "minecraft:andesite"
                    elif band == 2:
                        grid[(wx, sy, wz)] = "minecraft:cobblestone"
                    elif band == 4 and rng.random() < 0.25:
                        grid[(wx, sy, wz)] = "minecraft:tuff"
                    else:
                        grid[(wx, sy, wz)] = "minecraft:stone"
                else:
                    if sy == h:
                        grid[(wx, sy, wz)] = "minecraft:grass_block"
                    elif sy >= h - 3:
                        grid[(wx, sy, wz)] = "minecraft:dirt"
                    else:
                        grid[(wx, sy, wz)] = "minecraft:stone"

            # Clear air above sculpted ground
            for ay in range(h + 1, h + 7):
                grid[(wx, ay, wz)] = "minecraft:air"

            # Light organic flora & trees ONLY on wild coastal ridge & outer slopes (keep urban plots open!)
            if zn in ("north_ridge", "coastal_slope") and slope <= 1 and h >= sea + 2:
                r = rng.random()
                if zn == "north_ridge" and h >= 76 and r < 0.022 and all(
                    math.hypot(wx - tx, wz - tz) >= 5.5 for tx, _, tz in tree_spots
                ):
                    tree_spots.append((wx, h, wz))
                elif r < 0.06:
                    grid[(wx, h + 1, wz)] = "minecraft:short_grass"
                elif r < 0.072:
                    grid[(wx, h + 1, wz)] = "minecraft:cornflower" if rng.random() < 0.5 else "minecraft:oxeye_daisy"

    for tx, ty, tz in tree_spots[:18]:
        add_coastal_tree(grid, tx, ty, tz, rng)

    # Place 4 clean urban survey beacon posts with warm lanterns so landmarks shine from afar
    for key in ("PLAZA_MAYOR", "FARO", "PUERTO", "PUNTA_MUELLE"):
        lm = plan["landmarks"][key]
        lx, ly, lz = int(lm["x"]), int(lm["y"]), int(lm["z"])
        grid[(lx, ly + 1, lz)] = "minecraft:spruce_fence"
        grid[(lx, ly + 2, lz)] = "minecraft:spruce_fence"
        grid[(lx, ly + 3, lz)] = "minecraft:lantern[hanging=false]"

    return [{"x": x, "y": y, "z": z, "block": b} for (x, y, z), b in grid.items()]


def main() -> None:
    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    map_png = render_zoning_map(plan)
    print(f"ZONING_MAP_PNG={map_png}")

    blocks = build_strata_blocks(plan)
    total = len(blocks)
    print(f"TOTAL_TERRAIN_BLOCKS={total}")

    batches = [blocks[i : i + BATCH_SIZE] for i in range(0, total, BATCH_SIZE)]
    for idx, batch in enumerate(batches, start=1):
        res = mc_bridge.request_json(
            "/mcp/set_blocks",
            payload={
                "blocks": batch,
                "label": f"Villa Costera Relieve ({idx}/{len(batches)})",
                "mode": "instant",
            },
            timeout=30.0,
        )
        print(f"BATCH {idx}/{len(batches)}: placed={res.get('placed')} undo_depth={res.get('undo_depth')}")


if __name__ == "__main__":
    main()
