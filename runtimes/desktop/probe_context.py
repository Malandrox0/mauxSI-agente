"""Contexto de sondagem injetavel, usado para testes e execucao real."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Optional


@dataclass
class ProbeContext:
    """Todas as entradas do ambiente que os detectores podem consultar."""

    system_name: str
    release: str
    version: str
    machine: str
    platform_name: str
    python_version: str
    python_executable: str
    python_implementation: str
    cwd: str
    home: str
    workspace: Optional[str]
    detected_at: str
    probe_versions: bool
    which: Callable[[str], Optional[str]]
    exists: Callable[[str], bool]
    is_dir: Callable[[str], bool]
    is_symlink: Callable[[str], bool]
    readable: Callable[[str], bool]
    run_command: Callable[[List[str]], str]
    write_probe: Callable[[str], str]
    remove_file: Callable[[str], None]
    realpath: Callable[[str], str]
    lstat: Callable[[str], object]
    expandvars: Callable[[str], str]


def _decode_output(raw: bytes) -> str:
    if not raw:
        return ""
    texto = raw.decode("utf-8", errors="replace")
    if "\x00" in texto:
        texto = raw.decode("utf-16", errors="replace")
    return texto.strip()


def _make_run_command(timeout_seconds: float) -> Callable[[List[str]], str]:
    def run_command(argv: List[str]) -> str:
        # Nunca usa shell=True e nunca recebe texto do usuario: apenas argv fixo.
        concluido = subprocess.run(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
        if concluido.returncode != 0:
            detalhe = _decode_output(concluido.stderr) or "sem detalhes"
            raise RuntimeError(
                f"comando retornou {concluido.returncode}: {detalhe[:200]}"
            )
        return _decode_output(concluido.stdout)

    return run_command


def create_temp_probe(workspace: str) -> str:
    """Cria um unico arquivo temporario dentro do workspace autorizado."""
    nome: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=".mauxsi-probe-",
            suffix=".tmp",
            dir=workspace,
            delete=False,
        ) as arquivo:
            nome = arquivo.name
            arquivo.write("mauxsi-write-probe")
        return nome
    except Exception:
        if nome and os.path.exists(nome):
            try:
                os.unlink(nome)
            except OSError:
                pass
        raise


def _resolve_workspace(valor: Optional[str]) -> Optional[str]:
    bruto = valor if valor is not None else os.environ.get("MAUXSI_WORKSPACE")
    if not bruto:
        return None
    return os.path.abspath(os.path.expandvars(os.path.expanduser(str(bruto))))


def default_context(
    workspace: Optional[str] = None,
    probe_versions: bool = False,
    timeout_seconds: float = 5.0,
) -> ProbeContext:
    """Constroi o contexto com mecanismos reais e seguros do stdlib."""
    return ProbeContext(
        system_name=platform.system(),
        release=platform.release(),
        version=platform.version(),
        machine=platform.machine(),
        platform_name=platform.platform(),
        python_version=platform.python_version(),
        python_executable=sys.executable or "",
        python_implementation=platform.python_implementation(),
        cwd=os.getcwd(),
        home=str(Path.home()),
        workspace=_resolve_workspace(workspace),
        detected_at=datetime.now(timezone.utc).isoformat(),
        probe_versions=probe_versions,
        which=shutil.which,
        exists=os.path.exists,
        is_dir=os.path.isdir,
        is_symlink=os.path.islink,
        readable=lambda caminho: os.access(caminho, os.R_OK),
        run_command=_make_run_command(timeout_seconds),
        write_probe=create_temp_probe,
        remove_file=os.unlink,
        realpath=os.path.realpath,
        lstat=os.lstat,
        expandvars=os.path.expandvars,
    )
