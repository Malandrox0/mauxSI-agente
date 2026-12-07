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

## Próximas atualizações obrigatórias

Ao concluir qualquer missão, acrescentar uma entrada com:

1. data e missão;
2. branch e commit;
3. arquivos criados/alterados;
4. comandos e ferramentas usados;
5. testes executados e resultados;
6. limitações e pendências;
7. próximo passo autorizado.
