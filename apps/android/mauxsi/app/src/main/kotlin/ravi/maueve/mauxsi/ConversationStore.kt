package ravi.maueve.mauxsi

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.UUID

/**
 * Uma mensagem guardada no historico. `toolCalls` existe nas respostas do
 * modelo; `toolCallId`/`toolName` existem nas respostas de ferramenta.
 */
data class ChatMsg(
    val role: String,
    var content: String,
    val toolCalls: MutableList<ToolCallReq> = mutableListOf(),
    val toolCallId: String = "",
    val toolName: String = "",
    val toolOk: Boolean = true
) {
    fun toJson(): JSONObject {
        val json = JSONObject()
        json.put("role", role)
        json.put("content", content)
        if (toolCallId.isNotEmpty()) json.put("toolCallId", toolCallId)
        if (toolName.isNotEmpty()) json.put("toolName", toolName)
        if (role == "tool") json.put("toolOk", toolOk)
        if (toolCalls.isNotEmpty()) {
            val array = JSONArray()
            for (call in toolCalls) {
                array.put(
                    JSONObject()
                        .put("id", call.id)
                        .put("name", call.name)
                        .put("args", call.args)
                )
            }
            json.put("toolCalls", array)
        }
        return json
    }

    companion object {
        fun fromJson(json: JSONObject): ChatMsg {
            val calls = mutableListOf<ToolCallReq>()
            val array = json.optJSONArray("toolCalls")
            if (array != null) {
                for (i in 0 until array.length()) {
                    val item = array.optJSONObject(i) ?: continue
                    calls.add(
                        ToolCallReq(
                            id = item.optString("id", ""),
                            name = item.optString("name", ""),
                            args = item.optString("args", "{}")
                        )
                    )
                }
            }
            return ChatMsg(
                role = json.optString("role", "user"),
                content = json.optString("content", ""),
                toolCalls = calls,
                toolCallId = json.optString("toolCallId", ""),
                toolName = json.optString("toolName", ""),
                toolOk = json.optBoolean("toolOk", true)
            )
        }
    }
}

data class Conversation(
    val id: String,
    var title: String,
    var updatedAt: Long,
    var providerId: String,
    var model: String,
    val messages: MutableList<ChatMsg>
) {
    fun toJson(): JSONObject {
        val json = JSONObject()
        json.put("id", id)
        json.put("title", title)
        json.put("updatedAt", updatedAt)
        json.put("providerId", providerId)
        json.put("model", model)
        val array = JSONArray()
        for (msg in messages) array.put(msg.toJson())
        json.put("messages", array)
        return json
    }

    companion object {
        fun fromJson(json: JSONObject): Conversation? {
            val id = json.optString("id", "")
            if (id.isEmpty()) return null
            val messages = mutableListOf<ChatMsg>()
            val array = json.optJSONArray("messages")
            if (array != null) {
                for (i in 0 until array.length()) {
                    array.optJSONObject(i)?.let { messages.add(ChatMsg.fromJson(it)) }
                }
            }
            return Conversation(
                id = id,
                title = json.optString("title", "Conversa"),
                updatedAt = json.optLong("updatedAt", 0L),
                providerId = json.optString("providerId", ""),
                model = json.optString("model", ""),
                messages = messages
            )
        }
    }
}

/**
 * Guarda conversas como arquivos JSON privados do app. Sem banco, sem
 * biblioteca externa. Limite de 60 conversas para nao crescer sem controle.
 *
 * Pastas separadas por `folder`: "conversations" (chat) e "tasks" (Operar).
 */
class ConversationStore(context: Context, folder: String = "conversations") {

    private val dir = File(context.filesDir, folder)

    init {
        if (!dir.isDirectory) dir.mkdirs()
    }

    fun list(): MutableList<Conversation> {
        val result = mutableListOf<Conversation>()
        val files = dir.listFiles() ?: return result
        for (file in files) {
            if (!file.isFile || !file.name.endsWith(".json")) continue
            try {
                Conversation.fromJson(JSONObject(file.readText()))?.let { result.add(it) }
            } catch (e: Exception) {
                // arquivo corrompido nao derruba a lista
            }
        }
        result.sortByDescending { it.updatedAt }
        return result
    }

    fun load(id: String): Conversation? {
        val file = File(dir, safeName(id) + ".json")
        if (!file.isFile) return null
        return try {
            Conversation.fromJson(JSONObject(file.readText()))
        } catch (e: Exception) {
            null
        }
    }

    fun save(conversation: Conversation) {
        try {
            File(dir, safeName(conversation.id) + ".json")
                .writeText(conversation.toJson().toString())
            trim()
        } catch (e: Exception) {
            // sem espaco/permissao: a conversa segue em memoria
        }
    }

    fun delete(id: String) {
        File(dir, safeName(id) + ".json").delete()
    }

    fun create(title: String = "Nova conversa", providerId: String = "", model: String = ""): Conversation {
        return Conversation(
            id = "c" + UUID.randomUUID().toString().replace("-", "").take(14),
            title = title,
            updatedAt = System.currentTimeMillis(),
            providerId = providerId,
            model = model,
            messages = mutableListOf()
        )
    }

    fun titleFrom(text: String): String {
        val clean = text.replace(Regex("\\s+"), " ").trim()
        return if (clean.length <= 44) clean.ifEmpty { "Nova conversa" } else clean.take(42) + "…"
    }

    private fun trim() {
        val files = dir.listFiles()?.filter { it.isFile && it.name.endsWith(".json") } ?: return
        if (files.size <= 60) return
        files.sortedBy { it.lastModified() }.take(files.size - 60).forEach { it.delete() }
    }

    private fun safeName(id: String): String =
        id.replace(Regex("[^A-Za-z0-9._-]"), "_")
}
