#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Escenas 3D realistas y «Pelles Starck»
para las 5 Placas de Historia de París piloto:
  1. Les bouquinistes de la Seine (Quai du Louvre — puestos «vert wagon»)
  2. Square du Vert-Galant (Punta de la Cité — bancos Davioud, farola, parterre y estela)
  3. Place de Grève / Hôtel de Ville (Atril histórico, farola y estandartes de París)
  4. Théâtre du Châtelet (Colonne Morris con carteles de los Ballets Rusos)
  5. La Tour de Nesle (Vestigio esquinero medieval con cadenas del Sena junto al Institut)

Uso:
  python paris_notre_dame/build_history_plaque_scenes.py --dry-run
  python paris_notre_dame/build_history_plaque_scenes.py --live
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
CHRONICLE_PATH = PARIS_DIR / "chronicles" / "placas_historia.json"
PREVIEW_PATH = PARIS_DIR / "paris_history_plaques_preview.png"

sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import mc_bridge  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# ARGB firmado 32 bits (#E8262A2E = gris carbón Starck)
STARCK_BG = int.from_bytes(bytes.fromhex("E8262A2E"), "big", signed=True)
MORRIS_POSTER_BG_1 = int.from_bytes(bytes.fromhex("E87A1F28"), "big", signed=True)
MORRIS_POSTER_BG_2 = int.from_bytes(bytes.fromhex("E8193B68"), "big", signed=True)

NON_SOLID = {
    "minecraft:air",
    "minecraft:cave_air",
    "minecraft:void_air",
    "minecraft:water",
    "minecraft:lava",
    "minecraft:short_grass",
    "minecraft:tall_grass",
    "minecraft:poppy",
    "minecraft:dandelion",
    "minecraft:blue_banner",
    "minecraft:red_banner",
}

DIR_TO_YAW: dict[str, int] = {
    "south": 0,    # +Z
    "west": 90,    # -X
    "north": 180,  # -Z
    "east": 270,   # +X
}

DIR_VEC: dict[str, tuple[int, int]] = {
    "south": (0, 1),
    "west": (-1, 0),
    "north": (0, -1),
    "east": (1, 0),
}


@dataclass(frozen=True)
class ScenePlan:
    scene_id: str
    title: str
    arr: str
    subtitle: str
    pelle_x: int
    pelle_y: int
    pelle_z: int
    pelle_axis: str  # "ns" | "ew"
    npc_x: float
    npc_z: float
    blocks: dict[tuple[int, int, int], str]
    posters: list[tuple[float, float, float, int, str, str, int]]  # x,y,z,yaw,hdr,body,bg


def _snbt_str(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def build_pelle_starck_nbt(title: str, arr: str, subtitle: str, yaw_deg: int, scale: float = 0.85) -> str:
    parts = [
        f'{{text:{_snbt_str("HISTOIRE DE PARIS · " + arr + chr(10))},color:"#F5C85C",bold:1b}}',
        f'{{text:{_snbt_str(title)},color:"white",bold:1b}}',
    ]
    if subtitle:
        parts.append(f'{{text:{_snbt_str(chr(10) + subtitle)},color:"#C8D0D8",bold:0b}}')
    s = f"{scale:.2f}f"
    extra_snbt = ",".join(parts)
    return (
        f'{{Tags:["paris_history_plaque"],billboard:"fixed",alignment:"center",'
        f'background:{STARCK_BG},brightness:{{block:15,sky:15}},'
        f'line_width:230,shadow:1b,see_through:0b,'
        f'Rotation:[{yaw_deg}f,0f],'
        f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[{s},{s},{s}]}},'
        f'text:{{text:"",extra:[{extra_snbt}]}}}}'
    )


def build_poster_nbt(header: str, body: str, yaw_deg: int, bg: int) -> str:
    extra_snbt = ",".join(
        [
            f'{{text:{_snbt_str(header + chr(10))},color:"#FFE082",bold:1b}}',
            f'{{text:{_snbt_str(body)},color:"white",bold:1b}}',
        ]
    )
    return (
        f'{{Tags:["paris_history_plaque"],billboard:"fixed",alignment:"center",'
        f'background:{bg},brightness:{{block:15,sky:15}},'
        f'line_width:155,shadow:0b,see_through:0b,'
        f'Rotation:[{yaw_deg}f,0f],'
        f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[0.56f,0.56f,0.56f]}},'
        f'text:{{text:"",extra:[{extra_snbt}]}}}}'
    )


def add_pelle_blocks(blocks: dict[tuple[int, int, int], str], x: int, y: int, z: int) -> None:
    blocks[(x, y, z)] = "minecraft:deepslate_brick_wall"
    blocks[(x, y + 1, z)] = "minecraft:iron_bars"
    blocks[(x, y + 2, z)] = "minecraft:deepslate_brick_wall"
    blocks[(x, y + 3, z)] = "minecraft:gray_concrete"
    blocks[(x, y + 4, z)] = "minecraft:stone_brick_slab[type=bottom]"


def _read_box(x1: int, y1: int, z1: int, x2: int, y2: int, z2: int) -> dict[tuple[int, int, int], str]:
    res = mc_bridge.request_json("/mcp/read_blocks", {"x1": x1, "y1": y1, "z1": z1, "x2": x2, "y2": y2, "z2": z2})
    pal = res.get("palette", [])
    grid: dict[tuple[int, int, int], str] = {}
    for dx, dy, dz, idx in res.get("blocks", []):
        name = pal[idx].split("[", 1)[0]
        grid[(x1 + dx, y1 + dy, z1 + dz)] = name
    return grid


def _ground_y_at(grid: dict[tuple[int, int, int], str], x: int, z: int, default_y: int) -> int:
    for y in range(74, 50, -1):
        blk = grid.get((x, y, z), "minecraft:air")
        if blk not in NON_SOLID:
            above = grid.get((x, y + 1, z), "minecraft:air")
            if above in NON_SOLID:
                return y + 1
    return default_y


def build_scene_bouquinistes(parapet_z: int = -459, ground_y: int = 64) -> ScenePlan:
    blocks: dict[tuple[int, int, int], str] = {}
    # 4 puestos típicos de bouquinistes («vert wagon») sobre el pretil norte del Quai du Louvre
    stall_starts = (-1028, -1024, -1019, -1015)
    for sx0 in stall_starts:
        for dx in range(3):
            bx = sx0 + dx
            # Caja principal verde sobre el pretil mirando hacia el Sena
            blocks[(bx, ground_y, parapet_z)] = "minecraft:green_terracotta"
            blocks[(bx, ground_y + 1, parapet_z)] = "minecraft:green_concrete"
            blocks[(bx, ground_y + 2, parapet_z)] = "minecraft:dark_prismarine_slab[type=bottom]"
            # Escaparate abierto con libros hacia el paseo (north = parapet_z - 1)
            blocks[(bx, ground_y, parapet_z - 1)] = "minecraft:green_terracotta"
            blocks[(bx, ground_y + 1, parapet_z - 1)] = (
                "minecraft:bookshelf" if dx == 1 else "minecraft:chiseled_bookshelf[facing=north]"
            )
            blocks[(bx, ground_y + 2, parapet_z - 1)] = "minecraft:warped_trapdoor[facing=north,half=top,open=false]"
        # Topes laterales de madera oscura
        blocks[(sx0 - 1, ground_y + 1, parapet_z)] = "minecraft:spruce_trapdoor[facing=west,open=true]"

    # Farolillo cálido sobre uno de los puestos centrales
    blocks[(-1019, ground_y + 2, parapet_z)] = "minecraft:lantern"

    px, py, pz = -1016, ground_y, parapet_z - 3
    add_pelle_blocks(blocks, px, py, pz)
    return ScenePlan(
        scene_id="bouquinistes",
        title="LES BOUQUINISTES DE LA SEINE",
        arr="1er ARR.",
        subtitle="Quai du Louvre · Vert wagon",
        pelle_x=px,
        pelle_y=py,
        pelle_z=pz,
        pelle_axis="ns",
        npc_x=-1021.5,
        npc_z=-463.5,
        blocks=blocks,
        posters=[],
    )


def build_scene_vert_galant(ground_y: int = 56) -> ScenePlan:
    blocks: dict[tuple[int, int, int], str] = {}
    # Bancos parisienses Davioud mirando al paseo
    for bx in (-1114, -1113, -1112):
        blocks[(bx, ground_y, -212)] = "minecraft:dark_oak_stairs[facing=south]"
        blocks[(bx, ground_y, -220)] = "minecraft:dark_oak_stairs[facing=north]"
    blocks[(-1115, ground_y, -212)] = "minecraft:warped_trapdoor[facing=west,open=true]"
    blocks[(-1111, ground_y, -212)] = "minecraft:warped_trapdoor[facing=east,open=true]"
    blocks[(-1115, ground_y, -220)] = "minecraft:warped_trapdoor[facing=west,open=true]"
    blocks[(-1111, ground_y, -220)] = "minecraft:warped_trapdoor[facing=east,open=true]"

    # Farola parisiense clásica
    lx, lz = -1118, -220
    blocks[(lx, ground_y, lz)] = "minecraft:deepslate_brick_wall"
    blocks[(lx, ground_y + 1, lz)] = "minecraft:iron_bars"
    blocks[(lx, ground_y + 2, lz)] = "minecraft:iron_bars"
    blocks[(lx, ground_y + 3, lz)] = "minecraft:lantern"
    blocks[(lx, ground_y + 4, lz)] = "minecraft:deepslate_brick_wall"

    # Parterre floral bajo el jardín
    for fx in range(-1122, -1119):
        for fz in range(-219, -216):
            blocks[(fx, ground_y - 1, fz)] = "minecraft:moss_block"
            blocks[(fx, ground_y, fz)] = "minecraft:flowering_azalea" if (fx + fz) % 2 == 0 else "minecraft:poppy"

    # Estela conmemorativa templaria / Enrique IV
    blocks[(-1121, ground_y, -214)] = "minecraft:chiseled_stone_bricks"
    blocks[(-1121, ground_y + 1, -214)] = "minecraft:stone_brick_wall"
    blocks[(-1121, ground_y + 2, -214)] = "minecraft:smooth_stone_slab[type=bottom]"

    px, py, pz = -1118, ground_y, -214
    add_pelle_blocks(blocks, px, py, pz)
    return ScenePlan(
        scene_id="vert_galant",
        title="SQUARE DU VERT-GALANT",
        arr="1er ARR.",
        subtitle="Île de la Cité · 1314–1884",
        pelle_x=px,
        pelle_y=py,
        pelle_z=pz,
        pelle_axis="ew",
        npc_x=-1115.5,
        npc_z=-216.5,
        blocks=blocks,
        posters=[],
    )


def build_scene_greve(ground_y: int = 64) -> ScenePlan:
    blocks: dict[tuple[int, int, int], str] = {}
    # Pedestal histórico + atril archivístico + estandartes azul y rojo de París
    blocks[(68, ground_y, -633)] = "minecraft:chiseled_stone_bricks"
    blocks[(68, ground_y + 1, -633)] = "minecraft:lectern[facing=west]"
    blocks[(67, ground_y, -633)] = "minecraft:smooth_stone_slab[type=bottom]"
    blocks[(67, ground_y + 1, -633)] = "minecraft:blue_banner[rotation=12]"
    blocks[(69, ground_y, -633)] = "minecraft:smooth_stone_slab[type=bottom]"
    blocks[(69, ground_y + 1, -633)] = "minecraft:red_banner[rotation=12]"

    # Farola parisiense junto al atril
    blocks[(70, ground_y, -627)] = "minecraft:deepslate_brick_wall"
    blocks[(70, ground_y + 1, -627)] = "minecraft:iron_bars"
    blocks[(70, ground_y + 2, -627)] = "minecraft:iron_bars"
    blocks[(70, ground_y + 3, -627)] = "minecraft:lantern"
    blocks[(70, ground_y + 4, -627)] = "minecraft:deepslate_brick_wall"

    px, py, pz = 68, ground_y, -627
    add_pelle_blocks(blocks, px, py, pz)
    return ScenePlan(
        scene_id="greve",
        title="PLACE DE GRÈVE",
        arr="4e ARR.",
        subtitle="Hôtel de Ville · Depuis 1357",
        pelle_x=px,
        pelle_y=py,
        pelle_z=pz,
        pelle_axis="ew",
        npc_x=66.5,
        npc_z=-630.5,
        blocks=blocks,
        posters=[],
    )


def build_scene_chatelet(ground_y: int = 64) -> ScenePlan:
    blocks: dict[tuple[int, int, int], str] = {}
    # Colonne Morris clásica parisiense (verde + cobre oxidado + remate dorado) en (-482, y, -538)
    mx, mz = -482, -538
    for dx, dz in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
        blocks[(mx + dx, ground_y, mz + dz)] = "minecraft:polished_deepslate"
    for dy in (1, 2, 3, 4):
        blocks[(mx, ground_y + dy, mz)] = "minecraft:green_terracotta"
        blocks[(mx + 1, ground_y + dy, mz)] = "minecraft:green_concrete" if dy in (2, 3) else "minecraft:dark_prismarine"
        blocks[(mx - 1, ground_y + dy, mz)] = "minecraft:green_concrete" if dy in (2, 3) else "minecraft:dark_prismarine"
        blocks[(mx, ground_y + dy, mz + 1)] = "minecraft:green_concrete" if dy in (2, 3) else "minecraft:dark_prismarine"
        blocks[(mx, ground_y + dy, mz - 1)] = "minecraft:green_concrete" if dy in (2, 3) else "minecraft:dark_prismarine"
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            blocks[(mx + dx, ground_y + 5, mz + dz)] = "minecraft:oxidized_copper"
    blocks[(mx, ground_y + 6, mz)] = "minecraft:gold_block"
    blocks[(mx, ground_y + 7, mz)] = "minecraft:lightning_rod"

    posters = [
        (mx + 1.56, ground_y + 3.0, mz + 0.5, DIR_TO_YAW["east"], "THÉÂTRE DU CHÂTELET", "BALLETS RUSSES\nSTRAVINSKI · PICASSO", MORRIS_POSTER_BG_1),
        (mx + 0.5, ground_y + 3.0, mz + 1.56, DIR_TO_YAW["south"], "SAISON LYRIQUE", "G. DAVIOUD · 1862\nMAHLER · DEBUSSY", MORRIS_POSTER_BG_2),
        (mx - 0.56, ground_y + 3.0, mz + 0.5, DIR_TO_YAW["west"], "BALLETS RUSSES", "PETROUCHKA · 1911\nNIJINSKY · PARADE", MORRIS_POSTER_BG_1),
    ]

    px, py, pz = -478, ground_y, -535
    add_pelle_blocks(blocks, px, py, pz)
    return ScenePlan(
        scene_id="chatelet",
        title="THÉÂTRE DU CHÂTELET",
        arr="1er ARR.",
        subtitle="1 Place du Châtelet · 1862",
        pelle_x=px,
        pelle_y=py,
        pelle_z=pz,
        pelle_axis="ew",
        npc_x=-477.5,
        npc_z=-538.5,
        blocks=blocks,
        posters=posters,
    )


def build_scene_nesle(ground_y: int = 64) -> ScenePlan:
    blocks: dict[tuple[int, int, int], str] = {}
    # Vestigio medieval esquinero de la Tour de Nesle (1200–1663) + anclaje de cadena del Sena
    rx, rz = -1355, -95
    tower_cols = [
        (0, 0, 5),
        (-1, 0, 4),
        (1, 0, 3),
        (0, -1, 4),
        (-1, -1, 3),
        (0, 1, 2),
        (-1, 1, 2),
    ]
    for dx, dz, h in tower_cols:
        for dy in range(h):
            if dy == 0:
                blk = "minecraft:mossy_stone_bricks"
            elif dy == h - 1:
                blk = "minecraft:stone_brick_stairs[facing=east]" if dx == 1 else "minecraft:cracked_stone_bricks"
            elif (dx + dy) % 3 == 0:
                blk = "minecraft:chiseled_stone_bricks"
            else:
                blk = "minecraft:stone_bricks"
            blocks[(rx + dx, ground_y + dy, rz + dz)] = blk
    # Cadena simbólica de hierro mirando hacia el Sena + farolillo medieval
    blocks[(rx + 1, ground_y + 1, rz - 1)] = "minecraft:iron_bars"
    blocks[(rx + 1, ground_y + 2, rz - 1)] = "minecraft:iron_bars"
    blocks[(rx + 1, ground_y + 3, rz - 1)] = "minecraft:lantern"

    px, py, pz = -1352, ground_y, -91
    add_pelle_blocks(blocks, px, py, pz)
    return ScenePlan(
        scene_id="nesle",
        title="LA TOUR DE NESLE",
        arr="6e ARR.",
        subtitle="Muralla Felipe Augusto · s. XIII",
        pelle_x=px,
        pelle_y=py,
        pelle_z=pz,
        pelle_axis="ew",
        npc_x=-1352.5,
        npc_z=-94.5,
        blocks=blocks,
        posters=[],
    )


def generate_all_plans(live_scan: bool = False) -> list[ScenePlan]:
    bq_parapet_z, bq_y = -459, 64
    vg_y = 56
    gr_y = 64
    ch_y = 64
    ne_y = 64

    if live_scan:
        # 1. Detectar pretil real norte en Quai du Louvre
        grid_bq = _read_box(-1030, 51, -472, -1012, 70, -448)
        for z in range(-470, -450):
            if grid_bq.get((-1020, 52, z)) == "minecraft:water" and grid_bq.get((-1020, 63, z - 1), "minecraft:air") not in NON_SOLID:
                bq_parapet_z = z - 1
                bq_y = _ground_y_at(grid_bq, -1020, bq_parapet_z - 2, 64)
                break
        # 2. Detectar cota real de Square du Vert-Galant, Grève, Châtelet, Nesle
        grid_vg = _read_box(-1124, 52, -222, -1108, 66, -210)
        vg_y = _ground_y_at(grid_vg, -1115, -216, 56)
        grid_gr = _read_box(60, 60, -636, 74, 72, -624)
        gr_y = _ground_y_at(grid_gr, 68, -630, 64)
        grid_ch = _read_box(-486, 60, -544, -474, 72, -532)
        ch_y = _ground_y_at(grid_ch, -480, -538, 64)
        grid_ne = _read_box(-1358, 60, -100, -1346, 72, -88)
        ne_y = _ground_y_at(grid_ne, -1352, -94, 64)

    return [
        build_scene_bouquinistes(parapet_z=bq_parapet_z, ground_y=bq_y),
        build_scene_vert_galant(ground_y=vg_y),
        build_scene_greve(ground_y=gr_y),
        build_scene_chatelet(ground_y=ch_y),
        build_scene_nesle(ground_y=ne_y),
    ]


def render_preview(plans: list[ScenePlan]) -> Path:
    cell_w, cell_h = 300, 290
    cols = 3
    rows = 2
    img = Image.new("RGB", (cols * cell_w + 40, rows * cell_h + 90), (14, 18, 24))
    draw = ImageDraw.Draw(img)
    f_hdr = ImageFont.load_default()

    draw.text((20, 16), "PARIS MONUMENTAL — 5 PLACAS HISTÓRICAS PILOT («PELLES STARCK» + ESCENAS 3D)", fill=(246, 224, 152), font=f_hdr)
    draw.text((20, 38), "Quai du Louvre (Vert Wagon) · Vert-Galant · Place de Grève · Châtelet (Colonne Morris) · Tour de Nesle", fill=(140, 215, 245), font=f_hdr)

    block_col = {
        "green_terracotta": (44, 108, 68),
        "green_concrete": (64, 134, 80),
        "dark_prismarine_slab": (42, 118, 104),
        "dark_prismarine": (40, 112, 98),
        "bookshelf": (156, 114, 68),
        "chiseled_bookshelf": (140, 102, 58),
        "warped_trapdoor": (46, 132, 112),
        "deepslate_brick_wall": (68, 72, 82),
        "iron_bars": (132, 142, 154),
        "gray_concrete": (92, 96, 102),
        "stone_brick_slab": (146, 148, 152),
        "dark_oak_stairs": (92, 60, 34),
        "lantern": (250, 210, 102),
        "moss_block": (88, 142, 68),
        "flowering_azalea": (188, 102, 166),
        "poppy": (218, 52, 48),
        "chiseled_stone_bricks": (152, 152, 146),
        "stone_brick_wall": (142, 142, 136),
        "lectern": (176, 132, 74),
        "blue_banner": (42, 88, 198),
        "red_banner": (196, 48, 48),
        "polished_deepslate": (76, 80, 90),
        "oxidized_copper": (78, 168, 134),
        "gold_block": (246, 204, 62),
        "stone_bricks": (148, 148, 144),
        "mossy_stone_bricks": (110, 138, 96),
        "cracked_stone_bricks": (132, 132, 128),
    }

    for idx, plan in enumerate(plans):
        col = idx % cols
        row = idx // cols
        ox = 20 + col * cell_w
        oy = 70 + row * cell_h
        draw.rectangle([ox + 4, oy + 4, ox + cell_w - 8, oy + cell_h - 8], fill=(22, 27, 36), outline=(74, 92, 118))
        draw.text((ox + 14, oy + 12), f"{idx + 1}. {plan.title}", fill=(248, 224, 150), font=f_hdr)
        draw.text((ox + 14, oy + 28), f"{plan.arr} | {plan.subtitle} | {len(plan.blocks)} bloques", fill=(160, 220, 185), font=f_hdr)

        xs = [k[0] for k in plan.blocks] + [int(round(plan.npc_x))]
        zs = [k[2] for k in plan.blocks] + [int(round(plan.npc_z))]
        cx = 0.5 * (min(xs) + max(xs))
        cz = 0.5 * (min(zs) + max(zs))
        scale = 12

        # Draw top-most block per (x,z)
        top_blk: dict[tuple[int, int], tuple[int, str]] = {}
        for (bx, by, bz), bname in plan.blocks.items():
            short = bname.split("[", 1)[0].replace("minecraft:", "")
            prev = top_blk.get((bx, bz))
            if prev is None or by > prev[0]:
                top_blk[(bx, bz)] = (by, short)

        mid_x = ox + cell_w // 2
        mid_y = oy + 165
        for (bx, bz), (_, short) in top_blk.items():
            px = int(round(mid_x + (bx - cx) * scale))
            py = int(round(mid_y + (bz - cz) * scale))
            c = block_col.get(short, (180, 185, 195))
            draw.rectangle([px - 5, py - 5, px + 5, py + 5], fill=c, outline=(12, 14, 18))

        # Pelle Starck marker
        px = int(round(mid_x + (plan.pelle_x - cx) * scale))
        py = int(round(mid_y + (plan.pelle_z - cz) * scale))
        draw.ellipse([px - 6, py - 6, px + 6, py + 6], outline=(255, 220, 90), width=2)

        # NPC marker
        nx = int(round(mid_x + (plan.npc_x - cx) * scale))
        nz = int(round(mid_y + (plan.npc_z - cz) * scale))
        draw.ellipse([nx - 5, nz - 5, nx + 5, nz + 5], fill=(95, 235, 255), outline=(0, 0, 0))
        draw.text((nx + 7, nz - 5), "NPC", fill=(95, 235, 255), font=f_hdr)

    img.save(PREVIEW_PATH, format="PNG")
    return PREVIEW_PATH


def inject_live(plans: list[ScenePlan]) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    for idx, plan in enumerate(plans, start=1):
        xs = [k[0] for k in plan.blocks]
        zs = [k[2] for k in plan.blocks]
        x0, x1 = min(xs) - 6, max(xs) + 6
        z0, z1 = min(zs) - 6, max(zs) + 6
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {x0} {z0} {x1} {z1}"})
        time.sleep(0.25)

        try:
            mc_bridge.request_json(
                "/mcp/command",
                {
                    "command": (
                        f"execute positioned {plan.pelle_x} {plan.pelle_y} {plan.pelle_z} "
                        f"if entity @e[tag=paris_history_plaque,distance=..16] "
                        f"run kill @e[tag=paris_history_plaque,distance=..16]"
                    )
                },
            )
        except mc_bridge.BridgeConnectionError:
            pass

        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in sorted(plan.blocks.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))]
        mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload}, timeout=30.0)

        faces = ("north", "south") if plan.pelle_axis == "ns" else ("east", "west")
        for facing in faces:
            vx, vz = DIR_VEC[facing]
            sx = plan.pelle_x + 0.5 + vx * 0.56
            sz = plan.pelle_z + 0.5 + vz * 0.56
            yaw = DIR_TO_YAW[facing]
            nbt = build_pelle_starck_nbt(plan.title, plan.arr, plan.subtitle, yaw)
            res = mc_bridge.request_json("/mcp/command", {"command": f"summon minecraft:text_display {sx:.2f} {plan.pelle_y + 3.45:.2f} {sz:.2f} {nbt}"})
            if not res.get("ok"):
                raise RuntimeError(f"Error al crear Pelle Starck {plan.title}: {res}")

        for px, py, pz, pyaw, hdr, body, pbg in plan.posters:
            nbt_p = build_poster_nbt(hdr, body, pyaw, pbg)
            res_p = mc_bridge.request_json("/mcp/command", {"command": f"summon minecraft:text_display {px:.2f} {py:.2f} {pz:.2f} {nbt_p}"})
            if not res_p.get("ok"):
                raise RuntimeError(f"Error al crear cartel Colonne Morris: {res_p}")

        print(f"  [{idx}/5] {plan.title:30s} | Y={plan.pelle_y} | {len(payload):3d} bloques + Pelle Starck OK", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error al guardar con /mcp/save: {save_res}")
    print("=== 5 ESCENAS + PELLES STARCK COLOCADAS Y GUARDADAS (/mcp/save OK) ===")


def main() -> None:
    parser = argparse.ArgumentParser(description="Escenas 3D realistas y Pelles Starck para Placas de Historia de París.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida bloques y genera preview PNG.")
    grp.add_argument("--live", action="store_true", help="Construye las 5 escenas en Minecraft en vivo.")
    args = parser.parse_args()

    plans = generate_all_plans(live_scan=bool(args.live))
    preview = render_preview(plans)
    total_blocks = sum(len(p.blocks) for p in plans)
    print(f"VALIDADAS {len(plans)} ESCENAS PILOTO ({total_blocks} bloques) | Preview: {preview}")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft.")
        return
    inject_live(plans)


if __name__ == "__main__":
    main()
