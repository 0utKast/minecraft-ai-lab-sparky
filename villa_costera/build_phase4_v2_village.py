#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Fase 4 v2: Barrios-Jardín Costeros, Parques y Plazuelas.

Implementa en 3D el plano aprobado (plan_urbano_barrios_v2.png) priorizando espacios
abiertos (~81% calles anchas, plazuelas y parques verdes / ~19% edificios de altura
controlada para conservar la vista al mar desde la Gran Plaza Mayor):
  - Limpieza de Fase 4 v1 protegiendo al 100% Fase 2 y Fase 3 v2
  - Barrio Oeste: Plazuela de la Brisa (Y=68), Avenida de la Cala (4b),
    Parque del Faro (Pozo-Fuente, senderos, flores, árboles) + Casa Marinera + Taberna baja
  - Barrio Este: Plazuela del Horno (Y=68), Bajada ancha (6b) al Paseo Marítimo,
    Parque Mirador del Espigón (Pérgola, bancos, cipreses) + Panadería baja + Casa Torreón

En modo --dry-run (por defecto): CERO llamadas a Minecraft; ejecuta BFS peatonal 3D
completo (|dy|<=1) y genera villa_costera/phase4_v2_preview.png.
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from collections import Counter, deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

VILLA_DIR = Path(__file__).resolve().parent
REPO_ROOT = VILLA_DIR.parent
sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(VILLA_DIR))

import build_phase2_harbor as p2  # noqa: E402
import build_phase3_plaza as p3  # noqa: E402
import build_phase4_village as p4v1  # noqa: E402
import geometry  # noqa: E402
import mc_bridge  # noqa: E402

PREVIEW_V2_PATH = VILLA_DIR / "phase4_v2_preview.png"

VALID_HEADS = p4v1.VALID_HEADS | {
    "minecraft:gravel",
    "minecraft:poppy",
    "minecraft:dandelion",
    "minecraft:cornflower",
    "minecraft:oxeye_daisy",
}

BLOCK_RGB = {
    **p4v1.BLOCK_RGB,
    "minecraft:gravel": (148, 146, 142),
    "minecraft:poppy": (212, 48, 48),
    "minecraft:dandelion": (244, 212, 52),
    "minecraft:cornflower": (72, 118, 224),
    "minecraft:oxeye_daisy": (235, 240, 235),
}


def put(grid: dict[tuple[int, int, int], str], x: int, y: int, z: int, block: str) -> None:
    grid[(int(x), int(y), int(z))] = block


def build_wave_0_cleanup(protected: set[tuple[int, int, int]]) -> list[dict[str, Any]]:
    """Limpia los barrios previos (Fase 4 v1) sin tocar ningún bloque de Fases 2 o 3 v2."""
    blocks: list[dict[str, Any]] = []
    boxes = [
        (144, 176, 65, 86, -104, -83),   # Barrio Oeste anterior
        (186, 222, 65, 86, -104, -77),   # Barrio Este anterior
        (210, 215, 65, 76, -77, -71),    # Árbol previo al este de baliza
    ]
    seen: set[tuple[int, int, int]] = set()
    for x0, x1, y0, y1, z0, z1 in boxes:
        for y in range(y0, y1 + 1):
            for z in range(z0, z1 + 1):
                for x in range(x0, x1 + 1):
                    c = (x, y, z)
                    if c in protected or c in seen:
                        continue
                    seen.add(c)
                    blocks.append({"x": x, "y": y, "z": z, "block": "minecraft:air"})
    return blocks


def asset_specs() -> list[dict[str, Any]]:
    return [
        # 4 Edificios emblemáticos (bien separados y con alturas que respetan las vistas al mar)
        {
            "key": "casa_marinera",
            "blueprint": "villa_casa_marinera",
            "title": "Casa Marinera Azul v2 (9b)",
            "obj": "casa_marinera_v2.obj",
            "target_height": 9,
            "anchor": (151, 70, -100),
            "rotate_deg": 270,  # Mira al Este (+X) hacia la Plazuela de la Brisa
            "is_park_prop": False,
        },
        {
            "key": "taberna",
            "blueprint": "villa_taberna",
            "title": "Taberna El Ancla Dorada v2 (10b)",
            "obj": "taberna_v2.obj",
            "target_height": 10,
            "anchor": (169, 65, -89),  # Techo a Y=74 -> por debajo del mirador Plaza Y=75!
            "rotate_deg": 0,  # Mira al Sur (+Z) hacia Puerto y Playa
            "is_park_prop": False,
        },
        {
            "key": "panaderia",
            "blueprint": "villa_panaderia",
            "title": "Panaderia El Horno v2 (8b)",
            "obj": "panaderia_v2.obj",
            "target_height": 8,
            "anchor": (192, 69, -100),  # Techo a Y=76 -> vistas abiertas sobre el puerto!
            "rotate_deg": 0,  # Mira al Sur (+Z) directamente a Plazuela del Horno
            "is_park_prop": False,
        },
        {
            "key": "casa_torreon",
            "blueprint": "villa_casa_torreon",
            "title": "Casa Torreon Terracota v2 (12b)",
            "obj": "casa_torreon_v2.obj",
            "target_height": 12,
            "anchor": (210, 70, -100),
            "rotate_deg": 90,  # Mira al Oeste (-X) hacia Plazuela del Horno y Rampa Este
            "is_park_prop": False,
        },
        # 2 Piezas escultóricas de Parque
        {
            "key": "pozo_parque",
            "blueprint": "villa_pozo",
            "title": "Pozo del Parque del Faro (6b)",
            "obj": "pozo_parque.obj",
            "target_height": 6,
            "anchor": (153, 65, -90),
            "rotate_deg": 0,
            "is_park_prop": True,
        },
        {
            "key": "pergola_mirador",
            "blueprint": "villa_pergola",
            "title": "Pergola Parque Mirador (5b)",
            "obj": "pergola_mirador.obj",
            "target_height": 5,
            "anchor": (213, 67, -86),
            "rotate_deg": 0,
            "is_park_prop": True,
        },
    ]


def build_vox_assets() -> list[dict[str, Any]]:
    assets: list[dict[str, Any]] = []
    for sp in asset_specs():
        ax, ay, az = sp["anchor"]
        blocks = geometry.voxelize_obj(
            p2.MODELS_DIR / sp["obj"],
            target_height=sp["target_height"],
            anchor_x=ax,
            anchor_y=ay,
            anchor_z=az,
            hollow=False,
            use_mtl_colors=True,
            center_xz=True,
            rotate_deg=sp["rotate_deg"],
        )
        # Añadir lámina de agua dentro del Pozo del Parque
        if sp["key"] == "pozo_parque":
            g = {(p["x"], p["y"], p["z"]): p["block"] for p in blocks}
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    if (ax + dx, ay, az + dz) not in g:
                        g[(ax + dx, ay, az + dz)] = "minecraft:water"
            blocks = p2.grid_to_list(g)

        p2.save_model_blueprint(sp["blueprint"], blocks)
        assets.append({**sp, "blocks": blocks, "slices": p2.split_y_slices(blocks, 2)})
    return assets


def fill_flat_terrace(
    plan: dict[str, Any],
    grid: dict[tuple[int, int, int], str],
    x0: int,
    x1: int,
    z0: int,
    z1: int,
    top_y: int,
    surface_fn,
    clear_h: int = 5,
) -> None:
    for z in range(z0, z1 + 1):
        for x in range(x0, x1 + 1):
            bed = min(p2.height_at(plan, x, z), top_y - 3)
            for y in range(bed, top_y):
                put(grid, x, y, z, "minecraft:stone_bricks" if (x in (x0, x1) or z in (z0, z1)) else "minecraft:cobblestone")
            put(grid, x, top_y, z, surface_fn(x, z))
            for cy in range(top_y + 1, top_y + clear_h + 1):
                put(grid, x, cy, z, "minecraft:air")


def build_wave_1_plazuelas_and_avenues(
    plan: dict[str, Any],
    assets: list[dict[str, Any]],
    protected: set[tuple[int, int, int]],
) -> list[dict[str, Any]]:
    """Oleada 1: Terrazas niveladas sin zanjas, Plazuela de la Brisa, Plazuela del Horno y avenidas anchas."""
    grid: dict[tuple[int, int, int], str] = {}

    def cobble_tile(x: int, z: int) -> str:
        if (x + z) % 5 == 0:
            return "minecraft:smooth_sandstone"
        if (x - z) % 4 == 0:
            return "minecraft:polished_andesite"
        return "minecraft:stone_bricks" if (x + z) % 2 == 0 else "minecraft:andesite"

    # --- 1. BARRIO OESTE ---
    # Jardines suaves bajo muro sur de Plaza (Z=-104..-99) evitando zanjas
    fill_flat_terrace(plan, grid, 155, 159, -104, -99, 69, lambda x, z: "minecraft:grass_block")
    fill_flat_terrace(plan, grid, 163, 175, -104, -99, 68, lambda x, z: "minecraft:grass_block")
    # Umbral de puerta Casa Marinera (X=155..156, Z=-102..-98, Y=69)
    fill_flat_terrace(plan, grid, 155, 156, -102, -98, 69, cobble_tile)

    # Plazuela de la Brisa (X=156..175, Z=-98..-93, Y=68) — gran plaza de barrio al pie de la Rampa Oeste
    fill_flat_terrace(plan, grid, 156, 175, -98, -93, 68, cobble_tile)
    # Escalón de llegada bajo Rampa Oeste (Z=-99, X=160..162 -> Y=69 en p3v2 ya existe; X=159,163 Y=68)
    # Avenida de la Cala (X=160..163, Z=-92..-86) bajando 4b de ancho de Y=68 -> Y=64 sin escalones bruscos!
    for z, ty in ((-92, 67), (-91, 67), (-90, 66), (-89, 66), (-88, 65), (-87, 65), (-86, 64)):
        fill_flat_terrace(plan, grid, 160, 163, z, z, ty, cobble_tile)
    # Paseo costero frente a Taberna y enlace directo a Playa & Paseo Marítimo (X=160..174, Z=-85..-84, Y=64)
    fill_flat_terrace(plan, grid, 160, 174, -85, -84, 64, cobble_tile)

    # --- 2. BARRIO ESTE ---
    # Jardines suaves junto a Panadería y bajo Plaza Mayor
    fill_flat_terrace(plan, grid, 187, 188, -104, -98, 68, lambda x, z: "minecraft:grass_block")
    fill_flat_terrace(plan, grid, 196, 199, -104, -99, 68, lambda x, z: "minecraft:grass_block")
    # Umbral de puerta Casa Torreón (X=205..206, Z=-102..-98, Y=69)
    fill_flat_terrace(plan, grid, 205, 206, -102, -98, 69, cobble_tile)

    # Plazuela del Horno (X=187..205, Z=-97..-91, Y=68) — gran plaza delante de la Panadería
    fill_flat_terrace(plan, grid, 187, 205, -97, -91, 68, cobble_tile)
    # Bajada ancha de 6 bloques al Paseo Marítimo (X=188..193, Z=-93..-91, Y=67->65) conectando a Z=-90 (Y=64)
    for z, ty in ((-93, 67), (-92, 66), (-91, 65)):
        fill_flat_terrace(plan, grid, 188, 193, z, z, ty, cobble_tile)

    # 3. Plintos sólidos bajo los 4 edificios (suelo oak/piedra interior al ras de la puerta)
    for a in assets:
        if a["is_park_prop"]:
            continue
        xs = [p["x"] for p in a["blocks"]]
        zs = [p["z"] for p in a["blocks"]]
        min_x, max_x = min(xs), max(xs)
        min_z, max_z = min(zs), max(zs)
        floor_y = a["anchor"][1] - 1
        for x in range(min_x, max_x + 1):
            for z in range(min_z, max_z + 1):
                bed = min(p2.height_at(plan, x, z), floor_y - 3)
                is_rim = x in (min_x, max_x) or z in (min_z, max_z)
                for y in range(bed, floor_y):
                    put(grid, x, y, z, "minecraft:stone_bricks" if is_rim else "minecraft:cobblestone")
                put(grid, x, floor_y, z, "minecraft:stone_bricks" if is_rim else "minecraft:oak_planks")
                for cy in range(floor_y + 1, floor_y + 4):
                    put(grid, x, cy, z, "minecraft:air")

    # Farolas cálidas y bancos puntuales en las dos Plazuelas
    for lx, ly, lz in (
        (157, 69, -97), (165, 69, -97), (173, 69, -94), (160, 65, -85), (173, 65, -85),
        (188, 69, -96), (197, 69, -96), (204, 69, -92), (195, 69, -92),
    ):
        put(grid, lx, ly, lz, "minecraft:deepslate_brick_wall")
        put(grid, lx, ly + 1, lz, "minecraft:spruce_fence")
        put(grid, lx, ly + 2, lz, "minecraft:lantern")

    for bx, by, bz, face in (
        (168, 69, -96, "north"), (169, 69, -96, "north"),
        (191, 69, -96, "south"), (192, 69, -96, "south"),
        (171, 65, -85, "north"), (172, 65, -85, "north"),
    ):
        put(grid, bx, by, bz, f"minecraft:spruce_stairs[facing={face},half=bottom]")

    return [p for p in p2.grid_to_list(grid) if (p["x"], p["y"], p["z"]) not in protected]


def build_wave_2_coastal_parks(plan: dict[str, Any], protected: set[tuple[int, int, int]]) -> list[dict[str, Any]]:
    """Oleada 2: Parque del Faro (Oeste) y Parque Mirador del Espigón (Este) completos."""
    grid: dict[tuple[int, int, int], str] = {}

    # --- 1. PARQUE DEL FARO (X=146..159, Z=-95..-85, Y=64) ---
    fill_flat_terrace(plan, grid, 146, 159, -95, -85, 64, lambda x, z: "minecraft:grass_block")
    # Enlace suave desde Parque del Faro al sendero del Cabo del Faro (Z=-84, X=152..159, Y=64)
    fill_flat_terrace(plan, grid, 152, 159, -84, -84, 64, lambda x, z: "minecraft:grass_block")
    # Sendero curvo de grava/andesita dentro del Parque del Faro (conecta Avenida de la Cala -> Pozo -> Playa)
    park_w_path = [
        (159, -90), (158, -90), (157, -90), (156, -90), (155, -90),
        (153, -88), (153, -87), (153, -86), (153, -85),
        (154, -85), (155, -85), (156, -85), (157, -85), (158, -85), (159, -85),
        (151, -90), (150, -90), (149, -90), (149, -89), (149, -88),
    ]
    for px, pz in park_w_path:
        for ox, oz in ((0, 0), (0, 1), (1, 0)):
            gx, gz = px + ox, pz + oz
            if 146 <= gx <= 159 and -95 <= gz <= -85:
                put(grid, gx, 64, gz, "minecraft:gravel" if (gx + gz) % 2 == 0 else "minecraft:polished_andesite")

    # Plazoleta del Pozo en (153, 64, -90)
    for dx in range(-2, 3):
        for dz in range(-2, 3):
            if math.hypot(dx, dz) <= 2.6:
                put(grid, 153 + dx, 64, -90 + dz, "minecraft:stone_bricks" if (dx + dz) % 2 == 0 else "minecraft:polished_andesite")

    # Flores y árboles en Parque del Faro (evitando el pozo y caminos)
    flowers_w = [
        (147, -94, "poppy"), (148, -94, "dandelion"), (150, -93, "cornflower"), (155, -94, "oxeye_daisy"),
        (157, -93, "poppy"), (147, -87, "cornflower"), (156, -87, "dandelion"), (157, -88, "oxeye_daisy"),
    ]
    for fx, fz, fl in flowers_w:
        put(grid, fx, 64, fz, "minecraft:grass_block")
        put(grid, fx, 65, fz, f"minecraft:{fl}")

    for tx, tz, th in ((147, -93, 6), (147, -86, 6), (156, -87, 5)):
        p4v1.add_cypress_tree(grid, tx, 64, tz, height=th)

    # --- 2. PARQUE MIRADOR DEL ESPIGÓN (X=205..218, Z=-95..-79, Y=66) ---
    # Recorte limpio siguiendo la costa este natural (no invadir mar X>217 en Z>-84)
    for z in range(-95, -78):
        for x in range(205, 219):
            if h := p2.height_at(plan, x, z):
                if h < 62:
                    continue
            bed = min(h, 63)
            for y in range(bed, 66):
                put(grid, x, y, z, "minecraft:stone_bricks" if (x >= 216 or z == -79) else "minecraft:cobblestone")
            put(grid, x, 66, z, "minecraft:grass_block")
            for cy in range(67, 71):
                put(grid, x, cy, z, "minecraft:air")

    # Escalera suave de 4b de ancho conectando Plazuela del Horno (Y=68, X=205) con Parque Mirador (Y=66, X=206..209)
    for x, ty in ((205, 68), (206, 67), (207, 67)):
        fill_flat_terrace(plan, grid, x, x, -95, -92, ty, lambda xx, zz: "minecraft:polished_andesite")

    # Paseo ajardinado de 4 bloques (X=208..211, Z=-94..-80) hasta la conexión con Baliza (Z=-79)
    for z in range(-94, -79):
        for x in range(208, 212):
            put(grid, x, 66, z, "minecraft:polished_andesite" if x in (209, 210) else "minecraft:gravel")
    # Conexión al camino de la Baliza del Espigón (X=206..208, Z=-80..-79, Y=66..67)
    fill_flat_terrace(plan, grid, 206, 208, -81, -79, 67, lambda x, z: "minecraft:polished_andesite")

    # Patio bajo Pérgola Mirador en (213, 66, -86)
    for dx in (-2, -1, 0, 1, 2):
        for dz in (-2, -1, 0, 1, 2):
            put(grid, 213 + dx, 66, -86 + dz, "minecraft:stone_bricks" if abs(dx) == 2 else "minecraft:polished_andesite")

    # Flores, bancos mirador al mar y cipreses en Parque Mirador del Espigón
    for fx, fz, fl in (
        (206, -90, "cornflower"), (206, -88, "oxeye_daisy"), (215, -91, "poppy"),
        (215, -82, "dandelion"), (213, -81, "cornflower"),
    ):
        put(grid, fx, 66, fz, "minecraft:grass_block")
        put(grid, fx, 67, fz, f"minecraft:{fl}")

    for bx, bz in ((216, -89), (216, -88), (216, -84), (216, -83)):
        if p2.height_at(plan, bx, bz) >= 62:
            put(grid, bx, 67, bz, "minecraft:spruce_stairs[facing=west,half=bottom]")

    for tx, tz, th in ((216, -93, 6), (215, -80, 5), (206, -84, 5)):
        if p2.height_at(plan, tx, tz) >= 62:
            p4v1.add_cypress_tree(grid, tx, 66, tz, height=th)

    # Cipreses pequeños en jardines bajo la Plaza Mayor
    for tx, ty, tz, th in ((157, 69, -102, 5), (166, 68, -102, 5), (197, 68, -102, 5)):
        p4v1.add_cypress_tree(grid, tx, ty, tz, height=th)

    # Farolas de parque
    for lx, ly, lz in ((150, 65, -89), (156, 65, -86), (208, 67, -91), (208, 67, -82), (214, 67, -89)):
        put(grid, lx, ly, lz, "minecraft:deepslate_brick_wall")
        put(grid, lx, ly + 1, lz, "minecraft:lantern")

    return [p for p in p2.grid_to_list(grid) if (p["x"], p["y"], p["z"]) not in protected]


def build_wave_4_workstations(protected: set[tuple[int, int, int]]) -> list[dict[str, Any]]:
    grid: dict[tuple[int, int, int], str] = {}
    items = [
        (190, 69, -96, "minecraft:smoker"),      # Horno exterior Panadería
        (194, 69, -96, "minecraft:barrel"),      # Panadería Plazuela del Horno
        (166, 65, -85, "minecraft:barrel"),      # Taberna El Ancla Dorada
        (167, 65, -85, "minecraft:smoker"),      # Taberna El Ancla Dorada
        (157, 69, -95, "minecraft:composter"),   # Plazuela de la Brisa
        (148, 65, -90, "minecraft:composter"),   # Parque del Faro
        (211, 67, -90, "minecraft:composter"),   # Parque Mirador del Espigón
    ]
    for x, y, z, b in items:
        put(grid, x, y, z, b)
    return [p for p in p2.grid_to_list(grid) if (p["x"], p["y"], p["z"]) not in protected]


def extra_inhabitants() -> list[dict[str, Any]]:
    return [
        {"kind": "villager", "zone": "parque_faro", "x": 155.5, "y": 65.0, "z": -89.5},
        {"kind": "villager", "zone": "plazuela_brisa", "x": 164.5, "y": 69.0, "z": -95.5},
        {"kind": "villager", "zone": "plazuela_horno", "x": 193.5, "y": 69.0, "z": -94.5},
        {"kind": "villager", "zone": "parque_espigon", "x": 210.5, "y": 67.0, "z": -87.5},
        {"kind": "cat", "zone": "parque_faro", "x": 152.5, "y": 65.0, "z": -88.5},
        {"kind": "cat", "zone": "parque_espigon", "x": 213.5, "y": 67.0, "z": -86.5},
    ]


def validate_and_bfs_3d(
    plan: dict[str, Any],
    wave0: list[dict[str, Any]],
    wave1: list[dict[str, Any]],
    wave2: list[dict[str, Any]],
    assets: list[dict[str, Any]],
    wave4: list[dict[str, Any]],
    protected: set[tuple[int, int, int]],
    existing_map: dict[tuple[int, int, int], str],
) -> set[tuple[int, int]]:
    """Simula el mundo completo y valida colisiones + BFS peatonal 3D (|dy|<=1) por todo el pueblo."""
    # Construir mapa completo Fases 2 + 3 v2 + Fase 4 v2
    world: dict[tuple[int, int, int], str] = {}
    for p in p2.build_wave_1_quay_and_harbormaster(plan) + p2.build_wave_2_piers_stairs_and_plinths(plan):
        world[(p["x"], p["y"], p["z"])] = p["block"]
    for k in ("baliza", "faro", "grua"):
        for p in p2.build_vox_models()[k]["blocks"]:
            world[(p["x"], p["y"], p["z"])] = p["block"]
    import build_phase3_plaza_v2 as p3v2
    for p in p3v2.build_wave_1_grand_plaza(plan) + p3v2.build_wave_2_stairs_and_promenade(plan):
        world[(p["x"], p["y"], p["z"])] = p["block"]
    for m in p3v2.build_vox_models():
        for p in m["blocks"]:
            world[(p["x"], p["y"], p["z"])] = p["block"]

    for batch in (wave0, wave1, wave2):
        for p in batch:
            world[(p["x"], p["y"], p["z"])] = p["block"]
    for a in assets:
        for p in a["blocks"]:
            world[(p["x"], p["y"], p["z"])] = p["block"]
    for p in wave4:
        world[(p["x"], p["y"], p["z"])] = p["block"]

    # Validar IDs de bloque y cero colisiones de los 6 activos entre sí y con Fases 2/3
    occ_assets: dict[tuple[int, int, int], str] = {}
    for a in assets:
        counts = Counter(p3.strip_props(p["block"]) for p in a["blocks"])
        invalid = [b for b in counts if b not in VALID_HEADS]
        if invalid:
            raise ValueError(f"[{a['key']}] Bloques inválidos: {invalid}")
        xs, ys, zs = [p["x"] for p in a["blocks"]], [p["y"] for p in a["blocks"]], [p["z"] for p in a["blocks"]]
        hits_prev = Counter(existing_map[(p["x"], p["y"], p["z"])] for p in a["blocks"] if (p["x"], p["y"], p["z"]) in existing_map)
        hits_other = Counter(occ_assets[(p["x"], p["y"], p["z"])] for p in a["blocks"] if (p["x"], p["y"], p["z"]) in occ_assets)
        print(f"  [{a['key']:16s}] {len(a['blocks']):4d} blks | X={min(xs)}..{max(xs)} Y={min(ys)}..{max(ys)} Z={min(zs)}..{max(zs)}")
        if hits_prev:
            raise RuntimeError(f"Colisión de {a['key']} con Fases 2/3: {hits_prev}")
        if hits_other:
            raise RuntimeError(f"Colisión de {a['key']} con otro activo: {hits_other}")
        for p in a["blocks"]:
            occ_assets[(p["x"], p["y"], p["z"])] = a["key"]

    for lbl, lst in (("Wave1_Plazuelas", wave1), ("Wave2_Parques", wave2), ("Wave4_Mobiliario", wave4)):
        inv = [p3.strip_props(p["block"]) for p in lst if p3.strip_props(p["block"]) not in VALID_HEADS]
        if inv:
            raise ValueError(f"[{lbl}] Bloques inválidos: {set(inv)}")
        print(f"  [{lbl:16s}] {len(lst):4d} blks | OK")

    # BFS peatonal 3D real: altura de suelo caminable Y en [63..76] permitiendo |dy|<=1
    non_solid_pass = {
        "minecraft:air", "minecraft:lantern", "minecraft:poppy",
        "minecraft:dandelion", "minecraft:cornflower", "minecraft:oxeye_daisy",
    }

    def ground_y_at(x: int, z: int, hint_y: int) -> int | None:
        for dy in (0, 1, -1):
            gy = hint_y + dy
            if not (63 <= gy <= 77):
                continue
            fl = p3.strip_props(world.get((x, gy, z), "minecraft:air"))
            if fl == "minecraft:air":
                # Fallback terreno original de Fase 1 si no fue cubierto
                th = p2.height_at(plan, x, z)
                if th == gy:
                    fl = "minecraft:grass_block"
            if fl in non_solid_pass or fl == "minecraft:water":
                continue
            f1 = p3.strip_props(world.get((x, gy + 1, z), "minecraft:air"))
            f2 = p3.strip_props(world.get((x, gy + 2, z), "minecraft:air"))
            if f1 in non_solid_pass and f2 in non_solid_pass:
                return gy
        return None

    start = (181, 75, -106)  # Gran Plaza Mayor
    visited_xyz: set[tuple[int, int, int]] = {start}
    visited_xz: set[tuple[int, int]] = {(start[0], start[2])}
    q = deque([start])
    while q:
        cx, cy, cz = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = cx + dx, cz + dz
            if not (145 <= nx <= 220 and -134 <= nz <= -74):
                continue
            ny = ground_y_at(nx, nz, cy)
            if ny is not None and (nx, ny, nz) not in visited_xyz:
                visited_xyz.add((nx, ny, nz))
                visited_xz.add((nx, nz))
                q.append((nx, ny, nz))

    barrio_cells = {(x, z) for (x, z) in visited_xz if -104 <= z <= -78}
    print(f"  [BFS 3D Completo] Total={len(visited_xz)} celdas | En Barrios+Puerto={len(barrio_cells)} celdas transitables")

    waypoints = {
        "Plazuela Brisa": (166, -95),
        "Entrada Casa Marinera": (155, -100),
        "Dentro Casa Marinera": (151, -100),
        "Avenida de la Cala": (161, -89),
        "Parque del Faro (Pozo)": (156, -90),
        "Frente Taberna": (169, -84),
        "Dentro Taberna": (169, -89),
        "Paseo Maritimo": (182, -86),
        "Plazuela del Horno": (195, -94),
        "Frente Panaderia": (192, -96),
        "Dentro Panaderia": (192, -100),
        "Frente Casa Torreon": (205, -100),
        "Dentro Casa Torreon": (210, -100),
        "Parque Mirador (Pergola)": (213, -86),
        "Camino Baliza": (208, -81),
    }
    missing = {k: v for k, v in waypoints.items() if v not in visited_xz}
    if missing:
        raise RuntimeError(f"Puntos de barrio inaccesibles a pie en BFS 3D: {missing}")
    if len(barrio_cells) < 750:
        raise RuntimeError(f"Espacio transitable en barrios insuficiente: {len(barrio_cells)} < 750")
    print("  [Check BFS 3D] 15/15 destinos (Plazuelas, Parques, Pergola, Pozo, Paseo e interiores de las 4 casas) 100% transitables a pie!")
    return visited_xz


def generate_v2_preview_png(
    plan: dict[str, Any],
    wave1: list[dict[str, Any]],
    wave2: list[dict[str, Any]],
    assets: list[dict[str, Any]],
    wave4: list[dict[str, Any]],
    walkable_xz: set[tuple[int, int]],
) -> Path:
    x0, x1 = 140, 224
    z0, z1 = -136, -50
    mw, mh = x1 - x0 + 1, z1 - z0 + 1
    sea = int(plan["sea_level"])
    arr = np.zeros((mh, mw, 3), dtype=np.uint8)
    for z in range(z0, z1 + 1):
        for x in range(x0, x1 + 1):
            h = p2.height_at(plan, x, z)
            if h < sea:
                arr[z - z0, x - x0] = (30, 92, 180)
            elif h == sea:
                arr[z - z0, x - x0] = (218, 198, 134)
            else:
                k = min(1.0, (h - sea) / 18.0)
                arr[z - z0, x - x0] = (int(64 + k * 84), int(128 + k * 38), int(58 + k * 40))

    import build_phase3_plaza_v2 as p3v2
    layers = [
        p2.build_wave_1_quay_and_harbormaster(plan),
        p2.build_wave_2_piers_stairs_and_plinths(plan),
        p3v2.build_wave_1_grand_plaza(plan),
        p3v2.build_wave_2_stairs_and_promenade(plan),
        wave1,
        wave2,
    ]
    for m in (p2.build_vox_models()["baliza"], p2.build_vox_models()["faro"], p2.build_vox_models()["grua"], p2.build_vox_models()["pesquero"], p2.build_vox_models()["bergantin"]):
        layers.append(m["blocks"])
    for m in p3v2.build_vox_models():
        layers.append(m["blocks"])
    for a in assets:
        layers.append(a["blocks"])
    layers.append(wave4)

    p3.BLOCK_RGB.update(BLOCK_RGB)
    for layer in layers:
        col_top: dict[tuple[int, int], tuple[int, str]] = {}
        for p in layer:
            if p["block"] == "minecraft:air":
                continue
            xz = (p["x"], p["z"])
            if xz not in col_top or p["y"] > col_top[xz][0]:
                col_top[xz] = (p["y"], p3.strip_props(p["block"]))
        for (px, pz), (_, blk) in col_top.items():
            if x0 <= px <= x1 and z0 <= pz <= z1:
                arr[pz - z0, px - x0] = BLOCK_RGB.get(blk, (190, 190, 190))

    sc = 8
    map_img = Image.fromarray(arr, mode="RGB").resize((mw * sc, mh * sc), Image.Resampling.NEAREST)
    canvas = Image.new("RGB", (1400, 880), (16, 20, 28))
    canvas.paste(map_img, (24, 52))
    draw = ImageDraw.Draw(canvas)

    draw.text((24, 18), "VILLA COSTERA FASE 4 v2 — Barrios-Jardin, 2 Parques, 2 Plazuelas y 4 Edificios (Dry-Run Offline)", fill=(130, 238, 220))
    draw.text((24, 34), f"Transitable a pie sin zanjas (BFS 3D): {len(walkable_xz)} celdas totales | 15/15 destinos conectados", fill=(115, 238, 145))

    card_pos = [(740, 52), (960, 52), (1180, 52), (740, 270), (960, 270), (1160, 270)]
    for a, (px, py) in zip(assets, card_pos):
        im = p3.render_ortho_strip(a["blocks"], view="front", scale=10)
        canvas.paste(im, (px, py + 20))
        draw.rectangle([(px - 2, py + 18), (px + im.width + 2, py + 20 + im.height + 2)], outline=(70, 90, 118))
        draw.text((px, py), a["title"], fill=(248, 214, 118))

    canvas.save(PREVIEW_V2_PATH, format="PNG")
    return PREVIEW_V2_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description="Reconstrucción Fase 4 v2 (Barrios-Jardín de Villa Costera).")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Valida BFS 3D y genera preview (CERO llamadas a MC).")
    group.add_argument("--live", action="store_true", help="Limpia barrios previos y construye Barrios-Jardín v2 en directo.")
    parser.add_argument("--wave-delay", type=float, default=0.8, help="Pausa entre oleadas en --live.")
    args = parser.parse_args()

    plan = p2.load_plan()
    print("=== Proyecto Villa Costera — Fase 4 v2: Barrios-Jardin Costeros ===")
    protected, existing_map = p4v1.collect_protected_blocks(plan)
    assets = build_vox_assets()
    wave0 = build_wave_0_cleanup(protected)
    wave1 = build_wave_1_plazuelas_and_avenues(plan, assets, protected)
    wave2 = build_wave_2_coastal_parks(plan, protected)
    wave4 = build_wave_4_workstations(protected)

    walkable_xz = validate_and_bfs_3d(plan, wave0, wave1, wave2, assets, wave4, protected, existing_map)
    preview = generate_v2_preview_png(plan, wave1, wave2, assets, wave4, walkable_xz)
    print(f"[Offline OK] Preview generado: {preview}")
    print(f"[Offline OK] 6 blueprints guardados en: {geometry.BLUEPRINTS_DIR}")

    if not args.live:
        print("[Dry-Run OK] CERO peticiones enviadas a Minecraft. Listo para grabar cuando quieras.")
        return

    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2000"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    delay = float(args.wave_delay)
    total_sent = 0
    total_sent += p2.send_wave_live("Oleada 0: Limpieza barrios previos (Fase 2 y 3 intactas)", wave0, batch_size=12000, delay=delay * 0.7)
    total_sent += p2.send_wave_live("Oleada 1: Plazuelas, Avenidas Anchas y Plintos", wave1, batch_size=10000, delay=delay)
    total_sent += p2.send_wave_live("Oleada 2: Parque del Faro y Parque Mirador del Espigon", wave2, batch_size=10000, delay=delay)

    for a in assets:
        for idx, sl in enumerate(a["slices"], 1):
            total_sent += p2.send_wave_live(f"{a['title']} (tramo {idx}/{len(a['slices'])})", sl, delay=delay * 0.7)

    total_sent += p2.send_wave_live("Oleada 4: Mesas de Oficio en Plazuelas y Parques", wave4, delay=delay)

    spawned = 0
    for ent in extra_inhabitants():
        cmd = f"summon minecraft:{ent['kind']} {ent['x']} {ent['y']} {ent['z']} {{PersistenceRequired:1b}}"
        mc_bridge.request_json("/mcp/command", {"command": cmd})
        spawned += 1
        time.sleep(0.1)
    print(f"  [LIVE] Oleada 5: {spawned} nuevos habitantes de parque/plazuela invocados")
    print(f"=== FASE 4 v2 COMPLETADA EN VIVO: {total_sent} bloques + {spawned} nuevos habitantes ===")


if __name__ == "__main__":
    main()
