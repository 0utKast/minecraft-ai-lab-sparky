#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Subida automatizada de alta velocidad a YouTube Data API v3 (sesión resumible + libcurl/Schannel)
para el videotutorial 4K de Minecraft como Laboratorio de IA + Villa Costera.

Características:
  - Lee título y descripción desde YOUTUBE_TITULO_Y_DESCRIPCION.md si no se indican explícitamente.
  - Valida cumplimiento estricto de YouTube Studio: 0 caracteres '<' y '>', longitud < 4800
    y presencia obligatoria del enlace https://videotutoriales.com/.
  - Evita el cuello de botella TCP de `httplib2` en Windows iniciando la sesión resumible
    con `requests` y transfiriendo el MP4 completo por `curl.exe` (libcurl/Schannel con
    auto-tuning nativo de ventana TCP), con reanudación automática vía `Content-Range`
    y respaldo por streaming `requests`.
  - Almacena y reutiliza credenciales OAuth2 fuera del repositorio Git en:
      ~/.gemini/secrets/youtube_client_secret.json
      ~/.gemini/secrets/youtube_token.json
  - Soporta `--dry-run`, `--check-auth`, `--status <VIDEO_ID>`, `--thumbnail` y privacidad `unlisted`.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import re
import shutil
import subprocess
import sys
import tempfile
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
RESUMABLE_INIT_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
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


def get_credentials(client_secret: Path, token_path: Path):
    """Carga, refresca o solicita credenciales OAuth2 válidas sin exponer secretos."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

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

    return creds


def get_authenticated_service(client_secret: Path, token_path: Path):
    from googleapiclient.discovery import build

    creds = get_credentials(client_secret, token_path)
    return build("youtube", "v3", credentials=creds)


def init_resumable_session(
    access_token: str,
    file_size: int,
    mime_type: str,
    body: dict[str, Any],
) -> str:
    """Inicia una sesión resumible en YouTube Data API v3 y devuelve la URL Location."""
    import requests

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Length": str(file_size),
        "X-Upload-Content-Type": mime_type,
    }
    params = {"uploadType": "resumable", "part": "snippet,status"}
    resp = requests.post(RESUMABLE_INIT_URL, params=params, headers=headers, json=body, timeout=60)
    resp.raise_for_status()
    upload_url = resp.headers.get("Location")
    if not upload_url:
        raise RuntimeError("YouTube API no devolvió cabecera Location al iniciar sesión resumible.")
    return upload_url


def query_resume_offset(upload_url: str, file_size: int) -> tuple[int, dict[str, Any] | None]:
    """Consulta el último byte confirmado por YouTube tras una interrupción."""
    import requests

    resp = requests.put(
        upload_url,
        headers={"Content-Length": "0", "Content-Range": f"bytes */{file_size}"},
        timeout=30,
    )
    if resp.status_code in (200, 201):
        return file_size, resp.json()
    if resp.status_code == 308:
        range_hdr = resp.headers.get("Range", "")
        match = re.search(r"bytes=0-(\d+)", range_hdr)
        return (int(match.group(1)) + 1 if match else 0), None
    resp.raise_for_status()
    return 0, None


def _iter_file_from(path: Path, offset: int, chunk_bytes: int = 4 * 1024 * 1024):
    with path.open("rb") as fh:
        if offset > 0:
            fh.seek(offset)
        while True:
            buf = fh.read(chunk_bytes)
            if not buf:
                break
            yield buf


def _upload_with_curl(
    curl_bin: str,
    upload_url: str,
    video_path: Path,
    mime_type: str,
    timeout_s: int = 3600,
) -> tuple[int, float, dict[str, Any]]:
    """Sube el archivo completo por libcurl/Schannel pasando credenciales vía stdin (-K -)."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as tmp:
        out_path = Path(tmp.name)

    try:
        config_stdin = f'url = "{upload_url}"\n'
        cmd = [
            curl_bin,
            "--silent",
            "--show-error",
            "-X",
            "PUT",
            "-H",
            f"Content-Type: {mime_type}",
            "--upload-file",
            str(video_path),
            "--output",
            str(out_path),
            "--write-out",
            "\nHTTP_CODE:%{http_code} SPEED_BPS:%{speed_upload}\n",
            "--max-time",
            str(timeout_s),
            "-K",
            "-",
        ]
        proc = subprocess.run(
            cmd,
            input=config_stdin,
            text=True,
            encoding="utf-8",
            capture_output=True,
        )
        raw_out = out_path.read_text(encoding="utf-8", errors="replace") if out_path.exists() else ""
        status_match = re.search(r"HTTP_CODE:(\d+)\s+SPEED_BPS:([0-9.]+)", proc.stdout or "")
        http_code = int(status_match.group(1)) if status_match else 0
        speed_bps = float(status_match.group(2)) if status_match else 0.0

        if proc.returncode != 0 and http_code == 0:
            raise RuntimeError(f"curl falló (exit={proc.returncode}): {(proc.stderr or '').strip()}")

        payload = {}
        if raw_out.strip().startswith("{"):
            payload = json.loads(raw_out)
        return http_code, speed_bps, payload
    finally:
        out_path.unlink(missing_ok=True)


def _upload_with_requests_stream(
    upload_url: str,
    video_path: Path,
    file_size: int,
    offset: int,
    mime_type: str,
) -> tuple[int, float, dict[str, Any]]:
    """Respaldo streaming en bloques de 4 MB usando requests."""
    import requests

    remaining = file_size - offset
    headers = {
        "Content-Type": mime_type,
        "Content-Length": str(remaining),
    }
    if offset > 0:
        headers["Content-Range"] = f"bytes {offset}-{file_size - 1}/{file_size}"

    t0 = time.monotonic()
    resp = requests.put(
        upload_url,
        data=_iter_file_from(video_path, offset),
        headers=headers,
        timeout=(30, 3600),
    )
    elapsed = max(time.monotonic() - t0, 1e-3)
    payload = {}
    if resp.text.strip().startswith("{"):
        payload = resp.json()
    return resp.status_code, remaining / elapsed, payload


def upload_video(
    creds: Any,
    video_path: Path,
    title: str,
    description: str,
    privacy: str,
    tags: list[str],
) -> dict[str, Any]:
    from google.auth.transport.requests import Request

    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())

    file_size = video_path.stat().st_size
    mime_type = mimetypes.guess_type(str(video_path))[0] or "video/mp4"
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

    upload_url = init_resumable_session(creds.token, file_size, mime_type, body)
    curl_bin = shutil.which("curl.exe") or shutil.which("curl")
    offset = 0

    for attempt in range(1, 6):
        try:
            if offset == 0 and curl_bin:
                print(
                    f"  [Subida rápida libcurl] Enviando {file_size / (1024 * 1024):.1f} MB "
                    f"(intento {attempt}/5)...",
                    flush=True,
                )
                code, speed_bps, payload = _upload_with_curl(curl_bin, upload_url, video_path, mime_type)
            else:
                print(
                    f"  [Subida streaming requests] Offset {offset}/{file_size} bytes "
                    f"(intento {attempt}/5)...",
                    flush=True,
                )
                code, speed_bps, payload = _upload_with_requests_stream(
                    upload_url, video_path, file_size, offset, mime_type
                )

            if code in (200, 201) and payload.get("id"):
                mb_s = speed_bps / (1024 * 1024)
                print(f"  [Subida completada] Velocidad media: {mb_s:.2f} MB/s ({mb_s * 8:.1f} Mbps)", flush=True)
                return payload

            if code in (500, 502, 503, 504):
                raise RuntimeError(f"HTTP transitorio {code}")

            raise RuntimeError(f"Error HTTP {code} al subir vídeo: {payload}")
        except Exception as exc:
            if attempt >= 5:
                raise
            wait_s = 2 ** attempt
            print(f"  [Reintento {attempt}/5] {exc} — consultando offset y esperando {wait_s}s...", flush=True)
            time.sleep(wait_s)
            offset, done_payload = query_resume_offset(upload_url, file_size)
            if done_payload and done_payload.get("id"):
                return done_payload

    raise RuntimeError("No se pudo completar la subida a YouTube tras 5 intentos.")


def print_video_status(youtube: Any, video_id: str) -> None:
    res = youtube.videos().list(
        part="snippet,status,contentDetails,processingDetails",
        id=video_id,
    ).execute()
    items = res.get("items") or []
    if not items:
        raise RuntimeError(f"No se encontró el vídeo {video_id} en el canal autenticado.")
    v = items[0]
    sn = v.get("snippet", {})
    st = v.get("status", {})
    cd = v.get("contentDetails", {})
    pd = v.get("processingDetails", {})
    progress = pd.get("processingProgress", {})

    print("=" * 80)
    print(f"ESTADO YOUTUBE — {video_id}")
    print("=" * 80)
    print(f"  Título            : {sn.get('title', '')}")
    print(f"  uploadStatus      : {st.get('uploadStatus', '?')}")
    print(f"  privacyStatus     : {st.get('privacyStatus', '?')}")
    print(f"  processingStatus  : {pd.get('processingStatus', '?')}")
    if progress:
        print(
            f"  progreso proc.    : {progress.get('partsProcessed', '?')}/"
            f"{progress.get('partsTotal', '?')} (restante ~{progress.get('timeLeftMs', '?')} ms)"
        )
    print(f"  definition / dur. : {cd.get('definition', '?')} / {cd.get('duration', '?')}")
    print(f"  URL Studio        : https://studio.youtube.com/video/{video_id}/edit")
    print("=" * 80)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sube un vídeo 4K a YouTube mediante YouTube Data API v3.")
    parser.add_argument("--video", type=Path, help="Ruta al MP4 final exportado en 4K.")
    parser.add_argument("--meta-md", type=Path, default=DEFAULT_META_MD, help="Markdown YOUTUBE_TITULO_Y_DESCRIPCION.md.")
    parser.add_argument("--title-option", type=int, default=1, help="Índice 1..3 del título SEO en el Markdown.")
    parser.add_argument("--title", default="", help="Título explícito opcional (anula --meta-md).")
    parser.add_argument("--description-file", type=Path, help="Archivo de texto opcional para descripción.")
    parser.add_argument("--privacy", choices=["private", "unlisted", "public"], default="unlisted", help="Privacidad inicial.")
    parser.add_argument("--thumbnail", type=Path, help="Ruta opcional a miniatura JPEG/PNG (<= 2 MB).")
    parser.add_argument("--status", metavar="VIDEO_ID", help="Consulta el estado de subida y procesado HD/4K de un vídeo.")
    parser.add_argument("--client-secret", type=Path, default=DEFAULT_CLIENT_SECRET)
    parser.add_argument("--token", type=Path, default=DEFAULT_TOKEN_PATH)
    parser.add_argument("--check-auth", action="store_true", help="Verifica/inicia OAuth sin subir vídeo.")
    parser.add_argument("--dry-run", action="store_true", help="Valida título y descripción sin red ni OAuth.")
    args = parser.parse_args()

    if args.status:
        youtube = get_authenticated_service(args.client_secret, args.token)
        print_video_status(youtube, args.status.strip())
        return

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

    creds = get_credentials(args.client_secret, args.token)
    from googleapiclient.discovery import build

    youtube = build("youtube", "v3", credentials=creds)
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
    print(f"Iniciando subida rápida de {args.video.name} ({size_mb:.1f} MB)...", flush=True)
    resp = upload_video(creds, args.video, title, description, args.privacy, DEFAULT_TAGS)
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
    print(f"URL Studio           : https://studio.youtube.com/video/{vid_id}/edit")
    print(f"Privacidad actual    : {args.privacy}")
    print("=" * 80)


if __name__ == "__main__":
    main()
