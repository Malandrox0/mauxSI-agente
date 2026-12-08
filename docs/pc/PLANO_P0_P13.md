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
| P0 — Preparação do ambiente | **Parcial** | `docs/pc/DEVICE_PROFILE.md`; Python/Git/Node/WebView2/Tauri CLI verificados | Rust/cargo ausentes; build Tauri não validado |
| P1 — Auditoria e contratos | **Parcial** | `packages/contracts` v0.1; ToolSpec/ToolCall/ToolResult/Event; integração via `AgentCore` | Sem relatório formal PC/Cell; sem proposta em `docs/contract-changes/` |
| P2 — Descoberta de capacidades | **Parcial** | `runtimes/desktop/discovery.py`; 13 capacidades no smoke real | Processos, aplicações instaladas, navegadores, hardware, tela, mouse/teclado |
| P3 — Arquivos e terminal | **Parcial** | `read_file` com workspace, handle e bloqueio de hard link | `write_file`, `list_dir`, `search_text`, `copy`, `move`, `make_dir`, `delete`, `run_powershell`, `run_command`; checkpoint/reversão |
| P4 — Automação de aplicações | **Não iniciada** | — | Tudo |
| P5 — Modelos locais | **Não iniciada** | — | GGUF, hardware, streaming, offline |
| P6 — Provedores externos / router | **Não iniciada** | — | Adaptadores, credenciais, fallback, custo |
| P7 — Agent Core e tarefas | **Parcial** | `AgentCore` com política, auditoria, revalidação; composition root A-02 | Planejador, limites de passos, pausa/cancelamento/retomada, ciclo completo |
| P8 — MCP e Skills | **Não iniciada** | — | Client/Server MCP e carregador de Skills |
| P9 — Aplicativo desktop | **Parcial** | P9.1: `apps/desktop/ui` (Tauri 2 + TS); P9.8a: ponte REST local com token sobre `DesktopApplication.run_tool` | P9.2–P9.7, P9.8b (sidecar/token por sessão) e build Tauri |
| P10 — Operar/Workspace | **Não iniciada** | — | Tudo |
| P11 — Segurança/autonomia/qualidade | **Parcial** | PC-004.3/PC-004.3.1: policy, paths, hard links, auditoria encadeada, 321 testes | Prompt injection, evals, recuperação, recursos, parada de emergência |
| P12 — Sincronização Android | **Não iniciada** | — | Pareamento, canal seguro, sync |
| P13 — Empacotamento/distribuição | **Não iniciada** | — | Build reproduzível, instalador, atualização, desinstalação |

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

## 3. Próximas missões recomendadas

A ordem abaixo respeita dependências técnicas e evita expor operações de risco
antes de existir aprovação, auditoria e isolamento mínimos.

1. **P0.2/P0.3 — instalar e validar a toolchain Tauri**
   - Instalar Rust/cargo e o MSVC Build Tools (exige admin/UAC no PC).
   - `npm install` e `npm run build` já foram validados; falta
     `npm run tauri dev` e `npm run tauri build`.
   - Sem essa missão, o `mauxSI.exe` não pode ser gerado.

2. **P9.8b — produção da ponte (sidecar + token por sessão)**
   - P9.8a já entrega a ponte REST em loopback com token, CORS, limite de corpo
     e execução via `DesktopApplication.run_tool`, validada no navegador real;
     `apps/desktop/dev.ps1` sobe tudo com um comando e valida via `-SelfTest`.
   - Falta o shell Tauri iniciar a ponte como sidecar, gerar o token por sessão e
     injetá-lo na UI; depois CSP/hardening de produção (P11/P13).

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

- **Rust ausente** bloqueia build Tauri e a geração do `.exe`.
- **Sem sandbox/isolamento de processo**: código Python no mesmo processo não é
  isolado; a auditoria é local e detectável, não inviolável.
- **Sem composition root de produção para escrita**: a A-02 monta apenas READ;
  ferramentas de escrita/execução continuam fora.
- **`require_audit` agora é obrigatório no composition root**, mas composições
  futuras precisam manter essa propriedade.
- **Hardware modesto** (4 núcleos, ~8 GB): P5 exigirá modelos quantizados e
  avaliação de recursos.
- **Sem relatório formal P1 PC/Cell** e sem propostas em `docs/contract-changes/`;
  mudanças compartilhadas continuam proibidas unilateralmente.

## 5. Critério para declarar o `mauxSI.exe` pronto

Somente quando P9 e P13 estiverem concluídas com evidência de build, instalação
limpa, atualização, testes de segurança e relatório final — e não apenas porque
o esqueleto existe.
