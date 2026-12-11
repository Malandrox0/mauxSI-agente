# Teste no PC — mauxSI desktop

**Data:** 2026-12-09
**Branch:** `pc/app-desktop-composition`
**Objetivo:** validar o **app instalado** (`mauxSI.exe`) e, se quiser, o modo
desenvolvimento. O build Tauri, o sidecar embutido e o instalador NSIS já foram
gerados nesta máquina.

> Planejamento: [`MISSOES_COM_PC.md`](MISSOES_COM_PC.md) (o que depende de você)
> e [`MISSOES_SEM_PC.md`](MISSOES_SEM_PC.md) (o que eu adianto sozinho).

## 0. O que já foi validado automaticamente

| Item | Resultado |
|---|---|
| Build release | `target\release\mauxSI.exe` (9.224.704 bytes) |
| Instalador NSIS | `target\release\bundle\nsis\mauxSI_0.1.0_x64-setup.exe` (11,89 MiB) |
| Sidecar Python embutido | 3.14.7, `IMPORTS OK` + handshake real |
| App instalado | `%LOCALAPPDATA%\mauxSI\mauxSI.exe` |
| `validate-app.ps1` (release e instalado) | `VALIDACAO OK` |
| Instalar → desinstalar → reinstalar | OK, dados preservados |
| Orbe Nano / Alto contraste | Canvas 2D portado do Cell; pulsa no envio, no observer e na voz |
| Testes | core **8/8**, PC **409/409** (1 skip), `compileall` OK |

O que **não** foi validado: visual humano da janela, Chat com modelo real,
assinatura de código, atualização por cima e UAT.

## 1. Antes de começar

```powershell
cd C:\Users\Xavier\Desktop\projetoagenteia\mauxSI-app-desktop-work
git fetch origin
git switch pc/app-desktop-composition
git pull
git log --oneline -3
```

Esperado: o topo é o commit desta entrega (build + sidecar + instalador).

## 2. Validação automática do app instalado (2 min)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\validate-app.ps1
```

O script:

1. localiza `mauxSI.exe` (release ou instalação);
2. abre o app e espera o handshake em `%LOCALAPPDATA%\com.mauxsi.desktop\runtime`;
3. confere token por sessão, processo Python do sidecar e pastas
   `workspace`, `audit` e `sessions`;
4. chama `/health`, `/info` e `/tools` com o token;
5. fecha a janela e confere que o Python encerrou e que token/handshake foram
   apagados.

**Saída esperada (final):**

```text
VALIDACAO OK: sidecar, ponte, token e limpeza.
```

Para deixar o app aberto ao final (ex.: para tirar screenshot):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\validate-app.ps1 -KeepRunning
```

Para validar um caminho específico:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\validate-app.ps1 `
  -ExePath "$env:LOCALAPPDATA\mauxSI\mauxSI.exe"
```

## 3. Teste manual do app instalado (recomendado)

Abra pelo menu Iniciar (**mauxSI**) ou:

```powershell
& "$env:LOCALAPPDATA\mauxSI\mauxSI.exe"
```

Faça, nesta ordem:

1. **Verificar conexão** → deve mostrar
   `Conectado ✓ — mauxsi-desktop-bridge`.
2. **Listar ferramentas** → quatro ferramentas READ:
   `describe_capabilities`, `read_file`, `list_dir` e `search_text`.
3. **Consultar capacidades** → JSON com `permission_notice` e `report`
   (sistema, Python, workspace, 13 capacidades).
4. **Chat → orbe Nano** → o fundo do histórico deve mostrar a esfera de
   nanotecnologia (anel/partículas) respirando devagar, no tema **Nano**
   (`#04050E` / `#7C5CFF` / `#20F2D2`). Ao enviar uma mensagem, o orbe dá um
   pulso e volta ao repouso. O Chat **não** responde com modelo ainda
   (COM-PC-06); o pulso de streaming já está ligado ao observer do histórico.
5. **Chat → Nova sessão** → dê um título, escreva uma mensagem e envie.
   Esperado: a sessão aparece com `1 msg`; renomear e apagar funcionam.
6. **Chat → Voz** → o botão vira **Voz ativa** e o orbe pulsa enquanto a voz
   do sistema lê a última resposta (ou o aviso inicial). Se a máquina não tiver
   voz instalada, aparece `A voz do sistema não iniciou; orbe em modo
   demonstração.` e o orbe pulsa mesmo assim. Clique de novo para parar.
7. **Alto contraste** (topo) → alterna o tema do app e do orbe para preto/
   amarelo/ciano (`#000000` / `#FFD400` / `#00E5FF`); o rótulo vira **Nano**.
   A escolha fica salva para a próxima abertura.
8. **Operar → Explorador → Listar** no workspace
   `C:\Users\Xavier\AppData\Local\com.mauxsi.desktop\workspace`.
   Deve aparecer `N entrada(s)` na linha de status e `teste.txt` na lista.
   Clique em `teste.txt`: o caminho vai para o card **Ler arquivo** e o conteúdo
   `teste do mauxSI` aparece no painel de leitura.
   Crie uma pasta vazia para ver `Pasta vazia.` e use **Acima** para voltar.
9. **Operar → Ler arquivo** manual → cole o caminho de `teste.txt` e clique em
   **Ler**. Repita com `C:\Windows\win.ini`: deve ser **negado** pela política.
   A saída do explorador e a da leitura ficam em painéis separados.
10. **Abas Chat/Operar** → alternam sem perder estado; o orbe pausa no Operar e
    volta ao voltar para o Chat.
11. **Fechar a janela** → o ícone some e o `python.exe` do sidecar encerra
    (confira no Gerenciador de Tarefas ou com o comando da seção 5).

## 4. Modo desenvolvimento (opcional)

O roteiro antigo continua válido para iterar na UI:

```powershell
apps\desktop\dev.cmd --self-test
```

**Saída esperada (resumo):**

```text
Ponte OK: http://127.0.0.1:8765
UI OK: http://127.0.0.1:1420
Self-test: /health
Self-test: /tools
Self-test: /run describe_capabilities
Self-test: read_file permitido e negado
Self-test: /info e sessoes
SELFTEST OK: ponte, tools, capacidades, read_file e sessoes validados.
```

Para abrir a UI manualmente: `apps\desktop\dev.cmd`. O navegador abre em
`http://127.0.0.1:1420`. Encerre com `Ctrl+C` no terminal.

## 5. Evidências para conferir

App instalado (`%LOCALAPPDATA%\com.mauxsi.desktop`):

- **Auditoria:** `audit\audit.jsonl` (cresce a cada ferramenta executada).
- **Token da sessão:** `runtime\token-*.txt` (existe enquanto o app está aberto;
  apagado ao fechar; nunca vai para `argv`).
- **Handshake:** `runtime\handshake-*.json` (também apagado ao fechar).
- **Sessões:** `sessions\`.
- **Workspace:** `workspace\`.

Modo dev (`%LOCALAPPDATA%\mauxSI\dev`):

- auditoria em `audit\audit.jsonl`;
- token em `bridge-token.txt`;
- logs em `logs\` (`bridge.*.log`, `ui.*.log`).

Confirmar que o sidecar encerrou:

```powershell
Get-CimInstance Win32_Process |
  Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -like '*apps.desktop.sidecar*' } |
  Select-Object ProcessId, CommandLine
```

Saída vazia = encerrado.

## 6. Suíte de testes (opcional, mas recomendado)

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPYCACHEPREFIX = "$env:TEMP\opencode\pcapp-pycache"
python tests/test_core.py -v
python -m unittest discover -s tests/pc -v
python -m compileall -q packages runtimes apps tests
```

Esperado: **core 8/8**, **PC 418/418** (1 skip de symlink sem privilégio),
`compileall` sem erro.

## 7. Se algo falhar

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Janela não abre / fecha sozinha | sidecar não iniciou | rode `validate-app.ps1` e veja a mensagem |
| `runtime Python do sidecar ausente` | build sem `prepare-sidecar` | `powershell -File scripts\pc\prepare-sidecar.ps1` e rebuild |
| `Ponte não configurada` na UI | `bridge_config` falhou | feche e reabra; se persistir, envie o erro exibido |
| `/tools` não lista nada | sidecar sem token válido | feche o app; confira se `python.exe` antigo ficou preso |
| Porta 8765/1420 ocupada (dev) | processo antigo | `Get-NetTCPConnection -LocalPort 8765,1420 -State Listen` e encerre |
| npm lento/erro de rede | proxy do ambiente | o build limpa `HTTP(S)_PROXY`; rode `npm install` em `apps\desktop\ui` |
| Instalador pede admin | modo de instalação | esta versão instala por usuário em `%LOCALAPPDATA%\mauxSI` |

Encerrar processos presos:

```powershell
Get-CimInstance Win32_Process |
  Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -like '*apps.desktop.sidecar*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
```

## 8. O que ainda NÃO está pronto

- **Chat real:** depende de modelo/provedor (COM-PC-06/07). Hoje só grava
  histórico local e a mensagem do usuário.
- **Escrita/execução de ferramentas:** modo Codar habilitado no app instalado (autonomia AVANCADO), com cwd no workspace, timeout, saída limitada e auditoria; sandbox/isolamento ainda não existe (COM-PC-11).
- **Assinatura de código e rubrica de atualização:** COM-PC-04/05.
- **Atualização por cima:** só há uma versão (0.1.0) para testar.
- **Instalação em máquina limpa e UAT:** COM-PC-05/18.
- **Acessibilidade/DPI e revisão visual:** COM-PC-13/17.

## 9. Como reportar o resultado

Se algo falhar, copie e envie:

1. o comando executado (ou o passo da UI);
2. a saída completa até `VALIDACAO OK`/`SELFTEST OK` ou o erro;
3. o caminho do screenshot, se for visual;
4. a saída de `python --version`, `npm --version` e da versão do app.

Com isso eu ajusto sem precisar adivinhar.

## 10. Aba Codar (agente local no PC)

A aba **Codar** e o console de tarefas do app instalado. Ela usa o mesmo
workspace e a mesma auditoria do nucleo; o sidecar empacotado sobe com
autonomia **AVANCADO**, entao `write_file`, `make_dir` e `run_command`
executam de verdade. O `cwd` dos comandos e a escrita ficam confinados ao
workspace.

1. Abra o app e clique em **Codar**.
2. Confira os chips: workspace, `autonomia AVANCADO` e a lista de ferramentas
   (inclui `write_file`, `make_dir`, `run_command`).
3. No modo **Tarefa**, execute:
   - `listar` - deve listar o workspace;
   - `escrever teste-codar.txt :: ola` - cria o arquivo;
   - `ler teste-codar.txt` - mostra `ola`;
   - `buscar ola` - encontra a ocorrencia.
4. Troque para **Comando** e rode `echo codar-ok; Get-Location` - a saida deve
   mostrar `codar-ok` e o caminho do workspace, com `exit 0`.
5. Abra `teste-codar.txt` na lista de arquivos a direita (ou rode `ler`) e
   confira o painel **Alteracoes**.
6. Alterne o tema no topo: o orbe de fundo e os paineis devem mudar para
   **Alto contraste** sem perder o historico.

O que conferir no disco:

- `%LOCALAPPDATA%\com.mauxsi.desktop\workspace\teste-codar.txt`;
- `%LOCALAPPDATA%\com.mauxsi.desktop\audit\audit.jsonl` deve crescer com
  `tool.requested`, `policy.decided` e `tool.completed` para as ferramentas.

Limites conhecidos:

- nao ha modelo de linguagem: o modo **Tarefa** entende um conjunto pequeno de
  intencoes (`listar`, `ler`, `buscar`, `escrever`, `rodar`) e mostra um plano
  local; texto livre precisa do modo **Comando**;
- comandos longos tem timeout de 300 s e saida limitada a 200 KB;
- a execucao e ampla por decisao explicita de produto; use uma maquina/VM de
  teste ao rodar comandos destrutivos.

