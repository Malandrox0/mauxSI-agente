"""Adaptador local entre o Windows Runtime e o Tool Registry compartilhado.

A ferramenta criada aqui apenas consulta um ``CapabilityReport``. Ela nao
executa comandos, nao altera arquivos e nao concede permissoes.
"""
from __future__ import annotations

import os
import sys
from typing import Any, Callable, Dict, Optional, Tuple


def _bootstrap_packages_path() -> None:
    """Permite importar os pacotes compartilhados sem alterar o repositorio."""
    raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    pacotes = os.path.join(raiz, "packages")
    if pacotes not in sys.path:
        sys.path.insert(0, pacotes)


_bootstrap_packages_path()

from contracts import Risk, ToolSpec  # noqa: E402
from tools import ToolManifest, ToolRegistry  # noqa: E402

from .capability_model import CapabilityReport  # noqa: E402
from .discovery import WindowsRuntimeDiscovery  # noqa: E402


CAPABILITY_TOOL_NAME = "describe_capabilities"
CAPABILITY_TOOL_CATEGORY = "diagnostico"
PERMISSION_NOTICE = (
    "Capacidade detectada nao concede autorizacao. O Policy Engine decide "
    "cada chamada de ferramenta."
)

CAPABILITY_TOOL_SPEC = ToolSpec(
    name=CAPABILITY_TOOL_NAME,
    category=CAPABILITY_TOOL_CATEGORY,
    description=(
        "Descreve as capacidades detectadas pelo Windows Runtime. "
        "Somente leitura; nao executa comandos nem altera o sistema."
    ),
    risk=Risk.READ,
    platforms=("windows",),
)

CAPABILITY_TOOL_MANIFEST = ToolManifest(
    name=CAPABILITY_TOOL_SPEC.name,
    risk=CAPABILITY_TOOL_SPEC.risk,
    platforms=CAPABILITY_TOOL_SPEC.platforms,
    reviewed=True,
    source="runtimes.desktop.integration",
)


class CapabilityReportProvider:
    """Entrega um relatorio pre-existente ou executa a descoberta uma vez."""

    def __init__(
        self,
        report: Optional[CapabilityReport] = None,
        runtime: Optional[Any] = None,
        **runtime_kwargs: Any,
    ):
        self._report = report
        # O padrao do runtime mantem probe_versions=False.
        self._runtime = runtime or WindowsRuntimeDiscovery(**runtime_kwargs)

    def get_report(self) -> CapabilityReport:
        if self._report is None:
            self._report = self._runtime.discover()
        return self._report


def create_describe_capabilities_tool(
    report: Optional[CapabilityReport] = None,
    runtime: Optional[Any] = None,
    **runtime_kwargs: Any,
) -> Tuple[ToolSpec, Callable[..., Dict[str, Any]]]:
    """Cria ``(ToolSpec, funcao)`` prontos para o Tool Registry."""
    provider = CapabilityReportProvider(
        report=report, runtime=runtime, **runtime_kwargs
    )

    def describe_capabilities(capability_id: str = "") -> Dict[str, Any]:
        if capability_id is None:
            capability_id = ""
        if not isinstance(capability_id, str):
            raise TypeError("capability_id deve ser uma string")
        filtro = capability_id.strip()
        relatorio = provider.get_report()
        if filtro:
            capacidade = relatorio.get(filtro)
            if capacidade is None:
                raise ValueError(f"capacidade desconhecida: {filtro}")
            return {
                "permission_notice": PERMISSION_NOTICE,
                "capability": capacidade.to_dict(),
            }
        return {
            "permission_notice": PERMISSION_NOTICE,
            "report": relatorio.to_dict(),
        }

    return CAPABILITY_TOOL_SPEC, describe_capabilities


def register_describe_capabilities(
    registry: ToolRegistry,
    report: Optional[CapabilityReport] = None,
    runtime: Optional[Any] = None,
    **runtime_kwargs: Any,
) -> ToolSpec:
    """Registra a ferramenta no registry, sem executar nada por conta propria."""
    spec, funcao = create_describe_capabilities_tool(
        report=report, runtime=runtime, **runtime_kwargs
    )
    registry.register(spec, funcao, manifest=CAPABILITY_TOOL_MANIFEST)
    return spec
