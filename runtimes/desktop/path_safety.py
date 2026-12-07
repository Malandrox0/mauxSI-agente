"""Validacao defensiva de caminhos para o teste de escrita do workspace.

A implementacao delega a politica central em ``security.paths`` para que o
probe de escrita e as ferramentas de arquivo compartilhem as mesmas raizes
protegidas e a mesma canonicalizacao.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional


def _bootstrap_packages_path() -> None:
    raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    pacotes = os.path.join(raiz, "packages")
    if pacotes not in sys.path:
        sys.path.insert(0, pacotes)


_bootstrap_packages_path()

from security.paths import (  # noqa: E402
    SAFE,
    UNDETERMINED,
    UNSAFE,
    VARIAVEL_NAO_RESOLVIDA,
    is_link as _e_link,
    normalize_comparison,
    validate_path,
    within,
)
from .probe_context import ProbeContext  # noqa: E402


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
        self.modulo = __import__("ntpath" if is_windows else "posixpath")
        self.realpath = realpath or os.path.realpath
        self.lstat = lstat or os.lstat
        self.expandvars = expandvars or os.path.expandvars
        self.cwd = cwd or os.getcwd()
        self._estilo = "windows" if is_windows else "posix"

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
        return normalize_comparison(str(caminho), self._estilo)

    def _dentro_de(self, caminho: str, raiz: str) -> bool:
        return within(caminho, raiz, self._estilo)

    def resolve(self, caminho: str) -> str:
        return self.realpath(self.modulo.normpath(caminho))

    def is_within(self, caminho: str, raiz: str) -> bool:
        return self._dentro_de(self.resolve(caminho), raiz)

    def same_path(self, primeiro: str, segundo: str) -> bool:
        return self._comparavel(primeiro) == self._comparavel(segundo)

    def has_unresolved_variable(self, caminho: Optional[str]) -> bool:
        """Indica se o caminho contem variavel de ambiente nao resolvida."""
        if type(caminho) is not str or not caminho.strip():
            return False
        try:
            return bool(VARIAVEL_NAO_RESOLVIDA.search(self.expandvars(caminho)))
        except Exception:
            # Falha de expansao nao pode ser tratada como caminho resolvido.
            return True

    def check(self, caminho: str) -> PathSafetyResult:
        resultado = validate_path(
            caminho,
            is_windows=self.is_windows,
            realpath=self.realpath,
            lstat=self.lstat,
            expandvars=self.expandvars,
            cwd=self.cwd,
            allow_relative=True,
            allow_missing=False,
        )
        return PathSafetyResult(
            status=resultado.status,
            reason=resultado.reason,
            resolved=resultado.resolved,
            evidence=dict(resultado.evidence),
        )
