# DEVICE_PROFILE — aparelho de teste (Fase C0.4)

Medido no aparelho real em **07/12/2026**. Nada aqui é estimado: os valores vieram de uma sonda Java temporária executada **no próprio celular** pelo CodeAssist (`run_program`), que leu `android.os.Build`, `/proc/meminfo`, `/proc/cpuinfo` e o espaço em disco. A sonda foi apagada depois da medição.

## Identificação

| Campo | Valor |
|---|---|
| Fabricante | Xiaomi |
| Marca | Redmi |
| Modelo | `22111317G` |
| Codename | `sunstone` |
| Placa / Hardware | `sunstone` / `qcom` |
| SoC | Qualcomm `SM4375` (Snapdragon 4 Gen 1), fabricante QTI |
| Android | **14** (API 34) |
| Kernel | 5.4.289-qgki |
| Arquitetura | `arm64-v8a` (64 bits) + `armeabi-v7a`/`armeabi` (32 bits) |

> Confirma a nota do ROADMAP (seção 8): "4 GB de RAM, Snapdragon 4 Gen 1".

## CPU

| Campo | Valor |
|---|---|
| Núcleos lógicos | 8 |
| Arquitetura (`os.arch`) | `aarch64` |

O `/proc/cpuinfo` do Android não expõe nome comercial do núcleo (as linhas `model name`/`Hardware` não aparecem para apps). O que importa para o runtime é: **8 threads** e `arm64-v8a`.

## Memória

| Campo | Valor |
|---|---|
| RAM total (`MemTotal`) | 3.555.524 kB ≈ **3,39 GiB** (nominal 4 GB) |
| RAM disponível na medição (`MemAvailable`) | 822.140 kB ≈ **803 MiB** |
| Swap / zram (`SwapTotal`) | 4.194.300 kB ≈ **4 GiB** |
| Heap máximo da VM do app | 512 MB |

**Consequência para a Fase C3:** com ~800 MB livres e heap de 512 MB, a faixa segura é **0,5B a 1,5B quantizados (Q4)**, exatamente o que o roadmap prevê. Modelos 3B+ só com quantização agressiva e risco de serem mortos pelo sistema.

## Armazenamento

| Campo | Valor |
|---|---|
| Total (dados + compartilhado) | 105.997 MB ≈ **103,5 GiB** |
| Livre na medição | 17.553 MB ≈ **17,1 GiB** |

Cabe confortavelmente um GGUF de 1B–1,5B Q4 (0,7–1,1 GB cada) mais o projeto e o ambiente Termux/proot.

## Permissões e poderes (C1)

| Item | Estado medido | Observação |
|---|---|---|
| Root | **Não** | nenhum `su` em `/system/bin`, `/system/xbin` ou `/sbin` |
| Shizuku | **Não verificado** | exige consultar pacotes via `Context`; a sonda rodou sem Contexto |
| Termux instalado | **Não verificável pelo app** | `/data/data/com.termux` não é legível do sandbox — comportamento normal do Android, não é falta de permissão do app. O usuário confirma Termux + OpenCode em uso. |
| Armazenamento compartilhado | `/storage/emulated/0` acessível | leitura/escrita do próprio app; fora do escopo dele exige SAF (C8.1) |
| Bateria / temperatura | **Não medido** | precisa de `BatteryManager` (Context); fica para a C3.5 e a C10.3 |

## Método (reprodutível)

Não dá para rodar a sonda de dentro do módulo `app`: o `run_program` compila o módulo e o `R` só é gerado no build completo. O caminho que funciona:

1. `create_module` do tipo **`android-lib`** (tem `android.jar` no classpath, ao contrário do `java-lib`) — por exemplo `probe`, `isApplication: false`.
2. `create_file` em `probe/src/main/java/probe/DeviceProbe.java` com um `main` que imprime os dados.
3. `run_program` com `module: "probe"`.
4. `remove_module probe` + `delete_path probe` e apagar o arquivo temporário do `app`.

## Pendências desta fase

- [ ] Shizuku: verificar presença do pacote `moe.shizuku.privileged.api`.
- [ ] Bateria/térmica: medir com `BatteryManager` em uso real (C3.5/C10.3).
- [ ] Repetir a medição depois de instalar um modelo local, para ter `MemAvailable` com o modelo carregado.
