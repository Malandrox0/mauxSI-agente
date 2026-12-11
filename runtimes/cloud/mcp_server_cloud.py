#!/usr/bin/env python3
"""mauxSI MCP na nuvem — adaptacao segura do servidor local para a Manufact.

Diferencas para o servidor local (127.0.0.1:8766):
- Escuta em 0.0.0.0 na porta da variavel PORT (padrao 3000), porque a
  nuvem precisa alcancar o processo. A protecao nao esta no bind, e sim
  no gateway da Manufact (HTTPS, IP allowlist, rate limiting) + token.
- Token OBRIGATORIO em MAUXSI_MCP_TOKEN (min. 32 caracteres). Sem token
  o processo nem sobe. Nunca gera token sozinho, nunca grava em arquivo.
- Somente leitura por padrao: list_dir, read_file, search_text.
- Escrita so com MAUXSI_CLOUD_ALLOW_WRITES=1, e ainda pede approve=true
  por chamada. run_command, apk_sign, delete, copy e move NAO existem
  aqui, de proposito.
- Tudo fica dentro de MAUXSI_CLOUD_ROOT (padrao /data/workspace).
  Caminhos fora da raiz, links simbolicos que escapam e arquivos acima
  de 1 MiB sao recusados.
- Limite simples por IP: 60 requisicoes/min por padrao
  (MAUXSI_CLOUD_RATE_PER_MINUTE).

Somente biblioteca padrao. Sem dependencias externas.
Uso na Manufact:
    startCommand: python3 runtimes/cloud/mcp_server_cloud.py
    port: 3000
    env: MAUXSI_MCP_TOKEN=<token forte, variavel secreta>
         MAUXSI_CLOUD_ROOT=/data/workspace
"""
import json
import os
import re
import secrets
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

NAME = "mauxsi-mcp-cloud"
VERSION = "0.1.0"
PROTOCOL_VERSION = "2025-06-18"
MAX_BODY = 256 * 1024
MAX_READ_BYTES = 1 * 1024 * 1024
MAX_SEARCH_RESULTS = 50

HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", "3000"))

TOKEN = os.environ.get("MAUXSI_MCP_TOKEN", "").strip()
if len(TOKEN) < 32:
    print("ERRO: MAUXSI_MCP_TOKEN ausente ou curto (min. 32 caracteres).",
          file=sys.stderr)
    sys.exit(2)

ROOT = Path(os.environ.get("MAUXSI_CLOUD_ROOT", "/data/workspace")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)

ALLOW_WRITES = os.environ.get("MAUXSI_CLOUD_ALLOW_WRITES", "0") == "1"
RATE_PER_MINUTE = int(os.environ.get("MAUXSI_CLOUD_RATE_PER_MINUTE", "60"))

# Rate limit em memoria: {ip: [timestamps]}
_hits = {}


def _rate_limited(ip):
    now = time.time()
    window = [t for t in _hits.get(ip, []) if now - t < 60]
    if len(window) >= RATE_PER_MINUTE:
        _hits[ip] = window
        return True
    window.append(now)
    _hits[ip] = window
    return False


def _safe_path(rel):
    """Resolve um caminho relativo dentro de ROOT; recusa fuga."""
    p = (ROOT / str(rel or ".")).resolve()
    if p != ROOT and ROOT not in p.parents:
        raise ValueError("caminho fora da pasta do projeto")
    return p


TOOLS = [
    {"name": "list_dir",
     "description": "Lista arquivos e pastas dentro da pasta do projeto.",
     "inputSchema": {"type": "object",
                     "properties": {"path": {"type": "string"}},
                     "required": []}},
    {"name": "read_file",
     "description": "Le um arquivo de texto dentro da pasta do projeto (max 1 MiB).",
     "inputSchema": {"type": "object",
                     "properties": {"path": {"type": "string"}},
                     "required": ["path"]}},
    {"name": "search_text",
     "description": "Busca texto em arquivos dentro da pasta do projeto.",
     "inputSchema": {"type": "object",
                     "properties": {"pattern": {"type": "string"},
                                    "path": {"type": "string"},
                                    "max_results": {"type": "integer"}},
                     "required": ["pattern"]}},
]

if ALLOW_WRITES:
    TOOLS += [
        {"name": "write_file",
         "description": "Escreve um arquivo dentro da pasta do projeto. Exige approve=true.",
         "inputSchema": {"type": "object",
                         "properties": {"path": {"type": "string"},
                                        "content": {"type": "string"},
                                        "overwrite": {"type": "boolean"}},
                         "required": ["path", "content"]}},
        {"name": "make_dir",
         "description": "Cria uma pasta dentro da pasta do projeto. Exige approve=true.",
         "inputSchema": {"type": "object",
                         "properties": {"path": {"type": "string"}},
                         "required": ["path"]}},
    ]


def _call(name, args):
    if not isinstance(args, dict):
        return False, "arguments precisa ser um objeto"
    try:
        if name == "list_dir":
            p = _safe_path(args.get("path", "."))
            if not p.is_dir():
                return False, "pasta nao encontrada"
            items = sorted(f.name + ("/" if f.is_dir() else "")
                           for f in p.iterdir())
            return True, "\n".join(items) or "(vazio)"
        if name == "read_file":
            p = _safe_path(args.get("path", ""))
            if not p.is_file():
                return False, "arquivo nao encontrado"
            if p.stat().st_size > MAX_READ_BYTES:
                return False, "arquivo grande demais (max 1 MiB)"
            return True, p.read_text(encoding="utf-8", errors="replace")
        if name == "search_text":
            pattern = str(args.get("pattern", ""))
            if not pattern:
                return False, "pattern obrigatorio"
            base = _safe_path(args.get("path", "."))
            limit = min(int(args.get("max_results") or MAX_SEARCH_RESULTS),
                        MAX_SEARCH_RESULTS)
            found = []
            for f in base.rglob("*"):
                if len(found) >= limit or not f.is_file():
                    continue
                if f.stat().st_size > MAX_READ_BYTES:
                    continue
                try:
                    text = f.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for i, line in enumerate(text.splitlines(), 1):
                    if pattern in line:
                        found.append("%s:%d: %s" % (f.relative_to(ROOT), i, line.strip()))
                        if len(found) >= limit:
                            break
            return True, "\n".join(found) or "(nenhum resultado)"
        if name == "write_file":
            if not ALLOW_WRITES:
                return False, "escrita desligada na nuvem"
            if not args.get("approve"):
                return False, ("approval_required: reenvie com "
                               "\"approve\": true em arguments")
            p = _safe_path(args.get("path", ""))
            if p.exists() and not args.get("overwrite"):
                return False, "arquivo ja existe (use overwrite=true)"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(str(args.get("content", "")), encoding="utf-8")
            return True, "escrito: %s" % p.relative_to(ROOT)
        if name == "make_dir":
            if not ALLOW_WRITES:
                return False, "escrita desligada na nuvem"
            if not args.get("approve"):
                return False, ("approval_required: reenvie com "
                               "\"approve\": true em arguments")
            p = _safe_path(args.get("path", ""))
            p.mkdir(parents=True, exist_ok=True)
            return True, "pasta criada: %s" % p.relative_to(ROOT)
    except (ValueError, OSError, UnicodeDecodeError) as exc:
        return False, str(exc)
    return False, "ferramenta desconhecida ou desligada: %s" % name


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    sessions = set()

    def _send(self, code, payload, session_id=None):
        data = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        if session_id:
            self.send_header("mcp-session-id", session_id)
        self.end_headers()
        self.wfile.write(data)

    def _check_auth(self):
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return False
        return secrets.compare_digest(auth[len("Bearer "):].strip(), TOKEN)

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None, "Content-Length invalido"
        if length > MAX_BODY:
            return None, "corpo grande demais"
        try:
            return json.loads(self.rfile.read(length) or b"{}"), ""
        except (ValueError, UnicodeDecodeError):
            return None, "JSON invalido"

    def do_GET(self):
        ip = self.client_address[0]
        if _rate_limited(ip):
            self._send(429, {"error": "muitas requisicoes, tente de novo em 1 min"})
            return
        path = urlparse(self.path).path
        if path == "/health":
            self._send(200, {"status": "ok", "name": NAME, "version": VERSION,
                             "tools": len(TOOLS), "writes": ALLOW_WRITES})
            return
        if path == "/mcp":
            if not self._check_auth():
                self._send(401, {"error": "token MCP invalido ou ausente"})
                return
            self._send(200, {"name": NAME, "version": VERSION,
                             "protocolVersion": PROTOCOL_VERSION,
                             "transport": "Streamable HTTP",
                             "endpoint": "/mcp",
                             "tools": [t["name"] for t in TOOLS]})
            return
        self._send(404, {"error": "nao encontrado"})

    def do_POST(self):
        ip = self.client_address[0]
        if _rate_limited(ip):
            self._send(429, {"error": "muitas requisicoes, tente de novo em 1 min"})
            return
        if urlparse(self.path).path != "/mcp":
            self._send(404, {"error": "nao encontrado"})
            return
        if not self._check_auth():
            self._send(401, {"error": "token MCP invalido ou ausente; use Authorization: Bearer <token>"})
            return
        body, err = self._read_json()
        if body is None:
            self._send(400, {"error": err})
            return
        method = body.get("method", "")
        req_id = body.get("id")
        params = body.get("params") or {}
        session_id = self.headers.get("mcp-session-id")
        if method == "notifications/initialized":
            self._send(202, {}, session_id=session_id)
            return
        if method == "initialize":
            new_session = uuid.uuid4().hex
            self.sessions.add(new_session)
            self._send(200, {"jsonrpc": "2.0", "id": req_id, "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": NAME, "version": VERSION}}},
                session_id=new_session)
            return
        if session_id and session_id not in self.sessions:
            self._send(200, {"jsonrpc": "2.0", "id": req_id,
                             "error": {"code": -32000, "message": "sessao MCP desconhecida; refaca o initialize"}},
                       session_id=session_id)
            return
        if method == "tools/list":
            self._send(200, {"jsonrpc": "2.0", "id": req_id,
                             "result": {"tools": TOOLS}}, session_id=session_id)
            return
        if method == "tools/call":
            ok, text = _call(params.get("name", ""), params.get("arguments") or {})
            self._send(200, {"jsonrpc": "2.0", "id": req_id, "result": {
                "content": [{"type": "text", "text": text}], "isError": not ok}},
                session_id=session_id)
            return
        if method == "ping":
            self._send(200, {"jsonrpc": "2.0", "id": req_id, "result": {}},
                       session_id=session_id)
            return
        self._send(200, {"jsonrpc": "2.0", "id": req_id,
                         "error": {"code": -32601, "message": "metodo desconhecido: %s" % method}},
                   session_id=session_id)

    def log_message(self, fmt, *args):
        sys.stderr.write("[mauxsi-mcp-cloud] " + (fmt % args) + "\n")


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print("%s %s escutando em http://%s:%d/mcp (somente leitura: %s)"
          % (NAME, VERSION, HOST, PORT, "sim" if not ALLOW_WRITES else "nao"),
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nParado.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
