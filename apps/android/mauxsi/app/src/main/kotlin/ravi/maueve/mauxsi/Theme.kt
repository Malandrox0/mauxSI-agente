package ravi.maueve.mauxsi

import android.content.Context
import android.graphics.Color
import org.json.JSONObject
import java.io.File
import java.util.Locale

/**
 * Tema do app. Tudo que a interface usa vem daqui: duas cores que se misturam,
 * fundo, superficie, textos e a intensidade/velocidade do movimento.
 *
 * Tema importado e DADO, nunca codigo: apenas cores, raio, gradiente e
 * velocidade, com limites. Nada de script.
 */
data class ThemeSpec(
    val id: String,
    val name: String,
    val background: Int,
    val surface: Int,
    val text: Int,
    val muted: Int,
    val colorA: Int,
    val colorB: Int,
    val danger: Int,
    val warning: Int,
    val corner: Float,
    val gradient: Float,
    val speed: Float,
    val builtIn: Boolean
) {

    fun isLight(): Boolean {
        val r = Color.red(background)
        val g = Color.green(background)
        val b = Color.blue(background)
        return (0.299 * r + 0.587 * g + 0.114 * b) > 150.0
    }

    /** Cor de texto legivel sobre o degradê A->B. */
    fun onAccent(): Int {
        val lumA = 0.299 * Color.red(colorA) + 0.587 * Color.green(colorA) + 0.114 * Color.blue(colorA)
        val lumB = 0.299 * Color.red(colorB) + 0.587 * Color.green(colorB) + 0.114 * Color.blue(colorB)
        return if ((lumA + lumB) / 2.0 > 168.0) Color.BLACK else Color.WHITE
    }

    fun toJson(): JSONObject {
        val json = JSONObject()
        json.put("name", name)
        json.put("background", hex(background))
        json.put("surface", hex(surface))
        json.put("text", hex(text))
        json.put("muted", hex(muted))
        json.put("colorA", hex(colorA))
        json.put("colorB", hex(colorB))
        json.put("danger", hex(danger))
        json.put("warning", hex(warning))
        json.put("corner", corner.toDouble())
        json.put("gradient", gradient.toDouble())
        json.put("speed", speed.toDouble())
        return json
    }

    companion object {
        fun hex(color: Int): String = String.format(Locale.US, "#%06X", color and 0xFFFFFF)

        private fun requireColor(json: JSONObject, key: String): Int {
            val raw = json.optString(key, "").trim()
            if (!raw.startsWith("#") || (raw.length != 7 && raw.length != 9)) {
                throw IllegalArgumentException("cor invalida em \"$key\" (use #RRGGBB)")
            }
            return try {
                Color.parseColor(raw)
            } catch (e: IllegalArgumentException) {
                throw IllegalArgumentException("cor invalida em \"$key\"")
            }
        }

        fun fromJson(json: JSONObject, id: String, builtIn: Boolean = false): ThemeSpec {
            val name = json.optString("name", "").trim()
            if (name.isEmpty()) throw IllegalArgumentException("o tema precisa de um nome")
            if (name.length > 60) throw IllegalArgumentException("nome do tema longo demais")
            val corner = json.optDouble("corner", 20.0).toFloat().coerceIn(4f, 40f)
            val gradient = json.optDouble("gradient", 0.9).toFloat().coerceIn(0f, 1f)
            val speed = json.optDouble("speed", 1.0).toFloat().coerceIn(0.2f, 2f)
            return ThemeSpec(
                id = id,
                name = name,
                background = requireColor(json, "background"),
                surface = requireColor(json, "surface"),
                text = requireColor(json, "text"),
                muted = requireColor(json, "muted"),
                colorA = requireColor(json, "colorA"),
                colorB = requireColor(json, "colorB"),
                danger = requireColor(json, "danger"),
                warning = requireColor(json, "warning"),
                corner = corner,
                gradient = gradient,
                speed = speed,
                builtIn = builtIn
            )
        }

        // Tema padrao do app, no estilo da esfera de nanotecnologia:
        // verde com azul se fundindo. Antes era violeta + verde-agua,
        // que nao era o que o Mauricio pediu. Ajuste Coiso, 09/12/2026.
        val NANO = ThemeSpec(
            id = "nano",
            name = "Nano",
            background = Color.parseColor("#04050E"),
            surface = Color.parseColor("#0A1024"),
            text = Color.parseColor("#EEF3FF"),
            muted = Color.parseColor("#8D9BC2"),
            colorA = Color.parseColor("#00E676"),
            colorB = Color.parseColor("#2196FF"),
            danger = Color.parseColor("#FF4D6D"),
            warning = Color.parseColor("#FFC24B"),
            corner = 22f,
            gradient = 1f,
            speed = 1.15f,
            builtIn = true
        )

        val AURORA = ThemeSpec(
            id = "aurora",
            name = "Aurora",
            background = Color.parseColor("#070B14"),
            surface = Color.parseColor("#111827"),
            text = Color.parseColor("#E8ECF8"),
            muted = Color.parseColor("#9AA6C4"),
            colorA = Color.parseColor("#6C5CE7"),
            colorB = Color.parseColor("#00E5C0"),
            danger = Color.parseColor("#FF5C7A"),
            warning = Color.parseColor("#FFB020"),
            corner = 20f,
            gradient = 0.9f,
            speed = 1f,
            builtIn = true
        )

        val NOITE = ThemeSpec(
            id = "noite",
            name = "Noite azul",
            background = Color.parseColor("#05070F"),
            surface = Color.parseColor("#0E1526"),
            text = Color.parseColor("#E6ECFF"),
            muted = Color.parseColor("#8FA0C8"),
            colorA = Color.parseColor("#3A7BFF"),
            colorB = Color.parseColor("#8B5CF6"),
            danger = Color.parseColor("#FF5C7A"),
            warning = Color.parseColor("#FFC24B"),
            corner = 18f,
            gradient = 0.85f,
            speed = 1.1f,
            builtIn = true
        )

        val PAPEL = ThemeSpec(
            id = "papel",
            name = "Papel suave",
            background = Color.parseColor("#F6F4EE"),
            surface = Color.parseColor("#FFFFFF"),
            text = Color.parseColor("#1A2233"),
            muted = Color.parseColor("#5B6478"),
            colorA = Color.parseColor("#6C5CE7"),
            colorB = Color.parseColor("#00B894"),
            danger = Color.parseColor("#D6304A"),
            warning = Color.parseColor("#B7791F"),
            corner = 20f,
            gradient = 0.55f,
            speed = 0.8f,
            builtIn = true
        )

        val CONTRASTE = ThemeSpec(
            id = "contraste",
            name = "Alto contraste",
            background = Color.parseColor("#000000"),
            surface = Color.parseColor("#101010"),
            text = Color.parseColor("#FFFFFF"),
            muted = Color.parseColor("#C9C9C9"),
            colorA = Color.parseColor("#FFD400"),
            colorB = Color.parseColor("#00E5FF"),
            danger = Color.parseColor("#FF3B3B"),
            warning = Color.parseColor("#FFD400"),
            corner = 10f,
            gradient = 0.7f,
            speed = 0.5f,
            builtIn = true
        )

        val BUILT_INS: List<ThemeSpec> = listOf(NANO, AURORA, NOITE, PAPEL, CONTRASTE)

        fun slugify(name: String): String {
            val base = name.lowercase(Locale.ROOT)
                .replace(Regex("[^a-z0-9]+"), "-")
                .trim('-')
            val cut = if (base.length > 40) base.substring(0, 40).trim('-') else base
            return if (cut.isEmpty()) "tema" else cut
        }
    }
}

/**
 * Temas embutidos + temas importados (pasta privada `files/themes`).
 * A comunidade compartilha um JSON; o app valida antes de salvar e nunca
 * executa nada que venha de fora.
 */
class ThemeStore(private val context: Context) {

    companion object {
        private const val KEY_THEME = "theme_id"
    }

    private val prefs = context.getSharedPreferences("mauxsi", Context.MODE_PRIVATE)
    private val dir = File(context.filesDir, "themes")

    fun imported(): List<ThemeSpec> {
        if (!dir.isDirectory) return emptyList()
        val files = dir.listFiles() ?: return emptyList()
        return files.filter { it.isFile && it.name.endsWith(".json") }
            .sortedBy { it.name.lowercase(Locale.ROOT) }
            .mapNotNull { file ->
                try {
                    ThemeSpec.fromJson(
                        JSONObject(file.readText()),
                        "tema-" + file.nameWithoutExtension,
                        builtIn = false
                    )
                } catch (e: Exception) {
                    null
                }
            }
    }

    fun all(): List<ThemeSpec> = ThemeSpec.BUILT_INS + imported()

    fun current(): ThemeSpec {
        val id = prefs.getString(KEY_THEME, null) ?: return ThemeSpec.NANO
        return all().firstOrNull { it.id == id } ?: ThemeSpec.NANO
    }

    fun setCurrent(theme: ThemeSpec) {
        prefs.edit().putString(KEY_THEME, theme.id).apply()
    }

    /** Valida e salva um tema vindo de fora. Devolve o tema pronto para previa. */
    fun importJson(text: String): ThemeSpec {
        val json = JSONObject(text)
        val probe = ThemeSpec.fromJson(json, "tema-novo", builtIn = false)
        val id = "tema-" + ThemeSpec.slugify(probe.name)
        val spec = probe.copy(id = id)
        dir.mkdirs()
        File(dir, id + ".json").writeText(spec.toJson().toString(2))
        return spec
    }

    fun remove(theme: ThemeSpec): Boolean {
        if (theme.builtIn) return false
        val file = File(dir, theme.id + ".json")
        val removed = file.exists() && file.delete()
        if (prefs.getString(KEY_THEME, null) == theme.id) {
            prefs.edit().remove(KEY_THEME).apply()
        }
        return removed
    }
}
