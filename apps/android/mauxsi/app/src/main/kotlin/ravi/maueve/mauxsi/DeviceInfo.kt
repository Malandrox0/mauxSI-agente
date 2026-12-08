package ravi.maueve.mauxsi

import android.app.ActivityManager
import android.content.Context
import android.os.Build
import android.os.Environment
import android.os.StatFs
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
        val stat = try {
            StatFs(Environment.getDataDirectory().absolutePath)
        } catch (e: Exception) {
            null
        }
        val free = stat?.availableBytes ?: 0L
        val abi = Build.SUPPORTED_ABIS.firstOrNull() ?: "?"
        return DeviceProfile(
            ramTotal = memory.totalMem,
            ramAvailable = memory.availMem,
            storageFree = free,
            abi = abi,
            sdk = Build.VERSION.SDK_INT,
            cores = Runtime.getRuntime().availableProcessors()
        )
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
