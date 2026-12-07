"""Politica central de caminhos compartilhada.

Este modulo concentra a lista de raizes protegidas, a inspecao textual usada
pelo Policy Engine e a validacao canonica usada imediatamente antes de uma
operacao de arquivo. O objetivo e evitar duas politicas independentes com
resultados diferentes.

Nada aqui executa a operacao de arquivo: a validacao apenas devolve um estado
(``safe``, ``unsafe`` ou ``undetermined``). Qualquer estado diferente de
``safe`` deve impedir a operacao.
"""
from __future__ import annotations

import ntpath
import os
import posixpath
import re
import stat
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

SAFE = "safe"
UNSAFE = "unsafe"
UNDETERMINED = "undetermined"

# PC-003.1: C:\Windows e raiz protegida independente de System32.
# PC-004.1: a lista POSIX foi alinhada com PathSafetyChecker (/usr, /etc).
PROTECTED_ROOTS_WINDOWS = ("C:\\Windows\\System32", "C:\\Windows")
PROTECTED_ROOTS_POSIX = ("/system", "/data/app", "/data/data", "/usr", "/etc")
BLOCKED_PREFIXES = (
    "/data/app",
    "/data/data",
    "/system",
    "C:\\Windows",
    "C:\\Windows\\System32",
    "/usr",
    "/etc",
)

_FILE_ATTRIBUTE_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
VARIAVEL_NAO_RESOLVIDA = re.compile(r"%[^%]+%|\$\{[^}]+\}|\$[A-Za-z_][A-Za-z0-9_]*")


# Um workspace precisa ser um diretorio dedicado. Raizes de unidade, UNC,
# diretorios de sistema e raizes amplas do perfil sao rejeitadas por padrao.
MIN_WORKSPACE_COMPONENTS = 1


class PolicyConfigurationError(ValueError):
    """Configuracao invalida que nao pode ser convertida em autorizacao."""


@dataclass(frozen=True)
class PathValidation:
    """Resultado de uma validacao de caminho."""

    status: str
    reason: str
    resolved: Optional[str] = None
    evidence: Dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == SAFE

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "reason": self.reason,
            "resolved": self.resolved,
            "evidence": dict(self.evidence),
        }


def strip_extended_prefix(valor: str) -> str:
    """Normaliza ``\\\\?\\`` e ``\\\\?\\UNC\\`` antes da comparacao."""
    if valor.startswith("\\\\?\\UNC\\"):
        return "\\\\" + valor[8:]
    if valor.startswith("\\\\?\\") or valor.startswith("\\\\.\\"):
        return valor[4:]
    return valor


def path_style(valor: str) -> str:
    """Classifica pela sintaxe, nao pelo host."""
    if re.match(r"^[A-Za-z]:", valor) or valor.startswith("\\\\") or "\\" in valor:
        return "windows"
    return "posix"


def module_for(style: str):
    return ntpath if style == "windows" else posixpath


def expand_value(valor: str) -> str:
    try:
        return os.path.expandvars(valor)
    except Exception:  # pragma: no cover - expansao defensiva
        return valor


def normalize_comparison(valor: str, style: str) -> str:
    modulo = module_for(style)
    return modulo.normcase(modulo.normpath(strip_extended_prefix(valor)))


def first_component(caminho: str) -> str:
    for parte in re.split(r"[\\/]+", caminho):
        if parte and parte not in (".", ".."):
            return parte
    return ""


def is_link(stat_result: Any) -> bool:
    modo = getattr(stat_result, "st_mode", 0)
    if stat.S_ISLNK(modo):
        return True
    atributos = getattr(stat_result, "st_file_attributes", 0) or 0
    return bool(atributos & _FILE_ATTRIBUTE_REPARSE_POINT)


def has_trailing_dot_or_space(caminho: str) -> bool:
    """Windows remove pontos/espaços finais de componentes.

    ``C:\\Windows.`` e ``C:\\Windows `` podem aliasar ``C:\\Windows``; por isso
    qualquer componente com esse formato e tratado como ambiguo.
    """
    for parte in re.split(r"[\\/]+", caminho):
        if parte in ("", ".", ".."):
            continue
        if parte != parte.rstrip(" ."):
            return True
    return False


def within(caminho: str, raiz: str, style: str) -> bool:
    modulo = module_for(style)
    alvo = normalize_comparison(caminho, style)
    base = normalize_comparison(raiz, style)
    try:
        return modulo.commonpath([alvo, base]) == base
    except (ValueError, TypeError):
        return False


def _protected_root(caminho: str, style: str) -> Optional[str]:
    for raiz in BLOCKED_PREFIXES:
        if path_style(raiz) != style:
            continue
        if within(caminho, raiz, style):
            return normalize_comparison(raiz, style)
    return None


def _protected_reason_windows(valor: str, original: str) -> Optional[str]:
    expandido = expand_value(valor)
    if VARIAVEL_NAO_RESOLVIDA.search(expandido) and _parece_caminho(valor):
        return f"caminho ambíguo (variável de ambiente não resolvida): {original}"

    if expandido.startswith("\\\\"):
        # UNC depende de servidor/share externo e pode mapear para um share
        # administrativo do volume local (ex.: \\localhost\C$\Windows).
        return f"caminho ambíguo (UNC/externo): {original}"

    alvo = ntpath.normcase(ntpath.normpath(expandido))
    unidade, resto = ntpath.splitdrive(expandido)
    if unidade:
        if not resto.startswith(("\\", "/")):
            # C:foo depende do diretorio corrente da unidade.
            return f"caminho ambíguo (relativo à unidade): {original}"
        return _compare_roots(alvo, "windows", original)

    if expandido.startswith(("\\", "/")):
        if first_component(alvo).lower() == "windows":
            return f"caminho ambíguo (relativo à raiz da unidade): {original}"
        return None

    return f"caminho ambíguo (relativo ao diretório atual): {original}"


def _compare_roots(alvo: str, style: str, original: str) -> Optional[str]:
    if _protected_root(alvo, style):
        return f"caminho protegido: {original}"
    return None


def _parece_caminho(valor: str) -> bool:
    unidade, _ = ntpath.splitdrive(valor)
    return bool(unidade) or "/" in valor or "\\" in valor


def protected_reason(valor: Any) -> Optional[str]:
    """Motivo textual de bloqueio, ou ``None`` quando permitido.

    Aceita somente ``str`` exato. Subclasses de ``str`` sao rejeitadas antes de
    qualquer metodo virtualizavel (``strip``, ``startswith`` etc.). Isso evita
    que uma subclasse adversarial engane a inspecao.
    """
    if type(valor) is not str:
        return f"argumento de caminho inválido: {type(valor).__name__}"
    if not valor.strip():
        return None

    original = valor
    valor = strip_extended_prefix(valor)

    # Barras duplas iniciais com "/" sao ambiguas: UNC no Windows e raiz
    # repetida/implementacao-especifica no POSIX.
    if valor.startswith("//"):
        return f"caminho ambíguo (UNC ou barras repetidas): {original}"

    style = path_style(valor)
    if style == "windows":
        if has_trailing_dot_or_space(valor):
            return (
                "caminho ambíguo (componente com ponto ou espaço final): "
                f"{original}"
            )
        return _protected_reason_windows(valor, original)

    expandido = expand_value(valor)
    if VARIAVEL_NAO_RESOLVIDA.search(expandido) and _parece_caminho(valor):
        return f"caminho ambíguo (variável de ambiente não resolvida): {original}"

    alvo = posixpath.normcase(posixpath.normpath(expandido))

    # "Windows/..." e "Windows\..." com barras normais tambem podem ser um
    # caminho Windows relativo; dependendo do diretorio/unidade atual pode
    # cair em C:\Windows.
    if first_component(alvo).lower() == "windows":
        return f"caminho ambíguo (componente Windows em caminho com separador): {original}"

    if not posixpath.isabs(alvo):
        alvo = posixpath.sep + alvo

    return _compare_roots(alvo, "posix", original)


def _sensitive_workspace_roots(is_windows: bool) -> List[str]:
    """Raizes amplas que nao devem ser workspace sem excecao explicita."""
    raizes: List[str] = []
    home = os.path.expanduser("~")
    if home:
        raizes.append(home)
        for nome in (
            "Documents",
            "Desktop",
            "Downloads",
            "AppData",
            "OneDrive",
        ):
            raizes.append(os.path.join(home, nome))
    if is_windows:
        for variavel in (
            "SystemRoot",
            "ProgramFiles",
            "ProgramFiles(x86)",
            "ProgramData",
            "USERPROFILE",
        ):
            valor = os.environ.get(variavel)
            if valor:
                raizes.append(valor)
        raizes.extend(
            [
                "C:\\",
                "C:\\Users",
                "C:\\Program Files",
                "C:\\Program Files (x86)",
                "C:\\ProgramData",
            ]
        )
    else:
        raizes.extend(
            [
                "/",
                "/home",
                "/root",
                "/usr",
                "/etc",
                "/var",
                "/tmp",
                "/opt",
                "/bin",
                "/sbin",
                "/lib",
                "/lib64",
                "/dev",
                "/proc",
                "/sys",
            ]
        )
    return raizes


def _workspace_specificity_error(
    raiz: str, is_windows: bool, allow_broad: bool
) -> Optional[str]:
    """Valida criterios objetivos de especificidade antes de tocar no FS."""
    estilo = "windows" if is_windows else "posix"
    bruto = strip_extended_prefix(raiz)

    if estilo == "windows":
        if bruto.startswith("\\\\"):
            return "workspace UNC/externo nao e permitido"
        unidade, resto = ntpath.splitdrive(bruto)
        if unidade and not resto.strip("\\/"):
            return "raiz de unidade nao pode ser workspace"
        partes = [
            parte
            for parte in re.split(r"[\\/]+", resto)
            if parte and parte != "."
        ]
    else:
        if bruto.startswith("//"):
            return "workspace UNC/barras repetidas nao e permitido"
        if posixpath.normpath(bruto) == "/":
            return "raiz do sistema de arquivos nao pode ser workspace"
        partes = [
            parte for parte in bruto.split("/") if parte and parte != "."
        ]

    if not allow_broad and len(partes) < MIN_WORKSPACE_COMPONENTS:
        return (
            "workspace amplo demais; use um diretorio dedicado com pelo menos "
            f"{MIN_WORKSPACE_COMPONENTS} componentes"
        )

    alvo = normalize_comparison(raiz, estilo)
    if _protected_root(alvo, estilo):
        return "workspace nao pode estar em diretorio protegido"

    if not allow_broad:
        for sensivel in _sensitive_workspace_roots(is_windows):
            if not sensivel:
                continue
            if normalize_comparison(sensivel, estilo) == alvo:
                return (
                    "workspace nao pode ser uma raiz ampla ou de sistema: "
                    f"{sensivel}"
                )
    return None


def _validar_raizes_workspace(
    raizes: Sequence[str], is_windows: bool, *, allow_broad: bool = False
) -> List[str]:
    if isinstance(raizes, str):
        raizes = (raizes,)
    if not raizes:
        return []
    validadas: List[str] = []
    for raiz in raizes:
        if type(raiz) is not str or not raiz.strip():
            raise PolicyConfigurationError("workspace inválido: raiz vazia ou não textual")
        especificidade = _workspace_specificity_error(
            raiz, is_windows, allow_broad
        )
        if especificidade:
            raise PolicyConfigurationError(
                f"workspace inválido: {especificidade}: {raiz}"
            )
        estilo = "windows" if is_windows else "posix"
        absoluto = ntpath.isabs(raiz) if is_windows else posixpath.isabs(raiz)
        if not absoluto:
            raise PolicyConfigurationError(
                f"workspace inválido: caminho não absoluto: {raiz}"
            )
        resultado = validate_path(
            raiz,
            is_windows=is_windows,
            allow_relative=False,
            allow_missing=False,
            require_workspace=False,
        )
        if resultado.status != SAFE:
            raise PolicyConfigurationError(
                f"workspace inválido ({resultado.status}): {resultado.reason}"
            )
        validadas.append(resultado.resolved or normalize_comparison(raiz, estilo))
    return validadas


class WorkspacePolicy:
    """Fronteira de arquivos baseada em raizes explicitamente configuradas."""

    def __init__(
        self,
        roots: Optional[Sequence[str]] = None,
        *,
        is_windows: Optional[bool] = None,
        allow_broad: bool = False,
    ):
        self.is_windows = os.name == "nt" if is_windows is None else bool(is_windows)
        self.allow_broad = bool(allow_broad)
        self.roots = tuple(
            _validar_raizes_workspace(
                roots or (), self.is_windows, allow_broad=self.allow_broad
            )
        )
        self.configured = bool(self.roots)

    def validate_read(self, caminho: str) -> PathValidation:
        if not self.configured:
            return PathValidation(
                UNDETERMINED,
                "workspace não configurado; leitura de arquivos negada.",
            )
        return validate_path(
            caminho,
            is_windows=self.is_windows,
            allow_relative=False,
            allow_missing=False,
            workspace_roots=self.roots,
            require_workspace=True,
        )

    def validate_write(self, caminho: str) -> PathValidation:
        if not self.configured:
            return PathValidation(
                UNDETERMINED,
                "workspace não configurado; escrita de arquivos negada.",
            )
        return validate_path(
            caminho,
            is_windows=self.is_windows,
            allow_relative=False,
            allow_missing="leaf",
            workspace_roots=self.roots,
            require_workspace=True,
        )


def validate_path(
    caminho: Any,
    *,
    is_windows: Optional[bool] = None,
    realpath: Optional[Callable[[str], str]] = None,
    lstat: Optional[Callable[[str], Any]] = None,
    expandvars: Optional[Callable[[str], str]] = None,
    cwd: Optional[str] = None,
    allow_relative: bool = True,
    allow_missing: Any = False,
    workspace_roots: Optional[Sequence[str]] = None,
    require_workspace: bool = False,
) -> PathValidation:
    """Valida um caminho no ponto de uso.

    ``allow_missing`` aceita ``False`` (exige existencia), ``True`` (nao
    recomendado) ou ``\"leaf\"`` (permite apenas o componente final ausente,
    apos validar todos os pais). Qualquer falha de inspecao/resolucao vira
    ``undetermined``; nunca autorizacao.
    """
    if type(caminho) is not str:
        return PathValidation(
            UNDETERMINED,
            f"Caminho inválido: tipo {type(caminho).__name__} não suportado.",
        )
    if not caminho.strip():
        return PathValidation(UNDETERMINED, "Caminho do workspace nao informado.")

    is_windows = os.name == "nt" if is_windows is None else bool(is_windows)
    estilo = "windows" if is_windows else "posix"
    modulo = module_for(estilo)
    realpath = realpath or os.path.realpath
    lstat = lstat or os.lstat
    expandvars = expandvars or os.path.expandvars
    cwd = cwd or os.getcwd()

    try:
        expandido = expandvars(caminho)
    except Exception as exc:
        return PathValidation(
            UNDETERMINED,
            f"Nao foi possivel expandir variaveis: {type(exc).__name__}.",
            evidence={"input": caminho},
        )
    if VARIAVEL_NAO_RESOLVIDA.search(expandido):
        return PathValidation(
            UNDETERMINED,
            "Caminho contem variavel de ambiente nao resolvida.",
            evidence={"input": caminho, "expanded": expandido},
        )

    try:
        expandido = modulo.expanduser(expandido)
    except Exception as exc:
        return PathValidation(
            UNDETERMINED,
            f"Nao foi possivel expandir o usuario: {type(exc).__name__}.",
            evidence={"input": caminho},
        )

    limpo = strip_extended_prefix(expandido)

    if estilo == "windows":
        if limpo.startswith("\\\\"):
            return PathValidation(
                UNDETERMINED,
                "Caminho UNC/externo ambiguo; operacao nao realizada.",
                evidence={"input": caminho, "expanded": expandido},
            )
        if has_trailing_dot_or_space(limpo):
            return PathValidation(
                UNDETERMINED,
                "Componente do caminho termina com ponto ou espaco; "
                "operacao nao realizada.",
                evidence={"input": caminho, "expanded": expandido},
            )
        unidade, resto = modulo.splitdrive(limpo)
        if unidade and not resto.startswith(("\\", "/")):
            return PathValidation(
                UNDETERMINED,
                "Caminho relativo a unidade do Windows nao pode ser comprovado.",
                evidence={"input": caminho, "expanded": expandido},
            )
        if not modulo.isabs(limpo):
            if not allow_relative:
                return PathValidation(
                    UNDETERMINED,
                    "Caminho relativo ambiguo; operacao nao realizada.",
                    evidence={"input": caminho, "expanded": expandido},
                )
            if limpo.startswith(("\\", "/")) and first_component(limpo).lower() == "windows":
                return PathValidation(
                    UNDETERMINED,
                    "Caminho relativo a raiz da unidade pode cair em C:\\Windows.",
                    evidence={"input": caminho, "expanded": expandido},
                )
    else:
        if limpo.startswith("//"):
            return PathValidation(
                UNDETERMINED,
                "Caminho com barras repetidas/UNC e ambiguo.",
                evidence={"input": caminho, "expanded": expandido},
            )
        if not modulo.isabs(limpo) and not allow_relative:
            return PathValidation(
                UNDETERMINED,
                "Caminho relativo ambiguo; operacao nao realizada.",
                evidence={"input": caminho, "expanded": expandido},
            )

    relativo = not modulo.isabs(limpo)
    alvo_bruto = modulo.join(cwd, limpo) if relativo else limpo

    unidade, resto = modulo.splitdrive(alvo_bruto)
    separador = modulo.sep
    alternativo = modulo.altsep or separador
    partes = resto.replace(alternativo, separador).split(separador)
    atual = modulo.normpath(unidade + separador if unidade else separador)
    pilha = [atual]
    componentes = [atual]

    try:
        info = lstat(atual)
    except (OSError, ValueError) as exc:
        return PathValidation(
            UNDETERMINED,
            f"Nao foi possivel inspecionar a raiz do caminho "
            f"({atual}): {type(exc).__name__}.",
            evidence={"input": caminho, "component": atual},
        )
    if is_link(info):
        return PathValidation(
            UNDETERMINED,
            "Raiz do caminho e symlink, junction ou reparse point; "
            "operacao nao realizada.",
            evidence={
                "input": caminho,
                "link_component": atual,
                "input_was_relative": relativo,
            },
        )

    final_ausente = False
    for indice, parte in enumerate(partes):
        if not parte or parte == ".":
            continue
        if parte == "..":
            if len(pilha) > 1:
                pilha.pop()
                atual = pilha[-1]
            continue
        atual = modulo.join(atual, parte)
        componentes.append(atual)
        try:
            info = lstat(atual)
        except (OSError, ValueError) as exc:
            resto_componentes = [p for p in partes[indice + 1:] if p not in ("", ".")]
            if allow_missing == "leaf" and not resto_componentes:
                final_ausente = True
                break
            return PathValidation(
                UNDETERMINED,
                f"Nao foi possivel inspecionar componente do caminho "
                f"({atual}): {type(exc).__name__}.",
                evidence={
                    "input": caminho,
                    "component": atual,
                    "input_was_relative": relativo,
                },
            )
        if is_link(info):
            return PathValidation(
                UNDETERMINED,
                "Componente do caminho e symlink, junction ou reparse point; "
                "operacao nao realizada.",
                evidence={
                    "input": caminho,
                    "normalized": atual,
                    "link_component": atual,
                    "input_was_relative": relativo,
                },
            )
        pilha.append(atual)

    alvo = atual

    protegida_textual = _protected_root(alvo, estilo)
    if protegida_textual:
        return PathValidation(
            UNSAFE,
            f"Caminho esta dentro de diretorio protegido: {protegida_textual}.",
            evidence={
                "input": caminho,
                "normalized": alvo,
                "protected_root": protegida_textual,
                "input_was_relative": relativo,
            },
        )

    if require_workspace:
        raizes = list(workspace_roots or ())
        if not raizes:
            return PathValidation(
                UNDETERMINED,
                "Workspace nao configurado; operacao de arquivo negada.",
                evidence={"input": caminho, "normalized": alvo},
            )
        if not any(within(alvo, raiz, estilo) for raiz in raizes):
            return PathValidation(
                UNSAFE,
                "Caminho fora do workspace autorizado.",
                evidence={"input": caminho, "normalized": alvo, "workspace_roots": raizes},
            )

    if final_ausente:
        return PathValidation(
            SAFE,
            "Caminho validado; componente final ainda nao existe.",
            resolved=None,
            evidence={
                "input": caminho,
                "normalized": alvo,
                "input_was_relative": relativo,
                "components_checked": len(componentes),
                "links_detected": 0,
                "exists": False,
            },
        )

    try:
        resolvido = realpath(alvo)
    except (OSError, ValueError) as exc:
        return PathValidation(
            UNDETERMINED,
            f"Nao foi possivel resolver o caminho real: {type(exc).__name__}.",
            evidence={"input": caminho, "normalized": alvo},
        )

    protegida_real = _protected_root(resolvido, estilo)
    if protegida_real:
        return PathValidation(
            UNSAFE,
            f"Caminho resolvido aponta para diretorio protegido: {protegida_real}.",
            evidence={
                "input": caminho,
                "normalized": alvo,
                "resolved": resolvido,
                "protected_root": protegida_real,
            },
        )

    if normalize_comparison(resolvido, estilo) != normalize_comparison(alvo, estilo):
        return PathValidation(
            UNDETERMINED,
            "Caminho resolvido difere do caminho normalizado; "
            "nao foi possivel comprovar a identidade do caminho.",
            evidence={"input": caminho, "normalized": alvo, "resolved": resolvido},
        )

    if require_workspace:
        raizes = list(workspace_roots or ())
        if not any(within(resolvido, raiz, estilo) for raiz in raizes):
            return PathValidation(
                UNSAFE,
                "Caminho resolvido fora do workspace autorizado.",
                evidence={
                    "input": caminho,
                    "normalized": alvo,
                    "resolved": resolvido,
                    "workspace_roots": raizes,
                },
            )

    return PathValidation(
        SAFE,
        "Caminho validado: sem links, sem reparse points e fora de diretorios "
        "protegidos.",
        resolved=resolvido,
        evidence={
            "input": caminho,
            "normalized": alvo,
            "resolved": resolvido,
            "input_was_relative": relativo,
            "components_checked": len(componentes),
            "links_detected": 0,
            "exists": True,
        },
    )
