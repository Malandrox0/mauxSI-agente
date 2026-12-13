package ravi.maueve.mauxsi

import android.content.Context
import android.content.SharedPreferences
import android.graphics.Color
import org.json.JSONObject

/**
 * Preset da Esfera Nano: modelo, paleta e ajustes da esfera de fumaca neon.
 *
 * O padrao aprovado pelo Mauricio no estudio da esfera e o que o app usa
 * ao abrir. Todas as outras opcoes do estudio ficam em Ajustes > Esfera, e
 * a escolha do usuario fica salva. O mesmo preset (JSON) serve para o app
 * do celular e para o do PC: cada um le o arquivo e desenha igual.
 *
 * Preset e DADO, nunca codigo: apenas nomes conhecidos e numeros com
 * limites. Nada de script.
 */
data class EsferaPreset(
    val modelo: String,
    val paleta: String,
    val velocidade: Float,
    val tamanho: Float,
    val brilho: Float,
    val cintilancia: Float,
    val fumaca: Float
) {
    fun toJson(): JSONObject {
        val json = JSONObject()
        json.put("nome", "Esfera Nano")
        json.put("versao", 1)
        json.put("modelo", modelo)
        json.put("paleta", paleta)
        json.put("cores", org.json.JSONArray(paletaAtual().cores.map { ThemeSpec.hex(it) }))
        json.put("matiz", paletaAtual().matiz.toDouble())
        json.put("velocidade", velocidade.toDouble())
        json.put("tamanho", tamanho.toDouble())
        json.put("brilho", brilho.toDouble())
        json.put("cintilancia", cintilancia.toDouble())
        json.put("fumaca", fumaca.toDouble())
        json.put("fundo", "#04050E")
        json.put("autor", "Maurício da Silva")
        return json
    }

    fun paletaAtual(): PaletaEsfera = PALETAS[paleta] ?: PALETAS.getValue(PADRAO.paleta)

    companion object {
        val MODELOS = listOf("Fumaça neon", "Fumaça + anéis", "Núcleo vivo", "Suave")

        /** Padrao aprovado pelo Mauricio no estudio, em 2026-12-12. */
        val PADRAO = EsferaPreset(
            modelo = "Fumaça + anéis",
            paleta = "Natureza",
            velocidade = 0.42f,
            tamanho = 0.71f,
            brilho = 0.2f,
            cintilancia = 3.0f,
            fumaca = 0.57f
        )

        fun fromJson(json: JSONObject): EsferaPreset {
            fun numero(chave: String, padrao: Float, min: Float, max: Float): Float {
                val v = json.optDouble(chave, padrao.toDouble()).toFloat()
                return if (v.isNaN()) padrao else v.coerceIn(min, max)
            }
            val modelo = json.optString("modelo", PADRAO.modelo)
            val paleta = json.optString("paleta", PADRAO.paleta)
            return EsferaPreset(
                modelo = if (modelo in MODELOS) modelo else PADRAO.modelo,
                paleta = if (PALETAS.containsKey(paleta)) paleta else PADRAO.paleta,
                velocidade = numero("velocidade", PADRAO.velocidade, 0f, 2f),
                tamanho = numero("tamanho", PADRAO.tamanho, 0.4f, 1.2f),
                brilho = numero("brilho", PADRAO.brilho, 0.2f, 2f),
                cintilancia = numero("cintilancia", PADRAO.cintilancia, 0f, 3f),
                fumaca = numero("fumaca", PADRAO.fumaca, 0.2f, 3f)
            )
        }
    }
}

/**
 * Paleta da esfera: deslocamento de matiz aplicado sobre o asset de fumaca
 * (que ja nasce nas cores do cabelo da referencia), saturacao e as cores
 * usadas nos aneis, eletrons, glitter e estrelinhas.
 */
data class PaletaEsfera(val matiz: Float, val saturacao: Float, val cores: IntArray)

val PALETAS: Map<String, PaletaEsfera> = linkedMapOf(
    "Cabelo MLBB" to PaletaEsfera(0f, 1.15f, cores(
        "#F5A8C9", "#FC82CE", "#C9A8E8", "#86C4EB", "#A8DCE8", "#8ED1CE", "#6ECA9B", "#FFF3B3")),
    "Nano verde-azul" to PaletaEsfera(95f, 1.5f, cores(
        "#00E676", "#00E5C0", "#2196FF", "#7C4DFF")),
    "Galáxia" to PaletaEsfera(-35f, 1.45f, cores(
        "#7C4DFF", "#448AFF", "#FF4081", "#E040FB", "#18FFFF")),
    "Fogo" to PaletaEsfera(-95f, 1.6f, cores(
        "#FFD54F", "#FF9800", "#FF5722", "#E91E63", "#9C27B0")),
    "Gelo" to PaletaEsfera(25f, 0.75f, cores(
        "#E0F7FA", "#80DEEA", "#4FC3F7", "#5C6BC0", "#B39DDB")),
    "Natureza" to PaletaEsfera(65f, 1.35f, cores(
        "#C0CA33", "#7CB342", "#26A69A", "#FDD835", "#8BC34A"))
)

private fun cores(vararg hex: String): IntArray =
    IntArray(hex.size) { Color.parseColor(hex[it]) }

/** Guarda a escolha do usuario; sem escolha, vale o padrao aprovado. */
class EsferaStore(context: Context) {
    private val prefs: SharedPreferences =
        context.getSharedPreferences("mauxsi_esfera", Context.MODE_PRIVATE)

    fun atual(): EsferaPreset {
        val texto = prefs.getString("preset", null) ?: return EsferaPreset.PADRAO
        return try {
            EsferaPreset.fromJson(JSONObject(texto))
        } catch (e: Exception) {
            EsferaPreset.PADRAO
        }
    }

    fun salvar(preset: EsferaPreset) {
        prefs.edit().putString("preset", preset.toJson().toString()).apply()
    }

    fun voltarAoPadrao(): EsferaPreset {
        prefs.edit().remove("preset").apply()
        return EsferaPreset.PADRAO
    }
}
