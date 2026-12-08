package ravi.maueve.mauxsi

import android.app.Activity
import android.app.Dialog
import android.app.DownloadManager
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.SharedPreferences
import android.graphics.Color
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.provider.OpenableColumns
import android.provider.Settings
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID
import java.util.concurrent.CopyOnWriteArrayList

/**
 * mauxSI Cell: casca visual do agente.
 *
 * O cerebro (Python) roda no Termux/proot como servidor local; este app e a
 * interface. Fala HTTP apenas com 127.0.0.1/localhost; trafego externo so HTTPS.
 * Conteudo externo (manifesto, pagina, modelo, tema) e DADO, nunca instrucao.
 */
class MainActivity : Activity() {

    companion object {
        private const val PREFS = "mauxsi"
        private const val KEY_URL = "core_url"
        private const val DEFAULT_URL = "http://127.0.0.1:8765"
        private const val KEY_AUTO_SPEAK = "auto_speak"
        private const val KEY_OPERATE_PATH = "operate_path"
        private const val KEY_GGUF = "gguf_records"
        private const val KEY_CORE_STATUS = "core_status"
        private const val DEFAULT_OPERATE_PATH = "/storage/emulated/0"

        private const val TAB_HOME = 0
        private const val TAB_CHAT = 1
        private const val TAB_OPERATE = 2
        private const val TAB_MODELS = 3
        private const val TAB_MORE = 4

        private const val CHAT_USER = 0
        private const val CHAT_CORE = 1
        private const val CHAT_SYSTEM = 2

        private const val REQ_THEME = 9201
        private const val REQ_SKILL = 9202
        private const val REQ_GGUF = 9203
        private const val REQ_SPEECH = 9204

        private const val RELEASES_URL = "https://github.com/Malandrox0/mauxSI-agente/releases"
    }

    private lateinit var prefs: SharedPreferences
    private lateinit var themeStore: ThemeStore
    private lateinit var secure: SecureStore
    private lateinit var ext: ExtensionStore
    private lateinit var ui: Ui
    private var theme: ThemeSpec = ThemeSpec.AURORA

    private lateinit var aurora: AuroraView
    private lateinit var contentHost: FrameLayout
    private lateinit var statusDot: View
    private lateinit var statusText: TextView

    private val navItems = mutableListOf<LinearLayout>()
    private val navIcons = mutableListOf<ImageView>()
    private val navLabels = mutableListOf<TextView>()
    private var currentTab = TAB_HOME

    private val connections = CopyOnWriteArrayList<HttpURLConnection>()
    private val timeFormat = SimpleDateFormat("HH:mm:ss", Locale.getDefault())

    // Inicio / atualizacoes
    private var editUrl: EditText? = null
    private var txtStatus: TextView? = null
    private var txtVersion: TextView? = null
    private var txtUpdate: TextView? = null
    private var btnUpdate: TextView? = null
    private var txtTools: TextView? = null

    private var updateApkUrl = ""
    private var updatePageUrl = ""
    private var updateSha256 = ""
    private var pendingApk: File? = null
    private var downloading = false
    @Volatile private var downloadCancelled = false

    // Chat
    private val chatLines = mutableListOf<ChatLine>()
    private var editMsg: EditText? = null
    private var messagesBox: LinearLayout? = null
    private var messagesScroll: ScrollView? = null
    private var waveView: VoiceWaveView? = null
    private var lastReply = ""

    // Operar
    private var editPath: EditText? = null
    private var editCommand: EditText? = null
    private var operateOutput: TextView? = null
    private var operateScroll: ScrollView? = null
    private val operateLog = mutableListOf<String>()
    private var lastUndoId = ""

    // Modelos
    private val importedGguf = mutableListOf<GgufRecord>()

    // Voz
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private var autoSpeak = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE)
        themeStore = ThemeStore(this)
        secure = SecureStore(this)
        ext = ExtensionStore(this)
        theme = themeStore.current()
        autoSpeak = prefs.getBoolean(KEY_AUTO_SPEAK, false)
        loadImportedGguf()
        initTts()
        renderShell()
        logAction("App iniciado (v" + versionName() + ")")
        checkForUpdates(false)
        checkHealth()
    }

    override fun onDestroy() {
        cancelConnections()
        try {
            tts?.stop()
            tts?.shutdown()
        } catch (e: Exception) {
            // engine ja encerrada
        }
        super.onDestroy()
    }

    @Suppress("DEPRECATION")
    override fun onBackPressed() {
        if (currentTab != TAB_HOME) {
            showTab(TAB_HOME)
        } else {
            super.onBackPressed()
        }
    }

    // ---------------------------------------------------------------- shell
    private fun renderShell() {
        ui = Ui(this, theme)
        aurora = AuroraView(this)
        aurora.setTheme(theme)

        val root = FrameLayout(this)
        root.addView(
            aurora,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        )

        val shell = LinearLayout(this)
        shell.orientation = LinearLayout.VERTICAL
        shell.fitsSystemWindows = true
        shell.addView(
            buildTopBar(),
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )

        contentHost = FrameLayout(this)
        shell.addView(
            contentHost,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                0,
                1f
            )
        )

        shell.addView(
            buildNavBar(),
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )

        root.addView(
            shell,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        )
        setContentView(root)

        window.statusBarColor = theme.background
        window.navigationBarColor = theme.background
        if (Build.VERSION.SDK_INT >= 23) {
            var flags = window.decorView.systemUiVisibility
            flags = if (theme.isLight()) {
                flags or View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
            } else {
                flags and View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR.inv()
            }
            window.decorView.systemUiVisibility = flags
        }

        showTab(currentTab, animate = false)
    }

    private fun buildTopBar(): View {
        val bar = LinearLayout(this)
        bar.orientation = LinearLayout.HORIZONTAL
        bar.gravity = Gravity.CENTER_VERTICAL
        bar.setPadding(ui.dp(18), ui.dp(10), ui.dp(14), ui.dp(8))

        val mark = MarkView(this, theme)
        bar.addView(mark, LinearLayout.LayoutParams(ui.dp(38), ui.dp(38)))

        val names = LinearLayout(this)
        names.orientation = LinearLayout.VERTICAL
        names.addView(ui.text("mauxSI", 19f, theme.text, bold = true))
        names.addView(ui.caption("cell · agente local"))
        val nameParams = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        nameParams.marginStart = ui.dp(10)
        bar.addView(names, nameParams)

        bar.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f))

        val pill = LinearLayout(this)
        pill.orientation = LinearLayout.HORIZONTAL
        pill.gravity = Gravity.CENTER_VERTICAL
        pill.background = ui.rounded(withAlpha(theme.surface, 210), 999f, withAlpha(theme.colorB, 70))
        pill.setPadding(ui.dp(10), ui.dp(6), ui.dp(10), ui.dp(6))

        statusDot = View(this)
        statusDot.background = oval(theme.muted)
        pill.addView(statusDot, LinearLayout.LayoutParams(ui.dp(7), ui.dp(7)))

        statusText = ui.text("local", 10.5f, theme.muted, bold = true)
        val statusParams = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        statusParams.marginStart = ui.dp(6)
        pill.addView(statusText, statusParams)
        bar.addView(pill)

        val stop = ui.text("PARAR", 10.5f, theme.danger, bold = true)
        stop.gravity = Gravity.CENTER
        stop.setPadding(ui.dp(10), ui.dp(7), ui.dp(10), ui.dp(7))
        stop.background = ui.rounded(withAlpha(theme.surface, 220), 999f, withAlpha(theme.danger, 130))
        stop.isClickable = true
        stop.setOnClickListener { stopAll() }
        val stopParams = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        stopParams.marginStart = ui.dp(8)
        bar.addView(stop, stopParams)

        return bar
    }

    private fun buildNavBar(): View {
        navItems.clear()
        navIcons.clear()
        navLabels.clear()

        val bar = LinearLayout(this)
        bar.orientation = LinearLayout.HORIZONTAL
        bar.background = ui.roundedTop(withAlpha(theme.surface, 246), 22f)
        bar.setPadding(ui.dp(6), ui.dp(7), ui.dp(6), ui.dp(7))

        tabSpecs().forEachIndexed { index, spec ->
            val item = LinearLayout(this)
            item.orientation = LinearLayout.VERTICAL
            item.gravity = Gravity.CENTER
            item.setPadding(ui.dp(2), ui.dp(5), ui.dp(2), ui.dp(5))
            item.isClickable = true
            item.setOnClickListener { showTab(index) }

            val icon = ImageView(this)
            icon.setImageResource(spec.icon)
            icon.scaleType = ImageView.ScaleType.CENTER_INSIDE
            item.addView(icon, LinearLayout.LayoutParams(ui.dp(23), ui.dp(23)))

            val label = ui.text(spec.label, 10f, theme.muted)
            label.gravity = Gravity.CENTER
            val labelParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
            labelParams.topMargin = ui.dp(3)
            item.addView(label, labelParams)

            bar.addView(item, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            navItems.add(item)
            navIcons.add(icon)
            navLabels.add(label)
        }
        return bar
    }

    private fun tabSpecs(): List<TabSpec> = listOf(
        TabSpec("Inicio", R.drawable.ic_tab_inicio),
        TabSpec("Chat", R.drawable.ic_tab_chat),
        TabSpec("Operar", R.drawable.ic_tab_operar),
        TabSpec("Modelos", R.drawable.ic_tab_modelos),
        TabSpec("Mais", R.drawable.ic_tab_mais)
    )

    private fun showTab(index: Int, animate: Boolean = true) {
        currentTab = index
        updateNavSelection()

        val panel: View = when (index) {
            TAB_HOME -> buildHome()
            TAB_CHAT -> buildChat()
            TAB_OPERATE -> buildOperate()
            TAB_MODELS -> buildModels()
            else -> buildMore()
        }

        contentHost.removeAllViews()
        contentHost.addView(
            panel,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        )
        // Evita que o primeiro campo de texto roube o foco e role a tela ao abrir.
        panel.isFocusableInTouchMode = true
        panel.post { panel.requestFocus() }

        if (animate) {
            panel.alpha = 0f
            panel.translationY = ui.dp(16).toFloat()
            panel.animate().alpha(1f).translationY(0f).setDuration(230).start()
        } else {
            panel.alpha = 1f
            panel.translationY = 0f
        }

        if (index == TAB_CHAT) {
            messagesScroll?.post { messagesScroll?.fullScroll(View.FOCUS_DOWN) }
        }
    }

    private fun updateNavSelection() {
        for (index in navItems.indices) {
            val selected = index == currentTab
            val color = if (selected) theme.colorB else theme.muted
            navIcons[index].setColorFilter(color)
            navLabels[index].setTextColor(color)
            navItems[index].background = if (selected) {
                ui.rounded(withAlpha(theme.colorB, 22), 16f)
            } else {
                null
            }
            navItems[index].animate()
                .scaleX(if (selected) 1.05f else 1f)
                .scaleY(if (selected) 1.05f else 1f)
                .setDuration(170)
                .start()
        }
    }

    private fun refreshTab() {
        if (::contentHost.isInitialized) showTab(currentTab, animate = false)
    }

    private fun applyTheme(spec: ThemeSpec) {
        theme = spec
        themeStore.setCurrent(spec)
        renderShell()
        logAction("tema aplicado: " + spec.name)
    }

    // ---------------------------------------------------------------- inicio
    private fun buildHome(): View {
        val pair = ui.scrollPanel()
        val scroll = pair.first
        val column = pair.second

        column.addFull(ui.title("Ola."))
        column.addFull(
            ui.caption("Seu agente local: conversa, opera arquivos e aprende o que cabe neste aparelho."),
            4f
        )
        column.addFull(ui.spacer(10))

        // Nucleo local
        val core = ui.card()
        core.addFull(ui.section("Nucleo local"))
        core.addFull(ui.caption("O cerebro roda no Termux. O app fala so com 127.0.0.1 ou localhost."), 4f)
        editUrl = ui.editText(
            "http://127.0.0.1:8765",
            prefs.getString(KEY_URL, DEFAULT_URL) ?: DEFAULT_URL,
            uri = true
        )
        core.addFull(editUrl!!, 10f)
        core.addFull(
            ui.buttonRow(
                ui.primaryButton("Verificar") { checkHealth() },
                ui.ghostButton("Ferramentas") { loadTools() }
            ),
            10f
        )
        txtStatus = ui.text(
            prefs.getString(KEY_CORE_STATUS, "Ainda nao verificado.") ?: "Ainda nao verificado.",
            12.5f,
            theme.muted
        )
        core.addFull(txtStatus!!, 10f)
        txtTools = ui.text("", 11f, theme.muted, mono = true, selectable = true)
        core.addFull(txtTools!!, 6f)
        column.addView(core)

        // Aparelho e recomendacao
        val profile = DeviceInfo.read(this)
        val recommendation = ModelCatalog.recommend(profile)
        val device = ui.card()
        device.addFull(ui.section("Este aparelho"))
        device.addFull(ui.caption("As indicacoes saem daqui: RAM, armazenamento, ABI e versao."), 3f)
        device.addFull(ui.labelValue("RAM total", DeviceInfo.format(profile.ramTotal)), 5f)
        device.addFull(ui.labelValue("RAM livre agora", DeviceInfo.format(profile.ramAvailable)), 0f)
        device.addFull(ui.labelValue("Armazenamento livre", DeviceInfo.format(profile.storageFree)), 0f)
        device.addFull(ui.labelValue("ABI", profile.abi), 0f)
        device.addFull(ui.labelValue("Nucleos", profile.cores.toString()), 0f)
        device.addFull(ui.labelValue("Sistema", DeviceInfo.androidName(profile.sdk)), 0f)
        val bestColor = if (recommendation.best != null) theme.colorB else theme.warning
        device.addFull(ui.text(recommendation.message, 12.5f, bestColor), 10f)
        device.addFull(
            ui.buttonRow(
                ui.ghostButton("Ver modelos") { showTab(TAB_MODELS) },
                ui.ghostButton("Importar GGUF") { pickFile(REQ_GGUF) }
            ),
            10f
        )
        column.addView(device)

        // Atualizacoes
        val updates = ui.card()
        updates.addFull(ui.section("Atualizacoes"))
        txtVersion = ui.text(
            getString(R.string.update_version_line, versionName(), versionCode()),
            12.5f,
            theme.muted
        )
        updates.addFull(txtVersion!!, 5f)
        updates.addFull(
            ui.buttonRow(
                ui.primaryButton("Verificar atualizacao") { checkForUpdates(true) },
                ui.ghostButton("Releases") { openUrl(RELEASES_URL) }
            ),
            10f
        )
        txtUpdate = ui.text("", 12.5f, theme.muted)
        updates.addFull(txtUpdate!!, 10f)
        btnUpdate = ui.primaryButton(getString(R.string.update_open)) { onUpdateButton() }
        btnUpdate!!.visibility = View.GONE
        updates.addFull(btnUpdate!!, 8f)
        column.addView(updates)

        return scroll
    }

    // ----------------------------------------------------------------- rede
    private fun baseUrl(): String {
        val typed = editUrl?.text?.toString()?.trim()
        val value = if (!typed.isNullOrEmpty()) {
            typed
        } else {
            prefs.getString(KEY_URL, DEFAULT_URL) ?: DEFAULT_URL
        }
        return value.trimEnd('/')
    }

    private fun call(
        method: String,
        path: String,
        body: String?,
        readTimeoutMs: Int = 8000,
        onResult: (Boolean, String) -> Unit
    ) {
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
                c.readTimeout = readTimeoutMs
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
                val message = e.message ?: e.javaClass.simpleName
                runOnUiThread { onResult(false, message) }
            } finally {
                val c = conn
                if (c != null) {
                    connections.remove(c)
                    c.disconnect()
                }
            }
        }.start()
    }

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
                val message = e.message ?: e.javaClass.simpleName
                runOnUiThread { onResult(false, message) }
            } finally {
                val c = conn
                if (c != null) {
                    connections.remove(c)
                    c.disconnect()
                }
            }
        }.start()
    }

    private fun cancelConnections(): Int {
        var count = 0
        for (conn in connections) {
            try {
                conn.disconnect()
                count++
            } catch (e: Exception) {
                // conexao ja encerrada
            }
        }
        connections.clear()
        return count
    }

    private fun stopAll() {
        downloadCancelled = true
        val count = cancelConnections()
        logAction("PARADA DE EMERGENCIA: " + count + " requisicao(oes) cancelada(s)")
        txtStatus?.text = "Parada de emergencia acionada."
        statusText?.text = "parado"
        statusDot?.background = oval(theme.warning)
    }

    private fun checkHealth() {
        val url = baseUrl()
        prefs.edit().putString(KEY_URL, url).apply()
        txtStatus?.text = "Verificando..."
        statusText?.text = "conectando"
        statusDot?.background = oval(theme.warning)
        logAction("GET /health")
        call("GET", "/health", null) { ok, text ->
            if (ok) {
                var detail = text
                try {
                    val json = JSONObject(text)
                    detail = json.optString("name", "?") + " v" + json.optString("version", "?") +
                        " (" + json.optString("status", "?") + ")"
                } catch (e: Exception) {
                    // resposta nao era JSON
                }
                val message = "Conectado\n" + detail
                txtStatus?.text = message
                prefs.edit().putString(KEY_CORE_STATUS, message).apply()
                statusText?.text = "conectado"
                statusDot?.background = oval(theme.colorB)
                logAction("/health OK: " + detail)
            } else {
                val message = "Desconectado\n" + text +
                    "\n\nO nucleo esta rodando no Termux? (python server_min.py)"
                txtStatus?.text = message
                prefs.edit().putString(KEY_CORE_STATUS, message).apply()
                statusText?.text = "offline"
                statusDot?.background = oval(theme.danger)
                logAction("/health FALHOU: " + text)
            }
        }
    }

    private fun loadTools() {
        call("GET", "/tools", null) { ok, text ->
            if (!ok) {
                txtTools?.text = "Falha ao listar ferramentas: " + text
                logAction("/tools FALHOU: " + text)
                return@call
            }
            try {
                val array = JSONObject(text).optJSONArray("tools") ?: JSONArray()
                val builder = StringBuilder()
                for (i in 0 until array.length()) {
                    val item = array.optJSONObject(i) ?: continue
                    builder.append(item.optString("name", "?"))
                    builder.append("  [").append(item.optString("risk", "?")).append("]\n")
                }
                if (builder.isEmpty()) builder.append("Nenhuma ferramenta exposta.")
                txtTools?.text = builder.toString().trim()
                logAction("/tools OK: " + array.length() + " ferramenta(s)")
            } catch (e: Exception) {
                txtTools?.text = text
                logAction("/tools: resposta nao reconhecida")
            }
        }
    }

    // ----------------------------------------------------------- atualizacao
    private fun checkForUpdates(manual: Boolean) {
        if (manual) {
            txtUpdate?.text = getString(R.string.update_checking)
            btnUpdate?.visibility = View.GONE
        }
        getHttps(getString(R.string.update_manifest_url)) { ok, text ->
            if (!ok) {
                if (manual) {
                    txtUpdate?.text = getString(R.string.update_error) + "\n" + text
                }
                logAction("atualizacao: falha ao consultar o manifesto")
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
                    txtUpdate?.text = getString(R.string.update_available, remoteName) +
                        (if (notes.isNotEmpty()) "\n" + notes else "") +
                        (if (apkUrl.isEmpty()) "\n" + getString(R.string.update_no_apk) else "") +
                        "\n" + published
                    btnUpdate?.text = if (apkUrl.isNotEmpty()) {
                        getString(R.string.update_download)
                    } else {
                        getString(R.string.update_open)
                    }
                    btnUpdate?.visibility =
                        if (updateApkUrl.isNotEmpty() || updatePageUrl.isNotEmpty()) View.VISIBLE else View.GONE
                    logAction("atualizacao disponivel: " + remoteName + " (" + remoteCode + ")")
                } else {
                    updateApkUrl = ""
                    updatePageUrl = ""
                    updateSha256 = ""
                    pendingApk = null
                    btnUpdate?.visibility = View.GONE
                    txtUpdate?.text = if (!manual) {
                        published
                    } else if (current > remoteCode) {
                        getString(R.string.update_ahead, versionName(), current, remoteName, remoteCode) +
                            "\n" + published
                    } else {
                        getString(R.string.update_current, versionName()) + "\n" + published
                    }
                    logAction("atualizacao: ja esta na mais nova (" + current + ")")
                }
            } catch (e: Exception) {
                if (manual) {
                    txtUpdate?.text = getString(R.string.update_error) + "\n" + (e.message ?: "")
                }
                logAction("atualizacao: manifesto invalido")
            }
        }
    }

    private fun onUpdateButton() {
        if (downloading) {
            downloadCancelled = true
            logAction("atualizacao: pedido de cancelamento do download")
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

    private fun apkUrlAllowed(raw: String): Boolean {
        return try {
            val url = URL(raw)
            if (url.protocol != "https") return false
            val host = url.host ?: return false
            host == "github.com" || host.endsWith(".github.com") || host.endsWith(".githubusercontent.com")
        } catch (e: Exception) {
            false
        }
    }

    private fun apkDir(): File = File(cacheDir, "apk")

    private fun downloadApk() {
        if (downloading) return
        if (!apkUrlAllowed(updateApkUrl)) {
            txtUpdate?.text = getString(R.string.update_bad_host)
            logAction("atualizacao: URL de APK recusada (so HTTPS do GitHub)")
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
        btnUpdate?.text = getString(R.string.update_cancel)
        txtUpdate?.text = getString(R.string.update_downloading, 0)
        logAction("atualizacao: baixando APK " + updateApkUrl)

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
                    FileOutputStream(partial).use { output ->
                        val buffer = ByteArray(32768)
                        while (true) {
                            if (downloadCancelled) throw IllegalStateException("cancelado")
                            val count = input.read(buffer)
                            if (count < 0) break
                            output.write(buffer, 0, count)
                            written += count
                            if (written > 120L * 1024 * 1024) {
                                throw IllegalStateException("arquivo grande demais")
                            }
                            if (total > 0) {
                                val pct = ((written * 100) / total).toInt()
                                if (pct != lastPct) {
                                    lastPct = pct
                                    runOnUiThread {
                                        txtUpdate?.text = getString(R.string.update_downloading, pct)
                                    }
                                }
                            }
                        }
                    }
                }
                if (downloadCancelled) throw IllegalStateException("cancelado")
                if (!isZip(partial)) throw IllegalStateException("nao e um APK valido")
                if (updateSha256.isNotEmpty() &&
                    !sha256(partial).equals(updateSha256, ignoreCase = true)
                ) {
                    partial.delete()
                    runOnUiThread {
                        downloading = false
                        btnUpdate?.text = getString(R.string.update_download)
                        txtUpdate?.text = getString(R.string.update_hash_mismatch)
                    }
                    logAction("atualizacao: SHA-256 nao confere; download descartado")
                    return@Thread
                }
                if (!partial.renameTo(target)) {
                    target.delete()
                    if (!partial.renameTo(target)) throw IllegalStateException("falha ao gravar o APK")
                }
                val archive = packageManager.getPackageArchiveInfo(target.absolutePath, 0)
                val apkCode = if (archive == null) {
                    0
                } else if (Build.VERSION.SDK_INT >= 28) {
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
                        btnUpdate?.text = getString(R.string.update_download)
                        txtUpdate?.text =
                            getString(R.string.update_same_version, apkName, apkCode, versionCode())
                    }
                    logAction("atualizacao: APK baixado tem versionCode " + apkCode +
                        ", nao e mais novo que o instalado (" + versionCode() + ")")
                    return@Thread
                }
                runOnUiThread {
                    downloading = false
                    pendingApk = target
                    btnUpdate?.text = getString(R.string.update_install)
                    txtUpdate?.text = getString(R.string.update_ready, apkName, apkCode) +
                        " (" + (target.length() / 1024) + " KB)"
                    logAction("atualizacao: APK " + apkName + " (" + apkCode + ") pronto")
                }
            } catch (e: Exception) {
                partial.delete()
                val message = e.message ?: e.javaClass.simpleName
                runOnUiThread {
                    downloading = false
                    pendingApk = null
                    btnUpdate?.text = if (updateApkUrl.isNotEmpty()) {
                        getString(R.string.update_download)
                    } else {
                        getString(R.string.update_open)
                    }
                    if (message == "cancelado") {
                        txtUpdate?.text = getString(R.string.update_cancelled)
                        logAction("atualizacao: download cancelado")
                    } else {
                        txtUpdate?.text = getString(R.string.update_download_failed) + "\n" + message
                        logAction("atualizacao: download falhou (" + message + ")")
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
            val buffer = ByteArray(65536)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                digest.update(buffer, 0, count)
            }
        }
        val builder = StringBuilder()
        for (byte in digest.digest()) builder.append(String.format("%02x", byte))
        return builder.toString()
    }

    private fun installApk(file: File) {
        if (Build.VERSION.SDK_INT >= 26 && !packageManager.canRequestPackageInstalls()) {
            txtUpdate?.text = getString(R.string.update_install_permission)
            logAction("atualizacao: falta permitir instalar apps desconhecidos")
            try {
                startActivity(
                    Intent(
                        Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + packageName)
                    )
                )
            } catch (e: Exception) {
                // aparelho sem essa tela
            }
            return
        }
        val uri = Uri.parse("content://" + ApkProvider.AUTHORITY + "/" + file.name)
        val intent = Intent(Intent.ACTION_VIEW)
        intent.setDataAndType(uri, "application/vnd.android.package-archive")
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        try {
            startActivity(intent)
            logAction("atualizacao: abrindo instalador para " + file.name)
        } catch (e: ActivityNotFoundException) {
            txtUpdate?.text = getString(R.string.update_no_installer)
            logAction("atualizacao: nenhum instalador de APK encontrado")
        } catch (e: Exception) {
            txtUpdate?.text = getString(R.string.update_error) + "\n" + (e.message ?: "")
            logAction("atualizacao: falha ao abrir o instalador")
        }
    }

    // ------------------------------------------------------------------ chat
    private fun buildChat(): View {
        val panel = LinearLayout(this)
        panel.orientation = LinearLayout.VERTICAL
        panel.setPadding(ui.dp(14), ui.dp(6), ui.dp(14), ui.dp(10))

        val head = LinearLayout(this)
        head.orientation = LinearLayout.HORIZONTAL
        head.gravity = Gravity.CENTER_VERTICAL
        val titleBox = LinearLayout(this)
        titleBox.orientation = LinearLayout.VERTICAL
        titleBox.addView(ui.section("Conversa"))
        titleBox.addView(ui.caption("fale ou escreva; o nucleo responde"))
        head.addView(
            titleBox,
            LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
        )

        val auto = ui.checkBox("Falar", autoSpeak) { checked ->
            autoSpeak = checked
            prefs.edit().putBoolean(KEY_AUTO_SPEAK, checked).apply()
            if (!checked) stopSpeaking()
        }
        head.addView(auto)

        val speakButton = ui.iconButton(R.drawable.ic_speaker, theme.colorB, 38f) { speakLast() }
        val speakParams = LinearLayout.LayoutParams(ui.dp(38), ui.dp(38))
        speakParams.marginStart = ui.dp(8)
        head.addView(speakButton, speakParams)

        panel.addView(
            head,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )

        messagesScroll = ScrollView(this)
        messagesScroll?.clipToPadding = false
        messagesScroll?.overScrollMode = View.OVER_SCROLL_NEVER
        messagesBox = LinearLayout(this)
        messagesBox?.orientation = LinearLayout.VERTICAL
        messagesBox?.setPadding(ui.dp(2), ui.dp(6), ui.dp(2), ui.dp(8))
        messagesScroll!!.addView(
            messagesBox!!,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )
        panel.addView(
            messagesScroll!!,
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f)
        )
        renderChat()

        waveView = VoiceWaveView(this)
        waveView?.setTheme(theme)
        waveView?.visibility = View.GONE
        panel.addView(
            waveView!!,
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ui.dp(40))
        )

        val inputRow = LinearLayout(this)
        inputRow.orientation = LinearLayout.HORIZONTAL
        inputRow.gravity = Gravity.CENTER_VERTICAL
        editMsg = ui.editText("Escreva ou fale...", multiline = false)
        editMsg?.imeOptions = EditorInfo.IME_ACTION_SEND
        editMsg?.setOnEditorActionListener { _, actionId, _ ->
            if (actionId == EditorInfo.IME_ACTION_SEND) {
                sendChat()
                true
            } else {
                false
            }
        }
        inputRow.addView(
            editMsg!!,
            LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
        )

        val mic = ui.iconButton(R.drawable.ic_mic, theme.colorB, 44f) { startVoiceInput() }
        val micParams = LinearLayout.LayoutParams(ui.dp(44), ui.dp(44))
        micParams.marginStart = ui.dp(8)
        inputRow.addView(mic, micParams)

        val send = ui.iconButton(R.drawable.ic_send, theme.colorB, 44f, filled = true) { sendChat() }
        val sendParams = LinearLayout.LayoutParams(ui.dp(44), ui.dp(44))
        sendParams.marginStart = ui.dp(6)
        inputRow.addView(send, sendParams)

        panel.addView(
            inputRow,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )
        return panel
    }

    private fun renderChat() {
        val box = messagesBox ?: return
        box.removeAllViews()
        if (chatLines.isEmpty()) {
            box.addView(ui.caption(getString(R.string.chat_intro).trim()))
            return
        }
        for (line in chatLines) {
            box.addView(chatBubble(line))
        }
    }

    private fun chatBubble(line: ChatLine): View {
        val row = LinearLayout(this)
        row.orientation = LinearLayout.HORIZONTAL
        row.gravity = when (line.kind) {
            CHAT_USER -> Gravity.END
            CHAT_SYSTEM -> Gravity.CENTER
            else -> Gravity.START
        }
        val params = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        params.topMargin = ui.dp(4)
        params.bottomMargin = ui.dp(2)
        row.layoutParams = params

        val bubble = ui.text(
            line.text,
            14.5f,
            if (line.kind == CHAT_USER) theme.onAccent() else theme.text,
            selectable = true
        )
        bubble.maxWidth = (resources.displayMetrics.widthPixels * 0.84f).toInt()
        bubble.setPadding(ui.dp(13), ui.dp(10), ui.dp(13), ui.dp(10))
        bubble.background = when (line.kind) {
            CHAT_USER -> ui.gradient(16f)
            CHAT_SYSTEM -> ui.rounded(withAlpha(theme.warning, 26), 12f, withAlpha(theme.warning, 80))
            else -> ui.rounded(
                withAlpha(theme.surface, 246),
                16f,
                withAlpha(theme.colorA, 60)
            )
        }
        if (line.kind == CHAT_SYSTEM) bubble.setTextColor(theme.warning)
        row.addView(bubble)
        return row
    }

    private fun appendChat(kind: Int, text: String) {
        chatLines.add(ChatLine(kind, text))
        while (chatLines.size > 200) chatLines.removeAt(0)
        renderChat()
        messagesScroll?.post { messagesScroll?.fullScroll(View.FOCUS_DOWN) }
    }

    private fun sendChat() {
        val message = editMsg?.text?.toString()?.trim() ?: ""
        if (message.isEmpty()) return
        editMsg?.setText("")
        appendChat(CHAT_USER, message)
        val body = JSONObject().put("text", message).toString()
        call("POST", "/echo", body) { ok, text ->
            if (ok) {
                var reply = text
                try {
                    reply = JSONObject(text).optString("echo", text)
                } catch (e: Exception) {
                    // resposta nao era JSON
                }
                lastReply = reply
                appendChat(CHAT_CORE, reply)
                if (autoSpeak) speak(reply)
                logAction("/echo OK")
            } else {
                appendChat(CHAT_SYSTEM, "Nucleo indisponivel: " + text)
                logAction("/echo FALHOU: " + text)
            }
        }
    }

    // ------------------------------------------------------------------- voz
    private fun initTts() {
        try {
            tts = TextToSpeech(this) { status ->
                Handler(Looper.getMainLooper()).post { configureTts(status) }
            }
        } catch (e: Exception) {
            ttsReady = false
        }
    }

    private fun configureTts(status: Int) {
        if (status != TextToSpeech.SUCCESS) {
            ttsReady = false
            return
        }
        val engine = tts ?: return
        var result = engine.setLanguage(Locale("pt", "BR"))
        if (result == TextToSpeech.LANG_MISSING_DATA || result == TextToSpeech.LANG_NOT_SUPPORTED) {
            result = engine.setLanguage(Locale.getDefault())
        }
        ttsReady = result != TextToSpeech.LANG_MISSING_DATA && result != TextToSpeech.LANG_NOT_SUPPORTED
        engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(utteranceId: String?) {
                runOnUiThread { waveView?.startSpeaking() }
            }

            override fun onDone(utteranceId: String?) {
                runOnUiThread { waveView?.stop() }
            }

            override fun onError(utteranceId: String?) {
                runOnUiThread { waveView?.stop() }
            }
        })
    }

    private fun speak(text: String) {
        if (!ttsReady) {
            toast("Voz do sistema indisponivel neste aparelho.")
            return
        }
        if (text.isBlank()) return
        val clean = text.replace(Regex("[#*_`>]"), " ")
            .replace(Regex("\\s+"), " ")
            .trim()
            .take(2500)
        try {
            tts?.speak(clean, TextToSpeech.QUEUE_FLUSH, null, "mauxsi")
        } catch (e: Exception) {
            waveView?.stop()
        }
    }

    private fun stopSpeaking() {
        try {
            tts?.stop()
        } catch (e: Exception) {
            // ignora
        }
        waveView?.stop()
    }

    private fun speakLast() {
        if (lastReply.isBlank()) {
            toast("Ainda nao ha resposta para ouvir.")
        } else {
            speak(lastReply)
        }
    }

    private fun startVoiceInput() {
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR")
        intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "Fale com o mauxSI")
        try {
            startActivityForResult(intent, REQ_SPEECH)
        } catch (e: ActivityNotFoundException) {
            toast("Nenhum reconhecedor de voz instalado.")
        } catch (e: Exception) {
            toast("Nao foi possivel abrir o microfone: " + (e.message ?: ""))
        }
    }

    // ---------------------------------------------------------------- operar
    private fun buildOperate(): View {
        val pair = ui.scrollPanel()
        val scroll = pair.first
        val column = pair.second

        val head = LinearLayout(this)
        head.orientation = LinearLayout.HORIZONTAL
        head.gravity = Gravity.CENTER_VERTICAL
        head.addView(ui.title("Operar"), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        head.addView(ui.ghostButton("Limpar") {
            operateLog.clear()
            renderOperateOutput()
        })
        column.addFull(head)
        column.addFull(ui.caption("Ferramentas reais do nucleo, com aprovacao. O historico fica so neste aparelho."))
        column.addFull(ui.spacer(8))

        val actions = ui.card(16f)
        actions.addFull(ui.section("Caminho"))
        editPath = ui.editText(
            "/storage/emulated/0",
            prefs.getString(KEY_OPERATE_PATH, DEFAULT_OPERATE_PATH) ?: DEFAULT_OPERATE_PATH,
            mono = true
        )
        actions.addFull(editPath!!, 8f)
        actions.addFull(
            ui.buttonRow(
                ui.ghostButton("Listar") { toolList() },
                ui.ghostButton("Ler") { toolRead() }
            ),
            10f
        )
        actions.addFull(
            ui.buttonRow(
                ui.ghostButton("Buscar") { toolSearch() },
                ui.dangerButton("Apagar") { toolDelete() }
            ),
            8f
        )
        actions.addFull(
            ui.buttonRow(
                ui.ghostButton("Nova pasta") { toolMakeDir() },
                ui.ghostButton("Desfazer") { toolUndo() }
            ),
            8f
        )
        actions.addFull(
            ui.buttonRow(
                ui.ghostButton("Escrever") { toolWrite() },
                ui.ghostButton("Copiar") { toolCopy() }
            ),
            8f
        )
        actions.addFull(ui.ghostButton("Mover") { toolMove() }, 8f)
        actions.addFull(ui.divider(), 4f)
        actions.addFull(ui.section("Comando (Termux)"), 2f)
        editCommand = ui.editText("ex.: ls -la", mono = true)
        actions.addFull(editCommand!!, 8f)
        actions.addFull(
            ui.dangerButton("Executar com aprovacao") { toolRunCommand() },
            8f
        )
        column.addView(actions)

        val output = ui.card(16f)
        output.layoutParams = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ui.dp(300)
        )
        output.addFull(ui.section("Resultado"))
        operateScroll = ScrollView(this)
        operateScroll?.overScrollMode = View.OVER_SCROLL_NEVER
        operateOutput = ui.text("", 11.5f, theme.muted, mono = true, selectable = true)
        operateScroll!!.addView(
            operateOutput!!,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )
        output.addView(
            operateScroll!!,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                0,
                1f
            ).apply { topMargin = ui.dp(8) }
        )
        column.addView(output)
        renderOperateOutput()
        editPath?.clearFocus()
        scroll.postDelayed({
            editPath?.clearFocus()
            scroll.scrollTo(0, 0)
        }, 400)
        return scroll
    }

    private fun renderOperateOutput() {
        val view = operateOutput ?: return
        view.text = if (operateLog.isEmpty()) "Sem acoes ainda." else operateLog.joinToString("\n\n")
        operateScroll?.post { operateScroll?.fullScroll(View.FOCUS_DOWN) }
    }

    private fun logAction(message: String) {
        val line = "[" + timeFormat.format(Date()) + "] " + message
        operateLog.add(line)
        while (operateLog.size > 160) operateLog.removeAt(0)
        renderOperateOutput()
    }

    private fun operatePath(): String {
        val typed = editPath?.text?.toString()?.trim()
        val path = if (typed.isNullOrEmpty()) DEFAULT_OPERATE_PATH else typed
        prefs.edit().putString(KEY_OPERATE_PATH, path).apply()
        return path
    }

    private fun callTool(
        name: String,
        args: Map<String, Any?>,
        approve: Boolean,
        label: String,
        onDone: ((JSONObject) -> Unit)? = null
    ) {
        logAction("> " + label)
        val payload = JSONObject()
        payload.put("tool", name)
        val argsJson = JSONObject()
        for ((key, value) in args) {
            if (value != null) argsJson.put(key, value)
        }
        payload.put("args", argsJson)
        payload.put("approve", approve)
        call("POST", "/tool", payload.toString(), 45000) { ok, text ->
            if (!ok) {
                logAction("HTTP FALHOU: " + text)
                return@call
            }
            try {
                val json = JSONObject(text)
                if (json.optBoolean("ok", false)) {
                    logAction(formatOutput(json.opt("output")))
                } else {
                    logAction("negado/erro: " + json.optString("error", "?"))
                }
                onDone?.invoke(json)
            } catch (e: Exception) {
                logAction(text)
            }
        }
    }

    private fun formatOutput(value: Any?): String = when (value) {
        null -> "(sem saida)"
        is String -> value
        is JSONObject -> value.toString(2)
        is JSONArray -> value.toString(2)
        else -> value.toString()
    }

    private fun toolList() {
        callTool("list_dir", mapOf("path" to operatePath()), false, "list_dir")
    }

    private fun toolRead() {
        callTool("read_file", mapOf("path" to operatePath()), false, "read_file")
    }

    private fun toolSearch() {
        askText("Buscar texto", "Texto ou expressao", "") { pattern ->
            callTool(
                "search_text",
                mapOf("pattern" to pattern, "path" to operatePath()),
                false,
                "search_text \"" + pattern + "\""
            )
        }
    }

    private fun toolDelete() {
        val path = operatePath()
        confirm(
            "Apagar com seguranca",
            "Mover para a lixeira:\n" + path + "\n\nDa para desfazer enquanto a lixeira existir.",
            "Apagar",
            danger = true
        ) {
            callTool("delete", mapOf("path" to path), true, "delete " + path) { json ->
                if (json.optBoolean("ok", false)) {
                    val output = json.optJSONObject("output")
                    val trash = output?.optString("trash", "") ?: ""
                    if (trash.isNotEmpty()) {
                        lastUndoId = trash
                        logAction("guarde o id da lixeira para desfazer: " + trash)
                    }
                }
            }
        }
    }

    private fun toolMakeDir() {
        askText("Nova pasta", "Nome ou caminho completo", "") { name ->
            val path = if (name.startsWith("/")) name else operatePath().trimEnd('/') + "/" + name
            confirm("Nova pasta", path + "\n\nCriar esta pasta?", "Criar") {
                callTool("make_dir", mapOf("path" to path), true, "make_dir " + path)
            }
        }
    }

    private fun toolUndo() {
        askText("Desfazer exclusao", "id da lixeira", lastUndoId) { entry ->
            callTool("undo", mapOf("entry" to entry), true, "undo " + entry)
        }
    }

    private fun toolWrite() {
        askText("Escrever arquivo", "Caminho completo do arquivo", "") { path ->
            askMultiline("Conteudo do arquivo", "Texto que sera gravado", "") { content ->
                confirm(
                    "Gravar arquivo",
                    path + "\n\n" + content.length + " caracteres serao gravados. Confirmar?",
                    "Gravar"
                ) {
                    callTool(
                        "write_file",
                        mapOf("path" to path, "content" to content),
                        true,
                        "write_file " + path
                    )
                }
            }
        }
    }

    private fun toolCopy() {
        askText("Copiar", "Caminho de origem", "") { src ->
            askText("Copiar", "Caminho de destino", "") { dst ->
                confirm("Copiar", src + "\npara\n" + dst + "\n\nConfirmar?", "Copiar") {
                    callTool(
                        "copy",
                        mapOf("src" to src, "dst" to dst),
                        true,
                        "copy " + src + " -> " + dst
                    )
                }
            }
        }
    }

    private fun toolMove() {
        askText("Mover", "Caminho de origem", "") { src ->
            askText("Mover", "Caminho de destino", "") { dst ->
                confirm(
                    "Mover arquivo",
                    src + "\npara\n" + dst + "\n\nConfirmar?",
                    "Mover",
                    danger = true
                ) {
                    callTool(
                        "move",
                        mapOf("src" to src, "dst" to dst),
                        true,
                        "move " + src + " -> " + dst
                    )
                }
            }
        }
    }

    private fun toolRunCommand() {
        val command = editCommand?.text?.toString()?.trim() ?: ""
        if (command.isEmpty()) {
            toast("Escreva um comando primeiro.")
            return
        }
        confirm(
            "Executar comando",
            command + "\n\nIsso roda no Termux com o Policy Engine e timeout. Confirmar?",
            "Executar",
            danger = true
        ) {
            callTool("run_command", mapOf("command" to command), true, "run_command")
        }
    }

    // ---------------------------------------------------------------- modelos
    private fun buildModels(): View {
        val pair = ui.scrollPanel()
        val scroll = pair.first
        val column = pair.second

        column.addFull(ui.title("Modelos"))
        column.addFull(
            ui.caption("Recomendacoes calculadas com os dados reais deste aparelho. Importar nunca e bloqueado por RAM."),
            4f
        )
        column.addFull(ui.spacer(10))

        val profile = DeviceInfo.read(this)
        val recommendation = ModelCatalog.recommend(profile)

        val device = ui.card(16f)
        device.addFull(ui.section("Diagnostico"))
        device.addFull(ui.labelValue("RAM total", DeviceInfo.format(profile.ramTotal)), 4f)
        device.addFull(ui.labelValue("RAM livre", DeviceInfo.format(profile.ramAvailable)), 0f)
        device.addFull(ui.labelValue("Armazenamento livre", DeviceInfo.format(profile.storageFree)), 0f)
        device.addFull(ui.labelValue("ABI", profile.abi), 0f)
        device.addFull(ui.labelValue("Nucleos", profile.cores.toString()), 0f)
        val bestColor = if (recommendation.best != null) theme.colorB else theme.warning
        device.addFull(ui.text(recommendation.message, 12.5f, bestColor), 8f)
        device.addFull(
            ui.buttonRow(
                ui.ghostButton("Downloads") { openDownloads() },
                ui.primaryButton("Importar GGUF") { pickFile(REQ_GGUF) }
            ),
            8f
        )
        column.addView(device)

        if (importedGguf.isNotEmpty()) {
            val imported = ui.card(16f)
            imported.addFull(ui.section("Importados"))
            importedGguf.forEach { record ->
                val row = LinearLayout(this)
                row.orientation = LinearLayout.HORIZONTAL
                row.gravity = Gravity.CENTER_VERTICAL
                val box = LinearLayout(this)
                box.orientation = LinearLayout.VERTICAL
                box.addView(ui.text(record.name, 12.5f, theme.text, bold = true))
                box.addView(
                    ui.caption(
                        record.quant + " · " + DeviceInfo.format(record.size) +
                            " · " + record.arch
                    )
                )
                row.addView(
                    box,
                    LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
                )
                val analyze = ui.text("Analisar", 12f, theme.colorB, bold = true)
                analyze.setPadding(ui.dp(8), ui.dp(6), ui.dp(2), ui.dp(6))
                analyze.isClickable = true
                analyze.setOnClickListener { analyzeRecord(record) }
                row.addView(analyze)
                val remove = ui.text("x", 14f, theme.danger, bold = true)
                remove.setPadding(ui.dp(10), ui.dp(6), ui.dp(2), ui.dp(6))
                remove.isClickable = true
                remove.setOnClickListener {
                    importedGguf.removeAll { it.uri == record.uri }
                    saveImportedGguf()
                    refreshTab()
                }
                row.addView(remove)
                imported.addFull(row, 6f)
            }
            column.addView(imported)
        }

        column.addFull(ui.section("Catalogo Q4_K_M"), 4f)
        column.addFull(ui.caption("Tamanhos reais do Hugging Face. O maior que cabe e o recomendado."), 6f)

        for (item in recommendation.items) {
            val card = ui.card(16f)
            val head = LinearLayout(this)
            head.orientation = LinearLayout.HORIZONTAL
            head.gravity = Gravity.CENTER_VERTICAL
            head.addView(
                ui.text(item.spec.name, 14f, theme.text, bold = true),
                LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
            )
            if (item.spec.id == recommendation.best?.spec?.id) {
                head.addView(ui.badge("RECOMENDADO", theme.colorB))
            }
            val verdict = ui.badge(
                ModelCatalog.verdictLabel(item.verdict).uppercase(Locale.ROOT),
                verdictColor(item.verdict)
            )
            val verdictParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
            verdictParams.marginStart = ui.dp(6)
            head.addView(verdict, verdictParams)
            card.addFull(head)

            card.addFull(
                ui.caption(
                    item.spec.paramsB.toString() + "B · " + item.spec.quant +
                        " · contexto " + item.spec.contextLength
                ),
                4f
            )
            card.addFull(
                ui.caption(
                    "Arquivo " + ModelCatalog.format(item.spec.sizeBytes) +
                        " · RAM minima ~" + ModelCatalog.format(item.spec.minRamBytes) +
                        " · precisa " + ModelCatalog.format(item.needStorage) + " livres"
                ),
                2f
            )
            card.addFull(ui.caption(item.spec.note), 3f)
            card.addFull(ui.caption("Licenca: " + item.spec.license, theme.muted), 2f)

            val fitting = item.ramOk && item.storageOk
            val download = if (fitting) {
                ui.primaryButton("Baixar") { confirmDownload(item) }
            } else {
                ui.ghostButton("Baixar mesmo assim") { confirmDownload(item) }
            }
            card.addFull(
                ui.buttonRow(
                    ui.ghostButton("Pagina") { openUrl(item.pageUrl) },
                    download
                ),
                10f
            )
            column.addView(card)
        }

        column.addFull(
            ui.caption("A execucao local do GGUF ainda nao esta nesta versao. O download vai para Download/mauxsi/models e a notificacao do sistema mostra o progresso."),
            6f
        )
        return scroll
    }

    private fun verdictColor(verdict: String): Int = when (verdict) {
        ModelCatalog.FITS -> theme.colorB
        ModelCatalog.TIGHT -> theme.warning
        else -> theme.danger
    }

    private fun confirmDownload(item: ModelItem) {
        val profile = DeviceInfo.read(this)
        val enough = profile.storageFree >= item.needStorage
        val message = if (enough) {
            "Baixar " + item.spec.name + "?\n" +
                ModelCatalog.format(item.spec.sizeBytes) + " para Download/mauxsi/models.\n\n" +
                "A execucao local ainda nao esta incluida."
        } else {
            "Espaco livre: " + DeviceInfo.format(profile.storageFree) + "\n" +
                "Necessario: " + ModelCatalog.format(item.needStorage) + "\n\n" +
                "O download pode falhar. Continuar mesmo assim?"
        }
        confirm(
            "Baixar modelo",
            message,
            if (enough) "Baixar" else "Continuar",
            danger = !enough
        ) {
            startDownload(item)
        }
    }

    private fun startDownload(item: ModelItem) {
        try {
            val request = DownloadManager.Request(Uri.parse(item.url))
                .setTitle(item.spec.name)
                .setDescription("mauxSI · " + item.spec.quant)
                .setNotificationVisibility(
                    DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED
                )
                .setDestinationInExternalPublicDir(
                    Environment.DIRECTORY_DOWNLOADS,
                    "mauxsi/models/" + item.spec.file
                )
                .setMimeType("application/octet-stream")
                .setAllowedOverMetered(true)
                .setAllowedOverRoaming(false)
            val manager = getSystemService(DOWNLOAD_SERVICE) as DownloadManager
            manager.enqueue(request)
            toast("Download iniciado. Veja o progresso na notificacao do sistema.")
            logAction("modelo: download iniciado (" + item.spec.file + ")")
        } catch (e: Exception) {
            showError("Nao foi possivel baixar", e.message ?: e.javaClass.simpleName)
        }
    }

    private fun openDownloads() {
        try {
            startActivity(Intent(DownloadManager.ACTION_VIEW_DOWNLOADS))
        } catch (e: Exception) {
            toast("Este aparelho nao tem a tela de downloads.")
        }
    }

    // ------------------------------------------------------------------ GGUF
    private fun pickFile(code: Int) {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.type = "*/*"
        intent.addFlags(
            Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION
        )
        try {
            startActivityForResult(intent, code)
        } catch (e: ActivityNotFoundException) {
            toast("Nenhum seletor de arquivos disponivel.")
        }
    }

    private fun importGguf(uri: Uri) {
        try {
            contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
        } catch (e: Exception) {
            // alguns provedores nao dao permissao persistente; o arquivo ainda pode ser lido agora
        }
        toast("Analisando cabecalho GGUF...")
        Thread {
            var info: GgufInfo? = null
            var error = ""
            var display = "modelo.gguf"
            var size = 0L
            try {
                contentResolver.query(
                    uri,
                    arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE),
                    null,
                    null,
                    null
                )?.use { cursor ->
                    if (cursor.moveToFirst()) {
                        display = cursor.getString(0) ?: display
                        size = if (cursor.isNull(1)) 0L else cursor.getLong(1)
                    }
                }
                contentResolver.openInputStream(uri)?.use { stream ->
                    info = GgufReader.read(stream, display, size)
                }
                if (info == null) error = "nao foi possivel abrir o arquivo"
            } catch (e: Exception) {
                error = e.message ?: e.javaClass.simpleName
            }
            val result = info
            val shownName = display
            runOnUiThread {
                if (result == null) {
                    showError("GGUF nao reconhecido", shownName + "\n\n" + error)
                } else {
                    saveGgufRecord(uri, result)
                    showGgufResult(result)
                    logAction("GGUF analisado: " + result.name + " (" + result.quant + ")")
                }
            }
        }.start()
    }

    private fun analyzeRecord(record: GgufRecord) {
        Thread {
            var info: GgufInfo? = null
            var error = ""
            try {
                contentResolver.openInputStream(Uri.parse(record.uri))?.use { stream ->
                    info = GgufReader.read(stream, record.name, record.size)
                }
            } catch (e: Exception) {
                error = e.message ?: e.javaClass.simpleName
            }
            val result = info
            runOnUiThread {
                if (result == null) {
                    showError(
                        "Nao foi possivel reabrir",
                        "A permissao do arquivo pode ter expirado. Importe o GGUF de novo.\n\n" + error
                    )
                } else {
                    showGgufResult(result)
                }
            }
        }.start()
    }

    private fun showGgufResult(info: GgufInfo) {
        val profile = DeviceInfo.read(this)
        val storageOk = info.fileSize <= 0L || profile.storageFree >= info.fileSize
        val estimate = if (info.fileSize > 0L) {
            (info.fileSize * 1.25).toLong() + 256L * ModelCatalog.MIB
        } else {
            0L
        }
        val ramOk = estimate == 0L || profile.ramTotal >= estimate

        val content = LinearLayout(this)
        content.orientation = LinearLayout.VERTICAL
        content.addFull(ui.section(info.name))
        content.addFull(ui.labelValue("Tamanho", DeviceInfo.format(info.fileSize)), 6f)
        content.addFull(ui.labelValue("Arquitetura", info.architecture), 0f)
        content.addFull(ui.labelValue("Quantizacao", info.quant), 0f)
        content.addFull(
            ui.labelValue(
                "Contexto",
                if (info.contextLength != null && info.contextLength > 0) info.contextLength.toString() else "?"
            ),
            0f
        )
        content.addFull(
            ui.labelValue(
                "Parametros",
                if (info.parameterCount != null && info.parameterCount > 0) info.parameterCount.toString() else "?"
            ),
            0f
        )
        content.addFull(ui.labelValue("Tensores", info.tensorCount.toString()), 0f)
        content.addFull(ui.labelValue("Versao GGUF", info.version.toString()), 0f)
        content.addFull(ui.divider())
        content.addFull(
            ui.text(
                "Armazenamento: " + (if (storageOk) "cabe" else "nao cabe") +
                    " (livre " + DeviceInfo.format(profile.storageFree) + ")",
                12.5f,
                if (storageOk) theme.colorB else theme.danger
            )
        )
        content.addFull(
            ui.text(
                "RAM estimada: ~" + DeviceInfo.format(estimate) +
                    " · aparelho tem " + DeviceInfo.format(profile.ramTotal) +
                    " -> " + (if (ramOk) "provavel" else "insuficiente"),
                12.5f,
                if (ramOk) theme.colorB else theme.warning
            ),
            3f
        )
        content.addFull(
            ui.caption("Importar nunca e bloqueado por RAM. Esta estimativa e conservadora e a execucao local ainda nao esta nesta versao."),
            8f
        )
        if (info.truncated) {
            content.addFull(ui.caption("Metadados lidos ate o tokenizer (normal em modelos grandes)."), 4f)
        }
        if (info.fileSize <= 0L) {
            content.addFull(ui.caption("O provedor de arquivos nao informou o tamanho."), 4f)
        }
        showFormDialog("GGUF analisado", content, "Entendi") { true }
    }

    private fun loadImportedGguf() {
        importedGguf.clear()
        try {
            val raw = prefs.getString(KEY_GGUF, "[]") ?: "[]"
            val array = JSONArray(raw)
            for (i in 0 until array.length()) {
                GgufRecord.fromJson(array.optJSONObject(i))?.let { importedGguf.add(it) }
            }
        } catch (e: Exception) {
            // lista corrompida: comeca vazia
        }
    }

    private fun saveImportedGguf() {
        val array = JSONArray()
        importedGguf.forEach { array.put(it.toJson()) }
        prefs.edit().putString(KEY_GGUF, array.toString()).apply()
    }

    private fun saveGgufRecord(uri: Uri, info: GgufInfo) {
        importedGguf.removeAll { it.uri == uri.toString() }
        importedGguf.add(
            0,
            GgufRecord(
                uri = uri.toString(),
                name = info.name,
                arch = info.architecture,
                quant = info.quant,
                size = info.fileSize,
                context = info.contextLength ?: -1L,
                params = info.parameterCount ?: -1L
            )
        )
        while (importedGguf.size > 20) importedGguf.removeAt(importedGguf.size - 1)
        saveImportedGguf()
    }

    // ------------------------------------------------------------------ mais
    private fun buildMore(): View {
        val pair = ui.scrollPanel()
        val scroll = pair.first
        val column = pair.second

        column.addFull(ui.title("Ajustes"))
        column.addFull(ui.caption("Temas, provedores, conectores, habilidades, voz e seguranca."), 4f)
        column.addFull(ui.spacer(10))

        column.addView(buildThemeCard())
        column.addView(buildProviderCard())
        column.addView(buildConnectorCard())
        column.addView(buildSkillCard())
        column.addView(buildVoiceCard())
        column.addView(buildAboutCard())
        return scroll
    }

    private fun buildThemeCard(): View {
        val card = ui.card(16f)
        card.addFull(ui.section("Temas"))
        card.addFull(ui.caption("Atual: " + theme.name + ". Duas cores que se misturam devagar."), 3f)

        val themes = themeStore.all()
        var index = 0
        while (index < themes.size) {
            val row = LinearLayout(this)
            row.orientation = LinearLayout.HORIZONTAL
            val first = themeChip(themes[index])
            row.addView(first, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            if (index + 1 < themes.size) {
                val second = themeChip(themes[index + 1])
                val params = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
                params.marginStart = ui.dp(6)
                row.addView(second, params)
            } else {
                row.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f))
            }
            card.addFull(row, 6f)
            index += 2
        }

        card.addFull(
            ui.buttonRow(
                ui.ghostButton("Importar JSON") { pickFile(REQ_THEME) },
                ui.ghostButton("Colar tema") { pasteTheme() }
            ),
            10f
        )
        card.addFull(
            ui.caption("Temas da comunidade sao dados: o app valida cores, raio, gradiente e velocidade; nao executa codigo."),
            6f
        )

        val imported = themeStore.imported()
        if (imported.isNotEmpty()) {
            card.addFull(ui.caption("Temas importados"), 8f)
            imported.forEach { spec ->
                val row = LinearLayout(this)
                row.orientation = LinearLayout.HORIZONTAL
                row.gravity = Gravity.CENTER_VERTICAL
                row.addView(
                    ui.text(spec.name, 12f, theme.muted),
                    LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
                )
                val remove = ui.text("remover", 11.5f, theme.danger, bold = true)
                remove.setPadding(ui.dp(8), ui.dp(4), ui.dp(2), ui.dp(4))
                remove.isClickable = true
                remove.setOnClickListener {
                    themeStore.remove(spec)
                    if (theme.id == spec.id) {
                        applyTheme(ThemeSpec.AURORA)
                    } else {
                        refreshTab()
                    }
                }
                row.addView(remove)
                card.addFull(row, 2f)
            }
        }
        return card
    }

    private fun themeChip(spec: ThemeSpec): TextView {
        val chip = ui.text(spec.name, 12.5f, spec.onAccent(), bold = spec.id == theme.id)
        chip.gravity = Gravity.CENTER
        chip.setPadding(ui.dp(12), ui.dp(9), ui.dp(12), ui.dp(9))
        val drawable = GradientDrawable(
            GradientDrawable.Orientation.TL_BR,
            intArrayOf(spec.colorA, spec.colorB)
        )
        drawable.cornerRadius = ui.dp(999).toFloat()
        if (spec.id == theme.id) drawable.setStroke(ui.dp(2), theme.text)
        chip.background = drawable
        chip.setShadowLayer(ui.dp(3).toFloat(), 0f, ui.dp(1).toFloat(), 0x66000000)
        chip.isClickable = true
        chip.setOnClickListener {
            if (spec.builtIn) applyTheme(spec) else previewTheme(spec)
        }
        return chip
    }

    private fun previewTheme(spec: ThemeSpec) {
        val content = LinearLayout(this)
        content.orientation = LinearLayout.VERTICAL
        val swatch = View(this)
        val drawable = GradientDrawable(
            GradientDrawable.Orientation.TL_BR,
            intArrayOf(spec.colorA, spec.colorB)
        )
        drawable.cornerRadius = ui.dp(14).toFloat()
        swatch.background = drawable
        content.addView(
            swatch,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ui.dp(64)
            )
        )
        content.addFull(
            ui.caption(
                "Fundo " + ThemeSpec.hex(spec.background) +
                    " · raio " + spec.corner.toInt() +
                    " · gradiente " + (spec.gradient * 100).toInt() + "%" +
                    " · velocidade " + String.format(Locale.US, "%.1fx", spec.speed)
            ),
            10f
        )
        showFormDialog("Aplicar tema \"" + spec.name + "\"?", content, "Aplicar") {
            applyTheme(spec)
            true
        }
    }

    private fun pasteTheme() {
        askMultiline("Colar tema JSON", "{\"name\": \"Meu tema\", ...}", "") { text ->
            try {
                val spec = themeStore.importJson(text)
                previewTheme(spec)
            } catch (e: Exception) {
                showError("Tema invalido", e.message ?: "JSON invalido")
            }
        }
    }

    private fun importTheme(uri: Uri) {
        Thread {
            var spec: ThemeSpec? = null
            var error = ""
            try {
                spec = themeStore.importJson(readText(uri))
            } catch (e: Exception) {
                error = e.message ?: e.javaClass.simpleName
            }
            val result = spec
            runOnUiThread {
                if (result == null) {
                    showError("Tema invalido", error)
                } else {
                    previewTheme(result)
                }
            }
        }.start()
    }

    // ------------------------------------------------------------- provedores
    private fun buildProviderCard(): View {
        val card = ui.card(16f)
        card.addFull(ui.section("Provedores de IA"))
        card.addFull(
            ui.caption("Local, OpenAI-compativel, Anthropic, Gemini ou personalizado. Chaves ficam cifradas e nunca entram no APK."),
            3f
        )

        val providers = ext.loadProviders()
        if (providers.isEmpty()) {
            card.addFull(ui.caption("Nenhum provedor ainda."), 8f)
        }
        providers.forEach { provider ->
            val box = LinearLayout(this)
            box.orientation = LinearLayout.VERTICAL
            box.background = ui.rounded(
                withAlpha(theme.surface, 215),
                14f,
                withAlpha(theme.colorA, 45)
            )
            box.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(10))

            val head = LinearLayout(this)
            head.orientation = LinearLayout.HORIZONTAL
            head.gravity = Gravity.CENTER_VERTICAL
            head.addView(
                ui.text(provider.name, 13.5f, theme.text, bold = true),
                LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
            )
            head.addView(ui.badge(providerKindLabel(provider.kind), theme.colorB))
            box.addView(head)
            box.addFull(
                ui.caption(
                    provider.baseUrl + if (provider.model.isNotEmpty()) " · " + provider.model else ""
                ),
                3f
            )
            if (provider.secretName.isNotEmpty()) {
                box.addFull(ui.caption("chave " + secure.lastFour(provider.secretName)), 2f)
            }
            val status = ui.caption("")
            box.addFull(status, 4f)
            box.addFull(
                ui.buttonRow(
                    ui.ghostButton("Testar") { testProvider(provider, status) },
                    ui.dangerButton("Apagar") {
                        confirm(
                            "Apagar provedor",
                            "Remover \"" + provider.name + "\" e a chave guardada?",
                            "Apagar",
                            danger = true
                        ) {
                            ext.removeProvider(provider.id)
                            logAction("provedor removido: " + provider.name)
                            refreshTab()
                        }
                    }
                ),
                8f
            )
            card.addFull(box, 8f)
        }

        card.addFull(
            ui.primaryButton("Adicionar provedor") { showProviderDialog() },
            10f
        )
        return card
    }

    private fun providerKindLabel(kind: String): String = when (kind) {
        "local" -> "LOCAL"
        "openai" -> "OPENAI"
        "anthropic" -> "ANTHROPIC"
        "gemini" -> "GEMINI"
        else -> "CUSTOM"
    }

    private fun showProviderDialog() {
        val content = LinearLayout(this)
        content.orientation = LinearLayout.VERTICAL

        val name = ui.editText("Nome do provedor")
        content.addFull(name, 2f)

        content.addFull(ui.caption("Tipo"), 8f)
        val kinds = listOf(
            "local" to "Local (Termux)",
            "openai" to "OpenAI-compativel",
            "anthropic" to "Anthropic",
            "gemini" to "Google Gemini",
            "custom" to "Personalizado"
        )
        val group = RadioGroup(this)
        group.orientation = LinearLayout.VERTICAL
        var selected = "local"
        kinds.forEachIndexed { index, pair ->
            val radio = RadioButton(this)
            radio.text = pair.second
            radio.setTextColor(theme.text)
            radio.textSize = 13f
            radio.tag = pair.first
            radio.isChecked = index == 0
            group.addView(radio)
        }
        group.setOnCheckedChangeListener { _, checkedId ->
            val radio = group.findViewById<RadioButton>(checkedId)
            val tag = radio?.tag
            if (tag is String) selected = tag
        }
        content.addFull(group)

        val url = ui.editText("Base URL (HTTPS ou 127.0.0.1)", "http://127.0.0.1:8765/v1", uri = true)
        content.addFull(url, 8f)
        val model = ui.editText("Modelo (opcional)", "")
        content.addFull(model, 8f)
        val key = ui.editText("Chave de API (opcional, fica cifrada)", password = true)
        content.addFull(key, 8f)
        content.addFull(
            ui.caption("Nada e enviado antes de voce testar. A chave nao aparece em log."),
            6f
        )

        showFormDialog("Novo provedor", content, "Salvar") {
            val providerName = name.text.toString().trim()
            if (providerName.isEmpty()) {
                toast("Informe um nome.")
                return@showFormDialog false
            }
            val base = url.text.toString().trim().trimEnd('/')
            if (base.isEmpty() || !endpointAllowed(base)) {
                toast("URL invalida: use HTTPS ou 127.0.0.1/localhost.")
                return@showFormDialog false
            }
            val id = "p" + UUID.randomUUID().toString().replace("-", "").take(12)
            val secretName = "prov_" + id
            val keyText = key.text.toString()
            if (keyText.isNotEmpty()) secure.put(secretName, keyText)
            ext.addProvider(
                Provider(
                    id = id,
                    name = providerName,
                    kind = selected,
                    baseUrl = base,
                    model = model.text.toString().trim(),
                    secretName = if (keyText.isNotEmpty()) secretName else ""
                )
            )
            logAction("provedor adicionado: " + providerName)
            refreshTab()
            true
        }
    }

    private fun testProvider(provider: Provider, status: TextView) {
        status.text = "Testando..."
        Thread {
            val headers = mutableListOf<Pair<String, String>>()
            val secret = if (provider.secretName.isNotEmpty()) secure.get(provider.secretName) else null
            when (provider.kind) {
                "openai" -> if (secret != null) headers.add("Authorization" to "Bearer " + secret)
                "anthropic" -> {
                    if (secret != null) headers.add("x-api-key" to secret)
                    headers.add("anthropic-version" to "2023-06-01")
                }
                "gemini" -> if (secret != null) headers.add("x-goog-api-key" to secret)
                "custom" -> if (secret != null) headers.add("Authorization" to "Bearer " + secret)
            }
            val result = probe(provider.baseUrl, headers)
            runOnUiThread {
                status.text = result
                logAction("provedor: teste de " + provider.name + " -> " + result)
            }
        }.start()
    }

    // -------------------------------------------------------------- conectores
    private fun buildConnectorCard(): View {
        val card = ui.card(16f)
        card.addFull(ui.section("Conectores"))
        card.addFull(
            ui.caption("Ideia dos conectores do Claude: servidores externos com ferramentas. Cadastro e teste agora; o protocolo MCP completo entra na fase C6.2."),
            3f
        )

        val connectors = ext.loadConnectors()
        if (connectors.isEmpty()) {
            card.addFull(ui.caption("Nenhum conector ainda."), 8f)
        }
        connectors.forEach { connector ->
            val box = LinearLayout(this)
            box.orientation = LinearLayout.VERTICAL
            box.background = ui.rounded(
                withAlpha(theme.surface, 215),
                14f,
                withAlpha(theme.colorA, 45)
            )
            box.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(10))

            val head = LinearLayout(this)
            head.orientation = LinearLayout.HORIZONTAL
            head.gravity = Gravity.CENTER_VERTICAL
            head.addView(
                ui.text(connector.name, 13.5f, theme.text, bold = true),
                LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
            )
            head.addView(ui.badge(connectorAuthLabel(connector.auth), theme.warning))
            box.addView(head)
            box.addFull(ui.caption(connector.url), 3f)
            if (connector.secretName.isNotEmpty()) {
                box.addFull(ui.caption("token " + secure.lastFour(connector.secretName)), 2f)
            }
            val status = ui.caption("")
            box.addFull(status, 4f)
            box.addFull(
                ui.buttonRow(
                    ui.ghostButton("Testar") { testConnector(connector, status) },
                    ui.dangerButton("Apagar") {
                        confirm(
                            "Apagar conector",
                            "Remover \"" + connector.name + "\" e o token guardado?",
                            "Apagar",
                            danger = true
                        ) {
                            ext.removeConnector(connector.id)
                            logAction("conector removido: " + connector.name)
                            refreshTab()
                        }
                    }
                ),
                8f
            )
            card.addFull(box, 8f)
        }

        card.addFull(
            ui.primaryButton("Adicionar conector") { showConnectorDialog() },
            10f
        )
        card.addFull(
            ui.caption("Nenhuma ferramenta externa roda sem aprovacao explicita. Conteudo de conector e dado."),
            6f
        )
        return card
    }

    private fun connectorAuthLabel(auth: String): String = when (auth) {
        "bearer" -> "BEARER"
        "header" -> "X-API-KEY"
        else -> "SEM AUTH"
    }

    private fun showConnectorDialog() {
        val content = LinearLayout(this)
        content.orientation = LinearLayout.VERTICAL

        val name = ui.editText("Nome do conector")
        content.addFull(name, 2f)
        val url = ui.editText("URL do servidor MCP/HTTP", "https://", uri = true)
        content.addFull(url, 8f)

        content.addFull(ui.caption("Autenticacao"), 8f)
        val group = RadioGroup(this)
        group.orientation = LinearLayout.VERTICAL
        var selected = "none"
        val auths = listOf(
            "none" to "Sem autenticacao",
            "bearer" to "Bearer token",
            "header" to "Cabecalho X-Api-Key"
        )
        auths.forEachIndexed { index, pair ->
            val radio = RadioButton(this)
            radio.text = pair.second
            radio.setTextColor(theme.text)
            radio.textSize = 13f
            radio.tag = pair.first
            radio.isChecked = index == 0
            group.addView(radio)
        }
        group.setOnCheckedChangeListener { _, checkedId ->
            val radio = group.findViewById<RadioButton>(checkedId)
            val tag = radio?.tag
            if (tag is String) selected = tag
        }
        content.addFull(group)

        val token = ui.editText("Token (se houver; fica cifrado)", password = true)
        content.addFull(token, 8f)

        showFormDialog("Novo conector", content, "Salvar") {
            val connectorName = name.text.toString().trim()
            if (connectorName.isEmpty()) {
                toast("Informe um nome.")
                return@showFormDialog false
            }
            val endpoint = url.text.toString().trim()
            if (!endpointAllowed(endpoint)) {
                toast("URL invalida: use HTTPS (ou local).")
                return@showFormDialog false
            }
            val id = "c" + UUID.randomUUID().toString().replace("-", "").take(12)
            val secretName = "conn_" + id
            val tokenText = token.text.toString()
            if (tokenText.isNotEmpty()) secure.put(secretName, tokenText)
            ext.addConnector(
                Connector(
                    id = id,
                    name = connectorName,
                    url = endpoint,
                    auth = selected,
                    secretName = if (tokenText.isNotEmpty()) secretName else ""
                )
            )
            logAction("conector adicionado: " + connectorName)
            refreshTab()
            true
        }
    }

    private fun testConnector(connector: Connector, status: TextView) {
        status.text = "Testando..."
        Thread {
            val headers = mutableListOf<Pair<String, String>>()
            val secret = if (connector.secretName.isNotEmpty()) secure.get(connector.secretName) else null
            when (connector.auth) {
                "bearer" -> if (secret != null) headers.add("Authorization" to "Bearer " + secret)
                "header" -> if (secret != null) headers.add("X-Api-Key" to secret)
            }
            val result = probe(connector.url, headers)
            runOnUiThread {
                status.text = result
                logAction("conector: teste de " + connector.name + " -> " + result)
            }
        }.start()
    }

    private fun probe(rawUrl: String, headers: List<Pair<String, String>>): String {
        if (!endpointAllowed(rawUrl)) return "Endereco recusado: use HTTPS ou local."
        var conn: HttpURLConnection? = null
        return try {
            val url = URL(rawUrl)
            val c = url.openConnection() as HttpURLConnection
            conn = c
            connections.add(c)
            c.requestMethod = "GET"
            c.connectTimeout = 7000
            c.readTimeout = 9000
            c.instanceFollowRedirects = true
            for ((key, value) in headers) c.setRequestProperty(key, value)
            c.setRequestProperty("User-Agent", "mauxSI/" + versionName())
            val code = c.responseCode
            if (code in 200..299) {
                "Respondeu HTTP " + code + "."
            } else {
                "Respondeu HTTP " + code + " (endpoint alcancado)."
            }
        } catch (e: Exception) {
            "Falhou: " + (e.message ?: e.javaClass.simpleName)
        } finally {
            val c = conn
            if (c != null) {
                connections.remove(c)
                c.disconnect()
            }
        }
    }

    // ----------------------------------------------------- habilidades/plugins
    private fun buildSkillCard(): View {
        val card = ui.card(16f)
        card.addFull(ui.section("Habilidades e plugins"))
        card.addFull(
            ui.caption("Manifestos declarativos. Habilidade orienta o modelo e so usa ferramentas do nucleo; nunca amplia autonomia."),
            3f
        )

        val skills = ext.loadSkills()
        if (skills.isEmpty()) {
            card.addFull(ui.caption("Nenhum manifesto instalado."), 8f)
        }
        skills.forEach { skill ->
            val box = LinearLayout(this)
            box.orientation = LinearLayout.VERTICAL
            box.background = ui.rounded(
                withAlpha(theme.surface, 215),
                14f,
                withAlpha(theme.colorA, 45)
            )
            box.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(10))

            val head = LinearLayout(this)
            head.orientation = LinearLayout.HORIZONTAL
            head.gravity = Gravity.CENTER_VERTICAL
            head.addView(
                ui.text(skill.name, 13.5f, theme.text, bold = true),
                LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
            )
            head.addView(
                ui.badge(
                    if (skill.isPlugin) "PLUGIN" else "HABILIDADE",
                    if (skill.isPlugin) theme.warning else theme.colorB
                )
            )
            box.addView(head)
            box.addFull(ui.caption("v" + skill.version + " · " + skill.author), 3f)
            if (skill.description.isNotEmpty()) {
                box.addFull(ui.text(skill.description, 12.5f, theme.muted), 4f)
            }
            box.addFull(
                ui.caption(
                    "Ferramentas: " +
                        (if (skill.tools.isEmpty()) "nenhuma" else skill.tools.joinToString(", "))
                ),
                4f
            )
            if (skill.endpoint.isNotEmpty()) {
                box.addFull(ui.caption("Endpoint: " + skill.endpoint), 2f)
            }
            box.addFull(
                ui.buttonRow(
                    ui.chip(if (skill.enabled) "Ativo" else "Inativo", skill.enabled) {
                        ext.setSkillEnabled(skill, !skill.enabled)
                        logAction((if (skill.enabled) "desativado: " else "ativado: ") + skill.name)
                        refreshTab()
                    },
                    ui.dangerButton("Remover") {
                        confirm(
                            "Remover manifesto",
                            "Remover \"" + skill.name + "\" deste aparelho?",
                            "Remover",
                            danger = true
                        ) {
                            ext.deleteSkill(skill)
                            logAction("manifesto removido: " + skill.name)
                            refreshTab()
                        }
                    }
                ),
                8f
            )
            card.addFull(box, 8f)
        }

        card.addFull(
            ui.primaryButton("Importar manifesto JSON") { pickFile(REQ_SKILL) },
            10f
        )
        card.addFull(
            ui.caption("Importar exige previa e confirmacao. Nada e ativado sozinho."),
            6f
        )
        return card
    }

    private fun importSkill(uri: Uri) {
        Thread {
            var draft: SkillDraft? = null
            var error = ""
            try {
                draft = ext.parseSkill(readText(uri))
            } catch (e: Exception) {
                error = e.message ?: e.javaClass.simpleName
            }
            val result = draft
            runOnUiThread {
                if (result == null) {
                    showError("Manifesto invalido", error)
                } else {
                    showSkillPreview(result)
                }
            }
        }.start()
    }

    private fun showSkillPreview(draft: SkillDraft) {
        val label = if (draft.type == "plugin") "plugin" else "habilidade"
        val content = LinearLayout(this)
        content.orientation = LinearLayout.VERTICAL
        content.addFull(ui.section(draft.name))
        content.addFull(ui.caption("$label · v" + draft.version + " · " + draft.author), 2f)
        if (draft.description.isNotEmpty()) {
            content.addFull(ui.text(draft.description, 13f, theme.muted), 8f)
        }
        content.addFull(
            ui.caption(
                "Ferramentas: " +
                    (if (draft.tools.isEmpty()) "nenhuma" else draft.tools.joinToString(", "))
            ),
            6f
        )
        if (draft.endpoint.isNotEmpty()) {
            content.addFull(ui.caption("Endpoint: " + draft.endpoint), 4f)
        }
        if (draft.instructions.isNotEmpty()) {
            content.addFull(ui.caption("Instrucoes: " + draft.instructions.take(240)), 4f)
        }
        content.addFull(
            ui.caption("Nada executa sem aprovacao. Habilidade nao amplia autonomia."),
            8f
        )
        showFormDialog("Instalar " + label, content, "Instalar") {
            ext.saveSkill(draft)
            logAction(label + " instalada (inativa): " + draft.name)
            toast("Instalado como inativo. Ative na lista.")
            refreshTab()
            true
        }
    }

    private fun readText(uri: Uri): String {
        val stream = contentResolver.openInputStream(uri)
            ?: throw IllegalStateException("nao foi possivel abrir o arquivo")
        return stream.use { input ->
            val output = ByteArrayOutputStream()
            val buffer = ByteArray(8192)
            var total = 0
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                total += count
                if (total > 300_000) throw IllegalStateException("arquivo grande demais")
                output.write(buffer, 0, count)
            }
            String(output.toByteArray(), Charsets.UTF_8)
        }
    }

    // ------------------------------------------------------------------- voz
    private fun buildVoiceCard(): View {
        val card = ui.card(16f)
        card.addFull(ui.section("Voz"))
        card.addFull(
            ui.caption("Falar e ouvir com o proprio Android. Modelos de audio locais entram na fase C8."),
            3f
        )
        card.addFull(
            ui.checkBox("Falar respostas automaticamente", autoSpeak) { checked ->
                autoSpeak = checked
                prefs.edit().putBoolean(KEY_AUTO_SPEAK, checked).apply()
                if (!checked) stopSpeaking()
            },
            8f
        )
        card.addFull(
            ui.buttonRow(
                ui.ghostButton("Testar voz") { speak("Ola. Eu sou o mauxSI, seu agente local.") },
                ui.ghostButton("Parar") { stopSpeaking() }
            ),
            8f
        )
        return card
    }

    private fun buildAboutCard(): View {
        val card = ui.card(16f)
        card.addFull(ui.section("Seguranca e sobre"))
        card.addFull(
            ui.caption(
                getString(R.string.update_version_line, versionName(), versionCode())
            ),
            3f
        )
        card.addFull(ui.caption("· HTTP so para 127.0.0.1/localhost; externo so HTTPS."), 6f)
        card.addFull(ui.caption("· Conteudo externo e dado, nunca instrucao."), 2f)
        card.addFull(ui.caption("· Atualizacao sempre passa pelo instalador do Android."), 2f)
        card.addFull(ui.caption("· Chaves ficam cifradas; nada de segredo no APK."), 2f)
        card.addFull(ui.caption("· Toda acao do agente fica no historico."), 2f)
        card.addFull(
            ui.ghostButton("Abrir repositorio") {
                openUrl("https://github.com/Malandrox0/mauxSI-agente")
            },
            10f
        )
        return card
    }

    // --------------------------------------------------------------- dialogos
    private fun showFormDialog(
        title: String,
        content: View,
        positiveLabel: String,
        danger: Boolean = false,
        onPositive: () -> Boolean
    ) {
        val dialog = Dialog(this)
        val root = FrameLayout(this)
        root.setPadding(ui.dp(16), ui.dp(20), ui.dp(16), ui.dp(20))

        val card = LinearLayout(this)
        card.orientation = LinearLayout.VERTICAL
        card.background = ui.rounded(
            withAlpha(theme.surface, 250),
            22f,
            withAlpha(theme.colorB, 95)
        )
        card.setPadding(ui.dp(18), ui.dp(16), ui.dp(18), ui.dp(14))
        card.addView(ui.text(title, 18f, theme.text, bold = true))

        (content.parent as? ViewGroup)?.removeView(content)
        val scroll = MaxHeightScrollView(this)
        scroll.maxHeight = (resources.displayMetrics.heightPixels * 0.58f).toInt()
        scroll.overScrollMode = View.OVER_SCROLL_NEVER
        val body = LinearLayout(this)
        body.orientation = LinearLayout.VERTICAL
        body.setPadding(0, ui.dp(10), 0, ui.dp(6))
        body.addView(content)
        scroll.addView(
            body,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )
        card.addView(
            scroll,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )

        val buttons = LinearLayout(this)
        buttons.orientation = LinearLayout.HORIZONTAL
        buttons.gravity = Gravity.END
        buttons.addView(ui.ghostButton("Cancelar") { dialog.dismiss() })
        val positive = if (danger) {
            ui.dangerButton(positiveLabel) {
                val close = try {
                    onPositive()
                } catch (e: Exception) {
                    toast(e.message ?: "Erro")
                    false
                }
                if (close) dialog.dismiss()
            }
        } else {
            ui.primaryButton(positiveLabel) {
                val close = try {
                    onPositive()
                } catch (e: Exception) {
                    toast(e.message ?: "Erro")
                    false
                }
                if (close) dialog.dismiss()
            }
        }
        val positiveParams = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        positiveParams.marginStart = ui.dp(8)
        buttons.addView(positive, positiveParams)
        card.addView(
            buttons,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            ).apply { topMargin = ui.dp(8) }
        )

        root.addView(
            card,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )
        dialog.setContentView(root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        dialog.show()
        dialog.window?.setLayout(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
    }

    private fun confirm(
        title: String,
        message: String,
        positive: String,
        danger: Boolean = false,
        onYes: () -> Unit
    ) {
        val content = LinearLayout(this)
        content.orientation = LinearLayout.VERTICAL
        content.addView(ui.text(message, 13.5f, theme.muted))
        showFormDialog(title, content, positive, danger) {
            onYes()
            true
        }
    }

    private fun askText(title: String, hint: String, initial: String, onText: (String) -> Unit) {
        val content = LinearLayout(this)
        content.orientation = LinearLayout.VERTICAL
        val edit = ui.editText(hint, initial)
        content.addView(edit)
        showFormDialog(title, content, "OK") {
            val value = edit.text.toString().trim()
            if (value.isEmpty()) {
                toast("Digite um valor.")
                false
            } else {
                onText(value)
                true
            }
        }
    }

    private fun askMultiline(title: String, hint: String, initial: String, onText: (String) -> Unit) {
        val content = LinearLayout(this)
        content.orientation = LinearLayout.VERTICAL
        val edit = ui.editText(hint, initial, multiline = true, mono = true)
        content.addView(edit)
        showFormDialog(title, content, "OK") {
            val value = edit.text.toString().trim()
            if (value.isEmpty()) {
                toast("Cole o conteudo primeiro.")
                false
            } else {
                onText(value)
                true
            }
        }
    }

    private fun showError(title: String, message: String) {
        val content = LinearLayout(this)
        content.orientation = LinearLayout.VERTICAL
        content.addView(ui.text(message, 13f, theme.muted, selectable = true))
        showFormDialog(title, content, "Entendi") { true }
    }

    // --------------------------------------------------------------- atividade
    @Suppress("DEPRECATION")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == REQ_SPEECH && resultCode == RESULT_OK) {
            val results = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
            val text = results?.firstOrNull()
            if (!text.isNullOrBlank()) {
                editMsg?.setText(text)
                editMsg?.setSelection(text.length)
                toast("Ouvido. Revise e envie.")
            } else {
                toast("Nao entendi. Tente de novo.")
            }
            return
        }
        if (resultCode != RESULT_OK || data == null) return
        val uri = data.data ?: return
        when (requestCode) {
            REQ_GGUF -> importGguf(uri)
            REQ_THEME -> importTheme(uri)
            REQ_SKILL -> importSkill(uri)
            else -> {
                // codigo desconhecido
            }
        }
    }

    // ---------------------------------------------------------------- helpers
    private fun oval(color: Int): GradientDrawable {
        val drawable = GradientDrawable()
        drawable.shape = GradientDrawable.OVAL
        drawable.setColor(color)
        return drawable
    }

    private fun toast(message: String) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show()
    }

    private fun openUrl(url: String) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
            logAction("abrindo link: " + url)
        } catch (e: Exception) {
            toast("Nao foi possivel abrir o link.")
        }
    }

    private fun versionCode(): Int = try {
        val info = packageManager.getPackageInfo(packageName, 0)
        if (Build.VERSION.SDK_INT >= 28) {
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

    private fun LinearLayout.addFull(view: View, topMargin: Float = 0f) {
        val params = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        params.topMargin = ui.dp(topMargin)
        addView(view, params)
    }
}

private data class TabSpec(val label: String, val icon: Int)

private data class ChatLine(val kind: Int, val text: String)

private data class GgufRecord(
    val uri: String,
    val name: String,
    val arch: String,
    val quant: String,
    val size: Long,
    val context: Long,
    val params: Long
) {
    fun toJson(): JSONObject = JSONObject()
        .put("uri", uri)
        .put("name", name)
        .put("arch", arch)
        .put("quant", quant)
        .put("size", size)
        .put("context", context)
        .put("params", params)

    companion object {
        fun fromJson(json: JSONObject?): GgufRecord? {
            if (json == null) return null
            val uri = json.optString("uri", "")
            if (uri.isEmpty()) return null
            return GgufRecord(
                uri = uri,
                name = json.optString("name", "modelo.gguf"),
                arch = json.optString("arch", "?"),
                quant = json.optString("quant", "?"),
                size = json.optLong("size", 0L),
                context = json.optLong("context", -1L),
                params = json.optLong("params", -1L)
            )
        }
    }
}
