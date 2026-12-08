package ravi.maueve.mauxsi

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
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

    private var updateUrl: String = ""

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
        btnUpdate.setOnClickListener { openUpdate() }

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
                if (remoteCode > current) {
                    updateUrl = if (apkUrl.isNotEmpty()) apkUrl else pageUrl
                    txtUpdate.text = "Nova versão " + remoteName + " disponível" +
                        (if (notes.isNotEmpty()) "\n" + notes else "")
                    btnUpdate.visibility = if (updateUrl.isNotEmpty()) View.VISIBLE else View.GONE
                    logAction("atualização disponível: " + remoteName + " (" + remoteCode + ")")
                } else {
                    updateUrl = ""
                    btnUpdate.visibility = View.GONE
                    txtUpdate.text = if (manual) getString(R.string.update_current, remoteName) else ""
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

    private fun openUpdate() {
        if (updateUrl.isEmpty()) return
        try {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(updateUrl)))
            logAction("atualização: abrindo " + updateUrl)
        } catch (e: Exception) {
            logAction("atualização: não foi possível abrir o link")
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
