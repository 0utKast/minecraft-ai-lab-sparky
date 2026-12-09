#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Subida automatizada a YouTube Data API v3 en modo resumible (chunks de 16 MB)
para el videotutorial 4K de Minecraft como Laboratorio de IA + Villa Costera.

Características:
  - Lee título y descripción desde YOUTUBE_TITULO_Y_DESCRIPCION.md si no se indican explícitamente.
  - Valida cumplimiento estricto de YouTube Studio: 0 caracteres '<' y '>', longitud < 4800
    y presencia obligatoria del enlace https://videotutoriales.com/.
  - Almacena y reutiliza credenciales OAuth2 fuera del repositorio Git en:
      ~/.gemini/secrets/youtube_client_secret.json
      ~/.gemini/secrets/youtube_token.json
  - Soporta `--dry-run`, `--check-auth`, `--thumbnail` y privacidad por defecto `unlisted`.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_META_MD = REPO_ROOT / "video_minecraft_ia_villa_costera" / "YOUTUBE_TITULO_Y_DESCRIPCION.md"
OAUTH_DIR = Path.home() / ".gemini" / "secrets"
DEFAULT_CLIENT_SECRET = OAUTH_DIR / "youtube_client_secret.json"
DEFAULT_TOKEN_PATH = OAUTH_DIR / "youtube_token.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]
DEFAULT_TAGS = [
    "Minecraft IA",
    "MCP",
    "Model Context Protocol",
    "Blender",
    "Agentes IA",
    "Multi-Agente",
    "Dream-Cubed",
    "Project Sid",
    "Villa Costera",
    "SparkyMC",
]


def parse_youtube_markdown(md_path: Path, title_option: int = 1) -> tuple[str, str]:
    text = md_path.read_text(encoding="utf-8")
    titles = re.findall(r"^\d+\.\s+`([^`]+)`", text, flags=re.MULTILINE)
    if not titles:
        raise ValueError(f"No se encontraron opciones de título en {md_path}")
    idx = max(0, min(len(titles) - 1, title_option - 1))
    title = titles[idx].strip()

    desc_match = re.search(r"```text\s*\n(.*?)\n```", text, flags=re.DOTALL)
    if not desc_match:
        raise ValueError(f"No se encontró bloque ```text ... ``` en {md_path}")
    description = desc_match.group(1).strip()
    return title, description


def validate_youtube_metadata(title: str, description: str) -> None:
    if not title or len(title) > 100:
        raise ValueError(f"Título inválido (longitud {len(title)}): {title!r}")
    if len(description) > 4800:
        raise ValueError(f"Descripción supera 4800 caracteres ({len(description)}).")
    if "<" in title or ">" in title or "<" in description or ">" in description:
        raise ValueError("Metadatos rechazados: YouTube Studio prohíbe caracteres '<' y '>'.")
    if "https://videotutoriales.com/" not in description:
        raise ValueError("Falta el enlace obligatorio https://videotutoriales.com/ en la descripción.")


def get_authenticated_service(client_secret: Path, token_path: Path):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    token_path.parent.mkdir(parents=True, exist_ok=True)
    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not client_secret.exists():
                raise FileNotFoundError(
                    f"No se encontró {client_secret}. Descarga el JSON de cliente OAuth 'App de escritorio' "
                    "desde Google Cloud Console (YouTube Data API v3) y guárdalo en esa ruta."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(client_secret), SCOPES)
            creds = flow.run_local_server(port=0, prompt="consent")
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return build("youtube", "v3", credentials=creds)


def upload_video(
    youtube: Any,
    video_path: Path,
    title: str,
    description: str,
    privacy: str,
    tags: list[str],
) -> dict[str, Any]:
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": "28",  # Ciencia y Tecnología
            "defaultLanguage": "es",
            "defaultAudioLanguage": "es",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(
        str(video_path),
        chunksize=64 * 1024 * 1024,
        resumable=True,
        mimetype="video/mp4",
    )
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    retries = 0
    while response is None:
        try:
            status, response = request.next_chunk()
            if status:
                pct = int(status.progress() * 100)
                print(f"  [Subida YouTube] {pct:3d}% completado...", flush=True)
        except HttpError as err:
            if err.resp.status in (500, 502, 503, 504) and retries < 5:
                retries += 1
                wait_s = 2 ** retries
                print(f"  [Reintento {retries}/5] HTTP {err.resp.status}, esperando {wait_s}s...", flush=True)
                time.sleep(wait_s)
                continue
            raise
    return response


def main() -> None:
    parser = argparse.ArgumentParser(description="Sube un vídeo 4K a YouTube mediante YouTube Data API v3.")
    parser.add_argument("--video", type=Path, help="Ruta al MP4 final exportado en 4K.")
    parser.add_argument("--meta-md", type=Path, default=DEFAULT_META_MD, help="Markdown YOUTUBE_TITULO_Y_DESCRIPCION.md.")
    parser.add_argument("--title-option", type=int, default=1, help="Índice 1..3 del título SEO en el Markdown.")
    parser.add_argument("--title", default="", help="Título explícito opcional (anula --meta-md).")
    parser.add_argument("--description-file", type=Path, help="Archivo de texto opcional para descripción.")
    parser.add_argument("--privacy", choices=["private", "unlisted", "public"], default="unlisted", help="Privacidad inicial.")
    parser.add_argument("--thumbnail", type=Path, help="Ruta opcional a miniatura JPEG/PNG (<= 2 MB).")
    parser.add_argument("--client-secret", type=Path, default=DEFAULT_CLIENT_SECRET)
    parser.add_argument("--token", type=Path, default=DEFAULT_TOKEN_PATH)
    parser.add_argument("--check-auth", action="store_true", help="Verifica/inicia OAuth sin subir vídeo.")
    parser.add_argument("--dry-run", action="store_true", help="Valida título y descripción sin red ni OAuth.")
    args = parser.parse_args()

    title, description = parse_youtube_markdown(args.meta_md, args.title_option)
    if args.title.strip():
        title = args.title.strip()
    if args.description_file:
        description = args.description_file.read_text(encoding="utf-8").strip()

    validate_youtube_metadata(title, description)

    print("=" * 80)
    print("YOUTUBE DATA API v3 — VALIDACIÓN DE METADATOS")
    print("=" * 80)
    print(f"  Título ({len(title)} chars) : {title}")
    print(f"  Descripción           : {len(description)} chars | 0 caracteres < / > | Portal OK")
    print(f"  Privacidad inicial    : {args.privacy}")
    print(f"  OAuth client_secret   : {args.client_secret} ({'EXISTE' if args.client_secret.exists() else 'PENDIENTE'})")
    print("=" * 80)

    if args.dry_run:
        print("[DRY-RUN OK] Metadatos listos para YouTube Studio / API.")
        return

    youtube = get_authenticated_service(args.client_secret, args.token)
    if args.check_auth:
        ch_resp = youtube.channels().list(part="snippet", mine=True).execute()
        items = ch_resp.get("items") or []
        if not items:
            raise RuntimeError("No se encontró ningún canal de YouTube para la cuenta autenticada.")
        ch = items[0]
        print(f"[AUTH OK] Canal: {ch['snippet']['title']} (id={ch['id']})")
        return

    if not args.video or not args.video.exists():
        raise FileNotFoundError(f"Debes indicar un archivo --video válido (recibido: {args.video}).")

    size_mb = args.video.stat().st_size / (1024 * 1024)
    print(f"Iniciando subida resumible de {args.video.name} ({size_mb:.1f} MB)...", flush=True)
    resp = upload_video(youtube, args.video, title, description, args.privacy, DEFAULT_TAGS)
    vid_id = resp.get("id", "")

    if args.thumbnail:
        if not args.thumbnail.exists():
            raise FileNotFoundError(f"No se encontró la miniatura indicada: {args.thumbnail}")
        thumb_bytes = args.thumbnail.stat().st_size
        if thumb_bytes > 2 * 1024 * 1024:
            raise ValueError(f"La miniatura supera el límite de 2 MB de YouTube ({thumb_bytes} bytes).")
        from googleapiclient.http import MediaFileUpload

        suffix = args.thumbnail.suffix.lower()
        thumb_mime = "image/png" if suffix == ".png" else "image/jpeg"
        youtube.thumbnails().set(
            videoId=vid_id,
            media_body=MediaFileUpload(str(args.thumbnail), mimetype=thumb_mime),
        ).execute()
        print(f"[THUMB OK] Miniatura aplicada: {args.thumbnail.name}")

    print("=" * 80)
    print(f"[UPLOAD OK] Video ID : {vid_id}")
    print(f"URL YouTube          : https://www.youtube.com/watch?v={vid_id}")
    print(f"Privacidad actual    : {args.privacy}")
    print("=" * 80)


if __name__ == "__main__":
    main()
