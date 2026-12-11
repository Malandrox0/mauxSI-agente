package ravi.maueve.mauxsi

import android.app.ActivityManager
import android.content.Context
import android.os.Build
import android.os.Environment
import android.os.StatFs
import java.io.File
import java.util.Locale

data class DeviceProfile(
    val ramTotal: Long,
    val ramAvailable: Long,
    val storageFree: Long,
    val abi: String,
    val sdk: Int,
    val cores: Int
)

/** Dados reais do aparelho: RAM, armazenamento, ABI, nucleos e versao. */
object DeviceInfo {

    fun read(context: Context): DeviceProfile {
        val manager = context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val memory = ActivityManager.MemoryInfo()
        manager.getMemoryInfo(memory)
        val abi = Build.SUPPORTED_ABIS.firstOrNull() ?: "?"
        return DeviceProfile(
            ramTotal = memory.totalMem,
            ramAvailable = memory.availMem,
            storageFree = storageFree(context),
            abi = abi,
            sdk = Build.VERSION.SDK_INT,
            cores = Runtime.getRuntime().availableProcessors()
        )
    }

    /**
     * Espaco livre real, no volume onde os modelos sao gravados.
     *
     * `/data` sozinho pode falhar em alguns aparelhos (o app nao tem permissao
     * de leitura nesse diretorio). Tentamos o destino do download e a pasta
     * interna do app antes de desistir; qualquer um deles esta no mesmo volume
     * emulado na pratica. Nunca devolve "?" na tela: se todos falharem, quem
     * mostra o valor escreve "indisponivel".
     */
    fun storageFree(context: Context): Long {
        val candidates = ArrayList<File>()
        try {
            candidates.add(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS))
        } catch (_: Exception) {
        }
        try {
            candidates.add(Environment.getExternalStorageDirectory())
        } catch (_: Exception) {
        }
        context.getExternalFilesDir(null)?.let { candidates.add(it) }
        candidates.add(context.filesDir)
        candidates.add(context.cacheDir)
        try {
            candidates.add(Environment.getDataDirectory())
        } catch (_: Exception) {
        }
        for (dir in candidates) {
            val free = freeAt(dir)
            if (free > 0L) return free
        }
        return 0L
    }

    /** Espaco livre em um caminho especifico (usado antes de copiar um GGUF). */
    fun freeAt(dir: File?): Long {
        if (dir == null) return 0L
        return try {
            StatFs(dir.absolutePath).availableBytes
        } catch (_: Exception) {
            0L
        }
    }

    fun format(bytes: Long): String {
        if (bytes <= 0L) return "?"
        var value = bytes.toDouble()
        val units = arrayOf("B", "KB", "MB", "GB", "TB")
        var index = 0
        while (value >= 1024.0 && index < units.size - 1) {
            value /= 1024.0
            index++
        }
        return if (index == 0) {
            value.toLong().toString() + " " + units[index]
        } else {
            String.format(Locale.US, "%.1f %s", value, units[index])
        }
    }

    /**
     * Texto para a tela de Modelos. Espaco livre nunca vira "?": se a leitura
     * falhar, diz "indisponivel" em vez de fingir um numero.
     */
    fun storageLabel(bytes: Long): String =
        if (bytes <= 0L) "indisponivel" else format(bytes)

    fun androidName(sdk: Int): String = when {
        sdk >= 36 -> "Android 16 (SDK 36)"
        sdk == 35 -> "Android 15 (SDK 35)"
        sdk == 34 -> "Android 14 (SDK 34)"
        sdk == 33 -> "Android 13 (SDK 33)"
        sdk == 32 -> "Android 12L (SDK 32)"
        sdk == 31 -> "Android 12 (SDK 31)"
        sdk == 30 -> "Android 11 (SDK 30)"
        sdk == 29 -> "Android 10 (SDK 29)"
        sdk == 28 -> "Android 9 (SDK 28)"
        sdk == 27 -> "Android 8.1 (SDK 27)"
        sdk == 26 -> "Android 8.0 (SDK 26)"
        sdk >= 21 -> "Android (SDK " + sdk + ")"
        else -> "Android (SDK " + sdk + ")"
    }
}
