# Modelos e ferramentas adotados (MT Manager, Termux, LLM Hub) — 10/12/2026

Referência: três apps que o usuário usa no aparelho — MT Manager,
Termux e LLM Hub. Este documento registra o que o mauxSI adota deles,
o que adia e o que não adota — sempre com o nosso código e a nossa cara.

Regra respeitada: nenhum código copiado. MT Manager e LLM Hub são
proprietários; aqui só registramos comportamento e desenho (o que o app
faz, com que custo), não implementação.

## O que ficou pendente

- O MCP do MT Manager em `http://192.168.1.228:8287/mcp` não respondeu
  (o host responde ao ping, mas nem 8287, nem 8787, nem 8765 aceitaram
  TCP). Sem o servidor ligado no aparelho, a conferência das ferramentas
  ficou pelos registros deste documento. Quando o MT estiver com
  "Servidor MCP" ativo, refazer a conferência por `tools/list` e
  comparar com a seção 2.

## 1. Os três apps

| | MT Manager | Termux | LLM Hub |
| --- | --- | --- | --- |
| Pacote | `bin.mt.plus` | `com.termux` | `com.llmhub.llmhub` |
| Versão | 2.26.12 (26120347) | 0.119.0-beta.3 (1022) | 4.8.1 (198) |

O LLM Hub não instala no AVD `x86_64` (só tem build para `arm64-v8a`) —
a comparação de desempenho com ele fica para aparelho físico.

## 2. MT Manager

O que o app oferece:

- **Explorador de duas colunas** com acesso amplo (`MANAGE_EXTERNAL_STORAGE`,
  `QUERY_ALL_PACKAGES`, `SYSTEM_ALERT_WINDOW`) e três caminhos de
  privilégio: **root** (`ACCESS_SUPERUSER`), **Shizuku** e **Dhizuku**.
- **Inspetor de pacotes** e **MCP próprio**: caminho `/mcp`, loja de
  credenciais própria, política de acesso a arquivos, sessões de edição
  com `publish`, assinatura com chave configurada (`apk_sign`,
  `auto_signature_key`, `crypto_sign`), instalação por
  Shizuku/Dhizuku/root.
- Arquivos compactados: **7z** e **zstd**, gif, terminal.
- `targetSdk 30`: app antigo de alvo, o que explica o acesso largo sem as
  restrições novas do Android.

O que interessa ao mauxSI: o **inspetor de pacotes** e o **MCP próprio**,
que é exatamente o caminho que já seguimos (ferramentas desligáveis,
política de raiz, token).

## 3. Termux

- O Termux traz um ambiente de terminal completo, com bootstrap estático
  de dezenas de MB por arquitetura — é o motivo do app ser tão grande.
- Serviço de automação por comando (`RunCommandService` + permissão
  `RUN_COMMAND`): a API que o mauxSI já usa como **fallback opcional**
  (`TermuxBridge`).
- Provedor de documentos (SAF) e plugin de terminal.

Conclusão: Termux continua sendo **ferramenta externa opcional**, nunca
dependência. O nosso diferencial é justamente não precisar dele.

## 4. LLM Hub

- **Vários motores**: llama.cpp, multimodal, **variantes de CPU por ISA**,
  **Vulkan**, OpenCL, **Hexagon** (NPU Qualcomm), **LiteRT** (com plugins
  para Google Tensor/MediaTek/Qualcomm), **ONNX Runtime**, Stable
  Diffusion, Whisper, MediaPipe, TTS.
- Serviços de download e execução de modelos, e o "agente" dele
  **depende do Termux** para rodar comandos.
- Modo online com cobrança e Gemini Nano.

O que interessa: o **pacote de kernels por ISA** é a evolução natural do
nosso motor quando houver espaço; hoje uma biblioteca genérica de 7 MB
por arquitetura resolve. Vulkan/NPU ficam para quando houver medição em
aparelho real.

## 5. Comparação com o mauxSI 1.12

| Capacidade | MT | Termux | LLM Hub | mauxSI 1.12 |
| --- | --- | --- | --- | --- |
| Núcleo no próprio app | sim | não | parcial | **sim (Kotlin)** |
| Motor GGUF local | não | não | sim (vários) | **sim (llama.cpp, CPU)** |
| Chat offline | não | não | sim | **sim** |
| MCP próprio | sim | não | não | **sim (14 + 3 no Python)** |
| Inspeção de pacotes | sim | não | não | só no Python (`apk_info`) |
| Root/Shizuku | sim | não | não | **não (de propósito)** |
| Depende de Termux | não | é o Termux | **sim** | **não** |

## 6. Decisões (aderir / adiar / não aderir)

Status (1.13): os itens 1 e 2 foram implementados no núcleo nativo
(`NativeApkTools`), o 3 foi corrigido e o item novo do Hugging Face entrou
no catálogo. O resto continua como decisão, não como código.

Nada entra em código sem fase no roadmap e aprovação do usuário.

### Aderir

1. **`apk_info` no núcleo nativo (READ).** **Feito em 1.13**
   (`NativeApkTools.info`): entradas, tamanhos, SHA-256, manifesto e
   assinatura v1/v2/v3; package/versão nulos com o motivo registrado.
2. **`apk_search` (READ).** **Feito em 1.13** (`NativeApkTools.search` e
   `mcp_tools.apk_search` no Python): busca dentro do pacote (manifesto,
   `.xml`/`.json`/`.txt`), com teto de 8 MB por entrada e de
   resultados (40).
3. **Alinhar a lista de ferramentas.** **Feito em 1.13:** o núcleo nativo
   agora tem 16 ferramentas e `McpServer.TOOL_NAMES` lista as 18 do
   Python (as duas extras são `apk_sign` e `project_create`).
4. **Sessão de escrita com desfazer em lote.** O `write_file` já guarda
   cópia e o `delete` já vai para a lixeira; a ideia de "sessão" do MT serve
   para agrupar várias escritas num único desfazer. Fase própria, sem
   pressa.
5. **Mensagens de erro do Hugging Face no download** (401 token inválido,
   403 modelo restrito, resposta inesperada + link de tokens), como o LLM Hub
   faz. Entra no próximo ajuste da tela Modelos — é texto e tratamento de
   erro, não motor.

### Adiar

6. **`apk_sign` no aparelho.** Assinar exige gerar/guardar chave e
   implementar o esquema de assinatura v2/v3 do Android em Kotlin (não há
   ferramenta de assinatura no celular). O Python já cobre isso quando roda
   no PC. Só volta quando houver uma fase de "assinar e instalar" no
   roadmap.
7. **Leitura/edição do manifesto binário e dos recursos compilados.**
   O parser do manifesto é viável; o de recursos é grande; risco de gerar
   pacote corrompido.
8. **Servidor FTP local.** Útil para passar arquivos sem cabo, mas é
   superfície de rede nova; se entrar, entra só em `127.0.0.1` e como
   ferramenta desligável (fase C7).
9. **Kernels por ISA (armv8.2/8.6/9.x) e Vulkan/NPU.** Ganho real de
   velocidade, custo de dezenas de MB; depende de medir no aparelho físico.
   Caminho: pacote opcional ("plugin de desempenho"), não dentro do app
   base.
10. **7z/zstd.** Exigiria bibliotecas novas; ZIP resolve o que o núcleo faz.
11. **Descompilador de código.** É um produto inteiro; fora do escopo do
    agente.

### Não aderir

12. **Root/Shizuku/Dhizuku para instalar ou ler arquivos.** Contraria a
    regra do projeto. Instalação continua por Intent + `ApkProvider`, com
    MT Manager como atalho opcional do usuário.
13. **Telemetria de terceiros.**
14. **Bootstrap de dezenas de MB por arquitetura** (Termux). O núcleo é
    Kotlin + uma biblioteca nativa de 7 MB por arquitetura.
15. **Motores que não são GGUF** (ONNX, LiteRT, Stable Diffusion, Whisper,
    MediaPipe, TTS). Escopo do mauxSI é um agente com modelo GGUF; cada
    motor desses é um projeto.

## 7. O que isso muda no app

`apk_info` + `apk_search` são Kotlin puro (`java.util.zip` + `MessageDigest`):
nenhuma biblioteca nova, nenhuma permissão nova, poucos KB de código. As duas
entradas de catálogo são só dados. O app 1.13 continua perto dos 6,4 MB da
1.12 — o motor nativo segue sendo o que ocupa espaço.

## 8. O que veio dos outros apps

### MT Manager

- Os arquivos internos do MT são cifrados e só o próprio app abre.
  Nada foi copiado.
- O MT **compila Java no próprio aparelho**. É o mesmo terreno do
  CodeAssist; um compilador embutido é projeto inteiro, fica fora do
  escopo do agente.
- A **chave de teste pública do AOSP** que o MT usa para assinar no
  aparelho serve para teste local, mas hoje o Android 11+ recusa instalar
  pacote só com assinatura v1 (o nosso `targetSdk` é 36), então sem
  implementar v2 não ajuda. Continua adiado.
- Binários que matam processo com root — não aderir.
- O "transferir para o PC" do MT é um appzinho à parte; a ideia é boa,
  mas servidor de rede no celular contraria a regra de só `127.0.0.1`.

### Termux

O terminal do Termux é um **emulador VT de verdade**, com barra de teclas
(Esc/Ctrl/setas) e várias sessões com abas.

O nosso Terminal é um **executor de comando** com timeout e pasta restrita,
não um PTY. Teclas extras e abas de sessão só fazem sentido junto com um
PTY — adiar os dois juntos, não só a interface.

### LLM Hub

- Catálogo com centenas de modelos, com tamanhos de 1,0 a 4,5 GB.
- Tratamento honesto de token do Hugging Face: mensagens próprias para
  **401** (token inválido/revogado), **403** (modelo com acesso restrito) e
  resposta inesperada, com link para `huggingface.co/settings/tokens`. O
  nosso download não tem esse cuidado — vale copiar o **comportamento**.
- **Aderido:** duas entradas novas no `ModelCatalog`, com tamanho real:
  `LiquidAI/LFM2.5-1.2B-Instruct-GGUF` Q4_K_M (730.895.168 bytes, ~1,5 GB
  de RAM) e `LiquidAI/LFM2.5-2.6B-GGUF` Q4_K_M (1.674.454.848 bytes, 3 GB
  de RAM). São oficiais da Liquid, cabem em celular de 3-4 GB e ficam ao
  lado do Llama 3.2 1B/Qwen 2.5 1.5B.

## 9. Como conferir quando o MCP do MT estiver no ar

```powershell
# 1) no aparelho: MT Manager > menu > Servidor MCP > iniciar (anote a porta)
# 2) no PC:
curl -s --noproxy '*' http://192.168.1.228:8287/mcp `
  -H "Content-Type: application/json" `
  -H "Accept: application/json, text/event-stream" `
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"mauxsi","version":"1.12"}}}'
```

Se responder, listar `tools/list` e comparar com as ferramentas do nosso
MCP; divergência vira correção aqui, não código novo sem aprovação.
