"""Modelo local da equipe PC para descoberta de capacidades.

Este modulo nao altera os contratos compartilhados em ``packages/contracts``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional


class CapabilityStatus(str, Enum):
    """Estados possiveis de uma capacidade detectada."""

    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    REQUIRES_PERMISSION = "requires_permission"
    UNKNOWN = "unknown"


def _jsonable(value: Any) -> Any:
    """Converte valores simples para uma forma serializavel em JSON."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(chave): _jsonable(item) for chave, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(item) for item in value]
    return value


def _short(value: Any, limit: int = 160) -> str:
    texto = str(value)
    return texto if len(texto) <= limit else texto[: limit - 3] + "..."


@dataclass
class Capability:
    """Descricao de um recurso do ambiente e do estado em que foi encontrado."""

    id: str
    name: str
    status: CapabilityStatus
    description: str = ""
    reason: str = ""
    evidence: Dict[str, Any] = field(default_factory=dict)
    detected_at: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.status, CapabilityStatus):
            self.status = CapabilityStatus(str(self.status))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status.value,
            "description": self.description,
            "reason": self.reason,
            "evidence": _jsonable(self.evidence),
            "detected_at": self.detected_at,
            "metadata": _jsonable(self.metadata),
        }


@dataclass
class DetectionError:
    """Falha localizada durante uma sondagem, preservada como evidencia."""

    capability_id: str
    error_type: str
    message: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "capability_id": self.capability_id,
            "error_type": self.error_type,
            "message": self.message,
        }


@dataclass
class SystemInfo:
    """Identificacao do ambiente onde a descoberta foi executada."""

    os_name: str
    release: str
    version: str
    architecture: str
    platform: str
    python_version: str
    python_executable: str
    python_implementation: str
    environment: Dict[str, Any] = field(default_factory=dict)
    workspace: Optional[str] = None
    detected_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "os_name": self.os_name,
            "release": self.release,
            "version": self.version,
            "architecture": self.architecture,
            "platform": self.platform,
            "python_version": self.python_version,
            "python_executable": self.python_executable,
            "python_implementation": self.python_implementation,
            "environment": _jsonable(self.environment),
            "workspace": self.workspace,
            "detected_at": self.detected_at,
        }


@dataclass
class CapabilityReport:
    """Resultado estruturado, serializavel e legivel da descoberta."""

    schema_version: str
    detected_at: str
    system: SystemInfo
    capabilities: List[Capability] = field(default_factory=list)
    errors: List[DetectionError] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        resumo = {
            status.value: sum(1 for c in self.capabilities if c.status == status)
            for status in CapabilityStatus
        }
        return {
            "schema_version": self.schema_version,
            "detected_at": self.detected_at,
            "system": self.system.to_dict(),
            "summary": resumo,
            "capabilities": [capability.to_dict() for capability in self.capabilities],
            "errors": [erro.to_dict() for erro in self.errors],
        }

    def to_json(self, indent: Optional[int] = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    def get(self, capability_id: str) -> Optional[Capability]:
        """Retorna uma capacidade pelo id, ou ``None`` quando inexistente."""
        for capability in self.capabilities:
            if capability.id == capability_id:
                return capability
        return None

    def is_available(self, capability_id: str) -> bool:
        """Indica se uma capacidade esta disponivel."""
        capability = self.get(capability_id)
        return bool(capability and capability.status == CapabilityStatus.AVAILABLE)

    def by_status(self, status: CapabilityStatus) -> List[Capability]:
        """Lista capacidades em um determinado estado."""
        alvo = CapabilityStatus(status)
        return [capability for capability in self.capabilities if capability.status == alvo]

    def to_text(self) -> str:
        """Representacao legivel do relatorio para pessoas."""
        rotulos = {
            CapabilityStatus.AVAILABLE: "OK",
            CapabilityStatus.UNAVAILABLE: "INDISPONIVEL",
            CapabilityStatus.REQUIRES_PERMISSION: "PERMISSAO",
            CapabilityStatus.UNKNOWN: "DESCONHECIDO",
        }
        sistema = self.system
        linhas = [
            "RELATORIO DE CAPACIDADES - WINDOWS RUNTIME",
            f"Gerado em: {self.detected_at}",
            "",
            "SISTEMA",
            f"  OS: {sistema.os_name or 'nao identificado'}",
            f"  Release: {sistema.release or 'nao identificado'}",
            f"  Versao: {sistema.version or 'nao identificada'}",
            f"  Arquitetura: {sistema.architecture or 'nao identificada'}",
            f"  Ambiente: {sistema.platform or 'nao identificado'}",
            f"  Python: {sistema.python_version or 'nao identificado'} "
            f"({sistema.python_implementation or 'implementacao nao identificada'})",
            f"  Workspace: {sistema.workspace or 'nao configurado'}",
            "",
            "RESUMO",
        ]
        resumo = self.to_dict()["summary"]
        linhas.append(
            "  "
            + " | ".join(f"{estado}: {quantidade}" for estado, quantidade in resumo.items())
        )
        linhas.extend(["", "CAPACIDADES"])
        for capability in self.capabilities:
            linhas.append(
                f"  [{rotulos[capability.status]}] {capability.id} - {capability.name}"
            )
            if capability.reason:
                linhas.append(f"      motivo: {_short(capability.reason)}")
            if capability.evidence:
                evidencia = ", ".join(
                    f"{chave}={_short(valor)}"
                    for chave, valor in capability.evidence.items()
                )
                linhas.append(f"      evidencia: {evidencia}")
        if self.errors:
            linhas.extend(["", "ERROS DE DETECCAO"])
            for erro in self.errors:
                linhas.append(
                    f"  {erro.capability_id}: {erro.error_type} - {_short(erro.message)}"
                )
        return "\n".join(linhas)
