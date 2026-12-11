"""Ponte local REST entre a UI desktop e o composition root (P9.8).

Decisoes de seguranca:

- bind exclusivo em ``127.0.0.1`` (sem exposição na rede);
- token obrigatorio em ``/tools`` e ``/run``, comparado em tempo constante;
- ``/health`` e publico e retorna apenas o nome do servico;
- corpo limitado, ``Connection: close`` e erros genericos (sem stack trace);
- toda execucao passa por ``DesktopApplication.run_tool`` (AgentCore,
  PolicyEngine e auditoria);
- chamadas serializadas no processo para evitar concorrência no nucleo.

A UI nunca recebe callables; recebe somente metadados e resultados JSON.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import threading
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Mapping, Optional, Sequence, Tuple

from .composition import (
    DesktopApplication,
    DesktopConfig,
    build_desktop_application,
)
from .sessions import (
    SessionNotFoundError,
    SessionStore,
    SessionStoreError,
)


DEFAULT_HOST = "127.0.0.1"
MAX_BODY_BYTES = 64 * 1024
DEFAULT_ORIGINS: Tuple[str, ...] = (
    "http://localhost:1420",
    "http://127.0.0.1:1420",
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
)
_MIN_TOKEN_LENGTH = 16


def _json_bytes(valor: Any) -> bytes:
    return json.dumps(
        valor, ensure_ascii=False, separators=(",", ":"), default=str
    ).encode("utf-8")


@dataclass(frozen=True)
class BridgeConfig:
    """Configuracao validada da ponte local."""

    token: str
    host: str = DEFAULT_HOST
    port: int = 0
    allowed_origins: Tuple[str, ...] = DEFAULT_ORIGINS
    max_body_bytes: int = MAX_BODY_BYTES

    def __post_init__(self) -> None:
        if type(self.token) is not str or len(self.token) < _MIN_TOKEN_LENGTH:
            raise ValueError(
                f"token da ponte precisa ter ao menos {_MIN_TOKEN_LENGTH} caracteres"
            )
        if self.host != DEFAULT_HOST:
            raise ValueError("a ponte so pode escutar em 127.0.0.1")
        if type(self.port) is not int or not (0 <= self.port <= 65535):
            raise ValueError("porta da ponte invalida")
        if not isinstance(self.allowed_origins, (tuple, list)):
            raise ValueError("allowed_origins deve ser tupla/lista")
        origens = []
        for origem in self.allowed_origins:
            if type(origem) is not str or not origem.strip():
                raise ValueError("origem permitida invalida")
            origens.append(origem.strip())
        object.__setattr__(self, "allowed_origins", tuple(origens))
        if (
            type(self.max_body_bytes) is not int
            or not (1 <= self.max_body_bytes <= 1_000_000)
        ):
            raise ValueError("max_body_bytes invalido")


class _Handler(BaseHTTPRequestHandler):
    server_version = "mauxSI-bridge/0.1"
    protocol_version = "HTTP/1.1"

    def setup(self) -> None:
        super().setup()
        # Evita conexoes penduradas segurando threads do servidor local.
        try:
            self.connection.settimeout(15.0)
        except OSError:
            pass

    def log_message(self, fmt: str, *args: Any) -> None:
        # Nunca registrar cabecalhos (podem conter token).
        return

    @property
    def bridge(self) -> "BridgeServer":
        return self.server.bridge  # type: ignore[attr-defined]

    def _origin_allowed(self) -> bool:
        origem = self.headers.get("Origin")
        if not origem:
            return True
        return origem in self.bridge.config.allowed_origins

    def _cors_headers(self) -> None:
        origem = self.headers.get("Origin")
        if origem and origem in self.bridge.config.allowed_origins:
            self.send_header("Access-Control-Allow-Origin", origem)
            self.send_header("Vary", "Origin")
            self.send_header(
                "Access-Control-Allow-Headers",
                "Authorization, Content-Type, X-MauxSI-Token",
            )
            self.send_header(
                "Access-Control-Allow-Methods", "GET, POST, OPTIONS"
            )
            self.send_header("Access-Control-Max-Age", "600")

    def _send_json(self, status: int, payload: Mapping[str, Any]) -> None:
        corpo = _json_bytes(payload)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self._cors_headers()
        self.end_headers()
        try:
            self.wfile.write(corpo)
        except OSError:
            pass
        self.close_connection = True

    def _authorized(self) -> bool:
        cabecalho = self.headers.get("Authorization", "")
        token = ""
        if cabecalho.lower().startswith("bearer "):
            token = cabecalho[7:].strip()
        if not token:
            token = self.headers.get("X-MauxSI-Token", "").strip()
        if not token:
            return False
        return secrets.compare_digest(token, self.bridge.config.token)

    def do_OPTIONS(self) -> None:  # noqa: N802
        if not self._origin_allowed():
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "origem negada"})
            return
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self._cors_headers()
        self.end_headers()
        self.close_connection = True

    def _route(self) -> Tuple[str, Tuple[str, ...]]:
        limpo = self.path.split("?", 1)[0].rstrip("/") or "/"
        return limpo, tuple(parte for parte in limpo.split("/") if parte)

    def _session_error(self, exc: Exception) -> None:
        if isinstance(exc, SessionNotFoundError):
            status = HTTPStatus.NOT_FOUND
        else:
            status = HTTPStatus.BAD_REQUEST
        self._send_json(status, {"ok": False, "error": str(exc)})

    def do_GET(self) -> None:  # noqa: N802
        rota, segmentos = self._route()
        if rota == "/health":
            self._send_json(
                HTTPStatus.OK,
                {"ok": True, "service": "mauxsi-desktop-bridge"},
            )
            return
        if not self._origin_allowed():
            self._send_json(
                HTTPStatus.FORBIDDEN, {"ok": False, "error": "origem negada"}
            )
            return
        if not self._authorized():
            self._send_json(
                HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "nao autorizado"}
            )
            return
        if rota == "/tools":
            ferramentas = [
                {
                    "name": spec.name,
                    "category": spec.category,
                    "risk": spec.risk.name,
                    "platforms": list(spec.platforms),
                }
                for spec in self.bridge.app.list_tools()
            ]
            self._send_json(HTTPStatus.OK, {"ok": True, "tools": ferramentas})
            return
        if rota == "/info":
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "service": "mauxsi-desktop-bridge",
                    "version": "0.1.0",
                    "autonomy": self.bridge.app.autonomy.name,
                    "workspace": self.bridge.app.workspace,
                    "tools": len(self.bridge.app.list_tools()),
                    "code": self.bridge.app.code_enabled,
                },
            )
            return
        if rota == "/sessions":
            sessoes = [item.to_dict() for item in self.bridge.sessions.list()]
            self._send_json(HTTPStatus.OK, {"ok": True, "sessions": sessoes})
            return
        if len(segmentos) == 2 and segmentos[0] == "sessions":
            try:
                dados = self.bridge.sessions.load(segmentos[1])
            except Exception as exc:
                self._session_error(exc)
                return
            self._send_json(HTTPStatus.OK, {"ok": True, **dados})
            return
        self._send_json(
            HTTPStatus.NOT_FOUND, {"ok": False, "error": "rota desconhecida"}
        )

    def _read_json_body(self) -> Optional[Mapping[str, Any]]:
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
        except (TypeError, ValueError):
            self._send_json(
                HTTPStatus.BAD_REQUEST, {"ok": False, "error": "content-length invalido"}
            )
            return None
        if tamanho < 0:
            self._send_json(
                HTTPStatus.BAD_REQUEST, {"ok": False, "error": "content-length invalido"}
            )
            return None
        if tamanho > self.bridge.config.max_body_bytes:
            self._send_json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                {"ok": False, "error": "corpo grande demais"},
            )
            return None
        if tamanho == 0:
            return {}
        try:
            bruto = self.rfile.read(tamanho)
        except OSError:
            self._send_json(
                HTTPStatus.BAD_REQUEST, {"ok": False, "error": "falha ao ler corpo"}
            )
            return None
        try:
            payload = json.loads(bruto.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError):
            self._send_json(
                HTTPStatus.BAD_REQUEST, {"ok": False, "error": "json invalido"}
            )
            return None
        if not isinstance(payload, dict):
            self._send_json(
                HTTPStatus.BAD_REQUEST, {"ok": False, "error": "corpo deve ser objeto"}
            )
            return None
        return payload

    def do_POST(self) -> None:  # noqa: N802
        rota, segmentos = self._route()
        if not self._origin_allowed():
            self._send_json(
                HTTPStatus.FORBIDDEN, {"ok": False, "error": "origem negada"}
            )
            return
        if not self._authorized():
            self._send_json(
                HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "nao autorizado"}
            )
            return
        if rota == "/sessions":
            payload = self._read_json_body()
            if payload is None:
                return
            try:
                info = self.bridge.sessions.create(payload.get("title"))
            except Exception as exc:
                self._session_error(exc)
                return
            self._send_json(
                HTTPStatus.CREATED, {"ok": True, "session": info.to_dict()}
            )
            return
        if (
            len(segmentos) == 3
            and segmentos[0] == "sessions"
            and segmentos[2] == "messages"
        ):
            payload = self._read_json_body()
            if payload is None:
                return
            try:
                mensagem = self.bridge.sessions.append_message(
                    segmentos[1], payload.get("role"), payload.get("content")
                )
            except Exception as exc:
                self._session_error(exc)
                return
            self._send_json(HTTPStatus.OK, {"ok": True, "message": mensagem})
            return
        if rota != "/run":
            self._send_json(
                HTTPStatus.NOT_FOUND, {"ok": False, "error": "rota desconhecida"}
            )
            return
        payload = self._read_json_body()
        if payload is None:
            return

        nome = payload.get("name")
        argumentos = payload.get("args", {})
        task_id = payload.get("task_id", "")
        if type(nome) is not str or not nome.strip():
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "name invalido"},
            )
            return
        if argumentos is None:
            argumentos = {}
        if not isinstance(argumentos, Mapping):
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "args invalidos"},
            )
            return
        if type(task_id) is not str:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "task_id invalido"},
            )
            return

        resultado = self.bridge.execute(nome.strip(), dict(argumentos), task_id)
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": resultado.ok,
                "result": {
                    "call_id": resultado.call_id,
                    "ok": resultado.ok,
                    "output": resultado.output,
                    "error": resultado.error,
                },
            },
        )

    def do_PATCH(self) -> None:  # noqa: N802
        _rota, segmentos = self._route()
        if not self._origin_allowed():
            self._send_json(
                HTTPStatus.FORBIDDEN, {"ok": False, "error": "origem negada"}
            )
            return
        if not self._authorized():
            self._send_json(
                HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "nao autorizado"}
            )
            return
        if len(segmentos) != 2 or segmentos[0] != "sessions":
            self._send_json(
                HTTPStatus.NOT_FOUND, {"ok": False, "error": "rota desconhecida"}
            )
            return
        payload = self._read_json_body()
        if payload is None:
            return
        try:
            info = self.bridge.sessions.rename(segmentos[1], payload.get("title"))
        except Exception as exc:
            self._session_error(exc)
            return
        self._send_json(HTTPStatus.OK, {"ok": True, "session": info.to_dict()})

    def do_DELETE(self) -> None:  # noqa: N802
        _rota, segmentos = self._route()
        if not self._origin_allowed():
            self._send_json(
                HTTPStatus.FORBIDDEN, {"ok": False, "error": "origem negada"}
            )
            return
        if not self._authorized():
            self._send_json(
                HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "nao autorizado"}
            )
            return
        if len(segmentos) != 2 or segmentos[0] != "sessions":
            self._send_json(
                HTTPStatus.NOT_FOUND, {"ok": False, "error": "rota desconhecida"}
            )
            return
        try:
            self.bridge.sessions.delete(segmentos[1])
        except Exception as exc:
            self._session_error(exc)
            return
        self._send_json(HTTPStatus.OK, {"ok": True, "deleted": True})


class BridgeServer:
    """Servidor HTTP local que encapsula um ``DesktopApplication``."""

    def __init__(
        self,
        app: DesktopApplication,
        config: BridgeConfig,
        *,
        sessions: Optional[SessionStore] = None,
    ):
        if not isinstance(app, DesktopApplication):
            raise TypeError("app deve ser DesktopApplication")
        if not isinstance(config, BridgeConfig):
            raise TypeError("config deve ser BridgeConfig")
        if sessions is not None and not isinstance(sessions, SessionStore):
            raise TypeError("sessions deve ser SessionStore")
        self.app = app
        self.config = config
        self.sessions = sessions or SessionStore()
        self._lock = threading.RLock()
        self._started = False
        self._httpd = ThreadingHTTPServer(
            (config.host, config.port), _Handler, bind_and_activate=False
        )
        self._httpd.bridge = self  # type: ignore[attr-defined]
        self._httpd.daemon_threads = True
        self._httpd.allow_reuse_address = True
        try:
            self._httpd.server_bind()
            self._httpd.server_activate()
        except OSError:
            self._httpd.server_close()
            raise
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            name="mauxsi-bridge",
            daemon=True,
        )

    @property
    def port(self) -> int:
        return int(self._httpd.server_address[1])

    @property
    def url(self) -> str:
        return f"http://{self.config.host}:{self.port}"

    @property
    def is_running(self) -> bool:
        return self._started

    def start(self) -> "BridgeServer":
        if not self._started:
            self._thread.start()
            self._started = True
        return self

    def stop(self) -> None:
        if self._started:
            self._httpd.shutdown()
            self._started = False
        self._httpd.server_close()

    def execute(self, name: str, args: Mapping[str, Any], task_id: str = ""):
        """Serializa a chamada no nucleo (AgentCore/PolicyEngine/auditoria)."""
        with self._lock:
            return self.app.run_tool(name, args, task_id=task_id)

    def __enter__(self) -> "BridgeServer":
        return self.start()

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.stop()
        return False


def start_bridge(
    app: DesktopApplication,
    *,
    token: Optional[str] = None,
    port: int = 0,
    allowed_origins: Optional[Sequence[str]] = None,
    max_body_bytes: int = MAX_BODY_BYTES,
    sessions: Optional[SessionStore] = None,
) -> BridgeServer:
    """Cria e inicia a ponte; sem token, gera um segredo aleatorio."""
    config = BridgeConfig(
        token=token or secrets.token_urlsafe(32),
        port=port,
        allowed_origins=tuple(allowed_origins or DEFAULT_ORIGINS),
        max_body_bytes=max_body_bytes,
    )
    return BridgeServer(app, config, sessions=sessions).start()


def _parse_autonomy(valor: str):
    from contracts import Autonomy

    try:
        return Autonomy[valor.strip().upper()]
    except KeyError:
        return None


def read_token_file(path: str) -> str:
    """Le o token de um arquivo (evita expor o segredo em argv)."""
    if type(path) is not str or not path.strip():
        raise ValueError("caminho do token invalido")
    with open(path, "r", encoding="utf-8") as arquivo:
        token = arquivo.read().strip()
    if len(token) < _MIN_TOKEN_LENGTH:
        raise ValueError(
            f"token do arquivo precisa ter ao menos {_MIN_TOKEN_LENGTH} caracteres"
        )
    return token


def resolve_token(args: argparse.Namespace) -> str:
    """Precedencia: --token, --token-file, env, aleatorio."""
    if args.token:
        return args.token
    if args.token_file:
        return read_token_file(args.token_file)
    env_token = os.environ.get("MAUXSI_BRIDGE_TOKEN", "").strip()
    if env_token:
        return env_token
    return secrets.token_urlsafe(32)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m apps.desktop.bridge",
        description=(
            "Ponte REST local (127.0.0.1) entre a UI e o composition root. "
            "Toda chamada passa pelo AgentCore/PolicyEngine/auditoria."
        ),
    )
    parser.add_argument("--workspace", help="Workspace dedicado.")
    parser.add_argument("--audit", help="Arquivo de auditoria.")
    parser.add_argument(
        "--autonomy",
        default="OBSERVADOR",
        help="OBSERVADOR, ASSISTIDO, OPERACIONAL, AVANCADO, TOTAL ou PERSONALIZADO.",
    )
    parser.add_argument("--port", type=int, default=0, help="Porta (0 = efemera).")
    parser.add_argument(
        "--sessions-root",
        help="Diretorio das sessoes (padrao: %%LOCALAPPDATA%%/mauxSI/sessions).",
    )
    parser.add_argument(
        "--token",
        help="Token fixo (>= 16 caracteres). Se omitido, usa --token-file, "
        "MAUXSI_BRIDGE_TOKEN ou gera um aleatorio.",
    )
    parser.add_argument(
        "--token-file",
        help="Arquivo com o token (>= 16 caracteres); evita expor o segredo em argv.",
    )
    parser.add_argument(
        "--print-token",
        action="store_true",
        help="Imprime o token no console (apenas para desenvolvimento local).",
    )
    parser.add_argument(
        "--code",
        action="store_true",
        help="Registra write_file, make_dir e run_command (modo Codar).",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    nivel = _parse_autonomy(args.autonomy)
    if nivel is None:
        print(f"autonomia invalida: {args.autonomy}", file=sys.stderr)
        return 2
    try:
        if args.workspace:
            from .composition import default_audit_path

            config = DesktopConfig(
                workspace=args.workspace,
                audit_path=args.audit or default_audit_path(),
                autonomy=nivel,
                code_enabled=args.code,
            )
        else:
            config = DesktopConfig.from_environment(
                audit_path=args.audit,
                autonomy=nivel,
                code_enabled=args.code,
            )
    except Exception as exc:
        print(
            f"configuracao invalida: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 2

    try:
        app = build_desktop_application(config)
    except Exception as exc:
        print(f"composicao negada: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3

    try:
        token = resolve_token(args)
    except Exception as exc:
        app.close()
        print(f"token invalido: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 4

    sessions = SessionStore(args.sessions_root) if args.sessions_root else None
    try:
        bridge = start_bridge(
            app, token=token, port=args.port, sessions=sessions
        )
    except Exception as exc:
        app.close()
        print(f"ponte nao iniciou: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 4

    print(f"mauxSI bridge: {bridge.url}")
    if args.print_token:
        print(f"token: {token}")
    print("Ctrl+C para encerrar.")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        bridge.stop()
        app.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
