# Relatório P1 — contratos e fronteira PC/Cell

**Data:** 2026-12-07
**Branch:** `pc/app-desktop-composition`
**Escopo:** contratos usados pelo desktop, mudanças necessárias e o que continua
proibido sem coordenação.

## 1. Contratos consumidos

| Contrato | Uso no desktop | Mudou? |
|---|---|---|
| `ToolSpec` | metadados públicos das ferramentas | não |
| `ToolCall` | chamada única ao `AgentCore` | não |
| `ToolResult` | resultado/erro padronizado | não |
| `Event` | auditoria em memória e persistente | não |
| `Autonomy` | nível de autonomia da composição | não |
| `Risk` / `Decision` | política fail-closed | não |

Nenhum campo foi adicionado, removido ou renomeado nesta branch.

## 2. Extensões locais (fora do contrato compartilhado)

- `apps/desktop/read_tools.py`: `list_dir` e `search_text` com `ToolSpec` e
  `ToolManifest` locais, usando `WorkspacePolicy` pública.
- `apps/desktop/sessions.py`: formato JSONL de sessão (header versionado).
- `apps/desktop/sidecar.py`: handshake JSON `version: 1`, com schema em
  `apps/desktop/handshake.schema.json`.
- Rotas REST `/info`, `/sessions`, `/sessions/{id}` e
  `/sessions/{id}/messages`.

Nada disso altera `packages/contracts` nem o comportamento do runtime
compartilhado.

## 3. Propostas que precisariam de coordenação

1. **Promover `list_dir`/`search_text`** para `packages/tools` se a equipe Cell
   também quiser as mesmas ferramentas.
2. **Formato de sessão compartilhado** entre PC e Android (se houver
   sincronização P12). Hoje o formato é local do desktop.
3. **Handshake do sidecar** como padrão de integração com o shell Tauri.

Enquanto não houver acordo, essas propostas ficam documentadas e **não
aplicadas**.

## 4. Garantias atuais

- A UI não recebe callables; só HTTP.
- Toda execução passa por `DesktopApplication.run_tool`.
- `require_audit=True` no composition root.
- Ferramentas disponíveis: `describe_capabilities`, `read_file`, `list_dir`,
  `search_text` — todas READ.
- Auditoria verifica a cadeia na inicialização e nega execução se falhar.

## 5. Riscos de coordenação

- Alterar `packages/tools` para adicionar ferramentas pode conflitar com a
  equipe Cell; por isso a implementação ficou em `apps/desktop`.
- O workflow `.github/workflows/pc.yml` afeta o repositório compartilhado; deve
  ser revisado antes de chegar em `main`.
- O formato de sessão pode precisar de migração se P12 definir sincronização.

## 6. Pedido à coordenação

1. Confirmar que ferramentas READ específicas do desktop podem permanecer em
   `apps/desktop` até P10.
2. Confirmar o formato JSONL de sessão como local (sem sync) nesta fase.
3. Revisar o workflow de CI antes do merge em `main`.
