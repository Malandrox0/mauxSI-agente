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
]
