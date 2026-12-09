# ADRs do desktop PC (P9/P13)

Decisões arquiteturais tomadas durante a construção do `mauxSI.exe`. Cada ADR
registra contexto, decisão e consequência. Nada aqui altera contratos
compartilhados.

## ADR-001 — Ponte REST local em loopback

**Contexto:** a UI Tauri/WebView precisa falar com o núcleo Python sem expor
callables nem abrir porta de rede.

**Decisão:** servidor HTTP em `127.0.0.1`, token obrigatório em `/tools`,
`/run` e `/sessions`, CORS com allowlist (Vite e Tauri), corpo máximo de 64 KB,
`Connection: close`, timeout de socket e erros sem stack trace.

**Consequência:** simples de depurar e testar no navegador; não há TLS porque o
tráfego não sai da máquina. O token é a fronteira de autorização.

## ADR-002 — Token por sessão em arquivo

**Contexto:** token em `argv` aparece em lista de processos; token no bundle ou
em variável global vaza com facilidade.

**Decisão:** o sidecar gera um token por execução, grava em
`%LOCALAPPDATA%\mauxSI\runtime\bridge-token.txt` e publica um handshake JSON com
o caminho do arquivo (nunca o token). O shell lê o arquivo antes de chamar a
ponte e o sidecar apaga o token ao encerrar.

**Consequência:** reduz exposição em `argv`/stdout. A ACL do arquivo depende do
perfil do usuário; administradores locais ainda conseguem ler. Rotação é por
sessão, não por requisição.

## ADR-003 — Sessões em JSONL por arquivo

**Contexto:** histórico precisa ser simples, auditável e resistente a corrupção
parcial.

**Decisão:** uma sessão = um `.jsonl` com header versionado e mensagens; escrita
atômica (`tmp` + `replace`), `fsync`, limite de 5000 mensagens e 64 KB por
mensagem. Raiz padrão `%LOCALAPPDATA%\mauxSI\sessions`.

**Consequência:** fácil de inspecionar e recuperar; não é um banco. Concorrência
entre processos não é coordenada por lock de SO (apenas lock em processo).

## ADR-004 — Sidecar com handshake

**Contexto:** o shell Tauri precisa saber URL/porta/token sem embutir segredo.

**Decisão:** `python -m apps.desktop.sidecar` sobe app + ponte, imprime um JSON
(`service`, `version`, `url`, `pid`, `started_at`, `token_file`) e escreve o
mesmo conteúdo em `--handshake-file` quando pedido. O shell inicia, lê o
handshake, lê o token e injeta na UI.

**Consequência:** o Rust pode ser implementado sem repassar segredo por
argumento. O contrato do handshake é versionado (`version: 1`) e fixado em
`apps/desktop/handshake.schema.json`, com teste de contrato em
`tests/pc/test_desktop_handshake_contract.py`.

## ADR-005 — Ferramentas READ específicas do desktop

**Contexto:** `list_dir`/`search_text` são úteis, mas `packages/tools` é
compartilhado.

**Decisão:** implementar em `apps/desktop/read_tools.py`, usando apenas APIs
públicas de `security` (`WorkspacePolicy`), e registrar no composition root com
manifesto local. Nenhuma mudança em contratos compartilhados.

**Consequência:** a equipe PC avança sem bloquear a Cell. Se as ferramentas
forem promovidas para o núcleo comum, vira proposta em `docs/contract-changes/`.

## ADR-006 — UI sem callables

**Contexto:** a UI é a parte mais exposta a conteúdo não confiável.

**Decisão:** a UI só conhece HTTP (`/health`, `/info`, `/tools`, `/run`,
`/sessions`). Toda execução passa por `DesktopApplication.run_tool` e, portanto,
por `AgentCore`, `PolicyEngine` e auditoria. Nenhum endpoint executa função
arbitrária.

**Consequência:** comprometer a UI não dá acesso direto a callables; ainda dá
para chamar ferramentas READ dentro do workspace enquanto o token for válido.

## ADR-007 — Escrita/execução permanecem desligadas

**Contexto:** o roadmap (P3/P10) prevê terminal e escrita.

**Decisão:** nesta fase só existem ferramentas READ. Habilitar escrita/execução
exige sandbox/isolamento, checkpoint/reversão, aprovação explícita e testes de
falha (COM-PC-11).

**Consequência:** o app é útil para inspeção, mas não é um executor autônomo
ainda. Isso é intencional.

## ADR-008 — Python embeddable dentro do app

**Contexto:** o sidecar usa só a biblioteca padrão, mas o app não pode exigir
Python instalado na máquina do usuário.

**Decisão:** empacotar o runtime oficial *embeddable* do python.org
(`3.14.7`, x64) em `resources/sidecar/`, junto com o código de `apps`,
`packages` e `runtimes`. O `_pth` inclui `app`, e o Rust inicia
`sidecar/python.exe -m apps.desktop.sidecar`. Não usamos PyInstaller nesta fase.

**Consequência:** o instalador cresce ~13–20 MB, mas o app fica
auto-suficiente e reprodutível. Se surgirem dependências externas, PyInstaller
ou outro congelador volta à mesa.

## ADR-009 — Shell Tauri inicia e encerra o sidecar

**Contexto:** a UI precisa da URL/token da ponte sem embutir segredo no bundle.

**Decisão:** no `setup` do Tauri, o Rust cria diretórios em
`app_local_data_dir`, inicia o sidecar com `--handshake-file` e `--token-file`,
espera o handshake (até 20 s) e expõe `bridge_config` para a UI. Em
`RunEvent::Exit`, mata o processo e apaga token/handshake. Em debug, aceita
`MAUXSI_SIDECAR_DIR` para rodar os recursos direto de `src-tauri`.

**Consequência:** o app instalado não depende de configuração manual de
ambiente. Se o sidecar falhar, a UI mostra o erro e nenhuma ferramenta executa.
