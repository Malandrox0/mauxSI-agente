"""Detectores de capacidades do Windows Runtime.

Cada detector e pequeno, deterministico e nao possui efeitos colaterais alem
do teste controlado e temporario de escrita no workspace autorizado.
"""
from __future__ import annotations

import re
import stat
import subprocess
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from .capability_model import Capability, CapabilityStatus, DetectionError
from .path_safety import (
    SAFE,
    PathSafetyChecker,
    PathSafetyResult,
    _e_link,
)
from .probe_context import ProbeContext


@dataclass(frozen=True)
class CapabilityDefinition:
    """Registro extensivel de uma capacidade e seu detector."""

    id: str
    name: str
    description: str
    detect: Callable[[ProbeContext, List[DetectionError]], Capability]


def _make_capability(
    ctx: ProbeContext,
    definition: CapabilityDefinition,
    status: CapabilityStatus,
    reason: str = "",
    evidence: Optional[Dict[str, Any]] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Capability:
    return Capability(
        id=definition.id,
        name=definition.name,
        status=status,
        description=definition.description,
        reason=reason,
        evidence=evidence or {},
        detected_at=ctx.detected_at,
        metadata=metadata or {},
    )


def _short(value: Any, limit: int = 200) -> str:
    texto = str(value)
    return texto if len(texto) <= limit else texto[: limit - 3] + "..."


def _parse_version(raw: str, pattern: str) -> Optional[str]:
    encontrado = re.search(pattern, raw or "")
    return encontrado.group(1) if encontrado else None


def _probe_tool_version(
    ctx: ProbeContext,
    definition: CapabilityDefinition,
    argv: List[str],
    rotulo: str,
    pattern: str,
    errors: List[DetectionError],
) -> Tuple[Optional[str], Dict[str, Any]]:
    """Consulta versao com argv fixo, sem shell e com registro de falhas."""
    if not ctx.probe_versions:
        return None, {
            "version_status": "unknown",
            "version_reason": "sondagem de versao desabilitada",
        }
    try:
        bruto = ctx.run_command(argv)
    except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
        mensagem = f"falha ao consultar versao de {rotulo}: {type(exc).__name__}: {exc}"
        errors.append(DetectionError(definition.id, type(exc).__name__, mensagem))
        return None, {
            "version_status": "unknown",
            "version_reason": _short(mensagem),
        }

    bruto = _short(bruto)
    versao = _parse_version(bruto, pattern)
    return versao, {
        "version_status": "available" if versao else "unknown",
        "version_raw": bruto,
        "version_reason": "" if versao else "versao nao reconhecida na saida",
    }


def detect_windows(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["os.windows"]
    e_windows = ctx.system_name.strip().lower() == "windows"
    evidencia = {
        "system": ctx.system_name,
        "release": ctx.release,
        "version": ctx.version,
        "architecture": ctx.machine,
    }
    if e_windows:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.AVAILABLE,
            "Windows confirmado pelo modulo platform.",
            evidencia,
        )
    return _make_capability(
        ctx,
        definition,
        CapabilityStatus.UNAVAILABLE,
        f"Ambiente detectado como {ctx.system_name or 'desconhecido'}, nao Windows.",
        evidencia,
    )


def detect_os_version(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["os.version"]
    valor = ctx.version or ctx.release
    if valor:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.AVAILABLE,
            "Versao do sistema obtida sem consultas externas.",
            {"version": ctx.version, "release": ctx.release},
        )
    return _make_capability(
        ctx,
        definition,
        CapabilityStatus.UNKNOWN,
        "Nao foi possivel identificar a versao do sistema.",
        {"version": "", "release": ""},
    )


def detect_architecture(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["os.architecture"]
    if ctx.machine:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.AVAILABLE,
            "Arquitetura obtida de platform.machine().",
            {"architecture": ctx.machine},
        )
    return _make_capability(
        ctx,
        definition,
        CapabilityStatus.UNKNOWN,
        "Arquitetura nao informada pelo ambiente.",
        {"architecture": ""},
    )


def detect_environment(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["environment"]
    return _make_capability(
        ctx,
        definition,
        CapabilityStatus.AVAILABLE,
        "Ambiente de execucao identificado.",
        {
            "platform": ctx.platform_name,
            "python_implementation": ctx.python_implementation,
            "cwd": ctx.cwd,
        },
    )


def detect_python(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["python"]
    if ctx.python_executable and ctx.python_version:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.AVAILABLE,
            "Interpretador em uso identificado.",
            {
                "executable": ctx.python_executable,
                "version": ctx.python_version,
                "implementation": ctx.python_implementation,
            },
        )
    return _make_capability(
        ctx,
        definition,
        CapabilityStatus.UNKNOWN,
        "Nao foi possivel identificar o interpretador em uso.",
        {
            "executable": ctx.python_executable,
            "version": ctx.python_version,
        },
    )


def detect_powershell(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["powershell"]
    caminho = ctx.which("powershell") or ctx.which("pwsh")
    if not caminho:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            "PowerShell nao encontrado no PATH; nenhum script foi executado.",
            {"path": None, "version": None},
        )
    versao, metadata = _probe_tool_version(
        ctx,
        definition,
        [
            caminho,
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$PSVersionTable.PSVersion.ToString()",
        ],
        "PowerShell",
        r"(\d+(?:\.\d+){1,3})",
        errors,
    )
    return _make_capability(
        ctx,
        definition,
        CapabilityStatus.AVAILABLE,
        "Executavel encontrado no PATH. Nenhum script arbitrario foi executado.",
        {"path": caminho, "version": versao or "unknown"},
        metadata,
    )


def detect_git(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["git"]
    caminho = ctx.which("git")
    if not caminho:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            "Git nao encontrado no PATH.",
            {"path": None, "version": None},
        )
    versao, metadata = _probe_tool_version(
        ctx,
        definition,
        [caminho, "--version"],
        "Git",
        r"git version\s+([\w.+-]+)",
        errors,
    )
    return _make_capability(
        ctx,
        definition,
        CapabilityStatus.AVAILABLE,
        "Executavel encontrado no PATH. Nenhuma operacao de repositorio foi executada.",
        {"path": caminho, "version": versao or "unknown"},
        metadata,
    )


def detect_cmd(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["cmd"]
    if ctx.system_name.strip().lower() != "windows":
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            "CMD e especifico do Windows; nao aplicavel neste ambiente.",
            {"path": None},
        )
    caminho = ctx.which("cmd.exe") or ctx.which("cmd")
    if not caminho:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            "CMD nao encontrado no PATH.",
            {"path": None},
        )
    return _make_capability(
        ctx,
        definition,
        CapabilityStatus.AVAILABLE,
        "Executavel do CMD encontrado no PATH.",
        {"path": caminho},
    )


def detect_user_home(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["directories.user_home"]
    return _directory_capability(ctx, definition, ctx.home, "diretorio home do usuario")


def detect_workspace_configured(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["workspace.configured"]
    if not ctx.workspace:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            "Workspace nao configurado (defina MAUXSI_WORKSPACE).",
            {"path": None},
        )
    return _make_capability(
        ctx,
        definition,
        CapabilityStatus.AVAILABLE,
        "Workspace configurado.",
        {"path": ctx.workspace},
    )


def _directory_capability(
    ctx: ProbeContext,
    definition: CapabilityDefinition,
    caminho: str,
    rotulo: str,
) -> Capability:
    if not caminho:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            f"{rotulo.capitalize()} nao informado.",
            {"path": None},
        )
    if not ctx.exists(caminho):
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            f"{rotulo.capitalize()} nao existe.",
            {"path": caminho, "exists": False},
        )
    if not ctx.is_dir(caminho):
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            f"{rotulo.capitalize()} nao e um diretorio.",
            {"path": caminho, "exists": True, "is_dir": False},
        )
    return _make_capability(
        ctx,
        definition,
        CapabilityStatus.AVAILABLE,
        f"{rotulo.capitalize()} existe e e acessivel como diretorio.",
        {"path": caminho, "exists": True, "is_dir": True},
    )


def detect_workspace_exists(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["workspace.exists"]
    if not ctx.workspace:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            "Workspace nao configurado.",
            {"path": None},
        )
    return _directory_capability(ctx, definition, ctx.workspace, "workspace")


def detect_workspace_readable(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["workspace.readable"]
    if not ctx.workspace:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            "Workspace nao configurado.",
            {"path": None},
        )
    if not ctx.exists(ctx.workspace) or not ctx.is_dir(ctx.workspace):
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            "Workspace inexistente ou nao e um diretorio.",
            {"path": ctx.workspace},
        )
    try:
        permitido = ctx.readable(ctx.workspace)
    except PermissionError as exc:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.REQUIRES_PERMISSION,
            f"Leitura do workspace negada: {exc}",
            {"path": ctx.workspace},
        )
    except OSError as exc:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNKNOWN,
            f"Leitura do workspace nao pôde ser determinada: {exc}",
            {"path": ctx.workspace},
        )
    if not permitido:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.REQUIRES_PERMISSION,
            "Leitura do workspace negada pelo sistema.",
            {"path": ctx.workspace},
        )
    return _make_capability(
        ctx,
        definition,
        CapabilityStatus.AVAILABLE,
        "Leitura do workspace permitida.",
        {"path": ctx.workspace},
    )


_PREFIXO_PROBE = ".mauxsi-probe-"
_SUFIXO_PROBE = ".tmp"


def _bloqueio_de_caminho(
    ctx: ProbeContext,
    definition: CapabilityDefinition,
    errors: List[DetectionError],
    resultado: PathSafetyResult,
) -> Capability:
    errors.append(
        DetectionError(
            definition.id,
            "PathSafetyResult",
            f"{resultado.status}: {resultado.reason}",
        )
    )
    return _make_capability(
        ctx,
        definition,
        CapabilityStatus.UNKNOWN,
        resultado.reason,
        {"path": ctx.workspace, "path_safety": resultado.status,
         "path_evidence": resultado.evidence},
        {"write_test": "blocked", "atomic_guarantee": False},
    )


def _nome_e_valido(caminho: str, checker: PathSafetyChecker) -> bool:
    nome = checker.modulo.basename(str(caminho))
    return nome.startswith(_PREFIXO_PROBE) and nome.endswith(_SUFIXO_PROBE)


def _verificar_arquivo_criado(
    ctx: ProbeContext,
    checker: PathSafetyChecker,
    criado: str,
    raiz_resolvida: str,
) -> Tuple[bool, str]:
    """Confirma que o arquivo esta dentro do workspace e e regular, sem links."""
    if not _nome_e_valido(criado, checker):
        return False, "Arquivo criado nao possui o nome esperado da sondagem."
    try:
        if not checker.is_within(criado, raiz_resolvida):
            return False, "Arquivo criado esta fora do workspace autorizado."
        resolvido = checker.resolve(criado)
        pai = checker.modulo.dirname(resolvido)
        if not checker.same_path(pai, raiz_resolvida):
            return False, "Diretorio pai do arquivo nao e o workspace autorizado."
        info = ctx.lstat(criado)
        if _e_link(info):
            return False, "Arquivo criado e um link; nao e seguro considera-lo valido."
        if not stat.S_ISREG(getattr(info, "st_mode", 0)):
            return False, "Arquivo criado nao e um arquivo regular."
    except OSError as exc:
        return False, (
            "Nao foi possivel verificar o arquivo criado: "
            f"{type(exc).__name__}: {exc}"
        )
    return True, "Arquivo temporario verificado dentro do workspace autorizado."


def detect_workspace_writable(
    ctx: ProbeContext, errors: List[DetectionError]
) -> Capability:
    definition = DEFINICOES["workspace.writable"]
    if not ctx.workspace:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            "Workspace nao configurado.",
            {"path": None},
        )
    entrada = ctx.workspace_input or ctx.workspace
    caminho = ctx.workspace_path or ctx.workspace
    checker = PathSafetyChecker.from_context(ctx)
    if checker.has_unresolved_variable(entrada):
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNKNOWN,
            "Caminho do workspace contem variavel de ambiente nao resolvida.",
            {
                "path": caminho,
                "workspace_original": entrada,
                "workspace_expanded": ctx.workspace_expanded,
                "workspace_candidate": caminho,
            },
            {"write_test": "blocked", "atomic_guarantee": False},
        )
    if not ctx.exists(caminho) or not ctx.is_dir(caminho):
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNAVAILABLE,
            "Workspace inexistente ou nao e um diretorio.",
            {"path": caminho},
        )
    if ctx.is_symlink(caminho):
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNKNOWN,
            "Workspace e um link simbolico; teste de escrita nao realizado.",
            {"path": caminho, "symlink": True},
        )

    primeira = checker.check(entrada)
    if primeira.status != SAFE:
        return _bloqueio_de_caminho(ctx, definition, errors, primeira)

    try:
        if not ctx.readable(caminho):
            return _make_capability(
                ctx,
                definition,
                CapabilityStatus.REQUIRES_PERMISSION,
                "Leitura do workspace negada; escrita nao testada.",
                {"path": caminho, "resolved_path": primeira.resolved},
            )
    except OSError as exc:
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNKNOWN,
            f"Nao foi possivel avaliar a leitura antes de testar escrita: {exc}",
            {"path": caminho},
        )

    # Revalidacao imediata antes da escrita para reduzir janela TOCTOU.
    segunda = checker.check(entrada)
    if segunda.status != SAFE or not checker.same_path(
        primeira.resolved or "", segunda.resolved or ""
    ):
        erro = DetectionError(
            definition.id,
            "TOCTOU",
            "Workspace mudou entre a validacao e a escrita: "
            f"{primeira.status}/{primeira.resolved} -> "
            f"{segunda.status}/{segunda.resolved}",
        )
        errors.append(erro)
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNKNOWN,
            erro.message,
            {"path": caminho, "path_safety": segunda.status,
             "toctou_revalidated": True},
            {"write_test": "blocked", "atomic_guarantee": False},
        )
    if ctx.is_symlink(caminho):
        return _make_capability(
            ctx,
            definition,
            CapabilityStatus.UNKNOWN,
            "Workspace passou a ser um link antes da escrita; teste cancelado.",
            {"path": caminho, "symlink": True},
            {"write_test": "blocked", "atomic_guarantee": False},
        )

    criado: Optional[str] = None
    status = CapabilityStatus.AVAILABLE
    motivo = "Arquivo temporario proprio criado no workspace autorizado."
    limpeza_ok = True
    verificado = False
    raiz = segunda.resolved or caminho
    try:
        criado = ctx.write_probe(caminho)
        if not criado:
            status = CapabilityStatus.UNKNOWN
            motivo = "Sondagem nao retornou o caminho do arquivo temporario criado."
            errors.append(
                DetectionError(definition.id, "ProbeVerification", motivo)
            )
        else:
            verificado, motivo_verificacao = _verificar_arquivo_criado(
                ctx, checker, criado, raiz
            )
            if not verificado:
                status = CapabilityStatus.UNKNOWN
                motivo = motivo_verificacao
                errors.append(
                    DetectionError(definition.id, "ProbeVerification", motivo)
                )
    except PermissionError as exc:
        status = CapabilityStatus.REQUIRES_PERMISSION
        motivo = f"Escrita no workspace negada: {exc}"
    except OSError as exc:
        status = CapabilityStatus.UNKNOWN
        motivo = f"Escrita no workspace nao pôde ser determinada: {exc}"
    finally:
        if criado:
            pode_remover = _nome_e_valido(criado, checker)
            if pode_remover:
                try:
                    if not checker.is_within(criado, raiz):
                        pode_remover = False
                except OSError:
                    pode_remover = False
            if pode_remover:
                try:
                    ctx.remove_file(criado)
                except Exception as exc:
                    limpeza_ok = False
                    status = CapabilityStatus.UNKNOWN
                    motivo = (
                        "Falha ao remover arquivo temporario criado pela sondagem: "
                        f"{type(exc).__name__}: {exc}"
                    )
                    errors.append(
                        DetectionError(definition.id, type(exc).__name__, motivo)
                    )
            else:
                limpeza_ok = False
                status = CapabilityStatus.UNKNOWN
                motivo = (
                    "Arquivo criado nao pode ser identificado com seguranca como "
                    "proprio da sondagem; nao foi removido."
                )
                errors.append(DetectionError(definition.id, "UnsafeCleanup", motivo))

    return _make_capability(
        ctx,
        definition,
        status,
        motivo,
        {
            "path": caminho,
            "workspace_original": entrada,
            "workspace_expanded": ctx.workspace_expanded,
            "workspace_candidate": caminho,
            "resolved_path": raiz,
            "probe_file": checker.modulo.basename(criado) if criado else None,
            "cleanup_ok": limpeza_ok,
            "created_verified": verificado,
            "toctou_revalidated": True,
        },
        {"write_test": "temporary_file", "atomic_guarantee": False},
    )


DEFINICOES: Dict[str, CapabilityDefinition] = {
    definition.id: definition
    for definition in (
        CapabilityDefinition(
            "os.windows",
            "Windows",
            "Confirma se o runtime esta executando no Windows.",
            detect_windows,
        ),
        CapabilityDefinition(
            "os.version",
            "Versao do sistema",
            "Identifica a versao informada pelo sistema operacional.",
            detect_os_version,
        ),
        CapabilityDefinition(
            "os.architecture",
            "Arquitetura",
            "Identifica a arquitetura da maquina.",
            detect_architecture,
        ),
        CapabilityDefinition(
            "environment",
            "Ambiente de execucao",
            "Identifica a plataforma e o diretorio de execucao.",
            detect_environment,
        ),
        CapabilityDefinition(
            "python",
            "Python",
            "Identifica o interpretador Python em uso.",
            detect_python,
        ),
        CapabilityDefinition(
            "powershell",
            "PowerShell",
            "Detecta PowerShell no PATH sem executar scripts arbitrarios.",
            detect_powershell,
        ),
        CapabilityDefinition(
            "git",
            "Git",
            "Detecta Git no PATH sem alterar repositorios.",
            detect_git,
        ),
        CapabilityDefinition(
            "cmd",
            "CMD",
            "Detecta o interpretador de comandos do Windows.",
            detect_cmd,
        ),
        CapabilityDefinition(
            "directories.user_home",
            "Diretorio do usuario",
            "Identifica o diretorio home do usuario sem percorrer seu conteudo.",
            detect_user_home,
        ),
        CapabilityDefinition(
            "workspace.configured",
            "Workspace configurado",
            "Verifica se existe um workspace autorizado configurado.",
            detect_workspace_configured,
        ),
        CapabilityDefinition(
            "workspace.exists",
            "Workspace existe",
            "Verifica existencia e tipo do workspace autorizado.",
            detect_workspace_exists,
        ),
        CapabilityDefinition(
            "workspace.readable",
            "Leitura do workspace",
            "Verifica possibilidade de leitura no workspace autorizado.",
            detect_workspace_readable,
        ),
        CapabilityDefinition(
            "workspace.writable",
            "Escrita no workspace",
            "Testa escrita apenas com arquivo temporario proprio no workspace.",
            detect_workspace_writable,
        ),
    )
}

PROBES = tuple(DEFINICOES.values())
