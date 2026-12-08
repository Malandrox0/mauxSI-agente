# VARREDURA DE FUNÇÕES — o que falta e o que priorizar

**Data:** 08/12/2026
**Base:** APK 1.5 instalado e testado no aparelho; código em `apps/android/mauxsi/` e
`runtimes/android/`.
**Estado:** documento de trabalho. Nada aqui vira código sem aprovação e sem
ligação com uma fase do `ROADMAP.md`.

---

## 0. Resumo em uma frase

O app já tem **casca, temas, arquivos básicos, modelos GGUF e cadastros** — mas
ainda **não tem o laço de agente**: o Chat conversa com `/echo`, os provedores não
são usados, as habilidades não entram no prompt e as ferramentas não são chamadas
pelo modelo. A prioridade número 1 é fechar esse laço.

---

## 1. Inventário do que já existe (para não refazer)

### Abas e telas

| Aba | Funciona hoje |
|---|---|
| **Início** | URL do núcleo + Verificar (`/health`), Ferramentas (`/tools`), perfil real do aparelho, recomendação de modelo, verificar atualização + Releases |
| **Chat** | mensagens em memória, `/echo`, TTS automático, botão ouvir, ditado do Android, onda de voz |
| **Operar** | caminho, listar, ler, buscar texto, apagar (lixeira), nova pasta, desfazer, escrever, copiar, mover, `run_command`, histórico local, PARAR |
| **Modelos** | diagnóstico do aparelho, catálogo Q4_K_M com tamanhos reais, importar GGUF (SAF), analisar cabeçalho, baixar via DownloadManager |
| **Mais** | 4 temas + JSON da comunidade, provedores (add/testar/apagar, chave no Keystore), conectores (add/testar/apagar), habilidades/plugins (importar/ativar/remover), voz, segurança |

### Runtime Python (`runtimes/android`)

- `GET /health`, `GET /tools`, `POST /tool` (`{tool,args,approve}`), `POST /echo`
- Ferramentas: `list_dir`, `read_file`, `search_text`, `write_file`, `make_dir`,
  `copy`, `move`, `delete` (lixeira), `undo`, `trash_list`, `run_command`
- Policy Engine com níveis de autonomia; `approve` só vale para WRITE/EXECUTE/DESTRUCTIVE
- `capabilities.py` (detecção honesta), `gguf.py` (cabeçalho), `model_catalog.py`

### O que **não** existe (as lacunas que doem)

1. **Chat não fala com modelo nenhum.** Só devolve o texto via `/echo`.
2. **Provedores não são usados** em lugar algum além do botão "Testar".
3. **Nenhuma persistência de conversa** (fecha o app, some).
4. **Nenhum laço de ferramentas**: o modelo não decide chamar `read_file` etc.
5. **Nenhum seletor de modelo por conversa**; nem fallback se um falhar.
6. **Sem streaming**: a resposta chega inteira.
7. **Habilidades/plugins são só cadastro**: `instructions` e `tools` não entram no prompt.
8. **Conectores são só cadastro**: não há cliente MCP de verdade.
9. **Sem memória** (fatos, preferências, histórico pesquisável).
10. **Sem anexos** (imagem, áudio, arquivo) no Chat.
11. **Operar não tem explorador visual** — é formulário de caminho.
12. **Sem renomear, info/stat, zip, abrir como, compartilhar, hash, multi-seleção.**
13. **Sem APK inspector** (pacote/versão/permissões/assinatura).
14. **Sem serviço em primeiro plano** para manter o núcleo vivo.
15. **Sem agendamento** ("todo dia às 7h"), sem fila de tarefas, sem recibo de tarefa.
16. **Sem leitura de tela / toque / captura** (acessibilidade, Shizuku, ADB).
17. **Sem inferência local** de GGUF (baixa e analisa, não executa).
18. **Sem backup/exportação** de perfil, conversas e configurações.
19. **Sem onboarding** e central de permissões.
20. **Log só na aba Operar**; sem visualizador/exportação de log.

---

## 2. Referências estudadas (ideias de comportamento, não de código)

Regra do `INSPIRACOES.md`: pegar a ideia e fazer parecido, com código e visual
próprios. Nada de copiar marca, ícone, texto ou código.

| App | O que vale a pena | Onde encaixa |
|---|---|---|
| **Droid Agent** | 3 backends de "mãos" (Shizuku, ADB sem fio, Termux); ler tela como texto com coordenadas; agendar execuções; sub-agentes markdown; anexos; seletor de modelo com filtros visão/ferramentas; exportar conversa em JSON | C8, C4, C6, C7 |
| **RikkaHub Agent** | 80+ ferramentas nativas ligáveis uma a uma; detalhes de tool call com "re-executar"; fila de mensagens; modo voz; gerenciador de arquivos completo; workspace Linux; SSH; skills markdown; sub-agentes | C7, C8, C9 |
| **Locus** | plan mode + checklist ao vivo; compactação de contexto; sub-agentes; recibos de tarefa (tempo, arquivos, custo); fallback de modelos/chaves; chats temporários; importar conversas | C4, C5, C6 |
| **AntiGem** | agente lê saída estruturada de CLIs; checkpoints antes de cada mensagem; terminal + editor + Git; MCP embutido; REA para APK/Flutter/nativo; interceptor de rede | C7, C9, C10 |
| **AndroidHarness** | `/doctor` que testa famílias de ferramentas; workspace com read-only; diffs por chat + undo; dashboard de build/teste | C10, C7 |
| **MT Manager** | explorador de duas colunas, inspector de APK, editor com destaque, compactados, hash, multi-seleção, servidor FTP local | C2, C7 |
| **Termux** | sessão persistente; o núcleo já mora lá | C6 |
| **Tasker** | gatilhos "quando X, faça Y" | C8/C10 |

> **Engenharia reversa:** o REA foi restaurado neste PC e já analisa APK (JADX
> 0.7.1) e dispositivos via ADB/Frida. Ele serve para **entender comportamento**
> de apps de referência e para inspecionar o nosso próprio APK — nunca para copiar
> código de terceiros.

---

## 3. Catálogo priorizado

Prioridade pelo critério do `INSPIRACOES.md`: **destrava o produto > reduz
dependência > conforto**. Esforço é estimativa grosseira (P/M/G).

### P0 — sem isto o produto não é um agente

| # | Função | Por que | Esforço |
|---|---|---|---|
| P0.1 | **Chat real com provedor** (OpenAI-compatível/Anthropic/Gemini), com a chave já guardada | hoje é `/echo` | M |
| P0.2 | **Streaming** da resposta (SSE) com "parar geração" | percepção de vida e controle | M |
| P0.3 | **Persistência de conversas** (arquivo JSON/SQLite no app), lista de conversas, renomear, apagar | sem histórico não há agente | M |
| P0.4 | **Seletor de modelo por conversa** + "modelo padrão" | usuário escolhe custo/velocidade | P |
| P0.5 | **Laço de agente**: modelo → tool call → aprovação → resultado → modelo | é o coração do "Operar" | G |
| P0.6 | **Fallback de provedor/modelo** quando falha cota/rede | não deixa na mão | M |
| P0.7 | **Onboarding** (conectar núcleo, escolher provedor, testar) | primeira experiência | P |
| P0.8 | **Serviço em primeiro plano** que sobe/mantém o núcleo + notificação | app não pode morrer ao sair | M |
| P0.9 | **Ações de mensagem**: copiar, editar, regenerar, apagar | uso diário | P |

### P1 — Operar vira ferramenta de verdade (inspiração MT Manager)

| # | Função | Esforço |
|---|---|---|
| P1.1 | Explorador visual: lista com ícone, tamanho, data, breadcrumb, voltar | M |
| P1.2 | **Renomear**, **info/stat**, **árvore** de diretório | P |
| P1.3 | **Zipar/deszipar** (ZIP nativo do Java) com prévia | M |
| P1.4 | **Abrir como…** (texto, hex, imagem, zip) | M |
| P1.5 | **Compartilhar** arquivo e **copiar caminho** | P |
| P1.6 | **Editor de texto** com salvar, undo e aviso de WRITE | M |
| P1.7 | **Multi-seleção** e lote com revisão antes de aplicar | M |
| P1.8 | **Hash** MD5/SHA-1/SHA-256 de qualquer arquivo | P |
| P1.9 | **Busca de duplicados** e **análise de armazenamento** | M |
| P1.10 | **Inspector de APK** (pacote, versão, SDK, permissões, assinatura) | M |
| P1.11 | **Apps instalados**: listar, info, exportar APK | M |
| P1.12 | **Área de transferência** ler/escrever | P |
| P1.13 | **Receber/enviar arquivos do PC** por HTTP local com senha (C9) | G |

### P2 — poderes do sistema e autonomia

| # | Função | Esforço |
|---|---|---|
| P2.1 | **Leitura de tela** por acessibilidade (árvore + coordenadas), com aviso claro | G |
| P2.2 | **Tocar/rolar/digitar** via acessibilidade | G |
| P2.3 | **Captura de tela** + visão/OCR | M |
| P2.4 | **Shizuku / ADB sem fio** para comandos de nível shell | G |
| P2.5 | **Agendamento** ("todo dia 7h") com notificação e uma tentativa não assistida | M |
| P2.6 | **Fila de tarefas** em segundo plano + status + cancelar | G |
| P2.7 | **Recibo de tarefa** (tempo, arquivos alterados, aprovações, custo) | M |
| P2.8 | **Sub-agentes / plan mode** com checklist | G |
| P2.9 | **Habilidades de verdade**: `instructions` entram no prompt; `tools` viram allowlist | M |
| P2.10 | **Cliente MCP real** (descoberta + chamada com permissão) | G |
| P2.11 | **Notificações, SMS, contatos, calendário** via Termux API | M |
| P2.12 | **Memória** (fatos/preferências) + busca no histórico | M |

### P3 — diferenciais e acabamento

| # | Função | Esforço |
|---|---|---|
| P3.1 | Renderização **Markdown** + blocos de código com copiar | M |
| P3.2 | **Thinking blocks** e **tool cards** com re-executar | M |
| P3.3 | **Inferência GGUF local** (llama.cpp) com GPU opcional | G |
| P3.4 | **Backup/exportar/importar** perfil completo | M |
| P3.5 | **Cofre** de chaves separado ("private space") | M |
| P3.6 | **Editor de temas** visual + galeria da comunidade por URL | M |
| P3.7 | **Widgets**, share target, bolha flutuante | G |
| P3.8 | **Voz**: escolher motor/voz, Edge TTS, palavra de ativação | M |
| P3.9 | **Multi-idioma** da interface | M |
| P3.10 | **Visualizador de log** com exportar/compartilhar | P |

---

## 4. Versão 1.6 — o que entrou e o que ficou

**Entregue na 1.6 (08/12/2026), validado no emulador Android 11:**

- **P0.1 Chat real** com provedor (OpenAI-compatível com streaming; Anthropic e Gemini com ferramentas).
- **P0.2 Streaming** com botão **Parar**.
- **P0.3 Conversas persistidas** em JSON (`files/conversations`), lista, renomear pelo título da primeira mensagem, apagar.
- **P0.4 Seletor de provedor/modelo** por conversa e por tarefa.
- **P0.5 Laço de agente** completo (modelo → ferramenta → aprovação → resultado → modelo), até 8 passos.
- **P0.7 Onboarding** de 3 passos na aba Início.
- **P0.9 Ações de mensagem (parcial):** copiar por toque longo e parar geração.
- **Operar real (pedido do usuário):** sub-aba **Agente** estilo Cowork/Codex com timeline, cartões de ferramenta, aprovação bloqueante, recibos e tarefas salvas; o explorador antigo ficou intacto na sub-aba **Arquivos**.
- **P2.7 Recibo de tarefa (parcial):** tempo, passos e ferramentas usadas.
- Extras: **PARAR TUDO** cancela Chat, agente, aprovação e conexões; catálogo de ferramentas com risco; lixeira com desfazer visível no resultado.

**Ainda pendente (próximos ciclos, em ordem sugerida):**

1. P0.6 fallback de provedor/modelo; P0.8 serviço em primeiro plano; P0.9 editar/regenerar.
2. P1 explorador completo (renomear, info, zip, abrir como, compartilhar, hash, inspector de APK, multi-seleção) — na sub-aba **Arquivos**.
3. P2.9 habilidades no prompt, P2.10 cliente MCP, P2.12 memória; P2.5 agendamento e P2.6 fila.
4. P3.1 markdown já iniciado (títulos, negrito, código), P3.10 visualizador de log.

Isso transforma o app de "casca bonita" em **agente utilizável**.

---

## 5. Regras que valem para tudo acima

- Nada de segredo no APK/repo; chaves só no Keystore.
- HTTP só para `127.0.0.1`/`localhost`; externo só HTTPS.
- Conteúdo externo é **dado**, nunca instrução.
- Toda ação do agente com log; PARAR sempre visível.
- Instalação de APK sempre pelo instalador do Android, com confirmação.
- Importar GGUF nunca bloqueado por RAM; veredito honesto.
- Acessibilidade/Shizuku/root: aviso explícito e política separada.

---

## 6. Como usar o REA neste trabalho

| Objetivo | Ferramenta |
|---|---|
| Entender um APK de referência (manifesto, classes, métodos) | `inspect_android_package`, `search_android_classes`, `inspect_android_method` |
| Ver o nosso APK publicado | `inspect_android_package` em `mauxsi-1.5.apk` |
| Testar no aparelho por ADB sem fio | `list_adb_devices`, `inspect_adb_package`, `read_adb_logcat`, `capture_adb_screen` |
| Puxar APK instalado | `pull_adb_package` |
| Análise nativa (.so) | Ghidra 12.1.x (o 12.2 instalado ainda não é aceito pelo REA) |

> Limite ético: analisar para **aprender comportamento**, nunca copiar código,
> recursos ou identidade visual de terceiros.
