#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Extrae fotogramas uniformes de los vídeos de referencia de YouTube (Parvis exterior
e Interior de Notre-Dame post-restauración), genera dos hojas de contacto 4x3 (2560x1440)
y elimina los archivos de vídeo temporales para mantener limpio el repositorio.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent
REFS_DIR = BASE_DIR / "refs"
FRAMES_DIR = REFS_DIR / "frames"
REFS_DIR.mkdir(parents=True, exist_ok=True)
FRAMES_DIR.mkdir(parents=True, exist_ok=True)

FFMPEG_BIN = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE_BIN = shutil.which("ffprobe") or "ffprobe"


def get_duration_seconds(video_path: Path) -> float:
    out = subprocess.check_output(
        [
            FFPROBE_BIN,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        text=True,
    ).strip()
    return float(out)


def download_video_ref(video_ids: list[str], tag: str) -> tuple[str, Path]:
    for vid in video_ids:
        out_tpl = str(REFS_DIR / f"tmp_{tag}_{vid}.%(ext)s")
        for old in REFS_DIR.glob(f"tmp_{tag}_*"):
            old.unlink(missing_ok=True)
        url = f"https://www.youtube.com/watch?v={vid}"
        print(f"[yt-dlp] Descargando stream de vídeo ({tag}: {vid})...", flush=True)
        cmd = [
            sys.executable,
            "-m",
            "yt_dlp",
            "--no-playlist",
            "--no-warnings",
            "-f",
            "bestvideo[height<=1080][ext=mp4]/best[height<=1080][ext=mp4]/bestvideo[height<=1080]/best[height<=720]",
            "-o",
            out_tpl,
            url,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0:
            files = sorted(REFS_DIR.glob(f"tmp_{tag}_{vid}.*"), key=lambda p: p.stat().st_size, reverse=True)
            files = [f for f in files if f.suffix.lower() in {".mp4", ".webm", ".mkv", ".mov"}]
            if files:
                print(f"  [OK] {files[0].name} ({files[0].stat().st_size / (1024 * 1024):.1f} MB)")
                return vid, files[0]
        print(f"  [WARN] Fallo con {vid}: {(proc.stderr or proc.stdout).strip()[:280]}")
    raise RuntimeError(f"No se pudo descargar ninguno de los vídeos de referencia para {tag}: {video_ids}")


def extract_uniform_frames(video_path: Path, tag: str, count: int = 12) -> list[tuple[float, Path]]:
    sub_dir = FRAMES_DIR / tag
    if sub_dir.exists():
        shutil.rmtree(sub_dir)
    sub_dir.mkdir(parents=True, exist_ok=True)

    dur = get_duration_seconds(video_path)
    start = max(4.0, dur * 0.05)
    end = max(start + 10.0, dur * 0.94)
    step = (end - start) / max(1, count - 1)
    frames: list[tuple[float, Path]] = []

    for i in range(count):
        ts = start + i * step
        out_png = sub_dir / f"{tag}_{i + 1:02d}_{int(ts):04d}s.png"
        subprocess.run(
            [
                FFMPEG_BIN,
                "-y",
                "-ss",
                f"{ts:.2f}",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(out_png),
            ],
            check=True,
            capture_output=True,
        )
        frames.append((ts, out_png))
    return frames


def build_contact_sheet(
    frames: list[tuple[float, Path]],
    out_path: Path,
    header_title: str,
) -> None:
    cols, rows = 4, 3
    cell_w, cell_h = 620, 349
    pad_x, pad_y = 16, 16
    header_h = 68
    canvas_w = cols * cell_w + (cols + 1) * pad_x
    canvas_h = header_h + rows * cell_h + (rows + 1) * pad_y

    canvas = Image.new("RGB", (canvas_w, canvas_h), (18, 22, 28))
    draw = ImageDraw.Draw(canvas)
    try:
        font_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 26)
        font_badge = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 20)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_badge = ImageFont.load_default()

    draw.text((pad_x, 18), header_title, fill=(242, 232, 200), font=font_hdr)

    for idx, (ts, fpath) in enumerate(frames[: cols * rows]):
        r, c = divmod(idx, cols)
        x = pad_x + c * (cell_w + pad_x)
        y = header_h + pad_y + r * (cell_h + pad_y)
        img = Image.open(fpath).convert("RGB").resize((cell_w, cell_h), Image.Resampling.LANCZOS)
        canvas.paste(img, (x, y))
        mm, ss = divmod(int(ts), 60)
        label = f"#{idx + 1:02d}  {mm:02d}:{ss:02d}"
        draw.rectangle([x + 8, y + 8, x + 150, y + 38], fill=(12, 16, 22))
        draw.text((x + 16, y + 12), label, fill=(102, 224, 255), font=font_badge)

    canvas.save(out_path, format="PNG", optimize=True)
    print(f"  [CONTACT SHEET OK] {out_path} ({canvas.size[0]}x{canvas.size[1]})")


def main() -> None:
    targets = [
        ("parvis_exterior", ["rhdqdWVaiyg"], "Parvis de Notre-Dame — Exterior 2025 (Ref: rhdqdWVaiyg)"),
        (
            "notre_dame_interior",
            ["RFGl-R1LEHc", "Fi4I0qXFRsg", "InrnlYoHZK4"],
            "Notre-Dame de Paris — Interior Restaurado 2025",
        ),
    ]
    manifest = {}
    for tag, candidates, title in targets:
        vid, video_path = download_video_ref(candidates, tag)
        try:
            frames = extract_uniform_frames(video_path, tag, count=12)
            sheet_path = REFS_DIR / f"contact_sheet_{tag}.png"
            build_contact_sheet(frames, sheet_path, f"{title} [id={vid}]")
            manifest[tag] = {"video_id": vid, "contact_sheet": str(sheet_path), "frames": len(frames)}
        finally:
            video_path.unlink(missing_ok=True)
            print(f"  [CLEANUP] Eliminado vídeo temporal {video_path.name}")

    (REFS_DIR / "video_refs_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print("[EXTRACT VIDEO REFS OK]")


if __name__ == "__main__":
    main()
