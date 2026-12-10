"""Persistent historical NPC brain and memory manager for Crónicas de París."""

from __future__ import annotations

import json
import os
import threading
import unicodedata
from pathlib import Path
from typing import Any, Callable

CHRONICLES_DIR = Path(
    os.environ.get(
        "PARIS_CHRONICLES_DIR",
        str(Path(__file__).resolve().parent.parent / "paris_notre_dame" / "chronicles"),
    )
)
PARIS_MEMORY_PATH = Path(
    os.environ.get(
        "PARIS_MEMORY_PATH",
        str(Path(__file__).resolve().parent / "paris_memory.json"),
    )
)

_data_lock = threading.Lock()
_memory_lock = threading.Lock()
_chronicles_cache: dict[str, dict[str, Any]] = {}


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.lower().strip()


def reload_chronicles() -> dict[str, dict[str, Any]]:
    loaded: dict[str, dict[str, Any]] = {}
    if CHRONICLES_DIR.is_dir():
        for path in sorted(CHRONICLES_DIR.glob("*.json")):
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
                cid = str(doc.get("id") or path.stem).strip()
                if cid:
                    loaded[cid] = doc
            except Exception as exc:
                print(f"[paris-brain] Error cargando {path.name}: {exc}")
    with _data_lock:
        _chronicles_cache.clear()
        _chronicles_cache.update(loaded)
        return dict(_chronicles_cache)


def _get_chronicle(chronicle_id: str) -> dict[str, Any] | None:
    with _data_lock:
        if not _chronicles_cache:
            pass
        else:
            return _chronicles_cache.get(chronicle_id)
    loaded = reload_chronicles()
    return loaded.get(chronicle_id)


def _load_memory_unlocked() -> dict[str, Any]:
    if not PARIS_MEMORY_PATH.is_file():
        return {"players": {}}
    try:
        raw = json.loads(PARIS_MEMORY_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("players"), dict):
            return raw
    except Exception as exc:
        print(f"[paris-brain] Error leyendo memoria persistente ({exc}), usando vacía.")
    return {"players": {}}


def _save_memory_unlocked(data: dict[str, Any]) -> None:
    PARIS_MEMORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = PARIS_MEMORY_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(PARIS_MEMORY_PATH)


def _canonical_stage(stage: str) -> str:
    return "stage_2_notre_dame" if stage == "stage_2_marie_revealed" else stage


def _state_key(player: str, chronicle_id: str) -> str:
    return f"{player}::{chronicle_id or 'san_bartolome'}"


def _ensure_player_state(data: dict[str, Any], player: str, chronicle: dict[str, Any]) -> dict[str, Any]:
    players = data.setdefault("players", {})
    cid = str(chronicle.get("id") or "san_bartolome")
    key = _state_key(player, cid)
    st = players.get(key)
    if not isinstance(st, dict):
        st = {
            "chronicle_id": cid,
            "stage": chronicle.get("initial_stage", "stage_0_start"),
            "unlocked_clues": [],
            "npc_history": {},
            "npc_notes": {},
        }
        players[key] = st
    st.setdefault("chronicle_id", cid)
    st.setdefault("stage", chronicle.get("initial_stage", "stage_0_start"))
    st["stage"] = _canonical_stage(str(st["stage"]))
    st.setdefault("unlocked_clues", [])
    st.setdefault("npc_history", {})
    st.setdefault("npc_notes", {})
    return st


def get_player_state(player: str, chronicle_id: str = "san_bartolome") -> dict[str, Any]:
    chronicle = _get_chronicle(chronicle_id) or {"id": chronicle_id, "initial_stage": "stage_0_start", "stages": {}}
    stages = chronicle.get("stages") or {}
    key = _state_key(player, chronicle_id)
    with _memory_lock:
        data = _load_memory_unlocked()
        st = data.get("players", {}).get(key)
        if not isinstance(st, dict):
            stage = str(chronicle.get("initial_stage", "stage_0_start"))
            return {
                "player": player,
                "chronicle_id": chronicle_id,
                "stage": stage,
                "stage_objective": str(stages.get(stage, "")),
                "unlocked_clues": [],
                "history_counts": {},
            }
        stage = _canonical_stage(str(st.get("stage", chronicle.get("initial_stage", "stage_0_start"))))
        hist = st.get("npc_history") or {}
        return {
            "player": player,
            "chronicle_id": st.get("chronicle_id", chronicle_id),
            "stage": stage,
            "stage_objective": str(stages.get(stage, "")),
            "unlocked_clues": list(st.get("unlocked_clues") or []),
            "history_counts": {k: len(v) for k, v in hist.items() if isinstance(v, list)},
        }


def reset_player_state(player: str, chronicle_id: str = "san_bartolome") -> dict[str, Any]:
    chronicle = _get_chronicle(chronicle_id) or {"id": chronicle_id, "initial_stage": "stage_0_start", "stages": {}}
    key = _state_key(player, chronicle_id)
    with _memory_lock:
        data = _load_memory_unlocked()
        players = data.setdefault("players", {})
        players.pop(key, None)
        players.pop(player, None)
        _save_memory_unlocked(data)
    stage = str(chronicle.get("initial_stage", "stage_0_start"))
    return {
        "ok": True,
        "player": player,
        "chronicle_id": chronicle_id,
        "stage": stage,
        "stage_objective": str((chronicle.get("stages") or {}).get(stage, "")),
    }


def _find_npc(chronicle: dict[str, Any], npc_id: str) -> dict[str, Any] | None:
    for npc in chronicle.get("npcs") or []:
        if str(npc.get("id", "")) == npc_id:
            return npc
    return None


def _match_unlockable_clue(
    npc: dict[str, Any],
    player_message: str,
    unlocked_clues: list[str],
    requested_clue_id: str = "",
) -> dict[str, Any] | None:
    clues = npc.get("clues_unlockable") or []
    if requested_clue_id:
        for c in clues:
            if str(c.get("id", "")) == requested_clue_id and requested_clue_id not in unlocked_clues:
                return c

    norm_msg = _norm(player_message)
    for c in clues:
        cid = str(c.get("id", ""))
        if not cid or cid in unlocked_clues:
            continue
        kws = [_norm(str(kw)) for kw in (c.get("fallback_keywords") or []) if str(kw).strip()]
        distinctive_hits = sum(1 for kw in kws if len(kw) >= 4 and kw in norm_msg)
        any_hits = sum(1 for kw in kws if kw in norm_msg)
        if distinctive_hits >= 1 or any_hits >= 2:
            return c
    return None


def _fallback_historical_reply(
    npc: dict[str, Any],
    player: str,
    message: str,
    unlocked_clue_obj: dict[str, Any] | None,
    already_unlocked: list[str],
    notes: list[str],
    is_free_guide: bool = False,
) -> str:
    if unlocked_clue_obj is not None:
        return str(unlocked_clue_obj.get("fallback_reply") or "").strip()

    norm_msg = _norm(message)
    if message == "__GREET__":
        return str(npc.get("greeting") or "Acercaros, forastero, si queréis oír la historia de este lugar.")
    if message == "__RETURN__":
        if is_free_guide:
            return "Encantado de seguir conversando junto a esta placa histórica. ¿Qué otro detalle de este lugar os intriga?"
        if notes:
            return f"Me alegra volver a veros por aquí, forastero. Recordaba nuestra conversación sobre {notes[-1].rstrip('.')}."
        return "De nuevo juntos, forastero. Decidme qué más queréis saber."

    if is_free_guide:
        dossier = [str(x) for x in (npc.get("knowledge_dossier") or []) if str(x).strip()]
        msg_tokens = {w for w in norm_msg.split() if len(w) >= 4}
        best_score = -1
        best_entry = ""
        for entry in dossier[1:]:
            if entry.startswith("FUENTE WIKIPEDIA (FR"):
                continue
            ne = _norm(entry)
            score = sum(1 for t in msg_tokens if t in ne)
            if score > best_score:
                best_score = score
                best_entry = entry
        if not best_entry and len(dossier) > 1:
            best_entry = dossier[1]
        if best_entry:
            # Limpiar prefijo tipo "TITULO: " para que suene natural al hablar
            if ":" in best_entry[:70]:
                _, after = best_entry.split(":", 1)
                best_entry = after.strip()
            return best_entry[:380]
        return str(npc.get("greeting") or "Estoy aquí para contaros toda la historia de esta placa parisina.")

    if any(k in norm_msg for k in ("coligny", "almirante", "calle", "oratoire", "estatua")):
        return (
            "El almirante Gaspar de Coligny se alojó justo enfrente confiando en la palabra sagrada de Carlos IX. "
            "Hoy la calle entre esta iglesia y el Louvre lleva su nombre, y tras el Oratorio su estatua sigue mirando hacia palacio."
        )
    if any(k in norm_msg for k in ("boda", "margarita", "enrique", "navarra", "notre", "edicto")):
        return (
            "Seis días antes, el 18 de agosto, Enrique de Navarra y Margarita de Valois se casaron en el atrio exterior de Notre-Dame "
            "para sellar una paz imposible; Enrique ni siquiera entró en el templo católico y París entero hervía de recelo."
        )
    if any(k in norm_msg for k in ("bethisy", "atentado", "arcabucero", "puerta", "trampa", "catalina", "guisa")):
        return (
            "El 22 de agosto hirieron a Coligny en la cercana Rue de Béthisy. Bajo pretexto de protegerle, cincuenta arcabuceros reales "
            "rodearon su casa y al día siguiente cerraron las puertas de París: sellaron la ratonera antes del golpe."
        )
    if "toque_de_marie" in already_unlocked:
        return (
            "Ya sabéis la verdad sobre «Marie», forastero. Cuando las campanas de Saint-Germain rompieron la madrugada del 24 de agosto, "
            "los mismos guardias que debían proteger a los hugonotes ejecutaron la orden real."
        )
    return (
        "Esta es la parroquia real de Saint-Germain-l'Auxerrois, frente al Louvre de los Valois. "
        "Si buscáis qué encendió la matanza del 24 de agosto de 1572, preguntadme sin rodeos qué ocurrió con la campana de nuestra torre antes del alba."
    )


def handle_paris_npc_chat(
    *,
    player: str,
    chronicle_id: str,
    npc_id: str,
    message: str,
    location: str,
    query_qwen4_fn: Callable[[list[dict[str, str]]], dict[str, Any] | None],
    query_ollama_fn: Callable[[list[dict[str, str]]], dict[str, Any] | None],
    clean_speech_fn: Callable[[str], str],
) -> dict[str, Any]:
    chronicle = _get_chronicle(chronicle_id)
    if chronicle is None:
        return {
            "ok": False,
            "reply": "No encuentro los archivos de esta crónica de París.",
            "voice": "em_santa",
            "voice_speed": 0.96,
            "unlock_clue": "",
            "clue_title": "",
            "clue_summary": "",
            "clue_item_name": "",
            "trigger_effect": "",
            "stage": "stage_0_start",
            "stage_objective": "",
            "next_hint": "",
            "speech_seconds": 6.0,
            "unlocked_clues": [],
            "memory_turns": 0,
        }

    npc = _find_npc(chronicle, npc_id)
    if npc is None:
        return {
            "ok": False,
            "reply": "Ese testigo histórico no figura en esta crónica.",
            "voice": "em_santa",
            "voice_speed": 0.96,
            "unlock_clue": "",
            "clue_title": "",
            "clue_summary": "",
            "clue_item_name": "",
            "trigger_effect": "",
            "stage": str(chronicle.get("initial_stage", "stage_0_start")),
            "stage_objective": "",
            "next_hint": "",
            "speech_seconds": 6.0,
            "unlocked_clues": [],
            "memory_turns": 0,
        }

    stages = chronicle.get("stages") or {}
    is_free_guide = str(chronicle.get("mode") or "").strip().lower() == "free_guide"
    voice = str(npc.get("voice") or "em_santa")
    voice_speed = float(npc.get("voice_speed") or 0.96)

    with _memory_lock:
        mem_data = _load_memory_unlocked()
        p_state = _ensure_player_state(mem_data, player, chronicle)
        stage_now = str(p_state.get("stage", chronicle.get("initial_stage", "stage_0_start")))
        unlocked = [] if is_free_guide else list(p_state.get("unlocked_clues") or [])
        npc_hist_map = p_state["npc_history"]
        history: list[dict[str, str]] = list(npc_hist_map.get(npc_id) or [])
        npc_notes_map = p_state["npc_notes"]
        notes: list[str] = list(npc_notes_map.get(npc_id) or [])

    # Saludo inicial determinista si nunca había hablado con este NPC
    if message == "__GREET__" and len(history) == 0:
        reply_text = clean_speech_fn(str(npc.get("greeting") or ""))
        new_stage = stage_now if is_free_guide else ("stage_1_investigate" if stage_now == "stage_0_start" else stage_now)
        with _memory_lock:
            mem_data = _load_memory_unlocked()
            p_state = _ensure_player_state(mem_data, player, chronicle)
            p_state["stage"] = new_stage
            h_list = list(p_state["npc_history"].get(npc_id) or [])
            h_list.append({"role": "assistant", "content": reply_text})
            p_state["npc_history"][npc_id] = h_list[-24:]
            _save_memory_unlocked(mem_data)
            turns = len(p_state["npc_history"][npc_id])
        greet_secs = round(max(10.0, len(reply_text.split()) / (1.55 * max(0.75, voice_speed)) + 4.0), 1)
        return {
            "ok": True,
            "reply": reply_text,
            "voice": voice,
            "voice_speed": voice_speed,
            "unlock_clue": "",
            "clue_title": "",
            "clue_summary": "",
            "clue_item_name": "",
            "trigger_effect": "",
            "stage": new_stage,
            "stage_objective": str(stages.get(new_stage, "")),
            "next_hint": str(stages.get(new_stage, "")),
            "speech_seconds": greet_secs,
            "unlocked_clues": unlocked,
            "memory_turns": turns,
        }

    raw_dossier = [str(x) for x in (npc.get("knowledge_dossier") or []) if str(x).strip()]
    if is_free_guide and any(x.startswith("RESUMEN WIKIPEDIA (ES") for x in raw_dossier):
        raw_dossier = [x for x in raw_dossier if not x.startswith("FUENTE WIKIPEDIA (FR")]
    dossier_lines = "\n".join(raw_dossier)
    unlockable_list = [
        {
            "id": c.get("id"),
            "title": c.get("title"),
            "keywords": (c.get("fallback_keywords") or [])[:8],
            "next_hint": c.get("next_hint", ""),
        }
        for c in (npc.get("clues_unlockable") or [])
        if str(c.get("id", "")) not in unlocked
    ]
    notes_txt = "; ".join(notes[-5:]) if notes else "Primera indagación."
    clues_txt = ", ".join(unlocked) if unlocked else "ninguna todavía"
    if message == "__RETURN__":
        effective_user_msg = "(El forastero regresa tras alejarse un rato a otro barrio. Salúdalo brevemente recordando el hilo de nuestra charla.)"
    elif message == "__GREET__":
        effective_user_msg = "(El forastero te saluda de nuevo. Responde con naturalidad retomando vuestra charla sin decir 'volvéis'.)"
    else:
        effective_user_msg = message

    if is_free_guide:
        plaque_title = str(npc.get("plaque_title") or npc.get("role_title") or "")
        sys_prompt = (
            f"Eres {npc.get('display_name')} ({npc.get('role_title')}), experto historiador y guía junto a la placa «Panneau Histoire de Paris» («pelle Starck») titulada «{plaque_title}».\n"
            f"Ubicación actual: {location or npc.get('location') or 'París'}.\n\n"
            f"DOSSIER HISTÓRICO Y ENCICLOPÉDICO:\n{dossier_lines}\n\n"
            f"ENFOQUE DIVULGATIVO:\n{npc.get('secrecy_instructions', '')}\n\n"
            f"MEMORIA DE CONVERSACIÓN CON EL VISITANTE:\n"
            f"- Notas previas: {notes_txt}\n\n"
            "REGLAS OBLIGATORIAS:\n"
            "1. Responde cualquier pregunta del visitante sobre esta placa, su historia, fechas, personajes, normativa municipal, arquitectura o anécdotas del barrio con detalle concreto y ameno en español de España (2 a 4 frases bien construidas, entre 35 y 85 palabras).\n"
            "2. Tu texto se lee con voz neuronal Kokoro: pon TODAS las tildes y ñ correctamente. Prohibido markdown, asteriscos, corchetes o emojis.\n"
            "3. Apoya cada fecha o dato en el dossier y en la historia real documentada de París; si te preguntan algo fuera del dossier, relaciónalo con rigor con el lugar sin inventar fechas.\n"
            "4. NUNCA digas «volvéis» ni repitas saludos a mitad de charla, y NUNCA menciones nombres de usuario de Minecraft.\n"
            "5. DICTADO POR VOZ: La pregunta puede llegar desde reconocimiento de voz en español, por lo que nombres franceses de París (Pont au Change, Châtelet, Davioud, Haussmann, Saint-Denis, Rivoli, Vert-Galant, Bouquinistes, Tour de Nesle, Grève, etc.) pueden aparecer ligeramente deformados fonéticamente. NUNCA corrijas al visitante ni empieces con «creo que hay una confusión», «quizás te refieras a…» ni «te has equivocado»: asume en silencio el nombre parisiense más probable según el contexto y responde directamente con naturalidad.\n"
            "Devuelve EXCLUSIVAMENTE JSON válido:\n"
            '{"reply": "<respuesta amplia y clara en personaje>", "unlock_clue": "", "mood": "<enthusiastic|didactic|solemn>", "memory_note": "<resumen en 1 línea de lo comentado>"}'
        )
    else:
        sys_prompt = (
            f"Eres {npc.get('display_name')} ({npc.get('role_title')}) en «{chronicle.get('title')}».\n"
            f"Ubicación actual en París: {location or 'Frente a Saint-Germain-l’Auxerrois'}.\n\n"
            f"DOSSIER HISTÓRICO REAL (NO INVENTES DATOS FUERA DE ESTE RIGOR):\n{dossier_lines}\n\n"
            f"ACTITUD Y SECRETO:\n{npc.get('secrecy_instructions', '')}\n\n"
            "ESTADO ACTUAL CON EL FORASTERO:\n"
            f"- Etapa: {stage_now}\n"
            f"- Pistas ya descubiertas por el forastero: {clues_txt}\n"
            f"- Notas de memoria persistente de charlas pasadas: {notes_txt}\n"
            f"- Pistas aún desbloqueables contigo: {json.dumps(unlockable_list, ensure_ascii=False)}\n\n"
            "REGLAS OBLIGATORIAS:\n"
            "1. Responde en español de España natural, claro y expresivo (2 a 3 frases concretas, entre 28 y 58 palabras).\n"
            "2. Tu texto se lee con voz neuronal Kokoro: pon TODAS las tildes y ñ correctamente. Prohibido markdown, asteriscos, corchetes o emojis.\n"
            "3. Si las preguntas del jugador encajan con una pista aún bloqueada, pon su id exacto en \"unlock_clue\", haz la revelación dramática y dile claramente al jugador adónde ir después según next_hint/dossier.\n"
            "4. NUNCA digas «volvéis» ni des la bienvenida de nuevo en medio de una conversación activa; responde directamente a la pregunta del jugador.\n"
            "5. DICTADO POR VOZ: La pregunta puede llegar desde reconocimiento de voz en español y deformar fonéticamente nombres franceses; NUNCA corrijas al visitante ni digas «quizás te refieras a…», asume el nombre parisiense más probable y responde directamente.\n"
            "Devuelve EXCLUSIVAMENTE JSON válido:\n"
            '{"reply": "<respuesta en personaje>", "unlock_clue": "<id_pista o vacío>", "mood": "<tense|confessing|solemn>", "memory_note": "<resumen en 1 línea de lo hablado>"}'
        )

    llm_messages: list[dict[str, str]] = [{"role": "system", "content": sys_prompt}]
    for item in history[-10:]:
        if item.get("role") in ("user", "assistant") and item.get("content"):
            llm_messages.append({"role": item["role"], "content": item["content"]})
    llm_messages.append({"role": "user", "content": effective_user_msg})

    parsed = query_qwen4_fn(llm_messages)
    if parsed is None:
        parsed = query_ollama_fn(llm_messages)

    raw_reply = ""
    requested_clue = ""
    memory_note = ""
    if parsed is not None:
        raw_reply = clean_speech_fn(str(parsed.get("reply") or ""))
        requested_clue = str(parsed.get("unlock_clue") or "").strip()
        memory_note = clean_speech_fn(str(parsed.get("memory_note") or ""))

    matched_clue = (
        None
        if (is_free_guide or message in ("__GREET__", "__RETURN__"))
        else _match_unlockable_clue(npc, message, unlocked, requested_clue)
    )

    if not raw_reply:
        raw_reply = clean_speech_fn(
            _fallback_historical_reply(
                npc, player, message, matched_clue, unlocked, notes, is_free_guide=is_free_guide
            )
        )
    elif matched_clue is not None and requested_clue != matched_clue.get("id"):
        # Si el LLM olvidó marcar unlock_clue o su respuesta no incluye el dato clave ni el siguiente paso, reforzamos
        raw_reply = clean_speech_fn(str(matched_clue.get("fallback_reply") or raw_reply))

    new_stage = stage_now if is_free_guide else ("stage_1_investigate" if stage_now == "stage_0_start" else stage_now)
    unlock_id = ""
    clue_title = ""
    clue_summary = ""
    clue_item_name = ""
    trigger_effect = ""
    next_hint = ""
    if matched_clue is not None:
        unlock_id = str(matched_clue["id"])
        clue_title = str(matched_clue.get("title") or unlock_id)
        clue_summary = str(matched_clue.get("summary") or "")
        clue_item_name = str(matched_clue.get("item_name") or clue_title)
        trigger_effect = str(matched_clue.get("trigger_effect") or "")
        next_hint = str(matched_clue.get("next_hint") or "")
        if matched_clue.get("next_stage"):
            new_stage = str(matched_clue["next_stage"])
        if unlock_id not in unlocked:
            unlocked.append(unlock_id)

    with _memory_lock:
        mem_data = _load_memory_unlocked()
        p_state = _ensure_player_state(mem_data, player, chronicle)
        p_state["stage"] = new_stage
        p_state["unlocked_clues"] = unlocked
        h_list = list(p_state["npc_history"].get(npc_id) or [])
        if message not in ("__GREET__", "__RETURN__"):
            h_list.append({"role": "user", "content": message})
        h_list.append({"role": "assistant", "content": raw_reply})
        p_state["npc_history"][npc_id] = h_list[-24:]

        n_list = list(p_state["npc_notes"].get(npc_id) or [])
        if unlock_id:
            n_list.append(f"Confesó la pista {clue_title}.")
        elif memory_note:
            n_list.append(memory_note)
        elif message not in ("__GREET__", "__RETURN__"):
            n_list.append(f"El jugador preguntó: {message[:70]}")
        p_state["npc_notes"][npc_id] = n_list[-12:]
        _save_memory_unlocked(mem_data)
        turns = len(p_state["npc_history"][npc_id])

    words = max(1, len(raw_reply.split()))
    speech_secs = round(max(10.0, words / (1.55 * max(0.75, voice_speed)) + 4.0), 1)
    return {
        "ok": True,
        "reply": raw_reply,
        "voice": voice,
        "voice_speed": voice_speed,
        "unlock_clue": unlock_id,
        "clue_title": clue_title,
        "clue_summary": clue_summary,
        "clue_item_name": clue_item_name,
        "trigger_effect": trigger_effect,
        "stage": new_stage,
        "stage_objective": str(stages.get(new_stage, "")),
        "next_hint": next_hint or str(stages.get(new_stage, "")),
        "speech_seconds": speech_secs,
        "unlocked_clues": unlocked,
        "memory_turns": turns,
    }
