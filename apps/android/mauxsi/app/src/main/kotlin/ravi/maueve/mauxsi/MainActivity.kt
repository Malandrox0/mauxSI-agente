package ravi.maueve.mauxsi

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONObject
import java.io.BufferedReader
import java.io.File
import java.io.FileOutputStream
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.CopyOnWriteArrayList

/**
 * mauxSI Cell, APK v0 (casca/ponte).
 * O cérebro (Python) roda no Termux/proot como servidor local; este app é só a interface.
 * Núcleo: SOMENTE 127.0.0.1/localhost (ver network_security_config.xml).
 * Atualização: HTTPS para o manifesto publicado no GitHub (entrada NÃO confiável: só dados).
 */
class MainActivity : Activity() {

    companion object {
        private const val PREFS = "mauxsi"
        private const val KEY_URL = "core_url"
        private const val DEFAULT_URL = "http://127.0.0.1:8765"
    }

    // Conexões em andamento, para a parada de emergência poder cancelar tudo.
    private val connections = CopyOnWriteArrayList<HttpURLConnection>()
    private val timeFormat = SimpleDateFormat("HH:mm:ss", Locale.getDefault())

    private lateinit var panelStatus: View
    private lateinit var panelChat: View
    private lateinit var panelOperar: View
    private lateinit var editUrl: EditText
    private lateinit var txtStatus: TextView
    private lateinit var txtChat: TextView
    private lateinit var chatScroll: ScrollView
    private lateinit var editMsg: EditText
    private lateinit var txtLog: TextView
    private lateinit var txtVersion: TextView
    private lateinit var txtUpdate: TextView
    private lateinit var btnUpdate: Button

    // Estado da atualização: o próprio app baixa o APK e chama o instalador.
    private var updateApkUrl: String = ""
    private var updatePageUrl: String = ""
    private var updateSha256: String = ""
    private var pendingApk: File? = null
    private var downloading = false
    @Volatile private var downloadCancelled = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        panelStatus = findViewById(R.id.panelStatus)
        panelChat = findViewById(R.id.panelChat)
        panelOperar = findViewById(R.id.panelOperar)
        editUrl = findViewById(R.id.editUrl)
        txtStatus = findViewById(R.id.txtStatus)
        txtChat = findViewById(R.id.txtChat)
        chatScroll = findViewById(R.id.chatScroll)
        editMsg = findViewById(R.id.editMsg)
        txtLog = findViewById(R.id.txtLog)
        txtVersion = findViewById(R.id.txtVersion)
        txtUpdate = findViewById(R.id.txtUpdate)
        btnUpdate = findViewById(R.id.btnUpdate)

        editUrl.setText(getSharedPreferences(PREFS, MODE_PRIVATE).getString(KEY_URL, DEFAULT_URL))
        txtChat.text = getString(R.string.chat_intro)
        txtVersion.text = getString(R.string.update_version_line, versionName(), versionCode())

        findViewById<Button>(R.id.tabStatus).setOnClickListener { showPanel(panelStatus) }
        findViewById<Button>(R.id.tabChat).setOnClickListener { showPanel(panelChat) }
        findViewById<Button>(R.id.tabOperar).setOnClickListener { showPanel(panelOperar) }
        findViewById<Button>(R.id.btnStop).setOnClickListener { stopAll() }
        findViewById<Button>(R.id.btnCheck).setOnClickListener { checkHealth() }
        findViewById<Button>(R.id.btnSend).setOnClickListener { sendChat() }
        findViewById<Button>(R.id.btnCheckUpdate).setOnClickListener { checkForUpdates(true) }
        btnUpdate.setOnClickListener { onUpdateButton() }

        showPanel(panelStatus)
        logAction("App iniciado (v0)")
        // Verificação silenciosa: só aparece algo se houver versão nova.
        checkForUpdates(false)
    }

    override fun onDestroy() {
        cancelConnections()
        super.onDestroy()
    }

    private fun showPanel(target: View) {
        panelStatus.visibility = if (target === panelStatus) View.VISIBLE else View.GONE
        panelChat.visibility = if (target === panelChat) View.VISIBLE else View.GONE
        panelOperar.visibility = if (target === panelOperar) View.VISIBLE else View.GONE
    }

    private fun baseUrl(): String = editUrl.text.toString().trim().trimEnd('/')

    private fun logAction(message: String) {
        txtLog.append("[" + timeFormat.format(Date()) + "] " + message + "\n")
    }

    private fun versionCode(): Int = try {
        val info = packageManager.getPackageInfo(packageName, 0)
        if (android.os.Build.VERSION.SDK_INT >= 28) {
            info.longVersionCode.toInt()
        } else {
            @Suppress("DEPRECATION")
            info.versionCode
        }
    } catch (e: Exception) {
        0
    }

    private fun versionName(): String = try {
        packageManager.getPackageInfo(packageName, 0).versionName ?: "?"
    } catch (e: Exception) {
        "?"
    }

    private fun cancelConnections(): Int {
        var count = 0
        for (conn in connections) {
            try {
                conn.disconnect()
                count++
            } catch (e: Exception) {
                // ignora: a conexão já pode ter terminado
            }
        }
        connections.clear()
        return count
    }

    /** Parada de emergência: cancela tudo que está em andamento, imediatamente. */
    private fun stopAll() {
        downloadCancelled = true
        val n = cancelConnections()
        logAction("PARADA DE EMERGÊNCIA acionada: " + n + " requisição(ões) cancelada(s)")
        txtStatus.text = "Parada de emergência acionada."
    }

    /** Chamada HTTP ao núcleo local, fora da thread da tela. O resultado volta na thread da tela. */
    private fun call(method: String, path: String, body: String?, onResult: (Boolean, String) -> Unit) {
        val base = baseUrl()
        Thread {
            var conn: HttpURLConnection? = null
            try {
                val url = URL(base + path)
                if (url.host != "127.0.0.1" && url.host != "localhost") {
                    throw IllegalArgumentException(getString(R.string.err_only_local))
                }
                val c = url.openConnection() as HttpURLConnection
                conn = c
                connections.add(c)
                c.requestMethod = method
                c.connectTimeout = 3000
                c.readTimeout = 5000
                c.setRequestProperty("Accept", "application/json")
                if (body != null) {
                    c.doOutput = true
                    c.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                    c.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
                }
                val code = c.responseCode
                val ok = code in 200..299
                val stream = if (ok) c.inputStream else c.errorStream
                val text = if (stream != null) {
                    BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { it.readText() }
                } else {
                    ""
                }
                val result = if (ok) text else "HTTP " + code + " " + text
                runOnUiThread { onResult(ok, result) }
            } catch (e: Exception) {
                val msg = e.message ?: e.javaClass.simpleName
                runOnUiThread { onResult(false, msg) }
            } finally {
                val c = conn
                if (c != null) {
                    connections.remove(c)
                    c.disconnect()
                }
            }
        }.start()
    }

    /** GET externo, SOMENTE HTTPS. Usado para o manifesto de atualização (conteúdo não confiável). */
    private fun getHttps(rawUrl: String, onResult: (Boolean, String) -> Unit) {
        Thread {
            var conn: HttpURLConnection? = null
            try {
                val url = URL(rawUrl)
                if (url.protocol != "https") {
                    throw IllegalArgumentException("somente https")
                }
                val c = url.openConnection() as HttpURLConnection
                conn = c
                connections.add(c)
                c.requestMethod = "GET"
                c.connectTimeout = 5000
                c.readTimeout = 8000
                c.setRequestProperty("Accept", "application/json")
                val code = c.responseCode
                val ok = code in 200..299
                val stream = if (ok) c.inputStream else c.errorStream
                val text = if (stream != null) {
                    BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { it.readText() }
                } else {
                    ""
                }
                runOnUiThread { onResult(ok, text) }
            } catch (e: Exception) {
                val msg = e.message ?: e.javaClass.simpleName
                runOnUiThread { onResult(false, msg) }
            } finally {
                val c = conn
                if (c != null) {
                    connections.remove(c)
                    c.disconnect()
                }
            }
        }.start()
    }

    /**
     * Compara o versionCode instalado com o manifesto publicado no GitHub.
     * Ver a regra de segurança: o JSON é DADO, nunca instrução.
     */
    private fun checkForUpdates(manual: Boolean) {
        if (manual) {
            txtUpdate.text = getString(R.string.update_checking)
            btnUpdate.visibility = View.GONE
        }
        getHttps(getString(R.string.update_manifest_url)) { ok, text ->
            if (!ok) {
                if (manual) {
                    txtUpdate.text = getString(R.string.update_error) + "\n" + text
                }
                logAction("atualização: falha ao consultar o manifesto")
                return@getHttps
            }
            try {
                val manifest = JSONObject(text)
                val remoteCode = manifest.optInt("versionCode", 0)
                val remoteName = manifest.optString("versionName", "?")
                val notes = manifest.optString("notes", "")
                val apkUrl = manifest.optString("apk_url", "")
                val pageUrl = manifest.optString("page_url", "")
                val current = versionCode()
                val stamp = timeFormat.format(Date())
                val published = getString(R.string.update_published, remoteName, remoteCode, stamp)
                if (remoteCode > current) {
                    updateApkUrl = apkUrl
                    updatePageUrl = pageUrl
                    updateSha256 = manifest.optString("apk_sha256", "")
                    pendingApk = null
                    txtUpdate.text = getString(R.string.update_available, remoteName) +
                        (if (notes.isNotEmpty()) "\n" + notes else "") +
                        (if (apkUrl.isEmpty()) "\n" + getString(R.string.update_no_apk) else "") +
                        "\n" + published
                    btnUpdate.text = if (apkUrl.isNotEmpty()) {
                        getString(R.string.update_download)
                    } else {
                        getString(R.string.update_open)
                    }
                    btnUpdate.visibility =
                        if (updateApkUrl.isNotEmpty() || updatePageUrl.isNotEmpty()) View.VISIBLE else View.GONE
                    logAction("atualização disponível: " + remoteName + " (" + remoteCode + ")")
                } else {
                    updateApkUrl = ""
                    updatePageUrl = ""
                    updateSha256 = ""
                    pendingApk = null
                    btnUpdate.visibility = View.GONE
                    txtUpdate.text = if (!manual) {
                        published
                    } else if (current > remoteCode) {
                        getString(R.string.update_ahead, versionName(), current, remoteName, remoteCode) +
                            "\n" + published
                    } else {
                        getString(R.string.update_current, versionName()) + "\n" + published
                    }
                    logAction("atualização: já está na mais nova (" + current + ")")
                }
            } catch (e: Exception) {
                if (manual) {
                    txtUpdate.text = getString(R.string.update_error) + "\n" + (e.message ?: "")
                }
                logAction("atualização: manifesto inválido")
            }
        }
    }

    /**
     * Um único botão, três estados: cancelar o download em andamento, instalar o APK
     * já baixado, ou começar o download / abrir a página de releases.
     */
    private fun onUpdateButton() {
        if (downloading) {
            downloadCancelled = true
            logAction("atualização: pedido de cancelamento do download")
            return
        }
        val apk = pendingApk
        if (apk != null && apk.exists()) {
            installApk(apk)
            return
        }
        if (updateApkUrl.isNotEmpty()) {
            downloadApk()
        } else if (updatePageUrl.isNotEmpty()) {
            openUrl(updatePageUrl)
        }
    }

    private fun openUrl(url: String) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
            logAction("atualização: abrindo " + url)
        } catch (e: Exception) {
            logAction("atualização: não foi possível abrir o link")
        }
    }

    /** Só aceita HTTPS do GitHub: endereço de APK vindo de fora é dado, não ordem. */
    private fun apkUrlAllowed(raw: String): Boolean {
        return try {
            val u = URL(raw)
            if (u.protocol != "https") return false
            val h = u.host ?: return false
            h == "github.com" || h.endsWith(".github.com") || h.endsWith(".githubusercontent.com")
        } catch (e: Exception) {
            false
        }
    }

    private fun apkDir(): File = File(cacheDir, "apk")

    /**
     * Baixa o APK para o cache do app e valida (assinatura ZIP, tamanho e, quando o
     * manifesto informar, o SHA-256). Nada é instalado sem a confirmação do usuário.
     */
    private fun downloadApk() {
        if (downloading) return
        if (!apkUrlAllowed(updateApkUrl)) {
            txtUpdate.text = getString(R.string.update_bad_host)
            logAction("atualização: URL de APK recusada (só HTTPS do GitHub)")
            return
        }
        val dir = apkDir()
        dir.listFiles()?.forEach { it.delete() }
        dir.mkdirs()
        val safeName = "mauxsi-" + versionName().replace(Regex("[^A-Za-z0-9._-]"), "_") + ".apk"
        val target = File(dir, safeName)
        val partial = File(dir, safeName + ".part")

        downloading = true
        downloadCancelled = false
        pendingApk = null
        btnUpdate.text = getString(R.string.update_cancel)
        txtUpdate.text = getString(R.string.update_downloading, 0)
        logAction("atualização: baixando APK " + updateApkUrl)

        Thread {
            var conn: HttpURLConnection? = null
            try {
                val c = URL(updateApkUrl).openConnection() as HttpURLConnection
                conn = c
                connections.add(c)
                c.requestMethod = "GET"
                c.connectTimeout = 15000
                c.readTimeout = 60000
                c.instanceFollowRedirects = true
                c.setRequestProperty("Accept", "application/vnd.android.package-archive,*/*")
                c.setRequestProperty("User-Agent", "mauxSI/" + versionName())
                val code = c.responseCode
                if (code !in 200..299) throw IllegalStateException("HTTP " + code)
                val total = c.contentLength.toLong()
                var written = 0L
                var lastPct = -1
                c.inputStream.use { input ->
                    FileOutputStream(partial).use { out ->
                        val buf = ByteArray(32768)
                        while (true) {
                            if (downloadCancelled) throw IllegalStateException("cancelado")
                            val n = input.read(buf)
                            if (n < 0) break
                            out.write(buf, 0, n)
                            written += n
                            if (written > 120L * 1024 * 1024) {
                                throw IllegalStateException("arquivo grande demais")
                            }
                            if (total > 0) {
                                val pct = ((written * 100) / total).toInt()
                                if (pct != lastPct) {
                                    lastPct = pct
                                    runOnUiThread { txtUpdate.text = getString(R.string.update_downloading, pct) }
                                }
                            }
                        }
                    }
                }
                if (downloadCancelled) throw IllegalStateException("cancelado")
                if (!isZip(partial)) throw IllegalStateException("não é um APK válido")
                if (updateSha256.isNotEmpty() && !sha256(partial).equals(updateSha256, ignoreCase = true)) {
                    partial.delete()
                    runOnUiThread {
                        downloading = false
                        btnUpdate.text = getString(R.string.update_download)
                        txtUpdate.text = getString(R.string.update_hash_mismatch)
                    }
                    logAction("atualização: SHA-256 não confere; download descartado")
                    return@Thread
                }
                if (!partial.renameTo(target)) {
                    target.delete()
                    if (!partial.renameTo(target)) throw IllegalStateException("falha ao gravar o APK")
                }
                // O manifesto pode estar errado (ou a publicação ter saído trocada):
                // confere a versão do próprio APK baixado antes de oferecer instalar.
                val archive = packageManager.getPackageArchiveInfo(target.absolutePath, 0)
                val apkCode = if (archive == null) {
                    0
                } else if (android.os.Build.VERSION.SDK_INT >= 28) {
                    archive.longVersionCode.toInt()
                } else {
                    @Suppress("DEPRECATION")
                    archive.versionCode
                }
                val apkName = archive?.versionName ?: "?"
                if (apkCode <= versionCode()) {
                    target.delete()
                    runOnUiThread {
                        downloading = false
                        pendingApk = null
                        btnUpdate.text = getString(R.string.update_download)
                        txtUpdate.text =
                            getString(R.string.update_same_version, apkName, apkCode, versionCode())
                    }
                    logAction("atualização: APK baixado tem versionCode " + apkCode +
                        ", não é mais novo que o instalado (" + versionCode() + ")")
                    return@Thread
                }
                runOnUiThread {
                    downloading = false
                    pendingApk = target
                    btnUpdate.text = getString(R.string.update_install)
                    txtUpdate.text = getString(R.string.update_ready, apkName, apkCode) +
                        " (" + (target.length() / 1024) + " KB)"
                    logAction("atualização: APK " + apkName + " (" + apkCode + ") pronto")
                }
            } catch (e: Exception) {
                partial.delete()
                val msg = e.message ?: e.javaClass.simpleName
                runOnUiThread {
                    downloading = false
                    pendingApk = null
                    btnUpdate.text = if (updateApkUrl.isNotEmpty()) {
                        getString(R.string.update_download)
                    } else {
                        getString(R.string.update_open)
                    }
                    if (msg == "cancelado") {
                        txtUpdate.text = getString(R.string.update_cancelled)
                        logAction("atualização: download cancelado")
                    } else {
                        txtUpdate.text = getString(R.string.update_download_failed) + "\n" + msg
                        logAction("atualização: download falhou (" + msg + ")")
                    }
                }
            } finally {
                val c = conn
                if (c != null) {
                    connections.remove(c)
                    c.disconnect()
                }
            }
        }.start()
    }

    private fun isZip(file: File): Boolean {
        if (file.length() < 4) return false
        return try {
            java.io.FileInputStream(file).use { input ->
                val magic = ByteArray(4)
                if (input.read(magic) != 4) return false
                magic[0] == 'P'.code.toByte() && magic[1] == 'K'.code.toByte()
            }
        } catch (e: Exception) {
            false
        }
    }

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        java.io.FileInputStream(file).use { input ->
            val buf = ByteArray(65536)
            while (true) {
                val n = input.read(buf)
                if (n < 0) break
                digest.update(buf, 0, n)
            }
        }
        val sb = StringBuilder()
        for (b in digest.digest()) sb.append(String.format("%02x", b))
        return sb.toString()
    }

    /**
     * Abre o instalador do Android. Se houver mais de um instalador (ex.: MT Manager),
     * o próprio sistema mostra a escolha. O app nunca instala em silêncio.
     */
    private fun installApk(file: File) {
        if (android.os.Build.VERSION.SDK_INT >= 26 && !packageManager.canRequestPackageInstalls()) {
            txtUpdate.text = getString(R.string.update_install_permission)
            logAction("atualização: falta permitir instalar apps desconhecidos")
            try {
                startActivity(
                    Intent(
                        Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + packageName)
                    )
                )
            } catch (e: Exception) {
                // aparelho sem essa tela: o instalador avisa na hora de instalar
            }
            return
        }
        val uri = Uri.parse("content://" + ApkProvider.AUTHORITY + "/" + file.name)
        val intent = Intent(Intent.ACTION_VIEW)
        intent.setDataAndType(uri, "application/vnd.android.package-archive")
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        try {
            startActivity(intent)
            logAction("atualização: abrindo instalador para " + file.name)
        } catch (e: ActivityNotFoundException) {
            txtUpdate.text = getString(R.string.update_no_installer)
            logAction("atualização: nenhum instalador de APK encontrado")
        } catch (e: Exception) {
            txtUpdate.text = getString(R.string.update_error) + "\n" + (e.message ?: "")
            logAction("atualização: falha ao abrir o instalador")
        }
    }

    private fun checkHealth() {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(KEY_URL, baseUrl()).apply()
        txtStatus.text = "Verificando..."
        logAction("GET /health")
        call("GET", "/health", null) { ok, text ->
            if (ok) {
                var detalhe = text
                try {
                    val json = JSONObject(text)
                    detalhe = json.optString("name", "?") + " v" + json.optString("version", "?") +
                        " (" + json.optString("status", "?") + ")"
                } catch (e: Exception) {
                    // resposta não era JSON: mostra o texto cru
                }
                txtStatus.text = "Conectado ✓\n" + detalhe
                logAction("/health OK: " + detalhe)
            } else {
                txtStatus.text = "Desconectado ✗\n" + text +
                    "\n\nO núcleo está rodando no Termux? (python server_min.py)"
                logAction("/health FALHOU: " + text)
            }
        }
    }

    private fun appendChat(line: String) {
        txtChat.append(line + "\n")
        chatScroll.post { chatScroll.fullScroll(View.FOCUS_DOWN) }
    }

    private fun sendChat() {
        val msg = editMsg.text.toString().trim()
        if (msg.isEmpty()) return
        editMsg.setText("")
        appendChat("Você: " + msg)
        logAction("POST /echo (" + msg.length + " caracteres)")
        val body = JSONObject().put("text", msg).toString()
        call("POST", "/echo", body) { ok, text ->
            if (ok) {
                var eco = text
                try {
                    eco = JSONObject(text).optString("echo", text)
                } catch (e: Exception) {
                    // resposta não era JSON: mostra o texto cru
                }
                appendChat("Núcleo: " + eco)
                logAction("/echo OK")
            } else {
                appendChat("Erro: " + text)
                logAction("/echo FALHOU: " + text)
            }
        }
    }
}
