package ravi.maueve.mauxsi

import java.io.InputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Locale

data class GgufInfo(
    val name: String,
    val architecture: String,
    val quant: String,
    val contextLength: Long?,
    val parameterCount: Long?,
    val tensorCount: Long,
    val version: Int,
    val fileSize: Long,
    val metadataCount: Long,
    val truncated: Boolean
)

class GgufException(message: String) : Exception(message)

/**
 * Leitor de cabecalho GGUF v2/v3, so o necessario para o diagnostico.
 * Le apenas metadados e pula arrays (tokenizer); nunca carrega o modelo
 * inteiro na memoria.
 */
object GgufReader {

    private val MAGIC = byteArrayOf('G'.code.toByte(), 'G'.code.toByte(), 'U'.code.toByte(), 'F'.code.toByte())
    private const val MAX_METADATA = 8L * 1024L * 1024L
    private const val MAX_STRING = 1_000_000L
    private const val MAX_KV = 1_000_000L
    private const val MAX_ARRAY = 100_000_000L

    private val QUANTS: Map<Int, String> = mapOf(
        0 to "F32", 1 to "F16", 2 to "Q4_0", 3 to "Q4_1",
        6 to "Q5_0", 7 to "Q5_1", 8 to "Q8_0", 9 to "Q8_1",
        10 to "Q2_K", 11 to "Q3_K_S", 12 to "Q3_K_M", 13 to "Q3_K_L",
        14 to "Q4_K_S", 15 to "Q4_K_M", 16 to "Q5_K_S", 17 to "Q5_K_M",
        18 to "Q6_K", 19 to "IQ2_XXS", 20 to "IQ2_XS", 21 to "IQ3_XXS",
        22 to "IQ1_S", 23 to "IQ4_NL", 24 to "IQ3_S", 25 to "IQ2_S",
        26 to "IQ4_XS", 27 to "IQ1_M", 28 to "BF16",
        29 to "Q4_0_4_4", 30 to "Q4_0_4_8", 31 to "Q4_0_8_8",
        32 to "TQ1_0", 33 to "TQ2_0", 34 to "IQ4_NL_4_4",
        35 to "IQ4_NL_4_8", 36 to "IQ4_NL_8_8"
    )

    private val QUANT_RE = Regex(
        "(IQ\\d+_[A-Z]+(?:_[A-Z0-9]+)?|Q\\d+_K_[SML]|Q\\d+_K|Q\\d+_\\d+_\\d+" +
            "|Q\\d+_\\d|Q\\d+|BF16|F16|F32)",
        RegexOption.IGNORE_CASE
    )

    fun quantName(fileType: Int?): String {
        if (fileType == null) return "desconhecida"
        return QUANTS[fileType] ?: "desconhecida"
    }

    fun inferQuant(vararg names: String?): String {
        for (name in names) {
            if (name.isNullOrEmpty()) continue
            val base = name.substringAfterLast('/').substringAfterLast('\\')
            val found = QUANT_RE.find(base)
            if (found != null) return found.groupValues[1].uppercase(Locale.ROOT)
        }
        return "?"
    }

    fun read(input: InputStream, fileName: String?, fileSize: Long): GgufInfo {
        val reader = LeReader(input, MAX_METADATA)
        val magic = reader.readBytes(4)
        if (!magic.contentEquals(MAGIC)) {
            throw GgufException("nao e um arquivo GGUF (magic invalido)")
        }
        val version = reader.u32().toInt()
        if (version != 2 && version != 3) {
            throw GgufException("versao GGUF nao suportada: " + version)
        }
        val tensorCount = reader.u64()
        val kvCount = reader.u64()
        if (kvCount < 0L || kvCount > MAX_KV) {
            throw GgufException("metadados GGUF suspeitos")
        }

        val metadata = HashMap<String, Any?>()
        var truncated = false
        var index = 0L
        while (index < kvCount) {
            val key = reader.string()
            val type = reader.u32().toInt()
            if (key.startsWith("tokenizer.")) {
                truncated = true
                break
            }
            metadata[key] = readValue(reader, type)
            index++
        }

        val arch = (metadata["general.architecture"] as? String) ?: "?"
        val name = (metadata["general.name"] as? String)?.takeIf { it.isNotBlank() }
            ?: (metadata["general.basename"] as? String)?.takeIf { it.isNotBlank() }
            ?: fileName
            ?: "?"

        val fileType = asLong(metadata["general.file_type"])?.toInt()
        var quant = quantName(fileType)
        if (quant == "desconhecida") quant = inferQuant(fileName, name)

        var context: Long? = null
        val contextKeys = arrayOf(
            arch + ".context_length",
            "llama.context_length",
            "general.context_length",
            arch + ".n_ctx_train"
        )
        for (key in contextKeys) {
            val value = asLong(metadata[key])
            if (value != null && value > 0L) {
                context = value
                break
            }
        }

        var parameters: Long? = asLong(metadata["general.parameter_count"])
        if (parameters == null) parameters = asLong(metadata[arch + ".parameter_count"])

        return GgufInfo(
            name = name,
            architecture = arch,
            quant = quant,
            contextLength = context,
            parameterCount = parameters,
            tensorCount = tensorCount,
            version = version,
            fileSize = fileSize,
            metadataCount = kvCount,
            truncated = truncated
        )
    }

    private fun asLong(value: Any?): Long? = when (value) {
        is Long -> value
        is Int -> value.toLong()
        is Short -> value.toLong()
        is Byte -> value.toLong()
        else -> null
    }

    private fun scalarSize(type: Int): Int = when (type) {
        0, 1, 7 -> 1
        2, 3 -> 2
        4, 5, 6 -> 4
        10, 11, 12 -> 8
        else -> -1
    }

    private fun readValue(reader: LeReader, type: Int): Any? = when (type) {
        8 -> reader.string()
        9 -> {
            skipValue(reader, 9)
            null
        }
        0 -> (reader.readBytes(1)[0].toInt() and 0xFF).toLong()
        1 -> reader.readBytes(1)[0].toLong()
        2 -> (ByteBuffer.wrap(reader.readBytes(2)).order(ByteOrder.LITTLE_ENDIAN).short.toInt() and 0xFFFF).toLong()
        3 -> ByteBuffer.wrap(reader.readBytes(2)).order(ByteOrder.LITTLE_ENDIAN).short.toLong()
        4 -> reader.u32()
        5 -> ByteBuffer.wrap(reader.readBytes(4)).order(ByteOrder.LITTLE_ENDIAN).int.toLong()
        6 -> ByteBuffer.wrap(reader.readBytes(4)).order(ByteOrder.LITTLE_ENDIAN).float
        7 -> reader.readBytes(1)[0].toInt() != 0
        10 -> reader.u64()
        11 -> ByteBuffer.wrap(reader.readBytes(8)).order(ByteOrder.LITTLE_ENDIAN).long
        12 -> ByteBuffer.wrap(reader.readBytes(8)).order(ByteOrder.LITTLE_ENDIAN).double
        else -> throw GgufException("tipo GGUF desconhecido: " + type)
    }

    private fun skipValue(reader: LeReader, type: Int) {
        when (type) {
            8 -> reader.skip(reader.u64())
            9 -> {
                val itemType = reader.u32().toInt()
                val count = reader.u64()
                if (count < 0L || count > MAX_ARRAY) {
                    throw GgufException("array GGUF grande demais")
                }
                var i = 0L
                while (i < count) {
                    skipValue(reader, itemType)
                    i++
                }
            }
            else -> {
                val size = scalarSize(type)
                if (size < 0) throw GgufException("tipo GGUF desconhecido: " + type)
                reader.skip(size.toLong())
            }
        }
    }

    private class LeReader(private val input: InputStream, private val limit: Long) {
        var pos: Long = 0L
            private set

        fun readBytes(size: Int): ByteArray {
            if (size < 0) throw GgufException("tamanho invalido")
            if (pos + size > limit) throw GgufException("metadados GGUF grandes demais")
            val data = ByteArray(size)
            var read = 0
            while (read < size) {
                val count = input.read(data, read, size - read)
                if (count < 0) throw GgufException("arquivo GGUF truncado")
                read += count
            }
            pos += size
            return data
        }

        fun u32(): Long =
            ByteBuffer.wrap(readBytes(4)).order(ByteOrder.LITTLE_ENDIAN).int.toLong() and 0xFFFFFFFFL

        fun u64(): Long =
            ByteBuffer.wrap(readBytes(8)).order(ByteOrder.LITTLE_ENDIAN).long

        fun string(max: Long = MAX_STRING): String {
            val length = u64()
            if (length < 0L || length > max) throw GgufException("string GGUF invalida")
            return String(readBytes(length.toInt()), Charsets.UTF_8)
        }

        fun skip(size: Long) {
            if (size < 0L) throw GgufException("tamanho invalido")
            if (pos + size > limit) throw GgufException("metadados GGUF grandes demais")
            var remaining = size
            val buffer = ByteArray(8192)
            while (remaining > 0L) {
                val take = Math.min(remaining, buffer.size.toLong()).toInt()
                val count = input.read(buffer, 0, take)
                if (count < 0) throw GgufException("arquivo GGUF truncado")
                remaining -= count
                pos += count
            }
        }
    }
}
