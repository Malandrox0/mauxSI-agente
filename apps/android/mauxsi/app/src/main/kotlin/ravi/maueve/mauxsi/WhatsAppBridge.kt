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
import android.util.Base64
import android.util.Log
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Conector de WhatsApp do mauxSI (v1.15).
 *
 * Tres transportes, escolhidos em Extensoes > Conectores:
 *  - notifications: Acesso a notificacoes + botao Responder (fallback);
 *  - cloud: WhatsApp Business Cloud API (webhook + Graph API);
 *  - bridge: ponte Baileys no PC (protocolo WhatsApp Web multi-dispositivo).
 *
 * Regras de ouro, em qualquer transporte:
 *  - o mauxSI nao responde como se fosse o dono;
 *  - terceiros recebem RASCUNHO; nada sai sem aprovacao do dono;
 *  - o chat do dono (numero ou titulo) e o unico com resposta direta;
 *  - sem permissao/chave, nada e lido e nada e enviado;
 *  - nenhuma conversa, token ou chave vai para log.
 */
object WhatsAppBridge {

    const val PREFS = "mauxsi_whatsapp"
    const val KEY_ENABLED = "enabled"
    const val KEY_CHAT = "chat"
    const val KEY_PREFIX = "prefix"
    const val KEY_REPLY = "reply"
    const val KEY_MODE = "mode"
    const val KEY_OWNER = "owner"
    const val KEY_AUTO_REACTION = "auto_reaction"
    const val KEY_BRIDGE_URL = "bridge_url"
    const val BRIDGE_TOKEN = "bridge_token"
    const val DEFAULT_PREFIX = "mauxsi"
    const val DEFAULT_BRIDGE_URL = "http://127.0.0.1:8770"

    const val MODE_NOTIFICATIONS = "notifications"
    const val MODE_CLOUD = "cloud"
    const val MODE_BRIDGE = "bridge"

    data class WaReply(
        val text: String,
        val reaction: String = "",
        val buttons: List<String> = emptyList(),
        val kind: String = "text",
        val mediaPath: String = "",
        val direct: Boolean = true,
        val draftId: String = ""
    )

    private val lastSeen = ConcurrentHashMap<String, String>()
    private val ourReplies = ConcurrentHashMap<String, Long>()
    private val histories = ConcurrentHashMap<String, MutableList<ChatMsg>>()
    private val pendingReactions = ConcurrentHashMap<String, String>()
    private val sentIds = ConcurrentHashMap<String, String>()
    private val draftNoticeIds = ConcurrentHashMap<String, String>()

    @Volatile
    var appContext: Context? = null

    fun prefs(context: Context) =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    // ------------------------------------------------------------------
    // Configuracoes
    // ------------------------------------------------------------------

    fun isEnabled(context: Context): Boolean = prefs(context).getBoolean(KEY_ENABLED, false)

    fun setEnabled(context: Context, value: Boolean) {
        prefs(context).edit().putBoolean(KEY_ENABLED, value).apply()
    }

    fun chatFilter(context: Context): String = prefs(context).getString(KEY_CHAT, "") ?: ""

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

    fun autoReaction(context: Context): Boolean = prefs(context).getBoolean(KEY_AUTO_REACTION, true)

    fun setAutoReaction(context: Context, value: Boolean) {
        prefs(context).edit().putBoolean(KEY_AUTO_REACTION, value).apply()
    }

    fun mode(context: Context): String {
        val valor = prefs(context).getString(KEY_MODE, MODE_NOTIFICATIONS) ?: MODE_NOTIFICATIONS
        return if (valor in setOf(MODE_NOTIFICATIONS, MODE_CLOUD, MODE_BRIDGE)) valor else MODE_NOTIFICATIONS
    }

    fun setMode(context: Context, value: String) {
        val modo = if (value in setOf(MODE_NOTIFICATIONS, MODE_CLOUD, MODE_BRIDGE)) value else MODE_NOTIFICATIONS
        prefs(context).edit().putString(KEY_MODE, modo).apply()
        if (modo == MODE_CLOUD) WhatsAppWebhookServer.ensureStarted(context)
    }

    fun owner(context: Context): String = prefs(context).getString(KEY_OWNER, "") ?: ""

    fun setOwner(context: Context, value: String) {
        prefs(context).edit().putString(KEY_OWNER, value.trim()).apply()
    }

    fun bridgeUrl(context: Context): String =
        (prefs(context).getString(KEY_BRIDGE_URL, DEFAULT_BRIDGE_URL) ?: DEFAULT_BRIDGE_URL)
            .trim().ifEmpty { DEFAULT_BRIDGE_URL }

    fun setBridgeUrl(context: Context, value: String) {
        prefs(context).edit().putString(KEY_BRIDGE_URL, value.trim().ifEmpty { DEFAULT_BRIDGE_URL }).apply()
    }

    fun bridgeToken(context: Context): String = SecureStore(context).get(BRIDGE_TOKEN) ?: ""

    fun setBridgeToken(context: Context, value: String) {
        SecureStore(context).put(BRIDGE_TOKEN, value.trim())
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

    /** Chamado na abertura do app: sobe o webhook quando o Cloud esta ligado. */
    fun bootstrap(context: Context) {
        if (isEnabled(context) && mode(context) == MODE_CLOUD) {
            WhatsAppWebhookServer.ensureStarted(context)
        }
        if (!isEnabled(context)) WhatsAppWebhookServer.stop()
    }

    fun openNotificationSettings(context: Context) {
        val intent = Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
    }

    // ------------------------------------------------------------------
    // Conexao em um toque (tela principal do conector)
    // ------------------------------------------------------------------

    @Volatile private var resumeRefresh = false
    @Volatile private var autoOpenWhatsApp = false

    private fun requestResumeRefresh() {
        resumeRefresh = true
    }

    /**
     * A MainActivity chama no onResume. Se o usuario saiu para autorizar o
     * acesso, ao voltar o WhatsApp abre uma vez; depois disso o cartao so
     * mostra "Conectado".
     */
    fun consumeResumeRefresh(context: Context): Boolean {
        val pendente = resumeRefresh
        resumeRefresh = false
        if (pendente && autoOpenWhatsApp) {
            autoOpenWhatsApp = false
            if (isEnabled(context) && mode(context) == MODE_NOTIFICATIONS &&
                hasNotificationAccess(context)
            ) {
                openWhatsApp(context)
            }
        }
        return pendente
    }

    fun hasWhatsApp(context: Context): Boolean {
        val pm = context.packageManager
        return pm.getLaunchIntentForPackage("com.whatsapp") != null ||
            pm.getLaunchIntentForPackage("com.whatsapp.w4b") != null
    }

    /**
     * Abre o WhatsApp instalado. Sem WhatsApp, nao abre navegador nem site
     * nenhum: devolve false e o app avisa. Assim o botao unico nunca joga o
     * usuario num Chrome vazio por engano.
     */
    fun openWhatsApp(context: Context): Boolean {
        val pm = context.packageManager
        val intent = pm.getLaunchIntentForPackage("com.whatsapp")
            ?: pm.getLaunchIntentForPackage("com.whatsapp.w4b")
            ?: return false
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try {
            context.startActivity(intent)
            true
        } catch (_: Exception) {
            false
        }
    }

    /** O transporte escolhido tem o minimo para funcionar. */
    fun transportReady(context: Context): Boolean = when (mode(context)) {
        MODE_CLOUD -> WaCloudConfigStore.load(context).ready()
        MODE_BRIDGE -> bridgeToken(context).isNotBlank()
        else -> hasNotificationAccess(context)
    }

    /** "Conectado" so quando o transporte ativo esta de fato pronto. */
    fun isConnected(context: Context): Boolean = when (mode(context)) {
        MODE_CLOUD -> isEnabled(context) &&
            WaCloudConfigStore.load(context).ready() &&
            WhatsAppWebhookServer.isRunning
        MODE_BRIDGE -> isEnabled(context) && bridgeToken(context).isNotBlank()
        else -> isEnabled(context) && hasNotificationAccess(context)
    }

    /**
     * Um toque: liga o conector, pede o acesso a notificacoes quando falta e
     * abre o WhatsApp. O transporte simples (notificacoes) e o padrao; quem
     * configurou Cloud/Ponte no Avancado continua no transporte escolhido.
     */
    fun connect(context: Context): Boolean {
        if (mode(context) != MODE_NOTIFICATIONS && !transportReady(context)) {
            setMode(context, MODE_NOTIFICATIONS)
        }
        if (mode(context) == MODE_NOTIFICATIONS && !hasWhatsApp(context)) {
            return false
        }
        setEnabled(context, true)
        requestResumeRefresh()
        return when (mode(context)) {
            MODE_CLOUD -> {
                WhatsAppWebhookServer.ensureStarted(context)
                true
            }
            MODE_BRIDGE -> true
            else -> {
                if (!hasNotificationAccess(context)) {
                    autoOpenWhatsApp = true
                    openNotificationSettings(context)
                    true
                } else {
                    openWhatsApp(context)
                }
            }
        }
    }

    fun disconnect(context: Context) {
        setEnabled(context, false)
        WhatsAppWebhookServer.stop()
    }

    fun connectionNumber(context: Context): String = owner(context).trim()

    fun modeLabel(context: Context): String = when (mode(context)) {
        MODE_CLOUD -> "Cloud API"
        MODE_BRIDGE -> "Ponte Baileys"
        else -> "Notificacoes"
    }

    fun statusLine(context: Context): String {
        val on = if (isEnabled(context)) "ligado" else "desligado"
        val acesso = if (hasNotificationAccess(context)) "acesso OK" else "sem acesso a notificacoes"
        val dono = owner(context).ifEmpty { "nao definido (terceiros viram rascunho)" }
        val pendentes = try { WaDraftStore.list(context).size } catch (_: Exception) { 0 }
        val transporte = when (mode(context)) {
            MODE_CLOUD -> {
                val config = WaCloudConfigStore.load(context)
                if (config.ready()) "Cloud API pronta" else "Cloud API sem telefone/token"
            }
            MODE_BRIDGE -> {
                val url = bridgeUrl(context)
                "ponte em $url" + if (bridgeToken(context).isNotBlank()) "" else " (sem token)"
            }
            else -> acesso
        }
        return "WhatsApp: $on · ${modeLabel(context)} · $transporte. Dono: $dono. " +
            "Rascunhos pendentes: $pendentes."
    }

    /** Diagnostico usado pelo botao Testar conector. */
    fun test(context: Context): String {
        val linhas = mutableListOf<String>()
        linhas.add(statusLine(context))
        when (mode(context)) {
            MODE_CLOUD -> {
                val config = WaCloudConfigStore.load(context)
                linhas.add(
                    if (config.ready()) {
                        "Webhook local: http://${WhatsAppWebhookServer.HOST}:${WhatsAppWebhookServer.PORT}${WhatsAppWebhookServer.PATH}"
                    } else {
                        "Preencha ID do numero e token permanente da Cloud API."
                    }
                )
                linhas.add(
                    if (WhatsAppWebhookServer.isRunning) "Receptor do webhook: ativo"
                    else "Receptor do webhook: parado" +
                        (if (WhatsAppWebhookServer.lastError.isNotBlank()) " (" + WhatsAppWebhookServer.lastError + ")" else "")
                )
                if (config.publicUrl.isNotBlank()) linhas.add("URL publica: " + config.publicUrl)
            }
            MODE_BRIDGE -> linhas.add(WaBridgeClient.status(context))
            else -> linhas.add(
                if (hasNotificationAccess(context)) "Acesso a notificacoes concedido."
                else "Conceda Acesso a notificacoes para o mauxSI."
            )
        }
        return linhas.joinToString("\n")
    }

    // ------------------------------------------------------------------
    // Notificacoes (fallback local)
    // ------------------------------------------------------------------

    fun commandFrom(sbn: StatusBarNotification): Pair<String, String>? {
        val context = appContext ?: return null
        if (!isEnabled(context)) return null
        if (sbn.packageName != "com.whatsapp" && sbn.packageName != "com.whatsapp.w4b") return null
        if (mode(context) != MODE_NOTIFICATIONS) return null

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
        val starts = text.lowercase().startsWith(prefix(context).lowercase())
        if (!inAllowedChat && !starts) return null
        if (starts) {
            text = text.substring(prefix(context).length).trim()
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

    private fun notifyOwner(context: Context, title: String, text: String) {
        try {
            val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            val channel = "mauxsi_whatsapp_owner"
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                manager.createNotificationChannel(
                    NotificationChannel(channel, "mauxSI · aprovacoes", NotificationManager.IMPORTANCE_HIGH)
                )
            }
            val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                Notification.Builder(context, channel)
            } else {
                @Suppress("DEPRECATION")
                Notification.Builder(context)
            }
            builder.setSmallIcon(android.R.drawable.ic_dialog_alert)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(Notification.BigTextStyle().bigText(text))
                .setAutoCancel(true)
            manager.notify(7302, builder.build())
        } catch (_: Exception) {
        }
    }

    // ------------------------------------------------------------------
    // Entrada
    // ------------------------------------------------------------------

    fun onNotification(sbn: StatusBarNotification) {
        val context = appContext ?: return
        if (!isEnabled(context)) return
        val pair = commandFrom(sbn) ?: return
        val chat = pair.first
        val command = pair.second
        Thread {
            try {
                val incoming = WaIncoming(
                    id = "notif-" + System.currentTimeMillis(),
                    chatId = chat,
                    chatName = chat,
                    senderId = "",
                    senderName = chat,
                    text = command,
                    fromOwner = isDirectChat(context, chat, chat),
                    fromNotification = true
                )
                val result = process(context, incoming, sbn)
                if (result.isNotBlank()) {
                    // process() ja respondeu pela notificacao; nada a repetir.
                }
            } catch (e: Exception) {
                postFallback(context, chat, "Nao consegui executar: " + (e.message ?: e.javaClass.simpleName))
            }
        }.start()
    }

    /** Chamado pelo servidor de webhook da Cloud API. */
    fun onCloudPayload(context: Context, raw: String) {
        if (!isEnabled(context) || mode(context) != MODE_CLOUD) return
        for (evento in WaCloud.parseEvents(raw)) {
            when (evento) {
                is WaEvent.Message -> {
                    val dono = owner(context)
                    val incoming = evento.incoming.copy(
                        fromOwner = dono.isNotBlank() && WaText.sameNumber(dono, evento.incoming.senderId)
                    )
                    val anexos = incoming.attachments.map { anexo ->
                        if (anexo.id.isBlank()) anexo else {
                            val arquivo = WaCloud.downloadMedia(context, anexo.id, anexo.filename)
                            if (arquivo == null) anexo else anexo.copy(localPath = arquivo.absolutePath)
                        }
                    }
                    Thread {
                        try {
                            process(context, incoming.copy(attachments = anexos), null)
                        } catch (e: Exception) {
                            Log.w("mauxSI", "WhatsApp Cloud: falha ao processar mensagem")
                        }
                    }.start()
                }
                is WaEvent.Reaction -> onReaction(context, evento)
                is WaEvent.Status -> {
                    if (evento.status == "failed") {
                        Log.w("mauxSI", "WhatsApp Cloud: envio falhou")
                    }
                }
            }
        }
    }

    private fun onReaction(context: Context, evento: WaEvent.Reaction) {
        val dono = owner(context)
        val doDono = dono.isNotBlank() && WaText.sameNumber(dono, evento.from)
        if (doDono) {
            val draftId = draftNoticeIds[evento.messageId]
            if (draftId != null && (evento.emoji == "👍" || evento.emoji == "❤️")) {
                val resultado = approveDraft(context, draftId, true)
                notifyOwner(
                    context,
                    if (resultado.ok) "Rascunho aprovado" else "Falha ao aprovar",
                    if (resultado.ok) "Enviado para o chat." else (resultado.error.ifBlank { "erro" })
                )
                return
            }
        }
        pendingReactions[evento.chatId] = evento.emoji + " em " + evento.messageId
        val history = histories[evento.chatId]
        if (history != null) {
            synchronized(history) {
                history.add(ChatMsg("user", "[reacao recebida: ${evento.emoji}]"))
                if (history.size > 30) history.removeAt(0)
            }
        }
    }

    /**
     * Processa uma mensagem e devolve o texto que foi (ou seria) enviado.
     * O envio real acontece aqui; quem chama so mostra o resultado.
     */
    fun process(context: Context, incoming: WaIncoming, notification: StatusBarNotification?): String {
        if (!isEnabled(context)) return ""
        if (!shouldHandle(context, incoming)) return ""
        val dono = owner(context)
        val fromOwner = incoming.fromOwner ||
            (dono.isNotBlank() && WaText.sameNumber(dono, incoming.senderId))
        val direct = fromOwner || isDirectChat(context, incoming.chatId, incoming.chatName)

        val commandText = WaText.commandOf(
            prefix(context),
            incoming.text,
            allowWithoutPrefix = direct
        ) ?: ""
        if (commandText.isBlank() && incoming.attachments.isEmpty()) return ""

        val reply = compose(context, incoming, commandText, fromOwner, direct, notification)
        if (reply.text.isBlank() && reply.mediaPath.isBlank() && reply.reaction.isBlank()) return ""

        if (reply.reaction.isNotBlank() && incoming.id.isNotBlank() && !incoming.fromNotification) {
            Thread { deliverReaction(context, incoming.chatId, incoming.id, reply.reaction, null) }.start()
        }

        if (!direct) {
            val draft = WaDraftStore.create(
                context = context,
                chatId = incoming.chatId,
                chatName = incoming.chatName,
                text = reply.text,
                quoteId = incoming.id,
                kind = reply.kind,
                mediaPath = reply.mediaPath,
                buttons = reply.buttons
            )
            val aviso = "Rascunho ${draft.id} para ${WaText.truncateChat(incoming.chatName)}:\n" +
                draft.preview(320) + "\n\nResponda /aprovar ${draft.id} ou /cancelar ${draft.id}."
            notifyOwner(context, "mauxSI · aprovacao pendente", aviso)
            if (mode(context) != MODE_NOTIFICATIONS) {
                rememberDraftNotice(context, incoming.chatId, draft.id, aviso)
            }
            return ""
        }

        val envio = deliver(context, incoming.chatId, reply, incoming.id, notification)
        if (!envio.ok && reply.text.isNotBlank()) {
            postFallback(
                context,
                incoming.chatName,
                reply.text + (if (envio.error.isNotBlank()) "\n(nao enviado: ${envio.error})" else "")
            )
        }
        return reply.text
    }

    private fun shouldHandle(context: Context, incoming: WaIncoming): Boolean {
        if (incoming.text.isBlank() && incoming.attachments.isEmpty()) return false
        val dono = owner(context)
        if (dono.isNotBlank() && WaText.sameNumber(dono, incoming.senderId)) return true
        if (isDirectChat(context, incoming.chatId, incoming.chatName)) return true
        val starts = incoming.text.lowercase().startsWith(prefix(context).lowercase())
        return starts
    }

    private fun isDirectChat(context: Context, chatId: String, chatName: String): Boolean {
        val dono = owner(context)
        if (dono.isNotBlank()) {
            if (WaText.sameNumber(dono, chatId) || dono.equals(chatName, ignoreCase = true)) return true
        }
        val filtro = chatFilter(context)
        if (filtro.isBlank()) return false
        return filtro.equals(chatId, ignoreCase = true) || filtro.equals(chatName, ignoreCase = true)
    }

    private fun rememberDraftNotice(context: Context, chatId: String, draftId: String, aviso: String) {
        try {
            val dono = owner(context)
            if (dono.isBlank()) return
            val destino = WaText.digits(dono)
            Thread {
                val envio = deliverText(context, destino, aviso, "", null)
                if (envio.ok && envio.messageId.isNotBlank()) {
                    draftNoticeIds[envio.messageId] = draftId
                }
            }.start()
        } catch (_: Exception) {
        }
    }

    // ------------------------------------------------------------------
    // Comandos e conversa
    // ------------------------------------------------------------------

    private fun compose(
        context: Context,
        incoming: WaIncoming,
        command: String,
        fromOwner: Boolean,
        direct: Boolean,
        notification: StatusBarNotification?
    ): WaReply {
        val lower = command.lowercase().trim()
        if (lower == "/ajuda" || lower == "ajuda" || lower == "/help") {
            return WaReply(WaText.help(modeLabel(context)))
        }
        if (lower == "/status" || lower == "status") {
            return WaReply(liveStatus(context))
        }
        if (lower == "/perfil") {
            val caminho = WhatsAppMedia.saveProfilePhoto(context)
            return if (caminho != null) {
                WaReply("Foto do mini Mauricio salva em:\n$caminho\nAbra o WhatsApp e use como foto do perfil do agente.")
            } else {
                WaReply("Nao consegui salvar a foto do mini Mauricio neste aparelho.")
            }
        }
        if (lower.startsWith("/ler ") || lower.startsWith("/read ")) {
            val path = command.substringAfter(' ').trim()
            return WaReply(runTool(context, "read_file", JSONObject().put("path", path)))
        }
        if (lower.startsWith("/listar ") || lower.startsWith("/ls ")) {
            val path = command.substringAfter(' ').trim()
            return WaReply(runTool(context, "list_dir", JSONObject().put("path", path)))
        }
        if (lower.startsWith("/buscar ") || lower.startsWith("/search ")) {
            val rest = command.substringAfter(' ').trim()
            val pattern = rest.substringBefore(' ').trim()
            val path = rest.substringAfter(' ', "").trim().ifEmpty { "." }
            return WaReply(
                runTool(context, "search_text", JSONObject().put("pattern", pattern).put("path", path))
            )
        }
        if (lower.startsWith("/ferramenta ") || lower.startsWith("/tool ")) {
            val rest = command.substringAfter(' ').trim()
            val name = rest.substringBefore(' ').trim()
            val args = rest.substringAfter(' ', "{}").trim().ifEmpty { "{}" }
            return try {
                WaReply(runTool(context, name, JSONObject(args)))
            } catch (_: Exception) {
                WaReply("JSON invalido. Exemplo: /ferramenta list_dir {\"path\":\".\"}")
            }
        }
        if (lower.startsWith("/rascunho ")) {
            val rest = command.substringAfter(' ').trim()
            val destino = rest.substringBefore(' ').trim()
            val texto = rest.substringAfter(' ', "").trim()
            if (destino.isBlank() || texto.isBlank()) {
                return WaReply("Use: /rascunho <numero ou chat> <texto>")
            }
            val draft = WaDraftStore.create(context, WaText.digits(destino).ifEmpty { destino }, destino, texto)
            return WaReply("Rascunho ${draft.id} guardado para $destino. Aprove no app ou com /aprovar ${draft.id}.")
        }
        if (lower == "/rascunhos" || lower == "/pendentes") {
            val lista = WaDraftStore.list(context)
            if (lista.isEmpty()) return WaReply("Nenhum rascunho pendente.")
            return WaReply(
                lista.take(8).joinToString("\n\n") {
                    "${it.id} · ${WaText.truncateChat(it.chatName)}\n${it.preview(180)}"
                }
            )
        }
        if (lower.startsWith("/aprovar ") || lower.startsWith("/enviar ")) {
            if (!fromOwner) return WaReply("So o dono pode aprovar rascunhos.")
            val id = command.substringAfter(' ').trim().substringBefore(' ')
            val resultado = approveDraft(context, id, true)
            return WaReply(
                if (resultado.ok) "Rascunho $id enviado." else "Nao enviei: " + resultado.error
            )
        }
        if (lower.startsWith("/cancelar ") || lower.startsWith("/descartar ")) {
            if (!fromOwner) return WaReply("So o dono pode cancelar rascunhos.")
            val id = command.substringAfter(' ').trim().substringBefore(' ')
            val removeu = WaDraftStore.setStatus(context, id, "cancelled") != null
            return WaReply(if (removeu) "Rascunho $id cancelado." else "Rascunho $id nao existe.")
        }
        if (lower.startsWith("/reagir ")) {
            val emoji = command.substringAfter(' ').trim().take(8)
            if (emoji.isBlank()) return WaReply("Use: /reagir ❤️")
            return WaReply("", reaction = emoji)
        }
        if (lower.startsWith("/botoes ") || lower.startsWith("/botoes|")) {
            val rest = command.substringAfter(' ').trim()
            val partes = rest.split('|').map { it.trim() }.filter { it.isNotEmpty() }
            if (partes.size < 2) return WaReply("Use: /botoes <texto> | <opcao 1> | <opcao 2>")
            return WaReply(partes.first(), buttons = partes.drop(1).take(3))
        }
        if (lower.startsWith("/audio ") || lower.startsWith("/voz ")) {
            val texto = command.substringAfter(' ').trim()
            if (texto.isBlank()) return WaReply("Use: /audio <texto>")
            val arquivo = WhatsAppMedia.ttsToFile(context, texto)
            return if (arquivo == null) {
                WaReply(texto)
            } else {
                WaReply(texto, kind = "audio", mediaPath = arquivo.absolutePath)
            }
        }
        if (lower.startsWith("/teste") || lower == "/conectar") {
            return WaReply(test(context))
        }

        // Texto livre: inclui citacao, anexos e reacao pendente no contexto.
        val historico = histories.getOrPut(incoming.chatId) { mutableListOf() }
        val partes = mutableListOf<String>()
        if (incoming.quotedId.isNotBlank()) {
            val citada = sentIds[incoming.quotedId] ?: "mensagem citada"
            partes.add("[respondendo a: ${WaText.truncateChat(citada, 180)}]")
        }
        pendingReactions.remove(incoming.chatId)?.let { partes.add("[rea\u00e7\u00e3o do usuario: $it]") }
        if (incoming.attachments.isNotEmpty()) {
            partes.add(WaText.describeAttachments(incoming.attachments))
        }
        if (command.isNotBlank()) partes.add(command)
        val prompt = partes.joinToString("\n")
        if (prompt.isBlank()) return WaReply("")

        val texto = chat(context, incoming.chatId, prompt, historico)
        val (limpo, reacao, botoes) = WaText.extractDirectives(texto)
        val auto = if (autoReaction(context)) WaText.pickReaction(command) else ""
        val reacaoFinal = if (reacao.isNotBlank()) reacao else auto
        return WaReply(limpo.ifBlank { texto }, reaction = reacaoFinal, buttons = botoes)
    }

    private fun liveStatus(context: Context): String {
        val core = NativeCoreService.core
        val coreLine = if (core != null) "nucleo nativo 8765 ativo" else "nucleo 8765 parado"
        val model = if (LlamaEngine.isLoaded()) {
            "modelo local: " + LlamaEngine.loadedModel().substringAfterLast('/')
        } else {
            "modelo local: nenhum carregado"
        }
        val pendentes = try { WaDraftStore.list(context) } catch (_: Exception) { emptyList() }
        return statusLine(context) + "\n" + coreLine + "\n" + model +
            "\nRascunhos pendentes: " + pendentes.size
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

    @Synchronized
    private fun chat(
        context: Context,
        session: String,
        text: String,
        history: MutableList<ChatMsg>
    ): String {
        if (!LlamaEngine.isLoaded() && !hasOnlineProvider(context)) {
            return "Nenhum modelo pronto. Abra o mauxSI, carregue um GGUF ou configure " +
                "um provedor; depois mande a ordem de novo."
        }
        synchronized(history) {
            if (history.size > 30) history.subList(0, history.size - 30).clear()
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
            systemPrompt = WaText.PERSONA,
            listener = listener
        )
        runner.start(text, approve = { _, spec -> spec.risk == "READ" })
        val finished = listener.done.await(120, TimeUnit.SECONDS)
        if (!finished) {
            runner.stop()
            return "Demorou demais para responder. Tente uma ordem mais curta."
        }
        if (listener.error.isNotBlank()) return "Nao consegui: " + listener.error
        val resposta = listener.last.trim().ifEmpty { "Concluido, mas o modelo nao devolveu texto." }
        synchronized(history) {
            history.add(ChatMsg("user", text))
            history.add(ChatMsg("assistant", resposta))
            if (history.size > 30) history.subList(0, history.size - 30).clear()
        }
        return resposta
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

    // ------------------------------------------------------------------
    // Envio
    // ------------------------------------------------------------------

    fun deliver(
        context: Context,
        chatId: String,
        reply: WaReply,
        quoteId: String,
        notification: StatusBarNotification?
    ): WaSendResult {
        if (reply.reaction.isNotBlank() && quoteId.isNotBlank()) {
            deliverReaction(context, chatId, quoteId, reply.reaction, notification)
        }
        if (reply.kind == "audio" && reply.mediaPath.isNotBlank()) {
            return deliverMedia(context, chatId, reply.mediaPath, "audio", reply.text, quoteId, notification)
        }
        if (reply.mediaPath.isNotBlank()) {
            return deliverMedia(context, chatId, reply.mediaPath, reply.kind, reply.text, quoteId, notification)
        }
        if (reply.buttons.isNotEmpty()) {
            return deliverButtons(context, chatId, reply.text, reply.buttons, quoteId, notification)
        }
        return deliverText(context, chatId, reply.text, quoteId, notification)
    }

    fun deliverText(
        context: Context,
        chatId: String,
        text: String,
        quoteId: String,
        notification: StatusBarNotification?
    ): WaSendResult {
        if (text.isBlank()) return WaSendResult(false, error = "texto vazio")
        return when (mode(context)) {
            MODE_CLOUD -> WaCloud.sendText(context, chatId, text, quoteId)
            MODE_BRIDGE -> WaBridgeClient.send(context, chatId, text, quoteId)
            else -> {
                if (notification != null && reply(notification, text)) {
                    WaSendResult(true)
                } else {
                    WaSendResult(false, error = "sem notificacao para responder")
                }
            }
        }
    }

    private fun deliverReaction(
        context: Context,
        chatId: String,
        messageId: String,
        emoji: String,
        notification: StatusBarNotification?
    ): WaSendResult {
        if (emoji.isBlank() || messageId.isBlank()) return WaSendResult(false, error = "reacao invalida")
        return when (mode(context)) {
            MODE_CLOUD -> WaCloud.sendReaction(context, chatId, messageId, emoji)
            MODE_BRIDGE -> WaBridgeClient.react(context, chatId, messageId, emoji)
            else -> WaSendResult(false, error = "reacao nao suportada em notificacoes")
        }
    }

    private fun deliverMedia(
        context: Context,
        chatId: String,
        path: String,
        kind: String,
        caption: String,
        quoteId: String,
        notification: StatusBarNotification?
    ): WaSendResult {
        return when (mode(context)) {
            MODE_CLOUD -> WaCloud.sendMedia(context, chatId, path, kind, caption, quoteId)
            MODE_BRIDGE -> WaBridgeClient.sendMedia(context, chatId, path, kind, caption, quoteId)
            else -> WaSendResult(false, error = "midia exige Cloud API ou ponte")
        }
    }

    private fun deliverButtons(
        context: Context,
        chatId: String,
        text: String,
        buttons: List<String>,
        quoteId: String,
        notification: StatusBarNotification?
    ): WaSendResult {
        return when (mode(context)) {
            MODE_CLOUD -> WaCloud.sendButtons(context, chatId, text, buttons, quoteId)
            MODE_BRIDGE -> WaBridgeClient.sendButtons(context, chatId, text, buttons, quoteId)
            else -> deliverText(context, chatId, text, quoteId, notification)
        }
    }

    // ------------------------------------------------------------------
    // Rascunhos
    // ------------------------------------------------------------------

    fun approveDraft(context: Context, id: String, approverIsOwner: Boolean): WaSendResult {
        if (!approverIsOwner) return WaSendResult(false, error = "aprovacao so pelo dono")
        val draft = WaDraftStore.get(context, id)
            ?: return WaSendResult(false, error = "rascunho nao encontrado")
        if (draft.status != "pending") return WaSendResult(false, error = "rascunho ja foi " + draft.status)
        if (mode(context) == MODE_NOTIFICATIONS) {
            return WaSendResult(false, error = "troque para Cloud API ou Ponte Baileys para enviar a terceiros")
        }
        val envio = when {
            draft.mediaPath.isNotBlank() -> deliverMedia(
                context, draft.chatId, draft.mediaPath, draft.kind, draft.text, draft.quoteId, null
            )
            draft.buttons.isNotEmpty() -> deliverButtons(
                context, draft.chatId, draft.text, draft.buttons, draft.quoteId, null
            )
            else -> deliverText(context, draft.chatId, draft.text, draft.quoteId, null)
        }
        if (envio.ok) {
            WaDraftStore.setStatus(context, id, "sent")
            if (envio.messageId.isNotBlank()) sentIds[envio.messageId] = draft.text
        } else if (envio.error.isNotBlank()) {
            WaDraftStore.setStatus(context, id, "failed")
        }
        return envio
    }

    fun cancelDraft(context: Context, id: String): Boolean =
        WaDraftStore.setStatus(context, id, "cancelled") != null

    fun sendOwnerTest(context: Context, text: String): WaSendResult {
        val dono = owner(context)
        if (dono.isBlank()) return WaSendResult(false, error = "defina o seu numero/chat em Dono")
        val chatId = WaText.digits(dono).ifEmpty { dono }
        return deliverText(context, chatId, text, "", null)
    }

    // ------------------------------------------------------------------
    // Compatibilidade com chamadas antigas
    // ------------------------------------------------------------------

    fun answer(context: Context, command: String): String {
        val incoming = WaIncoming(
            id = "ui-" + System.currentTimeMillis(),
            chatId = owner(context).ifBlank { "app" },
            chatName = "app",
            senderId = owner(context),
            senderName = "app",
            text = command,
            fromOwner = true
        )
        return process(context, incoming, null)
    }
}

/** Cliente da ponte Baileys (PC). Fala somente loopback ou HTTPS. */
object WaBridgeClient {

    private fun allowed(url: URL): Boolean {
        val host = url.host.lowercase()
        // A ponte roda no proprio aparelho (Termux/Node) ou e alcancada por
        // encaminhamento USB. Nunca sai para a rede local.
        return (url.protocol.equals("http", ignoreCase = true) ||
            url.protocol.equals("https", ignoreCase = true)) &&
            (host == "127.0.0.1" || host == "localhost" || host == "::1")
    }

    private fun call(
        context: Context,
        method: String,
        suffix: String,
        payload: JSONObject? = null
    ): Pair<Int, JSONObject> {
        val base = WhatsAppBridge.bridgeUrl(context).trimEnd('/')
        val url = try { URL(base + suffix) } catch (e: Exception) {
            return 0 to JSONObject().put("error", "URL da ponte invalida")
        }
        if (!allowed(url)) {
            return 0 to JSONObject().put("error", "ponte so em 127.0.0.1 ou HTTPS")
        }
        val conn = url.openConnection() as HttpURLConnection
        return try {
            conn.requestMethod = method
            conn.connectTimeout = 8_000
            conn.readTimeout = 30_000
            val token = WhatsAppBridge.bridgeToken(context)
            if (token.isNotBlank()) conn.setRequestProperty("Authorization", "Bearer $token")
            conn.setRequestProperty("Accept", "application/json")
            if (payload != null) {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                conn.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            }
            val code = conn.responseCode
            val texto = try {
                (if (code in 200..299) conn.inputStream else conn.errorStream)
                    ?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
            } catch (_: Exception) {
                ""
            }
            val json = try { JSONObject(texto) } catch (_: Exception) { JSONObject() }
            code to json
        } catch (e: Exception) {
            0 to JSONObject().put("error", e.message ?: "ponte indisponivel")
        } finally {
            conn.disconnect()
        }
    }

    fun status(context: Context): String {
        val (code, json) = call(context, "GET", "/status")
        if (code == 0) return "Ponte: indisponivel (" + json.optString("error") + ")"
        if (code !in 200..299) return "Ponte: HTTP $code"
        val conectado = if (json.optBoolean("connected")) "conectado" else "desconectado"
        val modo = json.optString("mode", "?")
        val qr = if (json.optBoolean("qr", false)) " QR disponivel" else ""
        return "Ponte: $conectado ($modo)$qr"
    }

    fun send(context: Context, chatId: String, text: String, quoteId: String): WaSendResult {
        val payload = JSONObject()
            .put("chat_id", chatId)
            .put("text", text)
            .put("quote_id", quoteId)
        val (code, json) = call(context, "POST", "/send", payload)
        return result(code, json)
    }

    fun react(context: Context, chatId: String, messageId: String, emoji: String): WaSendResult {
        val payload = JSONObject()
            .put("chat_id", chatId)
            .put("message_id", messageId)
            .put("emoji", emoji)
        val (code, json) = call(context, "POST", "/react", payload)
        return result(code, json)
    }

    fun sendButtons(
        context: Context,
        chatId: String,
        text: String,
        buttons: List<String>,
        quoteId: String
    ): WaSendResult {
        val payload = JSONObject()
            .put("chat_id", chatId)
            .put("text", text)
            .put("buttons", org.json.JSONArray(buttons))
            .put("quote_id", quoteId)
        val (code, json) = call(context, "POST", "/buttons", payload)
        return result(code, json)
    }

    fun sendMedia(
        context: Context,
        chatId: String,
        path: String,
        kind: String,
        caption: String,
        quoteId: String
    ): WaSendResult {
        val arquivo = File(path)
        if (!arquivo.isFile) return WaSendResult(false, error = "arquivo nao encontrado")
        if (arquivo.length() > 12L * 1024 * 1024) return WaSendResult(false, error = "arquivo grande para a ponte")
        val bytes = try { arquivo.readBytes() } catch (_: Exception) {
            return WaSendResult(false, error = "nao consegui ler o arquivo")
        }
        val payload = JSONObject()
            .put("chat_id", chatId)
            .put("text", caption)
            .put("kind", kind)
            .put("filename", arquivo.name)
            .put("mime", mimeOf(arquivo.name))
            .put("base64", Base64.encodeToString(bytes, Base64.NO_WRAP))
            .put("quote_id", quoteId)
        val (code, json) = call(context, "POST", "/media", payload)
        return result(code, json)
    }

    private fun mimeOf(nome: String): String = when (nome.substringAfterLast('.', "").lowercase()) {
        "jpg", "jpeg" -> "image/jpeg"
        "png" -> "image/png"
        "webp" -> "image/webp"
        "ogg", "opus" -> "audio/ogg"
        "mp3" -> "audio/mpeg"
        "wav" -> "audio/wav"
        "m4a" -> "audio/mp4"
        "mp4" -> "video/mp4"
        "pdf" -> "application/pdf"
        "txt" -> "text/plain"
        else -> "application/octet-stream"
    }

    private fun result(code: Int, json: JSONObject): WaSendResult {
        if (code == 0) return WaSendResult(false, error = json.optString("error", "ponte indisponivel"))
        if (code in 200..299 && json.optBoolean("ok", true)) {
            return WaSendResult(true, json.optString("message_id"))
        }
        return WaSendResult(false, error = json.optString("error", "HTTP $code"))
    }
}

/**
 * Servico de notificacoes: a porta de entrada do modo fallback.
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
        WhatsAppBridge.onNotification(notification)
    }
}
