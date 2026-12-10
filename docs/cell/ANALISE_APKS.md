# Análise dos 3 APKs (MT Manager, Termux, LLM Hub) — 10/12/2026

Missão: analisar os três APKs que o usuário separou em
`C:\Users\Xavier\Desktop\engereversa` e decidir, item por item, o que o
mauxSI deve **aderir**, **adiar** ou **não aderir**.

Regra respeitada: nenhum código copiado. MT Manager e LLM Hub são
proprietários; a análise é de **comportamento e desenho** (o que o app faz,
com que custo), não de implementação.

## Como foi feito (e o que ficou pendente)

- `aapt2 dump badging` e `xmltree` (pacote, versão, SDK, permissões,
  componentes, ABIs).
- Leitura do ZIP: entradas, tamanho por ABI, bibliotecas nativas, `.dex`.
- Varredura de strings dos `.dex` (nomes de ferramentas, caminhos, mensagens).
- **Pendente:** o MCP do MT Manager em `http://192.168.1.228:8287/mcp` não
  respondeu (o host responde ao ping, mas nem 8287, nem 8787, nem 8765
  aceitaram TCP). Sem o servidor ligado no aparelho, a análise foi feita
  pelos artefatos. Quando o MT estiver com "Servidor MCP" ativo, refazer a
  conferência das ferramentas por `tools/list` e comparar com a seção 2.

## 1. Os três APKs, em números

| | MT Manager | Termux | LLM Hub |
| --- | --- | --- | --- |
| Pacote | `bin.mt.plus` | `com.termux` | `com.llmhub.llmhub` |
| Versão | 2.26.12 (26120347) | 0.119.0-beta.3 (1022) | 4.8.1 (198) |
| APK | 37,9 MB | 109,6 MB | 61,3 MB + split 82,4 MB |
| `targetSdk` | 30 | 28 | 37 |
| `.dex` | 4 arquivos, 38,1 MB | 2, 3,1 MB | 2, 14,0 MB |
| ABIs | arm64, armv7, x86, x86_64 | arm64, armv7, x86, x86_64 | só arm64 (split) |
| Nativos | 10 `.so` × 4 ABIs | 3 `.so` × 4 ABIs | 52 `.so`, 220 MB descomprimidos |

O LLM Hub não instala no AVD `x86_64` (o split só tem `arm64-v8a`) — a
comparação de desempenho com ele fica para aparelho físico.

## 2. MT Manager

Desenho observado:

- **Explorador de duas colunas** com acesso amplo (`MANAGE_EXTERNAL_STORAGE`,
  `QUERY_ALL_PACKAGES`, `SYSTEM_ALERT_WINDOW`) e três caminhos de
  privilégio: **root** (`ACCESS_SUPERUSER`), **Shizuku**
  (`moe.shizuku.manager.permission.API_V23`) e **Dhizuku**
  (`com.rosan.dhizuku.permission.API`, provider declarado no manifesto).
- **Inspetor de APK**: 96 ocorrências de "MCP" nas strings, caminho `/mcp`,
  loja de credenciais própria, raízes de acesso a arquivo
  ("Read access is denied by the MCP file policy"), sessões de edição com
  `publish`, cache de smali/dex, assinatura com chave configurada
  (`apk_sign`, `auto_signature_key`, `crypto_sign`), instalação por
  Shizuku/Dhizuku/root.
- Ferramentas de análise embutidas nas strings: `dex_search_regex`,
  `dex_search_hex`, `dex_xref`, `dex_read_pseudocode`, `dex_class_smali`,
  `axml_search_*`, `arsc_search_*`, `apk_optimize1/2`.
- Arquivos compactados: **7z** (162 ocorrências) e **zstd**
  (`libzstd-jni`), gif, terminal (`libterm.so`).
- Proteção: `libmtprotect.so` (3,1 MB no arm64) e nomes de classe
  ofuscados (`l.᩸᩷ۢ`), além de `libumeng-spy.so` (telemetria da Umeng).
- `targetSdk 30`: app antigo de alvo, o que explica o acesso largo sem as
  restrições novas do Android.

O que interessa ao mauxSI: o **inspetor de APK** e o **MCP próprio**, que é
exatamente o caminho que já seguimos (ferramentas desligáveis, política de
raiz, token).

## 3. Termux

- Bootstrap **estático dentro do APK**: `libtermux-bootstrap.so` com 25,3 a
  28,1 MB **por ABI** — é o motivo do APK de 109,6 MB.
- `com.termux.app.TermuxService` + `RunCommandService` + permissão
  `com.termux.permission.RUN_COMMAND`: a API de automação que o mauxSI já
  usa como **fallback opcional** (`TermuxBridge`).
- `TermuxDocumentsProvider` (SAF) e `liblocal-socket.so` para o plugin de
  terminal.
- `targetSdk 28`, `READ_LOGS`, `DUMP`, `WRITE_SECURE_SETTINGS`: poderes que
  não queremos repetir.

Conclusão: Termux continua sendo **ferramenta externa opcional**, nunca
dependência. O nosso diferencial é justamente não precisar dele.

## 4. LLM Hub

- Base + split por ABI/densidade (o formato certo para app grande).
- **Vários motores**: llama.cpp (`libllama.so` 4,41 MB + `libllama-common`
  4,45 MB), `mtmd` (multimodal), **8 variantes de `ggml-cpu` por ISA**
  (armv8.0/8.2/8.6/9.0/9.2, ~0,85 MB cada), **Vulkan** (20,0 MB),
  OpenCL/CLBlast, **Hexagon** (NPU Qualcomm), Snapdragon, **LiteRT**
  (5,7 MB + plugins Google Tensor/MediaTek/Qualcomm), **ONNX Runtime**
  (34,6 MB), Stable Diffusion (11,1 MB), Whisper, MediaPipe, TTS.
- Serviços: `ModelDownloadService`, `SDBackendService`, `MagentaLiveService`,
  e **`TermuxResultService`** com a permissão `RUN_COMMAND` — ou seja, o
  "agente" dele **depende do Termux**.
- `BILLING` e `AICore` (Gemini Nano) para o modo online.

O que interessa: o **pacote de kernels por ISA** é a evolução natural do
nosso motor quando houver espaço; hoje um `.so` genérico de 7 MB por ABI
resolve. Vulkan/NPU ficam para quando houver medição em aparelho real.

## 5. Comparação com o mauxSI 1.12

| Capacidade | MT | Termux | LLM Hub | mauxSI 1.12 |
| --- | --- | --- | --- | --- |
| Núcleo no próprio app | sim | não | parcial | **sim (Kotlin)** |
| Motor GGUF local | não | não | sim (vários) | **sim (llama.cpp, CPU)** |
| Chat offline | não | não | sim | **sim** |
| MCP próprio | sim | não | não | **sim (14 + 3 no Python)** |
| Inspeção de APK | sim | não | não | só no Python (`apk_info`) |
| Dex/smali/xref | sim | não | não | não |
| Root/Shizuku | sim | não | não | **não (de propósito)** |
| Depende de Termux | não | é o Termux | **sim** | **não** |
| APK/instalação | 37,9 MB | 109,6 MB | 143,7 MB | **6,4 MB** |

## 6. Decisões (aderir / adiar / não aderir)

Status (1.13): os itens 1 e 2 foram implementados no núcleo nativo
(`NativeApkTools`), o 3 foi corrigido e o item novo do Hugging Face entrou
no catálogo. O resto continua como decisão, não como código.

Nada entra em código sem fase no roadmap e aprovação do usuário.

### Aderir

1. **`apk_info` no núcleo nativo (READ).** **Feito em 1.13**
   (`NativeApkTools.info`): entradas, tamanhos, SHA-256, dex, `AndroidManifest`,
   assinatura v1 pelos arquivos `META-INF` e v2/v3 pelo bloco
   `APK Sig Block 42`; package/versão nulos com o motivo (sem `aapt2`).
2. **`apk_search` (READ).** **Feito em 1.13** (`NativeApkTools.search` e
   `mcp_tools.apk_search` no Python): busca em `.dex`/`AndroidManifest.xml`/
   `.xml`/`.json`/`.txt`, com teto de 8 MB por entrada e de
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
   implementar APK Signature Scheme v2/v3 em Kotlin (não há `apksigner` no
   celular). O Python já cobre isso quando roda no PC. Só volta quando
   houver uma fase de "assinar e instalar" no roadmap.
7. **Leitura/edição de `AndroidManifest.xml` binário (AXML) e `resources.arsc`.**
   Parser AXML é viável, ARSC é grande; risco de gerar APK corrompido.
8. **Servidor FTP local.** Útil para passar arquivos sem cabo, mas é
   superfície de rede nova; se entrar, entra só em `127.0.0.1` e como
   ferramenta desligável (fase C7).
9. **Kernels por ISA (armv8.2/8.6/9.x) e Vulkan/NPU.** Ganho real de
   velocidade, custo de dezenas de MB; depende de medir no aparelho físico.
   Caminho: pacote opcional ("plugin de desempenho"), não dentro do APK base.
10. **7z/zstd.** Exigiria bibliotecas novas; ZIP resolve o que o núcleo faz.
11. **Descompilador smali/pseudocódigo.** É um produto inteiro (o MT tem
    engenharia dedicada e código protegido); fora do escopo do agente.

### Não aderir

12. **Root/Shizuku/Dhizuku para instalar ou ler arquivos.** Contraria a
    regra do projeto. Instalação continua por Intent + `ApkProvider`, com
    MT Manager como atalho opcional do usuário.
13. **Telemetria de terceiros** (`libumeng-spy`).
14. **Bootstrap de 25–28 MB por ABI** (Termux). O núcleo é Kotlin + um `.so`
    de 7 MB por ABI.
15. **Motores que não são GGUF** (ONNX, LiteRT, Stable Diffusion, Whisper,
    MediaPipe, TTS). Escopo do mauxSI é um agente com modelo GGUF; cada
    motor desses é um projeto.

## 7. O que isso muda no APK

`apk_info` + `apk_search` são Kotlin puro (`java.util.zip` + `MessageDigest`):
nenhuma biblioteca nova, nenhuma permissão nova, poucos KB de código. As duas
entradas de catálogo são só dados. O APK 1.13 continua perto dos 6,4 MB da
1.12 — o motor nativo segue sendo o que ocupa espaço.

## 8. O que saiu das extrações (além do APK)

O usuário guardou também as extrações em `engereversa/mt manager` e
`engereversa/termux`. O que deu para aproveitar:

### MT Manager (`mt manager/assets`)

- Os arquivos internos (`0`, `1`, `compile_dex`, `runtime_dex`,
  `killer_*`, `provider`) começam com `FB 61 62 B8` — são **cifrados** e
  só o `libmtprotect.so` abre. Não dá para ler sem rodar o app; nada foi
  copiado.
- `com/sun/tools/javac/**` (5 arquivos, 0,3 MB) + `compile_dex` (310 KB) +
  `runtime_dex` (440 KB): o MT **compila Java para dex no aparelho**. É o
  mesmo terreno do CodeAssist; um compilador embutido é projeto inteiro,
  fica fora do escopo do agente.
- `testkey.pk8` + `testkey.x509.pem` (1 KB + 2 KB) são a **chave de teste
  pública do AOSP** que o MT usa para assinar APK no aparelho. Serve para
  teste local, mas hoje o Android 11+ recusa instalar APK só com assinatura
  v1 (o nosso `targetSdk` é 36), então sem implementar v2 o arquivo não
  ajuda. Continua adiado.
- `killer_a64/arm/x64/x86`: binários que matam processo com root — não
  aderir.
- `filetransfer.apk` (`bin.mt.filetransfer` 1.0, 19 KB): o "transferir
  para o PC" do MT é um appzinho à parte; a ideia é boa, mas servidor de
  rede no celular contraria a regra de só `127.0.0.1`.
- `eruda.js` (devtools de página), `ffmpeg`, `Hex.class`, `Log.smali`:
  específicos do produto deles; nada a aproveitar.

### Termux (`termux/classes.dex`)

3.489 classes. O terminal é um **emulador VT de verdade**
(`TerminalEmulator`, `TerminalRow`, `TerminalBuffer`, `ByteQueue`,
`TerminalSession`) com `TermuxTerminalExtraKeys` (barra de teclas
Esc/Ctrl/setas), `TerminalToolbarViewPager` e
`TermuxSessionsListViewController` (várias sessões).

O nosso Terminal é um **executor de comando** com timeout e pasta restrita,
não um PTY. Teclas extras e abas de sessão só fazem sentido junto com um
PTY — adiar os dois juntos, não só a interface.

### LLM Hub (`base.apk`, `split_config.arm64_v8a.apk`)

- Catálogo com **256 URLs `.gguf`** (Liquid LFM2.5/LFM3, Llama 3.2, Gemma 4,
  além de modelos para NPU/LiteRT), com tamanhos citados de 1,0 a 4,5 GB.
- Tratamento honesto de token do Hugging Face: mensagens próprias para
  **401** (token inválido/revogado), **403** (modelo com acesso restrito) e
  resposta inesperada, com link para `huggingface.co/settings/tokens`. O
  nosso download não tem esse cuidado — vale copiar o **comportamento**.
- **Aderido:** duas entradas novas no `ModelCatalog`, com tamanho real
  medido por `Content-Length` na Hugging Face:
  `LiquidAI/LFM2.5-1.2B-Instruct-GGUF` Q4_K_M (730.895.168 bytes, ~1,5 GB
  de RAM) e `LiquidAI/LFM2.5-2.6B-GGUF` Q4_K_M (1.674.454.848 bytes, 3 GB
  de RAM). São oficiais da Liquid, cabem em celular de 3-4 GB e ficam ao
  lado do Llama 3.2 1B/Qwen 2.5 1.5B.

## 9. Como conferir quando o MCP do MT estiver no ar

```powershell
# 1) no aparelho: MT Manager > menu > Servidor MCP > iniciar (anote a porta)
# 2) no PC:
curl.exe -s --noproxy '*' http://192.168.1.228:8287/mcp `
  -H "Content-Type: application/json" `
  -H "Accept: application/json, text/event-stream" `
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"mauxsi","version":"1.12"}}}'
```

Se responder, listar `tools/list` e comparar com a seção 2 deste documento;
divergência vira correção aqui, não código novo sem aprovação.

