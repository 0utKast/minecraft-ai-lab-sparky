#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Quartier 2 (Halles) Fase B · Bloque 2:
  Placa #3 «Les Halles» (Canopée des Halles, Jardin Nelson-Mandela & Pavillon Baltard)

Incluye:
  1. Wave0_Clear_Canopee_Box:
     - Limpia la cubierta provisional de Fase A en X=[-858..-650], Z=[-1268..-1120]
       respetando Z >= -1118 (Rue Berger) y la franja del cartel `ALLÉE ANDRÉ BRETON`.
  2. Wave1_Canopee_des_Halles (X=[-854..-656], Z=[-1260..-1128]):
     - Gran cubierta orgánica ondulante en vidrio dorado/ámbar translúcido (`yellow_stained_glass`,
       `white_stained_glass`) con costillas estructurales calizas (`smooth_sandstone`), gran arco
       de bienvenida occidental («La Grande Voûte») y patio central abierto a cielo descubierto
       descendiendo por escalinatas ceremoniales hasta Y=60 con lámina de agua reflectante.
  3. Wave2_Jardin_Mandela_y_Pavillon_Baltard (X=[-1166..-860], Z=[-1282..-1120]):
     - Reconstrucción evocadora del histórico «Pavillon Baltard» (1854–1971) en hierro fundido
       verde (`dark_prismarine`, `deepslate_brick_wall`, `iron_bars`), vitrales, linterna doble
       y puestos interiores de mercado transitables en X=[-1148..-1114], Z=[-1258..-1232].
     - Gran paseo central del Jardin Nelson-Mandela con fuente circular en (-980, 64, -1194),
       parterres florales, 8 bancos Davioud, 10 farolas Oudry, Pelle Starck en (-1162, 64, -1275)
       y NPC Émile Zola en (-1158.5, 64.0, -1273.5).

Uso:
  python paris_notre_dame/build_q02_plaque2_les_halles.py --dry-run
  python paris_notre_dame/build_q02_plaque2_les_halles.py --live
"""

from __future__ import annotations

import argparse
import json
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
ELEVATIONS_PNG = PARIS_DIR / "q02_plaque2_les_halles_elevations.png"
ISO_3D_PNG = PARIS_DIR / "q02_plaque2_les_halles_iso_3d.png"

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
    "minecraft:dirt",
    "minecraft:grass_block",
    "minecraft:andesite",
    "minecraft:polished_andesite",
    "minecraft:cobblestone",
    "minecraft:gravel",
    "minecraft:stone_bricks",
    "minecraft:smooth_stone",
    "minecraft:smooth_stone_slab",
    "minecraft:sandstone",
    "minecraft:cut_sandstone",
    "minecraft:chiseled_sandstone",
    "minecraft:smooth_sandstone",
    "minecraft:smooth_sandstone_slab",
    "minecraft:smooth_sandstone_stairs",
    "minecraft:end_stone_bricks",
    "minecraft:polished_deepslate",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_brick_wall",
    "minecraft:deepslate_tiles",
    "minecraft:gray_concrete",
    "minecraft:dark_prismarine",
    "minecraft:dark_oak_stairs",
    "minecraft:dark_oak_planks",
    "minecraft:dark_oak_slab",
    "minecraft:spruce_planks",
    "minecraft:barrel",
    "minecraft:iron_bars",
    "minecraft:gold_block",
    "minecraft:waxed_oxidized_copper",
    "minecraft:yellow_stained_glass",
    "minecraft:orange_stained_glass",
    "minecraft:white_stained_glass",
    "minecraft:light_blue_stained_glass",
    "minecraft:light_blue_stained_glass_pane",
    "minecraft:water",
    "minecraft:lantern",
    "minecraft:sea_lantern",
    "minecraft:poppy",
    "minecraft:dandelion",
    "minecraft:cornflower",
    "minecraft:peony",
}

BLOCK_RGB: dict[str, tuple[int, int, int]] = dict(_HERO_RGB)
BLOCK_RGB.update(
    {
        "minecraft:grass_block": (98, 158, 74),
        "minecraft:andesite": (132, 134, 136),
        "minecraft:polished_andesite": (146, 148, 150),
        "minecraft:gravel": (150, 146, 140),
        "minecraft:cut_sandstone": (219, 206, 168),
        "minecraft:chiseled_sandstone": (212, 198, 156),
        "minecraft:smooth_sandstone": (224, 212, 174),
        "minecraft:smooth_sandstone_stairs": (224, 212, 174),
        "minecraft:smooth_sandstone_slab": (224, 212, 174),
        "minecraft:polished_deepslate": (68, 72, 78),
        "minecraft:deepslate_bricks": (62, 65, 72),
        "minecraft:deepslate_brick_wall": (62, 65, 72),
        "minecraft:deepslate_tiles": (54, 57, 63),
        "minecraft:gray_concrete": (70, 74, 80),
        "minecraft:dark_prismarine": (48, 92, 82),
        "minecraft:dark_oak_planks": (74, 50, 32),
        "minecraft:dark_oak_stairs": (76, 52, 34),
        "minecraft:spruce_planks": (118, 88, 52),
        "minecraft:barrel": (122, 88, 50),
        "minecraft:gold_block": (236, 196, 62),
        "minecraft:waxed_oxidized_copper": (82, 154, 132),
        "minecraft:yellow_stained_glass": (238, 204, 86),
        "minecraft:orange_stained_glass": (228, 148, 62),
        "minecraft:white_stained_glass": (236, 244, 248),
        "minecraft:light_blue_stained_glass": (142, 192, 224),
        "minecraft:light_blue_stained_glass_pane": (142, 192, 224),
        "minecraft:water": (62, 128, 212),
        "minecraft:lantern": (246, 214, 120),
    }
)


def _native_plaque_nbt(header: str, title: str, subtitle: str, yaw_deg: float, scale: float = 0.45, tag: str = "paris_les_halles_hero") -> str:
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


class LesHallesBuilder:
    """Construye la Canopée des Halles, el Pavillon Baltard y el Jardin Nelson-Mandela."""

    def __init__(self, world: aq.AnvilWorld) -> None:
        self.world = world
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.current_wave = "Wave0_Clear_Canopee_Box"
        self.display_entities: list[dict[str, Any]] = []
        self.bbox = (-1174, -646, -1286, -1118)
        self.protected_signs: list[tuple[int, int]] = [(-922, -1144), (-1168, -1275), (-980, -1260)]

    def set_block(self, x: int, y: int, z: int, blk: str) -> None:
        if any(abs(x - sx) <= 2 and abs(z - sz) <= 2 for sx, sz in self.protected_signs) and y >= 64:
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
    # WAVE 0: Limpiar la caja provisional de Fase A de La Canopée
    # ------------------------------------------------------------------
    def build_wave0_clear(self) -> None:
        self.current_wave = "Wave0_Clear_Canopee_Box"
        for x in range(-858, -650):
            for z in range(-1266, -1121):
                for y in range(64, 96):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")
                self.set_block(x, 63, z, "minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:polished_andesite")

    # ------------------------------------------------------------------
    # WAVE 1: La Canopée des Halles & Patio Hundido (X=-854..-656, Z=-1260..-1128)
    # ------------------------------------------------------------------
    def build_wave1_canopee(self) -> None:
        self.current_wave = "Wave1_Canopee_des_Halles"
        cx, cz = -755.0, -1194.0

        # 1) Patio hundido central en Y=60 con escalinatas amplias al oeste y al este (sin huecos en paso)
        for x in range(-854, -655):
            for z in range(-1260, -1127):
                # Suelo exterior alrededor del patio
                in_bowl = (-792 <= x <= -718) and (-1208 <= z <= -1180)
                if not in_bowl:
                    self.set_block(x, 63, z, "minecraft:smooth_sandstone" if (x + z) % 4 else "minecraft:polished_andesite")
                    continue

                # Escalinata ceremonial Oeste (-792..-788) y Este (-722..-718) para bajar suave Y=63 -> Y=60
                if -792 <= x <= -789:
                    step_y = 63 - (x - (-792))
                    for y in range(59, step_y + 1):
                        self.set_block(x, y, z, "minecraft:smooth_sandstone" if y == step_y else "minecraft:stone")
                    for y in range(step_y + 1, 66):
                        self.set_block(x, y, z, "minecraft:air")
                elif -721 <= x <= -718:
                    step_y = 60 + (x - (-721))
                    for y in range(59, step_y + 1):
                        self.set_block(x, y, z, "minecraft:smooth_sandstone" if y == step_y else "minecraft:stone")
                    for y in range(step_y + 1, 66):
                        self.set_block(x, y, z, "minecraft:air")
                else:
                    # Patio inferior nivel Y=60 (suelo firme en Y=59 y lámina agua reflectante en el centro)
                    self.set_block(x, 59, z, "minecraft:stone")
                    is_pool = (-768 <= x <= -742) and (-1199 <= z <= -1189)
                    if is_pool and (abs(x - cx) <= 12 and abs(z - cz) <= 4):
                        self.set_block(x, 60, z, "minecraft:water")
                        self.set_block(x, 59, z, "minecraft:polished_deepslate")
                    elif is_pool:
                        self.set_block(x, 60, z, "minecraft:smooth_stone_slab")
                    else:
                        self.set_block(x, 60, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")
                    for y in range(61, 65):
                        self.set_block(x, y, z, "minecraft:air")

        # Barandilla perimetral de vidrio en los bordes norte/sur del patio hundido (dejando abiertas escaleras E/O)
        for x in range(-788, -721):
            for bz in (-1209, -1179):
                self.set_block(x, 64, bz, "minecraft:light_blue_stained_glass_pane")

        # 2) Gran cubierta orgánica ondulante con óculo central abierto sobre el patio
        for x in range(-854, -655):
            for z in range(-1260, -1127):
                # Óculo elíptico abierto sobre el patio central (deja entrar la luz del cielo al patio!)
                norm_oculus = ((x - cx) / 48.0) ** 2 + ((z - cz) / 24.0) ** 2
                if norm_oculus < 1.0:
                    continue

                # Altura orgánica estilo hoja curvada de Berger & Anziutti: sube hacia las alas N/S y el arco oeste
                dist_z = abs(z - cz)
                wave_x = math.cos((x - cx) / 98.0 * math.pi * 0.5)
                canopy_y = int(round(73.0 + 7.5 * math.sin(min(1.0, dist_z / 66.0) * math.pi) + 3.5 * max(0.0, wave_x)))
                # Gran arco oeste elevado de bienvenida («La Grande Voûte», X=-854..-832)
                if x <= -830 and abs(z - cz) <= 28:
                    canopy_y = max(canopy_y, int(round(75.0 + 7.0 * math.cos((z - cz) / 28.0 * math.pi * 0.5))))

                # Costillas estructurales calizas cada 12 bloques en X y bordes del óculo
                is_rib = (x % 12 == 0) or (z % 14 == 0) or (1.0 <= norm_oculus <= 1.14)
                is_crest = (canopy_y >= 82)
                blk = (
                    "minecraft:smooth_sandstone"
                    if is_rib
                    else ("minecraft:orange_stained_glass" if is_crest else ("minecraft:yellow_stained_glass" if (x + z) % 3 else "minecraft:white_stained_glass"))
                )
                self.set_block(x, canopy_y, z, blk)
                if is_rib:
                    self.set_block(x, canopy_y - 1, z, "minecraft:cut_sandstone")

        # 3) Grandes pilares gemelos esculturales sosteniendo las alas de La Canopée (lejos de las aceras axiales)
        for px in (-848, -812, -755, -698, -662):
            for pz in (-1250, -1224, -1164, -1138):
                dist_z = abs(pz - cz)
                wave_x = math.cos((px - cx) / 98.0 * math.pi * 0.5)
                top_y = int(round(73.0 + 7.5 * math.sin(min(1.0, dist_z / 66.0) * math.pi) + 3.5 * max(0.0, wave_x)))
                for dx in (0, 1):
                    for dz in (0, 1):
                        for y in range(64, top_y):
                            self.set_block(px + dx, y, pz + dz, "minecraft:chiseled_sandstone" if y in (64, top_y - 1) else "minecraft:smooth_sandstone")
                self.set_block(px, 68, pz - 1, "minecraft:sea_lantern")

        # Respaldo de 3 bloques (Z=-1225..-1223) + cartel institucional enrasado de La Canopée sobre pilar oeste (-848, -1224)
        for rz in (-1225, -1224, -1223):
            for ry in (64, 65, 66, 67, 68, 69):
                self.set_block(-848, ry, rz, "minecraft:smooth_sandstone" if ry != 64 else "minecraft:chiseled_sandstone")
        self.display_entities.append(
            {
                "kind": "monument",
                "title": "LA CANOPÉE DES HALLES (2016)",
                "x": -848.06,
                "y": 67.10,
                "z": -1223.50,
                "yaw": 90.0,
                "scale": 0.48,
                "nbt": _native_plaque_nbt(
                    "FORUM DES HALLES · 2016",
                    "LA CANOPÉE DES HALLES",
                    "Architectes Patrick Berger & Jacques Anziutti",
                    yaw_deg=90.0,
                    scale=0.48,
                ),
            }
        )

    # ------------------------------------------------------------------
    # WAVE 2: Pavillon Baltard (1854) + Jardin Nelson-Mandela + Pelle & Zola
    # ------------------------------------------------------------------
    def build_wave2_mandela_and_baltard(self) -> None:
        self.current_wave = "Wave2_Jardin_Mandela_y_Pavillon_Baltard"

        # 1) Jardín Nelson-Mandela (paseos, césped, fuentes y limpieza de obstáculos)
        # Limpiar zona del Pavillon Baltard y paseo conector Norte-Sur desde el Pelle
        bx0, bx1, bz0, bz1 = -1148, -1114, -1258, -1232
        for x in range(bx0 - 4, bx1 + 5):
            for z in range(bz0 - 4, bz1 + 5):
                for y in range(64, 86):
                    self.set_block(x, y, z, "minecraft:air")
                self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")

        # Paseo central eje Este-Oeste (Allée Jules-Supervielle: Z=-1202..-1186, X=-1165..-855)
        for x in range(-1165, -854):
            for z in range(-1202, -1185):
                for y in range(64, 72):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")
                is_edge = z in (-1202, -1186)
                self.set_block(x, 63, z, "minecraft:cut_sandstone" if is_edge else ("minecraft:smooth_sandstone" if (x + z) % 4 else "minecraft:polished_andesite"))

        # Paseo norte-sur conector desde Pelle (-1162, -1275) y Baltard (-1131, -1245) hacia eje central
        for x in range(-1164, -1154):
            for z in range(-1278, -1242):
                for y in range(64, 72):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")
                self.set_block(x, 63, z, "minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:polished_andesite")
        for x in range(-1136, -1126):
            for z in range(-1232, -1186):
                for y in range(64, 72):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")
                self.set_block(x, 63, z, "minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:polished_andesite")

        # Fuente circular del Jardin Nelson-Mandela en (-980, 63..66, -1194)
        fx, fz = -980, -1194
        for dx in range(-6, 7):
            for dz in range(-6, 7):
                d = math.hypot(dx, dz)
                if d <= 6.2:
                    for y in range(64, 72):
                        self.set_block(fx + dx, y, fz + dz, "minecraft:air")
                    self.set_block(fx + dx, 63, fz + dz, "minecraft:polished_deepslate")
                    if 4.8 <= d <= 6.0:
                        self.set_block(fx + dx, 64, fz + dz, "minecraft:smooth_stone_slab")
                    elif d < 4.8:
                        self.set_block(fx + dx, 64, fz + dz, "minecraft:water")
        self.set_block(fx, 64, fz, "minecraft:chiseled_sandstone")
        self.set_block(fx, 65, fz, "minecraft:smooth_sandstone")
        self.set_block(fx, 66, fz, "minecraft:sea_lantern")

        # 2) Evocador «Pavillon Baltard» (1854–1971) en hierro fundido verde y cristal (-1148..-1114, -1258..-1232)
        cx_b = (bx0 + bx1) // 2
        cz_b = (bz0 + bz1) // 2
        col_xs = (-1148, -1140, -1131, -1122, -1114)
        col_zs = (-1258, -1250, -1240, -1232)

        # Columnata de fundición «vert Baltard» (`dark_prismarine` + `deepslate_brick_wall`) + vigas y arcos
        for x in range(bx0, bx1 + 1):
            for z in range(bz0, bz1 + 1):
                on_perim = x in (bx0, bx1) or z in (bz0, bz1)
                is_col = (x in col_xs) and (z in col_zs)
                # Portales abiertos en los 4 ejes centrales para atravesar libremente el pabellón
                in_arch_ew = z in (bx0,) or (abs(z - cz_b) <= 3 and x in (bx0, bx1))
                in_arch_ns = abs(x - cx_b) <= 4 and z in (bz0, bz1)

                if is_col:
                    self.set_block(x, 64, z, "minecraft:polished_deepslate")
                    for y in range(65, 74):
                        self.set_block(x, y, z, "minecraft:dark_prismarine" if y in (65, 69, 73) else "minecraft:deepslate_brick_wall")
                elif on_perim:
                    # Enjutas caladas de hierro + zócalo bajo (salvo arcos de entrada abiertos)
                    if not (in_arch_ew or in_arch_ns):
                        self.set_block(x, 64, z, "minecraft:dark_prismarine")
                        for y in range(65, 69):
                            self.set_block(x, y, z, "minecraft:light_blue_stained_glass" if x % 2 == z % 2 else "minecraft:white_stained_glass")
                    for y in range(70, 74):
                        self.set_block(x, y, z, "minecraft:iron_bars" if y in (70, 71) else ("minecraft:white_stained_glass" if y == 72 else "minecraft:dark_prismarine"))

                # Cubierta escalonada de zinc/pizarra a dos niveles con lucernario central (Y=74..82)
                dx_e = min(x - bx0, bx1 - x)
                dz_e = min(z - bz0, bz1 - z)
                edge_d = min(dx_e, dz_e)
                if edge_d <= 6:
                    ry = 74 + edge_d // 2
                    self.set_block(x, ry, z, "minecraft:deepslate_tiles" if edge_d % 2 == 0 else "minecraft:waxed_oxidized_copper")
                else:
                    # Linterna acristalada elevada del pabellón
                    l_d = edge_d - 7
                    is_lin_wall = (dx_e == 7 or dz_e == 7)
                    if is_lin_wall:
                        self.set_block(x, 78, z, "minecraft:white_stained_glass")
                        self.set_block(x, 79, z, "minecraft:dark_prismarine")
                    self.set_block(x, 80 + min(2, l_d // 3), z, "minecraft:waxed_oxidized_copper" if l_d >= 5 else "minecraft:deepslate_tiles")

        # Respaldo sólido + placa conmemorativa en el pórtico oeste de Pavillon Baltard (X=-1148, Z=-1250..-1246 -> cara oeste)
        for rz in (-1251, -1250, -1249):
            for ry in (65, 66, 67, 68):
                self.set_block(-1148, ry, rz, "minecraft:dark_prismarine")
        self.display_entities.append(
            {
                "kind": "pavillon",
                "title": "PAVILLON BALTARD (1854–1971)",
                "x": -1148.06,
                "y": 67.10,
                "z": -1250.00,
                "yaw": 90.0,
                "scale": 0.45,
                "nbt": _native_plaque_nbt(
                    "HALLES CENTRALES · 1854",
                    "PAVILLON VICTOR BALTARD",
                    "Architecture de fer, fonte et verre · «Le Ventre de Paris»",
                    yaw_deg=90.0,
                    scale=0.45,
                ),
            }
        )

        # Puestos interiores de mercado bajo el Pavillon Baltard (sin bloquear los pasillos centrales)
        for sx, sz in [(-1142, -1252), (-1120, -1252), (-1142, -1238), (-1120, -1238)]:
            self.fill_box(sx - 2, 64, sz, sx + 2, 64, sz, "minecraft:spruce_planks")
            self.set_block(sx - 2, 65, sz, "minecraft:barrel")
            self.set_block(sx, 65, sz, "minecraft:gold_block")
            self.set_block(sx + 2, 65, sz, "minecraft:poppy")
            self.set_block(sx, 71, sz, "minecraft:lantern")

        # 3) 8 Bancos Davioud y 10 Farolas Oudry a lo largo del eje del Jardin Nelson-Mandela
        for bx, bz, face in [
            (-1115, -1201, "south"),
            (-1075, -1201, "south"),
            (-1015, -1201, "south"),
            (-935, -1201, "south"),
            (-1115, -1187, "north"),
            (-1075, -1187, "north"),
            (-1015, -1187, "north"),
            (-935, -1187, "north"),
        ]:
            self.set_block(bx - 1, 64, bz, f"minecraft:dark_oak_stairs[facing={face}]")
            self.set_block(bx, 64, bz, f"minecraft:dark_oak_stairs[facing={face}]")
            self.set_block(bx + 1, 64, bz, f"minecraft:dark_oak_stairs[facing={face}]")

        for lx, lz in [
            (-1152, -1262),
            (-1120, -1204),
            (-1050, -1204),
            (-960, -1204),
            (-885, -1204),
            (-1120, -1184),
            (-1050, -1184),
            (-960, -1184),
            (-885, -1184),
            (-858, -1194),
        ]:
            self.set_block(lx, 64, lz, "minecraft:polished_deepslate")
            self.set_block(lx, 65, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 66, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 67, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 68, lz, "minecraft:lantern")

        # 4) Pelle Starck oficial «LES HALLES» en (-1162, 64, -1275) mirando al sur (yaw=0.0)
        px, py, pz = -1162, 64, -1275
        pelle_blocks: dict[tuple[int, int, int], str] = {}
        add_pelle_blocks(pelle_blocks, px, py, pz)
        for pt, blk in pelle_blocks.items():
            self.set_block(pt[0], pt[1], pt[2], blk)
        self.fill_box(px - 1, py + 4, pz - 1, px + 1, py + 5, pz + 1, "minecraft:air")
        self.set_block(px, py + 3, pz, "minecraft:gray_concrete")
        self.set_block(px, py + 4, pz, "minecraft:smooth_stone_slab")
        self.display_entities.append(
            {
                "kind": "pelle",
                "title": "LES HALLES",
                "x": px + 0.5,
                "y": py + 3.45,
                "z": pz + 1.06,
                "yaw": 0.0,
                "scale": 0.80,
                "nbt": build_pelle_starck_nbt(
                    "LES HALLES",
                    "1er ARR.",
                    "Du Ventre de Paris à la Canopée (1137–2016)",
                    0,
                    scale=0.80,
                ),
            }
        )

    def build_all(self) -> dict[str, int]:
        self.build_wave0_clear()
        self.build_wave1_canopee()
        self.build_wave2_mandela_and_baltard()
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

        start = (-1162, 64, -1272)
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
                        if 59 <= ny <= 67 and (nx, ny, nz) not in visited and walkable(nx, ny, nz):
                            visited[(nx, ny, nz)] = d + 1
                            q.append((nx, ny, nz))
                            break

        targets = {
            "pelle_starck": (-1162, 64, -1275),
            "npc_emile_zola": (-1159, 64, -1274),
            "pavillon_baltard": (-1131, 64, -1245),
            "fontaine_mandela": (-980, 64, -1187),
            "canopee_grande_voute": (-850, 64, -1194),
            "canopee_patio_hundido": (-770, 61, -1194),
        }
        res: dict[str, Any] = {}
        all_ok = True
        for name, tgt in targets.items():
            best = None
            for ox in range(-4, 5):
                for oz in range(-4, 5):
                    for oy in range(-1, 2):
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
            sim = {
                "id": "minecraft:text_display",
                "Pos": [d["x"], d["y"], d["z"]],
                "Rotation": [d["yaw"], 0.0],
                "text": {"text": "", "extra": [{"text": d["title"], "color": "white", "bold": 1}]},
                "Tags": ["paris_les_halles_hero"],
                "transformation": {"scale": [d["scale"]] * 3},
            }
            flags = aq.audit_single_text_display_3d(ov, sim).get("flags", [])
            if flags:
                issues.append({"source": "NEW", "pos": sim["Pos"], "flags": flags, "text": d["title"]})

        for ent in self.world.iter_entities_in_bbox(-1220, -630, -1300, -1080):
            if ent.get("id") != "minecraft:text_display":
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
        img = Image.new("RGB", (1160, 620), (16, 20, 28))
        draw = ImageDraw.Draw(img)

        pw = (self.bbox[1] - self.bbox[0]) // 2 + 1
        ph = (self.bbox[3] - self.bbox[2]) // 2 + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (20, 26, 34)
        for ix in range(pw):
            x = self.bbox[0] + ix * 2
            for iz in range(ph):
                z = self.bbox[2] + iz * 2
                for y in range(90, 58, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        rgb = BLOCK_RGB.get(b, (180, 180, 180))
                        shade = min(1.22, 0.72 + max(0, y - 58) * 0.01)
                        top[iz, ix] = tuple(min(255, int(v * shade)) for v in rgb)
                        break
        top_im = Image.fromarray(top).resize((pw * 3, ph * 3), Image.Resampling.NEAREST)
        img.paste(top_im, (24, 58))
        draw.text((24, 36), "Planta: Pavillon Baltard (NO), Jardin Nelson-Mandela y La Canopée con Patio Central (E)", fill=(245, 210, 120))
        for nm, info in bfs.items():
            tx, _, tz = info["pos"]
            px = 24 + int(((tx - self.bbox[0]) / 2.0) * 3)
            pz = 58 + int(((tz - self.bbox[2]) / 2.0) * 3)
            col = (60, 240, 130) if info["ok"] else (255, 65, 65)
            draw.ellipse([px - 5, pz - 5, px + 5, pz + 5], fill=col, outline=(0, 0, 0))
            draw.text((px + 7, pz - 6), nm, fill=(240, 248, 255))

        # Alzado Sur de La Canopée (X=-860..-650, Y=58..90)
        sx0, sx1, sy0, sy1 = -860, -650, 58, 90
        c_arr = np.zeros((sy1 - sy0 + 1, sx1 - sx0 + 1, 3), dtype=np.uint8)
        c_arr[:, :] = (18, 28, 42)
        for ix, x in enumerate(range(sx0, sx1 + 1)):
            for y in range(sy0, sy1 + 1):
                for z in range(-1125, -1262, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        c_arr[sy1 - y, ix] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        c_im = Image.fromarray(c_arr).resize(((sx1 - sx0 + 1) * 3, (sy1 - sy0 + 1) * 4), Image.Resampling.NEAREST)
        img.paste(c_im, (24, 380))
        draw.text((24, 358), "Alzado Sur · La Canopée des Halles (Grande Voûte Oeste + Óculo + Alas Ondulantes)", fill=(245, 210, 120))

        # Alzado Sur de Pavillon Baltard (X=-1152..-1110, Y=62..84)
        bx0, bx1, by0, by1 = -1152, -1110, 62, 85
        b_arr = np.zeros((by1 - by0 + 1, bx1 - bx0 + 1, 3), dtype=np.uint8)
        b_arr[:, :] = (18, 28, 42)
        for ix, x in enumerate(range(bx0, bx1 + 1)):
            for y in range(by0, by1 + 1):
                for z in range(-1228, -1260, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        b_arr[by1 - y, ix] = BLOCK_RGB.get(b, (180, 180, 180))
                        break
        b_im = Image.fromarray(b_arr).resize(((bx1 - bx0 + 1) * 9, (by1 - by0 + 1) * 6), Image.Resampling.NEAREST)
        img.paste(b_im, (710, 380))
        draw.text((710, 358), "Alzado Sur · Pavillon Baltard (1854)", fill=(245, 210, 120))

        draw.text((24, 10), "FASE B · BLOQUE 2: LES HALLES — LA CANOPÉE, JARDIN MANDELA & PAVILLON BALTARD", fill=(248, 232, 182))
        img.save(ELEVATIONS_PNG)
        return ELEVATIONS_PNG

    def render_isometric_3d(self, ov: OverlayWorld) -> Path:
        w_im, h_im = 1140, 680
        canvas = np.full((h_im, w_im, 3), (15, 22, 34), dtype=np.uint8)
        zbuf = np.full((h_im, w_im), -1e9, dtype=np.float32)

        ox, oy = w_im // 2, 430
        cx_r, cz_r = -920.0, -1200.0
        sx, sy, sz = 1.65, 0.95, 2.6
        for (x, y, z), raw_b in self.voxels.items():
            b = base_block_id(raw_b)
            if b == "minecraft:air" or y < 59:
                continue
            rx = x - cx_r
            rz = z - cz_r
            ry = y - 60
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
        draw.text((24, 16), "VISTA 3D ISOMÉTRICA (SUROESTE) — LES HALLES: PAVILLON BALTARD, JARDIN MANDELA & LA CANOPÉE", fill=(248, 232, 182))
        draw.text((24, 38), "Cubierta ondulante ámbar con patio hundido central · Pavillon Baltard de hierro y cristal · Paseo axial", fill=(135, 220, 250))
        im.save(ISO_3D_PNG)
        return ISO_3D_PNG


def _summon_npc_cmd() -> str:
    custom_name = '{text:"Émile Zola",color:"gold",bold:1b}'
    nbt = (
        f'{{CustomName:{custom_name},CustomNameVisible:1b,'
        f'Silent:1b,Invulnerable:1b,NoAI:1b,PersistenceRequired:1b,'
        f'Rotation:[15.0f,0.0f],'
        f'VillagerData:{{level:5,profession:"minecraft:librarian",type:"minecraft:plains"}},'
        f'Tags:["paris_npc_id_les_halles","paris_chronicle_npc"]}}'
    )
    return f"execute unless entity @e[tag=paris_npc_id_les_halles] run summon minecraft:villager -1158.50 64.00 -1273.50 {nbt}"


def inject_live(builder: LesHallesBuilder, batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    regions = [
        ("Wave0_Clear_Canopee_Box", "forceload add -864 -1280 -640 -1104"),
        ("Wave1_Canopee_des_Halles", "forceload add -864 -1280 -640 -1104"),
        ("Wave2_Jardin_Mandela_y_Pavillon_Baltard", "forceload add -1184 -1296 -848 -1168"),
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
        print(f"  [Live] {wname:42s}: {len(payload):,} bloques OK", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    mc_bridge.request_json("/mcp/command", {"command": "forceload add -1184 -1296 -832 -1184"})
    time.sleep(0.25)

    for cleanup in (
        "kill @e[tag=paris_les_halles_hero]",
        "execute positioned -1162 64 -1275 if entity @e[tag=paris_history_plaque,distance=..6] run kill @e[tag=paris_history_plaque,distance=..6]",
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
    print(f"  [Live] Carteles Pelle + Baltard + Canopée creados: {len(builder.display_entities)}", flush=True)

    res_npc = mc_bridge.request_json("/mcp/command", {"command": _summon_npc_cmd()})
    print(f"  [Live] Guía NPC Émile Zola (les_halles): ok={res_npc.get('ok')}", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== FASE B BLOQUE 2 · LES HALLES EN VIVO ({total_sent:,} bloques + /mcp/save OK) ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="Quartier 2 · Fase B Bloque 2: Les Halles & La Canopée")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida BFS 3D, auditoría 3D y genera vistas previas.")
    grp.add_argument("--live", action="store_true", help="Inyecta en Minecraft y guarda con /mcp/save.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    builder = LesHallesBuilder(world)
    counts = builder.build_all()
    ov = builder._build_overlay()
    bfs_ok, bfs = builder.verify_walkability(ov)
    signs_ok, sign_issues = builder.verify_3d_signs(ov)
    p_elev = builder.render_elevations(ov, bfs)
    p_iso = builder.render_isometric_3d(ov)

    print("=" * 84)
    print(
        f"LES HALLES VALIDACIÓN | Vóxeles: {counts['total_voxels']:,} | "
        f"Carteles nuevos: {counts['displays']} | Defectos 3D simulados: {len(sign_issues)}"
    )
    print(f"Alzados:  {p_elev}")
    print(f"Vista 3D: {p_iso}")
    for k, info in bfs.items():
        print(f"  BFS {k:24s}: {'OK' if info['ok'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    if sign_issues:
        for iss in sign_issues:
            print(f"  [SIGN ISSUE - {iss['source']}] {iss['flags']} {iss['pos']} -> {iss['text']}")
    print("=" * 84)

    if not bfs_ok:
        raise SystemExit("Fallo de conectividad peatonal BFS 3D en Les Halles.")
    if not signs_ok:
        raise SystemExit(f"Fallo de auditoría 3D: {len(sign_issues)} defectos simulados.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft. Les Halles verificada al 100%.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
