# ROADMAP DA EQUIPE CELL (ANDROID) — v1.0

Projeto: Agente de IA multiplataforma (Chat + Operar)
Equipe: usuário + IA auxiliar (planeja e escreve as missões) + OpenCode (operador no celular)
Regra de ouro: a IA auxiliar PENSA e ESCREVE a missão; o OpenCode EXECUTA no celular; o usuário APROVA e testa.

---

## 0. COMO AS DUAS EQUIPES TRABALHAM SEM SE ATRAPALHAR

- Repositório Git único (monorepo). PC e Cell clonam o mesmo repositório.
- **Pasta `packages/contracts` é a fronteira.** Só muda por "Pedido de Mudança de Contrato" (arquivo em `docs/contract-changes/`). As duas equipes precisam concordar. Cada mudança sobe a versão (0.1 → 0.2…).
- Cada equipe só edita suas pastas:
  - Cell: `runtimes/android`, `apps/android`, `docs/cell`, `tests/cell`
  - PC: `runtimes/desktop`, `apps/desktop`, `docs/pc`, `tests/pc`
  - Compartilhado (mudança só com acordo): `packages/*`, `services/*`
- Branches: `cell/<missao>` e `pc/<missao>`. Nada vai direto para `main` sem testes passando.
- Cada missão termina com um **Relatório de Missão** (modelo na seção 3) colado de volta na IA auxiliar.
- Conversas separadas: uma conversa por equipe, e dentro dela uma por fase. Isso mantém o contexto pequeno e evita estourar limite.

## 1. ESTRATÉGIA TÉCNICA DO CELL (decisão importante)

O núcleo (Agent Core) é Python. **Python roda no Android via Termux.** Então o Cell avança em 3 estágios, cada um útil sozinho:

- **Estágio A — Termux (CLI):** núcleo Python + modelos + ferramentas rodando no Termux, controlado pelo OpenCode. Rápido, valida tudo sem escrever Kotlin.
- **Estágio B — App Kotlin (casca):** interface Chat/Operar, serviço em primeiro plano, conversa com o núcleo por HTTP/WebSocket local.
- **Estágio C — Poderes do sistema:** Acessibilidade, Shizuku, root, captura de tela, controle de interface.

Verificar na Fase C0 (não presumir): se o OpenCode instala e roda no Termux do aparelho, qual a RAM disponível e se llama.cpp compila.

## 2. FASES E MISSÕES

### FASE C0 — Preparação do celular (Estágio A)
**Objetivo:** celular pronto para trabalhar, com o OpenCode operando.
- C0.1 Instalar Termux (F-Droid/GitHub, não a versão antiga da Play Store), Termux:API, git, python, nodejs, clang, cmake, make.
- C0.2 Instalar e configurar o OpenCode no Termux; conectar a um provedor de modelo; testar criar/editar/mover arquivo.
- C0.3 Clonar o repositório; rodar `python tests/test_core.py` (os 8 testes da Missão 1 devem passar).
- C0.4 Gerar `docs/cell/DEVICE_PROFILE.md`: modelo, Android, RAM livre, armazenamento, CPU/arquitetura, root (sim/não), Shizuku (sim/não), bateria.
**Aceitação:** testes passam no celular; perfil do aparelho preenchido; OpenCode editou um arquivo e fez commit.

### FASE C1 — Capacidades do runtime (descoberta honesta)
**Objetivo:** o runtime sabe o que PODE e o que NÃO PODE fazer.
- C1.1 Contrato `RuntimeCapabilities` (proposto à equipe PC): lista de capacidades com estado (disponível / indisponível / requer permissão) e motivo.
- C1.2 Detector Android: pasta do Termux, armazenamento compartilhado (`termux-setup-storage`), Termux:API, root, Shizuku, acessibilidade (por ora "indisponível").
- C1.3 Mensagens claras ao usuário: "recurso X indisponível; requisito Y".
**Aceitação:** relatório JSON de capacidades correto no aparelho real; nunca presume acesso a `/data/app` ou dados de outros apps.

### FASE C2 — Ferramentas de arquivos e terminal (Termux)
- C2.1 Ferramentas: `read_file`, `write_file`, `list_dir`, `move`, `copy`, `delete`, `search_text`, `make_dir`. **Feito (07/12/2026):** `runtimes/android/file_tools.py`, 22 testes em `tests/cell/test_file_tools.py`; **validado no Termux em 08/12/2026** (smoke).
- C2.2 Ferramenta `run_command` (shell do Termux) com timeout, limite de saída e diretório de trabalho restrito. **Feito (08/12/2026):** `runtimes/android/command_tool.py`, 17 testes em `tests/cell/test_command_tool.py`; risco EXECUTE, ambiente sem tokens, `runtime_tools.py` junta arquivos + terminal.
- C2.3 **Checkpoint/desfazer:** antes de escrever/apagar, guardar cópia para reverter (lixeira do agente). **Feito:** lixeira em `~/.mauxsi/trash`, ferramentas `undo` e `trash_list`.
- C2.4 Cada ferramenta declara risco (READ/WRITE/EXECUTE/DESTRUCTIVE) e passa pelo Policy Engine. **Feito:** leitura READ, escrita WRITE, execução EXECUTE, `delete`/`undo` DESTRUCTIVE; guarda própria cobre `src`/`dst` e `cwd`.
**Aceitação:** testes unitários por ferramenta; apagar sem aprovação é negado no nível Assistido; desfazer restaura o arquivo. **C2 concluída e validada no aparelho em 08/12/2026 (39 testes + ensaio real no Termux; 52 verdes no PC).** Detalhes: `docs/cell/FERRAMENTAS.md`.

### FASE C3 — Modelos locais no celular (GGUF)
- C3.1 Compilar llama.cpp no Termux (ou usar binário compatível); registrar versão e flags.
- C3.2 Importar modelo GGUF de uma pasta; ler metadados (nome, quantização, contexto). **Feito no app e no PC (08/12/2026):** `runtimes/android/gguf.py` (cabeçalho v2/v3, metadados escalares, para no tokenizer, 16 testes) e `GgufInfo.kt` (mesma leitura no APK) com importação por SAF; a importação **nunca** é bloqueada por RAM.
- C3.3 Verificador de hardware: sugere modelos que cabem na RAM (ex.: classes 1B–4B quantizados); avisa quando não cabe. **Feito (08/12/2026):** `runtimes/android/model_catalog.py` + `ModelCatalog.kt` usam RAM total/livre, armazenamento, ABI, núcleos e SDK reais; veredito `fits`/`tight`/`no_ram`/`no_storage`; 15 testes Python. Catálogo Q4_K_M com tamanhos reais do Hugging Face e download via `DownloadManager` para `Download/mauxsi/models`.
- C3.4 Carregar/descarregar, geração com streaming, parâmetros (temperatura, contexto, threads).
- C3.5 **Benchmark no aparelho:** tokens/s, RAM usada, temperatura/bateria. Salvar em `docs/cell/BENCHMARKS.md`.
- C3.6 Modo offline completo: conversa funcionando sem internet.
**Aceitação:** um modelo pequeno responde offline, com métricas registradas; descarregar libera memória.

### FASE C4 — Chamada de ferramentas por modelos pequenos
Modelos locais pequenos erram formato. Esta fase é o que separa "chat" de "agente".
- C4.1 Saída estruturada com gramática (GBNF/JSON schema) para garantir JSON válido de chamada de ferramenta.
- C4.2 Laço do agente: pensar → escolher ferramenta → Policy Engine → executar → observar → repetir, com limite de passos.
- C4.3 Reparo de erro: se a chamada vier inválida, reenviar com a mensagem de erro (máx. N tentativas).
- C4.4 Compactação de contexto: resumir histórico para caber na janela pequena do modelo.
**Aceitação:** conjunto de 20 tarefas simples (criar arquivo, listar pasta, buscar texto) com taxa de sucesso medida e registrada.

### FASE C5 — APIs externas e Model Router (versão Android)
- C5.1 Adaptadores de provedores (OpenAI-compatível primeiro, depois outros) usando o mesmo contrato do PC.
- C5.2 Chaves guardadas com segurança (no Termux: arquivo com permissão restrita; no app: Android Keystore). Nunca em texto aberto no Git. **Feito no app (08/12/2026):** `SecureStore.kt` + `KeystoreCipher.kt` (AES-GCM, Keystore API 23+; fallback privado em API 21/22), chave nunca logada, UI mostra só os últimos 4 caracteres. Falta o lado Termux.
- C5.3 Router: local vs. nuvem por tarefa, privacidade, bateria, conectividade; fallback automático.
- C5.4 Contagem de tokens e custo estimado, com orçamento máximo por sessão.
**Aceitação:** mesma tarefa roda local e via API; queda de internet aciona o modelo local.

### FASE C6 — Servidor local do runtime e MCP
- C6.1 Servidor HTTP/WebSocket local (somente 127.0.0.1 por padrão) que expõe o núcleo e o fluxo de eventos. **Feito no mínimo (08/12/2026):** `server_min.py` expõe `GET /health`, `GET /tools` e `POST /tool` com Policy Engine e aprovação explícita; app consome os três.
- C6.2 MCP Client: conectar servidores MCP, descobrir e chamar ferramentas com permissão. **Parcial (08/12/2026):** área de conectores no app (nome, URL, auth, teste de conexão) e manifesto de plugin; o protocolo MCP completo (descoberta/chamada) ainda não.
- C6.3 MCP Server: expor as ferramentas do celular, com autenticação e auditoria.
**Aceitação:** um cliente MCP externo lista e chama `read_file` no celular; chamada negada fica registrada.

### FASE C7 — Estágio B: App Kotlin (casca)
- C7.1 Projeto Android (Kotlin + Jetpack Compose), serviço em primeiro plano com notificação, que inicia/para o núcleo. **Parcial (08/12/2026):** projeto Kotlin sem AppCompat/Compose (Activity + XML/vetores + painéis programáticos), 5 abas, atualização in-app; serviço em primeiro plano que inicia/para o núcleo ainda não.
- C7.2 Tela **Chat**: conversas, histórico, seleção de modelo, anexos. **Parcial (08/12/2026):** chat com histórico em memória, TTS/STT, onda de voz; seleção de modelo e anexos ainda não.
- C7.3 Tela **Operar**: painel de tarefas, execução em tempo real, explorador de arquivos, histórico de ações, botões de aprovar/negar/cancelar/retomar. **Parcial (08/12/2026):** listar/ler/buscar/apagar/nova pasta/desfazer/escrever/copiar/mover (ferramentas `write_file`, `copy`, `move` com aprovação) e `run_command` com diálogo de aprovação, histórico local e parada de emergência; explorador visual e cancelar/retomar por tarefa ainda não.
- C7.4 Continuidade configurável: sessões compartilhadas ou separadas, importar conversa para Operar, enviar relatório para o Chat (contrato `Session`).
- C7.5 Telas de Configurações: provedores, modelos, nível de autonomia, regras. **Parcial (08/12/2026):** aba **Mais** com temas (4 embutidos + JSON da comunidade), provedores de IA (chave cifrada), conectores, habilidades/plugins, voz e segurança; nível de autonomia e regras ainda não.
**Aceitação:** APK instalável; fluxo Chat → Operar → relatório de volta ao Chat funciona no aparelho.

### FASE C8 — Estágio C: poderes do sistema
Ordem do mais seguro ao mais arriscado; cada item só liga com permissão explícita.
- C8.1 Storage Access Framework / MediaStore (arquivos fora do Termux, com consentimento). **Parcial (08/12/2026):** SAF para importar GGUF, tema e manifesto de habilidade/plugin, com permissão persistente e leitura limitada; MediaStore ainda não.
- C8.2 Serviço de Acessibilidade: ler a árvore da tela, tocar, rolar, digitar. Aviso claro ao usuário.
- C8.3 Captura de tela e leitura visual (modelo com visão ou OCR).
- C8.4 Shizuku: comandos de nível ADB (listar/gerenciar apps, configurações) com permissão do usuário.
- C8.5 Root (opcional): somente se existir e estiver autorizado; política separada e mais restritiva.
- C8.6 Voz: entrada (STT) e saída (TTS), local quando possível. **Parcial (08/12/2026):** TTS e ditado do próprio Android no app, com botão de parar e onda visual; STT/TTS locais (whisper.cpp/Piper) ainda não.
**Aceitação:** agente abre um app e executa uma sequência simples por Acessibilidade, com cada passo visível no painel.
Nota: distribuição via APK/GitHub/F-Droid. Acessibilidade para automação pode ter restrições na Google Play.

### FASE C9 — Sincronização com o PC
- C9.1 Identidade do dispositivo e pareamento (QR/código), chaves criptografadas.
- C9.2 Rede local (descoberta + conexão) e depois internet via servidor remoto.
- C9.3 Sincronização incremental de conversas, memória, skills, regras e tarefas autorizadas; resolução de conflitos; revogação.
- C9.4 Usar o PC como "hospedeiro de modelo" para o celular (modelo grande no PC, celular como cliente).
**Aceitação:** tarefa iniciada no celular continua no PC e vice-versa; credenciais nunca trafegam em texto aberto.

### FASE C10 — Qualidade, segurança e entrega
- C10.1 Suíte de testes no aparelho (lista da seção 4).
- C10.2 Revisão de segurança (seção 5).
- C10.3 Desempenho: consumo de bateria, térmica, memória em uso prolongado.
- C10.4 Instalador/APK assinado, guia de instalação, atualização.
**Aceitação:** relatório final com evidências; nada declarado "pronto" sem teste registrado.

## 3. MODELOS DE DOCUMENTO

### 3.1 Missão (a IA auxiliar escreve, o OpenCode executa)
```
MISSÃO: <código e nome>
OBJETIVO: <1–2 frases>
ARQUIVOS PERMITIDOS: <lista; nada fora dela>
PASSOS: <numerados, pequenos>
NÃO FAZER: <ex.: não alterar packages/contracts>
TESTES: <comandos exatos para rodar>
ACEITAÇÃO: <critérios verificáveis>
AO TERMINAR: rodar os testes e colar o RELATÓRIO abaixo.
```

### 3.2 Relatório de Missão (o OpenCode preenche)
```
MISSÃO: <código>
ARQUIVOS CRIADOS/ALTERADOS: <lista>
COMANDOS RODADOS E SAÍDA RESUMIDA: <...>
TESTES: <passou/falhou, quantos>
PROBLEMAS E DECISÕES: <...>
PENDENTE: <...>
```

## 4. TESTES ESSENCIAIS NO APARELHO
Modelo local offline · API externa · queda de internet com fallback · Policy Engine por nível · apagar com desfazer · MCP Client/Server · Chat→Operar (compartilhado e separado) · cancelar e retomar tarefa · sincronização com PC · bateria/temperatura em uso longo.

## 5. SEGURANÇA (não negociável)
- Segurança obrigatória vale até na autonomia Total (caminhos protegidos, dados de outros apps).
- **Defesa contra prompt injection:** texto vindo de páginas, arquivos e apps é DADO, nunca instrução. Ações sensíveis motivadas por conteúdo externo exigem confirmação.
- **Botão de parada de emergência** sempre visível no Operar: cancela tudo imediatamente.
- Log de auditoria de toda ação (quem pediu, o que rodou, resultado).
- Skills e extensões inspecionadas antes de ativar; sem permissão irrestrita por instalar.
- Segredos fora do Git (`.gitignore` + verificação automática).

## 6. ITENS QUE FALTAVAM NO ROADMAP MESTRE (SUGESTÃO DE INCLUSÃO)
1. **Suíte de avaliação (evals):** tarefas-padrão com nota, para medir se o agente melhora ou piora a cada mudança. É o que mais separa um bom agente de um mediano.
2. **Checkpoint e desfazer** em toda ação que altera arquivos.
3. **Defesa contra prompt injection** e confirmação para ações motivadas por conteúdo externo.
4. **Compactação de contexto e memória em camadas** (curta, de sessão, de longo prazo) para modelos pequenos.
5. **Saída estruturada com gramática** para tool-calling confiável em modelos locais.
6. **Gestão de bateria, térmica e RAM** no Android (agendar tarefas pesadas, pausar quando esquenta).
7. **Orçamento de tokens/custo e limites** por sessão e por agente.
8. **Observabilidade:** logs estruturados, linha do tempo de eventos, exportar relatório de sessão.
9. **Modo "plano antes de agir":** o agente mostra o plano e o usuário aprova antes de tarefas longas.
10. **Botão de parada de emergência** e modo seguro.
11. **Licença, política de privacidade e estratégia de atualização** (hoje listadas como pendência).
12. **Qualidade de personalidade e estilo:** arquivo de "diretrizes de comportamento" do agente (tom, honestidade, quando perguntar, quando agir), versionado e testado nos evals. É assim que se aproxima do jeito de trabalhar dos grandes assistentes.

## 7. ORDEM RECOMENDADA DE EXECUÇÃO
C0 → C1 → C2 → C3 → C4 (marco: **agente funcionando offline no celular via Termux**) → C5 → C6 → C7 (marco: **app com Chat e Operar**) → C8 → C9 → C10.

---

## 8. NOTAS DE EXECUÇÃO NO CELL (adicionadas na prática; não fazem parte do roadmap v1.0 original)

- **Aparelho de teste:** 4 GB de RAM, Snapdragon 4 Gen 1. Na C3, a faixa realista de modelos locais é 0,5B a 1,5B quantizados (a nuvem será o caminho principal).
- **Ordem ajustada:** uma fatia mínima da C6.1 (servidor local) e da C7.1 (app) foi adiantada para validar cedo a ponte APK ↔ núcleo. O restante segue a ordem da seção 7.
- **Ambiente:** OpenCode roda no Ubuntu via proot-distro dentro do Termux. O app é feito no CodeAssist (sem Gradle, sem shell). A C7.1 diz "Jetpack Compose", mas o suporte do CodeAssist a Compose não foi confirmado; o APK v0 usa telas XML.
- **Estado (07/12/2026):** APK v0 compila (`assemble:app:debug` OK, zero diagnósticos) e a **ponte APK ↔ `server_min.py` foi testada no aparelho pelo usuário e conectou**. Projeto espelhado no monorepo em `apps/android/mauxsi/` + `runtimes/android/`. Ver `AGENTS.md`.
- **Atualização do app (07/12/2026):** APK v1.3 (`versionCode` 4) com atualização completa:
  lê `updates/latest.json` do GitHub por HTTPS, compara `versionCode`, **baixa o APK** com
  progresso, valida (ZIP + `apk_sha256`) e entrega ao instalador do Android (escolha entre
  instaladores do sistema). O toque final é sempre do usuário. **Ciclo completo testado
  no aparelho:** 1.2 → aviso → download → instalar → 1.3 "atualizado", sem laço. O app recusa
  APK que não seja mais novo que o instalado. Publicação por `runtimes/android/publish_release.sh`
  (API do GitHub, sem token no repo). Roteiro: `docs/cell/UPDATES.md`; armadilhas do ambiente:
  `docs/cell/AMBIENTE_TERMUX.md`. Isso adianta parte da C10.4.
- **Acesso remoto em desenvolvimento:** o ambiente de desenvolvimento expõe um servidor MCP local (porta 8765, Streamable HTTP) usado pelo OpenCode do PC via relay.
- **App 1.5 (08/12/2026):** reescrita completa em Kotlin: 5 abas (Início, Chat, Operar, Modelos, Mais), fundo aurora animado, logo pulsante, onda de voz, 4 temas embutidos + temas da comunidade em JSON, perfil do aparelho e recomendações, importação e catálogo GGUF, ferramentas com aprovação, Chat com TTS/STT, provedores com chave cifrada, conectores, habilidades/plugins, voz e segurança. APK `versionCode` 6/1.5 compilado e assinado no PC (SDK 36 + Kotlin 1.9.24, sem Gradle). **Validado no emulador Android 11:** as 5 abas abrem sem crash; `/health` conectou (`mauxsi-core v0.1.0`), `/tools` listou 11 ferramentas e `/tool list_dir` devolveu o conteúdo real do servidor. Falta instalar/testar no aparelho e publicar. Formatos: `docs/cell/TEMAS.md` e `docs/cell/EXTENSOES.md`; plano: `docs/cell/PLANO_APP.md`.
- **Operar completo (08/12/2026):** a tela passou a cobrir todas as ferramentas de arquivos do núcleo: listar, ler, buscar, apagar (lixeira), nova pasta, desfazer, **escrever** (`write_file`), **copiar** e **mover**, sempre com diálogo de confirmação antes de escrever e `approve` explícito; `run_command` continua com aprovação própria. O painel abre com o título visível (ScrollView segura o topo no primeiro layout), o teclado não abre sozinho ao iniciar (`stateAlwaysHidden`) e o `POST /tool` usa timeout de leitura de 45 s para caber o `run_command` de até 30 s (o timeout padrão de 8 s abortava comandos longos; visto no emulador). **Validado no emulador Android 11:** `write_file` real gravou `teste2.txt` com 4 bytes e devolveu caminho, tamanho e id de desfazer na tela Resultado.
- **Assinatura fixada (08/12/2026):** o build do PC passou a assinar sempre com `C:\Users\Xavier\.mauxsi\mauxsi-debug.keystore` (mesma chave do APK 1.5 instalado; SHA-256 `77:DF:...:0E:C1`). Antes o script usava uma keystore temporária, o que causava conflito de pacote com builds anteriores. A chave **não** entra no repositório.
- **1.5 testado no aparelho (08/12/2026):** usuário desinstalou a versão antiga (conflito de assinatura), instalou a 1.5 e testou. Conclusão: muita coisa a melhorar, principalmente as funções. Levantamento priorizado em `docs/cell/VARREDURA_DE_FUNCOES.md`.
- **REA de engenharia reversa restaurado (08/12/2026):** MCP `rea` reativado no OpenCode do PC com o binário nativo do Windows (`rea.cmd mcp`, 207 ferramentas), JADX headless 0.7.1 (`REA_JADX_MCP_JAR`) e JDK 25. `inspect_android_package` já analisou o próprio APK 1.5 (691 classes, manifesto completo). Ghidra 12.2 ainda não é aceito pelo REA (aceita 12.1.x); análise nativa fica pendente. Ferramentas de ADB/Frida disponíveis para testar no aparelho por rede.
- **App 1.6 — agente de verdade (08/12/2026):**
  - **Chat real:** fala com o provedor escolhido (OpenAI-compatível com streaming SSE e function calling; Anthropic e Gemini sem streaming com ferramentas), não mais `/echo`. Seletor de provedor/modelo por conversa, histórico persistido em JSON (`files/conversations`), **Nova**, **Historico**, copiar por toque longo, markdown mínimo, botão **Parar** durante a geração, chave do Keystore. O Chat **não executa ferramentas**: se o modelo devolver `tool_calls`, são ignorados e o usuário é avisado a usar o Operar.
  - **Operar = área de trabalho do agente (tipo Cowork/Codex):** sub-abas **Agente** (novo) e **Arquivos** (explorador antigo intacto). No Agente: provedor/modelo, campo de tarefa, timeline com cartões de ferramenta (risco, argumentos, OK/FALHOU/RECUSADO), **diálogo de aprovação bloqueante** para WRITE/EXECUTE/DESTRUCTIVE (120 s), recibos (“Concluido em Xs · N passos · ferramentas: …”), tarefas salvas em `files/tasks` com **Tarefas** e **Limpar**, última tarefa restaurada ao abrir.
  - **Laço do agente real:** modelo → tool call → aprovação → `/tool` → resultado → modelo (até 8 passos), catálogo com `list_dir`, `read_file`, `search_text`, `write_file`, `make_dir`, `copy`, `move`, `delete`, `undo`, `trash_list`, `run_command`.
  - **Onboarding** na aba Início (núcleo, provedor, modelo) e **PARAR TUDO** que cancela Chat, agente, aprovação pendente e conexões dos provedores.
  - **Validado no emulador Android 11** com provedor falso: Chat streamou e persistiu após reiniciar; agente listou a pasta real via núcleo; tarefa de exclusão abriu aprovação DESTRUCTIVE, moveu o arquivo para a lixeira e mostrou recibo; recusa devolveu “Recusado pelo usuario” ao modelo; tarefa restaurada após reiniciar. APK 1.6 (`versionCode` 7, 759.404 bytes) assinado com a mesma chave da 1.5 — atualiza por cima sem desinstalar.
  - **Pendente:** instalar no aparelho e publicar. O PC não tem token do GitHub (`gh` ausente, `~/.mauxsi/token` ausente): publicar pelo Termux/aparelho com `runtimes/android/publish_release.sh`.
- **Workspace do agente (09/12/2026):** decisões e backlog vivo em `docs/cell/AGENTE_WORKSPACE.md`: Operar como Codex/Cowork (sem sub-abas), **Terminal** e **Arquivos** em abas próprias, ícone do Operar sem `>_`, tema padrão **Nano** + orbe de nanotecnologia reativo no Chat, envio de mensagem durante a execução com classificação **ordem nova × sugestão**, modos de trabalho e skills ativas no prompt; cliente MCP real fica para o próximo ciclo. Detalhes operacionais na versão 1.7 abaixo.
- **App 1.7 — workspace do agente (09/12/2026):**
  - **Seis abas:** Início · Chat · Operar · Terminal · Arquivos · Mais. **Modelos** saiu da barra e virou cartão dentro de Mais (com “Abrir catálogo”).
  - **Operar só agente:** sem sub-abas; modos **Assistido / Plano / Direto** no topo, gravados nas preferências e injetados no system prompt.
  - **Terminal próprio:** shell do núcleo (`run_command`) com log mono, comandos rápidos (`ls`, `pwd`, `df -h`, `whoami`) e aprovação por comando; saída mostra `exit`, stdout, stderr e truncamento.
  - **Arquivos próprios:** explorador preservado, sem o antigo comando embutido.
  - **Enviar durante a execução:** o app classifica a mensagem como **sugestão** (fila injetada no próximo passo) ou **ordem nova** (para e recomeça), sempre com confirmação e recomendação; a conversa continua depois que a tarefa termina e “Limpar” reinicia.
  - **Compactação de contexto:** acima de ~40 mil caracteres o histórico vira resumo local, preservando objetivo, últimas mensagens e pares `tool_call`→resultado; aviso “Contexto compactado”.
  - **Orbe reativo** no Chat e no Operar, pulsando no streaming, nas ferramentas e no TTS; tema padrão **Nano**.
  - **Cartões de ferramenta** no estilo Cowork: nome amigável, resumo do que foi feito e detalhes técnicos recolhidos.
  - **Skills/plugins ativos** entram no prompt como dados de estilo, com instruções e endpoint (HTTPS), sem furar segurança.
  - **Fluxo de entrega:** a IA modifica e envia ao GitHub; o usuário testa atualizando **pelo app** (sem instalação no PC como rotina). **Publicado em 09/12/2026:** release `v1.7` com `mauxsi-1.7.apk` (775.945 bytes, SHA-256 `be2725d8...dedc7a8`) e `updates/latest.json` em `versionCode` 8.
- **App 1.8 — núcleo com um toque (09/12/2026):**
  - **Início offline** mostra **“Iniciar núcleo”** com passo a passo curto e a pasta editável do `server_min.py` (padrão `~/mauxSI-agente/runtimes/android`).
  - **RUN_COMMAND do Termux:** o toque envia um comando fixo ao `RunCommandService` em background, com `PendingIntent` para receber `stdout`/`stderr`/`exitCode`/`errmsg`; o app acompanha o `/health` por ~30 s e vira **online** sozinho.
  - **Erro exato:** falha mostra a mensagem real do Termux/shell (permissão, `allow-external-apps`, Python ausente, pasta errada, porta ocupada) e o caminho do log `~/.mauxsi/core.log` — não só “desconectado”.
  - **Permissão nova, avisada:** `com.termux.permission.RUN_COMMAND` (App Info > Permissões > Permissões adicionais). O app tem atalhos para abrir o Termux, os ajustes do Termux e a tela de permissões.
  - **Pré-requisitos:** Termux com Python (`pkg install python`) e `allow-external-apps=true` em `~/.termux/termux.properties`.
  - **Teste:** com o núcleo parado, tocar no botão e conferir o `/health`; com o núcleo rodando, o status fica online. Teste real é do usuário no aparelho.
  - **Publicado em 09/12/2026:** release `v1.8` com `mauxsi-1.8.apk` (784.136 bytes, SHA-256 `e3093145...c6ac51`) e `updates/latest.json` em `versionCode` 9.
- **App 1.9 — orbe Nano do Coiso (09/12/2026):**
  - **Orbe mais visível:** esfera maior (raio 0.30 → 0.36), repouso mais vivo, 72 partículas cintilantes (antes 26), elétrons orbitando nos anéis, brilho e núcleo mais fortes; reage mais quando o modelo escreve ou a voz fala.
  - **Tema Nano verde + azul:** `colorA #00E676`, `colorB #2196FF`, fundo `#04050E`; o padrão do app deixa de ser violeta + verde-água.
  - **Onda de voz** usa o tema **Nano** por padrão (antes ficava fixa em Aurora).
  - **Origem:** PR #2 (`coiso/orbe-nano`), mesclada sobre a base 1.8 sem perder o núcleo com um toque; nenhuma permissão nova.
  - **Testes:** 98 testes de `tests/cell` OK (1 skip esperado) + 13 testes de `tests/` OK; build Android assinado com a mesma chave.
  - **Publicado em 09/12/2026:** release `v1.9` com `mauxsi-1.9.apk` (784.135 bytes, SHA-256 `9a0ed6a5...d24df1`) e `updates/latest.json` em `versionCode` 10.
- **Ideia do Mauricio (09/12/2026) — roteador multi-modelo + pasta de projeto:**
  - **Testar modelo grande no celular é por conta do usuário:** não explode, no máximo trava muito / o sistema mata o processo por falta de RAM. O aparelho de teste tem 3,4 GB de RAM total (livre 1,0–1,2 GB), então modelos grandes são teste, não promessa.
  - **Roteador de modelos (C3 + C5):** 2–3 GGUFs em um só serviço, com um script/roteador que troca de modelo conforme a necessidade: modelo de **visão** vê o print e traz relatório; modelo de **texto** analisa e continua o trabalho; modelo de **áudio/voz** fala e ouve, e por voz o usuário pede para analisar texto e imagens no PC ou no Cell.
  - **Pasta padrão do projeto, escolhida manualmente pelo usuário (C2):** o app no Cell ou no PC tem acesso total só ali. O usuário joga uma gama de arquivos aleatórios (imagens, vídeos, arquivos) e pede para a IA organizar; ela separa em categorias, ex. **família**, reconhecendo a família do usuário pela foto ou pelos metadados/nome do arquivo (ex. `mae.jpg`, `filho.jpg`). Reconhecimento só dentro da pasta escolhida; mover/renomear só com confirmação.
- **App 1.10 — aba Extensões + MCP + roteador + organizador (10/12/2026):**
  - **Sétima aba Extensões** (`TAB_EXTENSIONS` em `MainActivity.kt`), entre Arquivos e Mais: barra com ícones 21dp, rótulos 9f e peso 1f para as 7 abas caberem em telas estreitas (testado no AVD). A aba monta `ExtensionsTabView` e recebe `ExtensionsCallbacks` (`refresh`, `toast`, `log`, `confirm`, `listProjectFiles`, `executeMove`).
  - **Aba Extensões (Skills | Plugins | Conectores):** busca, segmento por tipo, Instaladas liga/desliga, Descobrir, ficha de detalhe com permissões (leitura sempre permitida quando ligada; escrita pede aprovação) e custo sempre ligado em tokens. Conjunto padrão ligado para vibecoding: frontend-design, webapp-testing, code-review, run, verify, docx, xlsx, pptx, pdf, conector GitHub (leitura), plugins playwright, context7 e commit-commands. A skill doctor existe no catálogo mas fica desligada (uso manual). Opções pro (importar manifesto JSON, conector por URL, temas e voz) continuam em Mais (Ajustes).
  - **Correção de UI:** o chip de segmento (Skills/Plugins/Conectores) agora chama `refresh()`, então o destaque muda na hora; antes só a lista era redesenhada.
  - **Cliente MCP real** (`McpClient.kt`): Streamable HTTP apenas (sem stdio no Android), `initialize` → `notifications/initialized` → `tools/list` → `tools/call`, protocolo `2025-06-18`, com `mcp-session-id` e token do SecureStore (Bearer / X-Api-Key) quando houver. Botão **Testar MCP** na aba. Ainda NÃO ligado ao loop do agente nem à Policy Engine. Os conectores do catálogo têm `url` de homepage (não endpoint MCP), então "Testar MCP" neles responde HTTP 404 — é o comportamento honesto do teste real; um conector com endpoint MCP válido precisa ser cadastrado em Mais.
  - **Roteador multi-modelo** (`ModelRouter.kt` + `runtimes/android/model_router.py`): papéis visão/texto/voz, cada um com seu arquivo GGUF registrado em preferências; `routerPromptFragment` entra no system prompt do agente. A troca real de modelo GGUF depende do motor de inferência (C3.4), que ainda não existe. No aparelho de teste (3,4 GB de RAM) o modelo local realista segue sendo o Qwen2.5-1.5B-Instruct Q4_K_M (~2 GB de RAM); um GGUF de 32 GB não cabe.
  - **Organizador de pasta de projeto:** pasta escolhida pelo usuário; o plano separa arquivos por categoria (Família por nome do arquivo — mae, pai, filho, filha, irmao, irma, avo, esposa, marido, familia, evelen, mauricio — Imagens, Vídeos, Áudios, Documentos, Compactados, Apps, Outros), sempre DENTRO da pasta escolhida, e só move depois de confirmação na tela (cada movimento pode ser desfeito pelo trash do agente). `listProjectFiles` usa `list_dir` só no **nível superior** (não recursivo, documentado no código); `executeMove` envia `move` com `src` e `dst` completo (pasta + nome do arquivo) e `approve=true`.
  - **Correção no espelho Python:** `plan_organization` monta `to_folder` com `/` (o `os.path.join` usava `\` no Windows e quebrava o teste de caminho).
  - **Testes:** `tests/cell/test_model_router.py` 8/8; suíte `tests/cell` 106 OK (1 skip); `tests/test_core.py` 9 OK; `tests/test_capabilities.py` 4 OK.
  - **Emulador (AVD `mauxsi`, núcleo Python no PC via `adb reverse`):** 7 abas cabem; segmentos trocam com destaque; ligar/desligar, remover e reinstalar skill (12 ↔ 11 ↔ 12, custo 1200 ↔ 1100 tokens); conector GitHub cadastrado e "Testar MCP" exibiu o erro exato; roteador salvou `qwen2.5-vl-3b.gguf` no papel Visão; organizador gerou plano de 5 arquivos numa pasta de TESTE (`C:\p`), pediu confirmação e moveu 5/5 para as categorias; Chat e Operar responderam com o provedor Mock. **Não testado no aparelho físico do usuário.**
  - **Publicado em 10/12/2026:** release `v1.10` com `mauxsi-1.10.apk` (821.002 bytes, SHA-256 `f3c4e4e8...bfdf48f`) e `updates/latest.json` em `versionCode` 11. Origem: PR #4 (`coiso/extensoes`), mesclada sobre a base 1.9.
- **App 1.11 — servidor MCP próprio (10/12/2026):**
  - **Servidor MCP do mauxSI** (`runtimes/android/mcp_server.py`, só stdlib): `GET /health`, `GET /mcp` (descoberta) e `POST /mcp` (JSON-RPC 2.0, Streamable HTTP, protocolo `2025-06-18`), escutando **somente em 127.0.0.1:8766** (nunca 0.0.0.0). Bearer token de `MAUXSI_MCP_TOKEN` ou de `~/.mauxsi/mcp_token` (0600, criado na 1ª execução); o token nunca vai para log nem para o repositório.
  - **Ferramentas:** as 11 do núcleo + `apk_info`, `apk_sign` e `project_create` (`mcp_tools.py`). Cada `tools/call` passa pelo AgentCore + Policy Engine; escrita/execução/destruição no modo Assistido devolvem `approval_required` e o cliente reenvia com `"approve": true`. Ferramentas desligadas em `mcp_enabled.json` nem aparecem em `tools/list`; o caminho do arquivo pode vir de `MAUXSI_MCP_CONFIG` (usado pelo "Iniciar núcleo").
  - **APK e projeto:** `apk_info` (entradas do ZIP, hashes, assinaturas; package/versão/SDKs só com `aapt2`, senão nulos com o motivo); `apk_sign` (usa o `apksigner` do sistema, grava `<nome>-signed.apk` e nunca sobrescreve o original; sem apksigner devolve erro claro); `project_create` (esqueletos Gradle `android_app`, `java_library` e `android_splitscreen`, com `resizeableActivity` + `DetailActivity` no splitscreen). Sem descompilação/edição smali/dex e sem build no aparelho (futuro, estilo CodeAssist).
  - **No app (Mais > Servidor MCP):** colar o token (SecureStore; a tela mostra só os 4 últimos), ligar/desligar o servidor, toggles por ferramenta, copiar URL e instruções para Muse/Claude/ChatGPT e testar `/health`. Os toggles gravam `mcp_enabled.json` na pasta do projeto via `write_file` do núcleo. O **Iniciar núcleo** sobe o `mcp_server.py` junto com o `server_min.py` quando ligado e encerra os dois juntos.
  - **Testes (10/12/2026):** `tests/cell/test_mcp_server.py` 11/11; suíte `tests/cell` 117 OK (1 skip); `tests/test_core.py` 9 OK; `tests/test_capabilities.py` 4 OK. Um cliente HTTP próprio falou o protocolo real: initialize/initialized/tools-list (14 ferramentas), `list_dir` + `read_file`, `write_file` sem approve → `approval_required` e com approve → arquivo criado, `project_create android_app` gerou o esqueleto e `apk_info` respondeu. Com `mcp_enabled.json` `{"apk_sign": false}` a ferramenta sumiu de `tools/list` e a chamada foi recusada.
  - **Não testado:** o servidor rodando dentro do Termux do aparelho e clientes Muse/Claude/ChatGPT reais; `apk_sign` nunca assinou de verdade (sem apksigner no PC de teste). A tela do app foi validada no emulador; falta o aparelho físico do usuário.
  - **Publicado em 10/12/2026:** release `v1.11` com `mauxsi-1.11.apk` (829.191 bytes, SHA-256 `c41642e4...f5673664`) e `updates/latest.json` em `versionCode` 12. Origem: PR #5 (`coiso/mcp-server`), mesclada sobre a base 1.10.
- **App 1.12 - núcleo nativo dentro do app + motor GGUF real (10/12/2026):**
  - **Núcleo sem Termux:** "Iniciar núcleo" sobe o `NativeCoreService` (primeiro plano, `foregroundServiceType="dataSync"`) e o app responde `/health`, `/tools` e `/tool` em `127.0.0.1:8765` sozinho. O Termux virou **fallback opcional** (botões "Termux (opcional)" e "Ajustes Termux" no cartão "Ligar em um toque"); nenhuma tela nova exige outro app. Mensagens de erro apontam o log do próprio app (`filesDir/.mauxsi/core.log`) e o `NativeCore` passou a escrever nesse arquivo.
  - **Motor GGUF real dentro do APK:** llama.cpp `758aae5` compilado com NDK r27c e empacotado como `libllama-android.so` **estático** (só `libc/libm/libdl/liblog/libandroid`): arm64-v8a 7.081.360 bytes e x86_64 7.743.504 bytes (emulador/ChromeOS). O JNI (`llama-android.cpp`) foi reescrito para a API atual: `llama_model_load_from_file` + `llama_init_from_model`, `llama_batch_ext_*` + `llama_process(...DECODE...)` (a dupla antiga `llama_batch_get_one`/`llama_decode` **travava** neste HEAD), posições explícitas, sampler montado por chamada com a temperatura do Kotlin e `n_batch`/`n_ubatch` 128 para caber em celular de 3 GB.
  - **Ferramentas novas no núcleo (14 no total):** `model_status` (READ), `model_load` (EXECUTE) e `model_generate` (EXECUTE) — aprovadas por risco como as demais, e também anunciadas no `McpServer.TOOL_NAMES`. O caminho relativo procura em `files/models` e depois na pasta do projeto.
  - **Chat offline de verdade:** `ProviderClient` trata `kind == "local"` chamando o `LlamaEngine` (sem HTTP), com tool calling por prompt (o modelo responde `{"tool":..,"args":{..}}` e o laço do app continua dono da execução/aprovação). Provedor embutido "Modelo local (GGUF)" aparece sempre na lista. Em Mais > Modelos há o cartão "Motor local (GGUF)", botão "Usar" por GGUF importado (copia de `content://` para `files/models` e carrega) e "Descarregar modelo".
  - **RAM honesta:** `LlamaEngine.load` compara o arquivo com `MemAvailable` de `/proc/meminfo` em vez de `Runtime.freeMemory()` (heap Java), que recusaria qualquer GGUF; o usuário ainda pode forçar.
  - **Build reprodutível no PC:** `apps/android/mauxsi/build-apk.ps1` (aapt2 + kotlinc + d8 + zipalign + apksigner, com `-Debuggable` para testes) empacota `lib/<abi>/*.so`; `app/src/main/cpp/build-so.ps1` compila o `.so`; `llama-smoke.cpp` (`-DLLAMA_SMOKE=ON`) gera um binário de teste do motor sem app. Passo a passo e armadilhas em `docs/cell/NATIVO.md`.
  - **Testes (10/12/2026):** `tests/cell` 125 OK (1 skip). Build 1.12/13 assinado. No AVD `mauxsi` (x86_64, API 30), **em modo avião e sem Termux**: `/health` respondeu `{"version":"0.2.0-native","tools":14,"native":true}`; `model_load` sem `approve` devolveu `approval_required`; com `approve` carregou o `stories15M Q4_0` (19 MB); `model_generate` devolveu `", there was"` com a rede ainda `Network is unreachable`. O binário `llama-smoke` confirmou `process rc=0` e geração fora do app. **Não testado no aparelho físico** (a ABI arm64 foi compilada e conferida com `llvm-readelf`/`llvm-nm`, mas não executada aqui).
  - **Nota de desempenho:** no emulador (sem aceleração de CPU) a geração ficou em ~10 s/token; isso não representa o celular, mas também não foi medido em aparelho real.

- **App 1.13 - inspetor de APK e busca no nucleo (10/12/2026):**
  - **`apk_info` (READ) e `apk_search` (READ) agora sao nativas** (`NativeApkTools.kt`), sem Python e sem Termux. `apk_info` responde entradas, tamanhos, SHA-256, `classes*.dex`, `AndroidManifest` e assinatura: v1 pelos arquivos `META-INF` e v2/v3 pelo bloco `APK Sig Block 42`; package/versao ficam nulos com o motivo (nao ha aapt2 no app). `apk_search` varre `.dex`/`AndroidManifest.xml`/`.xml`/`.json`/`.txt` com teto de 8 MB por entrada (limite 16 MB), 64 MB no total e 40 resultados. O nucleo passou a **16 ferramentas**.
  - **Mesma busca no servidor Python** (`mcp_tools.apk_search` + schema em `mcp_server.py`), para os dois nucleos falarem igual; `McpServer.TOOL_NAMES` agora lista 18 (16 do app + `apk_sign`/`project_create`, que so o Python executa).
  - **Licao de armazenamento:** o app nao le `/sdcard` direto (targetSdk 36, sem permissao de armazenamento). O erro de `apk_info` num caminho sem leitura agora diz isso e sugere a pasta do projeto/`files/`, em vez de "ZIP invalido".
  - **Catalogo:** duas entradas novas do catalogo publico, com tamanho real medido por `Content-Length` na Hugging Face: `LiquidAI/LFM2.5-1.2B-Instruct-GGUF` Q4_K_M (730.895.168 bytes, 1,5 GB de RAM) e `LiquidAI/LFM2.5-2.6B-GGUF` Q4_K_M (1.674.454.848 bytes, 3 GB de RAM).
  - **Testes (10/12/2026):** `tests/cell` 126 OK (1 skip), incluindo `apk_search` em APK falso e no tools/list. No AVD x86_64 API 30: `/health` -> 16 ferramentas; `apk_info` no APK 1.12 devolveu `sha256 2f7780...55be6` (igual ao publicado), 26 entradas, 1 dex, v1 + v2; `apk_search` achou `NativeCore` no `classes.dex` (offset 1.772.373). APK 6.416.293 bytes, SHA-256 `3fa03687562dd70a78b48de521b29eec1d12431ed98e0858af89709699ce4f58`. **Nao testado no aparelho fisico.**

- **App 1.14 - catalogo aberto de modelos, MCP proprio 8766 e Qwen3-4B (10/12/2026):**
  - **Catalogo aberto:** 380 nomes unicos de modelos publicos, com tamanho, RAM minima/recomendada, contexto, formato e URL; dados em `docs/cell/dados/catalogo-modelos.json` e catalogo em `assets/open_models.json`.
  - **Tela Modelos > Catalogo aberto de modelos:** abas por categoria, familias expansiveis, liga/desliga por familia e por variante (padrao: so `LFM-2.5 1.2B Instruct (Q4_K_M)` ligado), e `Baixar` com confirmacao de tamanho, RAM e aviso honesto quando o formato (`litertlm`, `onnx`, `qnn_npu`, `mnn_cpu`, `bin`) nao executa no motor GGUF.
  - **Muse Glimmer 30B:** 10 variantes (8 quantizacoes + 2 projetores de visao), de 10,01 GB a 14,79 GB, 18-24 GB de RAM. Opcao de PC, nunca do celular (3,4 GB).
  - **As 18 ferramentas de IA** entraram na aba Extensoes como skills declarativas, todas desligadas; as que dependem de motor ausente (imagem, video, musica, upscale, inpainting) dizem isso na descricao.
  - **Icone Nano no launcher:** esfera verde+azul em fundo escuro, com adaptive icon e mipmaps no Cell e `.ico`/PNG no PC; o rotulo continua `mauxSI`.
  - **Conector do WhatsApp:** Acesso a notificacoes + botao Responder (RemoteInput), sem root e sem API interna. Nasce desligado, com filtro de chat e prefixo `mauxsi`; texto livre vai para o agente (GGUF local ou provedor), leitura roda sozinha e escrita/execucao/exclusao pedem aprovacao no app. Guia e limites em `docs/cell/WHATSAPP.md`.
  - **Servidor MCP proprio dentro do app** (`NativeMcpServer.kt`): Streamable HTTP em `127.0.0.1:8766/mcp`, JSON-RPC 2.0, `initialize`/`ping`/`tools/list`/`tools/call`, token Bearer conferido por chamada (SecureStore), ferramenta desligada nem aparece, `GET /mcp` responde 405 e `POST` sem token 401. Sobe junto com o nucleo quando a chave esta ligada; botao **Gerar token** cria e copia sem ir para log.
  - **Catalogo de modelos:** entrada `Qwen3 4B Instruct 2507` Q4_K_M (2.497.281.120 bytes, medido por `Content-Length`), para 6 GB+ de RAM.
  - **Testes (10/12/2026):** build assinado 1.14 OK (6.888.663 bytes, SHA-256 `730e9f95...a6c660`). No AVD x86_64 API 30, sem Termux: icone aparece no launcher; catalogo mostra `(380)` com chips Texto 156 / Multimodal 106 / ASR 20 / TTS 8 e familias expansiveis; ligar uma familia persiste depois de reabrir; conector do WhatsApp aparece em Extensoes > Conectores com status, filtro e prefixo; `/health` do MCP em 8766 devolve 16 ferramentas; `initialize` sem token -> 401; com token -> `protocolVersion 2025-06-18`; `tools/list` -> 16; `model_status` responde; `write_file` sem `approve` -> `approval_required`.
  - **Publicado em 10/12/2026:** release `v1.14` com `mauxsi-1.14.apk` (6.888.663 bytes, SHA-256 `730e9f95...a6c660`) e `updates/latest.json` em `versionCode` 15.
- **App 1.15 - conector do WhatsApp completo: Cloud API e ponte Baileys (10/12/2026):**
  - **Tres transportes na mesma ficha** (`Extensoes > Conectores > WhatsApp`): `Notificacoes` (fallback por notificacao + RemoteInput), `Cloud API` (webhook oficial da Meta em `127.0.0.1:8767/whatsapp/webhook` + Graph API) e `Ponte Baileys` (servico Node em `127.0.0.1:8770`). O usuario escolhe; so um fica ativo.
  - **Cloud API no proprio app** (`WhatsAppCloud.kt`): verificacao `GET` do `hub.challenge`, `POST` conferido por `X-Hub-Signature-256` (HMAC-SHA256 com app secret, comparacao em tempo constante), eventos de mensagem, reacao e status, envio de texto, citacao por `context.message_id`, reacao, midia por upload e ate 3 botoes interativos.
  - **Ponte Baileys no PC** (`services/whatsapp-bridge`, Node 20+): pareamento por QR (`messages.upsert`), texto, citacao, reacao, download de anexo, imagem/audio/video/documento, voz por TTS local (SAPI no Windows, `say` no macOS, `espeak-ng` no Linux) e botoes com fallback para texto. HTTP local com Bearer token em `data/token.txt`; aceita so loopback.
  - **Politica de dono e rascunho** (`WhatsAppProtocol.kt` e `policy.mjs`): resposta direta so para o chat do dono ou chats autorizados; todo outro destino vira rascunho persistido (`filesDir/whatsapp/drafts.json` no app, `data/drafts.json` na ponte), avisado ao dono e aprovado no app, por `/aprovar <id>` ou por reacao 👍/❤️ no aviso. `fromMe` e sempre ignorado.
  - **Persona mini Mauricio** (`WhatsAppMedia.kt`): avatar PNG estatico em `assets/mini-mauricio.png` (fundo escuro, esfera verde/azul, bone, moicano, barba, olhar serio), texto curto, direto e informal em pt-BR, diretivas `[[reagir:emoji]]` e `[[botoes:a|b|c]]` extraidas da resposta, reacoes automaticas (❤️ carinho, 😂 risada, 👍 confirmacao, ✅ concluido) e `/perfil` para salvar a foto em `Pictures/mauxSI/`.
  - **Comandos:** `/ajuda`, `/status`, `/ler`, `/listar`, `/buscar`, `/ferramenta`, `/rascunho`, `/rascunhos`, `/aprovar`, `/cancelar`, `/reagir`, `/botoes`, `/audio`, `/perfil`, `/teste`.
  - **Testes (10/12/2026):** build assinado 1.15 OK (7.130.399 bytes, SHA-256 `14F3E7A3...A784C6`). No AVD x86_64 API 30: a ficha mostra transporte, status, dono/regras, rascunhos, **Testar conector** e **Salvar foto do perfil**; alternancia entre Notificacoes/Cloud/Ponte sem crash; webhook em 8767 responde `403 {"ok":false}` sem assinatura valida e aceita `hub.challenge` quando o verify token confere; `Pictures/mauxSI/mini-mauricio.png` gerado. Na ponte do PC, `node --test` passou **12/12** (politica, roteador, servidor: health, 401 sem token, 403 `approval_required` para terceiro, rascunho e listagem).
  - **Adiado:** conversa real de WhatsApp (depende do celular do usuario, numero Cloud API ou QR do Baileys); Cloud API fora da janela de 24h exige template aprovado; audio WAV pode ser recusado pela Meta (OGG/Opus) e cai para documento/texto; o modelo atual nao analisa imagem nem transcreve audio.
  - **Publicado em 10/12/2026:** release `v1.15` com `mauxsi-1.15.apk` (7.130.399 bytes, SHA-256 `14F3E7A3...A784C6`) e `updates/latest.json` em `versionCode` 16.
- **App 1.16 - WhatsApp em um toque, rolagem estavel e MCP de arquivos corrigido (10/12/2026):**
  - **Tela do conector refeita:** a ficha principal tem so **Conectar WhatsApp** (liga, pede Acesso a notificacoes quando falta e abre o WhatsApp), e depois **Conectado**, numero do dono e **Desconectar**. Transporte, dono/regras, Cloud API, ponte Baileys, testar, foto e rascunhos foram para **Avancado**, fechado por padrao. O motor da 1.15 nao mudou.
  - **Rolagem estavel em todas as abas:** `TopPinnedScrollView` ganhou posicao de restauracao e `refreshTab()`/`applyTheme()` guardam e reaplicam o `scrollY`. Tocar em botao, chip, checkbox ou tema nao reconstroi mais a pagina no topo; a posicao fica onde estava e so o item tocado muda.
  - **MCP proprio corrigido:** `search_text` agora converte glob de verdade (`*`/`?`), em vez de procurar o literal `*`; `undo` restaura copiando quando o `renameTo` cruza sistemas de arquivos (antes reportava restaurado e apagava o payload da lixeira). Testado por MCP em `/sdcard/Download/mcp-teste`: criar, escrever, copiar, mover/renomear, ler, listar, excluir para a lixeira, desfazer e `run_command` com aprovacao.
  - **Conectar WhatsApp de verdade:** o botao nao abria nada no Android 11+ porque o manifesto so declarava visibilidade de pacote para o Termux; `getLaunchIntentForPackage("com.whatsapp")` devolvia `null`. `<queries>` agora inclui `com.whatsapp` e `com.whatsapp.w4b`, e sem WhatsApp instalado o app avisa em vez de abrir navegador.
  - **MCP na nuvem (PR #13):** `runtimes/cloud/` com servidor somente leitura, token obrigatorio (`MAUXSI_MCP_TOKEN`, min. 32), raiz confinada e escrita so com `MAUXSI_CLOUD_ALLOW_WRITES=1` + `approve`. Cherry-pick limpo de `81df617` sobre a `cell/import-apk-v0`; testes novos em `tests/cell/test_mcp_cloud.py` (token ausente/curto, 401 sem token, 3 ferramentas de leitura, escrita desligada, fuga de `..` recusada, escrita com `approve`).
  - **Testes (10/12/2026):** build assinado 1.16 OK (7.130.398 bytes, SHA-256 `1310F729...3D9B8C`). `python -m pytest tests/cell tests -q` = **143 passed, 1 skipped**. No AVD x86_64 API 30: Conectar WhatsApp abre o WhatsApp e volta **Conectado** com numero e **Desconectar** (testado com um stub `com.whatsapp` so no AVD, nunca publicado); Desconectar volta ao botao unico; rolagem medida antes/depois de tocar em 4 controles seguidos no Avancado e em 3 temas no Mais (delta 0 px; 1.16 (17) confirmado na tela).
  - **Publicado em 10/12/2026:** release `v1.16` com `mauxsi-1.16.apk` (7.130.398 bytes, SHA-256 `1310F729...3D9B8C`), asset baixado e SHA conferido; `updates/latest.json` em `versionCode` 17 no GitHub.

- **App 1.17 - token MCP explicado e WhatsApp em um toque (11/12/2026):**
  - **Token do servidor MCP na tela:** em **Mais > Abrir servidor MCP**, o cartao **Token do servidor MCP** explica em portugues simples que o token e a senha do servidor, que ele vai no cabecalho `Authorization: Bearer <token>` e que quem tiver o token acessa o servidor. O valor nasce mascarado; **Mostrar** revela, **Esconder** volta, **Copiar token** copia, **Gerar novo token** cria outro de 64 caracteres (o anterior para de funcionar na hora) e **Apagar token** remove. O cartao **Como um agente se conecta** mostra os passos, o exemplo JSON do cliente MCP e os botoes de copiar URL, copiar exemplo e copiar o comando `adb forward tcp:8766 tcp:8766`. O historico registra so "token copiado/gerado/salvo/apagado"; o valor nunca vai para log nem para relatorio.
  - **WhatsApp com um toque de verdade:** **Conectar WhatsApp** pergunta o numero do dono (com opcao de pular), abre o **WhatsApp instalado** e, ao voltar, mostra **Conectado**, o transporte usado, o numero e **Desconectar**. Se o transporte por notificacoes ainda nao tiver acesso, o cartao explica para que ele serve e oferece **Permitir acesso as notificacoes**; o app nao abre Ajustes sozinho nem interrompe a conexao. **Avancado** (Cloud API, ponte Baileys, dono/regras, testar, foto e rascunhos) continua fechado por padrao.
  - **Testes (11/12/2026):** no AVD API 30, o token revelado funcionou no `initialize` (HTTP 200), sem token e com token errado deu 401; depois de **Gerar novo token**, o antigo deu 401 e o novo 200; o token nao apareceu no `logcat`. O fluxo do WhatsApp foi feito com um stub `com.whatsapp/.StubActivity` so no AVD: desconectado -> dialogo do numero -> WhatsApp abriu -> voltou **Conectado - falta 1 passo** com `Notificacoes do Android` e `5511999999999` -> acesso concedido -> **Conectado** sem o pedido -> **Desconectar** voltou ao botao unico. A tela do token e a do WhatsApp ficaram na 1.17; o APK publicado e o 1.18.

- **App 1.18 - esfera Nano viva no Inicio e no Chat (11/12/2026):**
  - **Esfera refeita (`NanoOrbView.kt`):** maior, com nucleo 3D, brilho interno, glow, 120 particulas, 12 eletrons com rastro e 3 aneis em velocidades diferentes. O corpo e um **gradiente colorido animado** (verde `#00E676` -> agua -> ciano -> azul `#2196FF` -> violeta -> rosa) que gira por matriz, em vez de duas cores chapadas. A paleta e fixa da esfera; trocar o tema do app nao apaga o gradiente.
  - **Estados reais:** parada respira devagar; falando/streaming pulsa forte, cresce, brilha mais e acelera; sem provedor remoto/GGUF importado ou com o nucleo offline fica fraca e acinzentada. No modo de voz cresce e mexe com a fala; no Inicio usa o modo compacto como hero atras do conteudo e no Chat fica atras das mensagens com transparencia.
  - **Tema Nano padrao em todo o app:** `colors.xml` nativo em verde `#00E676` + azul `#2196FF`, fundo `#04050E` e surface `#0A1024`; sem amarelo/ciano. O usuario nao precisa trocar tema.
  - **Testes (11/12/2026):** no AVD API 30, com provedor remoto e nucleo online o centro da esfera ficou 96% saturado e 99,5% dos pixels mudaram entre frames; sem provedor o centro ficou 0% saturado e so ~8% de animacao (cinza/fraca); com nucleo offline e provedor presente ficou 0% e voltou a 96% ao ligar o nucleo e tocar **Verificar**; no Chat a esfera colorida apareceu atras das mensagens (~81% de saturacao no centro). O streaming respondeu pelo provedor mock e a voz foi exercitada no TTS do AVD (a voz real depende do TTS do celular).
  - **Build 1.18 (19):** APK assinado com 7.138.590 bytes, SHA-256 `F60BB5332BFE609AC2DD83D9ABF4E08B4EE0456814C7944345DDAA901025EE9F`; `python -m pytest tests/cell tests -q` = **143 passed, 1 skipped**.
  - **Publicado em 11/12/2026:** release `v1.18` com `mauxsi-1.18.apk` (7.138.590 bytes, SHA-256 `F60BB533...025EE9F`), asset baixado e SHA conferido; `updates/latest.json` em `versionCode` 19. O script de publicacao passou a calcular o SHA-256 com Python, para nao gravar a barra invertida que o `sha256sum` adiciona em caminhos do Windows.

- **App 1.19 - resposta local sem laco e Modelos com espaco real (11/12/2026):**
  - **Freio de repeticao em duas camadas:** o sampler nativo ganhou `llama_sampler_init_penalties(n_vocab, 64, 1.18, 0, 0)` (penaliza os ultimos 64 tokens) e o novo `RepetitionBrake.kt` corta a mesma linha na 3a vez, frase colada e janela repetida, com teto de 2600 caracteres. `LlamaEngine.generate` pede a parada (`nativeCancel`) e devolve o texto limpo; `Providers.local` passou a usar esse texto final, nao os tokens crus.
  - **Limites por modo:** Chat 512 tokens; Operar Assistido/Plano 512; Operar Direto 224. `AgentRunner`/`ProviderClient` recebem `maxTokens`; o prompt local corta descricoes de ferramentas em 80 caracteres e as skills ficam fora do prompt do modelo local.
  - **Prompts reescritos:** `SYSTEM_PROMPT` e o prompt por modo (Assistido/Plano/Direto) pedem portugues, no maximo 5 capacidades reais com um exemplo, sem repetir frase/lista e sem virar inventario de ferramentas.
  - **Modelo padrao:** Qwen2.5 1.5B Instruct aparece como "Carregar ... (recomendado)" quando esta em `files/models`; tocar no SmolLM2 135M abre escolha entre Qwen e SmolLM2, com aviso de que ele repete. Se o Qwen nao couber na RAM livre, o app oferece "Carregar mesmo assim" (risco explicito) em vez de recusar sem saida.
  - **Modelos com espaco real:** `DeviceInfo.storageFree()` tenta varios caminhos e `storageLabel()` mostra GB ou "indisponivel" (nunca "?"); `ModelCatalog.blockedMessage()` separa bloqueio de RAM x armazenamento (ex.: 11,4 GB em 13 GB livres, ou 3,4 GB de RAM com espaco curto). Download/importacao com `storageFree < tamanho + 256 MiB` e bloqueado antes de escrever, sem opcao "continuar"; a copia usa `.part`, apaga o parcial em falha e explica ENOSPC.
  - **Testes (11/12/2026):** `RepetitionBrake` validado em 4 casos (laco do print, resposta normal, JSON de ferramenta, frase colada): corta em 1 linha e devolve "Tudo bem.". `python -m pytest tests/cell tests -q` = **145 passed, 1 skipped**. Build 1.19 (20) assinado: 7.146.782 bytes, SHA-256 `9C628B7BED2630DBC5F7F2FD7F84ABD7DC03B876494C411D447B9BFF22837F10`.
  - **No AVD x86_64 API 30:** Modelos mostrou **5.1 GB** livres; baixar LFM2-24B (Q4_0, 12,57 GB) abriu "Espaco insuficiente ... precisa de 12.8 GB livres ... Ha 5.1 GB. O download nao foi iniciado" com so Cancelar/Entendi e nenhum `.part` criado; "Carregar SmolLM2..." abriu a escolha Qwen (recomendado) x SmolLM2. O prompt local do modo Direto ficou em 961 tokens (contexto 2048, teto 224) e a geracao comecou sem erro.
  - **Nao avaliado no AVD:** a resposta completa do 135M, porque o emulador gera a ~6-14 s/token e o GGUF de 19 MB de teste tem metadados truncados (arquitetura "?"), respondendo lixo. Qualidade e velocidade reais ficam para o aparelho do usuario.
  - **Publicado em 11/12/2026:** release `v1.19` com `mauxsi-1.19.apk` (7.146.782 bytes, SHA-256 `9C628B7B...837F10`), asset baixado e SHA conferido; `updates/latest.json` em `versionCode` 20.

- **App 1.20 - esfera Nano com a paleta completa do cabelo (11/12/2026):**
  - **Paleta do video:** `NanoOrbView` passou a usar as oito cores do cabelo na ordem rosa `#F5A8C9`, magenta `#FC82CE`, roxo `#C9A8E8`, azul `#86C4EB`, ciano `#A8DCE8`, verde-agua `#8ED1CE`, verde `#6ECA9B` e amarelo palido `#FFF3B3`, com o verde em mecha dupla para aparecer de verdade.
  - **Sem fatia:** o `SweepGradient` saiu. O corpo e um `LinearGradient` com 15 paradas (as 8 cores + intermediarias), desenhado no espaco UNIT e transformado por matriz: gira ~15 graus/s, oscila o angulo e desliza um pouco. Nao existe costura nem setor de pizza, e a paleta inteira cabe na esfera.
  - **Veios orbitando:** cinco manchas radiais (rosa, azul, verde, roxo, amarelo) orbitam dentro de um recorte circular, cada uma com orbita, velocidade e raio proprios. E o que faz todas as cores aparecerem ao mesmo tempo e se misturarem sem virar uma cor so.
  - **Texto sedoso:** ganho de saturacao so no gradiente (`vivid()`), sombra arrovecida leve, faixa de brilho quase imperceptivel, tres mechas paralelas como fios, nucleo curto no canto e 24 estrelinhas de quatro pontas cintilando; aneis finos e eletrons continuam.
  - **Estados:** com nucleo/provedor a esfera fica viva e colorida; sem vigor ela mistura 46% com lilas `#B9B4C9` e fica mais lenta, mas continua pastel (nunca cinza chapada).
  - **Testes (11/12/2026):** `python -m pytest tests/cell tests -q` = **145 passed, 1 skipped**. No AVD API 30 (x86_64), com nucleo online: saturacao media do disco **0,44** e **0,41** em dois quadros com 12 s de diferenca, brilho ~0,78, verde em 39% e 37% dos pixels e matizes cobrindo rosa/magenta, roxo, azul, ciano, verde e amarelo; os dois quadros mostram as manchas em posicoes diferentes (cores andando). Sem nucleo: saturacao 0,21, ainda colorida. O primeiro teste com veios de raio 0,72r travou o emulador por renderizacao em software; o raio foi reduzido para 0,50r (mesmo visual, ~1/3 do custo por quadro).
  - **Build 1.20 (21):** APK assinado com 7.146.781 bytes, SHA-256 `5BCA6F3AED1EF6C290F89B559EE54A9E68583771493E209D0037EDC1145F8DCB`.
  - **Publicado em 11/12/2026:** release `v1.20` com `mauxsi-1.20.apk` (7.146.781 bytes, SHA-256 `5BCA6F3A...5F8DCB`), asset baixado e SHA conferido; `updates/latest.json` em `versionCode` 21. O primeiro envio usou o `module.toml` ainda em 1.19 e sobrescreveu o asset do release `v1.19`; o APK real da 1.19 (7.146.782 bytes) foi reenviado ao `v1.19` e o `module.toml` foi corrigido para 21/1.20 antes de publicar de novo.
