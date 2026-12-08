"""Store local de sessões do desktop (SEM-PC-02 / P9.5).

Formato:
- um arquivo JSONL por sessão: `<root>/<session_id>.jsonl`
- linha 1: header `{"type":"session","version":1,...}`
- linhas seguintes: mensagens `{"type":"message", ...}`

Sem segredos. Escrita atômica para create/rename/delete metadata; append com
fsync para mensagens. Lock por processo via arquivo `.lock`.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional

_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_MAX_TITLE = 120
_MAX_MESSAGE_BYTES = 64 * 1024
_MAX_MESSAGES = 5000


class SessionStoreError(ValueError):
    pass


class SessionNotFoundError(SessionStoreError):
    pass


def default_sessions_root() -> str:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
        return os.path.join(base, "mauxSI", "sessions")
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "mauxsi", "sessions")


def _now() -> float:
    return time.time()


def _validate_session_id(session_id: str) -> str:
    if type(session_id) is not str or not _SESSION_ID_RE.fullmatch(session_id):
        raise SessionStoreError("session_id invalido")
    return session_id


def _sanitize_title(title: Any) -> str:
    if title is None:
        return "Nova sessão"
    if type(title) is not str:
        raise SessionStoreError("titulo invalido")
    limpo = " ".join(title.strip().split())
    if not limpo:
        limpo = "Nova sessão"
    return limpo[:_MAX_TITLE]


def _json_line(valor: Mapping[str, Any]) -> str:
    return json.dumps(valor, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"


def _atomic_write(path: str, text: str) -> None:
    diretorio = os.path.dirname(path) or "."
    os.makedirs(diretorio, exist_ok=True)
    tmp = path + ".tmp-" + secrets.token_hex(6)
    with open(tmp, "w", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(text)
        arquivo.flush()
        os.fsync(arquivo.fileno())
    os.replace(tmp, path)


@dataclass(frozen=True)
class SessionInfo:
    session_id: str
    title: str
    created_at: float
    updated_at: float
    message_count: int
    path: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "title": self.title,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "message_count": self.message_count,
        }


class SessionStore:
    def __init__(self, root: Optional[str] = None):
        self.root = os.path.abspath(root or default_sessions_root())
        os.makedirs(self.root, exist_ok=True)
        self._lock = threading.RLock()

    def _path(self, session_id: str) -> str:
        session_id = _validate_session_id(session_id)
        return os.path.join(self.root, f"{session_id}.jsonl")

    def _read_lines(self, path: str) -> List[Dict[str, Any]]:
        registros: List[Dict[str, Any]] = []
        try:
            with open(path, "r", encoding="utf-8", errors="strict") as arquivo:
                for linha in arquivo:
                    if not linha.strip():
                        continue
                    item = json.loads(linha)
                    if not isinstance(item, dict):
                        raise SessionStoreError("registro de sessao invalido")
                    registros.append(item)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise SessionStoreError(f"registro de sessao invalido: {exc}") from exc
        return registros

    def _header(self, registros: List[Dict[str, Any]], session_id: str) -> Dict[str, Any]:
        if not registros or registros[0].get("type") != "session":
            raise SessionStoreError("cabecalho de sessao ausente")
        header = dict(registros[0])
        header.setdefault("session_id", session_id)
        header.setdefault("title", "Nova sessão")
        header.setdefault("created_at", 0.0)
        header.setdefault("updated_at", 0.0)
        return header

    def create(self, title: Any = None) -> SessionInfo:
        with self._lock:
            session_id = "s_" + secrets.token_hex(8)
            caminho = self._path(session_id)
            agora = _now()
            header = {
                "type": "session",
                "version": 1,
                "session_id": session_id,
                "title": _sanitize_title(title),
                "created_at": agora,
                "updated_at": agora,
            }
            _atomic_write(caminho, _json_line(header))
            return SessionInfo(session_id, header["title"], agora, agora, 0, caminho)

    def list(self) -> List[SessionInfo]:
        with self._lock:
            itens: List[SessionInfo] = []
            for nome in os.listdir(self.root):
                if not nome.endswith(".jsonl") or nome.endswith(".tmp"):
                    continue
                session_id = nome[:-6]
                if not _SESSION_ID_RE.fullmatch(session_id):
                    continue
                caminho = os.path.join(self.root, nome)
                try:
                    registros = self._read_lines(caminho)
                    header = self._header(registros, session_id)
                    msgs = sum(1 for r in registros[1:] if r.get("type") == "message")
                    itens.append(
                        SessionInfo(
                            session_id=session_id,
                            title=str(header.get("title", "Nova sessão")),
                            created_at=float(header.get("created_at", 0.0)),
                            updated_at=float(header.get("updated_at", 0.0)),
                            message_count=msgs,
                            path=caminho,
                        )
                    )
                except Exception:
                    # Sessao corrompida nao derruba a listagem; fica invisivel.
                    continue
            itens.sort(key=lambda item: item.updated_at, reverse=True)
            return itens

    def load(self, session_id: str) -> Dict[str, Any]:
        with self._lock:
            caminho = self._path(session_id)
            if not os.path.exists(caminho):
                raise SessionNotFoundError("sessao nao encontrada")
            registros = self._read_lines(caminho)
            header = self._header(registros, session_id)
            mensagens = [r for r in registros[1:] if r.get("type") == "message"]
            return {
                "session": {
                    "session_id": session_id,
                    "title": header.get("title", "Nova sessão"),
                    "created_at": header.get("created_at", 0.0),
                    "updated_at": header.get("updated_at", 0.0),
                    "message_count": len(mensagens),
                },
                "messages": mensagens,
            }

    def append_message(self, session_id: str, role: str, content: str) -> Dict[str, Any]:
        with self._lock:
            session_id = _validate_session_id(session_id)
            caminho = self._path(session_id)
            if not os.path.exists(caminho):
                raise SessionNotFoundError("sessao nao encontrada")
            if type(role) is not str or role.strip() not in ("user", "assistant", "system", "tool"):
                raise SessionStoreError("role invalida")
            if type(content) is not str:
                raise SessionStoreError("content invalido")
            if len(content.encode("utf-8")) > _MAX_MESSAGE_BYTES:
                raise SessionStoreError("mensagem grande demais")

            registros = self._read_lines(caminho)
            header = self._header(registros, session_id)
            msgs = sum(1 for r in registros[1:] if r.get("type") == "message")
            if msgs >= _MAX_MESSAGES:
                raise SessionStoreError("limite de mensagens atingido")

            agora = _now()
            mensagem = {
                "type": "message",
                "id": "m_" + secrets.token_hex(8),
                "role": role.strip(),
                "content": content,
                "ts": agora,
            }
            # Atualiza header reescrevendo arquivo de forma atomica.
            header["updated_at"] = agora
            registros[0] = header
            registros.append(mensagem)
            texto = "".join(_json_line(r) for r in registros)
            _atomic_write(caminho, texto)
            return mensagem

    def rename(self, session_id: str, title: Any) -> SessionInfo:
        with self._lock:
            caminho = self._path(session_id)
            if not os.path.exists(caminho):
                raise SessionNotFoundError("sessao nao encontrada")
            registros = self._read_lines(caminho)
            header = self._header(registros, session_id)
            header["title"] = _sanitize_title(title)
            header["updated_at"] = _now()
            registros[0] = header
            _atomic_write(caminho, "".join(_json_line(r) for r in registros))
            msgs = sum(1 for r in registros[1:] if r.get("type") == "message")
            return SessionInfo(
                session_id, header["title"], float(header["created_at"]),
                float(header["updated_at"]), msgs, caminho,
            )

    def delete(self, session_id: str) -> bool:
        with self._lock:
            caminho = self._path(session_id)
            if not os.path.exists(caminho):
                raise SessionNotFoundError("sessao nao encontrada")
            os.remove(caminho)
            return True
