#!/usr/bin/env python3
"""Ferramenta ``run_command`` do núcleo (Fase C2.2).

Roda um comando no shell do Termux com:

- **timeout** (padrão 30 s, máximo 300 s);
- **limite de saída** (padrão 64 KB, somando stdout e stderr);
- **diretório de trabalho restrito** a HOME/TMPDIR/PREFIX/armazenamento
  compartilhado (e nunca em caminho protegido);
- **ambiente saneado**: variáveis de token/chave/segredo não são herdadas.

Importante: isto **não é um sandbox**. A restrição de ``cwd`` e do ambiente
evita acidente, mas o shell continua com os mesmos poderes do usuário do
Termux. Por isso o risco é EXECUTE e o Policy Engine pede aprovação no nível
Assistido.

Uso:
    from command_tool import RunCommand, register
    register(registry)
"""
import os
import shutil
import signal
import subprocess
import sys
import threading
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_PACKAGES = os.path.join(os.path.dirname(os.path.dirname(_HERE)), "packages")
if _PACKAGES not in sys.path:
    sys.path.insert(0, _PACKAGES)

from contracts import Risk, ToolSpec  # noqa: E402
from security import is_protected  # noqa: E402

CATEGORY = "terminal"
DEFAULT_TIMEOUT = 30
MAX_TIMEOUT = 300
DEFAULT_MAX_OUTPUT = 64_000
MAX_OUTPUT = 10_000_000
MAX_COMMAND_CHARS = 10_000

# Só o necessário para o shell funcionar; nada de TOKEN/KEY/SECRET.
_ALLOWED_ENV = {
    "PATH", "HOME", "TMPDIR", "PREFIX", "LANG", "LC_ALL", "LC_CTYPE", "TERM",
    "SHELL", "USER", "LOGNAME", "TMP", "TEMP", "SYSTEMROOT", "COMSPEC",
    "PATHEXT", "WINDIR", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
    "PROGRAMDATA", "PROGRAMFILES", "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE",
}


def _abs(path):
    return os.path.abspath(os.path.expanduser(str(path)))


def _norm(path):
    try:
        value = os.path.realpath(_abs(path))
    except OSError:
        value = _abs(path)
    return os.path.normcase(value).replace("\\", "/")


def _allowed_roots():
    roots = []
    for var in ("HOME", "USERPROFILE", "TMPDIR", "TEMP", "TMP", "PREFIX"):
        value = os.environ.get(var)
        if value:
            roots.append(_norm(value).rstrip("/"))
    home = os.path.expanduser("~")
    if home and home != "~":
        roots.append(_norm(home).rstrip("/"))
    shared = "/storage/emulated/0"
    if os.path.isdir(shared):
        roots.append(_norm(shared).rstrip("/"))
    return tuple(dict.fromkeys(r for r in roots if r))


def _safe_env():
    allowed = _ALLOWED_ENV
    env = {}
    for key, value in os.environ.items():
        if key.upper() in allowed:
            env[key] = value
    return env


def _shell_argv():
    if os.name == "nt":
        return [os.environ.get("COMSPEC") or "cmd.exe", "/c"]
    shell = os.environ.get("SHELL")
    if not shell or not os.path.exists(shell):
        shell = shutil.which("sh") or "/bin/sh"
    return [shell, "-c"]


def _spawn_argv(command):
    """No Windows precisa ser uma string: cmd.exe não entende aspas escapadas.

    O par ``/d /s /c "..."`` preserva as aspas internas do comando. Sem o
    ``/s``, o cmd remove a primeira e a última aspas e quebra caminhos com
    espaço (foi o que aconteceu com ``"C:\\...\\python.exe" -c ...``).
    """
    if os.name == "nt":
        comspec = os.environ.get("COMSPEC") or "cmd.exe"
        return '%s /d /s /c "%s"' % (comspec, command)
    return _shell_argv() + [command]


def _kill(proc):
    """Mata o processo e, quando possível, o grupo inteiro."""
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
            )
            return
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            proc.kill()
        except OSError:
            pass
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        try:
            proc.kill()
        except OSError:
            pass


class _Budget:
    """Limite compartilhado entre stdout e stderr."""

    def __init__(self, limit):
        self.limit = limit
        self.left = limit
        self.seen = 0
        self.lock = threading.Lock()

    def consume(self, chunk):
        with self.lock:
            self.seen += len(chunk)
            if self.left <= 0:
                return b"", self.seen > self.limit
            part = chunk[: self.left]
            self.left -= len(part)
            return part, self.seen > self.limit


def _read_stream(stream, sink, budget, event):
    try:
        while True:
            chunk = stream.read(4096)
            if not chunk:
                return
            part, over = budget.consume(chunk)
            if part:
                sink.append(part)
            if over:
                event.set()
                return
    finally:
        try:
            stream.close()
        except OSError:
            pass


class RunCommand:
    def __init__(self, timeout=DEFAULT_TIMEOUT, max_output_bytes=DEFAULT_MAX_OUTPUT,
                 allowed_roots=None):
        self.timeout = timeout
        self.max_output_bytes = max_output_bytes
        self.allowed_roots = tuple(allowed_roots) if allowed_roots else None

    def _resolve_cwd(self, cwd):
        default = os.environ.get("HOME") or os.path.expanduser("~") or os.getcwd()
        target = _abs(cwd or default)
        if is_protected(target):
            raise PermissionError("diretório de trabalho protegido: %s" % target)
        if not os.path.isdir(target):
            raise NotADirectoryError("diretório de trabalho não existe: %s" % target)
        roots = self.allowed_roots or _allowed_roots()
        normalized = _norm(target)
        if not any(normalized == r or normalized.startswith(r + "/") for r in roots):
            raise PermissionError(
                "diretório de trabalho fora das pastas permitidas: %s" % target
            )
        return target

    def _resolve_limits(self, timeout, max_output_bytes):
        seconds = DEFAULT_TIMEOUT if timeout is None else int(timeout)
        if seconds < 1:
            raise ValueError("timeout precisa ser >= 1 segundo")
        if seconds > MAX_TIMEOUT:
            raise ValueError("timeout máximo: %d segundos" % MAX_TIMEOUT)
        limit = DEFAULT_MAX_OUTPUT if max_output_bytes is None else int(max_output_bytes)
        if limit < 1:
            raise ValueError("max_output_bytes precisa ser >= 1")
        if limit > MAX_OUTPUT:
            raise ValueError("max_output_bytes máximo: %d" % MAX_OUTPUT)
        return seconds, limit

    def run_command(self, command, cwd=None, timeout=None, max_output_bytes=None):
        if not isinstance(command, str) or not command.strip():
            raise ValueError("command precisa ser texto não vazio")
        if len(command) > MAX_COMMAND_CHARS:
            raise ValueError("command longo demais (limite %d caracteres)" % MAX_COMMAND_CHARS)
        seconds, limit = self._resolve_limits(timeout, max_output_bytes)
        workdir = self._resolve_cwd(cwd)

        argv = _spawn_argv(command)
        options = {
            "cwd": workdir,
            "env": _safe_env(),
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
        }
        if os.name == "nt":
            options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            options["start_new_session"] = True

        started = time.monotonic()
        proc = subprocess.Popen(argv, **options)
        budget = _Budget(limit)
        truncated = threading.Event()
        out, err = [], []
        readers = [
            threading.Thread(
                target=_read_stream,
                args=(proc.stdout, out, budget, truncated),
                daemon=True,
            ),
            threading.Thread(
                target=_read_stream,
                args=(proc.stderr, err, budget, truncated),
                daemon=True,
            ),
        ]
        for reader in readers:
            reader.start()

        timed_out = False
        deadline = started + seconds
        while proc.poll() is None:
            if truncated.is_set():
                _kill(proc)
                break
            if time.monotonic() >= deadline:
                timed_out = True
                _kill(proc)
                break
            time.sleep(0.05)

        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _kill(proc)
            proc.wait()
        for reader in readers:
            reader.join(timeout=2)

        stdout = b"".join(out).decode("utf-8", "replace")
        stderr = b"".join(err).decode("utf-8", "replace")
        duration_ms = int((time.monotonic() - started) * 1000)

        if timed_out:
            tail = stdout.strip()[-300:]
            detail = ("; saída parcial: " + tail) if tail else ""
            raise TimeoutError(
                "comando excedeu %d s e foi interrompido%s" % (seconds, detail)
            )

        return {
            "command": command,
            "cwd": workdir,
            "exit_code": proc.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "truncated": truncated.is_set(),
            "duration_ms": duration_ms,
        }


RUN_COMMAND = ToolSpec(
    "run_command",
    CATEGORY,
    "Executa um comando no shell, com timeout, limite de saída e pasta restrita",
    Risk.EXECUTE,
)


def register(registry, **options):
    runner = RunCommand(**options)
    registry.register(RUN_COMMAND, runner.run_command)
    return registry


def main(argv):
    import json
    print(json.dumps(
        {"name": RUN_COMMAND.name, "risk": RUN_COMMAND.risk.name,
         "description": RUN_COMMAND.description},
        ensure_ascii=False,
        indent=2,
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
