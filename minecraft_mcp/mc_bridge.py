#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HTTP/JSON client communicating with SparkyMcpBridge (127.0.0.1:8766) inside Minecraft 26.3."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_BRIDGE_URL = os.environ.get("SPARKY_MCP_BRIDGE_URL", "http://127.0.0.1:8766").rstrip("/")


class BridgeConnectionError(RuntimeError):
    """Raised when the Minecraft Java bridge is unreachable or returns an error."""


def request_json(
    path: str,
    payload: dict[str, Any] | None = None,
    query: dict[str, str] | None = None,
    timeout: float = 20.0,
) -> dict[str, Any]:
    """Performs a GET (payload is None) or POST JSON call against the in-game MCP bridge."""
    url = f"{DEFAULT_BRIDGE_URL}{path}"
    if query:
        clean_q = {k: v for k, v in query.items() if v}
        if clean_q:
            url = f"{url}?{urllib.parse.urlencode(clean_q)}"

    if payload is None:
        req = urllib.request.Request(url, method="GET")
    else:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json; charset=utf-8"},
        )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            return data if isinstance(data, dict) else {"ok": True, "data": data}
    except urllib.error.HTTPError as exc:
        raw_err = exc.read().decode("utf-8", errors="replace")
        try:
            err_obj = json.loads(raw_err)
            msg = err_obj.get("error", raw_err)
        except Exception:
            msg = raw_err or f"HTTP {exc.code}"
        raise BridgeConnectionError(f"Error del puente Minecraft ({exc.code}): {msg}") from exc
    except urllib.error.URLError as exc:
        raise BridgeConnectionError(
            "No se puede conectar con Minecraft en 127.0.0.1:8766. "
            "Asegúrate de tener abierto Minecraft 26.3 con S.P.A.R.K.Y. v0.10.0+ y un mundo cargado."
        ) from exc
    except TimeoutError as exc:
        raise BridgeConnectionError("Tiempo de espera agotado esperando respuesta de Minecraft.") from exc
