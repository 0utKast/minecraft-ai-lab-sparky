#!/usr/bin/env python3
"""
Despliegue Maestro Unificado en Vivo — Quartier 3: Palais-Royal (1er ARR.)
===========================================================================
Ejecuta de forma secuencial e íntegra toda la construcción y auditoría del Q3:
  En modo --dry-run (offline, sin Minecraft abierto):
    1. Verifica que existen todos los scripts, datos geoespaciales, medios, cronicones y
       que los 7 IDs están en audit_quartier.COMPLETE_HERO_IDS, media_catalog.json y placas_historia.json.
    2. Valida sintaxis Python de Fase A, Fase B y audit_quartier.
  En modo --live (requiere Minecraft + Sparky MC Bridge en http://127.0.0.1:8766):
    1. Comprueba /mcp/health.
    2. Ejecuta build_q03_palais_royal_phase_a.py --live (cobertura 100%, Jardin Palais-Royal,
       Cour d'Honneur / Colonnes de Buren, Comédie-Française, Place André-Malraux y carteles viarios).
    3. Ejecuta build_q03_palais_royal_phase_b.py --live (7 monumentos hero, 7 Pelles Starck,
       7 placas de fachada, 7 NPCs y /paris recargar + /mcp/save).
    4. Pausa 3s para flush y ejecuta audit_quartier.py --quartier 3 --save-dossier --render-map
       y audit_quartier.py --all-paris-signs.

Uso:
  python paris_notre_dame/deploy_q03_palais_royal_live.py --dry-run
  python paris_notre_dame/deploy_q03_palais_royal_live.py --live
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "minecraft_mcp"))

import audit_quartier as aq
import mc_bridge

Q3_IDS = [
    "hospice_quinze_vingts",
    "banque_de_france",
    "hotel_lully",
    "porte_saint_honore",
    "eglise_saint_roch",
    "mort_de_moliere",
    "olympe_de_gouges",
]


def _run_step(cmd: list[str], label: str) -> None:
    print(f"\n>>> [{label}] {' '.join(cmd)}", flush=True)
    res = subprocess.run(cmd, cwd=str(HERE.parent), check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Fallo en {label} (exit code {res.returncode})")


def verify_offline() -> int:
    print("=== DEPLOY Q3 PALAIS-ROYAL — DRY-RUN OFFLINE ===")
    required = [
        HERE / "build_q03_palais_royal_phase_a.py",
        HERE / "build_q03_palais_royal_phase_b.py",
        HERE / "audit_quartier.py",
        HERE / "chronicles" / "placas_historia.json",
        HERE / "media" / "media_catalog.json",
        HERE / "data" / "osm_q03_palais_royal_west.json",
        HERE / "data" / "osm_q03_palais_royal_east.json",
        HERE / "data" / "ign_bdtopo_q03_palais_royal_west.geojson",
        HERE / "data" / "ign_bdtopo_q03_palais_royal_east.geojson",
    ]
    for p in required:
        if not p.exists():
            raise FileNotFoundError(f"Falta archivo obligatorio: {p}")

    pl = json.loads((HERE / "chronicles" / "placas_historia.json").read_text(encoding="utf-8"))
    npc_ids = {n["id"] for n in pl.get("npcs", [])}
    tgt_ids = set(pl.get("stage_targets", {}).keys())
    cat_raw = json.loads((HERE / "media" / "media_catalog.json").read_text(encoding="utf-8"))
    cat_ids = {e["id"] for e in cat_raw.get("plaques", [])}

    # Verificar también audit_quartier.py contiene los 7 COMPLETE_HERO_IDS
    audit_src = (HERE / "audit_quartier.py").read_text(encoding="utf-8")
    for pid in Q3_IDS:
        assert pid in npc_ids, f"Falta NPC en placas_historia.json: {pid}"
        assert pid in tgt_ids, f"Falta stage_target en placas_historia.json: {pid}"
        assert pid in cat_ids, f"Falta media en media_catalog.json: {pid}"
        assert f'"{pid}"' in audit_src, f"Falta {pid} en audit_quartier.py COMPLETE_HERO_IDS"

    for pyf in ("build_q03_palais_royal_phase_a.py", "build_q03_palais_royal_phase_b.py", "audit_quartier.py"):
        _run_step([sys.executable, "-m", "py_compile", str(HERE / pyf)], f"py_compile {pyf}")

    # Smoke-test SNBT nativo en vivo (Pelles, placas de fachada, carteles Fase A y 7 NPCs)
    from build_history_plaque_scenes import build_pelle_starck_nbt
    from build_q02_halles_phase_a import _pelle_sign_nbt
    from build_q02_plaque7_caisse_vero_oratoire import _native_plaque_nbt
    from build_q03_palais_royal_phase_b import PELLE_SPECS, Q3PhaseBBuilder

    for sp in PELLE_SPECS:
        snbt_pelle = build_pelle_starck_nbt(sp["title"], "1er ARR.", sp["sub"], int(sp["yaw"]), scale=0.58)
        assert snbt_pelle.startswith("{") and "extra:[" in snbt_pelle
    snbt_plaque = _native_plaque_nbt("1er ARR. · HISTOIRE DE PARIS", "TITULO", "Sub", 180.0, scale=0.45, tag="t")
    snbt_sign = _pelle_sign_nbt("1er ARR.", "PLACE", "Sub", 0.0, scale=0.65)
    assert snbt_plaque.startswith("{") and snbt_sign.startswith("{")
    npc_cmds = Q3PhaseBBuilder()._npc_summon_cmds()
    assert len(npc_cmds) == 7 and all("CustomName:{text:" in cmd for _, cmd in npc_cmds)
    print(f"  [SNBT Smoke-Test] {len(PELLE_SPECS)} Pelles + placas + {len(npc_cmds)} NPCs OK")

    print("\n[OK] Despliegue Q3 Palais-Royal verificado al 100% en modo offline (--dry-run).")
    return 0


def deploy_live() -> int:
    print("=== DEPLOY Q3 PALAIS-ROYAL — DESPLIEGUE EN VIVO ===")
    health = mc_bridge.request_json("/mcp/health", timeout=8.0)
    if not health.get("ok"):
        raise RuntimeError(f"Sparky MC Bridge no está listo: {health}")
    print(f"  [Health] OK: {health}")

    _run_step([sys.executable, str(HERE / "build_q03_palais_royal_phase_a.py"), "--live"], "Fase A Q3 Live")
    _run_step([sys.executable, str(HERE / "build_q03_palais_royal_phase_b.py"), "--live"], "Fase B Q3 Live")

    print("\n  [Flush] Esperando 3s antes de auditar archivos Anvil guardados...")
    time.sleep(3.0)

    _run_step(
        [sys.executable, str(HERE / "audit_quartier.py"), "--quartier", "3", "--save-dossier", "--render-map"],
        "Auditoría Q3 + Dossier + Mapa",
    )
    _run_step(
        [sys.executable, str(HERE / "audit_quartier.py"), "--all-paris-signs"],
        "Auditoría Global Carteles 3D París",
    )
    print("\n[COMPLETADO] Quartier 3 (Palais-Royal) construido, inyectado y auditado al 100%.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Despliegue maestro Quartier 3 — Palais-Royal")
    ap.add_argument("--dry-run", action="store_true", help="Verifica integridad y sintaxis offline")
    ap.add_argument("--live", action="store_true", help="Ejecuta Fase A + Fase B + Auditoría en Minecraft en vivo")
    args = ap.parse_args()
    if not args.dry_run and not args.live:
        args.dry_run = True
    return deploy_live() if args.live else verify_offline()


if __name__ == "__main__":
    raise SystemExit(main())
