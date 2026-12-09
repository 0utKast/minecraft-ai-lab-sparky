#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase 4B: Palais de l'Hôtel de Ville de Paris
(Arquitectura Neorrenacentista Boccador / Ballu-Deperthes, 3 Patios Interiores y Campanario).

Alineado geoespacialmente al centímetro sobre la parcela exacta IGN BDTOPO `IGN[20]`
(`X = 94..237, Z = -742..-517`, altura de cornisa `25.2 m` -> `Y = 102`,
campanario/beffroi central hasta `Y = 146`) usando un marco local rotado `4.56°`:
  - Eje central longitudinal Oeste-Este: `v = 0` (`Z = -628` frente a Place de l'Hôtel de Ville)
  - 3 patios reales (IGN + OSM Way 1204205148):
      1) Cour Nord (cielo abierto)
      2) Cour d'Honneur central (lucernario acristalado a dos aguas)
      3) Cour Sud (cielo abierto)
  - Acceso 100 % visitable: Triple pórtico Oeste -> Vestíbulo -> Cour d'Honneur,
    portones Norte/Sur/Este, y Escaliers d'Honneur 1:1 hasta la Grande Salle des Fêtes
    y balcón ceremonial de la 1ª planta (`Y = 76`).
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
from paris_coords import Y_PARVIS_TOP  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

PREVIEW_PATH = PARIS_DIR / "phase4b_hotel_de_ville_preview.png"

# Marco geoespacial exacto derivado de IGN[20] (`ign_bdtopo_hotel_de_ville.geojson`)
PALACE_CX = 165.0
PALACE_CZ = -629.5
PALACE_THETA = math.radians(4.56)
_CT = math.cos(PALACE_THETA)
_ST = math.sin(PALACE_THETA)

# Caja de rasterización MC (contiene holgadamente IGN[20] X=94..237, Z=-742..-517)
P4B_XMIN, P4B_XMAX = 92, 240
P4B_ZMIN, P4B_ZMAX = -745, -514

VALID_BLOCKS = {
    "minecraft:air",
    "minecraft:water",
    "minecraft:smooth_sandstone",
    "minecraft:smooth_sandstone_slab",
    "minecraft:smooth_sandstone_stairs",
    "minecraft:sandstone",
    "minecraft:cut_sandstone",
    "minecraft:chiseled_sandstone",
    "minecraft:sandstone_wall",
    "minecraft:end_stone_bricks",
    "minecraft:smooth_quartz",
    "minecraft:smooth_quartz_slab",
    "minecraft:quartz_block",
    "minecraft:quartz_pillar",
    "minecraft:polished_andesite",
    "minecraft:polished_diorite",
    "minecraft:andesite",
    "minecraft:deepslate_tiles",
    "minecraft:deepslate_tile_slab",
    "minecraft:deepslate_bricks",
    "minecraft:polished_deepslate",
    "minecraft:gray_terracotta",
    "minecraft:bricks",
    "minecraft:cyan_stained_glass",
    "minecraft:light_blue_stained_glass",
    "minecraft:white_stained_glass",
    "minecraft:gold_block",
    "minecraft:raw_gold_block",
    "minecraft:oxidized_copper",
    "minecraft:weathered_copper",
    "minecraft:sea_lantern",
    "minecraft:lantern",
    "minecraft:end_rod",
    "minecraft:red_wool",
    "minecraft:red_carpet",
    "minecraft:oak_planks",
    "minecraft:dark_oak_slab",
    "minecraft:iron_bars",
}

NON_SOLID = {"minecraft:air", "minecraft:water"}

BLOCK_RGB: dict[str, tuple[int, int, int]] = {
    "minecraft:air": (14, 18, 25),
    "minecraft:water": (38, 108, 178),
    "minecraft:smooth_sandstone": (222, 202, 152),
    "minecraft:smooth_sandstone_slab": (214, 194, 144),
    "minecraft:smooth_sandstone_stairs": (210, 190, 140),
    "minecraft:sandstone": (212, 191, 140),
    "minecraft:cut_sandstone": (228, 209, 160),
    "minecraft:chiseled_sandstone": (218, 197, 145),
    "minecraft:sandstone_wall": (204, 184, 134),
    "minecraft:end_stone_bricks": (226, 224, 172),
    "minecraft:smooth_quartz": (244, 240, 234),
    "minecraft:smooth_quartz_slab": (236, 232, 225),
    "minecraft:quartz_block": (242, 238, 232),
    "minecraft:quartz_pillar": (235, 231, 224),
    "minecraft:polished_andesite": (138, 140, 142),
    "minecraft:polished_diorite": (212, 212, 214),
    "minecraft:andesite": (126, 128, 130),
    "minecraft:deepslate_tiles": (56, 60, 70),
    "minecraft:deepslate_tile_slab": (62, 66, 76),
    "minecraft:deepslate_bricks": (68, 72, 82),
    "minecraft:polished_deepslate": (76, 80, 90),
    "minecraft:gray_terracotta": (60, 52, 50),
    "minecraft:bricks": (158, 86, 68),
    "minecraft:cyan_stained_glass": (106, 168, 196),
    "minecraft:light_blue_stained_glass": (148, 204, 238),
    "minecraft:white_stained_glass": (228, 238, 244),
    "minecraft:gold_block": (246, 204, 62),
    "minecraft:raw_gold_block": (228, 178, 52),
    "minecraft:oxidized_copper": (78, 168, 134),
    "minecraft:weathered_copper": (108, 148, 118),
    "minecraft:sea_lantern": (222, 248, 242),
    "minecraft:lantern": (250, 210, 112),
    "minecraft:end_rod": (252, 246, 228),
    "minecraft:red_wool": (166, 38, 38),
    "minecraft:red_carpet": (176, 42, 42),
    "minecraft:oak_planks": (166, 132, 82),
    "minecraft:dark_oak_slab": (90, 58, 34),
    "minecraft:iron_bars": (92, 98, 108),
}


def to_uv(x: float, z: float) -> tuple[float, float]:
    """Convierte coordenadas Minecraft (X, Z) al sistema local del palacio (u=W->E, v=N->S)."""
    dx = x - PALACE_CX
    dz = z - PALACE_CZ
    return dx * _CT - dz * _ST, dx * _ST + dz * _CT


def from_uv(u: float, v: float) -> tuple[float, float]:
    """Convierte coordenadas locales (u, v) del palacio a Minecraft (X, Z)."""
    return PALACE_CX + u * _CT + v * _ST, PALACE_CZ - u * _ST + v * _CT


def outer_u_bounds(v: float) -> tuple[float, float] | None:
    """Devuelve (u_min, u_max) del contorno IGN del Palais de l'Hôtel de Ville para un v dado."""
    av = abs(v)
    if av > 108.0:
        return None
    if av <= 22.0:
        # Pabellón Central Oeste (Place HDV) y Este (Rue Lobau)
        return (-66.5, 67.0)
    if av < 32.0:
        return (-62.5, 64.0)
    if av <= 52.0:
        # Pabellones intermedios (portones laterales / Avant-corps)
        return (-66.5, 67.0)
    if av < 82.0:
        # Alas de cortina retiradas
        return (-58.5, 64.0)
    if av <= 102.0:
        # Pabellones de esquina
        return (-63.0, 63.0)
    # Fachadas extremas Norte (v<-102) y Sur (v>102): pabellones de esquina + cuerpo central Norte/Sur
    return (-63.0, 63.0)


def in_palace_envelope(u: float, v: float) -> bool:
    """Pertenece al polígono exterior articulado (incluye patios) sobre IGN[20]."""
    bounds = outer_u_bounds(v)
    if bounds is None:
        return False
    u0, u1 = bounds
    if not (u0 <= u <= u1):
        return False
    # Aleros retraídos Norte y Sur entre pabellones de esquina y cuerpo central Norte/Sur (como IGN[20])
    if abs(v) > 103.5 and 16.0 < abs(u) < 38.0:
        return False
    return True


def courtyard_kind(u: float, v: float) -> str | None:
    """Identifica si (u, v) cae dentro de alguno de los 3 patios históricos del palacio."""
    if -35.0 <= u <= 12.0 and -64.0 <= v <= -27.0:
        return "cour_nord"
    if -35.0 <= u <= 12.0 and 27.0 <= v <= 64.0:
        return "cour_sud"
    if -24.0 <= u <= 6.0 and -12.0 <= v <= 12.0:
        return "cour_honneur"
    return None


def roof_zone_info(u: float, v: float) -> tuple[str, int, int, float, float, float, float]:
    """
    Devuelve (zona, y_base, y_top, u_c, v_c, half_u, half_v) para construir los tejados
    de pizarra mansardados con la silueta exacta de pabellones de esquina, intermedios y centrales.
    """
    av = abs(v)
    # 1. Pabellón Central Oeste (base de Horloge y Beffroi)
    if -67.0 <= u <= -36.0 and av <= 22.0:
        return ("center_west", 102, 126, -51.5, 0.0, 15.5, 22.0)
    # 2. Pabellón Central Este (Rue Lobau)
    if 36.0 <= u <= 67.5 and av <= 22.0:
        return ("center_east", 102, 125, 51.5, 0.0, 16.0, 22.0)
    # 3. 4 Pabellones de Esquina (más altos y piramidales)
    if av >= 81.5:
        sv = -1.0 if v < 0 else 1.0
        vc = sv * 95.0
        if u < -34.0:
            return ("corner_west", 102, 127, -49.5, vc, 15.5, 13.5)
        if u > 34.0:
            return ("corner_east", 102, 127, 49.5, vc, 15.5, 13.5)
    # 4. Pabellones Intermedios Oeste/Este
    if 32.0 <= av <= 52.0:
        sv = -1.0 if v < 0 else 1.0
        vc = sv * 42.0
        if u < -36.0:
            return ("inter_west", 102, 122, -51.5, vc, 15.5, 10.5)
        if u > 36.0:
            return ("inter_east", 102, 122, 51.5, vc, 15.5, 10.5)
    # 5. Cuerpo Central Norte / Sur
    if av >= 94.0 and abs(u) <= 18.0:
        sv = -1.0 if v < 0 else 1.0
        return ("center_ns", 102, 121, 0.0, sv * 98.0, 18.0, 10.5)
    # 6. Alas longitudinales de conexión (Norte/Sur y galerías interiores — notablemente más bajas que los pabellones)
    if av >= 72.0:
        sv = -1.0 if v < 0 else 1.0
        return ("wing_ns", 102, 113, 0.0, sv * 91.0, 63.0, 16.0)
    if u < -35.0:
        return ("wing_west", 102, 113, -47.0, v, 13.0, 110.0)
    if u > 12.0:
        return ("wing_east", 102, 113, 40.0, v, 27.5, 110.0)
    # Travesaños entre los 3 patios
    if -27.0 < v < -12.0:
        return ("cross_n", 102, 112, -12.0, -19.5, 25.0, 8.0)
    if 12.0 < v < 27.0:
        return ("cross_s", 102, 112, -12.0, 19.5, 25.0, 8.0)
    return ("wing_other", 102, 113, 0.0, 0.0, 30.0, 30.0)


class Phase4BHotelDeVilleBuilder:
    def __init__(self) -> None:
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self._grid: dict[tuple[int, int], dict[str, Any]] = {}
        self._precompute_grid()

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        if block not in VALID_BLOCKS:
            raise ValueError(f"Bloque invalido: {block}")
        if not (55 <= y <= 155):
            return
        pos = (int(x), int(y), int(z))
        old_wave = None
        for wn, wmap in self.waves.items():
            if pos in wmap and wn != wave:
                old_wave = wn
                break
        if old_wave:
            del self.waves[old_wave][pos]
        self.waves.setdefault(wave, {})[pos] = block
        self.voxels[pos] = block

    def get_block(self, x: int, y: int, z: int) -> str:
        if (x, y, z) in self.voxels:
            return self.voxels[(x, y, z)]
        if y <= Y_PARVIS_TOP:
            return "minecraft:smooth_sandstone"
        return "minecraft:air"

    def _precompute_grid(self) -> None:
        """Rasteriza y clasifica cada columna (x, z) en exterior, edificio sólido, patio, pared ext/int."""
        raw: dict[tuple[int, int], tuple[float, float, bool, str | None]] = {}
        for x in range(P4B_XMIN, P4B_XMAX + 1):
            for z in range(P4B_ZMIN, P4B_ZMAX + 1):
                u, v = to_uv(x + 0.5, z + 0.5)
                env = in_palace_envelope(u, v)
                court = courtyard_kind(u, v) if env else None
                raw[(x, z)] = (u, v, env, court)

        for (x, z), (u, v, env, court) in raw.items():
            if not env:
                continue
            is_roof_mass = court is None
            ext_wall = False
            court_wall = False
            if is_roof_mass:
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nb = raw.get((x + dx, z + dz))
                    if nb is None or not nb[2]:
                        ext_wall = True
                    elif nb[3] is not None:
                        court_wall = True
                # Segunda fila de grosor arquitectónico (para pilastras, hornacinas y lucernarios)
                if not ext_wall and not court_wall:
                    for dx in (-2, -1, 0, 1, 2):
                        for dz in (-2, -1, 0, 1, 2):
                            if abs(dx) + abs(dz) > 2:
                                continue
                            nb = raw.get((x + dx, z + dz))
                            if nb is None or not nb[2]:
                                ext_wall = True
                            elif nb[3] is not None:
                                court_wall = True
            self._grid[(x, z)] = {
                "u": u,
                "v": v,
                "court": court,
                "ext_wall": ext_wall,
                "court_wall": court_wall,
                "solid_mass": is_roof_mass,
            }

    @staticmethod
    def _is_portal_opening(u: float, v: float, y: int) -> bool:
        """Pasos abovedados transitables conectando Place HDV, calles laterales y los 3 patios."""
        # 1. Triple Pórtico Oeste (Place de l'Hôtel de Ville -> Vestíbulo -> Cour d'Honneur)
        if u <= -22.0 and y <= 73:
            # Arco central principal
            if abs(v) <= 3.8 and y <= (73 if abs(v) <= 2.3 else 70):
                return True
            # Dos arcos laterales del pórtico
            if 5.2 <= abs(v) <= 8.4 and y <= (71 if 5.8 <= abs(v) <= 7.8 else 69):
                return True
        # 2. Portes-Cochères Oeste -> Cour Nord (v ~ -42) y Cour Sud (v ~ +42)
        if u <= -33.0 and y <= 71:
            if abs(v + 42.0) <= 3.2 and y <= (71 if abs(v + 42.0) <= 2.0 else 69):
                return True
            if abs(v - 42.0) <= 3.2 and y <= (71 if abs(v - 42.0) <= 2.0 else 69):
                return True
        # 3. Portón Norte (Rue de Rivoli <-> Cour Nord) y Portón Sur (Quai HDV <-> Cour Sud)
        if abs(u + 11.0) <= 3.2 and (v <= -62.0 or v >= 62.0) and y <= 71:
            if y <= (71 if abs(u + 11.0) <= 2.0 else 69):
                return True
        # 4. Portón Este (Rue Lobau <-> Galería Este <-> Cour d'Honneur)
        if u >= 4.0 and abs(v) <= 3.4 and y <= (72 if abs(v) <= 2.2 else 70):
            return True
        # 5. Galerías abovedadas que comunican Cour d'Honneur <-> Cour Nord y Cour Sud (en u ~ -9 y u ~ +2)
        if 10.5 <= abs(v) <= 28.5 and y <= 70:
            if abs(u + 12.0) <= 3.2 or abs(u - 1.5) <= 2.8:
                return True
        # 6. Pasillos longitudinales interiores Norte/Sur en 1ª planta (`Y=76..86`) comunicando todo el piso
        if 76 <= y <= 86:
            # Galería que rodea Cour d'Honneur y conecta con Escalier d'Honneur y Salle des Fêtes
            if -50.0 <= u <= 56.0 and 13.5 <= abs(v) <= 24.5:
                return True
            if 13.5 <= u <= 56.0 and abs(v) <= 50.0:
                return True
            # Paseo al Balcón Ceremonial Oeste (`v in [-14..+14], u <= -60`)
            if u <= -48.0 and abs(v) <= 10.0:
                return True
        return False

    def build_wave1_masonry_facades_and_courtyards(self) -> None:
        """Pavimentos reales, fachadas neorrenacentistas, arcadas de los 3 patios, nichos y portales."""
        w = "Wave1_Muros_Fachadas_y_Patios"
        for (x, z), cell in self._grid.items():
            u, v = cell["u"], cell["v"]
            court = cell["court"]

            # 1. Pavimento de patios y planta baja
            if court == "cour_honneur":
                checker = ((int(round(u)) + int(round(v))) // 2) % 2 == 0
                border = abs(u + 9.0) > 12.5 or abs(v) > 9.5
                blk = (
                    "minecraft:end_stone_bricks"
                    if border
                    else ("minecraft:smooth_quartz" if checker else "minecraft:polished_andesite")
                )
                self.set_block(w, x, Y_PARVIS_TOP, z, blk)
                continue

            if court in ("cour_nord", "cour_sud"):
                cx_c = -11.5
                cz_c = -45.5 if court == "cour_nord" else 45.5
                dc = math.hypot(u - cx_c, v - cz_c)
                if dc <= 4.2:
                    blk = "minecraft:water" if dc <= 2.8 else "minecraft:polished_andesite"
                elif (int(round(u)) % 6 == 0) or (int(round(v)) % 6 == 0):
                    blk = "minecraft:end_stone_bricks"
                else:
                    blk = "minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:sandstone"
                self.set_block(w, x, Y_PARVIS_TOP, z, blk)
                continue

            # Suelo interior de galerías y vestíbulos (`Y=63`) + forjados (`Y=75`, `Y=89`)
            in_vestibule = u <= 6.0 and abs(v) <= 10.0
            in_salle_fetes = 14.0 <= u <= 58.0 and abs(v) <= 52.0
            in_gallery = (13.0 <= abs(v) <= 25.5 and -52.0 <= u <= 58.0) or (u <= -45.0 and abs(v) <= 12.0)

            floor_g = "minecraft:polished_diorite" if (in_vestibule or ((int(round(u)) + int(round(v))) % 2 == 0)) else "minecraft:smooth_sandstone"
            self.set_block(w, x, Y_PARVIS_TOP, z, floor_g)

            # Forjados 1ª planta (Y=75) y 2ª planta (Y=89), dejando huecos de las escaleras de honor
            stair_hole_n = (8.0 <= u <= 23.0) and (-25.0 <= v <= -14.0)
            stair_hole_s = (8.0 <= u <= 23.0) and (14.0 <= v <= 25.0)
            if not (stair_hole_n or stair_hole_s):
                if in_salle_fetes and abs(v) <= 3.5:
                    self.set_block(w, x, 75, z, "minecraft:red_wool")
                elif in_salle_fetes:
                    self.set_block(w, x, 75, z, "minecraft:oak_planks" if (int(round(u)) + int(round(v))) % 2 else "minecraft:smooth_sandstone")
                else:
                    self.set_block(w, x, 75, z, "minecraft:smooth_sandstone")

            # Techo de Sala de Fiestas / 2ª planta (Y=89, doble altura en Salle des Fêtes hasta Y=95)
            if not in_salle_fetes:
                self.set_block(w, x, 89, z, "minecraft:smooth_sandstone")
            else:
                # Artesonado dorado de la Grande Salle des Fêtes en Y=95
                coffered = (int(round(u)) % 6 == 0) or (int(round(v)) % 6 == 0)
                self.set_block(w, x, 95, z, "minecraft:gold_block" if coffered else "minecraft:smooth_quartz")

            # Muros exteriores o muros de patio (huecos por dentro para maximizar velocidad y habitabilidad)
            if not cell["ext_wall"] and not cell["court_wall"]:
                continue

            is_ext = cell["ext_wall"]
            # Orientación real del paño de muro (Norte/Sur varía con u; Oeste/Este varía con v)
            is_ns_face = False
            if is_ext and abs(v) >= 101.0:
                is_ns_face = True
            elif not is_ext and cell["court_wall"]:
                if (abs(abs(v) - 12.0) <= 3.0 or abs(abs(v) - 27.0) <= 3.0 or abs(abs(v) - 64.0) <= 3.0) and (-36.0 <= u <= 13.0):
                    is_ns_face = True
            elif is_ext and ((22.0 <= abs(v) <= 25.0 or 52.0 <= abs(v) <= 55.0 or 80.0 <= abs(v) <= 84.0) and abs(u) >= 57.0):
                is_ns_face = True

            is_pavilion = abs(v) <= 22.0 or 32.0 <= abs(v) <= 52.0 or abs(v) >= 82.0
            bay_coord = int(round(u if is_ns_face else v))
            bay_phase = bay_coord % 6
            on_pilaster = bay_phase == 0
            on_window = bay_phase in (2, 3)
            on_niche = (bay_phase == 5) and is_ext and (u < -30.0 or u > 35.0 or abs(v) >= 84.0)

            for y in range(64, 103):
                if self._is_portal_opening(u, v, y):
                    continue

                # Parapeto balaustrada en coronación de cornisa (`Y=101..102`)
                if y == 102:
                    blk = "minecraft:smooth_quartz_slab" if on_pilaster else "minecraft:sandstone_wall"
                    self.set_block(w, x, y, z, blk)
                    continue
                if y == 101:
                    self.set_block(w, x, y, z, "minecraft:end_stone_bricks" if on_pilaster else "minecraft:cut_sandstone")
                    continue
                # Cornisa principal IGN 25.2m (`Y=99..100`) y cornisas entre pisos (`Y=74, 88`)
                if y in (99, 100):
                    self.set_block(w, x, y, z, "minecraft:smooth_quartz" if y == 100 else "minecraft:chiseled_sandstone")
                    continue
                if y in (74, 88):
                    self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                    continue

                # Arcadas abiertas en planta baja alrededor de los 3 patios (`Y=64..72`)
                if cell["court_wall"] and not is_ext and 64 <= y <= 72:
                    if bay_phase in (1, 2, 3, 4) and (y <= 69 or bay_phase in (2, 3)):
                        continue
                    self.set_block(w, x, y, z, "minecraft:quartz_pillar" if on_pilaster else "minecraft:cut_sandstone")
                    continue

                # Pilastras y sillares de piedra Luteciana
                if on_pilaster:
                    if is_pavilion and 76 <= y <= 98:
                        self.set_block(w, x, y, z, "minecraft:quartz_pillar")
                    else:
                        self.set_block(w, x, y, z, "minecraft:end_stone_bricks" if y < 74 else "minecraft:cut_sandstone")
                    continue

                # Ventanales altos renacentistas
                in_win_band = (66 <= y <= 72) or (77 <= y <= 85) or (91 <= y <= 97)
                if on_window and in_win_band:
                    if is_ext and ((y == 77) or (y == 91)):
                        self.set_block(w, x, y, z, "minecraft:smooth_sandstone_slab")
                    elif is_ext and y in (85, 97):
                        self.set_block(w, x, y, z, "minecraft:smooth_quartz")
                    else:
                        blk = "minecraft:light_blue_stained_glass" if (77 <= y <= 85) else "minecraft:cyan_stained_glass"
                        self.set_block(w, x, y, z, blk)
                    continue

                # Hornacinas con estatuas en planta noble (`Y=77..84`) y 2º piso (`Y=91..96`)
                if on_niche and ((77 <= y <= 84) or (91 <= y <= 96)):
                    if y in (77, 91):
                        self.set_block(w, x, y, z, "minecraft:gold_block")
                    elif y in (78, 79, 80, 92, 93):
                        self.set_block(w, x, y, z, "minecraft:quartz_pillar")
                    else:
                        self.set_block(w, x, y, z, "minecraft:gray_terracotta")
                    continue

                # Mampostería base
                if y < 74:
                    blk = "minecraft:end_stone_bricks" if y % 3 == 0 else "minecraft:sandstone"
                else:
                    blk = "minecraft:smooth_sandstone" if (x + y + z) % 7 else "minecraft:cut_sandstone"
                self.set_block(w, x, y, z, blk)

        # Adornos en patios abiertos (fuente en Cour Nord y monumento en Cour Sud) y claraboya Cour d'Honneur
        for u_pt, v_pt, y_base, kind in [(-11.5, -45.5, 64, "fountain"), (-11.5, 45.5, 64, "statue")]:
            mx, mz = [int(round(val)) for val in from_uv(u_pt, v_pt)]
            if kind == "fountain":
                for y in range(y_base, y_base + 5):
                    self.set_block(w, mx, y, mz, "minecraft:oxidized_copper" if y >= 66 else "minecraft:polished_andesite")
                self.set_block(w, mx, y_base + 5, mz, "minecraft:sea_lantern")
                self.set_block(w, mx, y_base + 6, mz, "minecraft:gold_block")
            else:
                for dx in range(-1, 2):
                    for dz in range(-1, 2):
                        self.set_block(w, mx + dx, 64, mz + dz, "minecraft:polished_andesite")
                for y in range(65, 69):
                    self.set_block(w, mx, y, mz, "minecraft:raw_gold_block" if y >= 67 else "minecraft:quartz_pillar")
                self.set_block(w, mx, 69, mz, "minecraft:gold_block")

        # Lucernario acristalado a dos/cuatro aguas de la Cour d'Honneur (OSM Way 1204205148, Y=82..88)
        for x in range(138, 176):
            for z in range(-644, -616):
                u, v = to_uv(x + 0.5, z + 0.5)
                if -24.5 <= u <= 6.5 and -12.5 <= v <= 12.5:
                    du = min(abs(u - (-24.5)), abs(6.5 - u))
                    dv = min(abs(v - (-12.5)), abs(12.5 - v))
                    h = int(round(82 + min(du, dv) * 0.5))
                    h = min(88, h)
                    on_rib = (int(round(u)) % 5 == 0) or (int(round(v)) % 5 == 0) or h == 82
                    self.set_block(w, x, h, z, "minecraft:iron_bars" if on_rib else "minecraft:white_stained_glass")

    def build_wave2_mansard_roofs_horloge_and_beffroi(self) -> None:
        """Cubiertas mansardadas de pizarra, lucarnas de piedra, chimeneas, Reloj Astronómico y Beffroi."""
        w = "Wave2_Tejados_Lucarnas_Horloge_y_Beffroi"

        # 1. Cubiertas mansardadas de pizarra por jerarquía de pabellones y alas
        for (x, z), cell in self._grid.items():
            if not cell["solid_mass"]:
                continue
            u, v = cell["u"], cell["v"]
            zone, y0, y1, uc, vc, hu, hv = roof_zone_info(u, v)

            span = y1 - y0
            norm_dist = max(abs(u - uc) / max(1.0, hu), abs(v - vc) / max(1.0, hv))
            if zone.startswith("wing_") or zone.startswith("cross_"):
                if zone in ("wing_west", "wing_east"):
                    norm_dist = abs(u - uc) / max(1.0, hu)
                elif zone == "wing_ns":
                    norm_dist = abs(v - vc) / max(1.0, hv)
                else:
                    norm_dist = abs(v - vc) / max(1.0, hv)
                # Techo truncado típico de París con meseta superior
                t = min(1.0, max(0.0, 1.0 - norm_dist * 1.15))
                ry = int(round(y0 + t * span))
            else:
                # Pabellón piramidal truncado con cumbrera plana estrecha
                t = min(1.0, max(0.0, (1.0 - norm_dist) * 1.25))
                ry = int(round(y0 + t * span))

            # Sólo colocar la piel del tejado (con espesor de 2 bloques para que no queden huecos en pendiente)
            for dy in (0, -1):
                yy = ry + dy
                if yy < y0:
                    continue
                if yy >= y1 - 1:
                    # Cumbrera metálica dorada / zinc oxidado
                    crest = (int(round(u + v)) % 4 == 0)
                    blk = "minecraft:gold_block" if (yy == ry and crest) else "minecraft:weathered_copper"
                else:
                    blk = "minecraft:deepslate_tiles" if (x + z + yy) % 5 else "minecraft:deepslate_bricks"
                self.set_block(w, x, yy, z, blk)

            # Cremallera ornamental dorada en cumbrera superior
            if ry >= y1 - 1 and (int(round(u)) + int(round(v))) % 3 == 0:
                self.set_block(w, x, ry + 1, z, "minecraft:gold_block" if (x + z) % 2 == 0 else "minecraft:oxidized_copper")

            # Lucarnas de piedra caliza con frontón en el tercio inferior de cada pendiente
            if abs(ry - (y0 + 3)) <= 1 and ((int(round(v)) % 10 in (0, 1, 2) and abs(u) > 40.0) or (int(round(u)) % 10 in (0, 1, 2) and abs(v) > 85.0)):
                for ly in range(y0 + 1, y0 + 7):
                    if ly in (y0 + 2, y0 + 3, y0 + 4) and ((int(round(v)) % 10 == 1) or (int(round(u)) % 10 == 1)):
                        self.set_block(w, x, ly, z, "minecraft:cyan_stained_glass")
                    elif ly == y0 + 6:
                        self.set_block(w, x, ly, z, "minecraft:smooth_quartz_slab")
                    else:
                        self.set_block(w, x, ly, z, "minecraft:smooth_sandstone")

        # 2. Chimeneas monumentales en pabellones de esquina, intermedios y alas
        chimney_uvs = [
            (-52.0, -96.0), (-52.0, -84.0), (50.0, -96.0), (50.0, -84.0),
            (-52.0, 96.0), (-52.0, 84.0), (50.0, 96.0), (50.0, 84.0),
            (-50.0, -42.0), (-50.0, 42.0), (50.0, -42.0), (50.0, 42.0),
            (-24.0, -92.0), (24.0, -92.0), (-24.0, 92.0), (24.0, 92.0),
        ]
        for cu, cv in chimney_uvs:
            cx, cz = [int(round(val)) for val in from_uv(cu, cv)]
            for dx in range(-1, 2):
                for dz in range(-1, 2):
                    if abs(dx) == 1 and abs(dz) == 1:
                        continue
                    for y in range(114, 130):
                        if y >= 128 and dx == 0 and dz == 0:
                            self.set_block(w, cx + dx, y, cz + dz, "minecraft:bricks")
                        elif y == 127:
                            self.set_block(w, cx + dx, y, cz + dz, "minecraft:cut_sandstone")
                        else:
                            self.set_block(w, cx + dx, y, cz + dz, "minecraft:smooth_sandstone")

        # 3. Gran Frontón Esculpido + Reloj Astronómico (Horloge) en la fachada central Oeste (`u ~ -66..-63, v ~ -9..+9, Y=101..115`)
        for v_off in range(-9, 10):
            peak = 113 - abs(v_off)
            for u_off in (-66, -65, -64):
                px, pz = [int(round(val)) for val in from_uv(u_off, v_off)]
                for y in range(101, peak + 1):
                    r2 = (v_off ** 2) + ((y - 105.0) ** 2)
                    if u_off == -66 and r2 <= 22.0:
                        if 14.0 <= r2 <= 22.0:
                            self.set_block(w, px, y, pz, "minecraft:gold_block")
                        elif abs(v_off) <= 0.6 and 105 <= y <= 108:
                            self.set_block(w, px, y, pz, "minecraft:deepslate_tiles")
                        elif 0 <= v_off <= 3 and y == 105:
                            self.set_block(w, px, y, pz, "minecraft:deepslate_tiles")
                        elif r2 < 3.0:
                            self.set_block(w, px, y, pz, "minecraft:sea_lantern")
                        else:
                            self.set_block(w, px, y, pz, "minecraft:quartz_block")
                    elif abs(v_off) == 7 and y <= 112:
                        # Obeliscos flanqueando el reloj
                        self.set_block(w, px, y, pz, "minecraft:gold_block" if y == 112 else "minecraft:quartz_pillar")
                    else:
                        self.set_block(w, px, y, pz, "minecraft:smooth_quartz" if y == peak else "minecraft:smooth_sandstone")

        # 4. Icónico Campanario Central (Beffroi) sobre el Pabellón Oeste (`u=-52, v=0, Y=118..146`)
        bu_c, bv_c = -51.5, 0.0
        for x in range(104, 124):
            for z in range(-642, -620):
                u, v = to_uv(x + 0.5, z + 0.5)
                du = abs(u - bu_c)
                dv = abs(v - bv_c)
                dmax = max(du, dv)
                # Base octogonal / cuadrada de piedra (Y=118..126)
                if dmax <= 5.5:
                    for y in range(118, 127):
                        if dmax >= 3.6 or y == 126:
                            blk = "minecraft:quartz_pillar" if (du >= 3.6 and dv >= 3.6) else "minecraft:smooth_sandstone"
                            self.set_block(w, x, y, z, blk)
                        elif y == 126:
                            self.set_block(w, x, y, z, "minecraft:cut_sandstone")
                # Linterna abierta campanario (Y=127..134) con columnas, iluminación y campana dorada
                if dmax <= 4.3:
                    for y in range(127, 135):
                        if y == 134:
                            self.set_block(w, x, y, z, "minecraft:gold_block" if dmax >= 3.3 else "minecraft:smooth_quartz")
                        elif du >= 2.8 and dv >= 2.8:
                            self.set_block(w, x, y, z, "minecraft:quartz_pillar")
                        elif du <= 1.2 and dv <= 1.2 and 129 <= y <= 132:
                            self.set_block(w, x, y, z, "minecraft:gold_block" if y >= 130 else "minecraft:sea_lantern")
                # Aguja piramidal en pizarra + cobre oxidado + remate dorado (Y=135..146)
                for y in range(135, 147):
                    rad = max(0.45, 4.2 * (145.5 - y) / 11.0)
                    if dmax <= rad and (dmax >= rad - 1.2 or y >= 143):
                        if y >= 144:
                            blk = "minecraft:gold_block"
                        elif y >= 141 or (y % 3 == 0 and du <= 1.0):
                            blk = "minecraft:oxidized_copper"
                        else:
                            blk = "minecraft:deepslate_tiles"
                        self.set_block(w, x, y, z, blk)

    def build_wave3_stairs_interiors_balcony_and_plaza_link(self) -> None:
        """Escaliers d'Honneur 1:1, Grande Salle des Fêtes, balcón ceremonial y unión con Place HDV."""
        w = "Wave3_Escaliers_Interior_y_Balcon"

        # 1. Balcón Ceremonial Oeste sobre el pórtico (`u in [-69..-67], v in [-14..+14], Y=75..76`)
        for x in range(92, 104):
            for z in range(-646, -610):
                u, v = to_uv(x + 0.5, z + 0.5)
                if -69.2 <= u <= -66.4 and -14.0 <= v <= 14.0:
                    self.set_block(w, x, 75, z, "minecraft:smooth_quartz")
                    if u <= -68.2 or abs(v) >= 13.0:
                        self.set_block(w, x, 76, z, "minecraft:sandstone_wall")
                    else:
                        self.set_block(w, x, 76, z, "minecraft:air")
                    for y in range(77, 81):
                        self.set_block(w, x, y, z, "minecraft:air")

        # 2. Dos Escaliers d'Honneur 1:1 (subiendo desde planta baja u=8..23 hasta 1ª planta Y=76)
        # Cada paso avanza 1 bloque en u (+u hacia Este) y sube 1 bloque en Y (64 -> 76)
        for sign_v in (-1.0, 1.0):
            v0, v1 = (14.5, 24.0) if sign_v > 0 else (-24.0, -14.5)
            for x in range(168, 194):
                for z in range(-656, -600):
                    u, v = to_uv(x + 0.5, z + 0.5)
                    if 8.0 <= u <= 23.0 and v0 <= v <= v1:
                        step_y = 63 + int(round(u - 8.0))
                        step_y = max(63, min(75, step_y))
                        on_rail = (v <= v0 + 1.0) or (v >= v1 - 1.0)
                        for y in range(63, step_y + 1):
                            if y == step_y:
                                self.set_block(w, x, y, z, "minecraft:smooth_quartz" if not on_rail else "minecraft:cut_sandstone")
                            elif y >= 64:
                                self.set_block(w, x, y, z, "minecraft:sandstone")
                        if on_rail and step_y >= 64:
                            self.set_block(w, x, step_y + 1, z, "minecraft:sandstone_wall")
                        # Despejar aire sobre las escaleras para caminar fluido sin golpear techo
                        for y in range(step_y + (2 if on_rail else 1), 87):
                            self.set_block(w, x, y, z, "minecraft:air")

        # 3. Candelabros y columnas doradas de la Grande Salle des Fêtes (`u in [18..52], v in [-44..+44], Y=76..94`)
        for cu in (24.0, 36.0, 48.0):
            for cv in (-36.0, -18.0, 0.0, 18.0, 36.0):
                cx, cz = [int(round(val)) for val in from_uv(cu, cv)]
                if cv in (-18.0, 18.0):
                    # Columnas corintias con capitel dorado
                    for y in range(76, 95):
                        self.set_block(w, cx, y, cz, "minecraft:gold_block" if y >= 93 else "minecraft:quartz_pillar")
                else:
                    # Grandes arañas de cristal colgantes desde el artesonado Y=95
                    for y in range(90, 95):
                        self.set_block(w, cx, y, cz, "minecraft:gold_block" if y >= 92 else "minecraft:sea_lantern")
                    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        self.set_block(w, cx + dx, 90, cz + dz, "minecraft:end_rod")

        # 4. Tapiz ceremonial continuo entre Place de l'Hôtel de Ville (X=88..99, Z=-634..-622) y la entrada triple
        for x in range(88, 102):
            for z in range(-636, -616):
                u, v = to_uv(x + 0.5, z + 0.5)
                if -77.0 <= u <= -62.0 and -9.0 <= v <= 9.0:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:polished_diorite" if abs(v) <= 3.5 else "minecraft:smooth_sandstone")
                    for y in range(64, 68):
                        if (x, y, z) not in self.voxels:
                            self.set_block(w, x, y, z, "minecraft:air")

    def build_all(self) -> dict[str, Any]:
        self.build_wave1_masonry_facades_and_courtyards()
        self.build_wave2_mansard_roofs_horloge_and_beffroi()
        self.build_wave3_stairs_interiors_balcony_and_plaza_link()
        return {
            "total_voxels": len(self.voxels),
            "grid_cells": len(self._grid),
            "cour_nord": sum(1 for c in self._grid.values() if c["court"] == "cour_nord"),
            "cour_honneur": sum(1 for c in self._grid.values() if c["court"] == "cour_honneur"),
            "cour_sud": sum(1 for c in self._grid.values() if c["court"] == "cour_sud"),
        }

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
        """BFS 3D peatonal desde Place de l'Hôtel de Ville (88, 64, -628) hasta los 3 patios, salidas y Salle des Fêtes."""
        start = (88, 64, -628)

        def uv_target(u: float, v: float, y: int) -> tuple[int, int, int]:
            tx, tz = [int(round(val)) for val in from_uv(u, v)]
            for r in range(0, 4):
                for dx in range(-r, r + 1):
                    for dz in range(-r, r + 1):
                        for dy in (0, 1, -1):
                            if self._is_walkable_at(tx + dx, y + dy, tz + dz):
                                return (tx + dx, y + dy, tz + dz)
            return (tx, y, tz)

        targets = {
            "Portico_Oeste_Place": uv_target(-65.0, 0.0, 64),
            "Cour_d_Honneur_Centro": uv_target(-9.0, 0.0, 64),
            "Cour_Nord_Cielo_Abierto": uv_target(-11.5, -36.0, 64),
            "Cour_Sud_Cielo_Abierto": uv_target(-11.5, 36.0, 64),
            "Portal_Norte_Rue_Rivoli": uv_target(-11.0, -106.0, 64),
            "Portal_Sur_Quai_HDV": uv_target(-11.0, 106.0, 64),
            "Portal_Este_Rue_Lobau": uv_target(65.0, 0.0, 64),
            "Salle_des_Fetes_Planta_1": uv_target(30.0, 0.0, 76),
        }

        visited: set[tuple[int, int, int]] = {start}
        q = deque([(start, 0)])
        found: dict[str, int] = {}
        lookup: dict[tuple[int, int, int], list[str]] = {}
        for nm, pos in targets.items():
            lookup.setdefault(pos, []).append(nm)

        bx0, bx1 = 84, P4B_XMAX
        bz0, bz1 = P4B_ZMIN, P4B_ZMAX
        while q and len(found) < len(targets):
            (x, y, z), dist = q.popleft()
            if (x, y, z) in lookup:
                for nm in lookup[(x, y, z)]:
                    if nm not in found:
                        found[nm] = dist
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = x + dx, z + dz
                if not (bx0 <= nx <= bx1 and bz0 <= nz <= bz1):
                    continue
                for ny in (y, y - 1, y + 1):
                    if not (63 <= ny <= 84):
                        continue
                    nxt = (nx, ny, nz)
                    if nxt in visited:
                        continue
                    if self._is_walkable_at(nx, ny, nz):
                        visited.add(nxt)
                        q.append((nxt, dist + 1))

        info = {
            "start": start,
            "visited_cells": len(visited),
            "targets": {
                nm: {"pos": pos, "reachable": nm in found, "steps": found.get(nm)}
                for nm, pos in targets.items()
            },
        }
        return len(found) == len(targets), info

    def generate_preview_png(self, bfs: dict[str, Any], counts: dict[str, Any]) -> Path:
        """Renderiza 4 vistas técnicas: Alzado Oeste (Place HDV), Alzado Sur, Corte por Cour d'Honneur y Planta Y=66."""
        w_img, h_img = 1920, 1280
        img = Image.new("RGB", (w_img, h_img), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 24)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 17)
            f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 14)
        except Exception:
            f_hdr = f_sub = f_sm = ImageFont.load_default()

        # 1. Alzado Oeste (Place de l'Hôtel de Ville, mirando hacia +X, proyectado Z x Y)
        z0, z1 = P4B_ZMIN, P4B_ZMAX
        y0, y1 = 62, 148
        wz = np.zeros((y1 - y0 + 1, z1 - z0 + 1, 3), dtype=np.uint8)
        wz[:, :] = (18, 26, 38)
        for z in range(z0, z1 + 1):
            for y in range(y0, y1 + 1):
                for x in range(P4B_XMIN, P4B_XMAX + 1):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        shade = max(0.76, 1.0 - (x - P4B_XMIN) * 0.0022)
                        c = BLOCK_RGB.get(blk, (180, 180, 180))
                        wz[y1 - y, z - z0] = tuple(int(v * shade) for v in c)
                        break
        west_im = Image.fromarray(wz).resize(((z1 - z0 + 1) * 4, (y1 - y0 + 1) * 4), Image.Resampling.NEAREST)
        img.paste(west_im, (40, 100))
        draw.rectangle([38, 98, 40 + west_im.width + 2, 100 + west_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((40, 76), "Alzado Monumental Oeste (desde Place de l'Hôtel de Ville: Pabellones, Reloj y Beffroi Y=146)", fill=(245, 210, 120), font=f_sm)

        # 2. Corte Longitudinal por el eje central v=0 (Z ≈ -628, X x Y) mostrando Triple Pórtico, Cour d'Honneur + Claraboya, Salle des Fêtes y Beffroi
        x0, x1 = P4B_XMIN, P4B_XMAX
        cx_arr = np.zeros((y1 - y0 + 1, x1 - x0 + 1, 3), dtype=np.uint8)
        cx_arr[:, :] = (16, 22, 32)
        for x in range(x0, x1 + 1):
            _, z_center = [int(round(v)) for v in from_uv(to_uv(x + 0.5, -629.5)[0], 0.0)]
            for y in range(y0, y1 + 1):
                blk = self.get_block(x, y, z_center)
                if blk != "minecraft:air":
                    cx_arr[y1 - y, x - x0] = BLOCK_RGB.get(blk, (175, 175, 175))
        sec_im = Image.fromarray(cx_arr).resize(((x1 - x0 + 1) * 4, (y1 - y0 + 1) * 4), Image.Resampling.NEAREST)
        sx_off = 40 + west_im.width + 40
        img.paste(sec_im, (sx_off, 100))
        draw.rectangle([sx_off - 2, 98, sx_off + sec_im.width + 2, 100 + sec_im.height + 2], outline=(102, 224, 255), width=2)
        draw.text((sx_off, 76), "Corte Longitudinal Eje Central (Vestíbulo -> Cour d'Honneur acristalada -> Salle des Fêtes -> Beffroi)", fill=(135, 220, 250), font=f_sm)

        # 3. Alzado Sur (desde el Quai / Sena mirando al Norte, X x Y)
        sz_arr = np.zeros((y1 - y0 + 1, x1 - x0 + 1, 3), dtype=np.uint8)
        sz_arr[:, :] = (18, 26, 38)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                for z in range(P4B_ZMAX, P4B_ZMIN - 1, -1):
                    blk = self.voxels.get((x, y, z))
                    if blk and blk != "minecraft:air":
                        shade = max(0.76, 1.0 - (P4B_ZMAX - z) * 0.0020)
                        c = BLOCK_RGB.get(blk, (180, 180, 180))
                        sz_arr[y1 - y, x - x0] = tuple(int(v * shade) for v in c)
                        break
        south_im = Image.fromarray(sz_arr).resize(((x1 - x0 + 1) * 4, (y1 - y0 + 1) * 4), Image.Resampling.NEAREST)
        img.paste(south_im, (sx_off, 500))
        draw.rectangle([sx_off - 2, 498, sx_off + south_im.width + 2, 500 + south_im.height + 2], outline=(245, 196, 85), width=2)
        draw.text((sx_off, 476), "Alzado Sur (fachada Quai de l'Hôtel de Ville hacia el Sena)", fill=(245, 210, 120), font=f_sm)

        # 4. Planta arquitectónica Planta Baja (Y=66 muros/portales + Y=63 patios) con marcadores BFS 3D
        pw = x1 - x0 + 1
        ph = z1 - z0 + 1
        plan = np.zeros((ph, pw, 3), dtype=np.uint8)
        plan[:, :] = (24, 30, 42)
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                b66 = self.voxels.get((x, 66, z))
                b63 = self.voxels.get((x, 63, z))
                if b66 and b66 != "minecraft:air":
                    plan[z - z0, x - x0] = BLOCK_RGB.get(b66, (210, 190, 145))
                elif b63:
                    plan[z - z0, x - x0] = BLOCK_RGB.get(b63, (160, 160, 160))
        # Escala 3x para ajustar en panel inferior
        plan_im = Image.fromarray(plan).resize((pw * 3, ph * 3), Image.Resampling.NEAREST)
        px_off, py_off = 40, 500
        img.paste(plan_im, (px_off, py_off))
        draw.rectangle([px_off - 2, py_off - 2, px_off + plan_im.width + 2, py_off + plan_im.height + 2], outline=(102, 224, 255), width=2)
        draw.text((px_off, py_off - 24), "Planta Baja Y=66 + 3 Patios Interiores + Destinos BFS 3D", fill=(135, 220, 250), font=f_sm)

        for nm, info in bfs["targets"].items():
            tx, ty, tz = info["pos"]
            if x0 <= tx <= x1 and z0 <= tz <= z1:
                cx_d = px_off + (tx - x0) * 3
                cy_d = py_off + (tz - z0) * 3
                col = (70, 245, 130) if info["reachable"] else (255, 70, 70)
                draw.ellipse([cx_d - 5, cy_d - 5, cx_d + 5, cy_d + 5], fill=col, outline=(0, 0, 0), width=1)
                draw.text((cx_d + 7, cy_d - 7), f"{nm} (Y={ty})", fill=(245, 250, 255), font=f_sm)

        draw.text(
            (40, 16),
            "PARIS MONUMENTAL (1.5:1) — FASE 4B: PALAIS DE L'HOTEL DE VILLE DE PARIS (IGN + 3 PATIOS + SALLE DES FETES + BEFFROI)",
            fill=(248, 232, 182),
            font=f_hdr,
        )
        draw.text(
            (40, 48),
            f"Vóxeles totales: {counts['total_voxels']:,} | Patios: Nord ({counts['cour_nord']}m2) / d'Honneur ({counts['cour_honneur']}m2) / Sud ({counts['cour_sud']}m2) | BFS 3D: {sum(1 for t in bfs['targets'].values() if t['reachable'])}/{len(bfs['targets'])}",
            fill=(135, 220, 250),
            font=f_sub,
        )

        img.save(PREVIEW_PATH, format="PNG")
        return PREVIEW_PATH


def inject_live(builder: Phase4BHotelDeVilleBuilder, batch_size: int = 16384, wave_delay: float = 0.25) -> int:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")
    mc_bridge.request_json("/mcp/command", {"command": "time set 2500"})
    mc_bridge.request_json("/mcp/command", {"command": "weather clear"})

    total_sent = 0
    strip_w = 80
    for sx0 in range(P4B_XMIN, P4B_XMAX + 1, strip_w):
        sx1 = min(P4B_XMAX, sx0 + strip_w - 1)
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {sx0} {P4B_ZMIN} {sx1} {P4B_ZMAX}"})
        time.sleep(0.5)

        for wname in (
            "Wave1_Muros_Fachadas_y_Patios",
            "Wave2_Tejados_Lucarnas_Horloge_y_Beffroi",
            "Wave3_Escaliers_Interior_y_Balcon",
        ):
            wmap = builder.waves.get(wname, {})
            items = sorted(
                ((pos, blk) for pos, blk in wmap.items() if sx0 <= pos[0] <= sx1),
                key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]),
            )
            if not items:
                continue
            payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
            for i in range(0, len(payload), batch_size):
                mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=45.0)
            total_sent += len(payload)
            print(f"  [LIVE Franja {sx0}..{sx1}] {wname}: {len(payload):,} bloques", flush=True)
            if wave_delay > 0:
                time.sleep(wave_delay)

    mc_bridge.request_json("/mcp/command", {"command": "forceload add 80 -645 120 -610"})
    time.sleep(0.35)
    # Limpiar antiguo cartel temporal de reserva de Fase 4A
    mc_bridge.request_json("/mcp/set_blocks", {"blocks": [{"x": 91, "y": 64, "z": -628, "block": "minecraft:air"}]})
    mc_bridge.request_json(
        "/mcp/sign",
        {
            "x": 92,
            "y": 64,
            "z": -632,
            "facing": "west",
            "lines": ["HOTEL DE VILLE", "DE PARIS (1882)", "3 Patios & Beffroi", "Escala IGN 1.5:1"],
        },
    )
    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error al guardar el mundo con /mcp/save: {save_res}")
    print(f"=== FASE 4B COMPLETADA EN VIVO: {total_sent:,} bloques + /mcp/save FLUSH OK ===")
    return total_sent


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Fase 4B: Palais de l'Hôtel de Ville de Paris.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida bloques, BFS 3D y genera preview PNG.")
    grp.add_argument("--live", action="store_true", help="Construye Fase 4B en directo en Minecraft 26.3.")
    parser.add_argument("--batch-size", type=int, default=16384, help="Tamaño de lote para /mcp/set_blocks.")
    parser.add_argument("--wave-delay", type=float, default=0.25, help="Pausa entre oleadas en modo --live.")
    args = parser.parse_args()

    builder = Phase4BHotelDeVilleBuilder()
    counts = builder.build_all()
    all_ok, bfs = builder.verify_bfs_3d()
    preview = builder.generate_preview_png(bfs, counts)

    print("=" * 80)
    print(f"FASE 4B OFFLINE VALIDADA | Vóxeles totales: {counts['total_voxels']:,} | Celdas planta: {counts['grid_cells']:,}")
    print(f"Preview generado: {preview}")
    for nm, info in bfs["targets"].items():
        print(f"  BFS {nm:28s}: {'OK' if info['reachable'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    print("=" * 80)

    if not all_ok:
        raise RuntimeError("Fallo de conectividad peatonal BFS 3D en Fase 4B.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques enviados a Minecraft.")
        return

    inject_live(builder, batch_size=args.batch_size, wave_delay=args.wave_delay)


if __name__ == "__main__":
    main()
