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

Nada entra em código sem fase no roadmap e aprovação do usuário.

### Aderir

1. **`apk_info` no núcleo nativo (READ).** Hoje ele só existe no servidor
   Python; no app o `McpServer` anuncia 17 ferramentas mas o núcleo serve 14.
   Implementar em Kotlin com `java.util.zip` + `MessageDigest`: entradas,
   tamanhos, SHA-256 do APK, presença de `META-INF/*.RSA|DSA|EC` e de
   `classes*.dex`. Sem `aapt2` não dá para ler pacote/versão — devolver nulo
   com o motivo, como o Python já faz.
2. **`apk_search` (READ).** Busca de texto dentro das entradas `.dex` e
   `.xml`, com limite de resultados e de bytes — o "inspetor" que o agente
   usa para responder "esse APK tem tal recurso?". É a parte viável do
   `dex_search_*` do MT sem escrever um descompilador.
3. **Alinhar a lista de ferramentas.** `McpServer.TOOL_NAMES` deve refletir
   o que o núcleo nativo realmente executa (ou o Python precisa estar no ar);
   hoje promete `apk_sign`/`project_create` que o app não roda.
4. **Sessão de escrita com desfazer em lote.** O `write_file` já guarda
   cópia e o `delete` já vai para a lixeira; a ideia de "sessão" do MT serve
   para agrupar várias escritas num único desfazer. Fase própria, sem
   pressa.

### Adiar

5. **`apk_sign` no aparelho.** Assinar exige gerar/guardar chave e
   implementar APK Signature Scheme v2/v3 em Kotlin (não há `apksigner` no
   celular). O Python já cobre isso quando roda no PC. Só volta quando
   houver uma fase de "assinar e instalar" no roadmap.
6. **Leitura/edição de `AndroidManifest.xml` binário (AXML) e `resources.arsc`.**
   Parser AXML é viável, ARSC é grande; risco de gerar APK corrompido.
7. **Servidor FTP local.** Útil para passar arquivos sem cabo, mas é
   superfície de rede nova; se entrar, entra só em `127.0.0.1` e como
   ferramenta desligável (fase C7).
8. **Kernels por ISA (armv8.2/8.6/9.x) e Vulkan/NPU.** Ganho real de
   velocidade, custo de dezenas de MB; depende de medir no aparelho físico.
   Caminho: pacote opcional ("plugin de desempenho"), não dentro do APK base.
9. **7z/zstd.** Exigiria bibliotecas novas; ZIP resolve o que o núcleo faz.
10. **Descompilador smali/pseudocódigo.** É um produto inteiro (o MT tem
    engenharia dedicada e código protegido); fora do escopo do agente.

### Não aderir

11. **Root/Shizuku/Dhizuku para instalar ou ler arquivos.** Contraria a
    regra do projeto. Instalação continua por Intent + `ApkProvider`, com
    MT Manager como atalho opcional do usuário.
12. **Telemetria de terceiros** (`libumeng-spy`).
13. **Bootstrap de 25–28 MB por ABI** (Termux). O núcleo é Kotlin + um `.so`
    de 7 MB por ABI.
14. **Motores que não são GGUF** (ONNX, LiteRT, Stable Diffusion, Whisper,
    MediaPipe, TTS). Escopo do mauxSI é um agente com modelo GGUF; cada
    motor desses é um projeto.

## 7. O que isso muda no APK

Nada de imediato: as quatro adesões são pequenas. `apk_info` +
`apk_search` devem somar poucos KB de código, sem biblioteca nova e sem
permissão nova; o APK 1.12 tem 6,4 MB e a meta é continuar enxuto.

## 8. Como conferir quando o MCP do MT estiver no ar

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
