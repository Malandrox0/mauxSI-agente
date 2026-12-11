package ravi.maueve.mauxsi

import java.util.Locale

/**
 * Freio de repeticao para modelos pequenos (ex.: SmolLM2 135M).
 *
 * Modelo minusculo entra em laco quando a resposta fica longa: repete a
 * mesma frase ou a mesma linha ate o limite de tokens, e a resposta termina
 * cortada no meio (ex.: "- C"). Nao da para confiar so na amostragem: o
 * motor nativo tem pena de repeticao, mas o freio aqui e a ultima barreira.
 *
 * Regras aplicadas em [Stream]:
 *  - a mesma linha (>= 12 caracteres) nao pode aparecer 3 vezes;
 *  - a mesma frase (24/48/96 caracteres) nao pode aparecer 3 vezes seguidas;
 *  - uma janela de 48 caracteres repetida 3 vezes no fim tambem para;
 *  - a resposta inteira tem limite de [MAX_CHARS] caracteres.
 *
 * Ao parar, [trimmed] remove as linhas repetidas e a ultima linha cortada
 * no meio, para a bolha terminar numa frase completa.
 */
object RepetitionBrake {

    const val MAX_CHARS = 2600
    const val MAX_LINE_OCCURRENCES = 3

    private val SPACES = Regex("\\s+")

    class Stream(private val maxChars: Int = MAX_CHARS) {

        private val sb = StringBuilder()
        private var cutAt = -1

        /** True quando o freio entrou em acao. */
        val stopped: Boolean get() = cutAt >= 0

        /** Recebe um token; devolve true quando a geracao deve parar. */
        fun feed(token: String): Boolean {
            if (stopped) return true
            sb.append(token)
            val text = sb.toString()
            if (text.length >= maxChars) {
                cutAt = maxChars
                return true
            }
            val cut = findRepeatCut(text)
            if (cut >= 0) {
                cutAt = cut
                return true
            }
            return false
        }

        /** Texto final, ja sem a parte repetida/cortada. */
        fun trimmed(text: String = sb.toString()): String {
            val limit = if (cutAt in 0 until text.length) cutAt else text.length
            return tidy(text.substring(0, limit))
        }
    }

    private fun normalize(line: String): String =
        line.trim().lowercase(Locale.ROOT).replace(SPACES, " ")

    private fun findRepeatCut(text: String): Int {
        val starts = ArrayList<Int>()
        val lines = ArrayList<String>()
        var start = 0
        for (i in text.indices) {
            if (text[i] == '\n') {
                starts.add(start)
                lines.add(text.substring(start, i))
                start = i + 1
            }
        }
        if (text.endsWith("\n")) {
            starts.add(start)
            lines.add(text.substring(start))
        }

        // 1) mesma linha 3 vezes (nao importa se intercalada)
        val seen = HashMap<String, Int>()
        for (i in lines.indices) {
            val key = normalize(lines[i])
            if (key.length < 12) continue
            val count = (seen[key] ?: 0) + 1
            seen[key] = count
            if (count >= MAX_LINE_OCCURRENCES) return starts[i]
        }

        // 2) mesma frase curta (8..48 chars) colada 4 vezes, sem quebra de linha
        for (period in 8..48) {
            if (text.length < period * 4) continue
            val block = text.substring(text.length - period)
            if (block.none { it.isLetter() }) continue
            if (!text.endsWith(block + block + block + block)) continue
            var runStart = text.length - 4 * period
            while (runStart - period >= 0 && text.regionMatches(runStart - period, block, 0, period)) {
                runStart -= period
            }
            return runStart + period
        }

        // 3) mesma frase colada 3 vezes (sem quebra de linha)
        for (size in intArrayOf(24, 48, 96)) {
            if (text.length < size * 3) continue
            val window = text.substring(text.length - size)
            if (text.endsWith(window + window + window)) {
                return text.length - 2 * size
            }
        }

        // 4) janela de 48 caracteres repetida 3 vezes no fim do texto
        val windowSize = 48
        if (text.length >= windowSize * 3) {
            val window = text.substring(text.length - windowSize)
            val second = text.lastIndexOf(window, text.length - windowSize - 1)
            if (second > 0) {
                val first = text.lastIndexOf(window, second - 1)
                if (first > 0) return text.length - windowSize
            }
        }
        return -1
    }

    /**
     * Limpa o texto final: remove linhas repetidas e a ultima linha cortada
     * no meio (sem pontuacao final). Nunca toca em JSON de ferramenta fechado.
     */
    fun tidy(text: String): String {
        if (text.isEmpty()) return text
        val seen = HashSet<String>()
        val out = StringBuilder()
        for (line in text.split('\n')) {
            val key = normalize(line)
            val duplicate = key.length >= 12 && !seen.add(key)
            if (duplicate) continue
            out.append(line).append('\n')
        }
        var result = out.toString().trimEnd('\n')
        val lines = result.split('\n')
        if (lines.size >= 2) {
            val last = lines.last()
            val trimmed = last.trim()
            val closed = trimmed.endsWith("}") || trimmed.endsWith("]")
            val endsWell = trimmed.isNotEmpty() &&
                ".!?:;)]}\"'".indexOf(trimmed.last()) >= 0
            if (!closed && !endsWell && trimmed.length >= 2) {
                result = result.substring(0, result.length - last.length).trimEnd('\n')
            }
        }
        // Ultima linha unica cortada (sem quebra): corta no ultimo fim de
        // frase para nao terminar em "- C" nem em palavra pela metade.
        if (result.isNotEmpty() && ".!?:;)]}\"'".indexOf(result.last()) < 0) {
            var stop = -1
            for (i in result.indices) {
                if (".!?".indexOf(result[i]) >= 0) stop = i
            }
            if (stop >= 0) result = result.substring(0, stop + 1)
        }
        return result.trim()
    }
}
