"""Sidecar do núcleo desktop para o shell Tauri (SEM-PC-01 / P9.8b).

Fluxo:
1. gera um token por sessão e grava em arquivo fora do workspace;
2. sobe o ``DesktopApplication`` + ``BridgeServer`` em porta efêmera;
3. emite um handshake JSON (sem o token) em stdout e/ou arquivo;
4. encerra a ponte e apaga o token ao terminar.

O shell lê o handshake, depois lê o token do arquivo indicado. O token nunca
aparece em ``argv`` nem no stdout.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional, Sequence

from .bridge import BridgeServer, start_bridge
from .composition import (
    DesktopApplication,
    DesktopConfig,
    build_desktop_application,
    default_audit_path,
)
from .sessions import SessionStore


def default_token_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
    return os.path.join(base, "mauxSI", "runtime", "bridge-token.txt")


def _atomic_write(path: str, text: str) -> None:
    diretorio = os.path.dirname(path) or "."
    os.makedirs(diretorio, exist_ok=True)
    tmp = path + ".tmp-" + secrets.token_hex(6)
    with open(tmp, "w", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(text)
        arquivo.flush()
        os.fsync(arquivo.fileno())
    os.replace(tmp, path)


def write_token_file(path: str, token: str) -> str:
    if type(token) is not str or len(token) < 16:
        raise ValueError("token precisa ter ao menos 16 caracteres")
    destino = os.path.abspath(path)
    _atomic_write(destino, token + "\n")
    return destino


def read_token_file(path: str) -> str:
    with open(path, "r", encoding="utf-8") as arquivo:
        token = arquivo.read().strip()
    if len(token) < 16:
        raise ValueError("token do arquivo invalido")
    return token


@dataclass(frozen=True)
class SidecarHandshake:
    url: str
    pid: int
    started_at: float
    token_file: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "service": "mauxsi-desktop-sidecar",
            "version": 1,
            "url": self.url,
            "pid": self.pid,
            "started_at": self.started_at,
            "token_file": self.token_file,
        }

    def to_json(self) -> str:
        return json.dumps(
            self.to_dict(), ensure_ascii=False, separators=(",", ":"), sort_keys=True
        )


class SidecarHandle:
    """Handle de um sidecar ativo; encerra ponte e remove token."""

    def __init__(
        self,
        app: DesktopApplication,
        bridge: BridgeServer,
        token_file: str,
        handshake: SidecarHandshake,
        handshake_file: Optional[str] = None,
    ):
        self.app = app
        self.bridge = bridge
        self.token_file = token_file
        self.handshake = handshake
        self.handshake_file = handshake_file
        self._stopped = False
        self._lock = threading.RLock()

    @property
    def is_running(self) -> bool:
        return not self._stopped and self.bridge.is_running

    def stop(self, *, remove_handshake: bool = True) -> None:
        with self._lock:
            if self._stopped:
                return
            self._stopped = True
        try:
            self.bridge.stop()
        finally:
            try:
                self.app.close()
            finally:
                for caminho in (self.token_file, self.handshake_file):
                    if not caminho or not remove_handshake and caminho == self.handshake_file:
                        continue
                    try:
                        os.remove(caminho)
                    except OSError:
                        pass

    def __enter__(self) -> "SidecarHandle":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.stop()
        return False


def start_sidecar(
    app: DesktopApplication,
    *,
    token_file: Optional[str] = None,
    handshake_file: Optional[str] = None,
    token: Optional[str] = None,
    port: int = 0,
    sessions_root: Optional[str] = None,
) -> SidecarHandle:
    """Inicia o sidecar e devolve um handle pronto para o shell."""
    if not isinstance(app, DesktopApplication):
        raise TypeError("app deve ser DesktopApplication")
    destino_token = os.path.abspath(token_file or default_token_path())
    segredo = token or secrets.token_urlsafe(32)
    write_token_file(destino_token, segredo)
    sessions = SessionStore(sessions_root) if sessions_root else None
    bridge = start_bridge(app, token=segredo, port=port, sessions=sessions)
    handshake = SidecarHandshake(
        url=bridge.url,
        pid=os.getpid(),
        started_at=time.time(),
        token_file=destino_token,
    )
    arquivo_handshake = None
    if handshake_file:
        arquivo_handshake = os.path.abspath(handshake_file)
        _atomic_write(arquivo_handshake, handshake.to_json() + "\n")
    return SidecarHandle(
        app=app,
        bridge=bridge,
        token_file=destino_token,
        handshake=handshake,
        handshake_file=arquivo_handshake,
    )


def _parse_autonomy(valor: str):
    from contracts import Autonomy

    try:
        return Autonomy[valor.strip().upper()]
    except KeyError:
        return None


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m apps.desktop.sidecar",
        description=(
            "Sidecar local do mauxSI desktop: ponte em 127.0.0.1 com token por "
            "sessao e handshake JSON para o shell Tauri."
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
    parser.add_argument("--token-file", help="Arquivo do token por sessao.")
    parser.add_argument("--handshake-file", help="Arquivo do handshake JSON.")
    parser.add_argument(
        "--sessions-root",
        help="Diretorio das sessoes (padrao: %%LOCALAPPDATA%%/mauxSI/sessions).",
    )
    parser.add_argument(
        "--print-handshake",
        action="store_true",
        help="Imprime o handshake (sem token) em stdout.",
    )
    parser.add_argument(
        "--stop-after",
        type=float,
        default=0,
        help="Encerra sozinho apos N segundos (diagnostico/teste).",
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
        print(f"configuracao invalida: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    try:
        app = build_desktop_application(config)
    except Exception as exc:
        print(f"composicao negada: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3

    try:
        handle = start_sidecar(
            app,
            token_file=args.token_file,
            handshake_file=args.handshake_file,
            port=args.port,
            sessions_root=args.sessions_root,
        )
    except Exception as exc:
        app.close()
        print(f"sidecar nao iniciou: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 4

    if args.print_handshake or not args.handshake_file:
        print(handle.handshake.to_json(), flush=True)
    elif args.handshake_file:
        print(f"mauxSI sidecar: {handle.handshake.url}", flush=True)

    try:
        if args.stop_after and args.stop_after > 0:
            threading.Event().wait(args.stop_after)
        else:
            threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        handle.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
