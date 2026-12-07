"""Policy Engine: independente do modelo, valida a operacao real."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Dict, Optional

from contracts import Autonomy, Decision, PolicyDecision, Risk, ToolCall, ToolSpec

from .arguments import inspect_arguments, sanitize_arguments
from .audit import (
    AuditIntegrityError,
    AuditSink,
    AuditUnavailableError,
    AuditVerification,
    PersistentAuditSink,
    redact_event_payload,
)
from .file_access import (
    FileIdentity,
    FileIdentityError,
    NativeFileAccessUnavailable,
    create_verified_temp_file,
    open_verified_read,
    read_file_verified,
    same_file_identity,
)
from .paths import (
    BLOCKED_PREFIXES,
    PROTECTED_ROOTS_POSIX,
    PROTECTED_ROOTS_WINDOWS,
    SAFE,
    UNDETERMINED,
    UNSAFE,
    PathValidation,
    PolicyConfigurationError,
    WorkspacePolicy,
    protected_reason,
    validate_path,
)
from .platforms import current_platform, platform_reason

# Nivel -> {risco: decisao}
_MATRIX = {
    Autonomy.OBSERVADOR: {
        Risk.READ: Decision.ALLOW,
        Risk.WRITE: Decision.DENY,
        Risk.EXECUTE: Decision.DENY,
        Risk.DESTRUCTIVE: Decision.DENY,
    },
    Autonomy.ASSISTIDO: {
        Risk.READ: Decision.ALLOW,
        Risk.WRITE: Decision.ASK,
        Risk.EXECUTE: Decision.ASK,
        Risk.DESTRUCTIVE: Decision.ASK,
    },
    Autonomy.OPERACIONAL: {
        Risk.READ: Decision.ALLOW,
        Risk.WRITE: Decision.ALLOW,
        Risk.EXECUTE: Decision.ASK,
        Risk.DESTRUCTIVE: Decision.ASK,
    },
    Autonomy.AVANCADO: {
        Risk.READ: Decision.ALLOW,
        Risk.WRITE: Decision.ALLOW,
        Risk.EXECUTE: Decision.ALLOW,
        Risk.DESTRUCTIVE: Decision.ASK,
    },
    Autonomy.TOTAL: {
        Risk.READ: Decision.ALLOW,
        Risk.WRITE: Decision.ALLOW,
        Risk.EXECUTE: Decision.ALLOW,
        Risk.DESTRUCTIVE: Decision.ALLOW,
    },
}


def _coerce_decision(valor: Any) -> Optional[Decision]:
    """Converte apenas valores inequivocos para ``Decision``."""
    if isinstance(valor, Decision):
        return valor
    if type(valor) is str:
        try:
            return Decision(valor.strip().lower())
        except ValueError:
            return None
    return None


def _normalizar_custom(custom: Any) -> Dict[str, Decision]:
    if custom is None:
        return {}
    if not isinstance(custom, Mapping):
        raise PolicyConfigurationError("custom deve ser um mapeamento")
    normalizado: Dict[str, Decision] = {}
    for categoria, decisao in custom.items():
        if type(categoria) is not str or not categoria.strip():
            raise PolicyConfigurationError(
                f"categoria customizada inválida: {categoria!r}"
            )
        convertida = _coerce_decision(decisao)
        if convertida is None:
            raise PolicyConfigurationError(
                f"decisão customizada inválida para {categoria!r}: {decisao!r}"
            )
        normalizado[categoria] = convertida
    return normalizado


class PolicyEngine:
    def __init__(self, level: Autonomy = Autonomy.ASSISTIDO, custom: Any = None):
        if not isinstance(level, Autonomy):
            raise PolicyConfigurationError(f"autonomia inválida: {level!r}")
        self.level = level
        self.custom = _normalizar_custom(custom)

    def evaluate(self, spec: ToolSpec, call: ToolCall) -> PolicyDecision:
        if not isinstance(spec, ToolSpec):
            return PolicyDecision(Decision.DENY, "spec de ferramenta inválida")
        if not isinstance(call, ToolCall):
            return PolicyDecision(Decision.DENY, "chamada de ferramenta inválida")

        motivo = inspect_arguments(getattr(call, "args", None))
        if motivo:
            return PolicyDecision(Decision.DENY, motivo)

        if not isinstance(spec.risk, Risk):
            return PolicyDecision(
                Decision.DENY,
                f"risco inválido: {type(spec.risk).__name__}",
            )

        if self.level == Autonomy.PERSONALIZADO:
            decisao = _coerce_decision(
                self.custom.get(spec.category, Decision.DENY)
            )
            if decisao is None:
                return PolicyDecision(
                    Decision.DENY, "decisão personalizada inválida"
                )
            return PolicyDecision(decisao, f"personalizado/{spec.category}")

        try:
            decisao = _MATRIX[self.level][spec.risk]
        except (KeyError, TypeError):
            return PolicyDecision(
                Decision.DENY, "configuração de autonomia/risco inválida"
            )
        return PolicyDecision(decisao, f"{self.level.name}/{spec.risk.name}")


__all__ = [
    "AuditIntegrityError",
    "AuditSink",
    "AuditUnavailableError",
    "AuditVerification",
    "BLOCKED_PREFIXES",
    "FileIdentity",
    "FileIdentityError",
    "NativeFileAccessUnavailable",
    "PROTECTED_ROOTS_POSIX",
    "PROTECTED_ROOTS_WINDOWS",
    "PersistentAuditSink",
    "SAFE",
    "UNSAFE",
    "UNDETERMINED",
    "PathValidation",
    "PolicyConfigurationError",
    "PolicyEngine",
    "WorkspacePolicy",
    "create_verified_temp_file",
    "current_platform",
    "inspect_arguments",
    "open_verified_read",
    "platform_reason",
    "protected_reason",
    "read_file_verified",
    "redact_event_payload",
    "same_file_identity",
    "sanitize_arguments",
    "validate_path",
]
