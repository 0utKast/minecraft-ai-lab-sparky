#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 7A: Marché aux Fleurs Reine Elizabeth II
y Place Louis Lépine (Allée Célestin Hennion, Île de la Cité).

Ubicación exacta anidada sin solapes entre Tribunal de Commerce (`X <= -309`)
y Fase 4A/3 (`X >= -242`), de `Quai de la Corse` (`Z=-312`) a `Rue de Lutèce` (`Z=-168`):
  - 6 pabellones Belle Époque de hierro verde y cristal abovedado (`IGN[224,225,226]`
    y simétricos a ambos lados de Allée Célestin Hennion).
  - Puestos de madera rebosantes de flores, faroles colgantes, arbolado y
    Fontaine Wallace verde en Place Louis Lépine (`(-269, 64, -195)`).
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import mc_bridge  # noqa: E402
from build_phase3_paris_surroundings import NON_SOLID  # noqa: E402
from build_phase6_cite_west import BLOCK_RGB as _P6_RGB, VALID_BLOCKS as _P6_VALID  # noqa: E402
from paris_coords import Y_PARVIS_TOP  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VALID_BLOCKS = _P6_VALID | {
    "minecraft:dark_prismarine",
    "minecraft:white_stained_glass",
    "minecraft:cornflower",
    "minecraft:oxeye_daisy",
    "minecraft:pink_tulip",
    "minecraft:flowering_azalea_leaves",
}

BLOCK_RGB = {
    **_P6_RGB,
    "minecraft:dark_prismarine": (48, 86, 72),
    "minecraft:white_stained_glass": (232, 240, 246),
    "minecraft:cornflower": (78, 128, 224),
    "minecraft:oxeye_daisy": (238, 238, 220),
    "minecraft:pink_tulip": (236, 134, 174),
    "minecraft:flowering_azalea_leaves": (106, 152, 74),
}

PREVIEW_PATH = PARIS_DIR / "phase7a_marche_fleurs_preview.png"

F7A_XMIN, F7A_XMAX = -306, -243
F7A_ZMIN, F7A_ZMAX = -312, -168

FLOWERS = (
    "minecraft:poppy",
    "minecraft:dandelion",
    "minecraft:azure_bluet",
    "minecraft:cornflower",
    "minecraft:oxeye_daisy",
    "minecraft:pink_tulip",
)

# 6 Pabellones de hierro y cristal sobre Allée Célestin Hennion (cubriendo IGN[224,225,226] y sus pares)
PAVILIONS = [
    ("Norte_Oeste", -295, -279, -304, -274),
    ("Norte_Este", -262, -246, -306, -274),
    ("Centro_Oeste", -295, -279, -268, -238),
    ("Centro_Este", -262, -246, -268, -238),
    ("Sur_Oeste", -295, -279, -232, -202),
    ("Sur_Este", -262, -246, -232, -202),
]


class Phase7AMarcheFleursBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque invalido: {block}")
        if not (F7A_XMIN <= x <= F7A_XMAX and F7A_ZMIN <= z <= F7A_ZMAX and 60 <= y <= 85):
            return
        pos = (int(x), int(y), int(z))
        self.waves.setdefault(wave, {})[pos] = block
        self.voxels[pos] = block

    def get_block(self, x: int, y: int, z: int) -> str:
        if (x, y, z) in self.voxels:
            return self.voxels[(x, y, z)]
        if y <= Y_PARVIS_TOP:
            return "minecraft:smooth_sandstone"
        return "minecraft:air"

    def build_all(self) -> dict[str, Any]:
        w1 = "Wave1_Suelo_Allée_y_Fontaine_Wallace"
        w2 = "Wave2_Pabellones_Belle_Epoque_y_Flores"

        # 1. Limpiar posibles volúmenes bajos previos en [F7A] (ej. extrusiones bajas IGN[224..226]) y pavimentar
        for x in range(F7A_XMIN, F7A_XMAX + 1):
            for z in range(F7A_ZMIN, F7A_ZMAX + 1):
                on_allee = -275 <= x <= -266
                on_cross = (-273 <= z <= -269) or (-237 <= z <= -233) or (-201 <= z <= -168)
                if on_allee or on_cross:
                    blk = "minecraft:end_stone_bricks" if (x in (-275, -266) or (x + z) % 8 == 0) else "minecraft:smooth_sandstone"
                else:
                    blk = "minecraft:cobblestone" if (x + z) % 2 else "minecraft:andesite"
                self.set_block(w1, x, Y_PARVIS_TOP, z, blk)
                for y in range(64, 76):
                    self.set_block(w1, x, y, z, "minecraft:air")

        # 2. Fontaine Wallace verde parisiense en Place Louis Lépine (`(-269, 64, -192)`)
        fx, fz = -270, -192
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                if abs(dx) + abs(dz) <= 2:
                    self.set_block(w1, fx + dx, Y_PARVIS_TOP, fz + dz, "minecraft:water" if abs(dx) + abs(dz) <= 1 else "minecraft:polished_andesite")
        for y in range(64, 68):
            self.set_block(w1, fx, y, fz, "minecraft:oxidized_copper" if y >= 66 else "minecraft:dark_prismarine")
        self.set_block(w1, fx, 68, fz, "minecraft:sea_lantern")

        # 3. Árboles en hilera sombreada por Place Louis Lépine y bordes del mercado
        for tx, tz in [(-288, -182), (-252, -182), (-301, -290), (-301, -252), (-301, -216), (-276, -290), (-265, -252), (-276, -216)]:
            self.set_block(w1, tx, Y_PARVIS_TOP, tz, "minecraft:grass_block")
            for y in range(64, 69):
                self.set_block(w1, tx, y, tz, "minecraft:oak_log")
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    for dy in (0, 1, 2):
                        if dx * dx + dz * dz + dy * dy <= 5 and not (dx == 0 and dz == 0 and dy == 0):
                            self.set_block(w1, tx + dx, 69 + dy, tz + dz, "minecraft:flowering_azalea_leaves" if (dx + dz + dy) % 3 == 0 else "minecraft:birch_leaves")

        # 4. Seis Pabellones Belle Époque de hierro verde, cristal translúcido y mesas florales
        for p_idx, (nm, x0, x1, z0, z1) in enumerate(PAVILIONS):
            xc = 0.5 * (x0 + x1)
            half_x = 0.5 * (x1 - x0)
            for x in range(x0, x1 + 1):
                for z in range(z0, z1 + 1):
                    self.set_block(w2, x, Y_PARVIS_TOP, z, "minecraft:polished_andesite" if (x + z) % 2 else "minecraft:smooth_sandstone")
                    on_col = (x in (x0, x1)) and (z in (z0, z1) or (z - z0) % 6 == 0)
                    on_front_frame = (z in (z0, z1)) and (x in (x0, x1) or abs(x - xc) >= 4.0)
                    # Cubierta bóveda acristalada + cerchas verdes (`Y=69..72`)
                    u = abs(x - xc) / max(1.0, half_x)
                    roof_y = int(round(69.0 + 3.0 * math.sqrt(max(0.0, 1.0 - u * u))))
                    on_truss = ((z - z0) % 6 == 0) or (x in (x0, x1)) or abs(x - xc) <= 0.6
                    self.set_block(w2, x, roof_y, z, "minecraft:oxidized_copper" if on_truss else ("minecraft:white_stained_glass" if (x + z) % 2 == 0 else "minecraft:light_blue_stained_glass"))

                    if on_col:
                        self.set_block(w2, x, 64, z, "minecraft:dark_prismarine")
                        for y in range(65, roof_y):
                            self.set_block(w2, x, y, z, "minecraft:iron_bars" if y < 68 else "minecraft:oxidized_copper")
                    elif on_front_frame:
                        self.set_block(w2, x, 68, z, "minecraft:dark_prismarine")

                    # Faroles cálidos colgando por el eje central de cada pabellón
                    if abs(x - xc) <= 0.5 and (z - z0) % 8 == 4:
                        self.set_block(w2, x, roof_y - 1, z, "minecraft:iron_bars")
                        self.set_block(w2, x, roof_y - 2, z, "minecraft:lantern")

                    # Bancos de exposición florales dejando pasillo central amplio (|x - xc| <= 2.4 libre)
                    in_stall = (x0 + 1 <= x <= x1 - 1) and (z0 + 2 <= z <= z1 - 2) and (2.6 <= abs(x - xc) <= half_x - 1.2) and ((z - z0) % 6 != 0)
                    if in_stall:
                        self.set_block(w2, x, 64, z, "minecraft:oak_planks" if (x + z) % 2 else "minecraft:spruce_trapdoor")
                        fl = FLOWERS[(x * 3 + z * 5 + p_idx) % len(FLOWERS)] if (x + z) % 4 else "minecraft:flowering_azalea_leaves"
                        self.set_block(w2, x, 65, z, fl)

        return {"total_voxels": len(self.voxels), "pavilions": len(PAVILIONS)}

    def _is_walkable_at(self, x: int, feet_y: int, z: int) -> bool:
        ground = self.get_block(x, feet_y - 1, z)
        h1 = self.get_block(x, feet_y, z)
        h2 = self.get_block(x, feet_y + 1, z)
        if ground in NON_SOLID:
            return False
        if h1 != "minecraft:air" or h2 != "minecraft:air":
            return False
        return True

    def verify_bfs_3d(self) -> tuple[bool, dict[str, Any]]:
        start = (-269, 64, -172)
        targets = {
            "Place_Louis_Lepine_Fontaine": (-268, 64, -196),
            "Allee_Celestin_Hennion": (-270, 64, -255),
            "Pabellon_Oeste_Flores": (-287, 64, -253),
            "Pabellon_Este_Flores": (-254, 64, -253),
        }
        visited: set[tuple[int, int, int]] = {start}
        q = deque([(start, 0)])
        found: dict[str, int] = {}
        lookup = {pos: nm for nm, pos in targets.items()}
        while q and len(found) < len(targets):
            (x, y, z), dist = q.popleft()
            if (x, y, z) in lookup and lookup[(x, y, z)] not in found:
                found[lookup[(x, y, z)]] = dist
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = x + dx, z + dz
                if not (F7A_XMIN <= nx <= F7A_XMAX and F7A_ZMIN <= nz <= F7A_ZMAX):
                    continue
                nxt = (nx, y, nz)
                if nxt not in visited and self._is_walkable_at(nx, y, nz):
                    visited.add(nxt)
                    q.append((nxt, dist + 1))
        return len(found) == len(targets), {
            "start": start,
            "targets": {nm: {"pos": pos, "reachable": nm in found, "steps": found.get(nm)} for nm, pos in targets.items()},
        }

    def generate_preview_png(self, bfs: dict[str, Any], counts: dict[str, Any]) -> Path:
        w_img, h_img = 1400, 960
        img = Image.new("RGB", (w_img, h_img), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 14)
        except Exception:
            f_hdr = f_sm = ImageFont.load_default()

        pw = F7A_XMAX - F7A_XMIN + 1
        ph = F7A_ZMAX - F7A_ZMIN + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (32, 36, 40)
        for z in range(F7A_ZMIN, F7A_ZMAX + 1):
            for x in range(F7A_XMIN, F7A_XMAX + 1):
                for y in range(76, 62, -1):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        top[z - F7A_ZMIN, x - F7A_XMIN] = BLOCK_RGB.get(blk, (180, 180, 180))
                        break
        top_im = Image.fromarray(top).resize((pw * 5, ph * 5), Image.Resampling.NEAREST)
        img.paste(top_im, (40, 90))
        draw.rectangle([38, 88, 40 + top_im.width + 2, 90 + top_im.height + 2], outline=(102, 224, 255), width=2)
        for nm, info in bfs["targets"].items():
            tx, _, tz = info["pos"]
            cx_d = 40 + (tx - F7A_XMIN) * 5
            cy_d = 90 + (tz - F7A_ZMIN) * 5
            col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
            draw.ellipse([cx_d - 6, cy_d - 6, cx_d + 6, cy_d + 6], fill=col, outline=(0, 0, 0), width=1)
            draw.text((cx_d + 8, cy_d - 7), nm, fill=(245, 250, 255), font=f_sm)

        # Corte transversal de un pabellón Belle Époque (Z=-253)
        sx0, sx1, sy0, sy1 = F7A_XMIN, F7A_XMAX, 62, 76
        sec = np.zeros((sy1 - sy0 + 1, sx1 - sx0 + 1, 3), dtype=np.uint8)
        sec[:, :] = (18, 26, 38)
        for x in range(sx0, sx1 + 1):
            for y in range(sy0, sy1 + 1):
                blk = self.get_block(x, y, -253)
                if blk != "minecraft:air":
                    sec[sy1 - y, x - sx0] = BLOCK_RGB.get(blk, (190, 190, 190))
        sec_im = Image.fromarray(sec).resize(((sx1 - sx0 + 1) * 12, (sy1 - sy0 + 1) * 12), Image.Resampling.NEAREST)
        rx = 40 + top_im.width + 50
        img.paste(sec_im, (rx, 200))
        draw.rectangle([rx - 2, 198, rx + sec_im.width + 2, 200 + sec_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((rx, 174), "Corte Z=-253: Pabellón Oeste | Allée Célestin Hennion | Pabellón Este", fill=(245, 210, 120), font=f_sm)

        draw.text((40, 20), f"PARIS MONUMENTAL (1.5:1) — FASE 7A: MARCHÉ AUX FLEURS REINE ELIZABETH II ({counts['pavilions']} Pabellones, {counts['total_voxels']:,} bl)", fill=(248, 232, 182), font=f_hdr)
        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase7AMarcheFleursBuilder, batch_size: int = 16384) -> int:
    mc_bridge.request_json("/mcp/health")
    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    mc_bridge.request_json("/mcp/command", {"command": f"forceload add {F7A_XMIN} {F7A_ZMIN} {F7A_XMAX} {F7A_ZMAX}"})
    time.sleep(0.45)

    total_sent = 0
    for wname in ("Wave1_Suelo_Allée_y_Fontaine_Wallace", "Wave2_Pabellones_Belle_Epoque_y_Flores"):
        items = sorted(builder.waves.get(wname, {}).items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
        for i in range(0, len(payload), batch_size):
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=45.0)
        total_sent += len(payload)
        print(f"  [LIVE Fase 7A] {wname}: {len(payload):,} bloques")

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Fallo /mcp/save al final de Fase 7A: {save_res}")
    print(f"=== FASE 7A COMPLETADA EN VIVO: {total_sent:,} bloques + /mcp/save FLUSH OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 7A: Marché aux Fleurs.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true")
    grp.add_argument("--live", action="store_true")
    args = parser.parse_args()

    builder = Phase7AMarcheFleursBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)
    print("=" * 80)
    print(f"FASE 7A OFFLINE VALIDADA | Pabellones: {counts['pavilions']} | Vóxeles: {counts['total_voxels']:,} | Preview: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:30s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)
    if not all_ok:
        raise RuntimeError("Fallo BFS 3D en Fase 7A.")
    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
