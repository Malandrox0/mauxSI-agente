# FERRAMENTAS DO NÚCLEO — arquivos e terminal (Fase C2)

**Data:** 08/12/2026
**Arquivos:** `runtimes/android/file_tools.py`, `runtimes/android/command_tool.py`,
`runtimes/android/runtime_tools.py`
**Testes:** 22 (arquivos) + 17 (terminal) em `tests/cell/`
**Status:** C2 completa no PC e **validada no Termux em 08/12/2026** (39 testes +
ensaio real, incluindo `run_command`).
**Escopo:** só `runtimes/android`, `tests/cell` e `docs/cell`. Nenhuma alteração
em `packages/*` — o contrato e o Policy Engine continuam os da equipe PC.

---

## 1. O que está pronto

| Ferramenta | Risco | Faz | Desfazer |
|---|---|---|---|
| `read_file` | READ | lê texto (UTF-8, tolerante a bytes inválidos), com `max_bytes` | — |
| `list_dir` | READ | lista nome, tipo (`file`/`dir`/`link`), tamanho e mtime | — |
| `search_text` | READ | procura texto (literal ou regex) por pasta, com filtro `include` | — |
| `trash_list` | READ | mostra o que está guardado na lixeira | — |
| `write_file` | WRITE | escrita atômica (tmp + `os.replace`), cria pastas-pai | sim |
| `make_dir` | WRITE | cria pasta (com `parents`) | — |
| `copy` | WRITE | copia arquivo/pasta; não sobrescreve por padrão | backup do destino |
| `move` | WRITE | move/renomeia; não sobrescreve por padrão | sim |
| `delete` | DESTRUCTIVE | move para a lixeira do agente | sim |
| `undo` | DESTRUCTIVE | restaura uma entrada da lixeira | — |
| `run_command` | EXECUTE | roda comando no shell com timeout, limite de saída e cwd restrito | — |

Todos os riscos passam pelo `PolicyEngine` (`packages/security`). No nível
**Assistido**, `delete`/`undo` e `run_command` pedem aprovação e, sem aprovador,
são **negados**. No **Observador**, escrita e execução são negadas; no
**Avançado**, execução é permitida.

## 2. Duas camadas de proteção

1. **Policy Engine:** matriz nível × risco, mais bloqueio de caminhos protegidos
   em `args["path"]`.
2. **Guarda própria das ferramentas:** confere `is_protected()` em **todos** os
   caminhos. Isso cobre `move`/`copy`, que usam `src`/`dst`, e o `cwd` do
   `run_command`, que passariam batido pela checagem que só olha `path`.

Além disso, `delete` recusa apagar raízes do ambiente: `HOME` (inclusive
`~` quando a variável não existe), `PREFIX`, `TMPDIR`, a própria lixeira e
qualquer pasta que contenha essas raízes.

## 3. Lixeira e desfazer (`~/.mauxsi/trash`)

Layout:

```text
~/.mauxsi/trash/
  <id>/meta.json      # original, tipo, existia?, data, sha256 do que foi escrito
  <id>/payload        # cópia (ou o próprio item, no caso de delete)
```

Comportamento por operação:

- **`delete`** move o item para a lixeira. Nada é apagado de verdade nessa
  camada. `undo` devolve ao caminho original.
- **`write_file` sobrescrevendo** guarda uma cópia do conteúdo anterior. `undo`
  restaura o anterior e **guarda o atual** em outra entrada, para não perder
  trabalho feito depois.
- **`write_file` criando** registra o sha256 do que foi escrito. `undo` só apaga
  se o arquivo ainda for idêntico; se foi editado depois, recusa e pede
  `force=True`.
- **`move`** registra origem e destino. `undo` traz de volta; se a origem já
  estiver ocupada, recusa (ou guarda a ocupante com `force=True`).
- **`copy`** não tem undo próprio (copiar não destrói). Se sobrescreveu o
  destino, retorna o id do backup para restaurar.

Entradas da lixeira são removidas depois de um `undo` bem-sucedido. Não há
expurgo automático — isso fica para quando houver uma tela de lixeira no app.

## 4. `run_command` (C2.2)

Assinatura:

```python
run_command(command, cwd=None, timeout=None, max_output_bytes=None)
```

Limites e regras:

| Item | Padrão | Máximo |
|---|---|---|
| `timeout` | 30 s | 300 s |
| saída (stdout + stderr juntos) | 64 KB | 10 MB |
| tamanho do comando | — | 10.000 caracteres |
| `cwd` | `HOME` | só `HOME`/`USERPROFILE`/`TMPDIR`/`TEMP`/`TMP`/`PREFIX`/`/storage/emulated/0` |

- **Timeout** mata o processo e o grupo (POSIX) ou a árvore (`taskkill /T`);
  o resultado vira erro com a saída parcial.
- **Limite de saída** interrompe o comando e devolve `truncated: true`.
- **Ambiente saneado:** o comando **não herda** `*_TOKEN`, `*_KEY`, `*_SECRET`,
  `GITHUB_TOKEN` etc. Só passa PATH, HOME, TMPDIR, PREFIX, LANG, TERM, SHELL e
  equivalentes do Windows.
- **Código de saída diferente de zero não é erro da ferramenta:** o resultado
  traz `exit_code` e o agente decide o que fazer.
- **Não é um sandbox.** A restrição de `cwd` e o ambiente saneado evitam
  acidente, mas o shell tem os mesmos poderes do usuário do Termux. Por isso o
  risco é EXECUTE.

Resultado:

```python
{command, cwd, exit_code, stdout, stderr, truncated, duration_ms}
```

## 5. Detalhes que evitam surpresa

- `write_file` grava em arquivo temporário no mesmo diretório e faz
  `os.replace`: uma queda no meio da escrita não deixa o original pela metade.
- `search_text` ignora `.git`, `node_modules`, `__pycache__`, `.venv` e `venv`;
  pula arquivos com byte nulo nos primeiros 4 KB (binários) e limita o tamanho
  lido por arquivo (`max_file_bytes`, padrão 2 MB).
- O resultado de `search_text` é estruturado:
  `{pattern, root, matches:[{path,line,text}], files_scanned, truncated}`.
- `list_dir` usa `lstat`: symlink aparece como `link`, sem seguir o alvo.
- `copy`/`move` aceitam um diretório como destino e copiam/movem **para dentro**
  dele, como o `cp`/`mv` do shell.
- No Windows, `run_command` monta `cmd /d /s /c "..."`; sem o `/s`, o `cmd`
  remove a primeira e a última aspas e quebra caminhos com espaço.

## 6. Como usar

```python
import sys
sys.path.insert(0, "packages")
sys.path.insert(0, "runtimes/android")

from contracts import Autonomy, ToolCall
from agent_core import AgentCore
from security import PolicyEngine
from runtime_tools import build_registry   # arquivos + run_command

core = AgentCore(
    build_registry(),
    PolicyEngine(Autonomy.ASSISTIDO),
    approver=lambda spec, call: True,   # no app: diálogo de confirmação
)
print(core.run_tool(ToolCall("read_file", {"path": "~/nota.txt"})).output)
print(core.run_tool(ToolCall("delete", {"path": "~/nota.txt"})).output)
print(core.run_tool(ToolCall("run_command", {"command": "python3 --version"})).output)
```

No Termux, para ver as ferramentas declaradas:

```bash
python3 runtimes/android/file_tools.py --tools
python3 runtimes/android/command_tool.py
```

## 7. Testes

No PC:

```bash
python tests/cell/test_file_tools.py       # 22
python tests/cell/test_command_tool.py     # 17
python tests/test_core.py                  # 9
python tests/test_capabilities.py          # 4
```

Os 22 primeiros cobrem leitura/limite, listagem, busca (inclusive binário e
`include`), escrita atômica, undo de criação e de sobrescrita, recusa de undo
após edição, permissão negada no Assistido, aprovação explícita, caminho
protegido no nível Total, backup de `move` com sobrescrita, `copy` de arquivo e
pasta, e proteção da própria lixeira.

Os 17 de terminal cobrem `echo`, código de saída, stderr separado, `cwd`
explícito e padrão, timeout real, limite de saída, ambiente sem token, recusa de
`cwd` protegido/fora das raízes, comando vazio/longo, timeout acima do máximo,
negação no Observador, aprovação no Assistido e risco EXECUTE.

### No Termux, sem git

O `git` não funciona quando `github.com` está bloqueado na rede, mas
`raw.githubusercontent.com` funciona. O script baixa só os arquivos necessários,
roda os **39 testes** e faz um ensaio real dentro da HOME do Termux:

```bash
# 1. baixar o próprio script (curl costuma falhar no DNS; python3 acerta)
python3 - <<'PY'
import urllib.request
url = ("https://raw.githubusercontent.com/Malandrox0/mauxSI-agente/"
       "refs/heads/cell/import-apk-v0/runtimes/android/smoke_c2.sh")
open("smoke_c2.sh", "wb").write(urllib.request.urlopen(url, timeout=30).read())
PY

# 2. rodar
bash smoke_c2.sh
```

O ensaio confere, no aparelho: escrita/leitura/busca na HOME, `delete` indo
para a lixeira, `undo` restaurando, caminho de outro app negado, `delete` da
própria HOME recusado, `run_command` executando e `cwd="/"` recusado. Termina
com `SMOKE C2: OK`.

**Resultado de 08/12/2026 (aparelho do usuário):** 22 testes de arquivo + 17 de
terminal OK no Termux; ensaio real OK em tudo, incluindo
`protegido /data/data/com.outro.app: True`, a recusa de apagar a HOME,
`run_command executa` e `run_command recusa cwd /`.

## 8. Depois da C2

- **Integrar no app:** a aba **Operar** ainda é placeholder. As ferramentas já
  existem no núcleo; falta o diálogo de aprovação e a tela de resultados.
- **Tela de lixeira/undo** no app (hoje só pela API do núcleo).
- **Expurgo de lixeira** por idade ou tamanho.
- **C3:** modelos locais (llama.cpp/GGUF) — próximo bloco do roadmap.
