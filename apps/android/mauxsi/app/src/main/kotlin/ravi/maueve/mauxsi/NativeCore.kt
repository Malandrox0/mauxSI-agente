package ravi.maueve.mauxsi

import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.File
import java.io.InputStreamReader
import java.net.ServerSocket
import java.net.Socket

/**
 * Nucleo nativo do app (v1.11): registry + Policy Engine + ferramentas,
 * rodando DENTRO do processo do mauxSI, sem Python e sem Termux.
 *
 * O contrato e o MESMO do `runtimes/android/server_min.py`, para nada
 * que ja fala com o nucleo precisar mudar:
 * - GET  /health -> {"status","name","version","level","tools"}
 * - GET  /tools  -> {"tools": [{name, risk, category, description}]}
 * - POST /echo   -> {"text"} -> {"echo"}
 * - POST /tool   -> {"tool","args","approve"} -> {"ok","tool","output","error","events"}
 *
 * O servidor HTTP em processo usa so `java.net.ServerSocket` e escuta
 * SOMENTE em 127.0.0.1:8765. Sem ele, Chat/Operar/Terminal/Arquivos
 * continuam funcionando chamando [run] direto (o transporte e um
 * detalhe; o nucleo e o mesmo).
 *
 * Aprovacao: WRITE/EXECUTE/DESTRUCTIVE no nivel Assistido devolvem
 * `approval_required` quando [approve] e false — igual ao Python, onde
 * o AgentCore pergunta ao aprovador. A tela mostra o dialogo e reenvia
 * com approve=true, exatamente como ja faz com o /tool do Termux.
 */
class NativeCore(
    private val filesDir: File,
    private val projectFolder: String? = null,
    private val level: NativeAutonomy = NativeAutonomy.ASSISTIDO
) {

    companion object {
        const val NAME = "mauxsi-core"
        const val VERSION = "0.2.0-native"
        const val HOST = "127.0.0.1"
        const val PORT = 8765
        const val MAX_BODY = 64 * 1024
    }

    private val trashRoot = File(filesDir, ".mauxsi/trash")

    /**
     * Log do nucleo em filesDir/.mauxsi/core.log.
     *
     * A tela cita este arquivo quando algo falha (antes so existia o log do
     * Termux). Falha de log nunca derruba o nucleo.
     */
    fun logLine(message: String) {
        try {
            val dir = File(filesDir, ".mauxsi")
            dir.mkdirs()
            val stamp = java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss", java.util.Locale.US)
                .format(java.util.Date())
            File(dir, "core.log").appendText("$stamp  $message\n")
        } catch (e: Exception) {
            // sem log: segue funcionando
        }
    }

    /** Raizes onde o nucleo pode trabalhar: app + pasta do projeto + armazenamento. */
    fun allowedRoots(): List<String> {
        val roots = mutableListOf(filesDir.absolutePath)
        projectFolder?.takeIf { it.isNotBlank() }?.let { roots.add(it) }
        val shared = File("/storage/emulated/0")
        if (shared.isDirectory) roots.add(shared.absolutePath)
        return roots
    }

    private fun ownRoots(): List<String> = allowedRoots()

    private val tools = NativeFileTools(trashRoot, ownRoots())
    private val apks = NativeApkTools(ownRoots(), filesDir)

    data class ToolDef(
        val name: String,
        val risk: NativeRisk,
        val category: String,
        val description: String
    )

    fun toolDefs(): List<ToolDef> = listOf(
        ToolDef("list_dir", NativeRisk.READ, "arquivos", "Lista arquivos e pastas de um diretorio do aparelho."),
        ToolDef("read_file", NativeRisk.READ, "arquivos", "Le o conteudo de um arquivo de texto."),
        ToolDef("search_text", NativeRisk.READ, "arquivos", "Procura um texto dentro dos arquivos de uma pasta."),
        ToolDef("trash_list", NativeRisk.READ, "arquivos", "Lista o que esta guardado na lixeira do agente."),
        ToolDef("write_file", NativeRisk.WRITE, "arquivos", "Escreve ou sobrescreve um arquivo (guarda copia de seguranca)."),
        ToolDef("make_dir", NativeRisk.WRITE, "arquivos", "Cria uma pasta."),
        ToolDef("copy", NativeRisk.WRITE, "arquivos", "Copia arquivo ou pasta."),
        ToolDef("move", NativeRisk.WRITE, "arquivos", "Move ou renomeia arquivo ou pasta."),
        ToolDef("delete", NativeRisk.DESTRUCTIVE, "arquivos", "Move um arquivo ou pasta para a lixeira do agente."),
        ToolDef("undo", NativeRisk.DESTRUCTIVE, "arquivos", "Desfaz uma escrita, movimento ou exclusao usando a lixeira."),
        ToolDef("run_command", NativeRisk.EXECUTE, "terminal", "Executa um comando no shell do proprio app, com timeout e pasta restrita."),
        ToolDef("model_status", NativeRisk.READ, "modelo", "Diz se ha modelo GGUF carregado no motor do app e qual."),
        ToolDef("model_load", NativeRisk.EXECUTE, "modelo", "Carrega um arquivo .gguf no motor do app (llama.cpp). Nao usa Termux."),
        ToolDef("model_generate", NativeRisk.EXECUTE, "modelo", "Gera texto com o modelo local carregado, offline."),
        ToolDef("apk_info", NativeRisk.READ, "apk", "Inspeciona um APK: entradas, tamanhos, SHA-256, dex e assinatura (v1/v2). Nao instala."),
        ToolDef("apk_search", NativeRisk.READ, "apk", "Procura um texto dentro de um APK (dex, manifest, xml) sem descompilar.")
    )

    fun toolsJson(): JSONArray {
        val array = JSONArray()
        toolDefs().forEach { def ->
            array.put(
                JSONObject()
                    .put("name", def.name)
                    .put("risk", def.risk.name)
                    .put("category", def.category)
                    .put("description", def.description)
            )
        }
        return array
    }

    fun healthJson(): JSONObject = JSONObject()
        .put("status", "ok")
        .put("name", NAME)
        .put("version", VERSION)
        .put("level", level.name.lowercase())
        .put("tools", toolDefs().size)
        .put("native", true)

    /**
     * Executa uma ferramenta pelo Policy Engine. [approve] so vale para
     * acoes que pedem confirmacao. Retorno no mesmo formato do /tool.
     */
    fun run(tool: String, args: JSONObject, approve: Boolean = false): JSONObject {
        val def = toolDefs().firstOrNull { it.name == tool }
            ?: return JSONObject()
                .put("ok", false).put("tool", tool)
                .put("output", JSONObject.NULL)
                .put("error", "ferramenta desconhecida: $tool")
                .put("events", JSONArray())
        val pathArg = args.optString("path", args.optString("src", ""))
        if (NativePolicy.isProtected(pathArg, ownRoots())) {
            return JSONObject()
                .put("ok", false).put("tool", tool)
                .put("output", JSONObject.NULL)
                .put("error", "caminho protegido: $pathArg")
                .put("events", JSONArray())
        }
        val decision = NativePolicy.evaluate(level, def.risk, def.category)
        if (decision == NativeDecision.DENY) {
            return JSONObject()
                .put("ok", false).put("tool", tool)
                .put("output", JSONObject.NULL)
                .put("error", "negado pelo Policy Engine (${level.name}/${def.risk.name})")
                .put("events", JSONArray())
        }
        if (decision == NativeDecision.ASK && !approve) {
            return JSONObject()
                .put("ok", false).put("tool", tool)
                .put("output", JSONObject.NULL)
                .put("error", "approval_required")
                .put("events", JSONArray(listOf("approval_required")))
        }
        return try {
            val output = execute(def.name, args)
            JSONObject()
                .put("ok", true).put("tool", tool)
                .put("output", output).put("error", JSONObject.NULL)
                .put("events", JSONArray(listOf("tool_executed")))
        } catch (e: Exception) {
            JSONObject()
                .put("ok", false).put("tool", tool)
                .put("output", JSONObject.NULL)
                .put("error", e.message ?: e.javaClass.simpleName)
                .put("events", JSONArray())
        }
    }

    private fun execute(name: String, args: JSONObject): Any {
        return when (name) {
            "model_status" -> JSONObject()
                .put("available", LlamaEngine.isAvailable())
                .put("loaded", LlamaEngine.isLoaded())
                .put("model", LlamaEngine.loadedModel())
                .put("description", LlamaEngine.describe())
            "model_load" -> {
                if (!LlamaEngine.isAvailable()) {
                    throw IllegalStateException("motor nativo ausente neste APK (libllama-android.so)")
                }
                var path = args.getString("path")
                if (!File(path).isAbsolute) {
                    // Caminho relativo: procura primeiro em files/models, depois
                    // na pasta do projeto (nunca no diretorio de trabalho do SO).
                    val inModels = File(File(filesDir, "models"), path)
                    path = if (inModels.isFile) {
                        inModels.absolutePath
                    } else {
                        projectFolder?.let { File(it, path).absolutePath } ?: inModels.absolutePath
                    }
                }
                val message = LlamaEngine.load(
                    path,
                    args.optInt("threads", 4),
                    args.optInt("context", 2048),
                    args.optBoolean("force", false)
                )
                if (!LlamaEngine.isLoaded()) throw IllegalStateException(message)
                message
            }
            "model_generate" -> {
                if (!LlamaEngine.isLoaded()) {
                    throw IllegalStateException("nenhum modelo carregado (use model_load antes)")
                }
                LlamaEngine.generate(
                    args.getString("prompt"),
                    args.optInt("max_tokens", 256),
                    args.optDouble("temperature", 0.35).toFloat()
                )
            }
            "apk_info" -> apks.info(args.getString("path"))
            "apk_search" -> apks.search(
                args.getString("path"),
                args.getString("pattern"),
                args.optInt("max_results", NativeApkTools.MAX_SEARCH_RESULTS),
                args.optBoolean("case_sensitive", true),
                args.optLong("max_entry_bytes", NativeApkTools.DEFAULT_ENTRY_BYTES)
            )
            "list_dir" -> tools.listDir(args.optString("path", "."))
            "read_file" -> tools.readFile(args.optString("path"), args.optInt("max_bytes", NativeFileTools.MAX_READ))
            "search_text" -> tools.searchText(
                args.getString("pattern"),
                args.optString("path", "."),
                args.optString("include", "*"),
                args.optInt("max_results", NativeFileTools.MAX_SEARCH_RESULTS),
                args.optBoolean("case_sensitive", true),
                args.optBoolean("regex", false)
            )
            "trash_list" -> tools.trash.list()
            "write_file" -> tools.writeFile(
                args.getString("path"), args.getString("content"),
                args.optBoolean("overwrite", true)
            )
            "make_dir" -> tools.makeDir(args.getString("path"))
            "copy" -> tools.copy(args.getString("src"), args.getString("dst"), args.optBoolean("overwrite", false))
            "move" -> tools.move(args.getString("src"), args.getString("dst"), args.optBoolean("overwrite", false))
            "delete" -> tools.delete(args.getString("path"))
            "undo" -> tools.undo(args.getString("entry"), args.optBoolean("force", false))
            "run_command" -> NativeCommand.runCommand(
                args.getString("command"),
                args.optString("cwd", null).takeIf { it.isNotBlank() },
                args.optInt("timeout", NativeCommand.DEFAULT_TIMEOUT).takeIf { args.has("timeout") },
                args.optInt("max_output_bytes", NativeCommand.DEFAULT_MAX_OUTPUT).takeIf { args.has("max_output_bytes") },
                allowedRoots()
            )
            else -> throw IllegalArgumentException("ferramenta desconhecida: $name")
        }
    }

    // --- servidor HTTP em processo (mesmo contrato do server_min.py) -------

    @Volatile private var server: ServerSocket? = null
    @Volatile private var running = false

    fun isRunning(): Boolean = running

    /** Sobe o servidor em 127.0.0.1:8765 numa thread propria. */
    fun startHttp(): Boolean {
        if (running) return true
        return try {
            val socket = ServerSocket(PORT, 8, java.net.InetAddress.getByName(HOST))
            server = socket
            running = true
            Thread({
                while (running) {
                    try {
                        val client = socket.accept()
                        Thread({ handleHttp(client) }, "mauxsi-core-http").start()
                    } catch (e: Exception) {
                        if (running) Thread.sleep(50)
                    }
                }
            }, "mauxsi-core-accept").apply { isDaemon = true }.start()
            logLine("nucleo online em $HOST:$PORT (v$VERSION, nivel ${level.name.lowercase()})")
            true
        } catch (e: Exception) {
            running = false
            logLine("falha ao abrir $HOST:$PORT: ${e.message ?: e.javaClass.simpleName}")
            false
        }
    }

    fun stopHttp() {
        running = false
        try { server?.close() } catch (e: Exception) { /* ja fechado */ }
        server = null
        logLine("nucleo parado")
    }

    private fun handleHttp(client: Socket) {
        try {
            client.soTimeout = 30_000
            val reader = BufferedReader(InputStreamReader(client.getInputStream(), Charsets.UTF_8))
            val requestLine = reader.readLine() ?: return
            val parts = requestLine.split(" ")
            if (parts.size < 2) return
            val method = parts[0]
            val path = parts[1].substringBefore('?')
            var contentLength = 0
            var line: String?
            while (reader.readLine().also { line = it } != null && line!!.isNotEmpty()) {
                val header = line!!.split(":", limit = 2)
                if (header.size == 2 && header[0].trim().equals("Content-Length", ignoreCase = true)) {
                    contentLength = header[1].trim().toIntOrNull() ?: 0
                }
            }
            if (contentLength > MAX_BODY) {
                sendHttp(client, 413, JSONObject().put("error", "corpo grande demais"))
                return
            }
            val bodyChars = CharArray(contentLength)
            var read = 0
            while (read < contentLength) {
                val n = reader.read(bodyChars, read, contentLength - read)
                if (n == -1) break
                read += n
            }
            val body = String(bodyChars, 0, read)
            when {
                method == "GET" && path == "/health" -> sendHttp(client, 200, healthJson())
                method == "GET" && path == "/tools" -> sendHttp(client, 200, JSONObject().put("tools", toolsJson()))
                method == "POST" && path == "/echo" -> {
                    val text = try { JSONObject(body).optString("text", "") } catch (e: Exception) { "" }
                    sendHttp(client, 200, JSONObject().put("echo", text))
                }
                method == "POST" && path == "/tool" -> {
                    val json = try { JSONObject(body) } catch (e: Exception) {
                        sendHttp(client, 400, JSONObject().put("error", "JSON invalido"))
                        return
                    }
                    val tool = json.optString("tool", "")
                    if (tool.isEmpty()) {
                        sendHttp(client, 400, JSONObject().put("error", "campo 'tool' obrigatorio"))
                        return
                    }
                    val args = json.optJSONObject("args") ?: JSONObject()
                    sendHttp(client, 200, run(tool, args, json.optBoolean("approve", false)))
                }
                else -> sendHttp(client, 404, JSONObject().put("error", "nao encontrado"))
            }
        } catch (e: Exception) {
            try { sendHttp(client, 500, JSONObject().put("error", e.message ?: "erro")) } catch (ignored: Exception) { }
        } finally {
            try { client.close() } catch (e: Exception) { }
        }
    }

    private fun sendHttp(client: Socket, code: Int, payload: JSONObject) {
        val data = payload.toString().toByteArray(Charsets.UTF_8)
        val head = "HTTP/1.1 $code OK\r\nContent-Type: application/json; charset=utf-8\r\n" +
            "Content-Length: ${data.size}\r\nConnection: close\r\n\r\n"
        client.getOutputStream().write(head.toByteArray(Charsets.UTF_8))
        client.getOutputStream().write(data)
        client.getOutputStream().flush()
    }
}
