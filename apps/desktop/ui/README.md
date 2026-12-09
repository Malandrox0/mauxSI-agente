# mauxSI desktop — UI (P9.1 + P9.8a)

Esqueleto da interface do `mauxSI.exe` (Tauri 2 + TypeScript) e ponte REST local
com o composition root Python.

Roteiro completo de teste no PC: [`docs/pc/TESTE_NO_PC.md`](../../../docs/pc/TESTE_NO_PC.md).

## O que existe

- `index.html` com os ambientes **Chat** e **Operar**.
- **Chat (histórico local):** criar, selecionar, renomear e apagar sessões;
  carregar mensagens e adicionar mensagem do usuário. Sem resposta de modelo
  nesta fase (P9.4–P9.7).
- **Operar:** explorador com `list_dir` (clique em pasta navega, em arquivo lê) e
  leitura de arquivo via `read_file`, exibindo conteúdo ou negação da política.
- Painel de **Status** com:
  - “Verificar conexão” (health da ponte);
  - “Listar ferramentas” (metadados READ do registry);
  - “Consultar capacidades” (executa `describe_capabilities` pelo AgentCore);
  - caminho do workspace retornado por `/info`.
- `src/lib/bridge.ts` com o cliente HTTP tipado (health/info/tools/run/sessões) e
  a resolução da ponte.
- `src-tauri/` com o esqueleto Rust/Tauri 2, capability mínima `core:default`,
  comando `bridge_config` e ícones placeholder.
- Ponte Python em `apps/desktop/bridge.py` (loopback, token, corpo limitado,
  `/sessions` e `/info`).
- Sidecar em `apps/desktop/sidecar.py` (token por sessão + handshake JSON).

## O que NÃO existe nesta fase

- Resposta real de modelo, memória e seleção de modelos/provedores (P9.4–P9.7).
- Consumo do handshake do sidecar pelo shell Tauri (código Rust) — depende da
  toolchain (COM-PC-01).
- Workspace autônomo, terminal, escrita e aprovações (P10).
- Instalador validado/assinatura (P13) — preparação feita, build não executado.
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

Abra `http://localhost:1420`. Os botões, sessões e o explorador chamam a ponte
real; toda execução passa por `AgentCore`/`PolicyEngine` e grava auditoria.

## Utilitários do núcleo

```powershell
# Sidecar com handshake (token por sessão)
python -m apps.desktop.sidecar --workspace <ws> --audit <audit> --print-handshake --stop-after 5

# Auditoria: verificar e exportar
python -m apps.desktop.audit --audit <audit> --verify --json
python -m apps.desktop.audit --audit <audit> --export --out auditoria.jsonl

# Evals de política (sem modelo)
python -m apps.desktop.evals --json

# Build de release + instalador (Rust/MSVC instalados)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\build-desktop.ps1

# Validação automática do app compilado/instalado
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\validate-app.ps1
```

## Como rodar (Tauri)

```powershell
# Prepara o Python embutido e abre em modo dev (o shell sobe o sidecar sozinho)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\prepare-sidecar.ps1
cd apps/desktop/ui
npm install
npm run tauri dev
```

A UI chama o comando `bridge_config` e obtém URL/token sem embuti-los no bundle.
O shell Rust inicia o sidecar, lê o handshake, entrega o token por sessão e
encerra/apaga token+handshake ao fechar.

## Estado verificado no Windows real (2026-12-09)

| Ferramenta | Versão / estado |
|---|---|
| Node.js | 24.21.0 |
| npm | 11.19.0 |
| Tauri CLI | 2.13.0 (via `npx`) |
| WebView2 | 158.0.4370.61 |
| Rust / cargo | 1.100.1 (MSVC) |
| MSVC Build Tools | 14.44.35207 + SDK 10.0.26100.0 |
| Python | 3.14.7 (embutido no app) |

- `npm install` executado com sucesso (18 pacotes; `esbuild` aprovado e
  reconstruído).
- `npm run build` executado com sucesso (`tsc` + `vite build`).
- Fluxo real validado no navegador (Vite + ponte Python): “Conectado ✓”,
  “Listar ferramentas”, “Consultar capacidades”, sessão/mensagem, explorador e
  leitura de arquivo.
- `apps/desktop/dev.cmd --self-test` validou ponte, `/tools`, `/run` e
  `read_file` de ponta a ponta no Windows real (saída `SELFTEST OK`).
- Suíte PC: **409/409** (1 skip de symlink sem privilégio no Windows).
- Sidecar, sessões, auditoria/exportação, evals e ferramentas READ têm testes
  próprios em `tests/pc/`.
- Build release, `mauxSI.exe`, sidecar Python embutido e instalador NSIS gerados;
  `scripts/pc/validate-app.ps1` passou no release e no app instalado.
- Os JSONs de configuração foram validados por parser.

## Segurança

- Bind exclusivo em `127.0.0.1`; sem exposição na rede.
- Token obrigatório em `/tools` e `/run`, comparação em tempo constante.
- `/health` é público e retorna apenas o nome do serviço.
- Corpo limitado a 64 KB, `Connection: close`, erros sem stack trace.
- Origens permitidas: Vite (`localhost:1420`) e o shell Tauri.
- A UI não recebe callables; a execução sempre passa pelo `AgentCore`.
