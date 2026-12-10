#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Placas Parisinas de Calles, Puentes, Muelles y Plazas.

Coloca placas esmaltadas auténticas de París (azul marino `#0E2D6E`, cabecera verde
parisiense `#5CE6A0`, tipografía blanca en negrita con acentos franceses y distrito
`4e ARR.` / `5e ARR.`) mediante entidades `minecraft:text_display` nativas de 26.3:
  - Modo Fachada (`wall`): busca el muro sólido real más cercano en un radio de 6 bloques
    con aire despejado delante y adosa la placa a +0.06 bloques de la piedra caliza,
    sin alterar las fachadas históricas.
  - Modo Poste (`post`): en puentes, plazas y muelles abiertos levanta un elegante poste
    de hierro fundido parisiense (`deepslate_brick_wall` + `iron_bars` + remate
    `dark_prismarine`) con placas legibles a doble cara.

Validación offline (`--dry-run`):
  - Genera `paris_plaques_map.png` con todo el plano de París construido y marcadores de
    puentes, plazas, muelles y calles.
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import mc_bridge  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

MAP_PATH = PARIS_DIR / "paris_plaques_map.png"

# Dominio continuo completo construido (Fases 1–10: Île de la Cité, Axe Historique Louvre–Concorde y Rive Gauche)
WORLD_XMIN, WORLD_XMAX = -3850, 565
WORLD_ZMIN, WORLD_ZMAX = -985, 290

# ARGB firmado 32 bits para #FF0E2D6E (azul esmalte Paris) = 0xFF0E2D6E - 2^32
PARIS_NAVY_BG = -15848082

NON_SOLID_FOR_WALL = {
    "minecraft:air",
    "minecraft:cave_air",
    "minecraft:void_air",
    "minecraft:water",
    "minecraft:lava",
    "minecraft:glass",
    "minecraft:cyan_stained_glass",
    "minecraft:light_blue_stained_glass",
    "minecraft:white_stained_glass",
    "minecraft:gray_stained_glass",
    "minecraft:iron_bars",
    "minecraft:oak_leaves",
    "minecraft:birch_leaves",
    "minecraft:lantern",
    "minecraft:sea_lantern",
    "minecraft:oak_sign",
    "minecraft:oak_wall_sign",
    "minecraft:sandstone_wall",
    "minecraft:deepslate_brick_wall",
}

NON_SOLID_GROUND = {
    "minecraft:air",
    "minecraft:cave_air",
    "minecraft:void_air",
    "minecraft:water",
    "minecraft:lava",
}

DIR_TO_YAW: dict[str, int] = {
    "south": 0,    # +Z
    "west": 90,    # -X
    "north": 180,  # -Z
    "east": 270,   # +X
}

DIR_VEC: dict[str, tuple[int, int]] = {
    "south": (0, 1),
    "west": (-1, 0),
    "north": (0, -1),
    "east": (1, 0),
}

OPPOSITE_DIR: dict[str, str] = {
    "south": "north",
    "north": "south",
    "east": "west",
    "west": "east",
}


@dataclass(frozen=True)
class PlaqueSpec:
    kind: str         # "bridge" | "square" | "quai" | "street"
    title: str        # Línea principal en mayúsculas
    arr: str          # Ej. "4e ARR." o "5e ARR."
    subtitle: str     # Opcional (vacío si no aplica)
    x: int
    z: int
    mode: str         # "post" | "wall_or_post"
    axis: str         # "ns" (placas miran N/S) | "ew" (placas miran E/W)
    y_hint: int = 64  # Altura estimada de pies en ese punto (64 suelo, 67 puentes)
    scale: float = 1.20


PLAQUES: list[PlaqueSpec] = [
    # === 1. PUENTES DEL SENA (4 puentes × 2 cabeceras = 8 postes monumentales a doble cara) ===
    PlaqueSpec("bridge", "PONT D'ARCOLE", "4e ARR.", "Grand Bras de la Seine", 33, -330, "post", "ns", 64, 1.45),
    PlaqueSpec("bridge", "PONT D'ARCOLE", "4e ARR.", "Grand Bras de la Seine", 33, -460, "post", "ns", 64, 1.45),
    PlaqueSpec("bridge", "PONT NOTRE-DAME", "4e ARR.", "Grand Bras de la Seine", -209, -336, "post", "ns", 64, 1.45),
    PlaqueSpec("bridge", "PONT NOTRE-DAME", "4e ARR.", "Grand Bras de la Seine", -209, -472, "post", "ns", 64, 1.45),
    PlaqueSpec("bridge", "PONT AU DOUBLE", "4e / 5e ARR.", "Petit Bras de la Seine", 23, 114, "post", "ns", 64, 1.45),
    PlaqueSpec("bridge", "PONT AU DOUBLE", "4e / 5e ARR.", "Petit Bras de la Seine", 20, 174, "post", "ns", 64, 1.45),
    PlaqueSpec("bridge", "PETIT-PONT", "4e / 5e ARR.", "Cardinal Lustiger", -177, 74, "post", "ns", 64, 1.45),
    PlaqueSpec("bridge", "PETIT-PONT", "4e / 5e ARR.", "Cardinal Lustiger", -176, 134, "post", "ns", 64, 1.45),

    # === 2. PLAZAS Y MONUMENTOS PRINCIPALES ===
    PlaqueSpec("square", "PARVIS NOTRE-DAME", "4e ARR.", "Place Jean-Paul II", -2, -10, "post", "ew", 64, 1.40),
    PlaqueSpec("square", "CATHÉDRALE NOTRE-DAME", "4e ARR.", "Façade Occidentale", 33, 8, "post", "ew", 64, 1.40),
    PlaqueSpec("square", "HÔTEL-DIEU DE PARIS", "4e ARR.", "Entrée Parvis", -45, -56, "wall_or_post", "ns", 64, 1.30),
    PlaqueSpec("square", "PLACE DE L'HÔTEL DE VILLE", "4e ARR.", "Esplanade Centrale", 40, -628, "post", "ew", 64, 1.45),
    PlaqueSpec("square", "HÔTEL DE VILLE DE PARIS", "4e ARR.", "Façade Occidentale • 1882", 90, -632, "post", "ew", 64, 1.40),
    PlaqueSpec("square", "PLACE DU PETIT PONT", "5e ARR.", "Rive Gauche", -174, 152, "post", "ns", 64, 1.30),
    PlaqueSpec("square", "PLACE LOUIS LÉPINE", "4e ARR.", "Marché aux Fleurs", -214, -165, "post", "ew", 64, 1.30),

    # === 3. MUELLES DEL SENA (QUAIS) ===
    PlaqueSpec("quai", "QUAI AUX FLEURS", "4e ARR.", "", 44, -322, "post", "ns", 64, 1.20),
    PlaqueSpec("quai", "QUAI AUX FLEURS", "4e ARR.", "", 150, -280, "post", "ns", 64, 1.20),
    PlaqueSpec("quai", "QUAI DE LA CORSE", "4e ARR.", "Pasquale Paoli", -100, -326, "post", "ns", 64, 1.20),
    PlaqueSpec("quai", "QUAI DU MARCHÉ NEUF", "4e ARR.", "Maurice Grimaud", -195, 48, "wall_or_post", "ns", 64, 1.20),
    PlaqueSpec("quai", "QUAI DE GESVRES", "4e ARR.", "", -105, -482, "post", "ns", 64, 1.20),
    PlaqueSpec("quai", "QUAI DE L'HÔTEL DE VILLE", "4e ARR.", "", 130, -482, "post", "ns", 64, 1.20),
    PlaqueSpec("quai", "QUAI DE L'HÔTEL DE VILLE", "4e ARR.", "", 220, -468, "post", "ns", 64, 1.20),
    PlaqueSpec("quai", "QUAI DE MONTEBELLO", "5e ARR.", "", -70, 166, "post", "ns", 64, 1.20),
    PlaqueSpec("quai", "QUAI DE MONTEBELLO", "5e ARR.", "", 85, 178, "post", "ns", 64, 1.20),
    PlaqueSpec("quai", "QUAI SAINT-MICHEL", "5e ARR.", "", -195, 138, "wall_or_post", "ns", 64, 1.20),

    # === 4. CALLES DE ÎLE DE LA CITÉ (4e ARR.) ===
    PlaqueSpec("street", "RUE D'ARCOLE", "4e ARR.", "", 26, -60, "wall_or_post", "ew", 64, 1.20),
    PlaqueSpec("street", "RUE D'ARCOLE", "4e ARR.", "", 28, -180, "wall_or_post", "ew", 64, 1.20),
    PlaqueSpec("street", "RUE D'ARCOLE", "4e ARR.", "", 30, -305, "wall_or_post", "ew", 64, 1.20),
    PlaqueSpec("street", "RUE DU CLOÎTRE NOTRE-DAME", "4e ARR.", "", 44, -52, "wall_or_post", "ns", 64, 1.20),
    PlaqueSpec("street", "RUE DU CLOÎTRE NOTRE-DAME", "4e ARR.", "", 135, -48, "wall_or_post", "ns", 64, 1.20),
    PlaqueSpec("street", "RUE CHANOINESSE", "4e ARR.", "", 56, -140, "wall_or_post", "ns", 64, 1.15),
    PlaqueSpec("street", "RUE CHANOINESSE", "4e ARR.", "", 185, -125, "wall_or_post", "ns", 64, 1.15),
    PlaqueSpec("street", "RUE DE LA CITÉ", "4e ARR.", "", -186, 30, "wall_or_post", "ew", 64, 1.20),
    PlaqueSpec("street", "RUE DE LA CITÉ", "4e ARR.", "", -192, -120, "wall_or_post", "ew", 64, 1.20),
    PlaqueSpec("street", "RUE DE LA CITÉ", "4e ARR.", "", -202, -285, "wall_or_post", "ew", 64, 1.20),
    PlaqueSpec("street", "RUE DE LUTÈCE", "4e ARR.", "", -198, -150, "wall_or_post", "ns", 64, 1.15),
    PlaqueSpec("street", "RUE DE LA COLOMBE", "4e ARR.", "", 79, -252, "wall_or_post", "ew", 64, 1.15),
    PlaqueSpec("street", "RUE DES URSINS", "4e ARR.", "", 160, -225, "wall_or_post", "ns", 64, 1.15),
    PlaqueSpec("street", "RUE MASSILLON", "4e ARR.", "", 195, -90, "wall_or_post", "ew", 64, 1.15),
    PlaqueSpec("street", "RUE DES CHANTRES", "4e ARR.", "", 245, -168, "wall_or_post", "ew", 64, 1.15),

    # === 5. CALLES DE LA RIVE DROITE (4e ARR.) ===
    PlaqueSpec("street", "AVENUE VICTORIA", "4e ARR.", "", -30, -618, "wall_or_post", "ns", 64, 1.25),
    PlaqueSpec("street", "AVENUE VICTORIA", "4e ARR.", "", -150, -618, "wall_or_post", "ns", 64, 1.25),
    PlaqueSpec("street", "RUE DE RIVOLI", "4e ARR.", "", 30, -740, "wall_or_post", "ns", 64, 1.25),
    PlaqueSpec("street", "RUE DE RIVOLI", "4e ARR.", "", -95, -742, "wall_or_post", "ns", 64, 1.25),
    PlaqueSpec("street", "RUE DE RIVOLI", "4e ARR.", "", 156, -742, "wall_or_post", "ns", 64, 1.25),
    PlaqueSpec("street", "RUE DE LOBAU", "4e ARR.", "", 252, -630, "wall_or_post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE DE LOBAU", "4e ARR.", "", 252, -515, "wall_or_post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE SAINT-MARTIN", "4e ARR.", "", -224, -625, "wall_or_post", "ew", 64, 1.15),
    PlaqueSpec("street", "RUE DE LA TACHERIE", "4e ARR.", "", -154, -600, "wall_or_post", "ew", 64, 1.15),
    PlaqueSpec("street", "RUE DE LA COUTELLERIE", "4e ARR.", "", -105, -688, "wall_or_post", "ew", 64, 1.15),
    PlaqueSpec("street", "RUE DU RENARD", "4e ARR.", "", -22, -744, "wall_or_post", "ew", 64, 1.15),

    # === 6. CALLES DE LA RIVE GAUCHE (5e ARR.) ===
    PlaqueSpec("street", "RUE DE LA HUCHETTE", "5e ARR.", "", -182, 196, "wall_or_post", "ns", 64, 1.20),
    PlaqueSpec("street", "RUE DU PETIT PONT", "5e ARR.", "", -168, 168, "wall_or_post", "ew", 64, 1.20),
    PlaqueSpec("street", "RUE DE LA BÛCHERIE", "5e ARR.", "", -135, 185, "wall_or_post", "ns", 64, 1.15),
    PlaqueSpec("street", "RUE SAINT-JULIEN LE PAUVRE", "5e ARR.", "", -70, 182, "wall_or_post", "ew", 64, 1.15),
    PlaqueSpec("street", "RUE LAGRANGE", "5e ARR.", "", 18, 192, "wall_or_post", "ew", 64, 1.15),
    PlaqueSpec("street", "RUE DE L'HÔTEL COLBERT", "5e ARR.", "", 143, 200, "wall_or_post", "ew", 64, 1.15),

    # === 7. EXTENSIÓN FASE 5: RUE DE RIVOLI OESTE, TOUR SAINT-JACQUES Y CHÂTELET (4e ARR.) ===
    PlaqueSpec("bridge", "PONT AU CHANGE", "4e ARR.", "Grand Bras de la Seine", -429, -476, "post", "ns", 64, 1.45),
    PlaqueSpec("bridge", "PONT AU CHANGE", "4e / 1er ARR.", "Île de la Cité", -425, -322, "post", "ns", 64, 1.45),
    PlaqueSpec("square", "TOUR SAINT-JACQUES", "4e ARR.", "Square • Tour 54 m (1523)", -304, -686, "post", "ns", 64, 1.40),
    PlaqueSpec("square", "SQUARE TOUR SAINT-JACQUES", "4e ARR.", "Accès Parc", -252, -672, "post", "ew", 64, 1.30),
    PlaqueSpec("square", "PLACE DU CHÂTELET", "4e / 1er ARR.", "Fontaine du Palmier", -434, -568, "post", "ns", 64, 1.45),
    PlaqueSpec("square", "THÉÂTRE DU CHÂTELET", "1er ARR.", "Façade Gabriel Davioud", -486, -553, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "THÉÂTRE DE LA VILLE", "4e ARR.", "Espace Sarah-Bernhardt", -380, -553, "post", "ew", 64, 1.35),
    PlaqueSpec("quai", "QUAI DE LA MÉGISSERIE", "1er ARR.", "Rive Droite", -550, -474, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DE GESVRES", "4e ARR.", "Rive Droite", -320, -480, "post", "ns", 64, 1.25),
    PlaqueSpec("street", "RUE DE RIVOLI", "4e / 1er ARR.", "Galeries Porticadas", -310, -752, "wall_or_post", "ns", 64, 1.25),
    PlaqueSpec("street", "RUE DE RIVOLI", "1er ARR.", "Vers le Louvre ->", -540, -760, "wall_or_post", "ns", 64, 1.30),
    PlaqueSpec("street", "AVENUE VICTORIA", "4e / 1er ARR.", "", -310, -614, "post", "ns", 64, 1.25),
    PlaqueSpec("street", "AVENUE VICTORIA", "1er ARR.", "", -540, -610, "post", "ns", 64, 1.25),
    PlaqueSpec("street", "BOULEVARD DE SÉBASTOPOL", "4e / 1er ARR.", "", -412, -790, "post", "ew", 64, 1.30),
    PlaqueSpec("street", "BOULEVARD DE SÉBASTOPOL", "4e / 1er ARR.", "", -418, -660, "post", "ew", 64, 1.30),

    # === 8. EXTENSIÓN FASE 6: ÎLE DE LA CITÉ OESTE (CONCIERGERIE, SAINTE-CHAPELLE, PALAIS & PONT ST-MICHEL) ===
    PlaqueSpec("bridge", "PONT SAINT-MICHEL", "1er / 4e ARR.", "Petit Bras de la Seine", -458, 52, "post", "ns", 64, 1.45),
    PlaqueSpec("bridge", "PONT SAINT-MICHEL", "5e / 6e ARR.", "Place Saint-Michel", -468, 140, "post", "ns", 64, 1.45),
    PlaqueSpec("square", "TOUR DE L'HORLOGE", "1er ARR.", "Horloge Royale • 1370", -445, -306, "post", "ew", 64, 1.40),
    PlaqueSpec("square", "LA CONCIERGERIE", "1er ARR.", "Salle des Gens d'Armes", -508, -311, "post", "ns", 64, 1.40),
    PlaqueSpec("square", "TOURS CÉSAR & D'ARGENT", "1er ARR.", "Conciergerie • Quai Horloge", -547, -320, "post", "ns", 64, 1.35),
    PlaqueSpec("square", "TOUR BONBEC", "1er ARR.", "Conciergerie • 1250", -615, -318, "post", "ns", 64, 1.35),
    PlaqueSpec("square", "TRIBUNAL DE COMMERCE", "4e ARR.", "Coupole Renaissance", -404, -255, "post", "ew", 64, 1.40),
    PlaqueSpec("square", "COUR DE MAI", "1er ARR.", "Grille Dorée • Palais Justice", -440, -172, "post", "ew", 64, 1.40),
    PlaqueSpec("square", "PALAIS DE JUSTICE", "1er ARR.", "Peristyle Monumental", -482, -172, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "LA SAINTE-CHAPELLE", "1er ARR.", "Vitraux & Flèche 75 m (1248)", -548, -130, "post", "ew", 64, 1.45),
    PlaqueSpec("quai", "QUAI DE L'HORLOGE", "1er ARR.", "Île de la Cité", -485, -322, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DE L'HORLOGE", "1er ARR.", "Île de la Cité", -585, -322, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DES ORFÈVRES", "1er ARR.", "Petit Bras • Tour Pointue", -520, 38, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DES ORFÈVRES", "1er ARR.", "36 Quai des Orfèvres", -630, 0, "post", "ns", 64, 1.25),
    PlaqueSpec("street", "BOULEVARD DU PALAIS", "1er / 4e ARR.", "", -432, -245, "post", "ew", 64, 1.30),
    PlaqueSpec("street", "BOULEVARD DU PALAIS", "1er / 4e ARR.", "", -448, -60, "post", "ew", 64, 1.30),

    # --- Fase 7A: Marché aux Fleurs Reine Elizabeth II (índice 88+) ---
    PlaqueSpec("square", "MARCHÉ AUX FLEURS", "4e ARR.", "Reine Elizabeth II", -264, -195, "post", "ns", 64, 1.30),
    PlaqueSpec("square", "PLACE LOUIS-LÉPINE", "4e ARR.", "Fontaine Wallace", -258, -204, "post", "ew", 64, 1.20),
    PlaqueSpec("street", "ALLÉE CÉLESTIN HENNION", "4e ARR.", "Marché aux Oiseaux", -274, -242, "post", "ew", 64, 1.20),
    PlaqueSpec("street", "ALLÉE CÉLESTIN HENNION", "4e ARR.", "", -274, -182, "post", "ew", 64, 1.20),

    # --- Fase 7B: Punta Oeste (Le Pont Neuf, Henri IV, Place Dauphine, Vert-Galant) ---
    PlaqueSpec("bridge", "PONT NEUF", "1er / 6e ARR.", "Grand Bras (1607)", -992, -390, "post", "ew", 65, 1.35),
    PlaqueSpec("bridge", "PONT NEUF", "1er ARR.", "Terre-Plein Henri IV", -1003, -210, "post", "ew", 64, 1.35),
    PlaqueSpec("bridge", "PONT NEUF", "1er / 6e ARR.", "Petit Bras", -1012, -108, "post", "ew", 65, 1.35),
    PlaqueSpec("square", "STATUE D'HENRI IV", "1er ARR.", "Pont Neuf · 1614", -1032, -210, "post", "ns", 64, 1.35),
    PlaqueSpec("square", "SQUARE DU VERT-GALANT", "1er ARR.", "Escalier du Terre-Plein", -1069, -225, "post", "ns", 64, 1.30),
    PlaqueSpec("square", "SQUARE DU VERT-GALANT", "1er ARR.", "Pointe de la Cité", -1185, -221, "post", "ns", 56, 1.35),
    PlaqueSpec("square", "PLACE DAUPHINE", "1er ARR.", "Entrée Terre-Plein", -910, -201, "post", "ns", 64, 1.30),
    PlaqueSpec("square", "PLACE DAUPHINE", "1er ARR.", "Maisons Henri IV", -850, -188, "post", "ns", 64, 1.30),
    PlaqueSpec("street", "RUE DE HARLAY", "1er ARR.", "", -782, -200, "post", "ew", 64, 1.25),
    PlaqueSpec("quai", "QUAI DU LOUVRE", "1er ARR.", "Rive Droite", -1060, -460, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DE LA MÉGISSERIE", "1er ARR.", "Pont Neuf", -920, -465, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DE CONTI", "6e ARR.", "Rive Gauche", -1085, -49, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DES GRANDS AUGUSTINS", "6e ARR.", "Rive Gauche", -950, -12, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DE L'HORLOGE", "1er ARR.", "Île de la Cité", -940, -280, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DE L'HORLOGE", "1er ARR.", "Tour du Palais", -780, -305, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DES ORFÈVRES", "1er ARR.", "Île de la Cité", -945, -135, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DES ORFÈVRES", "1er ARR.", "Palais de Justice", -780, -58, "post", "ns", 64, 1.25),

    # --- Fase 7C: Punta Este (Jean-XXIII, Mémorial, Pont Archevêché, Pont Saint-Louis, Île Saint-Louis) ---
    PlaqueSpec("square", "SQUARE JEAN-XXIII", "4e ARR.", "Chevet Notre-Dame", 258, 10, "post", "ns", 64, 1.35),
    PlaqueSpec("square", "SQUARE JEAN-XXIII", "4e ARR.", "Jardin Est", 352, 42, "post", "ns", 64, 1.25),
    PlaqueSpec("square", "FONTAINE DE LA VIERGE", "4e ARR.", "Néogothique · 1845", 276, 10, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DE L'ARCHEVÊCHÉ", "4e ARR.", "Pointe Est Cité", 400, -10, "post", "ew", 64, 1.25),
    PlaqueSpec("quai", "QUAI DE L'ARCHEVÊCHÉ", "4e ARR.", "", 403, 96, "post", "ew", 64, 1.25),
    PlaqueSpec("square", "SQUARE DE L'ÎLE-DE-FRANCE", "4e ARR.", "", 435, 35, "post", "ns", 64, 1.30),
    PlaqueSpec("square", "MÉMORIAL DE LA DÉPORTATION", "4e ARR.", "Accès Escalier", 465, 82, "post", "ns", 64, 1.30),
    PlaqueSpec("square", "MÉMORIAL DE LA DÉPORTATION", "4e ARR.", "Crypte & Proue", 496, 86, "post", "ns", 57, 1.35),
    PlaqueSpec("bridge", "PONT DE L'ARCHEVÊCHÉ", "4e / 5e ARR.", "Entrée Cité", 405, 118, "post", "ew", 64, 1.30),
    PlaqueSpec("bridge", "PONT DE L'ARCHEVÊCHÉ", "5e / 4e ARR.", "Entrée Tournelle", 407, 204, "post", "ew", 64, 1.30),
    PlaqueSpec("bridge", "PONT SAINT-LOUIS", "4e ARR.", "Vers Île de la Cité", 410, -55, "post", "ew", 64, 1.30),
    PlaqueSpec("bridge", "PONT SAINT-LOUIS", "4e ARR.", "Vers Île Saint-Louis", 474, -115, "post", "ew", 64, 1.30),
    PlaqueSpec("quai", "QUAI AUX FLEURS", "4e ARR.", "Île de la Cité", 335, -142, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DE LA TOURNELLE", "5e ARR.", "Rive Gauche", 345, 205, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DE LA TOURNELLE", "5e ARR.", "Face Mémorial", 465, 217, "post", "ns", 64, 1.25),
    PlaqueSpec("square", "ÎLE SAINT-LOUIS", "4e ARR.", "Pointe Ouest", 495, -110, "post", "ns", 64, 1.35),

    # --- Fase 8A/8B: Orilla Derecha Pont Neuf–Châtelet, Samaritaine, Rivoli y Place du Louvre (índice 125+) ---
    PlaqueSpec("quai", "QUAI DE LA MÉGISSERIE", "1er ARR.", "Rive Droite", -820, -476, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DE LA MÉGISSERIE", "1er ARR.", "Vers Châtelet", -680, -476, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DU LOUVRE", "1er ARR.", "Face Samaritaine", -1042, -482, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DU LOUVRE", "1er ARR.", "Place du Louvre", -1265, -445, "post", "ns", 64, 1.25),
    PlaqueSpec("street", "RUE DE RIVOLI", "1er ARR.", "Bourdonnais", -828, -764, "post", "ns", 64, 1.30),
    PlaqueSpec("street", "RUE DE RIVOLI", "1er ARR.", "Pont-Neuf", -932, -766, "post", "ns", 64, 1.30),
    PlaqueSpec("street", "RUE DE RIVOLI", "1er ARR.", "Arbre-Sec", -1130, -768, "post", "ns", 64, 1.30),
    PlaqueSpec("street", "RUE DE RIVOLI", "1er ARR.", "Rue du Louvre", -1322, -782, "post", "ns", 64, 1.30),
    PlaqueSpec("street", "RUE DES BOURDONNAIS", "1er ARR.", "Rive Droite", -876, -520, "post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE DES BOURDONNAIS", "1er ARR.", "Courbe Historique", -846, -688, "post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE DES BOURDONNAIS", "1er ARR.", "Vers Rivoli", -832, -742, "post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE DU PONT-NEUF", "1er ARR.", "La Samaritaine", -956, -585, "post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE DU PONT-NEUF", "1er ARR.", "", -938, -686, "post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE DE LA MONNAIE", "1er ARR.", "La Samaritaine", -988, -575, "post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE DE LA MONNAIE", "1er ARR.", "", -994, -700, "post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE DE L'ARBRE SEC", "1er ARR.", "Place de l'École", -1104, -604, "post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE DE L'ARBRE SEC", "1er ARR.", "Rivoli", -1134, -785, "post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE ST-GERMAIN-L'AUXERROIS", "1er ARR.", "", -760, -560, "post", "ns", 64, 1.20),
    PlaqueSpec("street", "RUE BERTIN-POIRÉE", "1er ARR.", "", -770, -610, "post", "ew", 64, 1.20),
    PlaqueSpec("street", "RUE JEAN-LANTIER", "1er ARR.", "", -700, -669, "post", "ns", 64, 1.20),
    PlaqueSpec("street", "RUE DES LAVANDIÈRES", "1er ARR.", "Ste-Opportune", -646, -650, "post", "ew", 64, 1.20),
    PlaqueSpec("street", "RUE PERRAULT", "1er ARR.", "Mairie du 1er", -1196, -735, "post", "ns", 64, 1.20),
    PlaqueSpec("street", "RUE DE L'AMIRAL-COLIGNY", "1er ARR.", "Face Louvre", -1290, -525, "post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE DE L'AMIRAL-COLIGNY", "1er ARR.", "Place du Louvre", -1302, -645, "post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE DU LOUVRE", "1er ARR.", "Croisement Rivoli", -1325, -830, "post", "ew", 64, 1.25),
    PlaqueSpec("street", "RUE DU LOUVRE", "1er ARR.", "Nord", -1331, -885, "post", "ew", 64, 1.25),
    PlaqueSpec("square", "LA SAMARITAINE", "1er ARR.", "Magasin 1 · Proue 1905", -975, -592, "post", "ns", 64, 1.35),
    PlaqueSpec("square", "LA SAMARITAINE", "1er ARR.", "Magasin 2 · Henri Sauvage", -1040, -504, "post", "ns", 64, 1.35),
    PlaqueSpec("square", "PLACE DU LOUVRE", "1er ARR.", "Esplanade Sud", -1260, -585, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "PLACE DU LOUVRE", "1er ARR.", "Esplanade Nord", -1260, -667, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "ÉGLISE ST-GERMAIN", "1er ARR.", "l'Auxerrois · Porche", -1230, -573, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "LE BEFFROI DU 1er ARR.", "1er ARR.", "Tour Campanile (1860)", -1238, -617, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "MAIRIE DU 1er ARR.", "1er ARR.", "Place du Louvre", -1232, -667, "post", "ew", 64, 1.35),

    # --- Fase 9A: Palais du Louvre, Pyramide, Carrousel y Rivoli (índice 158+) ---
    PlaqueSpec("square", "COLONNADE DU LOUVRE", "1er ARR.", "Claude Perrault · 1670", -1366, -589, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "COUR CARRÉE DU LOUVRE", "1er ARR.", "Fontaine Centrale", -1486, -589, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "PAVILLON DE L'HORLOGE", "1er ARR.", "Cour Napoléon", -1654, -589, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "PYRAMIDE DU LOUVRE", "1er ARR.", "I. M. Pei · 1989", -1786, -564, "post", "ew", 64, 1.40),
    PlaqueSpec("square", "PYRAMIDE DU LOUVRE", "1er ARR.", "Hall Souterrain", -1820, -564, "post", "ns", 64, 1.30),
    PlaqueSpec("square", "ARC DU CARROUSEL", "1er ARR.", "Arc de Triomphe · 1808", -2152, -539, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "JARDIN DU CARROUSEL", "1er ARR.", "Axe Historique", -2280, -539, "post", "ew", 64, 1.30),
    PlaqueSpec("quai", "QUAI FRANÇOIS MITTERRAND", "1er ARR.", "Pont des Arts", -1490, -352, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI FRANÇOIS MITTERRAND", "1er ARR.", "Pont du Carrousel", -1968, -296, "post", "ns", 64, 1.25),
    PlaqueSpec("bridge", "PONT DES ARTS", "1er / 6e ARR.", "Passerelle Piétonne", -1478, -320, "post", "ns", 64, 1.30),
    PlaqueSpec("bridge", "PONT DU CARROUSEL", "1er / 7e ARR.", "Entrée Louvre", -1989, -268, "post", "ew", 64, 1.30),
    PlaqueSpec("street", "RUE DE RIVOLI", "1er ARR.", "Passage Richelieu", -1820, -805, "post", "ns", 64, 1.30),
    PlaqueSpec("street", "RUE DE RIVOLI", "1er ARR.", "Place du Carrousel", -2160, -812, "post", "ns", 64, 1.30),
    PlaqueSpec("street", "RUE DE RICHELIEU", "1er ARR.", "Palais-Royal", -2016, -860, "post", "ew", 64, 1.25),

    # --- Fase 9B: Jardin des Tuileries y Rue de Rivoli ---
    PlaqueSpec("square", "JARDIN DES TUILERIES", "1er ARR.", "Entrée Est", -2412, -552, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "GRAND BASSIN ROND", "1er ARR.", "Tuileries", -2572, -548, "post", "ew", 64, 1.30),
    PlaqueSpec("square", "GRANDE ALLÉE", "1er ARR.", "Sous Couvert", -2830, -555, "post", "ns", 64, 1.30),
    PlaqueSpec("square", "TERRASSE DES FEUILLANTS", "1er ARR.", "Promenade Haute", -2944, -750, "post", "ns", 67, 1.25),
    PlaqueSpec("square", "GRAND BASSIN OCTOGONAL", "1er ARR.", "Tuileries Ouest", -3184, -563, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "MUSÉE DE L'ORANGERIE", "1er ARR.", "Nymphéas de Monet", -3245, -380, "post", "ew", 67, 1.35),
    PlaqueSpec("square", "GALERIE DU JEU DE PAUME", "1er ARR.", "Terrasse Nord", -3260, -756, "post", "ew", 67, 1.35),
    PlaqueSpec("square", "PLACE DES PYRAMIDES", "1er ARR.", "Statue Jeanne d'Arc", -2386, -822, "post", "ns", 64, 1.30),
    PlaqueSpec("street", "RUE DE RIVOLI", "1er ARR.", "Rue de Castiglione", -2955, -822, "post", "ns", 64, 1.30),
    PlaqueSpec("street", "RUE DE CASTIGLIONE", "1er ARR.", "Vers Place Vendôme", -2955, -885, "post", "ew", 64, 1.25),
    PlaqueSpec("quai", "QUAI DES TUILERIES", "1er ARR.", "Pont Royal", -2420, -276, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI DES TUILERIES", "1er ARR.", "Passerelle Senghor", -3005, -296, "post", "ns", 64, 1.25),
    PlaqueSpec("bridge", "PONT ROYAL", "1er / 7e ARR.", "Entrée Rive Droite", -2355, -242, "post", "ew", 64, 1.30),
    PlaqueSpec("bridge", "PASSERELLE SENGHOR", "1er / 7e ARR.", "Piétonne", -2991, -242, "post", "ew", 65, 1.25),

    # --- Fase 9C: Place de la Concorde ---
    PlaqueSpec("square", "PLACE DE LA CONCORDE", "8e ARR.", "Entrée Est Tuileries", -3435, -570, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "OBÉLISQUE DE LOUXOR", "8e ARR.", "Louxor · XIIIe s. av. J.-C.", -3592, -570, "post", "ew", 64, 1.40),
    PlaqueSpec("square", "FONTAINE DES FLEUVES", "8e ARR.", "Hittorff · 1840 (Nord)", -3584, -666, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "FONTAINE DES MERS", "8e ARR.", "Hittorff · 1840 (Sud)", -3588, -475, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "HÔTEL DE LA MARINE", "8e ARR.", "Palais Gabriel · 1774", -3510, -826, "post", "ns", 64, 1.35),
    PlaqueSpec("square", "HÔTEL DE CRILLON", "8e ARR.", "Place de la Concorde", -3685, -830, "post", "ns", 64, 1.35),
    PlaqueSpec("street", "RUE ROYALE", "8e ARR.", "Vers La Madeleine", -3593, -910, "post", "ew", 64, 1.30),
    PlaqueSpec("street", "AV. DES CHAMPS-ÉLYSÉES", "8e ARR.", "Chevaux de Marly", -3775, -575, "post", "ew", 64, 1.35),
    PlaqueSpec("quai", "COURS LA REINE", "8e ARR.", "Place de la Concorde", -3720, -312, "post", "ns", 64, 1.25),
    PlaqueSpec("bridge", "PONT DE LA CONCORDE", "8e / 7e ARR.", "Vers Palais Bourbon", -3608, -252, "post", "ew", 64, 1.35),

    # --- Fase 10A: Pont de la Concorde Sur, Palais Bourbon, Hôtel de Lassay & Quai d'Orsay ---
    PlaqueSpec("bridge", "PONT DE LA CONCORDE", "7e ARR.", "Entrée Rive Gauche", -3622, -55, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "PALAIS BOURBON", "7e ARR.", "Escalinata Norte · 12 Colonnes", -3616, 10, "post", "ew", 64, 1.40),
    PlaqueSpec("square", "ASSEMBLÉE NATIONALE", "7e ARR.", "Hémicycle · Salle des Séances", -3616, 48, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "PL. DU PALAIS BOURBON", "7e ARR.", "Cour d'Honneur Sud", -3555, 265, "post", "ew", 64, 1.30),
    PlaqueSpec("square", "HÔTEL DE LASSAY", "7e ARR.", "Présidence Assemblée", -3725, 58, "post", "ew", 64, 1.30),
    PlaqueSpec("quai", "QUAI D'ORSAY", "7e ARR.", "Vers Pont Concorde", -3760, -45, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI D'ORSAY", "7e ARR.", "Berges de la Seine", -3825, 0, "post", "ns", 64, 1.25),
    PlaqueSpec("street", "BD SAINT-GERMAIN", "7e ARR.", "Assemblée Nationale", -3440, 20, "post", "ns", 64, 1.30),
    PlaqueSpec("street", "RUE DE L'UNIVERSITÉ", "7e ARR.", "Faubourg Saint-Germain", -3420, 212, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI ANATOLE FRANCE", "7e ARR.", "Port de Solférino", -3300, -48, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI ANATOLE FRANCE", "7e ARR.", "Vers Passerelle Senghor", -3100, -48, "post", "ns", 64, 1.25),

    # --- Fase 10B: Passerelle Senghor, Légion d'Honneur, Musée d'Orsay & Pont Royal ---
    PlaqueSpec("bridge", "PASSERELLE SENGHOR", "7e ARR.", "Entrée Rive Gauche", -2992, -54, "post", "ew", 64, 1.30),
    PlaqueSpec("bridge", "PASSERELLE SENGHOR", "1er / 7e ARR.", "Arcs Acier & Bois", -2992, -150, "post", "ew", 67, 1.25),
    PlaqueSpec("square", "PALAIS LÉGION D'HONNEUR", "7e ARR.", "Hôtel de Salm · 1787", -2930, -38, "post", "ew", 64, 1.35),
    PlaqueSpec("street", "RUE DE SOLFÉRINO", "7e ARR.", "Légion d'Honneur", -2996, 15, "post", "ns", 64, 1.25),
    PlaqueSpec("street", "RUE LÉGION D'HONNEUR", "7e ARR.", "Parvis d'Orsay", -2870, 10, "post", "ns", 64, 1.25),
    PlaqueSpec("square", "PARVIS MUSÉE D'ORSAY", "7e ARR.", "Les Six Continents", -2682, -50, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "MUSÉE D'ORSAY", "7e ARR.", "Grande Nef · Gare 1900", -2682, -28, "post", "ew", 64, 1.40),
    PlaqueSpec("quai", "QUAI GISCARD D'ESTAING", "7e ARR.", "Façade Musée d'Orsay", -2555, -48, "post", "ns", 64, 1.25),
    PlaqueSpec("bridge", "PONT ROYAL", "7e ARR.", "Entrée Rive Gauche", -2346, -55, "post", "ew", 64, 1.30),
    PlaqueSpec("street", "RUE DE LILLE", "7e ARR.", "Musée d'Orsay Sud", -2680, 95, "post", "ns", 64, 1.25),
    PlaqueSpec("street", "RUE DU BAC", "7e ARR.", "Quai Voltaire", -2420, 45, "post", "ns", 64, 1.25),

    # --- Fase 10C: Quai Voltaire, Pont Carrousel, Beaux-Arts, Pont des Arts, Institut de France ---
    PlaqueSpec("quai", "QUAI VOLTAIRE", "7e ARR.", "Bouquinistes", -2180, -44, "post", "ns", 64, 1.25),
    PlaqueSpec("quai", "QUAI VOLTAIRE", "7e ARR.", "Pont du Carrousel", -2030, -40, "post", "ns", 64, 1.25),
    PlaqueSpec("bridge", "PONT DU CARROUSEL", "7e ARR.", "Entrée Rive Gauche", -1990, -56, "post", "ew", 64, 1.30),
    PlaqueSpec("quai", "QUAI MALAQUAIS", "6e ARR.", "Beaux-Arts de Paris", -1740, -64, "post", "ns", 64, 1.25),
    PlaqueSpec("square", "ÉCOLE DES BEAUX-ARTS", "6e ARR.", "Cour d'Honneur · Gaillon", -1738, -32, "post", "ew", 64, 1.35),
    PlaqueSpec("street", "RUE BONAPARTE", "6e ARR.", "Saint-Germain-des-Prés", -1625, 40, "post", "ew", 64, 1.25),
    PlaqueSpec("bridge", "PONT DES ARTS", "1er / 6e ARR.", "7 Arcs Fer & Bois", -1464, -175, "post", "ew", 65, 1.30),
    PlaqueSpec("bridge", "PONT DES ARTS", "6e ARR.", "Place de l'Institut", -1456, -110, "post", "ew", 64, 1.30),
    PlaqueSpec("square", "PLACE DE L'INSTITUT", "6e ARR.", "Quatre-Nations", -1450, -82, "post", "ew", 64, 1.35),
    PlaqueSpec("square", "INSTITUT DE FRANCE", "6e ARR.", "La Coupole · Académie", -1450, -64, "post", "ew", 64, 1.40),
    PlaqueSpec("street", "RUE DE SEINE", "6e ARR.", "Institut de France", -1510, -25, "post", "ew", 64, 1.25),
    PlaqueSpec("quai", "QUAI DE CONTI", "6e ARR.", "Vers Pont Neuf (7B)", -1320, -108, "post", "ns", 64, 1.25),
]


def _snbt_str(text: str) -> str:
    """Escapa texto UTF-8 en comillas dobles SNBT sin alterar apóstrofos."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def build_text_display_nbt(spec: PlaqueSpec, yaw_deg: int) -> str:
    """Genera el SNBT nativo MC 26.3 de una placa parisina con cabecera verde y azul marino."""
    parts = [
        f'{{text:{_snbt_str(spec.arr + chr(10))},color:"#6EEB9C",bold:1b}}',
        f'{{text:{_snbt_str(spec.title)},color:"white",bold:1b}}',
    ]
    if spec.subtitle:
        parts.append(f'{{text:{_snbt_str(chr(10) + spec.subtitle)},color:"#D8E8FF",bold:0b}}')

    s = f"{spec.scale:.2f}f"
    extra_snbt = ",".join(parts)
    return (
        f'{{Tags:["paris_plaque"],billboard:"fixed",alignment:"center",'
        f'background:{PARIS_NAVY_BG},brightness:{{block:15,sky:15}},'
        f'line_width:280,shadow:0b,see_through:0b,'
        f'Rotation:[{yaw_deg}f,0f],'
        f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[{s},{s},{s}]}},'
        f'text:{{text:"",extra:[{extra_snbt}]}}}}'
    )


def _read_box(x1: int, y1: int, z1: int, x2: int, y2: int, z2: int) -> dict[tuple[int, int, int], str]:
    res = mc_bridge.request_json("/mcp/read_blocks", {"x1": x1, "y1": y1, "z1": z1, "x2": x2, "y2": y2, "z2": z2})
    pal = res.get("palette", [])
    grid: dict[tuple[int, int, int], str] = {}
    for dx, dy, dz, idx in res.get("blocks", []):
        name = pal[idx].split("[", 1)[0]
        grid[(x1 + dx, y1 + dy, z1 + dz)] = name
    return grid


def _find_wall_mount(
    grid: dict[tuple[int, int, int], str],
    cx: int,
    cz: int,
    y_ground: int,
) -> tuple[int, int, int, str] | None:
    """Busca un muro sólido real cercano (<= 5 bl) con aire despejado delante para adosar placa."""
    candidates: list[tuple[float, int, int, int, str]] = []
    wy = y_ground + 3
    for r in range(1, 6):
        for dx in range(-r, r + 1):
            for dz in range(-r, r + 1):
                wx, wz = cx + dx, cz + dz
                blk = grid.get((wx, wy, wz), "minecraft:air")
                blk_lo = grid.get((wx, wy - 1, wz), "minecraft:air")
                if blk in NON_SOLID_FOR_WALL or blk_lo in NON_SOLID_FOR_WALL:
                    continue
                for dname, (vx, vz) in DIR_VEC.items():
                    fx, fz = wx + vx, wz + vz
                    # Asegurar 2 bloques de aire enfrente para visibilidad y sin entierro
                    front_clear = all(
                        grid.get((fx, yy, fz), "minecraft:air") == "minecraft:air"
                        and grid.get((fx + vx, yy, fz + vz), "minecraft:air") == "minecraft:air"
                        for yy in (y_ground + 1, y_ground + 2, y_ground + 3)
                    )
                    if front_clear:
                        dist = math.hypot(dx, dz)
                        candidates.append((dist, fx, wy, fz, dname))
    if not candidates:
        return None
    candidates.sort(key=lambda t: t[0])
    _, fx, wy, fz, dname = candidates[0]
    return fx, wy, fz, dname


def _find_post_spot(
    grid: dict[tuple[int, int, int], str],
    cx: int,
    cz: int,
    y_hint: int,
) -> tuple[int, int, int] | None:
    """Busca la columna libre más cercana con suelo firme (Y=62..68) y aire hasta +5 bloques."""
    best: tuple[float, int, int, int] | None = None
    for dx in range(-5, 6):
        for dz in range(-5, 6):
            px, pz = cx + dx, cz + dz
            for y_feet in (y_hint, y_hint + 1, y_hint - 1, 64, 66, 67):
                g = grid.get((px, y_feet - 1, pz), "minecraft:air")
                if g in NON_SOLID_GROUND:
                    continue
                clear = all(grid.get((px, y_feet + k, pz), "minecraft:air") == "minecraft:air" for k in range(0, 6))
                if not clear:
                    continue
                dist = math.hypot(dx, dz) + abs(y_feet - y_hint) * 0.2
                if best is None or dist < best[0]:
                    best = (dist, px, y_feet, pz)
                break
    return (best[1], best[2], best[3]) if best else None


def place_one_plaque_live(spec: PlaqueSpec) -> tuple[str, tuple[int, int, int]]:
    """Inyecta una placa en el mundo real adaptándose al muro o levantando un poste parisino."""
    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    mc_bridge.request_json("/mcp/command", {"command": f"forceload add {spec.x - 10} {spec.z - 10} {spec.x + 10} {spec.z + 10}"})
    time.sleep(0.18)

    # Limpiar placas previas cercanas para garantizar idempotencia total
    try:
        mc_bridge.request_json(
            "/mcp/command",
            {"command": f"execute positioned {spec.x} {spec.y_hint} {spec.z} if entity @e[tag=paris_plaque,distance=..10] run kill @e[tag=paris_plaque,distance=..10]"},
        )
    except mc_bridge.BridgeConnectionError:
        pass

    grid = _read_box(spec.x - 6, 61, spec.z - 6, spec.x + 6, 74, spec.z + 6)

    wall = None
    if spec.mode == "wall_or_post":
        wall = _find_wall_mount(grid, spec.x, spec.z, spec.y_hint)

    if wall is not None:
        fx, wy, fz, facing = wall
        vx, vz = DIR_VEC[facing]
        # Pegada a la pared sólida trasera (fx - vx, fz - vz), sobresaliendo 0.08 bloques hacia el aire
        wx = (fx - vx) + 0.5 + vx * 0.58
        wz = (fz - vz) + 0.5 + vz * 0.58
        yaw = DIR_TO_YAW[facing]
        nbt = build_text_display_nbt(spec, yaw)
        res = mc_bridge.request_json("/mcp/command", {"command": f"summon minecraft:text_display {wx:.2f} {wy + 0.35:.2f} {wz:.2f} {nbt}"})
        if not res.get("ok"):
            raise RuntimeError(f"Error al crear placa {spec.title} en muro: {res}")
        return f"WALL({facing})", (fx, wy, fz)

    spot = _find_post_spot(grid, spec.x, spec.z, spec.y_hint)
    if spot is None:
        spot = (spec.x, spec.y_hint, spec.z)
    px, py, pz = spot

    # Poste parisiense fino de hierro fundido + placa esmaltada dark_prismarine a altura Y+4
    post_blocks = [
        {"x": px, "y": py, "z": pz, "block": "minecraft:deepslate_brick_wall"},
        {"x": px, "y": py + 1, "z": pz, "block": "minecraft:iron_bars"},
        {"x": px, "y": py + 2, "z": pz, "block": "minecraft:iron_bars"},
        {"x": px, "y": py + 3, "z": pz, "block": "minecraft:dark_prismarine"},
        {"x": px, "y": py + 4, "z": pz, "block": "minecraft:deepslate_brick_wall"},
    ]
    mc_bridge.request_json("/mcp/set_blocks", {"blocks": post_blocks})

    faces = ("north", "south") if spec.axis == "ns" else ("east", "west")
    for facing in faces:
        vx, vz = DIR_VEC[facing]
        sx = px + 0.5 + vx * 0.55
        sz = pz + 0.5 + vz * 0.55
        yaw = DIR_TO_YAW[facing]
        nbt = build_text_display_nbt(spec, yaw)
        res = mc_bridge.request_json("/mcp/command", {"command": f"summon minecraft:text_display {sx:.2f} {py + 3.5:.2f} {sz:.2f} {nbt}"})
        if not res.get("ok"):
            raise RuntimeError(f"Error al crear placa {spec.title} en poste: {res}")
    return f"POST({spec.axis})", (px, py, pz)


def validate_offline_and_map() -> dict[str, Any]:
    """Valida coordenadas, ausencia de colisiones y genera el mapa visual paris_plaques_map.png."""
    for i, p in enumerate(PLAQUES):
        if not (WORLD_XMIN <= p.x <= WORLD_XMAX and WORLD_ZMIN <= p.z <= WORLD_ZMAX):
            raise ValueError(f"Placa #{i} fuera de rango: {p}")
        for j in range(i + 1, len(PLAQUES)):
            q = PLAQUES[j]
            if abs(p.x - q.x) <= 2 and abs(p.z - q.z) <= 2:
                raise ValueError(f"Placas solapadas: {p.title} vs {q.title} en ({p.x},{p.z})")

    scale_px = 0.85 if (WORLD_XMAX - WORLD_XMIN) > 3000 else 1.6
    pad = 40
    w = int((WORLD_XMAX - WORLD_XMIN) * scale_px) + pad * 2
    h = int((WORLD_ZMAX - WORLD_ZMIN) * scale_px) + pad * 2 + 64
    img = Image.new("RGB", (w, h), (16, 22, 32))
    draw = ImageDraw.Draw(img)
    try:
        f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
        f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 12)
    except Exception:
        f_hdr = f_sm = ImageFont.load_default()

    def to_px(mx: int, mz: int) -> tuple[int, int]:
        return int(pad + (mx - WORLD_XMIN) * scale_px), int(64 + pad + (mz - WORLD_ZMIN) * scale_px)

    # Franjas de referencia del Sena y ejes principales
    for x0, z0, x1, z1, col, lbl in [
        (-625, -318, -448, -268, (86, 74, 52), "Conciergerie"),
        (-401, -309, -309, -201, (76, 66, 44), "Tribunal Commerce"),
        (-625, -242, -445, -8, (64, 56, 42), "Palais de Justice"),
        (-544, -146, -481, -115, (92, 68, 128), "Sainte-Chapelle"),
        (-488, -612, -377, -478, (54, 48, 36), "Place Châtelet"),
        (-628, -587, -489, -516, (76, 66, 44), "Théâtre Châtelet"),
        (-376, -590, -305, -521, (76, 66, 44), "Théâtre Ville"),
        (-386, -732, -243, -631, (38, 66, 42), "Square St-Jacques"),
        (-315, -713, -295, -693, (96, 86, 60), "Tour St-Jacques"),
        (-15, -744, 93, -490, (54, 48, 36), "Place HDV"),
        (94, -742, 237, -517, (76, 66, 44), "Palais HDV"),
        (-186, -54, 38, 108, (54, 48, 36), "Parvis ND"),
        (39, -29, 240, 45, (76, 66, 44), "Notre-Dame"),
        (-720, -474, 285, -320, (24, 62, 108), "Grand Bras Seine"),
        (-720, 45, 285, 165, (24, 62, 108), "Petit Bras Seine"),
        (-1260, -445, -720, -250, (24, 62, 108), "Grand Bras Oeste"),
        (-1260, -250, -1080, -90, (24, 62, 108), "Confluencia Vert-Galant"),
        (-1070, -180, -720, 45, (24, 62, 108), "Petit Bras Oeste"),
        (-1208, -236, -1075, -194, (38, 72, 46), "Square Vert-Galant"),
        (-920, -228, -792, -145, (56, 68, 46), "Place Dauphine"),
        (-306, -312, -243, -168, (46, 76, 54), "Marché aux Fleurs"),
        (246, -30, 384, 120, (38, 72, 46), "Square Jean-XXIII"),
        (414, -32, 482, 108, (44, 78, 52), "Square Île-de-France"),
        (466, 62, 510, 102, (112, 114, 120), "Mémorial Déportation"),
        (286, 108, 560, 212, (24, 62, 108), "Petit Bras Este"),
        (396, -240, 560, -40, (66, 60, 48), "Île Saint-Louis O."),
        (-990, -750, -947, -598, (48, 86, 108), "Samaritaine M1"),
        (-1115, -752, -1000, -507, (44, 78, 98), "Samaritaine M2"),
        (-1295, -712, -1222, -546, (54, 58, 42), "Place du Louvre"),
        (-1226, -622, -1105, -546, (94, 78, 54), "St-Germain-l'Auxerrois"),
        (-1234, -626, -1219, -608, (112, 96, 64), "Le Beffroi"),
        (-1232, -709, -1118, -633, (82, 74, 54), "Mairie du 1er"),
        (-1358, -778, -641, -748, (54, 48, 36), "Rue de Rivoli O."),
        (-1358, -445, -1260, -395, (24, 62, 108), "Seine Louvre"),
        (-1645, -732, -1368, -447, (76, 68, 52), "Louvre Cour Carrée"),
        (-2360, -788, -1645, -650, (70, 62, 48), "Louvre Richelieu"),
        (-2369, -487, -1620, -298, (70, 62, 48), "Louvre Denon"),
        (-1850, -594, -1791, -535, (64, 128, 178), "La Pyramide"),
        (-2172, -552, -2157, -525, (110, 94, 62), "Arc Carrousel"),
        (-3415, -795, -2400, -310, (42, 76, 48), "Jardin Tuileries"),
        (-2635, -577, -2576, -518, (24, 82, 138), "Bassin Rond"),
        (-3283, -610, -3188, -515, (24, 82, 138), "Bassin Octogonal"),
        (-3778, -822, -3428, -335, (68, 62, 46), "Place Concorde"),
        (-3580, -932, -3438, -831, (82, 74, 54), "Hôtel de la Marine"),
        (-3755, -973, -3613, -835, (82, 74, 54), "Hôtel de Crillon"),
        (-3845, -295, -1358, -230, (24, 62, 108), "Seine Axe Historique"),
        (-3845, -229, -1261, -64, (24, 62, 108), "Seine Rive Gauche"),
        (-3676, 27, -3554, 248, (88, 82, 62), "Palais Bourbon"),
        (-3802, 67, -3660, 134, (78, 72, 54), "Hôtel de Lassay"),
        (-2983, -34, -2876, 88, (82, 74, 54), "Légion d'Honneur"),
        (-2824, -34, -2541, 80, (94, 82, 60), "Musée d'Orsay"),
        (-1829, -27, -1645, 161, (76, 68, 52), "École Beaux-Arts"),
        (-1554, -98, -1280, 120, (96, 84, 58), "Institut de France"),
    ]:
        px0, pz0 = to_px(x0, z0)
        px1, pz1 = to_px(x1, z1)
        draw.rectangle([px0, pz0, px1, pz1], fill=col, outline=(95, 110, 130))

    kind_color = {
        "bridge": (255, 188, 66),
        "square": (94, 240, 160),
        "quai": (102, 210, 255),
        "street": (225, 235, 255),
    }
    counts = {"bridge": 0, "square": 0, "quai": 0, "street": 0}
    for spec in PLAQUES:
        counts[spec.kind] += 1
        cx, cy = to_px(spec.x, spec.z)
        col = kind_color[spec.kind]
        draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=col, outline=(0, 0, 0), width=1)
        draw.text((cx + 7, cy - 6), spec.title[:24], fill=col, font=f_sm)

    draw.text(
        (pad, 16),
        f"PARIS MONUMENTAL (1.5:1) — RED DE PLACAS PARISINAS ({len(PLAQUES)} ubicaciones)",
        fill=(248, 232, 182),
        font=f_hdr,
    )
    draw.text(
        (pad, 44),
        f"Puentes: {counts['bridge']} | Plazas: {counts['square']} | Muelles: {counts['quai']} | Calles: {counts['street']}",
        fill=(135, 220, 250),
        font=f_sm,
    )
    img.save(MAP_PATH, format="PNG")
    return {"total": len(PLAQUES), "counts": counts, "map": str(MAP_PATH)}


def inject_live(only_west_of: int | None = None, min_index: int = 0) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Conectado a Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    if only_west_of is None and min_index == 0:
        # Limpiar los dos carteles viejos de madera que ya sustituyen las placas parisinas
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": "forceload add 20 -645 100 -320"})
        time.sleep(0.35)
        mc_bridge.request_json(
            "/mcp/set_blocks",
            {
                "blocks": [
                    {"x": 33, "y": 64, "z": -330, "block": "minecraft:air"},
                    {"x": 92, "y": 64, "z": -632, "block": "minecraft:air"},
                ]
            },
        )

    selected = [p for idx, p in enumerate(PLAQUES) if idx >= min_index and (only_west_of is None or p.x <= only_west_of)]
    stats = {"wall": 0, "post": 0}
    for idx, spec in enumerate(selected, start=1):
        how, pos = place_one_plaque_live(spec)
        if how.startswith("WALL"):
            stats["wall"] += 1
        else:
            stats["post"] += 1
        print(f"  [{idx:02d}/{len(selected)}] {spec.title:28s} | {spec.arr:12s} | {how:10s} @ {pos}", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error al guardar el mundo con /mcp/save: {save_res}")
    print(f"=== PLACAS PARISINAS COMPLETADAS: {len(selected)} ubicaciones (Wall={stats['wall']}, Post={stats['post']}) + /mcp/save FLUSH OK ===")


def main() -> None:
    parser = argparse.ArgumentParser(description="París Monumental (1.5:1) — Placas Parisinas de Calles, Puentes y Plazas.")
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida ubicaciones y genera paris_plaques_map.png.")
    grp.add_argument("--live", action="store_true", help="Coloca todas las placas en directo en Minecraft 26.3.")
    parser.add_argument("--only-west-of", type=int, default=None, help="Coloca solo placas con X <= valor (ej. -243 para Fase 5).")
    parser.add_argument("--min-index", type=int, default=0, help="Índice inicial en PLAQUES (ej. 72 para solo Fase 6).")
    args = parser.parse_args()

    res = validate_offline_and_map()
    print("=" * 80)
    print(f"PLACAS VALIDADAS OFFLINE: {res['total']} ubicaciones | {res['counts']} | Mapa: {res['map']}")
    print("=" * 80)

    if not args.live:
        print("[Dry-Run OK] CERO cambios en Minecraft.")
        return

    inject_live(only_west_of=args.only_west_of, min_index=args.min_index)


if __name__ == "__main__":
    main()
