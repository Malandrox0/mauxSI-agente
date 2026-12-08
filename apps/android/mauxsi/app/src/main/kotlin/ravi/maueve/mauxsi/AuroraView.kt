package ravi.maueve.mauxsi

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RadialGradient
import android.graphics.Shader
import android.view.View
import android.view.animation.LinearInterpolator
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin

/**
 * Fundo "aurora": duas cores que respiram devagar e quase se misturam.
 * Desenhado com Canvas (sem video, sem imagem pesada) a ~30 fps, pausado
 * quando a tela nao esta visivel.
 */
class AuroraView(context: Context) : View(context) {

    private var theme: ThemeSpec = ThemeSpec.AURORA
    private val paintA = Paint(Paint.ANTI_ALIAS_FLAG)
    private val paintB = Paint(Paint.ANTI_ALIAS_FLAG)
    private val paintVeil = Paint(Paint.ANTI_ALIAS_FLAG)
    private val paintStar = Paint(Paint.ANTI_ALIAS_FLAG)
    private val paintBg = Paint()
    private val matrix = Matrix()

    private var shaderA: RadialGradient? = null
    private var shaderB: RadialGradient? = null
    private var veil: LinearGradient? = null
    private var animator: ValueAnimator? = null
    private var phase = 0f

    private var starX = FloatArray(0)
    private var starY = FloatArray(0)
    private var starR = FloatArray(0)
    private var starP = FloatArray(0)

    init {
        paintBg.isAntiAlias = false
    }

    fun setTheme(value: ThemeSpec) {
        theme = value
        rebuild()
        invalidate()
        restart()
    }

    private fun frac(value: Double): Float {
        val f = value - floor(value)
        return f.toFloat()
    }

    private fun seed(index: Int, salt: Double): Float =
        frac(sin(index * 127.1 + salt) * 43758.5453)

    private fun initStars() {
        val count = if (width <= 0 || height <= 0) 0 else 54
        starX = FloatArray(count)
        starY = FloatArray(count)
        starR = FloatArray(count)
        starP = FloatArray(count)
        for (i in 0 until count) {
            starX[i] = seed(i, 1.7) * width
            starY[i] = seed(i, 7.3) * height
            starR[i] = (0.6f + seed(i, 3.1) * 1.7f) * resources.displayMetrics.density
            starP[i] = seed(i, 5.9) * 6.2831855f
        }
    }

    private fun rebuild() {
        if (width <= 0 || height <= 0) return
        val radius = max(width, height).toFloat() * 1.05f
        val baseAlpha = (if (theme.isLight()) 82f else 124f) * theme.gradient
        val alpha = (baseAlpha.toInt().coerceIn(0, 255)) shl 24
        val a = (theme.colorA and 0x00FFFFFF) or alpha
        val b = (theme.colorB and 0x00FFFFFF) or alpha
        shaderA = RadialGradient(
            0f, 0f, radius,
            intArrayOf(a, 0x00000000),
            floatArrayOf(0f, 1f),
            Shader.TileMode.CLAMP
        )
        shaderB = RadialGradient(
            0f, 0f, radius * 0.92f,
            intArrayOf(b, 0x00000000),
            floatArrayOf(0f, 1f),
            Shader.TileMode.CLAMP
        )
        val veilAlpha = if (theme.isLight()) 20 else 24
        val va = (theme.colorA and 0x00FFFFFF) or (veilAlpha shl 24)
        val vb = (theme.colorB and 0x00FFFFFF) or (veilAlpha shl 24)
        veil = LinearGradient(
            0f, 0f, width.toFloat(), height.toFloat(),
            intArrayOf(va, 0x00000000, vb),
            floatArrayOf(0f, 0.55f, 1f),
            Shader.TileMode.CLAMP
        )
    }

    private fun start() {
        if (animator != null || width <= 0) return
        val duration = (26000f / theme.speed).toLong().coerceAtLeast(7000L)
        val valueAnimator = ValueAnimator.ofFloat(0f, 1f)
        valueAnimator.duration = duration
        valueAnimator.repeatCount = ValueAnimator.INFINITE
        valueAnimator.interpolator = LinearInterpolator()
        valueAnimator.addUpdateListener { animation ->
            phase = animation.animatedValue as Float
            invalidate()
        }
        valueAnimator.start()
        animator = valueAnimator
    }

    private fun restart() {
        animator?.cancel()
        animator = null
        if (isAttachedToWindow) start()
    }

    fun pause() {
        animator?.cancel()
        animator = null
    }

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        start()
    }

    override fun onDetachedFromWindow() {
        pause()
        super.onDetachedFromWindow()
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        rebuild()
        initStars()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 0f || h <= 0f) return
        canvas.drawColor(theme.background)

        val shaderAValue = shaderA ?: return
        val shaderBValue = shaderB ?: return
        if (starX.isEmpty()) initStars()

        val angle = phase * 6.2831855f
        val ampX = minOf(w, h) * 0.46f

        val ax = w * 0.5f + ampX * sin(angle)
        val ay = h * 0.30f + h * 0.20f * cos(angle)
        val bx = w * 0.5f - ampX * sin(angle + 1.2f)
        val by = h * 0.72f + h * 0.18f * cos(angle + 1.2f)

        matrix.setTranslate(ax, ay)
        shaderAValue.setLocalMatrix(matrix)
        paintA.shader = shaderAValue
        canvas.drawRect(0f, 0f, w, h, paintA)

        matrix.setTranslate(bx, by)
        shaderBValue.setLocalMatrix(matrix)
        paintB.shader = shaderBValue
        canvas.drawRect(0f, 0f, w, h, paintB)

        val veilValue = veil
        if (veilValue != null) {
            paintVeil.shader = veilValue
            canvas.drawRect(0f, 0f, w, h, paintVeil)
        }

        val starBase = if (theme.isLight()) Color.rgb(30, 40, 60) else Color.WHITE
        for (i in starX.indices) {
            val twinkle = 0.5f + 0.5f * sin(angle * 2f + starP[i])
            val alpha = (18 + 70 * twinkle).toInt().coerceIn(0, 255)
            paintStar.color = (starBase and 0x00FFFFFF) or (alpha shl 24)
            canvas.drawCircle(starX[i], starY[i], starR[i], paintStar)
        }
    }
}

/**
 * Marca do app: circulo no degradê A->B com um "M" desenhado.
 * Pulsa devagar, em sincronia com o fundo.
 */
class MarkView(context: Context, private var theme: ThemeSpec) : View(context) {

    private val circlePaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val markPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val dotPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private var animator: ValueAnimator? = null

    init {
        markPaint.style = Paint.Style.STROKE
        markPaint.strokeCap = Paint.Cap.ROUND
        markPaint.strokeJoin = Paint.Join.ROUND
        markPaint.color = Color.WHITE
        dotPaint.color = Color.WHITE
    }

    fun setTheme(value: ThemeSpec) {
        theme = value
        invalidate()
    }

    private fun startPulse() {
        if (animator != null) return
        val valueAnimator = ValueAnimator.ofFloat(1f, 1.045f)
        valueAnimator.duration = (2600f / theme.speed).toLong().coerceAtLeast(900L)
        valueAnimator.repeatCount = ValueAnimator.INFINITE
        valueAnimator.repeatMode = ValueAnimator.REVERSE
        valueAnimator.addUpdateListener { animation ->
            val value = animation.animatedValue as Float
            scaleX = value
            scaleY = value
        }
        valueAnimator.start()
        animator = valueAnimator
    }

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        startPulse()
    }

    override fun onDetachedFromWindow() {
        animator?.cancel()
        animator = null
        super.onDetachedFromWindow()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val cx = width / 2f
        val cy = height / 2f
        val radius = minOf(width, height) / 2f - resources.displayMetrics.density
        if (radius <= 0f) return

        circlePaint.shader = LinearGradient(
            cx - radius, cy - radius, cx + radius, cy + radius,
            theme.colorA, theme.colorB, Shader.TileMode.CLAMP
        )
        canvas.drawCircle(cx, cy, radius, circlePaint)

        markPaint.strokeWidth = radius * 0.17f
        val left = cx - radius * 0.40f
        val right = cx + radius * 0.40f
        val top = cy - radius * 0.34f
        val bottom = cy + radius * 0.34f
        val mid = cy + radius * 0.10f
        val path = Path()
        path.moveTo(left, bottom)
        path.lineTo(left, top)
        path.lineTo(cx, mid)
        path.lineTo(right, top)
        path.lineTo(right, bottom)
        canvas.drawPath(path, markPaint)

        dotPaint.color = (0xCCFFFFFF.toInt())
        canvas.drawCircle(cx + radius * 0.36f, cy - radius * 0.42f, radius * 0.09f, dotPaint)
    }
}
