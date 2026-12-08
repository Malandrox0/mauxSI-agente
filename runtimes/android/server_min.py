#!/usr/bin/env python3
"""mauxSI núcleo mínimo, só biblioteca padrão.

Uso (no Termux ou no Ubuntu proot):
    python3 server_min.py                 # porta 8765, autonomia Assistido
    python3 server_min.py 9000            # outra porta
    python3 server_min.py 9000 total      # autonomia Total (testes)

Escuta SOMENTE em 127.0.0.1. Endpoints:
    GET  /health  -> {"status","name","version","tools"}
    POST /echo    -> {"text"} -> {"echo"}
    GET  /tools   -> lista de ferramentas (nome, risco, categoria, descrição)
    POST /tool    -> {"tool","args","approve"} -> executa pelo Policy Engine
                     `approve` só vale para ações que pedem confirmação
                     (WRITE/EXECUTE/DESTRUCTIVE, conforme o nível).

O corpo do `/tool` é uma chamada de ferramenta; a saída é DADO para o app.
Nada de texto vindo de arquivo vira instrução automaticamente.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PACKAGES = os.path.join(ROOT, "packages")
for path in (PACKAGES, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from agent_core import AgentCore  # noqa: E402
from contracts import Autonomy, ToolCall  # noqa: E402
from security import PolicyEngine  # noqa: E402
from file_tools import Trash  # noqa: E402
from runtime_tools import build_registry  # noqa: E402

HOST = "127.0.0.1"  # nunca 0.0.0.0: só o próprio aparelho acessa
DEFAULT_PORT = 8765
MAX_BODY = 64 * 1024
NAME = "mauxsi-core"
VERSION = "0.1.0"

LEVELS = {
    "observador": Autonomy.OBSERVADOR,
    "assistido": Autonomy.ASSISTIDO,
    "operacional": Autonomy.OPERACIONAL,
    "avancado": Autonomy.AVANCADO,
    "total": Autonomy.TOTAL,
}


class Core:
    """Registry + Policy Engine + AgentCore, um AgentCore novo por chamada."""

    def __init__(self, level=Autonomy.ASSISTIDO, trash_root=None):
        self.level = level
        self.policy = PolicyEngine(level)
        self.registry = build_registry(Trash(trash_root) if trash_root else None)

    def tools(self):
        return [
            {
                "name": spec.name,
                "risk": spec.risk.name,
                "category": spec.category,
                "description": spec.description,
            }
            for spec in self.registry.list()
        ]

    def run(self, tool, args, approve=False):
        agent = AgentCore(
            self.registry,
            self.policy,
            approver=lambda spec, call: bool(approve),
        )
        result = agent.run_tool(ToolCall(tool, args))
        return {
            "ok": result.ok,
            "tool": tool,
            "output": result.output,
            "error": result.error,
            "events": [event.type for event in agent.events],
        }


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        data = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        core = self.server.core
        if path == "/health":
            self._send(200, {
                "status": "ok",
                "name": NAME,
                "version": VERSION,
                "level": core.level.name.lower(),
                "tools": len(core.tools()),
            })
        elif path == "/tools":
            self._send(200, {"tools": core.tools()})
        else:
            self._send(404, {"error": "não encontrado"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/echo":
            self._echo()
        elif path == "/tool":
            self._tool()
        else:
            self._send(404, {"error": "não encontrado"})

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(400, {"error": "Content-Length inválido"})
            return None
        if length > MAX_BODY:
            self._send(413, {"error": "corpo grande demais"})
            return None
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, UnicodeDecodeError):
            self._send(400, {"error": "JSON inválido"})
            return None
        if not isinstance(body, dict):
            self._send(400, {"error": "JSON precisa ser um objeto"})
            return None
        return body

    def _echo(self):
        body = self._read_json()
        if body is None:
            return
        self._send(200, {"echo": str(body.get("text", ""))})

    def _tool(self):
        body = self._read_json()
        if body is None:
            return
        tool = body.get("tool")
        args = body.get("args", {})
        if not isinstance(tool, str) or not tool:
            self._send(400, {"error": "campo 'tool' obrigatório"})
            return
        if not isinstance(args, dict):
            self._send(400, {"error": "campo 'args' precisa ser um objeto"})
            return
        result = self.server.core.run(tool, args, bool(body.get("approve", False)))
        self._send(200, result)

    def log_message(self, fmt, *args):
        sys.stderr.write("[mauxsi-core] " + (fmt % args) + "\n")


def create_server(port=DEFAULT_PORT, level=Autonomy.ASSISTIDO, trash_root=None, host=HOST):
    server = HTTPServer((host, port), Handler)
    server.core = Core(level=level, trash_root=trash_root)
    return server


def parse_level(name):
    return LEVELS.get(str(name or "").strip().lower())


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    port = int(argv[0]) if argv else DEFAULT_PORT
    level_name = argv[1] if len(argv) > 1 else "assistido"
    level = parse_level(level_name)
    if level is None:
        print("nível inválido: %s (use: %s)" % (level_name, ", ".join(LEVELS)))
        return 2
    server = create_server(port, level)
    print("%s %s escutando em http://%s:%d (autonomia %s; Ctrl+C para parar)"
          % (NAME, VERSION, HOST, port, level_name.lower()))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nParado.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
