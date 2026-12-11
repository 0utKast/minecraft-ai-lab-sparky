#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Quartier 2 (Halles) Fase B · Bloque 7 (Cierre del barrio):
  Placas #8 «Caisse d'Épargne de Paris», #9 «Galerie Véro-Dodat» & #11 «Oratoire du Louvre»

Incluye:
  1. Wave0_Clear_Caisse_Vero_Oratoire:
     - Despeja exclusivamente los volúmenes de obra de las tres manzanas históricas y sus
       parvis inmediatos, protegiendo automáticamente los carteles callejeros existentes.
  2. Wave1_Caisse_Epargne:
     - Sede histórica de la Caisse d'Épargne de Paris (19 rue du Louvre / Hôtel Bullion):
       fachada monumental en piedra caliza con sillería almohadillada, arco carruajero
       central abierto, vestíbulo/patio bancario visitable de mármol y columnas con
       claraboya, frontón y cúpula de pizarra y cobre con esfera de reloj dorada, acera,
       4 farolas Oudry, 2 bancos Davioud, Pelle Starck #8 (-1395, 64, -1447) y placa.
  3. Wave2_Galerie_Vero_Dodat:
     - Auténtica galería cubierta neoclásica de 1826 (49 bloques de longitud, transitable de
       extremo a extremo entre Rue Jean-Jacques-Rousseau y Rue du Bouloi): portadas gemelas,
       suelo en damero blanco y negro, escaparates simétricos de madera oscura y latón,
       bóveda acristalada alternada con casetones pintados y faroles globulares colgantes,
       viviendas superiores en pizarra, Pelle Starck #9 (-1565, 64, -1058) y placa.
  4. Wave3_Oratoire_du_Louvre:
     - Reconstrucción integral del Temple Protestant de l'Oratoire du Louvre (1621–1745)
       entre Rue Saint-Honoré y Rue de Rivoli: pórtico corintio norte con frontón sobre
       147 rue Saint-Honoré, nave abovedada visitable con arcos y capillas laterales, gran
       órgano de tubos sobre la tribuna, presbiterio, linterna octogonal de cubierta, paso
       lateral despejado y Monumento al Almirante Gaspard de Coligny (Gustave Crauk, 1889)
       adosado al ábside sur mirando al Louvre, Pelle Starck #11 (-1460, 64, -897) y placas.

Uso:
  python paris_notre_dame/build_q02_plaque7_caisse_vero_oratoire.py --dry-run
  python paris_notre_dame/build_q02_plaque7_caisse_vero_oratoire.py --live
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
ELEVATIONS_PNG = PARIS_DIR / "q02_plaque7_caisse_vero_oratoire_elevations.png"
ISO_3D_PNG = PARIS_DIR / "q02_plaque7_caisse_vero_oratoire_iso_3d.png"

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
    "minecraft:smooth_quartz_slab",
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
    "minecraft:crimson_planks",
    "minecraft:red_nether_bricks",
    "minecraft:blue_concrete",
    "minecraft:white_concrete",
    "minecraft:red_concrete",
    "minecraft:quartz_stairs",
    "minecraft:deepslate_tile_stairs",
    "minecraft:light_blue_stained_glass",
    "minecraft:cyan_stained_glass",
    "minecraft:white_stained_glass",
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
        "minecraft:smooth_quartz_slab": (240, 236, 228),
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
        "minecraft:crimson_planks": (114, 46, 62),
        "minecraft:red_nether_bricks": (94, 28, 34),
        "minecraft:blue_concrete": (44, 46, 143),
        "minecraft:white_concrete": (207, 213, 214),
        "minecraft:red_concrete": (142, 33, 33),
        "minecraft:quartz_stairs": (236, 232, 224),
        "minecraft:deepslate_tile_stairs": (54, 57, 63),
        "minecraft:light_blue_stained_glass": (142, 192, 224),
        "minecraft:cyan_stained_glass": (96, 154, 172),
        "minecraft:white_stained_glass": (232, 238, 244),
        "minecraft:lantern": (246, 214, 120),
    }
)


def _native_plaque_nbt(
    header: str,
    title: str,
    subtitle: str,
    yaw_deg: float,
    scale: float = 0.45,
    tag: str = "paris_q02_bloque7_hero",
) -> str:
    parts = [
        f'{{text:{_snbt_str(header + chr(10))},color:"#F5C85C",bold:1b}}',
        f'{{text:{_snbt_str(title)},color:"white",bold:1b}}',
    ]
    if subtitle:
        parts.append(f'{{text:{_snbt_str(chr(10) + subtitle)},color:"#D4DCE4",bold:0b}}')
    extra_snbt = ",".join(parts)
    return (
        f'{{text:{{text:"",extra:[{extra_snbt}]}},billboard:"fixed",alignment:"center",'
        f'line_width:195,background:{STARCK_BG},brightness:{{block:15,sky:15}},'
        f'shadow:0b,see_through:0b,view_range:0.80f,Rotation:[{yaw_deg:.1f}f,0.0f],'
        f'Tags:["{tag}"],transformation:{{left_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],'
        f'right_rotation:[0f,0f,0f,1f],scale:[{scale:.2f}f,{scale:.2f}f,{scale:.2f}f]}}}}'
    )


class CaisseVeroOratoireBuilder:
    """Construye los 3 conjuntos monumentales del Bloque 7 del Quartier 2 (Halles)."""

    def __init__(self, world: aq.AnvilWorld) -> None:
        self.world = world
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.current_wave = "Wave0_Clear_Caisse_Vero_Oratoire"
        self.display_entities: list[dict[str, Any]] = []
        self.bbox_ce = (-1424, -1386, -1470, -1434)
        self.bbox_vd = (-1576, -1506, -1066, -1042)
        self.bbox_or = (-1478, -1430, -906, -802)
        self.protected_signs: list[tuple[int, int]] = [
            (-1395, -1452),
            (-1566, -1054),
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

    def _place_oudry_lamp(self, x: int, z: int) -> None:
        self.set_block(x, 64, z, "minecraft:polished_deepslate")
        self.set_block(x, 65, z, "minecraft:deepslate_brick_wall")
        self.set_block(x, 66, z, "minecraft:deepslate_brick_wall")
        self.set_block(x, 67, z, "minecraft:deepslate_brick_wall")
        self.set_block(x, 68, z, "minecraft:lantern")

    def _place_davioud_bench(self, bx: int, bz: int, face: str) -> None:
        for off in (-1, 0, 1):
            tx = bx + (off if face in ("north", "south") else 0)
            tz = bz + (off if face in ("east", "west") else 0)
            self.set_block(tx, 64, tz, f"minecraft:dark_oak_stairs[facing={face}]")

    def _add_pelle(self, px: int, py: int, pz: int, yaw: float, title: str, subtitle: str, scope: str = "other") -> None:
        p_blocks: dict[tuple[int, int, int], str] = {}
        add_pelle_blocks(p_blocks, px, py, pz)
        for pt, blk in p_blocks.items():
            self.set_block(pt[0], pt[1], pt[2], blk)
        self.fill_box(px - 1, py + 4, pz - 1, px + 1, py + 5, pz + 1, "minecraft:air")
        self.set_block(px, py + 3, pz, "minecraft:gray_concrete")
        self.set_block(px, py + 4, pz, "minecraft:smooth_stone_slab")
        if yaw == 90.0:
            ex, ez = px - 0.06, pz + 0.50
        elif yaw in (-90.0, 270.0):
            ex, ez = px + 1.06, pz + 0.50
        elif yaw == 180.0:
            ex, ez = px + 0.50, pz - 0.06
        else:
            ex, ez = px + 0.50, pz + 1.06
        self.display_entities.append(
            {
                "kind": "pelle",
                "scope": scope,
                "title": title,
                "full_text": f"HISTOIRE DE PARIS · 1er ARR.\n{title}\n{subtitle}",
                "x": ex,
                "y": py + 3.45,
                "z": ez,
                "yaw": yaw,
                "scale": 0.80,
                "nbt": build_pelle_starck_nbt(title, "1er ARR.", subtitle, int(yaw), scale=0.80),
            }
        )

    # ------------------------------------------------------------------
    # WAVE 0: Despeje selectivo respetando las trazas vecinas y carteles
    # ------------------------------------------------------------------
    def build_wave0_clear(self) -> None:
        # 1) Caisse d'Épargne: edificio (-1421..-1399, -1466..-1438) y parvis (-1398..-1388)
        self.current_wave = "Wave0_Clear_Caisse"
        for x in range(-1421, -1387):
            for z in range(-1467, -1437):
                ymax = 97 if x <= -1399 else 75
                for y in range(64, ymax):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")

        self.current_wave = "Wave0_Clear_Caisse_Vero_Oratoire"
        # 2) Galerie Véro-Dodat: cuerpo completo (-1562..-1512, -1061..-1045) y parvis (-1574..-1563)
        for x in range(-1574, -1508):
            for z in range(-1062, -1044):
                ymax = 90 if (-1562 <= x <= -1512) else 74
                for y in range(64, ymax):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")

        # 3) Oratoire du Louvre: templo + pórtico + Coligny (-1474..-1432, -904..-805)
        for x in range(-1475, -1431):
            for z in range(-904, -804):
                ymax = 104 if (-1472 <= x <= -1440 and -895 <= z <= -808) else 75
                for y in range(64, ymax):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")

    # ------------------------------------------------------------------
    # WAVE 1: #8 Caisse d'Épargne de Paris (Hôtel Bullion · Mur-Écran 1880)
    # ------------------------------------------------------------------
    def build_wave1_caisse_epargne(self) -> None:
        self.current_wave = "Wave1_Caisse_Epargne"

        # 1) Acera de Rue du Louvre y pavimento clásico de la Cour d'Honneur abierta
        for x in range(-1420, -1387):
            for z in range(-1466, -1437):
                if -1413 <= x <= -1401 and -1458 <= z <= -1446:
                    blk = "minecraft:smooth_quartz" if (x + z) % 2 == 0 else "minecraft:polished_andesite"
                else:
                    blk = "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone"
                self.set_block(x, 63, z, blk)

        # 2) Dos alas laterales de 2 plantas + mansarda de pizarra con buhardillas (Norte z=-1466..-1459, Sur z=-1445..-1438)
        for wing_z0, wing_z1 in ((-1466, -1459), (-1445, -1438)):
            for x in range(-1420, -1399):
                for z in range(wing_z0, wing_z1 + 1):
                    is_front = x == -1400
                    is_shell = x in (-1420, -1400) or z in (wing_z0, wing_z1)
                    is_door_col = (wing_z0 == -1466 and z == -1460) or (wing_z0 == -1445 and z == -1444)
                    is_win_col = (
                        (wing_z0 == -1466 and z in (-1465, -1464, -1462))
                        or (wing_z0 == -1445 and z in (-1442,))
                    )
                    if not is_shell:
                        self.set_block(x, 71, z, "minecraft:smooth_sandstone")
                        self.set_block(x, 77, z, "minecraft:deepslate_tiles")
                        continue
                    for y in range(64, 78):
                        if y in (64, 71, 77):
                            self.set_block(x, y, z, "minecraft:chiseled_sandstone" if y == 77 else "minecraft:cut_sandstone")
                        elif 65 <= y <= 70:
                            if is_front and is_door_col:
                                # Puertas laterales rojo burdeos con luneta de reja
                                self.set_block(x, y, z, "minecraft:iron_bars" if y == 69 else "minecraft:crimson_planks")
                            elif is_front and is_win_col:
                                self.set_block(x, y, z, "minecraft:cyan_stained_glass")
                            else:
                                self.set_block(x, y, z, "minecraft:cut_sandstone" if (z in (wing_z0, wing_z1)) else "minecraft:smooth_sandstone")
                        else:
                            # Planta noble (Y=72..76) con ventanales rectangulares altos
                            if is_front and (is_door_col or is_win_col) and 73 <= y <= 75:
                                self.set_block(x, y, z, "minecraft:white_stained_glass")
                            elif is_front and z in (wing_z0, wing_z1):
                                self.set_block(x, y, z, "minecraft:cut_sandstone")
                            else:
                                self.set_block(x, y, z, "minecraft:smooth_sandstone")

                    # Balcones forjados finos y rejas en ventanas bajas del ala norte
                    if is_front and (is_door_col or is_win_col):
                        self.set_block(-1399, 72, z, "minecraft:iron_bars")
                    if is_front and is_win_col and wing_z0 == -1466:
                        self.set_block(-1399, 66, z, "minecraft:iron_bars")
                        self.set_block(-1399, 67, z, "minecraft:iron_bars")

                    # Cubierta en mansarda empinada de pizarra + lucarnes (Y=78..83)
                    step = min(max(0, x - (-1416)) if x < -1410 else max(0, (-1400) - x), 4)
                    wing_top = min(83, 78 + step)
                    for y in range(78, wing_top + 1):
                        blk = "minecraft:waxed_oxidized_copper" if (y == 83 and -1413 <= x <= -1404) else "minecraft:deepslate_tiles"
                        if is_front and (is_door_col or is_win_col) and y in (79, 80):
                            blk = "minecraft:white_stained_glass" if y == 79 else "minecraft:smooth_sandstone"
                        self.set_block(x, y, z, blk)

        # 3) Cuerpo principal interior del Hôtel Bullion al fondo de la Cour d'Honneur abierta (x=-1420..-1414, z=-1458..-1446)
        for x in range(-1420, -1413):
            for z in range(-1458, -1445):
                is_cour_face = x == -1414
                is_inner = not (is_cour_face or x == -1420)
                if not is_inner:
                    is_arc_win = ((z - (-1457)) % 3 in (1, 2)) and (-1457 <= z <= -1447)
                    for y in range(64, 79):
                        if y in (64, 71, 77, 78):
                            self.set_block(x, y, z, "minecraft:cut_sandstone")
                        elif is_cour_face and is_arc_win and (65 <= y <= 69 or 73 <= y <= 75):
                            self.set_block(x, y, z, "minecraft:white_stained_glass")
                        elif is_cour_face and not is_arc_win:
                            self.set_block(x, y, z, "minecraft:quartz_pillar")
                        else:
                            self.set_block(x, y, z, "minecraft:smooth_sandstone")
                # Balaustrada superior en x=-1414 y tejado de pizarra con buhardillas
                if is_cour_face:
                    self.set_block(x, 79, z, "minecraft:iron_bars")
                roof_h = min(84, 79 + min(abs(x - (-1420)), abs(x - (-1414))))
                for y in range(79, roof_h + 1):
                    if not (is_cour_face and y == 79):
                        self.set_block(x, y, z, "minecraft:waxed_oxidized_copper" if y == 84 else "minecraft:deepslate_tiles")

        # Faroles bajos en la Cour d'Honneur al aire libre
        for lx, lz in ((-1411, -1456), (-1411, -1448), (-1403, -1456), (-1403, -1448)):
            self.set_block(lx, 64, lz, "minecraft:polished_deepslate")
            self.set_block(lx, 65, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 66, lz, "minecraft:lantern")

        # 4) Muro-pantalla central bajo y cóncavo (Mur-Écran, z=-1458..-1446, Y=64..72, ABIERTO AL CIELO)
        for z in (-1458, -1457, -1456, -1448, -1447, -1446):
            for y in range(64, 73):
                if y == 72:
                    self.set_block(-1401, y, z, "minecraft:cut_sandstone")
                    self.set_block(-1401, 73, z, "minecraft:smooth_sandstone_slab[type=bottom]")
                elif z in (-1457, -1456, -1448, -1447) and 65 <= y <= 70:
                    # Lápidas blancas arqueadas «CAISSE D'ÉPARGNE · FONDÉE EN MDCCCXVIII»
                    if y == 70:
                        self.set_block(-1401, y, z, "minecraft:smooth_sandstone_stairs[facing=north,half=top]" if z in (-1457, -1448) else "minecraft:smooth_sandstone_stairs[facing=south,half=top]")
                    else:
                        self.set_block(-1401, y, z, "minecraft:smooth_quartz")
                else:
                    self.set_block(-1401, y, z, "minecraft:smooth_sandstone" if y != 71 else "minecraft:cut_sandstone")
            # Reja baja negra al pie de ambas lápidas
            if z in (-1457, -1456, -1448, -1447):
                self.set_block(-1400, 64, z, "minecraft:iron_bars")
            self.set_block(-1401, 71, -1456 if z in (-1457, -1456) else -1447, "minecraft:chiseled_sandstone")

        # 5) Gran Portón Monumental semicircular en z=-1455..-1449 (sobresaliendo en x=-1400..-1399)
        for z_pier in (-1455, -1449):
            for y in range(64, 73):
                blk = "minecraft:chiseled_sandstone" if y == 71 else "minecraft:cut_sandstone"
                self.set_block(-1400, y, z_pier, blk)
                self.set_block(-1399, y, z_pier, blk)

        # Arco semicircular monumental en piedra (Y=71..75) + cartela esculpida + hojas rojo burdeos & verja
        self.fill_box(-1400, 64, -1454, -1399, 71, -1450, "minecraft:air")
        for z in range(-1455, -1448):
            arch_h = 75 - (abs(z - (-1452)) ** 2) // 3
            for y in range(71, arch_h + 1):
                blk = "minecraft:cut_sandstone" if y == arch_h else "minecraft:smooth_sandstone"
                self.set_block(-1400, y, z, blk)
                if 72 <= y <= arch_h:
                    self.set_block(-1399, y, z, blk)
        self.set_block(-1399, 73, -1452, "minecraft:gold_block")
        self.set_block(-1399, 74, -1452, "minecraft:chiseled_sandstone")
        # Tímpano rojo burdeos bajo el arco + hoja derecha entreabierta + hoja izquierda de verja negra
        for z in range(-1454, -1449):
            self.set_block(-1400, 70, z, "minecraft:crimson_planks")
            if z in (-1453, -1452, -1451):
                self.set_block(-1399, 71, z, "minecraft:smooth_sandstone")
        for y in range(64, 70):
            self.set_block(-1400, y, -1454, "minecraft:iron_bars")
            self.set_block(-1400, y, -1450, "minecraft:crimson_planks")
        self.set_block(-1400, 70, -1452, "minecraft:red_nether_bricks")

        # Bandera tricolor francesa tras la portada (x=-1403, z=-1452, Y=71..78)
        for y in range(71, 79):
            self.set_block(-1403, y, -1452, "minecraft:iron_bars")
        for z, col in ((-1451, "minecraft:blue_concrete"), (-1450, "minecraft:white_concrete"), (-1449, "minecraft:red_concrete")):
            self.set_block(-1403, 77, z, col)
            self.set_block(-1403, 78, z, col)

        # 6) Mobiliario urbano (lejos del cartel protegido en -1395, -1452)
        for lx, lz in [(-1393, -1462), (-1393, -1456), (-1393, -1442), (-1398, -1441)]:
            self._place_oudry_lamp(lx, lz)
        self._place_davioud_bench(-1392, -1460, "east")
        self._place_davioud_bench(-1392, -1444, "east")

        # 7) Pelle Starck #8 (-1395, 64, -1447, yaw=-90) + Placa sobre pilar sur (-1398.94, 67.15, -1440.50)
        self._add_pelle(
            -1395,
            64,
            -1447,
            -90.0,
            "CAISSE D'ÉPARGNE DE PARIS",
            "19 rue du Louvre · Hôtel Bullion (1639–1844)",
            scope="caisse",
        )
        self.fill_box(-1400, 64, -1442, -1400, 70, -1438, "minecraft:smooth_sandstone")
        self.fill_box(-1399, 64, -1442, -1398, 70, -1438, "minecraft:air")
        self.display_entities.append(
            {
                "kind": "facade",
                "scope": "caisse",
                "title": "HÔTEL BULLION · 1844",
                "full_text": "CAISSE D'ÉPARGNE · 1818\nHÔTEL BULLION (1639–1844)\n19 Rue du Louvre · Ahorro Popular",
                "x": -1398.94,
                "y": 67.15,
                "z": -1440.00,
                "yaw": -90.0,
                "scale": 0.45,
                "nbt": _native_plaque_nbt(
                    "CAISSE D'ÉPARGNE · 1818",
                    "HÔTEL BULLION (1639–1844)",
                    "19 Rue du Louvre · Ahorro Popular",
                    yaw_deg=-90.0,
                    scale=0.45,
                ),
            }
        )

    # ------------------------------------------------------------------
    # WAVE 2: #9 Galerie Véro-Dodat (1826, damero & bóveda acristalada)
    # ------------------------------------------------------------------
    def build_wave2_vero_dodat(self) -> None:
        self.current_wave = "Wave2_Galerie_Vero_Dodat"

        # 1) Pavimento del parvis oeste y pasaje continuo en damero blanco y negro (z=-1055..-1051)
        for x in range(-1573, -1508):
            for z in range(-1062, -1044):
                if -1561 <= x <= -1512 and -1055 <= z <= -1051:
                    blk = "minecraft:smooth_quartz" if (x + z) % 2 == 0 else "minecraft:polished_deepslate"
                else:
                    blk = "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone"
                self.set_block(x, 63, z, blk)

        # 2) Estructura integral de la galería cubriendo x=-1561..-1513 (49 bloques)
        for x in range(-1561, -1512):
            is_portal = x in (-1561, -1513)
            is_pilaster = (x - (-1560)) % 4 == 0
            # Alzados residenciales neoclásicos flanqueando la nave acristalada
            for side_z in (-1060, -1059, -1058, -1057, -1049, -1048, -1047, -1046):
                is_outer = side_z in (-1060, -1046) or is_portal
                for y in range(64, 83):
                    ry = y - 64
                    if ry in (0, 6, 12, 17):
                        self.set_block(x, y, side_z, "minecraft:cut_sandstone")
                    elif 1 <= ry <= 5 and side_z in (-1057, -1049):
                        self.set_block(x, y, side_z, "minecraft:quartz_pillar" if is_pilaster else "minecraft:smooth_sandstone")
                    elif 7 <= ry <= 16 and is_outer and (not is_pilaster) and ry in (8, 9, 10, 14, 15):
                        self.set_block(x, y, side_z, "minecraft:cyan_stained_glass")
                    elif is_outer:
                        self.set_block(x, y, side_z, "minecraft:smooth_sandstone")
                # Cubierta en pizarra y cobre sobre las alas residenciales
                self.set_block(x, 83, side_z, "minecraft:deepslate_tiles")
                if side_z in (-1059, -1058, -1048, -1047):
                    self.set_block(x, 84, side_z, "minecraft:deepslate_tiles")
                if side_z in (-1058, -1048):
                    self.set_block(x, 85, side_z, "minecraft:waxed_oxidized_copper")

            # Escaparates neoclásicos interiores (z=-1056 y z=-1050) con entablamento dorado
            for win_z in (-1056, -1050):
                for y in range(64, 73):
                    if y in (69, 71, 72):
                        self.set_block(x, y, win_z, "minecraft:cut_sandstone" if y != 70 else "minecraft:gold_block")
                    elif y == 70:
                        self.set_block(x, y, win_z, "minecraft:gold_block")
                    elif is_pilaster or is_portal:
                        self.set_block(x, y, win_z, "minecraft:quartz_pillar")
                    elif y == 64:
                        self.set_block(x, y, win_z, "minecraft:dark_oak_planks")
                    elif 65 <= y <= 68:
                        self.set_block(x, y, win_z, "minecraft:light_blue_stained_glass")

            # Bóveda del pasillo (z=-1055..-1051) alternando lucernarios acristalados y casetones pintados
            if not is_portal:
                is_glass_bay = ((x - (-1560)) % 6) in (1, 2, 3)
                for vz in (-1055, -1054, -1053, -1052, -1051):
                    y_vault = 73 if vz in (-1055, -1051) else 74
                    if is_glass_bay and vz in (-1054, -1053, -1052):
                        self.set_block(x, y_vault, vz, "minecraft:white_stained_glass")
                    elif is_pilaster and vz in (-1055, -1051):
                        self.set_block(x, y_vault, vz, "minecraft:gold_block")
                    else:
                        self.set_block(x, y_vault, vz, "minecraft:cut_sandstone" if vz in (-1055, -1051) else "minecraft:dark_oak_slab[type=top]")
                if (x - (-1560)) % 6 == 0:
                    self.set_block(x, 73, -1053, "minecraft:lantern[hanging=true]")

        # Portadas neoclásicas gemelas Oeste (x=-1561) y Este (x=-1513) totalmente transitables
        for px_port in (-1561, -1513):
            self.fill_box(px_port, 64, -1055, px_port, 70, -1051, "minecraft:air")
            for y in range(64, 74):
                self.set_block(px_port, y, -1056, "minecraft:quartz_pillar")
                self.set_block(px_port, y, -1050, "minecraft:quartz_pillar")
            self.fill_box(px_port, 71, -1056, px_port, 72, -1050, "minecraft:chiseled_sandstone")
            self.set_block(px_port, 70, -1055, "minecraft:smooth_sandstone_stairs[facing=north,half=top]")
            self.set_block(px_port, 70, -1051, "minecraft:smooth_sandstone_stairs[facing=south,half=top]")
            self.set_block(px_port, 73, -1053, "minecraft:gold_block")

        # 3) Mobiliario parvis oeste, Pelle Starck #9 y placa de portada
        for lx, lz in [(-1570, -1060), (-1570, -1048)]:
            self._place_oudry_lamp(lx, lz)
        self._place_davioud_bench(-1568, -1047, "north")
        self._place_davioud_bench(-1510, -1049, "east")
        self._add_pelle(
            -1565,
            64,
            -1058,
            90.0,
            "GALERIE VÉRO-DODAT",
            "Passage néoclassique (1826) · Sol en damier & gaz",
        )
        # Respaldo macizo en x=-1561, z=-1060..-1057 (exterior oeste libre x=-1563..-1562, frente en x=-1561.06)
        self.fill_box(-1561, 64, -1060, -1561, 70, -1057, "minecraft:smooth_sandstone")
        self.fill_box(-1563, 64, -1060, -1562, 70, -1057, "minecraft:air")
        self.display_entities.append(
            {
                "kind": "facade",
                "title": "GALERIE VÉRO-DODAT · 1826",
                "full_text": "PASSAGE COUVERT · 1826\nGALERIE VÉRO-DODAT\n2 Rue du Bouloi · Damier & Aubert",
                "x": -1561.06,
                "y": 67.15,
                "z": -1058.00,
                "yaw": 90.0,
                "scale": 0.45,
                "nbt": _native_plaque_nbt(
                    "PASSAGE COUVERT · 1826",
                    "GALERIE VÉRO-DODAT",
                    "2 Rue du Bouloi · Damier & Aubert",
                    yaw_deg=90.0,
                    scale=0.45,
                ),
            }
        )

    # ------------------------------------------------------------------
    # WAVE 3: #11 Oratoire du Louvre (147 rue Saint-Honoré & Coligny)
    # ------------------------------------------------------------------
    def build_wave3_oratoire_louvre(self) -> None:
        self.current_wave = "Wave3_Oratoire_du_Louvre"

        # 1) Parvis norte, paso este (Rue de l'Oratoire) y acera sur (Rue de Rivoli / Coligny)
        for x in range(-1475, -1431):
            for z in range(-904, -804):
                if -1469 <= x <= -1443 and -890 <= z <= -820:
                    blk = "minecraft:smooth_quartz" if (x + z) % 2 == 0 else "minecraft:polished_deepslate"
                else:
                    blk = "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone"
                self.set_block(x, 63, z, blk)

        # 2) Muros laterales de la nave monumental (x=-1470..-1442, z=-890..-820, Y=64..86)
        for z in range(-890, -819):
            is_pilaster = (z - (-890)) % 7 == 0
            for x in (-1470, -1469, -1443, -1442):
                is_outer = x in (-1470, -1442)
                for y in range(64, 87):
                    if y in (64, 72, 85, 86):
                        self.set_block(x, y, z, "minecraft:chiseled_sandstone" if y == 85 else "minecraft:cut_sandstone")
                    elif is_outer and (not is_pilaster) and (y in range(74, 82) or y in range(66, 70)):
                        self.set_block(x, y, z, "minecraft:white_stained_glass" if y >= 74 else "minecraft:cyan_stained_glass")
                    elif not is_outer and not is_pilaster and y in range(65, 71):
                        # Hornacinas y capillas laterales interiores abiertas al paso
                        self.set_block(x, y, z, "minecraft:air")
                    else:
                        self.set_block(x, y, z, "minecraft:quartz_pillar" if is_pilaster else "minecraft:smooth_sandstone")

        # Bóveda de cañón en piedra + cubierta inclinada en pizarra + linterna octogonal (Y=87..102)
        for x in range(-1470, -1441):
            dx = abs(x - (-1456))
            y_roof = 95 - (dx // 2)
            for z in range(-891, -818):
                # Bóveda interior en y=86..89
                self.set_block(x, min(89, 89 - (dx // 5)), z, "minecraft:cut_sandstone")
                for y in range(90, y_roof + 1):
                    blk = "minecraft:waxed_oxidized_copper" if (dx <= 1 and y == y_roof) else "minecraft:deepslate_tiles"
                    self.set_block(x, y, z, blk)
        # Linterna / Cupulín central del Oratoire (x=-1460..-1452, z=-858..-850, Y=95..102)
        for x in range(-1460, -1451):
            for z in range(-858, -849):
                if abs(x - (-1456)) + abs(z - (-854)) > 6:
                    continue
                is_edge = max(abs(x - (-1456)), abs(z - (-854))) >= 3
                for y in range(95, 100):
                    if is_edge:
                        self.set_block(x, y, z, "minecraft:white_stained_glass" if (y in (96, 97, 98) and (x == -1456 or z == -854)) else "minecraft:smooth_sandstone")
                self.set_block(x, 100, z, "minecraft:waxed_oxidized_copper")
        self.set_block(-1456, 101, -854, "minecraft:gold_block")
        self.set_block(-1456, 102, -854, "minecraft:gold_block")

        # 3) Gran Pórtico Corintio Norte sobre 147 Rue Saint-Honoré (z=-894..-891)
        self.fill_box(-1470, 64, -892, -1442, 85, -891, "minecraft:smooth_sandstone")
        # Portal central monumental abierto y transitable (x=-1458..-1454, Y=64..71)
        self.fill_box(-1458, 64, -894, -1454, 71, -889, "minecraft:air")
        self.set_block(-1458, 71, -892, "minecraft:smooth_sandstone_stairs[facing=west,half=top]")
        self.set_block(-1454, 71, -892, "minecraft:smooth_sandstone_stairs[facing=east,half=top]")
        # 4 Columnas corintias colosales (Y=64..84) + frontón triangular (Y=85..92)
        for col_x in (-1465, -1460, -1452, -1447):
            for y in range(64, 84):
                self.set_block(col_x, y, -894, "minecraft:chiseled_sandstone" if y == 83 else "minecraft:quartz_pillar")
            self.set_block(col_x, 84, -894, "minecraft:chiseled_sandstone")
        for x in range(-1468, -1443):
            ped_h = 92 - abs(x - (-1456)) // 2
            for y in range(85, ped_h + 1):
                self.set_block(x, y, -893, "minecraft:cut_sandstone" if y in (85, ped_h) else "minecraft:smooth_sandstone")
        # Escalinata sutil exterior manteniendo entrada llana por el centro (x=-1458..-1454 queda a Y=64 libre)
        self.fill_box(-1458, 63, -896, -1454, 63, -892, "minecraft:polished_andesite")

        # 4) Interior sagrado del Oratoire: Gran Órgano Norte, Púlpito y Presbiterio
        # Tribuna del órgano sobre la puerta norte (x=-1462..-1450, z=-889..-886, Y=72..83)
        self.fill_box(-1462, 72, -889, -1450, 72, -885, "minecraft:dark_oak_planks")
        for x in range(-1461, -1450):
            h_pipe = 82 if x in (-1461, -1456, -1451) else 80
            for y in range(73, h_pipe + 1):
                self.set_block(x, y, -886, "minecraft:dark_oak_planks" if y <= 75 else "minecraft:gold_block")
        # Púlpito de madera noble y mesa de comunión en el coro (z=-829..-824)
        self.fill_box(-1459, 64, -830, -1453, 64, -823, "minecraft:smooth_quartz_slab[type=bottom]")
        self.set_block(-1456, 65, -826, "minecraft:dark_oak_planks")
        self.set_block(-1462, 65, -833, "minecraft:dark_oak_planks")
        self.set_block(-1462, 66, -833, "minecraft:gold_block")
        for lz in range(-884, -824, 12):
            self.set_block(-1464, 72, lz, "minecraft:lantern[hanging=true]")
            self.set_block(-1448, 72, lz, "minecraft:lantern[hanging=true]")

        # 5) Ábside Sur & Monumento a Gaspard de Coligny (Gustave Crauk, 1889) frente a Rue de Rivoli
        for z in range(-820, -812):
            half_w = 13 - max(0, z - (-820))
            for x in range(-1456 - half_w, -1455 + half_w):
                is_wall = abs(x - (-1456)) >= half_w - 1 or z == -813
                for y in range(64, 88):
                    if is_wall:
                        self.set_block(x, y, z, "minecraft:cut_sandstone" if y in (64, 72, 84, 87) else "minecraft:smooth_sandstone")
                for y in range(88, 92):
                    self.set_block(x, y, z, "minecraft:deepslate_tiles")

        # Exedra monumental de Coligny en el paramento sur (z=-812..-809, Y=64..79)
        self.fill_box(-1462, 64, -812, -1450, 77, -812, "minecraft:smooth_quartz")
        for col_x in (-1461, -1451):
            for y in range(64, 77):
                self.set_block(col_x, y, -811, "minecraft:quartz_pillar")
        # Pedestal central de Coligny + figura en bronce/piedra + alegorías laterales
        self.fill_box(-1457, 64, -811, -1455, 67, -810, "minecraft:polished_deepslate")
        self.set_block(-1456, 68, -810, "minecraft:copper_block")
        self.set_block(-1456, 69, -810, "minecraft:waxed_oxidized_copper")
        self.set_block(-1456, 70, -810, "minecraft:gold_block")
        self.set_block(-1459, 65, -810, "minecraft:smooth_quartz")
        self.set_block(-1459, 66, -810, "minecraft:smooth_quartz")
        self.set_block(-1453, 65, -810, "minecraft:smooth_quartz")
        self.set_block(-1453, 66, -810, "minecraft:smooth_quartz")
        # Verja baja lateral del monumento (dejando libre x=-1458..-1454 para acercarse al pie)
        for bx in (-1461, -1460, -1452, -1451):
            self.set_block(bx, 64, -809, "minecraft:iron_bars")
        # Placa sur Coligny mirando hacia Rue de Rivoli / Louvre (yaw=0.0, z=-810.94, respaldo en -1450..-1448, z=-812)
        self.fill_box(-1450, 64, -812, -1448, 70, -812, "minecraft:smooth_sandstone")
        self.fill_box(-1450, 64, -811, -1448, 70, -810, "minecraft:air")
        self.display_entities.append(
            {
                "kind": "facade",
                "title": "AMIRAL DE COLIGNY · 1889",
                "full_text": "GUSTAVE CRAUK · 1889\nAMIRAL GASPARD DE COLIGNY\nRue de Rivoli · Face au Louvre",
                "x": -1448.50,
                "y": 67.15,
                "z": -810.94,
                "yaw": 0.0,
                "scale": 0.45,
                "nbt": _native_plaque_nbt(
                    "GUSTAVE CRAUK · 1889",
                    "AMIRAL GASPARD DE COLIGNY",
                    "Rue de Rivoli · Face au Louvre",
                    yaw_deg=0.0,
                    scale=0.45,
                ),
            }
        )

        # 6) Mobiliario parvis norte (147 Rue Saint-Honoré), Pelle Starck #11 y placa norte
        for lx, lz in [(-1468, -898), (-1444, -898), (-1465, -807), (-1447, -807)]:
            self._place_oudry_lamp(lx, lz)
        self._place_davioud_bench(-1465, -900, "south")
        self._place_davioud_bench(-1447, -900, "south")
        self._add_pelle(
            -1460,
            64,
            -897,
            180.0,
            "ORATOIRE DU LOUVRE",
            "147 rue Saint-Honoré · Église 1621 · Temple 1811",
        )
        # Placa monumental norte en ala maciza (-1470..-1466, z=-892, frente z=-892.06)
        self.fill_box(-1470, 64, -892, -1466, 70, -892, "minecraft:smooth_sandstone")
        self.fill_box(-1470, 64, -895, -1466, 70, -893, "minecraft:air")
        self.display_entities.append(
            {
                "kind": "facade",
                "title": "ORATOIRE DU LOUVRE · 1621",
                "full_text": "MÉTEZEAU & LEMERCIER · 1621\nORATOIRE DU LOUVRE\n147 Rue Saint-Honoré · Culte 1811",
                "x": -1467.50,
                "y": 67.15,
                "z": -892.06,
                "yaw": 180.0,
                "scale": 0.45,
                "nbt": _native_plaque_nbt(
                    "MÉTEZEAU & LEMERCIER · 1621",
                    "ORATOIRE DU LOUVRE",
                    "147 Rue Saint-Honoré · Culte 1811",
                    yaw_deg=180.0,
                    scale=0.45,
                ),
            }
        )

    def build_all(self) -> dict[str, int]:
        self.build_wave0_clear()
        self.build_wave1_caisse_epargne()
        self.build_wave2_vero_dodat()
        self.build_wave3_oratoire_louvre()
        return {
            "total_voxels": len(self.voxels),
            "displays": len(self.display_entities),
        }

    # ------------------------------------------------------------------
    # Validación 3D offline: Triple BFS peatonal + auditoría 3D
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
        vis_ce = self._run_bfs(ov, (-1390, 64, -1448), self.bbox_ce)
        vis_vd = self._run_bfs(ov, (-1572, 64, -1057), self.bbox_vd)
        vis_or = self._run_bfs(ov, (-1461, 64, -903), self.bbox_or)

        specs = [
            ("ce_spawn_tp", vis_ce, (-1390, 64, -1448), 0),
            ("ce_pelle", vis_ce, (-1395, 64, -1447), 3),
            ("ce_npc_delessert", vis_ce, (-1395, 64, -1445), 0),
            ("ce_cour_interior", vis_ce, (-1408, 64, -1452), 0),
            ("vd_spawn_tp", vis_vd, (-1572, 64, -1057), 0),
            ("vd_pelle", vis_vd, (-1565, 64, -1058), 3),
            ("vd_npc_vero", vis_vd, (-1565, 64, -1057), 0),
            ("vd_portal_west", vis_vd, (-1561, 64, -1053), 0),
            ("vd_gallery_mid", vis_vd, (-1537, 64, -1053), 0),
            ("vd_portal_east", vis_vd, (-1511, 64, -1053), 0),
            ("or_spawn_tp", vis_or, (-1461, 64, -903), 0),
            ("or_pelle", vis_or, (-1460, 64, -897), 3),
            ("or_npc_marron", vis_or, (-1458, 64, -898), 0),
            ("or_nave_mid", vis_or, (-1456, 64, -855), 0),
            ("or_choir", vis_or, (-1456, 65, -828), 0),
            ("or_coligny_south", vis_or, (-1456, 64, -808), 0),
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
                "Tags": ["paris_q02_bloque7_hero"],
                "transformation": {"scale": [d["scale"]] * 3},
            }
            flags = aq.audit_single_text_display_3d(ov, sim).get("flags", [])
            if flags:
                issues.append({"source": "NEW", "pos": sim["Pos"], "flags": flags, "text": d["title"]})

        for ent_box in (
            (-1445, -1365, -1490, -1415),
            (-1595, -1490, -1085, -1025),
            (-1500, -1415, -925, -790),
        ):
            for ent in self.world.iter_entities_in_bbox(*ent_box):
                if ent.get("id") != "minecraft:text_display":
                    continue
                if "paris_q02_bloque7_hero" in (ent.get("Tags") or []):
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
        img = Image.new("RGB", (1380, 740), (16, 20, 28))
        draw = ImageDraw.Draw(img)

        def draw_plan(box: tuple[int, int, int, int], ox: int, oy: int, scale: int, prefix: str, label: str) -> None:
            pw, ph = (box[1] - box[0]) + 1, (box[3] - box[2]) + 1
            arr = np.full((ph, pw, 3), (20, 26, 34), dtype=np.uint8)
            for ix in range(pw):
                x = box[0] + ix
                for iz in range(ph):
                    z = box[2] + iz
                    for y in range(104, 61, -1):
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

        draw_plan(self.bbox_ce, 24, 58, 7, "ce_", "Planta #8 · Caisse d'Epargne (19 rue du Louvre)")
        draw_plan(self.bbox_vd, 24, 380, 6, "vd_", "Planta #9 · Galerie Vero-Dodat (49b cubierta)")
        draw_plan(self.bbox_or, 520, 58, 6, "or_", "Planta #11 · Oratoire du Louvre & Coligny")

        # Alzado Norte de Oratoire du Louvre (z=-896..-888, x=-1472..-1440)
        ox0, ox1, oy0, oy1 = -1472, -1440, 62, 102
        a_or = np.full((oy1 - oy0 + 1, ox1 - ox0 + 1, 3), (18, 28, 42), dtype=np.uint8)
        for ix, x in enumerate(range(ox0, ox1 + 1)):
            for y in range(oy0, oy1 + 1):
                for z in range(-896, -888):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        a_or[oy1 - y, ix] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        img.paste(Image.fromarray(a_or).resize(((ox1 - ox0 + 1) * 10, (oy1 - oy0 + 1) * 6), Image.Resampling.NEAREST), (920, 64))
        draw.text((920, 42), "Alzado Norte · Portico Oratoire du Louvre", fill=(245, 210, 120))

        # Alzado Este de Caisse d'Epargne (z=-1465..-1439, x=-1397..-1406)
        cz0, cz1, cy0, cy1 = -1465, -1439, 62, 94
        a_ce = np.full((cy1 - cy0 + 1, cz1 - cz0 + 1, 3), (18, 28, 42), dtype=np.uint8)
        for iz, z in enumerate(range(cz0, cz1 + 1)):
            for y in range(cy0, cy1 + 1):
                for x in range(-1397, -1406, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        a_ce[cy1 - y, iz] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        img.paste(Image.fromarray(a_ce).resize(((cz1 - cz0 + 1) * 11, (cy1 - cy0 + 1) * 7), Image.Resampling.NEAREST), (920, 380))
        draw.text((920, 358), "Alzado Este · Caisse d'Epargne / Hotel Bullion", fill=(245, 210, 120))

        draw.text((24, 10), "FASE B · BLOQUE 7 (CIERRE Q2): CAISSE D'EPARGNE, GALERIE VERO-DODAT & ORATOIRE DU LOUVRE", fill=(248, 232, 182))
        img.save(ELEVATIONS_PNG)
        return ELEVATIONS_PNG

    def render_isometric_3d(self, ov: OverlayWorld) -> Path:
        w_im, h_im = 1380, 680
        canvas = np.full((h_im, w_im, 3), (15, 22, 34), dtype=np.uint8)

        def draw_panel(panel_x0: int, panel_w: int, cx_r: float, cz_r: float, x0: int, x1: int, sx: float, sy: float, sz: float, oy: int = 470) -> None:
            zbuf = np.full((h_im, panel_w), -1e9, dtype=np.float32)
            ox = panel_x0 + panel_w // 2
            for (x, y, z), raw_b in self.voxels.items():
                if not (x0 <= x <= x1):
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

        draw_panel(0, 450, -1404.0, -1452.0, -1430, -1380, 5.2, 3.0, 5.6, 460)
        draw_panel(460, 460, -1538.0, -1053.0, -1580, -1500, 4.0, 2.3, 4.6, 450)
        draw_panel(930, 450, -1456.0, -854.0, -1482, -1425, 3.3, 1.9, 3.8, 480)

        im = Image.fromarray(canvas)
        draw = ImageDraw.Draw(im)
        draw.text((24, 16), "VISTA 3D ISOMETRICA - BLOQUE 7: CAISSE D'EPARGNE (IZQ.) · GALERIE VERO-DODAT (CENTRO) · ORATOIRE & COLIGNY (DER.)", fill=(248, 232, 182))
        draw.text((24, 38), "Benjamin Delessert (19 Louvre) · Benoit Vero (Damier & Gaz 1826) · Pasteur Marron (Portico 1745 & Coligny 1889)", fill=(135, 220, 250))
        im.save(ISO_3D_PNG)
        return ISO_3D_PNG


def _summon_npc_cmds() -> list[tuple[str, str]]:
    specs = [
        ("Benjamin Delessert", "caisse_epargne", -1394.50, 64.00, -1444.50, -90.0, "minecraft:cleric", "minecraft:plains"),
        ("Benoît Véro", "galerie_vero_dodat", -1564.50, 64.00, -1056.50, 90.0, "minecraft:cartographer", "minecraft:plains"),
        ("Pasteur Paul-Henri Marron", "oratoire_du_louvre", -1457.50, 64.00, -897.50, 180.0, "minecraft:cleric", "minecraft:plains"),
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


def inject_live(builder: CaisseVeroOratoireBuilder, batch_size: int = 12288, only_caisse: bool = False) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    if only_caisse:
        regions = [
            ("Wave0_Clear_Caisse", ["forceload add -1424 -1472 -1376 -1424"]),
            ("Wave1_Caisse_Epargne", ["forceload add -1424 -1472 -1376 -1424"]),
        ]
    else:
        regions = [
            ("Wave0_Clear_Caisse", ["forceload add -1424 -1472 -1376 -1424"]),
            (
                "Wave0_Clear_Caisse_Vero_Oratoire",
                [
                    "forceload add -1584 -1072 -1504 -1040",
                    "forceload add -1488 -912 -1424 -800",
                ],
            ),
            ("Wave1_Caisse_Epargne", ["forceload add -1424 -1472 -1376 -1424"]),
            ("Wave2_Galerie_Vero_Dodat", ["forceload add -1584 -1072 -1504 -1040"]),
            ("Wave3_Oratoire_du_Louvre", ["forceload add -1488 -912 -1424 -800"]),
        ]
    total_sent = 0
    for wname, fls in regions:
        wmap = builder.waves.get(wname, {})
        if not wmap:
            continue
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        for fcmd in fls:
            mc_bridge.request_json("/mcp/command", {"command": fcmd})
        time.sleep(0.35)
        items = sorted(wmap.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
        for i in range(0, len(payload), batch_size):
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=60.0)
        total_sent += len(payload)
        print(f"  [Live] {wname:36s}: {len(payload):,} bloques OK", flush=True)

    if not only_caisse:
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        for fcmd in (
            "forceload add -1424 -1472 -1376 -1424",
            "forceload add -1584 -1072 -1504 -1040",
            "forceload add -1488 -912 -1424 -800",
        ):
            mc_bridge.request_json("/mcp/command", {"command": fcmd})
    time.sleep(1.5)

    cleanups = (
        [
            "kill @e[type=minecraft:text_display,tag=paris_q02_bloque7_hero,x=-1415,y=60,z=-1465,dx=30,dy=20,dz=35]",
            "kill @e[type=minecraft:text_display,tag=paris_history_plaque,x=-1415,y=60,z=-1465,dx=30,dy=20,dz=35]",
        ]
        if only_caisse
        else [
            "kill @e[tag=paris_q02_bloque7_hero]",
            "kill @e[tag=paris_npc_id_caisse_epargne]",
            "kill @e[tag=paris_npc_id_galerie_vero_dodat]",
            "kill @e[tag=paris_npc_id_oratoire_du_louvre]",
            "execute positioned -1395 64 -1447 if entity @e[tag=paris_history_plaque,distance=..8] run kill @e[tag=paris_history_plaque,distance=..8]",
            "execute positioned -1565 64 -1058 if entity @e[tag=paris_history_plaque,distance=..8] run kill @e[tag=paris_history_plaque,distance=..8]",
            "execute positioned -1460 64 -897 if entity @e[tag=paris_history_plaque,distance=..8] run kill @e[tag=paris_history_plaque,distance=..8]",
        ]
    )
    for cleanup in cleanups:
        try:
            res_c = mc_bridge.request_json("/mcp/command", {"command": cleanup})
            print(f"  [Live] Cleanup: {cleanup[:55]}... -> ok={res_c.get('ok')} res={res_c.get('result')}", flush=True)
        except mc_bridge.BridgeConnectionError as exc:
            print(f"  [Live] Cleanup err: {exc}", flush=True)

    target_displays = [d for d in builder.display_entities if (not only_caisse or d.get("scope") == "caisse")]
    for d in target_displays:
        res = mc_bridge.request_json(
            "/mcp/command",
            {"command": f"summon minecraft:text_display {d['x']:.2f} {d['y']:.2f} {d['z']:.2f} {d['nbt']}"},
        )
        if not res.get("ok"):
            raise RuntimeError(f"Error al crear cartel {d['title']}: {res}")
    print(f"  [Live] Carteles Pelles + Fachadas creados: {len(target_displays)}", flush=True)

    npcs = _summon_npc_cmds()
    if only_caisse:
        npcs = [n for n in npcs if "Delessert" in n[0]]
    for npc_name, cmd in npcs:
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
    mode_tag = "SOLO CAISSE D'ÉPARGNE" if only_caisse else "CAISSE, VÉRO-DODAT & ORATOIRE"
    print(f"=== FASE B BLOQUE 7 · {mode_tag} EN VIVO ({total_sent:,} bloques + /mcp/save OK) ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="Quartier 2 · Fase B Bloque 7: Caisse d'Épargne, Galerie Véro-Dodat & Oratoire du Louvre")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida BFS 3D, auditoría 3D y genera vistas previas.")
    grp.add_argument("--live", action="store_true", help="Inyecta en Minecraft y guarda con /mcp/save.")
    ap.add_argument("--only-caisse", action="store_true", help="Con --live, actualiza únicamente #8 Caisse d'Épargne.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    builder = CaisseVeroOratoireBuilder(world)
    counts = builder.build_all()
    ov = builder._build_overlay()
    bfs_ok, bfs = builder.verify_walkability(ov)
    signs_ok, sign_issues = builder.verify_3d_signs(ov)
    p_elev = builder.render_elevations(ov, bfs)
    p_iso = builder.render_isometric_3d(ov)

    print("=" * 88)
    print(
        f"BLOQUE 7 VALIDACIÓN | Vóxeles: {counts['total_voxels']:,} | "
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
        raise SystemExit("Fallo de conectividad peatonal BFS 3D en Bloque 7.")
    if not signs_ok:
        raise SystemExit(f"Fallo de auditoría 3D: {len(sign_issues)} defectos simulados.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft. Bloque 7 verificado al 100%.")
        return
    inject_live(builder, only_caisse=args.only_caisse)


if __name__ == "__main__":
    main()
