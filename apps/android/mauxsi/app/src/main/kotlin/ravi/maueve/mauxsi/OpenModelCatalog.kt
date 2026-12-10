package ravi.maueve.mauxsi

import android.content.Context
import org.json.JSONArray
import java.util.Locale

/**
 * Catalogo aberto de modelos: 380 nomes unicos, com tamanho, RAM minima e
 * recomendada, contexto, formato e URL.
 *
 * Fonte: metadados publicos dos repositorios oficiais dos modelos
 * (Hugging Face), conferidos em 10/12/2026. Cada entrada tem nome,
 * categoria, tamanho em bytes, RAM, contexto, formato e URL.
 *
 * Honestidade do que da para executar:
 * - `gguf` e `ltxv_gguf` sao lidos pelo llama.cpp do proprio mauxSI (texto;
 *   video LTX so como teste, exige 8 GB+).
 * - `litertlm`, `onnx`, `qnn_npu`, `mnn_cpu`, `upscaler_bin`, `bin` e
 *   `litert_npu` NAO rodam no motor atual. Eles aparecem, podem ser baixados
 *   com confirmacao, mas o app avisa que ainda nao executa.
 *
 * Nada aqui liga sozinho: so o modelo curado do catalogo principal nasce
 * ligado. O resto e opcao desligavel, uma por uma.
 */
data class HubModel(
    val name: String,
    val category: String,
    val sizeBytes: Long,
    val ramMinGb: Int,
    val ramRecGb: Int,
    val context: Int,
    val format: String,
    val url: String,
    val source: String,
    val desc: String
) {
    /** "Muse Glimmer 30B (Q4_K_M)" -> "Muse Glimmer 30B". */
    val family: String
        get() = if (name.contains(" (")) name.substringBefore(" (") else name

    /** O motor GGUF do app consegue carregar este arquivo? */
    val runnable: Boolean
        get() = format == "gguf" || format == "ltxv_gguf"

    val hasUrl: Boolean
        get() = url.startsWith("http")

    val id: String
        get() = category + "|" + name
}

object OpenModelCatalog {

    const val SOURCE = "catalogo publico de modelos"
    const val PREFS = "mauxsi_hub"

    /** Ordem das abas do catalogo, com os totais de cada categoria. */
    val CATEGORIES: LinkedHashMap<String, String> = linkedMapOf(
        "text" to "Texto",
        "multimodal" to "Multimodal",
        "asr" to "ASR",
        "tts" to "TTS",
        "embedding" to "Embedding",
        "image_generation" to "Imagens",
        "image_upscale" to "Melhoria",
        "image_eraser" to "Borracha",
        "music_generation" to "Musica",
        "video_generation" to "Video"
    )

    @Volatile
    private var cache: List<HubModel>? = null

    /** Le `assets/open_models.json` uma vez e mantem em memoria. */
    fun load(context: Context): List<HubModel> {
        cache?.let { return it }
        val list = ArrayList<HubModel>()
        try {
            val text = context.assets.open("open_models.json")
                .bufferedReader(Charsets.UTF_8)
                .use { it.readText() }
            val array = JSONArray(text)
            for (i in 0 until array.length()) {
                val o = array.optJSONObject(i) ?: continue
                val name = o.optString("name", "").trim()
                if (name.isEmpty()) continue
                list.add(
                    HubModel(
                        name = name,
                        category = o.optString("category", "text"),
                        sizeBytes = o.optLong("size", 0L),
                        ramMinGb = o.optInt("ramMin", 0),
                        ramRecGb = o.optInt("ramRec", 0),
                        context = o.optInt("context", 0),
                        format = o.optString("format", ""),
                        url = o.optString("url", ""),
                        source = o.optString("source", ""),
                        desc = o.optString("desc", "")
                    )
                )
            }
        } catch (_: Exception) {
            // asset ausente/estragado: o catalogo curado continua funcionando
        }
        val result = list.toList()
        cache = result
        return result
    }

    /** Agrupa por familia preservando a ordem em que aparecem. */
    fun families(models: List<HubModel>): LinkedHashMap<String, MutableList<HubModel>> {
        val out = LinkedHashMap<String, MutableList<HubModel>>()
        for (model in models) {
            out.getOrPut(model.family) { ArrayList() }.add(model)
        }
        return out
    }

    private fun key(model: HubModel): String = "m:" + model.category + ":" + model.name

    /** Padrao vibecoding: so um modelo GGUF pequeno nasce ligado. */
    fun defaultOn(model: HubModel): Boolean =
        model.name == "LFM-2.5 1.2B Instruct (Q4_K_M)"

    fun isEnabled(context: Context, model: HubModel): Boolean {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        return prefs.getBoolean(key(model), defaultOn(model))
    }

    fun setEnabled(context: Context, model: HubModel, on: Boolean) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putBoolean(key(model), on).apply()
    }

    fun enabledCount(context: Context, models: List<HubModel>): Int =
        models.count { isEnabled(context, it) }

    fun categoryLabel(category: String): String =
        CATEGORIES[category] ?: category

    fun formatLabel(format: String): String = when (format) {
        "gguf" -> "GGUF"
        "ltxv_gguf" -> "GGUF (LTX)"
        "litertlm" -> "LiteRT-LM"
        "onnx" -> "ONNX"
        "qnn_npu" -> "QNN/NPU"
        "mnn_cpu" -> "MNN CPU"
        "upscaler_bin" -> "upscaler"
        "litert_npu" -> "LiteRT NPU"
        "bin" -> "binario"
        "" -> "sistema"
        else -> format
    }

    fun sizeLabel(bytes: Long): String {
        if (bytes <= 0L) return "tamanho no app"
        val gb = bytes / (1024.0 * 1024.0 * 1024.0)
        val mb = bytes / (1024.0 * 1024.0)
        return if (gb >= 1.0) {
            String.format(Locale.US, "%.2f GB", gb)
        } else {
            String.format(Locale.US, "%.0f MB", mb)
        }
    }

    fun ramLabel(model: HubModel): String {
        if (model.ramMinGb <= 0) return "RAM no app"
        return if (model.ramRecGb > model.ramMinGb) {
            "${model.ramMinGb}-${model.ramRecGb} GB RAM"
        } else {
            "${model.ramMinGb} GB RAM"
        }
    }

    fun fileFromUrl(url: String): String {
        val path = url.substringBefore('?').substringBefore('#')
        val name = path.substringAfterLast('/')
        val clean = name.replace(Regex("[^A-Za-z0-9._-]"), "_")
        return if (clean.isBlank() || !clean.contains('.')) "modelo.bin" else clean
    }
}
