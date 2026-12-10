package ravi.maueve.mauxsi

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.RemoteInput
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import org.json.JSONObject
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Conector do WhatsApp do mauxSI (nosso codigo, sem SDK de terceiros).
 *
 * Como funciona, sem root e sem API interna:
 * 1. O usuario concede "Acesso a notificacoes" ao mauxSI.
 * 2. Quando chega uma mensagem, o Android entrega a notificacao para este
 *    servico. So lemos o texto e o nome da conversa.
 * 3. Se a mensagem for uma ordem (prefixo "mauxsi" ou chat permitido), o
 *    agente responde e a resposta e enviada pelo proprio botao "Responder"
 *    da notificacao (RemoteInput), que e uma API publica do Android.
 *
 * O conector nasce DESLIGADO. Sem a permissao e sem a chave ligada, nada
 * e lido e nada e enviado. Nenhum token, chave ou conversa vai para log.
 */
object WhatsAppBridge {

    const val PREFS = "mauxsi_whatsapp"
    const val KEY_ENABLED = "enabled"
    const val KEY_CHAT = "chat"
    const val KEY_PREFIX = "prefix"
    const val KEY_REPLY = "reply"
    const val DEFAULT_PREFIX = "mauxsi"

    private val lastSeen = ConcurrentHashMap<String, String>()
    private val ourReplies = ConcurrentHashMap<String, Long>()

    fun prefs(context: Context) =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun isEnabled(context: Context): Boolean = prefs(context).getBoolean(KEY_ENABLED, false)

    fun setEnabled(context: Context, value: Boolean) {
        prefs(context).edit().putBoolean(KEY_ENABLED, value).apply()
    }

    fun chatFilter(context: Context): String =
        prefs(context).getString(KEY_CHAT, "") ?: ""

    fun setChatFilter(context: Context, value: String) {
        prefs(context).edit().putString(KEY_CHAT, value.trim()).apply()
    }

    fun prefix(context: Context): String =
        (prefs(context).getString(KEY_PREFIX, DEFAULT_PREFIX) ?: DEFAULT_PREFIX)
            .trim().ifEmpty { DEFAULT_PREFIX }

    fun setPrefix(context: Context, value: String) {
        prefs(context).edit().putString(KEY_PREFIX, value.trim().ifEmpty { DEFAULT_PREFIX }).apply()
    }

    fun replyEnabled(context: Context): Boolean = prefs(context).getBoolean(KEY_REPLY, true)

    fun setReplyEnabled(context: Context, value: Boolean) {
        prefs(context).edit().putBoolean(KEY_REPLY, value).apply()
    }

    fun hasNotificationAccess(context: Context): Boolean {
        val flat = Settings.Secure.getString(
            context.contentResolver, "enabled_notification_listeners"
        ) ?: return false
        val me = ComponentName(context, WhatsAppNotificationService::class.java)
        return flat.split(":").any {
            val cn = ComponentName.unflattenFromString(it)
            cn != null && cn.packageName == me.packageName && cn.className == me.className
        }
    }

    fun openNotificationSettings(context: Context) {
        val intent = Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
    }

    /** Texto curto de diagnostico para a tela e para o comando /status. */
    fun statusLine(context: Context): String {
        val on = if (isEnabled(context)) "ligado" else "desligado"
        val access = if (hasNotificationAccess(context)) "acesso OK" else "sem acesso a notificacoes"
        val chat = chatFilter(context).ifEmpty { "qualquer conversa com o prefixo" }
        return "WhatsApp: $on, $access. Prefixo: ${prefix(context)}. Chat: $chat."
    }

    /**
     * Decide se a notificacao vira comando e qual texto seguir.
     * Retorna null quando deve ignorar.
     */
    fun commandFrom(sbn: StatusBarNotification): Pair<String, String>? {
        val context = appContext ?: return null
        if (!isEnabled(context)) return null
        if (sbn.packageName != "com.whatsapp" && sbn.packageName != "com.whatsapp.w4b") return null

        val extras = sbn.notification.extras ?: return null
        val chat = extras.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE)?.toString()
            ?: extras.getCharSequence(Notification.EXTRA_TITLE)?.toString()
            ?: ""
        val sender = extras.getCharSequence(Notification.EXTRA_TITLE_BIG)?.toString()
            ?: extras.getCharSequence("android.subText")?.toString()
            ?: ""

        var text = latestMessage(extras)
        if (text.isEmpty()) {
            text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString() ?: ""
        }
        text = text.trim()
        if (text.isEmpty()) return null
        if (sender in setOf("Você", "Voce", "Eu", "You", "Me")) return null
        if (ourReplies.containsKey(text)) return null

        val filter = chatFilter(context)
        val inAllowedChat = filter.isNotEmpty() && chat.equals(filter, ignoreCase = true)
        val prefix = prefix(context)
        val starts = text.lowercase().startsWith(prefix.lowercase())
        if (!inAllowedChat && !starts) return null
        if (starts) {
            text = text.substring(prefix.length).trim()
            text = text.removePrefix(":").removePrefix(",").trim()
        }
        if (text.isEmpty()) return null

        val key = sbn.key + "|" + text
        if (lastSeen.put(key, text) != null) return null
        if (lastSeen.size > 80) lastSeen.clear()
        return chat to text
    }

    private fun latestMessage(extras: Bundle): String {
        val raw = extras.getParcelableArray(Notification.EXTRA_MESSAGES) ?: return ""
        var best = ""
        for (i in raw.indices) {
            val bundle = raw[i] as? Bundle ?: continue
            val value = bundle.getCharSequence("text")?.toString()?.trim() ?: continue
            if (value.isNotEmpty()) best = value
        }
        return best
    }

    /** Envia a resposta pelo botao Responder da notificacao (RemoteInput). */
    fun reply(sbn: StatusBarNotification, text: String): Boolean {
        if (!replyEnabled(appContext ?: return false)) return false
        val actions = sbn.notification.actions ?: return false
        for (action in actions) {
            val inputs = action.remoteInputs ?: continue
            if (inputs.isEmpty()) continue
            return try {
                val intent = Intent()
                val results = Bundle()
                for (input in inputs) results.putCharSequence(input.resultKey, text)
                RemoteInput.addResultsToIntent(inputs, intent, results)
                if (Build.VERSION.SDK_INT >= 28) {
                    RemoteInput.setResultsSource(intent, RemoteInput.SOURCE_FREE_FORM_INPUT)
                }
                action.actionIntent.send(appContext ?: return false, 0, intent)
                ourReplies[text] = System.currentTimeMillis()
                if (ourReplies.size > 40) ourReplies.clear()
                true
            } catch (e: Exception) {
                Log.w("mauxSI", "WhatsApp: falha ao responder pela notificacao")
                false
            }
        }
        return false
    }

    /** Fallback quando a notificacao ja sumiu: mostra a resposta no mauxSI. */
    fun postFallback(context: Context, chat: String, text: String) {
        try {
            val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            val channel = "mauxsi_whatsapp"
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                manager.createNotificationChannel(
                    NotificationChannel(channel, "WhatsApp (mauxSI)", NotificationManager.IMPORTANCE_DEFAULT)
                )
            }
            val open = context.packageManager.getLaunchIntentForPackage(context.packageName)
            val pending = if (open != null) {
                val flags = PendingIntent.FLAG_UPDATE_CURRENT or
                    (if (Build.VERSION.SDK_INT >= 23) PendingIntent.FLAG_IMMUTABLE else 0)
                PendingIntent.getActivity(context, 0, open, flags)
            } else null
            val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                Notification.Builder(context, channel)
            } else {
                @Suppress("DEPRECATION")
                Notification.Builder(context)
            }
            builder.setSmallIcon(android.R.drawable.ic_dialog_email)
                .setContentTitle("mauxSI · resposta para " + chat.ifEmpty { "WhatsApp" })
                .setContentText(text)
                .setStyle(Notification.BigTextStyle().bigText(text))
                .setAutoCancel(true)
            if (pending != null) builder.setContentIntent(pending)
            manager.notify(7301, builder.build())
        } catch (e: Exception) {
            Log.w("mauxSI", "WhatsApp: nao consegui mostrar a resposta")
        }
    }

    @Volatile
    var appContext: Context? = null

    /**
     * Executa a ordem vinda do WhatsApp. Comandos diretos usam o nucleo;
     * texto livre passa pelo mesmo agente do app (provedor escolhido ou
     * modelo local), com ferramentas de leitura automaticas e escrita
     * sempre barrada por aprovacao.
     */
    fun answer(context: Context, command: String): String {
        val clean = command.trim()
        if (clean.isEmpty()) return ""
        val lower = clean.lowercase()
        if (lower == "/ajuda" || lower == "ajuda" || lower == "/help") {
            return helpText(context)
        }
        if (lower == "/status" || lower == "status") {
            return liveStatus(context)
        }
        if (lower.startsWith("/ler ") || lower.startsWith("/read ")) {
            val path = clean.substringAfter(' ').trim()
            return runTool(context, "read_file", JSONObject().put("path", path))
        }
        if (lower.startsWith("/listar ") || lower.startsWith("/ls ")) {
            val path = clean.substringAfter(' ').trim()
            return runTool(context, "list_dir", JSONObject().put("path", path))
        }
        if (lower.startsWith("/buscar ") || lower.startsWith("/search ")) {
            val rest = clean.substringAfter(' ').trim()
            val pattern = rest.substringBefore(' ').trim()
            val path = rest.substringAfter(' ', "").trim().ifEmpty { "." }
            return runTool(
                context, "search_text",
                JSONObject().put("pattern", pattern).put("path", path)
            )
        }
        if (lower.startsWith("/ferramenta ") || lower.startsWith("/tool ")) {
            val rest = clean.substringAfter(' ').trim()
            val name = rest.substringBefore(' ').trim()
            val args = rest.substringAfter(' ', "{}").trim().ifEmpty { "{}" }
            return try {
                runTool(context, name, JSONObject(args))
            } catch (e: Exception) {
                "JSON invalido. Exemplo: /ferramenta list_dir {\"path\":\".\"}"
            }
        }
        return chat(context, clean)
    }

    private fun helpText(context: Context): String = """
        mauxSI no WhatsApp
        • mauxsi <ordem>: conversa ou tarefa
        • /status: nucleo, modelo e conector
        • /ler <caminho>: le um arquivo
        • /listar <pasta>: lista arquivos
        • /buscar <texto> [pasta]: procura texto
        • /ferramenta <nome> {json}: chama uma ferramenta
        Escrita, execucao e exclusao continuam exigindo aprovacao no app.
    """.trimIndent()

    private fun liveStatus(context: Context): String {
        val core = NativeCoreService.core
        val coreLine = if (core != null) "nucleo nativo 8765 ativo" else "nucleo 8765 parado"
        val model = if (LlamaEngine.isLoaded()) {
            "modelo local: " + LlamaEngine.loadedModel().substringAfterLast('/')
        } else {
            "modelo local: nenhum carregado"
        }
        return statusLine(context) + "\n" + coreLine + "\n" + model
    }

    private fun runTool(context: Context, name: String, args: JSONObject): String {
        val core = NativeCoreService.core
            ?: return "Nucleo parado. Abra o mauxSI e toque em Iniciar nucleo."
        return try {
            val result = core.run(name, args, false)
            if (result.optBoolean("ok", false)) {
                result.opt("output")?.toString() ?: "(sem saida)"
            } else {
                val error = result.optString("error", "falhou")
                if (error == "approval_required") {
                    "Essa acao exige aprovacao no app. Abra o mauxSI para confirmar."
                } else {
                    "Erro: " + error
                }
            }
        } catch (e: Exception) {
            "Erro ao executar: " + (e.message ?: e.javaClass.simpleName)
        }
    }

    private val histories = ConcurrentHashMap<String, MutableList<ChatMsg>>()

    @Synchronized
    private fun chat(context: Context, text: String): String {
        if (!LlamaEngine.isLoaded() && !hasOnlineProvider(context)) {
            return "Nenhum modelo pronto. Abra o mauxSI, carregue um GGUF ou configure " +
                "um provedor; depois mande a ordem de novo."
        }
        val history = histories.getOrPut("whatsapp") { mutableListOf() }
        synchronized(history) {
            if (history.size > 24) history.subList(0, history.size - 24).clear()
        }
        val (provider, key, model) = chooseProvider(context)
        val base = "http://127.0.0.1:8765"
        val listener = object : AgentRunner.Listener {
            @Volatile var last = ""
            @Volatile var error = ""
            val done = CountDownLatch(1)

            override fun onAssistantDelta(textDelta: String) {}
            override fun onAssistantDone(textDone: String) {
                if (textDone.isNotBlank()) last = textDone
            }
            override fun onToolStart(call: ToolCallReq, spec: ToolSpec) {}
            override fun onToolDenied(call: ToolCallReq) {}
            override fun onToolResult(call: ToolCallReq, ok: Boolean, output: String) {}
            override fun onFinished(steps: Int, durationMs: Long, toolsUsed: List<String>) {
                done.countDown()
            }
            override fun onError(message: String) {
                error = message
                done.countDown()
            }
        }
        val runner = AgentRunner(
            baseUrl = base,
            provider = provider,
            apiKey = key,
            model = model,
            messages = history,
            maxSteps = 4,
            allowTools = NativeCoreService.core != null,
            listener = listener
        )
        runner.start(text, approve = { _, spec -> spec.risk == "READ" })
        val finished = listener.done.await(120, TimeUnit.SECONDS)
        if (!finished) {
            runner.stop()
            return "Demorou demais para responder. Tente uma ordem mais curta."
        }
        if (listener.error.isNotBlank()) return "Nao consegui: " + listener.error
        return listener.last.trim().ifEmpty { "Concluido, mas o modelo nao devolveu texto." }
    }

    private fun hasOnlineProvider(context: Context): Boolean {
        val store = ExtensionStore(context)
        return store.loadProviders().any {
            it.kind != "local" && it.secretName.isNotEmpty() &&
                SecureStore(context).get(it.secretName)?.isNotBlank() == true
        }
    }

    private fun chooseProvider(context: Context): Triple<Provider, String?, String> {
        val store = ExtensionStore(context)
        val providers = store.loadProviders()
        val local = providers.firstOrNull { it.kind == "local" } ?: store.localProvider()
        if (LlamaEngine.isLoaded()) return Triple(local, null, local.model)
        val online = providers.firstOrNull {
            it.kind != "local" && it.secretName.isNotEmpty() &&
                SecureStore(context).get(it.secretName)?.isNotBlank() == true
        }
        if (online != null) {
            return Triple(online, SecureStore(context).get(online.secretName), online.model)
        }
        return Triple(local, null, local.model)
    }
}

/**
 * Servico de notificacoes: a unica porta de entrada do WhatsApp.
 * Declarado no manifesto com BIND_NOTIFICATION_LISTENER_SERVICE; o usuario
 * liga em Ajustes > Acesso a notificacoes.
 */
class WhatsAppNotificationService : NotificationListenerService() {

    override fun onCreate() {
        super.onCreate()
        WhatsAppBridge.appContext = applicationContext
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        val notification = sbn ?: return
        WhatsAppBridge.appContext = applicationContext
        if (!WhatsAppBridge.isEnabled(this)) return
        val pair = WhatsAppBridge.commandFrom(notification) ?: return
        val chat = pair.first
        val command = pair.second
        Thread {
            val answer = try {
                WhatsAppBridge.answer(applicationContext, command)
            } catch (e: Exception) {
                "Nao consegui executar: " + (e.message ?: e.javaClass.simpleName)
            }
            if (answer.isBlank()) return@Thread
            if (!WhatsAppBridge.reply(notification, answer)) {
                WhatsAppBridge.postFallback(applicationContext, chat, answer)
            }
        }.start()
    }
}
