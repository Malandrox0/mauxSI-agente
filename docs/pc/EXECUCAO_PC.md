# Execução PC — registro vivo

**Última atualização:** 2026-12-07
**Branch atual:** `pc/app-desktop-composition`
**Base:** `36e1496`

Este arquivo registra **o que foi feito, como, com quais ferramentas e quais
arquivos foram tocados** em cada missão da equipe PC. Ele deve ser atualizado a
cada entrega relevante. O roadmap (`docs/ROADMAP_PC.md`) define as fases; este
log registra a execução real.

Convenção de entrada:

```text
## AAAA-MM-DD — <missão>
- Objetivo:
- Branch/commit:
- O que foi feito:
- Como (ferramentas/comandos):
- Arquivos criados/alterados:
- Resultados/evidências:
- Limitações:
- Próximo:
```

---

## 2026-12-07 — PC-004.3.1 (baseline, branch anterior)

- **Objetivo:** fechar as quatro pendências residuais da revisão independente
  da PC-004.3 (F01, F06, F08, F09).
- **Branch/commit:** `pc/windows-runtime-security-fixes`, HEAD `36e1496`.
- **O que foi feito:**
  - F01: ferramenta READ exige `discover_passive()`; sem fallback para
    `discover()`.
  - F06: `ToolRegistry.get()` removido; `get_spec()` expõe só metadados.
  - F08: CLI estritamente passiva; `--probe-versions` removido.
  - F09: `PersistentAuditSink` valida a cadeia histórica completa na
    inicialização.
- **Como:** Python 3.14.7, `unittest`, `compileall`, Git e PowerShell no Windows
  real; `PYTHONDONTWRITEBYTECODE=1` e `PYTHONPYCACHEPREFIX` externo.
- **Resultados:** `tests/test_core.py` 8/8; `tests/pc` 321/321; `compileall` OK;
  branch publicada (`186e06e..36e1496`).
- **Limitações:** sem composition root (na época), sem sandbox, sem ferramentas
  reais de desktop.
- **Próximo:** composition root (A-02) e início do app (P9).

---

## 2026-12-07 — A-02: composition root do desktop

- **Objetivo:** montar o caminho único `ToolRegistry -> AgentCore -> PolicyEngine
  -> Windows Runtime`, com auditoria persistente obrigatória, sem interface
  gráfica e sem ferramentas de escrita/execução.
- **Branch/commit:** `pc/app-desktop-composition` (base `36e1496`).
- **O que foi feito:**
  - `DesktopConfig` validado: workspace dedicado existente, auditoria fora do
    workspace, autonomia tipada, timeout positivo.
  - `build_desktop_application()` monta `WorkspacePolicy`, `ToolRegistry`,
    `PolicyEngine`, runtime passivo, `PersistentAuditSink` e `AgentCore` com
    `require_audit=True`.
  - Registra apenas ferramentas READ: `describe_capabilities` e `read_file`.
  - `DesktopApplication` expõe `run_tool`, `describe_capabilities`, `read_file`,
    `list_tools`, `verify_audit` e `close`; **não** expõe registry, core, sink
    ou callables.
  - CLI headless `python -m apps.desktop` para exercitar a composição sem GUI.
- **Como (ferramentas/comandos):**
  - Python 3.14.7 no Windows 11; `unittest`; `compileall`; PowerShell.
  - `python -m unittest tests.pc.test_composition_root -v` → **16/16 OK**.
  - `python tests/test_core.py` → **8/8 OK**.
  - `python -m unittest discover -s tests/pc` → **337/337 OK** (321 anteriores
    + 16 novos).
  - `python -m compileall -q packages runtimes apps tests` → **OK**.
  - `python -m apps.desktop --workspace <ws> --audit <audit> --list-tools
    --json` → lista `describe_capabilities` e `read_file` como READ.
  - `python -m apps.desktop --workspace <ws> --audit <audit> --json` →
    `ok: true`, `audit.ok: true`, 3 registros de auditoria.
- **Arquivos criados:**
  - `apps/__init__.py`
  - `apps/desktop/__init__.py`
  - `apps/desktop/composition.py`
  - `apps/desktop/__main__.py`
  - `tests/pc/test_composition_root.py`
- **Resultados/evidências:** composição funciona no Windows real; auditoria
  começa em arquivo novo e é verificável; corrupção da cadeia impede o início;
  workspace amplo/inexistente e auditoria dentro do workspace são rejeitados;
  falha de auditoria nega a execução.
- **Limitações:** ainda não há ponte com a UI; somente READ; sem sandbox; sem
  ferramentas de escrita/execução; sem teste de concorrência multi-processo.
- **Próximo:** P9.1 (esqueleto Tauri) e P9.8 (ponte UI ↔ núcleo).

---

## 2026-12-07 — P9.1: esqueleto do aplicativo desktop (Tauri 2 + TS)

- **Objetivo:** criar a estrutura do `mauxSI.exe` com Chat/Operar e painel de
  status, sem lógica de agente e sem executar ferramentas.
- **Branch/commit:** `pc/app-desktop-composition`.
- **O que foi feito:**
  - Estrutura Vite + TypeScript em `apps/desktop/ui`.
  - Abas Chat/Operar e painel de Status com o botão "Verificar conexão".
  - Contrato tipado `DesktopCoreBridge` em `src/lib/bridge.ts`; a ponte real é
    `null` nesta fase (entra na P9.8).
  - Esqueleto Tauri 2 em `src-tauri` (Cargo, build.rs, main/lib, config,
    capability `core:default`).
  - README da UI com escopo, toolchain e o que não foi validado.
- **Como (ferramentas/comandos):**
  - `node --version` → 24.21.0; `npm --version` → 11.19.0.
  - `npx @tauri-apps/cli --version` → 2.13.0.
  - WebView2 158.0.4370.61 presente.
  - `rustc`/`cargo` → **ausentes**.
  - Validação de sintaxe dos 4 JSONs com Python `json` → OK.
  - **Não executado:** `npm install`, `npm run build`, `npm run tauri dev`
    (Rust ausente; dependências não instaladas).
- **Arquivos criados:**
  - `apps/desktop/ui/package.json`, `tsconfig.json`, `vite.config.ts`,
    `.gitignore`, `index.html`, `README.md`
  - `apps/desktop/ui/src/main.ts`, `src/styles.css`, `src/lib/bridge.ts`
  - `apps/desktop/ui/src-tauri/Cargo.toml`, `build.rs`, `tauri.conf.json`,
    `capabilities/default.json`, `src/main.rs`, `src/lib.rs`
- **Resultados/evidências:** estrutura criada e JSONs válidos; a UI não executa
  nada e declara a pendência da ponte.
- **Limitações:** não compilado; sem ícones/instalador; sem CSP definitiva; sem
  testes de UI; o build Tauri permanece bloqueado até instalar Rust.
- **Próximo:** instalar Rust/cargo e validar o build; depois P9.8.

---

## 2026-12-07 — P0.6: perfil do dispositivo

- **Objetivo:** registrar o ambiente real de desenvolvimento (P0.1–P0.3, P0.6).
- **O que foi feito:** `docs/pc/DEVICE_PROFILE.md` com Windows, CPU, RAM, disco,
  Python, Git, Node, npm, Tauri CLI, WebView2 e ausência de Rust.
- **Como:** PowerShell (`Get-CimInstance`), `python --version`, `git --version`,
  `node --version`, `npm --version`, `rustc/cargo --version`,
  `npx @tauri-apps/cli --version` e consulta ao registro do WebView2.
- **Arquivos:** `docs/pc/DEVICE_PROFILE.md`.
- **Resultados:** perfil completo e datado; bloqueio do Tauri documentado.
- **Próximo:** P0.2/P0.3 (instalar Rust e validar build).

---

## 2026-12-07 — Plano P0–P13

- **Objetivo:** auditar o estado real contra o roadmap e propor a ordem das
  próximas missões.
- **O que foi feito:** `docs/pc/PLANO_P0_P13.md` com status por fase, evidências,
  lacunas, riscos e sequência recomendada.
- **Como:** leitura de `docs/ROADMAP_PC.md`, inspeção de `packages`, `runtimes`,
  `apps` e dos testes; medições do ambiente.
- **Arquivos:** `docs/pc/PLANO_P0_P13.md`; seção de status adicionada ao
  `docs/ROADMAP_PC.md`.
- **Resultados:** P0/P1/P2/P3/P7/P9/P11 parciais; P4/P5/P6/P8/P10/P12/P13 não
  iniciadas; ordem de próximas missões definida.
- **Limitações:** o plano é uma proposta; cada missão continua exigindo
  autorização explícita.

---

## 2026-12-07 — P9.8a: ponte UI ↔ núcleo (REST local)

- **Objetivo:** ligar a UI do `mauxSI.exe` ao composition root Python por uma
  ponte local segura, sem expor callables e sem permitir execução fora do
  `AgentCore`/`PolicyEngine`/auditoria.
- **Branch/commit:** `pc/app-desktop-composition` (base `36e1496`).
- **O que foi feito:**
  - `apps/desktop/bridge.py`: servidor REST em `127.0.0.1`, rotas `/health`
    (pública), `/tools` e `/run` (token obrigatório), CORS com allowlist, corpo
    limitado a 64 KB, `Connection: close`, erros genéricos e chamadas
    serializadas no núcleo.
  - `/run` valida `name`/`args`/`task_id` e chama exclusivamente
    `DesktopApplication.run_tool`; ferramenta desconhecida é negada sem quebrar
    o servidor.
  - `apps/desktop/__init__.py`: exposição preguiçosa da ponte (`__getattr__`)
    para evitar o aviso do `runpy` em `python -m apps.desktop.bridge`.
  - CLI `python -m apps.desktop.bridge` com `--workspace`, `--audit`,
    `--autonomy`, `--port`, `--token`, `--print-token`.
  - UI: `src/lib/bridge.ts` (cliente HTTP tipado e resolução da ponte por
    `window.__MAUXSI_BRIDGE__`, variáveis Vite ou comando Tauri
    `bridge_config`); `src/main.ts` (conexão, ferramentas e capacidades);
    `index.html`/`styles.css` com os novos controles e saída.
  - `src-tauri/src/lib.rs`: comando `bridge_config` lê
    `MAUXSI_BRIDGE_URL`/`MAUXSI_BRIDGE_TOKEN` sem embutir segredo no bundle.
  - README da UI atualizado com os dois modos (Vite e Tauri) e o estado real.
- **Como (ferramentas/comandos):**
  - Windows 11 real, Python 3.14.7, Node 24.21.0, npm 11.19.0, PowerShell.
  - `python -m unittest tests.pc.test_desktop_bridge -v` → **14/14 OK**.
  - `npm install --no-audit --no-fund` → 18 pacotes; `esbuild` aprovado e
    reconstruído (`npm install-scripts approve esbuild`, `npm rebuild esbuild`).
  - `npm run build` (`tsc && vite build`) → **OK**.
  - Ponte real em `127.0.0.1:8765` + Vite em `1420`; navegador in-app validou
    “Conectado ✓ — mauxsi-desktop-bridge”, a lista READ
    (`describe_capabilities`, `read_file`) e o JSON real de
    `describe_capabilities`. Auditoria verificada (`verify_audit`) com registros
    gravados fora do workspace.
- **Arquivos criados:**
  - `apps/desktop/bridge.py`
  - `tests/pc/test_desktop_bridge.py`
  - `apps/desktop/ui/src/vite-env.d.ts`
  - `apps/desktop/ui/package-lock.json`
- **Arquivos alterados:**
  - `apps/desktop/__init__.py`
  - `apps/desktop/ui/src/lib/bridge.ts`
  - `apps/desktop/ui/src/main.ts`
  - `apps/desktop/ui/index.html`
  - `apps/desktop/ui/src/styles.css`
  - `apps/desktop/ui/src-tauri/src/lib.rs`
  - `apps/desktop/ui/README.md`
  - `apps/desktop/ui/package.json`
- **Resultados/evidências:** suíte PC em **351/351** (337 anteriores + 14 da
  ponte); `tests/test_core.py` 8/8; `compileall` OK; UI compilada e fluxo
  completo validado no navegador com o runtime real.
- **Limitações:** a ponte ainda é iniciada manualmente; não há sidecar nem token
  por sessão gerado pelo shell (P9.8b); sem TLS (loopback); sem streaming;
  `npm run tauri dev`/build do `.exe` continuam bloqueados por Rust/MSVC
  ausentes e ausência de admin para instalar a toolchain.
- **Próximo:** P9.8b (sidecar + token por sessão + injeção no shell) e, quando a
  toolchain estiver instalada, `npm run tauri dev`/`npm run tauri build`.

---

## 2026-12-07 — P9.8a.1: launcher de desenvolvimento e token em arquivo

- **Objetivo:** reduzir o atrito para testar o app no PC e tirar o token da linha
  de comando.
- **Branch/commit:** `pc/app-desktop-composition`.
- **O que foi feito:**
  - `apps/desktop/dev.ps1` + `apps/desktop/dev.cmd`: sobem ponte Python e UI
    Vite com um único comando, geram token por sessão, gravam workspace/auditoria
    em `%LOCALAPPDATA%\mauxSI\dev`, abrem o navegador e encerram os dois
    processos no Ctrl+C.
  - `-SelfTest`/`--self-test`: valida `/health`, `/tools` e `/run`
    (`describe_capabilities`) sem interação e retorna código 0/1.
  - `apps/desktop/bridge.py`: `--token-file` e `MAUXSI_BRIDGE_TOKEN` (além de
    `--token`), com precedência explícita; função `read_token_file()` valida
    tamanho mínimo.
  - 4 testes novos para token em arquivo/precedência.
- **Como (ferramentas/comandos):**
  - `powershell -NoProfile -ExecutionPolicy Bypass -File apps\desktop\dev.ps1
    -SelfTest` → **SELFTEST OK** (ponte, tools e execução real).
  - `python -m unittest tests.pc.test_desktop_bridge` → **18/18 OK**.
- **Arquivos criados:**
  - `apps/desktop/dev.ps1`
  - `apps/desktop/dev.cmd`
- **Arquivos alterados:**
  - `apps/desktop/bridge.py`
  - `tests/pc/test_desktop_bridge.py`
  - `apps/desktop/ui/README.md`
- **Resultados/evidências:** suíte PC em **355/355** (351 + 4); o self-test
  sobe a ponte com token lido de arquivo, consulta ferramentas e executa
  `describe_capabilities` com auditoria.
- **Limitações:** launcher é de desenvolvimento (não substitui o sidecar do
  shell Tauri); token ainda fica em arquivo no perfil do usuário; sem build
  Tauri.
- **Próximo:** P9.8b (sidecar/token por sessão dentro do shell Tauri).

---

## 2026-12-07 — P9.8a.2: guia de teste no PC

- **Objetivo:** deixar um roteiro pronto para o usuário testar no PC sem
  depender do assistente.
- **O que foi feito:** `docs/pc/TESTE_NO_PC.md` com comandos, saída esperada do
  `-SelfTest`, teste manual da UI, evidências (auditoria/token/logs), suíte de
  testes, troubleshooting, o que ainda não está pronto e como instalar a
  toolchain quando houver admin.
- **Arquivos:** `docs/pc/TESTE_NO_PC.md`; link no `docs/ROADMAP_PC.md`.
- **Resultados:** roteiro alinhado ao estado real (355 testes, self-test OK).
- **Limitações:** não substitui a validação do build Tauri.

---

## 2026-12-07 — P9.8a.3: leitura real na aba Operar

- **Objetivo:** dar função real à aba **Operar** sem sair das ferramentas READ.
- **O que foi feito:** campo de caminho absoluto + botão **Ler** + saída,
  chamando `read_file` pela ponte (`DesktopApplication.run_tool`); entrada por
  Enter; exibição do conteúdo ou da negação da política; CSS do cartão de
  ferramenta.
- **Como:** `npm run build` (`tsc && vite build`) OK; teste no navegador real com
  arquivo dentro do workspace (`conteudo de teste do mauxSI`) e tentativa em
  `C:\Windows\System32\drivers\etc\hosts` negada (`caminho protegido`), com
  eventos `policy.decided`/`tool.denied` na auditoria. O `-SelfTest` agora também
  cria um arquivo, lê pelo núcleo e confirma a negação fora do workspace.
- **Arquivos:** `apps/desktop/ui/index.html`, `src/main.ts`, `src/styles.css`,
  `README.md`, `docs/pc/TESTE_NO_PC.md`.
- **Resultados:** leitura permitida e negada comprovadas de ponta a ponta.
- **Limitações:** caminho precisa ser absoluto e dentro do workspace; sem
  navegador de diretórios, edição ou terminal (P10).
- **Próximo:** P9.8b/Tauri quando a toolchain estiver disponível.

---

## 2026-12-07 — P9.8a.4: separação das missões (com PC × sem PC)

- **Objetivo:** separar o que depende do usuário no PC do que o agente pode
  adiantar sozinho, para orientar as próximas sessões.
- **O que foi feito:**
  - `docs/pc/MISSOES_COM_PC.md`: sessões, toolchain (admin/UAC), build Tauri,
    decisões de modelo/autonomia/dados/identidade, validação visual/ambiente,
    instalador e aceitação.
  - `docs/pc/MISSOES_SEM_PC.md`: fila SEM-PC-01..12 com sidecar, sessões,
    endpoints, ferramentas READ, UI, auditoria, evals, docs, preparação do P13,
    CI e estudo de modelo local — com limites explícitos.
- **Arquivos:** os dois documentos; links em `docs/ROADMAP_PC.md` e
  `docs/pc/PLANO_P0_P13.md`.
- **Resultados:** próxima missão autônoma definida (SEM-PC-01) e próxima missão
  dependente do usuário definida (COM-PC-01).
- **Limitações:** a lista é uma proposta; prioridades podem mudar conforme sua
  decisão.

---

## 2026-12-07 — Fila SEM-PC-01..12 (execução autônoma)

- **Objetivo:** adiantar tudo que não exige admin/decisão, com o PC ligado e o
  usuário ausente.
- **O que foi feito (resumo):**
  - sidecar com token por sessão e handshake JSON (Python);
  - store de sessões JSONL + rotas `/sessions`, `/info` e hardening da ponte;
  - ferramentas READ `list_dir`/`search_text` no desktop, sem alterar
    `packages/tools`;
  - UI com sessões, histórico local e explorador/leitura;
  - CLI de auditoria (`--verify`, `--export`), evals de política e matriz de
    segurança;
  - ADRs, threat model, relatório P1, viabilidade de modelo local;
  - preparação do P13 (ícones, `bundle.active`, script de build, checklist) e
    workflow de CI Windows.
- **Resultados:** core **8/8**, PC **408/408** (1 skip de symlink), `compileall`
  OK, `npm run build` OK e fluxo de sessão/explorador validado no navegador.
- **Limitações:** lado Rust do sidecar não compilado (sem toolchain); instalador
  não gerado; CI não executado; nenhuma ferramenta WRITE/EXECUTE habilitada.
- **Detalhes por missão:** [`EXECUCAO_SEM_PC.md`](EXECUCAO_SEM_PC.md).
- **Próximo:** COM-PC-01/02 (toolchain + build Tauri) e COM-PC-06 (modelo).

---

## Próximas atualizações obrigatórias

Ao concluir qualquer missão, acrescentar uma entrada com:

1. data e missão;
2. branch e commit;
3. arquivos criados/alterados;
4. comandos e ferramentas usados;
5. testes executados e resultados;
6. limitações e pendências;
7. próximo passo autorizado.
