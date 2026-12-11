#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Quartier 2 (Halles) Fase B · Bloque 5:
  Placa #2 «Église Saint-Leu-Saint-Gilles» (Rue Saint-Denis, angle rue du Cygne)

Incluye:
  1. Wave0_Clear_Saint_Leu:
     - Limpia la silueta provisional de Fase A en X=-567..-488, Z=-1520..-1479 y despeja
       el parvis sobre Rue Saint-Denis en X=-576..-566, Z=-1514..-1495, preservando los
       carteles callejeros exteriores en (-579,-1509), (-497,-1534) y (-481,-1480).
  2. Wave1_Eglise_Saint_Leu_Saint_Gilles (X=-565..-490, Z=-1516..-1482, eje cz=-1499):
     - Fachada occidental gótico-flamígera de 1320 con dos torres campanario gemelas con
       agujas de pizarra y cobre hasta Y=98, triple portada con acceso central transitable,
       gablete calado y rosetón policromado.
     - Nave basilical de tres naves (contrafuertes exteriores hacia Rue du Cygne, arcadas
       góticas interiores, bancadas, gran órgano de Clicquot 1788 sobre el nártex, coro
       elevado de 1611 en Y=67 con escalinata ceremonial y altar mayor dorado, más cripta
       subterránea del Santo Sepulcro en Y=62 visitable por escalera lateral norte).
     - Ábside semicircular neogótico de Victor Baltard (1858) asomando sobre el Boulevard
       de Sébastopol (X=-504..-490) con contrafuertes radiales, altos vitrales y flecha.
  3. Wave2_Parvis_Saint_Denis_y_Pelle:
     - Pavimento urbano pulido de Rue Saint-Denis y Rue du Cygne, 6 farolas Oudry,
       4 bancos Davioud, Pelle Starck oficial en (-568, 64, -1506) mirando al oeste (yaw=90),
       placa monumental adosada en (-565.06, 67.15, -1510.50) y, en --live, el NPC
       Victor Baltard en (-569.5, 64.0, -1503.5).

Uso:
  python paris_notre_dame/build_q02_plaque5_saint_leu.py --dry-run
  python paris_notre_dame/build_q02_plaque5_saint_leu.py --live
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
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
ELEVATIONS_PNG = PARIS_DIR / "q02_plaque5_saint_leu_elevations.png"
ISO_3D_PNG = PARIS_DIR / "q02_plaque5_saint_leu_iso_3d.png"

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
    "minecraft:stone_bricks",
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
    "minecraft:polished_deepslate",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_brick_wall",
    "minecraft:deepslate_tiles",
    "minecraft:gray_concrete",
    "minecraft:dark_oak_planks",
    "minecraft:dark_oak_stairs",
    "minecraft:dark_oak_slab",
    "minecraft:iron_bars",
    "minecraft:copper_block",
    "minecraft:gold_block",
    "minecraft:waxed_oxidized_copper",
    "minecraft:yellow_stained_glass",
    "minecraft:orange_stained_glass",
    "minecraft:light_blue_stained_glass",
    "minecraft:blue_stained_glass",
    "minecraft:purple_stained_glass",
    "minecraft:red_stained_glass",
    "minecraft:lantern",
    "minecraft:sea_lantern",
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
        "minecraft:polished_deepslate": (68, 72, 78),
        "minecraft:deepslate_bricks": (62, 65, 72),
        "minecraft:deepslate_brick_wall": (62, 65, 72),
        "minecraft:deepslate_tiles": (54, 57, 63),
        "minecraft:gray_concrete": (70, 74, 80),
        "minecraft:dark_oak_planks": (74, 50, 32),
        "minecraft:dark_oak_stairs": (76, 52, 34),
        "minecraft:dark_oak_slab": (74, 50, 32),
        "minecraft:iron_bars": (92, 98, 108),
        "minecraft:copper_block": (186, 106, 74),
        "minecraft:gold_block": (236, 196, 62),
        "minecraft:waxed_oxidized_copper": (82, 154, 132),
        "minecraft:yellow_stained_glass": (238, 204, 86),
        "minecraft:orange_stained_glass": (228, 148, 62),
        "minecraft:light_blue_stained_glass": (142, 192, 224),
        "minecraft:blue_stained_glass": (64, 106, 204),
        "minecraft:purple_stained_glass": (146, 76, 192),
        "minecraft:red_stained_glass": (186, 54, 54),
        "minecraft:lantern": (246, 214, 120),
        "minecraft:sea_lantern": (198, 234, 228),
    }
)


def _native_plaque_nbt(header: str, title: str, subtitle: str, yaw_deg: float, scale: float = 0.45, tag: str = "paris_saint_leu_hero") -> str:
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


class SaintLeuBuilder:
    """Construye en detalle l'Église Saint-Leu-Saint-Gilles (1320–1858) y su parvis."""

    def __init__(self, world: aq.AnvilWorld) -> None:
        self.world = world
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.current_wave = "Wave0_Clear_Saint_Leu"
        self.display_entities: list[dict[str, Any]] = []
        self.cz = -1499
        self.bbox = (-582, -482, -1524, -1474)
        self.protected_signs: list[tuple[int, int]] = [
            (-579, -1509),
            (-497, -1534),
            (-481, -1480),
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
    # WAVE 0: Limpiar caja provisional de Fase A + parvis occidental
    # ------------------------------------------------------------------
    def build_wave0_clear(self) -> None:
        self.current_wave = "Wave0_Clear_Saint_Leu"
        for x in range(-567, -487):
            for z in range(-1521, -1478):
                for y in range(64, 99):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")

        # Despejar parvis y acera junto a Pelle / Victor Baltard en Rue Saint-Denis
        for x in range(-577, -565):
            for z in range(-1516, -1490):
                for y in range(64, 73):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")

    # ------------------------------------------------------------------
    # WAVE 1: Église Saint-Leu-Saint-Gilles (Fachada 1320, Nave, Coro 1611, Cripta, Ábside Baltard 1858)
    # ------------------------------------------------------------------
    def build_wave1_eglise(self) -> None:
        self.current_wave = "Wave1_Eglise_Saint_Leu_Saint_Gilles"
        cz = self.cz
        vitraux = [
            "minecraft:yellow_stained_glass",
            "minecraft:light_blue_stained_glass",
            "minecraft:blue_stained_glass",
            "minecraft:purple_stained_glass",
            "minecraft:red_stained_glass",
        ]

        # 1) Suelo basilical general en Y=63 (ajedrezado caliza/pizarra) + cubiertas base
        for x in range(-565, -502):
            for dz in range(-16, 17):
                z = cz + dz
                self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")

        # 2) Cripta subterránea del Santo Sepulcro (Y=61 suelo, Y=62..64 interior, Y=65 bóveda bajo el coro Y=66)
        # Escalera descendente desde la nave norte en X=-530..-528, Z=-1511..-1509
        for z in range(-1511, -1508):
            self.set_block(-530, 63, z, "minecraft:smooth_sandstone")
            self.set_block(-529, 62, z, "minecraft:smooth_sandstone")
            self.set_block(-529, 63, z, "minecraft:air")
            self.set_block(-528, 61, z, "minecraft:smooth_sandstone")
            self.set_block(-528, 62, z, "minecraft:air")
            self.set_block(-528, 63, z, "minecraft:air")
        for x in range(-527, -506):
            for z in range(-1511, -1494):
                self.set_block(x, 61, z, "minecraft:polished_deepslate" if (x + z) % 2 == 0 else "minecraft:stone_bricks")
                for y in (62, 63, 64):
                    self.set_block(x, y, z, "minecraft:air")
                self.set_block(x, 65, z, "minecraft:stone_bricks")
                # Pilares abovedados de la cripta (sin bloquear paso al centro cz=-1499)
                if x in (-521, -511) and z in (-1506, -1501, -1497):
                    for y in (62, 63, 64):
                        self.set_block(x, y, z, "minecraft:chiseled_sandstone")
        # Altar de la cripta & linternas
        self.fill_box(-513, 62, cz - 1, -512, 62, cz + 1, "minecraft:chiseled_sandstone")
        self.set_block(-512, 63, cz, "minecraft:gold_block")
        for lx in (-524, -518, -510):
            self.set_block(lx, 64, cz - 4, "minecraft:lantern")

        # 3) Nave lateral + Nave central + Clerestorio + Cubierta gótica (X=-561..-503)
        for x in range(-561, -502):
            is_pier_x = (x + 560) % 6 == 0
            # Muros laterales exteriores en dz=+-16 (Y=64..76) + contrafuertes en dz=+-17
            for side_sign in (-1, 1):
                wz = cz + side_sign * 16
                bz = cz + side_sign * 17
                for y in range(64, 77):
                    if (not is_pier_x) and (67 <= y <= 73) and (abs((x + 560) % 6 - 3) <= 1):
                        self.set_block(x, y, wz, vitraux[(x + y) % len(vitraux)])
                    else:
                        self.set_block(x, y, wz, "minecraft:cut_sandstone" if y in (64, 76) else "minecraft:smooth_sandstone")
                if is_pier_x:
                    for y in range(64, 77):
                        self.set_block(x, y, bz, "minecraft:chiseled_sandstone" if y in (64, 71, 76) else "minecraft:cut_sandstone")
                    self.set_block(x, 77, bz, "minecraft:smooth_sandstone_slab[type=bottom]")

            # Cubierta inclinada de naves laterales (|dz| in 7..16, Y=77..80) + muros altos de nave central (dz=+-7)
            for dz in range(-16, 17):
                ad = abs(dz)
                z = cz + dz
                if 8 <= ad <= 16:
                    roof_side_y = 77 + (16 - ad) // 3
                    self.set_block(x, roof_side_y, z, "minecraft:deepslate_tiles")
                elif ad == 7:
                    # Arquería gótica inferior (abierta excepto pilares cada 6) + clerestorio vidriado (Y=78..83)
                    for y in range(64, 86):
                        if y <= 73:
                            if is_pier_x or y >= 72:
                                self.set_block(x, y, z, "minecraft:chiseled_sandstone" if (is_pier_x and y in (64, 71)) else "minecraft:smooth_sandstone")
                        elif 74 <= y <= 77:
                            self.set_block(x, y, z, "minecraft:cut_sandstone")
                        elif 78 <= y <= 83:
                            if not is_pier_x and abs((x + 560) % 6 - 3) <= 1:
                                self.set_block(x, y, z, vitraux[(x + y + 2) % len(vitraux)])
                            else:
                                self.set_block(x, y, z, "minecraft:smooth_sandstone")
                        else:
                            self.set_block(x, y, z, "minecraft:cut_sandstone")
                elif ad <= 6:
                    # Bóveda interior & cubierta alta a dos aguas de la nave central (Y=85..92)
                    vault_y = 85 + (6 - ad) // 3
                    self.set_block(x, vault_y, z, "minecraft:smooth_sandstone")
                    roof_y = 87 + (6 - ad)
                    self.set_block(x, roof_y, z, "minecraft:waxed_oxidized_copper" if ad == 0 else "minecraft:deepslate_tiles")

        # 4) Escalinata al Coro Elevado de 1611 (X=-526..-524) + Plataforma del Coro (X=-523..-503, Y=66 -> pie en Y=67)
        # Dejar Z=-1512..-1509 libre para la entrada a la cripta!
        for z in range(cz - 5, cz + 6):
            # Escalones subiendo suave de Y=63 a Y=66
            self.set_block(-526, 64, z, "minecraft:smooth_sandstone")
            self.fill_box(-525, 64, z, -525, 65, z, "minecraft:smooth_sandstone")
            self.fill_box(-524, 64, z, -524, 66, z, "minecraft:smooth_sandstone")
        for x in range(-523, -502):
            for z in range(cz - 7, cz + 8):
                # Si estamos encima de la cripta (z <= cz+4 = -1495, x <= -507), respetar bóveda Y=65 y poner suelo en Y=66
                if -523 <= x <= -507 and z <= -1495:
                    self.set_block(x, 66, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")
                else:
                    self.fill_box(x, 64, z, x, 66, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")
        # Altar Mayor dorado en el coro elevado (-506..-505, cz-2..cz+2, Y=67)
        self.fill_box(-506, 67, cz - 2, -505, 67, cz + 2, "minecraft:smooth_quartz")
        self.set_block(-505, 68, cz, "minecraft:gold_block")
        self.set_block(-505, 68, cz - 2, "minecraft:lantern")
        self.set_block(-505, 68, cz + 2, "minecraft:lantern")

        # Bancadas de roble en la nave central (deja pasillo central z=cz-1..cz+1 y paso lateral a cripta libres)
        for bx in range(-553, -532, 3):
            for bz_rng in (range(cz - 5, cz - 1), range(cz + 2, cz + 6)):
                for bz in bz_rng:
                    self.set_block(bx, 64, bz, "minecraft:dark_oak_stairs[facing=east]")

        # Gran Órgano de Clicquot (1788) sobre el pórtico interior (X=-560..-557, dz=-5..+5, Y=72..82)
        self.fill_box(-560, 72, cz - 5, -557, 72, cz + 5, "minecraft:dark_oak_planks")
        for z in range(cz - 4, cz + 5):
            h_pipe = 78 + max(0, 4 - abs(z - cz))
            for y in range(73, h_pipe + 1):
                blk = "minecraft:gold_block" if (abs(z - cz) in (0, 2, 4) and y >= 75) else "minecraft:dark_oak_planks"
                self.set_block(-558, y, z, blk)

        # 5) Ábside Semicircular Neogótico de Victor Baltard (1858) sobre Boulevard de Sébastopol (centro cx_a=-503, cz=-1499, R=13.5)
        cx_a = -503
        for dx in range(0, 16):
            for dz in range(-16, 17):
                r = math.hypot(dx, dz)
                x, z = cx_a + dx, cz + dz
                if r <= 12.2:
                    # Suelo del ábside detrás del altar (en continuidad con coro elevado Y=66 si dx <= 6, y transición hasta Y=63)
                    self.fill_box(x, 64, z, x, 66, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")
                    # Bóveda y tejado cónico radial de Baltard (Y=85..92)
                    self.set_block(x, 85, z, "minecraft:smooth_sandstone")
                    cone_y = int(round(86 + max(0.0, 6.5 * (1.0 - r / 13.5))))
                    self.set_block(x, cone_y, z, "minecraft:waxed_oxidized_copper" if r <= 2.2 else "minecraft:deepslate_tiles")
                elif 12.2 < r <= 14.0:
                    ang = abs(math.degrees(math.atan2(dz, dx)))
                    is_rib = (int(round(ang)) % 22) in (0, 1, 21)
                    if r <= 13.5 or is_rib:
                        for y in range(64, 87):
                            if not is_rib and (68 <= y <= 82):
                                self.set_block(x, y, z, vitraux[(int(ang) + y) % len(vitraux)])
                            else:
                                blk = "minecraft:cut_sandstone" if y in (64, 75, 85, 86) else "minecraft:smooth_sandstone"
                                self.set_block(x, y, z, blk)
                        self.set_block(x, 87, z, "minecraft:deepslate_tiles")
        # Flecha / cruz de cobre y oro coronando el ábside de Baltard
        for y in range(93, 97):
            self.set_block(cx_a + 1, y, cz, "minecraft:gold_block" if y >= 95 else "minecraft:waxed_oxidized_copper")

        # 6) Fachada Occidental Gótico-Flamígera (1320) y Torres Gemelas sobre Rue Saint-Denis (X=-565..-559)
        for x in range(-565, -559):
            for dz in range(-16, 17):
                z = cz + dz
                ad = abs(dz)
                if ad >= 9:
                    # Dos torreones campanario gemelos (North: z=-1515..-1508, South: z=-1490..-1483)
                    t_cz = cz - 12 if dz < 0 else cz + 12
                    tdx, tdz = abs(x - (-562)), abs(z - t_cz)
                    edge_t = (tdx >= 2) or (tdz >= 3)
                    for y in range(64, 90):
                        if not edge_t and y <= 76:
                            continue
                        if edge_t and (74 <= y <= 84) and (tdx == 0 or tdz == 0):
                            self.set_block(x, y, z, "minecraft:iron_bars" if y >= 78 else "minecraft:cut_sandstone")
                        else:
                            self.set_block(x, y, z, "minecraft:chiseled_sandstone" if y in (64, 72, 85, 89) else "minecraft:smooth_sandstone")
                    # Aguja piramidal en pizarra + cobre + cruz dorada (Y=90..98)
                    lvl = max(tdx, tdz)
                    if lvl <= 3:
                        for sy in range(90, 90 + (4 - lvl) * 2):
                            self.set_block(x, sy, z, "minecraft:waxed_oxidized_copper" if sy >= 96 else "minecraft:deepslate_tiles")
                    if x == -562 and z == t_cz:
                        self.set_block(x, 97, z, "minecraft:gold_block")
                        self.set_block(x, 98, z, "minecraft:gold_block")
                else:
                    # Cuerpo central de la portada oeste (abierto para triple portal transitable en ad<=2, Y=64..71)
                    is_arch_door = (ad <= 2) or (ad in (5, 6))
                    for y in range(64, 88):
                        if ad <= 2 and y <= 71:
                            self.set_block(x, y, z, "minecraft:air")
                        elif x <= -563 and (76 <= y <= 84) and math.hypot(dz, y - 80) <= 3.6:
                            # Rosetón occidental
                            self.set_block(x, y, z, vitraux[(ad + y) % len(vitraux)])
                        elif x <= -563 and ad <= 4 and y == 74:
                            self.set_block(x, y, z, "minecraft:chiseled_sandstone")
                        elif is_arch_door and y <= 69 and x == -565:
                            self.set_block(x, y, z, "minecraft:chiseled_sandstone")
                        elif y <= 84 + max(0, 6 - ad) // 2:
                            self.set_block(x, y, z, "minecraft:cut_sandstone" if y in (72, 75, 85) else "minecraft:smooth_sandstone")
        self.set_block(-564, 90, cz, "minecraft:gold_block")
        self.set_block(-564, 91, cz, "minecraft:gold_block")

    # ------------------------------------------------------------------
    # WAVE 2: Parvis Rue Saint-Denis + Mobiliario + Pelle + Cartel Fachada
    # ------------------------------------------------------------------
    def build_wave2_parvis_y_pelle(self) -> None:
        self.current_wave = "Wave2_Parvis_Saint_Denis_y_Pelle"
        cz = self.cz

        # 1) Pavimentar parvis occidental sobre Rue Saint-Denis y borde exterior alrededor del ábside/Rue du Cygne
        for x in range(-577, -565):
            for z in range(-1519, -1480):
                self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")
        for x in range(-565, -485):
            for z in (-1520, -1519, -1518, -1480, -1479):
                self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")
        for x in range(-490, -484):
            for z in range(-1516, -1482):
                if math.hypot(x - (-503), z - cz) > 14.0:
                    self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")

        # 2) 6 Farolas Oudry y 4 Bancos Davioud en el parvis y Boulevard de Sébastopol
        for lx, lz in [
            (-573, -1513),
            (-573, -1493),
            (-566, -1518),
            (-530, -1518),
            (-487, -1510),
            (-487, -1488),
        ]:
            self.set_block(lx, 64, lz, "minecraft:polished_deepslate")
            self.set_block(lx, 65, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 66, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 67, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 68, lz, "minecraft:lantern")

        for bx, bz, face in [
            (-574, -1501, "east"),
            (-574, -1495, "east"),
            (-542, -1519, "north"),
            (-486, -1499, "east"),
        ]:
            for off in (-1, 0, 1):
                tx = bx + (off if face in ("north", "south") else 0)
                tz = bz + (off if face in ("east", "west") else 0)
                self.set_block(tx, 64, tz, f"minecraft:dark_oak_stairs[facing={face}]")

        # 3) Pelle Starck oficial #2 «ÉGLISE SAINT-LEU-SAINT-GILLES» en (-568, 64, -1506) mirando oeste (yaw=90)
        px, py, pz = -568, 64, -1506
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
                "title": "ÉGLISE SAINT-LEU-SAINT-GILLES",
                "full_text": "HISTOIRE DE PARIS · 1er ARR.\nÉGLISE SAINT-LEU-SAINT-GILLES\nNef gothique (1320) · Chœur 1611 · Chevet Baltard (1858)",
                "x": px - 0.06,
                "y": py + 3.45,
                "z": pz + 0.50,
                "yaw": 90.0,
                "scale": 0.80,
                "nbt": build_pelle_starck_nbt(
                    "ÉGLISE SAINT-LEU-SAINT-GILLES",
                    "1er ARR.",
                    "Nef gothique (1320) · Chœur 1611 · Chevet Baltard (1858)",
                    90,
                    scale=0.80,
                ),
            }
        )

        # 4) Placa monumental de fachada en torre norte oeste (respaldo macizo x=-565, z=-1512..-1510, frente en -565.06)
        self.fill_box(-565, 64, -1512, -565, 70, -1510, "minecraft:smooth_sandstone")
        self.fill_box(-567, 64, -1512, -566, 70, -1510, "minecraft:air")
        self.display_entities.append(
            {
                "kind": "facade",
                "title": "ÉGLISE SAINT-LEU-SAINT-GILLES · 1320",
                "full_text": "PAROISSE ROYALE · 1320\nSAINT-LEU-SAINT-GILLES\nNef 1320 · Chevet de Baltard",
                "x": -565.06,
                "y": 67.15,
                "z": -1510.50,
                "yaw": 90.0,
                "scale": 0.45,
                "nbt": _native_plaque_nbt(
                    "PAROISSE ROYALE · 1320",
                    "SAINT-LEU-SAINT-GILLES",
                    "Nef 1320 · Chevet de Baltard",
                    yaw_deg=90.0,
                    scale=0.45,
                ),
            }
        )

    def build_all(self) -> dict[str, int]:
        self.build_wave0_clear()
        self.build_wave1_eglise()
        self.build_wave2_parvis_y_pelle()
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

        start = (-574, 64, -1507)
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
                        if 61 <= ny <= 71 and (nx, ny, nz) not in visited and walkable(nx, ny, nz):
                            visited[(nx, ny, nz)] = d + 1
                            q.append((nx, ny, nz))
                            break

        targets = {
            "spawn_tp": (-574, 64, -1507),
            "pelle_saint_leu": (-568, 64, -1506),
            "npc_victor_baltard": (-570, 64, -1504),
            "nave_central": (-545, 64, -1499),
            "coro_elevado_y67": (-515, 67, -1499),
            "cripta_y62": (-515, 62, -1499),
            "abside_sebastopol": (-488, 64, -1499),
            "rue_du_cygne": (-530, 64, -1518),
        }
        res: dict[str, Any] = {}
        all_ok = True
        for name, tgt in targets.items():
            best = None
            radius = 0 if name in ("spawn_tp", "npc_victor_baltard", "cripta_y62") else 3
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
                "Tags": ["paris_saint_leu_hero"],
                "transformation": {"scale": [d["scale"]] * 3},
            }
            flags = aq.audit_single_text_display_3d(ov, sim).get("flags", [])
            if flags:
                issues.append({"source": "NEW", "pos": sim["Pos"], "flags": flags, "text": d["title"]})

        for ent in self.world.iter_entities_in_bbox(-605, -455, -1550, -1450):
            if ent.get("id") != "minecraft:text_display":
                continue
            if "paris_saint_leu_hero" in (ent.get("Tags") or []):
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
        img = Image.new("RGB", (1180, 620), (16, 20, 28))
        draw = ImageDraw.Draw(img)

        pw = (self.bbox[1] - self.bbox[0]) + 1
        ph = (self.bbox[3] - self.bbox[2]) + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (20, 26, 34)
        for ix in range(pw):
            x = self.bbox[0] + ix
            for iz in range(ph):
                z = self.bbox[2] + iz
                for y in range(100, 60, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        rgb = BLOCK_RGB.get(b, (180, 180, 180))
                        shade = min(1.22, 0.72 + max(0, y - 61) * 0.01)
                        top[iz, ix] = tuple(min(255, int(v * shade)) for v in rgb)
                        break
        top_im = Image.fromarray(top).resize((pw * 5, ph * 5), Image.Resampling.NEAREST)
        img.paste(top_im, (24, 58))
        draw.text((24, 36), "Planta: Fachada Oeste (-565) -> Nave -> Coro (1611) & Abside semicircular Baltard (-490)", fill=(245, 210, 120))
        for nm, info in bfs.items():
            tx, _, tz = info["pos"]
            px = 24 + int((tx - self.bbox[0]) * 5)
            pz = 58 + int((tz - self.bbox[2]) * 5)
            col = (60, 240, 130) if info["ok"] else (255, 65, 65)
            draw.ellipse([px - 5, pz - 5, px + 5, pz + 5], fill=col, outline=(0, 0, 0))
            draw.text((px + 7, pz - 6), nm, fill=(240, 248, 255))

        # Alzado Sur completo (X=-568..-487, Y=61..100)
        sx0, sx1, sy0, sy1 = -568, -487, 61, 100
        s_arr = np.zeros((sy1 - sy0 + 1, sx1 - sx0 + 1, 3), dtype=np.uint8)
        s_arr[:, :] = (18, 28, 42)
        for ix, x in enumerate(range(sx0, sx1 + 1)):
            for y in range(sy0, sy1 + 1):
                for z in range(-1481, -1519, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        s_arr[sy1 - y, ix] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        s_im = Image.fromarray(s_arr).resize(((sx1 - sx0 + 1) * 6, (sy1 - sy0 + 1) * 5), Image.Resampling.NEAREST)
        img.paste(s_im, (580, 66))
        draw.text((580, 44), "Alzado Sur · Torres Gemelas (1320), Nave, Coro elevado y Abside de Baltard (1858)", fill=(245, 210, 120))

        # Alzado Frontal Oeste sobre Rue Saint-Denis (Z=-1518..-1480, Y=61..100)
        wz0, wz1 = -1518, -1480
        w_arr = np.zeros((sy1 - sy0 + 1, wz1 - wz0 + 1, 3), dtype=np.uint8)
        w_arr[:, :] = (18, 28, 42)
        for iz, z in enumerate(range(wz0, wz1 + 1)):
            for y in range(sy0, sy1 + 1):
                for x in range(-567, -555):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        w_arr[sy1 - y, iz] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        w_im = Image.fromarray(w_arr).resize(((wz1 - wz0 + 1) * 10, (sy1 - sy0 + 1) * 5), Image.Resampling.NEAREST)
        img.paste(w_im, (580, 350))
        draw.text((580, 326), "Fachada Oeste · Portada, Roseton y Torreones sobre Rue Saint-Denis", fill=(245, 210, 120))

        draw.text((24, 10), "FASE B · BLOQUE 5: EGLISE SAINT-LEU-SAINT-GILLES (1320-1858)", fill=(248, 232, 182))
        img.save(ELEVATIONS_PNG)
        return ELEVATIONS_PNG

    def render_isometric_3d(self, ov: OverlayWorld) -> Path:
        w_im, h_im = 1140, 680
        canvas = np.full((h_im, w_im, 3), (15, 22, 34), dtype=np.uint8)
        zbuf = np.full((h_im, w_im), -1e9, dtype=np.float32)

        ox, oy = w_im // 2, 460
        cx_r, cz_r = -528.0, -1499.0
        sx, sy, sz = 4.6, 2.7, 5.2
        for (x, y, z), raw_b in self.voxels.items():
            b = base_block_id(raw_b)
            if b == "minecraft:air" or y < 62:
                continue
            rx = x - cx_r
            rz = z - cz_r
            ry = y - 62
            px = int(round(ox + (rx * 0.86 + rz * 0.50) * sx))
            py = int(round(oy + (rz * 0.86 - rx * 0.50) * sy - ry * sz))
            depth = -(rx * 0.50 - rz * 0.86) + ry * 0.01
            rgb = BLOCK_RGB.get(b, (200, 195, 185))
            shade = min(1.18, 0.76 + max(0, ry) * 0.01)
            col = tuple(min(255, int(v * shade)) for v in rgb)
            for dx in (0, 1):
                for dy in (0, 1):
                    ix, iy = px + dx, py + dy
                    if 0 <= ix < w_im and 0 <= iy < h_im and depth >= zbuf[iy, ix]:
                        zbuf[iy, ix] = depth
                        canvas[iy, ix] = col

        im = Image.fromarray(canvas)
        draw = ImageDraw.Draw(im)
        draw.text((24, 16), "VISTA 3D ISOMETRICA (SUROESTE) - EGLISE SAINT-LEU-SAINT-GILLES", fill=(248, 232, 182))
        draw.text((24, 38), "Fachada occidental de 1320 · Contrafuertes de Rue du Cygne · Abside neogotico de Victor Baltard (1858)", fill=(135, 220, 250))
        im.save(ISO_3D_PNG)
        return ISO_3D_PNG


def _summon_npc_cmd() -> str:
    custom_name = '{text:"Victor Baltard",color:"gold",bold:1b}'
    nbt = (
        f'{{CustomName:{custom_name},CustomNameVisible:1b,'
        f'Silent:1b,Invulnerable:1b,NoAI:1b,PersistenceRequired:1b,'
        f'Rotation:[60.0f,0.0f],'
        f'VillagerData:{{level:5,profession:"minecraft:mason",type:"minecraft:plains"}},'
        f'Tags:["paris_npc_id_saint_leu_saint_gilles","paris_chronicle_npc"]}}'
    )
    return f"execute unless entity @e[tag=paris_npc_id_saint_leu_saint_gilles] run summon minecraft:villager -569.50 64.00 -1503.50 {nbt}"


def inject_live(builder: SaintLeuBuilder, batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    regions = [
        ("Wave0_Clear_Saint_Leu", "forceload add -592 -1536 -480 -1472"),
        ("Wave1_Eglise_Saint_Leu_Saint_Gilles", "forceload add -576 -1536 -480 -1472"),
        ("Wave2_Parvis_Saint_Denis_y_Pelle", "forceload add -592 -1536 -480 -1472"),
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
    mc_bridge.request_json("/mcp/command", {"command": "forceload add -592 -1536 -480 -1472"})
    time.sleep(0.25)

    for cleanup in (
        "kill @e[tag=paris_saint_leu_hero]",
        "execute positioned -568 64 -1506 if entity @e[tag=paris_history_plaque,distance=..6] run kill @e[tag=paris_history_plaque,distance=..6]",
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
    print(f"  [Live] Carteles Pelle + Fachada creados: {len(builder.display_entities)}", flush=True)

    res_npc = mc_bridge.request_json("/mcp/command", {"command": _summon_npc_cmd()})
    print(f"  [Live] Guía NPC Victor Baltard (saint_leu_saint_gilles): ok={res_npc.get('ok')}", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== FASE B BLOQUE 5 · ÉGLISE SAINT-LEU-SAINT-GILLES EN VIVO ({total_sent:,} bloques + /mcp/save OK) ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="Quartier 2 · Fase B Bloque 5: Église Saint-Leu-Saint-Gilles")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida BFS 3D, auditoría 3D y genera vistas previas.")
    grp.add_argument("--live", action="store_true", help="Inyecta en Minecraft y guarda con /mcp/save.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    builder = SaintLeuBuilder(world)
    counts = builder.build_all()
    ov = builder._build_overlay()
    bfs_ok, bfs = builder.verify_walkability(ov)
    signs_ok, sign_issues = builder.verify_3d_signs(ov)
    p_elev = builder.render_elevations(ov, bfs)
    p_iso = builder.render_isometric_3d(ov)

    print("=" * 88)
    print(
        f"SAINT-LEU VALIDACIÓN | Vóxeles: {counts['total_voxels']:,} | "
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
        raise SystemExit("Fallo de conectividad peatonal BFS 3D en Saint-Leu-Saint-Gilles.")
    if not signs_ok:
        raise SystemExit(f"Fallo de auditoría 3D: {len(sign_issues)} defectos simulados.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft. Saint-Leu-Saint-Gilles verificada al 100%.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
