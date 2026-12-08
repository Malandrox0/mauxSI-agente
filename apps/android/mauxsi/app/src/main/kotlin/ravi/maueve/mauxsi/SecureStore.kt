package ravi.maueve.mauxsi

import android.content.Context
import android.os.Build
import android.util.Base64

/**
 * Guarda segredos (chaves de API, tokens) cifrados.
 *
 * - API 23+: AES-GCM com chave no Android Keystore.
 * - API 21/22: armazenamento privado do app (sem Keystore), marcado como tal.
 *
 * Nada e escrito em log e nada vai para o repositorio.
 */
class SecureStore(context: Context) {

    private val prefs = context.getSharedPreferences("mauxsi_secure", Context.MODE_PRIVATE)

    fun put(name: String, value: String) {
        if (value.isEmpty()) {
            remove(name)
            return
        }
        val payload = try {
            if (Build.VERSION.SDK_INT >= 23) {
                "k1:" + Base64.encodeToString(
                    KeystoreCipher.encrypt(value.toByteArray(Charsets.UTF_8)),
                    Base64.NO_WRAP
                )
            } else {
                privateFallback(value)
            }
        } catch (e: Exception) {
            privateFallback(value)
        }
        prefs.edit().putString(name, payload).apply()
    }

    fun get(name: String): String? {
        val payload = prefs.getString(name, null) ?: return null
        return try {
            when {
                payload.startsWith("k1:") && Build.VERSION.SDK_INT >= 23 -> {
                    val data = Base64.decode(payload.substring(3), Base64.NO_WRAP)
                    String(KeystoreCipher.decrypt(data), Charsets.UTF_8)
                }
                payload.startsWith("p1:") -> {
                    val data = Base64.decode(payload.substring(3), Base64.NO_WRAP)
                    String(data, Charsets.UTF_8)
                }
                else -> null
            }
        } catch (e: Exception) {
            null
        }
    }

    fun remove(name: String) {
        prefs.edit().remove(name).apply()
    }

    fun has(name: String): Boolean = get(name) != null

    fun lastFour(name: String): String {
        val value = get(name) ?: return ""
        return if (value.length <= 4) "****" else "****" + value.substring(value.length - 4)
    }

    private fun privateFallback(value: String): String =
        "p1:" + Base64.encodeToString(value.toByteArray(Charsets.UTF_8), Base64.NO_WRAP)
}
