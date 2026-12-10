#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Genera el catálogo multimedia local (fotografías reales HD en PNG + clips de vídeo CC
convertidos a secuencias PNG) para el Visor Histórico integrado de París Monumental
en `sparky-mc` (`paris_notre_dame/media/media_catalog.json`).

Uso:
  python paris_notre_dame/build_paris_media_catalog.py
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

PARIS_DIR = Path(__file__).resolve().parent
MEDIA_DIR = PARIS_DIR / "media"
CATALOG_PATH = MEDIA_DIR / "media_catalog.json"

HEADERS = {"User-Agent": "ParisMonumentalMediaCurator/1.0 (educational museum viewer)"}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _api_get(params: dict[str, str]) -> dict[str, Any]:
    url = f"https://commons.wikimedia.org/w/api.php?{urllib.parse.urlencode(params)}"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1.2 * (attempt + 1))
    return {}


def _download_bytes(url: str) -> bytes:
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=45) as resp:
                return resp.read()
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1.5 * (attempt + 1))
    return b""


def _resolve_commons_file(commons_title: str, thumb_width: int = 1280) -> tuple[str, str]:
    """Devuelve (download_url, credit_str) para un título exacto de Wikimedia Commons."""
    title = commons_title if commons_title.startswith("File:") else f"File:{commons_title}"
    data = _api_get(
        {
            "action": "query",
            "titles": title,
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": str(thumb_width),
            "format": "json",
        }
    )
    pages = list((data.get("query") or {}).get("pages", {}).values())
    if not pages:
        raise RuntimeError(f"Archivo no encontrado en Commons: {title}")
    ii = (pages[0].get("imageinfo") or [{}])[0]
    url = ii.get("thumburl") or ii.get("url")
    if not url:
        raise RuntimeError(f"Sin URL descargable para {title}")
    meta = ii.get("extmetadata") or {}
    lic = (meta.get("LicenseShortName") or {}).get("value", "Wikimedia Commons")
    return url, f"Wikimedia Commons · {lic} ({commons_title})"


def _resolve_commons_search(query: str, thumb_width: int = 1280) -> tuple[str, str]:
    data = _api_get(
        {
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": query,
            "gsrlimit": "8",
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": str(thumb_width),
            "format": "json",
        }
    )
    pages = list((data.get("query") or {}).get("pages", {}).values())
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        if ii.get("mime") in ("image/jpeg", "image/png") and ii.get("width", 0) >= 800:
            url = ii.get("thumburl") or ii.get("url")
            if url:
                meta = ii.get("extmetadata") or {}
                lic = (meta.get("LicenseShortName") or {}).get("value", "Wikimedia Commons")
                title = str(p.get("title", "")).replace("File:", "")
                return url, f"Wikimedia Commons · {lic} ({title})"
    raise RuntimeError(f"Sin resultados válidos en Commons para búsqueda: {query}")


def save_image_png(source: dict[str, str], dest_png: Path, max_dim: int = 1120) -> str:
    dest_png.parent.mkdir(parents=True, exist_ok=True)
    meta_path = dest_png.with_suffix(".meta.json")
    if dest_png.is_file() and dest_png.stat().st_size > 15_000:
        if meta_path.is_file():
            try:
                return json.loads(meta_path.read_text(encoding="utf-8")).get("credit", "Wikimedia Commons")
            except Exception:
                pass
        label = source.get("file") or source.get("search") or dest_png.name
        return f"Wikimedia Commons ({label})"

    if "file" in source:
        try:
            url, credit = _resolve_commons_file(source["file"], thumb_width=1280)
        except Exception:
            if "fallback_file" in source:
                url, credit = _resolve_commons_file(source["fallback_file"], thumb_width=1280)
            else:
                raise
    else:
        url, credit = _resolve_commons_search(source["search"], thumb_width=1280)
    time.sleep(0.6)

    raw = _download_bytes(url)
    with Image.open(io.BytesIO(raw)) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGB")
        w, h = im.size
        if max(w, h) > max_dim:
            scale = max_dim / float(max(w, h))
            im = im.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.Resampling.LANCZOS)
        im.save(dest_png, format="PNG", optimize=True)
    print(f"  [PNG OK] {dest_png.relative_to(MEDIA_DIR)} ({dest_png.stat().st_size // 1024} KB)")
    return credit


def build_video_clip_frames(commons_file: str, clip_dir: Path, start_sec: int = 4, dur_sec: int = 8, fps: int = 10) -> str:
    clip_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(clip_dir.glob("frame_*.png"))
    title_clean = commons_file.replace("File:", "")
    if len(existing) >= dur_sec * fps - 5:
        return f"Wikimedia Commons Video · CC ({title_clean})"

    data = _api_get(
        {
            "action": "query",
            "titles": commons_file if commons_file.startswith("File:") else f"File:{commons_file}",
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "format": "json",
        }
    )
    pages = list((data.get("query") or {}).get("pages", {}).values())
    ii = (pages[0].get("imageinfo") or [{}])[0]
    url = ii.get("url")
    if not url:
        raise RuntimeError(f"No se encontró URL del vídeo {commons_file}")
    meta = ii.get("extmetadata") or {}
    lic = (meta.get("LicenseShortName") or {}).get("value", "Wikimedia Commons")

    tmp_video = clip_dir.parent / "_tmp_clip.webm"
    file_size = int(ii.get("size", 0) or 0)
    print(f"  [Extrayendo clip] {commons_file} ({file_size // (1024 * 1024)} MB)...", flush=True)
    streamed = False
    if file_size > 45 * 1024 * 1024:
        try:
            cmd_stream = [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-user_agent",
                HEADERS["User-Agent"],
                "-ss",
                str(start_sec),
                "-t",
                str(dur_sec),
                "-i",
                url,
                "-vf",
                f"fps={fps},scale=640:360:flags=lanczos",
                str(clip_dir / "frame_%03d.png"),
            ]
            subprocess.run(cmd_stream, check=True, timeout=45)
            if len(list(clip_dir.glob("frame_*.png"))) >= 40:
                streamed = True
        except Exception as exc:
            print(f"  [Streaming fallback -> pan/archivo] {exc}", flush=True)

    if not streamed:
        if file_size > 60 * 1024 * 1024:
            raise RuntimeError(f"Vídeo demasiado grande ({file_size // (1024*1024)} MB) sin streaming HTTP rápido: {commons_file}")
        tmp_video.write_bytes(_download_bytes(url))
        try:
            cmd = [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                str(start_sec),
                "-t",
                str(dur_sec),
                "-i",
                str(tmp_video),
                "-vf",
                f"fps={fps},scale=640:360:flags=lanczos",
                str(clip_dir / "frame_%03d.png"),
            ]
            subprocess.run(cmd, check=True, timeout=60)
        finally:
            if tmp_video.is_file():
                tmp_video.unlink()

    frames = sorted(clip_dir.glob("frame_*.png"))
    print(f"  [CLIP OK] {clip_dir.relative_to(MEDIA_DIR)} -> {len(frames)} fotogramas PNG @ {fps} fps")
    return f"Wikimedia Commons Video · {lic} ({title_clean})"


def build_pan_video_clip_from_photos(photo_paths: list[Path], clip_dir: Path, fps: int = 10, credit_label: str | None = None) -> str:
    """Genera un clip fluido de ~8 s (80 fotogramas @ 10 fps) recorriendo fotos reales HD de Wikimedia Commons."""
    clip_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(clip_dir.glob("frame_*.png"))
    credit_out = credit_label or "Wikimedia Commons · Clip animado sobre fotografías reales"
    if len(existing) >= 75:
        return credit_out

    frames_each = max(20, int(round(80.0 / max(1, len(photo_paths)))))
    part_dirs: list[Path] = []
    for idx, src in enumerate(photo_paths, start=1):
        sub = clip_dir / f"_part{idx}"
        sub.mkdir(parents=True, exist_ok=True)
        vf = (
            "scale=960:540:force_original_aspect_ratio=increase,"
            "crop=960:540,"
            f"zoompan=z='min(1.16,1.0+0.004*on)':d={frames_each}:x='iw/2-(iw/zoom/2)+on*1.2':y='ih/2-(ih/zoom/2)':s=640x360:fps={fps}"
        )
        subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-loop", "1", "-i", str(src), "-vf", vf, "-frames:v", str(frames_each), str(sub / "f_%03d.png")],
            check=True,
        )
        part_dirs.append(sub)

    frame_num = 0
    for sub in part_dirs:
        for f in sorted(sub.glob("f_*.png")):
            frame_num += 1
            f.replace(clip_dir / f"frame_{frame_num:03d}.png")
        sub.rmdir()

    print(f"  [CLIP PAN OK] {clip_dir.relative_to(MEDIA_DIR)} -> {frame_num} fotogramas PNG @ {fps} fps")
    return credit_out


PLAQUE_SPECS: list[dict[str, Any]] = [
    {
        "id": "chatelet",
        "title": "Théâtre du Châtelet",
        "arr": "1er ARR.",
        "location": "1 place du Châtelet (París)",
        "pelle_pos": [-478, 64, -535],
        "youtube_url": "https://www.youtube.com/results?search_query=Place+du+Chatelet+Theatre+du+Chatelet+Paris+walk+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_facade.png",
                "source": {"file": "Théâtre du Châtelet Façade.jpg"},
                "title": "Fachada real del Théâtre du Châtelet (Gabriel Davioud, 1862)",
                "caption": "Pabellones de esquina con medallones escultóricos, pórtico de cinco arcos, logia corintia abierta en el piso noble y tambor superior con óculos bajo la cúpula de zinc.",
                "url": "https://www.youtube.com/results?search_query=Theatre+du+Chatelet+Paris+facade+interior",
            },
            {
                "type": "image",
                "file_out": "photo_02_plaza_aerea.png",
                "source": {"file": "Place du Châtelet tsj.JPG"},
                "title": "Vista aérea real de Place du Châtelet y el Sena",
                "caption": "El Théâtre de la Ville frente al Théâtre du Châtelet, la Fontaine du Palmier en el eje y al otro lado del Pont au Change el Palacio de Justicia y la Conciergerie.",
                "url": "https://www.youtube.com/results?search_query=Place+du+Chatelet+Paris+drone+aerial",
            },
            {
                "type": "image",
                "file_out": "photo_03_victoria.png",
                "source": {"file": "Paris 1er - Place du Châtelet - Fontaine du Palmier - Victoire (Louis-Simon Boizot) 01.jpg"},
                "title": "Victoria alada sobre la Fontaine du Palmier (Louis-Simon Boizot)",
                "caption": "Detalle de la columna de palmera con las victorias napoleónicas y la Victoria dorada sosteniendo coronas de laurel en lo alto de la fuente.",
                "url": "https://www.youtube.com/results?search_query=Fontaine+du+Palmier+Place+du+Chatelet+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_04_pont_change.png",
                "source": {"file": "Le pont au Change, Paris août 2015.jpg"},
                "title": "Pont au Change: tres arcos y monogramas «N» (1858–1860)",
                "caption": "Vista desde la orilla mostrando los tres arcos sobre el Sena, los tajamares redondeados y los medallones imperiales con la «N» de Napoleón III.",
                "url": "https://www.youtube.com/results?search_query=Pont+au+Change+Paris+Seine+walk",
            },
            {
                "type": "image",
                "file_out": "photo_05_plaque.png",
                "source": {"file": "Théâtre du Châtelet IMG 2019.jpg"},
                "title": "Placa oficial «Pelle Starck» en 1 place du Châtelet",
                "caption": "Fotografía de la placa original de la Ciudad de París dedicada al Théâtre du Châtelet, construido para la reforma de Haussmann.",
                "url": "https://www.youtube.com/results?search_query=Theatre+du+Chatelet+Ballets+Russes+Paris",
            },
            {
                "type": "video_frames",
                "dir_out": "clip_01_seine",
                "commons_video": "File:Paris, Seine 181853.webm",
                "fps": 10,
                "title": "Clip real en movimiento: riberas del Sena en el corazón de París",
                "caption": "Vídeo corto en bucle integrado dentro de Minecraft procedente de Wikimedia Commons (CC BY 4.0) para apreciar el entorno real parisiense junto al Sena.",
                "url": "https://www.youtube.com/results?search_query=Paris+Place+du+Chatelet+Seine+walking+tour+4K",
            },
        ],
    },
    {
        "id": "eclairage_public",
        "title": "L'éclairage public au XIXe siècle",
        "arr": "1er ARR.",
        "location": "2 rue Saint-Denis · La Chambre des Notaires de Paris",
        "pelle_pos": [-465, 64, -665],
        "youtube_url": "https://www.youtube.com/results?search_query=Rue+Saint+Denis+Chatelet+Avenue+Victoria+Paris+walk+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_notaires_2025.png",
                "source": {"file": "Bâtiment Chambre Notaires Paris - Paris I (FR75) - 2025-03-08 - 1.jpg"},
                "title": "Fachada actual (2025): La Chambre des Notaires de Paris",
                "caption": "Edificio neoclásico real en el 12 avenue Victoria / 2 rue Saint-Denis, erigido en 1855–1857 por Pellechet y Rohault de Fleury justo al norte de Place du Châtelet.",
                "url": "https://www.youtube.com/results?search_query=Chambre+des+Notaires+de+Paris+Chatelet",
            },
            {
                "type": "image",
                "file_out": "photo_02_notaires_angle.png",
                "source": {"file": "Bâtiment Chambre Notaires Paris - Paris I (FR75) - 2025-03-08 - 2.jpg"},
                "title": "Proa y esquina real de 2 rue Saint-Denis con Avenue Victoria (2025)",
                "caption": "Perspectiva urbana actual en piedra caliza de Lutecia donde se aprecian las tres arcadas, pilastras corintias, frontones y la mansarda de pizarra con sus lucernas.",
                "url": "https://www.youtube.com/results?search_query=Avenue+Victoria+Place+du+Chatelet+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_03_rue_saint_denis_2026.png",
                "source": {"file": "Accès Station Châtelet Métro Paris Rue Saint Denis - Paris I (FR75) - 2026-03-10 - 1.jpg"},
                "title": "Vista actual (2026) de la entrada de la Rue Saint-Denis",
                "caption": "Imagen reciente del arranque de la histórica Rue Saint-Denis junto a Châtelet, antigua vía triunfal real hacia la basílica de Saint-Denis.",
                "url": "https://www.youtube.com/results?search_query=Rue+Saint+Denis+Chatelet+Paris+walk",
            },
            {
                "type": "image",
                "file_out": "photo_04_pelle_starck.png",
                "source": {"file": "Panneau éclairage public XIXe siècle.jpg"},
                "title": "Placa oficial real: «L'éclairage public au XIXe siècle»",
                "caption": "Fotografía auténtica de la placa adosada al zócalo almohadillado del 2 rue Saint-Denis, con el texto completo sobre Lebon, Rivoli 1829, Delphine de Girardin y la electricidad.",
                "url": "https://www.youtube.com/results?search_query=eclairage+public+Paris+XIXe+siecle+candelabre",
            },
            {
                "type": "image",
                "file_out": "photo_05_oudry_1878.png",
                "source": {"file": "Charles Marville, Modéle Oudry, Rue St. Florentin, 1878.jpg"},
                "title": "Candélabre Oudry de gas en París (Charles Marville, 1878)",
                "caption": "Fotografía original de época que muestra el icónico poste de fundición diseñado bajo Haussmann y Alphand, modelo exacto replicado en la acera de Minecraft.",
                "url": "https://www.youtube.com/results?search_query=Charles+Marville+Paris+lampadaires+candelabres",
            },
            {
                "type": "image",
                "file_out": "photo_06_gravure_1857.png",
                "source": {"file": "Chambre des notaires. G.39002(1).jpg"},
                "title": "Grabado de inauguración de La Chambre des Notaires (1857)",
                "caption": "Lámina histórica conservada en el Museo Carnavalet cuando se abrió la Avenue Victoria junto a Place du Châtelet.",
                "url": "https://www.youtube.com/results?search_query=Chambre+des+notaires+Chatelet+Paris",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_notaires_tour",
                "sources": ["photo_01_notaires_2025.png", "photo_03_rue_saint_denis_2026.png"],
                "fps": 10,
                "title": "🎬 Recorrido animado actual: Chambre des Notaires (2025) y Rue Saint-Denis (2026)",
                "caption": "Clip de vídeo corto generado sobre las fotografías actuales en HD para ver al detalle el edificio real y la entrada de la calle sin salir de Minecraft.",
                "url": "https://www.youtube.com/results?search_query=Rue+Saint+Denis+Chatelet+Paris+walk+4K",
            },
            {
                "type": "video_frames",
                "dir_out": "clip_02_saint_denis_archivo",
                "commons_video": "File:Boulevards des Italiens, Saint-Martin et Saint-Denis - AI122536.webm",
                "start_sec": 12,
                "fps": 10,
                "title": "🎬 Cine histórico de archivo: París y el eje Saint-Denis (Archives de la Planète)",
                "caption": "Filmación auténtica de época en París (Dominio Público, Museo Albert-Kahn) de la misma etapa en que la ciudad completaba la electrificación de 1914.",
                "url": "https://www.youtube.com/results?search_query=Paris+1900+boulevard+Saint+Denis+archive",
            },
        ],
    },
    {
        "id": "bouquinistes",
        "title": "Les bouquinistes de la Seine",
        "arr": "1er ARR.",
        "location": "Quai du Louvre, angle pont Neuf",
        "pelle_pos": [-1016, 64, -462],
        "youtube_url": "https://www.youtube.com/results?search_query=Bouquinistes+de+la+Seine+Paris+walk+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_bouquinistes.png",
                "source": {"search": "Bouquinistes de Paris Quai du Louvre OR Quai de Conti"},
                "title": "Los puestos «vert wagon» reales junto al Sena",
                "caption": "Las cajas verdes ancladas al pretil de piedra forman la mayor librería a cielo abierto del mundo, Patrimonio Cultural de la UNESCO junto a las riberas del Sena.",
                "url": "https://www.youtube.com/results?search_query=Bouquinistes+Paris+Seine+UNESCO",
            },
            {
                "type": "image",
                "file_out": "photo_02_plaque.png",
                "source": {"file": "Panneau Les Bouquinistes-Quai du Louvre.jpg"},
                "title": "Placa oficial real en el Quai du Louvre",
                "caption": "Placa «Histoire de Paris» junto al Pont-Neuf recordando la historia de los libreros del Sena desde 1606 y la ordenanza de 1859.",
                "url": "https://www.youtube.com/results?search_query=Bouquinistes+Quai+du+Louvre+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_03_quai_louvre_cajas.png",
                "source": {
                    "file": "Bouquinistes sur le Quai du Louvre (31775744192).jpg",
                    "fallback_file": "Paris 75001 Quai de la Mégisserie Bouquinistes 20160515 (04).jpg",
                },
                "title": "Cajas verdes «vert wagon» abiertas en el Quai du Louvre",
                "caption": "Detalle real de las tapas levantadas, los estantes interiores de libros antiguos y grabados y los cierres metálicos fijados al parapeto.",
                "url": "https://www.youtube.com/results?search_query=Bouquinistes+Quai+du+Louvre+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_04_megisserie_bouquinistes.png",
                "source": {
                    "file": "Paris 75001 Quai de la Mégisserie Bouquinistes 20160515 (01).jpg",
                    "fallback_file": "Paris 75001 Quai de la Mégisserie Bouquinistes 20160515 (05).jpg",
                },
                "title": "Perspectiva de los muelles con puestos frente al Pont-Neuf",
                "caption": "Continuidad de las concesiones municipales (4 cajas contiguas de ~2 m por titular) sobre los parapetos del 1er arrondissement.",
                "url": "https://www.youtube.com/results?search_query=Bouquinistes+Quai+de+la+Megisserie+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_05_bouquinistes_1927.png",
                "source": {"file": "Les bouquinistes, quai Voltaire, 1927, D.4636.jpg"},
                "title": "Fotografía histórica de bouquinistes junto al Sena (1927)",
                "caption": "Archivo del Museo Carnavalet (Dominio Público): lectores hojeando tomos en los parapetos parisienses hace un siglo.",
                "url": "https://www.youtube.com/results?search_query=Histoire+bouquinistes+de+Paris+Carnavalet",
            },
            {
                "type": "image",
                "file_out": "photo_06_dos_placas.png",
                "source": {
                    "file": "Panneaux Pont-Neuf et Bouquinistes Quai du Louvre.jpg",
                    "fallback_file": "Panneau Histoire Paris Bouquinistes Seine Quai Louvre - Paris I (FR75) - 2026-05-30 - 1.jpg",
                },
                "title": "Las dos placas hermanas juntas en la esquina del Pont-Neuf",
                "caption": "En la realidad parisiense, «Les bouquinistes de la Seine» y «Pont-Neuf» conviven a pocos metros en el arranque norte del puente sobre el Quai du Louvre.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Bouquinistes+Pont+Neuf+Paris",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_02_bouquinistes_tour",
                "sources": [
                    "photo_01_bouquinistes.png",
                    "photo_03_quai_louvre_cajas.png",
                    "photo_04_megisserie_bouquinistes.png",
                    "photo_06_dos_placas.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre fotografías reales de los bouquinistes",
                "title": "🎬 Recorrido visual: puestos «vert wagon» y placas del Quai du Louvre",
                "caption": "Clip panorámico de 8 s en HD sobre fotografías reales de las cajas verdes abiertas, libros de ocasión y placas en la esquina del Pont-Neuf.",
                "url": "https://www.youtube.com/results?search_query=Bouquinistes+de+la+Seine+Paris+walk+4K",
            },
            {
                "type": "video_frames",
                "dir_out": "clip_01_pont_neuf",
                "commons_video": "File:Le Pont Neuf, le Palais de Justice, la place de la Concorde et la place de la République - AI83954.webm",
                "start_sec": 4,
                "fps": 10,
                "title": "🎬 Vídeo de archivo: Pont-Neuf, Palais de Justice y los muelles del Sena",
                "caption": "Metraje histórico de dominio público (Archives de la Planète) del Pont-Neuf, el Palais de Justice y la vida junto al Sena.",
                "url": "https://www.youtube.com/results?search_query=Bouquinistes+Pont+Neuf+Paris+walk+4K",
            },
        ],
    },
    {
        "id": "pont_neuf",
        "title": "Le Pont-Neuf",
        "arr": "1er ARR.",
        "location": "Quai du Louvre, angle pont Neuf (París)",
        "pelle_pos": [-1005, 64, -463],
        "youtube_url": "https://www.youtube.com/results?search_query=Pont+Neuf+Paris+walking+tour+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_arcos_panorama.png",
                "source": {"file": "Panorama of the two sections of Pont Neuf spanning the Seine (22445745446).jpg"},
                "title": "Panorama completo de los dos tramos del Pont-Neuf (7 + 5 arcos)",
                "caption": "Vista real de los 12 arcos de medio punto sobre ambos brazos del Sena, unidos en la proa de la Île de la Cité por el terre-plein de Enrique IV.",
                "url": "https://www.youtube.com/results?search_query=Pont+Neuf+Paris+Seine+panorama",
            },
            {
                "type": "image",
                "file_out": "photo_02_pont_neuf_sena.png",
                "source": {
                    "file": "Paris, Pont Neuf -- 2014 -- 1425.jpg",
                    "fallback_file": "Paris, Pont Neuf -- 2014 -- 1430.jpg",
                },
                "title": "Arcos, tajamares semicirculares (demi-lunes) y farolas de 5 brazos",
                "caption": "Detalle constructivo de los balcones semicirculares sobre cada pila, las aceras elevadas (primeros trottoirs de París) y los candelabros históricos.",
                "url": "https://www.youtube.com/results?search_query=Pont+Neuf+demi+lunes+architecture+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_03_mascarons.png",
                "source": {
                    "file": "Mascarons of the Pont Neuf, Paris 3 July 2019.jpg",
                    "fallback_file": "Mascarons of the pont-Neuf, Paris 2007.jpg",
                },
                "title": "Los 381 mascarones tallados bajo la cornisa del Pont-Neuf",
                "caption": "Rostros mitológicos y grotescos atribuidos al taller de Germain Pilon que coronan las ménsulas de piedra caliza a lo largo del puente.",
                "url": "https://www.youtube.com/results?search_query=Mascarons+Pont+Neuf+Paris+Germain+Pilon",
            },
            {
                "type": "image",
                "file_out": "photo_04_plaque_pont_neuf.png",
                "source": {"file": "Panneau Pont-Neuf-Quai du Louvre.jpg"},
                "title": "Placa oficial real: «Pont-Neuf» (Quai du Louvre)",
                "caption": "Placa «Histoire de Paris» junto a la embocadura norte recordando su inicio bajo Enrique III en 1578 y su inauguración por Enrique IV en 1607.",
                "url": "https://www.youtube.com/results?search_query=Pont+Neuf+histoire+Henri+III+Henri+IV",
            },
            {
                "type": "image",
                "file_out": "photo_05_peigne_xviii.png",
                "source": {"file": "Hyacinthe de la Peigne - Ansicht des Pont-Neuf vom Quai de la Mégisserie in Paris - GG 1773 - Kunsthistorisches Museum.jpg"},
                "title": "El Pont-Neuf en el siglo XVIII con la Pompe de la Samaritaine",
                "caption": "Óleo de Hyacinthe de la Peigne (Kunsthistorisches Museum, Dominio Público) mostrando la célebre bomba hidráulica (1608–1813) en el segundo arco norte.",
                "url": "https://www.youtube.com/results?search_query=Pompe+de+la+Samaritaine+Pont+Neuf+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_06_samaritaine_pont_neuf.png",
                "source": {"file": "Le Samaritaine, Paris - Pont Neuf (3761588297).jpg"},
                "title": "Fachada del Pont-Neuf frente a La Samaritaine y la Monnaie",
                "caption": "Perspectiva urbana desde la orilla derecha hacia las demi-lunes y el puente de piedra más antiguo que conserva París.",
                "url": "https://www.youtube.com/results?search_query=Pont+Neuf+La+Samaritaine+Paris",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_pont_neuf_tour",
                "sources": [
                    "photo_01_arcos_panorama.png",
                    "photo_02_pont_neuf_sena.png",
                    "photo_03_mascarons.png",
                    "photo_06_samaritaine_pont_neuf.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre fotografías reales del Pont-Neuf",
                "title": "🎬 Recorrido visual: arcos, demi-lunes y mascarones del Pont-Neuf",
                "caption": "Clip panorámico de 8 s en HD sobre fotografías reales de la arquitectura de Enrique IV, sus balcones semicirculares y sus mascarones.",
                "url": "https://www.youtube.com/results?search_query=Pont+Neuf+Paris+walking+tour+4K",
            },
            {
                "type": "video_frames",
                "shared_dir": "bouquinistes/clip_01_pont_neuf",
                "commons_video": "File:Le Pont Neuf, le Palais de Justice, la place de la Concorde et la place de la République - AI83954.webm",
                "start_sec": 4,
                "fps": 10,
                "title": "🎬 Vídeo de archivo: el Pont-Neuf en 1910–1920 (Archives de la Planète)",
                "caption": "Metraje histórico de dominio público (Museo Albert-Kahn) mostrando el tráfico de época sobre el Pont-Neuf y los muelles de París.",
                "url": "https://www.youtube.com/results?search_query=Pont+Neuf+Paris+archive+1910",
            },
        ],
    },
    {
        "id": "vert_galant",
        "title": "Square du Vert-Galant",
        "arr": "1er ARR.",
        "location": "Punta occidental de la Île de la Cité",
        "pelle_pos": [-1118, 56, -214],
        "youtube_url": "https://www.youtube.com/results?search_query=Square+du+Vert+Galant+Pont+Neuf+Paris+walk+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_vert_galant.png",
                "source": {"search": "Square du Vert-Galant Paris"},
                "title": "La proa de la Île de la Cité y el Square du Vert-Galant",
                "caption": "Jardín abierto en 1884 siete metros por debajo del tablero del Pont-Neuf, sobre los islotes donde en 1314 fue ejecutado Jacques de Molay.",
                "url": "https://www.youtube.com/results?search_query=Square+du+Vert+Galant+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_plaque.png",
                "source": {"file": "Panneau square Vert-Galant.jpg"},
                "title": "Placa oficial real en la entrada del Square",
                "caption": "Placa histórica del 1er arrondissement junto a la bajada desde el Pont-Neuf y la estatua ecuestre de Enrique IV.",
                "url": "https://www.youtube.com/results?search_query=Henri+IV+Pont+Neuf+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_03_saule_pleureur.png",
                "source": {
                    "file": "Paris (75001) Square du Vert-Galant Saule pleureur.jpg",
                    "fallback_file": "Paris 75001 Square du Vert-Galant Salix × sepulcralis 20120715.jpg",
                },
                "title": "El célebre sauce llorón («saule pleureur») en la punta oeste",
                "caption": "Árbol emblemático asomado sobre la confluencia de los dos brazos del Sena mirando hacia el Palacio del Louvre y el Pont des Arts.",
                "url": "https://www.youtube.com/results?search_query=Saule+pleureur+Square+du+Vert+Galant+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_04_square_louvre.png",
                "source": {
                    "file": "Square du Vert-Galant and the Louvre, Paris, France - panoramio.jpg",
                    "fallback_file": "P1170404 Paris Ier square du Vert-Galant rwk.jpg",
                },
                "title": "Vista panorámica de la proa verde hacia el Louvre",
                "caption": "Los paseos ajardinados a ras del río tras la unión artificial de los islotes medievales bajo Enrique IV.",
                "url": "https://www.youtube.com/results?search_query=Square+du+Vert+Galant+Louvre+Seine",
            },
            {
                "type": "image",
                "file_out": "photo_05_statue_henri_iv.png",
                "source": {
                    "file": "Statue équestre Henri IV Pont Neuf Paris 17.jpg",
                    "fallback_file": "Statue of Henri IV in Paris.jpg",
                },
                "title": "Estatua ecuestre en bronce de Enrique IV sobre el Terre-plein",
                "caption": "Obra original de Juan de Bolonia/Tacca (1614) reemplazada en 1818 por Lemot sobre el pedestal que domina el jardín del «Vert-Galant».",
                "url": "https://www.youtube.com/results?search_query=Statue+equestre+Henri+IV+Pont+Neuf+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_06_jacques_de_molay.png",
                "source": {
                    "file": "Jacques de Molay execution site.jpg",
                    "fallback_file": "Rois maudits, pont neuf (10648321933).jpg",
                },
                "title": "Placa conmemorativa templaria: Jacques de Molay (18 de marzo de 1314)",
                "caption": "Placa en la base oeste del Pont-Neuf recordando el suplicio en la hoguera del último Gran Maestre de la Orden del Temple en la antigua Île aux Juifs.",
                "url": "https://www.youtube.com/results?search_query=Jacques+de+Molay+Vert+Galant+Templiers",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_02_vert_galant_tour",
                "sources": [
                    "photo_01_vert_galant.png",
                    "photo_03_saule_pleureur.png",
                    "photo_04_square_louvre.png",
                    "photo_05_statue_henri_iv.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre fotografías reales del Square du Vert-Galant",
                "title": "🎬 Recorrido visual: sauce llorón, jardín y Enrique IV en la proa de la Cité",
                "caption": "Clip panorámico de 8 s en HD por los senderos del Square du Vert-Galant, el sauce llorón del extremo oeste y la estatua de Enrique IV.",
                "url": "https://www.youtube.com/results?search_query=Square+du+Vert+Galant+Pont+Neuf+Paris+walk+4K",
            },
            {
                "type": "video_frames",
                "shared_dir": "bouquinistes/clip_01_pont_neuf",
                "commons_video": "File:Le Pont Neuf, le Palais de Justice, la place de la Concorde et la place de la République - AI83954.webm",
                "start_sec": 4,
                "fps": 10,
                "title": "🎬 Vídeo de archivo: el Pont-Neuf y la proa de la Cité",
                "caption": "Metraje histórico de dominio público (Archives de la Planète) del Pont-Neuf, la proa de la Île de la Cité y el Square du Vert-Galant.",
                "url": "https://www.youtube.com/results?search_query=Square+du+Vert+Galant+Pont+Neuf+Paris+walk+4K",
            },
        ],
    },
    {
        "id": "greve",
        "title": "Place de Grève · Hôtel de Ville",
        "arr": "4e ARR.",
        "location": "Place de l'Hôtel-de-Ville (París)",
        "pelle_pos": [68, 64, -627],
        "youtube_url": "https://www.youtube.com/results?search_query=Hotel+de+Ville+Place+de+Greve+Paris+walk+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_hdv.png",
                "source": {"search": "Hôtel de Ville de Paris"},
                "title": "Ayuntamiento de París y antigua Place de Grève",
                "caption": "Fachada neorrenacentista reconstruida entre 1874 y 1882 tras el incendio de la Comuna sobre el antiguo puerto fluvial que originó la expresión «faire grève».",
                "url": "https://www.youtube.com/results?search_query=Hotel+de+Ville+Paris+Histoire",
            },
            {
                "type": "image",
                "file_out": "photo_02_plaque.png",
                "source": {"file": "Panneau Place de Grève.jpg"},
                "title": "Placa oficial real «Place de Grève»",
                "caption": "Placa situada frente a la Esplanade de la Libération con la crónica del poder municipal desde Étienne Marcel en 1357.",
                "url": "https://www.youtube.com/results?search_query=Place+de+Greve+Paris+histoire",
            },
        ],
    },
    {
        "id": "nesle",
        "title": "La Tour de Nesle",
        "arr": "6e ARR.",
        "location": "Quai de Conti / Institut de France",
        "pelle_pos": [-1352, 64, -91],
        "youtube_url": "https://www.youtube.com/results?search_query=Institut+de+France+Tour+de+Nesle+Paris+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_institut.png",
                "source": {"search": "Institut de France Paris"},
                "title": "El Institut de France sobre el solar de la Tour de Nesle",
                "caption": "Aquí se alzó la gran torre de esquina de la muralla de Felipe Augusto (ca. 1200), demolida en 1663–1665 para edificar el Collège des Quatre-Nations.",
                "url": "https://www.youtube.com/results?search_query=Tour+de+Nesle+Institut+de+France",
            },
            {
                "type": "image",
                "file_out": "photo_02_plaque.png",
                "source": {"file": "Tour de Nesle pelle.png"},
                "title": "Placa oficial real de la Tour de Nesle",
                "caption": "Placa junto al Quai de Conti conmemorando la torre medieval, su cadena defensiva sobre el Sena y el célebre drama de 1314.",
                "url": "https://www.youtube.com/results?search_query=La+Tour+de+Nesle+histoire+Paris",
            },
        ],
    },
]


def main() -> None:
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    out_plaques: list[dict[str, Any]] = []

    for spec in PLAQUE_SPECS:
        pid = spec["id"]
        pdir = MEDIA_DIR / pid
        pdir.mkdir(parents=True, exist_ok=True)
        print(f"=== Procesando galería multimedia: {pid} ({spec['title']}) ===")
        items_out: list[dict[str, Any]] = []
        for item in spec["items"]:
            if item["type"] == "image":
                dest = pdir / item["file_out"]
                credit = save_image_png(item["source"], dest)
                items_out.append(
                    {
                        "type": "image",
                        "title": item["title"],
                        "caption": item["caption"],
                        "credit": credit,
                        "path": str(dest),
                        "url": item.get("url") or spec["youtube_url"],
                    }
                )
            elif item["type"] == "video_frames":
                cdir = (MEDIA_DIR / item["shared_dir"]) if "shared_dir" in item else (pdir / item["dir_out"])
                fps = int(item.get("fps", 10))
                start_sec = int(item.get("start_sec", 4))
                credit = build_video_clip_frames(item["commons_video"], cdir, start_sec=start_sec, fps=fps)
                items_out.append(
                    {
                        "type": "video_frames",
                        "title": item["title"],
                        "caption": item["caption"],
                        "credit": credit,
                        "path": str(cdir),
                        "fps": fps,
                        "url": item.get("url") or spec["youtube_url"],
                    }
                )
            elif item["type"] == "photo_pan_clip":
                cdir = pdir / item["dir_out"]
                fps = int(item.get("fps", 10))
                src_paths = [pdir / fn for fn in item["sources"]]
                credit = build_pan_video_clip_from_photos(src_paths, cdir, fps=fps, credit_label=item.get("pan_credit"))
                items_out.append(
                    {
                        "type": "video_frames",
                        "title": item["title"],
                        "caption": item["caption"],
                        "credit": credit,
                        "path": str(cdir),
                        "fps": fps,
                        "url": item.get("url") or spec["youtube_url"],
                    }
                )
        out_plaques.append(
            {
                "id": pid,
                "title": spec["title"],
                "arr": spec["arr"],
                "location": spec["location"],
                "pelle_pos": spec["pelle_pos"],
                "youtube_url": spec["youtube_url"],
                "items": items_out,
            }
        )

    catalog = {"version": 1, "plaques": out_plaques}
    CATALOG_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"=== CATÁLOGO GUARDADO OK: {CATALOG_PATH} ({len(out_plaques)} placas) ===")


if __name__ == "__main__":
    main()
