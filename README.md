# mauxSI-agente

### INTELLIGENCE WITHOUT BORDERS. CONTROL WITHOUT CHAOS.

**Uma plataforma de agentes de inteligência artificial autônomos, híbridos e multiplataforma.**

Um ecossistema que conecta raciocínio, memória, ferramentas e execução em diferentes dispositivos.

![Status](https://img.shields.io/badge/STATUS-EM%20DESENVOLVIMENTO-00C9FF?style=for-the-badge)

![Platforms](https://img.shields.io/badge/PLATFORMS-ANDROID%20%7C%20WINDOWS-7B61FF?style=for-the-badge)

![Architecture](https://img.shields.io/badge/ARCHITECTURE-MODULAR-00D4AA?style=for-the-badge)

![AI](https://img.shields.io/badge/AI-HYBRID-FFB84D?style=for-the-badge)

**LOCAL INTELLIGENCE · CLOUD INTELLIGENCE · AUTONOMOUS EXECUTION**

---

## 01 — Visão geral

O **mauxSI-agente** é um projeto de plataforma de inteligência artificial desenvolvido para funcionar em diferentes dispositivos e ambientes operacionais.

A proposta é construir um agente capaz de compreender objetivos, planejar tarefas, utilizar ferramentas, desenvolver software, pesquisar informações, interagir com aplicações e executar operações autorizadas pelo usuário.

Diferentemente de um chatbot convencional, o projeto pretende unir inteligência e capacidade operacional em uma arquitetura extensível, com modelos locais e provedores externos.

> Uma inteligência compartilhada, múltiplos dispositivos, ferramentas especializadas e autonomia controlada pelo usuário.

**Estado:** o aplicativo Android (Cell) já está publicado e funcionando — v1.12 com núcleo nativo dentro do app, sem depender de Termux — e o aplicativo Windows está em desenvolvimento. As capacidades marcadas como planejadas neste documento ainda são objetivos.

## 02 — Pilares do projeto

| Pilar | Objetivo |
|---|---|
| Inteligência híbrida | Combinar modelos locais e APIs externas |
| Autonomia | Planejar e executar tarefas em múltiplas etapas |
| Multiplataforma | Operar inicialmente em Android e Windows |
| Multiagentes | Coordenar agentes especializados |
| Extensibilidade | Adicionar ferramentas, integrações e Skills |
| Segurança | Controlar permissões, execução e acesso aos recursos |
| Sincronização | Compartilhar contexto e tarefas entre dispositivos |

## 03 — Dois ambientes de interação

### CHAT

Ambiente conversacional para:

- Conversas, histórico e memória.
- Seleção de modelos.
- Arquivos, imagens e voz.
- Pesquisa e investigação.
- Planejamento de projetos.
- Gerenciamento de agentes e Skills.

### OPERAR

Workspace dedicado ao trabalho autônomo do agente.

Não é apenas um chat com ferramentas. É um ambiente próprio para acompanhar, autorizar e controlar tarefas.

Componentes (já no Cell, a partir da v1.9):

- Painel de tarefas.
- Conversa com o agente executor.
- Explorador de arquivos.
- Terminal, quando disponível.
- Navegador.
- Painel de ferramentas.
- Monitor de atividades.
- Histórico de execução.
- Aprovação e controle de permissões.
- Pausa, cancelamento e retomada.

No Cell, o Operar trabalha em três modos: Assistido, Plano e Direto.

A continuidade entre Chat e Operar será configurável: o usuário poderá compartilhar contexto, manter sessões separadas, importar conversas e transferir relatórios.

## 04 — Arquitetura

O sistema separa o núcleo lógico das capacidades de execução específicas de cada dispositivo.

```mermaid
flowchart TB
  USER[Usuário] --> UI[Interfaces Chat / Operar]
  UI --> CORE[Agent Core]
  CORE --> INT[Intelligence Layer]
  CORE --> MEM[Memory]
  CORE --> AG[Multiagent System]
  CORE --> SK[Skills]
  CORE --> TOOLS[Tool Registry]
  CORE --> MCP[MCP Client / Server]
  CORE --> POLICY[Policy Engine]
  POLICY --> RUNTIME[Execution Runtime]
  RUNTIME --> ANDROID[Android Runtime]
  RUNTIME --> WINDOWS[Windows Runtime]
  RUNTIME --> REMOTE[Remote Runtime]
```

### Agent Core

Responsável por raciocínio, planejamento, memória, orquestração e ciclo de execução.

### Intelligence Layer

Integra modelos locais e provedores externos por adaptadores independentes. O Model Router deverá considerar complexidade, recursos, privacidade, custo, velocidade e disponibilidade.

### Execution Runtime

Executa operações nos dispositivos. O modelo não recebe acesso irrestrito ao sistema operacional: solicita operações, que passam por validação de permissões e políticas.

### Tool Registry

Registra ferramentas, capacidades disponíveis por dispositivo, requisitos e permissões.

## 05 — Inteligência híbrida

O projeto já suporta, no Cell (a partir da v1.12):

- Modelos locais GGUF com motor llama.cpp dentro do app, sem depender de Termux ou de outro aplicativo.
- APIs externas por adaptadores independentes.
- Seleção de modelo por tarefa, com roteador multi-modelo (visão, texto e voz).
- Fallback conforme disponibilidade.
- Funcionamento offline quando houver modelo local compatível (testado em modo avião, sem Termux).

O catálogo de modelos do LLM Hub 4.8.1 (380 modelos) está disponível como opção no app (v1.14, em rascunho na PR #10).

## 06 — Plataformas

### Android

Aplicativo Android com Runtime próprio e núcleo nativo dentro do app, usando mecanismos legítimos do sistema:

- Kotlin e Android SDK.
- Motor GGUF (llama.cpp) embutido — o app não depende do Termux nem de outro aplicativo para rodar sua IA.
- Storage Access Framework e MediaStore.
- Pasta de projeto escolhida pelo usuário, com organizador de arquivos.
- Servidor MCP próprio em `127.0.0.1:8766/mcp`, com token e aprovação por risco.
- Catálogo de modelos do LLM Hub 4.8.1 (380 modelos) como opção.
- Aba Extensões para Skills, plugins e conectores (cliente MCP Streamable HTTP).
- Tema Nano verde `#00E676` com azul `#2196FF` e esfera de nanotecnologia animada, reativa à voz.

O acesso real dependerá das permissões e limitações do Android.

### Windows

Aplicativo desktop **mauxSI.exe**, com Runtime próprio para:

- Arquivos e diretórios.
- PowerShell e CMD.
- Processos e aplicações.
- Automação de mouse e teclado.
- Captura e análise de tela.
- Navegadores.
- IDEs, Git e ferramentas de desenvolvimento.
- Execução de tarefas em Workspace.

O aplicativo Windows está em desenvolvimento, com layout, tema Nano e esfera iguais aos do Cell.

### Futuro

Linux, servidores externos e outros dispositivos compatíveis.

## 07 — Modos de operação

| Modo | Descrição |
|---|---|
| Standalone | Núcleo e execução no próprio dispositivo |
| Connected | Núcleo em outro dispositivo da rede local |
| Remote | Núcleo hospedado em infraestrutura externa |

A arquitetura deverá permitir combinações, como utilizar a inteligência do PC enquanto o Android executa operações no próprio dispositivo.

## 08 — Sistema multiagente

Um orquestrador principal poderá distribuir tarefas entre agentes especializados.

| Agente | Especialidade |
|---|---|
| Main Agent | Orquestração geral |
| Dev Agent | Desenvolvimento de software |
| Sys Agent | Sistemas e infraestrutura |
| Research Agent | Pesquisa e análise |
| Auditor Agent | Revisão, segurança e validação |

Cada agente poderá possuir identidade, instruções, modelo, Skills, ferramentas, memória, permissões, histórico e limites próprios.

## 09 — Skills e extensibilidade

As Skills são módulos de capacidade importáveis ou criados pelo usuário, gerenciados na aba **Extensões** do app (Cell, a partir da v1.10), junto com plugins e conectores.

Metadados: nome, descrição, autor, versão, origem, compatibilidade, dependências, permissões, configurações e testes.

A interface permite ativar, desativar, configurar, editar, atualizar, reverter e excluir Skills.

Desativar não deverá apagar arquivos. Extensões externas deverão ser inspecionadas e validadas antes da ativação.

Padrão: pouca coisa ligada (vibecoding); o usuário liga só o que vai usar.

## 10 — MCP

O protocolo Model Context Protocol é obrigatório na arquitetura.

**MCP Client:** descoberta de ferramentas, recursos e prompts; conexão com servidores; execução autorizada. Cliente real Streamable HTTP no Cell, a partir da v1.10.

**MCP Server:** exposição das ferramentas e capacidades do próprio agente. Servidor nativo no Cell em `127.0.0.1:8766/mcp` (a partir da v1.11, com token Bearer e aprovação por risco), para que Muse, Claude ou ChatGPT conectem e usem as ferramentas do app remotamente.

Transportes: Streamable HTTP, com autenticação, autorização e auditoria.

## 11 — Segurança e autonomia

A autonomia será controlada por políticas independentes do modelo.

| Nível | Perfil |
|---|---|
| 1 | Observador |
| 2 | Assistido |
| 3 | Operacional |
| 4 | Avançado |
| 5 | Total |
| Personalizado | Permissões granulares |

O nível Total representa a maior autonomia dentro das capacidades e permissões concedidas. Não significa ignorar as proteções do sistema operacional.

Proteções previstas:

- Policy Engine.
- Permissões por ferramenta e dispositivo.
- Sandbox quando aplicável.
- Auditoria.
- Defesa contra prompt injection.
- Autenticação e criptografia.
- Limites de execução.
- Confirmação de operações críticas.
- Cancelamento e modo seguro.

Conteúdo externo será tratado como dado não confiável, não como instrução de autoridade.

## 12 — Sincronização

A sincronização poderá ocorrer pela rede local e pela internet, conforme autorização do usuário.

Dados possíveis: conversas, memória, Skills, regras, agentes, tarefas, configurações e histórico.

Requisitos: identidade dos dispositivos, criptografia, sincronização incremental, versionamento, resolução de conflitos, revogação e recuperação.

Credenciais não deverão ser sincronizadas em texto aberto.

## 13 — Comunidade

O projeto prevê uma biblioteca própria para Skills, agentes, ferramentas e integrações.

Fluxo proposto:

```text
CONTRIBUIÇÃO

  ↓

REVISÃO

  ↓

TESTES

  ↓

ANÁLISE DE SEGURANÇA

  ↓

APROVAÇÃO

  ↓

PUBLICAÇÃO E VERSIONAMENTO

  ↓

ATUALIZAÇÃO DISPONÍVEL

```

Canais comunitários, incluindo WhatsApp, poderão apoiar a comunicação. A distribuição oficial será feita pela biblioteca do ecossistema.

## 14 — Tecnologias previstas

| Área | Direção inicial |
|---|---|
| Agent Core | Python |
| API | FastAPI |
| Comunicação | REST e WebSocket |
| Desktop | Tauri 2 + TypeScript |
| Android | Kotlin |
| Banco local | SQLite |
| Banco remoto | PostgreSQL |
| Modelos locais | GGUF |
| Runtime de modelos | llama.cpp ou compatível |
| Infraestrutura | Docker |
| Integrações | MCP |
| Versionamento | Git |

As tecnologias e versões serão validadas antes de serem fixadas como dependências.

## 15 — Organização do repositório

```text
mauxSI-agente/
├── apps/
│ ├── android/
│ │ └── mauxsi/ # APK Cell: v1.12 publicada, v1.13 fundida, v1.14 em rascunho (PR #10)
│ └── desktop/
├── packages/
│ ├── agent_core/
│ ├── contracts/
│ ├── intelligence/
│ ├── memory/
│ ├── multiagent/
│ ├── security/
│ ├── skills/
│ └── tools/
├── runtimes/
│ ├── android/
│ ├── desktop/
│ └── remote/
├── services/
│ ├── api/
│ ├── community-registry/
│ └── synchronization/
├── infrastructure/
├── docs/
│ ├── cell/ # ROADMAP, VISAO_DO_PRODUTO, DEVICE_PROFILE, CATALOGO_MODELOS_LLMHUB
│ ├── ROADMAP_CELL.md # ponteiro para docs/cell/
│ ├── ROADMAP_PC.md
│ ├── DONATE.md
│ └── contract-changes/
├── updates/
│ └── latest.json # manifesto da versão mais recente do Cell
├── tests/
├── .github/
│ └── FUNDING.yml # botão Sponsor → seção "Apoie o projeto"
├── CODEOWNERS
├── CONTRIBUTING.md
└── README.md

```

A estrutura é uma referência arquitetural. Diretórios e módulos serão consolidados progressivamente, evitando duplicidade de nomes e responsabilidades.

## 16 — Roadmaps

O planejamento é dividido em três níveis:

| Documento | Responsabilidade |
|---|---|
| Roadmap Mestre | Arquitetura global, decisões compartilhadas e integração |
| Roadmap Cell | Aplicativo e Runtime Android |
| Roadmap PC | Aplicativo Windows mauxSI.exe e Runtime desktop |

- [Roadmap da equipe Cell](docs/cell/ROADMAP.md)
- [Visão do produto (Cell)](docs/cell/VISAO_DO_PRODUTO.md)
- [Perfil do aparelho de teste](docs/cell/DEVICE_PROFILE.md)
- [Catálogo de modelos LLM Hub 4.8.1 (Cell)](docs/cell/CATALOGO_MODELOS_LLMHUB.md)
- [Modelos e ferramentas adotados (MT Manager, Termux e LLM Hub)](docs/cell/FERRAMENTAS_ADOTADAS.md)
- [Roadmap da equipe PC](docs/ROADMAP_PC.md)

As equipes podem trabalhar em paralelo, respeitando os limites de responsabilidade e os contratos compartilhados.

## 17 — Organização das equipes

**Equipe Cell:** planejamento e desenvolvimento do ambiente Android.

**Equipe PC:** planejamento e desenvolvimento do aplicativo Windows, `mauxSI.exe`, e de seu Runtime.

**Coordenação compartilhada:** Agent Core, contratos, segurança transversal, protocolos, integração e decisões arquiteturais que afetam ambas as plataformas.

A pasta `packages/contracts` só poderá ser alterada mediante proposta documentada e acordo entre as equipes.

O desenvolvimento será dividido em missões com escopo, arquivos autorizados, testes, critérios de aceitação e relatório.

## 18 — Roadmap Mestre resumido

| Fase | Objetivo |
|---|---|
| 00 | Planejamento |
| 01 | Foundation |
| 02 | Agent Core |
| 03 | Runtimes |
| 04 | Intelligence |
| 05 | MCP |
| 06 | Skills |
| 07 | Multiagent |
| 08 | Synchronization |
| 09 | Tools |
| 10 | Autonomy |
| 11 | Interfaces Chat / Operar |
| 12 | Community |
| 13 | Integration e distribuição |

Nenhuma missão será considerada concluída apenas porque o código foi escrito. É necessário apresentar evidências de testes e validação.

## 19 — Estado atual

| Item | Situação |
|---|---|
| Visão do produto | Definida |
| Arquitetura de alto nível | Planejada, com núcleo nativo implementado no Cell |
| Roadmap Mestre | Elaborado |
| Roadmap Cell | Documentado |
| Roadmap PC | Documentado |
| Repositório GitHub | Criado |
| Contratos | Base inicial v0.1 |
| Agent Core | Núcleo nativo no Cell (Kotlin + llama.cpp), online e offline |
| Intelligence Layer | Roteador multi-modelo (visão, texto, voz); catálogo LLM Hub 4.8.1 com 380 modelos (v1.14, PR #10) |
| Policy Engine | Implementação inicial, com aprovação por risco; requer auditoria |
| Testes | tests/cell 125–126 OK (1 skip); validação no emulador AVD |
| Perfil do aparelho (C0.4) | Medido no aparelho real — `docs/cell/DEVICE_PROFILE.md` |
| APK Android (Cell) | **v1.12 publicada** (versionCode 13, núcleo nativo sem Termux); **v1.13 fundida** (versionCode 14, apk_info/apk_search nativos, aguardando release); **v1.14 em rascunho** (PR #10, versionCode 15, catálogo LLM Hub + MCP nativo) |
| Tema Nano e orbe | Tema Nano verde #00E676 + azul #2196FF, com esfera de nanotecnologia animada e reativa à voz (v1.9) |
| Extensões | Aba Extensões com Skills, plugins e conectores; 18 ferramentas do LLM Hub (v1.14) |
| Servidor MCP próprio | Nativo em 127.0.0.1:8766/mcp, com token e aprovação por risco (v1.11+) |
| Donate | Seção "Apoie o projeto" no README, FUNDING.yml e docs/DONATE.md (PR #7, fundida) |
| Aplicativo Windows mauxSI.exe | Em desenvolvimento; layout e tema iguais aos do Cell |
| Workspace Operar | Implementado no Cell (Assistido, Plano e Direto) |
| MCP completo | Cliente Streamable HTTP e servidor nativo no Cell; conexão com o MCP do MT Manager pendente (servidor sem TCP) |
| Multiagentes | Não implementado |
| Sincronização | Não implementada |

O estado deste documento deve ser atualizado após cada integração relevante.

## 20 — Licença e distribuição

A estratégia prevista é híbrida:

- Núcleo aberto, conforme licença a definir.
- Componentes e serviços proprietários opcionais.
- Ecossistema de extensões e integrações.

**Licença: ainda não definida.** Até sua publicação, não se deve presumir autorização irrestrita de redistribuição ou uso do código.

## Apoie o projeto

O mauxSI é gratuito e feito à mão. Se ele te ajuda, uma doação mantém o desenvolvimento andando — qualquer valor, em Pix ou cripto. O projeto nasceu do sonho de
 um agente de verdade, que trabalha comigo online e offline, no celular e no PC; cada ajuda, por menor que seja, vira tempo para continuar construindo.

- **Pix (chave aleatória):** `58e9dc02-89cc-41e4-8b84-4078b40f5e7c` — Maurício da Silva (Nubank)

- **BTC:** `1NqMND4t8uzcPBuq3Z6WN9RounKXF6eXpL`

- **BNB (BNB Chain):** `0xa0f1958864d09dd9365f7c642de151b11159d01c`

- **USDT (TRC20 / TRON):** `TDYQVWb4Cs8rVL8LifBXmJRLaEjRqKUxbN`

> Confira a rede antes de enviar: USDT em rede errada se perde. Nunca envie para um endereço de outra moeda.

Mais detalhes em [`docs/DONATE.md`](docs/DONATE.md).
