# FERRAMENTAS DE ARQUIVOS (Fase C2)

**Data:** 07/12/2026
**Arquivo:** `runtimes/android/file_tools.py`
**Testes:** `tests/cell/test_file_tools.py` (22 casos)
**Escopo:** só `runtimes/android`, `tests/cell` e `docs/cell`. Nenhuma alteração em
`packages/*` — o contrato e o Policy Engine continuam os da equipe PC.

---

## 1. O que está pronto

| Ferramenta | Risco | Faz | Desfazer |
|---|---|---|---|
| `read_file` | READ | lê texto (UTF-8, tolerante a bytes inválidos), com `max_bytes` | — |
| `list_dir` | READ | lista nome, tipo (`file`/`dir`/`link`), tamanho e mtime | — |
| `search_text` | READ | procura texto (literal ou regex) por pasta, com filtro `include` | — |
| `write_file` | WRITE | escrita atômica (tmp + `os.replace`), cria pastas-pai | sim |
| `make_dir` | WRITE | cria pasta (com `parents`) | — |
| `copy` | WRITE | copia arquivo/pasta; não sobrescreve por padrão | backup do destino |
| `move` | WRITE | move/renomeia; não sobrescreve por padrão | sim |
| `delete` | DESTRUCTIVE | move para a lixeira do agente | sim |
| `undo` | DESTRUCTIVE | restaura uma entrada da lixeira | — |
| `trash_list` | READ | mostra o que está guardado | — |

Todos os riscos passam pelo `PolicyEngine` (`packages/security`). No nível
**Assistido**, `delete`/`undo` pedem aprovação e, sem aprovador, são **negados**.
No **Observador**, qualquer escrita é negada.

## 2. Duas camadas de proteção

1. **Policy Engine:** matriz nível × risco, mais bloqueio de caminhos protegidos
   em `args["path"]`.
2. **Guarda própria das ferramentas:** confere `is_protected()` em **todos** os
   caminhos. Isso cobre `move`/`copy`, que usam `src`/`dst` e passariam batido
   pela checagem que só olha `path`.

Além disso, `delete` recusa apagar raízes do ambiente: `HOME`, `PREFIX`,
`TMPDIR`, a própria lixeira e qualquer pasta que contenha essas raízes.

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

## 4. Detalhes que evitam surpresa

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

## 5. Como usar

```python
import sys
sys.path.insert(0, "packages")
sys.path.insert(0, "runtimes/android")

from contracts import Autonomy, ToolCall
from agent_core import AgentCore
from security import PolicyEngine
from file_tools import build_registry

core = AgentCore(
    build_registry(),
    PolicyEngine(Autonomy.ASSISTIDO),
    approver=lambda spec, call: True,   # no app: diálogo de confirmação
)
print(core.run_tool(ToolCall("read_file", {"path": "~/nota.txt"})).output)
print(core.run_tool(ToolCall("delete", {"path": "~/nota.txt"})).output)
```

No Termux, para ver as ferramentas declaradas:

```bash
python3 runtimes/android/file_tools.py --tools
```

## 6. Testes

No PC:

```bash
python tests/cell/test_file_tools.py    # 22
python tests/test_core.py               # 9
python tests/test_capabilities.py       # 4
```

Cobrem: leitura/limite, listagem, busca (inclusive binário e `include`), escrita
atômica, undo de criação e de sobrescrita, recusa de undo após edição, permissão
negada no Assistido, aprovação explícita, caminho protegido no nível Total,
backup de `move` com sobrescrita, `copy` de arquivo e pasta, e proteção da
própria lixeira.

### No Termux, sem git

O `git` não funciona quando `github.com` está bloqueado na rede, mas
`raw.githubusercontent.com` funciona. O script abaixo baixa só os arquivos
necessários, roda os 22 testes e faz um ensaio real dentro da HOME do Termux:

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
para a lixeira, `undo` restaurando, caminho de outro app negado e `delete` da
própria HOME recusado. Termina com `SMOKE C2: OK`.

## 7. Pendente na C2

- **C2.2 `run_command`:** shell do Termux com timeout, limite de saída e
  diretório de trabalho restrito. É a próxima peça e a de maior risco; por isso
  fica separada das ferramentas de arquivo.
- Tela de lixeira/undo no app (hoje só pela API do núcleo).
- Expurgo de lixeira por idade ou tamanho.
