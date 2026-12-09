#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Fase 3: Plaza Mayor, Iglesia Costera y Ayuntamiento.

Lee villa_costera/terrain_plan.json, aplana/cimenta la explanada de la Plaza Mayor (Y=75),
construye la gran escalinata monumental hasta el Paseo Marítimo (Y=64 en Z=-91 sin tocar
la Fase 2), añade mirador, jardineras y accesos laterales a Barrios (Fase 4), voxeliza los
4 monumentos de Blender 5.3 (Arco-Mirador, Fuente Rosa de los Vientos, Ayuntamiento e
Iglesia de Santa María del Mar), guarda los 4 planos en blueprints/ y genera
villa_costera/phase3_preview.png en modo --dry-run (CERO llamadas a Minecraft).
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
import geometry  # noqa: E402
import mc_bridge  # noqa: E402

PREVIEW_PATH = VILLA_DIR / "phase3_preview.png"

VALID_HEADS = p2.VALID_MC_BLOCKS | {
    "minecraft:terracotta",
    "minecraft:water",
    "minecraft:grass_block",
    "minecraft:oak_leaves",
    "minecraft:spruce_stairs",
}

BLOCK_RGB = {
    **p2.BLOCK_RGB,
    "minecraft:terracotta": (152, 92, 67),
    "minecraft:smooth_sandstone": (220, 202, 158),
    "minecraft:water": (44, 118, 224),
    "minecraft:grass_block": (98, 154, 68),
    "minecraft:oak_leaves": (66, 118, 46),
    "minecraft:spruce_stairs": (116, 84, 48),
}


def strip_props(spec: str) -> str:
    return spec.split("[", 1)[0]


def put(grid: dict[tuple[int, int, int], str], x: int, y: int, z: int, block: str) -> None:
    grid[(int(x), int(y), int(z))] = block


def build_wave_1_plaza_terrace(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Oleada 1: Limpieza de postes de Fase 1, explanada Y=75, pavimento radial y muro de contención norte."""
    grid: dict[tuple[int, int, int], str] = {}

    # 1. Retirar postes de sondeo de Fase 1 en PLAZA_MAYOR (180,-112), IGLESIA (172,-116), AYUNTAMIENTO (188,-116)
    for sx, sz in ((180, -112), (172, -116), (188, -116)):
        h = p2.height_at(plan, sx, sz)
        for dy in range(1, 7):
            put(grid, sx, h + dy, sz, "minecraft:air")
            for ox, oz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                put(grid, sx + ox, h + dy, sz + oz, "minecraft:air")

    # 2. Explanada de la Plaza Mayor y solares (x = 163..199, z = -125..-105, Y = 75)
    for x in range(163, 200):
        for z in range(-125, -104):
            # Esquinas ligeramente biseladas en el frente sur
            if z == -105 and (x < 164 or x > 198):
                continue
            cur_h = p2.height_at(plan, x, z)
            low_y = min(cur_h, 68)
            for y in range(low_y, 75):
                is_edge = x in (163, 199) or z == -105
                put(grid, x, y, z, "minecraft:stone_bricks" if is_edge else "minecraft:cobblestone")

            # Pavimento mosaico mediterráneo en Y = 75
            dx = x - 181
            dz = z - (-109)
            dist = math.hypot(dx, dz)
            if abs(dx) <= 2 and z >= -118:
                tile = "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:stone_bricks"
            elif 3.5 <= dist <= 4.7:
                tile = "minecraft:deepslate_bricks"
            elif 4.7 < dist <= 6.2 and (abs(dx) <= 1 or abs(dz) <= 1 or abs(abs(dx) - abs(dz)) <= 1):
                tile = "minecraft:quartz_block"
            elif z == -105 or x in (164, 198):
                tile = "minecraft:polished_andesite"
            elif (x + z) % 3 == 0:
                tile = "minecraft:smooth_sandstone"
            elif (x - z) % 4 == 0:
                tile = "minecraft:andesite"
            else:
                tile = "minecraft:stone_bricks"
            put(grid, x, 75, z, tile)

            # Despejar montículos naturales de la ladera norte sobre Y = 75
            clear_top = max(78, cur_h + 4)
            for y in range(76, clear_top + 1):
                put(grid, x, y, z, "minecraft:air")

    # 3. Muro de contención norte escalonado (z = -126, x = 163..199) sujetando la ladera pine ridge
    for x in range(163, 200):
        top_h = max(76, min(83, p2.height_at(plan, x, -126)))
        for y in range(74, top_h + 1):
            put(grid, x, y, -126, "minecraft:deepslate_bricks" if y == top_h else "minecraft:stone_bricks")
        if x % 6 == 1:
            put(grid, x, top_h + 1, -126, "minecraft:lantern")

    return p2.grid_to_list(grid)


def build_wave_2_grand_stair_and_lookout(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Oleada 2: Gran escalinata Plaza->Puerto (Z=-105..-91), mirador, jardineras y enlaces a Barrios."""
    grid: dict[tuple[int, int, int], str] = {}

    # 1. Gran Escalinata Monumental (x = 177..185, z = -105..-91) -> conecta a Y=64 en Z=-90 (Fase 2 intacta)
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
                if not (-101 <= z <= -99):  # En -101..-99 apoyan los pilares del Arco-Mirador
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

    # 2. Balaustrada-Mirador, jardineras y farolas en el borde sur de la Plaza (z = -105)
    for x in range(165, 198):
        if 177 <= x <= 185:
            continue
        if x in (167, 171, 175, 187, 191, 195):
            put(grid, x, 76, -105, "minecraft:deepslate_brick_wall")
            put(grid, x, 77, -105, "minecraft:spruce_fence")
            put(grid, x, 78, -105, "minecraft:lantern")
        else:
            put(grid, x, 76, -105, "minecraft:stone_brick_wall")
        # Bancos mirador y jardineras detrás de la barandilla (z = -106)
        if x in (168, 169, 189, 190):
            put(grid, x, 76, -106, "minecraft:spruce_stairs[facing=south,half=bottom]")
        elif x in (166, 174, 188, 196):
            put(grid, x, 75, -106, "minecraft:grass_block")
            put(grid, x, 76, -106, "minecraft:oak_leaves")

    # 3. Accesos laterales empedrados hacia BARRIO_OESTE (160,69,-102) y BARRIO_ESTE (202,69,-102)
    # Rampa oeste: desde (164, 75, -110) bajando hacia (159, 69, -103)
    west_steps = [(164, -110, 75), (163, -109, 74), (162, -108, 73), (161, -107, 72), (161, -106, 71), (160, -105, 70), (160, -104, 69)]
    east_steps = [(198, -110, 75), (199, -109, 74), (200, -108, 73), (201, -107, 72), (201, -106, 71), (202, -105, 70), (202, -104, 69)]
    for path in (west_steps, east_steps):
        for idx, (cx, cz, ty) in enumerate(path):
            for ox in (-1, 0, 1):
                px = cx + ox
                bed = min(p2.height_at(plan, px, cz), ty - 2)
                for y in range(bed, ty):
                    put(grid, px, y, cz, "minecraft:cobblestone")
                put(grid, px, ty, cz, "minecraft:polished_andesite" if ox == 0 else "minecraft:stone_bricks")
                for cy in range(ty + 1, ty + 5):
                    put(grid, px, cy, cz, "minecraft:air")
            if idx in (2, 5):
                put(grid, cx + 1, ty + 1, cz, "minecraft:stone_brick_wall")
                put(grid, cx + 1, ty + 2, cz, "minecraft:lantern")

    return p2.grid_to_list(grid)


def build_vox_models() -> list[dict[str, Any]]:
    """Voxeliza los 4 monumentos Blender Fase 3 con escala 1:1 exacta y guarda blueprints."""
    # 1. Arco-Mirador "Puerta del Puerto" en (181, 72, -100) sobre el descansillo Y=71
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

    # 2. Fuente "Rosa de los Vientos" en (181, 76, -109) + lámina de agua interior en el pilón (Y=76)
    fuente_raw = geometry.voxelize_obj(
        p2.MODELS_DIR / "fuente_plaza.obj",
        target_height=8,
        anchor_x=181,
        anchor_y=76,
        anchor_z=-109,
        hollow=False,
        use_mtl_colors=True,
        center_xz=True,
    )
    fuente_grid = {(p["x"], p["y"], p["z"]): p["block"] for p in fuente_raw}
    for dx in (-2, -1, 0, 1, 2):
        for dz in (-2, -1, 0, 1, 2):
            if math.hypot(dx, dz) <= 2.35 and (181 + dx, 76, -109 + dz) not in fuente_grid:
                fuente_grid[(181 + dx, 76, -109 + dz)] = "minecraft:water"
    fuente = p2.grid_to_list(fuente_grid)
    p2.save_model_blueprint("villa_fuente", fuente)

    # 3. Ayuntamiento Costero en (191, 76, -118)
    ayto = geometry.voxelize_obj(
        p2.MODELS_DIR / "ayuntamiento_costero.obj",
        target_height=22,
        anchor_x=191,
        anchor_y=76,
        anchor_z=-118,
        hollow=False,
        use_mtl_colors=True,
        center_xz=True,
    )
    p2.save_model_blueprint("villa_ayuntamiento", ayto)

    # 4. Iglesia Costera "Santa María del Mar" en (171, 76, -117)
    iglesia = geometry.voxelize_obj(
        p2.MODELS_DIR / "iglesia_costera.obj",
        target_height=31,
        anchor_x=171,
        anchor_y=76,
        anchor_z=-117,
        hollow=False,
        use_mtl_colors=True,
        center_xz=True,
    )
    p2.save_model_blueprint("villa_iglesia", iglesia)

    return [
        {"key": "arco", "title": "Arco-Mirador Puerta del Puerto (11b)", "blocks": arco, "slices": p2.split_y_slices(arco, 2), "view": "front", "scale": 8},
        {"key": "fuente", "title": "Fuente Rosa de los Vientos (8b)", "blocks": fuente, "slices": p2.split_y_slices(fuente, 2), "view": "front", "scale": 9},
        {"key": "ayuntamiento", "title": "Ayuntamiento Costero (22b)", "blocks": ayto, "slices": p2.split_y_slices(ayto, 5), "view": "front", "scale": 7},
        {"key": "iglesia", "title": "Iglesia Santa Maria del Mar (31b)", "blocks": iglesia, "slices": p2.split_y_slices(iglesia, 6), "view": "front", "scale": 6},
    ]


def validate_phase3(wave1: list[dict[str, Any]], wave2: list[dict[str, Any]], models: list[dict[str, Any]]) -> None:
    all_sets: list[tuple[str, list[dict[str, Any]]]] = [
        ("Wave1_Plaza", wave1),
        ("Wave2_Stair", wave2),
    ] + [(f"Model_{m['key']}", m["blocks"]) for m in models]

    for label, blk_list in all_sets:
        counts = Counter(strip_props(p["block"]) for p in blk_list)
        invalid = [b for b in counts if b not in VALID_HEADS]
        if invalid:
            raise ValueError(f"[{label}] Bloques inválidos para MC 26.3: {invalid}")
        xs = [p["x"] for p in blk_list]
        ys = [p["y"] for p in blk_list]
        zs = [p["z"] for p in blk_list]
        top = ", ".join(f"{b.split(':')[1]}:{c}" for b, c in counts.most_common(5))
        print(
            f"  [{label:18s}] {len(blk_list):5d} bloques | "
            f"X={min(xs)}..{max(xs)} Y={min(ys)}..{max(ys)} Z={min(zs)}..{max(zs)} | {top}"
        )
        # Verificar que Fase 3 nunca invade la Fase 2 del Paseo Marítimo (z >= -90)
        if max(zs) >= -90:
            raise RuntimeError(f"[{label}] Invade la Fase 2 (max_z={max(zs)} >= -90)")

    # Verificar separación entre monumentos entre sí (permitiendo que Arco pise los antepechos laterales de la escalera)
    occ: dict[tuple[int, int, int], str] = {}
    for m in models:
        k = m["key"]
        hits: list[str] = []
        for p in m["blocks"]:
            c = (p["x"], p["y"], p["z"])
            if c in occ:
                hits.append(occ[c])
            occ[c] = k
        if hits:
            raise RuntimeError(f"Solapamiento entre monumentos en {k}: {Counter(hits)}")

    # Verificar que ningún pilar del Arco obstruye el paso central de la escalinata (x=179..183, Y=72..75)
    arco_blocks = next(m["blocks"] for m in models if m["key"] == "arco")
    blocked = [p for p in arco_blocks if 179 <= p["x"] <= 183 and 72 <= p["y"] <= 74]
    if blocked:
        raise RuntimeError(f"El Arco obstruye el paso de la escalinata en {len(blocked)} bloques: {blocked[:5]}")
    print("  [Check Fase 3] Cero solapamientos entre monumentos, paso libre bajo el Arco y Fase 2 intacta (Z <= -91).")


def render_ortho_strip(placements: list[dict[str, Any]], view: str = "front", scale: int = 7) -> Image.Image:
    if view == "front":
        hs = [p["x"] for p in placements]
        vs = [p["y"] for p in placements]
        hmin, hmax, vmin, vmax = min(hs), max(hs), min(vs), max(vs)
        best: dict[tuple[int, int], tuple[int, str]] = {}
        for p in placements:
            key = (p["x"] - hmin, vmax - p["y"])
            if key not in best or p["z"] > best[key][0]:
                best[key] = (p["z"], strip_props(p["block"]))
    else:
        hs = [p["z"] for p in placements]
        vs = [p["y"] for p in placements]
        hmin, hmax, vmin, vmax = min(hs), max(hs), min(vs), max(vs)
        best = {}
        for p in placements:
            key = (p["z"] - hmin, vmax - p["y"])
            if key not in best or p["x"] > best[key][0]:
                best[key] = (p["x"], strip_props(p["block"]))

    w, h = hmax - hmin + 1, vmax - vmin + 1
    dmin = min(d for d, _ in best.values())
    dmax = max(d for d, _ in best.values())
    dspan = max(1, dmax - dmin)
    arr = np.full((h, w, 3), 24, dtype=np.uint8)
    arr[:, :] = (24, 30, 42)
    for (px, py), (depth, blk) in best.items():
        rgb = BLOCK_RGB.get(blk, (190, 190, 190))
        shade = 0.72 + 0.28 * ((depth - dmin) / dspan)
        arr[py, px] = tuple(max(0, min(255, int(c * shade))) for c in rgb)
    return Image.fromarray(arr, mode="RGB").resize((w * scale, h * scale), Image.Resampling.NEAREST)


def generate_preview_png(plan: dict[str, Any], wave1: list[dict[str, Any]], wave2: list[dict[str, Any]], models: list[dict[str, Any]]) -> Path:
    """Genera villa_costera/phase3_preview.png con planta cenital Plaza+Escalinata+Puerto y perfiles."""
    x0, x1 = 156, 206
    z0, z1 = -128, -82
    mw, mh = x1 - x0 + 1, z1 - z0 + 1
    sea = int(plan["sea_level"])
    top_arr = np.zeros((mh, mw, 3), dtype=np.uint8)

    for z in range(z0, z1 + 1):
        for x in range(x0, x1 + 1):
            h = p2.height_at(plan, x, z)
            if h < sea:
                top_arr[z - z0, x - x0] = (32, 96, 184)
            elif h == sea:
                top_arr[z - z0, x - x0] = (218, 198, 134)
            else:
                k = min(1.0, (h - sea) / 18.0)
                top_arr[z - z0, x - x0] = (int(66 + k * 90), int(134 + k * 40), int(62 + k * 42))

    # Mostrar enlace real del Paseo Marítimo de Fase 2 (para verificar continuidad visual en el preview)
    p2_w1 = p2.build_wave_1_quay_and_harbormaster(plan)
    for layer in (p2_w1, wave1, wave2):
        col_top: dict[tuple[int, int], tuple[int, str]] = {}
        for p in layer:
            if p["block"] == "minecraft:air":
                continue
            xz = (p["x"], p["z"])
            if xz not in col_top or p["y"] > col_top[xz][0]:
                col_top[xz] = (p["y"], strip_props(p["block"]))
        for (px, pz), (_, blk) in col_top.items():
            if x0 <= px <= x1 and z0 <= pz <= z1:
                top_arr[pz - z0, px - x0] = BLOCK_RGB.get(blk, (180, 180, 180))

    for m in models:
        col_top = {}
        for p in m["blocks"]:
            xz = (p["x"], p["z"])
            if xz not in col_top or p["y"] > col_top[xz][0]:
                col_top[xz] = (p["y"], strip_props(p["block"]))
        for (px, pz), (_, blk) in col_top.items():
            if x0 <= px <= x1 and z0 <= pz <= z1:
                top_arr[pz - z0, px - x0] = BLOCK_RGB.get(blk, (235, 235, 235))

    map_scale = 10
    map_img = Image.fromarray(top_arr, mode="RGB").resize((mw * map_scale, mh * map_scale), Image.Resampling.NEAREST)

    canvas = Image.new("RGB", (1340, 860), (16, 20, 28))
    canvas.paste(map_img, (24, 52))
    draw = ImageDraw.Draw(canvas)
    draw.text((24, 18), "VILLA COSTERA FASE 3 — Plaza Mayor, Iglesia, Ayuntamiento, Fuente y Gran Escalinata (Dry-Run)", fill=(130, 238, 220))
    draw.text((24, 52 + map_img.height + 10), "Planta X=156..206, Z=-128..-82 | Enlace exacto con Paseo Maritimo Z=-90 (Fase 2)", fill=(195, 205, 215))

    # Perfiles ortográficos de los 4 monumentos
    cards = [
        (models[3], 575, 52, "front"),   # Iglesia frente
        (models[3], 740, 52, "side"),    # Iglesia perfil
        (models[2], 930, 52, "front"),   # Ayuntamiento frente
        (models[1], 575, 450, "front"),  # Fuente
        (models[0], 760, 450, "front"),  # Arco-Mirador
    ]
    for m, px, py, vw in cards:
        im = render_ortho_strip(m["blocks"], view=vw, scale=m["scale"])
        canvas.paste(im, (px, py + 20))
        draw.rectangle([(px - 2, py + 18), (px + im.width + 2, py + 20 + im.height + 2)], outline=(70, 90, 118))
        tag = f"{m['title']} ({'Perfil' if vw == 'side' else 'Frente'})"
        draw.text((px, py), tag, fill=(248, 214, 118))

    canvas.save(PREVIEW_PATH, format="PNG")
    return PREVIEW_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description="Constructor Fase 3 de Villa Costera (Plaza Mayor, Iglesia y Ayuntamiento).")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Valida, guarda blueprints y genera phase3_preview.png (sin tocar MC).")
    group.add_argument("--live", action="store_true", help="Construye la Fase 3 en directo en Minecraft 26.3 por oleadas.")
    parser.add_argument("--wave-delay", type=float, default=0.9, help="Pausa en segundos entre oleadas en modo --live.")
    args = parser.parse_args()

    plan = p2.load_plan()
    print("=== Proyecto Villa Costera — Fase 3: Plaza Mayor, Iglesia y Ayuntamiento ===")
    wave1 = build_wave_1_plaza_terrace(plan)
    wave2 = build_wave_2_grand_stair_and_lookout(plan)
    models = build_vox_models()

    validate_phase3(wave1, wave2, models)
    preview = generate_preview_png(plan, wave1, wave2, models)
    print(f"[Offline OK] Preview generado: {preview}")
    print(f"[Offline OK] 4 blueprints guardados en: {geometry.BLUEPRINTS_DIR}")

    if not args.live:
        print("[Dry-Run OK] CERO peticiones enviadas a Minecraft. Listo para grabar cuando quieras.")
        return

    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2000"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    delay = float(args.wave_delay)
    total_sent = 0
    total_sent += p2.send_wave_live("Oleada 1: Explanada Plaza Mayor y Muro Norte", wave1, delay=delay)
    total_sent += p2.send_wave_live("Oleada 2: Gran Escalinata, Mirador y Accesos", wave2, delay=delay)

    for m in models:
        for idx, sl in enumerate(m["slices"], 1):
            total_sent += p2.send_wave_live(f"{m['title']} (tramo {idx}/{len(m['slices'])})", sl, delay=delay * 0.8)

    mc_bridge.request_json(
        "/mcp/sign",
        {
            "x": 181,
            "y": 76,
            "z": -105,
            "facing": "north",
            "lines": ["PLAZA MAYOR", "VILLA COSTERA", "Iglesia y", "Ayuntamiento"],
        },
    )
    print(f"=== FASE 3 COMPLETADA EN VIVO: {total_sent} bloques inyectados ===")


if __name__ == "__main__":
    main()
