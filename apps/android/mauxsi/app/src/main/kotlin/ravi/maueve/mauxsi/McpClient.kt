package ravi.maueve.mauxsi

import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL

/**
 * Cliente MCP por Streamable HTTP (JSON-RPC 2.0).
 *
 * Fonte: pesquisa de 09/12/2026 (report.md). No Android NAO existe stdio
 * (o celular nao dispara subprocessos), entao o transporte e SEMPRE
 * Streamable HTTP; HTTP+SSE foi depreciado em marco de 2025 e as sessoes
 * foram removidas da especificacao em 28/07/2026.
 *
 * Fluxo: POST initialize (protocolVersion, capabilities, clientInfo) ->
 * o servidor responde com o session id no cabecalho `mcp-session-id` ->
 * notifications/initialized -> tools/list -> tools/call.
 *
 * LIMITES VERIFICADOS (2026-12-10):
 * - Nao existe cliente MCP no app hoje (docs/cell/AGENTE_WORKSPACE.md:
 *   "Cliente MCP real: planejado (proximo ciclo)").
 * - Este cliente e a base do transporte + handshake; ele NAO conecta
 *   sozinho: a UI (aba Extensoes) so chama [connect] depois de o usuario
 *   instalar um conector e aprovar o teste, e as ferramentas listadas
 *   passam pela Policy Engine antes de qualquer execucao.
 * - O resultado de tools/call e TEXTO/DADO: nunca executa codigo recebido.
 */
class McpClient(private val endpoint: String, private val headers: Map<String, String> = emptyMap()) {

    companion object {
        const val PROTOCOL_VERSION = "2025-06-18"
        const val CLIENT_NAME = "mauxsi"
        const val CLIENT_VERSION = "1.9"
        const val HEADER_SESSION_ID = "mcp-session-id"
        /** Tempo maximo de espera por resposta do servidor MCP. */
        const val TIMEOUT_MS = 15_000
    }

    private var sessionId: String? = null
    private var nextId = 1

    data class McpTool(val name: String, val description: String, val inputSchema: JSONObject?)

    data class McpResult(
        val ok: Boolean,
        val text: String = "",
        val error: String = ""
    )

    fun isConnected(): Boolean = sessionId != null

    /**
     * Handshake MCP. Retorna ok=false com o erro legivel se o servidor
     * recusar, nao responder ou nao for um endpoint MCP valido.
     * Deve ser chamado fora da thread de UI.
     */
    fun connect(): McpResult {
        return try {
            val init = JSONObject().apply {
                put("jsonrpc", "2.0")
                put("id", nextId++)
                put("method", "initialize")
                put("params", JSONObject().apply {
                    put("protocolVersion", PROTOCOL_VERSION)
                    put("capabilities", JSONObject())
                    put("clientInfo", JSONObject().apply {
                        put("name", CLIENT_NAME)
                        put("version", CLIENT_VERSION)
                    })
                })
            }
            val (code, body, headers) = post(init.toString())
            if (code !in 200..299) {
                return McpResult(false, error = "Servidor MCP respondeu HTTP $code")
            }
            val json = try { JSONObject(body) } catch (_: Exception) {
                return McpResult(false, error = "Resposta nao e JSON-RPC valido")
            }
            if (json.has("error")) {
                return McpResult(false, error = json.optJSONObject("error")?.optString("message") ?: "Erro do servidor MCP")
            }
            sessionId = headers[HEADER_SESSION_ID]
            // Aviso de inicializacao (sem resposta esperada).
            val notified = JSONObject().apply {
                put("jsonrpc", "2.0")
                put("method", "notifications/initialized")
            }
            post(notified.toString())
            McpResult(true, text = "Conectado ao servidor MCP")
        } catch (e: Exception) {
            McpResult(false, error = "Nao foi possivel conectar: ${e.message ?: "erro desconhecido"}")
        }
    }

    /** Lista as ferramentas do servidor. So apos [connect]. */
    fun listTools(): Pair<McpResult, List<McpTool>> {
        if (sessionId == null) return McpResult(false, error = "Nao conectado ao servidor MCP") to emptyList()
        return try {
            val req = JSONObject().apply {
                put("jsonrpc", "2.0")
                put("id", nextId++)
                put("method", "tools/list")
                put("params", JSONObject())
            }
            val (code, body, _) = post(req.toString())
            if (code !in 200..299) return McpResult(false, error = "tools/list respondeu HTTP $code") to emptyList()
            val json = JSONObject(body)
            if (json.has("error")) {
                return McpResult(false, error = json.optJSONObject("error")?.optString("message") ?: "Erro em tools/list") to emptyList()
            }
            val tools = mutableListOf<McpTool>()
            val arr = json.optJSONObject("result")?.optJSONArray("tools") ?: return McpResult(true) to emptyList()
            for (i in 0 until arr.length()) {
                val t = arr.optJSONObject(i) ?: continue
                tools += McpTool(
                    name = t.optString("name"),
                    description = t.optString("description"),
                    inputSchema = t.optJSONObject("inputSchema")
                )
            }
            McpResult(true) to tools
        } catch (e: Exception) {
            McpResult(false, error = "Falha em tools/list: ${e.message ?: "erro desconhecido"}") to emptyList()
        }
    }

    /** Chama uma ferramenta do servidor. O resultado e TEXTO, nunca codigo. */
    fun callTool(name: String, arguments: JSONObject): McpResult {
        if (sessionId == null) return McpResult(false, error = "Nao conectado ao servidor MCP")
        return try {
            val req = JSONObject().apply {
                put("jsonrpc", "2.0")
                put("id", nextId++)
                put("method", "tools/call")
                put("params", JSONObject().apply {
                    put("name", name)
                    put("arguments", arguments)
                })
            }
            val (code, body, _) = post(req.toString())
            if (code !in 200..299) return McpResult(false, error = "tools/call respondeu HTTP $code")
            val json = JSONObject(body)
            if (json.has("error")) {
                return McpResult(false, error = json.optJSONObject("error")?.optString("message") ?: "Erro em tools/call")
            }
            val content = json.optJSONObject("result")?.optJSONArray("content")
            val text = StringBuilder()
            if (content != null) {
                for (i in 0 until content.length()) {
                    val part = content.optJSONObject(i) ?: continue
                    if (part.optString("type") == "text") text.append(part.optString("text"))
                }
            }
            McpResult(true, text = text.toString())
        } catch (e: Exception) {
            McpResult(false, error = "Falha em tools/call: ${e.message ?: "erro desconhecido"}")
        }
    }

    fun disconnect() {
        sessionId = null
    }

    /** Um POST JSON-RPC. Retorna (codigo HTTP, corpo, cabecalhos). */
    private fun post(payload: String): Triple<Int, String, Map<String, String>> {
        val url = URL(endpoint)
        val conn = url.openConnection() as HttpURLConnection
        conn.requestMethod = "POST"
        conn.connectTimeout = TIMEOUT_MS
        conn.readTimeout = TIMEOUT_MS
        conn.doOutput = true
        conn.setRequestProperty("Content-Type", "application/json")
        conn.setRequestProperty("Accept", "application/json, text/event-stream")
        for ((key, value) in headers) conn.setRequestProperty(key, value)
        sessionId?.let { conn.setRequestProperty(HEADER_SESSION_ID, it) }
        OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { it.write(payload) }
        val code = conn.responseCode
        val stream = if (code in 200..299) conn.inputStream else conn.errorStream
        val body = if (stream != null) {
            BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { it.readText() }
        } else ""
        val headers = conn.headerFields
            .filterKeys { it != null }
            .mapKeys { it.key!!.lowercase() }
            .mapValues { it.value.firstOrNull() ?: "" }
        conn.disconnect()
        return Triple(code, body, headers)
    }
}
