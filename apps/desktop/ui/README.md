# mauxSI desktop — UI (P9.1)

Esqueleto da interface do `mauxSI.exe`, conforme `docs/ROADMAP_PC.md` (P9.1).
Esta fase entrega **apenas a estrutura** Tauri 2 + TypeScript, sem lógica de
agente e sem executar ferramentas.

## O que existe

- `index.html` com os ambientes **Chat** e **Operar** (abas estáticas).
- Painel de **Status** com o botão "Verificar conexão" (ainda sem ponte real).
- `src/lib/bridge.ts` com o contrato tipado da futura ponte com o núcleo Python.
- `src-tauri/` com o esqueleto Rust/Tauri 2 e a capability mínima `core:default`.
- O composition root Python (A-02) fica em `apps/desktop/composition.py` e é
  exercised por `python -m apps.desktop ...`.

## O que NÃO existe nesta fase

- Conversa real, histórico, memória, modelos (P9.4–P9.7).
- Ponte UI ↔ núcleo Python (REST/WebSocket) — P9.8.
- Workspace autônomo, terminal, aprovações (P10).
- Ícones, instalador e assinatura (P13).
- CSP definitiva e hardening de produção (P11/P13).

## Como rodar (quando a toolchain estiver completa)

```bash
cd apps/desktop/ui
npm install
npm run tauri dev
```

A ponte real ainda é `null`; o botão "Verificar conexão" apenas informa que a
integração entra na P9.8. Nenhum comando é executado.

## Estado verificado no Windows real (2026-12-07)

| Ferramenta | Versão / estado |
|---|---|
| Node.js | 24.21.0 |
| npm | 11.19.0 |
| Tauri CLI | 2.13.0 (via `npx`) |
| WebView2 | 158.0.4370.61 |
| Rust / cargo | **ausente** |
| Python | 3.14.7 |

Por falta de Rust/cargo, **não** foram executados `npm install`, `npm run build`
nem `npm run tauri dev`. O esqueleto é estrutural e deve ser validado quando a
toolchain Rust estiver instalada. O Python e o composition root foram validados
separadamente.

## Segurança

- A UI não executa comandos, não acessa arquivos e não cria processos.
- A capability padrão é `core:default`; permissões adicionais exigem revisão.
- A ponte futura deve passar pelo `AgentCore`/`PolicyEngine` e pela auditoria,
  nunca chamar callables do registry diretamente.
