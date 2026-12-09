package ravi.maueve.mauxsi

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Shader
import android.view.View
import android.view.animation.LinearInterpolator
import kotlin.math.sin

/**
 * Onda de voz: barras finas no degradê do tema. Reage quando o app esta
 * ouvindo ou falando; some quando fica inativa.
 *
 * Ajuste Coiso (09/12/2026): tema padrao era AURORA, diferente do tema
 * padrao do app, que e NANO. Unificado para NANO.
 */
class VoiceWaveView(context: Context) : View(context) {

    private var theme: ThemeSpec = ThemeSpec.NANO
    private val barPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private var animator: ValueAnimator? = null
    private var phase = 0f
    private var active = false
    private var strength = 0f

    init {
        barPaint.style = Paint.Style.STROKE
        barPaint.strokeCap = Paint.Cap.ROUND
    }

    fun setTheme(value: ThemeSpec) {
        theme = value
        invalidate()
    }

    fun startListening() {
        start(0.72f)
    }

    fun startSpeaking() {
        start(1f)
    }

    fun stop() {
        active = false
        animator?.cancel()
        animator = null
        strength = 0f
        invalidate()
    }

    private fun start(target: Float) {
        active = true
        strength = target
        visibility = View.VISIBLE
        if (animator != null) return
        val valueAnimator = ValueAnimator.ofFloat(0f, 1f)
        valueAnimator.duration = 1400
        valueAnimator.repeatCount = ValueAnimator.INFINITE
        valueAnimator.interpolator = LinearInterpolator()
        valueAnimator.addUpdateListener { animation ->
            phase = animation.animatedValue as Float
            invalidate()
        }
        valueAnimator.start()
        animator = valueAnimator
    }

    override fun onDetachedFromWindow() {
        stop()
        super.onDetachedFromWindow()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        if (!active) return
        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 0f || h <= 0f) return

        barPaint.shader = LinearGradient(
            0f, 0f, w, 0f,
            theme.colorA, theme.colorB, Shader.TileMode.CLAMP
        )
        barPaint.strokeWidth = h * 0.14f

        val bars = 29
        val gap = w / (bars + 1f)
        val mid = h / 2f
        val angle = phase * 6.2831855f
        for (i in 0 until bars) {
            val wave = sin(angle + i * 0.52f)
            val envelope = sin((i + 1).toFloat() / (bars + 1f) * Math.PI).toFloat()
            val scale = (0.18f + 0.82f * ((wave + 1f) / 2f)) * envelope * strength
            val half = (h * 0.42f) * scale
            val x = gap * (i + 1)
            canvas.drawLine(x, mid - half, x, mid + half, barPaint)
        }
    }
}
