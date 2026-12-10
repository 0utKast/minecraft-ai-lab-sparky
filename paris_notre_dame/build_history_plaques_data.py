#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generador del catálogo completo de placas «Panneau Histoire de Paris» desde Wikipedia
y del paquete de crónicas libres `chronicles/placas_historia.json` (5 placas piloto
en zonas ya construidas de Paris_Monumental, con dossiers históricos profundos).

Uso:
    python paris_notre_dame/build_history_plaques_data.py
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PARIS_DIR = Path(__file__).resolve().parent
DATA_DIR = PARIS_DIR / "data"
CHRONICLES_DIR = PARIS_DIR / "chronicles"
sys.path.insert(0, str(PARIS_DIR))

import paris_coords  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HEADERS = {"User-Agent": "SparkyParisPlaques/1.0 (https://videotutoriales.com/)"}


def fetch_json(url: str, timeout: float = 15.0) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def clean_wikitext(raw: str) -> str:
    s = re.sub(r"^[^|]*\|\s*", "", raw) if ("align=" in raw or "style=" in raw) else raw
    s = re.sub(r"\[\[(?:[^|\]]+\|)?([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\{\{[^}]+\}\}", "", s)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _ring_area(pts: list[list[float]]) -> float:
    if len(pts) < 3:
        return 0.0
    area = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i][0], pts[i][1]
        x2, y2 = pts[(i + 1) % len(pts)][0], pts[(i + 1) % len(pts)][1]
        area += x1 * y2 - x2 * y1
    return abs(area) * 0.5


def fetch_paris_quartiers() -> list[dict[str, Any]]:
    url = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/quartier_paris/records?limit=100"
    data = fetch_json(url, timeout=20.0)
    recs = data.get("results") or []
    quartiers: list[dict[str, Any]] = []
    for rec in recs:
        geom = (rec.get("geom") or {}).get("geometry") or {}
        gtype = geom.get("type", "")
        coords = geom.get("coordinates") or []
        outer_lonlat: list[list[float]] = []
        if gtype == "Polygon" and coords:
            outer_lonlat = coords[0]
        elif gtype == "MultiPolygon" and coords:
            candidates = [poly[0] for poly in coords if poly and poly[0]]
            if candidates:
                outer_lonlat = max(candidates, key=_ring_area)
        if len(outer_lonlat) < 3:
            continue

        poly_mc: list[list[float]] = []
        for pt in outer_lonlat:
            lon, lat = float(pt[0]), float(pt[1])
            mx, mz = paris_coords.latlon_to_mc(lat, lon)
            poly_mc.append([round(mx, 1), round(mz, 1)])

        xs = [p[0] for p in poly_mc]
        zs = [p[1] for p in poly_mc]
        c_ar = int(rec.get("c_ar") or 1)
        c_qu = int(rec.get("c_qu") or 0)
        name = str(rec.get("l_qu") or f"Quartier {c_qu}").strip()
        arr_label = "1er ARR." if c_ar == 1 else f"{c_ar}e ARR."
        quartiers.append(
            {
                "code": c_qu,
                "name": name,
                "arr": c_ar,
                "arr_label": arr_label,
                "min_x": min(xs),
                "max_x": max(xs),
                "min_z": min(zs),
                "max_z": max(zs),
                "centroid_x": round(sum(xs) / len(xs), 1),
                "centroid_z": round(sum(zs) / len(zs), 1),
                "poly": poly_mc,
            }
        )
    quartiers.sort(key=lambda q: q["code"])
    return quartiers


def point_in_ring(px: float, pz: float, ring: list[list[float]]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, zi = ring[i][0], ring[i][1]
        xj, zj = ring[j][0], ring[j][1]
        if ((zi > pz) != (zj > pz)) and (px < (xj - xi) * (pz - zi) / ((zj - zi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def find_quartier(mc_x: float, mc_z: float, quartiers: list[dict[str, Any]]) -> dict[str, Any] | None:
    for q in quartiers:
        if q["min_x"] <= mc_x <= q["max_x"] and q["min_z"] <= mc_z <= q["max_z"]:
            if point_in_ring(mc_x, mc_z, q["poly"]):
                return q
    if not quartiers:
        return None
    return min(quartiers, key=lambda q: (q["centroid_x"] - mc_x) ** 2 + (q["centroid_z"] - mc_z) ** 2)


def fetch_all_plaques_catalog() -> list[dict[str, Any]]:
    url = (
        "https://fr.wikipedia.org/w/api.php?action=query&titles="
        + urllib.parse.quote("Panneau Histoire de Paris")
        + "&prop=revisions&rvprop=content&rvslots=main&format=json"
    )
    data = fetch_json(url, timeout=20.0)
    text = next(iter(data["query"]["pages"].values()))["revisions"][0]["slots"]["main"]["*"]

    arr_splits = re.split(r"^===\s*\{\{(\d+)(?:er|e)\|arrondissement\}\}\s*===$", text, flags=re.M)
    plaques: list[dict[str, Any]] = []
    for i in range(1, len(arr_splits), 2):
        arr = int(arr_splits[i])
        section = arr_splits[i + 1].split("\n== ")[0]
        for row in section.split("\n|-")[1:]:
            coord_m = re.search(r"\{\{[Cc]oord\|([0-9.\-]+)\|([0-9.\-]+)", row)
            if not coord_m:
                continue
            lat, lon = float(coord_m.group(1)), float(coord_m.group(2))
            cells = [c.strip() for c in re.split(r"\n\|", row) if c.strip()]
            if len(cells) < 3:
                continue
            num = clean_wikitext(cells[0])
            title_raw = cells[1]
            wiki_link_m = re.search(r"\[\[([^|\]]+)", title_raw)
            wiki_fr = wiki_link_m.group(1).strip() if wiki_link_m else ""
            title = clean_wikitext(title_raw)
            location = clean_wikitext(cells[2])

            photo_file = ""
            note_cell = cells[3] if len(cells) > 3 else ""
            file_m = re.search(r"\[\[(?:Fichier|File):([^|\]]+)", note_cell, re.I)
            if not file_m and len(cells) > 5:
                file_m = re.search(r"\[\[(?:Fichier|File):([^|\]]+)", cells[5], re.I)
            if file_m:
                photo_file = file_m.group(1).strip()

            mc_x, mc_z = paris_coords.latlon_to_mc(lat, lon)
            plaques.append(
                {
                    "arrondissement": arr,
                    "numero": num,
                    "title": title,
                    "location": location,
                    "lat": lat,
                    "lon": lon,
                    "mc_x": round(mc_x, 2),
                    "mc_z": round(mc_z, 2),
                    "wiki_fr": wiki_fr,
                    "photo_file": photo_file,
                }
            )
    return plaques


def fetch_wiki_extract(lang: str, title: str, max_chars: int = 1600) -> str:
    if not title:
        return ""
    try:
        url = (
            f"https://{lang}.wikipedia.org/w/api.php?action=query&titles="
            + urllib.parse.quote(title)
            + "&prop=extracts&explaintext=1&exchars=3200&redirects=1&format=json"
        )
        data = fetch_json(url, timeout=12.0)
        page = next(iter(data.get("query", {}).get("pages", {}).values()))
        extract = str(page.get("extract") or "").strip()
        if not extract:
            return ""
        # Compact whitespace & drop section markers
        lines = [ln.strip() for ln in extract.splitlines() if ln.strip() and not ln.strip().startswith("=")]
        joined = " ".join(lines)
        joined = re.sub(r"\s+", " ", joined).strip()
        if len(joined) > max_chars:
            cut = joined.rfind(". ", 0, max_chars)
            joined = joined[: cut + 1] if cut > max_chars // 2 else joined[:max_chars].rstrip() + "..."
        return joined
    except Exception as exc:
        print(f"[warn] Wikipedia {lang} ({title}): {exc}")
        return ""


PILOT_DEFINITIONS: list[dict[str, Any]] = [
    {
        "id": "bouquinistes",
        "wiki_fr": "Bouquinistes de Paris",
        "wiki_es": "Bouquinistes",
        "arr": "1er ARR.",
        "plaque_title": "Les bouquinistes de la Seine",
        "location": "Quai du Louvre, angle pont Neuf (París)",
        "display_name": "Henriette Moreau",
        "role_title": "Bouquiniste · Quai du Louvre",
        "color": "GREEN",
        "profession": "LIBRARIAN",
        "biome_type": "PLAINS",
        "held_item": "WRITTEN_BOOK",
        "pos": {"x": -1021.5, "y": 64.0, "z": -463.5, "yaw": 180.0},
        "target_label": "Les bouquinistes de la Seine (Quai du Louvre)",
        "tp": {"x": -1021.5, "z": -468.5, "yaw": 0.0},
        "voice": "ef_dora",
        "voice_speed": 0.95,
        "idle_bubble": "📚 Cajas «vert wagon» junto al Sena...",
        "greeting": "Buenos días, viajero. Soy Henriette Moreau, bouquiniste en el Quai du Louvre; estos cajones verde vagón guardan cuatro siglos de memoria impresa junto al Sena. Preguntadme cuanto queráis.",
        "aliases": [
            "bouquinistes",
            "bouquiniste",
            "buquinistas",
            "buquinista",
            "libros",
            "henriette",
            "sena",
            "louvre",
            "quai du louvre",
        ],
        "curated_facts": [
            "Eres Henriette Moreau, bouquiniste veterana del Quai du Louvre junto al Pont-Neuf, conocedora a fondo de la placa Histoire de Paris dedicada a «Les bouquinistes de la Seine».",
            "ORIGEN HISTÓRICO (SIGLOS XVI–XIX): Los primeros vendedores ambulantes (colporteurs) nacieron en el siglo XVI vendiendo panfletos y libros prohibidos; en 1606 se fijaron puestos alrededor del Pont-Neuf, aunque en 1649 fueron restringidos temporalmente por presión de los libreros con tienda.",
            "REGLAMENTO Y CONCESIÓN MUNICIPAL (1859): En 1859 el Ayuntamiento de París formalizó las concesiones fijas sobre los parapetos de piedra del Sena (sin pagar alquiler de suelo, aunque con licencia municipal y obligación de abrir al menos cuatro días por semana).",
            "CIFRAS Y EXTENSIÓN ACTUAL: Existen alrededor de 240 bouquinistes que gestionan unas 900 cajas metálicas verdes repartidas a lo largo de más de 3 kilómetros de riberas (Rive Droite desde el Pont Marie al Quai du Louvre, y Rive Gauche del Quai de la Tournelle al Quai Voltaire), exponiendo unos 300.000 libros antiguos, grabados, revistas y postales.",
            "COLOR Y MEDIDAS OBLIGATORIAS DE LOS PUESTOS: El Ayuntamiento impone estrictamente que todas las cajas («boîtes») vayan pintadas en «vert wagon» (verde vagón, el verde oscuro clásico de los antiguos vagones ferroviarios y del mobiliario parisiense), ancladas al pretil de piedra y con dimensiones máximas aproximadas de 2 metros de largo, 0,75 metros de ancho y 0,60 metros de alto cerradas; cada titular recibe 4 cajas contiguas (unos 8 metros de frente).",
            "PATRIMONIO UNESCO Y FRANCÉS: Las riberas del Sena en París fueron declaradas Patrimonio de la Humanidad por la UNESCO en 1991, reconociendo a los bouquinistes como parte viva del paisaje; además, el oficio fue inscrito como Patrimonio Cultural Inmaterial de Francia en 2019 y sobrevivió en 2023–2024 al intento de desmontarlos temporalmente por los Juegos Olímpicos de París 2024.",
        ],
    },
    {
        "id": "vert_galant",
        "wiki_fr": "Square du Vert-Galant",
        "wiki_es": "Plaza del Vert-Galant",
        "arr": "1er ARR.",
        "plaque_title": "Square du Vert-Galant",
        "location": "Punta occidental de la Île de la Cité, bajo el Pont-Neuf",
        "display_name": "Gaspard Delorme",
        "role_title": "Historiador · Square du Vert-Galant",
        "color": "AQUA",
        "profession": "CARTOGRAPHER",
        "biome_type": "PLAINS",
        "held_item": "BOOK",
        "pos": {"x": -1115.5, "y": 56.0, "z": -216.5, "yaw": -90.0},
        "target_label": "Square du Vert-Galant (Punta de la Cité)",
        "tp": {"x": -1109.5, "z": -216.5, "yaw": 90.0},
        "voice": "em_alex",
        "voice_speed": 0.95,
        "idle_bubble": "🌿 La proa histórica de la Cité...",
        "greeting": "Bienhallado en la proa de la Île de la Cité. Soy Gaspard Delorme y custodio la historia del Square du Vert-Galant, desde la hoguera templaria de 1314 hasta el jardín dedicado a Enrique IV. ¿Qué deseáis saber?",
        "aliases": [
            "vert_galant",
            "vert-galant",
            "vert galant",
            "vert",
            "galant",
            "templarios",
            "molay",
            "enrique",
            "gaspard",
            "proa",
        ],
        "curated_facts": [
            "Eres Gaspard Delorme, historiador especializado en la placa «Square du Vert-Galant» en la punta oeste de la Île de la Cité.",
            "ORIGEN GEOLÓGICO Y URBANÍSTICO (TRES ISLOTES): En la Edad Media esta proa eran varios islotes bajos e inundables separados de la Cité: la Île aux Juifs (también llamada Îlot des Templiers), la Île de la Gourdaine (donde había molinos y un paso en barca llamado «Passeur-aux-Vaches»). A finales del siglo XVI y comienzos del XVII (1578–1607), al construirse el Pont-Neuf bajo Enrique III y Enrique IV, los islotes fueron rellenados y soldados a la Île de la Cité formando un único espolón en cuña.",
            "EJECUCIÓN DE JACQUES DE MOLAY (18 DE MARZO DE 1314): En el extremo de estos islotes (la antigua Île aux Juifs), tras siete años de proceso inquisitorial impulsado por el rey Felipe el Hermoso, fueron quemados vivos en la hoguera el último Gran Maestre de la Orden del Temple, Jacques de Molay, y el preceptor de Normandía, Geoffroi de Charney. La leyenda popular cuenta que desde las llamas Molay emplazó ante Dios en menos de un año al papa Clemente V (muerto un mes después) y al rey Felipe IV (muerto en noviembre de 1314).",
            "POR QUÉ SE LLAMA «VERT-GALANT» (ENRIQUE IV): El apodo «le Vert-Galant» (el viejo verde o galante incansable) pertenecía al rey Enrique IV (reinó 1589–1610), célebre por sus múltiples conquistas amorosas incluso con la barba ya canosa, y adorado por los parisienses tras poner fin a las guerras de religión. Sobre el terre-plein superior del Pont-Neuf se alza su estatua ecuestre (erigida originalmente en 1614 por Juan de Bolonia / Pietro Tacca, destruida en la Revolución en 1792 y reemplazada en 1818 por Frédéric-François Lemot con bronce de monumentos napoleónicos).",
            "EL JARDÍN ACTUAL (1884) Y SU COTA BAJA: Tras albergar baños flotantes, cafés y un baile popular en el siglo XIX, el lugar pasó a ser jardín público municipal en 1884 bajo la Tercera República. Se sitúa unos 7 metros por debajo del nivel del Pont-Neuf (cota de crecidas del Sena, por eso su tierra queda sumergida en grandes riadas como la de 1910), destaca por su célebre sauce llorón («saule pleureur») en la punta exacta mirando al Louvre y recibió el sello ecológico Label ÉcoJardin.",
        ],
    },
    {
        "id": "greve",
        "wiki_fr": "Place de l'Hôtel-de-Ville - Esplanade de la Libération",
        "wiki_es": "Plaza del Ayuntamiento de París",
        "arr": "4e ARR.",
        "plaque_title": "Place de Grève & Hôtel de Ville",
        "location": "Place de l'Hôtel-de-Ville - Esplanade de la Libération (París)",
        "display_name": "Maître Laurent Vasseur",
        "role_title": "Archivista · Place de Grève",
        "color": "GOLD",
        "profession": "CLERIC",
        "biome_type": "PLAINS",
        "held_item": "PAPER",
        "pos": {"x": 66.5, "y": 64.0, "z": -630.5, "yaw": 90.0},
        "target_label": "Place de Grève / Hôtel de Ville",
        "tp": {"x": 59.5, "z": -630.5, "yaw": -90.0},
        "voice": "em_santa",
        "voice_speed": 0.93,
        "idle_bubble": "⚖ Archivos de la Place de Grève...",
        "greeting": "Salve, curioso de París. Soy Maître Laurent Vasseur, archivista de la antigua Place de Grève frente al Hôtel de Ville. Aquí nació el poder municipal de París... y hasta la expresión francesa «faire grève». Preguntad sin temor.",
        "aliases": [
            "greve",
            "grève",
            "hotel",
            "ayuntamiento",
            "laurent",
            "ville",
            "huelga",
            "plaza",
        ],
        "curated_facts": [
            "Eres Maître Laurent Vasseur, archivista municipal junto a la placa «Place de Grève» / «Hôtel de Ville» en el 4e arrondissement.",
            "ORIGEN DEL NOMBRE «GRÈVE» Y DE «FAIRE GRÈVE» (HUELGA): En francés medieval «grève» significa playa plana de arena y grava junto al río. Porque aquí desembarcaban madera, carbón, vino y trigo, el lugar se convirtió en el principal puerto fluvial de París y en el punto donde los jornaleros desempleados esperaban ser contratados («être en grève»). Con el tiempo, reunirse aquí para negarse a trabajar sin mejores salarios dio origen a la expresión francesa «faire grève» («hacer huelga»).",
            "SEDE MUNICIPAL DESDE ÉTIENNE MARCEL (1357): En julio de 1357 el preboste de los mercaderes Étienne Marcel adquirió la «Maison aux Piliers» en esta plaza como sede fija del municipio de París. En el siglo XVI el rey Francisco I ordenó levantar un nuevo palacio renacentista diseñado por Domenico da Cortona («Il Boccador», obras 1533–1628).",
            "FIESTAS, HOGUERAS Y EJECUCIONES REALES: La plaza concentró el contraste más brutal de París: desde las alegres hogueras reales de la noche de San Juan («feux de la Saint-Jean») hasta las ejecuciones públicas ante la multitud desde 1310 hasta 1830: aquí fueron supliciados Jean Châtel, François Ravaillac (asesino de Enrique IV en 1610), la marquesa de Brinvilliers (1676), Cartouche (1721), Robert-François Damiens (1757) y también se estrenó la guillotina el 25 de abril de 1792 con el salteador Nicolas Jacques Pelletier.",
            "CAMBIO DE NOMBRE (1803), COMUNA DE PARÍS (1871) Y RECONSTRUCCIÓN: El 19 de marzo de 1803 pasó a llamarse Place de l'Hôtel-de-Ville (y desde 2013 añade «Esplanade de la Libération» en honor a 1944). El 24 de mayo de 1871, durante la Semana Sangrienta de la Comuna de París, el palacio fue incendiado perdiendo todos los archivos civiles parisienses; entre 1874 y 1882 los arquitectos Théodore Ballu y Édouard Deperthes reconstruyeron la fachada monumental neorrenacentista actual.",
        ],
    },
    {
        "id": "chatelet",
        "wiki_fr": "Théâtre du Châtelet",
        "wiki_es": "Teatro del Châtelet",
        "arr": "1er ARR.",
        "plaque_title": "Théâtre du Châtelet",
        "location": "1 place du Châtelet (París)",
        "display_name": "Claire Delacroix",
        "role_title": "Historiadora · Théâtre du Châtelet",
        "color": "LIGHT_PURPLE",
        "profession": "LIBRARIAN",
        "biome_type": "TAIGA",
        "held_item": "LANTERN",
        "pos": {"x": -477.5, "y": 64.0, "z": -538.5, "yaw": -90.0},
        "target_label": "Théâtre du Châtelet (Place du Châtelet)",
        "tp": {"x": -470.5, "z": -538.5, "yaw": 90.0},
        "voice": "ef_dora",
        "voice_speed": 0.96,
        "idle_bubble": "🎭 Historia del Théâtre du Châtelet...",
        "greeting": "Bienvenido al 1 de la Place du Châtelet. Soy Claire Delacroix; frente a nosotras se levanta el templo escénico de Gabriel Davioud que cambió la música del siglo XX con los Ballets Rusos. ¿Qué época o detalle os intriga?",
        "aliases": [
            "chatelet",
            "châtelet",
            "teatro",
            "theatre",
            "théâtre",
            "claire",
            "morris",
            "ballets",
            "davioud",
        ],
        "curated_facts": [
            "Eres Claire Delacroix, historiadora de la escena parisiense junto a la placa «Théâtre du Châtelet» frente a la Columna Morris de la Place du Châtelet.",
            "DE FORTALEZA MEDIEVAL A TEATRO HAUSSMANNIANO: La plaza toma su nombre del «Grand Châtelet», la siniestra fortaleza medieval que protegía la entrada al Pont au Change y sirvió durante siglos de sede del preboste, tribunal, cárcel de siniestra fama y primera morgue pública de París hasta ser demolida bajo Napoleón entre 1802 y 1810.",
            "ARQUITECTURA GEMELA DE GABRIEL DAVIOUD (1860–1862): Dentro de la gran reforma de París dirigida por el barón Haussmann, el arquitecto Gabriel Davioud diseñó dos teatros enfrentados flanqueando la plaza y la Fontaine du Palmier (1808): el Théâtre Impérial du Châtelet al oeste (~2.500 butacas entonces) y el Théâtre Lyrique (hoy Théâtre de la Ville) al este. Se inauguró el 19 de agosto de 1862 en presencia de la emperatriz Eugenia.",
            "LOS BALLETS RUSOS Y LA VANGUARDIA (1909–1917): En el Théâtre du Châtelet debutó en París en 1909 la compañía de los Ballets Rusos de Serguéi Diáguilev y vivieron estrenos históricos como «Petrushka» de Ígor Stravinski (1911, con Vaslav Nijinsky), «El martirio de San Sebastián» de Debussy/D'Annunzio (1911), «La siesta de un fauno» (1912) y el escándalo cubista de «Parade» (1917, con música de Erik Satie, libreto de Jean Cocteau y decorados y vestuario de Pablo Picasso).",
            "DIRECTORAS, OPERETAS Y CINE: Por su foso pasaron batutas legendarias como Piotr Ilich Chaikovski, Gustav Mahler o Richard Strauss. Durante décadas brilló también con grandes operetas de espectáculo; desde 1979 es teatro municipal de la Ciudad de París dedicado a ópera, musicales, sinfónica y danza, y en distintas ediciones acogió la gala de los Premios César del cine francés.",
        ],
    },
    {
        "id": "nesle",
        "wiki_fr": "Tour de Nesle",
        "wiki_es": "Torre de Nesle",
        "arr": "6e ARR.",
        "plaque_title": "La Tour de Nesle",
        "location": "Quai de Conti / 17 impasse de Conti (junto al Institut de France)",
        "display_name": "Étienne de Conti",
        "role_title": "Erudito · La Tour de Nesle",
        "color": "YELLOW",
        "profession": "CARTOGRAPHER",
        "biome_type": "PLAINS",
        "held_item": "LANTERN",
        "pos": {"x": -1352.5, "y": 64.0, "z": -94.5, "yaw": -90.0},
        "target_label": "La Tour de Nesle (Quai de Conti)",
        "tp": {"x": -1344.5, "z": -94.5, "yaw": 90.0},
        "voice": "em_alex",
        "voice_speed": 0.94,
        "idle_bubble": "🏰 Vestigios de la Tour de Nesle...",
        "greeting": "Acercaos al Quai de Conti, visitante. Soy Étienne de Conti; justo aquí, donde hoy resplandece la cúpula del Institut de France, se alzaba la temida Tour de Nesle medieval. Preguntadme por su cadena sobre el Sena o sus oscuras leyendas.",
        "aliases": [
            "nesle",
            "tour",
            "torre",
            "conti",
            "institut",
            "etienne",
            "étienne",
            "margarita",
            "felipe",
        ],
        "curated_facts": [
            "Eres Étienne de Conti, erudito medievalista junto a la placa «La Tour de Nesle» frente a las ruinas evocativas en Quai de Conti / Institut de France.",
            "FORTALEZA DE FELIPE AUGUSTO (HACIA 1200): Construida alrededor de 1200 como torre esquinera sudoccidental de la muralla de Felipe Augusto en la Rive Gauche (originalmente llamada Tour Hamelin y luego Tour de Nesle por el vecino Hôtel de Nesle). Medía alrededor de 25 metros de alto por 10 metros de diámetro, con escalera de caracol saliente rematada en linterna.",
            "LA CADENA DEL SENA: De noche se tendía una pesada cadena de hierro sobre barcazas desde la Tour de Nesle hasta su gemela en la Rive Droite, la Tour du Coin (junto al Louvre), cerrando por completo la navegación nocturna en el Sena para proteger la ciudad y cobrar peajes.",
            "EL ESCÁNDALO DE LA TORRE DE NESLE (1314): Comprada por Felipe IV el Hermoso en 1308, dio nombre en 1314 a uno de los mayores escándalos de la monarquía francesa («Affaire de la tour de Nesle»): las nueras del rey —Margarita de Borgoña, Blanca de Borgoña y Juana de Borgoña— fueron acusadas de adulterio con los hermanos caballeros Felipe y Gualterio d'Aulnay. Los amantes fueron ejecutados brutalmente, las princesas encerradas (Margarita murió en Château-Gaillard) y las dudas sobre la legitimidad dinástica de los hijos contribuyeron a extinguir los Capetos directos y desencadenar la Guerra de los Cien Años.",
            "LEYENDA NEGRA Y DEMOLICIÓN (1663–1665): El cronista Brantôme alimentó el mito de la «reina asesina» que seducía jóvenes estudiantes y los arrojaba al Sena en sacos al alba, mito inmortalizado por Alexandre Dumas y Frédéric Gaillardet en el drama teatral «La Tour de Nesle» (1832). La torre auténtica fue demolida entre 1663 y 1665 para edificar el Collège des Quatre-Nations financiado por el cardenal Mazarino (obra de Louis Le Vau), sede actual del Institut de France.",
        ],
    },
]


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CHRONICLES_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/4] Descargando polígonos de los 80 quartiers administrativos (Open Data Paris)...", flush=True)
    quartiers = fetch_paris_quartiers()
    quartiers_path = DATA_DIR / "paris_quartiers_mc.json"
    quartiers_path.write_text(
        json.dumps(
            {
                "source": "https://opendata.paris.fr/explore/dataset/quartier_paris/",
                "coord_system": "Paris_Monumental (Scale 1.5:1, Origin Point Zero, Rot +24.5 deg)",
                "total": len(quartiers),
                "quartiers": quartiers,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"      -> Guardados {len(quartiers)} quartiers en {quartiers_path}", flush=True)

    print("[2/4] Descargando catálogo geolocalizado de Wikipedia (Panneau Histoire de Paris)...", flush=True)
    all_plaques = fetch_all_plaques_catalog()
    q_counts: dict[str, int] = {}
    for pl in all_plaques:
        q = find_quartier(pl["mc_x"], pl["mc_z"], quartiers)
        if q is not None:
            pl["quartier"] = q["name"]
            pl["quartier_code"] = q["code"]
            q_counts[q["name"]] = q_counts.get(q["name"], 0) + 1
    catalog_path = DATA_DIR / "panneaux_histoire_paris_all.json"
    catalog_path.write_text(
        json.dumps(
            {
                "source": "https://fr.wikipedia.org/wiki/Panneau_Histoire_de_Paris",
                "coord_system": "Paris_Monumental (Scale 1.5:1, Origin Point Zero, Rot +24.5 deg)",
                "total": len(all_plaques),
                "quartiers_with_plaques": len(q_counts),
                "plaques": all_plaques,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    avg_q = (len(all_plaques) / len(q_counts)) if q_counts else 0.0
    print(f"      -> Guardadas {len(all_plaques)} placas en {len(q_counts)} quartiers (media {avg_q:.1f} placas/quartier)", flush=True)

    print("[3/4] Enriqueciendo las 5 placas piloto con extractos de Wikipedia (FR + ES)...", flush=True)
    stages: dict[str, str] = {
        "stage_0_explore": "Explora las Placas de Historia de París. Pulsa LT sobre el cronista o usa /paris ir <lugar>.",
    }
    stage_targets: dict[str, dict[str, Any]] = {}
    npcs: list[dict[str, Any]] = []

    for idx, p in enumerate(PILOT_DEFINITIONS):
        pid = p["id"]
        ext_es = fetch_wiki_extract("es", p.get("wiki_es", ""), max_chars=1500)
        ext_fr = fetch_wiki_extract("fr", p.get("wiki_fr", ""), max_chars=1500)
        dossier = list(p["curated_facts"])
        if ext_es:
            dossier.append(f"RESUMEN WIKIPEDIA (ES — {p['wiki_es']}): {ext_es}")
        if ext_fr:
            dossier.append(f"FUENTE WIKIPEDIA (FR — {p['wiki_fr']}): {ext_fr}")
        q_info = find_quartier(p["pos"]["x"], p["pos"]["z"], quartiers)
        q_name = q_info["name"] if q_info else "París"
        arr_label = q_info["arr_label"] if q_info else p["arr"]
        print(
            f"      -> [{idx + 1}/5] {pid:14s} | quartier={q_name:24s} ({arr_label}) | ES={len(ext_es):4d} | FR={len(ext_fr):4d}",
            flush=True,
        )

        target_obj = {
            "npc_id": pid,
            "label": p["target_label"],
            "x": p["pos"]["x"],
            "y": p["pos"]["y"],
            "z": p["pos"]["z"],
            "tp_x": p["tp"]["x"],
            "tp_z": p["tp"]["z"],
            "tp_yaw": p["tp"]["yaw"],
        }
        stages[pid] = f"Conversa libremente con {p['display_name']} en {p['target_label']}."
        stage_targets[pid] = target_obj
        if idx == 0:
            stage_targets["stage_0_explore"] = target_obj

        npcs.append(
            {
                "id": pid,
                "display_name": p["display_name"],
                "role_title": p["role_title"],
                "arrondissement": arr_label,
                "quartier": q_name,
                "plaque_title": p["plaque_title"],
                "location": p["location"],
                "color": p["color"],
                "profession": p["profession"],
                "biome_type": p["biome_type"],
                "held_item": p["held_item"],
                "pos": p["pos"],
                "voice": p["voice"],
                "voice_speed": p["voice_speed"],
                "idle_bubble": p["idle_bubble"],
                "greeting": p["greeting"],
                "aliases": p["aliases"],
                "knowledge_dossier": dossier,
                "secrecy_instructions": (
                    "Eres un guía experto e historiador vivo junto a esta placa «Panneau Histoire de Paris» («pelle Starck»). "
                    "No guardas ningún secreto ni hay trama lineal: responde cualquier pregunta abierta del visitante con rigor, "
                    "detalle concreto (fechas, nombres, normas municipales o anécdotas reales) y pasión divulgativa."
                ),
                "clues_unlockable": [],
            }
        )

    out_doc = {
        "id": "placas_historia",
        "mode": "free_guide",
        "title": "Placas de Historia de París (Pelles Starck)",
        "source_catalog": "data/panneaux_histoire_paris_all.json",
        "start_pos": {
            "x": -1021.5,
            "y": 64.0,
            "z": -468.5,
            "yaw": 0.0,
            "pitch": 0.0,
        },
        "proximity_pos": {
            "x": -1021.5,
            "y": 64.0,
            "z": -463.5,
            "radius": 18.0,
        },
        "intro_title": "París · Placas Históricas",
        "intro_subtitle": "Pelles Starck — Testigos y cronistas in situ",
        "initial_stage": "stage_0_explore",
        "stages": stages,
        "stage_targets": stage_targets,
        "npcs": npcs,
    }
    chronicle_path = CHRONICLES_DIR / "placas_historia.json"
    chronicle_path.write_text(json.dumps(out_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[4/4] Crónica libre generada: {chronicle_path} ({len(npcs)} NPCs expertos)")


if __name__ == "__main__":
    main()
