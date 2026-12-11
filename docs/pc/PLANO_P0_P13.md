# Plano de execução PC — P0 a P13

**Data:** 2026-12-07
**Branch de trabalho:** `pc/app-desktop-composition`
**Base:** `36e1496` (PC-004.3.1 concluída)
**Fonte das fases:** `docs/ROADMAP_PC.md` (v1.0)

Este documento audita o estado real do repositório contra o roadmap e propõe a
ordem das próximas missões. Ele **não substitui** o roadmap: as fases e os
critérios de aceitação continuam em `docs/ROADMAP_PC.md`. O registro do que foi
feito, como e com quais ferramentas fica em `docs/pc/EXECUCAO_PC.md`.

A fila operacional está separada por dependência do usuário:

- [`MISSOES_COM_PC.md`](MISSOES_COM_PC.md) — exige você no PC (admin, decisões,
  validação visual e aceitação).
- [`MISSOES_SEM_PC.md`](MISSOES_SEM_PC.md) — eu executo sozinho com o PC ligado
  (código, testes, docs e configuração sem admin).

## Legenda

- **Concluída:** entregue com evidência e teste.
- **Parcial:** parte entregue; o restante está listado.
- **Não iniciada:** sem código ou documento no repositório.

## 1. Estado por fase

| Fase | Situação | Evidência | Lacuna principal |
|---|---|---|---|
| P0 — Preparação do ambiente | **Parcial** | `docs/pc/DEVICE_PROFILE.md`; Python/Git/Node/WebView2/Tauri CLI verificados; CI Windows preparado | Rust/cargo ausentes; build Tauri não validado |
| P1 — Auditoria e contratos | **Parcial** | `packages/contracts` v0.1; `docs/pc/RELATORIO_P1.md` com contratos e propostas | Aprovação formal PC/Cell das propostas; `docs/contract-changes/` |
| P2 — Descoberta de capacidades | **Parcial** | `runtimes/desktop/discovery.py`; 13 capacidades no smoke real | Processos, aplicações instaladas, navegadores, hardware, tela, mouse/teclado |
| P3 - Arquivos e terminal | **Parcial** | `read_file`, `list_dir`, `search_text` (READ) + `write_file`, `make_dir`, `run_command` (modo Codar) | `copy`, `move`, `delete`, checkpoint/reversão, sandbox/isolamento |
| P4 — Automação de aplicações | **Não iniciada** | — | Tudo |
| P5 — Modelos locais | **Parcial (estudo)** | `docs/pc/MODELO_LOCAL_FEASIBILITY.md` com hardware real e estimativas | Download, benchmark, runtime GGUF, streaming, offline |
| P6 — Provedores externos / router | **Não iniciada** | — | Adaptadores, credenciais, fallback, custo |
| P7 — Agent Core e tarefas | **Parcial** | `AgentCore` com política, auditoria, revalidação; composition root A-02 | Planejador, limites de passos, pausa/cancelamento/retomada, ciclo completo |
| P8 — MCP e Skills | **Não iniciada** | — | Client/Server MCP e carregador de Skills |
| P9 — Aplicativo desktop | **Parcial** | P9.1 UI Tauri/TS; P9.5 parcial (sessões/histórico local); P9.8a ponte REST; P9.8b completo (sidecar Rust + Python embutido + build Tauri) | P9.2–P9.4/P9.6–P9.7 (Chat/modelo) |
| P10 - Operar/Workspace | **Parcial** | Explorador READ + aba Codar com tarefas, escrita, comandos, saída e auditoria | Aprovações por passo, pausa/cancelamento, histórico de diffs e sandbox |
| P11 — Segurança/autonomia/qualidade | **Parcial** | Hardening + matriz de segurança + evals + auditoria exportável + threat model | Prompt injection, recuperação, recursos, parada de emergência |
| P12 — Sincronização Android | **Não iniciada** | — | Pareamento, canal seguro, sync |
| P13 — Empacotamento/distribuição | **Parcial** | Build release, instalador NSIS, sidecar embutido e ciclo instalar/desinstalar/reinstalar validados | Atualização por cima, assinatura, máquina limpa e UAT |

## 2. Transversais já entregues

- **Policy Engine** por nível de autonomia e categoria, com decisão fail-closed.
- **WorkspacePolicy** com rejeição de raízes amplas, normalização e proteção
  contra traversal/links.
- **Ferramentas** com manifesto revisado, fingerprint e revalidação antes da
  execução; consulta pública sem callable.
- **Auditoria persistente** com hash chain, rotação, retenção e validação da
  cadeia histórica na inicialização.
- **Composition root (A-02)** em `apps/desktop/composition.py`, com auditoria
  obrigatória e apenas ferramentas READ.
- **Esqueleto do app (P9.1)** em `apps/desktop/ui`, sem execução de ferramentas.
- **Ponte UI ↔ núcleo (P9.8a)** em `apps/desktop/bridge.py`, loopback com token
  obrigatório, CORS allowlist, corpo limitado e execução sempre via
  `DesktopApplication.run_tool`. Validada com Vite + navegador real.
- **Sidecar/handshake (P9.8b Python)** com token por sessão e handshake JSON.
- **Shell Tauri (P9.8b Rust)** inicia/encerra o sidecar, entrega URL/token por
  `bridge_config` e apaga token/handshake ao fechar.
- **Empacotamento (P13 parcial):** Python embeddable 3.14.7 em
  `resources/sidecar`, binário `mauxSI.exe`, instalador NSIS e script de
  validação (`validate-app.ps1`).
- **Sessões/histórico local (P9.5 parcial)** em JSONL, rotas `/sessions` e UI.
- **Ferramentas READ extras** `list_dir`/`search_text` sem alterar contratos
  compartilhados.
- **Diagnóstico/qualidade:** auditoria exportável, evals de política, matriz de
  segurança, ADRs, threat model e relatório P1.
- **Preparação do P13:** ícones, bundle, script de build e checklist.

## 3. Próximas missões recomendadas

A ordem abaixo respeita dependências técnicas e evita expor operações de risco
antes de existir aprovação, auditoria e isolamento mínimos.

1. ~~P0.2/P0.3 — instalar e validar a toolchain Tauri (COM-PC-01/02)~~
   **Concluído em 2026-12-09:** Rust 1.100.1 + MSVC 14.44, build release,
   `mauxSI.exe` e instalador NSIS validados.

2. ~~P9.8b — ligar o sidecar no shell Tauri~~
   **Concluído em 2026-12-09:** Rust inicia/encerra o Python embutido, lê o
   handshake e injeta URL/token na UI; `validate-app.ps1` cobre o ciclo.

3. **P9.2–P9.7 — Chat funcional**
   - Inicialização/encerramento controlados, interface principal, Chat,
     histórico/sessões, configurações de modelos, Skills.

4. **P3 — ferramentas de escrita/execução (somente com autorização explícita)**
   - Antes: checkpoint/reversão, limites de saída, timeout, aprovação e testes
     de operações destrutivas.
   - Não habilitar `run_powershell`/`run_command` sem sandbox/isolamento ou
     decisão formal de risco aceito.

5. **P10 — Operar/Workspace**
   - Depende do Chat e da ponte; reutiliza policy, auditoria e aprovação.

6. **P11 — evals, prompt injection e parada de emergência**
   - Complementa o hardening já entregue; não substitui sandbox.

7. **P13 — empacotamento**
   - Build reproduzível, instalador, atualização e desinstalação.

## 4. Bloqueios e riscos

- ~~**Rust ausente** bloqueia build Tauri e a geração do `.exe`.~~
  **Resolvido em 2026-12-09** (COM-PC-01/02).
- **Sem sandbox/isolamento de processo**: código Python no mesmo processo não é
  isolado; a auditoria é local e detectável, não inviolável.
- **Sem composition root de produção para escrita**: a A-02 monta apenas READ;
  ferramentas de escrita/execução continuam fora.
- **`require_audit` agora é obrigatório no composition root**, mas composições
  futuras precisam manter essa propriedade.
- **Hardware modesto** (4 núcleos, ~8 GB): P5 exigirá modelos quantizados e
  avaliação de recursos.
- **Relatório P1 existe, mas propostas seguem sem aprovação** PC/Cell; mudanças
  compartilhadas continuam proibidas unilateralmente.

## 5. Critério para declarar o `mauxSI.exe` pronto

Somente quando P9 e P13 estiverem concluídas com evidência de build, instalação
limpa, atualização, testes de segurança e relatório final — e não apenas porque
o esqueleto existe.
