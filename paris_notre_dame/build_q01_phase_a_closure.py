#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Cierre oficial de Fase A en Quartier 01 (Saint-Germain-l'Auxerrois).

Basado en el expediente real `quartiers/q01_saint_germain_auxerrois.json`:
  1. Cierra los 3 huecos principales + microhuecos sin construir (solo tocando columnas
     superplano intactas `y=63 grass_block`, `y=62 dirt`, `y>=64 air` para no alterar
     ningún edificio, muro, farola, árbol o puente existente):
     - Hueco #2 (Sena entre Pont au Change y Pont-Neuf, X=[-722..-639], Z=[-464..-336]):
       excavación fluvial del Sena + muro de muelle norte en piedra.
     - Huecos #5..#9 (franja en el Sena bajo/junto a Pont des Arts / Port du Louvre,
       X=[-1288..-1256], Z=[-404..-224]): excavación del Sena + remate de muelle.
     - Hueco #3 (franja Place du Louvre / Rue de l'Amiral de Coligny,
       X=[-1330..-1293], Z=[-644..-446]): calzada, aceras y plaza con trazado OSM real.
     - Huecos #1 y #4 (patios interiores del Palais de Justice / Cour de la Sainte-Chapelle
       y Cour du Dépôt, X=[-596..-462], Z=[-148..18] y X=[-642..-624], Z=[-258..-206]):
       pavimentación de patio histórico parisiense.
  2. Repara TODOS los carteles `EMBEDDED` (6) y `FLOATING` (6) detectados en Fase A:
     - Desplaza los 6 carteles incrustados a `+0.06` en aire despejado ante su cara exterior.
     - Levanta los 2 postes parisienses faltantes de `Pont au Change`, ajusta el caption
       del réverbère 1800 y adosa `RUE SAINT-DENIS` a la fachada real de piedra.
  3. Restaura (si faltan en vivo) los NPCs guía de `bouquinistes` (`Henriette Moreau`) y
     `vert_galant` (`Gaspard Delorme`) según `chronicles/placas_historia.json`.

Uso:
  python paris_notre_dame/build_q01_phase_a_closure.py --dry-run
  python paris_notre_dame/build_q01_phase_a_closure.py --live
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
DATA_DIR = PARIS_DIR / "data"
CHRONICLE_FILE = PARIS_DIR / "chronicles" / "placas_historia.json"
PREVIEW_PNG = PARIS_DIR / "q01_phase_a_closure_preview.png"

sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import audit_quartier as aq  # noqa: E402
import mc_bridge  # noqa: E402
import paris_coords  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _is_untouched_superflat(world: aq.AnvilWorld, x: int, z: int) -> bool:
    """True si la columna es césped superplano intacto (sin construcciones arriba ni abajo)."""
    if world.get_block(x, 63, z) != "minecraft:grass_block":
        return False
    if world.get_block(x, 62, z) not in {"minecraft:dirt", "minecraft:stone"}:
        return False
    for y in range(64, 96):
        if world.get_block(x, y, z) not in {"minecraft:air", "minecraft:cave_air", "minecraft:light"}:
            return False
    return True


def _dist_point_to_segment(px: float, pz: float, ax: float, az: float, bx: float, bz: float) -> float:
    dx, dz = bx - ax, bz - az
    len2 = dx * dx + dz * dz
    if len2 <= 1e-9:
        return math.hypot(px - ax, pz - az)
    t = max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / len2))
    return math.hypot(px - (ax + t * dx), pz - (az + t * dz))


def _load_amiral_coligny_segments() -> list[tuple[tuple[float, float], tuple[float, float]]]:
    segs: list[tuple[tuple[float, float], tuple[float, float]]] = []
    osm_path = DATA_DIR / "osm_phase8_rive_droite.json"
    if not osm_path.is_file():
        return segs
    d = json.loads(osm_path.read_text(encoding="utf-8"))
    nodes: dict[int, tuple[float, float]] = {}
    for el in d.get("elements", []):
        if el.get("type") == "node" and "lat" in el and "lon" in el:
            nodes[int(el["id"])] = paris_coords.latlon_to_mc(float(el["lat"]), float(el["lon"]))
    for el in d.get("elements", []):
        if el.get("type") != "way":
            continue
        tags = el.get("tags", {})
        if tags.get("name") == "Rue de l'Amiral de Coligny" and "highway" in tags:
            nds = [nodes[n] for n in el.get("nodes", []) if n in nodes]
            for i in range(len(nds) - 1):
                segs.append((nds[i], nds[i + 1]))
    return segs


class PhaseAClosurePlan:
    def __init__(self, world: aq.AnvilWorld) -> None:
        self.world = world
        self.blocks: dict[tuple[int, int, int], str] = {}
        self.stats: dict[str, int] = {
            "seine_hueco2_cols": 0,
            "seine_port_louvre_cols": 0,
            "amiral_coligny_cols": 0,
            "palais_courtyards_cols": 0,
            "sign_posts_blocks": 0,
        }

    def set_block(self, x: int, y: int, z: int, blk: str) -> None:
        self.blocks[(x, y, z)] = blk

    def _carve_seine_column(self, x: int, z: int) -> None:
        self.set_block(x, 46, z, "minecraft:gravel")
        for y in range(47, 53):
            self.set_block(x, y, z, "minecraft:water")
        for y in range(53, 66):
            self.set_block(x, y, z, "minecraft:air")

    def _build_quai_edge_column(self, x: int, z: int, coping: bool) -> None:
        for y in range(46, 63):
            self.set_block(x, y, z, "minecraft:stone_bricks")
        self.set_block(x, 63, z, "minecraft:smooth_sandstone" if coping else "minecraft:cobblestone")

    def plan_seine_hueco2(self) -> None:
        # Borde norte lineal interpolado entre X=-722 y X=-638
        w_water = next((z for z in range(-470, -330) if self.world.get_block(-722, 52, z) == "minecraft:water"), -459)
        e_water = next((z for z in range(-470, -330) if self.world.get_block(-638, 52, z) == "minecraft:water"), -460)
        for x in range(-722, -638):
            t = (x - (-722)) / float(-638 - (-722))
            bank_z = round(w_water + t * (e_water - w_water))
            for z in range(-466, -334):
                if not _is_untouched_superflat(self.world, x, z):
                    continue
                if z >= bank_z + 1:
                    self._carve_seine_column(x, z)
                elif z == bank_z:
                    self._build_quai_edge_column(x, z, coping=True)
                else:
                    self._build_quai_edge_column(x, z, coping=False)
                self.stats["seine_hueco2_cols"] += 1

    def plan_seine_port_louvre(self) -> None:
        # Franja estrecha en el Sena bajo/junto a Pont des Arts (X=-1288..-1256, Z=-412..-222)
        w_water = next((z for z in range(-420, -220) if self.world.get_block(-1289, 52, z) == "minecraft:water"), -394)
        e_water = next((z for z in range(-420, -220) if self.world.get_block(-1255, 52, z) == "minecraft:water"), -394)
        for x in range(-1288, -1256):
            t = (x - (-1288)) / float(-1256 - (-1288))
            bank_z = round(w_water + t * (e_water - w_water))
            for z in range(-412, -222):
                if not _is_untouched_superflat(self.world, x, z):
                    continue
                # Verificar además que en el eje Z haya agua al oeste o al este para mayor seguridad
                has_adj_water = (
                    self.world.get_block(-1289, 52, z) == "minecraft:water"
                    or self.world.get_block(-1255, 52, z) == "minecraft:water"
                )
                if z >= bank_z + 1 and has_adj_water:
                    self._carve_seine_column(x, z)
                elif z == bank_z:
                    self._build_quai_edge_column(x, z, coping=True)
                else:
                    self._build_quai_edge_column(x, z, coping=False)
                self.stats["seine_port_louvre_cols"] += 1

    def plan_amiral_coligny_hueco3(self) -> None:
        segs = _load_amiral_coligny_segments()
        for x in range(-1331, -1293):
            for z in range(-645, -445):
                if not _is_untouched_superflat(self.world, x, z):
                    continue
                d_road = min(
                    (_dist_point_to_segment(x + 0.5, z + 0.5, ax, az, bx, bz) for (ax, az), (bx, bz) in segs),
                    default=99.0,
                )
                if d_road <= 5.5:
                    blk = "minecraft:andesite" if (x + z) % 3 == 0 else "minecraft:cobblestone"
                elif d_road <= 8.0:
                    blk = "minecraft:smooth_sandstone"
                else:
                    # Plaza / Place du Louvre (entorno Louvre / Saint-Germain)
                    if (x % 6 == 0) or (z % 6 == 0):
                        blk = "minecraft:polished_andesite"
                    elif ((x // 6) + (z // 6)) % 2 == 0:
                        blk = "minecraft:smooth_sandstone"
                    else:
                        blk = "minecraft:end_stone_bricks"
                self.set_block(x, 63, z, blk)
                self.stats["amiral_coligny_cols"] += 1

    def plan_palais_courtyards(self) -> None:
        boxes = [
            (-596, -462, -148, 18),   # Hueco #1: Cour de la Sainte-Chapelle / Cour du Premier Président
            (-642, -624, -258, -206), # Hueco #4: Cour du Dépôt
        ]
        for x0, x1, z0, z1 in boxes:
            for x in range(x0, x1 + 1):
                for z in range(z0, z1 + 1):
                    if not _is_untouched_superflat(self.world, x, z):
                        continue
                    if (x % 8 == 0) or (z % 8 == 0):
                        blk = "minecraft:polished_andesite"
                    elif ((x + z) % 5 == 0):
                        blk = "minecraft:smooth_sandstone"
                    else:
                        blk = "minecraft:cobblestone"
                    self.set_block(x, 63, z, blk)
                    self.stats["palais_courtyards_cols"] += 1

    def plan_floating_sign_posts(self) -> None:
        # Dos postes parisienses completos para los 4 carteles flotantes de Pont au Change
        posts = [
            (-429, 64, -476),
            (-425, 64, -322),
        ]
        for px, py, pz in posts:
            col = [
                (py, "minecraft:deepslate_brick_wall"),
                (py + 1, "minecraft:iron_bars"),
                (py + 2, "minecraft:iron_bars"),
                (py + 3, "minecraft:dark_prismarine"),
                (py + 4, "minecraft:stone_brick_slab"),
            ]
            for by, blk in col:
                if self.world.get_block(px, by, pz) in {"minecraft:air", "minecraft:cave_air", "minecraft:light"}:
                    self.set_block(px, by, pz, blk)
                    self.stats["sign_posts_blocks"] += 1

    def build_all(self) -> None:
        self.plan_seine_hueco2()
        self.plan_seine_port_louvre()
        self.plan_amiral_coligny_hueco3()
        self.plan_palais_courtyards()
        self.plan_floating_sign_posts()


# Desplazamientos exactos de entidades `text_display` detectadas en Fase A (EMBEDDED y FLOATING)
SIGN_RELOCATIONS: list[dict[str, Any]] = [
    # 6 EMBEDDED -> sacar +0.06 m fuera de la cara sólida en aire despejado
    {
        "label": "LA CONCIERGERIE (cara sur en aire)",
        "from": (-507.50, 67.50, -309.95),
        "to": (-507.50, 67.50, -308.94),
    },
    {
        "label": "COLONNE MORRIS E (cara exterior -480.0 -> -479.94)",
        "from": (-480.44, 67.00, -537.50),
        "to": (-479.94, 67.00, -537.50),
    },
    {
        "label": "COLONNE MORRIS S (cara exterior -536.0 -> -535.94)",
        "from": (-481.50, 67.00, -536.44),
        "to": (-481.50, 67.00, -535.94),
    },
    {
        "label": "COLONNE MORRIS O (cara exterior -483.0 -> -483.06)",
        "from": (-482.56, 67.00, -537.50),
        "to": (-483.06, 67.00, -537.50),
    },
    {
        "label": "PELLE L'ÉCLAIRAGE PUBLIC (cara este -464.0 -> -463.94)",
        "from": (-464.44, 67.45, -664.50),
        "to": (-463.94, 67.45, -664.50),
    },
    {
        "label": "CHAMBRE DES NOTAIRES HEADER (cara sur -629.0 -> -628.94)",
        "from": (-438.00, 91.80, -629.35),
        "to": (-438.00, 91.80, -628.94),
    },
    # 2 FLOATING de soporte de muro/farola -> pegar a la farola o fachada real
    {
        "label": "1800 RÉVERBÈRE À HUILE (bajo el farol y=68)",
        "from": (-461.00, 66.80, -656.50),
        "to": (-460.50, 67.10, -656.50),
    },
    {
        "label": "1er ARR. RUE SAINT-DENIS (adosado cara oeste -450.0 -> -450.06)",
        "from": (-451.40, 68.20, -630.50),
        "to": (-450.06, 68.20, -630.50),
    },
]


def _snbt_str(text: str) -> str:
    esc = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{esc}"'


def _build_missing_npc_commands(world: aq.AnvilWorld) -> list[tuple[str, str, str]]:
    """Prepara /summon idempotente para los guías Q1 que falten en entities/*.mca."""
    if not CHRONICLE_FILE.is_file():
        return []
    chron = json.loads(CHRONICLE_FILE.read_text(encoding="utf-8"))
    npcs = {n["id"]: n for n in chron.get("npcs", []) if isinstance(n, dict) and n.get("id")}
    cmds: list[tuple[str, str, str]] = []
    for npc_id in ("bouquinistes", "vert_galant"):
        cfg = npcs.get(npc_id)
        if not cfg:
            continue
        pos = cfg["pos"]
        x, y, z = float(pos["x"]), float(pos["y"]), float(pos["z"])
        yaw = float(pos.get("yaw", 0.0))
        existing = [
            e
            for e in world.iter_entities_in_bbox(x - 12, x + 12, z - 12, z + 12)
            if e.get("id") == "minecraft:villager" and f"paris_npc_id_{npc_id}" in (e.get("Tags") or [])
        ]
        if existing:
            continue
        prof = str(cfg.get("profession", "LIBRARIAN")).lower()
        biome = str(cfg.get("biome_type", "PLAINS")).lower()
        color = str(cfg.get("color", "white")).lower()
        dname = str(cfg.get("display_name", npc_id))
        nbt = (
            f'{{CustomName:{{text:{_snbt_str(dname)},color:{_snbt_str(color)},bold:1b}},'
            f'CustomNameVisible:1b,NoAI:1b,Invulnerable:1b,Silent:1b,PersistenceRequired:1b,'
            f'Rotation:[{yaw:.1f}f,0.0f],'
            f'VillagerData:{{profession:"minecraft:{prof}",type:"minecraft:{biome}",level:3}},'
            f'Tags:["paris_npc_id_{npc_id}","paris_chronicle_npc"]}}'
        )
        cmd = (
            f"execute unless entity @e[tag=paris_npc_id_{npc_id}] "
            f"run summon minecraft:villager {x:.2f} {y:.2f} {z:.2f} {nbt}"
        )
        cmds.append((npc_id, dname, cmd))
    return cmds


def render_preview(plan: PhaseAClosurePlan, npc_cmds: list[tuple[str, str, str]]) -> Path:
    w, h = 1520, 820
    img = Image.new("RGB", (w, h), (18, 22, 30))
    draw = ImageDraw.Draw(img)

    # Región centrada en Q1 este-centro (-1360..-410, -700..40)
    wx0, wx1 = -1360, -400
    wz0, wz1 = -700, 40
    margin_x, margin_y = 32, 92
    scale_x = (w - 2 * margin_x) / float(wx1 - wx0)
    scale_z = (h - margin_y - 70) / float(wz1 - wz0)
    sc = min(scale_x, scale_z)

    def to_px(wx: float, wz: float) -> tuple[float, float]:
        return margin_x + (wx - wx0) * sc, margin_y + (wz - wz0) * sc

    # Fondo suave del rectángulo
    x_a, y_a = to_px(wx0, wz0)
    x_b, y_b = to_px(wx1, wz1)
    draw.rectangle([x_a, y_a, x_b, y_b], fill=(32, 38, 48), outline=(72, 84, 102))

    # Pintar cambios por columna
    top_col: dict[tuple[int, int], tuple[int, str]] = {}
    for (bx, by, bz), blk in plan.blocks.items():
        if blk == "minecraft:air":
            continue
        prev = top_col.get((bx, bz))
        if prev is None or by > prev[0]:
            top_col[(bx, bz)] = (by, blk)

    for (bx, bz), (_, blk) in top_col.items():
        if blk == "minecraft:water":
            col = (52, 138, 225)
        elif blk in {"minecraft:gravel"}:
            col = (88, 120, 150)
        elif "stone_bricks" in blk or "cobblestone" in blk:
            col = (142, 148, 158)
        elif "andesite" in blk or "smooth_sandstone" in blk or "end_stone" in blk:
            col = (212, 194, 148)
        else:
            col = (90, 225, 160)
        px, py = to_px(bx, bz)
        draw.rectangle([px, py, px + max(1.2, sc), py + max(1.2, sc)], fill=col)

    # Marcar recolocaciones de carteles y NPCs restaurados
    for rel in SIGN_RELOCATIONS:
        rx, _, rz = rel["to"]
        px, py = to_px(rx, rz)
        draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(255, 198, 72), outline=(0, 0, 0))
    for px_p, _, pz_p in ((-429, 64, -476), (-425, 64, -322)):
        px, py = to_px(px_p, pz_p)
        draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(255, 90, 210), outline=(0, 0, 0))

    try:
        f_title = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 21)
        f_sub = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 14)
    except Exception:
        f_title = f_sub = ImageFont.load_default()

    draw.text((28, 16), "VISTA PREVIA — CIERRE FASE A Q01: SAINT-GERMAIN-L'AUXERROIS", fill=(245, 200, 92), font=f_title)
    draw.text(
        (28, 48),
        (
            f"Sena Hueco #2: {plan.stats['seine_hueco2_cols']} cols · Port/Pont des Arts: {plan.stats['seine_port_louvre_cols']} cols · "
            f"Amiral Coligny: {plan.stats['amiral_coligny_cols']} cols · Patios Palais: {plan.stats['palais_courtyards_cols']} cols · "
            f"Carteles corregidos: {len(SIGN_RELOCATIONS) + 4} · NPCs a restaurar: {len(npc_cmds)}"
        ),
        fill=(210, 224, 240),
        font=f_sub,
    )
    draw.text(
        (28, h - 38),
        "Azul: excavación Sena  |  Ocre/Gris: calles, patios y muelles  |  Amarillo: carteles reubicados  |  Magenta: postes Pont au Change",
        fill=(185, 200, 218),
        font=f_sub,
    )
    img.save(PREVIEW_PNG)
    return PREVIEW_PNG


def inject_live(plan: PhaseAClosurePlan, npc_cmds: list[tuple[str, str, str]], batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    # Agrupar bloques por zonas para usar forceload acotado y limpio
    zones = [
        ("Hueco2_Sena_Megisserie", -736, -624, -480, -320, lambda x, z: -722 <= x <= -638 and -466 <= z <= -334),
        ("PortLouvre_PontDesArts", -1344, -1248, -656, -208, lambda x, z: -1331 <= x <= -1256 and -645 <= z <= -222),
        ("Patios_Cour_Depot", -656, -608, -272, -192, lambda x, z: -642 <= x <= -624 and -258 <= z <= -206),
        ("Patios_Sainte_Chapelle", -608, -448, -160, 32, lambda x, z: -596 <= x <= -462 and -148 <= z <= 18),
        ("PontAuChange_Postes", -448, -416, -496, -304, lambda x, z: -432 <= x <= -420 and -480 <= z <= -318),
    ]
    total_sent = 0
    for zname, fx0, fx1, fz0, fz1, pred in zones:
        items = sorted(
            ((k, v) for k, v in plan.blocks.items() if pred(k[0], k[2])),
            key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]),
        )
        if not items:
            continue
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {fx0} {fz0} {fx1} {fz1}"})
        time.sleep(0.4)
        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
        for i in range(0, len(payload), batch_size):
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=60.0)
        total_sent += len(payload)
        print(f"  [Live] {zname:26s}: {len(payload):,} bloques OK", flush=True)

    # Recolocación precisa de carteles EMBEDDED / FLOATING
    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    mc_bridge.request_json("/mcp/command", {"command": "forceload add -528 -688 -416 -296"})
    time.sleep(0.3)
    moved = 0
    for rel in SIGN_RELOCATIONS:
        fx, fy, fz = rel["from"]
        tx, ty, tz = rel["to"]
        cmd = (
            f"tp @e[type=minecraft:text_display,x={fx:.2f},y={fy:.2f},z={fz:.2f},distance=..0.45,limit=1] "
            f"{tx:.2f} {ty:.2f} {tz:.2f}"
        )
        res = mc_bridge.request_json("/mcp/command", {"command": cmd})
        if res.get("ok"):
            moved += 1
        else:
            print(f"  [WARN] No se pudo reubicar {rel['label']}: {res}")
    print(f"  [Live] Carteles reubicados cleanly: {moved}/{len(SIGN_RELOCATIONS)}", flush=True)

    # Restauración idempotente de NPCs faltantes (bouquinistes / vert_galant)
    if npc_cmds:
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": "forceload add -1136 -480 -1008 -208"})
        time.sleep(0.3)
        for npc_id, dname, cmd in npc_cmds:
            res = mc_bridge.request_json("/mcp/command", {"command": cmd})
            print(f"  [Live] NPC {dname} ({npc_id}): ok={res.get('ok')}", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error al guardar con /mcp/save: {save_res}")
    print(f"=== CIERRE FASE A Q01 COMPLETO ({total_sent:,} bloques + {moved} carteles + {len(npc_cmds)} NPCs + /mcp/save OK) ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="Cierre de Fase A en Saint-Germain-l'Auxerrois (Q01)")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Analiza los bloques reales sin modificar el mundo y genera preview.")
    grp.add_argument("--live", action="store_true", help="Aplica el cierre de Fase A en Minecraft y guarda con /mcp/save.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    plan = PhaseAClosurePlan(world)
    plan.build_all()
    npc_cmds = _build_missing_npc_commands(world)
    preview = render_preview(plan, npc_cmds)

    print("=" * 78)
    print(f"CIERRE FASE A Q01 | Bloques totales a inyectar: {len(plan.blocks):,}")
    for k, v in plan.stats.items():
        print(f"  * {k:26s}: {v:,}")
    print(f"  * carteles a reubicar    : {len(SIGN_RELOCATIONS)} (+ 2 postes en Pont au Change)")
    print(f"  * NPCs a restaurar       : {[n[1] for n in npc_cmds]}")
    print(f"Preview PNG: {preview}")
    print("=" * 78)

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft.")
        return
    inject_live(plan, npc_cmds)


if __name__ == "__main__":
    main()
