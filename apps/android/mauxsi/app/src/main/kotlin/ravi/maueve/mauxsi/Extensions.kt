package ravi.maueve.mauxsi

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.URL
import java.util.Locale

/** Aceita HTTPS em qualquer lugar e HTTP somente em 127.0.0.1/localhost. */
fun endpointAllowed(raw: String): Boolean {
    return try {
        val url = URL(raw)
        when (url.protocol) {
            "https" -> true
            "http" -> {
                val host = url.host
                host == "127.0.0.1" || host == "localhost" || host == "::1"
            }
            else -> false
        }
    } catch (e: Exception) {
        false
    }
}

data class Provider(
    val id: String,
    val name: String,
    val kind: String,
    val baseUrl: String,
    val model: String,
    val secretName: String
) {
    fun toJson(): JSONObject = JSONObject()
        .put("id", id)
        .put("name", name)
        .put("kind", kind)
        .put("baseUrl", baseUrl)
        .put("model", model)
        .put("secret", secretName)

    companion object {
        fun fromJson(json: JSONObject): Provider? {
            val id = json.optString("id", "")
            val name = json.optString("name", "")
            if (id.isEmpty() || name.isEmpty()) return null
            return Provider(
                id = id,
                name = name,
                kind = json.optString("kind", "custom"),
                baseUrl = json.optString("baseUrl", ""),
                model = json.optString("model", ""),
                secretName = json.optString("secret", "")
            )
        }
    }
}

data class Connector(
    val id: String,
    val name: String,
    val url: String,
    val auth: String,
    val secretName: String
) {
    fun toJson(): JSONObject = JSONObject()
        .put("id", id)
        .put("name", name)
        .put("url", url)
        .put("auth", auth)
        .put("secret", secretName)

    companion object {
        fun fromJson(json: JSONObject): Connector? {
            val id = json.optString("id", "")
            val name = json.optString("name", "")
            if (id.isEmpty() || name.isEmpty()) return null
            return Connector(
                id = id,
                name = name,
                url = json.optString("url", ""),
                auth = json.optString("auth", "none"),
                secretName = json.optString("secret", "")
            )
        }
    }
}

data class SkillDraft(
    val type: String,
    val name: String,
    val version: String,
    val author: String,
    val description: String,
    val instructions: String,
    val tools: List<String>,
    val endpoint: String,
    val json: JSONObject
)

data class SkillRecord(
    val id: String,
    val type: String,
    val name: String,
    val version: String,
    val author: String,
    val description: String,
    val instructions: String,
    val tools: List<String>,
    val endpoint: String,
    val file: File,
    val enabled: Boolean
) {
    val isPlugin: Boolean get() = type == "plugin"
}

/**
 * Guarda provedores, conectores e manifestos de habilidades/plugins.
 *
 * Habilidades e plugins sao DADOS declarativos: o app apenas lista, valida e
 * guarda. Nada executa sem uma acao do usuario e sem o Policy Engine do nucleo.
 */
class ExtensionStore(context: Context) {

    companion object {
        private const val KEY_PROVIDERS = "providers"
        private const val KEY_CONNECTORS = "connectors"
        private const val PREFIX_SKILL_ON = "skill_on_"
        private const val MAX_MANIFEST = 200_000
        const val LOCAL_PROVIDER_ID = "local-gguf"

        val KNOWN_TOOLS: Set<String> = setOf(
            "read_file", "list_dir", "search_text", "write_file", "make_dir",
            "copy", "move", "delete", "undo", "trash_list", "run_command"
        )
    }

    private val prefs = context.getSharedPreferences("mauxsi", Context.MODE_PRIVATE)
    private val secure = SecureStore(context)
    private val skillsDir = File(context.filesDir, "skills")
    private val pluginsDir = File(context.filesDir, "plugins")

    // --- provedores ------------------------------------------------------
    fun loadProviders(): MutableList<Provider> {
        val list = mutableListOf<Provider>()
        try {
            val raw = prefs.getString(KEY_PROVIDERS, "[]") ?: "[]"
            val array = JSONArray(raw)
            for (i in 0 until array.length()) {
                array.optJSONObject(i)?.let { json ->
                    Provider.fromJson(json)?.let { list.add(it) }
                }
            }
        } catch (e: Exception) {
            // dado corrompido: comeca vazio em vez de derrubar a tela
        }
        // Provedor embutido: modelo GGUF dentro do app. Nao e rede e nao
        // depende de chave; entra sempre, mesmo sem nenhum provedor salvo.
        if (list.none { it.id == LOCAL_PROVIDER_ID }) {
            list.add(localProvider())
        }
        return list
    }

    /** Provedor embutido do motor local (kind "local"). */
    fun localProvider(): Provider = Provider(
        id = LOCAL_PROVIDER_ID,
        name = "Modelo local (GGUF)",
        kind = LocalProvider.KIND,
        baseUrl = LocalProvider.BASE_URL,
        model = "local",
        secretName = ""
    )

    fun saveProviders(list: List<Provider>) {
        val array = JSONArray()
        list.forEach { array.put(it.toJson()) }
        prefs.edit().putString(KEY_PROVIDERS, array.toString()).apply()
    }

    fun addProvider(provider: Provider) {
        val list = loadProviders()
        list.removeAll { it.id == provider.id }
        list.add(provider)
        saveProviders(list)
    }

    fun removeProvider(id: String) {
        val list = loadProviders()
        list.firstOrNull { it.id == id }?.let { provider ->
            if (provider.secretName.isNotEmpty()) secure.remove(provider.secretName)
        }
        list.removeAll { it.id == id }
        saveProviders(list)
    }

    // --- conectores ------------------------------------------------------
    fun loadConnectors(): MutableList<Connector> {
        val list = mutableListOf<Connector>()
        try {
            val raw = prefs.getString(KEY_CONNECTORS, "[]") ?: "[]"
            val array = JSONArray(raw)
            for (i in 0 until array.length()) {
                array.optJSONObject(i)?.let { json ->
                    Connector.fromJson(json)?.let { list.add(it) }
                }
            }
        } catch (e: Exception) {
            // idem
        }
        return list
    }

    fun saveConnectors(list: List<Connector>) {
        val array = JSONArray()
        list.forEach { array.put(it.toJson()) }
        prefs.edit().putString(KEY_CONNECTORS, array.toString()).apply()
    }

    fun addConnector(connector: Connector) {
        val list = loadConnectors()
        list.removeAll { it.id == connector.id }
        list.add(connector)
        saveConnectors(list)
    }

    fun removeConnector(id: String) {
        val list = loadConnectors()
        list.firstOrNull { it.id == id }?.let { connector ->
            if (connector.secretName.isNotEmpty()) secure.remove(connector.secretName)
        }
        list.removeAll { it.id == id }
        saveConnectors(list)
    }

    // --- habilidades e plugins ------------------------------------------
    fun parseSkill(text: String): SkillDraft {
        if (text.length > MAX_MANIFEST) throw IllegalArgumentException("manifesto grande demais")
        val json = JSONObject(text)
        val rawType = json.optString("type", "").lowercase(Locale.ROOT)
        val type = when (rawType) {
            "skill", "habilidade" -> "skill"
            "plugin", "conector" -> "plugin"
            else -> throw IllegalArgumentException("tipo invalido (use skill ou plugin)")
        }
        val name = json.optString("name", "").trim()
        if (name.isEmpty()) throw IllegalArgumentException("manifesto sem nome")
        if (name.length > 80) throw IllegalArgumentException("nome longo demais")

        val tools = mutableListOf<String>()
        val array = json.optJSONArray("tools")
        if (array != null) {
            if (array.length() > 50) throw IllegalArgumentException("ferramentas demais")
            for (i in 0 until array.length()) {
                val tool = array.optString(i, "").trim()
                if (tool.isEmpty()) continue
                if (!KNOWN_TOOLS.contains(tool)) {
                    throw IllegalArgumentException("ferramenta nao permitida: " + tool)
                }
                if (!tools.contains(tool)) tools.add(tool)
            }
        }

        val endpoint = json.optString("endpoint", "").trim()
        if (endpoint.isNotEmpty() && !endpointAllowed(endpoint)) {
            throw IllegalArgumentException("endpoint precisa ser HTTPS (ou local)")
        }

        return SkillDraft(
            type = type,
            name = name,
            version = json.optString("version", "1"),
            author = json.optString("author", "desconhecido"),
            description = json.optString("description", ""),
            instructions = json.optString("instructions", ""),
            tools = tools,
            endpoint = endpoint,
            json = json
        )
    }

    fun saveSkill(draft: SkillDraft): SkillRecord {
        val dir = if (draft.type == "plugin") pluginsDir else skillsDir
        dir.mkdirs()
        val file = File(dir, ThemeSpec.slugify(draft.name) + ".json")
        file.writeText(draft.json.toString(2))
        return readSkill(file, draft.type)
            ?: throw IllegalStateException("nao foi possivel salvar o manifesto")
    }

    fun loadSkills(): List<SkillRecord> {
        val result = mutableListOf<SkillRecord>()
        scan(skillsDir, "skill", result)
        scan(pluginsDir, "plugin", result)
        return result.sortedBy { it.name.lowercase(Locale.ROOT) }
    }

    private fun scan(dir: File, type: String, target: MutableList<SkillRecord>) {
        if (!dir.isDirectory) return
        val files = dir.listFiles() ?: return
        files.filter { it.isFile && it.name.endsWith(".json") }.forEach { file ->
            try {
                readSkill(file, type)?.let { target.add(it) }
            } catch (e: Exception) {
                // manifesto invalido nao derruba a lista
            }
        }
    }

    private fun readSkill(file: File, typeHint: String): SkillRecord? {
        val json = JSONObject(file.readText())
        val name = json.optString("name", "").trim()
        if (name.isEmpty()) return null
        val rawType = json.optString("type", typeHint).lowercase(Locale.ROOT)
        val type = if (rawType == "plugin" || rawType == "conector") "plugin" else "skill"
        val tools = mutableListOf<String>()
        val array = json.optJSONArray("tools")
        if (array != null) {
            for (i in 0 until array.length()) {
                val tool = array.optString(i, "").trim()
                if (tool.isNotEmpty()) tools.add(tool)
            }
        }
        val id = type + ":" + file.nameWithoutExtension
        return SkillRecord(
            id = id,
            type = type,
            name = name,
            version = json.optString("version", "1"),
            author = json.optString("author", "desconhecido"),
            description = json.optString("description", ""),
            instructions = json.optString("instructions", ""),
            tools = tools,
            endpoint = json.optString("endpoint", ""),
            file = file,
            enabled = prefs.getBoolean(PREFIX_SKILL_ON + id, false)
        )
    }

    fun setSkillEnabled(record: SkillRecord, enabled: Boolean) {
        prefs.edit().putBoolean(PREFIX_SKILL_ON + record.id, enabled).apply()
    }

    fun deleteSkill(record: SkillRecord) {
        record.file.delete()
        prefs.edit().remove(PREFIX_SKILL_ON + record.id).apply()
    }
}
