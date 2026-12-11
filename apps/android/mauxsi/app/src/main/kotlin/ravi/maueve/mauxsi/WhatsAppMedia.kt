package ravi.maueve.mauxsi

import android.content.ContentValues
import android.content.Context
import android.graphics.BitmapFactory
import android.media.MediaScannerConnection
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import java.io.File
import java.util.Locale
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Midia do conector: foto do mini Mauricio e voz sintetizada.
 *
 * A foto e um PNG nosso (assets/mini-mauricio.png), uma imagem
 * estatica 3D — o WhatsApp nao tem foto de perfil animada; quem anima e o
 * app, nao o canal. A voz usa o TTS do proprio Android e vira um arquivo
 * WAV temporario; o envio depende do transporte aceitar o formato.
 */
object WhatsAppMedia {

    private const val ASSET_PROFILE = "mini-mauricio.png"

    fun saveProfilePhoto(context: Context): String? {
        val bytes = try {
            context.assets.open(ASSET_PROFILE).use { it.readBytes() }
        } catch (erro: Exception) {
            android.util.Log.w("mauxSI", "foto: asset falhou", erro)
            null
        }
        if (bytes == null || bytes.isEmpty()) {
            android.util.Log.w("mauxSI", "foto: asset vazio")
            return null
        }
        if (Build.VERSION.SDK_INT >= 29) {
            try {
                val values = ContentValues().apply {
                    put(MediaStore.Images.Media.DISPLAY_NAME, "mini-mauricio.png")
                    put(MediaStore.Images.Media.MIME_TYPE, "image/png")
                    put(
                        MediaStore.Images.Media.RELATIVE_PATH,
                        Environment.DIRECTORY_PICTURES + "/mauxSI/"
                    )
                    put(MediaStore.Images.Media.IS_PENDING, 1)
                }
                val resolver = context.contentResolver
                val uri = resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
                if (uri != null) {
                    resolver.openOutputStream(uri)?.use { it.write(bytes) }
                    values.clear()
                    values.put(MediaStore.Images.Media.IS_PENDING, 0)
                    resolver.update(uri, values, null, null)
                    return "Pictures/mauxSI/mini-mauricio.png"
                }
            } catch (erro: Exception) {
                android.util.Log.w("mauxSI", "foto: MediaStore falhou", erro)
                // cai para a pasta do app abaixo
            }
        }
        return try {
            val dir = File(
                context.getExternalFilesDir(Environment.DIRECTORY_PICTURES) ?: context.filesDir,
                "mauxSI"
            ).apply { mkdirs() }
            val destino = File(dir, "mini-mauricio.png")
            destino.writeBytes(bytes)
            MediaScannerConnection.scanFile(
                context, arrayOf(destino.absolutePath), arrayOf("image/png"), null
            )
            destino.absolutePath
        } catch (erro: Exception) {
            android.util.Log.w("mauxSI", "foto: pasta do app falhou", erro)
            null
        }
    }

    /**
     * Sintetiza [texto] em WAV. Retorna null quando o aparelho nao tem TTS
     * em portugues. Bloqueia a thread chamadora (nunca a thread da UI).
     */
    fun ttsToFile(context: Context, texto: String): File? {
        if (texto.isBlank()) return null
        val dir = File(context.cacheDir, "whatsapp").apply { mkdirs() }
        val destino = File(dir, "voz-" + System.currentTimeMillis() + ".wav")
        val iniciado = CountDownLatch(1)
        val pronto = CountDownLatch(1)
        val ok = AtomicBoolean(false)
        val main = Handler(Looper.getMainLooper())
        var tts: TextToSpeech? = null
        try {
            main.post {
                tts = TextToSpeech(context.applicationContext) { status ->
                    ok.set(status == TextToSpeech.SUCCESS)
                    iniciado.countDown()
                }
            }
            if (!iniciado.await(15, TimeUnit.SECONDS)) return null
            if (!ok.get()) return null
            val engine = tts ?: return null
            val idioma = engine.setLanguage(Locale("pt", "BR"))
            if (idioma == TextToSpeech.LANG_MISSING_DATA || idioma == TextToSpeech.LANG_NOT_SUPPORTED) {
                return null
            }
            engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(utteranceId: String?) {}
                override fun onDone(utteranceId: String?) {
                    pronto.countDown()
                }

                @Deprecated("Deprecated in Java")
                override fun onError(utteranceId: String?) {
                    pronto.countDown()
                }

                override fun onError(utteranceId: String?, errorCode: Int) {
                    pronto.countDown()
                }
            })
            val id = "mauxsi-voz-" + System.currentTimeMillis()
            val resultado = engine.synthesizeToFile(texto, Bundle(), destino, id)
            if (resultado != TextToSpeech.SUCCESS) return null
            if (!pronto.await(45, TimeUnit.SECONDS)) return null
            if (!destino.isFile || destino.length() <= 0L) return null
            return destino
        } catch (_: Exception) {
            return null
        } finally {
            try { tts?.stop() } catch (_: Exception) { }
            try { tts?.shutdown() } catch (_: Exception) { }
            if (destino.exists() && destino.length() == 0L) destino.delete()
        }
    }

    /** Valida se um caminho parece imagem (usado antes de enviar). */
    fun isImage(path: String): Boolean {
        return try {
            val arquivo = File(path)
            if (!arquivo.isFile || arquivo.length() > 12L * 1024 * 1024) return false
            BitmapFactory.decodeFile(path) != null
        } catch (_: Exception) {
            false
        }
    }
}
