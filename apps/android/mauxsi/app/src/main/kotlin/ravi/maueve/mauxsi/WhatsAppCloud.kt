package ravi.maueve.mauxsi

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedInputStream
import java.io.File
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.ServerSocket
import java.net.Socket
import java.net.URL
import java.net.URLDecoder
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/**
 * WhatsApp Business Cloud API: envio pela Graph API e recebimento por webhook.
 *
 * O webhook escuta SOMENTE em 127.0.0.1 (porta 8767). Para a Meta alcancar,
 * o usuario aponta um tunel HTTPS para essa porta (por exemplo
 * `cloudflared tunnel --url http://127.0.0.1:8767`) e cola a URL publica em
 * Extensoes > Conectores > WhatsApp.
 *
 * Seguranca:
 *  - token e app secret ficam no SecureStore (Keystore), nunca em log;
 *  - POST exige assinatura X-Hub-Signature-256 (HMAC-SHA256 do corpo);
 *  - GET de verificacao compara o verify token em tempo constante;
 *  - o corpo e limitado e a resposta nunca devolve stack trace ou token.
 */
data class WaCloudConfig(
    val phoneNumberId: String,
    val token: String,
    val verifyToken: String,
    val appSecret: String,
    val version: String,
    val publicUrl: String
) {
    fun ready(): Boolean = phoneNumberId.isNotBlank() && token.isNotBlank()
}

object WaCloudConfigStore {

    private const val PREFS = WhatsAppBridge.PREFS
    private const val KEY_PHONE = "cloud_phone_id"
    private const val KEY_VERIFY = "cloud_verify_token"
    private const val KEY_VERSION = "cloud_graph_version"
    private const val KEY_PUBLIC = "cloud_public_url"
    private const val KEY_TOKEN = "cloud_access_token"
    private const val KEY_SECRET = "cloud_app_secret"

    fun load(context: Context): WaCloudConfig {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val secure = SecureStore(context)
        return WaCloudConfig(
            phoneNumberId = prefs.getString(KEY_PHONE, "") ?: "",
            token = secure.get(KEY_TOKEN) ?: "",
            verifyToken = prefs.getString(KEY_VERIFY, "") ?: "",
            appSecret = secure.get(KEY_SECRET) ?: "",
            version = (prefs.getString(KEY_VERSION, "v23.0") ?: "v23.0").ifBlank { "v23.0" },
            publicUrl = prefs.getString(KEY_PUBLIC, "") ?: ""
        )
    }

    fun save(
        context: Context,
        phoneNumberId: String,
        token: String,
        verifyToken: String,
        appSecret: String,
        version: String,
        publicUrl: String
    ) {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val secure = SecureStore(context)
        prefs.edit()
            .putString(KEY_PHONE, phoneNumberId.trim())
            .putString(KEY_VERIFY, verifyToken.trim())
            .putString(KEY_VERSION, version.trim().ifBlank { "v23.0" })
            .putString(KEY_PUBLIC, publicUrl.trim())
            .apply()
        secure.put(KEY_TOKEN, token.trim())
        secure.put(KEY_SECRET, appSecret.trim())
    }
}

data class WaSendResult(
    val ok: Boolean,
    val messageId: String = "",
    val error: String = ""
)

sealed class WaEvent {
    data class Message(val incoming: WaIncoming) : WaEvent()
    data class Reaction(
        val chatId: String,
        val messageId: String,
        val emoji: String,
        val from: String
    ) : WaEvent()
    data class Status(val messageId: String, val status: String) : WaEvent()
}

object WaCloud {

    private const val MAX_MEDIA_BYTES = 16L * 1024 * 1024
    private val GRAPH = "https://graph.facebook.com"

    private fun endpoint(config: WaCloudConfig, suffix: String): String {
        val versao = config.version.trim().ifBlank { "v23.0" }
        return "$GRAPH/$versao/${config.phoneNumberId.trim()}/$suffix"
    }

    private fun connection(url: String, token: String, method: String): HttpURLConnection {
        val parsed = URL(url)
        require(parsed.protocol == "https") { "Cloud API so fala HTTPS" }
        val conn = parsed.openConnection() as HttpURLConnection
        conn.requestMethod = method
        conn.connectTimeout = 20_000
        conn.readTimeout = 45_000
        conn.setRequestProperty("Authorization", "Bearer $token")
        conn.setRequestProperty("Accept", "application/json")
        conn.setRequestProperty("User-Agent", "mauxsi-cell/1.15")
        return conn
    }

    private fun readText(stream: InputStream?): String {
        if (stream == null) return ""
        return try {
            stream.bufferedReader(Charsets.UTF_8).use { it.readText() }
        } catch (_: Exception) {
            ""
        }
    }

    private fun errorOf(raw: String, fallback: String): String {
        if (raw.isBlank()) return fallback
        return try {
            val json = JSONObject(raw)
            val error = json.optJSONObject("error")
            val msg = error?.optString("message") ?: json.optString("error")
            if (msg.isBlank()) fallback else msg.take(240)
        } catch (_: Exception) {
            raw.take(240)
        }
    }

    private fun postJson(config: WaCloudConfig, payload: JSONObject): WaSendResult {
        val conn = connection(endpoint(config, "messages"), config.token, "POST")
        return try {
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            conn.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val code = conn.responseCode
            val body = readText(if (code in 200..299) conn.inputStream else conn.errorStream)
            if (code in 200..299) {
                val json = try { JSONObject(body) } catch (_: Exception) { JSONObject() }
                val id = json.optJSONArray("messages")?.optJSONObject(0)?.optString("id") ?: ""
                WaSendResult(true, id)
            } else {
                WaSendResult(false, error = errorOf(body, "HTTP $code"))
            }
        } catch (e: Exception) {
            WaSendResult(false, error = e.message ?: e.javaClass.simpleName)
        } finally {
            conn.disconnect()
        }
    }

    fun sendText(
        context: Context,
        to: String,
        text: String,
        quoteId: String = "",
        previewUrl: Boolean = true
    ): WaSendResult {
        val config = WaCloudConfigStore.load(context)
        if (!config.ready()) return WaSendResult(false, error = "Cloud API nao configurada")
        val destino = WaText.digits(to)
        if (destino.isEmpty()) return WaSendResult(false, error = "destino invalido")
        val partes = WaText.split(text)
        if (partes.isEmpty()) return WaSendResult(false, error = "texto vazio")
        var last = WaSendResult(false, error = "nada enviado")
        for ((indice, parte) in partes.withIndex()) {
            val payload = JSONObject()
                .put("messaging_product", "whatsapp")
                .put("recipient_type", "individual")
                .put("to", destino)
                .put("type", "text")
                .put("text", JSONObject().put("preview_url", previewUrl).put("body", parte))
            if (indice == 0 && quoteId.isNotBlank()) {
                payload.put("context", JSONObject().put("message_id", quoteId))
            }
            last = postJson(config, payload)
            if (!last.ok) return last
        }
        return last
    }

    fun sendReaction(
        context: Context,
        to: String,
        messageId: String,
        emoji: String
    ): WaSendResult {
        val config = WaCloudConfigStore.load(context)
        if (!config.ready()) return WaSendResult(false, error = "Cloud API nao configurada")
        if (messageId.isBlank()) return WaSendResult(false, error = "mensagem invalida")
        val payload = JSONObject()
            .put("messaging_product", "whatsapp")
            .put("recipient_type", "individual")
            .put("to", WaText.digits(to))
            .put("type", "reaction")
            .put("reaction", JSONObject().put("message_id", messageId).put("emoji", emoji))
        return postJson(config, payload)
    }

    fun sendButtons(
        context: Context,
        to: String,
        body: String,
        buttons: List<String>,
        quoteId: String = ""
    ): WaSendResult {
        val config = WaCloudConfigStore.load(context)
        if (!config.ready()) return WaSendResult(false, error = "Cloud API nao configurada")
        val opcoes = buttons.map { it.trim() }.filter { it.isNotEmpty() }.take(3)
        if (opcoes.isEmpty()) return sendText(context, to, body, quoteId)
        val lista = JSONArray()
        opcoes.forEachIndexed { indice, titulo ->
            lista.put(
                JSONObject()
                    .put("type", "reply")
                    .put("reply", JSONObject().put("id", "opt_$indice").put("title", titulo.take(20)))
            )
        }
        val interativo = JSONObject()
            .put("type", "button")
            .put(
                "body",
                JSONObject().put("text", WaText.split(body, 1000).firstOrNull() ?: body.take(1000))
            )
            .put("action", JSONObject().put("buttons", lista))
        val payload = JSONObject()
            .put("messaging_product", "whatsapp")
            .put("recipient_type", "individual")
            .put("to", WaText.digits(to))
            .put("type", "interactive")
            .put("interactive", interativo)
        if (quoteId.isNotBlank()) payload.put("context", JSONObject().put("message_id", quoteId))
        return postJson(config, payload)
    }

    fun sendMedia(
        context: Context,
        to: String,
        path: String,
        kind: String,
        caption: String = "",
        quoteId: String = ""
    ): WaSendResult {
        val config = WaCloudConfigStore.load(context)
        if (!config.ready()) return WaSendResult(false, error = "Cloud API nao configurada")
        val arquivo = File(path)
        if (!arquivo.isFile) return WaSendResult(false, error = "arquivo nao encontrado")
        if (arquivo.length() > MAX_MEDIA_BYTES) return WaSendResult(false, error = "arquivo maior que 16 MB")
        val tipo = when (kind.lowercase()) {
            "image", "imagem" -> "image"
            "audio", "voz" -> "audio"
            "video" -> "video"
            else -> "document"
        }
        val mime = when (tipo) {
            "image" -> mimeOf(arquivo.name, "image/jpeg")
            "audio" -> mimeOf(arquivo.name, "audio/ogg")
            "video" -> mimeOf(arquivo.name, "video/mp4")
            else -> mimeOf(arquivo.name, "application/octet-stream")
        }
        val mediaId = upload(config, arquivo, mime) ?: return WaSendResult(false, error = "falha no upload da midia")
        val objeto = JSONObject().put("id", mediaId)
        if (caption.isNotBlank() && tipo != "audio") objeto.put("caption", caption.take(1000))
        if (tipo == "document") objeto.put("filename", arquivo.name)
        val payload = JSONObject()
            .put("messaging_product", "whatsapp")
            .put("recipient_type", "individual")
            .put("to", WaText.digits(to))
            .put("type", tipo)
            .put(tipo, objeto)
        if (quoteId.isNotBlank()) payload.put("context", JSONObject().put("message_id", quoteId))
        return postJson(config, payload)
    }

    fun markRead(context: Context, messageId: String): Boolean {
        val config = WaCloudConfigStore.load(context)
        if (!config.ready() || messageId.isBlank()) return false
        val payload = JSONObject()
            .put("messaging_product", "whatsapp")
            .put("status", "read")
            .put("message_id", messageId)
        return postJson(config, payload).ok
    }

    private fun upload(config: WaCloudConfig, arquivo: File, mime: String): String? {
        val boundary = "mauxsi" + System.currentTimeMillis().toString(16)
        val conn = connection(endpoint(config, "media"), config.token, "POST")
        return try {
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
            conn.outputStream.use { out ->
                fun campo(nome: String, valor: String) {
                    out.write("--$boundary\r\n".toByteArray())
                    out.write("Content-Disposition: form-data; name=\"$nome\"\r\n\r\n".toByteArray())
                    out.write(valor.toByteArray(Charsets.UTF_8))
                    out.write("\r\n".toByteArray())
                }
                campo("messaging_product", "whatsapp")
                campo("type", mime)
                out.write("--$boundary\r\n".toByteArray())
                out.write(
                    ("Content-Disposition: form-data; name=\"file\"; filename=\"" +
                        arquivo.name.replace("\"", "") + "\"\r\n").toByteArray()
                )
                out.write("Content-Type: $mime\r\n\r\n".toByteArray())
                arquivo.inputStream().use { it.copyTo(out) }
                out.write("\r\n--$boundary--\r\n".toByteArray())
            }
            val code = conn.responseCode
            val body = readText(if (code in 200..299) conn.inputStream else conn.errorStream)
            if (code !in 200..299) return null
            try { JSONObject(body).optString("id").ifBlank { null } } catch (_: Exception) { null }
        } catch (_: Exception) {
            null
        } finally {
            conn.disconnect()
        }
    }

    fun downloadMedia(context: Context, mediaId: String, hint: String = ""): File? {
        val config = WaCloudConfigStore.load(context)
        if (!config.ready() || mediaId.isBlank()) return null
        val meta = try {
            val conn = connection("$GRAPH/${config.version.trim()}/${mediaId.trim()}", config.token, "GET")
            val code = conn.responseCode
            val body = readText(if (code in 200..299) conn.inputStream else conn.errorStream)
            conn.disconnect()
            if (code in 200..299) JSONObject(body) else null
        } catch (_: Exception) {
            null
        } ?: return null
        val url = meta.optString("url")
        if (url.isBlank()) return null
        val dir = File(context.filesDir, "whatsapp/media").apply { mkdirs() }
        val extensao = when {
            hint.contains('.') -> hint.substringAfterLast('.', "bin")
            meta.optString("mime_type").contains("image") -> "jpg"
            meta.optString("mime_type").contains("audio") -> "ogg"
            meta.optString("mime_type").contains("video") -> "mp4"
            meta.optString("mime_type").contains("pdf") -> "pdf"
            else -> "bin"
        }
        val destino = File(dir, mediaId.replace(Regex("[^A-Za-z0-9_-]"), "_") + "." + extensao)
        return try {
            val conn = connection(url, config.token, "GET")
            val code = conn.responseCode
            if (code !in 200..299) {
                conn.disconnect()
                return null
            }
            conn.inputStream.use { entrada ->
                destino.outputStream().use { saida -> entrada.copyTo(saida) }
            }
            conn.disconnect()
            if (destino.length() > MAX_MEDIA_BYTES) {
                destino.delete()
                null
            } else destino
        } catch (_: Exception) {
            destino.delete()
            null
        }
    }

    private fun mimeOf(nome: String, fallback: String): String {
        return when (nome.substringAfterLast('.', "").lowercase()) {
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
            else -> fallback
        }
    }

    // ------------------------------------------------------------------
    // Webhook
    // ------------------------------------------------------------------

    fun verifySignature(appSecret: String, raw: ByteArray, header: String): Boolean {
        if (appSecret.isBlank()) return false
        if (!header.startsWith("sha256=", ignoreCase = true)) return false
        return try {
            val esperado = header.substring(7).trim().lowercase()
            val mac = Mac.getInstance("HmacSHA256")
            mac.init(SecretKeySpec(appSecret.toByteArray(Charsets.UTF_8), "HmacSHA256"))
            val digest = mac.doFinal(raw)
            val hex = digest.joinToString("") { String.format("%02x", it) }
            if (esperado.length != hex.length) return false
            var diff = 0
            for (i in hex.indices) diff = diff or (hex[i].toInt() xor esperado[i].toInt())
            diff == 0
        } catch (_: Exception) {
            false
        }
    }

    fun parseEvents(raw: String): List<WaEvent> {
        val eventos = mutableListOf<WaEvent>()
        try {
            val root = JSONObject(raw)
            val entries = root.optJSONArray("entry") ?: return eventos
            for (e in 0 until entries.length()) {
                val entry = entries.optJSONObject(e) ?: continue
                val changes = entry.optJSONArray("changes") ?: continue
                for (c in 0 until changes.length()) {
                    val change = changes.optJSONObject(c) ?: continue
                    val value = change.optJSONObject("value") ?: continue
                    parseValue(value, eventos)
                }
            }
        } catch (_: Exception) {
            // payload invalido: devolve o que ja foi lido
        }
        return eventos
    }

    private fun parseValue(value: JSONObject, out: MutableList<WaEvent>) {
        val nomes = HashMap<String, String>()
        val contatos = value.optJSONArray("contacts") ?: JSONArray()
        for (i in 0 until contatos.length()) {
            val contato = contatos.optJSONObject(i) ?: continue
            val wa = contato.optString("wa_id")
            val perfil = contato.optJSONObject("profile")?.optString("name") ?: ""
            if (wa.isNotBlank()) nomes[wa] = perfil
        }
        val mensagens = value.optJSONArray("messages") ?: JSONArray()
        for (i in 0 until mensagens.length()) {
            val msg = mensagens.optJSONObject(i) ?: continue
            val from = msg.optString("from")
            if (from.isBlank()) continue
            val id = msg.optString("id")
            val tipo = msg.optString("type")
            if (tipo == "reaction") {
                val reacao = msg.optJSONObject("reaction") ?: continue
                val alvo = reacao.optString("message_id")
                val emoji = reacao.optString("emoji")
                if (alvo.isNotBlank()) {
                    out.add(WaEvent.Reaction(from, alvo, emoji, from))
                }
                continue
            }
            var texto = ""
            val anexos = mutableListOf<WaAttachment>()
            when (tipo) {
                "text" -> texto = msg.optJSONObject("text")?.optString("body") ?: ""
                "button" -> texto = msg.optJSONObject("button")?.optString("text") ?: ""
                "interactive" -> {
                    val interativo = msg.optJSONObject("interactive")
                    val resposta = interativo?.optJSONObject("button_reply")
                        ?: interativo?.optJSONObject("list_reply")
                    texto = resposta?.optString("title") ?: resposta?.optString("id") ?: ""
                }
                "image", "audio", "video", "document", "sticker" -> {
                    val obj = msg.optJSONObject(tipo) ?: JSONObject()
                    texto = obj.optString("caption")
                    anexos.add(
                        WaAttachment(
                            kind = if (tipo == "sticker") "image" else tipo,
                            id = obj.optString("id"),
                            mime = obj.optString("mime_type"),
                            filename = obj.optString("filename"),
                            caption = obj.optString("caption"),
                            size = obj.optLong("file_size", 0L)
                        )
                    )
                }
                "location" -> {
                    val local = msg.optJSONObject("location")
                    if (local != null) {
                        texto = "Localizacao: " + local.optDouble("latitude", 0.0) + ", " +
                            local.optDouble("longitude", 0.0) + " " + local.optString("name")
                    }
                }
                "contacts" -> texto = "[contato recebido]"
                else -> texto = msg.optString("type")
            }
            val citada = msg.optJSONObject("context")?.optString("id") ?: ""
            val incoming = WaIncoming(
                id = id,
                chatId = from,
                chatName = nomes[from]?.ifBlank { from } ?: from,
                senderId = from,
                senderName = nomes[from]?.ifBlank { from } ?: from,
                text = texto.trim(),
                quotedId = citada,
                attachments = anexos,
                timestamp = msg.optString("timestamp").toLongOrNull()?.times(1000)
                    ?: System.currentTimeMillis(),
                isGroup = false,
                fromOwner = false
            )
            if (incoming.text.isNotEmpty() || incoming.attachments.isNotEmpty()) {
                out.add(WaEvent.Message(incoming))
            }
        }
        val statuses = value.optJSONArray("statuses") ?: JSONArray()
        for (i in 0 until statuses.length()) {
            val status = statuses.optJSONObject(i) ?: continue
            val id = status.optString("id")
            val estado = status.optString("status")
            if (id.isNotBlank() && estado.isNotBlank()) out.add(WaEvent.Status(id, estado))
        }
    }
}

/**
 * Servidor de webhook local. Escuta so 127.0.0.1:8767.
 * A Meta precisa de uma URL HTTPS publica; o usuario aponta um tunel para
 * esta porta e cola a URL em Extensoes.
 */
class WhatsAppWebhookServer(private val context: Context) {

    companion object {
        const val HOST = "127.0.0.1"
        const val PORT = 8767
        const val PATH = "/whatsapp/webhook"
        private const val MAX_BODY = 1_024 * 1024

        @Volatile
        var lastError: String = ""
            private set

        @Volatile
        private var instance: WhatsAppWebhookServer? = null

        val isRunning: Boolean get() = instance?.running == true

        @Synchronized
        fun ensureStarted(context: Context): Boolean {
            val atual = instance
            if (atual != null && atual.running) return true
            val server = WhatsAppWebhookServer(context.applicationContext)
            return if (server.start()) {
                instance = server
                true
            } else {
                lastError = server.error
                false
            }
        }

        @Synchronized
        fun stop() {
            instance?.shutdown()
            instance = null
        }
    }

    private var server: ServerSocket? = null
    private var thread: Thread? = null

    @Volatile
    var running = false
        private set

    @Volatile
    var error = ""
        private set

    fun start(): Boolean {
        if (running) return true
        return try {
            val socket = ServerSocket()
            socket.reuseAddress = true
            socket.bind(java.net.InetSocketAddress(HOST, PORT))
            server = socket
            running = true
            thread = Thread({ acceptLoop(socket) }, "mauxsi-whatsapp-webhook").apply {
                isDaemon = true
                start()
            }
            true
        } catch (e: Exception) {
            error = e.message ?: e.javaClass.simpleName
            running = false
            false
        }
    }

    fun shutdown() {
        running = false
        try { server?.close() } catch (_: Exception) { }
        server = null
    }

    private fun acceptLoop(socket: ServerSocket) {
        while (running) {
            try {
                val cliente = socket.accept()
                Thread({ handle(cliente) }, "mauxsi-wa-webhook").apply {
                    isDaemon = true
                    start()
                }
            } catch (_: Exception) {
                if (!running) return
            }
        }
    }

    private fun readLine(input: InputStream): String {
        val buffer = StringBuilder()
        var anterior = -1
        while (true) {
            val atual = input.read()
            if (atual == -1) break
            if (anterior == '\r'.code && atual == '\n'.code) {
                buffer.setLength(buffer.length - 1)
                break
            }
            buffer.append(atual.toChar())
            anterior = atual
            if (buffer.length > 16_384) break
        }
        return buffer.toString()
    }

    private fun respond(out: java.io.OutputStream, code: Int, tipo: String, corpo: ByteArray) {
        val motivo = when (code) {
            200 -> "OK"
            403 -> "Forbidden"
            404 -> "Not Found"
            405 -> "Method Not Allowed"
            413 -> "Payload Too Large"
            else -> "Error"
        }
        val cabecalho = "HTTP/1.1 $code $motivo\r\n" +
            "Content-Type: $tipo\r\n" +
            "Content-Length: ${corpo.size}\r\n" +
            "Cache-Control: no-store\r\n" +
            "Connection: close\r\n\r\n"
        try {
            out.write(cabecalho.toByteArray(Charsets.UTF_8))
            out.write(corpo)
            out.flush()
        } catch (_: Exception) {
        }
    }

    private fun handle(cliente: Socket) {
        try {
            cliente.soTimeout = 15_000
            val entrada = BufferedInputStream(cliente.getInputStream())
            val saida = cliente.getOutputStream()
            val linha = readLine(entrada)
            if (linha.isBlank()) return
            val partes = linha.split(" ")
            if (partes.size < 2) return
            val metodo = partes[0].uppercase(Locale.US)
            val caminhoBruto = partes[1]
            val caminho = caminhoBruto.substringBefore('?')
            val query = caminhoBruto.substringAfter('?', "")
            val headers = HashMap<String, String>()
            while (true) {
                val h = readLine(entrada)
                if (h.isEmpty()) break
                val nome = h.substringBefore(':').trim().lowercase(Locale.US)
                val valor = h.substringAfter(':', "").trim()
                if (nome.isNotEmpty()) headers[nome] = valor
            }
            if (caminho != PATH) {
                respond(saida, 404, "application/json", "{\"ok\":false}".toByteArray())
                return
            }

            val config = WaCloudConfigStore.load(context)
            if (metodo == "GET") {
                val params = HashMap<String, String>()
                for (par in query.split('&')) {
                    if (par.isBlank()) continue
                    val chave = URLDecoder.decode(par.substringBefore('='), "UTF-8")
                    val valor = URLDecoder.decode(par.substringAfter('=', ""), "UTF-8")
                    params[chave] = valor
                }
                val modo = params["hub.mode"] ?: ""
                val token = params["hub.verify_token"] ?: ""
                val desafio = params["hub.challenge"] ?: ""
                val esperado = config.verifyToken
                if (config.ready() && esperado.isNotBlank() && modo == "subscribe" &&
                    constantTime(token, esperado)
                ) {
                    respond(saida, 200, "text/plain", desafio.toByteArray(Charsets.UTF_8))
                } else {
                    respond(saida, 403, "application/json", "{\"ok\":false}".toByteArray())
                }
                return
            }
            if (metodo != "POST") {
                respond(saida, 405, "application/json", "{\"ok\":false}".toByteArray())
                return
            }
            val tamanho = headers["content-length"]?.toIntOrNull() ?: 0
            if (tamanho <= 0) {
                respond(saida, 400, "application/json", "{\"ok\":false}".toByteArray())
                return
            }
            if (tamanho > MAX_BODY) {
                respond(saida, 413, "application/json", "{\"ok\":false}".toByteArray())
                return
            }
            val corpo = ByteArray(tamanho)
            var lidos = 0
            while (lidos < tamanho) {
                val l = entrada.read(corpo, lidos, tamanho - lidos)
                if (l <= 0) break
                lidos += l
            }
            if (lidos != tamanho) {
                respond(saida, 400, "application/json", "{\"ok\":false}".toByteArray())
                return
            }
            val assinatura = headers["x-hub-signature-256"] ?: ""
            if (!WaCloud.verifySignature(config.appSecret, corpo, assinatura)) {
                respond(saida, 403, "application/json", "{\"ok\":false}".toByteArray())
                return
            }
            respond(saida, 200, "application/json", "{\"received\":true}".toByteArray())
            val texto = String(corpo, Charsets.UTF_8)
            Thread {
                WhatsAppBridge.onCloudPayload(context, texto)
            }.start()
        } catch (_: Exception) {
            // conexao ruim nao derruba o servidor
        } finally {
            try { cliente.close() } catch (_: Exception) { }
        }
    }

    private fun constantTime(a: String, b: String): Boolean {
        if (a.length != b.length) return false
        var diff = 0
        for (i in a.indices) diff = diff or (a[i].toInt() xor b[i].toInt())
        return diff == 0
    }
}
