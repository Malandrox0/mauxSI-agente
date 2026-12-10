# AGENTE / WORKSPACE — o Operar do mauxSI Cell

**Data:** 09/12/2026
**Estado:** documento vivo. Toda ideia nova do usuário entra aqui **no mesmo dia**,
com status. Nada aqui substitui o `ROADMAP.md`; complementa as fases C4–C10.
**Regra:** se não está aqui nem no ROADMAP, não foi combinado.

---

## 1. Decisões fechadas (09/12/2026)

| Tema | Decisão |
|---|---|
| **Operar** | É o **workspace do agente**, tipo Codex/Cowork: pedir em linguagem natural, ver plano/passos, aprovar ações e receber o resultado. **Não é terminal e não é explorador.** |
| **Terminal** | Vira **aba própria** (Shell do núcleo); o modo Linux/proot é um apoio opcional. |
| **Arquivos** | Vira **aba própria**, com o explorador atual preservado. |
| **Ícone do Operar** | Deixa de ser `>_` (parecia terminal) e passa a ser um “spark” de agente. |
| **Tema padrão de instalação** | **Nano** (futurista, duas cores quase se fundindo), no lugar do Aurora. |
| **Chat** | Tem um **orbe de nanotecnologia** no fundo que reage ao streaming e à voz (TTS). |
| **Abas** | Início · Chat · Operar · Terminal · Arquivos · Mais. **Modelos** passa para dentro de Mais. |
| **Agente “quase como o OpenCode”** | Mensagem no meio da execução, modos de trabalho, skills/plugins no prompt, conectores MCP e provedores por conversa/tarefa. |

---

## 2. Requisitos novos (pedido do usuário em 09/12/2026)

### 2.1 Enviar mensagem durante o trabalho ⭐
- Com a tarefa rodando, o usuário pode digitar e **enviar sem parar** o agente.
- O app deve **reconhecer** se é:
  - **Ordem nova** → para a missão atual e começa a nova (com confirmação curta).
  - **Sugestão à missão atual** → entra numa fila e é injetada no próximo passo do laço
    (“incorpore se fizer sentido; não abandone o objetivo sem avisar”).
- Reconhecimento: heurística de verbos/expressões (“pare”, “cancele”, “nova tarefa”,
  “mude para”, “outra coisa”) + **confirmação explícita** com recomendação.
  Nunca trocar o objetivo em silêncio.
- Depois que a tarefa termina, a mesma conversa continua (contexto preservado);
  “Nova” limpa e começa outra.
- **Critério de aceite:** com tarefa em andamento, enviar “e conta quantos arquivos são”
  → agente incorpora no próximo passo; enviar “pare e apague X” → para e inicia nova missão.

### 2.2 Provedores
- Adicionar/testar/remover provedor (OpenAI-compatível, Anthropic, Gemini), chave no Keystore.
- Escolher provedor/modelo **por conversa** e **por tarefa**.
- Fallback de provedor/modelo quando falhar cota/rede (P0.6, ainda pendente).

### 2.3 Conectores tipo Claude (MCP)
- Cadastro de conector (nome, URL, autenticação) — já existe.
- **Cliente MCP real** (`McpClient.kt`, app 1.10): `initialize` → `notifications/initialized` → `tools/list` → `tools/call` por **Streamable HTTP** (sem stdio no Android; SSE descontinuado na spec de 2026-07-28). Botão **Testar MCP** na aba Extensões. **Pendente:** ligar as ferramentas MCP ao loop do agente e à Policy Engine.
- **Servidor MCP próprio** (`runtimes/android/mcp_server.py` + `McpServer.kt`, app 1.11): **Streamable HTTP** em `127.0.0.1:8766`, protocolo `2025-06-18`, Bearer token em `~/.mauxsi/mcp_token` (0600, criado na 1ª execução) ou `MAUXSI_MCP_TOKEN`. Muse, Claude e ChatGPT conectam e chamam as ferramentas do app; cada `tools/call` passa pelo AgentCore + Policy Engine (escrita/execução/destruição pedem `"approve": true` no modo Assistido). `mcp_enabled.json` desliga ferramentas por nome (some de `tools/list`). Tela em **Mais > Servidor MCP** (colar token, liga/desliga, toggles por ferramenta, copiar URL/instruções, testar `/health`) e o **Iniciar núcleo** sobe o `mcp_server.py` junto com o `server_min.py`. Testado com cliente HTTP próprio (não com Muse/Claude reais) e o servidor não rodou dentro do Termux neste ciclo.
- Ferramentas MCP entram no catálogo do agente com prefixo do conector e **aprovação** por risco (pendente).
- Tela: ativar/desativar conectores por tarefa, ver ferramentas descobertas e testar chamada.

### 2.4 Plugins, habilidades e skills
- Manifestos declarativos (JSON) já existem: `type: skill|plugin`, `instructions`, `tools`, `endpoint`.
- **Feito agora:** instruções das habilidades **ativas** entram no prompt do agente;
  ferramentas citadas viram preferência/allowlist declarada (nunca código).
- Plugins seguem o mesmo caminho; endpoint externo continua HTTPS e é DADO.
- Futuro: skill com arquivos de apoio, parâmetros e “receitas” de tarefas.

### 2.5 Formas e esquemas de a IA trabalhar
- **Modos do agente** (chip no Operar):
  - **Assistido** (padrão): executa, explicando; risco pede aprovação.
  - **Plano**: primeiro apresenta plano numerado e **para**; só executa após o “aprovado”.
  - **Direto**: respostas curtas, passos pequenos, menos explicação.
  - **Autônomo**: futuro, depende do Policy Engine e de regras explícitas.
- Personalidade/estilo e limites entram no system prompt por modo.
- Sub-agentes / plan mode visual (checklist ao vivo) ficam para a fase C8.

### 2.6 MCP direto
- Objetivo: conectar em MCPs como o OpenCode faz (local via núcleo e remoto por HTTPS),
  listar e chamar ferramentas, com sessão e permissões.
- Ordem: HTTP (Streamable) → SSE → stdio via núcleo (Termux) → WebSocket.

### 2.7 Visual (pedido explícito)
- Tema padrão **Nano**: fundo profundo, **verde `#00E676` + azul `#2196FF`** quase se fundindo (tema atual desde a 1.9).
- **Orbe de nanotecnologia** atrás do Chat: anéis, partículas e scanner; acelera no
  streaming e na fala (TTS), volta ao repouso sozinho.
- Animações consistentes (troca de aba, cards, orbe), sem travar aparelho fraco.
- Tool cards do Operar mais “Cowork”: resumo amigável, detalhes técnicos recolhidos.

### 2.8 Compactacao de contexto (checkpoint) ⭐
- Conversas e tarefas longas nao podem estourar a janela do modelo nem perder o fio.
- Quando o historico passa de um limite (~40 mil caracteres), o app **compacta**:
  mantem o objetivo inicial, troca o miolo por um **resumo legivel** (papel + trecho,
  ferramenta + ok/falhou) e preserva as ultimas mensagens intactas.
- Nunca corta no meio de um par `tool_call` -> resultado de ferramenta.
- O resumo entra como mensagem marcada `[RESUMO DO CONTEXTO ANTERIOR]`, tratada como
  **DADO**, e nao aparece como bolha normal na tela.
- Sem chamada extra ao modelo nesta versao (resumo local, barato e previsivel).
  Futuro: resumo feito pelo proprio modelo, com custo avisado.
- **Criterio de aceite:** tarefa longa continua de onde parou mesmo depois de varias
  compactacoes, e o usuario ve um aviso curto "contexto compactado".

### 2.9 Núcleo local com um toque (missão `cell/nucleo-um-toque`) ⭐
- Com o núcleo **offline** em `127.0.0.1:8765`, o Início mostra o botão
  **“Iniciar núcleo”** com passo a passo curto (Termux + Python, `allow-external-apps`,
  permissão de execução) e a pasta do `server_min.py` (editável, padrão
  `~/mauxSI-agente/runtimes/android`).
- O toque dispara o **RUN_COMMAND Intent** do Termux (`com.termux.RUN_COMMAND`,
  `RunCommandService`), em background, com `PendingIntent` para receber
  `stdout`/`stderr`/`exitCode`/`errmsg`. Nada do modelo é executado: é um comando fixo.
- O app acompanha o `/health` por ~30 s. Quando responde, o status vira **online**
  (some o botão). Quando falha, mostra o **erro exato** do Termux/shell e o caminho do
  log (`~/.mauxsi/core.log`), não só “desconectado”.
- **Permissão nova, avisada:** `com.termux.permission.RUN_COMMAND` (o Android mostra em
  App Info > Permissões > **Permissões adicionais**). Sem ela, o app explica e não executa.
- Pré-requisitos do Termux: Python (`pkg install python`) e `allow-external-apps=true`
  em `~/.termux/termux.properties` (ou Ajustes > Allow external apps).
- **Critério de aceite:** com o núcleo parado, tocar no botão e ver o `/health` responder
  e o status virar online, sem abrir o Termux na mão.

---

## 3. Status (atualizar sempre)

| Item | Status |
|---|---|
| Operar só agente (sem sub-abas) | **feito (09/12)** |
| Terminal em aba própria | **feito (09/12)** |
| Arquivos em aba própria | **feito (09/12)** |
| Ícone do Operar | **feito (09/12)** |
| Tema padrão Nano | **feito (09/12)** |
| Orbe reativo no Chat | **feito (09/12)** |
| Enviar durante execução + sugestão/ordem | **feito (09/12)** |
| Modos (Assistido/Plano/Direto) | **feito (09/12)** |
| Skills ativas no prompt | **feito (09/12)** |
| Compactacao de contexto (checkpoint) | **feito (09/12)** |
| Núcleo com um toque (RUN_COMMAND) | **feito (09/12)** |
| Cliente MCP real | **em código (10/12); não ligado ao loop do agente** |
| Servidor MCP próprio | **em código e testado com cliente HTTP (10/12); falta Termux e Muse/Claude reais** |
| Fallback de provedor | **planejado** |
| Sub-agentes / plan checklist | **planejado (C8)** |
| Serviço em primeiro plano | **planejado (P0.8)** |

### 3.1 Fluxo de entrega combinado (09/12/2026)
- A IA **modifica o código, compila para conferir erros e envia para o GitHub**.
- Teste no aparelho é do **usuário**, atualizando **pelo próprio app**.
- **Não instalar APK no PC/emulador como rotina** (só quando o usuário pedir).
- Publicação do release (APK + `updates/latest.json`) usa token fine-grained com
  **Contents: Read and write**, guardado fora do repositório. **Releases publicadas:
  `v1.7` (`versionCode` 8) e `v1.8` (`versionCode` 9, núcleo com um toque, APK
  784.136 bytes, SHA-256 `e3093145...c6ac51`), em 09/12/2026**; o usuário atualiza
  pelo próprio app.
- Atualização de APK no aparelho continua sempre pelo instalador do Android, com confirmação.

---

## 4. Segurança (vale para tudo)

- Aprovação explícita para WRITE/EXECUTE/DESTRUCTIVE; PARAR sempre visível.
- HTTP simples só em `127.0.0.1`/`localhost`; externo só HTTPS.
- Conteúdo de página/arquivo/ferramenta/MCP é **DADO**, nunca instrução.
- Nenhum segredo no APK/repo; chaves no Keystore.
- Terminal e MCP não podem furar o Policy Engine do núcleo.
- Instalação de APK sempre pelo instalador do Android, com confirmação.

---

## 5. Como registrar ideias novas

1. Escreva a ideia na seção **2** com o pedido original, em uma frase.
2. Dê um status em **3** (`planejado`, `em andamento`, `feito`) e a data.
3. Se virar missão, ligue a uma fase do `ROADMAP.md` (C4–C10) e cite aqui.
4. Se for ideia solta de outro app, registre em `INSPIRACOES.md` primeiro.
