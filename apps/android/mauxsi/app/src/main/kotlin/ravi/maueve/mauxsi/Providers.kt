package ravi.maueve.mauxsi

import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID

/**
 * Chamada de modelo + ferramentas, sem bibliotecas externas.
 *
 * - OpenAI-compativel: streaming SSE e function calling (o caminho principal).
 * - Anthropic: JSON simples com tool_use/tool_result.
 * - Gemini: JSON simples com functionCall/functionResponse.
 *
 * A chave nunca e logada. Texto vindo do modelo e DADO: quem decide executar
 * ferramenta e o laco do agente, sempre com aprovacao quando o risco exige.
 */

data class ToolCallReq(
    val id: String,
    val name: String,
    val args: String
)

data class AssistantTurn(
    val text: String,
    val toolCalls: List<ToolCallReq>
)

data class ToolSpec(
    val name: String,
    val description: String,
    val risk: String,
    val schema: JSONObject
)

class ProviderCancelled : Exception("cancelado")

object ProviderClient {

    private val live = java.util.concurrent.CopyOnWriteArrayList<HttpURLConnection>()

    /** Aborta chamadas em andamento (o botao PARAR). */
    fun cancelAll() {
        for (conn in live) {
            try {
                conn.disconnect()
            } catch (e: Exception) {
                // ja encerrada
            }
        }
        live.clear()
    }

    private fun close(conn: HttpURLConnection) {
        live.remove(conn)
        try {
            conn.disconnect()
        } catch (e: Exception) {
            // ja encerrada
        }
    }

    fun chat(
        provider: Provider,
        apiKey: String?,
        model: String,
        system: String,
        messages: List<ChatMsg>,
        tools: List<ToolSpec>,
        stream: Boolean,
        maxTokens: Int = 1024,
        onDelta: (String) -> Unit,
        cancelled: () -> Boolean
    ): AssistantTurn {
        val chosen = model.trim().ifEmpty { provider.model.trim() }
        if (chosen.isEmpty()) throw IllegalArgumentException("Escolha um modelo para este provedor.")
        return when (provider.kind) {
            LocalProvider.KIND -> local(chosen, system, messages, tools, maxTokens, onDelta, cancelled)
            "anthropic" -> anthropic(provider, apiKey, chosen, system, messages, tools, cancelled)
            "gemini" -> gemini(provider, apiKey, chosen, system, messages, tools, cancelled)
            else -> openAi(provider, apiKey, chosen, system, messages, tools, stream, onDelta, cancelled)
        }
    }

    // -------------------------------------------------------------- local
    /**
     * Modelo GGUF dentro do app (LlamaEngine). Nao abre HTTP: kind "local"
     * nunca vira rede, mesmo que a baseUrl seja um endereco.
     *
     * Tool calling: o llama.cpp nao tem function calling nativo, entao o
     * contrato e por prompt. O modelo recebe a lista de ferramentas e, para
     * agir, responde um unico objeto JSON {"tool":"nome","args":{...}}.
     * Quem executa continua sendo o laco do agente, com a mesma aprovacao
     * por risco — o modelo nunca executa nada sozinho.
     */
    private fun local(
        model: String,
        system: String,
        messages: List<ChatMsg>,
        tools: List<ToolSpec>,
        maxTokens: Int,
        onDelta: (String) -> Unit,
        cancelled: () -> Boolean
    ): AssistantTurn {
        if (!LlamaEngine.isAvailable()) {
            throw IllegalStateException(
                "Motor local (GGUF) nao esta neste APK. Use um provedor online ou " +
                    "instale uma versao com o motor nativo."
            )
        }
        if (!LlamaEngine.isLoaded()) {
            throw IllegalStateException(
                "Nenhum modelo local carregado. Baixe/importe um GGUF em Mais > Modelos."
            )
        }

        val systemFull = if (tools.isEmpty()) system else buildString {
            append(system)
            append("\n\nFerramentas disponiveis:\n")
            tools.forEach { spec ->
                append("- ")
                append(spec.name)
                append(" (risco ")
                append(spec.risk)
                append("): ")
                // Descricao curta: prompt grande confunde modelo de 135M e
                // deixa pouca janela para a resposta.
                append(spec.description.replace('\n', ' ').trim().take(80))
                append('\n')
            }
            append(
                "\nPara usar uma ferramenta, responda SOMENTE um objeto JSON: " +
                    "{\"tool\":\"nome\",\"args\":{...}}. " +
                    "Se nao precisar de ferramenta, responda em texto normal.\n" +
                    "Regras de resposta: portugues do Brasil, no maximo 6 linhas. " +
                    "Nunca repita a mesma frase, linha ou lista. Se o usuario perguntar o que " +
                    "voce sabe fazer, liste no maximo 5 capacidades reais, uma por linha, " +
                    "cada uma com um exemplo curto, e pare. Nao transforme a resposta em " +
                    "lista de ferramentas."
            )
        }

        val prompt = buildString {
            append("<|im_start|>system\n").append(systemFull).append("<|im_end|>\n")
            messages.forEach { msg ->
                val role = when (msg.role) {
                    "assistant" -> "assistant"
                    "tool", "system" -> "system"
                    else -> "user"
                }
                append("<|im_start|>").append(role).append('\n')
                append(msg.content).append("<|im_end|>\n")
            }
            append("<|im_start|>assistant\n")
        }

        // O texto final vem do LlamaEngine, que aplica o freio de repeticao e
        // limpa a ultima linha cortada. Nao usar os tokens crus: eles ainda
        // trazem o laco que o freio cortou.
        val text = LlamaEngine.generate(prompt, maxTokens = maxTokens.coerceIn(64, 1024), temperature = 0.5f) { token ->
            if (cancelled()) {
                LlamaEngine.cancel()
                throw ProviderCancelled()
            }
            onDelta(token)
        }
        if (cancelled()) throw ProviderCancelled()

        val calls = parseLocalToolCalls(text)
        return if (calls.isEmpty()) {
            AssistantTurn(text.trim(), emptyList())
        } else {
            AssistantTurn("", calls)
        }
    }

    /** Le {"tool":..,"args":..} (ou uma lista deles) no comeco da resposta. */
    private fun parseLocalToolCalls(text: String): List<ToolCallReq> {
        val start = text.indexOf('{')
        if (start < 0) return emptyList()
        val end = text.lastIndexOf('}')
        if (end <= start) return emptyList()
        return try {
            val obj = JSONObject(text.substring(start, end + 1))
            if (!obj.has("tool")) return emptyList()
            val name = obj.optString("tool").trim()
            if (name.isEmpty()) return emptyList()
            val args = obj.optJSONObject("args") ?: JSONObject()
            listOf(ToolCallReq(UUID.randomUUID().toString(), name, args.toString()))
        } catch (e: Exception) {
            emptyList()
        }
    }

    // ------------------------------------------------------------- OpenAI
    private fun openAi(
        provider: Provider,
        apiKey: String?,
        model: String,
        system: String,
        messages: List<ChatMsg>,
        tools: List<ToolSpec>,
        stream: Boolean,
        onDelta: (String) -> Unit,
        cancelled: () -> Boolean
    ): AssistantTurn {
        val url = openAiUrl(provider.baseUrl)
        val body = JSONObject()
        body.put("model", model)
        body.put("temperature", 0.35)
        body.put("stream", stream)
        body.put("messages", openAiMessages(system, messages))
        if (tools.isNotEmpty()) {
            body.put("tools", openAiTools(tools))
            body.put("tool_choice", "auto")
        }

        val conn = open(url, apiKey, "Authorization", "Bearer")
        try {
            writeJson(conn, body)
            val code = conn.responseCode
            if (code !in 200..299) throw IllegalStateException("HTTP $code: " + readError(conn))
            val type = conn.contentType ?: ""
            if (!stream || !type.contains("event-stream", true)) {
                val text = readAll(conn)
                return parseOpenAiFull(text)
            }
            return parseOpenAiStream(conn, onDelta, cancelled)
        } finally {
            close(conn)
        }
    }

    private fun parseOpenAiStream(
        conn: HttpURLConnection,
        onDelta: (String) -> Unit,
        cancelled: () -> Boolean
    ): AssistantTurn {
        val text = StringBuilder()
        val calls = LinkedHashMap<Int, JSONObject>()
        BufferedReader(InputStreamReader(conn.inputStream, Charsets.UTF_8)).use { reader ->
            while (true) {
                if (cancelled()) throw ProviderCancelled()
                val line = reader.readLine() ?: break
                if (!line.startsWith("data:")) continue
                val payload = line.substring(5).trim()
                if (payload.isEmpty()) continue
                if (payload == "[DONE]") break
                val json = try {
                    JSONObject(payload)
                } catch (e: Exception) {
                    continue
                }
                val choices = json.optJSONArray("choices") ?: continue
                val choice = choices.optJSONObject(0) ?: continue
                val delta = choice.optJSONObject("delta") ?: continue
                val part = delta.optString("content", "")
                if (part.isNotEmpty()) {
                    text.append(part)
                    onDelta(part)
                }
                val toolCalls = delta.optJSONArray("tool_calls") ?: continue
                for (i in 0 until toolCalls.length()) {
                    val item = toolCalls.optJSONObject(i) ?: continue
                    val index = item.optInt("index", i)
                    val slot = calls[index] ?: JSONObject().also { calls[index] = it }
                    if (item.has("id") && !item.optString("id").isEmpty()) {
                        slot.put("id", item.optString("id"))
                    }
                    val fn = item.optJSONObject("function") ?: continue
                    if (fn.has("name") && !fn.optString("name").isEmpty()) {
                        slot.put("name", fn.optString("name"))
                    }
                    if (fn.has("arguments")) {
                        slot.put("args", slot.optString("args", "") + fn.optString("arguments", ""))
                    }
                }
            }
        }
        return AssistantTurn(text.toString(), buildCalls(calls))
    }

    private fun parseOpenAiFull(raw: String): AssistantTurn {
        val json = JSONObject(raw)
        val choices = json.optJSONArray("choices")
        val message = choices?.optJSONObject(0)?.optJSONObject("message")
            ?: throw IllegalStateException("Resposta sem 'message'.")
        val text = message.optString("content", "")
        val calls = LinkedHashMap<Int, JSONObject>()
        val toolCalls = message.optJSONArray("tool_calls")
        if (toolCalls != null) {
            for (i in 0 until toolCalls.length()) {
                val item = toolCalls.optJSONObject(i) ?: continue
                val slot = JSONObject()
                slot.put("id", item.optString("id", "call_" + i))
                val fn = item.optJSONObject("function")
                slot.put("name", fn?.optString("name", "") ?: "")
                slot.put("args", fn?.optString("arguments", "{}") ?: "{}")
                calls[i] = slot
            }
        }
        return AssistantTurn(text, buildCalls(calls))
    }

    private fun buildCalls(slots: Map<Int, JSONObject>): List<ToolCallReq> {
        val list = mutableListOf<ToolCallReq>()
        for ((_, slot) in slots) {
            val name = slot.optString("name", "")
            if (name.isEmpty()) continue
            val args = slot.optString("args", "{}").trim().ifEmpty { "{}" }
            list.add(
                ToolCallReq(
                    id = slot.optString("id", "call_" + UUID.randomUUID().toString().take(8)),
                    name = name,
                    args = args
                )
            )
        }
        return list
    }

    private fun openAiMessages(system: String, messages: List<ChatMsg>): JSONArray {
        val array = JSONArray()
        if (system.isNotBlank()) {
            array.put(JSONObject().put("role", "system").put("content", system))
        }
        for (msg in messages) {
            when (msg.role) {
                "assistant" -> {
                    val obj = JSONObject().put("role", "assistant")
                    obj.put("content", if (msg.content.isEmpty()) JSONObject.NULL else msg.content)
                    if (msg.toolCalls.isNotEmpty()) {
                        val calls = JSONArray()
                        for (call in msg.toolCalls) {
                            calls.put(
                                JSONObject()
                                    .put("id", call.id)
                                    .put("type", "function")
                                    .put(
                                        "function",
                                        JSONObject()
                                            .put("name", call.name)
                                            .put("arguments", call.args)
                                    )
                            )
                        }
                        obj.put("tool_calls", calls)
                    }
                    array.put(obj)
                }
                "tool" -> array.put(
                    JSONObject()
                        .put("role", "tool")
                        .put("tool_call_id", msg.toolCallId)
                        .put("content", msg.content)
                )
                "system" -> {
                    // system vai no campo proprio; ignora duplicado
                }
                else -> array.put(JSONObject().put("role", "user").put("content", msg.content))
            }
        }
        return array
    }

    private fun openAiTools(tools: List<ToolSpec>): JSONArray {
        val array = JSONArray()
        for (tool in tools) {
            array.put(
                JSONObject()
                    .put("type", "function")
                    .put(
                        "function",
                        JSONObject()
                            .put("name", tool.name)
                            .put("description", tool.description)
                            .put("parameters", tool.schema)
                    )
            )
        }
        return array
    }

    // ---------------------------------------------------------- Anthropic
    private fun anthropic(
        provider: Provider,
        apiKey: String?,
        model: String,
        system: String,
        messages: List<ChatMsg>,
        tools: List<ToolSpec>,
        cancelled: () -> Boolean
    ): AssistantTurn {
        if (cancelled()) throw ProviderCancelled()
        val url = if (provider.baseUrl.trimEnd('/').endsWith("/v1")) {
            provider.baseUrl.trimEnd('/') + "/messages"
        } else {
            provider.baseUrl.trimEnd('/') + "/v1/messages"
        }
        val body = JSONObject()
        body.put("model", model)
        body.put("max_tokens", 4096)
        if (system.isNotBlank()) body.put("system", system)
        body.put("messages", anthropicMessages(messages))
        if (tools.isNotEmpty()) {
            val array = JSONArray()
            for (tool in tools) {
                array.put(
                    JSONObject()
                        .put("name", tool.name)
                        .put("description", tool.description)
                        .put("input_schema", tool.schema)
                )
            }
            body.put("tools", array)
        }
        val conn = open(url, apiKey, "x-api-key", null)
        conn.setRequestProperty("anthropic-version", "2023-06-01")
        try {
            writeJson(conn, body)
            val code = conn.responseCode
            if (code !in 200..299) throw IllegalStateException("HTTP $code: " + readError(conn))
            val json = JSONObject(readAll(conn))
            val content = json.optJSONArray("content")
                ?: throw IllegalStateException("Resposta sem 'content'.")
            val text = StringBuilder()
            val calls = mutableListOf<ToolCallReq>()
            for (i in 0 until content.length()) {
                val block = content.optJSONObject(i) ?: continue
                when (block.optString("type")) {
                    "text" -> text.append(block.optString("text", ""))
                    "tool_use" -> calls.add(
                        ToolCallReq(
                            id = block.optString("id", "tool_" + i),
                            name = block.optString("name", ""),
                            args = block.opt("input")?.toString() ?: "{}"
                        )
                    )
                }
            }
            return AssistantTurn(text.toString(), calls)
        } finally {
            close(conn)
        }
    }

    private fun anthropicMessages(messages: List<ChatMsg>): JSONArray {
        val array = JSONArray()
        var pendingResults = JSONArray()
        fun flushResults() {
            if (pendingResults.length() == 0) return
            array.put(JSONObject().put("role", "user").put("content", pendingResults))
            pendingResults = JSONArray()
        }
        for (msg in messages) {
            when (msg.role) {
                "assistant" -> {
                    flushResults()
                    val blocks = JSONArray()
                    if (msg.content.isNotEmpty()) {
                        blocks.put(JSONObject().put("type", "text").put("text", msg.content))
                    }
                    for (call in msg.toolCalls) {
                        val input = try {
                            JSONObject(call.args)
                        } catch (e: Exception) {
                            JSONObject()
                        }
                        blocks.put(
                            JSONObject()
                                .put("type", "tool_use")
                                .put("id", call.id)
                                .put("name", call.name)
                                .put("input", input)
                        )
                    }
                    if (blocks.length() > 0) {
                        array.put(JSONObject().put("role", "assistant").put("content", blocks))
                    }
                }
                "tool" -> pendingResults.put(
                    JSONObject()
                        .put("type", "tool_result")
                        .put("tool_use_id", msg.toolCallId)
                        .put("content", msg.content)
                )
                "system" -> {
                    // system vai no campo proprio; ignora duplicado
                }
                else -> {
                    flushResults()
                    array.put(
                        JSONObject()
                            .put("role", "user")
                            .put(
                                "content",
                                JSONArray().put(JSONObject().put("type", "text").put("text", msg.content))
                            )
                    )
                }
            }
        }
        flushResults()
        return array
    }

    // -------------------------------------------------------------- Gemini
    private fun gemini(
        provider: Provider,
        apiKey: String?,
        model: String,
        system: String,
        messages: List<ChatMsg>,
        tools: List<ToolSpec>,
        cancelled: () -> Boolean
    ): AssistantTurn {
        if (cancelled()) throw ProviderCancelled()
        val base = provider.baseUrl.trimEnd('/')
        val root = if (base.contains("/v1beta")) base else base + "/v1beta"
        val keyPart = if (apiKey.isNullOrEmpty()) "" else "?key=" + java.net.URLEncoder.encode(apiKey, "UTF-8")
        val url = root + "/models/" + model + ":generateContent" + keyPart

        val body = JSONObject()
        if (system.isNotBlank()) {
            body.put(
                "systemInstruction",
                JSONObject().put("parts", JSONArray().put(JSONObject().put("text", system)))
            )
        }
        body.put("contents", geminiContents(messages))
        if (tools.isNotEmpty()) {
            val declarations = JSONArray()
            for (tool in tools) {
                declarations.put(
                    JSONObject()
                        .put("name", tool.name)
                        .put("description", tool.description)
                        .put("parameters", geminiSchema(tool.schema))
                )
            }
            body.put("tools", JSONArray().put(JSONObject().put("functionDeclarations", declarations)))
        }
        val conn = open(url, null, null, null)
        try {
            writeJson(conn, body)
            val code = conn.responseCode
            if (code !in 200..299) throw IllegalStateException("HTTP $code: " + readError(conn))
            val json = JSONObject(readAll(conn))
            val candidate = json.optJSONArray("candidates")?.optJSONObject(0)
                ?: throw IllegalStateException("Resposta sem candidato.")
            val parts = candidate.optJSONObject("content")?.optJSONArray("parts")
                ?: throw IllegalStateException("Resposta sem 'parts'.")
            val text = StringBuilder()
            val calls = mutableListOf<ToolCallReq>()
            for (i in 0 until parts.length()) {
                val part = parts.optJSONObject(i) ?: continue
                part.optString("text", "").let { if (it.isNotEmpty()) text.append(it) }
                val fn = part.optJSONObject("functionCall") ?: continue
                calls.add(
                    ToolCallReq(
                        id = "gem_" + UUID.randomUUID().toString().take(8),
                        name = fn.optString("name", ""),
                        args = fn.opt("args")?.toString() ?: "{}"
                    )
                )
            }
            return AssistantTurn(text.toString(), calls)
        } finally {
            close(conn)
        }
    }

    private fun geminiContents(messages: List<ChatMsg>): JSONArray {
        val array = JSONArray()
        for (msg in messages) {
            when (msg.role) {
                "assistant" -> {
                    val parts = JSONArray()
                    if (msg.content.isNotEmpty()) parts.put(JSONObject().put("text", msg.content))
                    for (call in msg.toolCalls) {
                        val args = try {
                            JSONObject(call.args)
                        } catch (e: Exception) {
                            JSONObject()
                        }
                        parts.put(
                            JSONObject().put(
                                "functionCall",
                                JSONObject().put("name", call.name).put("args", args)
                            )
                        )
                    }
                    if (parts.length() > 0) {
                        array.put(JSONObject().put("role", "model").put("parts", parts))
                    }
                }
                "tool" -> array.put(
                    JSONObject()
                        .put("role", "function")
                        .put(
                            "parts",
                            JSONArray().put(
                                JSONObject().put(
                                    "functionResponse",
                                    JSONObject()
                                        .put("name", msg.toolName.ifEmpty { "tool" })
                                        .put(
                                            "response",
                                            JSONObject().put("result", msg.content)
                                        )
                                )
                            )
                        )
                )
                "system" -> {
                    // systemInstruction cobre
                }
                else -> array.put(
                    JSONObject()
                        .put("role", "user")
                        .put("parts", JSONArray().put(JSONObject().put("text", msg.content)))
                )
            }
        }
        return array
    }

    private fun geminiSchema(schema: JSONObject): JSONObject {
        val copy = JSONObject(schema.toString())
        convertGeminiTypes(copy)
        return copy
    }

    private fun convertGeminiTypes(node: JSONObject) {
        val type = node.optString("type", "")
        if (type.isNotEmpty()) node.put("type", type.uppercase())
        val props = node.optJSONObject("properties")
        if (props != null) {
            val keys = props.keys()
            while (keys.hasNext()) {
                val key = keys.next()
                val value = props.optJSONObject(key)
                if (value != null) convertGeminiTypes(value)
            }
        }
        val items = node.optJSONObject("items")
        if (items != null) convertGeminiTypes(items)
    }

    // ------------------------------------------------------------ helpers
    private fun openAiUrl(base: String): String {
        val b = base.trimEnd('/')
        return when {
            b.endsWith("/chat/completions") -> b
            b.endsWith("/v1") -> b + "/chat/completions"
            b.contains("/v1/") -> b + "/chat/completions"
            else -> b + "/v1/chat/completions"
        }
    }

    private fun open(
        rawUrl: String,
        apiKey: String?,
        header: String?,
        prefix: String?
    ): HttpURLConnection {
        val conn = URL(rawUrl).openConnection() as HttpURLConnection
        conn.requestMethod = "POST"
        conn.connectTimeout = 15000
        conn.readTimeout = 180000
        conn.doOutput = true
        conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
        conn.setRequestProperty("Accept", "application/json, text/event-stream")
        conn.setRequestProperty("User-Agent", "mauxSI-cell")
        if (!apiKey.isNullOrEmpty() && header != null) {
            val value = if (prefix.isNullOrEmpty()) apiKey else "$prefix $apiKey"
            conn.setRequestProperty(header, value)
        }
        live.add(conn)
        return conn
    }

    private fun writeJson(conn: HttpURLConnection, body: JSONObject) {
        OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { it.write(body.toString()) }
    }

    private fun readAll(conn: HttpURLConnection): String {
        val stream = conn.inputStream
        return BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { it.readText() }
    }

    private fun readError(conn: HttpURLConnection): String {
        return try {
            val stream = conn.errorStream ?: return "sem detalhe"
            val text = BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { it.readText() }
            text.take(500)
        } catch (e: Exception) {
            "sem detalhe"
        }
    }
}
