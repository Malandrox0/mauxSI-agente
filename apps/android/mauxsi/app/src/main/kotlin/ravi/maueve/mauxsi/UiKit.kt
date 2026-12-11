package ravi.maueve.mauxsi

import android.app.Activity
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.SystemClock
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.CheckBox
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

fun withAlpha(color: Int, alpha: Int): Int =
    (color and 0x00FFFFFF) or (alpha.coerceIn(0, 255) shl 24)

/** ScrollView com altura maxima, usada dentro dos dialogos. */
class MaxHeightScrollView(context: Context) : ScrollView(context) {
    var maxHeight: Int = Int.MAX_VALUE

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val capped = MeasureSpec.makeMeasureSpec(maxHeight, MeasureSpec.AT_MOST)
        super.onMeasure(widthMeasureSpec, capped)
    }
}

/**
 * ScrollView que segura o topo por um instante ao abrir o painel.
 * Sem isso, o Android as vezes foca o primeiro EditText e rola a tela
 * para ele no primeiro layout, escondendo o titulo da aba.
 */
class TopPinnedScrollView(context: Context) : ScrollView(context) {
    private val createdAt = SystemClock.uptimeMillis()

    /** Quando >= 0, o proximo layout restaura esta posicao em vez de fixar o topo. */
    var restoreY: Int = -1
    var autoPin: Boolean = true

    override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) {
        super.onLayout(changed, l, t, r, b)
        if (restoreY >= 0) {
            scrollTo(0, restoreY)
            restoreY = -1
            autoPin = false
            return
        }
        if (autoPin && SystemClock.uptimeMillis() - createdAt < 1200 && scrollY != 0) {
            scrollTo(0, 0)
        }
    }
}

/**
 * Pequeno kit visual: cartoes, botoes, textos e campos no estilo do tema.
 * Sem AppCompat e sem bibliotecas externas.
 */
class Ui(private val activity: Activity, val theme: ThemeSpec) {

    private val density: Float = activity.resources.displayMetrics.density

    fun dp(value: Float): Int = Math.round(value * density)

    fun dp(value: Int): Int = dp(value.toFloat())

    // --- formas ----------------------------------------------------------
    fun rounded(fill: Int, radius: Float = theme.corner, stroke: Int = 0, strokeWidth: Float = 1f): GradientDrawable {
        val drawable = GradientDrawable()
        drawable.shape = GradientDrawable.RECTANGLE
        drawable.cornerRadius = dp(radius).toFloat()
        drawable.setColor(fill)
        if (stroke != 0) drawable.setStroke(dp(strokeWidth), stroke)
        return drawable
    }

    fun roundedTop(fill: Int, radius: Float = theme.corner): GradientDrawable {
        val drawable = GradientDrawable()
        drawable.shape = GradientDrawable.RECTANGLE
        val r = dp(radius).toFloat()
        drawable.cornerRadii = floatArrayOf(r, r, r, r, 0f, 0f, 0f, 0f)
        drawable.setColor(fill)
        return drawable
    }

    fun gradient(radius: Float = theme.corner, from: Int = theme.colorA, to: Int = theme.colorB): GradientDrawable {
        val drawable = GradientDrawable(
            GradientDrawable.Orientation.TL_BR,
            intArrayOf(from, to)
        )
        drawable.cornerRadius = dp(radius).toFloat()
        return drawable
    }

    // --- textos ----------------------------------------------------------
    fun text(
        value: String,
        size: Float = 14f,
        color: Int = theme.text,
        bold: Boolean = false,
        mono: Boolean = false,
        selectable: Boolean = false
    ): TextView {
        val view = TextView(activity)
        view.text = value
        view.setTextColor(color)
        view.textSize = size
        view.setLineSpacing(0f, 1.14f)
        view.typeface = when {
            mono -> Typeface.MONOSPACE
            bold -> Typeface.create("sans-serif-medium", Typeface.NORMAL)
            else -> Typeface.create("sans-serif", Typeface.NORMAL)
        }
        view.isSelected = selectable
        if (selectable) view.setTextIsSelectable(true)
        return view
    }

    fun title(value: String): TextView =
        text(value, 26f, theme.text, bold = false).apply {
            typeface = Typeface.create("sans-serif-light", Typeface.NORMAL)
        }

    fun section(value: String): TextView =
        text(value, 15f, theme.text, bold = true)

    fun caption(value: String, color: Int = theme.muted): TextView =
        text(value, 12f, color)

    fun body(value: String): TextView =
        text(value, 13.5f, theme.muted)

    // --- blocos ----------------------------------------------------------
    fun card(padding: Float = 18f): LinearLayout {
        val box = LinearLayout(activity)
        box.orientation = LinearLayout.VERTICAL
        box.background = rounded(withAlpha(theme.surface, 236), theme.corner, withAlpha(theme.colorA, 58))
        box.setPadding(dp(padding), dp(padding), dp(padding), dp(padding))
        val params = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        params.bottomMargin = dp(14)
        box.layoutParams = params
        return box
    }

    fun row(): LinearLayout {
        val row = LinearLayout(activity)
        row.orientation = LinearLayout.HORIZONTAL
        row.gravity = Gravity.CENTER_VERTICAL
        return row
    }

    fun spacer(heightDp: Int): View {
        val view = View(activity)
        view.layoutParams = LinearLayout.LayoutParams(1, dp(heightDp))
        return view
    }

    fun divider(): View {
        val view = View(activity)
        val params = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            Math.max(1, dp(1))
        )
        params.topMargin = dp(10)
        params.bottomMargin = dp(10)
        view.layoutParams = params
        view.setBackgroundColor(withAlpha(theme.muted, 40))
        return view
    }

    fun labelValue(label: String, value: String): View {
        val row = row()
        row.setPadding(0, dp(5), 0, dp(5))
        row.addView(text(label, 12.5f, theme.muted))
        row.addView(View(activity), LinearLayout.LayoutParams(0, 1, 1f))
        row.addView(text(value, 12.5f, theme.text, bold = true))
        return row
    }

    // --- botoes ----------------------------------------------------------
    fun primaryButton(label: String, onClick: () -> Unit): TextView {
        val view = text(label, 13.5f, theme.onAccent(), bold = true)
        view.gravity = Gravity.CENTER
        view.setPadding(dp(16), dp(11), dp(16), dp(11))
        view.background = gradient(15f)
        view.setShadowLayer(dp(3).toFloat(), 0f, dp(1).toFloat(), 0x66000000)
        view.isClickable = true
        view.isFocusable = true
        view.setOnClickListener { onClick() }
        return view
    }

    fun ghostButton(label: String, onClick: () -> Unit): TextView {
        val view = text(label, 13.5f, theme.text, bold = true)
        view.gravity = Gravity.CENTER
        view.setPadding(dp(16), dp(11), dp(16), dp(11))
        view.background = rounded(withAlpha(theme.surface, 210), 15f, withAlpha(theme.colorB, 90))
        view.isClickable = true
        view.isFocusable = true
        view.setOnClickListener { onClick() }
        return view
    }

    fun dangerButton(label: String, onClick: () -> Unit): TextView {
        val view = text(label, 13.5f, theme.danger, bold = true)
        view.gravity = Gravity.CENTER
        view.setPadding(dp(16), dp(11), dp(16), dp(11))
        view.background = rounded(withAlpha(theme.surface, 200), 15f, withAlpha(theme.danger, 130))
        view.isClickable = true
        view.isFocusable = true
        view.setOnClickListener { onClick() }
        return view
    }

    fun buttonRow(vararg buttons: View): LinearLayout {
        val row = row()
        buttons.forEachIndexed { index, button ->
            val params = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
            if (index > 0) params.marginStart = dp(8)
            row.addView(button, params)
        }
        return row
    }

    fun chip(label: String, selected: Boolean, onClick: () -> Unit): TextView {
        val view = text(label, 12.5f, if (selected) Color.WHITE else theme.muted, bold = selected)
        view.gravity = Gravity.CENTER
        view.setPadding(dp(13), dp(8), dp(13), dp(8))
        view.background = if (selected) {
            gradient(999f)
        } else {
            rounded(withAlpha(theme.surface, 190), 999f, withAlpha(theme.muted, 70))
        }
        view.isClickable = true
        view.setOnClickListener { onClick() }
        return view
    }

    fun badge(label: String, color: Int): TextView {
        val view = text(label, 10f, color, bold = true)
        view.gravity = Gravity.CENTER
        view.setPadding(dp(8), dp(3), dp(8), dp(3))
        view.background = rounded(withAlpha(color, 40), 999f, withAlpha(color, 120))
        return view
    }

    fun checkBox(label: String, checked: Boolean, onChange: (Boolean) -> Unit): CheckBox {
        val box = CheckBox(activity)
        box.text = label
        box.setTextColor(theme.text)
        box.textSize = 12.5f
        box.isChecked = checked
        box.buttonTintList = ColorStateList(
            arrayOf(intArrayOf(android.R.attr.state_checked), intArrayOf()),
            intArrayOf(theme.colorB, theme.muted)
        )
        box.setPadding(0, 0, 0, 0)
        box.setOnCheckedChangeListener { _, value -> onChange(value) }
        return box
    }

    // --- campos ----------------------------------------------------------
    fun editText(
        hint: String,
        initial: String = "",
        password: Boolean = false,
        multiline: Boolean = false,
        mono: Boolean = false,
        uri: Boolean = false
    ): EditText {
        val view = EditText(activity)
        view.hint = hint
        if (initial.isNotEmpty()) view.setText(initial)
        view.setTextColor(theme.text)
        view.setHintTextColor(theme.muted)
        view.textSize = 14.5f
        view.background = rounded(withAlpha(theme.surface, 225), 13f, withAlpha(theme.colorB, 55))
        view.setPadding(dp(13), dp(11), dp(13), dp(11))
        view.inputType = when {
            password -> InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            multiline -> InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            uri -> InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            else -> InputType.TYPE_CLASS_TEXT
        }
        view.isSingleLine = !multiline
        if (multiline) {
            view.minLines = 3
            view.maxLines = 8
        }
        if (mono) view.typeface = Typeface.MONOSPACE
        return view
    }

    fun iconButton(
        resId: Int,
        tint: Int,
        sizeDp: Float = 44f,
        filled: Boolean = false,
        onClick: () -> Unit
    ): ImageView {
        val view = ImageView(activity)
        view.setImageResource(resId)
        view.setColorFilter(if (filled) theme.onAccent() else tint)
        view.scaleType = ImageView.ScaleType.CENTER_INSIDE
        val size = dp(sizeDp)
        val pad = dp(sizeDp * 0.27f)
        view.setPadding(pad, pad, pad, pad)
        view.background = if (filled) {
            gradient(sizeDp / 2f)
        } else {
            rounded(withAlpha(theme.surface, 210), sizeDp / 2f, withAlpha(theme.colorB, 90))
        }
        view.isClickable = true
        view.isFocusable = true
        view.setOnClickListener { onClick() }
        view.layoutParams = LinearLayout.LayoutParams(size, size)
        return view
    }

    // --- paineis ---------------------------------------------------------
    fun scrollPanel(): Pair<ScrollView, LinearLayout> {
        val scroll = TopPinnedScrollView(activity)
        scroll.tag = "mauxsi-scroll"
        scroll.isFillViewport = false
        scroll.clipToPadding = false
        scroll.overScrollMode = View.OVER_SCROLL_NEVER
        val column = LinearLayout(activity)
        column.orientation = LinearLayout.VERTICAL
        column.setPadding(dp(18), dp(8), dp(18), dp(28))
        scroll.addView(
            column,
            ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )
        scroll.layoutParams = ViewGroup.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.MATCH_PARENT
        )
        return Pair(scroll, column)
    }

    fun fullWidth(view: View, topMarginDp: Float = 0f): View {
        val params = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        params.topMargin = dp(topMarginDp)
        view.layoutParams = params
        return view
    }
}
