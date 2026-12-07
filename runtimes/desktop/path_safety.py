"""Validacao defensiva de caminhos para o teste de escrita do workspace."""
from __future__ import annotations

import ntpath
import os
import posixpath
import re
import stat
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .probe_context import ProbeContext


SAFE = "safe"
UNSAFE = "unsafe"
UNDETERMINED = "undetermined"

_FILE_ATTRIBUTE_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_VARIAVEL_NAO_RESOLVIDA = re.compile(r"%[^%]+%|\$\{[^}]+\}|\$[A-Za-z_][A-Za-z0-9_]*")


@dataclass
class PathSafetyResult:
    """Resultado da validacao de um caminho candidato a escrita."""

    status: str
    reason: str
    resolved: Optional[str] = None
    evidence: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "reason": self.reason,
            "resolved": self.resolved,
            "evidence": dict(self.evidence),
        }


def _protected_roots(is_windows: bool, modulo: Any) -> List[str]:
    brutos = (
        ("C:\\Windows\\System32", "C:\\Windows")
        if is_windows
        else ("/system", "/data/app", "/data/data", "/usr", "/etc")
    )
    return [modulo.normcase(modulo.normpath(raiz)) for raiz in brutos]


def _strip_extended_prefix(caminho: str, modulo: Any) -> str:
    if modulo is ntpath:
        if caminho.startswith("\\\\?\\UNC\\"):
            return "\\\\" + caminho[8:]
        if caminho.startswith("\\\\?\\") or caminho.startswith("\\\\.\\"):
            return caminho[4:]
    return caminho


def _e_link(stat_result: Any) -> bool:
    modo = getattr(stat_result, "st_mode", 0)
    if stat.S_ISLNK(modo):
        return True
    atributos = getattr(stat_result, "st_file_attributes", 0) or 0
    return bool(atributos & _FILE_ATTRIBUTE_REPARSE_POINT)


class PathSafetyChecker:
    """Verifica links, reparse points e limites de diretorio protegido."""

    def __init__(
        self,
        is_windows: bool,
        realpath: Optional[Callable[[str], str]] = None,
        lstat: Optional[Callable[[str], Any]] = None,
        expandvars: Optional[Callable[[str], str]] = None,
        cwd: Optional[str] = None,
    ):
        self.is_windows = is_windows
        self.modulo = ntpath if is_windows else posixpath
        self.realpath = realpath or os.path.realpath
        self.lstat = lstat or os.lstat
        self.expandvars = expandvars or os.path.expandvars
        self.cwd = cwd or os.getcwd()
        self._raizes_protegidas = _protected_roots(is_windows, self.modulo)

    @classmethod
    def from_context(cls, ctx: ProbeContext) -> "PathSafetyChecker":
        return cls(
            is_windows=ctx.system_name.strip().lower() == "windows",
            realpath=ctx.realpath,
            lstat=ctx.lstat,
            expandvars=ctx.expandvars,
            cwd=ctx.cwd,
        )

    def _comparavel(self, caminho: str) -> str:
        limpo = _strip_extended_prefix(str(caminho), self.modulo)
        return self.modulo.normcase(self.modulo.normpath(limpo))

    def _dentro_de(self, caminho: str, raiz: str) -> bool:
        alvo = self._comparavel(caminho)
        base = self._comparavel(raiz)
        try:
            return self.modulo.commonpath([alvo, base]) == base
        except (ValueError, TypeError):
            return False

    def _raiz_protegida(self, caminho: str) -> Optional[str]:
        for raiz in self._raizes_protegidas:
            if self._dentro_de(caminho, raiz):
                return raiz
        return None

    def resolve(self, caminho: str) -> str:
        return self.realpath(self.modulo.normpath(caminho))

    def is_within(self, caminho: str, raiz: str) -> bool:
        return self._dentro_de(self.resolve(caminho), raiz)

    def same_path(self, primeiro: str, segundo: str) -> bool:
        return self._comparavel(primeiro) == self._comparavel(segundo)

    def has_unresolved_variable(self, caminho: Optional[str]) -> bool:
        """Indica se o caminho contem variavel de ambiente nao resolvida."""
        if not isinstance(caminho, str) or not caminho.strip():
            return False
        return bool(_VARIAVEL_NAO_RESOLVIDA.search(self.expandvars(caminho)))

    def check(self, caminho: str) -> PathSafetyResult:
        if not isinstance(caminho, str) or not caminho.strip():
            return PathSafetyResult(
                UNDETERMINED, "Caminho do workspace nao informado."
            )

        expandido = self.expandvars(caminho)
        if _VARIAVEL_NAO_RESOLVIDA.search(expandido):
            return PathSafetyResult(
                UNDETERMINED,
                "Caminho contem variavel de ambiente nao resolvida.",
                evidence={"input": caminho, "expanded": expandido},
            )

        expandido = self.modulo.expanduser(expandido)
        relativo = not self.modulo.isabs(expandido)
        if relativo and self.modulo is ntpath and self.modulo.splitdrive(expandido)[0]:
            return PathSafetyResult(
                UNDETERMINED,
                "Caminho relativo a unidade do Windows nao pode ser comprovado.",
                evidence={"input": caminho, "expanded": expandido},
            )
        alvo_bruto = (
            self.modulo.join(self.cwd, expandido) if relativo else expandido
        )

        # Caminha componente a componente sem normpath previo. Assim um link
        # seguido de ".." nao consegue esconder o componente do link.
        unidade, resto = self.modulo.splitdrive(alvo_bruto)
        separador = self.modulo.sep
        alternativo = self.modulo.altsep or separador
        partes = resto.replace(alternativo, separador).split(separador)
        atual = self.modulo.normpath(unidade + separador if unidade else separador)
        pilha = [atual]
        componentes = [atual]

        try:
            info = self.lstat(atual)
        except OSError as exc:
            return PathSafetyResult(
                UNDETERMINED,
                f"Nao foi possivel inspecionar a raiz do caminho "
                f"({atual}): {type(exc).__name__}.",
                evidence={"input": caminho, "component": atual},
            )
        if _e_link(info):
            return PathSafetyResult(
                UNDETERMINED,
                "Raiz do caminho e symlink, junction ou reparse point; "
                "escrita nao realizada.",
                evidence={"input": caminho, "link_component": atual},
            )

        for parte in partes:
            if not parte or parte == ".":
                continue
            if parte == "..":
                if len(pilha) > 1:
                    pilha.pop()
                    atual = pilha[-1]
                continue
            atual = self.modulo.join(atual, parte)
            componentes.append(atual)
            try:
                info = self.lstat(atual)
            except OSError as exc:
                return PathSafetyResult(
                    UNDETERMINED,
                    f"Nao foi possivel inspecionar componente do caminho "
                    f"({atual}): {type(exc).__name__}.",
                    evidence={
                        "input": caminho,
                        "component": atual,
                        "input_was_relative": relativo,
                    },
                )
            if _e_link(info):
                return PathSafetyResult(
                    UNDETERMINED,
                    "Componente do caminho e symlink, junction ou reparse point; "
                    "escrita nao realizada.",
                    evidence={
                        "input": caminho,
                        "normalized": atual,
                        "link_component": atual,
                        "input_was_relative": relativo,
                    },
                )
            pilha.append(atual)

        alvo = atual
        protegida_textual = self._raiz_protegida(alvo)
        if protegida_textual:
            return PathSafetyResult(
                UNSAFE,
                f"Caminho esta dentro de diretorio protegido: {protegida_textual}.",
                evidence={
                    "input": caminho,
                    "normalized": alvo,
                    "protected_root": protegida_textual,
                    "input_was_relative": relativo,
                },
            )

        try:
            resolvido = self.resolve(alvo)
        except OSError as exc:
            return PathSafetyResult(
                UNDETERMINED,
                f"Nao foi possivel resolver o caminho real: {type(exc).__name__}.",
                evidence={"input": caminho, "normalized": alvo},
            )

        protegida_real = self._raiz_protegida(resolvido)
        if protegida_real:
            return PathSafetyResult(
                UNSAFE,
                f"Caminho resolvido aponta para diretorio protegido: "
                f"{protegida_real}.",
                evidence={
                    "input": caminho,
                    "normalized": alvo,
                    "resolved": resolvido,
                    "protected_root": protegida_real,
                },
            )

        if self._comparavel(resolvido) != self._comparavel(alvo):
            return PathSafetyResult(
                UNDETERMINED,
                "Caminho resolvido difere do caminho normalizado; "
                "nao foi possivel comprovar a identidade do workspace.",
                evidence={
                    "input": caminho,
                    "normalized": alvo,
                    "resolved": resolvido,
                },
            )

        return PathSafetyResult(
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
            },
        )
