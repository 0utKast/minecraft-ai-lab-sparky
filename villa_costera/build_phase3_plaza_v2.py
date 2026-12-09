#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Fase 3 v2: Gran Plaza Mayor Abierta en U (57 x 29).

Rediseño completo para convertir la Plaza Mayor en una gran plaza costera amplia,
despejada y 100% recorrible a pie, rodeada en U por:
  - Oeste: Iglesia Santa María del Mar (mirando al Este hacia la plaza, puerta abierta)
  - Norte: Ayuntamiento Costero (mirando al Sur, soportales transitables)
  - Este : Lonja Porticada del Mercado (mirando al Oeste, galería de 4 arcos transitables)
  - Centro: Fuente ligera de bordillo bajo (1b) con agua y rosa de los vientos

Incluye verificación automática por BFS peatonal en --dry-run (CERO llamadas HTTP)
y genera villa_costera/phase3_v2_preview.png.
"""

from __future__ import annotations

import argparse
import math
import sys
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
import geometry  # noqa: E402
import mc_bridge  # noqa: E402

PREVIEW_V2_PATH = VILLA_DIR / "phase3_v2_preview.png"


def put(grid: dict[tuple[int, int, int], str], x: int, y: int, z: int, block: str) -> None:
    grid[(int(x), int(y), int(z))] = block


def build_wave_0_cleanup() -> list[dict[str, Any]]:
    """Oleada 0: Limpia el volumen aéreo de la Fase 3 anterior sin tocar el puerto (Z >= -90)."""
    blocks: list[dict[str, Any]] = []
    # Volumen superior de la plaza y monumentos anteriores (Y=76..109, Z=-135..-104)
    for y in range(76, 110):
        for z in range(-135, -104):
            for x in range(151, 211):
                blocks.append({"x": x, "y": y, "z": z, "block": "minecraft:air"})
    # Limpiar restos de muros/cartel sobre la escalinata anterior (Z=-105..-91, Y=66..85)
    for y in range(66, 86):
        for z in range(-105, -90):
            for x in range(175, 188):
                blocks.append({"x": x, "y": y, "z": z, "block": "minecraft:air"})
    return blocks


def build_wave_1_grand_plaza(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Oleada 1: Gran explanada en U (57x29, X=153..209, Z=-133..-105, Y=75) y bastión costero."""
    grid: dict[tuple[int, int, int], str] = {}

    # 1. Retirar postes provisionales de Fase 1 en el área ampliada
    for sx, sz in ((180, -112), (172, -116), (188, -116)):
        h = p2.height_at(plan, sx, sz)
        for dy in range(1, 7):
            put(grid, sx, h + dy, sz, "minecraft:air")

    # 2. Explanada principal 57x29 a Y = 75 + cimentación sólida perimetral hasta el terreno
    for x in range(153, 210):
        for z in range(-133, -104):
            # Chaflán suave en esquinas exteriores
            if (x in (153, 209) and z in (-133, -105)):
                continue
            cur_h = p2.height_at(plan, x, z)
            is_outer = x in (153, 154, 208, 209) or z in (-133, -132, -105)
            bed = min(cur_h, 64) if is_outer else min(cur_h, 68)
            for y in range(bed, 75):
                if is_outer:
                    put(grid, x, y, z, "minecraft:deepslate_bricks" if y <= 67 else "minecraft:stone_bricks")
                else:
                    put(grid, x, y, z, "minecraft:cobblestone")

            # Pavimento mediterráneo amplio y despejado a Y = 75
            dx = x - 181
            dz = z - (-113)
            dist = math.hypot(dx, dz)
            if abs(dx) <= 2 and z >= -121:
                tile = "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:stone_bricks"
            elif abs(dz) <= 1 and 166 <= x <= 196:
                tile = "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone"
            elif 4.0 <= dist <= 5.2:
                tile = "minecraft:deepslate_bricks"
            elif 5.2 < dist <= 7.8 and (abs(dx) <= 1 or abs(dz) <= 1 or abs(abs(dx) - abs(dz)) <= 1):
                tile = "minecraft:quartz_block"
            elif z in (-105, -133) or x in (154, 208):
                tile = "minecraft:polished_andesite"
            elif (x + z) % 4 == 0:
                tile = "minecraft:smooth_sandstone"
            elif (x - z) % 5 == 0:
                tile = "minecraft:andesite"
            else:
                tile = "minecraft:stone_bricks"
            put(grid, x, 75, z, tile)

            # Despejar cualquier saliente de terreno sobre Y=75
            clear_top = max(84, cur_h + 4)
            for y in range(76, clear_top + 1):
                put(grid, x, y, z, "minecraft:air")

    # 3. Contrafuertes decorativos en bastión Norte/Oeste/Este y pretiles bajos perimetrales (sin bloquear edificios)
    for x in range(155, 208):
        if x % 8 == 1:
            for y in range(64, 76):
                put(grid, x, y, -134, "minecraft:deepslate_bricks")
            put(grid, x, 76, -134, "minecraft:stone_brick_wall")
            put(grid, x, 77, -134, "minecraft:lantern")
        # Pretil trasero norte fuera de la huella del Ayuntamiento (x < 173 o x > 189)
        if x < 173 or x > 189:
            put(grid, x, 76, -133, "minecraft:stone_brick_wall")

    return p2.grid_to_list(grid)


def build_wave_2_stairs_and_promenade(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Oleada 2: Gran Escalinata Plaza->Puerto, mirador abierto, bancos y bajadas a barrios."""
    grid: dict[tuple[int, int, int], str] = {}

    # 1. Gran Escalinata (x = 177..185, z = -105..-91) -> paso central X=179..183 libre hasta Y=75!
    stair_profile = [
        (-91, 65, True), (-92, 66, True), (-93, 67, True), (-94, 68, True),
        (-95, 68, False), (-96, 69, True), (-97, 70, True), (-98, 71, True),
        (-99, 71, False), (-100, 71, False), (-101, 71, False),
        (-102, 72, True), (-103, 73, True), (-104, 74, True), (-105, 75, False),
    ]
    for z, sy, is_step in stair_profile:
        for x in range(177, 186):
            is_parapet = x in (177, 178, 184, 185)
            bed = min(p2.height_at(plan, x, z), 63)
            for y in range(bed, sy):
                put(grid, x, y, z, "minecraft:stone_bricks" if is_parapet else "minecraft:cobblestone")
            if is_parapet:
                put(grid, x, sy, z, "minecraft:stone_bricks")
                if not (-101 <= z <= -99):
                    put(grid, x, sy + 1, z, "minecraft:deepslate_bricks" if x in (177, 185) else "minecraft:stone_brick_wall")
                    if z in (-92, -95, -104) and x in (177, 185):
                        put(grid, x, sy + 2, z, "minecraft:lantern")
            else:
                put(
                    grid,
                    x,
                    sy,
                    z,
                    "minecraft:stone_brick_stairs[facing=north,half=bottom]" if is_step else "minecraft:polished_andesite",
                )
            for cy in range(sy + (1 if not is_parapet else 3), sy + 9):
                put(grid, x, cy, z, "minecraft:air")

    # 2. Mirador Sur abierto (z = -105, tramos X=155..176 y X=186..207) con bancos puntuales y farolas espaciadas
    for x in range(155, 208):
        if 177 <= x <= 185:
            continue
        # Dejar aberturas de 3 bloques para las rampas laterales hacia Barrio Oeste (161..163) y Barrio Este (199..201)
        if 160 <= x <= 162 or 200 <= x <= 202:
            continue
        if x % 8 == 3:
            put(grid, x, 76, -105, "minecraft:deepslate_brick_wall")
            put(grid, x, 77, -105, "minecraft:spruce_fence")
            put(grid, x, 78, -105, "minecraft:lantern")
        else:
            put(grid, x, 76, -105, "minecraft:stone_brick_wall")
        if x in (169, 170, 192, 193):
            put(grid, x, 76, -106, "minecraft:spruce_stairs[facing=south,half=bottom]")

    # 3. Rampas empedradas amplias bajando hacia BARRIO_OESTE (161, 69, -100) y BARRIO_ESTE (201, 69, -100)
    for base_x in (161, 201):
        for idx, (dz, ty) in enumerate(((-105, 75), (-104, 74), (-103, 73), (-102, 72), (-101, 71), (-100, 70), (-99, 69))):
            for ox in (-1, 0, 1):
                px = base_x + ox
                bed = min(p2.height_at(plan, px, dz), ty - 2)
                for y in range(bed, ty):
                    put(grid, px, y, dz, "minecraft:cobblestone")
                put(grid, px, ty, dz, "minecraft:stone_brick_stairs[facing=north,half=bottom]" if ty < 75 and ty > 69 else "minecraft:polished_andesite")
                for cy in range(ty + 1, ty + 5):
                    put(grid, px, cy, dz, "minecraft:air")
            if idx in (1, 5):
                put(grid, base_x + 2, ty + 1, dz, "minecraft:stone_brick_wall")
                put(grid, base_x + 2, ty + 2, dz, "minecraft:lantern")

    return p2.grid_to_list(grid)


def build_vox_models() -> list[dict[str, Any]]:
    """Voxeliza Arco-Mirador, Fuente Ligera v2, Lonja, Ayuntamiento v2 e Iglesia v2."""
    arco = geometry.voxelize_obj(
        p2.MODELS_DIR / "arco_mirador.obj",
        target_height=11,
        anchor_x=181,
        anchor_y=72,
        anchor_z=-100,
        hollow=False,
        use_mtl_colors=True,
        center_xz=True,
    )
    p2.save_model_blueprint("villa_arco", arco)

    # Fuente Ligera (bordillo 1b a Y=76 + lámina de agua Y=76, centro en (181, 76, -113))
    fuente_raw = geometry.voxelize_obj(
        p2.MODELS_DIR / "fuente_plaza_v2.obj",
        target_height=7,
        anchor_x=181,
        anchor_y=76,
        anchor_z=-113,
        hollow=False,
        use_mtl_colors=True,
        center_xz=True,
    )
    fuente_grid = {(p["x"], p["y"], p["z"]): p["block"] for p in fuente_raw}
    for dx in (-2, -1, 0, 1, 2):
        for dz in (-2, -1, 0, 1, 2):
            if math.hypot(dx, dz) <= 2.25 and (181 + dx, 76, -113 + dz) not in fuente_grid:
                fuente_grid[(181 + dx, 76, -113 + dz)] = "minecraft:water"
    fuente = p2.grid_to_list(fuente_grid)
    p2.save_model_blueprint("villa_fuente", fuente)

    # Lonja Porticada (lado Este mirando al Oeste -X): ancla (203, 76, -116)
    lonja = geometry.voxelize_obj(
        p2.MODELS_DIR / "lonja_porticada.obj",
        target_height=14,
        anchor_x=203,
        anchor_y=76,
        anchor_z=-116,
        hollow=False,
        use_mtl_colors=True,
        center_xz=True,
    )
    p2.save_model_blueprint("villa_lonja", lonja)

    # Ayuntamiento Costero v2 (lado Norte mirando al Sur +Z): ancla (181, 76, -127)
    ayto = geometry.voxelize_obj(
        p2.MODELS_DIR / "ayuntamiento_costero_v2.obj",
        target_height=22,
        anchor_x=181,
        anchor_y=76,
        anchor_z=-127,
        hollow=False,
        use_mtl_colors=True,
        center_xz=True,
    )
    p2.save_model_blueprint("villa_ayuntamiento", ayto)

    # Iglesia Costera v2 (lado Oeste mirando al Este +X): ancla (161, 76, -116) -> 100% apoyada en bastión X>=153
    iglesia = geometry.voxelize_obj(
        p2.MODELS_DIR / "iglesia_costera_v2.obj",
        target_height=31,
        anchor_x=161,
        anchor_y=76,
        anchor_z=-116,
        hollow=False,
        use_mtl_colors=True,
        center_xz=True,
    )
    p2.save_model_blueprint("villa_iglesia", iglesia)

    return [
        {"key": "arco", "title": "Arco-Mirador Puerta del Puerto (11b)", "blocks": arco, "slices": p2.split_y_slices(arco, 2), "view": "front", "scale": 8},
        {"key": "fuente", "title": "Fuente Ligera Rosa de los Vientos (7b)", "blocks": fuente, "slices": p2.split_y_slices(fuente, 2), "view": "front", "scale": 9},
        {"key": "lonja", "title": "Lonja Porticada del Mercado (14b)", "blocks": lonja, "slices": p2.split_y_slices(lonja, 3), "view": "side", "scale": 7},
        {"key": "ayuntamiento", "title": "Ayuntamiento Costero Soportales (22b)", "blocks": ayto, "slices": p2.split_y_slices(ayto, 5), "view": "front", "scale": 6},
        {"key": "iglesia", "title": "Iglesia Santa Maria del Mar (31b)", "blocks": iglesia, "slices": p2.split_y_slices(iglesia, 6), "view": "side", "scale": 5},
    ]


def verify_walkability_and_bounds(
    wave0: list[dict[str, Any]],
    wave1: list[dict[str, Any]],
    wave2: list[dict[str, Any]],
    models: list[dict[str, Any]],
) -> set[tuple[int, int]]:
    """Simula el mundo 3D resultante y ejecuta BFS peatonal desde la llegada de la escalinata."""
    world: dict[tuple[int, int, int], str] = {}
    for batch in (wave0, wave1, wave2):
        for p in batch:
            world[(p["x"], p["y"], p["z"])] = p["block"]
    for m in models:
        for p in m["blocks"]:
            world[(p["x"], p["y"], p["z"])] = p["block"]

    for label, blks in [("Wave1_Plaza", wave1), ("Wave2_Stairs", wave2)] + [(f"Model_{m['key']}", m["blocks"]) for m in models]:
        counts = Counter(p3.strip_props(p["block"]) for p in blks)
        invalid = [b for b in counts if b not in p3.VALID_HEADS]
        if invalid:
            raise ValueError(f"[{label}] Bloques inválidos: {invalid}")
        xs, ys, zs = [p["x"] for p in blks], [p["y"] for p in blks], [p["z"] for p in blks]
        if max(zs) >= -90:
            raise RuntimeError(f"[{label}] Invade Fase 2 (max_z={max(zs)} >= -90)")
        top = ", ".join(f"{b.split(':')[1]}:{c}" for b, c in counts.most_common(4))
        print(f"  [{label:18s}] {len(blks):5d} bloques | X={min(xs)}..{max(xs)} Y={min(ys)}..{max(ys)} Z={min(zs)}..{max(zs)} | {top}")

    # Solapamiento entre los 5 modelos entre sí
    occ: dict[tuple[int, int, int], str] = {}
    for m in models:
        hits = []
        for p in m["blocks"]:
            c = (p["x"], p["y"], p["z"])
            if c in occ:
                hits.append(occ[c])
            occ[c] = m["key"]
        if hits:
            raise RuntimeError(f"Solapamiento entre monumentos en {m['key']}: {Counter(hits)}")

    # BFS peatonal sobre plano Y=75 (pies en Y=76, cabeza en Y=77 deben ser air/ausentes)
    non_blocking = {"minecraft:air", "minecraft:lantern"}

    def is_walkable(x: int, z: int) -> bool:
        floor_b = p3.strip_props(world.get((x, 75, z), "minecraft:air"))
        if floor_b in ("minecraft:air", "minecraft:water"):
            return False
        feet_b = p3.strip_props(world.get((x, 76, z), "minecraft:air"))
        head_b = p3.strip_props(world.get((x, 77, z), "minecraft:air"))
        return (feet_b in non_blocking) and (head_b in non_blocking)

    start = (181, -105)
    if not is_walkable(*start):
        raise RuntimeError(f"La llegada de la escalinata {start} no es transitable!")

    visited: set[tuple[int, int]] = {start}
    q = deque([start])
    while q:
        cx, cz = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = cx + dx, cz + dz
            if not (152 <= nx <= 210 and -134 <= nz <= -105):
                continue
            if (nx, nz) not in visited and is_walkable(nx, nz):
                visited.add((nx, nz))
                q.append((nx, nz))

    required_waypoints = {
        "Fuente Sur": (181, -108),
        "Fuente Norte": (181, -118),
        "Fuente Oeste": (176, -113),
        "Fuente Este": (186, -113),
        "Frente Iglesia": (170, -116),
        "Interior Nave Iglesia": (162, -116),
        "Soportales Ayuntamiento": (181, -121),
        "Interior Galeria Ayto": (181, -123),
        "Frente Lonja": (197, -116),
        "Galeria Interior Lonja": (202, -116),
        "Esquina NO Plaza": (169, -124),
        "Esquina NE Plaza": (193, -124),
        "Mirador Sur Oeste": (168, -106),
        "Mirador Sur Este": (194, -106),
    }
    unreachable = {k: v for k, v in required_waypoints.items() if v not in visited}
    print(f"  [BFS Peatonal] Celdas planas transitables conectadas a Y=75: {len(visited)} bloques libres")
    if len(visited) < 450:
        raise RuntimeError(f"Plaza demasiado pequeña: {len(visited)} < 450 celdas transitables")
    if unreachable:
        raise RuntimeError(f"Puntos clave inaccesibles a pie en la plaza: {unreachable}")
    print("  [Check Accesibilidad] 14/14 puntos clave (fuente, interiores de Iglesia/Ayto/Lonja y miradores) 100% transitables a pie!")
    return visited


def generate_v2_preview_png(
    plan: dict[str, Any],
    wave1: list[dict[str, Any]],
    wave2: list[dict[str, Any]],
    models: list[dict[str, Any]],
    walkable_cells: set[tuple[int, int]],
) -> Path:
    x0, x1 = 148, 214
    z0, z1 = -136, -86
    mw, mh = x1 - x0 + 1, z1 - z0 + 1
    sea = int(plan["sea_level"])

    arch_arr = np.zeros((mh, mw, 3), dtype=np.uint8)
    for z in range(z0, z1 + 1):
        for x in range(x0, x1 + 1):
            h = p2.height_at(plan, x, z)
            if h < sea:
                arch_arr[z - z0, x - x0] = (32, 96, 184)
            elif h == sea:
                arch_arr[z - z0, x - x0] = (218, 198, 134)
            else:
                k = min(1.0, (h - sea) / 18.0)
                arch_arr[z - z0, x - x0] = (int(64 + k * 84), int(128 + k * 38), int(58 + k * 40))

    p2_w1 = p2.build_wave_1_quay_and_harbormaster(plan)
    for layer in (p2_w1, wave1, wave2):
        col_top: dict[tuple[int, int], tuple[int, str]] = {}
        for p in layer:
            if p["block"] == "minecraft:air":
                continue
            xz = (p["x"], p["z"])
            if xz not in col_top or p["y"] > col_top[xz][0]:
                col_top[xz] = (p["y"], p3.strip_props(p["block"]))
        for (px, pz), (_, blk) in col_top.items():
            if x0 <= px <= x1 and z0 <= pz <= z1:
                arch_arr[pz - z0, px - x0] = p3.BLOCK_RGB.get(blk, (180, 180, 180))

    for m in models:
        col_top = {}
        for p in m["blocks"]:
            xz = (p["x"], p["z"])
            if xz not in col_top or p["y"] > col_top[xz][0]:
                col_top[xz] = (p["y"], p3.strip_props(p["block"]))
        for (px, pz), (_, blk) in col_top.items():
            if x0 <= px <= x1 and z0 <= pz <= z1:
                arch_arr[pz - z0, px - x0] = p3.BLOCK_RGB.get(blk, (235, 235, 235))

    walk_arr = arch_arr.copy()
    for wx, wz in walkable_cells:
        if x0 <= wx <= x1 and z0 <= wz <= z1:
            walk_arr[wz - z0, wx - x0] = (46, 214, 118)

    sc = 7
    arch_img = Image.fromarray(arch_arr, mode="RGB").resize((mw * sc, mh * sc), Image.Resampling.NEAREST)
    walk_img = Image.fromarray(walk_arr, mode="RGB").resize((mw * sc, mh * sc), Image.Resampling.NEAREST)

    canvas = Image.new("RGB", (1380, 880), (16, 20, 28))
    canvas.paste(arch_img, (24, 52))
    canvas.paste(walk_img, (24, 455))
    draw = ImageDraw.Draw(canvas)
    draw.text((24, 18), "VILLA COSTERA FASE 3 v2 — Gran Plaza Mayor Abierta en U (57x29 | Cero obstrucciones | Dry-Run)", fill=(130, 238, 220))
    draw.text((24, 34), f"Zona libre transitable verificada por BFS: {len(walkable_cells)} bloques planos + interiores abiertos", fill=(115, 235, 145))
    draw.text((24, 430), "MAPA DE TRANSITABILIDAD BFS (Verde = 100% recorrible a pie sin obstaculos)", fill=(115, 235, 145))

    cards = [
        (models[4], 520, 52),   # Iglesia (lado Oeste mirando Este)
        (models[3], 695, 52),   # Ayuntamiento (lado Norte mirando Sur)
        (models[2], 935, 52),   # Lonja (lado Este mirando Oeste)
        (models[1], 520, 380),  # Fuente ligera
        (models[0], 710, 380),  # Arco-Mirador
    ]
    for m, px, py in cards:
        if m["key"] == "lonja":
            # Renderizar la Lonja mirando desde el Oeste (-X, fachada porticada hacia la Plaza)
            mirrored = [{**p, "x": -p["x"]} for p in m["blocks"]]
            im = p3.render_ortho_strip(mirrored, view="side", scale=m["scale"])
        else:
            im = p3.render_ortho_strip(m["blocks"], view=m["view"], scale=m["scale"])
        canvas.paste(im, (px, py + 20))
        draw.rectangle([(px - 2, py + 18), (px + im.width + 2, py + 20 + im.height + 2)], outline=(70, 90, 118))
        draw.text((px, py), m["title"], fill=(248, 214, 118))

    canvas.save(PREVIEW_V2_PATH, format="PNG")
    return PREVIEW_V2_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description="Rediseño Gran Plaza Mayor Abierta en U (Fase 3 v2).")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Valida BFS y genera preview (CERO llamadas a MC).")
    group.add_argument("--live", action="store_true", help="Limpia Fase 3 anterior y construye Plaza v2 en directo.")
    parser.add_argument("--wave-delay", type=float, default=0.8, help="Pausa en segundos entre oleadas en --live.")
    args = parser.parse_args()

    plan = p2.load_plan()
    print("=== Proyecto Villa Costera — Fase 3 v2: Gran Plaza Mayor Abierta en U ===")
    wave0 = build_wave_0_cleanup()
    wave1 = build_wave_1_grand_plaza(plan)
    wave2 = build_wave_2_stairs_and_promenade(plan)
    models = build_vox_models()

    walkable = verify_walkability_and_bounds(wave0, wave1, wave2, models)
    preview = generate_v2_preview_png(plan, wave1, wave2, models, walkable)
    print(f"[Offline OK] Preview v2 generado: {preview}")
    print(f"[Offline OK] Blueprints actualizados en: {geometry.BLUEPRINTS_DIR}")

    if not args.live:
        print("[Dry-Run OK] CERO peticiones enviadas a Minecraft.")
        return

    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2000"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    delay = float(args.wave_delay)
    total_sent = 0
    total_sent += p2.send_wave_live("Oleada 0: Limpieza integral Fase 3 previa", wave0, batch_size=12000, delay=delay * 0.7)
    total_sent += p2.send_wave_live("Oleada 1: Gran Explanada 57x29 y Bastion", wave1, batch_size=12000, delay=delay)
    total_sent += p2.send_wave_live("Oleada 2: Escalinata, Mirador y Rampas", wave2, batch_size=10000, delay=delay)

    for m in models:
        for idx, sl in enumerate(m["slices"], 1):
            total_sent += p2.send_wave_live(f"{m['title']} (tramo {idx}/{len(m['slices'])})", sl, delay=delay * 0.75)

    mc_bridge.request_json(
        "/mcp/sign",
        {
            "x": 177,
            "y": 77,
            "z": -105,
            "facing": "south",
            "lines": ["GRAN PLAZA MAYOR", "VILLA COSTERA", "Iglesia, Lonja", "y Ayuntamiento"],
        },
    )
    print(f"=== FASE 3 v2 COMPLETADA EN VIVO: {total_sent} bloques procesados ===")


if __name__ == "__main__":
    main()
