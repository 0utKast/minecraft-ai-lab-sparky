"""Generate self-contained Spanish OGG voice clips for S.P.A.R.K.Y. Minecraft mod."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import soundfile as sf
from kokoro_onnx import Kokoro

KOKORO_ONNX = Path(r"C:\proyectos_python\NMS_Chispa\data\models\kokoro\kokoro-v1.0.onnx")
VOICES_BIN = Path(r"C:\proyectos_python\NMS_Chispa\data\models\kokoro\voices-v1.0.bin")
OUT_DIR = Path(r"c:\proyectos_python\Mods_Minecraft\sparky-mc\src\main\resources\assets\sparky\sounds")

CLIPS: dict[str, str] = {
    "welcome": (
        "Sistemas en línea. Soy Sparky, tu asistente de asentamiento. "
        "Usa el comunicador que tienes en la mano cuando necesites consejo, "
        "y empecemos consiguiendo madera."
    ),
    "wood": (
        "Perfecto, ya tienes madera. Convierte los troncos en tablones "
        "y fabrica una mesa de crafteo."
    ),
    "crafting_table": (
        "Mesa de crafteo lista. Ahora fabrica palos y un pico de madera "
        "para empezar a extraer piedra."
    ),
    "pickaxe": (
        "Ya tienes pico. Pica algo de piedra y busca carbón "
        "para preparar antorchas y un horno."
    ),
    "stone_coal": (
        "Buen trabajo. Ya tienes materiales básicos. Cuando juntes veinticuatro tablones, "
        "agáchate y usa el comunicador para que construya tu primer refugio."
    ),
    "shelter_prep": (
        "Etapa inicial completada. Ya estás preparado para explorar cuevas y buscar hierro."
    ),
    "dusk": (
        "Atención, empieza a caer la tarde. Con la oscuridad aparecerán monstruos; "
        "ilumina la zona o resguárdate."
    ),
    "low_health": (
        "Alerta de salud baja. Aléjate del peligro y come algo para recuperarte."
    ),
    "low_food": (
        "Tu nivel de hambre está bajo. Come algo pronto para poder regenerar vida."
    ),
    "build_need_resources": (
        "Aún me faltan materiales para el refugio. Necesito el equivalente a "
        "veinticuatro tablones de madera en tu inventario."
    ),
    "build_start": (
        "Materiales recibidos. Desplegando tu refugio inicial delante de ti. "
        "Mantén distancia de seguridad."
    ),
    "build_done": (
        "Refugio inicial terminado, con puerta, ventanas, mesa de crafteo e iluminación. "
        "Ya tienes un sitio seguro para pasar la noche."
    ),
    "tower_start": (
        "Desplegando una torre de vigilancia delante de ti para que puedas orientarte "
        "por encima de los árboles."
    ),
    "tower_done": (
        "Torre de vigilancia lista, con escalera interior, mirador protegido e iluminación."
    ),
}


def main() -> None:
    if not KOKORO_ONNX.is_file() or not VOICES_BIN.is_file():
        raise FileNotFoundError(f"Kokoro model files not found in {KOKORO_ONNX.parent}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    kokoro = Kokoro(str(KOKORO_ONNX), str(VOICES_BIN))

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        for key, text in CLIPS.items():
            samples, sample_rate = kokoro.create(text, voice="ef_dora", speed=1.04, lang="es")
            wav_path = tmp_path / f"{key}.wav"
            ogg_path = OUT_DIR / f"{key}.ogg"
            sf.write(str(wav_path), samples, sample_rate)

            cmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(wav_path),
                "-ac",
                "1",
                "-ar",
                "44100",
                "-c:a",
                "libvorbis",
                "-q:a",
                "5",
                str(ogg_path),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if res.returncode != 0:
                raise RuntimeError(f"ffmpeg failed for {key}: {res.stderr}")
            size = ogg_path.stat().st_size
            print(f"GENERATED {ogg_path.name}: {size} bytes")
            if size <= 4096:
                raise RuntimeError(f"Generated OGG too small for {key}: {size} bytes")


if __name__ == "__main__":
    main()
