package ravi.maueve.mauxsi

import android.app.Activity
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.IBinder
import android.util.Log

/**
 * Ponte para ligar o nucleo Python no Termux sem o usuario digitar comando.
 *
 * Usa o RUN_COMMAND Intent do Termux (precisa da permissao
 * `com.termux.permission.RUN_COMMAND` e de `allow-external-apps=true` no
 * Termux). O comando roda em background e o resultado (stdout/stderr/exit code)
 * volta por um PendingIntent, para o app mostrar o erro exato.
 *
 * Nada aqui executa codigo do modelo: e um comando fixo do proprio app.
 */
object TermuxBridge {

    const val PACKAGE = "com.termux"
    const val PERMISSION = "com.termux.permission.RUN_COMMAND"
    private const val SERVICE = "com.termux.app.RunCommandService"
    private const val ACTION_RUN = "com.termux.RUN_COMMAND"
    private const val BASH = "/data/data/com.termux/files/usr/bin/bash"
    private const val HOME = "/data/data/com.termux/files/home"

    private const val EXTRA_PATH = "com.termux.RUN_COMMAND_PATH"
    private const val EXTRA_ARGS = "com.termux.RUN_COMMAND_ARGUMENTS"
    private const val EXTRA_WORKDIR = "com.termux.RUN_COMMAND_WORKDIR"
    private const val EXTRA_BACKGROUND = "com.termux.RUN_COMMAND_BACKGROUND"
    private const val EXTRA_LABEL = "com.termux.RUN_COMMAND_COMMAND_LABEL"
    private const val EXTRA_DESCRIPTION = "com.termux.RUN_COMMAND_COMMAND_DESCRIPTION"
    private const val EXTRA_PENDING = "com.termux.RUN_COMMAND_PENDING_INTENT"

    // Chaves do bundle de resultado do Termux (TERMUX_SERVICE.EXTRA_PLUGIN_RESULT_BUNDLE).
    const val RESULT_BUNDLE = "result"
    const val RESULT_STDOUT = "stdout"
    const val RESULT_STDERR = "stderr"
    const val RESULT_EXIT = "exitCode"
    const val RESULT_ERR = "err"
    const val RESULT_ERRMSG = "errmsg"

    fun installed(context: Context): Boolean {
        return try {
            context.packageManager.getPackageInfo(PACKAGE, 0)
            true
        } catch (e: Exception) {
            false
        }
    }

    fun permissionGranted(context: Context): Boolean {
        if (Build.VERSION.SDK_INT < 23) return true
        return context.checkSelfPermission(PERMISSION) == PackageManager.PERMISSION_GRANTED
    }

    /**
     * Dispara o comando que inicia `server_min.py` em background.
     * Se `mcpEnabled`, sobe tambem o `mcp_server.py` (127.0.0.1:8766) e o
     * encerra junto com o nucleo; `mcpProject` aponta para a pasta do projeto,
     * onde o app grava `mcp_enabled.json`.
     * Devolve null quando o Termux aceitou o pedido, ou o erro exato para a tela.
     */
    fun startCore(
        context: Context,
        coreDir: String,
        resultIntent: PendingIntent?,
        mcpEnabled: Boolean = false,
        mcpProject: String = ""
    ): String? {
        val absolute = normalizeDir(coreDir)
        val script = buildScript(absolute, mcpEnabled, mcpProject)
        val intent = Intent().apply {
            setClassName(PACKAGE, SERVICE)
            action = ACTION_RUN
            putExtra(EXTRA_PATH, BASH)
            putExtra(EXTRA_ARGS, arrayOf("-lc", script))
            putExtra(EXTRA_WORKDIR, HOME)
            putExtra(EXTRA_BACKGROUND, true)
            putExtra(EXTRA_LABEL, "mauxSI: nucleo local")
            putExtra(
                EXTRA_DESCRIPTION,
                "Liga o nucleo do mauxSI em 127.0.0.1:8765. Log em ~/.mauxsi/core.log."
            )
            if (resultIntent != null) putExtra(EXTRA_PENDING, resultIntent)
        }
        return try {
            context.startService(intent)
            null
        } catch (e: SecurityException) {
            "Permissao RUN_COMMAND negada pelo Android.\n" +
                "Abra App Info > Permissoes > Permissoes adicionais e permita " +
                "\"Executar comandos no Termux\" para o mauxSI.\n\n" +
                (e.message ?: e.javaClass.simpleName)
        } catch (e: Exception) {
            "Nao foi possivel falar com o Termux: " +
                (e.message ?: e.javaClass.simpleName)
        }
    }

    fun openTermux(context: Context): String? {
        return try {
            val launch = context.packageManager.getLaunchIntentForPackage(PACKAGE)
                ?: return "Termux nao instalado. Instale pelo F-Droid."
            launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(launch)
            null
        } catch (e: Exception) {
            "Nao foi possivel abrir o Termux: " + (e.message ?: e.javaClass.simpleName)
        }
    }

    fun openTermuxSettings(context: Context): String? {
        return try {
            val intent = Intent().setClassName(
                PACKAGE,
                "com.termux.app.activities.SettingsActivity"
            )
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(intent)
            null
        } catch (e: Exception) {
            "Nao foi possivel abrir os ajustes do Termux: " +
                (e.message ?: e.javaClass.simpleName)
        }
    }

    /** `~/...` vira caminho absoluto do HOME do Termux, para o shell nao depender de expansao. */
    fun normalizeDir(raw: String): String {
        val value = raw.trim().ifEmpty { "~/mauxSI-agente/runtimes/android" }
        return when {
            value == "~" -> HOME
            value.startsWith("~/") -> HOME + value.substring(1)
            else -> value
        }
    }

    private fun buildScript(dir: String, mcpEnabled: Boolean, mcpProject: String): String {
        val quoted = shellQuote(dir)
        val mcpStart = if (mcpEnabled) {
            val config = if (mcpProject.isBlank()) "" else
                normalizeDir(mcpProject).trimEnd('/') + "/mcp_enabled.json"
            val env = if (config.isEmpty()) "" else
                "export MAUXSI_MCP_CONFIG=" + shellQuote(config) + "; "
            env + "python3 mcp_server.py >> \"\$HOME/.mauxsi/mcp.log\" 2>&1 & MCP_PID=\$!; "
        } else {
            ""
        }
        val mcpStop = if (mcpEnabled) {
            "; if [ -n \"\$MCP_PID\" ]; then kill \"\$MCP_PID\" 2>/dev/null; fi"
        } else {
            ""
        }
        return "mkdir -p \"\$HOME/.mauxsi\"; " +
            "cd $quoted || { echo \"mauxSI: pasta do nucleo nao encontrada: $dir\" >&2; exit 127; }; " +
            "command -v python3 >/dev/null 2>&1 || " +
            "{ echo 'mauxSI: python3 nao encontrado no Termux. Rode: pkg install python' >&2; exit 127; }; " +
            "echo \"[\$(date)] iniciando nucleo\" >> \"\$HOME/.mauxsi/core.log\"; " +
            "set -o pipefail; " + mcpStart +
            "python3 server_min.py 2>&1 | tee -a \"\$HOME/.mauxsi/core.log\"" + mcpStop
    }

    private fun shellQuote(value: String): String =
        "'" + value.replace("'", "'\\''") + "'"
}

/** Resultado de uma tentativa de iniciar o nucleo. */
data class CoreStartResult(
    val message: String,
    val exitCode: Int,
    val internalError: Int
)

/**
 * Entrega o resultado do Termux para a tela viva. O servico grava o resultado
 * em preferencias, entao a mensagem sobrevive se a tela for recriada.
 */
object CoreStartBus {
    @Volatile
    var listener: ((CoreStartResult) -> Unit)? = null

    fun publish(result: CoreStartResult) {
        listener?.invoke(result)
    }
}

/**
 * Recebe o bundle do Termux (via PendingIntent), guarda a mensagem exata e
 * avisa a tela. Nao fica rodando: encerra logo depois.
 */
class CoreResultService : Service() {

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        try {
            val result = readResult(intent)
            if (result != null) {
                val prefs = getSharedPreferences("mauxsi", MODE_PRIVATE)
                prefs.edit()
                    .putString(KEY_LAST_RESULT, result.message)
                    .putLong(KEY_LAST_RESULT_AT, System.currentTimeMillis())
                    .apply()
                Log.i("mauxSI", "resultado do nucleo: " + result.message.take(400))
                CoreStartBus.publish(result)
            }
        } catch (e: Exception) {
            Log.e("mauxSI", "falha ao ler resultado do Termux", e)
        }
        stopSelf(startId)
        return START_NOT_STICKY
    }

    private fun readResult(intent: Intent?): CoreStartResult? {
        val bundle: Bundle = intent?.getBundleExtra(TermuxBridge.RESULT_BUNDLE) ?: return null
        val internalError = bundle.getInt(TermuxBridge.RESULT_ERR, Activity.RESULT_OK)
        val errorMessage = bundle.getString(TermuxBridge.RESULT_ERRMSG, "") ?: ""
        val stdout = bundle.getString(TermuxBridge.RESULT_STDOUT, "") ?: ""
        val stderr = bundle.getString(TermuxBridge.RESULT_STDERR, "") ?: ""
        val exitCode = bundle.getInt(TermuxBridge.RESULT_EXIT, 0)

        val message = when {
            internalError != Activity.RESULT_OK -> {
                val base = "O Termux recusou o comando do nucleo."
                val detail = errorMessage.trim().take(2000)
                if (detail.isEmpty()) {
                    base
                } else {
                    base + "\n\n" + detail + hintFor(detail)
                }
            }
            else -> {
                val detail = if (stderr.isNotBlank()) stderr.trim() else stdout.trim()
                val head = if (exitCode != 0) {
                    "O nucleo falhou ao iniciar (exit $exitCode)."
                } else {
                    "O processo do nucleo encerrou (exit 0)."
                }
                if (detail.isEmpty()) head else head + "\n\n" + detail.takeLast(2000)
            }
        }
        return CoreStartResult(message, exitCode, internalError)
    }

    private fun hintFor(detail: String): String {
        val lower = detail.lowercase()
        return when {
            lower.contains("allow-external-apps") || lower.contains("external apps") ->
                "\n\nAtive no Termux: Ajustes > Allow external apps."
            lower.contains("permission") || lower.contains("denied") ->
                "\n\nConfira a permissao do mauxSI em App Info > Permissoes adicionais."
            else -> ""
        }
    }

    companion object {
        const val KEY_LAST_RESULT = "core_last_result"
        const val KEY_LAST_RESULT_AT = "core_last_result_at"
    }
}
