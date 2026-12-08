# Threat model do mauxSI desktop (P11)

**Data:** 2026-12-07
**Escopo:** app desktop (UI Tauri/WebView), ponte REST local, composition root
Python, workspace, auditoria e histórico local.

## 1. Ativos

| Ativo | Onde | Impacto se comprometido |
|---|---|---|
| Workspace do usuário | diretório dedicado | leitura indevida de arquivos |
| Token da ponte | arquivo em `%LOCALAPPDATA%\mauxSI\runtime` | execução de ferramentas READ |
| Auditoria | `%LOCALAPPDATA%\mauxSI\audit` | perda de rastreabilidade |
| Sessões/histórico | `%LOCALAPPDATA%\mauxSI\sessions` | exposição de conversa |
| Chaves de provedor (futuro) | ainda não existe | custo/abuso de API |
| Integridade do build | `mauxSI.exe` | binário adulterado |

## 2. Fronteiras de confiança

1. **UI/WebView** — conteúdo próprio, mas pode renderizar texto não confiável
   (mensagens, nomes de arquivo, saída de ferramenta).
2. **Ponte HTTP** — qualquer processo local pode tentar conectar; token é a
   autorização.
3. **Núcleo Python** — confiável, mas processa argumentos vindos da UI.
4. **Sistema de arquivos** — hostil por natureza (links, junctions, paths
   ambíguos, TOCTOU).
5. **Modelo/provedor (futuro)** — entrada não confiável e potencial prompt
   injection.

## 3. Ameaças e controles

| # | Ameaça | Controle atual | Residual |
|---|---|---|---|
| T1 | Processo local chama `/run` sem token | token obrigatório, comparação em tempo constante | processo que leia o arquivo do usuário consegue |
| T2 | Site malicioso tenta CORS | allowlist de origem + token | requisições fora do navegador podem omitir `Origin`; token ainda obrigatório |
| T3 | Path traversal / link / junction | `WorkspacePolicy` + validação imediatamente antes do acesso + rejeição de reparse | janela TOCTOU não é atômica no SO |
| T4 | Arquivo enorme/binário na busca | limites de 1 MB, 200 resultados, rejeição de `\x00` | consumo de CPU em árvore grande |
| T5 | Corpo HTTP gigante/lento | 64 KB, timeout de socket, `Connection: close` | múltiplas conexões locais podem ocupar threads |
| T6 | Auditoria adulterada | hash chain + verificação na inicialização | admin local pode reescrever o arquivo |
| T7 | Token em `argv`/logs | token em arquivo, sem log de headers | arquivo no perfil do usuário |
| T8 | Prompt injection (futuro) | política decide ferramentas, não o modelo | modelo pode induzir chamadas permitidas |
| T9 | Histórico com segredo | redaction na auditoria; sessões não redigem conteúdo | usuário pode colar segredo no chat |
| T10 | Binário adulterado | build local; sem assinatura ainda | P13/assinatura pendente |

## 4. Fora de escopo nesta fase

- Sandbox de processo (o Python roda no mesmo usuário).
- Isolamento de rede do modelo/provedor.
- Criptografia do histórico local.
- Assinatura de código e atualização segura.
- Multiusuário na mesma máquina.

## 5. Regras de aceitação de risco

- Nenhuma ferramenta WRITE/EXECUTE sem sandbox, aprovação e checkpoint.
- Nenhum segredo em log, auditoria, `argv`, bundle ou resposta HTTP.
- Token sempre por sessão e sempre descartado ao encerrar.
- Toda nova rota da ponte precisa de token, limite e teste de negação.
- Toda nova ferramenta precisa de manifesto, política e teste de fronteira.

## 6. Próximas revisões

1. Quando existir provedor/modelo: threat model de prompt injection e chaves.
2. Quando existir escrita/execução: sandbox, reversão e parada de emergência.
3. Antes do release: assinatura, atualização e instalação limpa (COM-PC-05/17).
