#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Stdio MCP Server (`minecraft_sparky`) connecting Antigravity directly to live
Minecraft Java 26.3 worlds via SparkyMod v0.10.0 (`127.0.0.1:8766`).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import geometry  # noqa: E402
import mc_bridge  # noqa: E402

TOOLS: list[dict[str, Any]] = [
    {
        "name": "mc_health",
        "description": "Comprueba si Minecraft 26.3 con S.P.A.R.K.Y. v0.10.0+ está abierto, jugadores conectados y pila undo.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "mc_get_state",
        "description": "Lee posición exacta (x,y,z,yaw,pitch,facing), dimensión, hora, bioma, inventario, cofres y estado de drones.",
        "inputSchema": {
            "type": "object",
            "properties": {"player": {"type": "string", "description": "Nombre opcional del jugador."}},
        },
    },
    {
        "name": "mc_scan_terrain",
        "description": "Escanea el mapa real de alturas y bloques superficiales (radio 1..48) y genera opcionalmente una imagen PNG topográfica.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cx": {"type": "integer", "description": "Centro X (por defecto posición del jugador)."},
                "cz": {"type": "integer", "description": "Centro Z (por defecto posición del jugador)."},
                "radius": {"type": "integer", "default": 24, "description": "Radio en bloques (1..48)."},
                "render_map_png": {"type": "boolean", "default": True, "description": "Generar PNG topográfico en screenshots/."},
                "include_matrix": {"type": "boolean", "default": False, "description": "Incluir matriz completa heights y surface_blocks."},
                "player": {"type": "string"},
            },
        },
    },
    {
        "name": "mc_read_blocks",
        "description": "Lee los bloques reales en un volumen 3D (x1,y1,z1..x2,y2,z2, máx 32768 bloques) en formato paleta + coordenadas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x1": {"type": "integer"},
                "y1": {"type": "integer"},
                "z1": {"type": "integer"},
                "x2": {"type": "integer"},
                "y2": {"type": "integer"},
                "z2": {"type": "integer"},
                "include_air": {"type": "boolean", "default": False},
                "player": {"type": "string"},
            },
            "required": ["x1", "y1", "z1", "x2", "y2", "z2"],
        },
    },
    {
        "name": "mc_set_blocks",
        "description": "Coloca bloques directos [{x,y,z,block}, ...] en modo 'instant' (con historial undo) o 'drone' ([Dron Constructor]).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "blocks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "x": {"type": "integer"},
                            "y": {"type": "integer"},
                            "z": {"type": "integer"},
                            "block": {"type": "string"},
                        },
                        "required": ["x", "y", "z", "block"],
                    },
                },
                "label": {"type": "string", "default": "Obra MCP"},
                "mode": {"type": "string", "enum": ["instant", "drone"], "default": "instant"},
                "player": {"type": "string"},
            },
            "required": ["blocks"],
        },
    },
    {
        "name": "mc_build_primitives",
        "description": (
            "Expande primitivas arquitectónicas (box, hollow_box, walls, cylinder, hollow_cylinder, "
            "sphere, dome, cone, arch, gable_roof, spiral_staircase, clear, set) y las construye en el mundo."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ops": {"type": "array", "items": {"type": "object"}},
                "label": {"type": "string", "default": "Arquitectura MCP"},
                "mode": {"type": "string", "enum": ["instant", "drone"], "default": "instant"},
                "player": {"type": "string"},
            },
            "required": ["ops"],
        },
    },
    {
        "name": "mc_undo",
        "description": "Deshace la última o últimas operaciones realizadas vía MCP restaurando los bloques originales.",
        "inputSchema": {
            "type": "object",
            "properties": {"count": {"type": "integer", "default": 1}},
        },
    },
    {
        "name": "mc_capture_view",
        "description": (
            "Captura un pantallazo PNG del cliente de Minecraft en vivo (opcionalmente moviendo la cámara "
            "a x,y,z,yaw,pitch y restaurando la posición original al instante)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_path": {"type": "string"},
                "x": {"type": "number"},
                "y": {"type": "number"},
                "z": {"type": "number"},
                "yaw": {"type": "number"},
                "pitch": {"type": "number"},
                "restore_pos": {"type": "boolean", "default": True},
                "player": {"type": "string"},
            },
        },
    },
    {
        "name": "mc_teleport",
        "description": "Teletransporta y orienta la cámara del jugador (útil para inspeccionar obras desde distintos ángulos).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number"},
                "y": {"type": "number"},
                "z": {"type": "number"},
                "yaw": {"type": "number"},
                "pitch": {"type": "number"},
                "player": {"type": "string"},
            },
            "required": ["x", "y", "z"],
        },
    },
    {
        "name": "mc_run_command",
        "description": "Ejecuta un comando nativo de servidor Minecraft (/summon, /time set, /weather, /fill, etc.).",
        "inputSchema": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
    {
        "name": "mc_place_sign",
        "description": "Coloca un cartel con texto en cara frontal y/o trasera (hasta 4 líneas por cara) y brillo opcional.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "z": {"type": "integer"},
                "block": {"type": "string", "default": "minecraft:oak_sign[rotation=0]"},
                "front": {"type": "array", "items": {"type": "string"}},
                "back": {"type": "array", "items": {"type": "string"}},
                "glowing": {"type": "boolean", "default": False},
                "player": {"type": "string"},
            },
            "required": ["x", "y", "z"],
        },
    },
    {
        "name": "mc_command_sparky",
        "description": (
            "Orquesta directamente a S.P.A.R.K.Y.: ejecuta una acción directa de flota "
            "(ej. gather_wood_continuous, flatten_plot, fill_chasm, build_house, setup_depot) "
            "o envía un mensaje en lenguaje natural a Qwen 4 dentro del juego."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string"},
                "amount": {"type": "integer", "default": 0},
                "item": {"type": "string", "default": ""},
                "message": {"type": "string", "default": ""},
                "player": {"type": "string"},
            },
        },
    },
    {
        "name": "mc_save_blueprint",
        "description": "Escanea un volumen del mundo y lo guarda como plano JSON reutilizable en blueprints/<name>.json.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "x1": {"type": "integer"},
                "y1": {"type": "integer"},
                "z1": {"type": "integer"},
                "x2": {"type": "integer"},
                "y2": {"type": "integer"},
                "z2": {"type": "integer"},
                "player": {"type": "string"},
            },
            "required": ["name", "x1", "y1", "z1", "x2", "y2", "z2"],
        },
    },
    {
        "name": "mc_place_blueprint",
        "description": "Carga un plano guardado en blueprints/<name>.json y lo construye rotado (0/90/180/270) en (anchor_x, anchor_y, anchor_z).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "anchor_x": {"type": "integer"},
                "anchor_y": {"type": "integer"},
                "anchor_z": {"type": "integer"},
                "rotate_deg": {"type": "integer", "enum": [0, 90, 180, 270], "default": 0},
                "mode": {"type": "string", "enum": ["instant", "drone"], "default": "instant"},
                "player": {"type": "string"},
            },
            "required": ["name", "anchor_x", "anchor_y", "anchor_z"],
        },
    },
    {
        "name": "mc_voxelize_obj",
        "description": "Voxeliza una malla 3D (.obj de Blender o IA 3D) a escala de bloques y la coloca en el mundo (opcional dry_run).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "obj_path": {"type": "string"},
                "anchor_x": {"type": "integer"},
                "anchor_y": {"type": "integer"},
                "anchor_z": {"type": "integer"},
                "target_height": {"type": "integer", "default": 16},
                "block": {"type": "string", "default": "minecraft:stone_bricks"},
                "hollow": {"type": "boolean", "default": True},
                "use_mtl_colors": {"type": "boolean", "default": True},
                "rotate_deg": {"type": "integer", "enum": [0, 90, 180, 270], "default": 0},
                "dry_run": {"type": "boolean", "default": False},
                "mode": {"type": "string", "enum": ["instant", "drone"], "default": "instant"},
                "player": {"type": "string"},
            },
            "required": ["obj_path", "anchor_x", "anchor_y", "anchor_z"],
        },
    },
    {
        "name": "mc_society_state",
        "description": "Consulta el estado en vivo de la Sociedad Viva de Villa Costera (los 7 ciudadanos, tareas, posiciones, recuerdos y relaciones).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "mc_society_action",
        "description": "Controla la Sociedad Viva de Villa Costera (start, reset, stop, meeting, market, chat_mirror, talk, move).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["start", "reset", "stop", "meeting", "market", "chat_mirror", "talk", "move"],
                },
                "citizen": {"type": "string", "description": "Nombre o id del ciudadano (mateo, elena, aurelio, marta, lucas, sofia, tomas)."},
                "message": {"type": "string", "description": "Mensaje para action='talk'."},
                "waypoint": {"type": "string", "description": "Destino para action='move'."},
                "enabled": {"type": "boolean", "default": True, "description": "Estado para action='chat_mirror'."},
                "player": {"type": "string"},
            },
            "required": ["action"],
        },
    },
]


class MinecraftSparkyMCPServer:
    """JSON-RPC 2.0 Stdio MCP server dispatching Minecraft Meta-Orchestrator tools."""

    def __init__(self) -> None:
        self.protocol_version = "2024-11-05"

    def _call_tool(self, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        try:
            if name == "mc_health":
                return mc_bridge.request_json("/mcp/health"), False

            if name == "mc_get_state":
                return mc_bridge.request_json("/mcp/state", query={"player": str(args.get("player", ""))}), False

            if name == "mc_scan_terrain":
                payload: dict[str, Any] = {"radius": int(args.get("radius", 24))}
                if "cx" in args and args["cx"] is not None:
                    payload["cx"] = int(args["cx"])
                if "cz" in args and args["cz"] is not None:
                    payload["cz"] = int(args["cz"])
                if args.get("player"):
                    payload["player"] = str(args["player"])
                res = mc_bridge.request_json("/mcp/heightmap", payload=payload)
                if args.get("render_map_png", True):
                    png_path = geometry.render_heightmap_png(res)
                    res["map_png_path"] = str(png_path)
                if not args.get("include_matrix", False):
                    res.pop("heights", None)
                    res.pop("surface_blocks", None)
                return res, False

            if name == "mc_read_blocks":
                return mc_bridge.request_json("/mcp/read_blocks", payload=args), False

            if name == "mc_set_blocks":
                return mc_bridge.request_json("/mcp/set_blocks", payload=args), False

            if name == "mc_build_primitives":
                blocks = geometry.expand_primitives(list(args.get("ops") or []))
                payload = {
                    "blocks": blocks,
                    "label": str(args.get("label", "Arquitectura MCP")),
                    "mode": str(args.get("mode", "instant")),
                }
                if args.get("player"):
                    payload["player"] = str(args["player"])
                res = mc_bridge.request_json("/mcp/set_blocks", payload=payload)
                res["generated_blocks"] = len(blocks)
                return res, False

            if name == "mc_undo":
                return mc_bridge.request_json("/mcp/undo", payload={"count": int(args.get("count", 1))}), False

            if name == "mc_capture_view":
                prev_pos: dict[str, Any] | None = None
                moved = all(k in args and args[k] is not None for k in ("x", "y", "z"))
                if moved:
                    tp_payload: dict[str, Any] = {"x": float(args["x"]), "y": float(args["y"]), "z": float(args["z"])}
                    if args.get("yaw") is not None:
                        tp_payload["yaw"] = float(args["yaw"])
                    if args.get("pitch") is not None:
                        tp_payload["pitch"] = float(args["pitch"])
                    if args.get("player"):
                        tp_payload["player"] = str(args["player"])
                    tp_res = mc_bridge.request_json("/mcp/teleport", payload=tp_payload)
                    prev_pos = tp_res.get("previous")
                    time.sleep(0.35)

                shot_payload: dict[str, Any] = {}
                if args.get("output_path"):
                    shot_payload["output_path"] = str(args["output_path"])
                try:
                    res = mc_bridge.request_json("/mcp/screenshot", payload=shot_payload)
                finally:
                    if moved and args.get("restore_pos", True) and isinstance(prev_pos, dict):
                        restore_payload = {
                            "x": prev_pos["x"],
                            "y": prev_pos["y"],
                            "z": prev_pos["z"],
                            "yaw": prev_pos["yaw"],
                            "pitch": prev_pos["pitch"],
                        }
                        if args.get("player"):
                            restore_payload["player"] = str(args["player"])
                        mc_bridge.request_json("/mcp/teleport", payload=restore_payload)
                return res, False

            if name == "mc_teleport":
                return mc_bridge.request_json("/mcp/teleport", payload=args), False

            if name == "mc_run_command":
                return mc_bridge.request_json("/mcp/command", payload=args), False

            if name == "mc_place_sign":
                return mc_bridge.request_json("/mcp/sign", payload=args), False

            if name == "mc_command_sparky":
                return mc_bridge.request_json("/mcp/sparky_order", payload=args), False

            if name == "mc_save_blueprint":
                read_res = mc_bridge.request_json(
                    "/mcp/read_blocks",
                    payload={
                        "x1": int(args["x1"]),
                        "y1": int(args["y1"]),
                        "z1": int(args["z1"]),
                        "x2": int(args["x2"]),
                        "y2": int(args["y2"]),
                        "z2": int(args["z2"]),
                        "include_air": False,
                        **({"player": str(args["player"])} if args.get("player") else {}),
                    },
                )
                saved_path = geometry.save_blueprint(
                    str(args["name"]),
                    read_res["palette"],
                    read_res["blocks"],
                    read_res["bounds"],
                )
                return {
                    "ok": True,
                    "path": str(saved_path),
                    "block_count": read_res.get("block_count", 0),
                    "bounds": read_res["bounds"],
                }, False

            if name == "mc_place_blueprint":
                blocks, bp_path = geometry.load_and_place_blueprint(
                    str(args["name"]),
                    int(args["anchor_x"]),
                    int(args["anchor_y"]),
                    int(args["anchor_z"]),
                    int(args.get("rotate_deg", 0)),
                )
                payload = {
                    "blocks": blocks,
                    "label": f"Blueprint {args['name']}",
                    "mode": str(args.get("mode", "instant")),
                }
                if args.get("player"):
                    payload["player"] = str(args["player"])
                res = mc_bridge.request_json("/mcp/set_blocks", payload=payload)
                res["blueprint_path"] = str(bp_path)
                return res, False

            if name == "mc_voxelize_obj":
                blocks = geometry.voxelize_obj(
                    str(args["obj_path"]),
                    target_height=int(args.get("target_height", 16)),
                    block=str(args.get("block", "minecraft:stone_bricks")),
                    anchor_x=int(args["anchor_x"]),
                    anchor_y=int(args["anchor_y"]),
                    anchor_z=int(args["anchor_z"]),
                    hollow=bool(args.get("hollow", True)),
                    use_mtl_colors=bool(args.get("use_mtl_colors", True)),
                    rotate_deg=int(args.get("rotate_deg", 0)),
                )
                if args.get("dry_run", False):
                    return {"ok": True, "dry_run": True, "voxel_count": len(blocks), "sample": blocks[:10]}, False
                payload = {
                    "blocks": blocks,
                    "label": f"Voxel {Path(str(args['obj_path'])).stem}",
                    "mode": str(args.get("mode", "instant")),
                }
                if args.get("player"):
                    payload["player"] = str(args["player"])
                res = mc_bridge.request_json("/mcp/set_blocks", payload=payload)
                res["voxel_count"] = len(blocks)
                return res, False

            if name == "mc_society_state":
                return mc_bridge.request_json("/mcp/society/state"), False

            if name == "mc_society_action":
                return mc_bridge.request_json("/mcp/society/action", payload=args), False

            return {"error": f"Herramienta desconocida: {name}"}, True
        except Exception as exc:
            return {"ok": False, "error": str(exc)}, True

    def handle_message(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = msg.get("method", "")
        req_id = msg.get("id")
        if req_id is None:
            return None

        if method == "initialize":
            params = msg.get("params") or {}
            if isinstance(params, dict) and params.get("protocolVersion"):
                self.protocol_version = str(params["protocolVersion"])
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": self.protocol_version,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "minecraft_sparky", "version": "0.10.0"},
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

        if method == "resources/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}}

        if method == "resources/templates/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resourceTemplates": []}}

        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}

        if method == "tools/call":
            params = msg.get("params") or {}
            tool_name = str(params.get("name", ""))
            tool_args = params.get("arguments") or {}
            result_obj, is_err = self._call_tool(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result_obj, ensure_ascii=False, indent=2)}],
                    "isError": is_err,
                },
            }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }


def write_stdout_message(msg: dict[str, Any]) -> None:
    out = json.dumps(msg, ensure_ascii=False) + "\n"
    sys.stdout.buffer.write(out.encode("utf-8"))
    sys.stdout.buffer.flush()


def main() -> None:
    server = MinecraftSparkyMCPServer()
    while True:
        raw_line = sys.stdin.buffer.readline()
        if not raw_line:
            break
        line_str = raw_line.decode("utf-8", errors="replace").strip()
        if not line_str:
            continue
        try:
            msg = json.loads(line_str)
        except json.JSONDecodeError:
            continue
        if not isinstance(msg, dict):
            continue
        resp = server.handle_message(msg)
        if resp is not None:
            write_stdout_message(resp)


if __name__ == "__main__":
    main()
