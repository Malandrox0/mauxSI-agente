# Núcleo nativo: motor GGUF dentro do app

Este documento explica o que roda **dentro do APK**, sem Termux, e como
recompilar a parte nativa.

## Ideia

O app é útil no básico depois de instalar. "Básico" aqui é:

| Camada | Vem no APK? | Como chega |
| --- | --- | --- |
| Núcleo de ferramentas (arquivos, terminal, lixeira, policy) | Sim, Kotlin puro | `NativeCore.kt` |
| Servidor local `127.0.0.1:8765` (`/health`, `/tools`, `/tool`) | Sim | `NativeCoreService.kt` |
| Servidor MCP `127.0.0.1:8766` | Sim (Python do dispositivo) ou `mcp_server.py` | `McpServer.kt` |
| Motor de inferência GGUF | Sim, `libllama-android.so` (~poucos MB, CPU) | este documento |
| Modelos GGUF | **Não** (1–4 GB cada) | importar/baixar em Mais > Modelos |
| Vulkan/OpenCL/Hexagon (GPU) | Não | extra opcional, futuro |
| Plugins, conectores, skills | Não | instalar depois, pela aba Extensões |

O `.so` é pequeno; os modelos é que são pesados. Por isso o motor é
"básico" e o modelo é escolha do usuário.

## Versão fixada

- **llama.cpp:** `758aae5` (clone raso do `ggml-org/llama.cpp`).
- **NDK:** `r27c` (27.2.12479018).
- **ABIs empacotadas nesta versão:** `arm64-v8a` (celular) e `x86_64`
  (emulador/ChromeOS).
- **API usada:** C estável (`llama.h`): `llama_model_load_from_file`,
  `llama_init_from_model`, `llama_sampler_chain_*`, `llama_decode`,
  `llama_token_to_piece`, `llama_memory_clear`.

Ao trocar a versão do llama.cpp, recompile e teste um GGUF real antes de
publicar: a API muda entre releases.

## Build desta versão (1.19)

| ABI | `libllama-android.so` | SHA-256 |
| --- | --- | --- |
| `arm64-v8a` | 7.081.424 bytes | `3A468078979CA5BBA8CA80BBF53B3CDE0624F872548661A0B0489089BF3A53EA` |
| `x86_64` (emulador/ChromeOS) | 7.743.552 bytes | `7335D0B1F5085432860866CF00ED60794D2D92F9064AEA0C391BE4FE30E71BAB` |

Só dependem de `libc`, `libm`, `libdl`, `liblog` e `libandroid` — o llama.cpp
entra estático, então não existe `libllama.so` separado para empacotar.

## Armadilhas desta versão do llama.cpp (aprendidas testando)

- `llama_batch_get_one` + `llama_decode` **travam** neste HEAD: use
  `llama_batch_ext_init` + `llama_batch_ext_add_token` +
  `llama_batch_ext_set_pos` + `llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch)`.
  A posição é explícita (o `n_past` é controlado por nós).
- A cadeia de samplers é criada **por chamada** (a temperatura vem do Kotlin).
  Cadeia vazia = zero tokens, sem erro nenhum.
- **Pena de repetição (desde a 1.19):** antes do top-k/top-p entra
  `llama_sampler_init_penalties(n_vocab, 64, 1.18, 0, 0)` - penaliza tokens
  dos últimos 64, sem exagero para não travar a frase. É a primeira defesa
  contra o laço do modelo de 135M; o freio Kotlin (`RepetitionBrake`) corta
  linha/frase repetida como última barreira.
- `n_batch`/`n_ubatch` = 128: o compute buffer cresce com `n_ubatch`
  (com 512 eram ~68 MB só de buffer de cálculo).
- `llama_batch_get_one`/`llama_decode` continuam no header marcados
  `deprecated`, mas não são usados.

## Teste de fumaça (sem app)

`llama-smoke.cpp` compila um binário que carrega um GGUF e gera tokens,
imprimindo cada passo — serve para separar "problema do llama.cpp/ABI" de
"problema do app":

```powershell
cmake -S app/src/main/cpp -B <build> -DLLAMA_SMOKE=ON -DLLAMA_CPP_DIR=<llama.cpp> ...
cmake --build <build> --target llama-smoke
adb push llama-smoke /data/local/tmp/
adb shell "timeout 120 /data/local/tmp/llama-smoke /data/local/tmp/modelo.gguf 'Once upon a time' 4 128"
```

## Como recompilar

```powershell
# 1. checkout do llama.cpp (não fica versionado no repo)
git clone --depth 1 https://github.com/ggml-org/llama.cpp C:\src\llama.cpp

# 2. NDK r27c descompactado em C:\ndk\android-ndk-r27c

# 3. build (cmake + ninja)
pwsh apps/android/mauxsi/app/src/main/cpp/build-so.ps1 `
  -NdkPath C:\ndk\android-ndk-r27c `
  -LlamaCppDir C:\src\llama.cpp
```

Saída: `app/src/main/jniLibs/arm64-v8a/libllama-android.so`.
O `build-apk.ps1` empacota esse arquivo em `lib/arm64-v8a/` no APK.

Não é necessário recompilar a cada mudança de Kotlin. Só quando mudar
`llama-android.cpp`, a versão do llama.cpp ou a ABI.

## O que o JNI expõe

`LlamaEngine` (Kotlin) → `llama-android.cpp`:

- `nativeLoad(path, threads, contextSize)` → `1` ok, `0` falha.
  Carrega com `use_mmap` (não reserva o arquivo inteiro na RAM).
  Recarregar troca de modelo.
- `nativeGenerate(prompt, maxTokens, temperature, onToken)` → streaming
  token a token pelo callback Kotlin. Zera o KV cache a cada chamada.
- `nativeCancel()` → para a geração no próximo token.
- `nativeDescribe()` → `llama_model_desc` do modelo carregado.
- `nativeFree()` → libera contexto, sampler e modelo.

Detalhes que evitam bug em produção:

- O prompt é tokenizado em duas passadas (tamanho, depois conteúdo) e
  decodificado em pedaços de `n_batch`, não de uma vez.
- Se o prompt enche o contexto, `maxTokens` é cortado; se não couber
  nem o prompt, a geração é recusada (sem travar).
- `LlamaEngine.load()` compara o tamanho do arquivo com
  `MemAvailable` de `/proc/meminfo` — não com o heap Java, que é
  enganoso. O usuário pode forçar e assume o risco.

## Tool calling offline (honesto)

llama.cpp não tem function calling nativo. O contrato é por prompt: o
modelo recebe a lista de ferramentas e, para agir, responde **um**
objeto `{"tool":"nome","args":{...}}`. Quem executa é o laço do agente,
com a mesma aprovação por risco. Modelo pequeno erra formato: o app
trata isso como texto normal, nunca como ordem.

## Limites desta versão

- CPU only: em celular de 3–4 GB, o realista é **1B–1.5B Q4_K_M**.
  Modelos grandes carregam devagar e podem ser mortos pelo sistema.
- Sem GPU: Vulkan/OpenCL ficam para um extra opcional (aumenta o `.so`).
- Uma geração por vez (mutex no wrapper) — o app já serializa Chat/Operar.
- `arm64-v8a` e `x86_64`: ARMv7 e x86 de 32 bits ficam de fora (aparelhos
  32 bits não rodam o motor offline; online continua funcionando).
- O `.so` **não** entra no repositório: é gerado no PC e empacotado no
  APK (binário grande, e o código-fonte vem do llama.cpp, licença MIT).
