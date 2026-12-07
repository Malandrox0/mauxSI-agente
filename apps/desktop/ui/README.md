# mauxSI desktop — UI (P9.1 + P9.8a)

Esqueleto da interface do `mauxSI.exe` (Tauri 2 + TypeScript) e ponte REST local
com o composition root Python.

Roteiro completo de teste no PC: [`docs/pc/TESTE_NO_PC.md`](../../../docs/pc/TESTE_NO_PC.md).

## O que existe

- `index.html` com os ambientes **Chat** e **Operar** (abas estáticas).
- **Operar:** leitura de arquivo via `read_file` (caminho absoluto dentro do
  workspace), exibindo conteúdo ou negação da política.
- Painel de **Status** com:
  - “Verificar conexão” (health da ponte);
  - “Listar ferramentas” (metadados READ do registry);
  - “Consultar capacidades” (executa `describe_capabilities` pelo AgentCore).
- `src/lib/bridge.ts` com o cliente HTTP tipado e a resolução da ponte.
- `src-tauri/` com o esqueleto Rust/Tauri 2, capability mínima `core:default`
  e o comando `bridge_config` (lê `MAUXSI_BRIDGE_URL`/`MAUXSI_BRIDGE_TOKEN`).
- Ponte Python em `apps/desktop/bridge.py` (loopback, token, corpo limitado).

## O que NÃO existe nesta fase

- Conversa real com modelo, histórico, memória, seleção de modelos
  (P9.4–P9.7).
- Início automático da ponte como sidecar e injeção de token pelo shell
  (P9.8b).
- Workspace autônomo, terminal, aprovações (P10).
- Ícones, instalador e assinatura (P13).
- CSP definitiva e hardening de produção (P11/P13).

## Atalho de desenvolvimento (um comando)

Na raiz do repositório:

```powershell
apps\desktop\dev.cmd
```

ou, em PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File apps\desktop\dev.ps1
```

O launcher:

- cria workspace/auditoria em `%LOCALAPPDATA%\mauxSI\dev`;
- gera um token por sessão em `%LOCALAPPDATA%\mauxSI\dev\bridge-token.txt`
  (o token não vai em `argv`);
- sobe a ponte em `127.0.0.1:8765` e a UI em `127.0.0.1:1420`;
- abre o navegador e encerra os dois processos com Ctrl+C.

Para validar tudo sem interação (health, `/tools` e `/run`):

```powershell
apps\desktop\dev.cmd --self-test
```

> `--self-test` sobe, valida e encerra sozinho; retorna código 0 em caso de
> sucesso. Esta é a forma mais rápida de conferir o ambiente no PC.

## Como rodar (desenvolvimento manual, sem Tauri)

Terminal 1 — núcleo + ponte:

```powershell
python -m apps.desktop.bridge `
  --workspace C:\caminho\do\workspace `
  --audit C:\caminho\fora\do\workspace\audit.jsonl `
  --port 8765 `
  --token dev-token-com-16-ou-mais-caracteres `
  --print-token
```

Terminal 2 — UI:

```powershell
cd apps/desktop/ui
npm install
$env:VITE_MAUXSI_BRIDGE_URL="http://127.0.0.1:8765"
$env:VITE_MAUXSI_BRIDGE_TOKEN="dev-token-com-16-ou-mais-caracteres"
npm run dev
```

Abra `http://localhost:1420`. Os três botões do painel chamam a ponte real; toda
execução passa por `AgentCore`/`PolicyEngine` e grava auditoria.

## Como rodar (Tauri, quando Rust/MSVC estiverem instalados)

```powershell
$env:MAUXSI_BRIDGE_URL="http://127.0.0.1:8765"
$env:MAUXSI_BRIDGE_TOKEN="dev-token-com-16-ou-mais-caracteres"
cd apps/desktop/ui
npm install
npm run tauri dev
```

A UI chama o comando `bridge_config` e obtém URL/token sem embuti-los no bundle.
Em produção (P9.8b), o shell deve iniciar a ponte como sidecar e gerar o token
por sessão.

## Estado verificado no Windows real (2026-12-07)

| Ferramenta | Versão / estado |
|---|---|
| Node.js | 24.21.0 |
| npm | 11.19.0 |
| Tauri CLI | 2.13.0 (via `npx`) |
| WebView2 | 158.0.4370.61 |
| Rust / cargo | **ausente** |
| Python | 3.14.7 |

- `npm install` executado com sucesso (18 pacotes; `esbuild` aprovado e
  reconstruído).
- `npm run build` executado com sucesso (`tsc` + `vite build`).
- Fluxo real validado no navegador (Vite + ponte Python): “Conectado ✓”,
  “Listar ferramentas” e “Consultar capacidades” com dados reais do runtime.
- `apps/desktop/dev.cmd --self-test` validou ponte, `/tools` e `/run` de ponta a
  ponta no Windows real (saída `SELFTEST OK`).
- A ponte Python foi testada no Windows real (18 testes).
- `npm run tauri dev` / build do `.exe` **não** foram validados porque
  Rust/cargo e MSVC não estão instalados e não há admin para instalar a
  toolchain.
- Os JSONs de configuração foram validados por parser.

## Segurança

- Bind exclusivo em `127.0.0.1`; sem exposição na rede.
- Token obrigatório em `/tools` e `/run`, comparação em tempo constante.
- `/health` é público e retorna apenas o nome do serviço.
- Corpo limitado a 64 KB, `Connection: close`, erros sem stack trace.
- Origens permitidas: Vite (`localhost:1420`) e o shell Tauri.
- A UI não recebe callables; a execução sempre passa pelo `AgentCore`.
