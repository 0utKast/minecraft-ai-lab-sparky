#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Ampliación de Flota Marítima (5 Nuevos Barcos).

Voxeliza los 5 nuevos buques y embarcaciones generados en Blender 5.3:
  - Chalupa de remos
  - Falucho pesquero pequeño "Brisa"
  - Balandro velero ligero "Espuma"
  - Bonitero cantábrico mediano "Virgen del Mar"
  - Gran buque mercante costero "El Cantábrico"

Valida cero colisiones contra costa, fondo marino, muelles, los 2 barcos previos
y entre sí; guarda sus 5 planos JSON en blueprints/; genera phase2_fleet_preview.png;
y en modo --live los construye en vivo por oleadas sin mover la cámara del jugador.
"""

from __future__ import annotations

import argparse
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

import build_phase2_harbor as base  # noqa: E402
import geometry  # noqa: E402
import mc_bridge  # noqa: E402

FLEET_PREVIEW_PATH = VILLA_DIR / "phase2_fleet_preview.png"

EXTRA_VALID = {
    "minecraft:green_concrete",
    "minecraft:light_blue_concrete",
    "minecraft:cyan_concrete",
}
VALID_BLOCKS = base.VALID_MC_BLOCKS | EXTRA_VALID

BLOCK_RGB = {
    **base.BLOCK_RGB,
    "minecraft:green_concrete": (73, 98, 42),
    "minecraft:light_blue_concrete": (56, 148, 208),
    "minecraft:cyan_concrete": (24, 126, 144),
}
base.BLOCK_RGB.update(BLOCK_RGB)


def height_at_extended(plan: dict[str, Any], x: int, z: int) -> int:
    ox, oz, size = int(plan["origin_x"]), int(plan["origin_z"]), int(plan["size"])
    ix, iz = x - ox, z - oz
    if 0 <= ix < size and 0 <= iz < size:
        return int(plan["heights"][iz][ix])
    # Hacia el sur en mar abierto (Z > -35), fondo marino uniforme a Y = 56
    return 56


def build_new_fleet() -> list[dict[str, Any]]:
    specs = [
        {
            "key": "chalupa",
            "blueprint": "villa_chalupa",
            "title": "Chalupa de Remos (4b)",
            "obj": "chalupa_remos.obj",
            "target_height": 4,
            "anchor": (192, 61, -66),
            "slices": 1,
            "view": "front",
            "scale": 10,
        },
        {
            "key": "falucho",
            "blueprint": "villa_falucho",
            "title": "Falucho Brisa (9b)",
            "obj": "falucho_costero.obj",
            "target_height": 9,
            "anchor": (195, 61, -75),
            "slices": 2,
            "view": "side",
            "scale": 9,
        },
        {
            "key": "balandro",
            "blueprint": "villa_balandro",
            "title": "Balandro Espuma (14b)",
            "obj": "velero_balandro.obj",
            "target_height": 14,
            "anchor": (153, 60, -42),
            "slices": 3,
            "view": "front",
            "scale": 8,
        },
        {
            "key": "bonitero",
            "blueprint": "villa_bonitero",
            "title": "Bonitero Virgen del Mar (14b)",
            "obj": "pesquero_bonitero.obj",
            "target_height": 14,
            "anchor": (208, 60, -41),
            "slices": 3,
            "view": "front",
            "scale": 8,
        },
        {
            "key": "mercante",
            "blueprint": "villa_mercante",
            "title": "Gran Mercante El Cantabrico (25b)",
            "obj": "mercante_grande.obj",
            "target_height": 25,
            "anchor": (180, 58, -30),
            "slices": 5,
            "view": "front",
            "scale": 5,
        },
    ]

    fleet: list[dict[str, Any]] = []
    for sp in specs:
        ax, ay, az = sp["anchor"]
        blocks = geometry.voxelize_obj(
            base.MODELS_DIR / sp["obj"],
            target_height=sp["target_height"],
            anchor_x=ax,
            anchor_y=ay,
            anchor_z=az,
            hollow=False,
            use_mtl_colors=True,
            center_xz=True,
        )
        base.save_model_blueprint(sp["blueprint"], blocks)
        sp["blocks"] = blocks
        sp["wave_slices"] = base.split_y_slices(blocks, sp["slices"])
        fleet.append(sp)
    return fleet


def validate_and_check_collisions(
    plan: dict[str, Any],
    wave1: list[dict[str, Any]],
    wave2: list[dict[str, Any]],
    existing_models: dict[str, dict[str, Any]],
    fleet: list[dict[str, Any]],
) -> None:
    occupied: dict[tuple[int, int, int], str] = {}
    for p in wave1 + wave2:
        if p["block"] != "minecraft:air":
            occupied[(p["x"], p["y"], p["z"])] = "muelle/infra"
    for mkey in ("pesquero", "bergantin", "faro", "grua", "baliza"):
        for p in existing_models[mkey]["blocks"]:
            occupied[(p["x"], p["y"], p["z"])] = f"existente:{mkey}"

    sea_level = int(plan["sea_level"])
    for sp in fleet:
        blocks = sp["blocks"]
        counts = Counter(p["block"] for p in blocks)
        invalid = [b for b in counts if b not in VALID_BLOCKS]
        if invalid:
            raise ValueError(f"[{sp['key']}] Bloques inválidos para MC 26.3: {invalid}")

        xs = [p["x"] for p in blocks]
        ys = [p["y"] for p in blocks]
        zs = [p["z"] for p in blocks]
        top = ", ".join(f"{b.split(':')[1]}:{c}" for b, c in counts.most_common(5))
        print(
            f"  [{sp['key']:10s}] {len(blocks):5d} bloques | "
            f"X={min(xs)}..{max(xs)} Y={min(ys)}..{max(ys)} Z={min(zs)}..{max(zs)} | {top}"
        )

        hits_occ: list[str] = []
        hits_land = 0
        for p in blocks:
            coord = (p["x"], p["y"], p["z"])
            if coord in occupied:
                hits_occ.append(occupied[coord])
            bed_h = height_at_extended(plan, p["x"], p["z"])
            if bed_h >= min(p["y"], sea_level):
                hits_land += 1

        if hits_occ or hits_land > 0:
            raise RuntimeError(
                f"Colisión en {sp['key']}: tierra/fondo={hits_land}, ocupado={Counter(hits_occ)}"
            )

        for p in blocks:
            occupied[(p["x"], p["y"], p["z"])] = f"nuevo:{sp['key']}"

    print("  [Check Flota Completa] Cero colisiones entre los 7 barcos, muelles, fondo y costa.")


def generate_fleet_preview_png(
    plan: dict[str, Any],
    wave1: list[dict[str, Any]],
    wave2: list[dict[str, Any]],
    existing_models: dict[str, dict[str, Any]],
    fleet: list[dict[str, Any]],
) -> Path:
    x0, x1 = 140, 220
    z0, z1 = -92, -16
    mw, mh = x1 - x0 + 1, z1 - z0 + 1
    sea = int(plan["sea_level"])
    top_arr = np.zeros((mh, mw, 3), dtype=np.uint8)
    for z in range(z0, z1 + 1):
        for x in range(x0, x1 + 1):
            h = height_at_extended(plan, x, z)
            if h < sea:
                top_arr[z - z0, x - x0] = (30, 92, 180)
            elif h == sea:
                top_arr[z - z0, x - x0] = (218, 198, 134)
            else:
                k = min(1.0, (h - sea) / 14.0)
                top_arr[z - z0, x - x0] = (int(66 + k * 90), int(134 + k * 40), int(62 + k * 42))

    for p in wave1 + wave2:
        if p["block"] != "minecraft:air" and p["y"] >= 64 and x0 <= p["x"] <= x1 and z0 <= p["z"] <= z1:
            top_arr[p["z"] - z0, p["x"] - x0] = BLOCK_RGB.get(p["block"], (180, 180, 180))

    all_layers = [existing_models[k]["blocks"] for k in ("baliza", "faro", "grua", "pesquero", "bergantin")] + [
        sp["blocks"] for sp in fleet
    ]
    for layer in all_layers:
        col_top: dict[tuple[int, int], tuple[int, str]] = {}
        for p in layer:
            xz = (p["x"], p["z"])
            if xz not in col_top or p["y"] > col_top[xz][0]:
                col_top[xz] = (p["y"], p["block"])
        for (px, pz), (_, blk) in col_top.items():
            if x0 <= px <= x1 and z0 <= pz <= z1:
                top_arr[pz - z0, px - x0] = BLOCK_RGB.get(blk, (235, 235, 235))

    map_scale = 7
    map_img = Image.fromarray(top_arr, mode="RGB").resize((mw * map_scale, mh * map_scale), Image.Resampling.NEAREST)

    canvas = Image.new("RGB", (1360, 860), (16, 20, 28))
    canvas.paste(map_img, (24, 52))
    draw = ImageDraw.Draw(canvas)
    draw.text((24, 18), "VILLA COSTERA — Ampliacion de Flota (7 Embarcaciones de 4 Escalas | Dry-Run Offline)", fill=(130, 238, 220))
    draw.text((24, 52 + map_img.height + 10), "Bahia completa X=140..220, Z=-92..-16 | Cero colisiones", fill=(195, 205, 215))

    coords = [
        (615, 52),   # chalupa
        (785, 52),   # falucho
        (980, 52),   # balandro
        (615, 235),  # bonitero
        (615, 455),  # mercante
    ]
    for sp, (px, py) in zip(fleet, coords):
        im = base.render_ortho_model(sp["blocks"], view=sp["view"], scale=sp["scale"], waterline_y=62)
        canvas.paste(im, (px, py + 20))
        draw.rectangle([(px - 2, py + 18), (px + im.width + 2, py + 20 + im.height + 2)], outline=(70, 90, 118))
        draw.text((px, py), f"{sp['title']} | Y=62", fill=(248, 214, 118))

    canvas.save(FLEET_PREVIEW_PATH, format="PNG")
    return FLEET_PREVIEW_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description="Ampliación de flota marítima (5 nuevos barcos) en Villa Costera.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Valida colisiones, guarda blueprints y genera preview.")
    group.add_argument("--live", action="store_true", help="Construye los 5 barcos en vivo por oleadas.")
    parser.add_argument("--wave-delay", type=float, default=0.8, help="Pausa en segundos entre oleadas en --live.")
    args = parser.parse_args()

    plan = base.load_plan()
    print("=== Proyecto Villa Costera — Ampliación de Flota (5 Nuevos Barcos) ===")
    wave1 = base.build_wave_1_quay_and_harbormaster(plan)
    wave2 = base.build_wave_2_piers_stairs_and_plinths(plan)
    existing_models = base.build_vox_models()
    fleet = build_new_fleet()

    validate_and_check_collisions(plan, wave1, wave2, existing_models, fleet)
    preview = generate_fleet_preview_png(plan, wave1, wave2, existing_models, fleet)
    print(f"[Offline OK] Preview de flota generado: {preview}")
    print(f"[Offline OK] 5 blueprints guardados en: {geometry.BLUEPRINTS_DIR}")

    if not args.live:
        print("[Dry-Run OK] CERO peticiones enviadas a Minecraft.")
        return

    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2000"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    delay = float(args.wave_delay)
    total_sent = 0
    for sp in fleet:
        for idx, sl in enumerate(sp["wave_slices"], 1):
            total_sent += base.send_wave_live(f"{sp['title']} (tramo {idx}/{len(sp['wave_slices'])})", sl, delay=delay)
    print(f"=== FLOTA AMPLIADA EN VIVO: {total_sent} bloques inyectados (5 barcos nuevos) ===")


if __name__ == "__main__":
    main()
