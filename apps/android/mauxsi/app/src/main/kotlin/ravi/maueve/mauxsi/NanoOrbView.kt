package ravi.maueve.mauxsi

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.SweepGradient
import android.os.SystemClock
import android.view.View
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/**
 * A esfera Nano do mauxSI - a estrela do app.
 *
 * Esfera 3D com brilho interno, glow forte, 3 aneis girando em velocidades
 * diferentes, 12 eletrons com rastro e 120 particulas cintilantes. As cores
 * sao um gradiente colorido que se move (verde -> agua -> ciano -> azul ->
 * violeta -> rosa girando devagar), nao duas cores chapadas.
 *
 * Ela responde ao estado real:
 *  - parada: respira devagar;
 *  - falando/streaming: pulsa forte, cresce, brilha mais e acelera;
 *  - sem provedor ou nucleo offline: fica fraca, cinza e quase parada;
 *  - modo de voz: ocupa mais espaco e acompanha a fala.
 *
 * Desenhada em Canvas, sem imagens. So anima enquanto esta anexada e
 * visivel. Nenhuma permissao nova e nada vai para log.
 */
class NanoOrbView(context: Context) : View(context) {

    private var theme: ThemeSpec = ThemeSpec.NANO
    private var target = IDLE
    private var level = IDLE
    private var phase = 0f
    private var lastFrame = 0L
    private var running = false

    /** Quando false (sem provedor ou nucleo offline) a esfera fica cinza. */
    private var powered = true
    private var voice = false
    private var compact = false

    private val density = resources.displayMetrics.density

    private val glowPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val spherePaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val shadePaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val corePaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val ringPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val sparkPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val trailPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val oval = RectF()

    // Gradientes construidos uma vez e animados por matriz (sem alocar por frame).
    private val radialMatrix = Matrix()
    private val spinMatrix = Matrix()
    private var cachedPowered = true
    private var cachedCx = Float.NaN
    private var cachedCy = Float.NaN
    private var orbCx = 0f
    private var orbCy = 0f

    private var sphereSweep: SweepGradient? = null
    private var borderSweep: SweepGradient? = null
    private var sphereShade: RadialGradient? = null
    private var glowShader: RadialGradient? = null
    private var coreShader: RadialGradient? = null

    fun setTheme(value: ThemeSpec) {
        theme = value
        invalidate()
    }

    /**
     * Liga/desliga o "vigor". Sem provedor ou com o nucleo offline, a esfera
     * fica fraca e acinzentada para o problema aparecer na hora.
     */
    fun setPowered(on: Boolean) {
        if (powered == on) return
        powered = on
        invalidate()
    }

    /** Hero da tela inicial: esfera menor para caber no cartao sem cortar o glow. */
    fun setCompact(on: Boolean) {
        if (compact == on) return
        compact = on
        invalidate()
    }

    /** Modo de voz: a esfera cresce e ocupa mais espaco. */
    fun setVoiceMode(on: Boolean) {
        if (voice == on) return
        voice = on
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

        // Sem vigor: quase parada e sem brilho.
        val vigor = if (powered) 1f else 0.22f
        phase += dt * (0.55f + level * 4.6f) * vigor

        orbCx = w * 0.5f
        orbCy = h * (if (voice) 0.50f else 0.47f)
        val scale = (if (voice) 1.24f else 1f)
        val base = min(w, h) * (if (compact) 0.30f else 0.40f) * scale
        val breath = 0.94f + 0.055f * sin(phase * 1.5f)
        val radius = base * (breath + 0.20f * level) * (if (powered) 1f else 0.92f)

        ensureShaders()

        drawGlow(canvas, radius)
        drawSphere(canvas, radius)
        drawRings(canvas, radius)
        drawElectrons(canvas, radius)
        drawSparks(canvas, radius)

        if (running) postInvalidateOnAnimation()
    }

    // ------------------------------------------------------------------
    // Cores: gradiente colorido animado, nunca duas cores chapadas
    // ------------------------------------------------------------------

    private fun paletteColor(index: Int, alpha: Int): Int {
        val base = PALETTE[((index % PALETTE.size) + PALETTE.size) % PALETTE.size]
        return withAlpha(if (powered) base else desaturate(base), alpha)
    }

    private fun desaturate(color: Int): Int {
        val lum = (0.299f * Color.red(color) + 0.587f * Color.green(color) +
            0.114f * Color.blue(color)).toInt().coerceIn(0, 255)
        val grey = (lum * 0.82f).toInt().coerceIn(0, 255)
        val blue = (grey * 1.06f).toInt().coerceIn(0, 255)
        return Color.rgb(grey, grey, blue)
    }

    /** Uma cor da paleta, ja cinza quando a esfera perdeu o vigor. */
    private fun tone(index: Int): Int =
        if (powered) PALETTE[index] else desaturate(PALETTE[index])

    /** Cores do arco-iris Nano: verde -> agua -> ciano -> azul -> violeta -> rosa. */
    private fun gradientColors(): IntArray {
        val out = IntArray(PALETTE.size + 1)
        for (i in PALETTE.indices) {
            out[i] = tone(i)
        }
        out[PALETTE.size] = out[0]
        return out
    }

    private fun gradientPositions(): FloatArray =
        FloatArray(PALETTE.size + 1) { i -> i.toFloat() / PALETTE.size }

    private fun ensureShaders() {
        if (cachedPowered == powered && abs(orbCx - cachedCx) < 0.5f &&
            abs(orbCy - cachedCy) < 0.5f
        ) return
        cachedPowered = powered
        cachedCx = orbCx
        cachedCy = orbCy

        sphereSweep = SweepGradient(orbCx, orbCy, gradientColors(), gradientPositions())
        borderSweep = SweepGradient(orbCx, orbCy, gradientColors(), gradientPositions())

        sphereShade = RadialGradient(
            orbCx, orbCy, UNIT,
            intArrayOf(
                withAlpha(Color.BLACK, 0),
                withAlpha(Color.BLACK, 38),
                withAlpha(Color.BLACK, if (powered) 150 else 190)
            ),
            floatArrayOf(0.18f, 0.62f, 1f),
            Shader.TileMode.CLAMP
        )

        glowShader = RadialGradient(
            orbCx, orbCy, UNIT,
            intArrayOf(
                withAlpha(tone(2), 150),
                withAlpha(tone(4), 110),
                withAlpha(tone(5), 60),
                Color.TRANSPARENT
            ),
            floatArrayOf(0f, 0.42f, 0.72f, 1f),
            Shader.TileMode.CLAMP
        )

        // Nucleo deslocado para cima/esquerda, no espaco de UNIT = 100.
        coreShader = RadialGradient(
            orbCx - UNIT * 0.26f, orbCy - UNIT * 0.30f, UNIT * 0.72f,
            intArrayOf(
                withAlpha(Color.WHITE, if (powered) 210 else 150),
                withAlpha(tone(1), 150),
                Color.TRANSPARENT
            ),
            floatArrayOf(0f, 0.45f, 1f),
            Shader.TileMode.CLAMP
        )
    }

    /** Escala um shader construido em UNIT=100 para o raio atual. */
    private fun scaleShader(paint: Paint, radius: Float) {
        radialMatrix.setScale(radius / UNIT, radius / UNIT, orbCx, orbCy)
        paint.shader?.setLocalMatrix(radialMatrix)
    }

    // ------------------------------------------------------------------
    // Desenho
    // ------------------------------------------------------------------

    private fun drawGlow(canvas: Canvas, radius: Float) {
        val spread = if (compact) 1.78f else 2.15f
        val r = radius * (spread + 0.5f * level)
        scaleShader(glowPaint, r)
        glowPaint.alpha = (150 + 85 * level).toInt().coerceIn(0, 255)
        canvas.drawCircle(orbCx, orbCy, r, glowPaint)
        glowPaint.alpha = 255
    }

    private fun drawSphere(canvas: Canvas, radius: Float) {
        val r = radius * 0.93f

        // Gradiente colorido girando devagar: a cor "anda" pela esfera.
        spherePaint.shader = sphereSweep
        spinMatrix.setRotate(phase * 24f, orbCx, orbCy)
        sphereSweep?.setLocalMatrix(spinMatrix)
        spherePaint.alpha = if (powered) 255 else 210
        canvas.drawCircle(orbCx, orbCy, r, spherePaint)

        // Sombreamento radial (volume 3D).
        shadePaint.shader = sphereShade
        scaleShader(shadePaint, r)
        canvas.drawCircle(orbCx, orbCy, r, shadePaint)

        // Nucleo com brilho interno.
        corePaint.shader = coreShader
        scaleShader(corePaint, r)
        corePaint.alpha = (170 + 70 * level).toInt().coerceIn(0, 255)
        canvas.drawCircle(orbCx, orbCy, r, corePaint)
        corePaint.alpha = 255

        // Reflexo especular (dá volume).
        sparkPaint.color = withAlpha(Color.WHITE, (120 + 90 * level).toInt().coerceIn(0, 255))
        canvas.drawCircle(orbCx - r * 0.35f, orbCy - r * 0.40f, r * 0.105f, sparkPaint)
        sparkPaint.color = withAlpha(Color.WHITE, (60 + 50 * level).toInt().coerceIn(0, 255))
        canvas.drawCircle(orbCx - r * 0.26f, orbCy - r * 0.50f, r * 0.048f, sparkPaint)

        // Aro de luz na borda, colorido e girando ao contrario.
        ringPaint.strokeWidth = 1.6f * density
        ringPaint.shader = borderSweep
        spinMatrix.setRotate(-phase * 16f, orbCx, orbCy)
        ringPaint.shader?.setLocalMatrix(spinMatrix)
        ringPaint.alpha = (150 + 90 * level).toInt().coerceIn(0, 255)
        canvas.drawCircle(orbCx, orbCy, r * 1.005f, ringPaint)
        ringPaint.shader = null
        ringPaint.alpha = 255
    }

    private fun drawRings(canvas: Canvas, radius: Float) {
        for (i in 0 until 3) {
            val tilt = 0.30f + i * 0.17f
            val rx = radius * (1.18f + i * 0.22f)
            val ry = rx * tilt
            ringPaint.strokeWidth = (1.3f + 0.8f * level) * density
            ringPaint.color = paletteColor(
                i + (phase * 0.55f).toInt(),
                (95 + 110 * level).toInt().coerceIn(0, 255)
            )
            canvas.save()
            // Velocidades diferentes por anel, sentidos alternados.
            val spin = phase * (if (i % 2 == 0) 20f + i * 10f else -(24f + i * 9f))
            canvas.rotate(spin + i * 58f, orbCx, orbCy)
            oval.set(orbCx - rx, orbCy - ry, orbCx + rx, orbCy + ry)
            canvas.drawOval(oval, ringPaint)
            canvas.restore()
        }

        // Arco de varredura colorido.
        ringPaint.strokeWidth = 2.8f * density
        ringPaint.color = paletteColor(
            (phase * 1.2f).toInt(),
            (140 + 100 * level).toInt().coerceIn(0, 255)
        )
        canvas.save()
        canvas.rotate(phase * 62f, orbCx, orbCy)
        oval.set(
            orbCx - radius * 1.02f, orbCy - radius * 1.02f,
            orbCx + radius * 1.02f, orbCy + radius * 1.02f
        )
        canvas.drawArc(oval, 0f, 58f, false, ringPaint)
        canvas.restore()
    }

    private fun drawElectrons(canvas: Canvas, radius: Float) {
        // 12 eletrons, 4 por anel, cada um com rastro.
        for (i in 0 until 12) {
            val lane = i % 3
            val speed = 0.95f + lane * 0.38f
            val angle = phase * speed + i * 0.5235988f
            val rx = radius * (1.18f + lane * 0.22f)
            val ry = rx * (0.30f + lane * 0.17f)
            val trail = 6
            val trailSpan = 0.11f + 0.10f * level
            for (k in trail downTo 1) {
                val a = angle - k * trailSpan
                val x = orbCx + cos(a) * rx
                val y = orbCy + sin(a) * ry
                val falloff = 1f - k.toFloat() / (trail + 1)
                trailPaint.color = paletteColor(
                    i + (phase * 0.8f).toInt(),
                    (40 + 150 * level * falloff).toInt().coerceIn(0, 255)
                )
                canvas.drawCircle(x, y, (1.9f - 0.2f * k) * density, trailPaint)
            }
            val x = orbCx + cos(angle) * rx
            val y = orbCy + sin(angle) * ry
            sparkPaint.color = paletteColor(i + (phase * 0.8f).toInt(), (170 + 85 * level).toInt().coerceIn(0, 255))
            canvas.drawCircle(x, y, (2.4f + level * 1.4f) * density, sparkPaint)
        }
    }

    private fun drawSparks(canvas: Canvas, radius: Float) {
        val count = 120
        for (i in 0 until count) {
            val lane = i % 4
            val speed = 0.5f + lane * 0.18f
            val angle = phase * speed + i * 2.3999632f
            val rx = radius * (1.10f + lane * 0.17f)
            val ry = rx * (0.33f + lane * 0.16f)
            val x = orbCx + cos(angle) * rx
            val y = orbCy + sin(angle) * ry
            val twinkle = 0.5f + 0.5f * sin(angle * 3f + i)
            val base = if (powered) 55f + 150f * level * (0.35f + twinkle) else 28f + 30f * twinkle
            sparkPaint.color = paletteColor(i + (phase * 0.6f).toInt(), base.toInt().coerceIn(0, 255))
            val r = (1.0f + twinkle * 1.9f + level * 1.2f) * density
            canvas.drawCircle(x, y, r, sparkPaint)
        }
    }

    companion object {
        private const val IDLE = 0.34f

        /** Espaco de construcao dos gradientes; a matriz escala para o raio real. */
        private const val UNIT = 100f

        /**
         * Verde #00E676 -> agua -> ciano -> azul #2196FF -> violeta -> rosa.
         * A esfera e um gradiente colorido que gira; o tema nao troca as cores.
         */
        private val PALETTE = intArrayOf(
            Color.parseColor("#00E676"),
            Color.parseColor("#00E5C0"),
            Color.parseColor("#18C8FF"),
            Color.parseColor("#2196FF"),
            Color.parseColor("#7C4DFF"),
            Color.parseColor("#FF4D9D")
        )
    }
}
