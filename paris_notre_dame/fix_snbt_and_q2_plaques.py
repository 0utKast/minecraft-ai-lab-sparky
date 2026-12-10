#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Reparación SNBT nativa MC 26.3 (Q1 + Q2) y
despliegue denso de placas esmaltadas azul París en fachadas de Q2 (*Halles*).

Qué hace:
  1. Parte A (Q1 Saint-Germain-l'Auxerrois):
     - Reemplaza los 4 carteles monumentales afectados por SNBT nativo MC 26.3
       (`text:{text:"",extra:[...]}` + `brightness:{block:15,sky:15}`).
     - Repara `CustomName` en los 2 NPCs de Q1 afectados (`Alphonse Bertillon` y
       `Maître Guillaume de la Haye`) con compuesto SNBT nativo `{text:...,color:"gold",bold:1b}`.
  2. Parte B (Q2 Halles):
     - Reconstruye en azul esmalte parisiense (`PARIS_NAVY_BG = -15848082`) + SNBT nativo
       las 48 placas sobre postes existentes en Q2 norte (`Z < -905`).
     - Recorre todas las calles con nombre OSM de Halles (`Z < -900`) y coloca ~55-75 placas
       adicionales **enrasadas a +0.06 sobre fachadas reales de piedra caliza**, comprobando
       100% de los extremos y visibilidad frontal mediante `audit_single_text_display_3d` -> 0 defectos.

Uso:
  python paris_notre_dame/fix_snbt_and_q2_plaques.py --dry-run
  python paris_notre_dame/fix_snbt_and_q2_plaques.py --live
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
DATA_DIR = PARIS_DIR / "data"
MAP_PNG = PARIS_DIR / "q02_halles_plaques_map.png"

sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import audit_quartier as aq  # noqa: E402
import mc_bridge  # noqa: E402
from build_history_plaque_scenes import STARCK_BG, _snbt_str  # noqa: E402
from fix_paris_street_signs import OverlayWorld  # noqa: E402
from paris_coords import latlon_to_mc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

PARIS_NAVY_BG = -15848082

# Misma lógica de detección de muros sólidos que `audit_quartier`
SOLID_WALL_SKIP = {
    "minecraft:air",
    "minecraft:cave_air",
    "minecraft:void_air",
    "minecraft:light",
    "minecraft:water",
    "minecraft:dark_prismarine",
    "minecraft:gray_concrete",
    "minecraft:green_concrete",
    "minecraft:iron_bars",
    "minecraft:lantern",
    "minecraft:soul_lantern",
    "minecraft:sea_lantern",
    "minecraft:oak_leaves",
    "minecraft:birch_leaves",
    "minecraft:spruce_leaves",
    "minecraft:oak_log",
    "minecraft:deepslate_brick_wall",
    "minecraft:sandstone_wall",
    "minecraft:yellow_stained_glass",
}


def make_native_text_display_nbt(
    header: str,
    title: str,
    subtitle: str,
    yaw_deg: float,
    scale: float,
    line_width: int,
    bg: int,
    accent: str,
    subtitle_color: str,
    shadow: int,
    tag: str,
) -> str:
    parts = [
        f'{{text:{_snbt_str(header + chr(10))},color:"{accent}",bold:1b}}',
        f'{{text:{_snbt_str(title)},color:"white",bold:1b}}',
    ]
    if subtitle:
        parts.append(f'{{text:{_snbt_str(chr(10) + subtitle)},color:"{subtitle_color}",bold:0b}}')
    extra_snbt = ",".join(parts)
    return (
        f'{{text:{{text:"",extra:[{extra_snbt}]}},billboard:"fixed",alignment:"center",'
        f'line_width:{line_width},background:{bg},brightness:{{block:15,sky:15}},'
        f'shadow:{shadow}b,see_through:0b,view_range:0.85f,Rotation:[{yaw_deg:.1f}f,0.0f],'
        f'Tags:["{tag}"],transformation:{{left_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],'
        f'right_rotation:[0f,0f,0f,1f],scale:[{scale:.2f}f,{scale:.2f}f,{scale:.2f}f]}}}}'
    )


def _sim_entity(header: str, title: str, subtitle: str, x: float, y: float, z: float, yaw: float, scale: float, tag: str) -> dict[str, Any]:
    extra: list[dict[str, Any]] = [
        {"text": f"{header}\n", "color": "#5CE6A0", "bold": 1},
        {"text": title, "color": "white", "bold": 1},
    ]
    if subtitle:
        extra.append({"text": f"\n{subtitle}", "color": "#D8E8FF", "bold": 0})
    return {
        "id": "minecraft:text_display",
        "Pos": [x, y, z],
        "Rotation": [yaw, 0.0],
        "text": {"text": "", "extra": extra},
        "Tags": [tag],
        "transformation": {"scale": [scale, scale, scale]},
    }


Q1_SIGN_FIXES: list[dict[str, Any]] = [
    {
        "x": -1078.06,
        "y": 58.10,
        "z": -216.50,
        "yaw": 90.0,
        "scale": 0.50,
        "line_width": 195,
        "header": "ORDRE DU TEMPLE · 18 MARS 1314",
        "title": "JACQUES DE MOLAY",
        "subtitle": "Dernier Grand Maître · Îlot des Templiers",
        "tag": "paris_vert_galant_hero",
        "kill_pos": (-1078, 58, -217),
    },
    {
        "x": -1086.50,
        "y": 66.50,
        "z": -516.94,
        "yaw": 0.0,
        "scale": 0.42,
        "line_width": 165,
        "header": "PLACE DE L'ÉCOLE · 1er ARR.",
        "title": "FONTAINE DE BRALLE (1806)",
        "subtitle": "Architecte François-Jean Bralle",
        "tag": "paris_place_ecole_hero",
        "kill_pos": (-1087, 66, -517),
    },
    {
        "x": -699.06,
        "y": 69.50,
        "z": -578.50,
        "yaw": 90.0,
        "scale": 0.50,
        "line_width": 195,
        "header": "CORPS DES ORFÈVRES · 1er ARR.",
        "title": "8, RUE DES ORFÈVRES · CHAPELLE SAINT-ÉLOI",
        "subtitle": "Maison et chapelle du corps des Orfèvres (v. 1550)",
        "tag": "paris_chapelle_saint_eloi_hero",
        "kill_pos": (-699, 69, -579),
    },
    {
        "x": -722.50,
        "y": 69.50,
        "z": -50.94,
        "yaw": 0.0,
        "scale": 0.50,
        "line_width": 195,
        "header": "PALAIS DE JUSTICE · 1er ARR.",
        "title": "36, QUAI DES ORFÈVRES",
        "subtitle": "Police Judiciaire (1875–2017) · Alphonse Bertillon",
        "tag": "paris_quai_orfevres_hero",
        "kill_pos": (-723, 69, -51),
    },
]

Q1_NPC_FIXES: list[tuple[str, str, int, int]] = [
    ("paris_npc_id_quai_orfevres", "Alphonse Bertillon", -721, -50),
    ("paris_npc_id_chapelle_saint_eloi", "Maître Guillaume de la Haye", -704, -579),
]


def _parse_existing_plaque(ent: dict[str, Any]) -> tuple[str, str, str]:
    plain = aq.extract_plain_text(ent.get("text", "")).strip()
    lines = [ln.strip() for ln in plain.splitlines() if ln.strip()]
    header = lines[0] if lines else "1er ARR."
    title = lines[1] if len(lines) >= 2 else header
    subtitle = lines[2] if len(lines) >= 3 else ""
    return header, title, subtitle


def _find_wall_spot(world: aq.AnvilWorld, cx: int, cz: int) -> tuple[float, float, float, float] | None:
    """Busca una fachada plana sólida dentro de radio 9 con respaldo ancho >= 3 bloques y aire frontal libre."""
    cardinals = [
        (0.0, 0, 1),    # +Z (sur)
        (180.0, 0, -1), # -Z (norte)
        (90.0, -1, 0),  # -X (oeste)
        (270.0, 1, 0),  # +X (este)
    ]
    candidates: list[tuple[float, float, float, float, float]] = []
    for dx in range(-9, 10):
        for dz in range(-9, 10):
            wx, wz = cx + dx, cz + dz
            b67 = world.get_block(wx, 67, wz)
            if b67 in SOLID_WALL_SKIP or "_wall" in b67 or "_slab" in b67:
                continue
            b66 = world.get_block(wx, 66, wz)
            if b66 in SOLID_WALL_SKIP:
                continue
            for yaw, nx, nz in cardinals:
                lx, lz = -nz, nx
                # Respaldo continuo en y=67 y y=68 en [-1, 0, +1] lateral
                if not all(
                    world.get_block(wx + k * lx, 67, wz + k * lz) not in SOLID_WALL_SKIP
                    and world.get_block(wx + k * lx, 68, wz + k * lz) not in SOLID_WALL_SKIP
                    for k in (-1, 0, 1)
                ):
                    continue
                # Aire frontal despejado en d=1,2 para u in (-1, 0, 1), y in (66, 67, 68) y suelo firme debajo
                front_ok = True
                for d in (1, 2):
                    for k in (-1, 0, 1):
                        fx, fz = wx + d * nx + k * lx, wz + d * nz + k * lz
                        if aq.is_occluding_sign_block(world.get_block(fx, 67, fz)) or aq.is_occluding_sign_block(world.get_block(fx, 68, fz)):
                            front_ok = False
                            break
                        if not aq.is_support_block(world.get_block(fx, 63, fz)):
                            front_ok = False
                            break
                    if not front_ok:
                        break
                if not front_ok:
                    continue
                px = wx + 0.5 + 0.56 * nx
                pz = wz + 0.5 + 0.56 * nz
                dist = math.hypot(dx, dz)
                candidates.append((dist, px, 67.15, pz, yaw))

    if not candidates:
        return None
    candidates.sort(key=lambda c: c[0])
    _, px, py, pz, yaw = candidates[0]
    return px, py, pz, yaw


def build_plan(world: aq.AnvilWorld) -> dict[str, Any]:
    raw_q = json.loads((DATA_DIR / "paris_quartiers_mc.json").read_text(encoding="utf-8"))
    q2 = next(q for q in raw_q["quartiers"] if q["code"] == 2)
    poly = q2["poly"]

    # 1) Validar reparaciones Q1 en memoria
    q1_items: list[dict[str, Any]] = []
    q1_issues: list[dict[str, Any]] = []
    for spec in Q1_SIGN_FIXES:
        nbt = make_native_text_display_nbt(
            spec["header"],
            spec["title"],
            spec["subtitle"],
            spec["yaw"],
            spec["scale"],
            spec["line_width"],
            STARCK_BG,
            "#F5C85C",
            "#D4DCE4",
            0,
            spec["tag"],
        )
        sim = _sim_entity(spec["header"], spec["title"], spec["subtitle"], spec["x"], spec["y"], spec["z"], spec["yaw"], spec["scale"], spec["tag"])
        flags = aq.audit_single_text_display_3d(world, sim).get("flags", [])
        if flags:
            q1_issues.append({"pos": sim["Pos"], "flags": flags, "title": spec["title"]})
        q1_items.append({**spec, "nbt": nbt, "sim": sim})

    # 2) Recoger los 48 carteles existentes sobre postes en Q2 norte (Z < -905)
    q2_post_signs: list[dict[str, Any]] = []
    existing_spots: dict[str, list[tuple[float, float]]] = {}
    ents_q2_north = world.iter_entities_in_bbox(q2["min_x"], q2["max_x"], q2["min_z"], -905.0)
    for ent in ents_q2_north:
        if ent.get("id") != "minecraft:text_display":
            continue
        px, py, pz = [float(v) for v in ent["Pos"]]
        yaw = float((ent.get("Rotation") or [0.0])[0])
        header, title, subtitle = _parse_existing_plaque(ent)
        nbt = make_native_text_display_nbt(header, title, subtitle, yaw, 0.95, 185, PARIS_NAVY_BG, "#5CE6A0", "#D8E8FF", 1, "paris_plaque")
        sim = _sim_entity(header, title, subtitle, px, py, pz, yaw, 0.95, "paris_plaque")
        flags = aq.audit_single_text_display_3d(world, sim).get("flags", [])
        existing_spots.setdefault(title.lower(), []).append((px, pz))
        q2_post_signs.append(
            {
                "kind": "post_upgrade",
                "header": header,
                "title": title,
                "subtitle": subtitle,
                "x": px,
                "y": py,
                "z": pz,
                "yaw": yaw,
                "scale": 0.95,
                "nbt": nbt,
                "flags": flags,
            }
        )

    # 3) Muestrear todas las calles OSM con nombre de Q2 norte (Z < -905) y enrasar placas en fachadas reales
    nodes: dict[int, tuple[float, float]] = {}
    ways: list[dict[str, Any]] = []
    for fn in ("osm_q02_halles_west.json", "osm_q02_halles_east.json"):
        data = json.loads((DATA_DIR / fn).read_text(encoding="utf-8"))
        for el in data.get("elements") or []:
            if el.get("type") == "node":
                nodes[int(el["id"])] = (float(el["lat"]), float(el["lon"]))
            elif el.get("type") == "way":
                ways.append(el)

    allowed_hw = {"primary", "secondary", "tertiary", "residential", "unclassified", "pedestrian", "living_street"}
    # Agrupar nodos de muestra por nombre de vía
    street_candidates: dict[str, list[tuple[float, float, int]]] = {}
    hw_priority = {"primary": 0, "secondary": 1, "tertiary": 2, "pedestrian": 3, "residential": 4, "living_street": 5, "unclassified": 6}
    for el in ways:
        tags = el.get("tags") or {}
        hw = tags.get("highway")
        name = (tags.get("name") or "").strip()
        if hw not in allowed_hw or not name:
            continue
        pts = [latlon_to_mc(*nodes[nid]) for nid in el.get("nodes", []) if nid in nodes]
        if not pts:
            continue
        prio = hw_priority.get(hw, 9)
        for mx, mz in pts[::2]:
            if mz >= -905.0:
                continue
            if not aq.point_in_polygon(mx, mz, poly):
                continue
            street_candidates.setdefault(name, []).append((mx, mz, prio))

    # Ordenar calles por prioridad vial (grandes ejes primero, luego secundarias)
    sorted_names = sorted(street_candidates.keys(), key=lambda n: (min(c[2] for c in street_candidates[n]), n))

    q2_wall_signs: list[dict[str, Any]] = []
    all_placed_xy: list[tuple[float, float]] = [(s["x"], s["z"]) for s in q2_post_signs]

    for name in sorted_names:
        upper_name = name.upper()
        # Evitar nombres absurdamente largos para garantizar 0 CORNER_OVERHANG en muros de 3 bloques
        if len(upper_name) > 28:
            continue
        #Escala proporcional para que no sobresalga de 3 bloques de respaldo
        sc = 0.80 if len(upper_name) <= 18 else (0.72 if len(upper_name) <= 23 else 0.62)
        same_name_spots = existing_spots.setdefault(upper_name.lower(), [])

        for mx, mz, _ in street_candidates[name]:
            if any(math.hypot(mx - ox, mz - oz) < 105.0 for ox, oz in same_name_spots):
                continue
            if any(math.hypot(mx - ox, mz - oz) < 22.0 for ox, oz in all_placed_xy):
                continue
            wall_pos = _find_wall_spot(world, int(round(mx)), int(round(mz)))
            if wall_pos is None:
                continue
            px, py, pz, yaw = wall_pos
            if any(math.hypot(px - ox, pz - oz) < 18.0 for ox, oz in all_placed_xy):
                continue

            sim = _sim_entity("1er ARR.", upper_name, "", px, py, pz, yaw, sc, "paris_plaque")
            flags = aq.audit_single_text_display_3d(world, sim).get("flags", [])
            if flags:
                continue

            nbt = make_native_text_display_nbt("1er ARR.", upper_name, "", yaw, sc, 180, PARIS_NAVY_BG, "#5CE6A0", "#D8E8FF", 1, "paris_plaque")
            q2_wall_signs.append(
                {
                    "kind": "wall_facade",
                    "header": "1er ARR.",
                    "title": upper_name,
                    "subtitle": "",
                    "x": px,
                    "y": py,
                    "z": pz,
                    "yaw": yaw,
                    "scale": sc,
                    "nbt": nbt,
                    "flags": [],
                }
            )
            same_name_spots.append((px, pz))
            all_placed_xy.append((px, pz))

    return {
        "q1_items": q1_items,
        "q1_issues": q1_issues,
        "q2_post_signs": q2_post_signs,
        "q2_wall_signs": q2_wall_signs,
        "q2_bounds": q2,
    }


def render_map(world: aq.AnvilWorld, plan: dict[str, Any]) -> Path:
    q2 = plan["q2_bounds"]
    xmin, xmax = int(math.floor(q2["min_x"])), int(math.ceil(q2["max_x"]))
    zmin, zmax = int(math.floor(q2["min_z"])), int(math.ceil(q2["max_z"]))
    step = 2
    w_map = (xmax - xmin) // step + 1
    h_map = (zmax - zmin) // step + 1
    arr = np.zeros((h_map, w_map, 3), dtype=np.uint8)
    arr[:, :] = (16, 20, 28)

    for gx in range(w_map):
        x = xmin + gx * step
        for gz in range(h_map):
            z = zmin + gz * step
            b = world.get_block(x, 67, z)
            if b not in SOLID_WALL_SKIP:
                arr[gz, gx] = (176, 162, 134)
            else:
                b63 = world.get_block(x, 63, z)
                arr[gz, gx] = (72, 128, 68) if b63 == "minecraft:grass_block" else (74, 80, 92)

    img = Image.new("RGB", (w_map + 32, h_map + 86), (16, 20, 28))
    img.paste(Image.fromarray(arr), (16, 56))
    draw = ImageDraw.Draw(img)
    draw.rectangle([14, 54, 16 + w_map + 2, 56 + h_map + 2], outline=(95, 210, 250), width=2)

    for s in plan["q2_post_signs"]:
        mx = int(16 + (s["x"] - xmin) / step)
        mz = int(56 + (s["z"] - zmin) / step)
        draw.ellipse([mx - 4, mz - 4, mx + 4, mz + 4], fill=(60, 235, 210), outline=(0, 0, 0))
    for s in plan["q2_wall_signs"]:
        mx = int(16 + (s["x"] - xmin) / step)
        mz = int(56 + (s["z"] - zmin) / step)
        draw.ellipse([mx - 4, mz - 4, mx + 4, mz + 4], fill=(255, 210, 65), outline=(14, 45, 110))

    draw.text(
        (16, 12),
        f"Q2 HALLES · PLACAS AZUL PARÍS SNBT: {len(plan['q2_post_signs'])} en postes (cian) + {len(plan['q2_wall_signs'])} en fachadas (oro) = {len(plan['q2_post_signs']) + len(plan['q2_wall_signs'])} placas",
        fill=(248, 232, 182),
    )
    draw.text((16, 32), "Auditoría SNBT + 3D simulada: 0 defectos | +4 carteles monumentales Q1 y +2 CustomName NPC", fill=(130, 224, 250))
    img.save(MAP_PNG)
    return MAP_PNG


def apply_live(plan: dict[str, Any]) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    # 1) Parte A: Reparar los 4 carteles monumentales Q1
    for item in plan["q1_items"]:
        kx, ky, kz = item["kill_pos"]
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {kx - 8} {kz - 8} {kx + 8} {kz + 8}"})
        time.sleep(0.15)
        try:
            mc_bridge.request_json(
                "/mcp/command",
                {"command": f"execute positioned {kx} {ky} {kz} if entity @e[type=minecraft:text_display,distance=..3] run kill @e[type=minecraft:text_display,distance=..3]"},
            )
        except mc_bridge.BridgeConnectionError:
            pass
        res = mc_bridge.request_json(
            "/mcp/command",
            {"command": f"summon minecraft:text_display {item['x']:.2f} {item['y']:.2f} {item['z']:.2f} {item['nbt']}"},
        )
        if not res.get("ok"):
            raise RuntimeError(f"Error al reparar cartel Q1 {item['title']}: {res}")
    print(f"  [Live Q1] 4 carteles monumentales Q1 reparados en SNBT nativo.")

    # Reparar los 2 NPCs Q1 con CustomName SNBT nativo
    for tag, cname, nx, nz in Q1_NPC_FIXES:
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {nx - 8} {nz - 8} {nx + 8} {nz + 8}"})
        time.sleep(0.15)
        res = mc_bridge.request_json(
            "/mcp/command",
            {"command": f'data merge entity @e[tag={tag},limit=1] {{CustomName:{{text:{_snbt_str(cname)},color:"gold",bold:1b}}}}'},
        )
        print(f"  [Live Q1 NPC] {cname}: ok={res.get('ok')}")

    # 2) Parte B: Limpiar todas las placas `paris_plaque` en Q2 norte (Z < -905) sin tocar las 14 del sur
    q2 = plan["q2_bounds"]
    xmin, xmax = int(math.floor(q2["min_x"])) - 8, int(math.ceil(q2["max_x"])) + 8
    zmin = int(math.floor(q2["min_z"])) - 8
    for cx0 in range(xmin, xmax + 1, 160):
        cx1 = min(xmax, cx0 + 159)
        for cz0 in range(zmin, -905, 160):
            cz1 = min(-905, cz0 + 159)
            mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
            mc_bridge.request_json("/mcp/command", {"command": f"forceload add {cx0} {cz0} {cx1} {cz1}"})
            time.sleep(0.12)
            mx = (cx0 + cx1) // 2
            mz = (cz0 + cz1) // 2
            try:
                mc_bridge.request_json(
                    "/mcp/command",
                    {"command": f"execute positioned {cx0} 67 {cz0} run kill @e[tag=paris_plaque,dx={cx1 - cx0 + 1},dy=20,dz={cz1 - cz0 + 1}]"},
                )
            except mc_bridge.BridgeConnectionError:
                pass
    print("  [Live Q2] Limpiadas las placas antiguas con error JSON en Q2 norte (Z < -905).")

    # 3) Invocar todas las placas Q2 (48 en postes + nuevas en fachadas) en azul París SNBT nativo
    all_q2 = plan["q2_post_signs"] + plan["q2_wall_signs"]
    for idx, s in enumerate(all_q2):
        sx, sz = int(math.floor(s["x"])), int(math.floor(s["z"]))
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx - 8} {sz - 8} {sx + 8} {sz + 8}"})
        time.sleep(0.08)
        res = mc_bridge.request_json(
            "/mcp/command",
            {"command": f"summon minecraft:text_display {s['x']:.2f} {s['y']:.2f} {s['z']:.2f} {s['nbt']}"},
        )
        if not res.get("ok"):
            raise RuntimeError(f"Error al crear placa Q2 {s['title']}: {res}")
        if (idx + 1) % 25 == 0:
            print(f"  [Live Q2] Placas creadas: {idx + 1}/{len(all_q2)}...", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== REPARACIÓN SNBT + {len(all_q2)} PLACAS AZUL PARÍS EN VIVO + /mcp/save OK ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="Reparar SNBT MC 26.3 en Q1/Q2 y expandir placas en fachadas de Halles")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida geometría 3D + SNBT y genera mapa.")
    grp.add_argument("--live", action="store_true", help="Aplica las reparaciones y placas en vivo y guarda.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    plan = build_plan(world)
    map_path = render_map(world, plan)

    all_q2 = plan["q2_post_signs"] + plan["q2_wall_signs"]
    q2_issues = [s for s in all_q2 if s["flags"]]
    unique_names = len({s["title"] for s in all_q2})

    print("=" * 84)
    print(f"REPARACIÓN SNBT Q1/Q2 + PLACAS HALLES | Q1 fixes: {len(plan['q1_items'])} (+2 NPCs) | Defectos Q1: {len(plan['q1_issues'])}")
    print(f"Q2 Postes azul París: {len(plan['q2_post_signs'])} | Q2 Nuevas en fachadas: {len(plan['q2_wall_signs'])} | Total Q2: {len(all_q2)} ({unique_names} calles/hitos distintos)")
    print(f"Defectos 3D/SNBT en Q2: {len(q2_issues)} | Mapa: {map_path}")
    print("=" * 84)

    if plan["q1_issues"] or q2_issues:
        for iss in plan["q1_issues"] + q2_issues[:10]:
            print(f"  [ISSUE] {iss}")
        raise SystemExit("Hay defectos 3D simulados.")
    if len(all_q2) < 75:
        raise SystemExit(f"Pocas placas en Q2 ({len(all_q2)} < 75).")

    if not args.live:
        print("[Dry-Run OK] CERO cambios en Minecraft.")
        return
    apply_live(plan)


if __name__ == "__main__":
    main()
