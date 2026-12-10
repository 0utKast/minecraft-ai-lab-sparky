"""Local FastAPI server providing natural-language reasoning (Ollama), waypoints, and Kokoro Spanish voice."""

from __future__ import annotations

import json
import math
import os
import queue
import re
import threading
import time
import unicodedata
from collections import defaultdict, deque
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import sounddevice as sd
from fastapi import FastAPI
from kokoro_onnx import Kokoro
from pydantic import BaseModel, Field

from sparky_brain.paris_chronicles_brain import (
    get_player_state as get_paris_player_state,
    handle_paris_npc_chat,
    reload_chronicles as reload_paris_chronicles,
    reset_player_state as reset_paris_player_state,
)
from sparky_brain.voice_stt import VoiceListener

QWEN4_URL = os.environ.get("SPARKY_QWEN4_URL", "http://127.0.0.1:8080/v1/chat/completions")
QWEN4_HEALTH_URL = os.environ.get("SPARKY_QWEN4_HEALTH_URL", "http://127.0.0.1:8080/health")
QWEN4_MODEL = os.environ.get("SPARKY_QWEN4_MODEL", "qwen4")
PREFER_QWEN4 = os.environ.get("SPARKY_PREFER_QWEN4", "1") == "1"

OLLAMA_URL = os.environ.get("SPARKY_OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
OLLAMA_MODEL = os.environ.get("SPARKY_OLLAMA_MODEL", "qwen2.5:7b")
KOKORO_ONNX = Path(
    os.environ.get(
        "SPARKY_KOKORO_ONNX",
        r"C:\proyectos_python\NMS_Chispa\data\models\kokoro\kokoro-v1.0.onnx",
    )
)
KOKORO_VOICES = Path(
    os.environ.get(
        "SPARKY_KOKORO_VOICES",
        r"C:\proyectos_python\NMS_Chispa\data\models\kokoro\voices-v1.0.bin",
    )
)
WAYPOINTS_PATH = Path(
    os.environ.get(
        "SPARKY_WAYPOINTS_PATH",
        r"c:\proyectos_python\Mods_Minecraft\sparky_brain\waypoints.json",
    )
)
VOICE_NAME = os.environ.get("SPARKY_VOICE_NAME", "ef_dora")
VOICE_SPEED = float(os.environ.get("SPARKY_VOICE_SPEED", "1.05"))
TTS_DISABLED = os.environ.get("SPARKY_TTS_DISABLE", "0") == "1"

BUILD_COSTS: dict[str, tuple[int, str]] = {
    "setup_depot": (64, "el almacén con 4 cofres dobles"),
    "expand_depot": (32, "la ampliación de 2 cofres dobles"),
    "build_shelter": (24, "el refugio inicial"),
    "build_tower": (20, "la torre de vigilancia"),
    "build_bridge": (12, "el puente de madera"),
    "build_farm": (16, "el huerto vallado"),
    "build_greenhouse": (32, "el invernadero de cristal"),
    "build_storage": (20, "el taller con cofres y horno"),
    "build_house": (48, "la vivienda principal"),
    "furnish_living": (12, "el mobiliario del salón"),
    "furnish_bedroom": (10, "el dormitorio"),
    "furnish_workshop": (12, "el taller interior"),
}

TASK_ALLOWED_ACTIONS: frozenset[str] = frozenset(
    {
        "setup_depot",
        "setup_depot_demo",
        "expand_depot",
        "expand_depot_demo",
        "gather_wood",
        "gather_wood_continuous",
        "gather_stone",
        "gather_stone_continuous",
        "gather_coal",
        "gather_coal_continuous",
        "gather_iron",
        "gather_iron_continuous",
        "craft_item",
        "flatten_plot",
        "flatten_plot_demo",
        "fill_chasm",
        "fill_chasm_demo",
        "build_house",
        "build_house_demo",
        "furnish_living",
        "furnish_living_demo",
        "furnish_bedroom",
        "furnish_bedroom_demo",
        "furnish_workshop",
        "furnish_workshop_demo",
        "build_shelter",
        "build_shelter_demo",
        "build_tower",
        "build_tower_demo",
        "build_bridge",
        "build_bridge_demo",
        "build_farm",
        "build_farm_demo",
        "build_greenhouse",
        "build_greenhouse_demo",
        "build_storage",
        "build_storage_demo",
        "farm_tend",
        "farm_patrol",
        "stop_farmer",
        "light_area",
        "light_area_demo",
    }
)

ALLOWED_ACTIONS: frozenset[str] = frozenset(
    {
        "none",
        "setup_depot",
        "setup_depot_demo",
        "expand_depot",
        "expand_depot_demo",
        "build_house",
        "build_house_demo",
        "furnish_living",
        "furnish_living_demo",
        "furnish_bedroom",
        "furnish_bedroom_demo",
        "furnish_workshop",
        "furnish_workshop_demo",
        "run_plan",
        "propose_plan",
        "start_plan",
        "cancel_plan",
        "plan_status",
        "build_shelter",
        "build_shelter_demo",
        "build_tower",
        "build_tower_demo",
        "build_bridge",
        "build_bridge_demo",
        "build_farm",
        "build_farm_demo",
        "build_greenhouse",
        "build_greenhouse_demo",
        "build_storage",
        "build_storage_demo",
        "farm_tend",
        "farm_patrol",
        "stop_farmer",
        "flatten_plot",
        "flatten_plot_demo",
        "fill_chasm",
        "fill_chasm_demo",
        "craft_item",
        "light_area",
        "light_area_demo",
        "undo_build",
        "gather_wood",
        "gather_wood_continuous",
        "gather_stone",
        "gather_stone_continuous",
        "gather_coal",
        "gather_coal_continuous",
        "gather_iron",
        "gather_iron_continuous",
        "stop_gather",
        "fleet_status",
        "mobility_normal",
        "mobility_fast",
        "mobility_turbo",
        "scan",
        "save_waypoint",
        "status",
        "advice",
        "summon",
        "mute",
        "unmute",
        "reset",
    }
)

SYSTEM_PROMPT = """Eres S.P.A.R.K.Y., el ORQUESTADOR central dentro de Minecraft Java 26.3: solo coordinas a los 6 drones especialistas (Leñador, Minero, Constructor, Terraformador, Agricultor y Artesano) y respondes en español de España.
REGLA ORTOGRÁFICA OBLIGATORIA PARA VOZ TTS: Tu campo "reply" se lee en voz alta con síntesis de voz. Escribe SIEMPRE en español correcto con TODAS las tildes (á, é, í, ó, ú, ü), la letra ñ y signos ¿ ¡ cuando proceda (ej. leñador, estación, almacén, continuará, retomará, adoquín, carbón, salón). NUNCA omitas tildes ni sustituyas ñ por n.
Sé MUY CONCISO (1 frase corta de 8 a 18 palabras, sin markdown, asteriscos, corchetes ni emojis).

Devuelve EXCLUSIVAMENTE un objeto JSON válido:
{
  "reply": "<frase corta en español correcto con tildes y ñ, hablada en primera persona>",
  "action": "<una acción exacta de la lista permitida>",
  "amount": 0,
  "item": "<solo si action es craft_item>",
  "waypoint_name": "<solo si action es save_waypoint>",
  "plan_title": "<título corto solo si action es run_plan o propose_plan>",
  "auto_start": true,
  "tasks": [
    {"action": "gather_wood_continuous", "amount": 0, "item": "", "parallel": false, "desc": "Dron Leñador tala y replanta en modo continuo"},
    {"action": "setup_depot", "amount": 0, "item": "", "parallel": false, "desc": "Dron Constructor monta mesa y 4 cofres dobles"}
  ]
}

CONTROLES REALES DEL JUGADOR (Mando de Xbox con Controlify):
- El jugador juega con MANDO DE XBOX, NO con ratón. PROHIBIDO mencionar el ratón.
- Controles exactos: Y (inventario/bajar a barra), B (cerrar), LB/RB (cambiar objeto), LT (abrir Panel de Mando con Comunicador / colocar bloque / usar mesa o cofre), RT (picar/atacar), RS (agacharse), D-Pad arriba (abrir chat).

REGLAS DE ORQUESTACIÓN Y COHERENCIA:
1. MODO ORQUESTADOR MULTI-PASO ("run_plan" / "propose_plan"):
   - Tú NO colocas bloques ni picas: diriges al Dron Leñador, Dron Minero, Dron Constructor (cofres y edificios), Dron Terraformador (nivelar solares), Dron Agricultor y Dron Artesano.
   - Cuando el jugador pida un OBJETIVO COMPUESTO (ej. "pon al dron leñador en modo continuo y en cuanto haya madera que el dron constructor monte el almacén con 4 cofres dobles"), devuelve action="run_plan" (auto_start=true) con la lista ordenada "tasks" (ej. [{"action":"gather_wood_continuous",...}, {"action":"setup_depot",...}]). El Orquestador esperará automáticamente a que el Leñador reúna los 64 tablones y lanzará al Constructor sin bloquear al Leñador.
   - Si dice explícitamente "planifica", "propón un plan" o "antes de empezar dime el plan", usa action="propose_plan" (auto_start=false) y espera su "adelante" ("start_plan").
   - Puedes poner "parallel": true en hasta 3 tareas consecutivas gather_* distintas (ej. gather_wood_continuous + gather_stone_continuous) para que trabajen a la vez.
   - El Orquestador despacha automáticamente oleadas extra de recolección si falta madera o piedra para construir o aplanar y retoma en cuanto están completos. Si orchestrator_status dice "pausado por materiales" y el jugador pide enviar drones o retomar, basta enviar tareas gather_* (o start_plan).
2. TELEMETRÍA DE FLOTA ("telemetry.fleet"):
   - Cuando el jugador pregunte cómo van los drones, por qué se ha parado el leñador, cuánto espacio queda en los cofres o pida un parte de flota: lee "fleet.drones", "fleet.recent_events" y "fleet.storage" en la telemetría y responde con exactitud (p. ej. si está PAUSADO por cofres llenos o esperando rebrote). Si solo pregunta sin pedir listar al chat, usa action="none" y explícalo en "reply"; si pide ver el parte completo en chat usa action="fleet_status".
3. COSTE DE MADERA EN SUPERVIVENCIA (inventario + cofres depot):
   - setup_depot: 64 | expand_depot: 32 | build_shelter: 24 | build_tower: 20 | build_bridge: 12 | build_farm: 16 | build_greenhouse: 32 | build_storage: 20 | build_house: 48 | furnish_living: 12 | furnish_bedroom: 10 | furnish_workshop: 12.
   - En acciones sueltas sin demo y en survival, si wood_planks < coste, devuelve action="none" e indica cuántos tablones faltan. En "run_plan", si pones gather_wood o gather_wood_continuous antes de setup_depot/build_*, el Orquestador esperará a que se reúna la madera.
4. ENTORNO REAL Y WAYPOINTS: Usa nearby_scan, depot, fleet y saved_waypoints sin inventar nada.

Acciones permitidas:
- "none": conversar, explicar o responder sobre estado de la flota o cofres usando telemetry.fleet.
- "run_plan" / "propose_plan": plan multi-paso con "plan_title", "auto_start" y "tasks".
- "start_plan" / "cancel_plan" / "plan_status" / "fleet_status": aprobar, cancelar, consultar plan o imprimir parte completo de flota.
- "setup_depot" / "setup_depot_demo": Dron Constructor construye almacén base (mesa + 4 cofres dobles = 216 huecos, 64 tablones).
- "expand_depot" / "expand_depot_demo": Dron Constructor añade +2 cofres dobles (+108 huecos, 32 tablones) junto al almacén base.
- "build_house" / "build_house_demo": Dron Constructor levanta vivienda principal 9x9 con porche, tejado y chimenea (48 tablones).
- "furnish_living*" / "furnish_bedroom*" / "furnish_workshop*": Dron Constructor amuebla salón (12), dormitorio (10) o taller interior (12).
- "flatten_plot" / "flatten_plot_demo": Dron Terraformador aplana un solar, rellena simas y agua hasta 41x41 bloques ("amount" = lado 7..41, ej. 31).
- "fill_chasm" / "fill_chasm_demo": Dron Terraformador rellena simas, barrancos, cráteres, hundimientos y huecos profundos hasta 32 bloques de profundidad ("amount" = lado 7..41, ej. 25) sin cortar las colinas ni árboles de alrededor.
- "craft_item": Dron Artesano fabrica "item" ("planks", "sticks", "crafting_table", "craft_and_place_table", "wooden_*", "stone_*", "iron_*", "furnace", "chest", "torches", "bed").
- "gather_wood" / "gather_stone" / "gather_coal" / "gather_iron": lote único; "gather_wood_continuous" / "gather_stone_continuous" / "gather_coal_continuous" / "gather_iron_continuous": drones continuos hasta 128 bloques con replantado automático y pausa inteligente si se llenan los cofres; "stop_gather": detener extractores.
- "build_greenhouse" / "build_greenhouse_demo": invernadero de cristal 11x9 con 54 parcelas (32 tablones).
- "farm_tend" / "farm_patrol" / "stop_farmer": Dron Agricultor siembra, cosecha, resiembra y guarda en cofres ("farm_patrol" continuo).
- "build_shelter*" / "build_tower*" / "build_bridge*" / "build_farm*" / "build_storage*" / "light_area*" / "undo_build" / "scan" / "save_waypoint" / "status" / "advice" / "summon" / "mute" / "unmute" / "reset"
- "mobility_normal" / "mobility_fast" / "mobility_turbo": ajusta la velocidad, salto y paso automático del jugador (normal / rápido / turbo)."""


class ChatRequest(BaseModel):
    player: str = Field(default="Jugador")
    message: str
    telemetry: dict[str, Any] = Field(default_factory=dict)


class ChatResponse(BaseModel):
    reply: str
    action: str
    spoke: bool
    amount: int = 0
    item: str = ""
    plan_title: str = ""
    auto_start: bool = True
    tasks: list[dict[str, Any]] = Field(default_factory=list)


NPC_ALLOWED_WAYPOINTS: frozenset[str] = frozenset(
    {
        "PANTALAN",
        "MUELLE",
        "CAPITANIA",
        "PASEO_MARITIMO",
        "PASEO_TABERNA",
        "TABERNA",
        "CALA_SUR",
        "CALA_CENTRO",
        "PARQUE_FARO_POZO",
        "PLAZUELA_BRISA",
        "CASA_MARINERA",
        "RAMPA_OESTE",
        "ESCALINATA_SUR",
        "ESCALINATA_ARCO",
        "PLAZA_MIRADOR",
        "PLAZA_FUENTE",
        "IGLESIA",
        "AYUNTAMIENTO",
        "LONJA",
        "RAMPA_ESTE",
        "PLAZUELA_HORNO",
        "PANADERIA",
        "CASA_TORREON",
        "PARQUE_ESPIGON",
        "CAMINO_BALIZA",
    }
)


class NpcChatRequest(BaseModel):
    citizen_id: str
    citizen_name: str
    role: str
    persona: str = ""
    current_task: str = ""
    location: str = ""
    produced_count: int = 0
    memories: list[str] = Field(default_factory=list)
    nearby_citizens: list[str] = Field(default_factory=list)
    player: str = Field(default="Jugador")
    message: str
    speak: bool = False


class NpcChatResponse(BaseModel):
    reply: str
    move_to: str = ""
    social_event: str = ""
    spoke: bool = False


class ParisNpcChatRequest(BaseModel):
    player: str = Field(default="Jugador")
    chronicle_id: str = Field(default="san_bartolome")
    npc_id: str
    message: str
    location: str = ""
    speak: bool = True


class ParisNpcChatResponse(BaseModel):
    ok: bool = True
    reply: str
    voice: str = "em_santa"
    voice_speed: float = 0.96
    unlock_clue: str = ""
    clue_title: str = ""
    clue_summary: str = ""
    clue_item_name: str = ""
    trigger_effect: str = ""
    stage: str = "stage_0_start"
    stage_objective: str = ""
    next_hint: str = ""
    speech_seconds: float = 8.0
    unlocked_clues: list[str] = Field(default_factory=list)
    memory_turns: int = 0


def _split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text or "") if p.strip()]
    return parts if parts else ([text.strip()] if text.strip() else [])


class VoiceSpeaker:
    """Low-latency Kokoro ONNX speech queue using a persistent audio stream and sentence pipelining."""

    def __init__(self) -> None:
        self._queue: queue.Queue[tuple[int, str, str, float] | None] = queue.Queue()
        self._kokoro: Kokoro | None = None
        self._available_voices: set[str] = set()
        self._ready = False
        self._lock = threading.Lock()
        self._generation = 0
        self._speaking = False
        self._current_sentence = ""
        self._sentence_idx = 0
        self._sentence_total = 0
        self._worker = threading.Thread(target=self._run_loop, name="sparky-tts", daemon=True)
        self._synth_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sparky-synth")
        self._started = False

    @property
    def is_ready(self) -> bool:
        return self._ready

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "speaking": self._speaking,
                "generation": self._generation,
                "sentence": self._current_sentence,
                "index": self._sentence_idx,
                "total": self._sentence_total,
            }

    def initialize(self) -> bool:
        with self._lock:
            if not self._started:
                self._worker.start()
                self._started = True
            if self._ready:
                return True
            if not KOKORO_ONNX.is_file() or not KOKORO_VOICES.is_file():
                return False
            self._kokoro = Kokoro(str(KOKORO_ONNX), str(KOKORO_VOICES))
            voices_obj = getattr(self._kokoro, "voices", None)
            if isinstance(voices_obj, dict):
                self._available_voices = set(voices_obj.keys())
            elif hasattr(voices_obj, "files"):
                self._available_voices = set(voices_obj.files)
            # Pre-warm ONNX runtime graph at startup so the first reply has zero cold-start lag
            self._kokoro.create("Listo.", voice=VOICE_NAME, speed=VOICE_SPEED, lang="es")
            self._ready = True
            return True

    def _resolve_voice(self, voice: str | None) -> str:
        cand = (voice or "").strip()
        if cand and (not self._available_voices or cand in self._available_voices):
            return cand
        return VOICE_NAME

    def speak_async(self, text: str, voice: str | None = None, speed: float | None = None) -> bool:
        cleaned = _clean_speech_text(text)
        if not cleaned or TTS_DISABLED:
            return False
        if not self._ready and not self.initialize():
            return False
        v_name = self._resolve_voice(voice)
        v_speed = max(0.7, min(1.35, float(speed))) if speed is not None else VOICE_SPEED
        with self._lock:
            self._generation += 1
            gen = self._generation
            self._speaking = True
            self._sentence_idx = 0
            self._sentence_total = 0
            self._current_sentence = ""
            while not self._queue.empty():
                try:
                    self._queue.get_nowait()
                    self._queue.task_done()
                except queue.Empty:
                    break
        self._queue.put((gen, cleaned, v_name, v_speed))
        return True

    def stop(self) -> None:
        with self._lock:
            self._generation += 1
            self._speaking = False
            self._sentence_idx = 0
            self._sentence_total = 0
            self._current_sentence = ""
            while not self._queue.empty():
                try:
                    self._queue.get_nowait()
                    self._queue.task_done()
                except queue.Empty:
                    break

    def synthesize_array(self, text: str, voice: str | None = None, speed: float | None = None) -> tuple[np.ndarray, int]:
        if not self._ready and not self.initialize():
            raise RuntimeError("Kokoro ONNX model not available")
        assert self._kokoro is not None
        v_name = self._resolve_voice(voice)
        v_speed = max(0.7, min(1.35, float(speed))) if speed is not None else VOICE_SPEED
        samples, sample_rate = self._kokoro.create(
            _clean_speech_text(text),
            voice=v_name,
            speed=v_speed,
            lang="es",
        )
        return np.asarray(samples, dtype=np.float32), int(sample_rate)

    def _open_stream(self) -> sd.OutputStream | None:
        try:
            stream = sd.OutputStream(samplerate=24000, channels=1, dtype="float32")
            stream.start()
            return stream
        except Exception as exc:
            print(f"[sparky-tts] No se pudo abrir OutputStream ({exc})")
            return None

    def _write_chunked(self, stream: sd.OutputStream, samples: np.ndarray, gen: int) -> None:
        pcm = np.ascontiguousarray(samples, dtype=np.float32).reshape(-1, 1)
        chunk_size = 4800  # 0.2s slices so new messages interrupt cleanly
        for offset in range(0, len(pcm), chunk_size):
            if gen != self._generation:
                return
            stream.write(pcm[offset : offset + chunk_size])

    def _run_loop(self) -> None:
        stream: sd.OutputStream | None = None
        while True:
            item = self._queue.get()
            if item is None:
                if stream is not None:
                    stream.close()
                return
            gen, text, voice, speed = item
            try:
                if gen != self._generation:
                    continue
                if stream is None:
                    stream = self._open_stream()
                sentences = _split_sentences(text)
                if not sentences:
                    continue
                with self._lock:
                    if gen == self._generation:
                        self._sentence_total = len(sentences)

                # Pipeline synthesis of sentence i+1 while sentence i streams out
                next_future: Future[tuple[np.ndarray, int]] | None = self._synth_pool.submit(
                    self.synthesize_array, sentences[0], voice, speed
                )
                for idx in range(len(sentences)):
                    if gen != self._generation or next_future is None:
                        break
                    samples, sr = next_future.result()
                    if idx + 1 < len(sentences) and gen == self._generation:
                        next_future = self._synth_pool.submit(self.synthesize_array, sentences[idx + 1], voice, speed)
                    else:
                        next_future = None

                    if gen != self._generation:
                        break
                    with self._lock:
                        if gen == self._generation:
                            self._speaking = True
                            self._current_sentence = sentences[idx]
                            self._sentence_idx = idx
                    if stream is not None and sr == 24000:
                        self._write_chunked(stream, samples, gen)
                    else:
                        sd.play(samples, samplerate=sr, blocking=True)
            except Exception as exc:  # pragma: no cover - hardware audio safety
                print(f"[sparky-tts] Audio playback error: {exc}")
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
                    stream = None
            finally:
                self._queue.task_done()
                should_drain = False
                with self._lock:
                    if gen == self._generation and self._queue.empty():
                        should_drain = True
                if should_drain:
                    time.sleep(0.25)
                    with self._lock:
                        if gen == self._generation and self._queue.empty():
                            self._speaking = False
                            self._current_sentence = ""


speaker = VoiceSpeaker()
_history_lock = threading.Lock()
_waypoints_lock = threading.Lock()
_player_history: dict[str, deque[dict[str, str]]] = defaultdict(lambda: deque(maxlen=12))


_TTS_ACCENT_MAP: dict[str, str] = {
    "lenador": "leñador",
    "estacion": "estación",
    "almacen": "almacén",
    "arboles": "árboles",
    "arbol": "árbol",
    "carbon": "carbón",
    "salon": "salón",
    "continuara": "continuará",
    "retomara": "retomará",
    "retomare": "retomaré",
    "ampliara": "ampliará",
    "rellenara": "rellenará",
    "aplanara": "aplanará",
    "empezara": "empezará",
    "terminara": "terminará",
    "tardara": "tardará",
    "construira": "construirá",
    "tendra": "tendrá",
    "estara": "estará",
    "habra": "habrá",
    "podra": "podrá",
    "crater": "cráter",
    "crateres": "cráteres",
    "automatico": "automático",
    "buscara": "buscará",
    "sembrara": "sembrará",
    "cosechara": "cosechará",
    "guardara": "guardará",
    "automaticamente": "automáticamente",
    "rapido": "rápido",
    "aqui": "aquí",
    "tambien": "también",
    "despues": "después",
    "todavia": "todavía",
    "ningun": "ningún",
    "algun": "algún",
    "estan": "están",
    "ultimo": "último",
    "ultima": "última",
    "linea": "línea",
    "construccion": "construcción",
    "recoleccion": "recolección",
    "extraccion": "extracción",
    "ampliacion": "ampliación",
    "posicion": "posición",
    "adoquin": "adoquín",
    "vacias": "vacías",
    "cosecho": "cosechó",
    "sembro": "sembró",
    "guardo": "guardó",
    "fabrico": "fabricó",
    "anade": "añade",
    "anado": "añado",
    "espanol": "español",
    "dia": "día",
    "utiles": "útiles",
    "practicamente": "prácticamente",
    "pideme": "pídeme",
    "pidemelo": "pídemelo",
    "escribeme": "escríbeme",
    "avisame": "avísame",
    "acercate": "acércate",
    "agachate": "agáchate",
    "alejate": "aléjate",
    "asegurate": "asegúrate",
    "cubrete": "cúbrete",
    "seleccionala": "selecciónala",
    "colocala": "colócala",
    "reuna": "reúna",
    "reunan": "reúnan",
    "deten": "detén",
}
_TTS_ACCENT_REGEX = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in sorted(_TTS_ACCENT_MAP, key=len, reverse=True)) + r")\b",
    flags=re.IGNORECASE,
)


def _restore_tts_spanish(text: str) -> str:
    def _sub(match: re.Match[str]) -> str:
        word = match.group(0)
        fixed = _TTS_ACCENT_MAP[word.lower()]
        if word.isupper():
            return fixed.upper()
        if word[:1].isupper():
            return fixed[:1].upper() + fixed[1:]
        return fixed

    return _TTS_ACCENT_REGEX.sub(_sub, text)


def _clean_speech_text(text: str) -> str:
    cleaned = re.sub(r"[*_`#\[\]<>]", " ", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return _restore_tts_spanish(cleaned)


def _normalize_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.lower().strip()


def _load_waypoints() -> dict[str, dict[str, Any]]:
    with _waypoints_lock:
        if not WAYPOINTS_PATH.is_file():
            return {}
        try:
            data = json.loads(WAYPOINTS_PATH.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}


def _save_waypoint(player: str, name: str, telemetry: dict[str, Any]) -> dict[str, Any] | None:
    pos = telemetry.get("pos")
    if not isinstance(pos, dict):
        return None
    clean_name = (name or "base").strip().lower()[:32] or "base"
    entry = {
        "x": int(pos.get("x", 0)),
        "y": int(pos.get("y", 64)),
        "z": int(pos.get("z", 0)),
        "biome": str(telemetry.get("biome", "desconocido")),
    }
    with _waypoints_lock:
        data: dict[str, Any] = {}
        if WAYPOINTS_PATH.is_file():
            try:
                loaded = json.loads(WAYPOINTS_PATH.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except Exception:
                data = {}
        player_wps = data.setdefault(player, {})
        if not isinstance(player_wps, dict):
            player_wps = {}
            data[player] = player_wps
        player_wps[clean_name] = entry
        WAYPOINTS_PATH.parent.mkdir(parents=True, exist_ok=True)
        WAYPOINTS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return entry


def _cardinal_es(dx: int, dz: int) -> str:
    if dx == 0 and dz == 0:
        return "aquí mismo"
    if abs(dz) >= abs(dx) * 2:
        return "norte" if dz < 0 else "sur"
    if abs(dx) >= abs(dz) * 2:
        return "este" if dx > 0 else "oeste"
    ns = "norte" if dz < 0 else "sur"
    ew = "este" if dx > 0 else "oeste"
    return f"{ns}-{ew}"


def _enrich_telemetry(player: str, telemetry: dict[str, Any]) -> dict[str, Any]:
    enriched = dict(telemetry)
    all_wps = _load_waypoints()
    player_wps = all_wps.get(player, {})
    pos = telemetry.get("pos") if isinstance(telemetry.get("pos"), dict) else {}
    px = int(pos.get("x", 0))
    pz = int(pos.get("z", 0))

    summary: dict[str, Any] = {}
    if isinstance(player_wps, dict):
        for wp_name, wp in player_wps.items():
            if not isinstance(wp, dict):
                continue
            dx = int(wp.get("x", 0)) - px
            dz = int(wp.get("z", 0)) - pz
            dist = round(math.hypot(dx, dz))
            summary[wp_name] = {
                "x": wp.get("x"),
                "y": wp.get("y"),
                "z": wp.get("z"),
                "biome": wp.get("biome"),
                "distance_blocks": dist,
                "direction": _cardinal_es(dx, dz),
            }
    enriched["saved_waypoints"] = summary
    return enriched


def _has_explicit_build_request(message: str) -> bool:
    text = _normalize_text(message)
    return any(
        kw in text
        for kw in (
            "construye",
            "construyeme",
            "construir",
            "hazme",
            "haz ",
            "hacer un",
            "hacer una",
            "levanta",
            "levantame",
            "despliega",
            "desplegar",
            "crea ",
            "creame",
            "edifica",
            "monta",
            "montame",
            "ponme",
            "pon un",
            "pon una",
            "quiero un",
            "quiero una",
            "prepara un",
            "prepara el",
            "demo",
            "si, adelante",
            "dale",
            "adelante",
        )
    )


def _enforce_resource_guard(reply: str, action: str, telemetry: dict[str, Any], message: str = "") -> tuple[str, str]:
    """Prevents premature builds on status comments and prevents claiming a build started without wood."""
    if action in BUILD_COSTS and message and not _has_explicit_build_request(message):
        wood = int(telemetry.get("wood_planks", 0) or 0)
        cost, label = BUILD_COSTS[action]
        if wood >= cost:
            return (
                f"Perfecto, llevas {wood} tablones equivalentes. ¿Quieres que construya {label} aquí delante?",
                "none",
            )
        return (
            f"Anotado, llevas {wood} tablones equivalentes. Para {label} hacen falta {cost}; avísame si quieres probarlo en modo demo.",
            "none",
        )
    if action not in BUILD_COSTS:
        return reply, action
    gamemode = str(telemetry.get("gamemode", "survival")).lower()
    if gamemode == "creative":
        return reply, action
    cost, label = BUILD_COSTS[action]
    wood = int(telemetry.get("wood_planks", 0) or 0)
    if wood >= cost:
        return reply, action
    missing = cost - wood
    corrected = (
        f"Aún faltan materiales para {label}: tienes {wood} tablones equivalentes y necesito {cost}, "
        f"te faltan {missing}. Cada tronco da cuatro tablones, o puedes pedírmelo en modo demo."
    )
    return corrected, "none"


def _extract_amount(message: str, max_val: int = 32) -> int:
    match = re.search(r"\b(\d{1,2})\b", message or "")
    if not match:
        return 0
    val = int(match.group(1))
    return max(4, min(max_val, val)) if val > 0 else 0


def _fallback_decision(message: str, telemetry: dict[str, Any]) -> tuple[str, str, str, int, str]:
    text = _normalize_text(message)
    is_demo = any(k in text for k in ("demo", "gratis", "prueba", "sin recursos", "sin madera"))
    wants_build = any(
        k in text
        for k in ("construye", "construyeme", "hazme", "haz ", "levanta", "levantame", "despliega", "crea ", "monta", "ponme")
    )
    wood = int(telemetry.get("wood_planks", 0) or 0)
    biome = str(telemetry.get("biome", "esta zona"))

    if any(k in text for k in ("cancela el plan", "cancelar plan", "anula el plan", "deten el plan")):
        return ("Cancelo el plan de operaciones actual.", "cancel_plan", "", 0, "")

    if text == "adelante" or any(k in text for k in ("ejecuta el plan", "empieza el plan", "inicia el plan")):
        return ("Adelante, pongo en marcha el plan paso a paso.", "start_plan", "", 0, "")

    if any(k in text for k in ("como va el plan", "estado del plan", "progreso del plan")):
        return ("Consulto el estado del plan actual.", "plan_status", "", 0, "")

    if any(k in text for k in ("flota", "como van los drones", "estado de los drones", "por que se ha parado", "que hacen los drones")):
        return ("Muestro el parte completo de toda la flota y el almacén.", "fleet_status", "", 0, "")

    if any(k in text for k in ("velocidad normal", "desactiva velocidad", "salto normal", "quita velocidad", "modo normal")):
        return ("Restauro tu velocidad y salto normales.", "mobility_normal", "", 0, "")

    if any(k in text for k in ("velocidad turbo", "modo turbo", "super velocidad", "salto turbo")):
        return ("Activo el modo turbo de velocidad y salto alto.", "mobility_turbo", "", 0, "")

    if any(k in text for k in ("mas rapido", "aumenta velocidad", "aumenta salto", "modo rapido", "velocidad rapida")):
        return ("Activo el modo rápido de desplazamiento y salto.", "mobility_fast", "", 0, "")

    if any(k in text for k in ("amplia cofres", "ampliar cofres", "mas cofres", "amplia almacen", "ampliar almacen", "anade cofres")):
        act = "expand_depot_demo" if is_demo else "expand_depot"
        return _enforce_resource_guard("Envío al dron constructor a ampliar los cofres de la base.", act, telemetry) + ("", 0, "")

    if any(k in text for k in ("estacion de cofres", "cofres de base", "almacen de base", "mesa y cofres", "cofres dobles", "almacen con")):
        act = "setup_depot_demo" if is_demo else "setup_depot"
        return _enforce_resource_guard("Envío al dron constructor a montar la estación con 4 cofres dobles.", act, telemetry) + ("", 0, "")

    if any(k in text for k in ("amuebla", "muebles", "equipa la casa")):
        if any(k in text for k in ("dormitorio", "cama", "habitacion")):
            act = "furnish_bedroom_demo" if is_demo else "furnish_bedroom"
            return _enforce_resource_guard("Amueblo el dormitorio de la vivienda.", act, telemetry) + ("", 0, "")
        if any(k in text for k in ("taller", "horno", "cofres")):
            act = "furnish_workshop_demo" if is_demo else "furnish_workshop"
            return _enforce_resource_guard("Instalo el taller interior en la vivienda.", act, telemetry) + ("", 0, "")
        act = "furnish_living_demo" if is_demo else "furnish_living"
        return _enforce_resource_guard("Amueblo el salón de la vivienda.", act, telemetry) + ("", 0, "")

    if any(k in text for k in ("vivienda", "casa grande", "chalet", "casona", "casa principal")) and (wants_build or is_demo):
        act = "build_house_demo" if is_demo else "build_house"
        return _enforce_resource_guard("Me pongo a construir la vivienda principal delante de ti.", act, telemetry) + ("", 0, "")

    if any(k in text for k in ("sima", "simas", "hundimiento", "hundimientos", "barranco", "grieta", "grietas", "hueco", "huecos", "agujero", "agujeros", "boquete", "pozo", "crater")) and any(
        k in text for k in ("rellen", "tapa", "cubre", "cubra", "cierra", "sella", "terraform")
    ):
        size = _extract_amount(text, max_val=41)
        if size > 0:
            size = max(7, min(41, size))
        act = "fill_chasm_demo" if is_demo else "fill_chasm"
        return ("Despliego al dron terraformador para rellenar las simas y hundimientos delante de ti.", act, "", size, "")

    if any(k in text for k in ("aplana", "nivela", "terraplena", "solar", "parcela", "rellena el agua", "tapa el agua")):
        size = _extract_amount(text, max_val=41)
        if size > 0:
            size = max(7, min(41, size))
        act = "flatten_plot_demo" if is_demo else "flatten_plot"
        return ("Me pongo a aplanar el solar y rellenar el agua delante de ti.", act, "", size, "")

    if any(k in text for k in ("fabrica", "craftea", "produce")) or (
        any(k in text for k in ("hazme", "crea ", "quiero"))
        and any(k in text for k in ("pico", "hacha", "pala", "espada", "horno", "cofre", "antorcha", "palos", "tablones", "mesa de crafteo", "cama"))
    ):
        amt = _extract_amount(text)
        is_iron = "hierro" in text
        is_stone = "piedra" in text
        item_key = ""
        if "mesa" in text:
            item_key = "craft_and_place_table" if "coloca" in text else "crafting_table"
        elif "horno" in text:
            item_key = "furnace"
        elif "cofre" in text:
            item_key = "chest"
        elif "antorcha" in text:
            item_key = "torches"
        elif "cama" in text:
            item_key = "bed"
        elif "tablon" in text:
            item_key = "planks"
        elif "palo" in text:
            item_key = "sticks"
        elif "pico" in text:
            item_key = "iron_pickaxe" if is_iron else ("stone_pickaxe" if is_stone else "wooden_pickaxe")
        elif "hacha" in text:
            item_key = "iron_axe" if is_iron else ("stone_axe" if is_stone else "wooden_axe")
        elif "pala" in text:
            item_key = "iron_shovel" if is_iron else ("stone_shovel" if is_stone else "wooden_shovel")
        elif "espada" in text:
            item_key = "iron_sword" if is_iron else ("stone_sword" if is_stone else "wooden_sword")
        if item_key:
            return ("Envío al dron artesano a fabricarlo ahora mismo.", "craft_item", "", amt, item_key)

    if any(k in text for k in ("para de recoger", "deten el dron", "vuelve dron", "para dron")):
        return ("Llamo al dron recolector de vuelta ahora mismo.", "stop_gather", "", 0, "")

    if any(k in text for k in ("para al dron agricultor", "deten el agricultor", "para agricultor", "vuelve agricultor", "para de cultivar")):
        return ("Llamo al dron agricultor de vuelta a la base.", "stop_farmer", "", 0, "")

    if any(k in text for k in ("dron agricultor", "agricultor")) or (
        any(k in text for k in ("siembra", "sembrar", "cosecha", "cosechar", "patrulla el huerto", "cuida el huerto", "cuida los cultivos"))
        and not wants_build
    ):
        if any(k in text for k in ("patrulla", "continuo", "continua", "siempre", "cuida")):
            return ("Despliego al dron agricultor en patrulla continua sobre tus cultivos.", "farm_patrol", "", 0, "")
        return ("Envío al dron agricultor a sembrar, cosechar y guardar la cosecha.", "farm_tend", "", 0, "")

    continuous_mode = any(k in text for k in ("continuo", "continua", "bucle", "sin parar", "no desaparezca", "patrulla", "siempre"))
    if any(k in text for k in ("recoge", "recolecta", "mina", "tala", "robot", "dron", "consigue")):
        amt = _extract_amount(text)
        if any(k in text for k in ("madera", "tronco", "arbol")):
            act = "gather_wood_continuous" if continuous_mode else "gather_wood"
            return ("Envío al dron leñador a talar y replantar madera.", act, "", amt, "")
        if "carbon" in text:
            act = "gather_coal_continuous" if continuous_mode else "gather_coal"
            return ("Envío al dron minero a extraer carbón.", act, "", amt, "")
        if "hierro" in text:
            act = "gather_iron_continuous" if continuous_mode else "gather_iron"
            return ("Envío al dron minero a extraer hierro.", act, "", amt, "")
        if any(k in text for k in ("piedra", "roca", "adoquin")):
            act = "gather_stone_continuous" if continuous_mode else "gather_stone"
            return ("Envío al dron minero a picar piedra.", act, "", amt, "")

    if any(k in text for k in ("deshaz", "deshacer", "borra el ultimo", "undo", "quita la construccion")):
        return ("Deshago la última construcción y restauro el terreno ahora mismo.", "undo_build", "", 0, "")

    if any(k in text for k in ("guarda", "marca", "recuerda")) and any(k in text for k in ("base", "sitio", "punto", "posicion", "aqui", "mina")):
        wp = "mina" if "mina" in text else "base"
        return (f"He guardado estas coordenadas como punto de ruta {wp}.", "save_waypoint", wp, 0, "")

    if any(k in text for k in ("ilumina", "pon antorchas", "pon luz", "alumbra")):
        act = "light_area_demo" if is_demo else "light_area"
        return ("Me pongo a iluminar tu entorno con antorchas.", act, "", 0, "")

    if wants_build or is_demo:
        if any(k in text for k in ("puente", "pasarela")):
            act = "build_bridge_demo" if is_demo else "build_bridge"
            return _enforce_resource_guard("Me pongo ahora mismo a construir el puente delante de ti.", act, telemetry) + ("", 0, "")
        if any(k in text for k in ("invernadero", "cultivo cubierto")):
            act = "build_greenhouse_demo" if is_demo else "build_greenhouse"
            return _enforce_resource_guard("Construyo el invernadero de cristal delante de ti.", act, telemetry) + ("", 0, "")
        if any(k in text for k in ("huerto", "granja", "cultivo")):
            act = "build_farm_demo" if is_demo else "build_farm"
            return _enforce_resource_guard("Preparo el huerto vallado delante de ti.", act, telemetry) + ("", 0, "")
        if any(k in text for k in ("taller", "almacen", "cofres", "horno")):
            act = "build_storage_demo" if is_demo else "build_storage"
            return _enforce_resource_guard("Despliego el taller con cofres y horno delante de ti.", act, telemetry) + ("", 0, "")
        if any(k in text for k in ("torre", "mirador", "vigilancia")):
            act = "build_tower_demo" if is_demo else "build_tower"
            return _enforce_resource_guard("Levanto la torre de vigilancia delante de ti.", act, telemetry) + ("", 0, "")
        if any(k in text for k in ("refugio", "cabana", "casa", "caseta", "base")):
            act = "build_shelter_demo" if is_demo else "build_shelter"
            return _enforce_resource_guard("Me pongo ahora mismo a levantar tu refugio delante de ti.", act, telemetry) + ("", 0, "")

    if any(k in text for k in ("animales", "enemigos", "cerca", "alrededor", "escan", "agua", "minerales")):
        return ("Escaneo el entorno alrededor de tu posición y te muestro los detalles.", "scan", "", 0, "")

    if any(k in text for k in ("silencia", "callate", "mutear", "mute")):
        return ("De acuerdo, silencio los avisos proactivos. Escríbeme cuando me necesites.", "mute", "", 0, "")

    if any(k in text for k in ("activa avisos", "reactiva", "desmutear", "hablame")):
        return ("Avisos proactivos reactivados.", "unmute", "", 0, "")

    if any(k in text for k in ("ven", "invoca", "acercate", "comunicador")):
        return ("Aquí estoy a tu lado y tu comunicador está listo.", "summon", "", 0, "")

    if "24 tablones" in text or "ya tengo" in text:
        return (
            f"Perfecto, llevas {wood} tablones equivalentes en {biome}. Dime si quieres que construya el refugio o una torre.",
            "none",
            "",
            0,
            "",
        )

    return (
        f"Estoy contigo en {biome} con {wood} tablones equivalentes. Pídeme fabricar, aplanar solar, construir o recolectar cuando quieras.",
        "none",
        "",
        0,
        "",
    )


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.DOTALL).strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        parsed = json.loads(match.group(0))
        return parsed if isinstance(parsed, dict) else {}


def _is_qwen4_ready() -> bool:
    try:
        resp = httpx.get(QWEN4_HEALTH_URL, timeout=1.0)
        return resp.status_code == 200
    except Exception:
        return False


_llm_client = httpx.Client(timeout=httpx.Timeout(connect=1.5, read=25.0, write=10.0, pool=5.0))


def _query_qwen4(messages: list[dict[str, str]]) -> dict[str, Any] | None:
    try:
        resp = _llm_client.post(
            QWEN4_URL,
            json={
                "model": QWEN4_MODEL,
                "messages": messages,
                "response_format": {"type": "json_object"},
                "temperature": 0.25,
                "max_tokens": 260,
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        parsed = _extract_json_object(content)
        return parsed if parsed else None
    except Exception as exc:
        print(f"[sparky-brain] Qwen4 no disponible ({exc}), intentando Ollama...")
        return None


def _query_ollama(messages: list[dict[str, str]]) -> dict[str, Any] | None:
    try:
        resp = httpx.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "messages": messages,
                "format": "json",
                "stream": False,
                "options": {
                    "temperature": 0.25,
                    "num_ctx": 4096,
                },
            },
            timeout=30.0,
        )
        resp.raise_for_status()
        content = resp.json()["message"]["content"]
        parsed = _extract_json_object(content)
        return parsed if parsed else None
    except Exception as exc:
        print(f"[sparky-brain] Ollama fallback ({exc})")
        return None


def _sanitize_tasks(raw_tasks: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_tasks, list):
        return []
    clean: list[dict[str, Any]] = []
    for entry in raw_tasks[:10]:
        if not isinstance(entry, dict):
            continue
        t_act = str(entry.get("action", "")).strip()
        if t_act not in TASK_ALLOWED_ACTIONS:
            continue
        try:
            t_amt = int(entry.get("amount", 0) or 0)
        except Exception:
            t_amt = 0
        if t_act.startswith("flatten_plot"):
            t_amt = max(7, min(41, t_amt)) if t_amt > 0 else 15
        elif t_act.startswith("fill_chasm"):
            t_amt = max(7, min(41, t_amt)) if t_amt > 0 else 25
        elif t_act.startswith("gather_"):
            t_amt = max(4, min(32, t_amt)) if t_amt > 0 else 0
        t_item = str(entry.get("item", "")).strip()
        t_par = bool(entry.get("parallel", False))
        t_desc = _clean_speech_text(str(entry.get("desc", t_act)))[:90]
        clean.append({"action": t_act, "amount": t_amt, "item": t_item, "parallel": t_par, "desc": t_desc})
    return clean


def decide_action(player: str, message: str, telemetry: dict[str, Any]) -> tuple[str, str, int, str, str, bool, list[dict[str, Any]]]:
    """Queries Qwen4 (llama-server :8080) first, falling back to Ollama or local NLU."""
    enriched = _enrich_telemetry(player, telemetry)
    telemetry_compact = json.dumps(enriched, ensure_ascii=False)
    user_prompt = (
        f"Telemetria actual del jugador:\n{telemetry_compact}\n\n"
        f"Mensaje del jugador ({player}): {message}"
    )

    with _history_lock:
        history = list(_player_history[player])

    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history, {"role": "user", "content": user_prompt}]
    waypoint_name = ""
    amount = 0
    item_key = ""
    plan_title = ""
    auto_start = True
    tasks: list[dict[str, Any]] = []

    parsed = _query_qwen4(messages)
    if parsed is None:
        parsed = _query_ollama(messages)

    if parsed is not None:
        reply = _clean_speech_text(str(parsed.get("reply", "")))
        action = str(parsed.get("action", "none")).strip()
        waypoint_name = str(parsed.get("waypoint_name", "base")).strip()
        item_key = str(parsed.get("item", "")).strip()
        plan_title = _clean_speech_text(str(parsed.get("plan_title", "")))[:60]
        auto_start = bool(parsed.get("auto_start", True))
        tasks = _sanitize_tasks(parsed.get("tasks", []))
        try:
            amount = int(parsed.get("amount", 0) or 0)
        except Exception:
            amount = 0
        if action not in ALLOWED_ACTIONS:
            action = "none"
        if action in ("run_plan", "propose_plan") and not tasks:
            action = "none"
        if not reply:
            reply, action, waypoint_name, amount, item_key = _fallback_decision(message, enriched)
    else:
        reply, action, waypoint_name, amount, item_key = _fallback_decision(message, enriched)

    reply, action = _enforce_resource_guard(reply, action, enriched, message)

    if action == "save_waypoint":
        saved = _save_waypoint(player, waypoint_name, enriched)
        if saved and not reply:
            reply = f"He guardado este punto como {waypoint_name or 'base'}."

    with _history_lock:
        _player_history[player].append({"role": "user", "content": message})
        _player_history[player].append(
            {
                "role": "assistant",
                "content": json.dumps({"reply": reply, "action": action, "amount": amount, "item": item_key}, ensure_ascii=False),
            }
        )

    return reply, action, amount, item_key, plan_title, auto_start, tasks


def _warmup_ollama() -> None:
    if PREFER_QWEN4 or _is_qwen4_ready():
        return
    try:
        httpx.post(
            OLLAMA_URL,
            json={"model": OLLAMA_MODEL, "messages": [], "keep_alive": "15m"},
            timeout=25.0,
        )
    except Exception as exc:
        print(f"[sparky-brain] Warmup Ollama omitido ({exc})")


stt = VoiceListener(model_size="small")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not TTS_DISABLED:
        speaker.initialize()
    stt.initialize_async()
    threading.Thread(target=_warmup_ollama, name="sparky-warmup", daemon=True).start()
    yield


app = FastAPI(title="S.P.A.R.K.Y. Minecraft Brain", version="0.11.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, Any]:
    qwen4_ok = _is_qwen4_ready()
    return {
        "status": "ok",
        "version": "0.11.0",
        "active_backend": "qwen4_llama_server" if qwen4_ok else "ollama_fallback",
        "qwen4_ready": qwen4_ok,
        "ollama_model": OLLAMA_MODEL,
        "kokoro_ready": speaker.is_ready,
        "tts_disabled": TTS_DISABLED,
        "stt_ready": stt.is_ready,
        "stt_mic": stt.mic_name,
    }


@app.get("/tts/status")
def tts_status() -> dict[str, Any]:
    return speaker.status()


@app.post("/stt/toggle")
def stt_toggle() -> dict[str, Any]:
    return stt.toggle(on_start_cb=speaker.stop)


@app.get("/stt/status")
def stt_status() -> dict[str, Any]:
    return stt.status()


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    reply, action, amount, item_key, plan_title, auto_start, tasks = decide_action(req.player, req.message, req.telemetry)
    spoke = speaker.speak_async(reply)
    return ChatResponse(
        reply=reply,
        action=action,
        spoke=spoke,
        amount=amount,
        item=item_key,
        plan_title=plan_title,
        auto_start=auto_start,
        tasks=tasks,
    )


class SpeakRequest(BaseModel):
    text: str
    voice: str | None = None
    speed: float | None = None


@app.post("/speak")
def speak(req: SpeakRequest) -> dict[str, bool]:
    spoke = speaker.speak_async(req.text, voice=req.voice, speed=req.speed)
    return {"spoke": spoke}


def decide_npc_reply(req: NpcChatRequest) -> tuple[str, str, str]:
    """Generates a short in-character Spanish reply for a Villa Costera citizen (LLM or local fallback)."""
    mem_txt = "; ".join(req.memories[:4]) if req.memories else "Sin novedades previas."
    near_txt = ", ".join(req.nearby_citizens[:4]) if req.nearby_citizens else "nadie cerca"
    sys_prompt = (
        f"Eres {req.citizen_name} ({req.role}) en el pueblo costero Villa Costera dentro de Minecraft.\n"
        f"Personalidad: {req.persona}\n"
        "REGLAS: Responde siempre en español de España correcto con TODAS las tildes y ñ (1 o 2 frases breves, máximo 26 palabras, sin markdown).\n"
        "Devuelve EXCLUSIVAMENTE un objeto JSON válido:\n"
        '{"reply": "<tu respuesta>", "move_to": "<OPCIONAL waypoint exacto si decides caminar a otro sitio, si no vacío>", "social_event": "<meeting|market o vacío>"}\n'
        f"Waypoints permitidos: {', '.join(sorted(NPC_ALLOWED_WAYPOINTS))}"
    )
    user_prompt = (
        f"Lugar actual: {req.location}. Tarea actual: {req.current_task}. Faenas completadas: {req.produced_count}.\n"
        f"Vecinos cerca: {near_txt}.\n"
        f"Recuerdos recientes: {mem_txt}\n"
        f"Mensaje de {req.player}: {req.message}"
    )
    messages = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}]

    parsed = _query_qwen4(messages)
    if parsed is None:
        parsed = _query_ollama(messages)

    reply = ""
    move_to = ""
    social_event = ""
    if parsed is not None:
        reply = _clean_speech_text(str(parsed.get("reply", "")))
        cand_wp = str(parsed.get("move_to", "")).strip().upper()
        if cand_wp in NPC_ALLOWED_WAYPOINTS:
            move_to = cand_wp
        cand_ev = str(parsed.get("social_event", "")).strip().lower()
        if cand_ev in ("meeting", "market"):
            social_event = cand_ev

    if not reply:
        last_mem = req.memories[0] if req.memories else ""
        suffix = f" Además, {last_mem[0].lower() + last_mem[1:]}" if len(last_mem) > 2 else ""
        reply = (
            f"¡Hola, {req.player}! Aquí {req.citizen_name} en {req.location}, "
            f"ocupado con: {req.current_task}.{suffix}"
        )
        reply = _clean_speech_text(reply)

    return reply, move_to, social_event


@app.post("/npc/chat", response_model=NpcChatResponse)
def npc_chat(req: NpcChatRequest) -> NpcChatResponse:
    reply, move_to, social_event = decide_npc_reply(req)
    spoke = speaker.speak_async(reply) if req.speak else False
    return NpcChatResponse(reply=reply, move_to=move_to, social_event=social_event, spoke=spoke)


@app.post("/paris/npc/chat", response_model=ParisNpcChatResponse)
def paris_npc_chat(req: ParisNpcChatRequest) -> ParisNpcChatResponse:
    res = handle_paris_npc_chat(
        player=req.player,
        chronicle_id=req.chronicle_id,
        npc_id=req.npc_id,
        message=req.message,
        location=req.location,
        query_qwen4_fn=_query_qwen4,
        query_ollama_fn=_query_ollama,
        clean_speech_fn=_clean_speech_text,
    )
    if req.speak and res.get("reply"):
        speaker.speak_async(str(res["reply"]), voice=res.get("voice"), speed=res.get("voice_speed"))
    return ParisNpcChatResponse(**res)


@app.get("/paris/state/{player}")
def paris_state(player: str, chronicle_id: str = "san_bartolome") -> dict[str, Any]:
    return get_paris_player_state(player, chronicle_id=chronicle_id)


@app.post("/paris/reset/{player}")
def paris_reset(player: str, chronicle_id: str = "san_bartolome") -> dict[str, Any]:
    return reset_paris_player_state(player, chronicle_id=chronicle_id)


@app.post("/paris/reload")
def paris_reload() -> dict[str, Any]:
    loaded = reload_paris_chronicles()
    return {"ok": True, "chronicles": sorted(loaded.keys())}
