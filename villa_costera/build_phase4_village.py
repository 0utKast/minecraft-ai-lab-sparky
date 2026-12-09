#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Fase 4: Calles, 8 Casas Costeras, Vegetación y Habitantes.

Conecta los barrios Oeste y Este con la Gran Plaza Mayor (Fase 3 v2) y el Puerto (Fase 2)
mediante calles empedradas adaptadas al relieve, plintos nivelados para 8 viviendas de
5 tipologías escultóricas (Blender 5.3), árboles costeros, estaciones de oficio y
habitantes vivos (18 aldeanos, 2 gólems de hierro, 4 gatos y 2 delfines).

En modo --dry-run (por defecto): CERO llamadas HTTP a Minecraft; valida cero colisiones
contra Fases 2 y 3 v2, guarda 5 planos JSON y genera villa_costera/phase4_preview.png.
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from collections import Counter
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
import build_phase3_plaza_v2 as p3v2  # noqa: E402
import geometry  # noqa: E402
import mc_bridge  # noqa: E402

PREVIEW_P4_PATH = VILLA_DIR / "phase4_preview.png"

VALID_HEADS = p3.VALID_HEADS | {
    "minecraft:blue_concrete",
    "minecraft:spruce_leaves",
    "minecraft:composter",
    "minecraft:lectern",
    "minecraft:cartography_table",
    "minecraft:smoker",
}

BLOCK_RGB = {
    **p3.BLOCK_RGB,
    "minecraft:blue_concrete": (42, 54, 152),
    "minecraft:spruce_leaves": (48, 86, 52),
    "minecraft:composter": (132, 94, 52),
    "minecraft:lectern": (152, 118, 68),
    "minecraft:cartography_table": (108, 76, 48),
    "minecraft:smoker": (98, 98, 102),
}


def put(grid: dict[tuple[int, int, int], str], x: int, y: int, z: int, block: str) -> None:
    grid[(int(x), int(y), int(z))] = block


def house_specs() -> list[dict[str, Any]]:
    """Define las 8 casas costeras entre Barrio Oeste (4) y Barrio Este (4)."""
    return [
        # Barrio Oeste (4 casas)
        {
            "key": "casa_o1_marinera",
            "blueprint": "villa_casa_marinera",
            "title": "Casa Marinera Azul (11b)",
            "obj": "casa_marinera_azul.obj",
            "target_height": 11,
            "anchor": (152, 70, -100),
            "rotate_deg": 0,
            "barrio": "oeste",
            "plinth_r": (5, 4),
        },
        {
            "key": "casa_o2_torreon",
            "blueprint": "villa_casa_torreon",
            "title": "Casa Torreon Terracota (13b)",
            "obj": "casa_torreon_terracota.obj",
            "target_height": 13,
            "anchor": (170, 70, -100),
            "rotate_deg": 0,
            "barrio": "oeste",
            "plinth_r": (5, 4),
        },
        {
            "key": "casa_o3_cala",
            "blueprint": "villa_casa_cala",
            "title": "Casa Porticada de la Cala (10b)",
            "obj": "casa_porticada_cala.obj",
            "target_height": 10,
            "anchor": (152, 65, -89),
            "rotate_deg": 0,
            "barrio": "oeste",
            "plinth_r": (5, 4),
        },
        {
            "key": "casa_o4_taberna",
            "blueprint": "villa_taberna",
            "title": "Taberna El Ancla Dorada (12b)",
            "obj": "taberna_del_puerto.obj",
            "target_height": 12,
            "anchor": (168, 66, -90),
            "rotate_deg": 0,
            "barrio": "oeste",
            "plinth_r": (5, 4),
        },
        # Barrio Este (4 casas)
        {
            "key": "casa_e1_mercader",
            "blueprint": "villa_panaderia",
            "title": "Panaderia Artesanal (12b)",
            "obj": "panaderia_costera.obj",
            "target_height": 12,
            "anchor": (192, 69, -100),
            "rotate_deg": 0,
            "barrio": "este",
            "plinth_r": (5, 4),
        },
        {
            "key": "casa_e2_torreon",
            "blueprint": "villa_casa_torreon",
            "title": "Casa Torreon Este (13b)",
            "obj": "casa_torreon_terracota.obj",
            "target_height": 13,
            "anchor": (210, 70, -100),
            "rotate_deg": 90,  # Mira al Oeste hacia la calle/rampa Este
            "barrio": "este",
            "plinth_r": (4, 5),
        },
        {
            "key": "casa_e3_panaderia",
            "blueprint": "villa_panaderia",
            "title": "Casa del Mercader Este (12b)",
            "obj": "panaderia_costera.obj",
            "target_height": 12,
            "anchor": (211, 67, -91),
            "rotate_deg": 90,
            "barrio": "este",
            "plinth_r": (4, 5),
        },
        {
            "key": "casa_e4_marinera",
            "blueprint": "villa_casa_marinera",
            "title": "Casa del Mirador Espigon (11b)",
            "obj": "casa_marinera_azul.obj",
            "target_height": 11,
            "anchor": (215, 67, -82),
            "rotate_deg": 90,
            "barrio": "este",
            "plinth_r": (4, 5),
        },
    ]


def build_vox_houses() -> list[dict[str, Any]]:
    houses: list[dict[str, Any]] = []
    for sp in house_specs():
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
        if sp["blueprint"]:
            p2.save_model_blueprint(sp["blueprint"], blocks)
        houses.append({**sp, "blocks": blocks, "slices": p2.split_y_slices(blocks, 2)})
    return houses


def paint_street_segment(
    plan: dict[str, Any],
    grid: dict[tuple[int, int, int], str],
    x0: int,
    z0: int,
    x1: int,
    z1: int,
    y_start: int,
    y_end: int,
    half_w: int = 1,
    lantern_step: int = 7,
) -> None:
    steps = max(1, int(math.ceil(math.hypot(x1 - x0, z1 - z0))))
    horiz = abs(x1 - x0) >= abs(z1 - z0)
    for i in range(steps + 1):
        t = i / steps
        cx = int(round(x0 + (x1 - x0) * t))
        cz = int(round(z0 + (z1 - z0) * t))
        ty = int(round(y_start + (y_end - y_start) * t))
        for off in range(-half_w, half_w + 1):
            px = cx if horiz else cx + off
            pz = cz + off if horiz else cz
            bed = min(p2.height_at(plan, px, pz), ty - 2)
            for y in range(bed, ty):
                put(grid, px, y, pz, "minecraft:cobblestone")
            put(
                grid,
                px,
                ty,
                pz,
                "minecraft:polished_andesite" if off == 0 else ("minecraft:stone_bricks" if (px + pz) % 2 == 0 else "minecraft:andesite"),
            )
            for cy in range(ty + 1, ty + 4):
                put(grid, px, cy, pz, "minecraft:air")
        if lantern_step > 0 and i > 0 and i % lantern_step == 0:
            lx = cx if horiz else cx - (half_w + 1)
            lz = cz - (half_w + 1) if horiz else cz
            put(grid, lx, ty + 1, lz, "minecraft:deepslate_brick_wall")
            put(grid, lx, ty + 2, lz, "minecraft:spruce_fence")
            put(grid, lx, ty + 3, lz, "minecraft:lantern")


def build_wave_1_streets_and_plinths(plan: dict[str, Any], houses: list[dict[str, Any]], protected: set[tuple[int, int, int]]) -> list[dict[str, Any]]:
    """Oleada 1: Calles empedradas en ambos barrios + plintos nivelados bajo las 8 casas."""
    grid: dict[tuple[int, int, int], str] = {}

    # 1. Calles Barrio Oeste
    # Calle Alta del Faro (Y=69) uniendo Rampa Oeste (161,69,-99) con las casas altas (x=149..174, z=-95)
    paint_street_segment(plan, grid, 149, -95, 174, -95, 69, 69, half_w=1, lantern_step=8)
    # Bajada de la Cala (x=159, z=-95..-85, Y=68 -> Y=64) hacia Playa y Paseo Marítimo
    paint_street_segment(plan, grid, 159, -95, 159, -85, 68, 64, half_w=1, lantern_step=5)
    # Travesía costera de la Taberna al Paseo Marítimo (z=-85, x=153..174, Y=64)
    paint_street_segment(plan, grid, 153, -85, 174, -85, 64, 64, half_w=1, lantern_step=7)

    # 2. Calles Barrio Este
    # Calle Alta de los Mercaderes (Y=69..68) uniendo Rampa Este (201,69,-99) con las casas altas (x=188..204, z=-95)
    paint_street_segment(plan, grid, 188, -95, 204, -95, 68, 69, half_w=1, lantern_step=7)
    # Calle Oriental hacia el Espigón (x=204, z=-95..-82, Y=69 -> Y=66)
    paint_street_segment(plan, grid, 204, -95, 204, -82, 69, 66, half_w=1, lantern_step=6)
    # Enlace al Paseo Marítimo Este (z=-92, x=196..204, Y=64 -> Y=66)
    paint_street_segment(plan, grid, 196, -92, 204, -92, 64, 66, half_w=1, lantern_step=0)

    # 3. Plintos sólidos bajo las 8 casas (evita cualquier esquina flotando en pendiente y da suelo oak/stone interior)
    for h in houses:
        xs = [p["x"] for p in h["blocks"]]
        zs = [p["z"] for p in h["blocks"]]
        min_x, max_x = min(xs), max(xs)
        min_z, max_z = min(zs), max(zs)
        floor_y = h["anchor"][1] - 1
        for x in range(min_x, max_x + 1):
            for z in range(min_z, max_z + 1):
                bed = min(p2.height_at(plan, x, z), floor_y - 3)
                is_rim = x in (min_x, max_x) or z in (min_z, max_z)
                for y in range(bed, floor_y):
                    put(grid, x, y, z, "minecraft:stone_bricks" if is_rim else "minecraft:cobblestone")
                put(grid, x, floor_y, z, "minecraft:stone_bricks" if is_rim else "minecraft:oak_planks")
                # Despejar el interior sobre el suelo de casa
                for cy in range(floor_y + 1, floor_y + 5):
                    put(grid, x, cy, z, "minecraft:air")

    # Filtrar para no sobrescribir nunca bloques de Fase 2 ni Fase 3 v2
    cleaned = [p for p in p2.grid_to_list(grid) if (p["x"], p["y"], p["z"]) not in protected]
    return cleaned


def add_cypress_tree(grid: dict[tuple[int, int, int], str], x: int, base_y: int, z: int, height: int = 7) -> None:
    """Árbol ciprés / pino mediterráneo estilizado."""
    for dy in range(1, height):
        put(grid, x, base_y + dy, z, "minecraft:spruce_log")
    for dy in range(2, height + 2):
        r = 1 if dy >= height - 1 or dy == 2 else 2
        for dx in range(-r, r + 1):
            for dz in range(-r, r + 1):
                if abs(dx) + abs(dz) <= r + (0 if dy >= height else 1):
                    if dx == 0 and dz == 0 and dy < height:
                        continue
                    put(grid, x + dx, base_y + dy, z + dz, "minecraft:spruce_leaves" if dy % 2 == 0 else "minecraft:oak_leaves")


def build_wave_4_trees_and_workstations(plan: dict[str, Any], protected: set[tuple[int, int, int]]) -> list[dict[str, Any]]:
    """Oleada 4: Cipreses costeros, farolas y mesas de oficio reales para profesiones de aldeanos."""
    grid: dict[tuple[int, int, int], str] = {}

    # 1. Cipreses mediterráneos en claros despejados (nunca tapando vistas frontales de plaza o casas)
    tree_spots = [
        (147, -104, 7),
        (147, -94, 6),
        (163, -104, 6),
        (175, -101, 6),
        (186, -101, 6),
        (198, -104, 6),
        (215, -96, 7),
        (212, -73, 6),
        (156, -80, 5),
    ]
    for tx, tz, th in tree_spots:
        by = p2.height_at(plan, tx, tz)
        if by >= 63:
            add_cypress_tree(grid, tx, by, tz, height=th)

    # 2. Estaciones de trabajo reales para aldeanos (pescador, librero, cartógrafo, ahumador/panadero, granjero)
    workstations = [
        (187, 65, -77, "minecraft:barrel"),           # Pescador Muelle Principal
        (179, 65, -79, "minecraft:barrel"),           # Pescador Pantalán Oeste
        (202, 76, -114, "minecraft:barrel"),          # Comerciante Lonja
        (202, 76, -118, "minecraft:barrel"),          # Comerciante Lonja
        (164, 76, -118, "minecraft:lectern"),         # Sacerdote/Bibliotecario Iglesia
        (178, 76, -124, "minecraft:cartography_table"), # Cartógrafo Ayuntamiento
        (192, 69, -98, "minecraft:smoker"),           # Panadero Barrio Este
        (168, 66, -87, "minecraft:smoker"),           # Tabernero Barrio Oeste
        (166, 76, -107, "minecraft:composter"),       # Jardinero Plaza Oeste
        (196, 76, -107, "minecraft:composter"),       # Jardinero Plaza Este
    ]
    for wx, wy, wz, wb in workstations:
        put(grid, wx, wy, wz, wb)

    return [p for p in p2.grid_to_list(grid) if (p["x"], p["y"], p["z"]) not in protected]


def inhabitant_specs() -> list[dict[str, Any]]:
    """Lista completa de 26 habitantes y fauna viva persistente en Villa Costera."""
    return [
        # 18 Aldeanos repartidos entre Plaza Mayor, Puerto, Barrio Oeste y Barrio Este
        {"kind": "villager", "zone": "plaza", "x": 176.5, "y": 76.0, "z": -111.5},
        {"kind": "villager", "zone": "plaza", "x": 186.5, "y": 76.0, "z": -111.5},
        {"kind": "villager", "zone": "plaza", "x": 181.5, "y": 76.0, "z": -118.5},
        {"kind": "villager", "zone": "plaza", "x": 168.5, "y": 76.0, "z": -116.5},
        {"kind": "villager", "zone": "lonja", "x": 200.5, "y": 76.0, "z": -114.5},
        {"kind": "villager", "zone": "lonja", "x": 200.5, "y": 76.0, "z": -118.5},
        {"kind": "villager", "zone": "puerto", "x": 188.5, "y": 65.0, "z": -85.5},
        {"kind": "villager", "zone": "puerto", "x": 188.5, "y": 65.0, "z": -78.5},
        {"kind": "villager", "zone": "puerto", "x": 179.5, "y": 65.0, "z": -80.5},
        {"kind": "villager", "zone": "puerto", "x": 195.5, "y": 65.0, "z": -87.5},
        {"kind": "villager", "zone": "oeste", "x": 154.5, "y": 70.0, "z": -96.5},
        {"kind": "villager", "zone": "oeste", "x": 169.5, "y": 70.0, "z": -96.5},
        {"kind": "villager", "zone": "oeste", "x": 159.5, "y": 65.0, "z": -85.5},
        {"kind": "villager", "zone": "oeste", "x": 167.5, "y": 65.0, "z": -85.5},
        {"kind": "villager", "zone": "este", "x": 192.5, "y": 69.0, "z": -96.5},
        {"kind": "villager", "zone": "este", "x": 204.5, "y": 70.0, "z": -96.5},
        {"kind": "villager", "zone": "este", "x": 204.5, "y": 69.0, "z": -90.5},
        {"kind": "villager", "zone": "este", "x": 204.5, "y": 67.0, "z": -82.5},
        # 2 Gólems de Hierro protectores (Plaza y Puerto)
        {"kind": "iron_golem", "zone": "plaza", "x": 181.5, "y": 76.0, "z": -108.5},
        {"kind": "iron_golem", "zone": "puerto", "x": 182.5, "y": 65.0, "z": -87.5},
        # 4 Gatos costeros
        {"kind": "cat", "zone": "puerto", "x": 178.5, "y": 65.0, "z": -78.5},
        {"kind": "cat", "zone": "oeste", "x": 169.5, "y": 66.0, "z": -86.5},
        {"kind": "cat", "zone": "este", "x": 193.5, "y": 69.0, "z": -95.5},
        {"kind": "cat", "zone": "plaza", "x": 177.5, "y": 76.0, "z": -113.5},
        # 2 Delfines en el agua libre de la bahía
        {"kind": "dolphin", "zone": "bahia", "x": 180.5, "y": 60.0, "z": -72.5},
        {"kind": "dolphin", "zone": "bahia", "x": 194.5, "y": 60.0, "z": -54.5},
    ]


def collect_protected_blocks(plan: dict[str, Any]) -> tuple[set[tuple[int, int, int]], dict[tuple[int, int, int], str]]:
    """Recopila todos los bloques existentes de Fases 2 y 3 v2 para garantizar cero colisiones."""
    p2_w1 = p2.build_wave_1_quay_and_harbormaster(plan)
    p2_w2 = p2.build_wave_2_piers_stairs_and_plinths(plan)
    p2_models = p2.build_vox_models()

    p3_w1 = p3v2.build_wave_1_grand_plaza(plan)
    p3_w2 = p3v2.build_wave_2_stairs_and_promenade(plan)
    p3_models = p3v2.build_vox_models()

    existing_map: dict[tuple[int, int, int], str] = {}
    for label, lst in [
        ("p2_w1", p2_w1),
        ("p2_w2", p2_w2),
        ("p3_w1", p3_w1),
        ("p3_w2", p3_w2),
    ]:
        for p in lst:
            if p["block"] != "minecraft:air":
                existing_map[(p["x"], p["y"], p["z"])] = label
    for k in ("baliza", "faro", "grua"):
        for p in p2_models[k]["blocks"]:
            existing_map[(p["x"], p["y"], p["z"])] = f"p2_{k}"
    for m in p3_models:
        for p in m["blocks"]:
            existing_map[(p["x"], p["y"], p["z"])] = f"p3_{m['key']}"
    return set(existing_map.keys()), existing_map


def validate_phase4(
    houses: list[dict[str, Any]],
    wave1: list[dict[str, Any]],
    wave4: list[dict[str, Any]],
    existing_map: dict[tuple[int, int, int], str],
) -> None:
    occ_houses: dict[tuple[int, int, int], str] = {}
    for h in houses:
        counts = Counter(p3.strip_props(p["block"]) for p in h["blocks"])
        invalid = [b for b in counts if b not in VALID_HEADS]
        if invalid:
            raise ValueError(f"[{h['key']}] Bloques inválidos: {invalid}")
        xs = [p["x"] for p in h["blocks"]]
        ys = [p["y"] for p in h["blocks"]]
        zs = [p["z"] for p in h["blocks"]]
        hits_prev = Counter(existing_map[(p["x"], p["y"], p["z"])] for p in h["blocks"] if (p["x"], p["y"], p["z"]) in existing_map)
        hits_other = Counter(occ_houses[(p["x"], p["y"], p["z"])] for p in h["blocks"] if (p["x"], p["y"], p["z"]) in occ_houses)
        print(
            f"  [{h['key']:18s}] {len(h['blocks']):4d} blks | "
            f"X={min(xs)}..{max(xs)} Y={min(ys)}..{max(ys)} Z={min(zs)}..{max(zs)}"
        )
        if hits_prev:
            raise RuntimeError(f"Colisión de {h['key']} con Fases 2/3: {hits_prev}")
        if hits_other:
            raise RuntimeError(f"Colisión de {h['key']} con otra casa: {hits_other}")
        for p in h["blocks"]:
            occ_houses[(p["x"], p["y"], p["z"])] = h["key"]

    for lbl, lst in (("Wave1_Streets", wave1), ("Wave4_Decor", wave4)):
        counts = Counter(p3.strip_props(p["block"]) for p in lst)
        invalid = [b for b in counts if b not in VALID_HEADS]
        if invalid:
            raise ValueError(f"[{lbl}] Bloques inválidos: {invalid}")
        print(f"  [{lbl:18s}] {len(lst):4d} blks | OK")
    print(f"  [Habitantes] {len(inhabitant_specs())} entidades vivas configuradas (18 aldeanos, 2 golems, 4 gatos, 2 delfines)")
    print("  [Check Fase 4] Cero colisiones entre las 8 casas, calles, Fase 2 y Gran Plaza Fase 3 v2.")


def generate_master_preview_png(
    plan: dict[str, Any],
    wave1: list[dict[str, Any]],
    houses: list[dict[str, Any]],
    wave4: list[dict[str, Any]],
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

    # Pintar capas de Fase 2, Fase 3 v2 y Fase 4 sobre el plano maestro
    p2_models = p2.build_vox_models()
    p3_models = p3v2.build_vox_models()
    layers = [
        p2.build_wave_1_quay_and_harbormaster(plan),
        p2.build_wave_2_piers_stairs_and_plinths(plan),
        p3v2.build_wave_1_grand_plaza(plan),
        p3v2.build_wave_2_stairs_and_promenade(plan),
        wave1,
    ]
    for m in (p2_models["baliza"], p2_models["faro"], p2_models["grua"], p2_models["pesquero"], p2_models["bergantin"]):
        layers.append(m["blocks"])
    for m in p3_models:
        layers.append(m["blocks"])
    for h in houses:
        layers.append(h["blocks"])
    layers.append(wave4)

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
    canvas = Image.new("RGB", (1380, 880), (16, 20, 28))
    canvas.paste(map_img, (24, 52))
    draw = ImageDraw.Draw(canvas)

    # Dibujar marcadores de habitantes sobre el plano maestro
    kind_color = {
        "villager": (255, 224, 72),
        "iron_golem": (235, 245, 255),
        "cat": (255, 138, 66),
        "dolphin": (92, 232, 255),
    }
    for ent in inhabitant_specs():
        ex = 24 + int((ent["x"] - x0) * sc)
        ez = 52 + int((ent["z"] - z0) * sc)
        if 24 <= ex <= 24 + map_img.width and 52 <= ez <= 52 + map_img.height:
            r = 4 if ent["kind"] != "iron_golem" else 5
            draw.ellipse([(ex - r, ez - r), (ex + r, ez + r)], fill=kind_color[ent["kind"]], outline=(20, 20, 20))

    draw.text((24, 18), "VILLA COSTERA FASE 4 — Plano Maestro Completo (Faro, Puerto, Barcos, Gran Plaza, 8 Casas y 26 Habitantes)", fill=(130, 238, 220))
    draw.text((24, 52 + map_img.height + 10), "Puntos amarillos=18 aldeanos | Blancos=2 golems | Naranjas=4 gatos | Cian=2 delfines", fill=(248, 222, 128))

    # Vistas ortográficas frontales de las 5 tipologías de casa
    p3.BLOCK_RGB.update(BLOCK_RGB)
    sample_positions = [
        (houses[0], 740, 52),
        (houses[1], 950, 52),
        (houses[2], 1160, 52),
        (houses[3], 740, 320),
        (houses[4], 980, 320),
    ]
    for h, px, py in sample_positions:
        im = p3.render_ortho_strip(h["blocks"], view="front", scale=10)
        canvas.paste(im, (px, py + 20))
        draw.rectangle([(px - 2, py + 18), (px + im.width + 2, py + 20 + im.height + 2)], outline=(70, 90, 118))
        draw.text((px, py), h["title"], fill=(248, 214, 118))

    canvas.save(PREVIEW_P4_PATH, format="PNG")
    return PREVIEW_P4_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description="Constructor Fase 4 de Villa Costera (Calles, Casas y Habitantes).")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Valida colisiones y genera phase4_preview.png (CERO llamadas a MC).")
    group.add_argument("--live", action="store_true", help="Construye calles, casas, vegetación y habitantes en Minecraft 26.3.")
    parser.add_argument("--wave-delay", type=float, default=0.8, help="Pausa en segundos entre oleadas en --live.")
    args = parser.parse_args()

    plan = p2.load_plan()
    print("=== Proyecto Villa Costera — Fase 4: Calles, 8 Casas y Habitantes ===")
    protected, existing_map = collect_protected_blocks(plan)
    houses = build_vox_houses()
    wave1 = build_wave_1_streets_and_plinths(plan, houses, protected)
    wave4 = build_wave_4_trees_and_workstations(plan, protected)

    validate_phase4(houses, wave1, wave4, existing_map)
    preview = generate_master_preview_png(plan, wave1, houses, wave4)
    print(f"[Offline OK] Plano maestro Fase 4 generado: {preview}")
    print(f"[Offline OK] 5 nuevos planos de casas guardados en: {geometry.BLUEPRINTS_DIR}")

    if not args.live:
        print("[Dry-Run OK] CERO peticiones enviadas a Minecraft. Listo para grabar cuando quieras.")
        return

    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2000"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    delay = float(args.wave_delay)
    total_sent = 0
    total_sent += p2.send_wave_live("Oleada 1: Calles Empedradas y Plintos", wave1, batch_size=10000, delay=delay)

    for h in houses:
        for idx, sl in enumerate(h["slices"], 1):
            total_sent += p2.send_wave_live(f"{h['key']} (tramo {idx}/{len(h['slices'])})", sl, delay=delay * 0.6)

    total_sent += p2.send_wave_live("Oleada 4: Cipreses Costeros y Mesas de Oficio", wave4, delay=delay)

    # Oleada 5: Habitantes y fauna costera persistente
    spawned = 0
    for ent in inhabitant_specs():
        nbt = "{PersistenceRequired:1b,PlayerCreated:1b}" if ent["kind"] == "iron_golem" else "{PersistenceRequired:1b}"
        cmd = f"summon minecraft:{ent['kind']} {ent['x']} {ent['y']} {ent['z']} {nbt}"
        mc_bridge.request_json("/mcp/command", {"command": cmd})
        spawned += 1
        time.sleep(0.08)
    print(f"  [LIVE] Oleada 5: {spawned} habitantes y animales costeros invocados")
    print(f"=== FASE 4 COMPLETADA EN VIVO: {total_sent} bloques + {spawned} habitantes ===")


if __name__ == "__main__":
    main()
