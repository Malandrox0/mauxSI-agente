package ravi.maueve.mauxsi

import android.content.Context
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID

/**
 * Gerenciador do SERVIDOR MCP do mauxSI no app Android.
 *
 * O servidor em si roda no núcleo Python (runtimes/android/mcp_server.py,
 * 127.0.0.1:8766, Streamable HTTP, protocolo 2025-06-18). Esta classe é
 * só o lado do app: guarda o token no SecureStore, guarda quais
 * ferramentas estão ligadas (estilo MT Manager: cada ferramenta pode ser
 * desligada), mostra a URL de conexão para Muse, Claude e ChatGPT, e
 * verifica se o servidor está no ar.
 *
 * O token é gerado no Termux na primeira execução do mcp_server.py e
 * fica em ~/.mauxsi/mcp_token (0600). O usuário cola ele aqui UMA vez
 * (Mais > Servidor MCP); depois o app só mostra os 4 últimos caracteres.
 * O token nunca vai para log nem para o repositório.
 *
 * LIGAÇÃO PENDENTE (OpenCode): chamar [ensureToken] / [probe] a partir
 * de Mais (Ajustes) e do "Iniciar núcleo", e gravar mcp_enabled.json na
 * pasta do projeto quando o usuário ligar/desligar uma ferramenta.
 * Esta classe NÃO inicia o servidor sozinha: o núcleo é iniciado pelo
 * fluxo que já existe ("Iniciar núcleo" / server_min.py).
 */
class McpServer(private val context: Context) {

    companion object {
        const val DEFAULT_PORT = 8766
        const val MCP_PATH = "/mcp"
        const val TOKEN_NAME = "mcp_server_token"
        private const val PREFS = "mauxsi_mcp"

        /**
         * Ferramentas expostas pelo servidor MCP (as do nucleo nativo + as que
         * so existem no servidor Python: apk_sign e project_create).
         * A ordem aqui e a mesma de `runtimes/android/mcp_server.py`.
         */
        val TOOL_NAMES = listOf(
            "list_dir", "read_file", "search_text", "write_file", "make_dir",
            "copy", "move", "delete", "undo", "trash_list", "run_command",
            "model_status", "model_load", "model_generate",
            "apk_info", "apk_search", "apk_sign", "project_create"
        )
    }

    /** Lista fixa das ferramentas aceitas em `mcp_enabled.json`. */
    fun toolNames(): List<String> = TOOL_NAMES

    /** Se ja existe token colado (sem revelar o valor). */
    fun hasToken(): Boolean = !token().isNullOrBlank()

    private val store = SecureStore(context)
    private val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    /** URL do servidor MCP neste aparelho. Só loopback, nunca rede externa. */
    fun serverUrl(port: Int = DEFAULT_PORT): String =
        "http://127.0.0.1:$port$MCP_PATH"

    /** Token guardado (ou null se o usuário ainda não colou). */
    fun token(): String? = store.get(TOKEN_NAME)

    /** Últimos 4 caracteres do token, para mostrar na tela sem expor. */
    fun tokenLastFour(): String = store.lastFour(TOKEN_NAME)

    /** Guarda o token colado pelo usuário (apaga se vazio). */
    fun saveToken(value: String) = store.put(TOKEN_NAME, value.trim())

    /** Liga/desliga o servidor MCP (só a preferência; o processo é do núcleo). */
    fun setEnabled(on: Boolean) {
        prefs.edit().putBoolean("enabled", on).apply()
    }

    fun isEnabled(): Boolean = prefs.getBoolean("enabled", false)

    /** Ferramentas ligadas, por nome. Ausente = tudo ligado. */
    fun setToolEnabled(name: String, on: Boolean) {
        prefs.edit().putBoolean("tool_$name", on).apply()
    }

    fun isToolEnabled(name: String): Boolean =
        prefs.getBoolean("tool_$name", true)

    /** Texto pronto para colar no Muse, Claude ou ChatGPT. */
    fun connectInstructions(): String {
        val url = serverUrl()
        return "Servidor MCP do mauxSI (Streamable HTTP, protocolo 2025-06-18).\n" +
            "URL: $url\n" +
            "Autenticação: Authorization: Bearer <token do app, em Mais > Servidor MCP>\n" +
            "Ferramentas: list_dir, read_file, search_text, write_file, make_dir, " +
            "copy, move, delete, undo, trash_list, run_command, apk_info, " +
            "apk_search, apk_sign, project_create.\n" +
            "Escrita, execução e exclusão pedem aprovação no modo Assistido: " +
            "a primeira chamada devolve approval_required; reenvie com " +
            "\"approve\": true.\n" +
            "O servidor só escuta em 127.0.0.1. Fora do aparelho, use o " +
            "Tailscale do celular."
    }

    /** Verifica se o servidor responde em /health. Fora da thread de UI. */
    fun probe(port: Int = DEFAULT_PORT): Pair<Boolean, String> {
        return try {
            val url = URL("http://127.0.0.1:$port/health")
            val conn = url.openConnection() as HttpURLConnection
            conn.connectTimeout = 5_000
            conn.readTimeout = 5_000
            conn.requestMethod = "GET"
            val code = conn.responseCode
            if (code !in 200..299) return false to "Servidor MCP respondeu HTTP $code"
            val body = BufferedReader(InputStreamReader(conn.inputStream, Charsets.UTF_8))
                .use { it.readText() }
            conn.disconnect()
            val json = JSONObject(body)
            val tools = json.optInt("tools", 0)
            true to "Servidor MCP no ar: ${json.optString("name")} " +
                "${json.optString("version")}, $tools ferramentas"
        } catch (e: Exception) {
            false to "Servidor MCP fora do ar: ${e.message ?: "sem conexão"}"
        }
    }

    /** Gera um token novo local (só para testes; o token do núcleo é o que vale). */
    fun generateLocalToken(): String = UUID.randomUUID().toString().replace("-", "") +
        UUID.randomUUID().toString().replace("-", "")
}
