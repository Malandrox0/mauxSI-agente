# Teste no PC — mauxSI desktop (dev)

**Data:** 2026-12-07
**Branch:** `pc/app-desktop-composition`
**Objetivo:** validar amanhã, no PC, o que já está pronto **sem** depender do
build Tauri/`.exe` (bloqueado por Rust/MSVC ausentes).

> Planejamento das próximas sessões: [`MISSOES_COM_PC.md`](MISSOES_COM_PC.md)
> (o que depende de você) e [`MISSOES_SEM_PC.md`](MISSOES_SEM_PC.md) (o que eu
> adianto sozinho).

> Importante: isto testa a **UI + ponte + núcleo Python reais**, no navegador.
> O `mauxSI.exe` empacotado ainda **não** existe; veja a seção 7.

## 1. Antes de começar

Abra um terminal na pasta do worktree:

```powershell
cd C:\Users\Xavier\Desktop\projetoagenteia\mauxSI-app-desktop-work
git fetch origin
git switch pc/app-desktop-composition
git pull
```

Confirme que está no commit mais recente:

```powershell
git log --oneline -3
```

Esperado (ou mais novo):

```text
ec72dfe P9.8a.1: launcher de dev com token em arquivo e self-test
6ae71bd P9.8a: ponte REST local entre a UI e o composition root
6249c6d docs(pc): plano P0-P13, perfil do dispositivo e log de execucao
```

## 2. Teste automático (um comando)

```powershell
apps\desktop\dev.cmd --self-test
```

O que ele faz:

1. cria workspace e auditoria em `%LOCALAPPDATA%\mauxSI\dev`;
2. gera um token por sessão em
   `%LOCALAPPDATA%\mauxSI\dev\bridge-token.txt`;
3. sobe a ponte Python em `http://127.0.0.1:8765`;
4. sobe a UI Vite em `http://127.0.0.1:1420`;
5. valida `/health`, `/tools`, `/info`, executa `describe_capabilities`, testa
   `read_file` dentro/fora e cria/anexa/apaga uma sessão;
6. encerra os dois processos sozinho.

**Saída esperada (resumo):**

```text
Iniciando ponte Python...
Ponte OK: http://127.0.0.1:8765 (auditoria em C:\Users\Xavier\AppData\Local\mauxSI\dev\audit\audit.jsonl)
Iniciando UI (Vite)...
UI OK: http://127.0.0.1:1420
Self-test: /health
Self-test: /tools
Self-test: /run describe_capabilities
Self-test: read_file permitido e negado
Self-test: /info e sessoes
SELFTEST OK: ponte, tools, capacidades, read_file e sessoes validados.
Ponte e UI encerradas.
```

Código de saída `0` = tudo certo. Se falhar, veja a seção 6.

## 3. Teste manual da interface

```powershell
apps\desktop\dev.cmd
```

O navegador abre em `http://127.0.0.1:1420`. Faça, nesta ordem:

1. **Verificar conexão** → deve mostrar
   `Conectado ✓ — mauxsi-desktop-bridge`.
2. **Listar ferramentas** → deve mostrar as quatro ferramentas READ:
   `describe_capabilities`, `read_file`, `list_dir` e `search_text`.
3. **Consultar capacidades** → deve preencher a saída com um JSON contendo
   `permission_notice` e `report` (sistema, Python, workspace, 13 capacidades).
4. **Chat → sessão nova** → crie um arquivo de teste primeiro:

   ```powershell
   [IO.File]::WriteAllText("$env:LOCALAPPDATA\mauxSI\dev\workspace\teste.txt", "teste do mauxSI")
   ```

   Clique em **Nova**, dê um título e escreva uma mensagem no campo inferior.
   Esperado: a sessão aparece na lista com `1 msg` e a mensagem fica visível.
   Renomear e apagar também devem funcionar.

5. **Operar → Explorador** → clique em **Listar** no caminho do workspace.
   Esperado: `teste.txt` aparece. Clique nele para ler o conteúdo
   `teste do mauxSI`.
   Um caminho fora do workspace (por exemplo `C:\Windows\win.ini`) deve ser
   **negado** pela política.

6. **Operar → Ler arquivo** manual → cole
   `C:\Users\Xavier\AppData\Local\mauxSI\dev\workspace\teste.txt` e clique em
   **Ler**; repita com um caminho fora do workspace para ver a negação.

7. **Abas Chat/Operar** → alternam; o Chat salva histórico local, mas ainda
   **não** responde com modelo (P9.4–P9.7).

Para encerrar: `Ctrl+C` no terminal. A ponte e a UI são finalizadas juntas.

## 4. Evidências para conferir

- **Auditoria:** `C:\Users\Xavier\AppData\Local\mauxSI\dev\audit\audit.jsonl`
  (deve crescer a cada execução).
- **Token da sessão:** `C:\Users\Xavier\AppData\Local\mauxSI\dev\bridge-token.txt`
  (não é impresso no console).
- **Logs:** `C:\Users\Xavier\AppData\Local\mauxSI\dev\logs\`
  (`bridge.out.log`, `bridge.err.log`, `ui.out.log`, `ui.err.log`).

## 5. Suíte de testes (opcional, mas recomendado)

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPYCACHEPREFIX = "$env:TEMP\opencode\pcapp-pycache"
python tests/test_core.py -v
python -m unittest discover -s tests/pc -v
python -m compileall -q packages runtimes apps tests
```

Esperado: **core 8/8**, **PC 408/408** (1 skip de symlink sem privilégio),
`compileall` sem erro.

## 6. Se algo falhar

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| `Python nao encontrado no PATH` | Python fora do PATH | `python --version`; reinstale marcando “Add to PATH” |
| `npm.cmd nao encontrado` | Node/npm fora do PATH | `npm --version`; reinstale o Node LTS |
| `A ponte nao respondeu` | porta 8765 ocupada ou erro no bridge | veja `bridge.err.log`; encerre o processo na porta 8765 |
| `A UI nao respondeu` | porta 1420 ocupada | encerre o processo na porta 1420 (a UI usa `--strictPort`) |
| `FALHA: ... json invalido` | versão antiga do launcher | `git pull` e rode de novo |
| Bloqueio de script no PowerShell | ExecutionPolicy | use `apps\desktop\dev.cmd` (já usa `-ExecutionPolicy Bypass`) |
| npm lento/erro de rede | proxy do ambiente | o launcher limpa `HTTP(S)_PROXY`; se persistir, rode `npm install` em `apps/desktop/ui` |
| `esbuild` recusado | script de instalação não aprovado | `cd apps/desktop/ui; npm install-scripts approve esbuild; npm rebuild esbuild` |

Encerrar processos presos nas portas:

```powershell
Get-NetTCPConnection -LocalPort 8765,1420 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

## 7. O que ainda NÃO está pronto

- **`.exe` empacotado:** falta Rust/cargo + MSVC Build Tools. Sem admin não é
  possível instalar o MSVC; o build Tauri não foi executado.
- **Chat real:** depende de modelo/provedor (P5/P6) e das telas P9.2–P9.7.
- **Escrita/execução de ferramentas:** fora por decisão de segurança (P3/P10).
- **Sidecar e token por sessão no shell Tauri:** P9.8b.
- **Instalador/assinatura:** P13.

Quando estiver no PC com admin, a toolchain pode ser instalada com:

```powershell
winget install --id Rustlang.Rustup -e
winget install --id Microsoft.VisualStudio.2022.BuildTools -e --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
rustup default stable-msvc
```

Depois:

```powershell
cd apps\desktop\ui
npm run tauri dev
npm run tauri build
```

> Esses comandos **não foram executados** nesta máquina (sem admin). O build
> Tauri continua sendo a próxima missão bloqueada.

## 8. Como reportar o resultado

Se algo falhar, copie e envie:

1. o comando executado;
2. a saída completa (até o `FALHA`/`SELFTEST OK`);
3. o conteúdo de `bridge.err.log` e `ui.err.log`, se existirem;
4. a saída de `python --version` e `npm --version`.

Com isso eu ajusto sem precisar adivinhar.
