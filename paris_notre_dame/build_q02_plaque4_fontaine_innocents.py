#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Quartier 2 (Halles) Fase B · Bloque 4:
  Placa #4 «Fontaine des Innocents» (Place Joachim-du-Bellay / Rue Saint-Denis · Rue Berger)

Incluye:
  1. Wave0_Clear_Innocents_Square:
     - Limpia la fuente provisional de Fase A en el centro de la Place Joachim-du-Bellay
       (X=-595..-559, Z=-1080..-1044) y el entorno de la Pelle Starck / NPC Jean Goujon en el
       cruce histórico Rue Saint-Denis / Rue Berger (X=-528..-521, Z=-1105..-1099),
       sin tocar las fachadas existentes ni los tres postes de calle exteriores.
  2. Wave1_Fontaine_des_Innocents (centro fx=-577, fz=-1062, huella 25×25, Y=64..89):
     - Pirámide de agua escalonada de Gabriel Davioud (1860) con brocal moldurado, gran
       pilón inferior reflectante, 4 pedestales esquineros con leones/surtidores y 6 gradas
       concéntricas con 4 cascadas axiales de agua sobre escalinatas de caliza.
     - Pabellón cuadrangular del Renacimiento (Pierre Lescot 1549 & Augustin Pajou 1788)
       con 4 pilares de orden corintio, hornacinas escultóricas con las ninfas de Jean Goujon,
       4 arcos de medio punto abiertos sobre una urna central rebosante de agua, entablamento
       y 4 frontones triangulares coronados por la cúpula de escamas de plomo/cobre.
  3. Wave2_Place_Joachim_du_Bellay_y_Pelle:
     - Pavimento geométrico parisiense de la Place Joachim-du-Bellay, grandes bancos de piedra
       perimetrales, 8 bancos Davioud, 10 farolas Oudry, jardineras florales de esquina,
       Pelle Starck oficial en (-522, 64, -1101) mirando al oeste (yaw=90), estela
       monumental en (-560, 64..68, -1077) mirando al norte (yaw=180) y NPC Jean Goujon
       en (-524.5, 64.0, -1102.5).

Uso:
  python paris_notre_dame/build_q02_plaque4_fontaine_innocents.py --dry-run
  python paris_notre_dame/build_q02_plaque4_fontaine_innocents.py --live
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
ELEVATIONS_PNG = PARIS_DIR / "q02_plaque4_fontaine_innocents_elevations.png"
ISO_3D_PNG = PARIS_DIR / "q02_plaque4_fontaine_innocents_iso_3d.png"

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
    "minecraft:quartz_pillar",
    "minecraft:smooth_quartz",
    "minecraft:smooth_quartz_slab",
    "minecraft:polished_deepslate",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_brick_wall",
    "minecraft:deepslate_tiles",
    "minecraft:gray_concrete",
    "minecraft:prismarine_bricks",
    "minecraft:dark_oak_stairs",
    "minecraft:iron_bars",
    "minecraft:copper_block",
    "minecraft:gold_block",
    "minecraft:waxed_oxidized_copper",
    "minecraft:waxed_weathered_copper",
    "minecraft:water",
    "minecraft:lantern",
    "minecraft:sea_lantern",
    "minecraft:grass_block",
    "minecraft:poppy",
    "minecraft:cornflower",
    "minecraft:peony",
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
        "minecraft:quartz_pillar": (236, 232, 224),
        "minecraft:smooth_quartz": (240, 236, 228),
        "minecraft:smooth_quartz_slab": (240, 236, 228),
        "minecraft:polished_deepslate": (68, 72, 78),
        "minecraft:deepslate_bricks": (62, 65, 72),
        "minecraft:deepslate_brick_wall": (62, 65, 72),
        "minecraft:deepslate_tiles": (54, 57, 63),
        "minecraft:gray_concrete": (70, 74, 80),
        "minecraft:prismarine_bricks": (74, 148, 136),
        "minecraft:dark_oak_stairs": (76, 52, 34),
        "minecraft:iron_bars": (92, 98, 108),
        "minecraft:copper_block": (186, 106, 74),
        "minecraft:gold_block": (236, 196, 62),
        "minecraft:waxed_oxidized_copper": (82, 154, 132),
        "minecraft:waxed_weathered_copper": (106, 162, 136),
        "minecraft:water": (62, 128, 212),
        "minecraft:lantern": (246, 214, 120),
        "minecraft:sea_lantern": (198, 234, 228),
        "minecraft:grass_block": (98, 158, 74),
        "minecraft:poppy": (214, 56, 56),
        "minecraft:cornflower": (74, 118, 220),
        "minecraft:peony": (224, 132, 176),
    }
)


def _native_plaque_nbt(header: str, title: str, subtitle: str, yaw_deg: float, scale: float = 0.45, tag: str = "paris_innocents_hero") -> str:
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


class FontaineInnocentsBuilder:
    """Construye en detalle la Fontaine des Innocents y la Place Joachim-du-Bellay."""

    def __init__(self, world: aq.AnvilWorld) -> None:
        self.world = world
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.current_wave = "Wave0_Clear_Innocents_Square"
        self.display_entities: list[dict[str, Any]] = []
        self.fx = -577
        self.fz = -1062
        self.bbox = (-608, -518, -1108, -1030)
        self.protected_signs: list[tuple[int, int]] = [
            (-596, -1085),
            (-550, -1095),
            (-472, -1120),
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
    # WAVE 0: Limpiar fuente provisional de Fase A + entorno Pelle/NPC
    # ------------------------------------------------------------------
    def build_wave0_clear(self) -> None:
        self.current_wave = "Wave0_Clear_Innocents_Square"
        # Centro de Place Joachim-du-Bellay (fuente + arbolado provisional central)
        for x in range(-596, -557):
            for z in range(-1081, -1042):
                for y in range(64, 86):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")

        # Despejar esquina histórica de Pelle & Jean Goujon (-528..-521, -1105..-1099)
        for x in range(-528, -520):
            for z in range(-1105, -1098):
                if x >= -520 and z >= -1099:
                    continue
                for y in range(64, 72):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")

    # ------------------------------------------------------------------
    # WAVE 1: Fontaine des Innocents (Lescot 1549 + Pajou 1788 + Davioud 1860)
    # ------------------------------------------------------------------
    def build_wave1_fontaine(self) -> None:
        self.current_wave = "Wave1_Fontaine_des_Innocents"
        fx, fz = self.fx, self.fz

        # 1) Gran pilón octogonal/cuadrado exterior de Gabriel Davioud (dx, dz in [-12..+12], Y=63..65)
        for dx in range(-12, 13):
            for dz in range(-12, 13):
                adx, adz = abs(dx), abs(dz)
                if adx + adz > 21:
                    continue
                x, z = fx + dx, fz + dz
                is_rim = (adx == 12 or adz == 12 or adx + adz == 21)
                if is_rim:
                    self.set_block(x, 63, z, "minecraft:cut_sandstone")
                    self.set_block(x, 64, z, "minecraft:smooth_sandstone")
                    self.set_block(x, 65, z, "minecraft:cut_sandstone_slab[type=bottom]")
                else:
                    # Fondo reflectante del estanque en Y=63 con iluminación subacuática y agua en Y=64
                    self.set_block(x, 63, z, "minecraft:sea_lantern" if (adx in (8, 10) and adz in (8, 10)) else "minecraft:prismarine_bricks")
                    self.set_block(x, 64, z, "minecraft:water")

        # 4 pedestales esquineros con los leones de piedra & surtidores (dx, dz = +-9)
        for sx in (-1, 1):
            for sz in (-1, 1):
                lx, lz = fx + sx * 9, fz + sz * 9
                self.fill_box(lx - 1, 64, lz - 1, lx + 1, 64, lz + 1, "minecraft:cut_sandstone")
                self.set_block(lx, 65, lz, "minecraft:chiseled_sandstone")
                self.set_block(lx, 66, lz, "minecraft:gold_block")
                self.set_block(lx - sx, 65, lz - sz, "minecraft:water")

        # 2) Pirámide escalonada de seis pilas de Davioud (dx, dz in [-8..+8], Y=65..69)
        tiers = [
            (8, 65),
            (7, 66),
            (6, 67),
            (5, 68),
        ]
        for half, y_lv in tiers:
            for dx in range(-half, half + 1):
                for dz in range(-half, half + 1):
                    x, z = fx + dx, fz + dz
                    adx, adz = abs(dx), abs(dz)
                    is_edge = (adx == half or adz == half)
                    is_spill = (adx <= 2 or adz <= 2) and is_edge
                    if is_spill:
                        self.set_block(x, y_lv, z, "minecraft:water")
                    elif is_edge:
                        self.set_block(x, y_lv, z, "minecraft:cut_sandstone" if (dx + dz) % 2 == 0 else "minecraft:smooth_sandstone")
                    else:
                        self.set_block(x, y_lv, z, "minecraft:water" if y_lv == 68 else "minecraft:prismarine_bricks")

        # Basamento del pabellón renacentista (dx, dz in [-5..+5], Y=69)
        for dx in range(-5, 6):
            for dz in range(-5, 6):
                x, z = fx + dx, fz + dz
                if abs(dx) == 5 or abs(dz) == 5:
                    self.set_block(x, 69, z, "minecraft:chiseled_sandstone")
                else:
                    self.set_block(x, 69, z, "minecraft:polished_deepslate")

        # 3) Pabellón Cuadrangular del Renacimiento (Lescot/Goujon/Pajou: dx, dz in [-5..+5], Y=70..83)
        for dx in range(-5, 6):
            for dz in range(-5, 6):
                adx, adz = abs(dx), abs(dz)
                x, z = fx + dx, fz + dz
                on_wall = (adx == 5 or adz == 5)
                in_pier = (adx >= 3 and adz >= 3)
                in_outer_pillar = (adx >= 3 and adz >= 3) and (adx == 5 or adz == 5)

                if in_pier:
                    # 4 macizos angulares con pilastras corintias pareadas y hornacinas de las Ninfas de Jean Goujon
                    for y in range(70, 81):
                        if y in (70, 74, 79):
                            blk = "minecraft:chiseled_sandstone"
                        elif (adx == 5 and adz == 4) or (adz == 5 and adx == 4):
                            # Bajorrelieve de ninfa («draperie mouillée») en mármol claro dentro de la hornacina!
                            blk = "minecraft:smooth_quartz" if 72 <= y <= 77 else "minecraft:chiseled_sandstone"
                        elif in_outer_pillar and (adx in (3, 5) or adz in (3, 5)):
                            blk = "minecraft:quartz_pillar"
                        else:
                            blk = "minecraft:smooth_sandstone"
                        self.set_block(x, y, z, blk)
                elif on_wall:
                    # 4 grandes arcos abiertos de medio punto sobre la urna central (adx<=2 or adz<=2)
                    span = adx if adz == 5 else adz
                    arch_top = 78 - (span * span) // 2
                    for y in range(70, 81):
                        if y > arch_top:
                            blk = "minecraft:chiseled_sandstone" if y in (79, 80) else "minecraft:cut_sandstone"
                            self.set_block(x, y, z, blk)
                        elif y == arch_top:
                            self.set_block(x, y, z, "minecraft:cut_sandstone")

        # Entablamento clásico, cornisa y 4 frontones triangulares escultóricos (Y=81..84)
        for dx in range(-5, 6):
            for dz in range(-5, 6):
                x, z = fx + dx, fz + dz
                adx, adz = abs(dx), abs(dz)
                if adx == 5 or adz == 5:
                    self.set_block(x, 81, z, "minecraft:cut_sandstone")
                    h_ped = max(0, 3 - min(adx, adz))
                    for y in range(82, 82 + h_ped):
                        blk = "minecraft:smooth_quartz" if (y == 82 and min(adx, adz) <= 1) else "minecraft:smooth_sandstone"
                        self.set_block(x, y, z, blk)
                    self.set_block(x, 82 + h_ped, z, "minecraft:cut_sandstone_slab[type=bottom]")

        # Urna central escultórica interior rebosante de agua bajo las cuatro arcadas (Y=70..76)
        self.fill_box(fx - 1, 70, fz - 1, fx + 1, 71, fz + 1, "minecraft:cut_sandstone")
        self.set_block(fx, 72, fz, "minecraft:waxed_oxidized_copper")
        self.set_block(fx, 73, fz, "minecraft:copper_block")
        self.set_block(fx, 74, fz, "minecraft:gold_block")
        for dx_w, dz_w in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            for wy in range(70, 74):
                self.set_block(fx + dx_w, wy, fz + dz_w, "minecraft:water")
        self.set_block(fx, 79, fz, "minecraft:sea_lantern")

        # 4) Cúpula de escamas de plomo/pizarra y cobre oxidado + remate dorado (Y=82..89)
        for dx in range(-4, 5):
            for dz in range(-4, 5):
                x, z = fx + dx, fz + dz
                adx, adz = abs(dx), abs(dz)
                if adx + adz > 6:
                    continue
                self.set_block(x, 82, z, "minecraft:deepslate_tiles")
                if adx <= 3 and adz <= 3:
                    self.set_block(x, 83, z, "minecraft:polished_deepslate" if (dx == 0 or dz == 0) else "minecraft:deepslate_bricks")
                if adx <= 2 and adz <= 2 and (adx + adz <= 3):
                    self.set_block(x, 84, z, "minecraft:waxed_weathered_copper" if (dx == 0 or dz == 0) else "minecraft:deepslate_tiles")
                if adx <= 1 and adz <= 1:
                    self.set_block(x, 85, z, "minecraft:waxed_oxidized_copper")
                    self.set_block(x, 86, z, "minecraft:waxed_oxidized_copper")
        self.set_block(fx, 87, fz, "minecraft:copper_block")
        self.set_block(fx, 88, fz, "minecraft:gold_block")
        self.set_block(fx, 89, fz, "minecraft:gold_block")

    # ------------------------------------------------------------------
    # WAVE 2: Place Joachim-du-Bellay + Pelle Starck + Estela + NPC
    # ------------------------------------------------------------------
    def build_wave2_place_y_pelle(self) -> None:
        self.current_wave = "Wave2_Place_Joachim_du_Bellay_y_Pelle"
        fx, fz = self.fx, self.fz

        # 1) Pavimentación geométrica parisiense de Place Joachim-du-Bellay (X=-600..-552, Z=-1086..-1038)
        for x in range(-600, -551):
            for z in range(-1086, -1037):
                # No sobreescribir el estanque ya construido ni fachadas externas
                if abs(x - fx) <= 12 and abs(z - fz) <= 12 and (abs(x - fx) + abs(z - fz) <= 21):
                    continue
                is_band = ((x - fx) % 6 == 0) or ((z - fz) % 6 == 0)
                self.set_block(x, 63, z, "minecraft:polished_andesite" if is_band else "minecraft:smooth_sandstone")

        # Pavimentar también la esquina Pelle + Jean Goujon en (-528..-521, -1105..-1099)
        for x in range(-528, -520):
            for z in range(-1105, -1098):
                if x >= -520 and z >= -1099:
                    continue
                self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")

        # 2) Jardineras florales de piedra en las cuatro esquinas de la plaza
        for px0, pz0 in [(-598, -1084), (-560, -1084), (-598, -1044), (-560, -1044)]:
            for dx in range(5):
                for dz in range(5):
                    x, z = px0 + dx, pz0 + dz
                    edge = (dx in (0, 4)) or (dz in (0, 4))
                    if edge:
                        self.set_block(x, 64, z, "minecraft:cut_sandstone_slab[type=bottom]")
                    else:
                        self.set_block(x, 63, z, "minecraft:grass_block")
                        flower = ("minecraft:poppy", "minecraft:cornflower", "minecraft:peony")[(x + z) % 3]
                        self.set_block(x, 64, z, flower)

        # 3) 8 Bancos Davioud y 10 Farolas Oudry rodeando la fuente y el paseo hacia Rue Saint-Denis
        for bx, bz, face in [
            (-584, -1082, "south"),
            (-570, -1082, "south"),
            (-584, -1042, "north"),
            (-570, -1042, "north"),
            (-597, -1069, "east"),
            (-597, -1055, "east"),
            (-555, -1069, "west"),
            (-555, -1055, "west"),
        ]:
            for off in (-1, 0, 1):
                tx = bx + (off if face in ("north", "south") else 0)
                tz = bz + (off if face in ("east", "west") else 0)
                self.set_block(tx, 64, tz, f"minecraft:dark_oak_stairs[facing={face}]")

        for lx, lz in [
            (-592, -1077),
            (-562, -1077),
            (-592, -1047),
            (-562, -1047),
            (-577, -1083),
            (-577, -1041),
            (-544, -1088),
            (-536, -1094),
            (-529, -1100),
            (-526, -1104),
        ]:
            self.set_block(lx, 64, lz, "minecraft:polished_deepslate")
            self.set_block(lx, 65, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 66, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 67, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 68, lz, "minecraft:lantern")

        # 4) Pelle Starck oficial #4 «FONTAINE DES INNOCENTS» en (-522, 64, -1101) mirando al oeste (yaw=90)
        px, py, pz = -522, 64, -1101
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
                "title": "FONTAINE DES INNOCENTS",
                "full_text": "HISTOIRE DE PARIS · 1er ARR.\nFONTAINE DES INNOCENTS\nPierre Lescot & Jean Goujon (1549) · Place Joachim-du-Bellay",
                "x": px - 0.06,
                "y": py + 3.45,
                "z": pz + 0.50,
                "yaw": 90.0,
                "scale": 0.80,
                "nbt": build_pelle_starck_nbt(
                    "FONTAINE DES INNOCENTS",
                    "1er ARR.",
                    "Pierre Lescot & Jean Goujon (1549) · Place Joachim-du-Bellay",
                    90,
                    scale=0.80,
                ),
            }
        )

        # 5) Estela monumental de piedra junto al borde norte del pilón mirando al norte (hacia la llegada desde Rue Saint-Denis)
        # Respaldo sólido en x=-560..-558, z=-1077, y=64..68; cara norte frontal en z=-1077.06
        self.fill_box(-560, 64, -1077, -558, 68, -1077, "minecraft:smooth_sandstone")
        self.fill_box(-560, 68, -1077, -558, 68, -1077, "minecraft:cut_sandstone_slab[type=bottom]")
        self.fill_box(-560, 64, -1079, -558, 69, -1078, "minecraft:air")
        self.display_entities.append(
            {
                "kind": "stele",
                "title": "FONTAINE DES INNOCENTS · 1549",
                "full_text": "ENTRADA DE ENRIQUE II · 1549\nFONTAINE DES INNOCENTS\nNinfas de Jean Goujon · Cascadas",
                "x": -558.50,
                "y": 66.20,
                "z": -1077.06,
                "yaw": 180.0,
                "scale": 0.45,
                "nbt": _native_plaque_nbt(
                    "ENTRADA DE ENRIQUE II · 1549",
                    "FONTAINE DES INNOCENTS",
                    "Ninfas de Jean Goujon · Cascadas",
                    yaw_deg=180.0,
                    scale=0.45,
                ),
            }
        )

    def build_all(self) -> dict[str, int]:
        self.build_wave0_clear()
        self.build_wave1_fontaine()
        self.build_wave2_place_y_pelle()
        return {
            "total_voxels": len(self.voxels),
            "displays": len(self.display_entities),
        }

    # ------------------------------------------------------------------
    # Validación 3D offline: BFS peatonal completo + auditoría 3D
    # ------------------------------------------------------------------
    def _build_overlay(self) -> OverlayWorld:
        ov = OverlayWorld(self.world)
        for (x, y, z), blk in self.voxels.items():
            ov.set_block(x, y, z, base_block_id(blk))
        return ov

    def verify_walkability(self, ov: OverlayWorld) -> tuple[bool, dict[str, Any]]:
        def walkable(x: int, y: int, z: int) -> bool:
            below = base_block_id(ov.get_block(x, y - 1, z))
            b0 = base_block_id(ov.get_block(x, y, z))
            b1 = base_block_id(ov.get_block(x, y + 1, z))
            return below not in NON_SOLID_SET and b0 in NON_SOLID_SET and b1 in NON_SOLID_SET

        start = (-527, 64, -1100)
        visited: dict[tuple[int, int, int], int] = {}
        if walkable(*start):
            q: deque[tuple[int, int, int]] = deque([start])
            visited[start] = 0
            while q:
                cx, cy, cz = q.popleft()
                d = visited[(cx, cy, cz)]
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, nz = cx + dx, cz + dz
                    if not (self.bbox[0] <= nx <= self.bbox[1] and self.bbox[2] <= nz <= self.bbox[3]):
                        continue
                    for dy in (0, 1, -1):
                        ny = cy + dy
                        if 62 <= ny <= 68 and (nx, ny, nz) not in visited and walkable(nx, ny, nz):
                            visited[(nx, ny, nz)] = d + 1
                            q.append((nx, ny, nz))
                            break

        targets = {
            "spawn_tp": (-527, 64, -1100),
            "pelle_innocents": (-522, 64, -1101),
            "npc_jean_goujon": (-525, 64, -1103),
            "estela_place": (-559, 64, -1079),
            "fontaine_norte": (-577, 64, -1076),
            "fontaine_oeste": (-591, 64, -1062),
            "fontaine_sur": (-577, 64, -1048),
            "fontaine_este": (-563, 64, -1062),
        }
        res: dict[str, Any] = {}
        all_ok = True
        for name, tgt in targets.items():
            best = None
            radius = 0 if name in ("spawn_tp", "npc_jean_goujon") else 3
            for ox in range(-radius, radius + 1):
                for oz in range(-radius, radius + 1):
                    for oy in ([0] if radius == 0 else [-1, 0, 1]):
                        cand = (tgt[0] + ox, tgt[1] + oy, tgt[2] + oz)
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
                "Tags": ["paris_innocents_hero"],
                "transformation": {"scale": [d["scale"]] * 3},
            }
            flags = aq.audit_single_text_display_3d(ov, sim).get("flags", [])
            if flags:
                issues.append({"source": "NEW", "pos": sim["Pos"], "flags": flags, "text": d["title"]})

        for ent in self.world.iter_entities_in_bbox(-630, -460, -1130, -1010):
            if ent.get("id") != "minecraft:text_display":
                continue
            if "paris_innocents_hero" in (ent.get("Tags") or []):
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
        img = Image.new("RGB", (1140, 620), (16, 20, 28))
        draw = ImageDraw.Draw(img)

        pw = (self.bbox[1] - self.bbox[0]) // 2 + 1
        ph = (self.bbox[3] - self.bbox[2]) // 2 + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (20, 26, 34)
        for ix in range(pw):
            x = self.bbox[0] + ix * 2
            for iz in range(ph):
                z = self.bbox[2] + iz * 2
                for y in range(92, 61, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        rgb = BLOCK_RGB.get(b, (180, 180, 180))
                        shade = min(1.22, 0.72 + max(0, y - 62) * 0.012)
                        top[iz, ix] = tuple(min(255, int(v * shade)) for v in rgb)
                        break
        top_im = Image.fromarray(top).resize((pw * 6, ph * 6), Image.Resampling.NEAREST)
        img.paste(top_im, (24, 58))
        draw.text((24, 36), "Planta: Place Joachim-du-Bellay (-577, -1062) & Cruce Rue Saint-Denis (-522, -1101)", fill=(245, 210, 120))
        for nm, info in bfs.items():
            tx, _, tz = info["pos"]
            px = 24 + int(((tx - self.bbox[0]) / 2.0) * 6)
            pz = 58 + int(((tz - self.bbox[2]) / 2.0) * 6)
            col = (60, 240, 130) if info["ok"] else (255, 65, 65)
            draw.ellipse([px - 5, pz - 5, px + 5, pz + 5], fill=col, outline=(0, 0, 0))
            draw.text((px + 7, pz - 6), nm, fill=(240, 248, 255))

        # Alzado Sur de la Fontaine des Innocents (X=-594..-560, Y=62..90)
        sx0, sx1, sy0, sy1 = -594, -560, 62, 90
        f_arr = np.zeros((sy1 - sy0 + 1, sx1 - sx0 + 1, 3), dtype=np.uint8)
        f_arr[:, :] = (18, 28, 42)
        for ix, x in enumerate(range(sx0, sx1 + 1)):
            for y in range(sy0, sy1 + 1):
                for z in range(-1048, -1077, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        f_arr[sy1 - y, ix] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        f_im = Image.fromarray(f_arr).resize(((sx1 - sx0 + 1) * 14, (sy1 - sy0 + 1) * 14), Image.Resampling.NEAREST)
        img.paste(f_im, (580, 96))
        draw.text((580, 72), "Alzado Sur · Pabellón Lescot/Goujon (1549), Pirámide Davioud & Cúpula", fill=(245, 210, 120))

        draw.text((24, 10), "FASE B · BLOQUE 4: FONTAINE DES INNOCENTS & PLACE JOACHIM-DU-BELLAY", fill=(248, 232, 182))
        img.save(ELEVATIONS_PNG)
        return ELEVATIONS_PNG

    def render_isometric_3d(self, ov: OverlayWorld) -> Path:
        w_im, h_im = 1140, 680
        canvas = np.full((h_im, w_im, 3), (15, 22, 34), dtype=np.uint8)
        zbuf = np.full((h_im, w_im), -1e9, dtype=np.float32)

        ox, oy = w_im // 2, 470
        cx_r, cz_r = -572.0, -1066.0
        sx, sy, sz = 5.4, 3.1, 6.2
        for (x, y, z), raw_b in self.voxels.items():
            b = base_block_id(raw_b)
            if b == "minecraft:air" or y < 63:
                continue
            rx = x - cx_r
            rz = z - cz_r
            ry = y - 63
            px = int(round(ox + (rx * 0.86 + rz * 0.50) * sx))
            py = int(round(oy + (rz * 0.86 - rx * 0.50) * sy - ry * sz))
            depth = -(rx * 0.50 - rz * 0.86) + ry * 0.01
            rgb = BLOCK_RGB.get(b, (200, 195, 185))
            shade = min(1.18, 0.76 + max(0, ry) * 0.012)
            col = tuple(min(255, int(v * shade)) for v in rgb)
            for dx in (0, 1):
                for dy in (0, 1):
                    ix, iy = px + dx, py + dy
                    if 0 <= ix < w_im and 0 <= iy < h_im and depth >= zbuf[iy, ix]:
                        zbuf[iy, ix] = depth
                        canvas[iy, ix] = col

        im = Image.fromarray(canvas)
        draw = ImageDraw.Draw(im)
        draw.text((24, 16), "VISTA 3D ISOMÉTRICA (SUROESTE) — FONTAINE DES INNOCENTS & PLACE JOACHIM-DU-BELLAY", fill=(248, 232, 182))
        draw.text((24, 38), "Pabellón renacentista de cuatro arcadas (1549) · Pirámide de seis pilas (1860) · Cascada y Leones", fill=(135, 220, 250))
        im.save(ISO_3D_PNG)
        return ISO_3D_PNG


def _summon_npc_cmd() -> str:
    custom_name = '{text:"Jean Goujon",color:"gold",bold:1b}'
    nbt = (
        f'{{CustomName:{custom_name},CustomNameVisible:1b,'
        f'Silent:1b,Invulnerable:1b,NoAI:1b,PersistenceRequired:1b,'
        f'Rotation:[-60.0f,0.0f],'
        f'VillagerData:{{level:5,profession:"minecraft:mason",type:"minecraft:plains"}},'
        f'Tags:["paris_npc_id_fontaine_innocents","paris_chronicle_npc"]}}'
    )
    return f"execute unless entity @e[tag=paris_npc_id_fontaine_innocents] run summon minecraft:villager -524.50 64.00 -1102.50 {nbt}"


def inject_live(builder: FontaineInnocentsBuilder, batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    regions = [
        ("Wave0_Clear_Innocents_Square", "forceload add -608 -1120 -512 -1024"),
        ("Wave1_Fontaine_des_Innocents", "forceload add -608 -1088 -544 -1024"),
        ("Wave2_Place_Joachim_du_Bellay_y_Pelle", "forceload add -608 -1120 -512 -1024"),
    ]
    total_sent = 0
    for wname, fcmd in regions:
        wmap = builder.waves.get(wname, {})
        if not wmap:
            continue
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": fcmd})
        time.sleep(0.35)
        items = sorted(wmap.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
        for i in range(0, len(payload), batch_size):
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=60.0)
        total_sent += len(payload)
        print(f"  [Live] {wname:40s}: {len(payload):,} bloques OK", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    mc_bridge.request_json("/mcp/command", {"command": "forceload add -608 -1120 -512 -1024"})
    time.sleep(0.25)

    for cleanup in (
        "kill @e[tag=paris_innocents_hero]",
        "execute positioned -522 64 -1101 if entity @e[tag=paris_history_plaque,distance=..6] run kill @e[tag=paris_history_plaque,distance=..6]",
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
    print(f"  [Live] Carteles Pelle + Estela creados: {len(builder.display_entities)}", flush=True)

    res_npc = mc_bridge.request_json("/mcp/command", {"command": _summon_npc_cmd()})
    print(f"  [Live] Guía NPC Jean Goujon (fontaine_innocents): ok={res_npc.get('ok')}", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== FASE B BLOQUE 4 · FONTAINE DES INNOCENTS EN VIVO ({total_sent:,} bloques + /mcp/save OK) ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="Quartier 2 · Fase B Bloque 4: Fontaine des Innocents")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida BFS 3D, auditoría 3D y genera vistas previas.")
    grp.add_argument("--live", action="store_true", help="Inyecta en Minecraft y guarda con /mcp/save.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    builder = FontaineInnocentsBuilder(world)
    counts = builder.build_all()
    ov = builder._build_overlay()
    bfs_ok, bfs = builder.verify_walkability(ov)
    signs_ok, sign_issues = builder.verify_3d_signs(ov)
    p_elev = builder.render_elevations(ov, bfs)
    p_iso = builder.render_isometric_3d(ov)

    print("=" * 88)
    print(
        f"FONTAINE DES INNOCENTS VALIDACIÓN | Vóxeles: {counts['total_voxels']:,} | "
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
        raise SystemExit("Fallo de conectividad peatonal BFS 3D en Fontaine des Innocents.")
    if not signs_ok:
        raise SystemExit(f"Fallo de auditoría 3D: {len(sign_issues)} defectos simulados.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft. Fontaine des Innocents verificada al 100%.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
