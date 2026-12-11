# Execução PC — registro vivo

**Última atualização:** 2026-12-09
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

## 2026-12-09 — COM-PC-01: toolchain Rust + MSVC instalada

- **Objetivo:** destravar o build Tauri no PC real.
- **Branch:** `pc/app-desktop-composition`.
- **O que foi feito:**
  - `scripts/pc/install-toolchain.ps1`: elevação via UAC, `winget` para Rustup e
    Visual Studio 2022 Build Tools (workload `VCTools` + recomendados), ajuste
    `stable-msvc` e verificação final.
  - Log em `%LOCALAPPDATA%\mauxSI\dev\logs\toolchain-install.log`.
- **Como:** PowerShell 7.6.5, winget 1.29.380, UAC aceito pelo usuário.
- **Resultados/evidências:**
  - `rustc 1.100.1` (host `x86_64-pc-windows-msvc`), `cargo 1.100.1`.
  - MSVC em `C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools`
    (`14.44.35207`), Windows SDK `10.0.26100.0`.
  - `vcvars64.bat`, `link.exe` e `kernel32.lib` presentes; compile de teste OK.
  - Log termina com `TOOLCHAIN OK`.
- **Limitações:** a instalação baixou vários GB e levou ~48 min; não houve
  reboot.
- **Próximo:** COM-PC-02 (build Tauri) e ligação do sidecar no shell.

---

## 2026-12-09 — COM-PC-02: build Tauri, sidecar embutido e instalador

- **Objetivo:** gerar o `mauxSI.exe` real, com o núcleo Python embutido, e
  validar o instalador NSIS.
- **Branch:** `pc/app-desktop-composition` (worktree
  `mauxSI-app-desktop-work`); `main` intocada.
- **O que foi feito:**
  - **Python embeddable** (`3.14.7`, x64) em
    `apps/desktop/ui/src-tauri/resources/sidecar/` via
    `scripts/pc/prepare-sidecar.ps1` (sem PyInstaller; sidecar usa só stdlib).
    `python314._pth` reescrito para incluir `app/`.
  - **Shell Rust** (`src-tauri/src/lib.rs`): inicia o sidecar no `setup`, espera
    o handshake (20 s), lê o token do arquivo, entrega `{url, token}` por
    `bridge_config`, cria `workspace`/`audit`/`sessions`/`runtime` em
    `app_local_data_dir` e encerra o Python + apaga token/handshake em
    `RunEvent::Exit`. `CREATE_NO_WINDOW` evita console Python.
  - **`--sessions-root`** no sidecar e teste novo de sessões customizadas.
  - **Binário renomeado** para `mauxSI.exe` (`mainBinaryName` no
    `tauri.conf.json`).
  - **Bundle**: `targets=["nsis"]`, `resources/sidecar/` empacotado.
  - **Scripts novos**: `prepare-sidecar.ps1`, `validate-app.ps1`,
    `capture-window.ps1`, `install-toolchain.ps1`; `build-desktop.ps1` carrega
    `vcvars64.bat` quando `link.exe` não está no PATH e limpa proxy.
  - **UI**: quando o shell falha, a mensagem do sidecar aparece no status/Chat
    em vez de “ponte não configurada”.
  - **Docs**: `SIDECAR_PACKAGING.md`, ADR-008/009, checklist e roteiro
    atualizados.
- **Como (ferramentas/comandos):**
  - `powershell -File scripts\pc\build-desktop.ps1 -SkipInstall -SkipTests`.
  - `powershell -File scripts\pc\validate-app.ps1` (release e instalação).
  - Instalador silencioso: `mauxSI_0.1.0_x64-setup.exe /S`; desinstalação:
    `uninstall.exe /S`.
  - Rust `1.100.1`, cargo `1.100.1`, MSVC `14.44.35207`, Windows SDK
    `10.0.26100.0`, Node `24.21.0`, npm `11.19.0`, Python `3.14.7`,
    WebView2 `158.0.4370.61`, NSIS `3.13`.
- **Arquivos criados/alterados:**
  - `apps/desktop/ui/src-tauri/src/lib.rs`
  - `apps/desktop/ui/src-tauri/tauri.conf.json`
  - `apps/desktop/ui/src-tauri/Cargo.lock` (novo)
  - `apps/desktop/sidecar.py`, `tests/pc/test_desktop_sidecar.py`
  - `apps/desktop/ui/src/lib/bridge.ts`, `apps/desktop/ui/src/main.ts`
  - `scripts/pc/prepare-sidecar.ps1`, `validate-app.ps1`, `capture-window.ps1`,
    `install-toolchain.ps1`, `build-desktop.ps1`
  - `.gitignore`, `docs/pc/SIDECAR_PACKAGING.md`, `docs/pc/ADR_P9.md`,
    `docs/pc/EXECUCAO_PC.md`, `docs/pc/TESTE_NO_PC.md`,
    `docs/pc/MISSOES_COM_PC.md`, `docs/pc/RELEASE_CHECKLIST.md`
- **Resultados/evidências:**
  - Build release em `2m 07s` (após cache): `target\release\mauxSI.exe`
    (9.224.704 bytes).
  - Instalador NSIS: `bundle\nsis\mauxSI_0.1.0_x64-setup.exe`
    (12.468.983 bytes / 11,89 MiB).
  - SHA-256:
    - `mauxSI.exe`: `C6E7B7EB8044FF961DA4884A6548298B76F107BF5A6939E237295827D3D9EA7D`
    - instalador: `D8F2FB302C0DFE345A60928CDF1830FA539202763074AAD82A94B01E88014E30`
  - `validate-app.ps1` no release: todos os checks OK (handshake, token, sidecar,
    `/health`, `/info`, `/tools`, limpeza).
  - `validate-app.ps1` no app **instalado** em `%LOCALAPPDATA%\mauxSI`:
    `VALIDACAO OK`.
  - Instalação silenciosa sem elevação em `%LOCALAPPDATA%\mauxSI`; desinstalação
    removeu binários e registro e preservou `%LOCALAPPDATA%\com.mauxsi.desktop`;
    reinstalação reutilizou os dados.
  - Screenshot da janela: `%TEMP%\mauxsi-ui.png` (1115×737, título `mauxSI`).
  - Testes: core **8/8**, PC **409/409** (1 skip), `compileall` OK; `npm run
    build` OK.
- **Limitações:**
  - Validação visual/acessibilidade e uso manual do Chat/Operar ficam para você.
  - Atualização por cima não testada (só existe a 0.1.0).
  - Instalação em máquina sem Python e UAT pendentes.
  - Assinatura de código não configurada.
  - CI Windows não executado em runner.
- **Próximo:** você abrir o app instalado e testar Chat/Operar; decidir o modelo
  (COM-PC-06) e a rubrica de assinatura (COM-PC-04).

---

## 2026-12-09 — UI: corrigir Chat e reorganizar Operar

- **Objetivo:** eliminar a aparência quebrada relatada no Chat e no Operar.
- **Branch:** `pc/app-desktop-composition`.
- **Causas encontradas:**
  - `main` e o texto de cada mensagem usavam a mesma classe `.content`; as
    mensagens herdavam `display: grid`, `grid-template-columns: 1fr 320px` e
    `padding: 24px`, gerando balões deformados.
  - `list_dir` escrevia “N entrada(s)” no `<pre>` do **read_file**, então o
    resultado do explorador aparecia no card de leitura, e o placeholder
    “Workspace autônomo…” ocupava 180px vazios.
  - `dev.ps1` usava `curl` com `$ErrorActionPreference=Stop`; o primeiro erro de
    conexão virava exceção e derrubava o launcher antes da ponte subir.
- **O que foi feito:**
  - `.message-text` separado do layout; balões voltam a ser blocos normais.
  - Operar em grade responsiva (`Explorador` e `Ler arquivo` lado a lado em
    janelas largas, empilhados em janelas estreitas), com chip da ferramenta,
    linha de status própria (`#dir-status`) e saída de leitura separada.
  - Lista mostra tamanho legível (B/KB/MB), estado `Pasta vazia.`, título/aria
    por item e nomes truncados com tooltip.
  - Lista de sessões mostra estado vazio; saída do Status limitada a 160px.
  - Janela padrão passa a 1180×740.
  - `dev.ps1` espera a ponte com `Invoke-WebRequest` em `try/catch`.
- **Arquivos:** `apps/desktop/ui/index.html`, `src/main.ts`, `src/styles.css`,
  `src-tauri/tauri.conf.json`, `apps/desktop/dev.ps1`.
- **Validação (dev, navegador real):** sem erros de console; mensagens com
  `display:block`, sem padding/grid; cards do Operar sem overflow; `Listar`,
  entrar em pasta, ler arquivo, pasta vazia e `Acima` conferidos via DOM.
- **Rebuild/reinstalação:** `mauxSI.exe` SHA-256
  `195E25094F2C601EBC3E7717C0C77163740E444C9A0FC8CDD7B372C94E924867`;
  instalador `DD3ADA3CB867936F0DE78B31ACA866FEDDC1642B6B0D9506AE52E40ED7001728`;
  `validate-app.ps1` no app instalado: `VALIDACAO OK`; screenshot em
  `%TEMP%\mauxsi-ui-v2.png` (janela 1196×779).
- **Testes após a mudança:** core **8/8**, PC **409/409** (1 skip),
  `compileall` OK.
- **Limitações:** screenshot do app empacotado e validação visual humana
  continuam pendentes; o Chat segue sem modelo.

---

## 2026-12-09 — pc/orbe-nano: identidade visual do Cell no desktop

- **Objetivo:** dar ao app desktop o mesmo orbe de nanotecnologia e os temas
  **Nano** / **Alto contraste** do Cell, reagindo à voz e ao Chat, sem mudar a
  lógica de Chat/Operar nem tocar em `packages/contracts` ou testes.
- **Branch:** `pc/app-desktop-composition` (commit desta missão abaixo).
- **O que foi feito:**
  - `src/orb.ts` (novo): porte fiel do `NanoOrbView.kt` do Cell para Canvas 2D,
    sem imagens — esfera com glow, três anéis girados, arco de scanner e 26
    partículas em três órbitas. Expõe `pulse`, `setSpeaking`, `setVoice`,
    `relax`, `start/stop` e respeita `prefers-reduced-motion`.
  - Tema **Nano** como padrão (`#04050E`, `#0A1024`, `#EEF3FF`, `#8D9BC2`,
    `#7C5CFF`, `#20F2D2`) e **Alto contraste** (`#000000`, `#101010`, `#FFFFFF`,
    `#C9C9C9`, `#FFD400`, `#00E5FF`) via `data-theme`; botão no topo alterna e
    a escolha fica em `localStorage` (`mauxsi.theme`).
  - Canvas fica atrás de `#chat-messages`, com balões translúcidos (72% do
    painel) para o orbe aparecer através do histórico; o orbe pausa no Operar e
    é religado ao voltar ao Chat.
  - Botão **Voz** no compositor: lê a última resposta (ou aviso) com
    `speechSynthesis`, pulsa em `onstart`/`onboundary` e volta ao repouso ao
    terminar; se a máquina não tiver voz, mantém o pulso em modo demonstração.
  - Streamings futuros: `MutationObserver` em `#chat-messages` pulsa o orbe a
    cada mutação (com throttle de 140 ms); envio de mensagem também pulsa. A
    persistência e a lógica de Chat/Operar não foram alteradas.
  - Layout do Chat preso à altura disponível: só o histórico rola; o palco do
    orbe tem mínimo de 240 px e o compositor (Voz/Adicionar) fica sempre
    visível na janela 1180×740.
- **Arquivos:** `apps/desktop/ui/src/orb.ts` (novo),
  `apps/desktop/ui/src/main.ts`, `apps/desktop/ui/src/styles.css`,
  `apps/desktop/ui/index.html`, `docs/pc/TESTE_NO_PC.md`,
  `docs/pc/EXECUCAO_PC.md`.
- **Validação em desenvolvimento (navegador real):** canvas desenhou ~2.455
  amostras não transparentes; nível `0,16 → 0,376 → 0,16` no pulso; tema Nano
  ≈ RGB `102,132,243` e Alto contraste ≈ `190,217,70`; Chat enviou mensagem;
  Operar listou/leu `selftest.txt`; **0 erros de console**; `npm run build` OK.
- **Validação no app instalado (WebView2 via DevTools/CDP):**
  - Layout final: `#voice-toggle` em `y=620`, `#send-message` em `y=620`,
    `#chat-input` em `y=537`, todos visíveis; sem rolagem de página
    (`scrollHeight = innerHeight = 740`).
  - Orbe Nano: nível `0,16 → 0,644` no pulso; amostras não transparentes
    `2.105 → 2.140`; cor média do canvas `115,110,249` (violeta).
  - Tema Alto contraste: `--orb-a=#FFD400`, `--orb-b=#00E5FF`, cor média
    `222,214,34` (amarelo/ciano), nível `0,601`.
  - Voz: botão vira **Voz ativa**, `speechSynthesis.speaking=true`, nível
    `0,772` em 1,5 s e `0,778` em 3,7 s — o pulso acompanha toda a fala, com
    `speechSynthesis.speaking` consultado a cada 200 ms.
  - Chat: mensagem `Teste do orbe no app instalado (CDP)` apareceu no
    histórico e a sessão passou para `11 msg`; orbe em `0,511` após o envio.
  - Operar: `Listar` retornou `1 entrada(s)` com `selftest.txt`; leitura
    devolveu `selftest read_file no app instalado`; `C:\Windows\win.ini` foi
    negado (`caminho protegido`).
  - **0 erros de console** (`Runtime.exceptionThrown`, `console.error` e
    `Log.entryAdded` vazios).
  - Screenshots: `%TEMP%\opencode\mauxsi-orb-voz.png`,
    `%TEMP%\opencode\mauxsi-orb-contraste.png` e
    `%TEMP%\opencode\mauxsi-operar.png` (captura da página via
    `Page.captureScreenshot`). Voz/tema foram capturados numa sessão vazia real
    (`Orbe Nano — demonstração`); o centro do palco ficou `51,139,172`
    (Nano/voz) e `69,159,115` (Alto contraste), confirmando o orbe visível
    através dos balões translúcidos.
- **Rebuild/reinstalação:** `mauxSI.exe` SHA-256
  `3C915A7B04B0AB29BBD89B57B95A4F5B8183BA77727288789CB7DE9F7C2FF01A`;
  instalador SHA-256
  `0B6477E214D440C9D8EB88F36113EBFE22D0112214D349B0321B6FEA203447B6`;
  instalado em `%LOCALAPPDATA%\mauxSI` SHA-256
  `976A358CB1E4596694FBD35190BDE9F8A6288566DD91194B02EFD4309AB9BD8B`;
  `validate-app.ps1` no release e no app instalado: `VALIDACAO OK`.
- **Testes após a mudança:** core **8/8**, PC **409/409** (1 skip),
  `compileall` OK; `npm run build` OK.
- **Limitações:** o Chat ainda não recebe deltas de um modelo real
  (COM-PC-06/07); o pulso de streaming está ligado ao observer e será usado
  quando o provedor existir. A voz usa o TTS do Windows/WebView2 (sem STT). A
  confirmação visual humana do orbe e da voz fica com você.
- **Próximo:** abrir o app instalado, conferir o orbe nos dois temas, clicar em
  **Voz** e validar o pulso; depois decidir modelo/provedor (COM-PC-06).

## 2026-12-11 - pc/app-desktop-codar: aba Codar (agente local no PC)

- **Objetivo:** levar ao `.exe` as funções já disponíveis no app e evoluir a
  interface com uma aba de codar/agente que executa tarefas no PC, usando
  Codex, Cowork e OpenCode como referência visual.
- **Branch:** `pc/app-desktop-codar` (commit desta missão abaixo).
- **O que foi feito:**
  - **Núcleo:** `apps/desktop/code_tools.py` (novo) com `write_file`,
    `make_dir` e `run_command`. Escrita confinada ao workspace, com criação
    validada de diretórios-pai, bloqueio de links/reparse points e escrita
    atômica. Comando com `cwd` validado, PowerShell sem janela, timeout
    (padrão 90 s, máx. 300 s), saída limitada a 200 KB e encerramento em
    árvore.
  - **Composição:** `code_enabled` em `DesktopConfig` (padrão `False`) e
    registro condicional no `build_desktop_application`. O app empacotado sobe
    com `--code --autonomy AVANCADO`; `/tools` passa de 4 para 7 ferramentas e
    `/info` informa `code: true`. Testes e modo dev continuam somente leitura
    por padrão.
  - **UI:** nova aba **Codar** em três colunas, inspirada em Codex/Cowork/
    OpenCode: tarefas à esquerda, transcript com plano local e cartões de
    ferramenta no centro, workspace/alterações à direita. Orbe nano discreto no
    palco, pulsando a cada ferramenta.
  - **Modos:** **Tarefa** entende `listar`, `ler`, `buscar`, `escrever`,
    `mkdir` e `rodar`; **Comando** executa o texto como shell no workspace.
    Atalhos Listar/Ler/Buscar/Escrever/Rodar; tarefas e modo persistem em
    `localStorage` (`mauxsi.code.tasks.v1`, `mauxsi.code.mode`).
  - **Temas:** a aba respeita Nano/Alto contraste e o toggle existente.
  - **Empacotamento:** `prepare-sidecar` copia o pacote novo; build release +
    NSIS; validação no release e no instalado.
- **Arquivos:** `apps/desktop/code_tools.py` (novo),
  `apps/desktop/composition.py`, `apps/desktop/bridge.py`,
  `apps/desktop/sidecar.py`, `apps/desktop/ui/src-tauri/src/lib.rs`,
  `apps/desktop/ui/src/code.ts` (novo), `apps/desktop/ui/src/main.ts`,
  `apps/desktop/ui/src/lib/bridge.ts`, `apps/desktop/ui/src/styles.css`,
  `apps/desktop/ui/index.html`, `tests/pc/test_desktop_code_tools.py` (novo),
  `scripts/pc/validate-app.ps1`, `docs/pc/TESTE_NO_PC.md`,
  `docs/pc/EXECUCAO_PC.md`.
- **Validação em desenvolvimento:**
  - core **8/8**; PC **418/418** (1 skip; uma execução teve um erro
    transitório de socket em `test_sessao_sem_token_e_401` e passou no retry e
    na execução seguinte); `compileall` OK; `npm run build` OK.
  - Smoke direto do núcleo: 7 ferramentas; `write_file`/`read_file`/`make_dir`
    OK; `run_command` com `exit 7` propagou o código; timeout de 1 s encerrou
    `Start-Sleep 5`; escrita fora do workspace negada; auditoria válida.
- **Validação no app instalado (release + NSIS):**
  - `validate-app.ps1` no release e no instalado: `VALIDACAO OK`.
  - `/tools`: `read_file`, `list_dir`, `write_file`, `make_dir`,
    `run_command` (7 no total); `/info`: `autonomy=AVANCADO`, `code=true`.
  - `write_file` gravou e `run_command` executou via ponte HTTP autenticada.
- **Validação CDP no app instalado (WebView2):**
  - Layout 1180×740: `#codar` em `24,83` `1132×596`; palco `598×240`;
    `#code-input` em `y=540`; `#code-send` em `y=621`; `scrollHeight=740`;
    painel Status oculto na aba Codar. Nada fora da janela.
  - Orbe nano no palco: canvas `596×238`, `1.968` amostras não transparentes,
    cor média RGB `9,220,138` (verde/ciano).
  - Tarefas exercitadas no app instalado: `listar` (1 entrada),
    `escrever cdp-codar.txt :: ola do modo codar` (17 B), `ler`
    (`ola do modo codar`), `buscar` (1 ocorrência em 2 arquivos) e
    `echo codar-cdp; Get-Location` (`exit 0`, cwd no workspace).
  - Temas: Nano `#00e676/#2196ff` e Alto contraste `#ffd400/#00e5ff`.
  - **0 erros de console** (`Runtime.exceptionThrown`, `console.error`,
    `Log.entryAdded`).
  - Screenshots: `%TEMP%\opencode\mauxsi-codar.png` e
    `%TEMP%\opencode\mauxsi-codar-contraste.png` (captura da página via
    `Page.captureScreenshot`).
- **Rebuild/reinstalação:**
  - `mauxSI.exe` SHA-256
    `04FF6290CF91A97D41B4A60B613669662873F04A565191AE2C5BF4AC165247D2`;
  - instalador NSIS SHA-256
    `716CAF86FC54579ED365755501F72E9F6B6D726E38E1B514691D94954D8259F9`;
  - instalado em `%LOCALAPPDATA%\mauxSI` SHA-256
    `0AE6388A9CF0B198103CC477C5F55A7F65027802330822722FFFC9B0471A3503`.
- **Limitações:**
  - sem modelo de linguagem: o modo Tarefa tem um interpretador local pequeno;
    texto livre precisa do modo Comando;
  - `write_file` pela UI está limitado pelo corpo de 64 KB da ponte (~48 KB de
    conteúdo); arquivos maiores podem ser gerados por comando;
  - execução ampla foi escolha explícita de produto; não há sandbox/isolamento
    de SO. Use máquina/VM de teste para comandos destrutivos;
  - Chat real/streaming de modelo continua pendente (COM-PC-06/07).
- **Próximo:** abrir o app instalado, revisar a aba Codar e decidir se o
  próximo passo é provedor/modelo (COM-PC-06) ou hardening/sandbox do modo
  Codar (COM-PC-11).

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
