package ravi.maueve.mauxsi

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.util.zip.ZipFile

/**
 * Inspetor de APK nativo (v1.13), no espirito do inspetor do MT Manager.
 *
 * Duas ferramentas, as duas de LEITURA:
 * - [info]: abre o ZIP do APK e responde entradas, tamanhos, SHA-256,
 *   quantidade de dex, `AndroidManifest.xml` e quais assinaturas existem
 *   (v1 pelos arquivos em META-INF e v2/v3 pelo bloco "APK Sig Block 42").
 * - [search]: procura um texto dentro das entradas de texto do APK
 *   (`classes*.dex`, `AndroidManifest.xml`, `.xml`, `.json`, `.txt`,
 *   `.properties`), com limite de bytes por entrada e de resultados.
 *   Nao descompila: e busca crua, honesta, suficiente para responder
 *   "esse APK tem tal recurso?" sem depender de aapt2 nem de Termux.
 *
 * Sem `aapt2` no aparelho, package/versao/SDKs voltam nulos com o motivo
 * (mesmo comportamento do `apk_info` em Python). Nada aqui apaga,
 * sobrescreve ou instala nada.
 */
class NativeApkTools(
    private val ownRoots: List<String> = emptyList(),
    private val baseDir: File? = null
) {

    companion object {
        const val MAX_SEARCH_RESULTS = 40
        const val MAX_ENTRY_BYTES = 16_000_000L
        const val DEFAULT_ENTRY_BYTES = 8_000_000L
        const val MAX_TOTAL_SEARCH_BYTES = 64_000_000L
        const val SNIPPET = 120

        private val SIG_BLOCK = "APK Sig Block 42".toByteArray(Charsets.US_ASCII)

        /** Extensoes que valem a pena varrer. Tudo o mais e binario/sem texto. */
        fun looksTextual(name: String): Boolean {
            val lower = name.lowercase()
            return lower.endsWith(".dex") ||
                lower == "androidmanifest.xml" ||
                lower.endsWith(".xml") ||
                lower.endsWith(".json") ||
                lower.endsWith(".txt") ||
                lower.endsWith(".properties") ||
                lower.endsWith(".version") ||
                lower.endsWith(".rels")
        }
    }

    private fun resolve(path: String): File {
        val direct = File(path)
        if (direct.isAbsolute) return direct
        val base = baseDir
        if (base != null) {
            val candidate = File(base, path)
            if (candidate.exists()) return candidate
        }
        return direct
    }

    private fun open(path: String): ZipFile {
        val file = resolve(path)
        if (NativePolicy.isProtected(file.absolutePath, ownRoots)) {
            throw SecurityException("caminho protegido: ${file.absolutePath}")
        }
        if (!file.isFile) throw IllegalArgumentException("apk nao encontrado: $path")
        if (!file.name.lowercase().endsWith(".apk")) {
            throw IllegalArgumentException("nao e um APK: ${file.name}")
        }
        if (!file.canRead()) {
            throw SecurityException(
                "sem permissao de leitura em ${file.absolutePath}: " +
                    "o Android nao deixa o app ler /sdcard direto. " +
                    "Copie o APK para a pasta do projeto ou para files/ do app."
            )
        }
        return try {
            ZipFile(file)
        } catch (e: java.util.zip.ZipException) {
            throw IllegalArgumentException("arquivo nao e um APK/ZIP valido: ${file.name}")
        } catch (e: java.io.IOException) {
            throw IllegalStateException(
                "nao foi possivel abrir ${file.name}: ${e.message ?: e.javaClass.simpleName}"
            )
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

    /** O bloco de assinatura v2/v3 fica antes do diretorio central. */
    private fun hasSigBlock(file: File): Boolean {
        val length = file.length()
        val window = minOf(length, 1L shl 20).toInt()
        if (window < SIG_BLOCK.size) return false
        val buffer = ByteArray(window)
        java.io.RandomAccessFile(file, "r").use { raf ->
            raf.seek(length - window)
            raf.readFully(buffer)
        }
        for (i in 0..window - SIG_BLOCK.size) {
            var same = true
            for (j in SIG_BLOCK.indices) {
                if (buffer[i + j] != SIG_BLOCK[j]) {
                    same = false
                    break
                }
            }
            if (same) return true
        }
        return false
    }

    fun info(path: String): JSONObject {
        val file = resolve(path)
        val result = JSONObject().put("path", file.absolutePath)
        open(path).use { zip ->
            val names = mutableListOf<String>()
            var compressed = 0L
            var uncompressed = 0L
            val dex = JSONArray()
            val signatureV1 = mutableListOf<String>()
            var manifest = false
            val entries = zip.entries()
            while (entries.hasMoreElements()) {
                val entry = entries.nextElement()
                names.add(entry.name)
                compressed += entry.compressedSize.coerceAtLeast(0)
                uncompressed += entry.size.coerceAtLeast(0)
                if (!entry.isDirectory) {
                    val name = entry.name
                    val lower = name.lowercase()
                    if (lower == "androidmanifest.xml") manifest = true
                    if (lower.startsWith("classes") && lower.endsWith(".dex")) {
                        dex.put(JSONObject().put("name", name).put("bytes", entry.size))
                    }
                    if (lower.startsWith("meta-inf/") &&
                        (lower.endsWith(".rsa") || lower.endsWith(".dsa") ||
                            lower.endsWith(".ec") || lower.endsWith(".sf"))
                    ) {
                        signatureV1.add(name)
                    }
                }
            }
            val split = names.any { it.lowercase().endsWith(".apk") }
            result
                .put("size_bytes", file.length())
                .put("sha256", sha256(file))
                .put("entries", names.size)
                .put("compressed_bytes", compressed)
                .put("uncompressed_bytes", uncompressed)
                .put("has_manifest", manifest)
                .put("dex_count", dex.length())
                .put("dex_files", dex)
                .put("signature_v1", JSONArray(signatureV1.sorted()))
                .put("signature_v2", hasSigBlock(file))
                .put("signed", signatureV1.isNotEmpty() || hasSigBlock(file))
                .put("is_split", split)
                .put("sample_entries", JSONArray(names.sorted().take(25)))
                .put("package", JSONObject.NULL)
                .put("version_code", JSONObject.NULL)
                .put("version_name", JSONObject.NULL)
                .put("min_sdk", JSONObject.NULL)
                .put("target_sdk", JSONObject.NULL)
                .put("badging_note", "package/versao exigem aapt2, que nao existe no app")
        }
        return result
    }

    fun search(
        path: String,
        pattern: String,
        maxResults: Int = MAX_SEARCH_RESULTS,
        caseSensitive: Boolean = true,
        maxEntryBytes: Long = DEFAULT_ENTRY_BYTES
    ): JSONObject {
        if (pattern.isBlank()) throw IllegalArgumentException("pattern vazio")
        val limit = maxResults.coerceIn(1, MAX_SEARCH_RESULTS)
        val perEntry = maxEntryBytes.coerceIn(1_000L, MAX_ENTRY_BYTES)
        val needleBytes = pattern.toByteArray(Charsets.UTF_8)
        val needleLower = pattern.lowercase()
        val matches = JSONArray()
        var scannedBytes = 0L
        var scannedEntries = 0
        var truncated = false

        open(path).use { zip ->
            val entries = zip.entries()
            while (entries.hasMoreElements()) {
                if (matches.length() >= limit || scannedBytes >= MAX_TOTAL_SEARCH_BYTES) {
                    truncated = true
                    break
                }
                val entry = entries.nextElement()
                if (entry.isDirectory || !looksTextual(entry.name)) continue
                if (entry.size <= 0 || entry.size > perEntry) continue
                val bytes = zip.getInputStream(entry).use { it.readBytes() }
                scannedBytes += bytes.size
                scannedEntries++
                val text = String(bytes, Charsets.ISO_8859_1)
                val haystack = if (caseSensitive) text else text.lowercase()
                val needle = if (caseSensitive) pattern else needleLower
                var from = 0
                while (matches.length() < limit) {
                    val at = haystack.indexOf(needle, from)
                    if (at < 0) break
                    val start = (at - 40).coerceAtLeast(0)
                    val end = (at + needle.length + (SNIPPET - 40)).coerceAtMost(text.length)
                    val snippet = text.substring(start, end)
                        .replace(Regex("[\\u0000-\\u001f]"), " ")
                        .trim()
                    matches.put(
                        JSONObject()
                            .put("entry", entry.name)
                            .put("offset", at)
                            .put("snippet", snippet)
                    )
                    from = at + needle.length
                }
            }
            if (matches.length() >= limit && entries.hasMoreElements()) truncated = true
        }

        // needleBytes serve para deixar claro que a busca e em UTF-8 cru.
        return JSONObject()
            .put("path", resolve(path).absolutePath)
            .put("pattern", pattern)
            .put("pattern_bytes", needleBytes.size)
            .put("matches", matches)
            .put("matches_count", matches.length())
            .put("scanned_entries", scannedEntries)
            .put("scanned_bytes", scannedBytes)
            .put("truncated", truncated)
    }
}
