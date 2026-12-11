"""Composition root do desktop mauxSI (A-02 / P9.1).

Objetivo: montar, em um unico lugar confiavel, o caminho obrigatorio

    ToolRegistry -> AgentCore -> PolicyEngine -> Windows Runtime

com auditoria persistente habilitada (``require_audit=True``). O aplicativo
desktop nao acessa callables do registry; ele conversa com o nucleo via
``AgentCore.run_tool``.

Decisoes de seguranca desta composicao:

- workspace dedicado obrigatorio (``WorkspacePolicy``), sem raizes amplas;
- auditoria persistente fora do workspace, para que ferramentas de escrita
  futuras nao possam adulterar a cadeia;
- por padrao somente ferramentas READ sao registradas (``describe_capabilities``,
  ``read_file``, ``list_dir`` e ``search_text``); com ``code_enabled=True``
  entram ``write_file``, ``make_dir`` e ``run_command`` (modo Codar), sempre
  atras do Policy Engine e da auditoria;
- qualquer falha de auditoria nega a execucao (fail-closed);
- a API publica do ``DesktopApplication`` nao expoe registry, core, sink nem
  callables.
"""
from __future__ import annotations

import os
import sys
import threading
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional, Tuple


def _bootstrap_project_paths() -> None:
    """Permite importar ``packages`` e ``runtimes`` ao rodar ``python -m apps``."""
    raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    pacotes = os.path.join(raiz, "packages")
    for caminho in (raiz, pacotes):
        if caminho not in sys.path:
            sys.path.insert(0, caminho)


_bootstrap_project_paths()

from contracts import Autonomy, ToolCall, ToolResult, ToolSpec  # noqa: E402
from security import (  # noqa: E402
    AuditIntegrityError,
    AuditVerification,
    PersistentAuditSink,
    PolicyConfigurationError,
    PolicyEngine,
    WorkspacePolicy,
)
from tools import (  # noqa: E402
    READ_FILE,
    READ_FILE_MANIFEST,
    ToolManifest,
    ToolRegistry,
    create_read_file,
)
from apps.desktop.code_tools import (  # noqa: E402
    MAKE_DIR,
    RUN_COMMAND,
    WRITE_FILE,
    create_make_dir,
    create_run_command,
    create_write_file,
)
from apps.desktop.read_tools import (  # noqa: E402
    LIST_DIR,
    SEARCH_TEXT,
    create_list_dir,
    create_search_text,
)
from runtimes.desktop import (  # noqa: E402
    WindowsRuntimeDiscovery,
    register_describe_capabilities,
)


DEFAULT_AUTONOMY = Autonomy.OBSERVADOR


def _is_within(path: str, root: str) -> bool:
    """Compara caminhos normalizados; drives diferentes jamais estao contidos."""
    try:
        alvo = os.path.normcase(os.path.abspath(path))
        raiz = os.path.normcase(os.path.abspath(root))
        return os.path.commonpath([alvo, raiz]) == raiz
    except (ValueError, OSError):
        return False


def default_audit_path() -> str:
    """Caminho padrao da auditoria, fora do workspace do agente."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser(
            r"~\AppData\Local"
        )
        return os.path.join(base, "mauxSI", "audit", "audit.jsonl")
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser(
        "~/.local/state"
    )
    return os.path.join(base, "mauxsi", "audit.jsonl")


def _autonomy_from_name(value: Any) -> Autonomy:
    if value is None or not str(value).strip():
        return DEFAULT_AUTONOMY
    nome = str(value).strip().upper()
    try:
        return Autonomy[nome]
    except KeyError as exc:
        raise PolicyConfigurationError(
            f"autonomia desconhecida: {value!r}"
        ) from exc


@dataclass(frozen=True)
class DesktopConfig:
    """Configuracao minima e validada do aplicativo desktop.

    ``audit_path`` precisa ficar fora de ``workspace``. Essa escolha impede que
    uma ferramenta de escrita futura altere a propria trilha de auditoria.
    """

    workspace: str
    audit_path: str
    autonomy: Autonomy = DEFAULT_AUTONOMY
    allow_broad_workspace: bool = False
    runtime_timeout_seconds: float = 5.0
    code_enabled: bool = False

    def __post_init__(self) -> None:
        if type(self.workspace) is not str or not self.workspace.strip():
            raise PolicyConfigurationError(
                "workspace do desktop e obrigatorio"
            )
        workspace = os.path.abspath(self.workspace)
        if not os.path.isdir(workspace):
            raise PolicyConfigurationError(
                f"workspace inexistente ou nao e diretorio: {workspace}"
            )

        if type(self.allow_broad_workspace) is not bool:
            raise PolicyConfigurationError(
                "allow_broad_workspace deve ser booleano"
            )
        # Valida cedo a fronteira do workspace (raiz ampla, UNC, sistema etc.).
        WorkspacePolicy(
            (workspace,), allow_broad=self.allow_broad_workspace
        )

        if type(self.audit_path) is not str or not self.audit_path.strip():
            raise PolicyConfigurationError(
                "audit_path do desktop e obrigatorio"
            )
        audit_path = os.path.abspath(self.audit_path)
        if _is_within(audit_path, workspace):
            raise PolicyConfigurationError(
                "audit_path nao pode ficar dentro do workspace"
            )

        if not isinstance(self.autonomy, Autonomy):
            raise PolicyConfigurationError(
                f"autonomia invalida: {self.autonomy!r}"
            )
        if type(self.code_enabled) is not bool:
            raise PolicyConfigurationError("code_enabled deve ser booleano")
        timeout = self.runtime_timeout_seconds
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout <= 0
        ):
            raise PolicyConfigurationError(
                "runtime_timeout_seconds deve ser numerico positivo"
            )

        object.__setattr__(self, "workspace", workspace)
        object.__setattr__(self, "audit_path", audit_path)

    @classmethod
    def from_environment(
        cls,
        *,
        audit_path: Optional[str] = None,
        autonomy: Optional[Autonomy] = None,
        code_enabled: bool = False,
    ) -> "DesktopConfig":
        """Le ``MAUXSI_WORKSPACE``, ``MAUXSI_AUDIT_PATH`` e ``MAUXSI_AUTONOMY``."""
        workspace = os.environ.get("MAUXSI_WORKSPACE", "").strip()
        if not workspace:
            raise PolicyConfigurationError(
                "MAUXSI_WORKSPACE nao definido; informe --workspace"
            )
        audit = (
            audit_path
            or os.environ.get("MAUXSI_AUDIT_PATH")
            or default_audit_path()
        ).strip()
        nivel = (
            autonomy
            if autonomy is not None
            else _autonomy_from_name(os.environ.get("MAUXSI_AUTONOMY"))
        )
        return cls(
            workspace=workspace,
            audit_path=audit,
            autonomy=nivel,
            code_enabled=code_enabled,
        )


class DesktopApplication:
    """Fachada segura do nucleo para a interface desktop.

    A interface chama ``run_tool``; o ``AgentCore`` aplica politica, revalida o
    registry e grava auditoria. Nenhum callable e exposto.
    """

    def __init__(
        self,
        *,
        config: DesktopConfig,
        core: Any,
        registry: ToolRegistry,
        sink: Any,
        workspace_policy: WorkspacePolicy,
    ) -> None:
        self._config = config
        self._core = core
        self._registry = registry
        self._sink = sink
        self._workspace_policy = workspace_policy
        self._lock = threading.RLock()
        self._closed = False

    @property
    def autonomy(self) -> Autonomy:
        return self._config.autonomy

    @property
    def workspace(self) -> str:
        return self._config.workspace

    @property
    def audit_path(self) -> str:
        return self._config.audit_path

    @property
    def code_enabled(self) -> bool:
        return self._config.code_enabled

    @property
    def is_closed(self) -> bool:
        with self._lock:
            return self._closed

    def list_tools(self) -> Tuple[ToolSpec, ...]:
        """Metadados publicos; nunca devolve callables."""
        return tuple(self._registry.list())

    def run_tool(
        self,
        name: str,
        args: Optional[Mapping[str, Any]] = None,
        *,
        task_id: str = "",
    ) -> ToolResult:
        with self._lock:
            if self._closed:
                return ToolResult("", False, error="aplicacao encerrada")
        if type(name) is not str or not name.strip():
            return ToolResult("", False, error="nome de ferramenta invalido")
        if args is None:
            argumentos: dict = {}
        elif isinstance(args, Mapping):
            argumentos = dict(args)
        else:
            return ToolResult("", False, error="argumentos invalidos")
        if type(task_id) is not str:
            return ToolResult("", False, error="task_id invalido")
        chamada = ToolCall(tool=name.strip(), args=argumentos, task_id=task_id)
        return self._core.run_tool(chamada)

    def describe_capabilities(self, capability_id: str = "") -> ToolResult:
        argumentos: dict = {}
        if capability_id not in ("", None):
            argumentos["capability_id"] = capability_id
        return self.run_tool("describe_capabilities", argumentos)

    def read_file(self, path: str, max_bytes: int = 100_000) -> ToolResult:
        return self.run_tool(
            "read_file", {"path": path, "max_bytes": max_bytes}
        )

    def verify_audit(self) -> AuditVerification:
        return self._sink.verify()

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self._sink.close()

    def __enter__(self) -> "DesktopApplication":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.close()
        return False


def build_desktop_application(
    config: DesktopConfig,
    *,
    runtime: Optional[Any] = None,
    sink: Optional[Any] = None,
    approver: Optional[Callable[..., bool]] = None,
) -> DesktopApplication:
    """Monta o aplicativo com auditoria obrigatoria e apenas ferramentas READ.

    ``sink`` existe para testes e para uma composicao futura que ja possua um
    sink validado. Quando omitido, um ``PersistentAuditSink`` e criado e a
    cadeia historica e verificada antes de qualquer gravacao.
    """
    if not isinstance(config, DesktopConfig):
        raise TypeError("config deve ser DesktopConfig")

    policy = PolicyEngine(config.autonomy)
    workspace_policy = WorkspacePolicy(
        (config.workspace,), allow_broad=config.allow_broad_workspace
    )

    registry = ToolRegistry()
    runtime_descobridor = runtime or WindowsRuntimeDiscovery(
        workspace=config.workspace,
        probe_versions=False,
        timeout_seconds=config.runtime_timeout_seconds,
    )
    register_describe_capabilities(registry, runtime=runtime_descobridor)
    registry.register(
        READ_FILE,
        create_read_file(workspace_policy),
        manifest=READ_FILE_MANIFEST,
    )
    registry.register(
        LIST_DIR,
        create_list_dir(workspace_policy),
        manifest=ToolManifest.from_spec(LIST_DIR, source="apps.desktop.read_tools"),
    )
    registry.register(
        SEARCH_TEXT,
        create_search_text(workspace_policy),
        manifest=ToolManifest.from_spec(
            SEARCH_TEXT, source="apps.desktop.read_tools"
        ),
    )
    if config.code_enabled:
        registry.register(
            WRITE_FILE,
            create_write_file(workspace_policy),
            manifest=ToolManifest.from_spec(
                WRITE_FILE, source="apps.desktop.code_tools"
            ),
        )
        registry.register(
            MAKE_DIR,
            create_make_dir(workspace_policy),
            manifest=ToolManifest.from_spec(
                MAKE_DIR, source="apps.desktop.code_tools"
            ),
        )
        registry.register(
            RUN_COMMAND,
            create_run_command(workspace_policy, config.workspace),
            manifest=ToolManifest.from_spec(
                RUN_COMMAND, source="apps.desktop.code_tools"
            ),
        )

    audit = sink or PersistentAuditSink(config.audit_path)
    verificar = getattr(audit, "verify", None)
    if not callable(verificar):
        raise TypeError("sink de auditoria precisa expor verify()")
    verificacao = verificar()
    if not getattr(verificacao, "ok", False):
        erro = getattr(verificacao, "error", "") or "cadeia invalida"
        raise AuditIntegrityError(f"auditoria invalida na composicao: {erro}")

    from agent_core import AgentCore

    core = AgentCore(
        registry,
        policy,
        approver=approver,
        sink=audit,
        require_audit=True,
    )
    return DesktopApplication(
        config=config,
        core=core,
        registry=registry,
        sink=audit,
        workspace_policy=workspace_policy,
    )
