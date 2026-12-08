package ravi.maueve.mauxsi

import android.app.Activity
import android.graphics.Typeface
import android.text.SpannableString
import android.text.Spanned
import android.text.style.StyleSpan
import android.text.style.TypefaceSpan
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView

/**
 * Markdown minimo, sem biblioteca: titulos, negrito, codigo inline e blocos
 * de codigo. Links nao viram clique por seguranca (conteudo externo e dado).
 */
object MarkdownLite {

    fun render(activity: Activity, ui: Ui, theme: ThemeSpec, text: String): View {
        val column = LinearLayout(activity)
        column.orientation = LinearLayout.VERTICAL
        val normal = StringBuilder()

        fun flush() {
            val value = normal.toString().trim()
            normal.setLength(0)
            if (value.isEmpty()) return
            column.addView(block(activity, ui, theme, value))
        }

        val lines = text.replace("\r\n", "\n").split("\n")
        var i = 0
        while (i < lines.size) {
            val line = lines[i]
            val fence = line.trimStart()
            if (fence.startsWith("```")) {
                flush()
                val code = StringBuilder()
                i++
                while (i < lines.size && !lines[i].trimStart().startsWith("```")) {
                    code.append(lines[i]).append("\n")
                    i++
                }
                column.addView(codeBlock(activity, ui, theme, code.toString().trimEnd()))
                i++
                continue
            }
            val heading = when {
                line.startsWith("### ") -> 3
                line.startsWith("## ") -> 2
                line.startsWith("# ") -> 1
                else -> 0
            }
            if (heading > 0) {
                flush()
                val size = when (heading) {
                    1 -> 17f
                    2 -> 15.5f
                    else -> 14.5f
                }
                column.addView(
                    ui.text(line.substring(heading + 1).trim(), size, theme.text, bold = true)
                )
            } else {
                normal.append(line).append("\n")
            }
            i++
        }
        flush()
        if (column.childCount == 0) {
            column.addView(ui.text(text, 13.5f, theme.text, selectable = true))
        }
        return column
    }

    private fun block(activity: Activity, ui: Ui, theme: ThemeSpec, value: String): TextView {
        val view = ui.text("", 13.8f, theme.text, selectable = true)
        view.text = styled(value)
        view.setLineSpacing(0f, 1.15f)
        val params = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        params.topMargin = ui.dp(4)
        view.layoutParams = params
        return view
    }

    private fun codeBlock(activity: Activity, ui: Ui, theme: ThemeSpec, code: String): TextView {
        val view = ui.text(code.ifEmpty { " " }, 11.8f, theme.text, mono = true, selectable = true)
        view.setPadding(ui.dp(11), ui.dp(9), ui.dp(11), ui.dp(9))
        view.background = ui.rounded(withAlpha(theme.surface, 235), 12f, withAlpha(theme.colorB, 55))
        val params = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        params.topMargin = ui.dp(6)
        params.bottomMargin = ui.dp(2)
        view.layoutParams = params
        return view
    }

    private fun styled(value: String): SpannableString {
        val spannable = SpannableString(value)
        apply(spannable, Regex("\\*\\*([^*]+)\\*\\*"), true)
        apply(spannable, Regex("`([^`]+)`"), false)
        return spannable
    }

    private fun apply(spannable: SpannableString, regex: Regex, bold: Boolean) {
        for (match in regex.findAll(spannable)) {
            val start = match.range.first
            val end = match.range.last + 1
            val style = if (bold) {
                StyleSpan(Typeface.BOLD)
            } else {
                TypefaceSpan("monospace")
            }
            try {
                spannable.setSpan(style, start, end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            } catch (e: Exception) {
                // intervalo invalido: ignora
            }
        }
    }
}
