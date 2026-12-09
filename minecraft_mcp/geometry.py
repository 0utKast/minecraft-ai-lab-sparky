#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Auxiliary geometry, GDMC terrain pathing, topographic PNG map rendering,
blueprint management, and 3D .obj mesh voxelization utilities for minecraft_sparky.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

MAX_GENERATED_BLOCKS = 32768
BLUEPRINTS_DIR = Path(__file__).resolve().parent.parent / "blueprints"
SCREENSHOTS_DIR = Path(__file__).resolve().parent.parent / "screenshots"

_FACING_ROT_90 = {
    "north": "east",
    "east": "south",
    "south": "west",
    "west": "north",
}


def _norm_block(block: str) -> str:
    s = (block or "minecraft:stone").strip()
    if not s:
        return "minecraft:stone"
    head = s.split("[", 1)[0]
    if ":" not in head:
        return f"minecraft:{s}"
    return s


def _strip_props(block: str) -> str:
    return _norm_block(block).split("[", 1)[0]


def _set_grid(grid: dict[tuple[int, int, int], str], x: int, y: int, z: int, block: str) -> None:
    if len(grid) >= MAX_GENERATED_BLOCKS and (x, y, z) not in grid:
        raise ValueError(f"La operación supera el límite seguro de {MAX_GENERATED_BLOCKS} bloques.")
    grid[(int(x), int(y), int(z))] = block


def expand_primitives(ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expands high-level architectural primitives into deduplicated {x, y, z, block} placements."""
    grid: dict[tuple[int, int, int], str] = {}

    for raw in ops:
        op_type = str(raw.get("type", "")).strip().lower()
        block = _norm_block(str(raw.get("block", "minecraft:stone")))

        if op_type == "set":
            _set_grid(grid, int(raw["x"]), int(raw["y"]), int(raw["z"]), block)

        elif op_type in ("box", "hollow_box", "walls", "clear"):
            x1, y1, z1 = int(raw["x1"]), int(raw["y1"]), int(raw["z1"])
            x2, y2, z2 = int(raw["x2"]), int(raw["y2"]), int(raw["z2"])
            lx, hx = min(x1, x2), max(x1, x2)
            ly, hy = min(y1, y2), max(y1, y2)
            lz, hz = min(z1, z2), max(z1, z2)
            target = "minecraft:air" if op_type == "clear" else block
            thick = max(1, int(raw.get("wall_thickness", 1)))
            for y in range(ly, hy + 1):
                for z in range(lz, hz + 1):
                    for x in range(lx, hx + 1):
                        if op_type == "hollow_box":
                            on_shell = (
                                x - lx < thick
                                or hx - x < thick
                                or y - ly < thick
                                or hy - y < thick
                                or z - lz < thick
                                or hz - z < thick
                            )
                            if not on_shell:
                                continue
                        elif op_type == "walls":
                            on_wall = (x - lx < thick or hx - x < thick or z - lz < thick or hz - z < thick)
                            if not on_wall:
                                continue
                        _set_grid(grid, x, y, z, target)

        elif op_type in ("cylinder", "hollow_cylinder"):
            cx, cz = int(raw["cx"]), int(raw["cz"])
            y1, y2 = int(raw["y1"]), int(raw["y2"])
            ly, hy = min(y1, y2), max(y1, y2)
            r = max(1, int(raw["radius"]))
            hollow = op_type == "hollow_cylinder" or bool(raw.get("hollow", False))
            r_out = (r + 0.35) ** 2
            r_in = (max(0.0, r - 0.85)) ** 2
            for y in range(ly, hy + 1):
                for dz in range(-r, r + 1):
                    for dx in range(-r, r + 1):
                        d2 = dx * dx + dz * dz
                        if d2 <= r_out and (not hollow or d2 >= r_in):
                            _set_grid(grid, cx + dx, y, cz + dz, block)

        elif op_type in ("sphere", "dome"):
            cx, cy, cz = int(raw["cx"]), int(raw["cy"]), int(raw["cz"])
            r = max(1, int(raw["radius"]))
            hollow = bool(raw.get("hollow", op_type == "dome"))
            r_out = (r + 0.35) ** 2
            r_in = (max(0.0, r - 0.95)) ** 2
            dy_start = 0 if op_type == "dome" else -r
            for dy in range(dy_start, r + 1):
                for dz in range(-r, r + 1):
                    for dx in range(-r, r + 1):
                        d2 = dx * dx + dy * dy + dz * dz
                        if d2 <= r_out and (not hollow or d2 >= r_in):
                            _set_grid(grid, cx + dx, cy + dy, cz + dz, block)

        elif op_type == "cone":
            cx, y_base, cz = int(raw["cx"]), int(raw["y_base"]), int(raw["cz"])
            r_base = max(1, float(raw["radius"]))
            h = max(1, int(raw["height"]))
            hollow = bool(raw.get("hollow", False))
            for dy in range(h):
                frac = 1.0 - (dy / max(1, h - 1)) if h > 1 else 0.0
                cur_r = r_base * frac
                ir = int(math.ceil(cur_r))
                for dz in range(-ir, ir + 1):
                    for dx in range(-ir, ir + 1):
                        d = math.hypot(dx, dz)
                        if d <= cur_r + 0.35 and (not hollow or d >= max(0.0, cur_r - 0.9)):
                            _set_grid(grid, cx + dx, y_base + dy, cz + dz, block)

        elif op_type == "arch":
            cx, y_base, cz = int(raw["cx"]), int(raw["y_base"]), int(raw["cz"])
            axis = str(raw.get("axis", "x")).lower()
            r = max(2, int(raw["radius"]))
            thick = max(1, int(raw.get("thickness", 1)))
            depth = max(1, int(raw.get("depth", 1)))
            half_d_lo = -(depth // 2)
            half_d_hi = half_d_lo + depth - 1
            for offset in range(half_d_lo, half_d_hi + 1):
                for dy in range(0, r + thick):
                    for span in range(-(r + thick), r + thick + 1):
                        d = math.hypot(span, dy)
                        if (r - 0.5) <= d <= (r + thick - 0.2):
                            px = cx + (span if axis == "x" else offset)
                            pz = cz + (offset if axis == "x" else span)
                            _set_grid(grid, px, y_base + dy, pz, block)

        elif op_type == "gable_roof":
            x1, y_base, z1 = int(raw["x1"]), int(raw["y"]), int(raw["z1"])
            x2, z2 = int(raw["x2"]), int(raw["z2"])
            lx, hx = min(x1, x2), max(x1, x2)
            lz, hz = min(z1, z2), max(z1, z2)
            ridge_axis = str(raw.get("ridge_axis", "x")).lower()
            stair_id = _strip_props(str(raw.get("stair_block", raw.get("block", "minecraft:oak_stairs"))))
            ridge_block = _norm_block(str(raw.get("ridge_block", "minecraft:oak_planks")))
            gable_block = raw.get("gable_block")
            gable_norm = _norm_block(str(gable_block)) if gable_block else None

            if ridge_axis == "x":
                span = hz - lz + 1
                steps = span // 2
                for step in range(steps):
                    ry = y_base + step
                    z_lo = lz + step
                    z_hi = hz - step
                    for x in range(lx, hx + 1):
                        _set_grid(grid, x, ry, z_lo, f"{stair_id}[facing=south,half=bottom]")
                        _set_grid(grid, x, ry, z_hi, f"{stair_id}[facing=north,half=bottom]")
                    if gable_norm:
                        for gz in range(z_lo + 1, z_hi):
                            _set_grid(grid, lx, ry, gz, gable_norm)
                            _set_grid(grid, hx, ry, gz, gable_norm)
                if span % 2 == 1:
                    mid_z = (lz + hz) // 2
                    for x in range(lx, hx + 1):
                        _set_grid(grid, x, y_base + steps, mid_z, ridge_block)
            else:
                span = hx - lx + 1
                steps = span // 2
                for step in range(steps):
                    ry = y_base + step
                    x_lo = lx + step
                    x_hi = hx - step
                    for z in range(lz, hz + 1):
                        _set_grid(grid, x_lo, ry, z, f"{stair_id}[facing=east,half=bottom]")
                        _set_grid(grid, x_hi, ry, z, f"{stair_id}[facing=west,half=bottom]")
                    if gable_norm:
                        for gx in range(x_lo + 1, x_hi):
                            _set_grid(grid, gx, ry, lz, gable_norm)
                            _set_grid(grid, gx, ry, hz, gable_norm)
                if span % 2 == 1:
                    mid_x = (lx + hx) // 2
                    for z in range(lz, hz + 1):
                        _set_grid(grid, mid_x, y_base + steps, z, ridge_block)

        elif op_type == "spiral_staircase":
            cx, cz = int(raw["cx"]), int(raw["cz"])
            y_start, y_end = int(raw["y_start"]), int(raw["y_end"])
            ly, hy = min(y_start, y_end), max(y_start, y_end)
            r = max(2, int(raw.get("radius", 3)))
            step_block = _norm_block(str(raw.get("step_block", raw.get("block", "minecraft:oak_slab"))))
            pillar_block = _norm_block(str(raw.get("pillar_block", "minecraft:stone_brick_wall")))
            step_idx = 0
            for y in range(ly, hy + 1):
                _set_grid(grid, cx, y, cz, pillar_block)
                angle = (step_idx * 0.45)
                for sr in range(1, r + 1):
                    px = cx + int(round(math.cos(angle) * sr))
                    pz = cz + int(round(math.sin(angle) * sr))
                    _set_grid(grid, px, y, pz, step_block)
                    _set_grid(grid, px, y + 1, pz, "minecraft:air")
                    _set_grid(grid, px, y + 2, pz, "minecraft:air")
                step_idx += 1

        else:
            raise ValueError(f"Tipo de primitiva no soportado: '{op_type}'")

    return [{"x": x, "y": y, "z": z, "block": b} for (x, y, z), b in grid.items()]


def render_heightmap_png(heightmap_data: dict[str, Any], out_path: Path | None = None) -> Path:
    """Renders an annotated topographic PNG showing elevation, water, and player position."""
    heights = np.array(heightmap_data["heights"], dtype=np.int32)
    surface_blocks = heightmap_data["surface_blocks"]
    size = int(heightmap_data["size"])
    origin_x = int(heightmap_data["origin_x"])
    origin_z = int(heightmap_data["origin_z"])
    min_y = int(heightmap_data.get("min_y", 0))
    max_y = int(heightmap_data.get("max_y", 1))
    avg_y = float(heightmap_data.get("avg_y", 0.0))
    water_count = int(heightmap_data.get("water_count", 0))

    span_y = max(1, max_y - min_y)
    rgb = np.zeros((size, size, 3), dtype=np.uint8)

    for iz in range(size):
        for ix in range(size):
            bname = str(surface_blocks[iz][ix])
            h = int(heights[iz, ix])
            if bname == "unloaded":
                rgb[iz, ix] = (30, 30, 38)
            elif "water" in bname:
                rgb[iz, ix] = (46, 125, 224)
            elif "sand" in bname:
                rgb[iz, ix] = (232, 214, 152)
            elif "snow" in bname or "ice" in bname:
                rgb[iz, ix] = (235, 245, 255)
            else:
                t = max(0.0, min(1.0, (h - min_y) / span_y))
                if t < 0.5:
                    k = t * 2.0
                    r = int(52 + k * 90)
                    g = int(128 + k * 56)
                    b = int(58 + k * 24)
                else:
                    k = (t - 0.5) * 2.0
                    r = int(142 + k * 66)
                    g = int(184 - k * 20)
                    b = int(82 + k * 84)
                rgb[iz, ix] = (r, g, b)

    scale = max(6, min(12, 576 // max(1, size)))
    map_px = size * scale
    header_h = 44
    pad = 24
    canvas = Image.new("RGB", (map_px + pad * 2, map_px + header_h + pad), (18, 22, 30))
    map_img = Image.fromarray(rgb, mode="RGB").resize((map_px, map_px), Image.Resampling.NEAREST)
    canvas.paste(map_img, (pad, header_h))

    draw = ImageDraw.Draw(canvas)
    title = (
        f"Terreno {size}x{size} | Y: {min_y}..{max_y} (media {avg_y}) | "
        f"Agua: {water_count} | Origen ({origin_x}, {origin_z})"
    )
    draw.text((pad, 14), title, fill=(140, 235, 220))

    for step in range(0, size, max(8, size // 6)):
        px = pad + step * scale
        py = header_h + step * scale
        draw.line([(px, header_h), (px, header_h + map_px)], fill=(255, 255, 255), width=1)
        draw.line([(pad, py), (pad + map_px, py)], fill=(255, 255, 255), width=1)

    player_x = int(heightmap_data.get("player_x", origin_x + size // 2))
    player_z = int(heightmap_data.get("player_z", origin_z + size // 2))
    pix_x = pad + (player_x - origin_x) * scale + scale // 2
    pix_z = header_h + (player_z - origin_z) * scale + scale // 2
    if pad <= pix_x <= pad + map_px and header_h <= pix_z <= header_h + map_px:
        draw.ellipse([(pix_x - 6, pix_z - 6), (pix_x + 6, pix_z + 6)], fill=(255, 68, 68), outline=(255, 255, 255))

    if out_path is None:
        SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        out_path = SCREENSHOTS_DIR / f"terrain_cx{heightmap_data['cx']}_cz{heightmap_data['cz']}.png"
    else:
        out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    return out_path


def build_terrain_path(
    heightmap_data: dict[str, Any],
    waypoints: list[tuple[int, int]],
    width: int = 3,
    material: str = "minecraft:cobblestone",
    border_material: str | None = "minecraft:oak_fence",
    lantern_interval: int = 8,
) -> list[dict[str, Any]]:
    """Generates an organic GDMC-style road/bridge hugging the scanned terrain heightmap."""
    if len(waypoints) < 2:
        raise ValueError("Se necesitan al menos 2 puntos [x, z] para trazar un camino.")
    heights = heightmap_data["heights"]
    surface_blocks = heightmap_data["surface_blocks"]
    origin_x = int(heightmap_data["origin_x"])
    origin_z = int(heightmap_data["origin_z"])
    size = int(heightmap_data["size"])
    grid: dict[tuple[int, int, int], str] = {}
    road_mat = _norm_block(material)
    border_mat = _norm_block(border_material) if border_material else None
    half_w = max(0, (int(width) - 1) // 2)

    centerline: list[tuple[int, int]] = []
    for i in range(len(waypoints) - 1):
        x0, z0 = int(waypoints[i][0]), int(waypoints[i][1])
        x1, z1 = int(waypoints[i + 1][0]), int(waypoints[i + 1][1])
        steps = max(1, int(math.ceil(math.hypot(x1 - x0, z1 - z0))))
        for s in range(steps + 1):
            t = s / steps
            pt = (int(round(x0 + (x1 - x0) * t)), int(round(z0 + (z1 - z0) * t)))
            if not centerline or centerline[-1] != pt:
                centerline.append(pt)

    for idx, (cx, cz) in enumerate(centerline):
        ix = cx - origin_x
        iz = cz - origin_z
        if not (0 <= ix < size and 0 <= iz < size):
            continue
        surf_y = int(heights[iz][ix])
        is_water = "water" in str(surface_blocks[iz][ix])
        deck_y = surf_y + (1 if is_water else 0)
        for ox in range(-half_w, half_w + 1):
            for oz in range(-half_w, half_w + 1):
                _set_grid(grid, cx + ox, deck_y, cz + oz, road_mat)
                for clear_dy in (1, 2, 3):
                    _set_grid(grid, cx + ox, deck_y + clear_dy, cz + oz, "minecraft:air")
        if border_mat and is_water:
            _set_grid(grid, cx, deck_y + 1, cz, border_mat)
        if lantern_interval > 0 and idx % lantern_interval == 0:
            side_x = cx + half_w + 1
            _set_grid(grid, side_x, deck_y + 1, cz, "minecraft:oak_fence")
            _set_grid(grid, side_x, deck_y + 2, cz, "minecraft:oak_fence")
            _set_grid(grid, side_x, deck_y + 3, cz, "minecraft:lantern")

    return [{"x": x, "y": y, "z": z, "block": b} for (x, y, z), b in grid.items()]


def save_blueprint(
    name: str,
    palette: list[str],
    blocks: list[list[int]],
    bounds: dict[str, int],
) -> Path:
    """Saves a scanned region into blueprints/<name>.json using relative [dx, dy, dz, palette_idx]."""
    safe = re.sub(r"[^a-zA-Z0-9_\-]", "_", name.strip()).strip("_") or "blueprint"
    BLUEPRINTS_DIR.mkdir(parents=True, exist_ok=True)
    path = BLUEPRINTS_DIR / f"{safe}.json"
    doc = {
        "name": safe,
        "size": {
            "dx": bounds["max_x"] - bounds["min_x"] + 1,
            "dy": bounds["max_y"] - bounds["min_y"] + 1,
            "dz": bounds["max_z"] - bounds["min_z"] + 1,
        },
        "palette": palette,
        "blocks": blocks,
    }
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return path


def _rotate_facing_props(block_spec: str, steps_90: int) -> str:
    if steps_90 == 0 or "facing=" not in block_spec:
        return block_spec
    match = re.search(r"facing=(north|south|east|west)", block_spec)
    if not match:
        return block_spec
    cur = match.group(1)
    for _ in range(steps_90):
        cur = _FACING_ROT_90[cur]
    return block_spec[: match.start(1)] + cur + block_spec[match.end(1) :]


def load_and_place_blueprint(
    name: str,
    anchor_x: int,
    anchor_y: int,
    anchor_z: int,
    rotate_deg: int = 0,
    include_air: bool = False,
) -> tuple[list[dict[str, Any]], Path]:
    """Loads a saved JSON blueprint and transforms it into world coordinates."""
    safe = re.sub(r"[^a-zA-Z0-9_\-]", "_", name.strip()).strip("_") or "blueprint"
    path = BLUEPRINTS_DIR / f"{safe}.json"
    if not path.is_file():
        raise FileNotFoundError(f"No existe el plano '{safe}' en {BLUEPRINTS_DIR}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    palette: list[str] = doc["palette"]
    raw_blocks: list[list[int]] = doc["blocks"]
    steps_90 = (int(rotate_deg) // 90) % 4

    placed: list[dict[str, Any]] = []
    for dx, dy, dz, pidx in raw_blocks:
        spec = palette[pidx]
        if not include_air and spec == "minecraft:air":
            continue
        rx, rz = dx, dz
        for _ in range(steps_90):
            rx, rz = -rz, rx
        placed.append(
            {
                "x": anchor_x + rx,
                "y": anchor_y + dy,
                "z": anchor_z + rz,
                "block": _rotate_facing_props(spec, steps_90),
            }
        )
    return placed, path


_MC_COLOR_PALETTE: list[tuple[str, tuple[int, int, int]]] = [
    ("minecraft:white_concrete", (207, 213, 214)),
    ("minecraft:light_gray_concrete", (125, 125, 115)),
    ("minecraft:gray_concrete", (54, 57, 61)),
    ("minecraft:black_concrete", (8, 10, 15)),
    ("minecraft:red_concrete", (142, 32, 32)),
    ("minecraft:orange_concrete", (224, 97, 0)),
    ("minecraft:yellow_concrete", (240, 175, 21)),
    ("minecraft:lime_concrete", (94, 168, 24)),
    ("minecraft:green_concrete", (73, 91, 36)),
    ("minecraft:cyan_concrete", (21, 119, 136)),
    ("minecraft:light_blue_concrete", (35, 137, 198)),
    ("minecraft:blue_concrete", (44, 46, 143)),
    ("minecraft:purple_concrete", (100, 31, 156)),
    ("minecraft:magenta_concrete", (169, 48, 159)),
    ("minecraft:pink_concrete", (213, 101, 142)),
    ("minecraft:brown_concrete", (96, 59, 31)),
    ("minecraft:quartz_block", (235, 229, 222)),
    ("minecraft:gold_block", (246, 208, 61)),
    ("minecraft:copper_block", (192, 107, 79)),
    ("minecraft:oxidized_copper", (82, 162, 132)),
    ("minecraft:iron_block", (220, 220, 220)),
    ("minecraft:amethyst_block", (133, 97, 191)),
    ("minecraft:lapis_block", (30, 67, 140)),
    ("minecraft:emerald_block", (42, 203, 87)),
    ("minecraft:stone_bricks", (122, 121, 122)),
    ("minecraft:deepslate_bricks", (70, 70, 71)),
    ("minecraft:blackstone", (42, 35, 40)),
    ("minecraft:oak_planks", (162, 130, 78)),
    ("minecraft:spruce_planks", (114, 84, 48)),
    ("minecraft:sea_lantern", (172, 199, 190)),
    ("minecraft:glowstone", (171, 131, 84)),
    ("minecraft:magma_block", (142, 63, 31)),
]


def _closest_mc_block_for_rgb(rgb: tuple[float, float, float]) -> str:
    r, g, b = (max(0.0, min(1.0, float(c))) * 255.0 for c in rgb)
    best_block = "minecraft:stone_bricks"
    best_dist = float("inf")
    for block_id, (pr, pg, pb) in _MC_COLOR_PALETTE:
        d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
        if d < best_dist:
            best_dist = d
            best_block = block_id
    return best_block


def _parse_mtl_full(mtl_path: Path) -> tuple[dict[str, str], dict[str, np.ndarray]]:
    if not mtl_path.is_file():
        return {}, {}
    raw_colors: dict[str, dict[str, tuple[float, float, float]]] = {}
    raw_maps: dict[str, str] = {}
    cur_name: str | None = None
    for line in mtl_path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        cmd = parts[0].lower()
        if cmd == "newmtl" and len(parts) >= 2:
            cur_name = s[len("newmtl") :].strip()
            raw_colors[cur_name] = {}
        elif cur_name and cmd in ("kd", "ke") and len(parts) >= 4:
            raw_colors[cur_name][cmd] = (float(parts[1]), float(parts[2]), float(parts[3]))
        elif cur_name and cmd == "map_kd" and len(parts) >= 2:
            raw_maps[cur_name] = s.split(None, 1)[1].strip().strip('"')

    resolved: dict[str, str] = {}
    textures: dict[str, np.ndarray] = {}
    for mat_name, props in raw_colors.items():
        tex_rel = raw_maps.get(mat_name)
        if tex_rel:
            tex_path = Path(tex_rel) if Path(tex_rel).is_absolute() else (mtl_path.parent / tex_rel)
            if tex_path.is_file():
                try:
                    textures[mat_name] = np.array(Image.open(tex_path).convert("RGB"), dtype=np.uint8)
                except Exception:
                    pass
        if mat_name.startswith("mc_"):
            resolved[mat_name] = _norm_block(mat_name[3:])
            continue
        ke = props.get("ke")
        if ke and max(ke) > 0.35:
            resolved[mat_name] = "minecraft:sea_lantern" if ke[2] >= ke[0] else "minecraft:glowstone"
            continue
        kd = props.get("kd")
        if kd:
            resolved[mat_name] = _closest_mc_block_for_rgb(kd)
    return resolved, textures


def _parse_mtl_colors(mtl_path: Path) -> dict[str, str]:
    resolved, _ = _parse_mtl_full(mtl_path)
    return resolved


def voxelize_obj(
    obj_path: str | Path,
    target_height: int = 16,
    block: str = "minecraft:stone_bricks",
    anchor_x: int = 0,
    anchor_y: int = 0,
    anchor_z: int = 0,
    hollow: bool = True,
    use_mtl_colors: bool = True,
    center_xz: bool = True,
    rotate_deg: int = 0,
) -> list[dict[str, Any]]:
    """Parses a Wavefront .obj (+ .mtl colors and map_Kd UV textures) and voxelizes it into Minecraft blocks."""
    path = Path(obj_path)
    if not path.is_file():
        raise FileNotFoundError(f"Archivo .obj no encontrado: {path}")

    default_block = _norm_block(block)
    mtl_map: dict[str, str] = {}
    tex_map: dict[str, np.ndarray] = {}
    active_mat = ""
    verts: list[tuple[float, float, float]] = []
    uvs: list[tuple[float, float]] = []
    faces: list[tuple[int, int, int, int | None, int | None, int | None, str]] = []

    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if use_mtl_colors and s.startswith("mtllib "):
            mtl_rel = s[len("mtllib ") :].strip()
            res_colors, res_tex = _parse_mtl_full(path.parent / mtl_rel)
            mtl_map.update(res_colors)
            tex_map.update(res_tex)
        elif use_mtl_colors and s.startswith("usemtl "):
            active_mat = s[len("usemtl ") :].strip()
        elif s.startswith("v "):
            parts = s.split()
            if len(parts) >= 4:
                verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
        elif s.startswith("vt "):
            parts = s.split()
            if len(parts) >= 3:
                uvs.append((float(parts[1]), float(parts[2])))
        elif s.startswith("f "):
            v_idxs: list[int] = []
            t_idxs: list[int | None] = []
            for tok in s.split()[1:]:
                comps = tok.split("/")
                vi = int(comps[0])
                v_idxs.append(vi - 1 if vi > 0 else len(verts) + vi)
                if len(comps) >= 2 and comps[1]:
                    ti = int(comps[1])
                    t_idxs.append(ti - 1 if ti > 0 else len(uvs) + ti)
                else:
                    t_idxs.append(None)
            for k in range(1, len(v_idxs) - 1):
                faces.append((v_idxs[0], v_idxs[k], v_idxs[k + 1], t_idxs[0], t_idxs[k], t_idxs[k + 1], active_mat))

    if not verts or not faces:
        raise ValueError("El archivo .obj no contiene vértices o caras válidas.")

    arr = np.array(verts, dtype=np.float64)
    vmin = arr.min(axis=0)
    vmax = arr.max(axis=0)
    height = max(1e-6, float(vmax[1] - vmin[1]))
    h_blocks = max(2, min(48, int(target_height)))
    scale = (h_blocks - 1) / height
    scaled = (arr - vmin) * scale
    if center_xz:
        cx_mid = (float(scaled[:, 0].min()) + float(scaled[:, 0].max())) / 2.0
        cz_mid = (float(scaled[:, 2].min()) + float(scaled[:, 2].max())) / 2.0
        scaled[:, 0] -= cx_mid
        scaled[:, 2] -= cz_mid

    voxel_map: dict[tuple[int, int, int], str] = {}
    for i0, i1, i2, t0, t1, t2, mat_name in faces:
        p0, p1, p2 = scaled[i0], scaled[i1], scaled[i2]
        tex_arr = tex_map.get(mat_name) if use_mtl_colors else None
        has_uv = tex_arr is not None and t0 is not None and t1 is not None and t2 is not None and uvs
        uv0 = uvs[t0] if has_uv else (0.0, 0.0)
        uv1 = uvs[t1] if has_uv else (0.0, 0.0)
        uv2 = uvs[t2] if has_uv else (0.0, 0.0)
        face_block = mtl_map.get(mat_name, default_block) if use_mtl_colors else default_block

        edge_max = max(
            float(np.linalg.norm(p1 - p0)),
            float(np.linalg.norm(p2 - p0)),
            float(np.linalg.norm(p2 - p1)),
        )
        steps = max(2, min(96, int(math.ceil(edge_max * 2.5))))
        u = np.linspace(0.0, 1.0, steps)
        for ui in u:
            w_vals = np.linspace(0.0, 1.0 - ui, max(1, int(math.ceil(steps * (1.0 - ui)))))
            for wi in w_vals:
                pt = p0 + ui * (p1 - p0) + wi * (p2 - p0)
                key = (int(round(pt[0])), int(round(pt[1])), int(round(pt[2])))
                sampled_block = face_block
                if has_uv and tex_arr is not None:
                    tu = uv0[0] + ui * (uv1[0] - uv0[0]) + wi * (uv2[0] - uv0[0])
                    tv = uv0[1] + ui * (uv1[1] - uv0[1]) + wi * (uv2[1] - uv0[1])
                    th, tw, _ = tex_arr.shape
                    px = min(tw - 1, max(0, int((tu % 1.0) * (tw - 1))))
                    py = min(th - 1, max(0, int((1.0 - (tv % 1.0)) * (th - 1))))
                    rgb_u8 = tex_arr[py, px]
                    sampled_block = _closest_mc_block_for_rgb((rgb_u8[0] / 255.0, rgb_u8[1] / 255.0, rgb_u8[2] / 255.0))
                if len(voxel_map) < MAX_GENERATED_BLOCKS or key in voxel_map:
                    voxel_map[key] = sampled_block
                else:
                    break
            if len(voxel_map) >= MAX_GENERATED_BLOCKS:
                break

    if hollow and len(voxel_map) > 27:
        voxel_map = {
            (vx, vy, vz): b
            for (vx, vy, vz), b in voxel_map.items()
            if any(
                (vx + dx, vy + dy, vz + dz) not in voxel_map
                for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
            )
        }

    steps_90 = (int(rotate_deg) // 90) % 4
    result: list[dict[str, Any]] = []
    for (vx, vy, vz), b in sorted(voxel_map.items()):
        rx, rz = vx, vz
        for _ in range(steps_90):
            rx, rz = -rz, rx
        result.append({"x": anchor_x + rx, "y": anchor_y + vy, "z": anchor_z + rz, "block": b})
    return result
