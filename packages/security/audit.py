"""Auditoria estruturada, persistente e verificavel.

O sink persistente grava JSON Lines com encadeamento de hashes. A lista em
memoria do ``AgentCore`` e apenas diagnostico; a auditoria oficial e o sink
passado na composicao. Falhas de escrita sao propagadas para que a fronteira
possa negar a chamada antes da execucao.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Protocol, Tuple


class AuditUnavailableError(RuntimeError):
    """Sink de auditoria indisponivel; a operacao deve falhar fechada."""


class AuditIntegrityError(RuntimeError):
    """Registro de auditoria corrompido ou adulterado."""


@dataclass(frozen=True)
class AuditVerification:
    """Resultado da verificacao da cadeia de registros."""

    ok: bool
    records: int
    anchored: bool
    error: str = ""


class AuditSink(Protocol):
    """Interface minima de um sink de auditoria."""

    def append(self, event: Any) -> None: ...

    def verify(self) -> AuditVerification: ...

    def close(self) -> None: ...


_SENSITIVE_KEYS = frozenset(
    {
        "args",
        "authorization",
        "content",
        "cookie",
        "credential",
        "data",
        "file_content",
        "output",
        "password",
        "passwd",
        "secret",
        "stderr",
        "stdout",
        "token",
        "api_key",
        "apikey",
    }
)
_SECRET_PATTERN = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization)"
    r"\b\s*[:=]\s*([^\s,;]+)"
)
_BEARER_PATTERN = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+")
_MAX_STRING = 512
_ZERO_HASH = "0" * 64


def _redact_value(valor: Any, chave: Optional[str] = None) -> Any:
    if chave is not None and str(chave).strip().lower() in _SENSITIVE_KEYS:
        return "[REDACTED]"
    if isinstance(valor, Mapping):
        return {
            str(chave_item): _redact_value(item, str(chave_item))
            for chave_item, item in valor.items()
        }
    if isinstance(valor, (set, frozenset)):
        return [_redact_value(item) for item in sorted(valor, key=repr)]
    if isinstance(valor, (list, tuple)):
        return [_redact_value(item) for item in valor]
    if isinstance(valor, str):
        texto = _SECRET_PATTERN.sub(
            lambda encontrado: f"{encontrado.group(1)}=[REDACTED]", valor
        )
        texto = _BEARER_PATTERN.sub("Bearer [REDACTED]", texto)
        if len(texto) > _MAX_STRING:
            texto = texto[:_MAX_STRING] + "...[TRUNCATED]"
        return texto
    if valor is None or type(valor) in (bool, int, float):
        return valor
    return f"[UNSUPPORTED:{type(valor).__name__}]"


def redact_event_payload(payload: Any) -> Any:
    """Aplica redaction recursiva ao payload de um evento."""
    return _redact_value(payload)


def _canonical_json(valor: Any) -> str:
    return json.dumps(
        valor,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def _record_hash(record: Mapping[str, Any]) -> str:
    sem_hash = {chave: valor for chave, valor in record.items() if chave != "hash"}
    return hashlib.sha256(_canonical_json(sem_hash).encode("utf-8")).hexdigest()


class PersistentAuditSink:
    """Sink local append-only com hash chain, rotacao e retencao.

    O arquivo e JSON Lines. Cada registro contem ``seq``, ``ts``, ``event_id``,
    ``type``, ``payload``, ``prev_hash`` e ``hash``. A verificacao recalcula a
    cadeia dos arquivos ainda disponiveis; registros removidos por retencao
    fazem ``anchored=False``, mas os elos restantes continuam verificaveis.
    """

    def __init__(
        self,
        path: str,
        *,
        max_bytes: int = 1_000_000,
        max_files: int = 5,
        retention_days: int = 30,
        max_records: Optional[int] = None,
        fsync: bool = True,
    ):
        if type(max_bytes) is not int or max_bytes <= 0:
            raise ValueError("max_bytes deve ser inteiro positivo")
        if type(max_files) is not int or max_files < 1:
            raise ValueError("max_files deve ser inteiro >= 1")
        if type(retention_days) is not int or retention_days < 0:
            raise ValueError("retention_days deve ser inteiro >= 0")
        if max_records is not None and (
            type(max_records) is not int or max_records <= 0
        ):
            raise ValueError("max_records deve ser inteiro positivo ou None")

        self.path = os.path.abspath(path)
        self.max_bytes = max_bytes
        self.max_files = max_files
        self.retention_days = retention_days
        self.max_records = max_records
        self.fsync = bool(fsync)

        parent = os.path.dirname(self.path) or "."
        try:
            os.makedirs(parent, exist_ok=True)
        except OSError as exc:
            raise AuditUnavailableError(
                f"nao foi possivel criar diretorio de auditoria: {exc}"
            ) from exc

        self._lock = threading.RLock()
        self._seq = 0
        self._prev_hash = _ZERO_HASH
        self._records = 0
        self._size = 0
        self._closed = False
        self._failed = False
        self._load_tail()
        self._apply_retention()

    # ------------------------------------------------------------------
    # Interface de escrita
    # ------------------------------------------------------------------
    def append(self, event: Any) -> None:
        with self._lock:
            if self._closed:
                raise AuditUnavailableError("sink de auditoria fechado")
            if self._failed:
                raise AuditUnavailableError(
                    "sink de auditoria indisponivel apos falha anterior"
                )
            record = self._build_record(event)
            linha = _canonical_json(record) + "\n"
            try:
                self._write_line(linha)
            except OSError as exc:
                self._failed = True
                raise AuditUnavailableError(
                    f"falha ao gravar auditoria: {type(exc).__name__}: {exc}"
                ) from exc
            except Exception as exc:
                self._failed = True
                raise AuditUnavailableError(
                    f"falha ao gravar auditoria: {type(exc).__name__}: {exc}"
                ) from exc

            self._seq = record["seq"]
            self._prev_hash = record["hash"]
            self._records += 1
            self._size += len(linha.encode("utf-8"))
            self._rotate_if_needed()

    def _build_record(self, event: Any) -> Dict[str, Any]:
        if hasattr(event, "to_dict") and callable(event.to_dict):
            base = event.to_dict()
        elif isinstance(event, Mapping):
            base = dict(event)
        else:
            raise TypeError("evento de auditoria invalido")
        payload = redact_event_payload(base.get("payload", {}))
        record: Dict[str, Any] = {
            "seq": self._seq + 1,
            "ts": base.get("ts", time.time()),
            "event_id": base.get("id", ""),
            "type": str(base.get("type", "")),
            "payload": payload,
            "prev_hash": self._prev_hash,
        }
        record["hash"] = _record_hash(record)
        return record

    def _write_line(self, linha: str) -> None:
        with open(self.path, "a", encoding="utf-8", newline="\n") as arquivo:
            arquivo.write(linha)
            arquivo.flush()
            if self.fsync:
                os.fsync(arquivo.fileno())

    def _records_path(self) -> str:
        return self.path

    def _rotated_path(self, indice: int) -> str:
        return f"{self.path}.{indice}"

    def _rotate_if_needed(self) -> None:
        excedeu_bytes = self._size >= self.max_bytes
        excedeu_registros = (
            self.max_records is not None and self._records >= self.max_records
        )
        if not (excedeu_bytes or excedeu_registros):
            return
        try:
            for indice in range(self.max_files, 0, -1):
                origem = self._rotated_path(indice)
                if not os.path.exists(origem):
                    continue
                if indice == self.max_files:
                    os.unlink(origem)
                else:
                    os.replace(origem, self._rotated_path(indice + 1))
            if os.path.exists(self.path):
                os.replace(self.path, self._rotated_path(1))
        except OSError as exc:
            self._failed = True
            raise AuditUnavailableError(
                f"falha ao rotacionar auditoria: {type(exc).__name__}: {exc}"
            ) from exc
        self._records = 0
        self._size = 0
        self._apply_retention()

    def _apply_retention(self) -> None:
        limite = (
            datetime.now(timezone.utc).timestamp()
            - self.retention_days * 86400
        )
        for indice in range(1, self.max_files + 1):
            caminho = self._rotated_path(indice)
            if not os.path.exists(caminho):
                continue
            try:
                if os.path.getmtime(caminho) < limite:
                    os.unlink(caminho)
            except OSError:
                continue

    # ------------------------------------------------------------------
    # Leitura, verificacao e ciclo de vida
    # ------------------------------------------------------------------
    def _arquivos_para_verificacao(self) -> List[str]:
        caminhos = [
            self._rotated_path(indice)
            for indice in range(self.max_files, 0, -1)
            if os.path.exists(self._rotated_path(indice))
        ]
        if os.path.exists(self.path):
            caminhos.append(self.path)
        return caminhos

    def _load_tail(self) -> None:
        ultimo: Optional[Dict[str, Any]] = None
        for caminho in self._arquivos_para_verificacao():
            try:
                with open(
                    caminho, "r", encoding="utf-8", errors="strict"
                ) as arquivo:
                    linhas = [linha for linha in arquivo if linha.strip()]
            except OSError as exc:
                raise AuditUnavailableError(
                    f"nao foi possivel ler auditoria existente: {exc}"
                ) from exc
            except UnicodeError as exc:
                raise AuditIntegrityError(
                    f"auditoria existente nao e UTF-8 valida: {exc}"
                ) from exc
            if not linhas:
                continue
            try:
                ultimo = json.loads(linhas[-1])
            except json.JSONDecodeError as exc:
                raise AuditIntegrityError(
                    f"ultimo registro de auditoria invalido: {exc}"
                ) from exc
            if not isinstance(ultimo, Mapping):
                raise AuditIntegrityError("ultimo registro nao e objeto")
            if _record_hash(ultimo) != ultimo.get("hash"):
                raise AuditIntegrityError("hash do ultimo registro nao confere")

        if ultimo is not None:
            try:
                self._seq = int(ultimo["seq"])
                self._prev_hash = str(ultimo["hash"])
            except (KeyError, TypeError, ValueError) as exc:
                raise AuditIntegrityError(
                    f"ultimo registro de auditoria invalido: {exc}"
                ) from exc

        self._records = 0
        self._size = 0
        if os.path.exists(self.path):
            try:
                with open(
                    self.path, "r", encoding="utf-8", errors="strict"
                ) as arquivo:
                    atuais = [linha for linha in arquivo if linha.strip()]
            except (OSError, UnicodeError) as exc:
                raise AuditUnavailableError(
                    f"nao foi possivel medir a auditoria atual: {exc}"
                ) from exc
            self._records = len(atuais)
            self._size = sum(len(linha.encode("utf-8")) for linha in atuais)

    def verify(self) -> AuditVerification:
        with self._lock:
            registros = 0
            anterior: Optional[Dict[str, Any]] = None
            anchored = True
            for caminho in self._arquivos_para_verificacao():
                try:
                    with open(
                        caminho, "r", encoding="utf-8", errors="strict"
                    ) as arquivo:
                        linhas = list(arquivo)
                except OSError as exc:
                    return AuditVerification(
                        False, registros, anchored, f"leitura falhou: {exc}"
                    )
                except UnicodeError as exc:
                    return AuditVerification(
                        False, registros, anchored, f"UTF-8 invalido: {exc}"
                    )
                for numero, linha in enumerate(linhas, start=1):
                    if not linha.strip():
                        continue
                    try:
                        registro = json.loads(linha)
                    except json.JSONDecodeError as exc:
                        return AuditVerification(
                            False,
                            registros,
                            anchored,
                            f"{caminho}:{numero}: JSON invalido: {exc}",
                        )
                    if not isinstance(registro, Mapping):
                        return AuditVerification(
                            False,
                            registros,
                            anchored,
                            f"{caminho}:{numero}: registro nao e objeto",
                        )
                    if _record_hash(registro) != registro.get("hash"):
                        return AuditVerification(
                            False,
                            registros,
                            anchored,
                            f"{caminho}:{numero}: hash nao confere",
                        )
                    seq = registro.get("seq")
                    if type(seq) is not int or seq <= 0:
                        return AuditVerification(
                            False,
                            registros,
                            anchored,
                            f"{caminho}:{numero}: seq invalido",
                        )
                    if anterior is None:
                        if seq == 1:
                            if registro.get("prev_hash") != _ZERO_HASH:
                                return AuditVerification(
                                    False,
                                    registros,
                                    anchored,
                                    f"{caminho}:{numero}: ancora inicial invalida",
                                )
                        else:
                            anchored = False
                    else:
                        if seq != anterior["seq"] + 1:
                            return AuditVerification(
                                False,
                                registros,
                                anchored,
                                f"{caminho}:{numero}: sequencia quebrada",
                            )
                        if registro.get("prev_hash") != anterior.get("hash"):
                            return AuditVerification(
                                False,
                                registros,
                                anchored,
                                f"{caminho}:{numero}: hash chain quebrada",
                            )
                    anterior = registro
                    registros += 1
            return AuditVerification(True, registros, anchored, "")

    def close(self) -> None:
        with self._lock:
            self._closed = True

    def __enter__(self) -> "PersistentAuditSink":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
