package ravi.maueve.mauxsi

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

/**
 * Ferramentas de arquivos nativas do app (nucleo nativo, v1.11).
 *
 * Porte de `runtimes/android/file_tools.py` (C2.1/C2.3/C2.4) para Kotlin
 * puro, sem Python e sem Termux. Mesmos nomes, mesmos riscos, mesmas
 * regras: leitura ate 100 KB, busca ate 50 resultados, lixeira do agente
 * com desfazer, nada apagado de verdade, caminhos protegidos recusados.
 *
 * A lixeira fica em filesDir/.mauxsi/trash (dentro do app), nao em
 * ~/.mauxsi do Termux. O projeto do usuario continua sendo a pasta
 * escolhida por ele (RouterPrefs.projectFolder); o app so tem acesso
 * TOTAL dentro dela + dentro dos proprios diretorios.
 */
class NativeFileTools(
    private val trashRoot: File,
    private val ownRoots: List<String> = emptyList()
) {

    companion object {
        const val MAX_READ = 100_000
        const val MAX_SEARCH_RESULTS = 50
        const val MAX_SEARCH_FILE = 2_000_000L
        val SKIP_DIRS = setOf(".git", "node_modules", "__pycache__", ".venv", "venv")
    }

    private fun abs(path: String): File = File(path)

    private fun guard(vararg paths: String?) {
        for (raw in paths) {
            if (raw.isNullOrEmpty()) continue
            if (NativePolicy.isProtected(raw, ownRoots)) {
                throw SecurityException("caminho protegido: $raw")
            }
        }
    }

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buffer = ByteArray(1 shl 20)
            var read: Int
            while (input.read(buffer).also { read = it } != -1) {
                digest.update(buffer, 0, read)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }

    // --- lixeira -----------------------------------------------------------

    inner class Trash {
        val root: File = trashRoot

        fun begin(path: String, kind: String = "overwrite"): String {
            val target = abs(path)
            val existed = target.exists()
            val id = newId()
            val dir = File(root, id)
            dir.mkdirs()
            val meta = JSONObject()
                .put("id", id)
                .put("kind", if (kind == "create" && existed) "overwrite" else kind)
                .put("original", target.absolutePath)
                .put("existed", existed)
                .put("payload", false)
                .put("created_at", System.currentTimeMillis() / 1000.0)
            if (existed) {
                copyEntry(target, File(dir, "payload"))
                meta.put("payload", true)
            }
            File(dir, "meta.json").writeText(meta.toString(2))
            return id
        }

        fun take(path: String): String {
            val target = abs(path)
            if (!target.exists()) throw IllegalStateException("nao existe: $path")
            val id = newId()
            val dir = File(root, id)
            dir.mkdirs()
            val moved = target.renameTo(File(dir, "payload"))
            if (!moved) {
                copyEntry(target, File(dir, "payload"))
                deleteEntry(target)
            }
            File(dir, "meta.json").writeText(
                JSONObject()
                    .put("id", id).put("kind", "delete")
                    .put("original", target.absolutePath).put("existed", true)
                    .put("payload", true)
                    .put("created_at", System.currentTimeMillis() / 1000.0)
                    .toString(2)
            )
            return id
        }

        fun trackMove(src: String, dst: String): String {
            val id = newId()
            val dir = File(root, id)
            dir.mkdirs()
            File(dir, "meta.json").writeText(
                JSONObject()
                    .put("id", id).put("kind", "move")
                    .put("original", abs(dst).absolutePath)
                    .put("src", abs(src).absolutePath)
                    .put("dst", abs(dst).absolutePath)
                    .put("existed", true).put("payload", false)
                    .put("created_at", System.currentTimeMillis() / 1000.0)
                    .toString(2)
            )
            return id
        }

        fun recordWritten(entryId: String, path: String) {
            val dir = File(root, entryId)
            val meta = JSONObject(File(dir, "meta.json").readText())
            val file = abs(path)
            meta.put("written_sha256", sha256(file))
            meta.put("written_size", file.length())
            File(dir, "meta.json").writeText(meta.toString(2))
        }

        fun list(): JSONArray {
            val out = JSONArray()
            if (!root.isDirectory) return out
            root.listFiles()?.sortedByDescending { it.name }?.forEach { dir ->
                try {
                    out.put(JSONObject(File(dir, "meta.json").readText()))
                } catch (e: Exception) {
                    // entrada corrompida: ignora, nao derruba a lista
                }
            }
            return out
        }

        fun restore(entryId: String, force: Boolean = false): JSONObject {
            val dir = File(root, entryId)
            val meta = JSONObject(File(dir, "meta.json").readText())
            val kind = meta.optString("kind", "")
            val original = File(meta.getString("original"))
            guard(original.absolutePath)
            if (kind == "move") {
                val src = File(meta.getString("src"))
                val dst = File(meta.getString("dst"))
                if (!dst.exists()) throw IllegalStateException("destino do move nao existe mais: ${dst.path}")
                var savedCurrent = ""
                if (src.exists()) {
                    if (!force) throw IllegalStateException("origem ja ocupada: ${src.path} (use force=true para guarda-la na lixeira)")
                    savedCurrent = begin(src.path, "undo-replaced")
                    deleteEntry(src)
                }
                val voltou = dst.renameTo(src) || run {
                    try {
                        copyEntry(dst, src)
                        deleteEntry(dst)
                        true
                    } catch (e: Exception) {
                        false
                    }
                }
                if (!voltou) throw IllegalStateException("nao consegui desfazer o move: ${src.path}")
                dir.deleteRecursively()
                return JSONObject().put("restored", src.path).put("removed", dst.path).put("saved_current", savedCurrent)
            }
            if (!meta.optBoolean("existed", false)) {
                var removed = false
                if (original.exists()) {
                    if (!force) {
                        val current = if (original.isFile) sha256(original) else ""
                        if (current != meta.optString("written_sha256", "")) {
                            throw IllegalStateException("arquivo mudou desde a escrita; use force=true para remove-lo")
                        }
                    }
                    deleteEntry(original)
                    removed = true
                }
                dir.deleteRecursively()
                return JSONObject().put("restored", original.path).put("removed", removed).put("saved_current", "")
            }
            val payload = File(dir, "payload")
            if (!payload.exists()) throw IllegalStateException("conteudo guardado nao encontrado: $entryId")
            var savedCurrent = ""
            if (original.exists()) {
                savedCurrent = begin(original.path, "undo-replaced")
                deleteEntry(original)
            }
            original.parentFile?.mkdirs()
            val voltou = payload.renameTo(original) || run {
                try {
                    copyEntry(payload, original)
                    true
                } catch (e: Exception) {
                    false
                }
            }
            if (!voltou) {
                throw IllegalStateException("nao consegui restaurar ${original.path}")
            }
            dir.deleteRecursively()
            return JSONObject().put("restored", original.path).put("removed", "").put("saved_current", savedCurrent)
        }

        private fun newId(): String {
            val stamp = java.text.SimpleDateFormat("yyyyMMdd-HHmmss", java.util.Locale.US)
                .format(java.util.Date())
            return "$stamp-${java.util.UUID.randomUUID().toString().take(8)}"
        }
    }

    val trash = Trash()

    private fun copyEntry(src: File, dst: File) {
        if (src.isDirectory) {
            dst.mkdirs()
            src.listFiles()?.forEach { child -> copyEntry(child, File(dst, child.name)) }
        } else {
            dst.parentFile?.mkdirs()
            src.copyTo(dst, overwrite = true)
        }
    }

    private fun deleteEntry(target: File) {
        if (target.isDirectory) target.deleteRecursively() else target.delete()
    }

    // --- leitura -----------------------------------------------------------

    fun readFile(path: String, maxBytes: Int = MAX_READ): String {
        guard(path)
        return abs(path).readText(Charsets.UTF_8).take(maxBytes)
    }

    fun listDir(path: String = "."): JSONObject {
        guard(path)
        val target = abs(path)
        if (!target.isDirectory) throw IllegalStateException("nao e uma pasta: $path")
        val entries = JSONArray()
        val files = target.listFiles()?.sortedWith(
            compareBy({ !it.isDirectory }, { it.name.lowercase() })
        ) ?: emptyList()
        for (item in files) {
            val kind = when {
                item.isDirectory -> "dir"
                else -> "file"
            }
            entries.put(
                JSONObject()
                    .put("name", item.name)
                    .put("kind", kind)
                    .put("size", if (kind == "file") item.length() else JSONObject.NULL)
                    .put("mtime", item.lastModified() / 1000.0)
            )
        }
        return JSONObject()
            .put("path", target.absolutePath)
            .put("entries", entries)
            .put("count", entries.length())
    }

    fun searchText(
        pattern: String,
        path: String = ".",
        include: String = "*",
        maxResults: Int = MAX_SEARCH_RESULTS,
        caseSensitive: Boolean = true,
        regex: Boolean = false
    ): JSONArray {
        guard(path)
        val root = abs(path)
        if (!root.isDirectory) throw IllegalStateException("nao e uma pasta: $path")
        val expr = if (regex) pattern else Regex.escape(pattern)
        val options = if (caseSensitive) emptySet() else setOf(RegexOption.IGNORE_CASE)
        val matcher = Regex(expr, options)
        val glob = Regex(
            "^" + buildString {
                for (ch in include) {
                    when (ch) {
                        '*' -> append(".*")
                        '?' -> append('.')
                        else -> append(Regex.escape(ch.toString()))
                    }
                }
            } + "$",
            if (caseSensitive) emptySet() else setOf(RegexOption.IGNORE_CASE)
        )
        val out = JSONArray()
        root.walkTopDown()
            .onEnter { dir -> dir.name !in SKIP_DIRS }
            .filter { it.isFile && it.length() <= MAX_SEARCH_FILE && glob.matches(it.name) }
            .forEach { file ->
                if (out.length() >= maxResults) return@forEach
                try {
                    file.readLines(Charsets.UTF_8).forEachIndexed { index, line ->
                        if (out.length() >= maxResults) return@forEachIndexed
                        if (matcher.containsMatchIn(line)) {
                            out.put(
                                JSONObject()
                                    .put("path", file.absolutePath)
                                    .put("line", index + 1)
                                    .put("text", line.trim().take(300))
                            )
                        }
                    }
                } catch (e: Exception) {
                    // arquivo binario ou sem leitura: pula
                }
            }
        return out
    }

    // --- escrita -----------------------------------------------------------

    fun writeFile(path: String, content: String, overwrite: Boolean = true): JSONObject {
        guard(path)
        val target = abs(path)
        if (target.exists() && !overwrite) throw IllegalStateException("ja existe: $path")
        val entryId = trash.begin(path, if (target.exists()) "overwrite" else "create")
        target.parentFile?.mkdirs()
        target.writeText(content, Charsets.UTF_8)
        trash.recordWritten(entryId, path)
        return JSONObject()
            .put("path", target.absolutePath)
            .put("size", target.length())
            .put("undo_id", entryId)
    }

    fun makeDir(path: String): JSONObject {
        guard(path)
        val target = abs(path)
        target.mkdirs()
        return JSONObject().put("path", target.absolutePath).put("created", target.isDirectory)
    }

    fun copy(src: String, dst: String, overwrite: Boolean = false): JSONObject {
        guard(src, dst)
        val s = abs(src)
        val d = abs(dst)
        if (!s.exists()) throw IllegalStateException("nao existe: $src")
        if (d.exists() && !overwrite) throw IllegalStateException("destino ja existe: $dst")
        if (d.exists()) trash.begin(dst, "overwrite")
        copyEntry(s, d)
        return JSONObject().put("src", s.absolutePath).put("dst", d.absolutePath)
    }

    fun move(src: String, dst: String, overwrite: Boolean = false): JSONObject {
        guard(src, dst)
        val s = abs(src)
        val d = abs(dst)
        if (!s.exists()) throw IllegalStateException("nao existe: $src")
        if (d.exists() && !overwrite) throw IllegalStateException("destino ja existe: $dst")
        if (d.exists()) trash.begin(dst, "overwrite")
        d.parentFile?.mkdirs()
        val moved = s.renameTo(d)
        if (!moved) {
            copyEntry(s, d)
            deleteEntry(s)
        }
        val entryId = trash.trackMove(src, dst)
        return JSONObject()
            .put("src", s.absolutePath)
            .put("dst", d.absolutePath)
            .put("undo_id", entryId)
    }

    fun delete(path: String): JSONObject {
        guard(path)
        val target = abs(path)
        val roots = listOfNotNull(
            System.getProperty("user.home"),
            trashRoot.absolutePath
        )
        val normalized = NativePolicy.norm(target.absolutePath)
        for (root in roots) {
            val r = NativePolicy.norm(root).trimEnd('/')
            if (normalized == r) throw SecurityException("recusa apagar raiz do ambiente: $path")
            if (r.startsWith(normalized + "/")) throw SecurityException("recusa apagar pasta que contem o ambiente: $path")
        }
        val entryId = trash.take(path)
        return JSONObject().put("path", target.absolutePath).put("undo_id", entryId)
    }

    fun undo(entry: String, force: Boolean = false): JSONObject = trash.restore(entry, force)
}
