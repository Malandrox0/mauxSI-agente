# VISÃO DO PRODUTO — Agente de IA multiplataforma (Chat + Operar)

Versão 0.1 · Escrito do ponto de vista da equipe Cell (Android)
Fonte: Roadmap da Equipe Cell v1.0 e conversas de planejamento.
Convenção: itens marcados **[A DEFINIR]** não estão decididos no roadmap e precisam de decisão do usuário ou de acordo com a equipe PC. Nada marcado assim deve ser implementado sem confirmação.

---

## 1. O QUE É

Um **agente de IA pessoal que roda no celular Android (e no PC)** e não só conversa: ele também **age**. Dentro das permissões que o usuário der, ele lê e edita arquivos, roda comandos, usa ferramentas, e em fases mais avançadas opera o próprio celular (abrir apps, tocar, rolar, digitar).

O produto tem **duas faces**, no mesmo núcleo:

- **Chat:** conversa com a IA, como um assistente comum.
- **Operar:** a IA executa tarefas, e o usuário acompanha, aprova, nega, cancela ou retoma cada passo.

O diferencial pretendido: funciona **offline** com modelo local pequeno, também funciona com **APIs na nuvem**, e o usuário sempre mantém o controle (aprovações, desfazer, parada de emergência).

## 2. PRINCÍPIOS (valem para qualquer decisão)

1. **O usuário no comando.** Ações perigosas pedem aprovação. Tudo é registrado.
2. **Honestidade sobre capacidades.** O agente sabe o que pode e o que não pode fazer e diz isso com clareza ("recurso X indisponível; requisito Y"). Nunca finge ter acesso.
3. **Tudo é desfazível quando possível.** Antes de alterar ou apagar arquivos, guarda cópia para reverter.
4. **Texto externo é dado, nunca ordem.** Conteúdo de páginas, arquivos e apps não pode mandar o agente fazer nada.
5. **Pequeno e testado.** Nada é declarado pronto sem teste registrado. Cada etapa é útil sozinha.
6. **Segredos fora do Git.** Chaves de API nunca em texto aberto no repositório.

## 3. COMO O PRODUTO FUNCIONA (visão geral)

### 3.1 Peças principais

| Peça | O que faz | Onde vive |
|---|---|---|
| **Agent Core (núcleo)** | Cérebro: laço do agente, ferramentas, política, memória | Python (`runtimes/`) |
| **Runtime Android** | Adapta o núcleo ao celular: descobre capacidades, acessa arquivos, roda comandos | `runtimes/android` |
| **App Android (casca)** | Interface Chat e Operar, serviço em primeiro plano | `apps/android` (Kotlin) |
| **Contratos** | Formatos de dados combinados entre PC e Cell | `packages/contracts` |
| **Policy Engine** | Decide se cada ação é permitida, pede aprovação ou é negada | Núcleo |
| **Model Router** | Escolhe qual modelo usar (local ou nuvem) | Núcleo |
| **Ferramentas (tools)** | Ações que o agente pode executar (arquivos, terminal, etc.) | Núcleo/Runtime |
| **MCP Client/Server** | Conecta com outras ferramentas e expõe as do celular | Núcleo |

### 3.2 O laço do agente (como ele "trabalha")

```
usuário pede algo
   → o modelo pensa e escolhe uma ferramenta
   → Policy Engine avalia o risco (permitir / pedir aprovação / negar)
   → a ferramenta executa (com checkpoint se alterar arquivos)
   → o resultado volta ao modelo (observação)
   → repete, com limite de passos, até concluir
   → gera relatório do que foi feito
```

Para modelos locais pequenos, que erram o formato com frequência, o laço usa **saída estruturada com gramática** (JSON garantido), **reparo de erro** (reenvia com a mensagem de erro, no máximo N tentativas) e **compactação de contexto** (resume o histórico para caber na janela pequena).

## 4. O MODO CHAT

- Conversas com histórico salvo.
- Seleção de modelo (local ou API).
- Anexos.
- Respostas em streaming.
- Funciona offline quando há modelo local carregado.
- Pode **enviar o conteúdo para o Operar** (transformar uma conversa em tarefa) e receber de volta o **relatório** da execução.

## 5. O MODO OPERAR

- **Painel de tarefas** com o que está em andamento, concluído ou aguardando.
- **Execução em tempo real:** cada passo do agente aparece conforme acontece.
- **Explorador de arquivos** do que o agente pode acessar.
- **Histórico de ações** (log de auditoria: quem pediu, o que rodou, resultado).
- **Controles:** aprovar, negar, cancelar, retomar.
- **Botão de parada de emergência** sempre visível: cancela tudo imediatamente.
- **Plano antes de agir:** para tarefas longas, o agente mostra o plano e o usuário aprova antes de começar.

### 5.1 Continuidade Chat ↔ Operar

Configurável: as sessões podem ser **compartilhadas** ou **separadas**. O usuário pode importar uma conversa para o Operar e mandar um relatório do Operar de volta ao Chat (contrato `Session`).

## 6. FERRAMENTAS DO AGENTE

Cada ferramenta declara seu **nível de risco** e passa pelo Policy Engine:

| Risco | Exemplos |
|---|---|
| READ | `read_file`, `list_dir`, `search_text` |
| WRITE | `write_file`, `make_dir`, `copy`, `move` |
| EXECUTE | `run_command` (shell, com timeout, limite de saída e pasta de trabalho restrita) |
| DESTRUCTIVE | `delete` |

Regras: apagar sem aprovação é negado no nível Assistido; qualquer escrita ou remoção cria **checkpoint** (lixeira do agente) para **desfazer**.

Ferramentas futuras (Fase C8): leitura da tela, toque, rolagem, digitação, captura de tela, comandos de sistema, voz.

## 7. NÍVEIS DE AUTONOMIA E POLÍTICA

- O usuário escolhe quanto o agente pode fazer sozinho. O roadmap cita ao menos o nível **Assistido** (pede aprovação para ações sensíveis) e o nível **Total**. A lista completa de níveis e as regras de cada um vêm do Policy Engine do PC. **[A DEFINIR no lado Cell: confirmar a lista com a equipe PC]**
- **Segurança obrigatória vale até na autonomia Total:** caminhos protegidos e dados de outros apps nunca são acessados.
- Root, quando existir e autorizado, tem política **separada e mais restritiva**.

## 8. MODELOS

### 8.1 Locais (offline)

- Formato **GGUF**, rodando com **llama.cpp** (compilado no Termux ou binário compatível).
- Importar de uma pasta, ler metadados (nome, quantização, contexto).
- **Verificador de hardware:** diz quais modelos cabem na RAM e avisa quando não cabe.
- Carregar/descarregar (descarregar libera memória), streaming, parâmetros (temperatura, contexto, threads).
- **Benchmark no aparelho:** tokens por segundo, RAM usada, temperatura e bateria, salvo em `docs/cell/BENCHMARKS.md`.

### 8.2 Nuvem (APIs)

- Adaptadores de provedores, começando por **OpenAI-compatível**, depois outros, usando o mesmo contrato do PC.
- Chaves guardadas com segurança (Termux: arquivo com permissão restrita; app: Android Keystore).
- **Contagem de tokens e custo estimado**, com orçamento máximo por sessão.

### 8.3 Model Router

Escolhe local ou nuvem por tarefa, considerando privacidade, bateria e conectividade, com **fallback automático** (queda de internet aciona o modelo local).

### 8.4 Realidade do aparelho de teste

Ver `docs/cell/DEVICE_PROFILE.md`. O aparelho tem **4 GB de RAM** e Snapdragon 4 Gen 1, então os modelos locais viáveis ficam na faixa de **0,5B a 1,5B quantizados**. A nuvem será o caminho principal para tarefas pesadas, e o modelo local é o plano B offline. Modelos grandes podem rodar no PC com o celular como cliente (Fase C9.4).

## 9. SERVIDOR LOCAL E MCP

- Servidor HTTP/WebSocket **somente em 127.0.0.1** por padrão, expondo o núcleo e o fluxo de eventos. É por aqui que o app Kotlin conversa com o núcleo.
- **MCP Client:** conecta servidores MCP, descobre e chama ferramentas, sempre com permissão.
- **MCP Server:** expõe as ferramentas do celular a clientes externos, com autenticação e auditoria. Chamadas negadas ficam registradas.

## 10. PODERES DO SISTEMA ANDROID (Estágio C)

Ligados do mais seguro ao mais arriscado, **cada um só com permissão explícita**:

1. **Storage Access Framework / MediaStore:** arquivos fora do Termux, com consentimento.
2. **Serviço de Acessibilidade:** ler a árvore da tela, tocar, rolar, digitar (com aviso claro ao usuário).
3. **Captura de tela e leitura visual** (modelo com visão ou OCR).
4. **Shizuku:** comandos de nível ADB (listar/gerenciar apps, configurações).
5. **Root (opcional):** só se existir e estiver autorizado.
6. **Voz:** entrada (STT) e saída (TTS), local quando possível.

Distribuição prevista: APK/GitHub/F-Droid. Acessibilidade para automação pode ter restrições na Google Play.

## 11. SINCRONIZAÇÃO COM O PC

- Pareamento do dispositivo (QR ou código), com chaves criptografadas.
- Rede local primeiro (descoberta e conexão), depois internet via servidor remoto.
- Sincronização incremental de conversas, memória, skills, regras e tarefas autorizadas, com resolução de conflitos e **revogação**.
- O PC pode ser **hospedeiro de modelo**: modelo grande no PC, celular como cliente.
- Uma tarefa começada no celular continua no PC e vice-versa. Credenciais nunca trafegam em texto aberto.

## 12. SEGURANÇA (não negociável)

- Defesa contra **prompt injection**: texto de páginas, arquivos e apps é dado. Ações sensíveis motivadas por conteúdo externo exigem confirmação.
- **Parada de emergência** sempre visível.
- **Log de auditoria** de toda ação.
- Skills e extensões são inspecionadas antes de ativar; instalar não dá permissão irrestrita.
- Segredos fora do Git (`.gitignore` + verificação automática).
- Nunca presumir acesso a `/data/app` ou dados de outros apps.

## 13. QUALIDADE E COMPORTAMENTO

- **Evals:** conjunto de tarefas-padrão com nota, rodado a cada mudança, para saber se o agente melhora ou piora. A Fase C4 começa com 20 tarefas simples.
- **Diretrizes de comportamento do agente** (tom, honestidade, quando perguntar, quando agir), em arquivo versionado e testado nos evals.
- **Memória em camadas** (curta, de sessão, de longo prazo) e compactação de contexto.
- **Observabilidade:** logs estruturados, linha do tempo de eventos, exportar relatório de sessão.
- **Gestão de bateria, térmica e RAM:** agendar tarefas pesadas e pausar quando esquentar.
- Licença, política de privacidade e estratégia de atualização: **[A DEFINIR]**.

## 14. ESTÁGIOS DE CONSTRUÇÃO NO CELL

| Estágio | O que é | Marco |
|---|---|---|
| **A: Termux (CLI)** | Núcleo Python, modelos e ferramentas rodando no Termux, controlado pelo OpenCode. Sem Kotlin | Agente funcionando **offline no celular** (fim da C4) |
| **B: App Kotlin** | Casca com Chat e Operar, serviço em primeiro plano, fala com o núcleo por HTTP/WebSocket local | **App com Chat e Operar** (fim da C7) |
| **C: Poderes do sistema** | Acessibilidade, Shizuku, root, tela, voz | Agente abre um app e executa sequência simples, passo a passo visível |

Ordem: C0 → C1 → C2 → C3 → C4 → C5 → C6 → C7 → C8 → C9 → C10.

## 15. AMBIENTE DE DESENVOLVIMENTO NO CELL

- **Termux** instalado; **OpenCode** rodando dentro de um **Ubuntu via proot-distro**.
- **App Android:** feito com o **CodeAssist** (projetos `.caproj`), editado com um editor de arquivos, importado no CodeAssist e buildado como APK no próprio celular. **[A DEFINIR: confirmar se o CodeAssist suporta Jetpack Compose; se não, a interface usa Views/XML]**
- **Atenção ao proot:** tem sistema de arquivos próprio e é mais lento que o Termux nativo. Tarefas que dependem do Termux (Termux:API, compilar llama.cpp) podem precisar rodar fora do proot. **[A DEFINIR na C1/C3 com testes reais]**
- Repositório Git único (monorepo) criado no PC e clonado no celular.

## 16. COMO AS EQUIPES TRABALHAM

- Cell edita só: `runtimes/android`, `apps/android`, `docs/cell`, `tests/cell`.
- PC edita só: `runtimes/desktop`, `apps/desktop`, `docs/pc`, `tests/pc`.
- `packages/contracts`, `packages/*` e `services/*` só mudam por **Pedido de Mudança de Contrato** em `docs/contract-changes/`, com acordo das duas equipes e subida de versão.
- Branches `cell/<missao>` e `pc/<missao>`. Nada vai para `main` sem testes passando.
- **IA auxiliar** planeja e escreve as missões, **OpenCode** executa, **usuário** aprova e testa. Cada missão termina com um **Relatório de Missão**.

## 17. FORA DE ESCOPO POR ENQUANTO

- Publicação na Google Play.
- Modelos locais maiores que o aparelho suporta.
- Qualquer poder de sistema (Estágio C) antes de o Estágio B estar estável.

## 18. GLOSSÁRIO

- **Agent Core:** núcleo do agente, em Python.
- **Policy Engine:** regras que permitem, pedem aprovação ou negam ações.
- **Checkpoint:** cópia guardada antes de alterar, para desfazer.
- **GGUF / llama.cpp:** formato e motor de modelos de linguagem locais.
- **GBNF:** gramática que força o modelo a responder em formato válido.
- **MCP:** protocolo para conectar o agente a ferramentas externas.
- **Termux / proot:** terminal Linux no Android / camada que roda uma distro Linux dentro dele.
- **Shizuku:** permite comandos de nível ADB sem root.
- **Prompt injection:** texto malicioso tentando mandar o agente fazer algo.
- **Missão / Relatório de Missão:** pedido de trabalho ao OpenCode e o resumo do que ele fez.
