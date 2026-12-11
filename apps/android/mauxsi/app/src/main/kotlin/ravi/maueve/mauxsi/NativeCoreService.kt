package ravi.maueve.mauxsi

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.IBinder
import android.util.Log

/**
 * Servico em primeiro plano do nucleo nativo (v1.11).
 *
 * Sobe o [NativeCore] dentro do proprio app e mantem o servidor
 * 127.0.0.1:8765 vivo enquanto o usuario usa o mauxSI. Nenhum outro
 * app precisa estar instalado, aberto ou com permissao: o "Iniciar
 * nucleo" passa a ser `startService(NativeCoreService)` e o /health
 * responde em seguida, dentro do app.
 *
 * O Termux vira fallback OPCIONAL (nunca obrigatorio): se o usuario ja
 * tem um server_min.py rodando no Termux na mesma porta, o servico
 * nativo nao sobe por cima — o /health ja responde e o app usa o que
 * esta la. A tela nunca mais mostra "Termux nao instalado" como erro
 * que impede o app de funcionar.
 *
 * Manifest: declarar o servico + FOREGROUND_SERVICE (ver PR).
 */
class NativeCoreService : Service() {

    companion object {
        const val ACTION_START = "ravi.maueve.mauxsi.START_NATIVE_CORE"
        const val ACTION_STOP = "ravi.maueve.mauxsi.STOP_NATIVE_CORE"
        const val CHANNEL_ID = "mauxsi_core"
        const val NOTIFICATION_ID = 1001

        @Volatile var core: NativeCore? = null
            private set

        @Volatile var mcp: NativeMcpServer? = null
            private set

        @Volatile var lastError: String = ""
            private set

        fun start(context: Context) {
            val intent = Intent(context, NativeCoreService::class.java).setAction(ACTION_START)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(intent)
            } else {
                context.startService(intent)
            }
        }

        fun stop(context: Context) {
            context.startService(
                Intent(context, NativeCoreService::class.java).setAction(ACTION_STOP)
            )
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                mcp?.stop()
                mcp = null
                core?.stopHttp()
                core = null
                WhatsAppWebhookServer.stop()
                stopForeground(true)
                stopSelf(startId)
                return START_NOT_STICKY
            }
            else -> {
                if (core == null) {
                    val prefs = getSharedPreferences("mauxsi_router", MODE_PRIVATE)
                    val projectFolder = prefs.getString(RouterPrefs.KEY_PROJECT_FOLDER, null)
                    val native = NativeCore(filesDir, projectFolder)
                    if (native.startHttp()) {
                        lastError = ""
                        Log.i("mauxSI", "nucleo nativo online em 127.0.0.1:8765")
                    } else {
                        lastError = "Nao foi possivel abrir a porta 127.0.0.1:8765. " +
                            "Outro nucleo ja esta rodando nessa porta (Termux?) — o app vai usa-lo."
                        Log.w("mauxSI", lastError)
                    }
                    // Mesmo sem o HTTP de 8765, o objeto serve o MCP de 8766.
                    core = native
                }
                // MCP proprio: so sobe com a chave ligada e com token colado.
                val mcpPrefs = McpServer(this)
                if (mcp == null && mcpPrefs.isEnabled()) {
                    val server = NativeMcpServer(
                        core = core ?: NativeCore(filesDir, null),
                        tokenProvider = { mcpPrefs.token() },
                        enabledTools = { mcpPrefs.isToolEnabled(it) }
                    )
                    if (server.start()) {
                        mcp = server
                        Log.i("mauxSI", "MCP proprio online em 127.0.0.1:8766/mcp")
                    } else {
                        Log.w("mauxSI", "MCP proprio nao subiu: ${server.lastError}")
                    }
                }
                startForeground(NOTIFICATION_ID, notification())
                if (WhatsAppBridge.isEnabled(this) &&
                    WhatsAppBridge.mode(this) == WhatsAppBridge.MODE_CLOUD
                ) {
                    WhatsAppWebhookServer.ensureStarted(this)
                }
                return START_STICKY
            }
        }
    }

    private fun notification(): Notification {
        val manager = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID, "Nucleo mauxSI", NotificationManager.IMPORTANCE_LOW
            )
            manager.createNotificationChannel(channel)
        }
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setContentTitle("mauxSI — nucleo ativo")
            .setContentText("O cerebro roda dentro do app (127.0.0.1:8765).")
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .build()
    }

    override fun onDestroy() {
        mcp?.stop()
        mcp = null
        core?.stopHttp()
        core = null
        WhatsAppWebhookServer.stop()
        super.onDestroy()
    }
}
