# ROADMAP DA EQUIPE PC (WINDOWS) — v1.0



**Projeto:** mauxSI-agente  

**Produto da equipe:** mauxSI.exe  

**Plataforma:** Windows  

**Responsabilidade:** aplicativo desktop, interface Chat/Operar e Runtime Windows.



## 0. ORGANIZAÇÃO ENTRE AS EQUIPES



O projeto utiliza um único repositório Git.



### Responsabilidades



- **Equipe PC:** aplicativo Windows, Runtime desktop, automação e integração com recursos do Windows.

- **Equipe Cell:** aplicativo Android e Runtime Android.

- **Coordenação compartilhada:** arquitetura geral, Agent Core, contratos, segurança transversal, protocolos e integração.



### Fronteiras de trabalho



| Equipe | Diretórios prioritários |

|---|---|

| PC | `apps/desktop`, `runtimes/desktop`, `docs/pc`, `tests/pc` |

| Cell | `apps/android`, `runtimes/android`, `docs/cell`, `tests/cell` |

| Compartilhado | `packages/*`, `services/*`, `infrastructure/*` |



Mudanças em componentes compartilhados exigem proposta documentada, revisão e acordo entre as equipes.



A pasta `packages/contracts` é uma fronteira de integração. Nenhuma equipe deve alterar seus contratos unilateralmente.



Branches de trabalho:



- `pc/<missao>` para a equipe PC.

- `cell/<missao>` para a equipe Cell.

- Integrações na `main` por Pull Request, após revisão e testes.



Cada missão termina com relatório verificável. Nenhuma equipe inicia uma missão sem autorização explícita de sua coordenação.



## 1. OBJETIVO DO PRODUTO WINDOWS



Construir o aplicativo desktop **mauxSI.exe**, que permita conversar com o agente e delegar tarefas reais no computador.



O aplicativo terá dois ambientes principais:



### CHAT



- Conversação contextual.

- Histórico e memória.

- Seleção de modelos.

- Arquivos e imagens.

- Voz, quando implementada.

- Pesquisa e planejamento.

- Gerenciamento de agentes e Skills.



### OPERAR — WORKSPACE



Ambiente próprio para execução de tarefas autônomas.



Componentes previstos:



- Painel de tarefas.

- Conversa com o agente executor.

- Explorador de arquivos.

- Terminal.

- Navegador.

- Painel de ferramentas.

- Monitor de atividades.

- Histórico de operações.

- Aprovação e negação de ações.

- Pausa, cancelamento e retomada.

- Relatórios de execução.



### Continuidade Chat / Operar



A continuidade será configurável pelo usuário.



O usuário poderá compartilhar contexto e histórico, manter sessões separadas, importar uma conversa para Operar e devolver relatórios ao Chat.



## 2. DIREÇÃO TÉCNICA DO WINDOWS



A direção arquitetural inicial prevê:



- Interface desktop: Tauri 2 + TypeScript.

- Agent Core: Python.

- Comunicação local: REST e WebSocket.

- Runtime Windows: componente próprio para operações no Windows.

- Banco local: SQLite.

- Modelos locais: GGUF por runtime compatível.

- Integração: MCP Client e Server.



As tecnologias são propostas iniciais e deverão ser validadas antes de serem fixadas.



### Separação obrigatória



A interface não executará comandos arbitrários diretamente.



Fluxo previsto:



```text

INTERFACE mauxSI.exe

&#x20;       |

&#x20;       v

AGENT CORE

&#x20;       |

&#x20;       v

TOOL REGISTRY

&#x20;       |

&#x20;       v

POLICY ENGINE

&#x20;       |

&#x20;       v

WINDOWS RUNTIME

&#x20;       |

&#x20;       v

SISTEMA OPERACIONAL

```



O modelo solicita operações. O Runtime valida os parâmetros, permissões, riscos e políticas antes de executar.



## 3. FASE P0 — PREPARAÇÃO DO AMBIENTE WINDOWS



**Objetivo:** preparar a estação de desenvolvimento e documentar as capacidades reais do ambiente.



### Missões



- P0.1 Registrar versão do Windows, arquitetura, CPU, RAM e armazenamento.

- P0.2 Verificar Python, Git, Node.js, Rust e ferramentas necessárias.

- P0.3 Verificar disponibilidade do ambiente Tauri e WebView2.

- P0.4 Clonar e validar o repositório.

- P0.5 Inspecionar os contratos e a estrutura existente.

- P0.6 Criar `docs/pc/DEVICE\_PROFILE.md`.

- P0.7 Registrar os comandos de build e teste disponíveis.



**Aceitação:**



- Perfil do ambiente preenchido.

- Ferramentas e versões registradas.

- Repositório validado.

- Nenhuma dependência presumida sem verificação.

- Relatório de preparação entregue.



## 4. FASE P1 — AUDITORIA E CONTRATOS DE INTEGRAÇÃO



**Objetivo:** garantir que PC e Cell trabalhem com a mesma base arquitetural.



### Missões



- P1.1 Auditar os contratos v0.1 existentes.

- P1.2 Comparar o estado real do código com o Roadmap Mestre.

- P1.3 Identificar interfaces necessárias ao Windows Runtime.

- P1.4 Propor contratos ausentes em `docs/contract-changes/`.

- P1.5 Definir eventos, resultados, erros e estados de execução.

- P1.6 Definir a interface entre Agent Core e Runtime.



**Aceitação:**



- Relatório de compatibilidade PC/Cell.

- Contratos necessários documentados.

- Alterações compartilhadas aprovadas pelas duas equipes.

- Nenhuma alteração unilateral em `packages/contracts`.



## 5. FASE P2 — WINDOWS RUNTIME: DESCOBERTA DE CAPACIDADES



**Objetivo:** identificar o que o agente pode executar no Windows e quais permissões são necessárias.



### Capacidades a mapear



- Sistema de arquivos.

- Pastas autorizadas.

- Terminal PowerShell.

- CMD.

- Processos.

- Aplicações instaladas.

- Navegadores.

- Captura de tela.

- Mouse e teclado.

- Git e ferramentas de desenvolvimento.

- Informações de hardware.

- Recursos de acessibilidade disponíveis.



### Missões



- P2.1 Criar inventário de capacidades.

- P2.2 Definir estados: disponível, indisponível e requer permissão.

- P2.3 Criar detector de capacidades do Windows.

- P2.4 Registrar requisitos e limitações de cada capacidade.

- P2.5 Definir mensagens claras para recursos indisponíveis.



**Aceitação:**



- Relatório estruturado de capacidades.

- Nenhum recurso é declarado disponível sem verificação.

- Permissões e limitações documentadas.



## 6. FASE P3 — FERRAMENTAS DE ARQUIVOS E TERMINAL



**Objetivo:** permitir que o agente trabalhe com arquivos e comandos dentro de limites autorizados.



### Ferramentas previstas



- `read\_file`

- `write\_file`

- `list\_dir`

- `search\_text`

- `copy`

- `move`

- `make\_dir`

- `delete`

- `run\_powershell`

- `run\_command`



### Requisitos



- Diretórios autorizados.

- Normalização e canonicalização de caminhos.

- Proteção contra traversal e links simbólicos.

- Timeout de comandos.

- Limite de saída.

- Registro de execução.

- Classificação de risco.

- Integração com Policy Engine.



### Checkpoint e reversão



Antes de operações que alterem arquivos:



- Criar checkpoint quando aplicável.

- Registrar o estado anterior.

- Permitir desfazer operações reversíveis.

- Informar quando uma operação não puder ser revertida.



**Aceitação:**



- Testes individuais de cada ferramenta.

- Acesso fora dos diretórios autorizados é negado.

- Operações destrutivas respeitam o nível de autonomia.

- Reversão comprovada em testes.



## 7. FASE P4 — AUTOMAÇÃO DE APLICAÇÕES E INTERFACE



**Objetivo:** permitir interação controlada com aplicações Windows.



### Missões



- P4.1 Mapear alternativas de automação disponíveis.

- P4.2 Implementar descoberta e abertura de aplicações autorizadas.

- P4.3 Avaliar automação de mouse e teclado.

- P4.4 Implementar captura de tela.

- P4.5 Integrar análise visual e OCR, quando aplicável.

- P4.6 Implementar operações de interface com registro de ações.

- P4.7 Definir tratamento de janelas, foco e processos encerrados.



**Aceitação:**



- Abrir uma aplicação autorizada.

- Identificar seu estado.

- Executar uma sequência controlada.

- Registrar as ações realizadas.

- Permitir cancelamento pelo usuário.



## 8. FASE P5 — MODELOS LOCAIS NO WINDOWS



**Objetivo:** permitir inteligência local, sem dependência obrigatória de internet.



### Missões



- P5.1 Avaliar runtimes compatíveis com GGUF.

- P5.2 Importar modelos e ler seus metadados.

- P5.3 Detectar RAM, CPU e GPU disponíveis.

- P5.4 Estimar compatibilidade do modelo com o hardware.

- P5.5 Carregar e descarregar modelos.

- P5.6 Implementar geração com streaming.

- P5.7 Registrar desempenho e consumo de recursos.

- P5.8 Testar funcionamento offline.



**Aceitação:**



- Modelo local responde sem internet.

- Métricas de desempenho registradas.

- Falta de recursos gera aviso claro.

- Descarregamento libera os recursos utilizados.



## 9. FASE P6 — PROVEDORES EXTERNOS E MODEL ROUTER



**Objetivo:** integrar APIs e permitir seleção inteligente de modelos.



### Missões



- P6.1 Integrar adaptadores de provedores externos.

- P6.2 Reutilizar os contratos compartilhados.

- P6.3 Armazenar credenciais de forma segura.

- P6.4 Implementar seleção local versus nuvem.

- P6.5 Definir critérios de privacidade, custo, velocidade e recursos.

- P6.6 Implementar fallback quando um provedor estiver indisponível.

- P6.7 Registrar consumo e limites por sessão.



**Aceitação:**



- Uma tarefa pode ser executada com modelo local e externo.

- Falha de rede é tratada corretamente.

- Fallback ocorre apenas quando existe alternativa compatível.

- Credenciais não aparecem em logs ou no Git.



## 10. FASE P7 — AGENT CORE E EXECUÇÃO DE TAREFAS



**Objetivo:** consolidar o ciclo de execução do agente no ambiente Windows.



### Missões



- P7.1 Validar integração entre Agent Core e Windows Runtime.

- P7.2 Integrar Tool Registry e Policy Engine.

- P7.3 Implementar ciclo planejar → solicitar → validar → executar → observar.

- P7.4 Implementar limites de passos e tentativas.

- P7.5 Tratar erros e resultados parciais.

- P7.6 Implementar pausa, cancelamento e retomada.

- P7.7 Registrar eventos e histórico de execução.

- P7.8 Implementar modo plano antes de agir para tarefas longas.



**Aceitação:**



- O agente executa tarefas com múltiplas etapas.

- Toda ferramenta passa pelas políticas.

- Erros são apresentados com clareza.

- Cancelamento interrompe o fluxo.

- Relatório de execução contém evidências.



## 11. FASE P8 — MCP E SISTEMA DE SKILLS



**Objetivo:** conectar ferramentas externas e capacidades extensíveis.



### MCP



- P8.1 Implementar MCP Client.

- P8.2 Descobrir ferramentas, recursos e prompts.

- P8.3 Implementar chamadas autorizadas.

- P8.4 Implementar MCP Server.

- P8.5 Expor ferramentas do Windows com autenticação e auditoria.



### Skills



- P8.6 Criar carregador e registro de Skills.

- P8.7 Validar metadados e compatibilidade.

- P8.8 Inspecionar permissões e dependências.

- P8.9 Implementar ativação e desativação.

- P8.10 Implementar atualização e reversão de versões.



**Aceitação:**



- Cliente MCP descobre e chama uma ferramenta autorizada.

- Chamadas negadas ficam registradas.

- Skills não são executadas sem validação.

- Desativar uma Skill não apaga seus arquivos.



## 12. FASE P9 — APLICATIVO DESKTOP mauxSI.exe



**Objetivo:** construir o aplicativo Windows com identidade visual e navegação próprias.



### Missões



- P9.1 Criar estrutura do aplicativo desktop.

- P9.2 Implementar inicialização e encerramento controlados.

- P9.3 Criar interface principal.

- P9.4 Implementar ambiente Chat.

- P9.5 Implementar histórico e gerenciamento de sessões.

- P9.6 Implementar configurações de modelos e provedores.

- P9.7 Implementar gerenciamento de agentes e Skills.

- P9.8 Integrar interface ao Agent Core.



**Aceitação:**



- Aplicativo inicia e encerra corretamente.

- Chat conversa com o núcleo.

- Histórico e configurações funcionam.

- Erros de inicialização são apresentados claramente.



## 13. FASE P10 — OPERAR: WORKSPACE AUTÔNOMO



**Objetivo:** entregar o ambiente de trabalho autônomo do mauxSI.exe.



### Missões



- P10.1 Criar Workspace separado do Chat.

- P10.2 Implementar painel de tarefas.

- P10.3 Implementar conversa com agente executor.

- P10.4 Implementar explorador de arquivos.

- P10.5 Integrar terminal.

- P10.6 Integrar navegador.

- P10.7 Implementar monitor de atividades.

- P10.8 Implementar histórico de operações.

- P10.9 Implementar aprovação e negação de ações.

- P10.10 Implementar pausa, cancelamento e retomada.

- P10.11 Implementar relatórios de execução.

- P10.12 Implementar continuidade configurável entre Chat e Operar.



**Aceitação:**



- Usuário cria uma tarefa no Workspace.

- Agente apresenta plano e solicita autorizações necessárias.

- Execução é acompanhada em tempo real.

- Usuário consegue cancelar.

- Resultado e relatório ficam disponíveis.

- Continuidade compartilhada e separada funciona conforme configuração.



## 14. FASE P11 — SEGURANÇA, AUTONOMIA E QUALIDADE



**Objetivo:** validar a operação segura e confiável do agente.



### Missões



- P11.1 Auditar Policy Engine.

- P11.2 Testar normalização de caminhos e limites de diretório.

- P11.3 Testar proteção contra prompt injection.

- P11.4 Validar níveis de autonomia.

- P11.5 Validar confirmações para operações críticas.

- P11.6 Implementar auditoria e exportação de logs.

- P11.7 Criar conjunto de avaliações (evals).

- P11.8 Testar recuperação após falhas.

- P11.9 Validar consumo de memória e recursos.

- P11.10 Testar botão de parada de emergência.



**Aceitação:**



- Testes de segurança documentados.

- Operações proibidas são bloqueadas.

- Logs permitem reconstruir ações.

- O botão de emergência interrompe as tarefas.

- Resultados de evals são registrados e comparáveis.



## 15. FASE P12 — SINCRONIZAÇÃO COM ANDROID



**Objetivo:** permitir colaboração entre o PC e o celular.



### Missões



- P12.1 Definir identidade e pareamento de dispositivos.

- P12.2 Implementar comunicação segura na rede local.

- P12.3 Avaliar conexão remota pela internet.

- P12.4 Sincronizar dados autorizados.

- P12.5 Implementar sincronização incremental.

- P12.6 Tratar conflitos e versionamento.

- P12.7 Implementar revogação de dispositivos.

- P12.8 Permitir usar o PC como hospedeiro de modelos para o celular.



**Aceitação:**



- Dispositivos pareiam com autorização.

- Dados trafegam criptografados.

- Tarefas e contextos autorizados podem ser transferidos.

- Conflitos são tratados sem perda silenciosa.

- Credenciais não são expostas.



## 16. FASE P13 — EMPACOTAMENTO E DISTRIBUIÇÃO



**Objetivo:** preparar o mauxSI.exe para instalação e uso.



### Missões



- P13.1 Definir processo de build reproduzível.

- P13.2 Gerar pacote instalável.

- P13.3 Definir atualização e migração de dados.

- P13.4 Criar logs de diagnóstico.

- P13.5 Criar documentação de instalação.

- P13.6 Testar instalação limpa e atualização.

- P13.7 Validar desinstalação e preservação de dados conforme escolha do usuário.

- P13.8 Preparar versão de testes e relatório final.



**Aceitação:**



- Build reproduzível.

- Instalador testado.

- Atualização e recuperação documentadas.

- Aplicativo funciona em ambiente limpo compatível.

- Nenhuma funcionalidade é declarada concluída sem evidência.



## 17. TESTES ESSENCIAIS NO WINDOWS



- Inicialização e encerramento.

- Chat e histórico.

- Modelo local offline.

- Provedor externo.

- Fallback.

- Leitura e escrita de arquivos.

- Proteção de diretórios.

- Execução de comandos com timeout.

- Checkpoint e desfazer.

- Policy Engine por nível.

- Prompt injection.

- Automação de aplicações.

- Captura de tela.

- MCP Client e Server.

- Ativação e desativação de Skills.

- Workspace Operar.

- Aprovação, cancelamento e retomada.

- Sincronização com Android.

- Instalação e atualização.



## 18. MODELO DE MISSÃO



```text

MISSAO: <codigo e nome>

OBJETIVO: <resultado esperado>

ESCOPO: <responsabilidade da missao>

ARQUIVOS PERMITIDOS: <lista>

CONTRATOS: <interfaces utilizadas>

PASSOS: <etapas numeradas>

NAO FAZER: <restricoes>

TESTES: <comandos exatos>

ACEITACAO: <criterios verificaveis>

RELATORIO: <evidencias, arquivos e resultados>

```



## 19. MODELO DE RELATÓRIO



```text

MISSAO:

BRANCH:

COMMIT:

ARQUIVOS CRIADOS:

ARQUIVOS ALTERADOS:

COMANDOS EXECUTADOS:

TESTES EXECUTADOS:

RESULTADOS:

EVIDENCIAS:

PROBLEMAS:

DECISOES:

PENDENCIAS:

CONTRATOS AFETADOS:

STATUS FINAL:

```



## 20. ORDEM RECOMENDADA



P0 → P1 → P2 → P3 → P4 → P5 → P6 → P7 → P8 → P9 → P10 → P11 → P12 → P13.



As fases poderão ter atividades paralelas quando suas dependências e contratos estiverem definidos.



**Regra final:** a equipe PC não deve implementar funcionalidades Android. A equipe Cell não deve implementar funcionalidades específicas do Windows. Mudanças compartilhadas precisam de coordenação e aprovação.



O objetivo final da equipe PC é entregar o **mauxSI.exe**, com Chat, Operar em Workspace, inteligência híbrida e Runtime Windows, integrado ao ecossistema mauxSI-agente.

## 21. EXECUÇÃO E STATUS (VIVO)

O roadmap define as fases e critérios. O acompanhamento do que foi realmente
feito — arquivos, comandos, ferramentas, testes e limitações — fica em
[`docs/pc/EXECUCAO_PC.md`](pc/EXECUCAO_PC.md).

Documentos de apoio:

- [`docs/pc/PLANO_P0_P13.md`](pc/PLANO_P0_P13.md) — auditoria do estado real por
  fase e ordem recomendada das próximas missões.
- [`docs/pc/DEVICE_PROFILE.md`](pc/DEVICE_PROFILE.md) — perfil medido do
  ambiente Windows (P0.6).
- [`docs/pc/TESTE_NO_PC.md`](pc/TESTE_NO_PC.md) — roteiro de teste no PC
  (self-test, UI, logs e bloqueios).
- [`docs/pc/MISSOES_COM_PC.md`](pc/MISSOES_COM_PC.md) — missões que dependem de
  você no PC (admin, decisões, validação visual).
- [`docs/pc/MISSOES_SEM_PC.md`](pc/MISSOES_SEM_PC.md) — missões que eu adianto
  sozinho com o PC ligado e sem você.
- [`docs/pc/EXECUCAO_SEM_PC.md`](pc/EXECUCAO_SEM_PC.md) — log da execução
  autônoma das missões SEM-PC.
- [`docs/pc/ADR_P9.md`](pc/ADR_P9.md) — decisões de arquitetura do desktop.
- [`docs/pc/THREAT_MODEL.md`](pc/THREAT_MODEL.md) — ativos, ameaças e riscos
  residuais.
- [`docs/pc/RELATORIO_P1.md`](pc/RELATORIO_P1.md) — contratos usados e propostas
  PC/Cell.
- [`docs/pc/RELEASE_CHECKLIST.md`](pc/RELEASE_CHECKLIST.md) — checklist de
  build/instalação/atualização/desinstalação.
- [`docs/pc/MODELO_LOCAL_FEASIBILITY.md`](pc/MODELO_LOCAL_FEASIBILITY.md) —
  viabilidade de modelo local no hardware real.
- [`docs/pc/WINDOWS_RUNTIME_SECURITY_REVIEW.md`](pc/WINDOWS_RUNTIME_SECURITY_REVIEW.md)
  — hardening, achados e limitações do runtime.
- [`docs/pc/WINDOWS_RUNTIME_DISCOVERY.md`](pc/WINDOWS_RUNTIME_DISCOVERY.md) e
  [`docs/pc/WINDOWS_RUNTIME_INTEGRATION.md`](pc/WINDOWS_RUNTIME_INTEGRATION.md)
  — descoberta, integração e CLI passiva.

Status resumido em **2026-12-09** (branch `pc/app-desktop-composition`, base
`36e1496`):

| Fase | Status |
|---|---|
| P0 — ambiente | parcial: perfil feito; **Rust 1.100.1 + MSVC 14.44 + SDK 10.0.26100 instalados**; CI Windows preparado |
| P1 — contratos | parcial: contratos v0.1 + relatório PC/Cell; propostas sem aprovação |
| P2 — descoberta | parcial: runtime passivo e 13 capacidades; faltam processos/apps/hardware/tela |
| P3 — arquivos/terminal | parcial: `read_file`, `list_dir`, `search_text` (READ); escrita/execução e checkpoint ausentes |
| P4–P6 | não iniciadas (P5 com estudo de viabilidade) |
| P7 — Agent Core | parcial: `AgentCore` + composition root; falta planejador/pausa/cancelamento |
| P8 — MCP/Skills | não iniciada |
| P9 — app desktop | parcial: **P9.1** (Tauri), **P9.5 parcial** (sessões/histórico), **P9.8a** (ponte) e **P9.8b completo** (sidecar Rust + Python embutido + build); Chat com modelo, P9.2–P9.4/P9.6–P9.7 pendentes |
| P10 — Operar | parcial: explorador READ (`list_dir`/`read_file`); terminal/tarefas/aprovações pendentes |
| P11 — segurança/qualidade | parcial: hardening + matriz de segurança + evals/auditoria exportável; faltam emergência/recuperação/prompt injection |
| P12 — Android | não iniciada |
| P13 — empacotamento | parcial: **`mauxSI.exe` + instalador NSIS gerados e ciclo instalar/desinstalar/reinstalar validado**; faltam atualização, assinatura, máquina limpa e UAT |

Entregas recentes:

- **A-02:** composition root em `apps/desktop/composition.py`, com
  `require_audit=True`, workspace dedicado, auditoria fora do workspace e apenas
  ferramentas READ (`describe_capabilities`, `read_file`).
- **P9.1:** esqueleto Tauri 2 + TypeScript em `apps/desktop/ui`, com Chat/Operar
  estáticos.
- **P9.8a:** ponte REST local (`apps/desktop/bridge.py`) em `127.0.0.1`, com token
  obrigatório, CORS allowlist, corpo limitado e execução sempre via
  `DesktopApplication.run_tool`; UI ligada e validada no navegador real
  (health, ferramentas READ e `describe_capabilities`).
- **P9.8a.1:** `apps/desktop/dev.ps1`/`dev.cmd` sobem ponte + UI com um comando,
  com token em arquivo, `-SelfTest` de ponta a ponta e logs em
  `%LOCALAPPDATA%\mauxSI\dev`.
- **P9.8a.3:** aba **Operar** executa `read_file` real (permitido dentro do
  workspace, negado fora), com auditoria; validada no navegador.
- **SEM-PC-01..12:** sidecar/handshake, sessões JSONL, rotas `/sessions`/`/info`,
  `list_dir`/`search_text` READ, UI de sessões/explorador, auditoria
  exportável, evals, matriz de segurança, ADRs/threat model, preparação do P13,
  CI Windows e estudo de modelo local. Detalhes em
  [`EXECUCAO_SEM_PC.md`](pc/EXECUCAO_SEM_PC.md).
- **P0.6:** perfil do dispositivo e comandos de build/teste registrados.
- **COM-PC-01/02 + P13 parcial (2026-12-09):** toolchain instalada, Python
  embeddable empacotado, shell Tauri inicia/encerra o sidecar, `mauxSI.exe` e
  instalador NSIS gerados e validados (`validate-app.ps1`), com ciclo
  instalar/desinstalar/reinstalar. Detalhes em
  [`EXECUCAO_PC.md`](pc/EXECUCAO_PC.md).

O `mauxSI.exe` **não** é considerado pronto para entrega final. O binário e o
instalador existem e passaram na validação automatizada, mas faltam: Chat com
modelo (P9.2–P9.4/P9.6–P9.7), validação visual/acessibilidade, atualização por
cima, assinatura de código, instalação em máquina limpa, UAT e relatório final
(P13.8).

