package ravi.maueve.mauxsi

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import android.os.SystemClock
import android.view.View
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.random.Random

/**
 * A esfera Nano do mauxSI - a estrela do app.
 *
 * Fumaca neon animada: o asset de fumaca (gerado no Canva Premium, nas cores
 * do cabelo da referencia) desenhado em quatro camadas girando em sentidos e
 * velocidades diferentes, com mistura aditiva de luz, matiz andando para a
 * cor fluir, anéis orbitais, eletrons com rastro, glitter e muitas
 * estrelinhas cintilando por cima. Assets e scripts rodando juntos e se
 * mesclando, nao particula desenhada tentando imitar fumaca.
 *
 * Configuracao: o padrao aprovado pelo Mauricio no estudio da esfera
 * (Fumaca + aneis, Natureza, velocidade 42%, tamanho 71%, brilho 20%,
 * cintilancia 300%, fumaca 57%). Todas as outras opcoes do estudio ficam
 * em Ajustes > Esfera, salvas pelo EsferaStore. O mesmo preset serve para
 * o app do celular e para o do PC.
 *
 * Estados:
 *  - parada: respira devagar, sempre colorida;
 *  - falando/streaming: pulsa no ritmo da voz, acelera e brilha mais;
 *  - sem provedor/nucleo offline: apagada e lenta, mas ainda colorida,
 *    nunca cinza chapada;
 *  - modo de voz: ocupa mais espaco e acompanha a fala.
 *
 * So anima enquanto esta anexada e visivel. Nenhuma permissao nova e nada
 * vai para log.
 */
class NanoOrbView(context: Context) : View(context) {

    private var theme: ThemeSpec = ThemeSpec.NANO
    private var preset: EsferaPreset = EsferaStore(context).atual()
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

    // Asset de fumaca, ja com mascara circular suave (sem borda quadrada).
    private val fumaca: Bitmap? = carregarFumaca(context)

    private val camadaPaints = Array(4) {
        Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG).apply {
            xfermode = PorterDuffXfermode(PorterDuff.Mode.SCREEN)
        }
    }
    private val glowPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val corePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        xfermode = PorterDuffXfermode(PorterDuff.Mode.SCREEN)
    }
    private val ringPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val sparkPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        xfermode = PorterDuffXfermode(PorterDuff.Mode.SCREEN)
    }
    private val matriz = Matrix()
    private val oval = RectF()
    private val estrelaPath = Path()

    private data class Glitter(val ang: Float, val raio: Float, val r: Float, val fase: Float, val cor: Float)
    private data class Fundo(val x: Float, val y: Float, val r: Float, val fase: Float)
    private class Eletron(val vel: Float, val fase: Float, val incl: Float, val cor: Float) {
        val rastro = ArrayDeque<FloatArray>()
    }

    private val glitter = List(300) {
        Glitter(Random.nextFloat() * 6.283f, Random.nextFloat() * 1.3f,
            0.5f + Random.nextFloat() * 2f, Random.nextFloat() * 6.283f, Random.nextFloat())
    }
    private val fundo = List(110) {
        Fundo(Random.nextFloat(), Random.nextFloat(),
            0.6f + Random.nextFloat() * 2.2f, Random.nextFloat() * 6.283f)
    }
    private val eletrons = List(12) { i ->
        Eletron(0.7f + Random.nextFloat() * 1.1f, i / 12f * 6.283f,
            0.32f + Random.nextFloat() * 0.25f, i / 12f)
    }

    fun setTheme(value: ThemeSpec) {
        theme = value
        invalidate()
    }

    /** Troca modelo, paleta e ajustes na hora, sem reiniciar o app. */
    fun setPreset(value: EsferaPreset) {
        preset = value
        invalidate()
    }

    /**
     * Liga/desliga o "vigor". Sem provedor ou com o nucleo offline a esfera
     * fica mais apagada e lenta, mas continua colorida - nunca cinza.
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

        level += (target - level) * min(1f, dt * 4.2f)
        target += (IDLE - target) * min(1f, dt * 1.4f)

        val vigor = if (powered) 1f else 0.45f
        phase += dt * preset.velocidade * vigor * (0.6f + level * 2.6f)

        val cx = w * 0.5f
        val cy = h * (if (voice) 0.50f else 0.47f)
        val scale = if (voice) 1.24f else 1f
        val base = min(w, h) * (if (compact) 0.34f else 0.44f) * scale * (0.55f + preset.tamanho * 0.65f)
        val voz = if (level > 0.55f) {
            1f + (sin(phase * 9f) * 0.5f + sin(phase * 23f) * 0.3f + sin(phase * 4.1f) * 0.2f) * 0.05f * level
        } else {
            1f + sin(phase * 1.6f) * 0.018f
        }
        val radius = base * voz * (0.94f + 0.16f * level) * (if (powered) 1f else 0.97f)

        drawFundo(canvas, w, h)
        drawAura(canvas, cx, cy, radius)
        drawFumaca(canvas, cx, cy, radius)
        drawNucleo(canvas, cx, cy, radius)
        drawGlitter(canvas, cx, cy, radius)
        drawAneis(canvas, cx, cy, radius)
        drawEletrons(canvas, cx, cy, radius)
        drawEstrelinhas(canvas, cx, cy, radius)

        if (running) postInvalidateOnAnimation()
    }

    // ------------------------------------------------------------------
    // Asset de fumaca
    // ------------------------------------------------------------------

    private fun carregarFumaca(context: Context): Bitmap? {
        return try {
            // O asset vai em base64 no repositorio; aqui volta a ser imagem.
            val texto = context.assets.open("esfera-fumaca.b64").bufferedReader().use { it.readText() }
            val bytes = android.util.Base64.decode(texto, android.util.Base64.DEFAULT)
            val bruto = BitmapFactory.decodeByteArray(bytes, 0, bytes.size) ?: return null
            mascararCirculo(bruto)
        } catch (e: Exception) {
            null
        }
    }

    /** Alpha radial suave: a fumaca some nas bordas, sem canto quadrado. */
    private fun mascararCirculo(origem: Bitmap): Bitmap {
        val lado = min(origem.width, origem.height)
        val quadrado = Bitmap.createBitmap(
            origem, (origem.width - lado) / 2, (origem.height - lado) / 2, lado, lado
        )
        val saida = Bitmap.createBitmap(lado, lado, Bitmap.Config.ARGB_8888)
        val c = Canvas(saida)
        c.drawBitmap(quadrado, 0f, 0f, null)
        val mascara = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            xfermode = PorterDuffXfermode(PorterDuff.Mode.DST_IN)
            shader = RadialGradient(
                lado / 2f, lado / 2f, lado / 2f,
                intArrayOf(0xFFFFFFFF.toInt(), 0xFFFFFFFF.toInt(), 0x00FFFFFF),
                floatArrayOf(0f, 0.72f, 1f),
                Shader.TileMode.CLAMP
            )
        }
        c.drawRect(0f, 0f, lado.toFloat(), lado.toFloat(), mascara)
        if (quadrado !== origem) quadrado.recycle()
        origem.recycle()
        return saida
    }

    private fun drawFumaca(canvas: Canvas, cx: Float, cy: Float, radius: Float) {
        val bmp = fumaca
        val paleta = preset.paletaAtual()
        val sat = paleta.saturacao * (if (powered) 1f else 0.4f) * (0.75f + preset.brilho * 0.35f)
        val bri = (if (powered) 1f else 0.72f) * (0.8f + preset.brilho * 0.3f)
        val matizAndando = paleta.matiz + sin(phase * 0.14f) * 28f
        if (bmp == null) {
            // Sem asset (nunca deveria acontecer): orbe simples na paleta.
            val cor = corPaleta(paleta.cores, phase * 0.04f)
            glowPaint.color = cor
            glowPaint.alpha = 200
            canvas.drawCircle(cx, cy, radius * 0.8f, glowPaint)
            return
        }
        val densa = min(1.5f, preset.fumaca)
        // escala, rotacao (rad/s), alfa, deslocamento de matiz
        val camadas = when (preset.modelo) {
            "Suave" -> arrayOf(
                floatArrayOf(1.02f, 0.05f, 0.95f, 0f)
            )
            else -> arrayOf(
                floatArrayOf(1.06f, 0.045f, 0.85f, 0f),
                floatArrayOf(0.84f, -0.085f, 0.75f * densa, 42f),
                floatArrayOf(0.62f, 0.16f, 0.65f * densa, -38f),
                floatArrayOf(0.40f, -0.24f, 0.50f * densa, 80f)
            )
        }
        camadas.forEachIndexed { i, camada ->
            val paint = camadaPaints[i]
            paint.alpha = (camada[2] * 255f).toInt().coerceIn(0, 255)
            paint.colorFilter = ColorMatrixColorFilter(
                matrizCor(matizAndando + camada[3], sat, bri)
            )
            val tam = radius * 2f * camada[0]
            val escalaBmp = tam / bmp.width
            matriz.reset()
            matriz.postScale(escalaBmp, escalaBmp)
            matriz.postRotate(Math.toDegrees((phase * camada[1] * 6.283f + i * 2.1f).toDouble()).toFloat(), tam / 2f, tam / 2f)
            matriz.postTranslate(cx - tam / 2f, cy - tam / 2f)
            canvas.drawBitmap(bmp, matriz, paint)
        }
    }

    /** Matriz de cor: rotacao de matiz + saturacao + brilho, sem alocar bitmap. */
    private fun matrizCor(matizGraus: Float, saturacao: Float, brilho: Float): ColorMatrix {
        val m = ColorMatrix()
        val rad = Math.toRadians(matizGraus.toDouble())
        val cosA = cos(rad).toFloat()
        val sinA = sin(rad).toFloat()
        val lumR = 0.213f; val lumG = 0.715f; val lumB = 0.072f
        m.set(
            floatArrayOf(
                lumR + cosA * (1 - lumR) - sinA * lumR,
                lumG - cosA * lumG - sinA * lumG,
                lumB - cosA * lumB + sinA * (1 - lumB), 0f, 0f,
                lumR - cosA * lumR + sinA * 0.143f,
                lumG + cosA * (1 - lumG) + sinA * 0.140f,
                lumB - cosA * lumB - sinA * 0.283f, 0f, 0f,
                lumR - cosA * lumR - sinA * (1 - lumR),
                lumG - cosA * lumG + sinA * lumG,
                lumB + cosA * (1 - lumB) + sinA * lumB, 0f, 0f,
                0f, 0f, 0f, 1f, 0f
            )
        )
        val sat = ColorMatrix().apply { setSaturation(saturacao) }
        m.postConcat(sat)
        val bri = ColorMatrix(
            floatArrayOf(
                brilho, 0f, 0f, 0f, 0f,
                0f, brilho, 0f, 0f, 0f,
                0f, 0f, brilho, 0f, 0f,
                0f, 0f, 0f, 1f, 0f
            )
        )
        m.postConcat(bri)
        return m
    }

    // ------------------------------------------------------------------
    // Camadas por cima da fumaca
    // ------------------------------------------------------------------

    private fun drawFundo(canvas: Canvas, w: Float, h: Float) {
        for (e in fundo) {
            val a = (0.2f + 0.8f * abs(sin(phase * 1.7f + e.fase))) *
                min(1.4f, preset.cintilancia)
            sparkPaint.color = Color.WHITE
            sparkPaint.alpha = (min(1f, a) * 0.8f * 255f).toInt()
            canvas.drawCircle(e.x * w, e.y * h, e.r * density * 0.6f, sparkPaint)
        }
    }

    private fun drawAura(canvas: Canvas, cx: Float, cy: Float, radius: Float) {
        val paleta = preset.paletaAtual()
        val cor = corPaleta(paleta.cores, phase * 0.04f)
        glowPaint.shader = RadialGradient(
            cx, cy, radius * 1.7f,
            intArrayOf(comAlpha(cor, (0.16f * preset.brilho * 255f).toInt()), comAlpha(cor, 0)),
            floatArrayOf(0.3f, 1f),
            Shader.TileMode.CLAMP
        )
        canvas.drawCircle(cx, cy, radius * 1.7f, glowPaint)
        glowPaint.shader = null
    }

    private fun drawNucleo(canvas: Canvas, cx: Float, cy: Float, radius: Float) {
        if (preset.modelo != "Núcleo vivo" && level <= 0.55f) return
        val paleta = preset.paletaAtual()
        val cor = corPaleta(paleta.cores, 0.5f + phase * 0.05f)
        corePaint.shader = RadialGradient(
            cx, cy, radius * 0.5f,
            intArrayOf(
                comAlpha(Color.WHITE, (0.55f * preset.brilho * 255f).toInt()),
                comAlpha(cor, (0.3f * preset.brilho * 255f).toInt()),
                comAlpha(cor, 0)
            ),
            floatArrayOf(0f, 0.4f, 1f),
            Shader.TileMode.CLAMP
        )
        canvas.drawCircle(cx, cy, radius * 0.5f, corePaint)
        corePaint.shader = null
    }

    private fun drawGlitter(canvas: Canvas, cx: Float, cy: Float, radius: Float) {
        val paleta = preset.paletaAtual()
        val quantos = (glitter.size * min(1f, preset.cintilancia / 1.6f)).toInt()
        for (i in 0 until quantos) {
            val p = glitter[i]
            val cintila = abs(sin(phase * 3.4f + p.fase)).pow(6f)
            if (cintila < 0.25f) continue
            val a = p.ang + phase * 0.2f
            val x = cx + cos(a) * radius * p.raio
            val y = cy + sin(a) * radius * p.raio * 0.94f
            sparkPaint.color = corPaleta(paleta.cores, p.cor + phase * 0.03f)
            sparkPaint.alpha = (cintila * preset.brilho * 255f).toInt().coerceIn(0, 255)
            canvas.drawCircle(x, y, p.r * density * 0.7f, sparkPaint)
        }
    }

    private fun drawAneis(canvas: Canvas, cx: Float, cy: Float, radius: Float) {
        val paleta = preset.paletaAtual()
        val aneis = if (preset.modelo == "Fumaça + anéis") 5 else 2
        ringPaint.strokeWidth = 1.6f * density * 0.7f
        for (i in 0 until aneis) {
            ringPaint.color = corPaleta(paleta.cores, i.toFloat() / aneis + phase * 0.05f)
            ringPaint.alpha = (0.55f * preset.brilho * 255f).toInt().coerceIn(0, 255)
            val rx = radius * 1.22f
            val ry = radius * (0.36f + i * 0.07f)
            oval.set(cx - rx, cy - ry, cx + rx, cy + ry)
            canvas.save()
            canvas.rotate(
                Math.toDegrees((phase * 0.1f * (if (i % 2 == 0) 1f else -1f) + i * 0.85f).toDouble()).toFloat(),
                cx, cy
            )
            canvas.drawOval(oval, ringPaint)
            canvas.restore()
        }
    }

    private fun drawEletrons(canvas: Canvas, cx: Float, cy: Float, radius: Float) {
        val paleta = preset.paletaAtual()
        for (el in eletrons) {
            val a = phase * el.vel + el.fase
            val x = cx + cos(a) * radius * 1.22f
            val y = cy + sin(a) * radius * el.incl + sin(a * 2f) * radius * 0.05f
            el.rastro.addLast(floatArrayOf(x, y))
            while (el.rastro.size > 16) el.rastro.removeFirst()
            val cor = corPaleta(paleta.cores, el.cor + phase * 0.04f)
            el.rastro.forEachIndexed { j, ponto ->
                sparkPaint.color = cor
                sparkPaint.alpha =
                    ((j.toFloat() / el.rastro.size) * 0.5f * preset.brilho * 255f).toInt()
                        .coerceIn(0, 255)
                canvas.drawCircle(ponto[0], ponto[1], (1f + j * 0.16f) * density * 0.7f, sparkPaint)
            }
            sparkPaint.color = cor
            sparkPaint.alpha = 242
            canvas.drawCircle(x, y, 3.4f * density * 0.7f, sparkPaint)
            sparkPaint.color = Color.WHITE
            sparkPaint.alpha = 230
            canvas.drawCircle(x, y, 1.4f * density * 0.7f, sparkPaint)
        }
    }

    private fun drawEstrelinhas(canvas: Canvas, cx: Float, cy: Float, radius: Float) {
        val paleta = preset.paletaAtual()
        val quantas = (40f * min(1.6f, preset.cintilancia)).toInt()
        for (i in 0 until quantas) {
            val a = i * 2.399f + phase * 0.13f
            val rr = radius * (0.2f + ((i * 37) % 80) / 80f * 1.05f)
            val x = cx + cos(a) * rr
            val y = cy + sin(a * 1.31f) * rr * 0.9f
            val cintila = abs(sin(phase * 2.8f + i * 1.7f)).pow(3f)
            val s = (3f + 9f * cintila) * (radius / 300f) * min(1.5f, preset.cintilancia)
            sparkPaint.color = corPaleta(paleta.cores, i / 40f + phase * 0.03f)
            sparkPaint.alpha = ((0.25f + 0.75f * cintila) * preset.brilho * 255f).toInt()
                .coerceIn(0, 255)
            estrelaPath.reset()
            estrelaPath.moveTo(x, y - s)
            estrelaPath.quadTo(x, y, x + s, y)
            estrelaPath.quadTo(x, y, x, y + s)
            estrelaPath.quadTo(x, y, x - s, y)
            estrelaPath.quadTo(x, y, x, y - s)
            canvas.drawPath(estrelaPath, sparkPaint)
            sparkPaint.color = Color.WHITE
            sparkPaint.alpha = (cintila * 0.95f * 255f).toInt().coerceIn(0, 255)
            canvas.drawCircle(x, y, maxOf(1f, s * 0.16f), sparkPaint)
        }
    }

    // ------------------------------------------------------------------
    // Cores
    // ------------------------------------------------------------------

    private fun corPaleta(cores: IntArray, t: Float): Int {
        val n = cores.size
        val x = (((t % 1f) + 1f) % 1f) * n
        val i = x.toInt()
        val f = x - i
        val a = cores[i % n]
        val b = cores[(i + 1) % n]
        val base = Color.rgb(
            (Color.red(a) + (Color.red(b) - Color.red(a)) * f).toInt().coerceIn(0, 255),
            (Color.green(a) + (Color.green(b) - Color.green(a)) * f).toInt().coerceIn(0, 255),
            (Color.blue(a) + (Color.blue(b) - Color.blue(a)) * f).toInt().coerceIn(0, 255)
        )
        if (powered) return base
        // Offline: mistura com lilas apagado, mas continua colorida.
        return Color.rgb(
            (Color.red(base) + (185 - Color.red(base)) * 0.45f).toInt(),
            (Color.green(base) + (180 - Color.green(base)) * 0.45f).toInt(),
            (Color.blue(base) + (201 - Color.blue(base)) * 0.45f).toInt()
        )
    }

    private fun comAlpha(cor: Int, alpha: Int): Int =
        Color.argb(alpha.coerceIn(0, 255), Color.red(cor), Color.green(cor), Color.blue(cor))

    companion object {
        private const val IDLE = 0.32f
    }
}
