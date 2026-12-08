#!/usr/bin/env bash
# Teste de fumaça da Fase C2 no Termux, sem depender de git.
#
# Baixa o núcleo mínimo (contratos, segurança, registry, ferramentas C2) e os
# testes de raw.githubusercontent.com, roda os 22 testes e faz um ensaio real
# com a lixeira dentro da HOME do Termux.
#
# Uso:
#   MAUXSI_REF=cell/import-apk-v0 bash smoke_c2.sh
#
# Variáveis:
#   MAUXSI_REF      branch/tag (padrão: cell/import-apk-v0)
#   MAUXSI_REPO     dono/repositório (padrão: Malandrox0/mauxSI-agente)
#   MAUXSI_C2_DIR   pasta de trabalho (padrão: ~/mauxsi-c2)
set -euo pipefail

REF="${MAUXSI_REF:-cell/import-apk-v0}"
REPO="${MAUXSI_REPO:-Malandrox0/mauxSI-agente}"
DEST="${MAUXSI_C2_DIR:-$HOME/mauxsi-c2}"

FILES=(
  "packages/contracts/__init__.py"
  "packages/security/__init__.py"
  "packages/tools/__init__.py"
  "packages/agent_core/__init__.py"
  "runtimes/android/file_tools.py"
  "runtimes/android/command_tool.py"
  "runtimes/android/runtime_tools.py"
  "tests/cell/test_file_tools.py"
  "tests/cell/test_command_tool.py"
)

echo "• origem: $REPO @ $REF"
echo "• destino: $DEST"
mkdir -p "$DEST"

# python3 resolve DNS melhor que curl nesta rede; baixa com 4 tentativas.
python3 - "$REPO" "$REF" "$DEST" "${FILES[@]}" <<'PY'
import os, sys, time, urllib.request

repo, ref, dest = sys.argv[1], sys.argv[2], sys.argv[3]
files = sys.argv[4:]
base = "https://raw.githubusercontent.com/%s/refs/heads/%s/" % (repo, ref)

for rel in files:
    out = os.path.join(dest, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    url = base + rel + "?t=%d" % int(time.time())
    error = None
    for attempt in range(1, 5):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "mauxsi-smoke", "Cache-Control": "no-cache"},
            )
            data = urllib.request.urlopen(req, timeout=30).read()
            with open(out, "wb") as f:
                f.write(data)
            print("  ok  %-45s %6d B" % (rel, len(data)))
            break
        except Exception as ex:  # rede instável: tenta de novo
            error = ex
            time.sleep(2 * attempt)
    else:
        print("  FALHOU %s: %s" % (rel, error))
        sys.exit(1)
PY

cd "$DEST"

echo
echo "== testes unitários =="
python3 tests/cell/test_file_tools.py
python3 tests/cell/test_command_tool.py

echo
echo "== ensaio real no Termux =="
python3 - <<'PY'
import os, shutil, sys, tempfile

sys.path.insert(0, "packages")
sys.path.insert(0, "runtimes/android")

from agent_core import AgentCore
from contracts import Autonomy, ToolCall
from file_tools import Trash
from runtime_tools import build_registry
from security import PolicyEngine, is_protected

prefix = os.environ.get("PREFIX", "")
if not prefix.startswith("/data/data/com.termux"):
    print("AVISO: PREFIX=%r não parece Termux; o teste roda, mas não prova o Android." % prefix)

home = os.path.expanduser("~")
box = tempfile.mkdtemp(prefix="mauxsi-c2-", dir=home)
nota = os.path.join(box, "nota.txt")
core = AgentCore(build_registry(Trash(os.path.join(box, ".trash"))), PolicyEngine(Autonomy.TOTAL))
failures = []

def call(tool, **args):
    return core.run_tool(ToolCall(tool, args))

def check(name, condition, detail=""):
    print(("  ok     " if condition else "  FALHOU ") + name + ((" — " + str(detail)) if detail else ""))
    if not condition:
        failures.append(name)

def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

print("  HOME:       %s" % home)
print("  TMPDIR:     %s" % os.environ.get("TMPDIR", "?"))
print("  armazenamento compartilhado: %s" % ("visível" if os.path.isdir("/storage/emulated/0") else "não visível"))
print("  protegido /data/data/com.outro.app: %s" % is_protected("/data/data/com.outro.app/files/x"))

r = call("write_file", path=nota, content="linha 1\nlinha 2\n")
check("write_file cria na HOME", r.ok and os.path.isfile(nota), r.error)
check("conteúdo gravado", r.ok and read(nota) == "linha 1\nlinha 2\n")

r = call("read_file", path=nota)
check("read_file devolve o texto", r.ok and r.output == "linha 1\nlinha 2\n", r.error)

r = call("search_text", pattern="linha 2", path=box)
check("search_text encontra a linha", r.ok and len(r.output["matches"]) == 1, r.error)

r = call("delete", path=nota)
check("delete move para a lixeira", r.ok and not os.path.exists(nota), r.error)
undo_id = r.output["undo"] if r.ok else ""

r = call("undo", entry=undo_id)
check("undo restaura o arquivo", r.ok and os.path.isfile(nota) and read(nota) == "linha 1\nlinha 2\n", r.error)

r = call("read_file", path="/data/data/com.outro.app/files/x")
check("caminho protegido negado", (not r.ok) and "protegido" in r.error, r.error)

r = call("delete", path=home)
check("delete da HOME recusado", (not r.ok) and "raiz do ambiente" in r.error, r.error)

r = call("run_command", command="echo smoke-c2")
check(
    "run_command executa",
    r.ok and r.output["exit_code"] == 0 and "smoke-c2" in r.output["stdout"],
    r.error,
)

r = call("run_command", command="echo oi", cwd="/")
check(
    "run_command recusa cwd /",
    (not r.ok) and "fora das pastas permitidas" in r.error,
    r.error,
)

shutil.rmtree(box, ignore_errors=True)

if failures:
    print("\nFALHAS: %s" % ", ".join(failures))
    sys.exit(1)
print("\nSMOKE C2: OK")
PY
