"""Ferramentas READ adicionais do desktop (SEM-PC-04).

Somente leitura. Todas as operacoes passam por WorkspacePolicy + validacao
de caminho antes do acesso real.
"""
from __future__ import annotations

import os
import stat
from typing import Any, Dict, List

from contracts import Risk, ToolSpec
from security import SAFE, WorkspacePolicy

LIST_DIR = ToolSpec(
    "list_dir",
    "arquivos",
    "Lista entradas de um diretorio dentro do workspace",
    Risk.READ,
)
SEARCH_TEXT = ToolSpec(
    "search_text",
    "arquivos",
    "Busca texto em arquivos dentro do workspace",
    Risk.READ,
)

_MAX_ENTRIES = 500
_MAX_MATCHES = 200
_MAX_FILE_BYTES = 1_000_000
_MAX_PATTERN = 256


def _ensure_safe(policy: WorkspacePolicy, caminho: str, *, want_dir: bool = False) -> str:
    validacao = policy.validate_read(caminho)
    if validacao.status != SAFE:
        raise PermissionError(f"caminho negado: {validacao.reason}")
    resolvido = validacao.resolved or os.path.abspath(caminho)
    info = os.lstat(resolvido)
    modo = info.st_mode
    if stat.S_ISLNK(modo):
        raise PermissionError("link simbolico nao permitido")
    attrs = getattr(info, "st_file_attributes", 0) or 0
    if attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
        raise PermissionError("reparse point nao permitido")
    if want_dir and not stat.S_ISDIR(modo):
        raise PermissionError("caminho nao e diretorio")
    if not want_dir and not stat.S_ISREG(modo):
        raise PermissionError("caminho nao e arquivo regular")
    return resolvido


def create_list_dir(policy: WorkspacePolicy):
    def list_dir(path: str = ".", max_entries: int = _MAX_ENTRIES) -> Dict[str, Any]:
        if type(max_entries) is not bool and isinstance(max_entries, int):
            limite = max(1, min(max_entries, _MAX_ENTRIES))
        else:
            raise TypeError("max_entries deve ser inteiro")
        if type(path) is not str or not path.strip():
            raise ValueError("path invalido")
        raiz = _ensure_safe(policy, path, want_dir=True)
        entradas: List[Dict[str, Any]] = []
        with os.scandir(raiz) as it:
            for entrada in it:
                if len(entradas) >= limite:
                    break
                try:
                    info = entrada.stat(follow_symlinks=False)
                except OSError:
                    continue
                modo = info.st_mode
                attrs = getattr(info, "st_file_attributes", 0) or 0
                reparse = bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))
                is_link = stat.S_ISLNK(modo) or reparse
                item = {
                    "name": entrada.name,
                    "path": os.path.join(raiz, entrada.name),
                    "type": (
                        "link" if is_link else
                        "dir" if stat.S_ISDIR(modo) else
                        "file" if stat.S_ISREG(modo) else
                        "other"
                    ),
                    "size": int(getattr(info, "st_size", 0)),
                    "mtime": float(getattr(info, "st_mtime", 0.0)),
                }
                entradas.append(item)
        entradas.sort(key=lambda e: (e["type"] != "dir", e["name"].lower()))
        return {
            "path": raiz,
            "entries": entradas,
            "truncated": len(entradas) >= limite,
        }

    return list_dir


def create_search_text(policy: WorkspacePolicy):
    def search_text(
        path: str = ".",
        pattern: str = "",
        max_matches: int = 100,
        case_sensitive: bool = False,
    ) -> Dict[str, Any]:
        if type(pattern) is not str or not pattern or len(pattern) > _MAX_PATTERN:
            raise ValueError("pattern invalido")
        if type(max_matches) is not bool and isinstance(max_matches, int):
            limite = max(1, min(max_matches, _MAX_MATCHES))
        else:
            raise TypeError("max_matches deve ser inteiro")
        if type(case_sensitive) is not bool:
            raise TypeError("case_sensitive deve ser booleano")
        raiz = _ensure_safe(policy, path, want_dir=True)
        agulha = pattern if case_sensitive else pattern.lower()
        matches: List[Dict[str, Any]] = []
        arquivos_lidos = 0
        for atual, dirs, files in os.walk(raiz):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".git"))
            for nome in sorted(files):
                if len(matches) >= limite:
                    return {
                        "path": raiz,
                        "pattern": pattern,
                        "matches": matches,
                        "truncated": True,
                        "files_scanned": arquivos_lidos,
                    }
                completo = os.path.join(atual, nome)
                try:
                    validacao = policy.validate_read(completo)
                    if validacao.status != SAFE:
                        continue
                    resolvido = validacao.resolved or completo
                    info = os.lstat(resolvido)
                    if not stat.S_ISREG(info.st_mode):
                        continue
                    if getattr(info, "st_size", 0) > _MAX_FILE_BYTES:
                        continue
                    with open(resolvido, "rb") as arquivo:
                        amostra = arquivo.read(_MAX_FILE_BYTES)
                    if b"\x00" in amostra:
                        continue
                    texto = amostra.decode("utf-8", errors="replace")
                except Exception:
                    continue
                arquivos_lidos += 1
                for numero, linha in enumerate(texto.splitlines(), start=1):
                    alvo = linha if case_sensitive else linha.lower()
                    if agulha in alvo:
                        matches.append(
                            {
                                "path": resolvido,
                                "line": numero,
                                "text": linha[:400],
                            }
                        )
                        if len(matches) >= limite:
                            break
        return {
            "path": raiz,
            "pattern": pattern,
            "matches": matches,
            "truncated": False,
            "files_scanned": arquivos_lidos,
        }

    return search_text
