"""Operacoes ativas de diagnostico, separadas da descoberta READ.

A descoberta passiva nunca cria, escreve ou remove arquivos. Quando for
necessario comprovar escrita, o chamador deve registrar explicitamente esta
ferramenta de risco ``WRITE``; o Policy Engine e a aprovacao passam a valer.
Nenhuma ferramenta operacional de escrita e criada aqui.
"""
from __future__ import annotations

import os
import sys
from typing import Any, Dict


def _bootstrap_packages_path() -> None:
    raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    pacotes = os.path.join(raiz, "packages")
    if pacotes not in sys.path:
        sys.path.insert(0, pacotes)


_bootstrap_packages_path()

from contracts import Risk, ToolSpec  # noqa: E402
from security import WorkspacePolicy, create_verified_temp_file  # noqa: E402
from tools import ToolManifest, ToolRegistry  # noqa: E402

WORKSPACE_WRITE_PROBE_NAME = "workspace_write_probe"
WORKSPACE_WRITE_PROBE_CATEGORY = "diagnostico"

WORKSPACE_WRITE_PROBE_SPEC = ToolSpec(
    name=WORKSPACE_WRITE_PROBE_NAME,
    category=WORKSPACE_WRITE_PROBE_CATEGORY,
    description=(
        "Teste diagnostico de escrita no workspace autorizado. Cria um arquivo "
        "temporario proprio, verifica e remove. Deve ser registrado como WRITE "
        "e exige aprovacao quando a autonomia exigir."
    ),
    risk=Risk.WRITE,
    platforms=("windows",),
)

WORKSPACE_WRITE_PROBE_MANIFEST = ToolManifest(
    name=WORKSPACE_WRITE_PROBE_SPEC.name,
    risk=WORKSPACE_WRITE_PROBE_SPEC.risk,
    platforms=WORKSPACE_WRITE_PROBE_SPEC.platforms,
    reviewed=True,
    source="runtimes.desktop.active_probes",
)


def run_workspace_write_probe(workspace: str) -> Dict[str, Any]:
    """Executa o teste de escrita por demanda e devolve um resultado estruturado."""
    policy = WorkspacePolicy([workspace])
    identidade = create_verified_temp_file(
        policy,
        workspace,
        "mauxsi-write-probe",
    )
    return {
        "permission_notice": (
            "Teste de escrita diagnostico. Nao concede autorizacao permanente "
            "e nao cria ferramenta operacional."
        ),
        "ok": True,
        "write_test": "verified_temporary_file",
        "identity_verified": True,
        "volume_serial": identidade.volume_serial,
        "file_id": list(identidade.file_id),
        "links": identidade.links,
        "workspace": workspace,
    }


def register_workspace_write_probe(
    registry: ToolRegistry,
    workspace: str,
) -> ToolSpec:
    """Registra explicitamente o probe de escrita como ferramenta WRITE."""

    def workspace_write_probe() -> Dict[str, Any]:
        return run_workspace_write_probe(workspace)

    registry.register(
        WORKSPACE_WRITE_PROBE_SPEC,
        workspace_write_probe,
        manifest=WORKSPACE_WRITE_PROBE_MANIFEST,
    )
    return WORKSPACE_WRITE_PROBE_SPEC
