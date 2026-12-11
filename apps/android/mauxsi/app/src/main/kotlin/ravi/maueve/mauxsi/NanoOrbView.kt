package ravi.maueve.mauxsi

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import android.os.SystemClock
import android.view.View
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/**
 * A esfera Nano do mauxSI - a estrela do app.
 *
 * Paleta pastel completa do cabelo da referencia: rosa, magenta, roxo, azul,
 * ciano, verde-agua, verde e amarelo palido nas pontas. As cores escorrem
 * uma na outra sem divisao marcada, e o gradiente gira e desliza devagar,
 * entao rosa/magenta dominam num momento e azul/ciano/verde no outro.
 * O verde aparece de verdade, como nas mechas do video.
 *
 * Textura: brilho macio, uma faixa de seda que atravessa a esfera e
 * estrelinhas cintilantes espalhadas. Os elétrons e os aneis finos continuam.
 *
 * Estados:
 *  - parada: respira devagar, sempre colorida;
 *  - falando/streaming: pulsa, cresce e brilha mais;
 *  - sem provedor/nucleo offline: fica mais apagada e lenta, mas mantem o
 *    pastel (nunca cinza chapada);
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

    /** Quando false (sem provedor ou nucleo offline) a esfera fica apagada. */
    private var powered = true
    private var voice = false
    private var compact = false

    private val density = resources.displayMetrics.density

    private val glowPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val spherePaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val shadePaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val sheenPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val corePaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val ringPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val sparkPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val starPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val veilPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val clipPath = Path()
    private val strandPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val strandPath = Path()
    private val trailPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val oval = RectF()

    // Matrizes reaproveitadas: nada de alocar gradiente a cada quadro.
    private val radialMatrix = Matrix()
    private val gradientMatrix = Matrix()
    private val sheenMatrix = Matrix()
    private val veilMatrix = Matrix()
    private var cachedPowered = true
    private var cachedCx = Float.NaN
    private var cachedCy = Float.NaN
    private var orbCx = 0f
    private var orbCy = 0f

    private var sphereGradient: LinearGradient? = null
    private var borderGradient: LinearGradient? = null
    private var sheenShader: LinearGradient? = null
    private var sphereShade: RadialGradient? = null
    private var glowShader: RadialGradient? = null
    private var coreShader: RadialGradient? = null
    private val veilShaders = arrayOfNulls<RadialGradient>(5)

    fun setTheme(value: ThemeSpec) {
        theme = value
        invalidate()
    }

    /**
     * Liga/desliga o "vigor". Sem provedor ou com o nucleo offline a esfera
     * fica mais apagada e lenta, mas continua pastel - nunca cinza chapada.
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

        // Sem vigor: mais lenta, mas ainda viva e colorida.
        val vigor = if (powered) 1f else 0.58f
        phase += dt * (0.55f + level * 4.6f) * vigor

        orbCx = w * 0.5f
        orbCy = h * (if (voice) 0.50f else 0.47f)
        val scale = (if (voice) 1.24f else 1f)
        val base = min(w, h) * (if (compact) 0.30f else 0.40f) * scale
        val breath = 0.94f + 0.055f * sin(phase * 1.5f)
        val radius = base * (breath + 0.20f * level) * (if (powered) 1f else 0.97f)

        ensureShaders()

        drawGlow(canvas, radius)
        drawSphere(canvas, radius)
        drawRings(canvas, radius)
        drawElectrons(canvas, radius)
        drawSparks(canvas, radius)

        if (running) postInvalidateOnAnimation()
    }

    // ------------------------------------------------------------------
    // Cores: pastel, misturado, sem fatia
    // ------------------------------------------------------------------

    /** Mistura linear de duas cores (t de 0 a 1). */
    private fun mix(a: Int, b: Int, t: Float): Int {
        val k = t.coerceIn(0f, 1f)
        return Color.rgb(
            (Color.red(a) + (Color.red(b) - Color.red(a)) * k).toInt().coerceIn(0, 255),
            (Color.green(a) + (Color.green(b) - Color.green(a)) * k).toInt().coerceIn(0, 255),
            (Color.blue(a) + (Color.blue(b) - Color.blue(a)) * k).toInt().coerceIn(0, 255)
        )
    }

    /** Sem vigor: puxa para um lilas acinzentado, mantendo o tom pastel. */
    private fun muted(color: Int): Int = mix(color, OFFLINE_TINT, 0.46f)

    /**
     * Um leve ganho de saturacao so no gradiente da esfera: o brilho branco
     * por cima rouba cor, e o video tem o pastel mais presente. O matiz e o
     * brilho continuam os do video.
     */
    private fun vivid(color: Int): Int {
        val hsv = FloatArray(3)
        Color.colorToHSV(color, hsv)
        hsv[1] = (hsv[1] * 1.78f).coerceAtMost(0.88f)
        return Color.HSVToColor(hsv)
    }

    /** Uma cor da paleta, ja apagada quando a esfera perdeu o vigor. */
    private fun tone(index: Int): Int {
        val base = PASTEL[((index % PASTEL.size) + PASTEL.size) % PASTEL.size]
        return if (powered) base else muted(base)
    }

    /**
     * Paradas do gradiente: as oito cores do cabelo na ordem do video, com
     * pontos intermediarios para a transicao ficar sedosa e sem banda.
     */
    private fun gradientStops(): IntArray {
        val out = IntArray(PASTEL.size * 2 - 1)
        for (i in 0 until PASTEL.size - 1) {
            // O ganho de cor e so no estado normal; sem provedor a esfera
            // fica claramente mais apagada, mas ainda pastel.
            val a = if (powered) vivid(tone(i)) else tone(i)
            val b = if (powered) vivid(tone(i + 1)) else tone(i + 1)
            out[i * 2] = a
            out[i * 2 + 1] = mix(a, b, 0.5f)
        }
        val last = PASTEL.size - 1
        out[out.size - 1] = if (powered) vivid(tone(last)) else tone(last)
        return out
    }

    private fun gradientPositions(): FloatArray {
        val out = FloatArray(PASTEL.size * 2 - 1)
        for (i in 0 until PASTEL.size - 1) {
            out[i * 2] = BASE_POS[i]
            out[i * 2 + 1] = (BASE_POS[i] + BASE_POS[i + 1]) / 2f
        }
        out[out.size - 1] = BASE_POS[BASE_POS.size - 1]
        return out
    }

    /** Aplica o gradiente linear: desliza, gira, escala e centraliza na esfera. */
    private fun applyGradient(shader: LinearGradient?, angle: Float, radius: Float, offset: Float) {
        gradientMatrix.setTranslate(0f, offset)
        gradientMatrix.postRotate(angle, 0f, 0f)
        gradientMatrix.postScale(radius / UNIT, radius / UNIT)
        gradientMatrix.postTranslate(orbCx, orbCy)
        shader?.setLocalMatrix(gradientMatrix)
    }

    private fun ensureShaders() {
        if (cachedPowered == powered && abs(orbCx - cachedCx) < 0.5f &&
            abs(orbCy - cachedCy) < 0.5f
        ) return
        cachedPowered = powered
        cachedCx = orbCx
        cachedCy = orbCy

        // Gradiente construido no espaco UNIT e girado por matriz a cada
        // quadro. Sendo linear, nao tem costura nem "fatia de pizza".
        sphereGradient = LinearGradient(
            0f, -UNIT, 0f, UNIT,
            gradientStops(), gradientPositions(), Shader.TileMode.CLAMP
        )
        borderGradient = LinearGradient(
            0f, -UNIT, 0f, UNIT,
            gradientStops(), gradientPositions(), Shader.TileMode.CLAMP
        )

        // Veios de cor que orbitam dentro da esfera: cada um e uma mancha
        // radial de uma cor do cabelo. Juntos com o gradiente, todas as oito
        // cores ficam presentes ao mesmo tempo e se misturam sem costura.
        for (k in VEIL_COLORS.indices) {
            val base = tone(VEIL_COLORS[k])
            val c = if (powered) vivid(base) else base
            veilShaders[k] = RadialGradient(
                0f, 0f, UNIT,
                intArrayOf(
                    withAlpha(c, if (powered) 150 else 62),
                    withAlpha(c, 78),
                    withAlpha(c, 0)
                ),
                floatArrayOf(0f, 0.55f, 1f),
                Shader.TileMode.CLAMP
            )
        }
        // Faixa de brilho sedoso atravessando a esfera (quase imperceptivel:
        // o pastel precisa mandar na cor, nao o branco).
        sheenShader = LinearGradient(
            -UNIT, -UNIT, UNIT, UNIT,
            intArrayOf(
                Color.TRANSPARENT,
                withAlpha(Color.WHITE, 7),
                withAlpha(Color.WHITE, 15),
                withAlpha(Color.WHITE, 7),
                Color.TRANSPARENT
            ),
            floatArrayOf(0f, 0.30f, 0.50f, 0.70f, 1f),
            Shader.TileMode.CLAMP
        )

        sphereShade = RadialGradient(
            orbCx, orbCy, UNIT,
            intArrayOf(
                withAlpha(SHADE_TINT, 0),
                withAlpha(SHADE_TINT, 14),
                withAlpha(SHADE_TINT, if (powered) 82 else 138)
            ),
            floatArrayOf(0.18f, 0.64f, 1f),
            Shader.TileMode.CLAMP
        )

        // Glow suave nas cores pastel do cabelo, sem verde limao nem azul eletrico.
        glowShader = RadialGradient(
            orbCx, orbCy, UNIT,
            intArrayOf(
                withAlpha(tone(1), 112),
                withAlpha(tone(4), 80),
                withAlpha(tone(6), 46),
                Color.TRANSPARENT
            ),
            floatArrayOf(0f, 0.44f, 0.72f, 1f),
            Shader.TileMode.CLAMP
        )

        // Nucleo deslocado para cima/esquerda: so um brilho curto, sem cobrir
        // metade da esfera de branco.
        coreShader = RadialGradient(
            orbCx - UNIT * 0.34f, orbCy - UNIT * 0.38f, UNIT * 0.34f,
            intArrayOf(
                withAlpha(Color.WHITE, if (powered) 18 else 14),
                withAlpha(tone(1), 16),
                Color.TRANSPARENT
            ),
            floatArrayOf(0f, 0.52f, 1f),
            Shader.TileMode.CLAMP
        )
    }

    /** Escala um shader radial construido em UNIT=100 para o raio atual. */
    private fun scaleShader(paint: Paint, radius: Float) {
        radialMatrix.setScale(radius / UNIT, radius / UNIT, orbCx, orbCy)
        paint.shader?.setLocalMatrix(radialMatrix)
    }

    // ------------------------------------------------------------------
    // Desenho
    // ------------------------------------------------------------------

    private fun drawGlow(canvas: Canvas, radius: Float) {
        val spread = if (compact) 1.82f else 2.10f
        val r = radius * (spread + 0.5f * level)
        scaleShader(glowPaint, r)
        glowPaint.alpha = ((if (powered) 132 else 78) + 70 * level).toInt().coerceIn(0, 255)
        canvas.drawCircle(orbCx, orbCy, r, glowPaint)
        glowPaint.alpha = 255
    }

    private fun drawSphere(canvas: Canvas, radius: Float) {
        val r = radius * 0.93f

        // Gradiente do cabelo girando e deslizando: rosa/magenta num momento,
        // azul/ciano/verde no outro, sempre fluindo. Linear = sem costura.
        spherePaint.shader = sphereGradient
        val angle = phase * 15f + 9f * sin(phase * 0.23f)
        // Desliza pouco: a paleta inteira precisa caber na esfera. Quem faz as
        // cores andarem e a rotacao, nao o deslocamento.
        val slide = UNIT * (0.14f * sin(phase * 0.19f) + 0.07f * sin(phase * 0.47f + 1.1f))
        applyGradient(sphereGradient, angle, r, slide)
        spherePaint.alpha = if (powered) 255 else 212
        canvas.drawCircle(orbCx, orbCy, r, spherePaint)

        // Veios de cor orbitando: rosa, azul, verde, roxo e amarelo
        // atravessando a esfera, cada um em sua orbita e velocidade.
        drawVeils(canvas, r)

        // Sombreamento radial (volume 3D), leve para nao apagar o pastel.
        shadePaint.shader = sphereShade
        scaleShader(shadePaint, r)
        canvas.drawCircle(orbCx, orbCy, r, shadePaint)

        // Faixa de brilho sedoso, atravessando a esfera em outro ritmo.
        sheenPaint.shader = sheenShader
        val sheenAngle = -phase * 6f + 24f * sin(phase * 0.17f + 1.3f)
        sheenMatrix.setRotate(sheenAngle)
        sheenMatrix.postScale(r / UNIT, r / UNIT)
        sheenMatrix.postTranslate(orbCx, orbCy)
        sheenShader?.setLocalMatrix(sheenMatrix)
        sheenPaint.alpha = if (powered) 255 else 180
        canvas.drawCircle(orbCx, orbCy, r * 0.99f, sheenPaint)

        // Mechas sedosas por cima, como fios de cabelo atravessando a esfera.
        drawStrands(canvas, r)
        // Nucleo com brilho interno.
        corePaint.shader = coreShader
        scaleShader(corePaint, r)
        corePaint.alpha = (90 + 40 * level).toInt().coerceIn(0, 255)
        canvas.drawCircle(orbCx, orbCy, r, corePaint)
        corePaint.alpha = 255

        // Reflexo especular (da volume sem pesar).
        sparkPaint.color = withAlpha(Color.WHITE, (46 + 40 * level).toInt().coerceIn(0, 255))
        canvas.drawCircle(orbCx - r * 0.35f, orbCy - r * 0.40f, r * 0.072f, sparkPaint)
        sparkPaint.color = withAlpha(Color.WHITE, (20 + 18 * level).toInt().coerceIn(0, 255))
        canvas.drawCircle(orbCx - r * 0.26f, orbCy - r * 0.50f, r * 0.034f, sparkPaint)

        // Estrelinhas espalhadas por cima da esfera, como no cabelo.
        drawInsideStars(canvas, r)

        // Aro de luz na borda, pastel e girando ao contrario.
        ringPaint.strokeWidth = 1.4f * density
        ringPaint.shader = borderGradient
        applyGradient(borderGradient, -phase * 7f + 8f, r, slide * 0.4f)
        ringPaint.alpha = ((if (powered) 120 else 70) + 70 * level).toInt().coerceIn(0, 255)
        canvas.drawCircle(orbCx, orbCy, r * 1.004f, ringPaint)
        ringPaint.shader = null
        ringPaint.alpha = 255
    }

    /** Veios de cor: manchas radiais macias orbitando dentro da esfera. */
    private fun drawVeils(canvas: Canvas, r: Float) {
        clipPath.reset()
        clipPath.addCircle(orbCx, orbCy, r, Path.Direction.CW)
        canvas.save()
        canvas.clipPath(clipPath)
        for (k in VEIL_COLORS.indices) {
            val shader = veilShaders[k] ?: continue
            // Cada veio orbita em ritmo proprio, com sobe-e-desce suave.
            val a = phase * (0.34f + 0.09f * k) + k * 1.9f
            val orbit = r * (0.32f + 0.05f * (k % 3))
            val bx = orbCx + cos(a) * orbit
            val by = orbCy + sin(a) * orbit * 0.78f
            val br = r * (0.50f + 0.06f * sin(phase * 0.43f + k * 1.3f))
            veilMatrix.setScale(br / UNIT, br / UNIT)
            veilMatrix.postTranslate(bx, by)
            shader.setLocalMatrix(veilMatrix)
            veilPaint.shader = shader
            canvas.drawCircle(bx, by, br, veilPaint)
        }
        veilPaint.shader = null
        canvas.restore()
    }

    /** Mechas sedosas: poucas curvas paralelas, como fios de cabelo. */
    private fun drawStrands(canvas: Canvas, r: Float) {
        val lanes = intArrayOf(6, 5, 0)
        for (i in lanes.indices) {
            // Comecos proximos e mesma velocidade: as mechas correm juntas,
            // sem virar um X de riscos.
            val start = phase * 2.6f + i * 13f
            val span = 128f + i * 9f
            val a1 = Math.toRadians(start.toDouble())
            val a2 = Math.toRadians((start + span).toDouble())
            val mid = Math.toRadians((start + span * 0.52f).toDouble())
            val x1 = orbCx + (cos(a1) * r * 0.95).toFloat()
            val y1 = orbCy + (sin(a1) * r * 0.95).toFloat()
            val x2 = orbCx + (cos(a2) * r * 0.95).toFloat()
            val y2 = orbCy + (sin(a2) * r * 0.95).toFloat()
            val ctlR = r * (0.46f + 0.06f * i)
            val cx1 = orbCx + (cos(mid) * ctlR).toFloat()
            val cy1 = orbCy + (sin(mid) * ctlR).toFloat()
            strandPath.reset()
            strandPath.moveTo(x1, y1)
            strandPath.quadTo(cx1, cy1, x2, y2)
            val tw = 0.55f + 0.45f * sin(phase * 0.5f + i * 1.9f)
            // A primeira mecha e o verde: um pouco mais forte que as outras.
            val boost = if (i == 0) 1.6f else 1f
            val alpha = (if (powered) 30f + 30f * tw else 16f + 16f * tw) * boost
            // A mecha usa a cor ja com corpo: e fio de cabelo, nao veu branco.
            val strandColor = if (powered) vivid(tone(lanes[i])) else tone(lanes[i])
            // Halo largo e fraco + nucleo fino: a mecha parece seda, nao risco.
            strandPaint.color = withAlpha(strandColor, (alpha * 0.30f).toInt().coerceIn(0, 255))
            strandPaint.strokeWidth = (6.0f + i * 2.4f) * density
            canvas.drawPath(strandPath, strandPaint)
            strandPaint.color = withAlpha(strandColor, alpha.toInt().coerceIn(0, 255))
            strandPaint.strokeWidth = (1.6f + i * 1.1f) * density
            canvas.drawPath(strandPath, strandPaint)
        }
    }

    /** Estrelas de quatro pontas + pontinhos cintilando sobre a esfera. */
    private fun drawInsideStars(canvas: Canvas, r: Float) {
        for (i in 0 until 24) {
            val a = i * 2.3999632f + phase * (0.05f + (i % 4) * 0.018f)
            val d = r * (0.12f + 0.74f * (((i * 53) % 97) / 97f))
            val x = orbCx + cos(a) * d
            val y = orbCy + sin(a) * d * 0.92f
            val tw = 0.35f + 0.65f * abs(sin(phase * (0.9f + (i % 3) * 0.35f) + i * 1.7f))
            val alpha = if (powered) {
                (42f + 150f * tw).toInt().coerceIn(0, 255)
            } else {
                (28f + 86f * tw).toInt().coerceIn(0, 255)
            }
            sparkPaint.color = withAlpha(if (i % 4 == 0) Color.WHITE else tone(i), alpha)
            val size = (0.7f + 1.5f * tw) * density
            canvas.drawCircle(x, y, size, sparkPaint)

            // Glint em cruz so nas maiores, bem fino.
            if (i % 4 == 0) {
                starPaint.color = withAlpha(Color.WHITE, (alpha * 0.85f).toInt().coerceIn(0, 255))
                starPaint.strokeWidth = 0.85f * density
                val l = size * 2.4f
                canvas.drawLine(x - l, y, x + l, y, starPaint)
                canvas.drawLine(x, y - l, x, y + l, starPaint)
            }
        }
    }

    private fun drawRings(canvas: Canvas, radius: Float) {
        for (i in 0 until 3) {
            val tilt = 0.30f + i * 0.17f
            val rx = radius * (1.18f + i * 0.22f)
            val ry = rx * tilt
            ringPaint.strokeWidth = (1.1f + 0.6f * level) * density
            ringPaint.color = paletteColor(
                i + (phase * 0.55f).toInt(),
                ((if (powered) 82 else 48) + 90 * level).toInt().coerceIn(0, 255)
            )
            canvas.save()
            // Velocidades diferentes por anel, sentidos alternados.
            val spin = phase * (if (i % 2 == 0) 20f + i * 10f else -(24f + i * 9f))
            canvas.rotate(spin + i * 58f, orbCx, orbCy)
            oval.set(orbCx - rx, orbCy - ry, orbCx + rx, orbCy + ry)
            canvas.drawOval(oval, ringPaint)
            canvas.restore()
        }

        // Arco de varredura pastel.
        ringPaint.strokeWidth = 2.4f * density
        ringPaint.color = paletteColor(
            (phase * 1.2f).toInt(),
            ((if (powered) 120 else 70) + 90 * level).toInt().coerceIn(0, 255)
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
                    (32 + 130 * level * falloff).toInt().coerceIn(0, 255)
                )
                canvas.drawCircle(x, y, (1.7f - 0.18f * k) * density, trailPaint)
            }
            val x = orbCx + cos(angle) * rx
            val y = orbCy + sin(angle) * ry
            sparkPaint.color = paletteColor(
                i + (phase * 0.8f).toInt(),
                (160 + 80 * level).toInt().coerceIn(0, 255)
            )
            canvas.drawCircle(x, y, (2.2f + level * 1.3f) * density, sparkPaint)
        }
    }

    private fun drawSparks(canvas: Canvas, radius: Float) {
        val count = 88
        for (i in 0 until count) {
            val lane = i % 4
            val speed = 0.5f + lane * 0.18f
            val angle = phase * speed + i * 2.3999632f
            val rx = radius * (1.10f + lane * 0.17f)
            val ry = rx * (0.33f + lane * 0.16f)
            val x = orbCx + cos(angle) * rx
            val y = orbCy + sin(angle) * ry
            val twinkle = 0.5f + 0.5f * sin(angle * 3f + i)
            val base = if (powered) {
                46f + 130f * level * (0.35f + twinkle)
            } else {
                22f + 28f * twinkle
            }
            sparkPaint.color = paletteColor(i + (phase * 0.6f).toInt(), base.toInt().coerceIn(0, 255))
            val r = (0.9f + twinkle * 1.7f + level * 1.1f) * density
            canvas.drawCircle(x, y, r, sparkPaint)
        }
    }

    private fun paletteColor(index: Int, alpha: Int): Int =
        withAlpha(tone(index), alpha)

    companion object {
        private const val IDLE = 0.34f

        /** Espaco de construcao dos gradientes; a matriz escala para o raio real. */
        private const val UNIT = 100f

        /**
         * Paleta completa do cabelo, medida no video: rosa, magenta, roxo,
         * azul, ciano, verde-agua, verde (mecha dupla, para o verde aparecer)
         * e amarelo palido nas pontas. Nada de verde limao ou azul eletrico.
         */
        private val PASTEL = intArrayOf(
            Color.parseColor("#F5A8C9"),
            Color.parseColor("#FC82CE"),
            Color.parseColor("#C9A8E8"),
            Color.parseColor("#86C4EB"),
            Color.parseColor("#A8DCE8"),
            Color.parseColor("#8ED1CE"),
            Color.parseColor("#6ECA9B"),
            Color.parseColor("#6ECA9B"),
            Color.parseColor("#FFF3B3")
        )

        /** Onde cada cor fica no fio. O rosa/magenta ganham mais largura para
         *  nao ficarem espremidos na borda e sumirem na sombra. */
        private val BASE_POS = floatArrayOf(
            0.00f, 0.09f, 0.21f, 0.33f, 0.45f, 0.55f, 0.64f, 0.75f, 1.00f
        )

        /** Sombra levemente arroxeada: escurece sem virar oliva em cima do verde. */
        private val SHADE_TINT = Color.parseColor("#2B2438")

        /** Lilas acinzentado usado so para apagar um pouco, nunca para zerar a cor. */
        private val OFFLINE_TINT = Color.parseColor("#B9B4C9")

        /** Cores dos veios que orbitam dentro da esfera (indices da paleta). */
        private val VEIL_COLORS = intArrayOf(0, 3, 6, 2, 8)
    }
}
