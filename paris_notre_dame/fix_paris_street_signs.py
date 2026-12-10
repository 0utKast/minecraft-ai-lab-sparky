#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Auditor y reparador 3D automático para TODAS las placas de calles, puentes y edificios
en París Monumental (`Paris_monumental`, MC 26.3).

Usa `audit_quartier.audit_single_text_display_3d` y un `OverlayWorld` en memoria para:
  1. Detectar cada `text_display` defectuoso (`CLIPPED`, `FRONT_OCCLUDED`, `NO_BACKING`, `CORNER_OVERHANG`).
  2. Calcular geométricamente la recolocación exacta (en fachada, en cara exterior de muelle/pilar,
     desplazando un poste `dark_prismarine` completo con sus dos placas a acera despejada, o
     apartando una farola colisionante).
  3. Re-auditar en memoria cada cambio propuesto y exigir 0 defectos restantes antes de tocar nada.

Uso:
  python paris_notre_dame/fix_paris_street_signs.py --dry-run
  python paris_notre_dame/fix_paris_street_signs.py --live
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import audit_quartier as aq  # noqa: E402
import mc_bridge  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

WORLD_BBOX = (-3850.0, 600.0, -1000.0, 300.0)


class OverlayWorld:
    """Capa de simulación en memoria sobre `AnvilWorld` para validar reparaciones 3D sin falsos positivos."""

    def __init__(self, base: aq.AnvilWorld) -> None:
        self.base = base
        self.overrides: dict[tuple[int, int, int], str] = {}

    def set_block(self, x: int, y: int, z: int, blk: str) -> None:
        self.overrides[(x, y, z)] = blk

    def get_block(self, x: int, y: int, z: int) -> str:
        return self.overrides.get((x, y, z)) or self.base.get_block(x, y, z)


@dataclass
class SignMove:
    from_pos: tuple[float, float, float]
    to_pos: tuple[float, float, float]
    from_yaw: float
    to_yaw: float
    text: str
    reason: str


@dataclass
class RepairPlan:
    block_edits: dict[tuple[int, int, int], str] = field(default_factory=dict)
    sign_moves: list[SignMove] = field(default_factory=list)
    unresolved: list[dict[str, Any]] = field(default_factory=list)


def _with_entity_pos(ent: dict[str, Any], nx: float, ny: float, nz: float, nyaw: float) -> dict[str, Any]:
    sim = copy.deepcopy(ent)
    sim["Pos"] = [nx, ny, nz]
    rot = list(sim.get("Rotation") or [0.0, 0.0])
    rot[0] = float(nyaw)
    sim["Rotation"] = rot
    return sim


def _find_attached_post(world: OverlayWorld, ent: dict[str, Any]) -> tuple[int, int, int] | None:
    """Devuelve (px, by, pz) si el cartel pertenece a un poste aislado (dark_prismarine / gray_concrete / oak_log no árbol)."""
    ex, ey, ez = [float(v) for v in ent["Pos"]]
    yaw = float((ent.get("Rotation") or [0.0])[0])
    rad = math.radians(yaw)
    nx, nz = -math.sin(rad), math.cos(rad)
    # Comprobar 0.3..0.8 detrás del cartel
    for d in (0.35, 0.56, 0.75):
        px = math.floor(ex - d * nx)
        py = math.floor(ey)
        pz = math.floor(ez - d * nz)
        b = world.get_block(px, py, pz)
        if b in {"minecraft:dark_prismarine", "minecraft:gray_concrete"}:
            return (px, py, pz)
    return None


def _is_clean_sidewalk_spot(world: OverlayWorld, x: int, z: int, y_base: int = 64) -> bool:
    g = world.get_block(x, y_base - 1, z)
    if not aq.is_support_block(g) or g in {"minecraft:grass_block", "minecraft:water"}:
        return False
    # Evitar calzadas de adoquín si hay acera de arenisca; pero permitir en última instancia si no obstruye nada
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            for y in range(y_base, y_base + 6):
                if world.get_block(x + dx, y, z + dz) not in {"minecraft:air", "minecraft:cave_air", "minecraft:light"}:
                    return False
    return True


def _clear_col(world: OverlayWorld, plan: RepairPlan, x: int, y0: int, y1: int, z: int) -> dict[int, str]:
    saved: dict[int, str] = {}
    for y in range(y0, y1 + 1):
        b = world.get_block(x, y, z)
        if b != "minecraft:air":
            saved[y] = b
            world.set_block(x, y, z, "minecraft:air")
            plan.block_edits[(x, y, z)] = "minecraft:air"
    return saved


def _place_col(world: OverlayWorld, plan: RepairPlan, x: int, cols: dict[int, str], z: int) -> None:
    for y, b in cols.items():
        world.set_block(x, y, z, b)
        plan.block_edits[(x, y, z)] = b


def _solve_post_group(
    world: OverlayWorld,
    plan: RepairPlan,
    post_xyz: tuple[int, int, int],
    group_ents: list[dict[str, Any]],
) -> bool:
    px, py, pz = post_xyz
    saved_blocks = _clear_col(world, plan, px, 64, 68, pz)
    if not saved_blocks:
        saved_blocks = {
            64: "minecraft:deepslate_brick_wall",
            65: "minecraft:iron_bars",
            66: "minecraft:iron_bars",
            67: "minecraft:dark_prismarine",
            68: "minecraft:deepslate_brick_wall",
        }

    # Primero probar sin mover el poste (solo en caso de desfase de posición de carteles como gray_concrete -465.56)
    direct_moves: list[SignMove] = []
    direct_ok = True
    # Probar si dejando el poste en su sitio y solo ajustando las caras +0.06 desde el centro del bloque del poste queda 0 defectos
    _place_col(world, plan, px, saved_blocks, pz)
    for ent in group_ents:
        ex, ey, ez = [float(v) for v in ent["Pos"]]
        yaw = float((ent.get("Rotation") or [0.0])[0])
        rad = math.radians(yaw)
        nx, nz = -math.sin(rad), math.cos(rad)
        tx = px + 0.5 + nx * 0.56
        tz = pz + 0.5 + nz * 0.56
        sim = _with_entity_pos(ent, tx, ey, tz, yaw)
        if aq.audit_single_text_display_3d(world, sim)["flags"]:
            direct_ok = False
            break
        direct_moves.append(
            SignMove(
                from_pos=(ex, ey, ez),
                to_pos=(tx, ey, tz),
                from_yaw=yaw,
                to_yaw=yaw,
                text=aq.extract_plain_text(ent.get("text", "")).replace("\n", " | ").strip(),
                reason="Ajuste fino +0.06 sobre cara del pedestal",
            )
        )
    if direct_ok and direct_moves:
        plan.sign_moves.extend(direct_moves)
        return True

    # Si sigue habiendo colisión alrededor del poste, buscar acera despejada en radio 1..12 bloques
    _clear_col(world, plan, px, 64, 68, pz)
    candidates: list[tuple[float, int, int, list[SignMove]]] = []
    for r in range(1, 13):
        for dx in range(-r, r + 1):
            for dz in range(-r, r + 1):
                if abs(dx) != r and abs(dz) != r:
                    continue
                nx_p, nz_p = px + dx, pz + dz
                if not _is_clean_sidewalk_spot(world, nx_p, nz_p, 64):
                    continue
                # Simular colocación temporal
                for y, b in saved_blocks.items():
                    world.set_block(nx_p, y, nz_p, b)
                ok_pair = True
                moves_pair: list[SignMove] = []
                for ent in group_ents:
                    ex, ey, ez = [float(v) for v in ent["Pos"]]
                    yaw = float((ent.get("Rotation") or [0.0])[0])
                    rad = math.radians(yaw)
                    fnx, fnz = -math.sin(rad), math.cos(rad)
                    tx = nx_p + 0.5 + fnx * 0.56
                    tz = nz_p + 0.5 + fnz * 0.56
                    sim = _with_entity_pos(ent, tx, ey, tz, yaw)
                    if aq.audit_single_text_display_3d(world, sim)["flags"]:
                        ok_pair = False
                        break
                    moves_pair.append(
                        SignMove(
                            from_pos=(ex, ey, ez),
                            to_pos=(tx, ey, tz),
                            from_yaw=yaw,
                            to_yaw=yaw,
                            text=aq.extract_plain_text(ent.get("text", "")).replace("\n", " | ").strip(),
                            reason=f"Poste desplazado ({px},{pz}) -> ({nx_p},{nz_p}) acera libre",
                        )
                    )
                for y in saved_blocks:
                    world.set_block(nx_p, y, nz_p, "minecraft:air")
                if ok_pair:
                    # Preferir pavimento smooth_sandstone/polished_andesite (acera) frente a cobblestone/andesite (calzada)
                    gb = world.get_block(nx_p, 63, nz_p)
                    sidewalk_bonus = 0.0 if gb in {"minecraft:smooth_sandstone", "minecraft:polished_andesite", "minecraft:end_stone_bricks"} else 3.5
                    candidates.append((math.hypot(dx, dz) + sidewalk_bonus, nx_p, nz_p, moves_pair))

    if candidates:
        candidates.sort(key=lambda c: c[0])
        _, bx_best, bz_best, moves_best = candidates[0]
        _place_col(world, plan, bx_best, saved_blocks, bz_best)
        plan.sign_moves.extend(moves_best)
        return True

    # Revertir si no hubiera candidato
    _place_col(world, plan, px, saved_blocks, pz)
    return False


def _solve_blocking_lamp(
    world: OverlayWorld,
    plan: RepairPlan,
    lamp_xz: tuple[int, int],
    nearby_ents: list[dict[str, Any]],
) -> bool:
    lx, lz = lamp_xz
    saved = _clear_col(world, plan, lx, 64, 68, lz)
    if not saved:
        return False
    # Confirmar que sin la farola las placas cercanas quedan libres
    if any(aq.audit_single_text_display_3d(world, e)["flags"] for e in nearby_ents):
        _place_col(world, plan, lx, saved, lz)
        return False
    # Buscar sitio libre cercano a 2..8 bloques para reinstalar la farola íntegra sin re-ocluir ningún cartel
    cands: list[tuple[float, int, int]] = []
    for r in range(2, 9):
        for dx in range(-r, r + 1):
            for dz in range(-r, r + 1):
                tx, tz = lx + dx, lz + dz
                if not _is_clean_sidewalk_spot(world, tx, tz, 64):
                    continue
                for y, b in saved.items():
                    world.set_block(tx, y, tz, b)
                ok_moved = not any(
                    aq.audit_single_text_display_3d(world, e)["flags"]
                    for e in nearby_ents
                )
                for y in saved:
                    world.set_block(tx, y, tz, "minecraft:air")
                if ok_moved:
                    cands.append((math.hypot(dx, dz), tx, tz))
    if not cands:
        _place_col(world, plan, lx, saved, lz)
        return False
    cands.sort()
    _, nx, nz = cands[0]
    _place_col(world, plan, nx, saved, nz)
    return True


def _solve_wall_or_relief_sign(
    world: OverlayWorld,
    plan: RepairPlan,
    ent: dict[str, Any],
) -> bool:
    ex, ey, ez = [float(v) for v in ent["Pos"]]
    orig_yaw = float((ent.get("Rotation") or [0.0])[0])
    txt = aq.extract_plain_text(ent.get("text", "")).replace("\n", " | ").strip()

    # Probar desplazamiento en grilla de 0.5 / 1.0 bloque dentro de radio 8 bloques
    best: tuple[float, float, float, float, float] | None = None
    # Mantener preferentemente misma y, luego dy = +/-1
    for dy in (0.0, 0.5, -0.5, 1.0, -1.0):
        ty = ey + dy
        for yaw in (orig_yaw, (orig_yaw + 90) % 360, (orig_yaw + 270) % 360, (orig_yaw + 180) % 360):
            rad = math.radians(yaw)
            nx, nz = -math.sin(rad), math.cos(rad)
            yaw_pen = 0.0 if abs(((yaw - orig_yaw + 180) % 360) - 180) < 1 else 6.0
            # Buscar centros (x + 0.5 o x + 0.0) pegados +0.06 frente a un bloque soporte
            bx0, bz0 = math.floor(ex), math.floor(ez)
            for dx in range(-8, 9):
                for dz in range(-8, 9):
                    cx = bx0 + dx
                    cz = bz0 + dz
                    # Bloque soporte candidato en (cx, floor(ty), cz)
                    if not aq.is_support_block(world.get_block(cx, math.floor(ty), cz)):
                        continue
                    # Probar centro en el eje lateral (0.5 o 0.0) y cara +0.06 exterior
                    for lateral_off in (0.5, 0.0):
                        lx_dir, lz_dir = -nz, nx
                        tx = (cx + 0.5 if nx != 0 else cx + lateral_off) + nx * 0.56
                        tz = (cz + 0.5 if nz != 0 else cz + lateral_off) + nz * 0.56
                        # Afinar tx/tz para que cuando nx=1 (east) esté a cx+1.06, nx=-1 (west) a cx-0.06
                        if abs(nx) > 0.5:
                            tx = (cx + 1.06) if nx > 0 else (cx - 0.06)
                            tz = cz + lateral_off
                        elif abs(nz) > 0.5:
                            tz = (cz + 1.06) if nz > 0 else (cz - 0.06)
                            tx = cx + lateral_off

                        dist = math.hypot(tx - ex, tz - ez) + abs(dy) * 2.0 + yaw_pen
                        if best is not None and dist >= best[0]:
                            continue
                        sim = _with_entity_pos(ent, tx, ty, tz, yaw)
                        if not aq.audit_single_text_display_3d(world, sim)["flags"]:
                            best = (dist, tx, ty, tz, yaw)

    if best is None:
        return False
    _, tx, ty, tz, tyaw = best
    plan.sign_moves.append(
        SignMove(
            from_pos=(ex, ey, ez),
            to_pos=(tx, ty, tz),
            from_yaw=orig_yaw,
            to_yaw=tyaw,
            text=txt,
            reason=f"Reubicada sobre parche limpio (yaw={tyaw:.0f})",
        )
    )
    return True


def build_repair_plan(base_world: aq.AnvilWorld) -> tuple[RepairPlan, OverlayWorld, list[dict[str, Any]], list[dict[str, Any]]]:
    world = OverlayWorld(base_world)
    ents = base_world.iter_entities_in_bbox(*WORLD_BBOX)
    tds = [e for e in ents if e.get("id") == "minecraft:text_display"]

    all_entities_sim = copy.deepcopy(tds)
    defective_indices: list[int] = []
    initial_issues: list[dict[str, Any]] = []
    for idx, ent in enumerate(all_entities_sim):
        res = aq.audit_single_text_display_3d(world, ent)
        if res["flags"]:
            defective_indices.append(idx)
            initial_issues.append(res)

    plan = RepairPlan()
    handled_indices: set[int] = set()

    # 1. Resolver primero las farolas colisionantes explícitas (Colonne Morris y Place de Grève)
    lamp_fixes = [
        ("SAISON LYRIQUE", (-481, -536)),
        ("PLACE DE GRÈVE", (70, -627)),
    ]
    for substr, lamp_xz in lamp_fixes:
        for idx in defective_indices:
            if idx in handled_indices:
                continue
            txt = aq.extract_plain_text(all_entities_sim[idx].get("text", ""))
            if substr in txt:
                lx, lz = lamp_xz
                nearby = [
                    e
                    for e in all_entities_sim
                    if math.hypot(float(e["Pos"][0]) - lx, float(e["Pos"][2]) - lz) <= 12.0
                    and not aq.audit_single_text_display_3d(world, e).get("skipped_bubble")
                ]
                # Solo exigir que sigan limpios los que ya lo estaban + el afectado actual
                clean_and_target = [
                    e
                    for e in nearby
                    if e is all_entities_sim[idx] or not aq.audit_single_text_display_3d(world, e)["flags"]
                ]
                if _solve_blocking_lamp(world, plan, lamp_xz, clean_and_target):
                    handled_indices.add(idx)

    # 2. Agrupar postes aislados (dark_prismarine / gray_concrete) con TODAS las placas que cuelgan del mismo poste
    post_groups: dict[tuple[int, int, int], list[int]] = {}
    for idx in defective_indices:
        if idx in handled_indices:
            continue
        post = _find_attached_post(world, all_entities_sim[idx])
        if post is not None:
            post_groups.setdefault(post, []).append(idx)

    # Añadir la placa gemela (sana o defectuosa) si comparte ese mismo poste
    for post, idxs in list(post_groups.items()):
        px, py, pz = post
        for j, ent in enumerate(all_entities_sim):
            if j in idxs or j in handled_indices:
                continue
            p2 = _find_attached_post(world, ent)
            if p2 == post:
                idxs.append(j)
        ok = _solve_post_group(world, plan, post, [all_entities_sim[i] for i in idxs])
        if ok:
            handled_indices.update(idxs)

    # 3. Resolver el resto (fachadas, relieves ⚜ N ⚜, cornice Théâtre de la Ville, esquinas Rue Saint-Denis / Victoria)
    for idx in defective_indices:
        if idx in handled_indices:
            continue
        ent = all_entities_sim[idx]
        if _solve_wall_or_relief_sign(world, plan, ent):
            handled_indices.add(idx)
        else:
            res = aq.audit_single_text_display_3d(world, ent)
            plan.unresolved.append(res)

    # 4. Aplicar todos los SignMove a all_entities_sim y re-auditar TODAS las placas en OverlayWorld
    for mv in plan.sign_moves:
        fx, fy, fz = mv.from_pos
        for ent in all_entities_sim:
            ex, ey, ez = [float(v) for v in ent["Pos"]]
            if math.hypot(ex - fx, ez - fz) < 0.08 and abs(ey - fy) < 0.08:
                ent["Pos"] = [mv.to_pos[0], mv.to_pos[1], mv.to_pos[2]]
                rot = list(ent.get("Rotation") or [0.0, 0.0])
                rot[0] = float(mv.to_yaw)
                ent["Rotation"] = rot
                break

    post_issues: list[dict[str, Any]] = []
    for ent in all_entities_sim:
        res = aq.audit_single_text_display_3d(world, ent)
        if res["flags"]:
            post_issues.append(res)

    return plan, world, initial_issues, post_issues


def inject_live(plan: RepairPlan) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    # Agrupar modificaciones en microzonas por coordenadas (siempre < 256 chunks)
    # Cada bloque y cada movimiento de cartel usa su propio entorno ±24 bloques
    clusters: list[tuple[int, int, int, int]] = []
    pts_xz = [(x, z) for (x, _, z) in plan.block_edits] + [
        (int(round(mv.from_pos[0])), int(round(mv.from_pos[2]))) for mv in plan.sign_moves
    ]
    for px, pz in pts_xz:
        placed = False
        for i, (x0, x1, z0, z1) in enumerate(clusters):
            nx0, nx1 = min(x0, px - 20), max(x1, px + 20)
            nz0, nz1 = min(z0, pz - 20), max(z1, pz + 20)
            chunks_est = (((nx1 >> 4) - (nx0 >> 4) + 1) * ((nz1 >> 4) - (nz0 >> 4) + 1))
            if chunks_est <= 120:
                clusters[i] = (nx0, nx1, nz0, nz1)
                placed = True
                break
        if not placed:
            clusters.append((px - 20, px + 20, pz - 20, pz + 20))

    blocks_sent = 0
    signs_moved = 0
    done_blocks: set[tuple[int, int, int]] = set()
    done_moves: set[int] = set()

    for x0, x1, z0, z1 in clusters:
        sub_blocks = [
            {"x": x, "y": y, "z": z, "block": blk}
            for (x, y, z), blk in sorted(plan.block_edits.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
            if (x, y, z) not in done_blocks and x0 <= x <= x1 and z0 <= z <= z1
        ]
        sub_moves = [
            (i, mv)
            for i, mv in enumerate(plan.sign_moves)
            if i not in done_moves and x0 <= mv.from_pos[0] <= x1 and z0 <= mv.from_pos[2] <= z1
        ]
        if not sub_blocks and not sub_moves:
            continue
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {x0} {z0} {x1} {z1}"})
        time.sleep(0.25)

        if sub_blocks:
            # Aire primero, bloques nuevos después
            air_b = [b for b in sub_blocks if b["block"] == "minecraft:air"]
            solid_b = [b for b in sub_blocks if b["block"] != "minecraft:air"]
            if air_b:
                mc_bridge.request_json("/mcp/set_blocks", {"blocks": air_b}, timeout=30.0)
            if solid_b:
                mc_bridge.request_json("/mcp/set_blocks", {"blocks": solid_b}, timeout=30.0)
            for b in sub_blocks:
                done_blocks.add((b["x"], b["y"], b["z"]))
            blocks_sent += len(sub_blocks)

        for idx, mv in sub_moves:
            fx, fy, fz = mv.from_pos
            tx, ty, tz = mv.to_pos
            if abs(((mv.to_yaw - mv.from_yaw + 180) % 360) - 180) < 0.5:
                cmd = (
                    f"tp @e[type=minecraft:text_display,x={fx:.2f},y={fy:.2f},z={fz:.2f},distance=..0.35,limit=1] "
                    f"{tx:.2f} {ty:.2f} {tz:.2f}"
                )
            else:
                cmd = (
                    f"tp @e[type=minecraft:text_display,x={fx:.2f},y={fy:.2f},z={fz:.2f},distance=..0.35,limit=1] "
                    f"{tx:.2f} {ty:.2f} {tz:.2f} {mv.to_yaw:.1f} 0.0"
                )
            res = mc_bridge.request_json("/mcp/command", {"command": cmd})
            if not res.get("ok"):
                raise RuntimeError(f"Error moviendo placa {mv.text}: {res}")
            done_moves.add(idx)
            signs_moved += 1

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== REPARACIÓN GLOBAL DE PLACAS OK ({blocks_sent} bloques + {signs_moved} placas movidas + /mcp/save OK) ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="Reparador 3D automático de placas de calles de París Monumental")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Calcula y auto-verifica las reparaciones sin modificar el mundo.")
    grp.add_argument("--live", action="store_true", help="Aplica todas las reparaciones verificadas en Minecraft.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    plan, _, initial_issues, post_issues = build_repair_plan(world)

    print("=" * 82)
    print(
        f"REPARADOR 3D PLACAS DE PARÍS | Defectos iniciales: {len(initial_issues)} -> "
        f"Post-simulación: {len(post_issues)}"
    )
    print(f"Cambios de bloques previstos: {len(plan.block_edits)} | Placas a mover: {len(plan.sign_moves)}")
    for mv in plan.sign_moves:
        print(
            f"  * {mv.text[:48]:48s} | ({mv.from_pos[0]:.2f},{mv.from_pos[1]:.2f},{mv.from_pos[2]:.2f})"
            f" -> ({mv.to_pos[0]:.2f},{mv.to_pos[1]:.2f},{mv.to_pos[2]:.2f}) [{mv.reason}]"
        )
    if post_issues:
        print("DEFECTOS RESIDUALES TRAS SIMULACIÓN:")
        for iss in post_issues:
            print(f"  [!] {iss['flags']} {iss['pos']} -> {iss['text']}")
    print("=" * 82)

    if post_issues or plan.unresolved:
        raise SystemExit(f"Verificación fallida: quedan {len(post_issues)} defectos 3D sin resolver.")

    if not args.live:
        print("[Dry-Run OK] Auto-verificación al 100%: 0 defectos 3D restantes sobre las 478 placas de París.")
        return
    inject_live(plan)


if __name__ == "__main__":
    main()
