#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Quartier 2 (Halles) Fase B · Bloque 6:
  Placas #1 «Rue Saint-Honoré» & #10 «Rue de la Ferronnerie»

Incluye:
  1. Wave0_Clear_Honore_Ferronnerie:
     - Despeja exclusivamente los parvis seguros y las fachadas frontales a remodelar en
       Rue Saint-Honoré (X=-945..-936, Z=-966..-960) y Rue de la Ferronnerie
       (X=-636..-614, Z=-991..-987), protegiendo los carteles callejeros existentes.
  2. Wave1_Rue_Saint_Honore:
     - Reconstrucción de la fachada clásica del «65 Rue Saint-Honoré · La Croisée de Paris»
       con bajos comerciales de madera noble y cristal, orden clásico con pilastras y balcones
       de hierro forjado, cubierta parisiense abuhardillada en pizarra, pavimento urbano,
       4 farolas Oudry, 2 bancos Davioud, Pelle Starck en (-942, 64, -974) y placa de fachada.
  3. Wave2_Rue_de_la_Ferronnerie:
     - Fachada continua de piedra caliza de 1669 «Maisons des Charniers des Innocents» con
       arcadas abiertas y pasaje abovedado de Rue Sainte-Opportune hacia Fontaine des Innocents,
       medallón dorado de Enrique IV (14 de mayo de 1610) en (-626, 63, -980), pavimento
       adoquinado, 4 farolas Oudry, 3 bancos Davioud, Pelle Starck en (-622, 64, -983) y
       placa monumental adosada. En --live, invoca a Nicolas Delamare y al Duc de Sully.

Uso:
  python paris_notre_dame/build_q02_plaque6_honore_ferronnerie.py --dry-run
  python paris_notre_dame/build_q02_plaque6_honore_ferronnerie.py --live
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
ELEVATIONS_PNG = PARIS_DIR / "q02_plaque6_honore_ferronnerie_elevations.png"
ISO_3D_PNG = PARIS_DIR / "q02_plaque6_honore_ferronnerie_iso_3d.png"

sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import audit_quartier as aq  # noqa: E402
import mc_bridge  # noqa: E402
from build_chatelet_hero_upgrade import BLOCK_RGB as _HERO_RGB, NON_SOLID_SET, VALID_BASE_BLOCKS, base_block_id  # noqa: E402
from build_history_plaque_scenes import STARCK_BG, _snbt_str, add_pelle_blocks, build_pelle_starck_nbt  # noqa: E402
from fix_paris_street_signs import OverlayWorld  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VALID_BLOCKS = VALID_BASE_BLOCKS | {
    "minecraft:stone",
    "minecraft:andesite",
    "minecraft:polished_andesite",
    "minecraft:smooth_stone",
    "minecraft:smooth_stone_slab",
    "minecraft:sandstone",
    "minecraft:cut_sandstone",
    "minecraft:cut_sandstone_slab",
    "minecraft:chiseled_sandstone",
    "minecraft:smooth_sandstone",
    "minecraft:smooth_sandstone_slab",
    "minecraft:smooth_sandstone_stairs",
    "minecraft:sandstone_stairs",
    "minecraft:quartz_pillar",
    "minecraft:smooth_quartz",
    "minecraft:polished_deepslate",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_brick_wall",
    "minecraft:deepslate_tiles",
    "minecraft:gray_concrete",
    "minecraft:dark_prismarine",
    "minecraft:dark_oak_planks",
    "minecraft:dark_oak_stairs",
    "minecraft:iron_bars",
    "minecraft:copper_block",
    "minecraft:gold_block",
    "minecraft:waxed_oxidized_copper",
    "minecraft:light_blue_stained_glass",
    "minecraft:cyan_stained_glass",
    "minecraft:lantern",
}

BLOCK_RGB: dict[str, tuple[int, int, int]] = dict(_HERO_RGB)
BLOCK_RGB.update(
    {
        "minecraft:andesite": (132, 134, 136),
        "minecraft:polished_andesite": (146, 148, 150),
        "minecraft:cut_sandstone": (219, 206, 168),
        "minecraft:cut_sandstone_slab": (219, 206, 168),
        "minecraft:chiseled_sandstone": (212, 198, 156),
        "minecraft:smooth_sandstone": (224, 212, 174),
        "minecraft:smooth_sandstone_slab": (224, 212, 174),
        "minecraft:smooth_sandstone_stairs": (224, 212, 174),
        "minecraft:sandstone_stairs": (219, 206, 168),
        "minecraft:quartz_pillar": (236, 232, 224),
        "minecraft:smooth_quartz": (240, 236, 228),
        "minecraft:polished_deepslate": (68, 72, 78),
        "minecraft:deepslate_bricks": (62, 65, 72),
        "minecraft:deepslate_brick_wall": (62, 65, 72),
        "minecraft:deepslate_tiles": (54, 57, 63),
        "minecraft:gray_concrete": (70, 74, 80),
        "minecraft:dark_prismarine": (48, 92, 82),
        "minecraft:dark_oak_planks": (74, 50, 32),
        "minecraft:dark_oak_stairs": (76, 52, 34),
        "minecraft:iron_bars": (92, 98, 108),
        "minecraft:copper_block": (186, 106, 74),
        "minecraft:gold_block": (236, 196, 62),
        "minecraft:waxed_oxidized_copper": (82, 154, 132),
        "minecraft:light_blue_stained_glass": (142, 192, 224),
        "minecraft:cyan_stained_glass": (96, 154, 172),
        "minecraft:lantern": (246, 214, 120),
    }
)


def _native_plaque_nbt(header: str, title: str, subtitle: str, yaw_deg: float, scale: float = 0.45, tag: str = "paris_honore_ferronnerie_hero") -> str:
    parts = [
        f'{{text:{_snbt_str(header + chr(10))},color:"#F5C85C",bold:1b}}',
        f'{{text:{_snbt_str(title)},color:"white",bold:1b}}',
    ]
    if subtitle:
        parts.append(f'{{text:{_snbt_str(chr(10) + subtitle)},color:"#D4DCE4",bold:0b}}')
    extra_snbt = ",".join(parts)
    return (
        f'{{text:{{text:"",extra:[{extra_snbt}]}},billboard:"fixed",alignment:"center",'
        f'line_width:190,background:{STARCK_BG},brightness:{{block:15,sky:15}},'
        f'shadow:0b,see_through:0b,view_range:0.80f,Rotation:[{yaw_deg:.1f}f,0.0f],'
        f'Tags:["{tag}"],transformation:{{left_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],'
        f'right_rotation:[0f,0f,0f,1f],scale:[{scale:.2f}f,{scale:.2f}f,{scale:.2f}f]}}}}'
    )


class HonoreFerronnerieBuilder:
    """Construye los entornos 3D de #1 Rue Saint-Honoré y #10 Rue de la Ferronnerie."""

    def __init__(self, world: aq.AnvilWorld) -> None:
        self.world = world
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.current_wave = "Wave0_Clear_Honore_Ferronnerie"
        self.display_entities: list[dict[str, Any]] = []
        self.bbox_sh = (-952, -932, -984, -956)
        self.bbox_fe = (-642, -570, -1056, -974)
        self.bbox_fe_plot = (-640, -610, -1012, -974)
        self.protected_signs: list[tuple[int, int]] = [
            (-943, -970),
            (-631, -983),
            (-646, -999),
        ]

    def set_block(self, x: int, y: int, z: int, blk: str) -> None:
        if y >= 64 and any(abs(x - sx) <= 2 and abs(z - sz) <= 2 for sx, sz in self.protected_signs):
            return
        if blk != "minecraft:air" and base_block_id(blk) not in VALID_BLOCKS:
            raise ValueError(f"Bloque no permitido: {blk}")
        pt = (int(x), int(y), int(z))
        self.voxels[pt] = blk
        self.waves.setdefault(self.current_wave, {})[pt] = blk

    def fill_box(self, x0: int, y0: int, z0: int, x1: int, y1: int, z1: int, blk: str) -> None:
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                for z in range(min(z0, z1), max(z0, z1) + 1):
                    self.set_block(x, y, z, blk)

    # ------------------------------------------------------------------
    # WAVE 0: Limpiar parvis y fachadas puntuales sin tocar casas vecinas
    # ------------------------------------------------------------------
    def build_wave0_clear(self) -> None:
        self.current_wave = "Wave0_Clear_Honore_Ferronnerie"
        # Saint-Honoré: acera segura (-946..-934, -982..-971) y fachada frontal (-945..-935, -966..-959)
        for x in range(-946, -933):
            for z in range(-982, -970):
                for y in range(64, 72):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")
        for x in range(-945, -934):
            for z in range(-968, -958):
                ymax = 72 if z <= -967 else 92
                for y in range(64, ymax):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")

        # Ferronnerie: calzada/acera (-637..-613, -992..-975) y pasaje abovedado Sainte-Opportune (-629..-623, -1009..-992, Y=64..70)
        for x in range(-637, -613):
            for z in range(-992, -974):
                ymax = 92 if z <= -987 else 72
                for y in range(64, ymax):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")
        for x in range(-629, -622):
            for z in range(-1009, -991):
                for y in range(64, 71):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")

    # ------------------------------------------------------------------
    # WAVE 1: #1 Rue Saint-Honoré (65 Rue Saint-Honoré · La Croisée de Paris)
    # ------------------------------------------------------------------
    def build_wave1_saint_honore(self) -> None:
        self.current_wave = "Wave1_Rue_Saint_Honore"

        # 1) Pavimento en abanico / acera del Carrefour des Bourdonnais
        for x in range(-948, -933):
            for z in range(-983, -966):
                if z >= -969 and x <= -946:
                    continue
                self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")

        # 2) Fachada histórica 65 Rue Saint-Honoré (x=-945..-935, z=-966..-959, Y=64..86)
        for x in range(-945, -934):
            for z in range(-966, -958):
                self.set_block(x, 63, z, "minecraft:smooth_sandstone")
                is_front = (z == -966)
                is_side = x in (-945, -935) or z == -959
                if not (is_front or is_side):
                    self.set_block(x, 82, z, "minecraft:deepslate_tiles")
                    continue
                is_bay = (x - (-944)) % 3 != 0 and -944 <= x <= -936
                for y in range(64, 83):
                    ry = y - 64
                    if ry in (0, 5, 11, 16, 17):
                        self.set_block(x, y, z, "minecraft:cut_sandstone" if ry != 16 else "minecraft:chiseled_sandstone")
                    elif 1 <= ry <= 4:
                        # Bajos comerciales antiguos (madera oscura / verde parisiense + escaparates)
                        if is_front and is_bay:
                            self.set_block(x, y, z, "minecraft:light_blue_stained_glass" if ry >= 2 else "minecraft:dark_prismarine")
                        else:
                            self.set_block(x, y, z, "minecraft:dark_oak_planks")
                    elif 6 <= ry <= 10 or 12 <= ry <= 15:
                        if is_front and is_bay and (ry in (7, 8, 9, 13, 14)):
                            self.set_block(x, y, z, "minecraft:cyan_stained_glass")
                        elif not is_bay and is_front:
                            self.set_block(x, y, z, "minecraft:quartz_pillar")
                        else:
                            self.set_block(x, y, z, "minecraft:smooth_sandstone")
                    else:
                        self.set_block(x, y, z, "minecraft:deepslate_tiles")
                # Balcones de hierro forjado en plantas nobles + farol de fachada
                if is_front and is_bay:
                    self.set_block(x, 70, -967, "minecraft:iron_bars")
                    self.set_block(x, 76, -967, "minecraft:iron_bars")
                # Cubierta abuhardillada parisiense en pizarra + cobre (Y=82..86)
                roof_h = 86 - max(0, abs(z - (-963)) - 1)
                for y in range(82, roof_h + 1):
                    blk = "minecraft:waxed_oxidized_copper" if y == 86 and z == -963 else "minecraft:deepslate_tiles"
                    if is_front and z == -966 and is_bay and y == 83:
                        blk = "minecraft:cyan_stained_glass"
                    self.set_block(x, y, z, blk)

        # 3) 4 Farolas Oudry y 2 Bancos Davioud en el parvis norte
        for lx, lz in [(-945, -979), (-936, -979), (-945, -972), (-936, -971)]:
            self.set_block(lx, 64, lz, "minecraft:polished_deepslate")
            self.set_block(lx, 65, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 66, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 67, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 68, lz, "minecraft:lantern")
        for bx, bz, face in [(-938, -978, "south"), (-944, -976, "east")]:
            for off in (-1, 0, 1):
                tx = bx + (off if face in ("north", "south") else 0)
                tz = bz + (off if face in ("east", "west") else 0)
                self.set_block(tx, 64, tz, f"minecraft:dark_oak_stairs[facing={face}]")

        # 4) Pelle Starck oficial #1 «RUE SAINT-HONORÉ» en (-942, 64, -974) mirando al norte (yaw=180)
        px, py, pz = -942, 64, -974
        p_blocks: dict[tuple[int, int, int], str] = {}
        add_pelle_blocks(p_blocks, px, py, pz)
        for pt, blk in p_blocks.items():
            self.set_block(pt[0], pt[1], pt[2], blk)
        self.fill_box(px - 1, py + 4, pz - 1, px + 1, py + 5, pz + 1, "minecraft:air")
        self.set_block(px, py + 3, pz, "minecraft:gray_concrete")
        self.set_block(px, py + 4, pz, "minecraft:smooth_stone_slab")
        self.display_entities.append(
            {
                "kind": "pelle",
                "title": "RUE SAINT-HONORÉ",
                "full_text": "HISTOIRE DE PARIS · 1er ARR.\nRUE SAINT-HONORÉ\n65 rue Saint-Honoré · La Croisée de Paris (XIIe s.)",
                "x": px + 0.50,
                "y": py + 3.45,
                "z": pz - 0.06,
                "yaw": 180.0,
                "scale": 0.80,
                "nbt": build_pelle_starck_nbt(
                    "RUE SAINT-HONORÉ",
                    "1er ARR.",
                    "65 rue Saint-Honoré · La Croisée de Paris (XIIe s.)",
                    180,
                    scale=0.80,
                ),
            }
        )

        # 5) Placa monumental de fachada (respaldo macizo x=-942..-940, z=-966, frente en z=-966.06)
        self.fill_box(-942, 64, -966, -940, 70, -966, "minecraft:smooth_sandstone")
        self.fill_box(-942, 64, -968, -940, 70, -967, "minecraft:air")
        self.display_entities.append(
            {
                "kind": "facade",
                "title": "RUE SAINT-HONORÉ · XIIe s.",
                "full_text": "LA CROISÉE DE PARIS · XIIe–XVIIe s.\nRUE SAINT-HONORÉ\n65 Rue Saint-Honoré · Quartier des Halles",
                "x": -940.50,
                "y": 67.15,
                "z": -966.06,
                "yaw": 180.0,
                "scale": 0.45,
                "nbt": _native_plaque_nbt(
                    "LA CROISÉE DE PARIS · XIIe–XVIIe s.",
                    "RUE SAINT-HONORÉ",
                    "65 Rue Saint-Honoré · Quartier des Halles",
                    yaw_deg=180.0,
                    scale=0.45,
                ),
            }
        )

    # ------------------------------------------------------------------
    # WAVE 2: #10 Rue de la Ferronnerie (Arcadas Charniers 1669, Pasaje & Henri IV 1610)
    # ------------------------------------------------------------------
    def build_wave2_ferronnerie(self) -> None:
        self.current_wave = "Wave2_Rue_de_la_Ferronnerie"

        # 1) Pavimento adoquinado continuo de Rue de la Ferronnerie + salida norte hacia Rue des Innocents
        for x in range(-637, -613):
            for z in range(-986, -974):
                self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")
        for x in range(-629, -622):
            for z in range(-1010, -986):
                self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")

        # Medallón Conmemorativo de Enrique IV (14 de mayo de 1610) incrustado en (-626, 63, -980)
        hx, hz = -626, -980
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                if abs(dx) + abs(dz) > 3:
                    continue
                blk = (
                    "minecraft:gold_block"
                    if (dx == 0 and dz == 0)
                    else ("minecraft:copper_block" if abs(dx) <= 1 and abs(dz) <= 1 else "minecraft:polished_deepslate")
                )
                self.set_block(hx + dx, 63, hz + dz, blk)

        # 2) Plantas superiores de 1669 «Maisons des Charniers des Innocents» (Y=71..86) + pilares y arcadas abiertas (Y=64..70)
        for x in range(-637, -613):
            for z in range(-992, -986):
                self.set_block(x, 63, z, "minecraft:smooth_sandstone")
                is_front = (z == -987)
                is_side = x in (-637, -614) or z == -992
                if is_front or is_side:
                    is_arch_top = ((x - (-636)) % 4 in (1, 2)) and (-636 <= x <= -615)
                    for y in range(71, 83):
                        ry = y - 64
                        if ry in (12, 17):
                            self.set_block(x, y, z, "minecraft:chiseled_sandstone" if ry == 17 else "minecraft:cut_sandstone")
                        elif 7 <= ry <= 16:
                            if is_front and is_arch_top and (ry in (8, 9, 10, 14, 15)):
                                self.set_block(x, y, z, "minecraft:cyan_stained_glass")
                            elif not is_arch_top and is_front:
                                self.set_block(x, y, z, "minecraft:quartz_pillar")
                            else:
                                self.set_block(x, y, z, "minecraft:smooth_sandstone")
                        else:
                            self.set_block(x, y, z, "minecraft:deepslate_tiles")
                    if is_front and is_arch_top and x not in (-619, -618, -617):
                        self.set_block(x, 71, -986, "minecraft:iron_bars")
                        self.set_block(x, 77, -986, "minecraft:iron_bars")
                else:
                    self.set_block(x, 70, z, "minecraft:smooth_sandstone")
                    self.set_block(x, 82, z, "minecraft:deepslate_tiles")
                roof_h = 86 - max(0, abs(z - (-990)) - 1)
                is_dormer = ((x - (-636)) % 4 in (1, 2)) and (-636 <= x <= -615)
                for y in range(82, roof_h + 1):
                    blk = "minecraft:waxed_oxidized_copper" if (y == 86 and z == -990) else "minecraft:deepslate_tiles"
                    if is_front and z == -987 and is_dormer and y == 83:
                        blk = "minecraft:cyan_stained_glass"
                    self.set_block(x, y, z, blk)

        # 2b) Bajos porticados históricos de los Charniers (x=-637..-613, z=-991..-987, Y=64..70)
        # Escaparates remetidos al fondo de la galería (z=-990) fuera del pasaje central
        for x in range(-637, -613):
            if -629 <= x <= -623:
                continue
            for y in range(64, 71):
                if y == 64:
                    self.set_block(x, y, -990, "minecraft:dark_oak_planks")
                elif 65 <= y <= 67 and x not in (-637, -633, -629, -623, -619, -618, -617, -613):
                    self.set_block(x, y, -990, "minecraft:light_blue_stained_glass")
                else:
                    self.set_block(x, y, -990, "minecraft:cut_sandstone")

        # Techo abovedado continuo de la galería oeste y este (Y=69..70) + faroles colgantes
        for x in range(-637, -613):
            for z in (-989, -988, -987):
                self.set_block(x, 70, z, "minecraft:cut_sandstone" if z == -987 else "minecraft:smooth_sandstone")
        for gx, gx1 in ((-636, -634), (-632, -630), (-622, -620), (-616, -614)):
            self.fill_box(gx, 64, -989, gx1, 68, -987, "minecraft:air")
            self.fill_box(gx, 69, -989, gx1, 69, -987, "minecraft:smooth_sandstone")
            # Enjutas del arco de piedra en z=-987 (Y=68)
            self.set_block(gx, 68, -987, "minecraft:smooth_sandstone_stairs[facing=west,half=top]")
            self.set_block(gx1, 68, -987, "minecraft:smooth_sandstone_stairs[facing=east,half=top]")
            self.set_block((gx + gx1) // 2, 68, -988, "minecraft:lantern[hanging=true]")

        # Pilares macizos de piedra caliza entre arcos (z=-987) y refuerzo en z=-988..-989
        for px_pier in (-637, -633, -629, -623, -619, -618, -617, -613):
            for y in range(64, 71):
                blk = "minecraft:chiseled_sandstone" if y == 69 else "minecraft:cut_sandstone"
                self.set_block(px_pier, y, -987, blk)
            if px_pier in (-637, -629, -623, -613):
                for y in range(64, 71):
                    self.set_block(px_pier, y, -988, "minecraft:smooth_sandstone")
                    self.set_block(px_pier, y, -989, "minecraft:smooth_sandstone")

        # 2c) Pasaje abovedado transitable «Rue Sainte-Opportune / Charniers -> Fontaine des Innocents»
        # Caja libre de 5 bloques de ancho (x=-628..-624) atravesando el edificio desde z=-986 hasta z=-1009 (Y=64..70)
        self.fill_box(-628, 64, -1009, -624, 69, -986, "minecraft:air")
        for z in range(-1007, -986):
            for y in range(64, 71):
                if y == 70:
                    for x in range(-629, -622):
                        self.set_block(x, y, z, "minecraft:smooth_sandstone")
                elif z >= -1006:
                    # Muros laterales de sillería del túnel respetando las plantas superiores (Y>=71)
                    self.set_block(-629, y, z, "minecraft:cut_sandstone" if y in (64, 68, 69) else "minecraft:smooth_sandstone")
                    self.set_block(-623, y, z, "minecraft:cut_sandstone" if y in (64, 68, 69) else "minecraft:smooth_sandstone")

        # Arcos fajones de piedra y bóveda con clave cada 4 bloques dentro del pasaje (sin bloquear el paso Y=64..67)
        for rz in (-987, -991, -995, -999, -1003, -1006):
            self.set_block(-628, 69, rz, "minecraft:cut_sandstone")
            self.set_block(-627, 69, rz, "minecraft:smooth_sandstone_stairs[facing=west,half=top]")
            self.set_block(-626, 69, rz, "minecraft:cut_sandstone")
            self.set_block(-625, 69, rz, "minecraft:smooth_sandstone_stairs[facing=east,half=top]")
            self.set_block(-624, 69, rz, "minecraft:cut_sandstone")
            self.set_block(-628, 68, rz, "minecraft:smooth_sandstone_stairs[facing=west,half=top]")
            self.set_block(-624, 68, rz, "minecraft:smooth_sandstone_stairs[facing=east,half=top]")
            if rz in (-987, -1006):
                self.set_block(-626, 70, rz, "minecraft:chiseled_sandstone")
        for lz in (-989, -993, -997, -1001, -1005):
            self.set_block(-626, 68 if lz == -1005 else 69, lz, "minecraft:lantern[hanging=true]")

        # Despeje seguro en ambos extremos del túnel para vista directa a Rue des Innocents y Henri IV
        self.fill_box(-628, 64, -1009, -624, 67, -1006, "minecraft:air")

        # 3) 4 Farolas Oudry y 3 Bancos Davioud sobre Rue de la Ferronnerie
        for lx, lz in [(-634, -984), (-614, -984), (-634, -977), (-614, -977)]:
            self.set_block(lx, 64, lz, "minecraft:polished_deepslate")
            self.set_block(lx, 65, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 66, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 67, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 68, lz, "minecraft:lantern")
        for bx, bz, face in [(-631, -977, "north"), (-620, -977, "north"), (-614, -981, "west")]:
            for off in (-1, 0, 1):
                tx = bx + (off if face in ("north", "south") else 0)
                tz = bz + (off if face in ("east", "west") else 0)
                self.set_block(tx, 64, tz, f"minecraft:dark_oak_stairs[facing={face}]")

        # 4) Pelle Starck oficial #10 «RUE DE LA FERRONNERIE» junto al pilar este del arco en (-622, 64, -983)
        px, py, pz = -622, 64, -983
        p_blocks: dict[tuple[int, int, int], str] = {}
        add_pelle_blocks(p_blocks, px, py, pz)
        for pt, blk in p_blocks.items():
            self.set_block(pt[0], pt[1], pt[2], blk)
        self.fill_box(px - 1, py + 4, pz - 1, px + 1, py + 5, pz + 1, "minecraft:air")
        self.set_block(px, py + 3, pz, "minecraft:gray_concrete")
        self.set_block(px, py + 4, pz, "minecraft:smooth_stone_slab")
        self.display_entities.append(
            {
                "kind": "pelle",
                "title": "RUE DE LA FERRONNERIE",
                "full_text": "HISTOIRE DE PARIS · 1er ARR.\nRUE DE LA FERRONNERIE\n14 mai 1610 · Henri IV · Arcades & Passage Charniers",
                "x": px + 0.50,
                "y": py + 3.45,
                "z": pz + 1.06,
                "yaw": 0.0,
                "scale": 0.80,
                "nbt": build_pelle_starck_nbt(
                    "RUE DE LA FERRONNERIE",
                    "1er ARR.",
                    "14 mai 1610 · Henri IV · Arcades & Passage Charniers",
                    0,
                    scale=0.80,
                ),
            }
        )

        # 5) Placa monumental de fachada sobre el pilar macizo este (x=-619..-617, z=-987, frente en z=-985.94)
        self.fill_box(-619, 64, -987, -617, 70, -987, "minecraft:smooth_sandstone")
        self.fill_box(-619, 64, -986, -617, 70, -985, "minecraft:air")
        self.display_entities.append(
            {
                "kind": "facade",
                "title": "14 MAI 1610 · HENRI IV",
                "full_text": "CHARNIERS · 1669\n14 MAI 1610 · HENRI IV\nN.º 11 Ferronnerie · Passage Innocents",
                "x": -617.50,
                "y": 67.15,
                "z": -985.94,
                "yaw": 0.0,
                "scale": 0.45,
                "nbt": _native_plaque_nbt(
                    "CHARNIERS · 1669",
                    "14 MAI 1610 · HENRI IV",
                    "N.º 11 Ferronnerie · Passage Innocents",
                    yaw_deg=0.0,
                    scale=0.45,
                ),
            }
        )

    def build_all(self) -> dict[str, int]:
        self.build_wave0_clear()
        self.build_wave1_saint_honore()
        self.build_wave2_ferronnerie()
        return {
            "total_voxels": len(self.voxels),
            "displays": len(self.display_entities),
        }

    # ------------------------------------------------------------------
    # Validación 3D offline: Doble BFS peatonal + auditoría 3D
    # ------------------------------------------------------------------
    def _build_overlay(self) -> OverlayWorld:
        ov = OverlayWorld(self.world)
        for (x, y, z), blk in self.voxels.items():
            ov.set_block(x, y, z, base_block_id(blk))
        return ov

    def _run_bfs(self, ov: OverlayWorld, start: tuple[int, int, int], bbox: tuple[int, int, int, int]) -> dict[tuple[int, int, int], int]:
        def walkable(x: int, y: int, z: int) -> bool:
            below = base_block_id(ov.get_block(x, y - 1, z))
            b0 = base_block_id(ov.get_block(x, y, z))
            b1 = base_block_id(ov.get_block(x, y + 1, z))
            return below not in NON_SOLID_SET and b0 in NON_SOLID_SET and b1 in NON_SOLID_SET

        visited: dict[tuple[int, int, int], int] = {}
        if walkable(*start):
            q: deque[tuple[int, int, int]] = deque([start])
            visited[start] = 0
            while q:
                cx, cy, cz = q.popleft()
                d = visited[(cx, cy, cz)]
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, nz = cx + dx, cz + dz
                    if not (bbox[0] <= nx <= bbox[1] and bbox[2] <= nz <= bbox[3]):
                        continue
                    for dy in (0, 1, -1):
                        ny = cy + dy
                        if 62 <= ny <= 67 and (nx, ny, nz) not in visited and walkable(nx, ny, nz):
                            visited[(nx, ny, nz)] = d + 1
                            q.append((nx, ny, nz))
                            break
        return visited

    def verify_walkability(self, ov: OverlayWorld) -> tuple[bool, dict[str, Any]]:
        vis_sh = self._run_bfs(ov, (-943, 64, -979), self.bbox_sh)
        vis_fe = self._run_bfs(ov, (-627, 64, -979), self.bbox_fe)

        specs = [
            ("sh_spawn_tp", vis_sh, (-943, 64, -979), 0),
            ("sh_pelle", vis_sh, (-942, 64, -974), 3),
            ("sh_npc_delamare", vis_sh, (-940, 64, -975), 0),
            ("sh_fachada_65", vis_sh, (-941, 64, -968), 2),
            ("fe_spawn_tp", vis_fe, (-627, 64, -979), 0),
            ("fe_medallon_1610", vis_fe, (-626, 64, -980), 0),
            ("fe_pelle", vis_fe, (-622, 64, -983), 3),
            ("fe_npc_sully", vis_fe, (-621, 64, -983), 0),
            ("fe_arcade_west", vis_fe, (-635, 64, -988), 0),
            ("fe_arcade_east", vis_fe, (-621, 64, -988), 0),
            ("fe_passage_mid", vis_fe, (-626, 64, -996), 0),
            ("fe_passage_north", vis_fe, (-626, 64, -1009), 0),
            ("fe_fontaine_innocents", vis_fe, (-577, 64, -1048), 2),
        ]
        res: dict[str, Any] = {}
        all_ok = True
        for name, visited, tgt, radius in specs:
            best = None
            for ox in range(-radius, radius + 1):
                for oz in range(-radius, radius + 1):
                    cand = (tgt[0] + ox, tgt[1], tgt[2] + oz)
                    if cand in visited and (best is None or visited[cand] < best):
                        best = visited[cand]
            ok = best is not None
            if not ok:
                all_ok = False
            res[name] = {"ok": ok, "pos": tgt, "steps": best}
        return all_ok, res

    def verify_3d_signs(self, ov: OverlayWorld) -> tuple[bool, list[dict[str, Any]]]:
        issues: list[dict[str, Any]] = []
        for d in self.display_entities:
            txt_full = d.get("full_text", d["title"])
            sim = {
                "id": "minecraft:text_display",
                "Pos": [d["x"], d["y"], d["z"]],
                "Rotation": [d["yaw"], 0.0],
                "text": {"text": "", "extra": [{"text": txt_full, "color": "white", "bold": 1}]},
                "Tags": ["paris_honore_ferronnerie_hero"],
                "transformation": {"scale": [d["scale"]] * 3},
            }
            flags = aq.audit_single_text_display_3d(ov, sim).get("flags", [])
            if flags:
                issues.append({"source": "NEW", "pos": sim["Pos"], "flags": flags, "text": d["title"]})

        for ent_box in ((-980, -900, -1010, -935), (-670, -585, -1025, -950)):
            for ent in self.world.iter_entities_in_bbox(*ent_box):
                if ent.get("id") != "minecraft:text_display":
                    continue
                tags = ent.get("Tags") or []
                if "paris_honore_ferronnerie_hero" in tags:
                    continue
                if "paris_history_plaque" in tags:
                    ex, ey, ez = (float(v) for v in ent["Pos"])
                    if ((ex + 942.0) ** 2 + (ey - 64.0) ** 2 + (ez + 974.0) ** 2) <= 64.0:
                        continue
                    if ((ex + 624.0) ** 2 + (ey - 64.0) ** 2 + (ez + 983.0) ** 2) <= 100.0:
                        continue
                flags = aq.audit_single_text_display_3d(ov, ent).get("flags", [])
                if flags:
                    issues.append(
                        {
                            "source": "EXISTING",
                            "pos": [round(float(v), 2) for v in ent["Pos"]],
                            "flags": flags,
                            "text": aq.extract_plain_text(ent.get("text", "")),
                        }
                    )
        return len(issues) == 0, issues

    def render_elevations(self, ov: OverlayWorld, bfs: dict[str, Any]) -> Path:
        img = Image.new("RGB", (1180, 700), (16, 20, 28))
        draw = ImageDraw.Draw(img)

        def draw_plan(box: tuple[int, int, int, int], ox: int, oy: int, scale: int, prefix: str, label: str) -> None:
            pw, ph = (box[1] - box[0]) + 1, (box[3] - box[2]) + 1
            arr = np.full((ph, pw, 3), (20, 26, 34), dtype=np.uint8)
            for ix in range(pw):
                x = box[0] + ix
                for iz in range(ph):
                    z = box[2] + iz
                    for y in range(90, 61, -1):
                        b = base_block_id(ov.get_block(x, y, z))
                        if b != "minecraft:air":
                            rgb = BLOCK_RGB.get(b, (180, 180, 180))
                            shade = min(1.22, 0.72 + max(0, y - 62) * 0.01)
                            arr[iz, ix] = tuple(min(255, int(v * shade)) for v in rgb)
                            break
            im = Image.fromarray(arr).resize((pw * scale, ph * scale), Image.Resampling.NEAREST)
            img.paste(im, (ox, oy))
            draw.text((ox, oy - 20), label, fill=(245, 210, 120))
            for nm, info in bfs.items():
                if not nm.startswith(prefix):
                    continue
                tx, _, tz = info["pos"]
                px = ox + int((tx - box[0]) * scale)
                pz = oy + int((tz - box[2]) * scale)
                col = (60, 240, 130) if info["ok"] else (255, 65, 65)
                draw.ellipse([px - 5, pz - 5, px + 5, pz + 5], fill=col, outline=(0, 0, 0))
                draw.text((px + 7, pz - 6), nm, fill=(240, 248, 255))

        draw_plan(self.bbox_sh, 24, 58, 12, "sh_", "Planta #1 · Rue Saint-Honoré & Fachada 65 (Croisée)")
        draw_plan(self.bbox_fe_plot, 430, 58, 10, "fe_", "Planta #10 · Ferronnerie, Arcadas 1669 & Pasaje Inocentes")

        # Alzado Norte de Fachada 65 Rue Saint-Honoré
        sx0, sx1, sy0, sy1 = -946, -934, 62, 88
        a1 = np.full((sy1 - sy0 + 1, sx1 - sx0 + 1, 3), (18, 28, 42), dtype=np.uint8)
        for ix, x in enumerate(range(sx0, sx1 + 1)):
            for y in range(sy0, sy1 + 1):
                for z in range(-968, -958):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        a1[sy1 - y, ix] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        img.paste(Image.fromarray(a1).resize(((sx1 - sx0 + 1) * 16, (sy1 - sy0 + 1) * 8), Image.Resampling.NEAREST), (24, 460))
        draw.text((24, 438), "Alzado Norte · 65 Rue Saint-Honoré (La Croisée de Paris)", fill=(245, 210, 120))

        # Alzado Sur de Maisons des Charniers (Ferronnerie)
        fx0, fx1 = -637, -613
        a2 = np.full((sy1 - sy0 + 1, fx1 - fx0 + 1, 3), (18, 28, 42), dtype=np.uint8)
        for ix, x in enumerate(range(fx0, fx1 + 1)):
            for y in range(sy0, sy1 + 1):
                for z in range(-986, -993, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        a2[sy1 - y, ix] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        img.paste(Image.fromarray(a2).resize(((fx1 - fx0 + 1) * 16, (sy1 - sy0 + 1) * 8), Image.Resampling.NEAREST), (430, 460))
        draw.text((430, 438), "Alzado Sur · Arcadas Charniers (1669) & Pasaje Sainte-Opportune", fill=(245, 210, 120))

        draw.text((24, 10), "FASE B · BLOQUE 6: RUE SAINT-HONORE & RUE DE LA FERRONNERIE", fill=(248, 232, 182))
        img.save(ELEVATIONS_PNG)
        return ELEVATIONS_PNG

    def render_isometric_3d(self, ov: OverlayWorld) -> Path:
        w_im, h_im = 1140, 680
        canvas = np.full((h_im, w_im, 3), (15, 22, 34), dtype=np.uint8)

        def draw_panel(panel_x0: int, panel_w: int, cx_r: float, cz_r: float, min_x: int, max_x: int) -> None:
            zbuf = np.full((h_im, panel_w), -1e9, dtype=np.float32)
            ox, oy = panel_x0 + panel_w // 2, 460
            sx, sy, sz = 7.5, 4.4, 8.2
            for (x, y, z), raw_b in self.voxels.items():
                if not (min_x <= x <= max_x):
                    continue
                b = base_block_id(raw_b)
                if b == "minecraft:air" or y < 63:
                    continue
                rx = x - cx_r
                rz = z - cz_r
                ry = y - 63
                px = int(round(ox + (rx * 0.86 + rz * 0.50) * sx)) - panel_x0
                py = int(round(oy + (rz * 0.86 - rx * 0.50) * sy - ry * sz))
                depth = -(rx * 0.50 - rz * 0.86) + ry * 0.01
                rgb = BLOCK_RGB.get(b, (200, 195, 185))
                shade = min(1.18, 0.76 + max(0, ry) * 0.012)
                col = tuple(min(255, int(v * shade)) for v in rgb)
                for dx in (0, 1):
                    for dy in (0, 1):
                        ix, iy = px + dx, py + dy
                        if 0 <= ix < panel_w and 0 <= iy < h_im and depth >= zbuf[iy, ix]:
                            zbuf[iy, ix] = depth
                            canvas[iy, panel_x0 + ix] = col

        draw_panel(0, 560, -941.0, -969.0, -960, -920)
        draw_panel(580, 560, -625.0, -984.0, -650, -600)

        im = Image.fromarray(canvas)
        draw = ImageDraw.Draw(im)
        draw.text((24, 16), "VISTA 3D ISOMETRICA - BLOQUE 6: RUE SAINT-HONORE (IZQ.) & RUE DE LA FERRONNERIE (DER.)", fill=(248, 232, 182))
        draw.text((24, 38), "65 Rue Saint-Honore (Nicolas Delamare) · Arcadas Charniers 1669, Pasaje Inocentes & Henri IV (Duc de Sully)", fill=(135, 220, 250))
        im.save(ISO_3D_PNG)
        return ISO_3D_PNG


def _summon_npc_cmds() -> list[tuple[str, str]]:
    specs = [
        ("Nicolas Delamare", "rue_saint_honore", -939.50, 64.00, -974.50, 120.0, "minecraft:librarian", "minecraft:plains"),
        ("Duc de Sully", "rue_ferronnerie", -620.50, 64.00, -982.50, 25.0, "minecraft:cleric", "minecraft:taiga"),
    ]
    out: list[tuple[str, str]] = []
    for name, pid, x, y, z, yaw, prof, vtype in specs:
        custom_name = f'{{text:"{name}",color:"gold",bold:1b}}'
        nbt = (
            f'{{CustomName:{custom_name},CustomNameVisible:1b,'
            f'Silent:1b,Invulnerable:1b,NoAI:1b,PersistenceRequired:1b,'
            f'Rotation:[{yaw:.1f}f,0.0f],'
            f'VillagerData:{{level:5,profession:"{prof}",type:"{vtype}"}},'
            f'Tags:["paris_npc_id_{pid}","paris_chronicle_npc"]}}'
        )
        out.append((name, f"execute unless entity @e[tag=paris_npc_id_{pid}] run summon minecraft:villager {x:.2f} {y:.2f} {z:.2f} {nbt}"))
    return out


def inject_live(builder: HonoreFerronnerieBuilder, batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    regions = [
        ("Wave0_Clear_Honore_Ferronnerie", "forceload add -960 -992 -928 -944", "forceload add -656 -1024 -608 -960"),
        ("Wave1_Rue_Saint_Honore", "forceload add -960 -992 -928 -944", None),
        ("Wave2_Rue_de_la_Ferronnerie", "forceload add -656 -1024 -608 -960", None),
    ]
    total_sent = 0
    for wname, f1, f2 in regions:
        wmap = builder.waves.get(wname, {})
        if not wmap:
            continue
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f1})
        if f2:
            mc_bridge.request_json("/mcp/command", {"command": f2})
        time.sleep(0.35)
        items = sorted(wmap.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
        for i in range(0, len(payload), batch_size):
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=60.0)
        total_sent += len(payload)
        print(f"  [Live] {wname:36s}: {len(payload):,} bloques OK", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    mc_bridge.request_json("/mcp/command", {"command": "forceload add -960 -992 -928 -944"})
    mc_bridge.request_json("/mcp/command", {"command": "forceload add -656 -1024 -608 -960"})
    time.sleep(0.25)

    for cleanup in (
        "kill @e[tag=paris_honore_ferronnerie_hero]",
        "kill @e[tag=paris_npc_id_rue_saint_honore]",
        "kill @e[tag=paris_npc_id_rue_ferronnerie]",
        "execute positioned -942 64 -974 if entity @e[tag=paris_history_plaque,distance=..8] run kill @e[tag=paris_history_plaque,distance=..8]",
        "execute positioned -624 64 -983 if entity @e[tag=paris_history_plaque,distance=..10] run kill @e[tag=paris_history_plaque,distance=..10]",
    ):
        try:
            mc_bridge.request_json("/mcp/command", {"command": cleanup})
        except mc_bridge.BridgeConnectionError:
            pass

    for d in builder.display_entities:
        res = mc_bridge.request_json(
            "/mcp/command",
            {"command": f"summon minecraft:text_display {d['x']:.2f} {d['y']:.2f} {d['z']:.2f} {d['nbt']}"},
        )
        if not res.get("ok"):
            raise RuntimeError(f"Error al crear cartel {d['title']}: {res}")
    print(f"  [Live] Carteles Pelles + Fachadas creados: {len(builder.display_entities)}", flush=True)

    for npc_name, cmd in _summon_npc_cmds():
        res_npc = mc_bridge.request_json("/mcp/command", {"command": cmd})
        print(f"  [Live] Guía NPC {npc_name}: ok={res_npc.get('ok')}", flush=True)

    try:
        reload_res = mc_bridge.request_json("/mcp/command", {"command": "execute as Prueba_Sparsky run paris recargar"})
        print(f"  [Live] Recarga /paris recargar: ok={reload_res.get('ok')}", flush=True)
    except Exception as exc:
        print(f"  [Live] Aviso /paris recargar: {exc}", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== FASE B BLOQUE 6 · SAINT-HONORÉ & FERRONNERIE EN VIVO ({total_sent:,} bloques + /mcp/save OK) ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="Quartier 2 · Fase B Bloque 6: Rue Saint-Honoré & Rue de la Ferronnerie")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida BFS 3D, auditoría 3D y genera vistas previas.")
    grp.add_argument("--live", action="store_true", help="Inyecta en Minecraft y guarda con /mcp/save.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    builder = HonoreFerronnerieBuilder(world)
    counts = builder.build_all()
    ov = builder._build_overlay()
    bfs_ok, bfs = builder.verify_walkability(ov)
    signs_ok, sign_issues = builder.verify_3d_signs(ov)
    p_elev = builder.render_elevations(ov, bfs)
    p_iso = builder.render_isometric_3d(ov)

    print("=" * 88)
    print(
        f"SAINT-HONORÉ & FERRONNERIE VALIDACIÓN | Vóxeles: {counts['total_voxels']:,} | "
        f"Carteles nuevos: {counts['displays']} | Defectos 3D simulados: {len(sign_issues)}"
    )
    print(f"Alzados:  {p_elev}")
    print(f"Vista 3D: {p_iso}")
    for k, info in bfs.items():
        print(f"  BFS {k:24s}: {'OK' if info['ok'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    if sign_issues:
        for iss in sign_issues:
            print(f"  [SIGN ISSUE - {iss['source']}] {iss['flags']} {iss['pos']} -> {iss['text']}")
    print("=" * 88)

    if not bfs_ok:
        raise SystemExit("Fallo de conectividad peatonal BFS 3D en Bloque 6.")
    if not signs_ok:
        raise SystemExit(f"Fallo de auditoría 3D: {len(sign_issues)} defectos simulados.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft. Bloque 6 verificado al 100%.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
