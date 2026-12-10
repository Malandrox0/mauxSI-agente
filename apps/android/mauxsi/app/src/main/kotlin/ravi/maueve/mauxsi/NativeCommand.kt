package ravi.maueve.mauxsi

import org.json.JSONObject
import java.io.File

/**
 * `run_command` nativo do app (nucleo nativo, v1.11).
 *
 * Porte de `runtimes/android/command_tool.py` (C2.2) para Kotlin puro.
 * O shell agora e o do PROPRIO app (`/system/bin/sh` via ProcessBuilder),
 * nao o do Termux: nenhum outro app precisa estar instalado ou aberto.
 *
 * Mesmas regras do Python: timeout (padrao 30 s, maximo 300 s), limite de
 * saida (padrao 64 KB), diretorio de trabalho restrito a [allowedRoots]
 * (pastas do app + pasta do projeto + armazenamento compartilhado, quando
 * o app tem acesso), ambiente saneado (sem TOKEN/KEY/SECRET herdado) e
 * risco EXECUTE — o Policy Engine pede aprovacao no nivel Assistido.
 *
 * Isto NAO e um sandbox: o shell tem os poderes do usuario do app.
 * Por isso o risco continua EXECUTE e a aprovacao continua obrigatoria.
 */
object NativeCommand {

    const val DEFAULT_TIMEOUT = 30
    const val MAX_TIMEOUT = 300
    const val DEFAULT_MAX_OUTPUT = 64_000
    const val MAX_OUTPUT = 10_000_000
    const val MAX_COMMAND_CHARS = 10_000

    private val ALLOWED_ENV = setOf(
        "PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "LC_CTYPE", "TERM",
        "TMP", "TEMP", "ANDROID_ROOT", "ANDROID_DATA"
    )

    fun runCommand(
        command: String,
        cwd: String? = null,
        timeout: Int? = null,
        maxOutputBytes: Int? = null,
        allowedRoots: List<String>
    ): JSONObject {
        if (command.isBlank()) throw IllegalArgumentException("command precisa ser texto nao vazio")
        if (command.length > MAX_COMMAND_CHARS) throw IllegalArgumentException("command longo demais (limite $MAX_COMMAND_CHARS caracteres)")
        val seconds = (timeout ?: DEFAULT_TIMEOUT).coerceIn(1, MAX_TIMEOUT)
        val limit = (maxOutputBytes ?: DEFAULT_MAX_OUTPUT).coerceIn(1, MAX_OUTPUT)

        val workdir = resolveCwd(cwd, allowedRoots)
        val shell = File("/system/bin/sh").takeIf { it.exists() }?.absolutePath ?: "sh"
        val process = ProcessBuilder(shell, "-c", command)
            .directory(workdir)
            .redirectErrorStream(false)
            .apply {
                environment().clear()
                System.getenv().forEach { (key, value) ->
                    if (key.uppercase() in ALLOWED_ENV) environment()[key] = value
                }
                environment()["HOME"] = workdir.absolutePath
            }
            .start()

        val started = System.currentTimeMillis()
        val out = StringBuilder()
        val err = StringBuilder()
        val outThread = Thread {
            process.inputStream.bufferedReader(Charsets.UTF_8).use { reader ->
                val buffer = CharArray(4096)
                var read: Int
                while (reader.read(buffer).also { read = it } != -1) {
                    synchronized(out) {
                        if (out.length < limit) out.append(buffer, 0, read.coerceAtMost(limit - out.length))
                    }
                }
            }
        }
        val errThread = Thread {
            process.errorStream.bufferedReader(Charsets.UTF_8).use { reader ->
                val buffer = CharArray(4096)
                var read: Int
                while (reader.read(buffer).also { read = it } != -1) {
                    synchronized(err) {
                        if (err.length < limit) err.append(buffer, 0, read.coerceAtMost(limit - err.length))
                    }
                }
            }
        }
        outThread.isDaemon = true
        errThread.isDaemon = true
        outThread.start()
        errThread.start()

        val finished = process.waitFor(seconds.toLong(), java.util.concurrent.TimeUnit.SECONDS)
        if (!finished) {
            process.destroyForcibly()
            outThread.join(1000)
            errThread.join(1000)
            throw IllegalStateException("comando excedeu $seconds s e foi interrompido")
        }
        outThread.join(2000)
        errThread.join(2000)

        return JSONObject()
            .put("command", command)
            .put("cwd", workdir.absolutePath)
            .put("exit_code", process.exitValue())
            .put("stdout", out.toString())
            .put("stderr", err.toString())
            .put("truncated", out.length + err.length >= limit)
            .put("duration_ms", System.currentTimeMillis() - started)
    }

    private fun resolveCwd(cwd: String?, allowedRoots: List<String>): File {
        val target = File(cwd?.trim()?.ifEmpty { null } ?: allowedRoots.firstOrNull() ?: "/")
        if (NativePolicy.isProtected(target.absolutePath)) {
            throw SecurityException("diretorio de trabalho protegido: $cwd")
        }
        if (!target.isDirectory) throw IllegalStateException("diretorio de trabalho nao existe: $cwd")
        val normalized = NativePolicy.norm(target.absolutePath)
        val inside = allowedRoots.any { root ->
            val r = NativePolicy.norm(root).trimEnd('/')
            normalized == r || normalized.startsWith(r + "/")
        }
        if (!inside) throw SecurityException("diretorio de trabalho fora das pastas permitidas: $cwd")
        return target
    }
}
