#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sistema maestro de coordenadas continuas para `París Monumental (Escala 1.5:1)`.

Origen universal `(X=0, Z=0)`:
  - Point Zéro des Routes de France (`lat=48.8534015, lon=2.3487885`, nodo OSM 191031796).
Rotación global calibrada (`+24.5°`):
  - Alinea el eje Oeste->Este de la nave de Notre-Dame exactamente con `+X`, manteniendo:
      -X = Oeste (Préfecture / Cripta)
      +X = Este (Catedral de Notre-Dame -> Ábside / Square Jean-XXIII)
      -Z = Norte (Hôtel-Dieu)
      +Z = Sur (La Seine / Rive Gauche)
  - Garantiza continuidad métrica (`1.5` bloques = `1.0` metro real) para expandir París
    hacia la Sainte-Chapelle, Conciergerie, Louvre o Barrio Latino en el mismo mundo.
"""

from __future__ import annotations

import math

SCALE = 1.5  # 1.5 bloques = 1 metro real (escala monumental)
ORIGIN_LAT = 48.8534015
ORIGIN_LON = 2.3487885
ROTATION_DEG = 24.5  # Rota eje E-SE (-24.5 deg) -> +X exacto

# Factores métricos locales en la latitud de Notre-Dame (WGS84 -> metros ENU)
METERS_PER_DEG_LAT = 111132.92
METERS_PER_DEG_LON = 111412.84 * math.cos(math.radians(ORIGIN_LAT))

# Cotas verticales estandarizadas del mundo superplano `Paris_Monumental`
Y_PARVIS = 64       # Cota pies del jugador sobre el Parvis (35.5 m NGF)
Y_PARVIS_TOP = 63   # Bloque superior del pavimento del Parvis
Y_CRYPTE_FLOOR = 56 # Suelo subterráneo bajo el Parvis oeste
Y_QUAI_BAS = 54     # Paseo bajo junto al Sena
Y_SEINE_WATER = 52  # Lámina de agua del Sena (-12 bloques respecto al Parvis)
Y_SEINE_BED = 46    # Lecho del río (-18 bloques)


def latlon_to_meters(lat: float, lon: float) -> tuple[float, float]:
    """Convierte (lat, lon) a metros rotados (x_east_m, y_north_m) centrados en Point Zéro."""
    east_m = (lon - ORIGIN_LON) * METERS_PER_DEG_LON
    north_m = (lat - ORIGIN_LAT) * METERS_PER_DEG_LAT
    th = math.radians(ROTATION_DEG)
    c, s = math.cos(th), math.sin(th)
    rx = east_m * c - north_m * s
    ry = east_m * s + north_m * c
    return rx, ry


def latlon_to_mc(lat: float, lon: float) -> tuple[float, float]:
    """Convierte (lat, lon) a coordenadas reales (mc_x, mc_z) de Minecraft a escala 1.5:1."""
    rx, ry = latlon_to_meters(lat, lon)
    return rx * SCALE, -ry * SCALE


def latlon_to_mc_int(lat: float, lon: float) -> tuple[int, int]:
    x, z = latlon_to_mc(lat, lon)
    return int(round(x)), int(round(z))


def mc_to_latlon(mc_x: float, mc_z: float) -> tuple[float, float]:
    """Conversión inversa aproximada (mc_x, mc_z) -> (lat, lon)."""
    rx = mc_x / SCALE
    ry = -mc_z / SCALE
    th = math.radians(-ROTATION_DEG)
    c, s = math.cos(th), math.sin(th)
    east_m = rx * c - ry * s
    north_m = rx * s + ry * c
    lat = ORIGIN_LAT + north_m / METERS_PER_DEG_LAT
    lon = ORIGIN_LON + east_m / METERS_PER_DEG_LON
    return lat, lon
