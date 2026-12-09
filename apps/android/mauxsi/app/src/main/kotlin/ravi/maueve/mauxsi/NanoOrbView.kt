package ravi.maueve.mauxsi

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import android.os.SystemClock
import android.view.View
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/**
 * Orbe de "nanotecnologia" do Chat e do Operar: esfera cintilante,
 * aneis orbitais e particulas que respiram devagar e aceleram quando
 * o modelo esta escrevendo ou a voz esta falando.
 *
 * Desenhado em Canvas, sem imagens. Baixo consumo: so anima enquanto
 * esta anexado e visivel; as particulas sao calculadas por seno/cosseno.
 *
 * Reescrita visual Coiso (09/12/2026, branch coiso/orbe-nano):
 * o Mauricio achou a esfera fraca no video de 59s — quase lisa,
 * aneis e particulas quase invisiveis, apagada no repouso.
 * Mudancas: esfera maior (raio 0.30 -> 0.36 da tela), repouso mais
 * vivo (IDLE 0.32), 72 particulas cintilantes em vez de 26, eletrons
 * orbitando nos aneis, brilho e nucleo mais fortes, e reacao maior
 * quando fala/escreve. Mesma API de antes (pulse, setSpeaking,
 * relax, setTheme), nenhuma permissao nova.
 */
class NanoOrbView(context: Context) : View(context) {

    private var theme: ThemeSpec = ThemeSpec.NANO
    private var target = IDLE
    private var level = IDLE
    private var phase = 0f
    private var lastFrame = 0L
    private var running = false

    private val density = resources.displayMetrics.density

    private val glowPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val spherePaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val ringPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val sparkPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val corePaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val oval = RectF()

    fun setTheme(value: ThemeSpec) {
        theme = value
        invalidate()
    }

    /** Chama quando chega texto do modelo (streaming) ou a voz avanca. */
    fun pulse(strength: Float = 0.6f) {
        val safe = strength.coerceIn(0.2f, 1f)
        if (safe > target) target = safe
    }

    fun setSpeaking(on: Boolean) {
        target = if (on) 1f else IDLE
    }

    fun relax() {
        target = IDLE
    }

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        running = true
        lastFrame = 0L
        postInvalidateOnAnimation()
    }

    override fun onDetachedFromWindow() {
        running = false
        super.onDetachedFromWindow()
    }

    override fun onVisibilityChanged(changedView: View, visibility: Int) {
        super.onVisibilityChanged(changedView, visibility)
        if (visibility == VISIBLE && running) postInvalidateOnAnimation()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)

        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 0f || h <= 0f) return

        val now = SystemClock.uptimeMillis()
        var dt = if (lastFrame == 0L) 0.016f else (now - lastFrame) / 1000f
        lastFrame = now
        if (dt > 0.1f) dt = 0.1f

        // Aproxima o nivel do alvo e deixa o alvo decair de volta ao repouso.
        level += (target - level) * min(1f, dt * 4.2f)
        target += (IDLE - target) * min(1f, dt * 1.4f)
        phase += dt * (0.7f + level * 3.2f)

        val cx = w * 0.5f
        val cy = h * 0.46f
        val base = min(w, h) * 0.36f
        val radius = base * (0.94f + 0.05f * sin(phase * 1.6f) + 0.16f * level)

        drawGlow(canvas, cx, cy, radius)
        drawSphere(canvas, cx, cy, radius)
        drawRings(canvas, cx, cy, radius)
        drawElectrons(canvas, cx, cy, radius)
        drawSparks(canvas, cx, cy, radius)

        if (running) postInvalidateOnAnimation()
    }

    private fun drawGlow(canvas: Canvas, cx: Float, cy: Float, radius: Float) {
        val glowR = radius * (2.1f + 0.45f * level)
        val inner = withAlpha(theme.colorB, (90 + 110 * level).toInt().coerceIn(0, 255))
        glowPaint.shader = RadialGradient(
            cx, cy, glowR,
            intArrayOf(inner, withAlpha(theme.colorA, 40), Color.TRANSPARENT),
            floatArrayOf(0f, 0.55f, 1f),
            Shader.TileMode.CLAMP
        )
        canvas.drawCircle(cx, cy, glowR, glowPaint)
        glowPaint.shader = null
    }

    private fun drawSphere(canvas: Canvas, cx: Float, cy: Float, radius: Float) {
        val core = withAlpha(theme.colorB, (200 + 55 * level).toInt().coerceIn(0, 255))
        val edge = withAlpha(theme.colorA, 150)
        spherePaint.shader = RadialGradient(
            cx - radius * 0.22f, cy - radius * 0.28f, radius * 1.05f,
            intArrayOf(core, edge, withAlpha(theme.colorA, 0)),
            floatArrayOf(0f, 0.62f, 1f),
            Shader.TileMode.CLAMP
        )
        canvas.drawCircle(cx, cy, radius * 0.92f, spherePaint)
        spherePaint.shader = null

        // Brilho interno, para a esfera parecer 3D e nao um disco liso.
        corePaint.shader = RadialGradient(
            cx - radius * 0.30f, cy - radius * 0.36f, radius * 0.55f,
            intArrayOf(withAlpha(Color.WHITE, (120 + 80 * level).toInt().coerceIn(0, 255)), Color.TRANSPARENT),
            floatArrayOf(0f, 1f),
            Shader.TileMode.CLAMP
        )
        canvas.drawCircle(cx - radius * 0.22f, cy - radius * 0.28f, radius * 0.45f, corePaint)
        corePaint.shader = null

        ringPaint.strokeWidth = 1.2f * density
        ringPaint.color = withAlpha(theme.text, 70)
        canvas.drawCircle(cx, cy, radius * 0.93f, ringPaint)
    }

    private fun drawRings(canvas: Canvas, cx: Float, cy: Float, radius: Float) {
        for (i in 0 until 3) {
            val tilt = 0.32f + i * 0.16f
            val rx = radius * (1.16f + i * 0.20f)
            val ry = rx * tilt
            ringPaint.strokeWidth = (1.2f + 0.6f * level) * density
            ringPaint.color = withAlpha(
                if (i % 2 == 0) theme.colorB else theme.colorA,
                (70 + 70 * level).toInt().coerceIn(0, 255)
            )
            canvas.save()
            canvas.rotate(phase * (22f + i * 12f) + i * 55f, cx, cy)
            oval.set(cx - rx, cy - ry, cx + rx, cy + ry)
            canvas.drawOval(oval, ringPaint)
            canvas.restore()
        }

        // Arco de varredura, tipo scanner.
        ringPaint.strokeWidth = 2.6f * density
        ringPaint.color = withAlpha(theme.colorB, (110 + 110 * level).toInt().coerceIn(0, 255))
        canvas.save()
        canvas.rotate(phase * 60f, cx, cy)
        oval.set(cx - radius * 1.02f, cy - radius * 1.02f, cx + radius * 1.02f, cy + radius * 1.02f)
        canvas.drawArc(oval, 0f, 60f, false, ringPaint)
        canvas.restore()
    }

    private fun drawElectrons(canvas: Canvas, cx: Float, cy: Float, radius: Float) {
        // Pontos brilhantes orbitando nos aneis, como eletrons.
        for (i in 0 until 9) {
            val lane = i % 3
            val speed = 0.9f + lane * 0.35f
            val angle = phase * speed + i * 0.6981317f
            val rx = radius * (1.16f + lane * 0.20f)
            val ry = rx * (0.32f + lane * 0.16f)
            val x = cx + cos(angle) * rx
            val y = cy + sin(angle) * ry
            val alpha = (140 + 100 * level).toInt().coerceIn(0, 255)
            sparkPaint.color = withAlpha(if (i % 2 == 0) Color.WHITE else theme.colorB, alpha)
            canvas.drawCircle(x, y, (2.2f + level * 1.2f) * density, sparkPaint)
        }
    }

    private fun drawSparks(canvas: Canvas, cx: Float, cy: Float, radius: Float) {
        val count = 72
        for (i in 0 until count) {
            val lane = i % 3
            val speed = 0.55f + lane * 0.22f
            val angle = phase * speed + i * 2.3999632f
            val rx = radius * (1.12f + lane * 0.19f)
            val ry = rx * (0.34f + lane * 0.15f)
            val x = cx + cos(angle) * rx
            val y = cy + sin(angle) * ry
            val near = 0.5f + 0.5f * sin(angle * 2f)
            val alpha = (70 + 140 * level * (0.45f + near)).toInt().coerceIn(0, 255)
            sparkPaint.color = withAlpha(if (i % 2 == 0) theme.colorB else theme.text, alpha)
            val r = (1.1f + near * 1.8f + level * 1.1f) * density
            canvas.drawCircle(x, y, r, sparkPaint)
        }
    }

    companion object {
        private const val IDLE = 0.32f
    }
}
