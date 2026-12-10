package ravi.maueve.mauxsi

import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedInputStream
import java.io.OutputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.security.MessageDigest

/**
 * Servidor MCP do mauxSI rodando DENTRO do app (v1.13+).
 *
 * Mesmo papel do `runtimes/android/mcp_server.py`, mas sem Python e sem
 * Termux: Streamable HTTP em `POST /mcp` (JSON-RPC 2.0), escutando SOMENTE
 * em `127.0.0.1:8766`. Token obrigatorio (o mesmo de Mais > Servidor MCP,
 * guardado no SecureStore) e cada ferramenta pode ser desligada no app —
 * ferramenta desligada nem aparece em `tools/list`.
 *
 * O que este servidor NAO faz (de proposito):
 * - nao abre SSE (`GET /mcp` responde 405): o app responde cada POST;
 * - nao escuta fora do loopback. Para outro aparelho, o caminho e o
 *   Tailscale do celular, nunca `0.0.0.0`;
 * - nao executa nada por conta propria: toda chamada passa pelo
 *   [NativeCore], com o Policy Engine e a aprovacao por risco.
 */
class NativeMcpServer(
    private val core: NativeCore,
    private val tokenProvider: () -> String?,
    private val enabledTools: (String) -> Boolean = { true }
) {

    companion object {
        const val NAME = "mauxsi-mcp"
        const val VERSION = "1.0"
        const val HOST = "127.0.0.1"
        const val PORT = 8766
        const val PATH = "/mcp"
        const val PROTOCOL = "2025-06-18"
        private const val MAX_BODY = 1024 * 1024

        /** Schemas das 16 ferramentas do nucleo (nome -> props/obrigatorios). */
        private val str = { JSONObject().put("type", "string") }
        val SCHEMAS: Map<String, Pair<JSONObject, JSONArray>> = mapOf(
            "list_dir" to (JSONObject().put("path", str()) to JSONArray().put("path")),
            "read_file" to (JSONObject().put("path", str()).put("max_bytes", JSONObject().put("type", "integer"))
                to JSONArray().put("path")),
            "search_text" to (JSONObject()
                .put("pattern", str()).put("path", str()).put("include", str())
                .put("max_results", JSONObject().put("type", "integer"))
                .put("case_sensitive", JSONObject().put("type", "boolean"))
                .put("regex", JSONObject().put("type", "boolean"))
                to JSONArray().put("pattern")),
            "trash_list" to (JSONObject() to JSONArray()),
            "write_file" to (JSONObject().put("path", str()).put("content", str())
                .put("overwrite", JSONObject().put("type", "boolean"))
                to JSONArray().put("path").put("content")),
            "make_dir" to (JSONObject().put("path", str()) to JSONArray().put("path")),
            "copy" to (JSONObject().put("src", str()).put("dst", str())
                .put("overwrite", JSONObject().put("type", "boolean"))
                to JSONArray().put("src").put("dst")),
            "move" to (JSONObject().put("src", str()).put("dst", str())
                .put("overwrite", JSONObject().put("type", "boolean"))
                to JSONArray().put("src").put("dst")),
            "delete" to (JSONObject().put("path", str()) to JSONArray().put("path")),
            "undo" to (JSONObject().put("entry", str()).put("force", JSONObject().put("type", "boolean"))
                to JSONArray().put("entry")),
            "run_command" to (JSONObject().put("command", str()).put("cwd", str())
                .put("timeout", JSONObject().put("type", "integer"))
                to JSONArray().put("command")),
            "model_status" to (JSONObject() to JSONArray()),
            "model_load" to (JSONObject().put("path", str())
                .put("threads", JSONObject().put("type", "integer"))
                .put("context", JSONObject().put("type", "integer"))
                .put("force", JSONObject().put("type", "boolean"))
                to JSONArray().put("path")),
            "model_generate" to (JSONObject().put("prompt", str())
                .put("max_tokens", JSONObject().put("type", "integer"))
                .put("temperature", JSONObject().put("type", "number"))
                to JSONArray().put("prompt")),
            "apk_info" to (JSONObject().put("path", str()) to JSONArray().put("path")),
            "apk_search" to (JSONObject().put("path", str()).put("pattern", str())
                .put("max_results", JSONObject().put("type", "integer"))
                .put("case_sensitive", JSONObject().put("type", "boolean"))
                .put("max_entry_bytes", JSONObject().put("type", "integer"))
                to JSONArray().put("path").put("pattern"))
        )
    }

    @Volatile private var server: ServerSocket? = null
    @Volatile private var running = false

    /** Motivo honesto quando nao sobe (sem token, desligado, porta ocupada). */
    @Volatile var lastError: String = ""
        private set

    fun isRunning(): Boolean = running

    fun start(): Boolean {
        if (running) return true
        lastError = ""
        return try {
            val socket = ServerSocket(PORT, 8, InetAddress.getByName(HOST))
            server = socket
            running = true
            lastError = ""
            Thread({
                while (running) {
                    try {
                        val client = socket.accept()
                        Thread({ handle(client) }, "mauxsi-mcp").start()
                    } catch (e: Exception) {
                        if (running) Thread.sleep(50)
                    }
                }
            }, "mauxsi-mcp-accept").apply { isDaemon = true }.start()
            core.logLine("MCP proprio online em $HOST:$PORT$PATH (token conferido por chamada)")
            true
        } catch (e: Exception) {
            running = false
            lastError = "nao foi possivel abrir $HOST:$PORT: ${e.message ?: e.javaClass.simpleName}"
            core.logLine("MCP: $lastError")
            false
        }
    }

    fun stop() {
        running = false
        try {
            server?.close()
        } catch (e: Exception) {
            // ja fechado
        }
        server = null
    }

    private fun handle(client: java.net.Socket) {
        try {
            client.soTimeout = 30_000
            val input = BufferedInputStream(client.getInputStream())
            val requestLine = readLine(input) ?: return
            val parts = requestLine.split(" ")
            if (parts.size < 3) return
            val method = parts[0]
            val path = parts[1].substringBefore("?")

            var contentLength = 0
            var authorization = ""
            while (true) {
                val line = readLine(input) ?: break
                if (line.isEmpty()) break
                val lower = line.lowercase()
                if (lower.startsWith("content-length:")) {
                    contentLength = line.substringAfter(":").trim().toIntOrNull() ?: 0
                }
                if (lower.startsWith("authorization:")) {
                    authorization = line.substringAfter(":").trim()
                }
            }

            if (path == "/health" && method == "GET") {
                respond(client, 200, JSONObject()
                    .put("status", "ok")
                    .put("name", NAME)
                    .put("version", VERSION)
                    .put("protocol", PROTOCOL)
                    .put("tools", core.toolDefs().count { enabledTools(it.name) })
                    .put("auth", true)
                    .toString())
                return
            }
            if (path != PATH) {
                respond(client, 404, "{\"error\":\"not found\"}")
                return
            }
            if (method == "GET") {
                respondRaw(client, 405, "Method Not Allowed", "{}", "Allow: POST\r\n")
                return
            }
            if (method != "POST") {
                respond(client, 405, "{\"error\":\"method not allowed\"}")
                return
            }
            val secret = tokenProvider()?.trim()
            if (secret.isNullOrEmpty()) {
                respond(client, 503, "{\"error\":\"sem token: cole o token em Mais > Servidor MCP do app\"}")
                return
            }
            if (!tokenMatches(authorization, secret)) {
                respondRaw(client, 401, "Unauthorized", "{\"error\":\"unauthorized\"}",
                    "WWW-Authenticate: Bearer\r\n")
                return
            }
            if (contentLength <= 0 || contentLength > MAX_BODY) {
                respond(client, 400, rpcError(JSONObject.NULL, -32700, "corpo JSON ausente ou grande demais").toString())
                return
            }
            val body = ByteArray(contentLength)
            var read = 0
            while (read < contentLength) {
                val n = input.read(body, read, contentLength - read)
                if (n <= 0) break
                read += n
            }
            val text = String(body, 0, read, Charsets.UTF_8)
            val message = try {
                JSONObject(text)
            } catch (e: Exception) {
                respond(client, 400, rpcError(JSONObject.NULL, -32700, "JSON invalido").toString())
                return
            }
            val outcome = dispatch(message)
            if (outcome == null) {
                respondRaw(client, 202, "Accepted", "", "")
            } else {
                respond(client, 200, outcome.toString())
            }
        } catch (e: Exception) {
            try {
                respond(client, 500, "{\"error\":\"internal\"}")
            } catch (ignored: Exception) {
                // cliente sumiu
            }
        } finally {
            try {
                client.close()
            } catch (e: Exception) {
                // nada
            }
        }
    }

    /** null = notificacao (HTTP 202, sem corpo). */
    private fun dispatch(message: JSONObject): JSONObject? {
        val method = message.optString("method", "")
        val id = message.opt("id")
        val hasId = message.has("id") && id != null && id != JSONObject.NULL
        if (!hasId) return null // notificacoes: initialized, cancelled...
        return when (method) {
            "initialize" -> rpcResult(id, JSONObject()
                .put("protocolVersion", PROTOCOL)
                .put("capabilities", JSONObject().put("tools", JSONObject().put("listChanged", false)))
                .put("serverInfo", JSONObject().put("name", NAME).put("version", VERSION)))
            "ping" -> rpcResult(id, JSONObject())
            "tools/list" -> rpcResult(id, JSONObject().put("tools", toolsJson()))
            "tools/call" -> callTool(id, message.optJSONObject("params") ?: JSONObject())
            else -> rpcError(id, -32601, "metodo desconhecido: $method")
        }
    }

    private fun toolsJson(): JSONArray {
        val out = JSONArray()
        for (def in core.toolDefs()) {
            if (!enabledTools(def.name)) continue
            val schema = SCHEMAS[def.name]
            out.put(JSONObject()
                .put("name", def.name)
                .put("description", def.description)
                .put("inputSchema", JSONObject()
                    .put("type", "object")
                    .put("properties", schema?.first ?: JSONObject())
                    .put("required", schema?.second ?: JSONArray())))
        }
        return out
    }

    private fun callTool(id: Any?, params: JSONObject): JSONObject {
        val name = params.optString("name", "")
        if (name.isBlank() || !enabledTools(name)) {
            return rpcResult(id, content("ferramenta desconhecida ou desligada: $name", true))
        }
        val args = params.optJSONObject("arguments") ?: JSONObject()
        val approve = args.optBoolean("approve", false)
        val result = core.run(name, args, approve)
        val ok = result.optBoolean("ok", false)
        val text = if (ok) stringify(result.opt("output")) else result.optString("error")
        return rpcResult(id, content(text, !ok))
    }

    private fun content(text: String, isError: Boolean): JSONObject = JSONObject()
        .put("content", JSONArray().put(JSONObject().put("type", "text").put("text", text)))
        .put("isError", isError)

    private fun stringify(value: Any?): String = when (value) {
        null, JSONObject.NULL -> ""
        is String -> value
        else -> value.toString()
    }

    private fun rpcResult(id: Any?, result: JSONObject): JSONObject = JSONObject()
        .put("jsonrpc", "2.0").put("id", id).put("result", result)

    private fun rpcError(id: Any?, code: Int, message: String): JSONObject = JSONObject()
        .put("jsonrpc", "2.0").put("id", if (id == null) JSONObject.NULL else id)
        .put("error", JSONObject().put("code", code).put("message", message))

    private fun tokenMatches(header: String, secret: String): Boolean {
        val got = header.removePrefix("Bearer ").trim()
        if (got.isEmpty()) return false
        return MessageDigest.isEqual(got.toByteArray(Charsets.UTF_8), secret.toByteArray(Charsets.UTF_8))
    }

    private fun readLine(input: BufferedInputStream): String? {
        val buffer = StringBuilder()
        while (true) {
            val b = input.read()
            if (b < 0) return if (buffer.isEmpty()) null else buffer.toString()
            if (b == '\n'.code) {
                if (buffer.endsWith("\r")) buffer.setLength(buffer.length - 1)
                return buffer.toString()
            }
            buffer.append(b.toChar())
            if (buffer.length > 8192) return buffer.toString()
        }
    }

    private fun respond(client: java.net.Socket, status: Int, body: String) {
        respondRaw(client, status, statusText(status), body, "Content-Type: application/json\r\n")
    }

    private fun respondRaw(
        client: java.net.Socket,
        status: Int,
        statusText: String,
        body: String,
        extraHeaders: String
    ) {
        val bytes = body.toByteArray(Charsets.UTF_8)
        val head = "HTTP/1.1 $status $statusText\r\n" +
            extraHeaders +
            "Content-Length: ${bytes.size}\r\n" +
            "Connection: close\r\n\r\n"
        val output: OutputStream = client.getOutputStream()
        output.write(head.toByteArray(Charsets.US_ASCII))
        output.write(bytes)
        output.flush()
    }

    private fun statusText(status: Int): String = when (status) {
        200 -> "OK"
        202 -> "Accepted"
        400 -> "Bad Request"
        401 -> "Unauthorized"
        404 -> "Not Found"
        405 -> "Method Not Allowed"
        500 -> "Internal Server Error"
        503 -> "Service Unavailable"
        else -> "Status"
    }
}
