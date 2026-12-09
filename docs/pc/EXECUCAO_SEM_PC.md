# Execução sem PC — registro vivo

**Data:** 2026-12-07
**Branch:** `pc/app-desktop-composition`
**Condição:** PC ligado, OpenCode conectado, usuário ausente (sem admin, sem
decisões e sem validação visual humana).

Este log registra a execução da fila [`MISSOES_SEM_PC.md`](MISSOES_SEM_PC.md).
O resumo oficial do projeto continua em [`EXECUCAO_PC.md`](EXECUCAO_PC.md).

---

## Resultado geral

- Suíte: **core 8/8**, **PC 408/408** (1 skip de symlink sem privilégio).
- `compileall` OK.
- UI: `tsc && vite build` OK; fluxo real validado no navegador (sessão,
  mensagem, explorador e leitura).
- Nenhuma ferramenta WRITE/EXECUTE habilitada; nenhum contrato compartilhado
  alterado; nenhum software instalado; `main` intocada.

---

## SEM-PC-01 — Sidecar e handshake (P9.8b)

- **Arquivos:** `apps/desktop/sidecar.py`, `apps/desktop/handshake.schema.json`,
  `tests/pc/test_desktop_sidecar.py`,
  `tests/pc/test_desktop_handshake_contract.py`.
- **O que faz:** gera token por sessão em arquivo, sobe app + ponte em porta
  efêmera, emite handshake JSON (`url`, `pid`, `started_at`, `token_file`),
  encerra e apaga token/handshake. O schema versionado fixa o contrato que o
  Rust deve consumir (campos exatos, loopback e ausência do token).
- **Testes:** handshake, token por sessão, porta efêmera, parada, arquivo curto,
  CLI `--stop-after`/`--print-handshake`, ausência do token no handshake e
  validação do JSON contra `handshake.schema.json` (5 testes de contrato).
- **Pendência:** consumo no Rust só compila com a toolchain (COM-PC-01).

## SEM-PC-02 — Store de sessões (P9.5)

- **Arquivos:** `apps/desktop/sessions.py`, `tests/pc/test_desktop_sessions.py`.
- **O que faz:** JSONL por sessão, header versionado, create/list/load/append/
  rename/delete, escrita atômica e `fsync`, limites de tamanho, sanitização.
- **Testes:** CRUD, contagem/ordenação, corrupção, ids inválidos, título vazio,
  conteúdo grande.

## SEM-PC-03 — Rotas e hardening da ponte (P9.8/P9.5)

- **Arquivos:** `apps/desktop/bridge.py`, `tests/pc/test_desktop_bridge.py`.
- **O que faz:** `/info`, `/sessions`, `/sessions/{id}`,
  `/sessions/{id}/messages` (POST), rename (PATCH), delete (DELETE); timeout de
  socket; `--sessions-root`; erros 400/401/404.
- **Testes:** CRUD de sessão, auth, `/info` sem token, corpo inválido.

## SEM-PC-04 — Ferramentas READ (P3/P10.4)

- **Arquivos:** `apps/desktop/read_tools.py`,
  `tests/pc/test_desktop_read_tools.py`, `apps/desktop/composition.py`.
- **O que faz:** `list_dir` (máx. 500, ordena dirs primeiro, rejeita links) e
  `search_text` (máx. 200, 1 MB/arquivo, ignora binário, case-sensitive opcional).
- **Testes:** dentro/fora, arquivo vs diretório, limite, symlink, binário,
  pattern inválido, case-sensitive.
- **Nota:** implementado em `apps/desktop` para não alterar `packages/tools`
  compartilhado; proposta registrada em `RELATORIO_P1.md`.

## SEM-PC-05 — UI de sessões/explorador (P9.3/P9.4)

- **Arquivos:** `apps/desktop/ui/index.html`, `src/main.ts`, `src/lib/bridge.ts`,
  `src/styles.css`.
- **O que faz:** lista/cria/renomeia/apaga sessão; carrega e adiciona mensagem
  do usuário no histórico local (sem simular modelo); explorador com
  `list_dir`; clique em pasta navega e em arquivo lê; estado “modelo não
  configurado”.
- **Validação:** build TS/Vite e fluxo real no navegador (criação de sessão,
  mensagem, navegação `docs/` e leitura de `guia.txt`).
- **Limite:** aparência final e acessibilidade ainda dependem da COM-PC-13.

## SEM-PC-06 — Auditoria (P11.6)

- **Arquivos:** `apps/desktop/audit.py`, `tests/pc/test_desktop_audit_cli.py`.
- **O que faz:** `--verify` (cadeia, contagem, âncora) e `--export` JSONL/CSV,
  incluindo rotações; retorna código 1 em corrupção.
- **Testes:** verificação OK/corrompida, export JSONL/CSV, CLI `--json`.

## SEM-PC-07 — Evals (P11.7)

- **Arquivos:** `apps/desktop/evals.py`, `tests/pc/test_desktop_evals.py`.
- **O que faz:** cenários JSON, runner via `DesktopApplication.run_tool`,
  relatório passa/falha + status da auditoria; 7 cenários embutidos.
- **Testes:** builtin verde, expectativa errada falha, CLI `--json`.

## SEM-PC-08 — Matriz de segurança (P11.2/P11.4)

- **Arquivos:** `tests/pc/test_desktop_security_matrix.py`.
- **Cobre:** token alternativo, token curto/errado, CORS negado, JSON inválido,
  corpo não-objeto, session id com traversal, concorrência de `/run`, paths
  ambíguos (`%SystemRoot%`, `C:Windows`, UNC, ponto final, `..`), leitura fora,
  auditoria corrompida.

## SEM-PC-09 — Documentos (P1/P11)

- **Arquivos:** `ADR_P9.md`, `THREAT_MODEL.md`, `RELATORIO_P1.md`.
- **Conteúdo:** decisões da ponte/token/sessões/sidecar/READ tools; ativos,
  ameaças e riscos residuais; contratos usados, extensões locais e propostas que
  precisam de coordenação.
- **Nada compartilhado foi alterado.**

## SEM-PC-10 — Preparação do P13 (P13.1/P13.2)

- **Arquivos:** `scripts/pc/generate_icons.py`, ícones em `src-tauri/icons/`,
  `src-tauri/tauri.conf.json` (`bundle.active=true`, ícone e descrições),
  `scripts/pc/build-desktop.ps1`, `RELEASE_CHECKLIST.md`.
- **Validação:** ícones PNG/ICO verificados por parser; JSON do Tauri válido.
- **Limite:** build e instalador **não** executados; dependem da COM-PC-01/05.

## SEM-PC-11 — CI Windows (P0/P11)

- **Arquivo:** `.github/workflows/pc.yml` (Python 3.13 + Node 22 no
  `windows-latest`, core + PC + compileall + build da UI).
- **Validação local:** YAML analisado com PyYAML em venv temporário — jobs
  `python` e `ui`, gatilhos `push`, `pull_request` e `workflow_dispatch`.
  Scripts PowerShell (`dev.ps1`, `build-desktop.ps1`) passaram por parse de
  `ScriptBlock`.
- **Limite:** altera o repositório compartilhado; precisa de revisão antes de
  `main`. O workflow **não** foi executado em runner (sem CI local).

## SEM-PC-12 — Modelo local (P5)

- **Arquivo:** `MODELO_LOCAL_FEASIBILITY.md`.
- **Conteúdo:** hardware real, estimativas 1B/3B/7B em CPU, comparação com
  provedor externo e recomendação. Nenhum modelo baixado.

---

## Próximo passo

1. ~~Você: COM-PC-01 (toolchain) e COM-PC-02 (build Tauri).~~ **Concluído em
   2026-12-09.**
2. ~~Eu: assim que a toolchain existir, ligar o sidecar no Rust (SEM-PC-01),
   validar `npm run tauri dev/build` e corrigir o que aparecer.~~ **Concluído em
   2026-12-09** (ver [`EXECUCAO_PC.md`](EXECUCAO_PC.md)).
3. Depois: COM-PC-06 (modelo) para o Chat real.
