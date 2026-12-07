#!/usr/bin/env python3
"""mauxSI núcleo mínimo (v0), só biblioteca padrão.

Uso (no Termux ou no Ubuntu proot):
    python3 server_min.py            # porta 8765
    python3 server_min.py 9000       # outra porta

Escuta SOMENTE em 127.0.0.1. Endpoints:
    GET  /health  -> {"status": "ok", "name": "mauxsi-core", "version": "0.0.1"}
    POST /echo    -> corpo {"text": "..."}  resposta {"echo": "..."}

Destino no repositório: runtimes/android/server_min.py
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

HOST = "127.0.0.1"  # nunca 0.0.0.0: só o próprio aparelho acessa
DEFAULT_PORT = 8765
MAX_BODY = 64 * 1024  # recusa corpos maiores que 64 KB
NAME = "mauxsi-core"
VERSION = "0.0.1"


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok", "name": NAME, "version": VERSION})
        else:
            self._send(404, {"error": "não encontrado"})

    def do_POST(self):
        if self.path != "/echo":
            self._send(404, {"error": "não encontrado"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(400, {"error": "Content-Length inválido"})
            return
        if length > MAX_BODY:
            self._send(413, {"error": "corpo grande demais"})
            return
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
            text = body.get("text", "") if isinstance(body, dict) else ""
        except (ValueError, UnicodeDecodeError):
            self._send(400, {"error": "JSON inválido"})
            return
        self._send(200, {"echo": str(text)})

    def log_message(self, fmt, *args):
        sys.stderr.write("[mauxsi-core] " + (fmt % args) + "\n")


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PORT
    server = HTTPServer((HOST, port), Handler)
    print(f"{NAME} {VERSION} escutando em http://{HOST}:{port} (Ctrl+C para parar)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nParado.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
