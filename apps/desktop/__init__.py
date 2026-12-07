"""Composition root do aplicativo desktop mauxSI (equipe PC).

Este pacote monta o unico caminho de execucao permitido:

    ToolRegistry -> AgentCore -> PolicyEngine -> Windows Runtime

com auditoria persistente obrigatoria. Ele nao cria interface grafica, nao
executa comandos arbitrarios e nao substitui o Policy Engine.
"""
from .composition import (
    DEFAULT_AUTONOMY,
    DesktopApplication,
    DesktopConfig,
    build_desktop_application,
    default_audit_path,
)

__all__ = [
    "DEFAULT_AUTONOMY",
    "DesktopApplication",
    "DesktopConfig",
    "build_desktop_application",
    "default_audit_path",
    "BridgeConfig",
    "BridgeServer",
    "start_bridge",
]

_LAZY_BRIDGE = frozenset({"BridgeConfig", "BridgeServer", "start_bridge"})


def __getattr__(name: str):
    """Importa a ponte sob demanda (evita aviso do runpy em ``-m``)."""
    if name in _LAZY_BRIDGE:
        from . import bridge as _bridge

        return getattr(_bridge, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
