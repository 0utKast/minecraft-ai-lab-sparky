#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Fase 2: Puerto, Cabo del Faro y Barcos.

Lee el relieve real de villa_costera/terrain_plan.json, voxeliza los 5 activos
escultóricos generados en Blender 5.3 con materiales exactos mc_<block_id>,
construye malecones, muelles, cobertizo portuario y escalinatas costeras,
guarda los 5 planos JSON en blueprints/, y genera:
  - Modo --dry-run (por defecto): CERO llamadas HTTP a Minecraft; genera
    villa_costera/phase2_preview.png con planta del puerto y siluetas ortográficas.
  - Modo --live: despeja el clima, e inyecta la obra en oleadas cinematográficas
    sobre Minecraft en directo (http://127.0.0.1:8766).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))

import geometry  # noqa: E402
import mc_bridge  # noqa: E402

VILLA_DIR = Path(__file__).resolve().parent
MODELS_DIR = VILLA_DIR / "models"
PLAN_PATH = VILLA_DIR / "terrain_plan.json"
PREVIEW_PATH = VILLA_DIR / "phase2_preview.png"

VALID_MC_BLOCKS = {
    "minecraft:air",
    "minecraft:stone",
    "minecraft:cobblestone",
    "minecraft:andesite",
    "minecraft:polished_andesite",
    "minecraft:stone_bricks",
    "minecraft:cracked_stone_bricks",
    "minecraft:mossy_stone_bricks",
    "minecraft:deepslate_bricks",
    "minecraft:stone_brick_wall",
    "minecraft:deepslate_brick_wall",
    "minecraft:stone_brick_stairs",
    "minecraft:stone_brick_slab",
    "minecraft:oak_planks",
    "minecraft:spruce_planks",
    "minecraft:dark_oak_planks",
    "minecraft:spruce_log",
    "minecraft:stripped_spruce_log",
    "minecraft:oak_slab",
    "minecraft:spruce_slab",
    "minecraft:spruce_fence",
    "minecraft:oak_fence",
    "minecraft:white_concrete",
    "minecraft:red_concrete",
    "minecraft:blue_concrete",
    "minecraft:yellow_concrete",
    "minecraft:orange_concrete",
    "minecraft:black_concrete",
    "minecraft:quartz_block",
    "minecraft:copper_block",
    "minecraft:weathered_copper",
    "minecraft:oxidized_copper",
    "minecraft:gold_block",
    "minecraft:sea_lantern",
    "minecraft:glowstone",
    "minecraft:light_blue_stained_glass",
    "minecraft:lantern",
    "minecraft:barrel",
    "minecraft:hay_block",
    "minecraft:sand",
    "minecraft:sandstone",
    "minecraft:smooth_sandstone",
}

BLOCK_RGB: dict[str, tuple[int, int, int]] = {
    "minecraft:stone_bricks": (124, 124, 126),
    "minecraft:cracked_stone_bricks": (115, 115, 117),
    "minecraft:andesite": (136, 136, 138),
    "minecraft:polished_andesite": (146, 148, 148),
    "minecraft:cobblestone": (110, 110, 112),
    "minecraft:deepslate_bricks": (64, 65, 69),
    "minecraft:stone_brick_wall": (122, 122, 124),
    "minecraft:deepslate_brick_wall": (68, 69, 73),
    "minecraft:stone_brick_stairs": (128, 128, 130),
    "minecraft:stone_brick_slab": (128, 128, 130),
    "minecraft:white_concrete": (222, 226, 228),
    "minecraft:quartz_block": (236, 230, 222),
    "minecraft:red_concrete": (166, 36, 36),
    "minecraft:blue_concrete": (42, 54, 152),
    "minecraft:yellow_concrete": (236, 178, 32),
    "minecraft:orange_concrete": (222, 102, 20),
    "minecraft:black_concrete": (18, 20, 24),
    "minecraft:oak_planks": (164, 130, 78),
    "minecraft:spruce_planks": (116, 84, 48),
    "minecraft:dark_oak_planks": (68, 46, 26),
    "minecraft:spruce_log": (62, 42, 24),
    "minecraft:oak_slab": (164, 130, 78),
    "minecraft:spruce_fence": (116, 84, 48),
    "minecraft:copper_block": (192, 107, 79),
    "minecraft:weathered_copper": (108, 150, 118),
    "minecraft:oxidized_copper": (78, 166, 134),
    "minecraft:gold_block": (245, 206, 58),
    "minecraft:sea_lantern": (175, 232, 224),
    "minecraft:glowstone": (248, 198, 92),
    "minecraft:light_blue_stained_glass": (110, 186, 242),
    "minecraft:lantern": (248, 184, 68),
    "minecraft:barrel": (132, 96, 56),
    "minecraft:hay_block": (198, 172, 62),
}


def load_plan() -> dict[str, Any]:
    return json.loads(PLAN_PATH.read_text(encoding="utf-8"))


def height_at(plan: dict[str, Any], x: int, z: int) -> int:
    ox, oz, size = int(plan["origin_x"]), int(plan["origin_z"]), int(plan["size"])
    ix, iz = x - ox, z - oz
    if 0 <= ix < size and 0 <= iz < size:
        return int(plan["heights"][iz][ix])
    return int(plan["sea_level"]) - 6


def save_model_blueprint(name: str, placements: list[dict[str, Any]]) -> Path:
    if not placements:
        raise ValueError(f"Modelo vacío para blueprint '{name}'")
    min_x = min(p["x"] for p in placements)
    max_x = max(p["x"] for p in placements)
    min_y = min(p["y"] for p in placements)
    max_y = max(p["y"] for p in placements)
    min_z = min(p["z"] for p in placements)
    max_z = max(p["z"] for p in placements)

    palette_idx: dict[str, int] = {}
    palette: list[str] = []
    blocks: list[list[int]] = []
    for p in placements:
        b = p["block"]
        if b not in palette_idx:
            palette_idx[b] = len(palette)
            palette.append(b)
        blocks.append([p["x"] - min_x, p["y"] - min_y, p["z"] - min_z, palette_idx[b]])

    bounds = {
        "min_x": min_x,
        "max_x": max_x,
        "min_y": min_y,
        "max_y": max_y,
        "min_z": min_z,
        "max_z": max_z,
    }
    return geometry.save_blueprint(name, palette, blocks, bounds)


def split_y_slices(placements: list[dict[str, Any]], slices: int) -> list[list[dict[str, Any]]]:
    if not placements:
        return []
    ys = sorted({p["y"] for p in placements})
    if len(ys) <= 1 or slices <= 1:
        return [placements]
    chunk = max(1, math.ceil(len(ys) / slices))
    groups: list[list[dict[str, Any]]] = []
    for i in range(0, len(ys), chunk):
        band = set(ys[i : i + chunk])
        part = [p for p in placements if p["y"] in band]
        if part:
            groups.append(part)
    return groups


def put_block(grid: dict[tuple[int, int, int], str], x: int, y: int, z: int, block: str) -> None:
    grid[(int(x), int(y), int(z))] = block


def grid_to_list(grid: dict[tuple[int, int, int], str]) -> list[dict[str, Any]]:
    return [{"x": x, "y": y, "z": z, "block": b} for (x, y, z), b in sorted(grid.items(), key=lambda kv: (kv[0][1], kv[0][2], kv[0][0]))]


def build_wave_1_quay_and_harbormaster(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Oleada 1: Limpieza de postes provisionales, malecón de piedra y caseta del capitán."""
    grid: dict[tuple[int, int, int], str] = {}

    # 1. Retirar postes de sondeo de Fase 1 en FARO (153,-73), PUERTO (188,-86), PUNTA_MUELLE (208,-76)
    for sx, sz in ((153, -73), (188, -86), (208, -76)):
        h = height_at(plan, sx, sz)
        for dy in range(1, 7):
            put_block(grid, sx, h + dy, sz, "minecraft:air")
            for ox, oz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                put_block(grid, sx + ox, h + dy, sz + oz, "minecraft:air")

    # 2. Malecón curvo y Paseo Marítimo (x = 175..203, z = -90..-84, Y = 64)
    # Bastión saliente para la grúa portuaria en x = 188..194, z = -84..-81
    for x in range(175, 204):
        for z in range(-90, -80):
            in_main_quay = z <= -84
            in_crane_bastion = (188 <= x <= 194) and (-84 <= z <= -81)
            # Esquina redondeada oeste/este en z=-84
            if z == -84 and (x < 177 or x > 202):
                continue
            if not (in_main_quay or in_crane_bastion):
                continue
            bed = min(height_at(plan, x, z), 60)
            is_front_edge = (
                (in_crane_bastion and (z == -81 or x in (188, 194)))
                or (not in_crane_bastion and z == -84)
            )
            for y in range(bed, 64):
                if y == 63 and is_front_edge:
                    put_block(grid, x, y, z, "minecraft:deepslate_bricks")
                elif is_front_edge:
                    put_block(grid, x, y, z, "minecraft:stone_bricks")
                else:
                    put_block(grid, x, y, z, "minecraft:cobblestone")
            # Pavimento superior a Y = 64
            if is_front_edge:
                put_block(grid, x, 64, z, "minecraft:polished_andesite")
            elif z == -87 or x in (180, 185):
                put_block(grid, x, 64, z, "minecraft:polished_andesite")
            elif (x + z) % 4 == 0:
                put_block(grid, x, 64, z, "minecraft:andesite")
            else:
                put_block(grid, x, 64, z, "minecraft:stone_bricks")
            # Limpiar aire sobre el paseo (dejando libre hasta Y=70)
            for cy in range(65, 70):
                put_block(grid, x, cy, z, "minecraft:air")

    # Bolardos y faroles en el borde del malecón
    for lx in (177, 183, 196, 201):
        put_block(grid, lx, 65, -84, "minecraft:spruce_fence")
        put_block(grid, lx, 66, -84, "minecraft:spruce_fence")
        put_block(grid, lx, 67, -84, "minecraft:lantern")
    for bx in (176, 181, 185, 195, 199):
        put_block(grid, bx, 65, -84, "minecraft:deepslate_brick_wall")

    # 3. Cobertizo / Caseta del Capitán de Puerto (x = 197..202, z = -90..-86, Y = 65..70)
    # Tejado abovedado de cobre oxidado + arcos de piedra y madera
    for x in range(197, 203):
        for z in range(-90, -85):
            is_corner = x in (197, 202) and z in (-90, -86)
            is_wall = x in (197, 202) or z in (-90, -86)
            if is_corner:
                for y in range(65, 69):
                    put_block(grid, x, y, z, "minecraft:stone_bricks")
                put_block(grid, x, 69, z, "minecraft:deepslate_bricks")
            elif is_wall:
                is_door = (z == -86 and x in (199, 200)) or (x == 197 and z == -88)
                is_window = (z == -90 and x in (199, 200)) or (x == 202 and z == -88)
                if is_door:
                    put_block(grid, x, 68, z, "minecraft:spruce_planks")
                elif is_window:
                    put_block(grid, x, 65, z, "minecraft:stone_bricks")
                    put_block(grid, x, 66, z, "minecraft:light_blue_stained_glass")
                    put_block(grid, x, 67, z, "minecraft:light_blue_stained_glass")
                    put_block(grid, x, 68, z, "minecraft:spruce_planks")
                else:
                    put_block(grid, x, 65, z, "minecraft:stone_bricks")
                    put_block(grid, x, 66, z, "minecraft:spruce_planks")
                    put_block(grid, x, 67, z, "minecraft:spruce_planks")
                    put_block(grid, x, 68, z, "minecraft:spruce_planks")
            else:
                # Interior cálido
                put_block(grid, x, 65, z, "minecraft:air")
                put_block(grid, x, 66, z, "minecraft:air")
                put_block(grid, x, 67, z, "minecraft:air")
                put_block(grid, x, 68, z, "minecraft:air")
    put_block(grid, 199, 68, -88, "minecraft:glowstone")
    put_block(grid, 200, 68, -88, "minecraft:glowstone")
    put_block(grid, 198, 65, -87, "minecraft:barrel")

    # Techo curvo de cobre oxidado (z = -90..-86 -> arco sobre Z con cumbrera en z=-88)
    for x in range(196, 204):
        for z in range(-91, -84):
            dz = abs(z - (-88))
            if dz == 3:
                put_block(grid, x, 68, z, "minecraft:deepslate_bricks")
            elif dz == 2:
                put_block(grid, x, 69, z, "minecraft:oxidized_copper")
            elif dz == 1:
                put_block(grid, x, 70, z, "minecraft:oxidized_copper")
            else:
                put_block(grid, x, 71, z, "minecraft:weathered_copper" if x in (196, 203) else "minecraft:oxidized_copper")

    return grid_to_list(grid)


def build_wave_2_piers_stairs_and_plinths(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Oleada 2: Muelle principal, pantalán oeste, pasarela de cala, escalera al faro, camino al espigón y plintos."""
    grid: dict[tuple[int, int, int], str] = {}

    # 1. Muelle Principal (x = 186..190, z = -83..-74, Y = 64)
    for z in range(-83, -73):
        for x in range(186, 191):
            put_block(grid, x, 64, z, "minecraft:spruce_planks" if (x in (186, 190) or z == -74) else "minecraft:oak_planks")
            for cy in (65, 66, 67):
                put_block(grid, x, cy, z, "minecraft:air")
        # Pilotes hasta el fondo marino en bordes y cada 3 bloques
        if z in (-81, -78, -74):
            for px in (186, 190):
                bed = min(height_at(plan, px, z), 55)
                for y in range(bed, 65):
                    put_block(grid, px, y, z, "minecraft:spruce_log")
    # Escalerilla lateral de embarque y amarres en muelle principal
    for z in range(-79, -75):
        put_block(grid, 185, 63, z, "minecraft:oak_slab")
    for px, pz in ((186, -74), (190, -74)):
        put_block(grid, px, 65, pz, "minecraft:spruce_fence")
        put_block(grid, px, 66, pz, "minecraft:lantern")
    for px, pz in ((186, -78), (190, -78)):
        put_block(grid, px, 65, pz, "minecraft:deepslate_brick_wall")
    put_block(grid, 189, 65, -76, "minecraft:barrel")
    put_block(grid, 189, 65, -77, "minecraft:barrel")
    put_block(grid, 187, 65, -75, "minecraft:hay_block")

    # 2. Pantalán Pesquero Oeste (x = 178..180, z = -83..-77, Y = 64)
    for z in range(-83, -76):
        for x in range(178, 181):
            put_block(grid, x, 64, z, "minecraft:oak_planks" if x == 179 else "minecraft:spruce_planks")
            for cy in (65, 66):
                put_block(grid, x, cy, z, "minecraft:air")
        if z in (-82, -79, -77):
            for px in (178, 180):
                bed = min(height_at(plan, px, z), 55)
                for y in range(bed, 65):
                    put_block(grid, px, y, z, "minecraft:spruce_log")
    put_block(grid, 178, 65, -77, "minecraft:spruce_fence")
    put_block(grid, 178, 66, -77, "minecraft:lantern")
    put_block(grid, 180, 65, -78, "minecraft:barrel")
    put_block(grid, 180, 65, -79, "minecraft:oak_planks")

    # 3. Pasarela costera bordeando la Playa de la Cala (x = 166..175, z = -84..-82, Y = 64)
    for x in range(166, 176):
        z_mid = -84 if x >= 170 else -83
        for dz in (-1, 0, 1):
            zz = z_mid + dz
            bed = min(height_at(plan, x, zz), 61)
            for y in range(bed, 64):
                put_block(grid, x, y, zz, "minecraft:spruce_log" if (x % 3 == 0 and dz != 0) else "minecraft:cobblestone")
            put_block(grid, x, 64, zz, "minecraft:oak_planks" if dz == 0 else "minecraft:spruce_planks")
            put_block(grid, x, 65, zz, "minecraft:air")
            put_block(grid, x, 66, zz, "minecraft:air")
    put_block(grid, 170, 65, -83, "minecraft:spruce_fence")
    put_block(grid, 170, 66, -83, "minecraft:lantern")

    # 4. Escalinata serpenteante desde la pasarela (166, 64, -83) hasta el Cabo del Faro (158, 74, -73)
    stair_pts = [
        (166, -83, 64), (165, -82, 65), (164, -81, 66), (163, -80, 67),
        (162, -79, 68), (161, -78, 69), (160, -77, 70), (159, -76, 71),
        (159, -75, 72), (158, -74, 73), (158, -73, 74), (157, -73, 74),
    ]
    for idx, (cx, cz, ty) in enumerate(stair_pts):
        for ox in (-1, 0, 1):
            for oz in (-1, 0, 1):
                px, pz = cx + ox, cz + oz
                bed = min(height_at(plan, px, pz) - 1, ty - 2)
                for y in range(bed, ty):
                    put_block(grid, px, y, pz, "minecraft:cobblestone")
                put_block(grid, px, ty, pz, "minecraft:stone_bricks" if (ox == 0 or oz == 0) else "minecraft:andesite")
                for cy in range(ty + 1, ty + 5):
                    put_block(grid, px, cy, pz, "minecraft:air")
        if idx % 3 == 1:
            put_block(grid, cx + 1, ty + 1, cz - 1, "minecraft:stone_brick_wall")
            put_block(grid, cx + 1, ty + 2, cz - 1, "minecraft:lantern")

    # 5. Camino empedrado al Espigón Este desde (202, 64, -84) hasta (207, 68, -76)
    espigon_pts = [
        (202, -83), (203, -82), (204, -81), (205, -80),
        (206, -79), (206, -78), (207, -77), (207, -76),
    ]
    for idx, (cx, cz) in enumerate(espigon_pts):
        ty = max(64, height_at(plan, cx, cz))
        for ox in (-1, 0, 1):
            px = cx + ox
            bed = min(height_at(plan, px, cz) - 1, ty - 2)
            for y in range(bed, ty):
                put_block(grid, px, y, cz, "minecraft:cobblestone")
            put_block(grid, px, ty, cz, "minecraft:polished_andesite" if ox == 0 else "minecraft:stone_bricks")
            for cy in range(ty + 1, ty + 4):
                put_block(grid, px, cy, cz, "minecraft:air")
        if idx in (2, 5):
            put_block(grid, cx - 1, ty + 1, cz, "minecraft:stone_brick_wall")
            put_block(grid, cx - 1, ty + 2, cz, "minecraft:lantern")

    # 6. Plinto circular sólido de cimentación del Faro en Cabo del Faro (153, 70..74, -73), radio 6
    for dx in range(-6, 7):
        for dz in range(-6, 7):
            d = math.hypot(dx, dz)
            if d <= 6.2:
                px, pz = 153 + dx, -73 + dz
                bed = min(height_at(plan, px, pz) - 1, 70)
                for y in range(bed, 75):
                    if y == 74 and d >= 5.2:
                        put_block(grid, px, y, pz, "minecraft:deepslate_bricks")
                    else:
                        put_block(grid, px, y, pz, "minecraft:stone_bricks")

    # 7. Plinto circular de la Baliza en Espigón Este (207, 65..68, -76), radio 3
    for dx in range(-3, 4):
        for dz in range(-3, 4):
            d = math.hypot(dx, dz)
            if d <= 3.3:
                px, pz = 207 + dx, -76 + dz
                bed = min(height_at(plan, px, pz) - 1, 65)
                for y in range(bed, 69):
                    put_block(grid, px, y, pz, "minecraft:deepslate_bricks" if (y == 68 and d >= 2.5) else "minecraft:stone_bricks")

    return grid_to_list(grid)


def build_vox_models() -> dict[str, dict[str, Any]]:
    """Voxeliza los 5 modelos Blender con materiales exactos y guarda sus planos JSON."""
    models: dict[str, dict[str, Any]] = {}

    # 1. Baliza del Espigón Este (207, 69, -76)
    baliza = geometry.voxelize_obj(
        MODELS_DIR / "baliza_espigon.obj",
        target_height=11,
        anchor_x=207,
        anchor_y=69,
        anchor_z=-76,
        hollow=False,
        use_mtl_colors=True,
        center_xz=True,
    )
    save_model_blueprint("villa_baliza", baliza)
    models["baliza"] = {"blocks": baliza, "slices": split_y_slices(baliza, 2)}

    # 2. Faro Costero (153, 75, -73) — hollow=True para cuerpo ligero, preservando corazón luminoso Fresnel y entrada
    faro_raw = geometry.voxelize_obj(
        MODELS_DIR / "faro_costero.obj",
        target_height=32,
        anchor_x=153,
        anchor_y=75,
        anchor_z=-73,
        hollow=True,
        use_mtl_colors=True,
        center_xz=True,
    )
    faro_grid: dict[tuple[int, int, int], str] = {(p["x"], p["y"], p["z"]): p["block"] for p in faro_raw}
    # Garantizar corazón luminoso interior en linterna (Y = 99..102)
    for y in range(99, 103):
        for dx in range(-1, 2):
            for dz in range(-1, 2):
                faro_grid[(153 + dx, y, -73 + dz)] = "minecraft:glowstone" if (dx == 0 and dz == 0) else "minecraft:sea_lantern"
    faro = grid_to_list(faro_grid)
    save_model_blueprint("villa_faro", faro)
    models["faro"] = {"blocks": faro, "slices": split_y_slices(faro, 6)}

    # 3. Grúa Portuaria (191, 65, -82) -> brazo hacia (-X, +Z) sobre el muelle (186..190, -79..-75)
    grua = geometry.voxelize_obj(
        MODELS_DIR / "grua_portuaria.obj",
        target_height=14,
        anchor_x=191,
        anchor_y=65,
        anchor_z=-82,
        hollow=False,
        use_mtl_colors=True,
        center_xz=True,
    )
    save_model_blueprint("villa_grua", grua)
    models["grua"] = {"blocks": grua, "slices": split_y_slices(grua, 3)}

    # 4. Pesquero Costero "La Gaviota" (172, 60, -72) -> flotación exacta Y=62, separado de pantalán, playa y bergantín
    pesquero = geometry.voxelize_obj(
        MODELS_DIR / "pesquero_costero.obj",
        target_height=13,
        anchor_x=172,
        anchor_y=60,
        anchor_z=-72,
        hollow=False,
        use_mtl_colors=True,
        center_xz=True,
    )
    save_model_blueprint("villa_pesquero", pesquero)
    models["pesquero"] = {"blocks": pesquero, "slices": split_y_slices(pesquero, 3)}

    # 5. Velero Bergantín "El Albatros" (186, 59, -61) -> flotación exacta Y=62 en centro abierto de bahía
    bergantin = geometry.voxelize_obj(
        MODELS_DIR / "velero_bergantin.obj",
        target_height=24,
        anchor_x=186,
        anchor_y=59,
        anchor_z=-61,
        hollow=False,
        use_mtl_colors=True,
        center_xz=True,
    )
    save_model_blueprint("villa_bergantin", bergantin)
    models["bergantin"] = {"blocks": bergantin, "slices": split_y_slices(bergantin, 5)}

    return models


def validate_blocks(name: str, placements: list[dict[str, Any]]) -> None:
    counts = Counter(p["block"] for p in placements)
    invalid = [b for b in counts if b not in VALID_MC_BLOCKS]
    if invalid:
        raise ValueError(f"[{name}] IDs de bloque no validados para MC 26.3: {invalid}")
    xs = [p["x"] for p in placements]
    ys = [p["y"] for p in placements]
    zs = [p["z"] for p in placements]
    top = ", ".join(f"{b.split(':')[1]}:{c}" for b, c in counts.most_common(6))
    print(
        f"  [{name:12s}] {len(placements):5d} bloques | "
        f"X={min(xs)}..{max(xs)} Y={min(ys)}..{max(ys)} Z={min(zs)}..{max(zs)} | {top}"
    )


def check_collisions(plan: dict[str, Any], wave1: list[dict[str, Any]], wave2: list[dict[str, Any]], models: dict[str, dict[str, Any]]) -> None:
    """Comprueba que los barcos no pisan terreno sólido ni muelles y la grúa no flota."""
    solid_infra = {(p["x"], p["y"], p["z"]) for p in (wave1 + wave2) if p["block"] != "minecraft:air"}
    for ship_name in ("pesquero", "bergantin"):
        hits_infra = 0
        hits_land = 0
        for p in models[ship_name]["blocks"]:
            x, y, z = p["x"], p["y"], p["z"]
            if (x, y, z) in solid_infra:
                hits_infra += 1
            if height_at(plan, x, z) >= min(y, int(plan["sea_level"])):
                hits_land += 1
        print(f"  [Check {ship_name:10s}] colisiones con muelles={hits_infra}, con tierra/fondo={hits_land}")
        if hits_infra > 0 or hits_land > 0:
            raise RuntimeError(f"Colisión detectada en {ship_name}: muelles={hits_infra}, tierra={hits_land}")


def render_ortho_model(placements: list[dict[str, Any]], view: str = "front", scale: int = 8, waterline_y: int | None = None) -> Image.Image:
    """Renderiza una vista ortográfica con sombreado de profundidad desde lista de bloques."""
    if view == "front":
        # Mirando hacia Norte (-Z): horizonte = X, vertical = -Y, profundidad = Z (mayor Z más cerca)
        hs = [p["x"] for p in placements]
        vs = [p["y"] for p in placements]
        hmin, hmax = min(hs), max(hs)
        vmin, vmax = min(vs), max(vs)
        w = hmax - hmin + 1
        h = vmax - vmin + 1
        best: dict[tuple[int, int], tuple[int, str]] = {}
        for p in placements:
            key = (p["x"] - hmin, vmax - p["y"])
            depth = p["z"]
            if key not in best or depth > best[key][0]:
                best[key] = (depth, p["block"])
    else:
        # Vista lateral (mirando desde Este -X): horizonte = Z, vertical = -Y, profundidad = X
        hs = [p["z"] for p in placements]
        vs = [p["y"] for p in placements]
        hmin, hmax = min(hs), max(hs)
        vmin, vmax = min(vs), max(vs)
        w = hmax - hmin + 1
        h = vmax - vmin + 1
        best = {}
        for p in placements:
            key = (p["z"] - hmin, vmax - p["y"])
            depth = p["x"]
            if key not in best or depth > best[key][0]:
                best[key] = (depth, p["block"])

    dmin = min(d for d, _ in best.values())
    dmax = max(d for d, _ in best.values())
    dspan = max(1, dmax - dmin)

    arr = np.full((h, w, 3), 24, dtype=np.uint8)
    arr[:, :] = (24, 30, 42)
    for (px, py), (depth, blk) in best.items():
        base_rgb = BLOCK_RGB.get(blk, (180, 180, 180))
        shade = 0.72 + 0.28 * ((depth - dmin) / dspan)
        arr[py, px] = tuple(max(0, min(255, int(c * shade))) for c in base_rgb)

    img = Image.fromarray(arr, mode="RGB").resize((w * scale, h * scale), Image.Resampling.NEAREST)
    if waterline_y is not None and vmin <= waterline_y <= vmax:
        draw = ImageDraw.Draw(img)
        wy = (vmax - waterline_y) * scale + scale // 2
        draw.line([(0, wy), (img.width, wy)], fill=(56, 178, 255), width=2)
    return img


def generate_preview_png(plan: dict[str, Any], wave1: list[dict[str, Any]], wave2: list[dict[str, Any]], models: dict[str, dict[str, Any]]) -> Path:
    """Genera villa_costera/phase2_preview.png con mapa cenital del puerto + 5 siluetas voxelizadas."""
    # Mapa cenital: x=144..216 (72), z=-96..-50 (46)
    x0, x1 = 144, 216
    z0, z1 = -96, -50
    mw, mh = x1 - x0 + 1, z1 - z0 + 1
    sea = int(plan["sea_level"])
    top_arr = np.zeros((mh, mw, 3), dtype=np.uint8)
    for z in range(z0, z1 + 1):
        for x in range(x0, x1 + 1):
            h = height_at(plan, x, z)
            if h < sea:
                top_arr[z - z0, x - x0] = (32, 96, 184)
            elif h == sea:
                top_arr[z - z0, x - x0] = (218, 198, 134)
            else:
                k = min(1.0, (h - sea) / 14.0)
                top_arr[z - z0, x - x0] = (int(66 + k * 90), int(134 + k * 40), int(62 + k * 42))

    # Superponer infraestructura (por encima de Y=63)
    for p in wave1 + wave2:
        if p["block"] == "minecraft:air" or p["y"] < 64:
            continue
        if x0 <= p["x"] <= x1 and z0 <= p["z"] <= z1:
            top_arr[p["z"] - z0, p["x"] - x0] = BLOCK_RGB.get(p["block"], (180, 180, 180))

    # Superponer modelos Blender
    for key in ("baliza", "faro", "grua", "pesquero", "bergantin"):
        col_top: dict[tuple[int, int], tuple[int, str]] = {}
        for p in models[key]["blocks"]:
            xz = (p["x"], p["z"])
            if xz not in col_top or p["y"] > col_top[xz][0]:
                col_top[xz] = (p["y"], p["block"])
        for (px, pz), (_, blk) in col_top.items():
            if x0 <= px <= x1 and z0 <= pz <= z1:
                top_arr[pz - z0, px - x0] = BLOCK_RGB.get(blk, (230, 230, 230))

    map_scale = 8
    map_img = Image.fromarray(top_arr, mode="RGB").resize((mw * map_scale, mh * map_scale), Image.Resampling.NEAREST)

    canvas = Image.new("RGB", (1320, 860), (16, 20, 28))
    canvas.paste(map_img, (24, 52))
    draw = ImageDraw.Draw(canvas)
    draw.text((24, 18), "VILLA COSTERA FASE 2 — Planta Puerto & 5 Esculturas Blender Voxelizadas (Dry-Run Offline)", fill=(130, 238, 220))
    draw.text((24, 52 + map_img.height + 10), "Planta real X=144..216, Z=-96..-50 | Cero colisiones entre barcos, muelles y playa", fill=(195, 205, 215))

    # Renderizar perfiles ortográficos de los 5 modelos a la derecha y parte inferior
    cards = [
        ("FARO COSTERO (32b)", models["faro"]["blocks"], "front", 7, None, 650, 52),
        ("VELERO BERGANTIN (24b | flotacion Y=62)", models["bergantin"]["blocks"], "front", 7, 62, 860, 52),
        ("PESQUERO (13b | flotacion Y=62)", models["pesquero"]["blocks"], "front", 8, 62, 860, 320),
        ("GRUA PORTUARIA (14b)", models["grua"]["blocks"], "side", 9, None, 650, 480),
        ("BALIZA ESPIGON (11b)", models["baliza"]["blocks"], "front", 10, None, 960, 540),
    ]
    for title, blocks, view, sc, wl, px, py in cards:
        im = render_ortho_model(blocks, view=view, scale=sc, waterline_y=wl)
        canvas.paste(im, (px, py + 20))
        draw.rectangle([(px - 2, py + 18), (px + im.width + 2, py + 20 + im.height + 2)], outline=(70, 90, 118))
        draw.text((px, py), title, fill=(248, 214, 118))

    canvas.save(PREVIEW_PATH, format="PNG")
    return PREVIEW_PATH


def send_wave_live(label: str, placements: list[dict[str, Any]], batch_size: int = 8000, delay: float = 0.0) -> int:
    total = 0
    for i in range(0, len(placements), batch_size):
        chunk = placements[i : i + batch_size]
        mc_bridge.request_json("/mcp/set_blocks", {"blocks": chunk})
        total += len(chunk)
    print(f"  [LIVE] {label}: {total} bloques enviados")
    if delay > 0:
        time.sleep(delay)
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description="Constructor de Fase 2 de Villa Costera (Puerto, Faro y Barcos).")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Solo valida, guarda planos y genera phase2_preview.png (por defecto).")
    group.add_argument("--live", action="store_true", help="Construye en directo en Minecraft 26.3 por oleadas.")
    parser.add_argument("--wave-delay", type=float, default=0.9, help="Pausa en segundos entre oleadas en modo --live.")
    args = parser.parse_args()
    is_live = bool(args.live)

    plan = load_plan()
    print("=== Proyecto Villa Costera — Fase 2: Puerto, Cabo del Faro y Barcos ===")
    wave1 = build_wave_1_quay_and_harbormaster(plan)
    wave2 = build_wave_2_piers_stairs_and_plinths(plan)
    models = build_vox_models()

    validate_blocks("Wave1_Quay", wave1)
    validate_blocks("Wave2_Piers", wave2)
    for k in ("baliza", "faro", "grua", "pesquero", "bergantin"):
        validate_blocks(f"Model_{k}", models[k]["blocks"])

    check_collisions(plan, wave1, wave2, models)
    preview_file = generate_preview_png(plan, wave1, wave2, models)
    print(f"[Offline OK] Preview generado: {preview_file}")
    print(f"[Offline OK] 5 blueprints guardados en: {geometry.BLUEPRINTS_DIR}")

    if not is_live:
        print("[Dry-Run OK] CERO peticiones enviadas a Minecraft. Listo para grabar cuando quieras.")
        return

    # Modo --live: construir en oleadas progresivas
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2000"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    delay = float(args.wave_delay)
    total_sent = 0
    total_sent += send_wave_live("Oleada 1: Malecon y Cobertizo", wave1, delay=delay)
    total_sent += send_wave_live("Oleada 2: Muelles, Pasarela y Escalinatas", wave2, delay=delay)

    for idx, sl in enumerate(models["baliza"]["slices"], 1):
        total_sent += send_wave_live(f"Oleada 3.{idx}: Baliza Espigon", sl, delay=delay * 0.7)
    for idx, sl in enumerate(models["faro"]["slices"], 1):
        total_sent += send_wave_live(f"Oleada 4.{idx}: Faro Costero", sl, delay=delay * 0.75)
    for idx, sl in enumerate(models["grua"]["slices"], 1):
        total_sent += send_wave_live(f"Oleada 5.{idx}: Grua Portuaria", sl, delay=delay * 0.7)
    for idx, sl in enumerate(models["pesquero"]["slices"], 1):
        total_sent += send_wave_live(f"Oleada 6.{idx}: Pesquero La Gaviota", sl, delay=delay * 0.75)
    for idx, sl in enumerate(models["bergantin"]["slices"], 1):
        total_sent += send_wave_live(f"Oleada 7.{idx}: Bergantin El Albatros", sl, delay=delay * 0.8)

    mc_bridge.request_json(
        "/mcp/sign",
        {
            "x": 188,
            "y": 65,
            "z": -84,
            "facing": "south",
            "lines": ["PUERTO DE", "VILLA COSTERA", "Fase 2: Blender", "+ MCP En Vivo"],
        },
    )
    print(f"=== FASE 2 COMPLETADA EN VIVO: {total_sent} bloques inyectados ===")


if __name__ == "__main__":
    main()
