package ravi.maueve.mauxsi

import java.util.Locale

data class ModelSpec(
    val id: String,
    val name: String,
    val paramsB: Double,
    val quant: String,
    val sizeBytes: Long,
    val minRamBytes: Long,
    val contextLength: Int,
    val file: String,
    val repo: String,
    val license: String,
    val note: String
)

data class ModelItem(
    val spec: ModelSpec,
    val verdict: String,
    val needStorage: Long,
    val url: String,
    val pageUrl: String,
    val ramOk: Boolean,
    val ramNow: Boolean,
    val storageOk: Boolean
)

data class Recommendation(
    val device: DeviceProfile,
    val items: List<ModelItem>,
    val best: ModelItem?,
    val message: String
)

/**
 * Catalogo Q4_K_M com tamanhos reais e recomendacao guiada pelo aparelho.
 * O veredito e honesto: "cabe", "aperta", "sem RAM" ou "sem espaco".
 * Importar um GGUF NUNCA e bloqueado por RAM.
 */
object ModelCatalog {

    const val MIB: Long = 1024L * 1024L
    const val GIB: Long = 1024L * MIB
    const val STORAGE_MARGIN: Long = 256L * MIB

    const val FITS = "fits"
    const val TIGHT = "tight"
    const val NO_RAM = "no_ram"
    const val NO_STORAGE = "no_storage"

    val models: List<ModelSpec> = listOf(
        ModelSpec(
            id = "smollm2-135m",
            name = "SmolLM2 135M Instruct",
            paramsB = 0.135,
            quant = "Q4_K_M",
            sizeBytes = 105_454_432L,
            minRamBytes = 512L * MIB,
            contextLength = 8192,
            file = "SmolLM2-135M-Instruct-Q4_K_M.gguf",
            repo = "bartowski/SmolLM2-135M-Instruct-GGUF",
            license = "Apache-2.0",
            note = "Menor opcao; util para testes. Modelo fraco: tende a repetir frases em respostas longas. Prefira o Qwen2.5 1.5B quando couber."
        ),
        ModelSpec(
            id = "qwen2.5-0.5b",
            name = "Qwen2.5 0.5B Instruct",
            paramsB = 0.5,
            quant = "Q4_K_M",
            sizeBytes = 397_808_192L,
            minRamBytes = 1L * GIB,
            contextLength = 32768,
            file = "Qwen2.5-0.5B-Instruct-Q4_K_M.gguf",
            repo = "bartowski/Qwen2.5-0.5B-Instruct-GGUF",
            license = "Apache-2.0",
            note = "Bom equilibrio para 2 GB; responde em portugues simples."
        ),
        ModelSpec(
            id = "smollm2-360m",
            name = "SmolLM2 360M Instruct",
            paramsB = 0.36,
            quant = "Q4_K_M",
            sizeBytes = 270_590_880L,
            minRamBytes = 768L * MIB,
            contextLength = 8192,
            file = "SmolLM2-360M-Instruct-Q4_K_M.gguf",
            repo = "bartowski/SmolLM2-360M-Instruct-GGUF",
            license = "Apache-2.0",
            note = "Intermediario entre o 135M e o Qwen 0.5B."
        ),
        ModelSpec(
            id = "llama-3.2-1b",
            name = "Llama 3.2 1B Instruct",
            paramsB = 1.0,
            quant = "Q4_K_M",
            sizeBytes = 807_694_464L,
            minRamBytes = 1536L * MIB,
            contextLength = 131072,
            file = "Llama-3.2-1B-Instruct-Q4_K_M.gguf",
            repo = "bartowski/Llama-3.2-1B-Instruct-GGUF",
            license = "Llama 3.2 Community",
            note = "Contexto grande; exige aceitar a licenca da Meta."
        ),
        ModelSpec(
            id = "qwen2.5-1.5b",
            name = "Qwen2.5 1.5B Instruct",
            paramsB = 1.5,
            quant = "Q4_K_M",
            sizeBytes = 986_048_768L,
            minRamBytes = 2L * GIB,
            contextLength = 32768,
            file = "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
            repo = "bartowski/Qwen2.5-1.5B-Instruct-GGUF",
            license = "Apache-2.0",
            note = "Melhor qualidade para 3-4 GB de RAM."
        ),
        ModelSpec(
            id = "lfm2.5-1.2b",
            name = "LFM2.5 1.2B Instruct",
            paramsB = 1.2,
            quant = "Q4_K_M",
            sizeBytes = 730_895_168L,
            minRamBytes = 1536L * MIB,
            contextLength = 32768,
            file = "LFM2.5-1.2B-Instruct-Q4_K_M.gguf",
            repo = "LiquidAI/LFM2.5-1.2B-Instruct-GGUF",
            license = "LFM Open License",
            note = "Pequeno e rapido; oficial da Liquid, bom para 2-3 GB."
        ),
        ModelSpec(
            id = "lfm2.5-2.6b",
            name = "LFM2.5 2.6B",
            paramsB = 2.6,
            quant = "Q4_K_M",
            sizeBytes = 1_674_454_848L,
            minRamBytes = 3L * GIB,
            contextLength = 32768,
            file = "LFM2.5-2.6B-Q4_K_M.gguf",
            repo = "LiquidAI/LFM2.5-2.6B-GGUF",
            license = "LFM Open License",
            note = "Meio-termo entre 1B e 3B; oficial da Liquid."
        ),
        ModelSpec(
            id = "llama-3.2-3b",
            name = "Llama 3.2 3B Instruct",
            paramsB = 3.0,
            quant = "Q4_K_M",
            sizeBytes = 2_019_377_696L,
            minRamBytes = 3584L * MIB,
            contextLength = 131072,
            file = "Llama-3.2-3B-Instruct-Q4_K_M.gguf",
            repo = "bartowski/Llama-3.2-3B-Instruct-GGUF",
            license = "Llama 3.2 Community",
            note = "Para 4-6 GB; mais lento e mais quente."
        ),
        ModelSpec(
            id = "qwen3-4b-2507",
            name = "Qwen3 4B Instruct 2507",
            paramsB = 4.0,
            quant = "Q4_K_M",
            sizeBytes = 2_497_281_120L,
            minRamBytes = 4L * GIB,
            contextLength = 262144,
            file = "Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
            repo = "unsloth/Qwen3-4B-Instruct-2507-GGUF",
            license = "Apache-2.0",
            note = "Mais novo e mais forte para 6 GB+; contexto enorme."
        ),
        ModelSpec(
            id = "qwen2.5-7b",
            name = "Qwen2.5 7B Instruct",
            paramsB = 7.0,
            quant = "Q4_K_M",
            sizeBytes = 4_683_074_240L,
            minRamBytes = 8L * GIB,
            contextLength = 32768,
            file = "Qwen2.5-7B-Instruct-Q4_K_M.gguf",
            repo = "bartowski/Qwen2.5-7B-Instruct-GGUF",
            license = "Apache-2.0",
            note = "Experimental; so em aparelhos com 8 GB ou mais."
        )
    )

    fun format(bytes: Long): String {
        if (bytes <= 0L) return "?"
        var value = bytes.toDouble()
        val units = arrayOf("B", "KB", "MB", "GB", "TB")
        var index = 0
        while (value >= 1024.0 && index < units.size - 1) {
            value /= 1024.0
            index++
        }
        return if (index == 0) {
            value.toLong().toString() + " " + units[index]
        } else {
            String.format(Locale.US, "%.1f %s", value, units[index])
        }
    }

    fun verdictLabel(verdict: String): String = when (verdict) {
        FITS -> "cabe"
        TIGHT -> "aperta"
        NO_RAM -> "sem RAM"
        NO_STORAGE -> "sem espaco"
        else -> verdict
    }

    fun recommend(device: DeviceProfile): Recommendation {
        val items = models.map { model ->
            val needStorage = model.sizeBytes + STORAGE_MARGIN
            val ramOk = device.ramTotal >= model.minRamBytes
            val ramNow = device.ramAvailable >= model.minRamBytes
            val storageOk = device.storageFree >= needStorage
            val verdict = when {
                !ramOk -> NO_RAM
                !storageOk -> NO_STORAGE
                !ramNow -> TIGHT
                else -> FITS
            }
            ModelItem(
                spec = model,
                verdict = verdict,
                needStorage = needStorage,
                url = "https://huggingface.co/" + model.repo + "/resolve/main/" + model.file,
                pageUrl = "https://huggingface.co/" + model.repo,
                ramOk = ramOk,
                ramNow = ramNow,
                storageOk = storageOk
            )
        }.sortedWith(
            compareBy(
                { if (it.verdict == NO_RAM || it.verdict == NO_STORAGE) 1 else 0 },
                { it.spec.minRamBytes }
            )
        )

        val best = items.lastOrNull { it.ramOk && it.storageOk }
        val message = if (best != null) {
            val base = "Recomendado: " + best.spec.name + " (" + best.spec.quant +
                ", pede ~" + format(best.spec.minRamBytes) + " de RAM e " +
                format(best.needStorage) + " livres)."
            if (best.verdict == TIGHT) {
                base + " A RAM livre agora (" + format(device.ramAvailable) +
                    ") e menor que o minimo; feche outros apps antes de carregar."
            } else {
                base
            }
        } else {
            blockedMessage(device)
        }

        return Recommendation(device, items, best, message)
    }

    /**
     * Mensagem de "nenhum modelo cabe" que diz o motivo certo.
     *
     * Antes esta funcao assumia sempre RAM. Em aparelho com 3,4 GB de RAM e
     * pouco espaco, o bloqueio e o armazenamento, e o texto precisa dizer
     * isso (e qual modelo caberia) em vez de culpar a RAM.
     */
    private fun blockedMessage(device: DeviceProfile): String {
        val smallest = models.minByOrNull { it.minRamBytes } ?: models.first()
        val need = smallest.sizeBytes + STORAGE_MARGIN
        val ramBlock = device.ramTotal < smallest.minRamBytes
        val storageUnknown = device.storageFree <= 0L
        val storageBlock = storageUnknown || device.storageFree < need
        val storageText = if (storageUnknown) {
            "nao consegui ler o espaco livre"
        } else {
            "ha " + format(device.storageFree) + " livres"
        }
        val head = "Nenhum modelo cabe neste aparelho. "
        val detail = if (ramBlock && storageBlock) {
            "O menor (" + smallest.name + ") pede ~" + format(smallest.minRamBytes) +
                " de RAM e " + format(need) + " livres; o aparelho tem " +
                format(device.ramTotal) + " de RAM e " + storageText + "."
        } else if (ramBlock) {
            "O menor (" + smallest.name + ") pede ~" + format(smallest.minRamBytes) +
                " de RAM e o aparelho tem " + format(device.ramTotal) + ". A RAM e o " +
                "bloqueio; o armazenamento (" + storageText + ") e suficiente."
        } else {
            val fitsRam = models.filter { device.ramTotal >= it.minRamBytes }
            val largestRam = fitsRam.maxByOrNull { it.minRamBytes }
            val ramPart = if (largestRam != null) {
                "a RAM (" + format(device.ramTotal) + ") comporta ate o " + largestRam.name +
                    ", mas "
            } else {
                ""
            }
            "O menor (" + smallest.name + ", " + format(smallest.sizeBytes) + ") precisa de " +
                format(need) + " livres e " + storageText + ". O bloqueio e o espaco, nao a RAM: " +
                ramPart + "falta espaco para o arquivo."
        }
        val unknown = if (storageUnknown) {
            " Sem leitura do armazenamento, trate como sem espaco ate liberar o volume."
        } else {
            ""
        }
        return head + detail + unknown + " Voce ainda pode importar um GGUF para ver os " +
            "detalhes, mas ele nao vai rodar aqui."
    }
}
