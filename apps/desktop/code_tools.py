"""Ferramentas WRITE/EXECUTE do modo Codar (P10/P3).

Estas ferramentas so sao registradas quando o aplicativo e iniciado com
``--code`` (ou ``code_enabled=True`` na configuracao). O objetivo e dar ao
usuario um console de tarefas no PC, no estilo Codex/Cowork/OpenCode:

- ``write_file``  cria/substitui arquivo de texto dentro do workspace;
- ``make_dir``    cria diretorio dentro do workspace;
- ``run_command`` executa um comando com ``cwd`` no workspace.

Limites tecnicos (nao substituem o Policy Engine):

- caminhos sempre validados por ``WorkspacePolicy`` antes do acesso real;
- escrita apenas em arquivo regular, sem links/reparse points;
- comando com timeout, saida limitada e processo encerrado em arvore;
- conteudo e comando chegam em Base64 URL-safe para nao colidir com a
  inspecao de argumentos que trata strings como possiveis caminhos.

Toda chamada continua passando por ``AgentCore`` -> ``PolicyEngine`` ->
auditoria persistente. O nivel AVANCADO permite EXECUTE; DESTRUCTIVE continua
negado sem aprovacao.
"""
from __future__ import annotations

import base64
import locale
import os
import shutil
import stat
import subprocess
import tempfile
import time
from typing import Any, Dict, Optional, Tuple

from contracts import Risk, ToolSpec
from security import SAFE, WorkspacePolicy


WRITE_FILE = ToolSpec(
    "write_file",
    "codigo",
    "Cria ou substitui um arquivo de texto dentro do workspace",
    Risk.WRITE,
)
MAKE_DIR = ToolSpec(
    "make_dir",
    "codigo",
    "Cria um diretorio dentro do workspace",
    Risk.WRITE,
)
RUN_COMMAND = ToolSpec(
    "run_command",
    "codigo",
    "Executa um comando com cwd no workspace, timeout e saida limitada",
    Risk.EXECUTE,
)

_MAX_CONTENT_BYTES = 1_000_000
_MAX_COMMAND_CHARS = 16_000
_MAX_OUTPUT_BYTES = 200_000
_MAX_TIMEOUT_SECONDS = 300.0
_DEFAULT_TIMEOUT_SECONDS = 90.0
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_CREATE_NO_WINDOW = 0x0800_0000


def _decode_base64(valor: Any, campo: str) -> str:
    if type(valor) is not str or not valor.strip():
        raise ValueError(f"{campo} invalido: vazio")
    texto = valor.strip()
    padding = "=" * (-len(texto) % 4)
    try:
        bruto = base64.urlsafe_b64decode(texto + padding)
    except Exception as exc:
        raise ValueError(f"{campo} invalido: base64") from exc
    try:
        return bruto.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{campo} invalido: nao e UTF-8") from exc


def _is_reparse(info: os.stat_result) -> bool:
    attrs = getattr(info, "st_file_attributes", 0) or 0
    return bool(attrs & _REPARSE_POINT)


def _ensure_directory(policy: WorkspacePolicy, alvo: str) -> str:
    """Valida o ancestral existente e cria os niveis novos (mkdir -p)."""
    if type(alvo) is not str or not alvo.strip():
        raise ValueError("diretorio invalido")
    alvo_abs = os.path.abspath(alvo)
    atual = alvo_abs
    while not os.path.lexists(atual):
        pai = os.path.dirname(atual)
        if pai == atual:
            raise PermissionError("caminho sem ancestral valido")
        atual = pai
    validacao = policy.validate_read(atual)
    if validacao.status != SAFE:
        raise PermissionError(f"diretorio negado: {validacao.reason}")
    resolvido = validacao.resolved or os.path.abspath(atual)
    info = os.lstat(resolvido)
    if stat.S_ISLNK(info.st_mode) or _is_reparse(info):
        raise PermissionError("link/reparse point nao permitido")
    if not stat.S_ISDIR(info.st_mode):
        raise PermissionError("ancestral nao e diretorio")
    raiz = policy.roots[0]
    try:
        contido = os.path.commonpath(
            [os.path.normcase(alvo_abs), os.path.normcase(raiz)]
        ) == os.path.normcase(raiz)
    except (ValueError, OSError):
        contido = False
    if not contido:
        raise PermissionError("caminho fora do workspace")
    os.makedirs(alvo_abs, exist_ok=True)
    return alvo_abs


def _parent_safe(policy: WorkspacePolicy, alvo: str) -> str:
    pai = os.path.dirname(alvo) or os.path.abspath(os.sep)
    return _ensure_directory(policy, pai)


def _target_for_write(
    policy: WorkspacePolicy, caminho: Any
) -> Tuple[str, str, bool]:
    if type(caminho) is not str or not caminho.strip():
        raise ValueError("path invalido")
    # Cria os pais ausentes de forma validada; depois valida o destino final.
    _ensure_directory(policy, os.path.dirname(os.path.abspath(caminho)))
    validacao = policy.validate_write(caminho)
    if validacao.status != SAFE:
        raise PermissionError(f"caminho negado: {validacao.reason}")
    alvo = validacao.resolved or os.path.abspath(caminho)
    pai = _parent_safe(policy, alvo)
    existe = os.path.lexists(alvo)
    if existe:
        info = os.lstat(alvo)
        if stat.S_ISLNK(info.st_mode) or _is_reparse(info):
            raise PermissionError("link/reparse point nao permitido")
        if not stat.S_ISREG(info.st_mode):
            raise PermissionError("destino nao e arquivo regular")
    return alvo, pai, existe


def create_write_file(policy: WorkspacePolicy):
    """Cria ``write_file`` confinado ao workspace."""

    def write_file(
        path: str,
        content_b64: str = "",
        append: bool = False,
    ) -> Dict[str, Any]:
        if type(append) is not bool:
            raise TypeError("append deve ser booleano")
        conteudo = _decode_base64(content_b64, "content_b64")
        dados = conteudo.encode("utf-8")
        if len(dados) > _MAX_CONTENT_BYTES:
            raise ValueError(
                f"conteudo grande demais ({len(dados)} bytes; limite "
                f"{_MAX_CONTENT_BYTES})"
            )
        alvo, pai, existia = _target_for_write(policy, path)
        if append and existia:
            with open(alvo, "ab") as arquivo:
                arquivo.write(dados)
                arquivo.flush()
                os.fsync(arquivo.fileno())
        else:
            handle, temporario = tempfile.mkstemp(
                prefix=".mauxsi-write-", suffix=".tmp", dir=pai
            )
            try:
                with os.fdopen(handle, "wb") as arquivo:
                    arquivo.write(dados)
                    arquivo.flush()
                    os.fsync(arquivo.fileno())
                os.replace(temporario, alvo)
            finally:
                if os.path.exists(temporario):
                    try:
                        os.remove(temporario)
                    except OSError:
                        pass
        return {
            "path": alvo,
            "bytes": len(dados),
            "created": not existia,
            "append": bool(append and existia),
        }

    return write_file


def create_make_dir(policy: WorkspacePolicy):
    """Cria ``make_dir`` confinado ao workspace (equivalente a ``mkdir -p``)."""

    def make_dir(path: str) -> Dict[str, Any]:
        if type(path) is not str or not path.strip():
            raise ValueError("path invalido")
        alvo = os.path.abspath(path)
        existia = os.path.isdir(alvo)
        _ensure_directory(policy, alvo)
        return {"path": alvo, "created": not existia}

    return make_dir


def _kill_tree(processo: subprocess.Popen) -> None:
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(processo.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                creationflags=_CREATE_NO_WINDOW,
            )
        except Exception:
            pass
    try:
        processo.kill()
    except Exception:
        pass


def _read_limited(caminho: str) -> str:
    try:
        tamanho = os.path.getsize(caminho)
        with open(caminho, "rb") as arquivo:
            dados = arquivo.read(_MAX_OUTPUT_BYTES + 1)
    except OSError:
        return ""
    cortado = len(dados) > _MAX_OUTPUT_BYTES
    if cortado:
        dados = dados[:_MAX_OUTPUT_BYTES]
    try:
        texto = dados.decode("utf-8")
    except UnicodeDecodeError:
        try:
            texto = dados.decode(locale.getpreferredencoding(False))
        except (UnicodeDecodeError, LookupError):
            texto = dados.decode("cp1252", errors="replace")
    if cortado:
        texto += f"\n... [saida truncada em {_MAX_OUTPUT_BYTES} bytes]"
    if tamanho > _MAX_OUTPUT_BYTES and not cortado:
        texto += f"\n... [saida truncada; total {tamanho} bytes]"
    return texto


def _powershell_path() -> str:
    raiz = os.environ.get("SystemRoot") or r"C:\Windows"
    candidato = os.path.join(
        raiz, "System32", "WindowsPowerShell", "v1.0", "powershell.exe"
    )
    if os.path.isfile(candidato):
        return candidato
    return shutil.which("powershell") or "powershell"


def _argv(tmpdir: str, comando: str) -> list:
    if os.name == "nt":
        script = os.path.join(tmpdir, "comando.ps1")
        with open(script, "w", encoding="utf-8-sig", newline="\n") as arquivo:
            arquivo.write("$ProgressPreference = 'SilentlyContinue'\n")
            arquivo.write(
                "$OutputEncoding = [Console]::OutputEncoding = "
                "[Text.UTF8Encoding]::new($false)\n"
            )
            arquivo.write(comando)
            arquivo.write("\n")
        return [
            _powershell_path(),
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            script,
        ]
    script = os.path.join(tmpdir, "comando.sh")
    with open(script, "w", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(comando)
        arquivo.write("\n")
    return ["/bin/sh", script]


def create_run_command(policy: WorkspacePolicy, workspace: str):
    """Cria ``run_command`` com cwd validado, timeout e saida limitada."""

    raiz = os.path.abspath(workspace)

    def run_command(
        command_b64: str = "",
        cwd: Optional[str] = None,
        timeout_seconds: float = _DEFAULT_TIMEOUT_SECONDS,
    ) -> Dict[str, Any]:
        comando = _decode_base64(command_b64, "command_b64")
        if "\x00" in comando:
            raise ValueError("comando contem NUL")
        if len(comando) > _MAX_COMMAND_CHARS:
            raise ValueError("comando grande demais")
        if type(timeout_seconds) is bool or not isinstance(
            timeout_seconds, (int, float)
        ):
            raise TypeError("timeout_seconds deve ser numerico")
        timeout = float(timeout_seconds)
        if timeout <= 0:
            raise ValueError("timeout_seconds deve ser positivo")
        timeout = min(timeout, _MAX_TIMEOUT_SECONDS)

        alvo_cwd = cwd or raiz
        if type(alvo_cwd) is not str or not alvo_cwd.strip():
            raise ValueError("cwd invalido")
        validacao = policy.validate_read(alvo_cwd)
        if validacao.status != SAFE:
            raise PermissionError(f"cwd negado: {validacao.reason}")
        cwd_resolvido = validacao.resolved or os.path.abspath(alvo_cwd)
        info = os.lstat(cwd_resolvido)
        if stat.S_ISLNK(info.st_mode) or _is_reparse(info):
            raise PermissionError("cwd com link/reparse point nao permitido")
        if not stat.S_ISDIR(info.st_mode):
            raise PermissionError("cwd nao e diretorio")

        ambiente = os.environ.copy()
        ambiente.pop("MAUXSI_BRIDGE_TOKEN", None)
        ambiente["MAUXSI_WORKSPACE"] = raiz
        ambiente["PYTHONIOENCODING"] = "utf-8"
        ambiente["PYTHONUTF8"] = "1"

        tmpdir = tempfile.mkdtemp(prefix="mauxsi-cmd-")
        saida = os.path.join(tmpdir, "stdout.bin")
        erro = os.path.join(tmpdir, "stderr.bin")
        inicio = time.monotonic()
        codigo = -1
        estourou = False
        try:
            argv = _argv(tmpdir, comando)
            flags = _CREATE_NO_WINDOW if os.name == "nt" else 0
            with open(saida, "wb") as out, open(erro, "wb") as err:
                processo = subprocess.Popen(
                    argv,
                    cwd=cwd_resolvido,
                    stdin=subprocess.DEVNULL,
                    stdout=out,
                    stderr=err,
                    env=ambiente,
                    creationflags=flags,
                )
                try:
                    codigo = processo.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    estourou = True
                    _kill_tree(processo)
                    try:
                        codigo = processo.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        codigo = -1
            duracao = int((time.monotonic() - inicio) * 1000)
            return {
                "command": comando,
                "cwd": cwd_resolvido,
                "exit_code": int(codigo),
                "stdout": _read_limited(saida),
                "stderr": _read_limited(erro),
                "duration_ms": duracao,
                "timed_out": estourou,
                "timeout_seconds": timeout,
            }
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    return run_command
