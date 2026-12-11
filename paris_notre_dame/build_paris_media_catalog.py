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
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

PARIS_DIR = Path(__file__).resolve().parent
MEDIA_DIR = PARIS_DIR / "media"
CATALOG_PATH = MEDIA_DIR / "media_catalog.json"

HEADERS = {"User-Agent": "ParisMonumentalMediaCurator/1.0 (https://videotutoriales.com/; educational museum viewer)"}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _backoff_seconds(exc: Exception, attempt: int, base: float) -> float:
    if isinstance(exc, urllib.error.HTTPError) and exc.code in (429, 503):
        ra = exc.headers.get("Retry-After") if exc.headers else None
        if ra:
            try:
                return max(float(ra), 3.0)
            except ValueError:
                pass
        return 6.0 * (attempt + 1)
    return base * (attempt + 1)


def _api_get(params: dict[str, str]) -> dict[str, Any]:
    url = f"https://commons.wikimedia.org/w/api.php?{urllib.parse.urlencode(params)}"
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                time.sleep(0.35)
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            if attempt == 5:
                raise
            time.sleep(_backoff_seconds(exc, attempt, 1.5))
    return {}


def _download_bytes(url: str) -> bytes:
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=45) as resp:
                time.sleep(0.5)
                return resp.read()
        except Exception as exc:
            if attempt == 5:
                raise
            time.sleep(_backoff_seconds(exc, attempt, 2.0))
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
    {
        "id": "place_ecole",
        "title": "La Place de l'École",
        "arr": "1er ARR.",
        "location": "Place de l'École / Rue de l'Arbre-Sec",
        "pelle_pos": [-1082, 64, -513],
        "youtube_url": "https://www.youtube.com/results?search_query=Place+de+l+Ecole+Saint+Germain+l+Auxerrois+Paris",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_place_ecole.png",
                "source": {
                    "file": "P1160422 Paris Ier place de l'Ecole rwk.jpg",
                    "fallback_file": "Place de l'Ecole, vue prise du quai de la Mégisserie, 1er arrondissement, Paris. PH486.jpg",
                },
                "title": "La Place de l'École en el corazón de Saint-Germain-l'Auxerrois",
                "caption": "Pequeña plaza histórica entre la Rue de l'Arbre-Sec y el Quai du Louvre que remonta a una escuela parroquial medieval de Saint-Germain.",
                "url": "https://www.youtube.com/results?search_query=Place+de+l+Ecole+Paris+1er",
            },
            {
                "type": "image",
                "file_out": "photo_02_fontaine_bralle.png",
                "source": {
                    "file": "Fontaine de la place de l'école. Paris Musées 20230618185740.jpg",
                    "fallback_file": "La fontaine de la place de l'Ecole démolie en 1855, 1853, D.8021(1704).jpg",
                },
                "title": "La desaparecida Fontaine de Bralle (1806–1855)",
                "caption": "Fuente neoclásica proyectada por François-Jean Bralle en 1806 con frontón clásico y pilón circular, demolida en las obras de 1855.",
                "url": "https://www.youtube.com/results?search_query=Fontaine+place+de+l+Ecole+Bralle+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_03_fontaine_1853.png",
                "source": {
                    "file": "La fontaine de la place de l'Ecole démolie en 1855, 1853, D.8021(1704).jpg",
                    "fallback_file": "Fontaine de la place de l'école. Paris Musées 20230618185740.jpg",
                },
                "title": "Estampa histórica de 1853 antes de su demolición",
                "caption": "Documento de Paris Musées que muestra el volumen exacto de la fuente central rodeada de casas del antiguo París pre-Haussmann.",
                "url": "https://www.youtube.com/results?search_query=Fontaine+place+de+l+Ecole+1853",
            },
            {
                "type": "image",
                "file_out": "photo_04_vue_megisserie.png",
                "source": {
                    "file": "Place de l'Ecole, vue prise du quai de la Mégisserie, 1er arrondissement, Paris. PH486.jpg",
                    "fallback_file": "Place de l'Ecole, vue prise du quai de la Mégisserie, 1er arrondissement, Paris. PH83504.jpg",
                },
                "title": "Perspectiva de la plaza hacia el Quai de la Mégisserie",
                "caption": "Fotografía patrimonial que documenta el trazado en abanico de la Place de l'École mirando hacia las casas ribereñas del Sena.",
                "url": "https://www.youtube.com/results?search_query=Place+de+l+Ecole+Quai+de+la+Megisserie",
            },
            {
                "type": "image",
                "file_out": "photo_05_archive_marville.png",
                "source": {
                    "file": "Place de l'Ecole, vue prise du quai de la Mégisserie, 1er arrondissement, Paris. PH83504.jpg",
                    "fallback_file": "Place de l'Ecole, vue prise du quai de la Mégisserie, 1er arrondissement, Paris. PH486(2).jpg",
                },
                "title": "Archivo fotográfico del siglo XIX (Paris Musées)",
                "caption": "Vista de época sobre el empedrado parisino, farolas urbanas y fachadas de piedra caliza del entorno de la plaza.",
                "url": "https://www.youtube.com/results?search_query=Charles+Marville+Place+de+l+Ecole+Paris",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_place_ecole_tour",
                "sources": [
                    "photo_01_place_ecole.png",
                    "photo_02_fontaine_bralle.png",
                    "photo_03_fontaine_1853.png",
                    "photo_04_vue_megisserie.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons & Paris Musées · Clip panorámico sobre Place de l'École y la Fontaine de Bralle",
                "title": "🎬 Recorrido visual: Place de l'École y la Fontaine de Bralle (1806)",
                "caption": "Clip panorámico en HD combinando la plaza actual, grabados de 1853 de la fuente demolida y fotografías del siglo XIX.",
                "url": "https://www.youtube.com/results?search_query=Place+de+l+Ecole+Fontaine+Paris",
            },
        ],
    },
    {
        "id": "chapelle_saint_eloi",
        "title": "Chapelle Saint-Éloi des Orfèvres",
        "arr": "1er ARR.",
        "location": "Rue des Orfèvres / Rue Jean-Lantier",
        "pelle_pos": [-701, 64, -576],
        "youtube_url": "https://www.youtube.com/results?search_query=Chapelle+Saint+Eloi+des+Orfevres+Paris+1er",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Panneau Chapelle Saint-Éloi des Orfèvres.jpg",
                    "fallback_file": "P1030975 Paris Ier rue des Orfèvres rwk.JPG",
                },
                "title": "Placa oficial real de la Chapelle Saint-Éloi des Orfèvres",
                "caption": "Pelle Starck en el n.º 8 de la Rue des Orfèvres recordando el gremio de los orfebres y su antigua capilla gremial del siglo XVI.",
                "url": "https://www.youtube.com/results?search_query=Chapelle+Saint+Eloi+des+Orfevres+plaque+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_facade_8_orfevres.png",
                "source": {
                    "file": "8 rue des Orfèvres (ancienne chapelle Saint-Éloi).JPG",
                    "fallback_file": "8 rue des Orfèvres (ancienne chapelle Saint-Éloi) (2).JPG",
                },
                "title": "Fachada actual del n.º 8 de la Rue des Orfèvres",
                "caption": "Edificio que conserva vestigios y el emplazamiento de la casa gremial de los Orfebres de París erigida hacia 1550–1566.",
                "url": "https://www.youtube.com/results?search_query=8+rue+des+Orfevres+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_03_portail_orfevres.png",
                "source": {
                    "file": "Porte de l'ancienne chapelle Saint-Éloi.jpg",
                    "fallback_file": "8 rue des Orfèvres (ancienne chapelle Saint-Éloi) (3).JPG",
                },
                "title": "Portada monumental de la antigua capilla gremial",
                "caption": "Detalle del portal tallado y los emblemas vinculados a San Eloy, patrón de los orfebres y plateros de París.",
                "url": "https://www.youtube.com/results?search_query=Porte+chapelle+Saint+Eloi+Orfevres+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_04_plan_turgot.png",
                "source": {
                    "file": "Chapelle Saint-Éloi, rue des Orfèvres (détail du plan de Turgot).jpg",
                    "fallback_file": "8 rue des Orfèvres (ancienne chapelle Saint-Éloi) (2).JPG",
                },
                "title": "La capilla y los patios del gremio en el Plan de Turgot (1739)",
                "caption": "Perspectiva axonométrica del siglo XVIII mostrando la capilla, el patio gremial y la Rue des Orfèvres antes de la Revolución.",
                "url": "https://www.youtube.com/results?search_query=Plan+de+Turgot+Chapelle+Saint+Eloi+Orfevres",
            },
            {
                "type": "image",
                "file_out": "photo_05_rue_orfevres.png",
                "source": {
                    "file": "Angle de la rue des Orfèvres, 1er arrondissement, Paris, PH15703.jpg",
                    "fallback_file": "P1030975 Paris Ier rue des Orfèvres rwk.JPG",
                },
                "title": "Esquina de la Rue des Orfèvres (fotografía patrimonial)",
                "caption": "Tramo estrecho de calle empedrada junto a Saint-Germain-l'Auxerrois donde se concentraban los talleres de orfebrería parisinos.",
                "url": "https://www.youtube.com/results?search_query=Rue+des+Orfevres+Paris+1er+histoire",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_chapelle_tour",
                "sources": [
                    "photo_01_panneau.png",
                    "photo_02_facade_8_orfevres.png",
                    "photo_03_portail_orfevres.png",
                    "photo_05_rue_orfevres.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre la Rue des Orfèvres y la Chapelle Saint-Éloi",
                "title": "🎬 Recorrido visual: Gremio de los Orfebres y n.º 8 Rue des Orfèvres",
                "caption": "Clip panorámico en HD con la placa real, la fachada histórica, el portal renacentista y la perspectiva urbana de la calle.",
                "url": "https://www.youtube.com/results?search_query=Chapelle+Saint+Eloi+des+Orfevres+Paris",
            },
        ],
    },
    {
        "id": "quai_orfevres",
        "title": "Quai des Orfèvres",
        "arr": "1er ARR.",
        "location": "36 Quai des Orfèvres / Palais de Justice",
        "pelle_pos": [-726, 64, -49],
        "youtube_url": "https://www.youtube.com/results?search_query=36+Quai+des+Orfevres+Paris+histoire+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Panneau quai des Orfèvres.jpg",
                    "fallback_file": "Emplacement Panneau quai des Orfèvres 0186.jpg",
                },
                "title": "Placa oficial real del Quai des Orfèvres (1er ARR.)",
                "caption": "Placa histórica del Ayuntamiento de París en el muelle meridional de la Île de la Cité frente al brazo menor del Sena.",
                "url": "https://www.youtube.com/results?search_query=Quai+des+Orfevres+Paris+plaque",
            },
            {
                "type": "image",
                "file_out": "photo_02_36_quai.png",
                "source": {
                    "file": "36 quai des Orfèvres Paris.jpg",
                    "fallback_file": "36 quai des Orfèvres (Paris).jpg",
                },
                "title": "Fachada del célebre «36 Quai des Orfèvres»",
                "caption": "Sede legendaria de la Police Judiciaire desde 1875 hasta 2017, inmortalizada por la labor científica de Alphonse Bertillon y la literatura policial.",
                "url": "https://www.youtube.com/results?search_query=36+Quai+des+Orfevres+Police+Judiciaire",
            },
            {
                "type": "image",
                "file_out": "photo_03_quai_seine.png",
                "source": {
                    "file": "Paris, Quai des Orfèvres riverside -- 2014 -- 1427.jpg",
                    "fallback_file": "36 quai des Orfèvres (Paris).jpg",
                },
                "title": "Perspectiva del Quai des Orfèvres desde el Sena",
                "caption": "Muelle abierto entre 1580 y 1643 donde residieron los orfebres reales antes de la expansión decimonónica del Palacio de Justicia.",
                "url": "https://www.youtube.com/results?search_query=Quai+des+Orfevres+Seine+walk",
            },
            {
                "type": "image",
                "file_out": "photo_04_tour_pointue.png",
                "source": {
                    "file": "La-tour-pointue-36-quai-des-Orfèvres.jpg",
                    "fallback_file": "Paris Ier 34 quai des Orfèvres en 2018.jpg",
                },
                "title": "La torre angular y los tejados de pizarra sobre el muelle",
                "caption": "Silueta neoclásica y tejados de pizarra del ala sur del Palacio de Justicia que albergó los laboratorios de antropometría criminal.",
                "url": "https://www.youtube.com/results?search_query=Tour+pointue+36+quai+des+Orfevres",
            },
            {
                "type": "image",
                "file_out": "photo_05_palais_porte.png",
                "source": {
                    "file": "Palais de Justice, 34 quai des Orfèvres, porte 01.jpg",
                    "fallback_file": "Paris Ier 34 quai des Orfèvres en 2018.jpg",
                },
                "title": "Portón monumental del Palacio de Justicia en el Quai des Orfèvres",
                "caption": "Portón tallado del complejo judicial vecino al n.º 36, testimonio arquitectónico de la transformación urbana bajo el Segundo Imperio.",
                "url": "https://www.youtube.com/results?search_query=Palais+de+Justice+Quai+des+Orfevres",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_quai_orfevres_tour",
                "sources": [
                    "photo_01_panneau.png",
                    "photo_02_36_quai.png",
                    "photo_03_quai_seine.png",
                    "photo_04_tour_pointue.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre el 36 Quai des Orfèvres y la Île de la Cité",
                "title": "🎬 Recorrido visual: el 36 Quai des Orfèvres y la orilla sur de la Cité",
                "caption": "Clip panorámico en HD por la placa real, la fachada de la Police Judiciaire, la ribera del Sena y el complejo del Palacio de Justicia.",
                "url": "https://www.youtube.com/results?search_query=36+Quai+des+Orfèvres+Paris",
            },
        ],
    },
    {
        "id": "saint_eustache",
        "title": "Église Saint-Eustache",
        "arr": "1er ARR.",
        "location": "Rue Rambuteau, angle rue du Jour",
        "pelle_pos": [-1124, 64, -1303],
        "youtube_url": "https://www.youtube.com/results?search_query=Eglise+Saint+Eustache+Paris+architecture+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Panneau Histoire de Paris église Saint-Eustache.jpg",
                    "fallback_file": "CF6244 Paris 1er eglise St Eustache panneau histoire de Paris rwk.jpg",
                },
                "title": "Placa oficial real de l'Église Saint-Eustache (1er ARR.)",
                "caption": "Pelle Starck situada junto al parvis entre Rue Rambuteau y Rue du Jour recordando la historia de la gran basílica de Les Halles.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Saint+Eustache+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_facade_ouest.png",
                "source": {
                    "file": "Eglise Saint-Eustache - Façade ouest - Paris - Médiathèque de l'architecture et du patrimoine - APMH00010228.jpg",
                    "fallback_file": "Église Saint-Eustache Paris 1er 001.JPG",
                },
                "title": "Fachada occidental clásica de Mansart de Jouy (1754–1788)",
                "caption": "Doble columnata dórica y jónica con frontón clásico y torres asimétricas: la torre norte completa con linterna y la torre sur históricamente inacabada.",
                "url": "https://www.youtube.com/results?search_query=Saint+Eustache+facade+ouest+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_03_transept_sud.png",
                "source": {
                    "file": "South façade of Église Saint-Eustache seen from Les Halles, Paris.jpg",
                    "fallback_file": "Saint Eustache et Jardin des Halles Paris P1060104.JPG",
                },
                "title": "Fachada sur del transepto y arbotantes sobre el Jardin Nelson-Mandela",
                "caption": "Gran portal meridional con rosetón calado, hastial apuntado, torrecillas hexagonales de escalera y doble hilera de arbotantes exteriores.",
                "url": "https://www.youtube.com/results?search_query=Saint+Eustache+Les+Halles+Paris+4K",
            },
            {
                "type": "image",
                "file_out": "photo_04_nef_interieur.png",
                "source": {
                    "file": "P1020661 Paris Ier Eglise Saint-Eustache Nef rwk.JPG",
                    "fallback_file": "P1340717 Paris Ier eglise St-Eustache piliers nef rwk.jpg",
                },
                "title": "Nave central y bóvedas gótico-renacentistas (1532–1637)",
                "caption": "Estructura gótica de 33,5 m de altura combinada con pilastras corintias, entablamentos clásicos y grandes ventanales del claristorio.",
                "url": "https://www.youtube.com/results?search_query=Eglise+Saint+Eustache+interieur+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_05_grand_orgue.png",
                "source": {
                    "file": "Great organ Saint-Eustache Paris.jpg",
                    "fallback_file": "Orgue, église Saint-Eustache de Paris.jpg",
                },
                "title": "El Gran Órgano Van den Heuvel (8.000 tubos)",
                "caption": "Uno de los mayores órganos de Francia, alojado bajo el gran arco occidental de la nave central (reconstruido en 1989 sobre la caja histórica).",
                "url": "https://www.youtube.com/results?search_query=Grand+Orgue+Saint+Eustache+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_06_ecoute_parvis.png",
                "source": {
                    "file": "L'Ecoute.JPG",
                    "fallback_file": "Écoute, Paris (15991766519).jpg",
                },
                "title": "Escultura «Écoute» (Henri de Miller, 1986) en el parvis",
                "caption": "Célebre cabeza y mano monumental de piedra caliza frente al crucero sur de Saint-Eustache en el corazón de Les Halles.",
                "url": "https://www.youtube.com/results?search_query=Ecoute+Henri+de+Miller+Saint+Eustache",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_saint_eustache_tour",
                "sources": [
                    "photo_02_facade_ouest.png",
                    "photo_03_transept_sud.png",
                    "photo_04_nef_interieur.png",
                    "photo_05_grand_orgue.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre l'Église Saint-Eustache (façade, transept, nef et grand orgue)",
                "title": "🎬 Recorrido visual: Saint-Eustache, fachada clásica, nave gótica y Gran Órgano",
                "caption": "Clip panorámico en HD recorriendo la fachada occidental de Mansart de Jouy, el transepto sur sobre Les Halles, la nave y los 8.000 tubos del órgano.",
                "url": "https://www.youtube.com/results?search_query=Eglise+Saint+Eustache+Paris+4K",
            },
        ],
    },
    {
        "id": "les_halles",
        "title": "Les Halles",
        "arr": "1er ARR.",
        "location": "Jardin Nelson-Mandela / Canopée des Halles",
        "pelle_pos": [-1162, 64, -1275],
        "youtube_url": "https://www.youtube.com/results?search_query=Canopee+des+Halles+Jardin+Nelson+Mandela+Paris+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Panneau Histoire de Paris Les Halles.jpg",
                    "fallback_file": "Panneau Les Halles.jpg",
                },
                "title": "Placa oficial real «Les Halles» (1er ARR.)",
                "caption": "Pelle Starck situada en el Jardin Nelson-Mandela conmemorando los mercados centrales de París fundados bajo Luis VI y Felipe Augusto.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Les+Halles+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_canopee.png",
                "source": {
                    "file": "Canopée des Halles, Paris (36551928931).jpg",
                    "fallback_file": "Canopée @ Les Halles @ Paris (26073671270).jpg",
                },
                "title": "La Canopée des Halles (Patrick Berger y Jacques Anziutti, 2016)",
                "caption": "Monumental cubierta translúcida de vidrio y acero ocre dorado abierta sobre el gran patio central del Forum des Halles.",
                "url": "https://www.youtube.com/results?search_query=Canopee+des+Halles+Paris+architecture",
            },
            {
                "type": "image",
                "file_out": "photo_03_jardin_mandela.png",
                "source": {
                    "file": "Jardin Nelson Mandela @ Les Halles @ Paris (34536224125).jpg",
                    "fallback_file": "Paris 75001 Jardin Nelson Mandela 20160227.jpg",
                },
                "title": "Jardin Nelson-Mandela entre Saint-Eustache y la Bourse de Commerce",
                "caption": "Paseo verde de cuatro hectáreas inaugurado sobre las antiguas huellas de los pabellones centrales y remodelado junto con la Canopée.",
                "url": "https://www.youtube.com/results?search_query=Jardin+Nelson+Mandela+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_04_pavillons_baltard.png",
                "source": {
                    "file": "Les Halles Centrales, nouvelles Halles de Baltard, 1er arrondissement, Paris. PH10089.jpg",
                    "fallback_file": "Baltard Pavilion 0466.jpg",
                },
                "title": "Los históricos Pavillons de Victor Baltard (1854–1971)",
                "caption": "Doce imponentes pabellones de hierro fundido, zinc y cristal concebidos bajo el Segundo Imperio, llamados por Émile Zola «el vientre de París».",
                "url": "https://www.youtube.com/results?search_query=Pavillons+Baltard+Halles+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_05_archive_matin.png",
                "source": {
                    "file": "(5) PARIS - Les Halles Centrales le matin, CP582.jpg",
                    "fallback_file": "(6) PARIS - Les Halles Centrales le matin, CP581.jpg",
                },
                "title": "Bullicio matinal en las Halles Centrales hacia 1900",
                "caption": "Postal histórica con carretas de hortalizas y los «forts des Halles» abasteciendo a toda la capital antes del traslado a Rungis en 1969.",
                "url": "https://www.youtube.com/results?search_query=Les+Halles+centrales+Paris+1900",
            },
            {
                "type": "image",
                "file_out": "photo_06_archive_fromages.png",
                "source": {
                    "file": "2054. PARIS - Halles Centrales Pavillon XII - Vente en gros des Fromages, CP611.jpg",
                    "fallback_file": "PARIS. - Un coin des Halles centrales. CP587.jpg",
                },
                "title": "Interior del Pavillon XII — Venta al por mayor de quesos",
                "caption": "Archivo de época mostrando la estructura metálica ligera y el bullicio comercial bajo las naves cubiertas de Baltard.",
                "url": "https://www.youtube.com/results?search_query=Le+Ventre+de+Paris+Halles+Baltard",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_les_halles_tour",
                "sources": [
                    "photo_02_canopee.png",
                    "photo_03_jardin_mandela.png",
                    "photo_04_pavillons_baltard.png",
                    "photo_05_archive_matin.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre Les Halles (Canopée, Jardin Nelson-Mandela y Pavillons de Baltard)",
                "title": "🎬 Recorrido visual: de los Pavillons de Baltard (1854) a la Canopée (2016)",
                "caption": "Clip panorámico en HD uniendo la Canopée contemporánea, el Jardin Nelson-Mandela y las fotografías históricas del antiguo mercado central.",
                "url": "https://www.youtube.com/results?search_query=Halles+de+Paris+histoire+4K",
            },
        ],
    },
    {
        "id": "bourse_de_commerce",
        "title": "Bourse de Commerce",
        "arr": "1er ARR.",
        "location": "Rue de Viarmes (Rotonde · Pinault Collection)",
        "pelle_pos": [-1300, 64, -1168],
        "youtube_url": "https://www.youtube.com/results?search_query=Bourse+de+Commerce+Pinault+Collection+Paris+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_facade_viarmes.png",
                "source": {
                    "file": "P1040010 Paris Ier Bourse de Commerce de Paris rwk.JPG",
                    "fallback_file": "Entrée monunmentale de la Bourse de commerce.JPG",
                },
                "title": "Fachada circular y pórtico oeste de la Bourse de Commerce",
                "caption": "Transformada entre 1888 y 1889 por Henri Blondel sobre la antigua Halle au Blé de Rue de Viarmes, frente a la estación actual de la Pinault Collection.",
                "url": "https://www.youtube.com/results?search_query=Bourse+de+Commerce+Paris+architecture",
            },
            {
                "type": "image",
                "file_out": "photo_02_portique_fronton.png",
                "source": {
                    "file": "Paris 1er - Bourse de commerce - Portique - Fronton (Aristide Croisy).jpg",
                    "fallback_file": "Bourse de commerce de Paris façade.jpg",
                },
                "title": "Pórtico corintio y frontón de Aristide Croisy (1889)",
                "caption": "Las cuatro columnas estriadas y el grupo alegórico de la Ciudad de París rodeada por el Comercio y la Abundancia coronan el acceso principal.",
                "url": "https://www.youtube.com/results?search_query=Bourse+de+Commerce+fronton+Aristide+Croisy",
            },
            {
                "type": "image",
                "file_out": "photo_03_rotonde_ando.png",
                "source": {
                    "file": "La Bourse de commerce transformée par Tadao Ando (Paris) (51272095538).jpg",
                    "fallback_file": "La Bourse de commerce transformée par Tadao Ando (Paris) (51271877176).jpg",
                },
                "title": "La rotonda contemporánea de Tadao Ando (2021)",
                "caption": "Cilindro monumental de hormigón arquitectónico de 9 metros de altura insertado bajo la galería histórica para el museo de la Pinault Collection.",
                "url": "https://www.youtube.com/results?search_query=Tadao+Ando+Bourse+de+Commerce+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_04_coupole_fresque.png",
                "source": {
                    "file": "La Bourse de commerce transformée par Tadao Ando (Paris) (51272877155).jpg",
                    "fallback_file": "Coupole de la Bourse de Commerce de Paris.JPG",
                },
                "title": "Gran cúpula acristalada de Bélanger (1811) y fresco panorámico de 1889",
                "caption": "Primera gran bóveda metálica de París en hierro fundido y vidrio rodeada por el friso pintado de 1.400 metros cuadrados sobre el comercio mundial.",
                "url": "https://www.youtube.com/results?search_query=Coupole+Bourse+de+Commerce+fresque+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_05_halle_au_ble_ext.png",
                "source": {
                    "file": "Vue extérieure de la Halle au Blé, Paris Musées 20230618220904.jpg",
                    "fallback_file": "Bourse de commerce - btv1b531987711.jpg",
                },
                "title": "Antigua Halle au Blé (1763–1767) de Nicolas Le Camus de Mézières",
                "caption": "Edificio circular neoclásico concebido bajo Luis XV sobre el solar del antiguo Hôtel de Soissons para almacenar granos y harinas de la capital.",
                "url": "https://www.youtube.com/results?search_query=Halle+au+Ble+Paris+histoire",
            },
            {
                "type": "image",
                "file_out": "photo_06_halle_au_ble_coupole.png",
                "source": {
                    "file": "Vur de la Halle au Blé et de la belle Coupole, Paris Musées 20230619070404.jpg",
                    "fallback_file": "Plan et élévation de la Nouvelle Halle au bled, bâtie par H. le Camus de Meziere, Architecte. Pl. 109, Paris Musées 20230618205203.jpg",
                },
                "title": "La célebre bóveda de la Halle au Blé hacia 1815",
                "caption": "Vista interior histórica tras la reconstrucción incombustible en hierro de François-Joseph Bélanger y François Brunet luego del incendio de 1802.",
                "url": "https://www.youtube.com/results?search_query=Halle+au+Ble+coupole+Belanger+Paris",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_bourse_commerce_tour",
                "sources": [
                    "photo_01_facade_viarmes.png",
                    "photo_02_portique_fronton.png",
                    "photo_03_rotonde_ando.png",
                    "photo_04_coupole_fresque.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre la Bourse de Commerce (fachada, pórtico, cilindro de Tadao Ando y cúpula)",
                "title": "🎬 Recorrido visual: del pórtico neoclásico a la rotonda de Tadao Ando",
                "caption": "Clip panorámico en HD recorriendo el exterior de Henri Blondel, el cilindro de hormigón de Tadao Ando y la cúpula acristalada de 1811.",
                "url": "https://www.youtube.com/results?search_query=Bourse+de+Commerce+Paris+Pinault+Collection+4K",
            },
        ],
    },
    {
        "id": "colonne_astrologique",
        "title": "Colonne Astrologique",
        "arr": "1er ARR.",
        "location": "Rue de Viarmes (Colonne Médicis · Hôtel de Soissons)",
        "pelle_pos": [-1218, 64, -1114],
        "youtube_url": "https://www.youtube.com/results?search_query=Colonne+Medicis+astrologique+Paris+histoire",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau_base.png",
                "source": {
                    "file": "F0480 Paris Ier colonne Medicis rwk.jpg",
                    "fallback_file": "Colonne Medicis (plaque).jpg",
                },
                "title": "Placa oficial y base de la Colonne Astrologique (Médicis)",
                "caption": "Pelle Starck al pie del único vestigio conservado del antiguo palacio de Catalina de Médicis (Hôtel de Soissons) en la Rue de Viarmes.",
                "url": "https://www.youtube.com/results?search_query=Colonne+Medicis+Paris+1er",
            },
            {
                "type": "image",
                "file_out": "photo_02_colonne_ensemble.png",
                "source": {
                    "file": "Paris 1er Bourse de commerce 674.jpg",
                    "fallback_file": "Paris Colonne Médicis 50.JPG",
                },
                "title": "La Colonne Médicis (31 m) adosada a la Bourse de Commerce",
                "caption": "Erigida hacia 1574–1578 por Jean Bullant con 18 acanaladuras dóricas y una escalera helicoidal interior de 147 peldaños hasta el mirador.",
                "url": "https://www.youtube.com/results?search_query=Colonne+Medicis+Jean+Bullant+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_03_fut_chapiteau.png",
                "source": {
                    "file": "Paris Colonne Médicis 52.JPG",
                    "fallback_file": "Paris Colonne Médicis 60442.JPG",
                },
                "title": "Fuste estriado, relieves reales y esfera armilar de la cima",
                "caption": "Detalle del fuste con emblemas de Catalina de Médicis y Enrique II, corona de hierro forjado y jaula astronómica superior.",
                "url": "https://www.youtube.com/results?search_query=Colonne+astrologique+Catherine+de+Medicis",
            },
            {
                "type": "image",
                "file_out": "photo_04_fontaine_base.png",
                "source": {
                    "file": "Fontaine de la Halle aux Blés Paris 4e 005.jpg",
                    "fallback_file": "Paris Colonne Médicis 49.JPG",
                },
                "title": "Fontaine de la Halle aux Blés (1812) adosada al pedestal",
                "caption": "Fuente neoclásica abierta en la base sur de la columna durante el Primer Imperio para abastecer de agua al barrio de Les Halles.",
                "url": "https://www.youtube.com/results?search_query=Fontaine+Colonne+Medicis+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_05_estampe_1849.png",
                "source": {
                    "file": "Rue de Viarmes - Colonne astronomique de l'hôtel de Soissons, halle au Blé, 1849 - estampe - APM (Potémont) - btv1b84576777.jpg",
                    "fallback_file": "Colonne erigée en l'Hôtel de Soifons par Catherine de Medicis, Paris Musées 20230619081811.jpg",
                },
                "title": "Estampa histórica de 1849 — Colonne astronomique et Halle au Blé",
                "caption": "Grabado de Adolphe Martial Potémont (BnF) cuando la columna se alzaba junto a la antigua Halle au Blé y conservaba el reloj solar de Pingré.",
                "url": "https://www.youtube.com/results?search_query=Hotel+de+Soissons+Colonne+Medicis",
            },
            {
                "type": "image",
                "file_out": "photo_06_archive_viarmes.png",
                "source": {
                    "file": "Bourse de Commerce, Colonne Médicis, 1er arrondissement, Paris. PH20656.jpg",
                    "fallback_file": "La colonne de Médicis, 1er arrondissement, Paris, PH61071.jpg",
                },
                "title": "Archivo fotográfico — Rue de Viarmes y Colonne Médicis (hacia 1900)",
                "caption": "Fotografía de archivo (Paris Musées) tras salvarse de la demolición en 1748 gracias a la compra filantrópica de Louis Petit de Bachaumont.",
                "url": "https://www.youtube.com/results?search_query=Bachaumont+Colonne+Medicis+Paris",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_colonne_astrologique_tour",
                "sources": [
                    "photo_01_panneau_base.png",
                    "photo_02_colonne_ensemble.png",
                    "photo_03_fut_chapiteau.png",
                    "photo_05_estampe_1849.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre la Colonne Astrologique / Médicis (Rue de Viarmes)",
                "title": "🎬 Recorrido visual: la columna astrológica de Catalina de Médicis (1575)",
                "caption": "Clip panorámico en HD ascendiendo desde la placa y la fuente imperial hasta la esfera armilar superior y su estampa histórica.",
                "url": "https://www.youtube.com/results?search_query=Colonne+Medicis+Bourse+de+Commerce+Paris+4K",
            },
        ],
    },
    {
        "id": "fontaine_innocents",
        "title": "Fontaine des Innocents",
        "arr": "1er ARR.",
        "location": "Place Joachim-du-Bellay / Angle rue Saint-Denis et rue Berger",
        "pelle_pos": [-522, 64, -1101],
        "youtube_url": "https://www.youtube.com/results?search_query=Fontaine+des+Innocents+Paris+histoire+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Panneau Fontaine des Innocents.jpg",
                    "fallback_file": "Elévation de la fontaine des Innocents, face à la rue Saint-Denis en 1787, actuel 1er arrondissement. D.410.jpg",
                },
                "title": "Placa oficial real «Fontaine des Innocents» (1er ARR.)",
                "caption": "Pelle Starck situada en el ángulo de Rue Saint-Denis y Rue Berger junto al solar original donde en 1549 se erigió la fuente para la entrada de Enrique II.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Fontaine+des+Innocents+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_fontaine_place.png",
                "source": {
                    "file": "Fontaine des Innocents in Paris, 1 May 2016.jpg",
                    "fallback_file": "Paris 1er Fontaine des Innocents 602.jpg",
                },
                "title": "La Fontaine des Innocents en el centro de la Place Joachim-du-Bellay",
                "caption": "Única fuente monumental del Renacimiento parisiense conservada en pie, reconstruida como pabellón cuadrangular aislado en 1788 sobre el antiguo cementerio.",
                "url": "https://www.youtube.com/results?search_query=Place+Joachim+du+Bellay+Fontaine+des+Innocents",
            },
            {
                "type": "image",
                "file_out": "photo_03_pavillon_cascade.png",
                "source": {
                    "file": "Fontaine des Innocents, Paris 28 May 2017 001.jpg",
                    "fallback_file": "Paris 1er Fontaine des Innocents 603.jpg",
                },
                "title": "Arcos corintios, frontones y pirámide de pilas de Davioud (1860)",
                "caption": "Alzado clásico diseñado por Pierre Lescot y ampliado por Augustin Pajou y Gabriel Davioud con seis pilas escalonadas y leones surtidores de agua.",
                "url": "https://www.youtube.com/results?search_query=Fontaine+des+Innocents+Pierre+Lescot",
            },
            {
                "type": "image",
                "file_out": "photo_04_nymphes_goujon.png",
                "source": {
                    "file": "Nymphe et Triton entourés de deux petits génies - Jean Goujon - Musée du Louvre Sculptures MR 1738 ; N 15105 ; MR 1737.jpg",
                    "fallback_file": "Bas-relief de la fontaine des Innocents sculpté par Jean Goujon, D.12659.jpg",
                },
                "title": "Ninfas y tritones — Bajorrelieves originales de Jean Goujon (Louvre)",
                "caption": "Obra maestra del manierismo francés hacia 1549 célebre por sus paños mojados («draperie mouillée») que parecen adherirse al mármol con el agua.",
                "url": "https://www.youtube.com/results?search_query=Jean+Goujon+nymphes+Fontaine+des+Innocents",
            },
            {
                "type": "image",
                "file_out": "photo_05_fontaine_1787.png",
                "source": {
                    "file": "Vues de Paris. La halle et la fontaine des Innocens. sic, Paris Musées 20230619132611.jpg",
                    "fallback_file": "Elévation de la fontaine des Innocents, face à la rue Saint-Denis en 1787, actuel 1er arrondissement. D.410.jpg",
                },
                "title": "El mercado de Les Halles y la fuente trasladada (siglo XVIII–XIX)",
                "caption": "Estampa de época (Paris Musées) tras el cierre del Cimetière des Innocents y la transformación de la explanada en plaza-mercado abierta.",
                "url": "https://www.youtube.com/results?search_query=Fontaine+des+Innocents+1788+Pajou",
            },
            {
                "type": "image",
                "file_out": "photo_06_cimetiere_innocents.png",
                "source": {
                    "file": "Cimetière des Innocents. Vue des charniers Cimetière des Innocents. Paris Musées 20230619081430.jpg",
                    "fallback_file": "Cimetière des Innocents. Paris Musées 20230617231738.jpg",
                },
                "title": "El desaparecido Cimetière des Innocents y sus osarios medievales",
                "caption": "Durante seis siglos fue el mayor cementerio parroquial de París hasta su clausura sanitaria en 1780–1786 y traslado de restos a las Catacumbas.",
                "url": "https://www.youtube.com/results?search_query=Cimetiere+des+Innocents+Paris+Catacombes",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_fontaine_innocents_tour",
                "sources": [
                    "photo_02_fontaine_place.png",
                    "photo_03_pavillon_cascade.png",
                    "photo_04_nymphes_goujon.png",
                    "photo_05_fontaine_1787.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre la Fontaine des Innocents (Place Joachim-du-Bellay, ninfas de Jean Goujon y mercado antiguo)",
                "title": "🎬 Recorrido visual: la Fontaine des Innocents y las ninfas de Jean Goujon",
                "caption": "Clip panorámico en HD por la Place Joachim-du-Bellay, el pabellón renacentista de Pierre Lescot, los bajorrelieves de Goujon y el antiguo mercado.",
                "url": "https://www.youtube.com/results?search_query=Fontaine+des+Innocents+Les+Halles+Paris+4K",
            },
        ],
    },
    {
        "id": "saint_leu_saint_gilles",
        "title": "Église Saint-Leu-Saint-Gilles",
        "arr": "1er ARR.",
        "location": "Rue Saint-Denis, angle rue du Cygne",
        "pelle_pos": [-568, 64, -1506],
        "youtube_url": "https://www.youtube.com/results?search_query=Eglise+Saint+Leu+Saint+Gilles+Paris+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Panneau Église Saint-Leu-Saint-Gilles.jpg",
                    "fallback_file": "Église Saint-Leu-Saint-Gilles Paris.jpg",
                },
                "title": "Placa oficial real «Église Saint-Leu-Saint-Gilles» (1er ARR.)",
                "caption": "Pelle Starck situada en el encuentro de la Rue Saint-Denis y la Rue du Cygne frente a las dos torres de la portada gótica.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Eglise+Saint+Leu+Saint+Gilles+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_facade_ouest.png",
                "source": {
                    "file": "Église Saint-Leu-Saint-Gilles Paris.jpg",
                    "fallback_file": "Porte de l'église Saint-Leu-Saint-Gilles (34243142085).jpg",
                },
                "title": "Fachada occidental de 1320 y torres gemelas sobre Rue Saint-Denis",
                "caption": "Portada gótica flanqueada por dos esbeltos torreones campanario de aguja y gablete calado sobre el antiguo camino real.",
                "url": "https://www.youtube.com/results?search_query=Eglise+Saint+Leu+Saint+Gilles+Rue+Saint+Denis",
            },
            {
                "type": "image",
                "file_out": "photo_03_nef_interieur.png",
                "source": {
                    "file": "Paris, Saint-Leu-Saint-Gilles, Innenansicht (3).jpg",
                    "fallback_file": "Saint Leu-Saint Gilles nave..jpg",
                },
                "title": "Nave gótica y coro elevado sobre la cripta (siglo XVII)",
                "caption": "Alzado de tres naves coronado por el presbiterio sobreelevado hacia 1611 sobre la cripta del Santo Sepulcro y reliquias de Santa Elena.",
                "url": "https://www.youtube.com/results?search_query=Eglise+Saint+Leu+Saint+Gilles+interieur",
            },
            {
                "type": "image",
                "file_out": "photo_04_grand_orgue.png",
                "source": {
                    "file": "Paris, Saint-Leu-Saint-Gilles, Hauptorgel (4).jpg",
                    "fallback_file": "Paris, Saint-Leu-Saint-Gilles, Hauptorgel (2).jpg",
                },
                "title": "El Gran Órgano histórico de François-Henri Clicquot (1788)",
                "caption": "Monumental tribuna occidental con caja de madera tallada del siglo XVIII salvada durante las reformas del Segundo Imperio.",
                "url": "https://www.youtube.com/results?search_query=Grand+orgue+Saint+Leu+Saint+Gilles+Clicquot",
            },
            {
                "type": "image",
                "file_out": "photo_05_vitraux.png",
                "source": {
                    "file": "Stained glass @ Eglise Saint-Leu Saint-Gilles @ Paris (32801429876).jpg",
                    "fallback_file": "Stained glass @ Eglise Saint-Leu Saint-Gilles @ Paris (31999427994).jpg",
                },
                "title": "Vidrieras historiadas de la cabecera y capillas laterales",
                "caption": "Conjunto de ventanales ojivales restaurados en el siglo XIX tras la reorganización espacial de la iglesia.",
                "url": "https://www.youtube.com/results?search_query=Vitraux+Saint+Leu+Saint+Gilles+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_06_chevet_baltard_1858.png",
                "source": {
                    "file": "Saint-Leu chevet de Saint-Leu depuis sa modification. D.8021(1301bis).jpg",
                    "fallback_file": "Le Vieux Paris L'église Saint Leu,1902, D.jpg",
                },
                "title": "El célebre ábside semicircular de Victor Baltard (1858)",
                "caption": "Grabado de archivo mostrando la cabecera remodelada por Baltard tras el trazado del Boulevard de Sébastopol bajo Haussmann.",
                "url": "https://www.youtube.com/results?search_query=Chevet+Saint+Leu+Victor+Baltard+Sebastopol",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_saint_leu_tour",
                "sources": [
                    "photo_02_facade_ouest.png",
                    "photo_03_nef_interieur.png",
                    "photo_04_grand_orgue.png",
                    "photo_06_chevet_baltard_1858.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre l'Église Saint-Leu-Saint-Gilles (fachada oeste, nave, órgano Clicquot y ábside de Baltard)",
                "title": "🎬 Recorrido visual: fachada gótica, órgano Clicquot y ábside de Baltard",
                "caption": "Clip panorámico en HD recorriendo la portada de Rue Saint-Denis, la nave y el presbiterio elevado, el órgano de 1788 y el ábside de 1858.",
                "url": "https://www.youtube.com/results?search_query=Eglise+Saint+Leu+Saint+Gilles+Paris+histoire",
            },
        ],
    },
    {
        "id": "rue_saint_honore",
        "title": "Rue Saint-Honoré",
        "arr": "1er ARR.",
        "location": "65 rue Saint-Honoré / Carrefour des Bourdonnais",
        "pelle_pos": [-942, 64, -974],
        "youtube_url": "https://www.youtube.com/results?search_query=Rue+Saint+Honore+Paris+Croisee+Porte+Saint+Honore+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Panneau Rue Saint-Honoré.jpg",
                    "fallback_file": "95 rue Saint-Honoré, Paris 1er 1.jpg",
                },
                "title": "Placa oficial real «Rue Saint-Honoré» (1er ARR.)",
                "caption": "Pelle Starck situada ante el n.º 65 documentando el antiguo camino de Saint-Ouen, la «Croisée de Paris» bajo Felipe Augusto, las tres Portes Saint-Honoré y sus conventos.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Rue+Saint+Honore+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_perspective_2026.png",
                "source": {
                    "file": "Rue Saint Honoré - Paris I (FR75) - 2026-01-12 - 1.jpg",
                    "fallback_file": "Rue Saint Honoré - Paris I (FR75) - 2026-10-10 - 1.jpg",
                },
                "title": "Perspectiva actual de la Rue Saint-Honoré en el 1er arrondissement",
                "caption": "Prolongación histórica de la Rue de la Ferronnerie entre Les Halles, l'Oratoire du Louvre y la Rue Royale.",
                "url": "https://www.youtube.com/results?search_query=Rue+Saint+Honore+Paris+walk+4K",
            },
            {
                "type": "image",
                "file_out": "photo_03_fachadas_historicas.png",
                "source": {
                    "file": "95 rue Saint-Honoré, Paris 1er 1.jpg",
                    "fallback_file": "235 rue Saint-Honoré, Paris 1er 3.jpg",
                },
                "title": "Arquitectura parisiense histórica de la Rue Saint-Honoré",
                "caption": "Edificios de piedra caliza con balcones de hierro forjado y plantas comerciales centenarias en el entorno de Les Halles.",
                "url": "https://www.youtube.com/results?search_query=Rue+Saint+Honore+Paris+architecture",
            },
            {
                "type": "image",
                "file_out": "photo_04_porte_saint_honore.png",
                "source": {
                    "file": "Le Vieux Paris La Porte Saint Honoré vers 1650, D.jpg",
                    "fallback_file": "Porte Saint-Honoré 17e.jpg",
                },
                "title": "La Porte Saint-Honoré hacia 1650 (Le Vieux Paris)",
                "caption": "Término occidental de la Rue Saint-Honoré desplazado sucesivamente del n.º 111 al n.º 161 en 1380 (Carlos V) y hacia la Rue Royale en 1634 (Luis XIII).",
                "url": "https://www.youtube.com/results?search_query=Porte+Saint+Honore+Paris+histoire",
            },
            {
                "type": "image",
                "file_out": "photo_05_croix_du_trahoir.png",
                "source": {
                    "file": "Le Vieux Paris La Fontaine de la croix du Trahoir, 1907, D.jpg",
                    "fallback_file": "Fontaine Croix Trahoir Paris 1.jpg",
                },
                "title": "Fontaine de la Croix-du-Trahoir (Rue Saint-Honoré)",
                "caption": "Cruce histórico de la Rue Saint-Honoré con la Rue de l'Arbre-Sec, hito clásico de la antigua calzada real.",
                "url": "https://www.youtube.com/results?search_query=Fontaine+Croix+du+Trahoir+Rue+Saint+Honore",
            },
            {
                "type": "image",
                "file_out": "photo_06_couvent_assomption.png",
                "source": {
                    "file": "Cour, couvent des Filles-de-l'Assomption (détruit), 263 rue Saint-Honoré, 1er arrondissement, Paris, PH5022.jpg",
                    "fallback_file": "Élévation du Portail de l'Église de l'Oratoire sur la rue St honoré Par Monsieur Gabriel Premier Architecte du Roy Le 15.e Janvier 1740 - dessin - Gabriel - btv1b103029335.jpg",
                },
                "title": "Convento de las Filles-de-l'Assomption (Rue Saint-Honoré)",
                "caption": "Uno de los grandes conjuntos conventuales jalonando la Rue Saint-Honoré junto al Oratoire, Feuillants, Capucins, Quinze-Vingts y Saint-Honoré.",
                "url": "https://www.youtube.com/results?search_query=Couvent+Filles+de+l+Assomption+Rue+Saint+Honore",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_rue_saint_honore_tour",
                "sources": [
                    "photo_02_perspective_2026.png",
                    "photo_04_porte_saint_honore.png",
                    "photo_05_croix_du_trahoir.png",
                    "photo_06_couvent_assomption.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre la Rue Saint-Honoré (La Croisée de Paris, Portes Saint-Honoré y conventos históricos)",
                "title": "🎬 Recorrido visual: Rue Saint-Honoré, la Croisée de Paris y sus puertas",
                "caption": "Clip panorámico en HD recorriendo el eje de la Rue Saint-Honoré desde Les Halles hasta las sucesivas Portes Saint-Honoré y sus conventos.",
                "url": "https://www.youtube.com/results?search_query=Rue+Saint+Honore+Paris+4K",
            },
        ],
    },
    {
        "id": "rue_ferronnerie",
        "title": "Rue de la Ferronnerie",
        "arr": "1er ARR.",
        "location": "6–11 rue de la Ferronnerie (Maisons des Charniers · Henri IV)",
        "pelle_pos": [-622, 64, -983],
        "youtube_url": "https://www.youtube.com/results?search_query=Rue+de+la+Ferronnerie+Henri+IV+Paris+histoire",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Panneau Rue de la Ferronnerie.jpg",
                    "fallback_file": "Panneau Histoire de Paris, 6 rue de la Ferronnerie, Paris 1er.jpg",
                },
                "title": "Placa oficial real «Rue de la Ferronnerie» (1er ARR.)",
                "caption": "Pelle Starck situada junto al paso abovedado de los Charniers, rememorando el gremio de herreros concedido por San Luis y el magnicidio de Enrique IV en 1610.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Rue+de+la+Ferronnerie+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_rue_arcades.png",
                "source": {
                    "file": "Rue de la Ferronnerie, Paris 7 June 2019.jpg",
                    "fallback_file": "Rue Ferronnerie Paris 1.jpg",
                },
                "title": "Las «Maisons des Charniers des Innocents» de 1669 en la actualidad",
                "caption": "Larga fachada uniforme de piedra caliza con arcadas comerciales y arcos bajos construida bajo Luis XIV tras el ensanche de la calle.",
                "url": "https://www.youtube.com/results?search_query=Maisons+des+Charniers+Rue+de+la+Ferronnerie",
            },
            {
                "type": "image",
                "file_out": "photo_03_medaillon_henri_iv.png",
                "source": {
                    "file": "Plaque assassinat Henri IV par Ravaillac rue de la Ferronnerie à Paris.JPG",
                    "fallback_file": "Plaque assassinat henri4.jpg",
                },
                "title": "Medallón y losa conmemorativa del asesinato de Enrique IV (1610)",
                "caption": "Marca histórica frente al n.º 11 señalando el punto exacto donde François Ravaillac apuñaló mortalmente al rey el 14 de mayo de 1610.",
                "url": "https://www.youtube.com/results?search_query=Assassinat+Henri+IV+Rue+de+la+Ferronnerie",
            },
            {
                "type": "image",
                "file_out": "photo_04_passage_charniers.png",
                "source": {
                    "file": "Rue Sainte Opportune - Paris I (FR75) - 2026-09-04 - 1.jpg",
                    "fallback_file": "Le Vieux Paris L'ancien charnier des Innocents, rue des Innocents, un pignon 3 rue des la Lingerie, 1900, D.jpg",
                },
                "title": "Arcada y pasaje abovedado hacia la Fontaine des Innocents (Charniers)",
                "caption": "Paso peatonal bajo los antiguos arcos de piedra de los Charniers des Innocents que conecta la Rue de la Ferronnerie con la Place Joachim-du-Bellay.",
                "url": "https://www.youtube.com/results?search_query=Rue+Sainte+Opportune+Charniers+Innocents+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_05_assassinat_1610.png",
                "source": {
                    "file": "Assassinat d'Henri IV par Ravaillac 1.jpg",
                    "fallback_file": "Rue de la Ferronnerie. D.6579.jpg",
                },
                "title": "Atentado de François Ravaillac contra Enrique IV (14 de mayo de 1610)",
                "caption": "Escena histórica cuando el carruaje real quedó bloqueado por dos carretas en la estrecha calleja rumbo al Arsenal de Sully.",
                "url": "https://www.youtube.com/results?search_query=Henri+IV+Ravaillac+14+mai+1610",
            },
            {
                "type": "image",
                "file_out": "photo_06_illumination_1745.png",
                "source": {
                    "file": "Vue perspective de l'illumination de la rue de la Ferronnerie du côté de la rue Saint-Honoré, le 8 septembre 1745. G.3564.jpg",
                    "fallback_file": "Rue de la Ferronnerie. D.6579.jpg",
                },
                "title": "Iluminación real de la Rue de la Ferronnerie en 1745 (Paris Musées)",
                "caption": "Grabado del siglo XVIII ya tras la apertura de la galería continua de las arcadas de los Charniers.",
                "url": "https://www.youtube.com/results?search_query=Rue+de+la+Ferronnerie+1745+Paris",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_rue_ferronnerie_tour",
                "sources": [
                    "photo_02_rue_arcades.png",
                    "photo_04_passage_charniers.png",
                    "photo_03_medaillon_henri_iv.png",
                    "photo_06_illumination_1745.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre la Rue de la Ferronnerie (arcadas de 1669, pasaje de los Charniers e iluminación de 1745)",
                "title": "🎬 Recorrido visual: arcadas de los Charniers, pasaje y losa de Enrique IV",
                "caption": "Clip panorámico en HD por la Rue de la Ferronnerie, el pasaje abovedado hacia los Inocentes y la losa del 14 de mayo de 1610.",
                "url": "https://www.youtube.com/results?search_query=Rue+de+la+Ferronnerie+Paris+4K",
            },
        ],
    },
    {
        "id": "caisse_epargne",
        "title": "Caisse d'Épargne de Paris",
        "arr": "1er ARR.",
        "location": "19 rue du Louvre (Hôtel Bullion)",
        "pelle_pos": [-1395, 64, -1447],
        "youtube_url": "https://www.youtube.com/results?search_query=Caisse+d+Epargne+Paris+19+rue+du+Louvre+histoire",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "F6126 Paris 1er rue du Louvre panneau Histoire de Paris rwk.jpg",
                    "fallback_file": "Caisse d'épargne et de prévoyance de Paris.JPG",
                },
                "title": "Placa oficial real «Caisse d'Épargne de Paris» (1er ARR.)",
                "caption": "Pelle Starck situada en el 19 rue du Louvre rememorando el nacimiento del primer banco de ahorro popular francés en 1818.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Caisse+d+Epargne+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_facade_louvre.png",
                "source": {
                    "file": "2013 Caisse d'Epargne de Paris.jpg",
                    "fallback_file": "Caisse d'épargne et de prévoyance de Paris.JPG",
                },
                "title": "Fachada monumental sobre el 19 rue du Louvre",
                "caption": "Alzado clásico y monumental de la sede histórica de la Caisse d'Épargne et de Prévoyance de Paris en el corazón del 1er arrondissement.",
                "url": "https://www.youtube.com/results?search_query=19+rue+du+Louvre+Caisse+d+Epargne",
            },
            {
                "type": "image",
                "file_out": "photo_03_portail_coq_heron.png",
                "source": {
                    "file": "Caisse d'Épargne in Paris (8183408701).jpg",
                    "fallback_file": "Hôtel Bullion Paris 1.jpg",
                },
                "title": "Portada histórica e inscripción de la Caisse d'Épargne",
                "caption": "Acceso histórico de ahorradores junto a la Rue Coq-Héron y el edificio central del Louvre.",
                "url": "https://www.youtube.com/results?search_query=Caisse+d+Epargne+rue+Coq+Heron",
            },
            {
                "type": "image",
                "file_out": "photo_04_hotel_bullion.png",
                "source": {
                    "file": "Hôtel Bullion Paris 1.jpg",
                    "fallback_file": "Hôtel Bullion Paris 2.jpg",
                },
                "title": "Antiguo Hôtel Bullion (sede original desde 1844)",
                "caption": "Palacete del siglo XVII adquirido por la institución tras su expansión desde la Rue du Bouloi y la Rue Coq-Héron.",
                "url": "https://www.youtube.com/results?search_query=Hotel+Bullion+Paris+histoire",
            },
            {
                "type": "image",
                "file_out": "photo_05_cour_bullion.png",
                "source": {
                    "file": "P1200666 Paris Ier hotel Bullion rwk.jpg",
                    "fallback_file": "P1200667 Paris Ier hotel Bullion rwk.jpg",
                },
                "title": "Patio interior del conjunto Hôtel Bullion / Caisse d'Épargne",
                "caption": "Restos y volúmenes interiores del antiguo hotel particular integrado en la sede bancaria de Les Halles.",
                "url": "https://www.youtube.com/results?search_query=Hotel+Bullion+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_06_foule_1914.png",
                "source": {
                    "file": "29-7-14, crise austro-bulgare (i.e. serbe, la foule devant la Caisse d'épargne et de prévoyance de Paris) - btv1b6931041x.jpg",
                    "fallback_file": "Eerste Wereldoorlog Mobilisatie, oorlogsverklaring Grote groep mensen bij het hoofdbureau van, SFA022801437.jpg",
                },
                "title": "Multitud ante la Caisse d'Épargne en julio de 1914 (BnF)",
                "caption": "Fotografía de prensa del 29 de julio de 1914 mostrando las colas de ahorradores en vísperas de la Primera Guerra Mundial.",
                "url": "https://www.youtube.com/results?search_query=Caisse+d+Epargne+Paris+1914",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_caisse_epargne_tour",
                "sources": [
                    "photo_02_facade_louvre.png",
                    "photo_03_portail_coq_heron.png",
                    "photo_04_hotel_bullion.png",
                    "photo_06_foule_1914.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre la Caisse d'Épargne de Paris (fachada 19 rue du Louvre, Hôtel Bullion y archivo BnF 1914)",
                "title": "🎬 Recorrido visual: Caisse d'Épargne de Paris y Hôtel Bullion",
                "caption": "Clip panorámico en HD recorriendo el edificio del 19 rue du Louvre, el Hôtel Bullion y la multitud de julio de 1914.",
                "url": "https://www.youtube.com/results?search_query=Caisse+d+Epargne+de+Paris+histoire",
            },
        ],
    },
    {
        "id": "galerie_vero_dodat",
        "title": "Galerie Véro-Dodat",
        "arr": "1er ARR.",
        "location": "2 rue du Bouloi / 19 rue Jean-Jacques-Rousseau",
        "pelle_pos": [-1565, 64, -1058],
        "youtube_url": "https://www.youtube.com/results?search_query=Galerie+Vero+Dodat+Paris+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Panneau Véro Dodat.jpg",
                    "fallback_file": "Entrée galerie Véro-Dodat.JPG",
                },
                "title": "Placa oficial real «Galerie Véro-Dodat» (1er ARR.)",
                "caption": "Pelle Starck situada ante la entrada del célebre pasaje cubierto inaugurado en 1826 en París.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Galerie+Vero+Dodat+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_galerie_interieur.png",
                "source": {
                    "file": "Galerie Véro-Dodat 01.jpg",
                    "fallback_file": "Galerie Véro-Dodat (49565223427).jpg",
                },
                "title": "Perspectiva interior neoclásica de la Galerie Véro-Dodat",
                "caption": "Escaparates simétricos con columnas de mármol, entablamentos de latón y faroles de globo.",
                "url": "https://www.youtube.com/results?search_query=Galerie+Vero+Dodat+Paris+architecture",
            },
            {
                "type": "image",
                "file_out": "photo_03_perspective_damier.png",
                "source": {
                    "file": "Galerie Véro-Dodat (49565223427).jpg",
                    "fallback_file": "Galerie Vero-Dodat, 16 May 2013.jpg",
                },
                "title": "Suelo de damero en mármol y cubierta acristalada con casetones",
                "caption": "El célebre pavimento ajedrezado en blanco y negro que corrige visualmente la estrechez del pasaje cubierto.",
                "url": "https://www.youtube.com/results?search_query=Galerie+Vero+Dodat+interieur",
            },
            {
                "type": "image",
                "file_out": "photo_04_entree_portail.png",
                "source": {
                    "file": "Entrée galerie Véro-Dodat.JPG",
                    "fallback_file": "Galerie Véro-Dodat 03.jpg",
                },
                "title": "Portada neoclásica desde Rue Jean-Jacques-Rousseau / Rue du Bouloi",
                "caption": "Acceso columnado abierto entre el Palais-Royal y Les Halles bajo las viviendas superiores.",
                "url": "https://www.youtube.com/results?search_query=Galerie+Vero+Dodat+entree",
            },
            {
                "type": "image",
                "file_out": "photo_05_dessin_historique.png",
                "source": {
                    "file": "Passages R. D. passage Véro-Dodat. Rue J. J. Rousseau n°. D.8021(1172ter)(2).jpg",
                    "fallback_file": "Passages R. D. passage Véro-Dodat. Rue du bouloi n°. D.8021(1173ter)(2).jpg",
                },
                "title": "Alzado histórico del Passage Véro-Dodat (Paris Musées)",
                "caption": "Dibujo documental del siglo XIX mostrando la entrada sobre la Rue Jean-Jacques-Rousseau.",
                "url": "https://www.youtube.com/results?search_query=Passage+Vero+Dodat+Paris+Musees",
            },
            {
                "type": "image",
                "file_out": "photo_06_aubert_litho.png",
                "source": {
                    "file": "Ménagerie lithographique d'Aubert, galerie Véro Dodat. G.17688.jpg",
                    "fallback_file": "Bijouterie-horlogerie Frinault Aux petits ruisseaux 18, galerie Véro-Dodat à Paris, XIXe siècle, NJ11898.jpg",
                },
                "title": "Estampa satírica de la tienda de Aubert en la galería (Carnavalet)",
                "caption": "La célebre casa editorial y de litografías de Gabriel Aubert, donde brillaron caricaturas de Daumier y Philipon.",
                "url": "https://www.youtube.com/results?search_query=Maison+Aubert+Galerie+Vero+Dodat",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_galerie_vero_dodat_tour",
                "sources": [
                    "photo_02_galerie_interieur.png",
                    "photo_03_perspective_damier.png",
                    "photo_04_entree_portail.png",
                    "photo_06_aubert_litho.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre la Galerie Véro-Dodat (damero neoclásico, portadas y Maison Aubert)",
                "title": "🎬 Recorrido visual: la Galerie Véro-Dodat (1826)",
                "caption": "Clip panorámico en HD por uno de los pasajes cubiertos mejor conservados de París, entre 1826 y la tienda de Aubert.",
                "url": "https://www.youtube.com/results?search_query=Galerie+Vero+Dodat+Paris+4K",
            },
        ],
    },
    {
        "id": "oratoire_du_louvre",
        "title": "Oratoire du Louvre",
        "arr": "1er ARR.",
        "location": "147 rue Saint-Honoré / Rue de Rivoli",
        "pelle_pos": [-1460, 64, -897],
        "youtube_url": "https://www.youtube.com/results?search_query=Oratoire+du+Louvre+Paris+Coligny+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Oratoire du Louvre.jpg",
                    "fallback_file": "Oratoire du Louvre 1.jpg",
                },
                "title": "Placa oficial real «Oratoire du Louvre» (1er ARR.)",
                "caption": "Pelle Starck situada ante la fachada norte de Rue Saint-Honoré repasando su paso de capilla real católica a templo reformado.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Oratoire+du+Louvre+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_portique_honore.png",
                "source": {
                    "file": "Temple Protestant de l'Oratoire du Louvre (27672600103).jpg",
                    "fallback_file": "Oratoire du Louvre 1.jpg",
                },
                "title": "Pórtico corintio sobre la Rue Saint-Honoré (1745)",
                "caption": "Gran fachada monumental clásica diseñada por Jacques Lemercier y culminada por Pierre Caqué en 1745.",
                "url": "https://www.youtube.com/results?search_query=Oratoire+du+Louvre+Rue+Saint+Honore",
            },
            {
                "type": "image",
                "file_out": "photo_03_nef_orgue.png",
                "source": {
                    "file": "Nef Oratoire du Louvre orgue.jpg",
                    "fallback_file": "Oratoire Louvre - pipe organs.jpg",
                },
                "title": "Nave monumental abovedada y gran órgano del Oratoire",
                "caption": "Vista interior de las pilastras corintias, la bóveda casetonada y el célebre órgano de tubos.",
                "url": "https://www.youtube.com/results?search_query=Oratoire+du+Louvre+orgue+interieur",
            },
            {
                "type": "image",
                "file_out": "photo_04_monument_coligny.png",
                "source": {
                    "file": "Paris - Monument Gaspard de Coligny de Chatillon (32510571772).jpg",
                    "fallback_file": "P1260843 Paris Ier statue Coligny rwk.jpg",
                },
                "title": "Monumento al almirante Gaspard de Coligny (Rue de Rivoli)",
                "caption": "Conjunto escultórico de Gustave Crauk (1889) adosado al ábside sur del templo frente al Palacio del Louvre.",
                "url": "https://www.youtube.com/results?search_query=Monument+Gaspard+de+Coligny+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_05_coligny_archive.png",
                "source": {
                    "file": "Monument voor Gaspard de Coligny te Parijs PARIS. MONUMENT DE COLIGNY. L. L. (titel op object), RP-F-00-2770.jpg",
                    "fallback_file": "Gustave Crauck - Gaspard de Coligny detail.JPG",
                },
                "title": "Archivo histórico del monumento a Coligny (c. 1900)",
                "caption": "Fotografía patrimonial de la estatua del líder hugonote abatido en la Noche de San Bartolomé de 1572.",
                "url": "https://www.youtube.com/results?search_query=Statue+Gaspard+de+Coligny+1889",
            },
            {
                "type": "image",
                "file_out": "photo_06_gravure_marot.png",
                "source": {
                    "file": "Oratoire Louvre Jean Marot.jpg",
                    "fallback_file": "P1190920 Paris Ier eglise Oratoire rwk.jpg",
                },
                "title": "Alzado de la iglesia del Oratoire por Jean Marot (siglo XVII)",
                "caption": "Grabado clásico del proyecto barroco de Jacques Lemercier como capilla real del Louvre.",
                "url": "https://www.youtube.com/results?search_query=Oratoire+du+Louvre+Lemercier+Marot",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_oratoire_du_louvre_tour",
                "sources": [
                    "photo_02_portique_honore.png",
                    "photo_03_nef_orgue.png",
                    "photo_04_monument_coligny.png",
                    "photo_06_gravure_marot.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre el Oratoire du Louvre (pórtico de 1745, nave con órgano y Monumento a Coligny)",
                "title": "🎬 Recorrido visual: Oratoire du Louvre y Monumento a Coligny",
                "caption": "Clip panorámico en HD del gran templo reformado entre la Rue Saint-Honoré y la Rue de Rivoli frente al Louvre.",
                "url": "https://www.youtube.com/results?search_query=Oratoire+du+Louvre+Paris+4K",
            },
        ],
    },
    {
        "id": "hospice_quinze_vingts",
        "title": "Hospice des Quinze-Vingts",
        "arr": "1er ARR.",
        "location": "159 rue Saint-Honoré / Place André-Malraux",
        "pelle_pos": [-2045, 64, -887],
        "youtube_url": "https://www.youtube.com/results?search_query=Hospice+Quinze+Vingts+Rue+Saint+Honore+Paris+histoire",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Panneau histoire hopital quinze vingt.jpg",
                    "fallback_file": "Ancienne inscription, hôpital des Quinze-Vingt.jpg",
                },
                "title": "Placa oficial real «Hospice des Quinze-Vingts» (1er ARR.)",
                "caption": "Pelle Starck ante el 159 rue Saint-Honoré evocando el hospicio fundado por San Luis para 300 ciegos parisienses.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Hospice+Quinze+Vingts+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_emplacement.png",
                "source": {
                    "file": "Emplacement panneau Hospice des Quinze-Vingts 0173.jpg",
                    "fallback_file": "Paris 1er Place André-Malraux 464.jpg",
                },
                "title": "Emplazamiento actual junto a Place André-Malraux y Rue Saint-Honoré",
                "caption": "Entorno actual donde se alzaba el histórico cuadrilátero hospitalario hasta su traslado en 1779.",
                "url": "https://www.youtube.com/results?search_query=Place+Andre+Malraux+Paris+4K",
            },
            {
                "type": "image",
                "file_out": "photo_03_place_malraux.png",
                "source": {
                    "file": "Paris 1er Place André-Malraux 464.jpg",
                    "fallback_file": "P1000407 Pais Ier Place Andre Malraux reductwk.JPG",
                },
                "title": "Place André-Malraux ante la Comédie-Française y Avenue de l'Opéra",
                "caption": "Gran cruce urbano del Palais-Royal surgido sobre los solares del antiguo recinto de los Quinze-Vingts.",
                "url": "https://www.youtube.com/results?search_query=Place+Andre+Malraux+Comedie+Francaise",
            },
            {
                "type": "image",
                "file_out": "photo_04_fontaine_malraux.png",
                "source": {
                    "file": "Fountain - Place André Malraux, Paris.JPG",
                    "fallback_file": "Vélib', Place André-Malraux, Paris 2012.jpg",
                },
                "title": "Fuente monumental de Gabriel Davioud en Place André-Malraux",
                "caption": "Obra escultórica decimonónica presidiendo el antiguo Théâtre-Français frente a la Rue Saint-Honoré.",
                "url": "https://www.youtube.com/results?search_query=Fontaine+Place+Andre+Malraux+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_05_plan_turgot.png",
                "source": {
                    "file": "Turgot map of Paris, sheet 16 - Norman B. Leventhal Map Center.jpg",
                    "fallback_file": "Turgot map of Paris, sheet 10 - Norman B. Leventhal Map Center.jpg",
                },
                "title": "Enclave de los Quinze-Vingts en el Plan de Turgot (1739)",
                "caption": "Vista axonométrica histórica del recinto hospitalario murado antes de la reforma de Luis XVI.",
                "url": "https://www.youtube.com/results?search_query=Plan+de+Turgot+Quinze+Vingts+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_06_inscription_historique.png",
                "source": {
                    "file": "Ancienne inscription, hôpital des Quinze-Vingt.jpg",
                    "fallback_file": "2003.11.27 Photo02 043 Paris XII Hopital des Quinze-Vingt reductwk.jpg",
                },
                "title": "Antigua inscripción conmemorativa del Hôpital des Quinze-Vingts",
                "caption": "Memoria epigráfica del hospicio fundado hacia 1260 bajo Luis IX (San Luis).",
                "url": "https://www.youtube.com/results?search_query=Hopital+Quinze+Vingts+Saint+Louis+histoire",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_quinze_vingts_tour",
                "sources": [
                    "photo_02_emplacement.png",
                    "photo_03_place_malraux.png",
                    "photo_04_fontaine_malraux.png",
                    "photo_05_plan_turgot.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre el Hospice des Quinze-Vingts y Place André-Malraux",
                "title": "🎬 Recorrido visual: Hospice des Quinze-Vingts y Place André-Malraux",
                "caption": "Clip panorámico en HD entre el emplazamiento de 1260 en Rue Saint-Honoré, el Plan de Turgot y Place André-Malraux.",
                "url": "https://www.youtube.com/results?search_query=Hospice+Quinze+Vingts+Paris",
            },
        ],
    },
    {
        "id": "banque_de_france",
        "title": "Banque de France",
        "arr": "1er ARR.",
        "location": "31 rue Croix-des-Petits-Champs (Hôtel de Toulouse)",
        "pelle_pos": [-1622, 64, -1260],
        "youtube_url": "https://www.youtube.com/results?search_query=Banque+de+France+Hotel+de+Toulouse+Galerie+Doree+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Banque de France.jpg",
                    "fallback_file": "Hôtel de Toulouse, Banque de France, Paris 18 September 2016.jpg",
                },
                "title": "Placa oficial real «Banque de France» (1er ARR.)",
                "caption": "Pelle Starck situada ante el histórico Hôtel de Toulouse en la Rue Croix-des-Petits-Champs.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Banque+de+France+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_facade_toulouse.png",
                "source": {
                    "file": "Hôtel de Toulouse, Banque de France, Paris 18 September 2016.jpg",
                    "fallback_file": "Hôtel de Toulouse, Paris 1e, West View 140131 1.jpg",
                },
                "title": "Portada monumental del Hôtel de Toulouse (Banque de France)",
                "caption": "Gran puerta noble con arco clásico en piedra caliza construida originalmente por François Mansart en 1635.",
                "url": "https://www.youtube.com/results?search_query=Hotel+de+Toulouse+Banque+de+France",
            },
            {
                "type": "image",
                "file_out": "photo_03_fachada_rue_croix.png",
                "source": {
                    "file": "Hôtel de Toulouse @ Banque de France @ Paris (29732461976).jpg",
                    "fallback_file": "Hôtel de Toulouse @ Banque de France @ Paris (29475955920).jpg",
                },
                "title": "Alzado sobre Rue Croix-des-Petits-Champs y Rue de la Vrillière",
                "caption": "Conjunto palaciego sede central del banco emisor francés desde 1811.",
                "url": "https://www.youtube.com/results?search_query=Rue+de+la+Vrilliere+Banque+de+France",
            },
            {
                "type": "image",
                "file_out": "photo_04_cour_honneur.png",
                "source": {
                    "file": "Hôtel de Toulouse, Paris 1e, West View 140131 1.jpg",
                    "fallback_file": "Hôtel de Toulouse @ Banque de France @ Paris (29768317985).jpg",
                },
                "title": "Fachada oeste del palacete del Conde de Toulouse",
                "caption": "Obra maestra de la arquitectura aristocrática del siglo XVII remodelada por Robert de Cotte para el conde de Toulouse.",
                "url": "https://www.youtube.com/results?search_query=Mansart+Hotel+de+Toulouse+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_05_galerie_doree.png",
                "source": {
                    "file": "Galerie Dorée @ Hôtel de Toulouse @ Banque de France @ Paris (29656122512).jpg",
                    "fallback_file": "Galerie Dorée @ Hôtel de Toulouse @ Banque de France @ Paris (29685996031).jpg",
                },
                "title": "La célebre «Galerie Dorée» de la Banque de France",
                "caption": "Suntuosa galería barroca de 40 metros decorada con estucos dorados, espejos y bóveda pintada por François Perrier.",
                "url": "https://www.youtube.com/results?search_query=Galerie+Doree+Banque+de+France+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_06_galerie_doree_detail.png",
                "source": {
                    "file": "Galerie Dorée @ Hôtel de Toulouse @ Banque de France @ Paris (29686082591).jpg",
                    "fallback_file": "Galerie Dorée @ Hôtel de Toulouse @ Banque de France @ Paris (29476110440).jpg",
                },
                "title": "Detalle dorado y bóveda pintada de la Galerie Dorée",
                "caption": "Joya decorativa del siglo XVIII preservada intacta en el interior de la sede central de la Banque de France.",
                "url": "https://www.youtube.com/results?search_query=Galerie+Doree+Hotel+de+Toulouse+Paris",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_banque_de_france_tour",
                "sources": [
                    "photo_02_facade_toulouse.png",
                    "photo_03_fachada_rue_croix.png",
                    "photo_05_galerie_doree.png",
                    "photo_06_galerie_doree_detail.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre el Hôtel de Toulouse / Banque de France y su Galerie Dorée",
                "title": "🎬 Recorrido visual: Banque de France y la Galerie Dorée",
                "caption": "Clip panorámico en HD del Hôtel de Toulouse en Rue Croix-des-Petits-Champs hasta la fastuosa Galerie Dorée.",
                "url": "https://www.youtube.com/results?search_query=Banque+de+France+Paris+4K",
            },
        ],
    },
    {
        "id": "hotel_lully",
        "title": "Hôtel Lully",
        "arr": "1er ARR.",
        "location": "45 rue des Petits-Champs / angle rue Sainte-Anne",
        "pelle_pos": [-2237, 64, -1466],
        "youtube_url": "https://www.youtube.com/results?search_query=Hotel+Lully+45+rue+des+Petits+Champs+Paris",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Hôtel Lully. Plaque.JPG",
                    "fallback_file": "Hôtel Lully, Paris.JPG",
                },
                "title": "Placa oficial e inscripción histórica «Hôtel Lully» (1er ARR.)",
                "caption": "Conmemoración en el ángulo de Rue des Petits-Champs y Rue Sainte-Anne de la residencia del célebre compositor de Luis XIV.",
                "url": "https://www.youtube.com/results?search_query=Hotel+Lully+Paris+plaque",
            },
            {
                "type": "image",
                "file_out": "photo_02_facade_coin.png",
                "source": {
                    "file": "Hôtel Lully, Paris.JPG",
                    "fallback_file": "Hôtel Lully. View from the west.JPG",
                },
                "title": "Alzado esquinero del Hôtel Lully (1671) en 45 rue des Petits-Champs",
                "caption": "Palacete de piedra caliza con pilastras corintias colosales proyectado por Daniel Gittard para Jean-Baptiste Lully.",
                "url": "https://www.youtube.com/results?search_query=Hotel+Lully+Daniel+Gittard+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_03_vue_ouest.png",
                "source": {
                    "file": "Hôtel Lully. View from the west.JPG",
                    "fallback_file": "Hôtel Lully, Paris.JPG",
                },
                "title": "Perspectiva occidental sobre la Rue des Petits-Champs",
                "caption": "Ritmo clásico del orden gigante del Gran Siglo con buhardillas sobre mansarda de pizarra.",
                "url": "https://www.youtube.com/results?search_query=Rue+des+Petits+Champs+Hotel+Lully",
            },
            {
                "type": "image",
                "file_out": "photo_04_mascaron_fenetre.png",
                "source": {
                    "file": "Hôtel Lully. Macaroon and window.JPG",
                    "fallback_file": "Hôtel Lully, Paris.JPG",
                },
                "title": "Mascarones musicales y emblemas esculpidos en las ventanas",
                "caption": "Relieves barrocos con rostros e instrumentos sobre los dinteles, testimonio directo del genio musical de Lully.",
                "url": "https://www.youtube.com/results?search_query=Hotel+Lully+mascarons+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_05_plaque_sainte_anne.png",
                "source": {
                    "file": "Hôtel Lully. Plaque 2.jpg",
                    "fallback_file": "Hôtel Lully. Plaque.JPG",
                },
                "title": "Segunda inscripción lapidaria del Hôtel Lully en Rue Sainte-Anne",
                "caption": "Placa patrimonial en el flanco de la propiedad erigida gracias a los derechos reales de la Académie Royale de Musique.",
                "url": "https://www.youtube.com/results?search_query=Hotel+Lully+rue+Sainte+Anne",
            },
            {
                "type": "image",
                "file_out": "photo_06_portrait_lully.png",
                "source": {
                    "file": "Portrait de Lully Jean-Baptiste, (1633-1687), (compositeur), PH52934 (1 of 2).jpg",
                    "fallback_file": "Jean-Baptiste Lully Bonnart.jpg",
                },
                "title": "Retrato histórico de Jean-Baptiste Lully (1632–1687)",
                "caption": "Superintendente de Música de Luis XIV y creador de la ópera francesa junto a Molière y Quinault.",
                "url": "https://www.youtube.com/results?search_query=Jean+Baptiste+Lully+histoire+Paris",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_hotel_lully_tour",
                "sources": [
                    "photo_02_facade_coin.png",
                    "photo_03_vue_ouest.png",
                    "photo_04_mascaron_fenetre.png",
                    "photo_06_portrait_lully.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre el Hôtel Lully (fachada 1671, mascarones musicales y retrato de Lully)",
                "title": "🎬 Recorrido visual: Hôtel Lully y la música de Luis XIV",
                "caption": "Clip panorámico en HD del palacete del 45 rue des Petits-Champs, sus mascarones y su historia barroca.",
                "url": "https://www.youtube.com/results?search_query=Hotel+Lully+Paris+4K",
            },
        ],
    },
    {
        "id": "porte_saint_honore",
        "title": "Porte Saint-Honoré",
        "arr": "1er ARR.",
        "location": "161–163 rue Saint-Honoré",
        "pelle_pos": [-2077, 64, -892],
        "youtube_url": "https://www.youtube.com/results?search_query=Porte+Saint+Honore+Jeanne+d+Arc+1429+Paris",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Emplacement porte Saint-Honoré IMG 0169.jpg",
                    "fallback_file": "Plaque Porte Saint-Honoré - Jeanne d'Arc, 163 rue Saint-Honoré, Paris 1.jpg",
                },
                "title": "Placa oficial real «Porte Saint-Honoré» (1er ARR.)",
                "caption": "Pelle Starck situada en el 163 rue Saint-Honoré señalando la puerta fortificada de Carlos V y el asalto de Juana de Arco.",
                "url": "https://www.youtube.com/results?search_query=Panneau+Porte+Saint+Honore+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_facade_jeanne_arc.png",
                "source": {
                    "file": "P1260794 Paris Ier rue St-Honore n161-163 jeanne Arc rwk.jpg",
                    "fallback_file": "P1260796 Paris Ier rue St-Honore n161-163 rwk.jpg",
                },
                "title": "Hornacina de Juana de Arco en el 161–163 rue Saint-Honoré",
                "caption": "Relieve y escultura conmemorativa sobre la fachada donde cayó herida la Doncella el 8 de septiembre de 1429.",
                "url": "https://www.youtube.com/results?search_query=161+rue+Saint+Honore+Jeanne+d+Arc",
            },
            {
                "type": "image",
                "file_out": "photo_03_immeuble_161.png",
                "source": {
                    "file": "P1260796 Paris Ier rue St-Honore n161-163 rwk.jpg",
                    "fallback_file": "P1260794 Paris Ier rue St-Honore n161-163 jeanne Arc rwk.jpg",
                },
                "title": "Vista del edificio actual en el alineamiento de la muralla de 1380",
                "caption": "El inmueble marca exactamente el antiguo foso y puerta de la muralla de Carlos V frente a la Place André-Malraux.",
                "url": "https://www.youtube.com/results?search_query=Enceinte+de+Charles+V+Rue+Saint+Honore",
            },
            {
                "type": "image",
                "file_out": "photo_04_plaque_163.png",
                "source": {
                    "file": "Plaque Porte Saint-Honoré - Jeanne d'Arc, 163 rue Saint-Honoré, Paris 1.jpg",
                    "fallback_file": "Emplacement porte Saint-Honoré IMG 0169.jpg",
                },
                "title": "Placa histórica del sitio de París por Juana de Arco (1429)",
                "caption": "Inscripción de piedra recordando la brecha frente a la Porte Saint-Honoré durante la Guerra de los Cien Años.",
                "url": "https://www.youtube.com/results?search_query=Plaque+Jeanne+d+Arc+163+rue+Saint+Honore",
            },
            {
                "type": "image",
                "file_out": "photo_05_siege_1429.png",
                "source": {
                    "file": "Le siège de Paris en 1429 par Jeanne d'Arc - Martial.jpg",
                    "fallback_file": "La Porte Saint-Honoré, où fut blessée Jeanne d'Arc, reconstituée devant (l'église) Saint-Roch (pour la canonisation de Jeanne d'Arc) - btv1b53037154s.jpg",
                },
                "title": "El asedio de París por Juana de Arco en septiembre de 1429",
                "caption": "Grabado histórico de Martial reconstruyendo el asalto armado ante las torres y el foso de la Porte Saint-Honoré.",
                "url": "https://www.youtube.com/results?search_query=Siege+de+Paris+1429+Jeanne+d+Arc",
            },
            {
                "type": "image",
                "file_out": "photo_06_reconstitution_bnf.png",
                "source": {
                    "file": "La Porte Saint-Honoré, où fut blessée Jeanne d'Arc, reconstituée devant (l'église) Saint-Roch (pour la canonisation de Jeanne d'Arc) - btv1b53037154s.jpg",
                    "fallback_file": "Le siège de Paris en 1429 par Jeanne d'Arc - Martial.jpg",
                },
                "title": "Evocación monumental de la Porte Saint-Honoré (BnF)",
                "caption": "Archivo fotográfico histórico conmemorando la canonización de Juana de Arco junto a Saint-Roch.",
                "url": "https://www.youtube.com/results?search_query=Porte+Saint+Honore+Paris+Jeanne+d+Arc",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_porte_saint_honore_tour",
                "sources": [
                    "photo_02_facade_jeanne_arc.png",
                    "photo_03_immeuble_161.png",
                    "photo_04_plaque_163.png",
                    "photo_05_siege_1429.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre la Porte Saint-Honoré (163 rue Saint-Honoré y asedio de 1429)",
                "title": "🎬 Recorrido visual: Porte Saint-Honoré y Juana de Arco (1429)",
                "caption": "Clip panorámico en HD entre la hornacina actual del 161–163 rue Saint-Honoré y los grabados del asedio de 1429.",
                "url": "https://www.youtube.com/results?search_query=Porte+Saint+Honore+Paris+histoire",
            },
        ],
    },
    {
        "id": "eglise_saint_roch",
        "title": "Église Saint-Roch",
        "arr": "1er ARR.",
        "location": "296 rue Saint-Honoré / Passage Saint-Roch",
        "pelle_pos": [-2438, 64, -980],
        "youtube_url": "https://www.youtube.com/results?search_query=Eglise+Saint+Roch+Paris+Rue+Saint+Honore+4K",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "P1000338 Paris I Eglise Saint-Roch façade reductwk.JPG",
                    "fallback_file": "Paris, Saint-Roch, Außenansicht.jpg",
                },
                "title": "Fachada barroca de Robert de Cotte en Église Saint-Roch (1er ARR.)",
                "caption": "Gran alzado clásico de dos órdenes superpuestos sobre la escalinata histórica del 296 rue Saint-Honoré.",
                "url": "https://www.youtube.com/results?search_query=Eglise+Saint+Roch+facade+Robert+de+Cotte",
            },
            {
                "type": "image",
                "file_out": "photo_02_facade_escalier.png",
                "source": {
                    "file": "Paris, Saint-Roch, Außenansicht.jpg",
                    "fallback_file": "Église Saint Roch - Paris I (FR75) - 2022-05-27 - 1.jpg",
                },
                "title": "Escalinata de Saint-Roch, escenario del 13 de Vendimiario (1795)",
                "caption": "Las famosas gradas aún conservan la memoria del cañoneo ordenado por el joven general Bonaparte en octubre de 1795.",
                "url": "https://www.youtube.com/results?search_query=Saint+Roch+13+vendemiaire+Bonaparte",
            },
            {
                "type": "image",
                "file_out": "photo_03_portail_rue_honore.png",
                "source": {
                    "file": "Église Saint-Roch, Rue Saint-Honoré, Paris 9 January 2016.jpg",
                    "fallback_file": "Église Saint-Roch @ Paris (31715980931).jpg",
                },
                "title": "Perspectiva de la portada monumental desde la Rue Saint-Honoré",
                "caption": "Una de las iglesias más largas de París (126 m), eje cultural entre las Tullerías y la Place Vendôme.",
                "url": "https://www.youtube.com/results?search_query=Eglise+Saint+Roch+Rue+Saint+Honore",
            },
            {
                "type": "image",
                "file_out": "photo_04_nef_interieur.png",
                "source": {
                    "file": "Paris (75001) Église Saint-Roch Intérieur 04.JPG",
                    "fallback_file": "Paris (75001) Église Saint-Roch Intérieur 05.JPG",
                },
                "title": "Nave mayor y bóveda barroca de Jacques Lemercier (1653)",
                "caption": "Sobrio orden dórico interior en piedra clara con tribunas y su célebre sucesión longitudinal de capillas axiales.",
                "url": "https://www.youtube.com/results?search_query=Eglise+Saint+Roch+interieur+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_05_chapelle_vierge.png",
                "source": {
                    "file": "Paris (75001) Église Saint-Roch Intérieur 06.JPG",
                    "fallback_file": "Paris (75001) Église Saint-Roch Intérieur 05.JPG",
                },
                "title": "Cúpula barroca de la Capilla de la Virgen (Jules Hardouin-Mansart)",
                "caption": "Luz teatral zenital en la capilla oval proyectada por Mansart al fondo del eje sagrado, verdadero panteón de artistas.",
                "url": "https://www.youtube.com/results?search_query=Chapelle+Vierge+Saint+Roch+Mansart",
            },
            {
                "type": "image",
                "file_out": "photo_06_chaire_historique.png",
                "source": {
                    "file": "Chaire, église Saint Roch, 284 rue Saint-Honoré, 1er arrondissement, Paris. PH16105.jpg",
                    "fallback_file": "Grille du chœur, église Saint Roch, 284 rue Saint-Honoré, 1er arrondissement, Paris. PH16102.jpg",
                },
                "title": "Púlpito barroco de Saint-Roch (patrimonio histórico)",
                "caption": "La «Parroquia de los Artistas», donde reposan Pierre Corneille, Denis Diderot, André Le Nôtre y Mignard.",
                "url": "https://www.youtube.com/results?search_query=Saint+Roch+Corneille+Diderot+Paris",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_eglise_saint_roch_tour",
                "sources": [
                    "photo_02_facade_escalier.png",
                    "photo_03_portail_rue_honore.png",
                    "photo_04_nef_interieur.png",
                    "photo_05_chapelle_vierge.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre Église Saint-Roch (fachada de 1738, nave y Capilla de la Virgen)",
                "title": "🎬 Recorrido visual: Église Saint-Roch y la Parroquia de los Artistas",
                "caption": "Clip panorámico en HD desde la escalinata barroca de Rue Saint-Honoré hasta la gran cúpula de la Virgen.",
                "url": "https://www.youtube.com/results?search_query=Eglise+Saint+Roch+Paris+4K",
            },
        ],
    },
    {
        "id": "mort_de_moliere",
        "title": "La mort de Molière",
        "arr": "1er ARR.",
        "location": "40 rue de Richelieu / Fontaine Molière",
        "pelle_pos": [-2043, 64, -1350],
        "youtube_url": "https://www.youtube.com/results?search_query=40+rue+de+Richelieu+Mort+de+Moliere+Fontaine+Moliere",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "MortdeMolière pelle.jpg",
                    "fallback_file": "Plaque mort Molière.jpg",
                },
                "title": "Placa oficial real «La mort de Molière» (1er ARR.)",
                "caption": "Pelle Starck en el 40 rue de Richelieu rememorando la muerte del dramaturgo el 17 de febrero de 1673 tras «Le Malade imaginaire».",
                "url": "https://www.youtube.com/results?search_query=Panneau+Mort+de+Moliere+40+rue+Richelieu",
            },
            {
                "type": "image",
                "file_out": "photo_02_maison_40_richelieu.png",
                "source": {
                    "file": "Paris 40 rue de Richelieu 1.jpg",
                    "fallback_file": "Paris 40 rue de Richelieu 2.jpg",
                },
                "title": "Edificio del 40 rue de Richelieu donde expiró Molière (1673)",
                "caption": "Solar de la casa a la que fue trasladado agonizante en silla de manos desde el vecino teatro del Palais-Royal.",
                "url": "https://www.youtube.com/results?search_query=40+rue+de+Richelieu+Moliere",
            },
            {
                "type": "image",
                "file_out": "photo_03_plaque_mort.png",
                "source": {
                    "file": "Plaque mort Molière.jpg",
                    "fallback_file": "Paris 40 rue de Richelieu 2.jpg",
                },
                "title": "Lápida conmemorativa «Molière est mort dans cette maison»",
                "caption": "Inscripción de piedra y busto sobre la fachada del n.º 40 recordando la fecha del 17 de febrero de 1673.",
                "url": "https://www.youtube.com/results?search_query=Plaque+mort+de+Moliere+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_04_fontaine_moliere.png",
                "source": {
                    "file": "Fontaine Molière Paris 1er 003.jpg",
                    "fallback_file": "Fontaine Molière Paris 1st arrd.jpg",
                },
                "title": "Fontaine Molière de Louis Visconti (1844) en Rue de Richelieu",
                "caption": "Monumento corintio erigido frente al cruce de Rue Molière con bronce sedente del dramaturgo por Gabriel Seurre.",
                "url": "https://www.youtube.com/results?search_query=Fontaine+Moliere+Visconti+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_05_fontaine_muses.png",
                "source": {
                    "file": "Fontaine Molière Paris 1er 005.jpg",
                    "fallback_file": "Fontaine Molière Paris 1er 007.jpg",
                },
                "title": "Estatua de Molière y las musas de Pradier (Fontaine Molière)",
                "caption": "La Comedia Seria y la Comedia Ligera sosteniendo las tablas con la cronología completa de sus obras maestras.",
                "url": "https://www.youtube.com/results?search_query=Fontaine+Moliere+muses+Pradier",
            },
            {
                "type": "image",
                "file_out": "photo_06_fontaine_archive.png",
                "source": {
                    "file": "De Fontaine Molière in Parijs Paris, Fontaine Molière (titel op object), RP-F-F09522.jpg",
                    "fallback_file": "Rue Fontaine-Molière, vue prise de la rue des Frondeurs, 1er arrondissement, Paris. PH476.jpg",
                },
                "title": "Fotografía histórica de la Fontaine Molière en el siglo XIX",
                "caption": "Imagen patrimonial de la encrucijada de Rue de Richelieu conservada en los archivos del Rijksmuseum.",
                "url": "https://www.youtube.com/results?search_query=Rue+de+Richelieu+Moliere+histoire",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_mort_de_moliere_tour",
                "sources": [
                    "photo_02_maison_40_richelieu.png",
                    "photo_03_plaque_mort.png",
                    "photo_04_fontaine_moliere.png",
                    "photo_05_fontaine_muses.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre el 40 rue de Richelieu y la Fontaine Molière (1673–1844)",
                "title": "🎬 Recorrido visual: 40 rue de Richelieu y Fontaine Molière",
                "caption": "Clip panorámico en HD entre la casa donde murió Molière el 17 de febrero de 1673 y la Fontaine Molière de Visconti.",
                "url": "https://www.youtube.com/results?search_query=Fontaine+Moliere+Paris+4K",
            },
        ],
    },
    {
        "id": "olympe_de_gouges",
        "title": "Olympe de Gouges",
        "arr": "1er ARR.",
        "location": "270 rue Saint-Honoré",
        "pelle_pos": [-2304, 64, -950],
        "youtube_url": "https://www.youtube.com/results?search_query=Olympe+de+Gouges+270+rue+Saint+Honore+Paris+histoire",
        "items": [
            {
                "type": "image",
                "file_out": "photo_01_panneau.png",
                "source": {
                    "file": "Olympe de Gouges 0168.jpg",
                    "fallback_file": "Emplacement panneau Olympe de Gouges 0167.jpg",
                },
                "title": "Placa oficial real «Olympe de Gouges» (1er ARR.)",
                "caption": "Pelle Starck en el 270 rue Saint-Honoré rememorando a la autora de la «Déclaration des droits de la femme et de la citoyenne».",
                "url": "https://www.youtube.com/results?search_query=Panneau+Olympe+de+Gouges+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_02_emplacement.png",
                "source": {
                    "file": "Emplacement panneau Olympe de Gouges 0167.jpg",
                    "fallback_file": "Plaque Olympe de Gouges, 18 rue Sevardoni, Paris 6.jpg",
                },
                "title": "Fachada actual del 270 rue Saint-Honoré (último domicilio)",
                "caption": "Residencia parisiense donde vivió en 1793 antes de ser arrestada, juzgada y guillotinada bajo el Terror.",
                "url": "https://www.youtube.com/results?search_query=270+rue+Saint+Honore+Olympe+de+Gouges",
            },
            {
                "type": "image",
                "file_out": "photo_03_portrait_kucharsky.png",
                "source": {
                    "file": "Olympe de Gouges - portrait.jpg",
                    "fallback_file": "Portrait présumé de Marie-Olympe Aubry de Gouges.jpg",
                },
                "title": "Retrato histórico de Olympe de Gouges (Alexander Kucharsky)",
                "caption": "Marie Gouze (1748–1793), dramaturga ilustrada, abolicionista y pionera de los derechos políticos de la mujer.",
                "url": "https://www.youtube.com/results?search_query=Olympe+de+Gouges+portrait+histoire",
            },
            {
                "type": "image",
                "file_out": "photo_04_portrait_carnavalet.png",
                "source": {
                    "file": "Portrait présumé de Marie-Olympe Aubry de Gouges.jpg",
                    "fallback_file": "Olympe de Gouges - portrait.jpg",
                },
                "title": "Retrato revolucionario atribuido a Olympe de Gouges (Carnavalet)",
                "caption": "En 1791 proclamó: «La mujer nace libre y permanece igual al hombre en derechos».",
                "url": "https://www.youtube.com/results?search_query=Declaration+droits+femme+citoyenne+1791",
            },
            {
                "type": "image",
                "file_out": "photo_05_femmes_paris_1789.png",
                "source": {
                    "file": "Affrontement entre les 800 femmes parisiennes menées par la Reine Audu et les gardes du corps de la maison du roi, les 5, G.27965(2).jpg",
                    "fallback_file": "Olympe de Gouges 19178 (Découper).jpg",
                },
                "title": "Las mujeres de París en la Revolución Francesa (Carnavalet)",
                "caption": "Grabado revolucionario reflejando la movilización política femenina en el París de 1789–1793.",
                "url": "https://www.youtube.com/results?search_query=Femmes+Revolution+Francaise+Paris",
            },
            {
                "type": "image",
                "file_out": "photo_06_hommage_panneau.png",
                "source": {
                    "file": "Olympe de Gouges 19178 (Découper).jpg",
                    "fallback_file": "Plaque Olympe de Gouges, 18 rue Sevardoni, Paris 6.jpg",
                },
                "title": "Memoria cívica y homenaje a Olympe de Gouges en París",
                "caption": "Estela moderna dedicada a la voz que reclamó «El derecho a subir al estrado» con la misma valentía que al cadalso.",
                "url": "https://www.youtube.com/results?search_query=Olympe+de+Gouges+biographie+Paris",
            },
            {
                "type": "photo_pan_clip",
                "dir_out": "clip_01_olympe_de_gouges_tour",
                "sources": [
                    "photo_02_emplacement.png",
                    "photo_03_portrait_kucharsky.png",
                    "photo_04_portrait_carnavalet.png",
                    "photo_05_femmes_paris_1789.png",
                ],
                "fps": 10,
                "pan_credit": "Wikimedia Commons · Clip panorámico sobre Olympe de Gouges (270 rue Saint-Honoré y retratos revolucionarios)",
                "title": "🎬 Recorrido visual: Olympe de Gouges en Rue Saint-Honoré",
                "caption": "Clip panorámico en HD del último domicilio de Olympe de Gouges en 1793 y sus retratos históricos de Carnavalet.",
                "url": "https://www.youtube.com/results?search_query=Olympe+de+Gouges+Paris+4K",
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
