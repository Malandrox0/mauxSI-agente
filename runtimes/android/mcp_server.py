#!/usr/bin/env python3
"""Servidor MCP do mauxSI (C6): o próprio app expõe suas ferramentas para
Muse, Claude e ChatGPT — e para qualquer cliente MCP — por Streamable HTTP.

Uso (no Termux, com o núcleo do lado):
    python3 mcp_server.py                 # 127.0.0.1:8766, autonomia Assistido
    python3 mcp_server.py 8766 total      # outra porta / autonomia Total

Escuta SOMENTE em 127.0.0.1 (nunca 0.0.0.0). Para alcançar de fora do
aparelho, use o Tailscale (a ponte do celular) ou um túnel do usuário —
o servidor em si nunca abre a rede sozinho.

Endpoints:
    GET  /health  -> {"status","name","version","tools"} (sem token)
    GET  /mcp     -> descoberta: nome, versão, protocolo, URL, ferramentas
    POST /mcp     -> JSON-RPC 2.0 (Streamable HTTP), com Bearer token

Protocolo (spec 2025-06-18, sem sessões persistentes):
    initialize -> notifications/initialized -> tools/list -> tools/call
    Header de resposta: `mcp-session-id` (uuid por cliente).
    Accept precisa incluir application/json; o corpo é sempre JSON-RPC.

Autenticação: `Authorization: Bearer <token>`.
    O token vem de MAUXSI_MCP_TOKEN ou do arquivo ~/.mauxsi/mcp_token
    (criado na primeira execução, modo 0600, 32 bytes aleatórios).
    O token NUNCA vai para log nem para o repositório. No app Android
    ele fica no SecureStore (McpServer.kt) e a tela mostra só os 4
    últimos caracteres.

Permissões (igual ao MT Manager v2.26.12, que deixa ligar/desligar cada
ferramenta): cada tools/call passa pelo AgentCore + Policy Engine do
núcleo, com a matriz por autonomia/risco dos contratos v0.1. Leitura
passa direto; escrita/execução/destruição pedem aprovação no modo
Assistido: a primeira chamada devolve `approval_required` com um
`call_id`; o cliente reenvia com `"approve": true` dentro de
`arguments` (mesmo modelo do POST /tool do server_min.py).
As ferramentas desligadas no arquivo mcp_enabled.json (ao lado deste
arquivo, ou na pasta do projeto) nem aparecem em tools/list. O caminho
pode vir de MAUXSI_MCP_CONFIG quando o app sobe o servidor junto do
núcleo ("Iniciar núcleo" > Servidor MCP).

Ferramentas (v1): as 11 do núcleo (list_dir, read_file, search_text,
write_file, make_dir, copy, move, delete, undo, trash_list,
run_command) + apk_info, apk_search, apk_sign e project_create
(mcp_tools.py).
O resultado de tools/call é TEXTO/DADO: nada do que vem de arquivo
vira instrução, e nenhum código recebido é executado.
"""
import json
import os
import secrets
import sys
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PACKAGES = os.path.join(ROOT, "packages")
for path in (PACKAGES, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from server_min import Core, LEVELS  # noqa: E402
from mcp_tools import (  # noqa: E402
    SPECS as MCP_SPECS, register_mcp_tools, load_enabled_tools,
)

HOST = "127.0.0.1"  # nunca 0.0.0.0: só o próprio aparelho acessa
DEFAULT_PORT = 8766
MAX_BODY = 256 * 1024
NAME = "mauxsi-mcp"
VERSION = "0.1.0"
PROTOCOL_VERSION = "2025-06-18"

# Esquemas de entrada (JSON Schema) das ferramentas expostas.
SCHEMAS = {
    "list_dir": ({"path": {"type": "string"}}, []),
    "read_file": ({"path": {"type": "string"},
                   "max_bytes": {"type": "integer"}}, ["path"]),
    "search_text": ({"pattern": {"type": "string"},
                     "path": {"type": "string"},
                     "include": {"type": "string"},
                     "max_results": {"type": "integer"},
                     "case_sensitive": {"type": "boolean"},
                     "regex": {"type": "boolean"}}, ["pattern"]),
    "write_file": ({"path": {"type": "string"},
                    "content": {"type": "string"},
                    "overwrite": {"type": "boolean"}}, ["path", "content"]),
    "make_dir": ({"path": {"type": "string"}}, ["path"]),
    "copy": ({"src": {"type": "string"}, "dst": {"type": "string"},
              "overwrite": {"type": "boolean"}}, ["src", "dst"]),
    "move": ({"src": {"type": "string"}, "dst": {"type": "string"},
              "overwrite": {"type": "boolean"}}, ["src", "dst"]),
    "delete": ({"path": {"type": "string"}}, ["path"]),
    "undo": ({"entry": {"type": "string"}}, ["entry"]),
    "trash_list": ({}, []),
    "run_command": ({"command": {"type": "string"},
                     "cwd": {"type": "string"},
                     "timeout": {"type": "integer"}}, ["command"]),
    "apk_info": ({"path": {"type": "string"}}, ["path"]),
    "apk_search": ({"path": {"type": "string"},
                    "pattern": {"type": "string"},
                    "max_results": {"type": "integer"},
                    "case_sensitive": {"type": "boolean"},
                    "max_entry_bytes": {"type": "integer"}},
                   ["path", "pattern"]),
    "apk_sign": ({"path": {"type": "string"},
                  "keystore": {"type": "string"},
                  "alias": {"type": "string"},
                  "storepass": {"type": "string"},
                  "keypass": {"type": "string"}}, ["path"]),
    "project_create": ({"root": {"type": "string"},
                        "variant": {"type": "string",
                                    "enum": ["android_app", "java_library",
                                             "android_splitscreen"]},
                        "package": {"type": "string"},
                        "name": {"type": "string"}},
                       ["root", "variant"]),
}


def _token_file():
    return os.path.join(os.path.expanduser("~"), ".mauxsi", "mcp_token")


def load_or_create_token():
    """Token do servidor: env, depois arquivo 0600, criado na 1ª execução."""
    token = os.environ.get("MAUXSI_MCP_TOKEN", "").strip()
    if token:
        return token
    path = _token_file()
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    token = secrets.token_hex(32)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(token + "\n")
    return token


class McpCore:
    """Núcleo + ferramentas MCP + token + ferramentas ligadas."""

    def __init__(self, level=None, trash_root=None, config_path=None):
        from contracts import Autonomy  # noqa: E402
        self.core = Core(level=level or Autonomy.ASSISTIDO,
                         trash_root=trash_root)
        self.mcp_tools = register_mcp_tools(
            self.core.registry,
            enabled=load_enabled_tools(
                config_path
                or os.environ.get("MAUXSI_MCP_CONFIG")
                or os.path.join(HERE, "mcp_enabled.json")))
        self.token = load_or_create_token()
        self.sessions = set()

    def tool_list(self):
        out = []
        for spec in self.core.registry.list():
            if not self.mcp_tools.is_enabled(spec.name):
                continue
            props, required = SCHEMAS.get(spec.name, ({}, []))
            out.append({
                "name": spec.name,
                "description": spec.description,
                "inputSchema": {"type": "object", "properties": props,
                                "required": required},
            })
        return out

    def call(self, name, args):
        """Uma tools/call pelo Policy Engine. Retorna (ok, texto, erro)."""
        if not self.mcp_tools.is_enabled(name):
            return False, "", "ferramenta desligada: %s" % name
        approve = bool(args.pop("approve", False)) if isinstance(args, dict) else False
        if not isinstance(args, dict):
            return False, "", "arguments precisa ser um objeto"
        # As ferramentas novas guardam o próprio caminho (is_protected);
        # o Policy Engine olha args["path"] para as ferramentas do núcleo.
        result = self.core.run(name, args, approve=approve)
        if result["ok"]:
            return True, _to_text(result["output"]), ""
        error = result.get("error", "")
        if "permission.asked" in (result.get("events") or []) and not approve:
            return False, "", (
                "approval_required: esta ação pede aprovação no modo "
                "Assistido. Reenvie tools/call com \"approve\": true em "
                "arguments. Motivo: %s" % error)
        return False, "", error


def _to_text(output):
    if output is None:
        return ""
    if isinstance(output, str):
        return output
    return json.dumps(output, ensure_ascii=False, default=str)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    # -- utilidades ------------------------------------------------------
    def _send(self, code, payload, session_id=None):
        data = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        if session_id:
            self.send_header("mcp-session-id", session_id)
        self.end_headers()
        self.wfile.write(data)

    def _rpc_error(self, req_id, code, message, session_id=None):
        self._send(200, {"jsonrpc": "2.0", "id": req_id,
                         "error": {"code": code, "message": message}},
                   session_id=session_id)

    def _rpc_result(self, req_id, result, session_id=None):
        self._send(200, {"jsonrpc": "2.0", "id": req_id, "result": result},
                   session_id=session_id)

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None, "Content-Length inválido"
        if length > MAX_BODY:
            return None, "corpo grande demais"
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, UnicodeDecodeError):
            return None, "JSON inválido"
        if not isinstance(body, dict):
            return None, "JSON precisa ser um objeto"
        return body, ""

    def _check_auth(self):
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return False
        return secrets.compare_digest(auth[len("Bearer "):].strip(),
                                      self.server.mcp.token)

    # -- rotas -----------------------------------------------------------
    def do_GET(self):
        path = urlparse(self.path).path
        mcp = self.server.mcp
        if path == "/health":
            self._send(200, {"status": "ok", "name": NAME, "version": VERSION,
                             "tools": len(mcp.tool_list())})
        elif path == "/mcp":
            self._send(200, {"name": NAME, "version": VERSION,
                             "protocolVersion": PROTOCOL_VERSION,
                             "transport": "Streamable HTTP",
                             "endpoint": "/mcp",
                             "tools": [t["name"] for t in mcp.tool_list()],
                             "note": "POST /mcp com JSON-RPC 2.0 e "
                                     "Authorization: Bearer <token>"})
        else:
            self._send(404, {"error": "não encontrado"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/mcp":
            self._send(404, {"error": "não encontrado"})
            return
        if not self._check_auth():
            self._send(401, {"error": "token MCP inválido ou ausente; use "
                                      "Authorization: Bearer <token>"})
            return
        body, err = self._read_json()
        if body is None:
            self._send(400, {"error": err})
            return
        self._dispatch(body)

    def _dispatch(self, body):
        mcp = self.server.mcp
        method = body.get("method", "")
        req_id = body.get("id")
        params = body.get("params") or {}
        session_id = self.headers.get("mcp-session-id")
        if method == "notifications/initialized":
            # Notificação: sem resposta, só 202.
            self._send(202, {}, session_id=session_id)
            return
        if method == "initialize":
            new_session = uuid.uuid4().hex
            mcp.sessions.add(new_session)
            self._rpc_result(req_id, {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": NAME, "version": VERSION},
            }, session_id=new_session)
            return
        # Depois do initialize, o cliente reenvia o session id recebido.
        if session_id and session_id not in mcp.sessions:
            self._rpc_error(req_id, -32000, "sessão MCP desconhecida; "
                                            "refaça o initialize")
            return
        if method == "tools/list":
            self._rpc_result(req_id, {"tools": mcp.tool_list()},
                             session_id=session_id)
            return
        if method == "tools/call":
            name = params.get("name", "")
            args = params.get("arguments") or {}
            ok, text, error = mcp.call(name, args)
            content = ([{"type": "text", "text": text}] if ok else
                       [{"type": "text", "text": error}])
            self._rpc_result(req_id, {"content": content, "isError": not ok},
                             session_id=session_id)
            return
        if method == "ping":
            self._rpc_result(req_id, {}, session_id=session_id)
            return
        self._rpc_error(req_id, -32601, "método desconhecido: %s" % method,
                        session_id=session_id)

    def log_message(self, fmt, *args):
        sys.stderr.write("[mauxsi-mcp] " + (fmt % args) + "\n")


def create_mcp_server(port=DEFAULT_PORT, level=None, trash_root=None,
                     config_path=None, host=HOST):
    server = HTTPServer((host, port), Handler)
    server.mcp = McpCore(level=level, trash_root=trash_root,
                         config_path=config_path)
    return server


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    port = int(argv[0]) if argv else DEFAULT_PORT
    level_name = argv[1] if len(argv) > 1 else "assistido"
    level = LEVELS.get(level_name.lower())
    if level is None:
        print("nível inválido: %s (use: %s)"
              % (level_name, ", ".join(sorted(LEVELS))))
        return 2
    server = create_mcp_server(port, level=level)
    print("%s %s escutando em http://%s:%d/mcp (autonomia %s; Ctrl+C para parar)"
          % (NAME, VERSION, HOST, port, level_name.lower()))
    print("Token MCP: guarde-o no app (Mais > Servidor MCP). "
          "Ele NÃO aparece de novo aqui; está em ~/.mauxsi/mcp_token.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nParado.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
