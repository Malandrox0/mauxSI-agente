"""Motor de descoberta do Windows Runtime da equipe PC."""
from __future__ import annotations

from dataclasses import replace
from typing import List, Optional

from .capability_model import (
    Capability,
    CapabilityReport,
    CapabilityStatus,
    DetectionError,
    SystemInfo,
)
from .probe_context import ProbeContext, default_context
from .probes import CapabilityDefinition, PROBES


SCHEMA_VERSION = "pc-windows-discovery/0.1"


class WindowsRuntimeDiscovery:
    """Descobre capacidades locais e devolve um relatorio estruturado.

    A classe nao depende de interface grafica e nao consulta o Policy Engine:
    descobrir um recurso nunca concede autorizacao para utilizá-lo.
    """

    def __init__(
        self,
        workspace: Optional[str] = None,
        probe_versions: bool = False,
        timeout_seconds: float = 5.0,
        context: Optional[ProbeContext] = None,
    ):
        self._context = context or default_context(
            workspace=workspace,
            probe_versions=probe_versions,
            timeout_seconds=timeout_seconds,
        )

    @property
    def context(self) -> ProbeContext:
        return self._context

    def discover(self) -> CapabilityReport:
        return self._discover(allow_version_probes=True)

    def discover_passive(self) -> CapabilityReport:
        """Descoberta sem escrita e sem subprocessos.

        As sondagens de versao sao desabilitadas mesmo que o contexto tenha
        ``probe_versions=True``; o probe de escrita passivo nao cria arquivos.
        """
        return self._discover(allow_version_probes=False)

    def _discover(self, allow_version_probes: bool) -> CapabilityReport:
        ctx = self._context
        if not allow_version_probes and ctx.probe_versions:
            ctx = replace(ctx, probe_versions=False)
        erros: List[DetectionError] = []
        capacidades: List[Capability] = []

        for definition in PROBES:
            capacidades.append(self._safe_probe(definition, ctx, erros))

        sistema = SystemInfo(
            os_name=ctx.system_name,
            release=ctx.release,
            version=ctx.version,
            architecture=ctx.machine,
            platform=ctx.platform_name,
            python_version=ctx.python_version,
            python_executable=ctx.python_executable,
            python_implementation=ctx.python_implementation,
            environment={
                "cwd": ctx.cwd,
                "python_implementation": ctx.python_implementation,
                "version_probes_enabled": ctx.probe_versions,
                "workspace_original": ctx.workspace_original,
                "workspace_expanded": ctx.workspace_expanded,
                "workspace_candidate": ctx.workspace_candidate,
            },
            workspace=ctx.workspace,
            detected_at=ctx.detected_at,
        )
        return CapabilityReport(
            schema_version=SCHEMA_VERSION,
            detected_at=ctx.detected_at,
            system=sistema,
            capabilities=capacidades,
            errors=erros,
        )

    def _safe_probe(
        self,
        definition: CapabilityDefinition,
        ctx: ProbeContext,
        erros: List[DetectionError],
    ) -> Capability:
        try:
            return definition.detect(ctx, erros)
        except PermissionError as exc:
            return self._fallback(
                definition,
                ctx,
                erros,
                CapabilityStatus.REQUIRES_PERMISSION,
                exc,
                f"Permissao negada ao detectar {definition.name}: {exc}",
            )
        except FileNotFoundError as exc:
            return self._fallback(
                definition,
                ctx,
                erros,
                CapabilityStatus.UNAVAILABLE,
                exc,
                f"Recurso ausente ao detectar {definition.name}: {exc}",
            )
        except Exception as exc:
            return self._fallback(
                definition,
                ctx,
                erros,
                CapabilityStatus.UNKNOWN,
                exc,
                f"Falha inesperada ao detectar {definition.name}: {exc}",
            )

    def _fallback(
        self,
        definition: CapabilityDefinition,
        ctx: ProbeContext,
        erros: List[DetectionError],
        status: CapabilityStatus,
        exc: Exception,
        mensagem: str,
    ) -> Capability:
        erros.append(DetectionError(definition.id, type(exc).__name__, mensagem))
        return Capability(
            id=definition.id,
            name=definition.name,
            status=status,
            description=definition.description,
            reason=mensagem,
            evidence={},
            detected_at=ctx.detected_at,
            metadata={"detection_error": type(exc).__name__},
        )


# Nome curto para consumo por outros componentes Python.
WindowsRuntime = WindowsRuntimeDiscovery


def discover_capabilities(
    workspace: Optional[str] = None,
    probe_versions: bool = False,
    timeout_seconds: float = 5.0,
    context: Optional[ProbeContext] = None,
) -> CapabilityReport:
    """Interface funcional: inicializa o runtime e devolve o relatorio."""
    return WindowsRuntimeDiscovery(
        workspace=workspace,
        probe_versions=probe_versions,
        timeout_seconds=timeout_seconds,
        context=context,
    ).discover()
