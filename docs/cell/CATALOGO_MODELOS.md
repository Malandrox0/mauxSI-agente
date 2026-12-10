# Catalogo aberto de modelos no mauxSI

> Fonte: metadados publicos dos repositorios oficiais dos modelos
> (Hugging Face), conferidos em 10/12/2026: nome, categoria, tamanho em
> bytes, RAM minima/recomendada, contexto, formato e URL.
> Sao **380 nomes unicos**; quando o mesmo modelo tem variantes de hardware,
> elas aparecem juntas no nome da familia.

## 0. Contagem por aba

| Aba | Variantes | Nomes unicos |
| --- | ---: | ---: |
| Texto | 156 | 156 |
| Multimodal | 106 | 106 |
| ASR (fala para texto) | 20 | 20 |
| TTS (texto para fala) | 8 | 8 |
| Embedding | 13 | 13 |
| Geracao de imagens | 78 | 62 |
| Melhoria de imagem | 3 | 3 |
| Borracha de objetos | 2 | 2 |
| Geracao de musica | 5 | 5 |
| Geracao de video | 5 | 5 |
| **Total** | **396** | **380** |

As abas se sobrepoem (o mesmo modelo pode aparecer em Texto e Multimodal),
entao os totais nao se somam entre abas. A diferenca entre "variantes" e
"nomes unicos" vem de versoes do mesmo modelo para hardwares diferentes.

## 1. As 18 ferramentas de IA

Chat IA, Ajuda de Escrita, Tradutor, Transcritor, Detector de Golpes,
Gerador de Imagens, Gerador de video, VibeCode, Personas, Melhorar imagem,
Borracha de objetos, Chat de voz, Camera ao vivo, Agente, Texto para voz,
Gerador de Musica, Busca de midia, Momentos do video.

No mauxSI elas entram na aba **Extensoes** como 18 skills declarativas,
todas desligadas por padrao. Nenhuma executa codigo so por estar listada.

## 2. Muse Glimmer 30B - as 10 variantes exatas do app

| Variante | Tamanho | RAM minima | Contexto |
| --- | ---: | ---: | ---: |
| Muse Glimmer 30B (UD-IQ2_M) | 11.41 GB | 20 GB | 131072 |
| Muse Glimmer 30B (UD-IQ2_XS) | 10.72 GB | 18 GB | 131072 |
| Muse Glimmer 30B (UD-IQ2_XXS) | 10.01 GB | 18 GB | 131072 |
| Muse Glimmer 30B (UD-IQ3_M) | 13.15 GB | 20 GB | 131072 |
| Muse Glimmer 30B (UD-IQ3_XXS) | 12.23 GB | 20 GB | 131072 |
| Muse Glimmer 30B (UD-Q2_K_XL) | 11.59 GB | 20 GB | 131072 |
| Muse Glimmer 30B (UD-Q3_K_XL) | 12.44 GB | 20 GB | 131072 |
| Muse Glimmer 30B (UD-Q4_K_XL) | 14.79 GB | 24 GB | 131072 |
| Muse Glimmer 30B (Vision Projector, BF16) | 3.58 GB | 4 GB | - |
| Muse Glimmer 30B (Vision Projector, Q8_0) | 1.91 GB | 3 GB | - |

**Aviso mantido: o menor quant tem ~10 GB e pede 18 GB de RAM. O celular do
Mauricio tem 3,4 GB. Muse Glimmer e opcao de PC, nunca do celular.**

## 3. Texto (156 nomes)

| Familia | Variantes | Tamanho | RAM | Formato |
| --- | --- | ---: | ---: | --- |
| Aion 1.0 Instruct 2.3B | (LiteRT-LM); (Q4_0) | 1.31 GB - 2.17 GB | 8 GB | gguf, litertlm |
| Gemma-3 1B | (INT4, 4k); (LiteRT-LM) | 557 MB | 3 GB | litertlm |
| GPT-OSS 20B | (Q4_K_M); (Q5_K_M); (Q6_K); (Q8_0) | 10.80 GB - 11.27 GB | 14 GB | gguf |
| Granite 4.0 H-Small | (f16); (Q2_K); (Q3_K_L); (Q3_K_M); (Q3_K_S); (Q4_0); (Q4_1); (Q4_K_M); (Q4_K_S); (Q5_0); (Q5_1); (Q5_K_M); (Q5_K_S); (Q6_K); (Q8_0) | 10.99 GB - 59.98 GB | 64 GB | gguf |
| Granite 4.0 H-Tiny | (Q2_K); (Q3_K_L); (Q3_K_M); (Q3_K_S); (Q4_0); (Q4_1); (Q4_K_M); (Q4_K_S); (Q5_0); (Q5_1); (Q5_K_M); (Q5_K_S); (Q6_K); (Q8_0) | 2.41 GB - 6.88 GB | 8 GB | gguf |
| Granite 4.1 3B | (IQ3_XXS); (Q2_K_XL); (Q3_K_XL); (Q4_K_XL); (Q5_K_XL); (Q6_K_XL); (Q8_K_XL) | 1.32 GB - 3.99 GB | 6 GB | gguf |
| Granite 4.2 30B | (bf16); (Q2_K); (Q3_K_L); (Q3_K_M); (Q3_K_S); (Q4_0); (Q4_1); (Q4_K_M); (Q4_K_S); (Q5_0); (Q5_1); (Q5_K_M); (Q5_K_S); (Q6_K); (Q8_0) | 10.11 GB - 54.54 GB | 62 GB | gguf |
| Granite 4.2 3B | (bf16); (Q4_0); (Q4_1); (Q4_K_M); (Q4_K_S); (Q5_0); (Q5_1); (Q5_K_M); (Q5_K_S); (Q6_K); (Q8_0) | 1.98 GB - 6.82 GB | 9 GB | gguf |
| Granite 4.2 8B | (bf16); (Q2_K); (Q3_K_L); (Q3_K_M); (Q3_K_S); (Q4_0); (Q4_1); (Q4_K_M); (Q4_K_S); (Q5_0); (Q5_1); (Q5_K_M); (Q5_K_S); (Q6_K); (Q8_0) | 3.18 GB - 16.38 GB | 20 GB | gguf |
| LFM-2.5 1.2B Instruct | (Q4_0); (Q4_K_M); (Q8_0) | 664 MB - 1.16 GB | 3 GB | gguf |
| LFM-2.5 1.2B Thinking | (Q4_0); (Q4_K_M); (Q8_0) | 664 MB - 1.16 GB | 3 GB | gguf |
| LFM-2.5 2.6B | (BF16); (F16); (Q4_0); (Q4_K_M); (Q5_K_M); (Q6_K); (Q8_0) | 1.48 GB - 5.03 GB | 7 GB | gguf |
| LFM2-24B-A2B | (Q4_0); (Q4_K_M); (Q5_K_M); (Q6_K); (Q8_0) | 12.57 GB - 23.66 GB | 28 GB | gguf |
| LFM2.5-24B-A2B | (Q2_K_L); (Q4_0) | 8.88 GB - 12.65 GB | 16 GB | gguf |
| LFM2.5-8B-A1B | (BF16); (F16); (Q4_0); (Q4_K_M); (Q5_K_M); (Q6_K); (Q8_0) | 4.51 GB - 15.78 GB | 20 GB | gguf |
| LFM3 1.7B | (BF16); (F16); (Q4_0); (Q4_K_M); (Q5_K_M); (Q6_K); (Q8_0) | 1001 MB - 3.23 GB | 5 GB | gguf |
| Llama-3.2 1B | (f16); (IQ3_M); (IQ4_XS); (Q3_K_L); (Q3_K_XL); (Q4_0); (Q4_0_4_4); (Q4_0_4_8); (Q4_0_8_8); (Q4_K_L); (Q4_K_M); (Q4_K_S); (Q5_K_L); (Q5_K_M); (Q5_K_S); (Q6_K); (Q6_K_L); (Q8_0) | 627 MB - 2.31 GB | 4 GB | gguf |
| Llama-3.2 3B | (f16); (IQ3_M); (IQ4_XS); (Q3_K_L); (Q3_K_XL); (Q4_0); (Q4_0_4_4); (Q4_0_4_8); (Q4_0_8_8); (Q4_K_L); (Q4_K_M); (Q4_K_S); (Q5_K_L); (Q5_K_M); (Q5_K_S); (Q6_K); (Q6_K_L); (Q8_0) | 1.49 GB - 5.99 GB | 8 GB | gguf |
| Phi-4 Mini | (INT8, 4k) | 3.64 GB | 5 GB | litertlm |

## 4. Multimodal (106 nomes)

| Familia | Variantes | Tamanho | RAM | Formato |
| --- | --- | ---: | ---: | --- |
| Gemini Nano | (sistema) | no app | 8 GB | sistema |
| Gemma-3 12B | (Q4_0, GGUF); (Vision Projector, BF16) | 815 MB - 7.52 GB | 12 GB | gguf |
| Gemma-3 4B | (Q4_0, GGUF); (Vision Projector, BF16) | 812 MB - 2.94 GB | 6 GB | gguf |
| Gemma-3n E2B | Gemma-3n E2B | 3.40 GB | 4 GB | litertlm |
| Gemma-3n E4B | Gemma-3n E4B | 4.58 GB | 6 GB | litertlm |
| Gemma-4 12B | Gemma-4 12B; (IQ4_NL, GGUF); (IQ4_XS, GGUF); (Q3_K_M, GGUF); (Q3_K_S, GGUF); (Q4_0, GGUF); (Q4_1, GGUF); (Q4_K_M, GGUF); (Q4_K_S, GGUF); (Q5_K_M, GGUF); (Q5_K_S, GGUF); (Q6_K, GGUF); (UD-IQ2_M, GGUF); (UD-IQ3_XXS, GGUF); (UD-Q2_K_XL, GGUF); (UD-Q3_K_XL, GGUF); (UD-Q4_K_XL, GGUF); (UD-Q5_K_XL, GGUF); (UD-Q6_K_XL, GGUF); (Vision Projector, BF16); (Vision Projector, F16); (Vision Projector, F32) | 167 MB - 9.95 GB | 12 GB | gguf, litertlm |
| Gemma-4 26B-A4B | (QAT Q4_0, GGUF); (UD-IQ2_M, GGUF); (UD-IQ2_XXS, GGUF); (UD-IQ3_S, GGUF); (UD-IQ3_XXS, GGUF); (UD-Q2_K_XL, GGUF); (Vision Projector, BF16); (Vision Projector, F16); (Vision Projector, F32) | 1.11 GB - 13.45 GB | 12 GB | gguf |
| Gemma-4 31B | (UD-IQ2_M, GGUF); (UD-IQ2_XXS, GGUF); (UD-IQ3_XXS, GGUF); (UD-Q2_K_XL, GGUF); (Vision Projector, BF16); (Vision Projector, F16); (Vision Projector, F32) | 1.12 GB - 11.02 GB | 12 GB | gguf |
| Gemma-4 E2B | Gemma-4 E2B; (LiteRT-LM) | 2.41 GB | 4 GB | litertlm |
| Gemma-4 E4B | Gemma-4 E4B | 3.41 GB | 4 GB | litertlm |
| Inkling-2-Mini | (UD-IQ1_M, GGUF); (UD-IQ1_S, GGUF); (UD-IQ2_XXS, GGUF); (UD-IQ3_XXS, GGUF); (UD-IQ4_XS, GGUF); (UD-Q2_K_XL, GGUF); (UD-Q3_K_XL, GGUF); (UD-Q4_K_M, GGUF); (UD-Q4_K_XL, GGUF); (Vision Projector, Q8_0) | 330 MB - 16.42 GB | 12 GB | gguf |
| LFM-2.5 VL 1.6B | (BF16); (F16); (Q4_0); (Q8_0); (Vision Projector, BF16); (Vision Projector, Q8_0) | 556 MB - 2.18 GB | 4 GB | gguf |
| LFM-2.5 VL 3B | (BF16); (F16); (Q4_0); (Q4_K_M); (Q5_K_M); (Q6_K); (Q8_0); (Vision Projector, BF16); (Vision Projector, F16); (Vision Projector, Q8_0) | 556 MB - 5.03 GB | 7 GB | gguf |
| LFM3 Audio 2B | (Audio Projector, Q8_0); (Q4_0) | 290 MB - 1001 MB | 3 GB | gguf |
| LFM3 Omni 2B | (Q4_0); (Vision Projector, Q8_0) | 483 MB - 1001 MB | 3 GB | gguf |
| LFM3 VL 2B | (BF16); (F16); (Q4_0); (Q8_0); (Vision Projector, BF16); (Vision Projector, Q8_0) | 194 MB - 3.23 GB | 5 GB | gguf |
| Ministral-3 14B Instruct | (Q4_K_M); (Q5_K_M); (Q8_0); (Vision Projector, BF16) | 839 MB - 13.37 GB | 16 GB | gguf |
| Ministral-3 3B Instruct | (Q4_K_M); (Q5_K_M); (Q8_0); (Vision Projector, BF16) | 803 MB - 3.40 GB | 6 GB | gguf |
| Ministral-3 8B Instruct | (Q4_K_M); (Q5_K_M); (Q8_0); (Vision Projector, BF16) | 819 MB - 8.41 GB | 10 GB | gguf |
| Muse Glimmer 30B | (UD-IQ2_M); (UD-IQ2_XS); (UD-IQ2_XXS); (UD-IQ3_M); (UD-IQ3_XXS); (UD-Q2_K_XL); (UD-Q3_K_XL); (UD-Q4_K_XL); (Vision Projector, BF16); (Vision Projector, Q8_0) | 1.91 GB - 14.79 GB | 24 GB | gguf |

## 5. ASR (fala para texto) (20 nomes)

| Familia | Variantes | Tamanho | RAM | Formato |
| --- | --- | ---: | ---: | --- |
| Granite Speech 5.0 2B | Granite Speech 5.0 2B | no app | 6 GB | litertlm |
| ML Kit Speech | (flagship); (on-device) | no app | 8 GB | sistema |
| Moonshine Tiny | (LiteRT) | no app | 1 GB | litertlm |
| Parakeet | (LiteRT); (LiteRT) | no app | 6 GB | onnx, sistema |
| Parakeet TDT 0.6B v3 | (LiteRT) | no app | 4 GB | litertlm |
| Parakeet Ultra 0.6B | Parakeet Ultra 0.6B; (GPU) | no app | 8 GB | onnx |
| Whisper ACFT Base English | Whisper ACFT Base English | no app | 2 GB | litertlm |
| Whisper ACFT Small English | Whisper ACFT Small English | no app | 3 GB | litertlm |
| Whisper ACFT Tiny English | Whisper ACFT Tiny English | no app | 1 GB | litertlm |
| Whisper Base | (English-only); (Multilingual) | 78 MB - 78 MB | 2 GB | sistema |
| Whisper Large v3 Turbo | (Multilingual) | 834 MB | 4 GB | sistema |
| Whisper Small | (English-only); (Multilingual) | 252 MB - 252 MB | 3 GB | sistema |
| Whisper Tiny | (English-only); (Multilingual) | 42 MB - 42 MB | 1 GB | sistema |
| Whisper Tiny int8 | (LiteRT) | no app | 1 GB | litertlm |

## 6. TTS (texto para fala) (8 nomes)

| Familia | Variantes | Tamanho | RAM | Formato |
| --- | --- | ---: | ---: | --- |
| Kokoro-82M | Kokoro-82M; (ONNX FP32); (ONNX Quantized) | 88 MB - 310 MB | 4 GB | litertlm, onnx |
| Phonon 31M | Phonon 31M | no app | 2 GB | litertlm |
| Pocket TTS | Pocket TTS | no app | - | onnx |
| PocketTTS 100M | PocketTTS 100M | no app | 4 GB | litertlm |
| Supertonic 3 | Supertonic 3; (FP16) | no app | - | onnx |

## 7. Embedding (13 nomes)

| Familia | Variantes | Tamanho | RAM | Formato |
| --- | --- | ---: | ---: | --- |
| EmbeddingGemma 2 | (LiteRT-LM) | no app | - | litertlm |
| EmbeddingGemma 300M | (1024 seq); (2048 seq); (256 seq); (512 seq) | 171 MB - 187 MB | 2 GB | sistema |
| Gecko-110M | (1024D Float32); (1024D Quantized); (256D Float32); (256D Quantized); (512D Float32); (512D Quantized); (64D Float32); (64D Quantized) | 107 MB - 453 MB | 3 GB | sistema |

## 8. Geracao de imagens (62 nomes)

| Familia | Variantes | Tamanho | RAM | Formato |
| --- | --- | ---: | ---: | --- |
| Absolute Reality | (CPU) | 1.20 GB | 2 GB | mnn_cpu |
| Anikawa V4 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Anima Base V1 Turbo | (NPU) | 4.00 GB | 12 GB | qnn_npu |
| Animagine V4 | (NPU) | 3.49 GB | 12 GB | qnn_npu |
| Animayume V1 Turbo | (NPU) | 3.99 GB | 12 GB | qnn_npu |
| Anything V5 | (CPU) | 1.11 GB | 2 GB | mnn_cpu |
| Chenkinnoob V0.5 | (NPU) | 3.21 GB | 12 GB | qnn_npu |
| Chenkinnoob V0.5 DMD2 | (NPU) | 3.22 GB | 12 GB | qnn_npu |
| ChilloutMix | (CPU) | 1.12 GB | 2 GB | mnn_cpu |
| Counterfeit V2.5 | (NPU) | 3.49 GB | 12 GB | qnn_npu |
| CuteYukiMix | (CPU) | 1.11 GB | 2 GB | mnn_cpu |
| Cyber Realistic V10 | (NPU) | 3.49 GB | 12 GB | qnn_npu |
| Cyber Realistic V10 DMD2 | (NPU) | 3.49 GB | 12 GB | qnn_npu |
| CyberRealistic V3 Turbo | (NPU) | 4.52 GB | 12 GB | qnn_npu |
| Dreamshaper | (NPU) | 3.50 GB | 12 GB | qnn_npu |
| Epic Realism | (NPU) | 3.26 GB | 12 GB | qnn_npu |
| Furrytoonmix V3 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Gonzalomo V7 | (NPU) | 3.49 GB | 12 GB | qnn_npu |
| Gonzalomo V7 DMD2 | (NPU) | 3.49 GB | 12 GB | qnn_npu |
| Illustrij V21 | (NPU) | 3.46 GB | 12 GB | qnn_npu |
| Illustrious V16 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Illustrious V16 DMD2 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Illustrious V17 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Illustrious V17 DMD2 | (NPU) | 3.46 GB | 12 GB | qnn_npu |
| Intorealism Ultra V11 | (NPU) | 3.49 GB | 12 GB | qnn_npu |
| Juggernaut | (NPU) | 3.49 GB | 12 GB | qnn_npu |
| Juggernaut DMD2 | (NPU) | 3.49 GB | 12 GB | qnn_npu |
| Lemonsugarmix V3 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Miaomiao Harem V2 | (NPU) | 3.21 GB | 12 GB | qnn_npu |
| Miaomiao Realskin V1.4 | (NPU) | 3.22 GB | 12 GB | qnn_npu |
| Miaomiao V1.4 Turbo | (NPU) | 4.00 GB | 12 GB | qnn_npu |
| Noobai Vpred | (NPU) | 3.21 GB | 12 GB | qnn_npu |
| Nova Anime V2.5 Turbo | (NPU) | 4.00 GB | 12 GB | qnn_npu |
| Nova Anime V3 Turbo | (NPU) | 4.00 GB | 12 GB | qnn_npu |
| Nova Orange Rex V1 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Novaanime V18 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Novaanime V19 | (NPU) | 3.48 GB | 12 GB | qnn_npu |
| Novaanime V19 DMD2 | (NPU) | 3.48 GB | 12 GB | qnn_npu |
| Novafurry V18 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Perfect Deliberate V9 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Perfection Realistic V8 | (NPU) | 3.48 GB | 12 GB | qnn_npu |
| Ponydiffusion V6XL | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Pppanimix V20 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Prefect Illustrious V8 | (NPU) | 3.48 GB | 12 GB | qnn_npu |
| QteaMix | (CPU) | 1.11 GB | 2 GB | mnn_cpu |
| Raehoshi V10 | (NPU) | 3.48 GB | 12 GB | qnn_npu |
| Raehoshi V10 DMD2 | (NPU) | 3.48 GB | 12 GB | qnn_npu |
| Realvis XL V5 | (NPU) | 3.26 GB | 12 GB | qnn_npu |
| Realvis XL V5 DMD2 | (NPU) | 3.26 GB | 12 GB | qnn_npu |
| Reed Xxx V14 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Rin Anime Blend V4 | (NPU) | 3.47 GB | 12 GB | qnn_npu |
| Rin Animepopcute V4 | (NPU) | 3.48 GB | 12 GB | qnn_npu |
| Rin Animepopcute V4 DMD2 | (NPU) | 3.48 GB | 12 GB | qnn_npu |
| Rin Featherfall V4 | (NPU) | 3.48 GB | 12 GB | qnn_npu |
| Rin Flanime V1 Turbo | (NPU) | 4.52 GB | 12 GB | qnn_npu |
| Rin Flanime V4 | (NPU) | 3.48 GB | 12 GB | qnn_npu |
| Rin Flanime V4 DMD2 | (NPU) | 3.48 GB | 12 GB | qnn_npu |
| Sam Anima Realistic V2.3 Turbo | (NPU) | 4.00 GB | 12 GB | qnn_npu |
| SDXL Base | (NPU) | 3.50 GB | 12 GB | qnn_npu |
| Stable Diffusion 1.5 | (QNN) | no app | 4 GB | qnn_npu |
| Stable Diffusion v1.5 | (LiteRT NPU) | no app | - | litert_npu |
| Wai Anima V1 Turbo | (NPU) | 3.99 GB | 12 GB | qnn_npu |

## 9. Melhoria de imagem (3 nomes)

| Familia | Variantes | Tamanho | RAM | Formato |
| --- | --- | ---: | ---: | --- |
| Real-ESRGAN Anime Upscaler | (NPU) | no app | 4 GB | upscaler_bin |
| Real-ESRGAN General x4v3 | (GPU/CPU) | 3 MB | 3 GB | sistema |
| UltraSharp Realistic Upscaler | (NPU) | no app | 4 GB | upscaler_bin |

## 10. Borracha de objetos (2 nomes)

| Familia | Variantes | Tamanho | RAM | Formato |
| --- | --- | ---: | ---: | --- |
| Big LaMa 512 | Big LaMa 512 | 100 MB | 4 GB | sistema |
| MI-GAN 512 | (Places2) | 16 MB | 3 GB | sistema |

## 11. Geracao de musica (5 nomes)

| Familia | Variantes | Tamanho | RAM | Formato |
| --- | --- | ---: | ---: | --- |
| Magenta Realtime 2 | (Adreno) | 824 MB | - | bin |
| SoundGen HD | (LiteRT) | 1.90 GB | 6 GB | sistema |
| SoundGen HD Long | (AudioGen) | 1.96 GB | 6 GB | sistema |
| SoundGen Quick | (LiteRT) | 1.03 GB | 4 GB | sistema |
| Stable Audio 3 | (LiteRT) | no app | - | sistema |

## 12. Geracao de video (5 nomes)

| Familia | Variantes | Tamanho | RAM | Formato |
| --- | --- | ---: | ---: | --- |
| LTX-Video 2B | (LiteRT); (QNN) | no app | - | ltxv_litert, ltxv_qnn |
| LTX-Video 2B 0.9.8 Distilled | (Q4_0); (Q8_0) | 6.20 GB - 7.04 GB | 8 GB | ltxv_gguf |
| SANA Video | (LiteRT) | no app | - | sana_litert |

## Formatos e o que executa hoje

| Formato | Executa no mauxSI hoje? |
| --- | --- |
| `gguf` | Sim, no motor llama.cpp do app (texto). |
| `ltxv_gguf` | Sim, mas LTX-Video exige 8 GB+; so PC, como teste. |
| `litertlm` | Nao. Aparece no catalogo e pode ser baixado, sem execucao. |
| `onnx` | Nao. |
| `qnn_npu` / `litert_npu` / `mnn_cpu` | Nao. Dependem de NPU/QNN. |
| `upscaler_bin` / `bin` | Nao. |
| vazio (ML Kit / Gemini Nano do sistema) | Usa o que o Android oferece; nada e baixado. |

## O que entrou no app (v1.14)

- Catalogo em `assets/open_models.json` (380 nomes, tamanho, RAM, formato, URL).
- Tela **Mais > Modelos locais > Catalogo aberto de modelos**: abas por categoria,
  familias expansiveis, liga/desliga por familia e por variante, botao **Baixar**
  com confirmacao de tamanho, RAM e aviso quando o formato nao executa.
- Padrao: so `LFM-2.5 1.2B Instruct (Q4_K_M)` ligado; o resto desligado.
- As 18 ferramentas entram em **Extensoes**, categoria Ferramentas IA, desligadas.
- Nada depende de outro app instalado; todo o codigo do catalogo e do mauxSI.

## Dados brutos

`docs/cell/dados/catalogo-modelos.json` tem as 380 entradas com todos os
campos (inclui descricao e fonte).

## Fontes e licencas

- Tamanhos, RAM, contexto, formato e URL foram conferidos nos repositorios
  oficiais dos modelos (Hugging Face) em 10/12/2026.
- Cada modelo mantem a licenca da sua familia (Apache-2.0, Llama Community,
  Gemma, Qwen, MIT e outras). A ficha do app mostra a licenca quando ela
  esta disponivel no catalogo.
- O mauxSI nao redistribui pesos: o download vai direto ao endereco oficial,
  sempre com confirmacao de tamanho e RAM.
- Formatos que o motor GGUF nao executa aparecem marcados e nao sao
  apresentados como funcionais.
