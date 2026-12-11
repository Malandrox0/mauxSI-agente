package ravi.maueve.mauxsi

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/**
 * Aba Extensoes: Skills | Plugins | Conectores + roteador + pasta do projeto.
 *
 * Desenho da pesquisa de 09/12/2026 (report.md) e da pagina de artefato
 * "skills-plugins-e-conectores-no-mauxsi": um hub com busca, segmentos por
 * tipo, instaladas (liga/desliga) e Descobrir (catalogo), detalhe com
 * permissoes e custo, conjunto padrao de vibecoding ligado e opcoes pro
 * em Mais (Ajustes).
 *
 * Regras que esta tela respeita (iguais as do Claude / Claude Code):
 * - ligar != instalar; desligar != desinstalar.
 * - leitura = sempre permitida quando ligada; escrita = pede aprovacao;
 *   apagar/publicar = pergunta sempre.
 * - instalar um item do catalogo (curado pelo app) honra o padrao do
 *   catalogo (ligado ou nao); importar um manifesto JSON externo instala
 *   sempre INATIVO (regra que ja existe em Mais).
 * - conectores nao tem liga/desliga no ExtensionStore: eles sao
 *   cadastrados e TESTADOS (handshake MCP real); nenhuma ferramenta roda
 *   sem aprovacao explicita.
 * - o custo "sempre ligado" (~100 tokens por descricao) e mostrado; a
 *   partir de 10 itens ativos o acesso a ferramentas vira On demand.
 *
 * Esta tela NAO chama metodos privados da MainActivity: tudo o que precisa
 * dela (atualizar a aba, toast, log, confirmar, listar arquivos do nucleo,
 * mover) chega pelo [ExtensionsCallbacks], que a MainActivity implementa
 * com os metodos que ja existem (refreshTab, toast, logAction, confirm,
 * callTool). O teste MCP roda aqui mesmo, com [McpClient] + [SecureStore].
 */
interface ExtensionsCallbacks {
    /** Recarrega a aba atual (MainActivity.refreshTab). */
    fun refresh()

    fun toast(message: String)

    fun log(message: String)

    /** Dialogo de confirmacao (MainActivity.confirm). */
    fun confirm(title: String, message: String, positive: String, danger: Boolean, onYes: () -> Unit)

    /** Lista os ARQUIVOS (nao pastas) dentro de [folder], via nucleo. */
    fun listProjectFiles(folder: String, onResult: (List<String>) -> Unit)

    /**
     * Move um arquivo para dentro de [toFolder] (pasta de categoria).
     * O nucleo cria a pasta se faltar e devolve um id de desfazer; o
     * movimento so acontece depois de o usuario aprovar o plano.
     */
    fun executeMove(from: String, toFolder: String, onDone: (ok: Boolean, error: String) -> Unit)
}

/** Manifesto JSON de um item do catalogo, no formato que o ExtensionStore valida. */
private fun manifestJson(item: ExtensionItem): String {
    val manifest = JSONObject()
        .put("type", if (item.kind == ExtensionKind.PLUGIN) "plugin" else "skill")
        .put("name", item.name)
        .put("version", item.version)
        .put("author", item.author)
        .put("description", item.description)
        .put("instructions", item.instructions)
        .put("tools", JSONArray(item.readTools + item.writeTools))
        .put("endpoint", item.url)
    return manifest.toString()
}

/**
 * Instala o conjunto padrao de vibecoding na primeira execucao apos a
 * atualizacao (so skills/plugins; conectores nao sao cadastrados sozinhos
 * porque precisam de URL/autenticacao do usuario). Chamado uma vez no
 * onCreate da MainActivity. Nunca derruba o app: cada item e isolado em
 * try/catch e a marcacao so acontece no fim.
 */
fun seedDefaultExtensions(context: Context, ext: ExtensionStore) {
    try {
        val prefs = context.getSharedPreferences("mauxsi", Context.MODE_PRIVATE)
        if (prefs.getBoolean("ext_seeded_v1", false)) return
        for (item in ExtensionsCatalog.defaultOn()) {
            if (item.kind == ExtensionKind.CONNECTOR) continue
            try {
                if (ext.loadSkills().any { it.name == item.name }) continue
                val record = ext.saveSkill(ext.parseSkill(manifestJson(item)))
                ext.setSkillEnabled(record, true)
            } catch (_: Exception) {
                // um item ruim nao bloqueia os outros nem o app
            }
        }
        prefs.edit().putBoolean("ext_seeded_v1", true).apply()
    } catch (_: Exception) {
        // seeding nunca derruba o app
    }
}

/**
 * Trecho do roteador para o system prompt do agente (Operar). Lista so os
 * papeis que o usuario configurou; vazio quando nada foi configurado.
 * Nunca afirma que um modelo de visao/voz esta carregado: o nucleo ainda
 * nao tem motor de inferencia GGUF (C3.4).
 */
fun routerPromptFragment(routerPrefs: RouterPrefs): String {
    val parts = ModelRole.values().mapNotNull { role ->
        routerPrefs.slotFor(role)?.let { role.label + "=" + it.modelFile }
    }
    if (parts.isEmpty()) return ""
    return "\n\nModelos por papel (escolha do usuario): " + parts.joinToString("; ") +
        ". Se o papel for visao ou voz e o modelo ainda nao estiver carregado no nucleo, diga isso em vez de inventar uma analise."
}

class ExtensionsTabView(
    private val activity: Activity,
    private val ui: Ui,
    private val theme: ThemeSpec,
    private val ext: ExtensionStore,
    private val routerPrefs: RouterPrefs,
    private val callbacks: ExtensionsCallbacks
) {

    // --- estado da tela (sobrevive a troca de aba; some ao fechar o app) ---
    private var kind = ExtensionKind.SKILL
    private var query = ""
    private var category = "Todas"
    private var detailId: String? = null
    private var mcpStatus: String = ""
    private var plan: List<ProjectOrganizer.PlannedMove>? = null
    private var planFolder: String = ""
    private var planStatus: String = ""

    private var listHost: LinearLayout? = null
    private var costLine: TextView? = null
    private var planHost: LinearLayout? = null
    /** Secao Avancado do WhatsApp fechada por padrao; sobrevive ao refresh. */
    private var whatsAppAdvanced = false

    private fun LinearLayout.addFull(view: View, topMargin: Float = 0f) {
        val params = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        params.topMargin = ui.dp(topMargin)
        addView(view, params)
    }

    private fun itemBox(): LinearLayout {
        val box = LinearLayout(activity)
        box.orientation = LinearLayout.VERTICAL
        box.background = ui.rounded(
            withAlpha(theme.surface, 215),
            14f,
            withAlpha(theme.colorA, 45)
        )
        box.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(10))
        return box
    }

    private fun headRow(title: String, vararg badges: Pair<String, Int>): LinearLayout {
        val head = LinearLayout(activity)
        head.orientation = LinearLayout.HORIZONTAL
        head.gravity = Gravity.CENTER_VERTICAL
        head.layoutParams = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        head.addView(
            ui.text(title, 13.5f, theme.text, bold = true),
            LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
        )
        badges.forEachIndexed { index, badge ->
            val view = ui.badge(badge.first, badge.second)
            val params = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
            if (index > 0) params.marginStart = ui.dp(6)
            head.addView(view, params)
        }
        return head
    }

    /** Linha de chips com rolagem horizontal (categorias e papeis). */
    private fun chipsRow(labels: List<String>, selected: String, onPick: (String) -> Unit): View {
        val row = LinearLayout(activity)
        row.orientation = LinearLayout.HORIZONTAL
        labels.forEachIndexed { index, label ->
            val chip = ui.chip(label, label == selected) { onPick(label) }
            val params = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
            if (index > 0) params.marginStart = ui.dp(6)
            row.addView(chip, params)
        }
        val scroller = HorizontalScrollView(activity)
        scroller.isHorizontalScrollBarEnabled = false
        scroller.overScrollMode = View.OVER_SCROLL_NEVER
        scroller.addView(row)
        return scroller
    }

    fun build(): View {
        val pair = ui.scrollPanel()
        val scroll = pair.first
        val column = pair.second

        column.addFull(ui.title("Extensões"))
        column.addFull(
            ui.caption("Skills, plugins e conectores: o que o agente sabe fazer e com o que ele fala. Ligar não é instalar; desligar não é desinstalar."),
            4f
        )
        column.addFull(ui.spacer(10))

        val search = ui.editText("Buscar skill, plugin ou conector...", query)
        search.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                query = s?.toString() ?: ""
                renderList()
            }
        })
        column.addFull(search, 4f)

        column.addFull(
            chipsRow(
                listOf("Skills", "Plugins", "Conectores"),
                when (kind) {
                    ExtensionKind.SKILL -> "Skills"
                    ExtensionKind.PLUGIN -> "Plugins"
                    ExtensionKind.CONNECTOR -> "Conectores"
                }
            ) { label ->
                kind = when (label) {
                    "Plugins" -> ExtensionKind.PLUGIN
                    "Conectores" -> ExtensionKind.CONNECTOR
                    else -> ExtensionKind.SKILL
                }
                category = "Todas"
                detailId = null
                // O chip de segmento faz parte da tela inteira: so renderList()
                // nao troca o destaque do chip. refresh() reconstroi a aba com o
                // segmento novo ja selecionado.
                renderList()
                callbacks.refresh()
            },
            10f
        )

        costLine = ui.caption("")
        column.addFull(costLine!!, 8f)

        val host = LinearLayout(activity)
        host.orientation = LinearLayout.VERTICAL
        column.addView(host)
        listHost = host
        renderList()

        column.addView(buildRouterCard())
        column.addView(buildProjectCard())
        column.addView(buildWhatsAppCard())

        val pro = ui.card(16f)
        pro.addFull(ui.section("Avançado"))
        pro.addFull(
            ui.caption("Opções pro — importar manifesto JSON, cadastrar conector por URL, temas e voz — continuam em Mais (Ajustes). O que está aqui é o uso do dia a dia; o que é configuração fina fica nos Ajustes."),
            3f
        )
        column.addView(pro)

        return scroll
    }

    // ------------------------------------------------------------- lista ---

    private fun installedSkill(name: String): SkillRecord? =
        ext.loadSkills().firstOrNull { it.name == name }

    private fun installedConnector(name: String): Connector? =
        ext.loadConnectors().firstOrNull { it.name == name }

    private fun renderList() {
        val host = listHost ?: return
        host.removeAllViews()

        val cats = chipsRow(ExtensionsCatalog.categories(kind), category) { picked ->
            category = picked
            renderList()
        }
        cats.layoutParams = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        host.addView(cats)

        val installed = ext.loadSkills()
        val active = installed.filter { it.enabled }
        val byName = ExtensionsCatalog.items.associateBy { it.name }
        val tokens = active.sumOf { byName[it.name]?.alwaysOnTokens ?: 100 }
        costLine?.text =
            "Instaladas: " + installed.size + " · Ativas: " + active.size +
                " · custo sempre ligado: ~" + tokens + " tokens" +
                " · acesso a ferramentas: " + ExtensionsCatalog.toolAccess(active.size)

        val detail = detailId?.let { id -> ExtensionsCatalog.items.firstOrNull { it.id == id } }
        if (detail != null) host.addView(buildDetailCard(detail))

        var shown = ExtensionsCatalog.search(query, kind)
        if (category != "Todas") shown = shown.filter { it.category == category }
        if (shown.isEmpty()) {
            host.addView(ui.fullWidth(ui.caption("Nada encontrado aqui. Tente outra busca ou outra categoria."), 10f))
            return
        }
        shown.forEach { item ->
            val box = itemBox()
            val trustColor = when (item.trust) {
                ExtensionTrust.BUILTIN -> theme.colorB
                ExtensionTrust.VERIFIED -> theme.colorB
                ExtensionTrust.COMMUNITY -> theme.warning
                ExtensionTrust.CUSTOM -> theme.warning
            }
            box.addView(
                headRow(
                    item.name,
                    item.kindLabel.uppercase() to theme.colorB,
                    item.trustLabel.uppercase() to trustColor
                )
            )
            box.addFull(ui.caption(item.category + " · v" + item.version + " · " + item.author), 3f)
            if (item.description.isNotEmpty()) {
                box.addFull(ui.text(item.description, 12.5f, theme.muted), 4f)
            }
            box.addFull(buildItemActions(item), 8f)
            val params = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
            params.topMargin = ui.dp(8)
            host.addView(box, params)
        }
    }

    private fun buildItemActions(item: ExtensionItem): View {
        val buttons = mutableListOf<View>()
        if (item.kind == ExtensionKind.CONNECTOR) {
            val installed = installedConnector(item.name)
            if (installed == null) {
                buttons.add(ui.primaryButton("Cadastrar") { installCatalogItem(item) })
            } else {
                buttons.add(ui.ghostButton("Testar MCP") { testMcp(installed) })
                buttons.add(ui.dangerButton("Remover") {
                    callbacks.confirm(
                        "Remover conector",
                        "Remover \"" + item.name + "\" deste aparelho?",
                        "Remover",
                        danger = true
                    ) {
                        ext.removeConnector(installed.id)
                        callbacks.log("conector removido: " + item.name)
                        callbacks.refresh()
                    }
                })
            }
        } else {
            val installed = installedSkill(item.name)
            if (installed == null) {
                val label = if (item.defaultOn) "Instalar e ativar" else "Instalar"
                buttons.add(ui.primaryButton(label) { installCatalogItem(item) })
            } else {
                buttons.add(ui.chip(if (installed.enabled) "Ativo" else "Inativo", installed.enabled) {
                    ext.setSkillEnabled(installed, !installed.enabled)
                    callbacks.log(
                        (if (installed.enabled) "desativado: " else "ativado: ") + item.name
                    )
                    callbacks.refresh()
                })
                buttons.add(ui.dangerButton("Remover") {
                    callbacks.confirm(
                        "Remover manifesto",
                        "Remover \"" + item.name + "\" deste aparelho?",
                        "Remover",
                        danger = true
                    ) {
                        ext.deleteSkill(installed)
                        callbacks.log("manifesto removido: " + item.name)
                        callbacks.refresh()
                    }
                })
            }
        }
        buttons.add(ui.ghostButton(if (detailId == item.id) "Fechar" else "Detalhes") {
            detailId = if (detailId == item.id) null else item.id
            mcpStatus = ""
            renderList()
        })
        return ui.buttonRow(*buttons.toTypedArray())
    }

    private fun buildDetailCard(item: ExtensionItem): View {
        val card = ui.card(16f)
        card.addFull(ui.section(item.name))
        card.addFull(
            ui.caption(item.kindLabel + " · " + item.trustLabel + " · v" + item.version + " · " + item.author),
            3f
        )
        if (item.description.isNotEmpty()) {
            card.addFull(ui.text(item.description, 13f, theme.muted), 6f)
        }
        if (item.triggers.isNotEmpty()) {
            card.addFull(ui.caption("Gatilhos: " + item.triggers.joinToString("; ")), 6f)
        }
        if (item.adds.isNotEmpty()) {
            card.addFull(ui.caption("Adiciona: " + item.adds.joinToString("; ")), 2f)
        }
        card.addFull(
            ui.caption(
                "Leitura (sempre permitida quando ligada): " +
                    (if (item.readTools.isEmpty()) "nenhuma" else item.readTools.joinToString(", "))
            ),
            6f
        )
        card.addFull(
            ui.caption(
                "Escrita (pede aprovação): " +
                    (if (item.writeTools.isEmpty()) "nenhuma" else item.writeTools.joinToString(", "))
            ),
            2f
        )
        card.addFull(ui.caption("Custo sempre ligado: ~" + item.alwaysOnTokens + " tokens."), 4f)
        if (item.runsCode) {
            card.addFull(
                ui.caption("Executa código de terceiros (hooks, MCP ou binário): revise antes de instalar.", theme.warning),
                4f
            )
        }
        if (item.kind == ExtensionKind.CONNECTOR) {
            card.addFull(
                ui.caption("Conectores não têm liga/desliga: cadastre, teste o MCP e nenhuma ferramenta roda sem aprovação. No Android o transporte é sempre Streamable HTTP (sem stdio)."),
                4f
            )
            if (item.url.isNotEmpty()) {
                card.addFull(ui.caption("URL: " + item.url), 2f)
            }
            if (mcpStatus.isNotEmpty()) {
                card.addFull(ui.text(mcpStatus, 12.5f, theme.text, selectable = true), 6f)
            }
        } else {
            val installed = installedSkill(item.name)
            card.addFull(
                ui.caption(
                    if (installed == null) "Não instalada."
                    else if (installed.enabled) "Instalada e ativa: as instruções entram no prompt do agente."
                    else "Instalada, mas inativa."
                ),
                4f
            )
        }
        card.addFull(
            ui.ghostButton("Fechar detalhes") {
                detailId = null
                mcpStatus = ""
                renderList()
            },
            8f
        )
        return card
    }

    private fun installCatalogItem(item: ExtensionItem) {
        try {
            if (item.kind == ExtensionKind.CONNECTOR) {
                if (item.url.isEmpty() || !endpointAllowed(item.url)) {
                    callbacks.toast("Este conector não tem URL válida.")
                    return
                }
                val id = "c" + UUID.randomUUID().toString().replace("-", "").take(12)
                ext.addConnector(
                    Connector(id = id, name = item.name, url = item.url, auth = "none", secretName = "")
                )
                callbacks.log("conector cadastrado: " + item.name)
                callbacks.toast("Conector cadastrado. Teste a conexão antes de usar.")
                callbacks.refresh()
                return
            }
            val record = ext.saveSkill(ext.parseSkill(manifestJson(item)))
            ext.setSkillEnabled(record, item.defaultOn)
            callbacks.log(
                "extensão instalada: " + item.name +
                    (if (item.defaultOn) " (ativa)" else " (inativa)")
            )
            callbacks.toast(
                if (item.defaultOn) "Instalado e ativo." else "Instalado como inativo. Ative na lista."
            )
            callbacks.refresh()
        } catch (e: Exception) {
            callbacks.toast(e.message ?: "Não foi possível instalar.")
        }
    }

    /** Teste MCP real: initialize → tools/list, numa thread, com o token guardado se houver. */
    private fun testMcp(connector: Connector) {
        mcpStatus = "Testando MCP..."
        renderList()
        Thread {
            val headers = mutableMapOf<String, String>()
            val secret = try {
                if (connector.secretName.isNotEmpty()) SecureStore(activity).get(connector.secretName) else null
            } catch (_: Exception) {
                null
            }
            if (secret != null) {
                when (connector.auth) {
                    "bearer" -> headers["Authorization"] = "Bearer " + secret
                    "header" -> headers["X-Api-Key"] = secret
                }
            }
            val client = McpClient(connector.url, headers)
            val result = try {
                val connected = client.connect()
                if (!connected.ok) {
                    "Falhou: " + connected.error
                } else {
                    val (listed, tools) = client.listTools()
                    if (!listed.ok) {
                        "Conectou, mas tools/list falhou: " + listed.error
                    } else {
                        "MCP OK: " + tools.size + " ferramenta(s)" +
                            (if (tools.isEmpty()) "." else ": " + tools.take(5).joinToString(", ") { it.name })
                    }
                }
            } catch (e: Exception) {
                "Falhou: " + (e.message ?: "erro desconhecido")
            }
            activity.runOnUiThread {
                mcpStatus = result
                callbacks.log("conector MCP: teste de " + connector.name + " -> " + result)
                detailId = ExtensionsCatalog.items.firstOrNull { it.name == connector.name }?.id ?: detailId
                renderList()
            }
        }.start()
    }

    // ------------------------------------------------------------ roteador ---

    private fun buildRouterCard(): View {
        val card = ui.card(16f)
        card.addFull(ui.section("Roteador multi-modelo"))
        card.addFull(
            ui.caption("Um modelo para cada papel: visão vê o print e traz o relatório, texto analisa e continua o trabalho, voz fala e ouve. A troca real de modelo GGUF ainda depende do motor de inferência (C3.4); aqui você registra qual modelo vai em cada papel."),
            3f
        )

        val active = routerPrefs.activeRole()
        val roles = LinearLayout(activity)
        roles.orientation = LinearLayout.HORIZONTAL
        ModelRole.values().forEachIndexed { index, role ->
            val chip = ui.chip(role.label, role == active) {
                routerPrefs.setActiveRole(role)
                callbacks.refresh()
            }
            val params = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
            if (index > 0) params.marginStart = ui.dp(6)
            roles.addView(chip, params)
        }
        card.addFull(roles, 8f)

        val slot = routerPrefs.slotFor(active)
        card.addFull(ui.labelValue("Papel ativo", active.label), 6f)
        card.addFull(
            ui.caption("Modelo: " + (slot?.modelFile ?: "não configurado")),
            2f
        )
        val modelField = ui.editText("Nome do arquivo GGUF", slot?.modelFile ?: "", mono = true)
        card.addFull(modelField, 8f)
        card.addFull(
            ui.primaryButton("Salvar modelo deste papel") {
                val file = modelField.text.toString().trim()
                if (file.isEmpty()) {
                    callbacks.toast("Informe o nome do arquivo GGUF.")
                    return@primaryButton
                }
                routerPrefs.setSlot(RouterSlot(active, file, file, active.label.lowercase(), true))
                callbacks.log("roteador: " + active.label + " = " + file)
                callbacks.toast("Modelo de " + active.label + " salvo.")
                callbacks.refresh()
            },
            8f
        )

        val testField = ui.editText("Testar sugestão de papel: ex.: analise a imagem deste print", "")
        card.addFull(testField, 8f)
        card.addFull(
            ui.ghostButton("Sugerir papel") {
                val text = testField.text.toString()
                if (text.isBlank()) {
                    callbacks.toast("Escreva um pedido para testar.")
                    return@ghostButton
                }
                callbacks.toast("Papel sugerido: " + ModelRouter.suggestRole(text).label)
            },
            4f
        )
        card.addFull(
            ui.caption("No aparelho de teste (3,4 GB de RAM) o modelo local realista segue sendo o Qwen2.5-1.5B-Instruct Q4_K_M (~2 GB de RAM). Um GGUF de 32 GB não cabe; testar modelo grande é por conta do usuário (no máximo trava / o sistema mata o processo)."),
            8f
        )
        return card
    }

    // ------------------------------------------------------- pasta/projeto ---

    private fun buildProjectCard(): View {
        val card = ui.card(16f)
        card.addFull(ui.section("Pasta do projeto"))
        card.addFull(
            ui.caption("Escolha uma pasta: o app só tem acesso total dentro dela. Jogue arquivos soltos e peça para organizar; a IA separa em categorias (ex.: Família, por nome do arquivo ou metadados). Mover e renomear só com a sua confirmação."),
            3f
        )
        val folderField = ui.editText(
            "/storage/emulated/0/Projeto",
            routerPrefs.projectFolder() ?: "",
            mono = true,
            uri = true
        )
        card.addFull(folderField, 8f)
        card.addFull(
            ui.buttonRow(
                ui.primaryButton("Salvar pasta") {
                    val path = folderField.text.toString().trim()
                    if (path.isEmpty()) {
                        callbacks.toast("Informe a pasta do projeto.")
                        return@primaryButton
                    }
                    routerPrefs.setProjectFolder(path)
                    callbacks.log("pasta do projeto: " + path)
                    callbacks.toast("Pasta do projeto salva.")
                    callbacks.refresh()
                },
                ui.ghostButton("Gerar plano") {
                    generatePlan(folderField.text.toString().trim())
                }
            ),
            8f
        )
        val host = LinearLayout(activity)
        host.orientation = LinearLayout.VERTICAL
        card.addView(host)
        planHost = host
        renderPlan()
        return card
    }

    /**
     * Primeiro toque em Conectar: se o dono ainda nao foi definido, pergunta o
     * numero uma unica vez (a politica so responde direto no chat do dono) e
     * depois abre o WhatsApp. "Agora nao" segue sem numero; da para preencher
     * em Avancado.
     */
    private fun askOwnerThenConnect() {
        if (WhatsAppBridge.owner(activity).isNotBlank()) {
            startConnect()
            return
        }
        val box = LinearLayout(activity)
        box.orientation = LinearLayout.VERTICAL
        box.setPadding(ui.dp(20), ui.dp(6), ui.dp(20), 0)
        val field = EditText(activity)
        field.hint = "Ex.: 5511999999999"
        field.inputType = InputType.TYPE_CLASS_PHONE
        field.setSingleLine(true)
        box.addView(field)
        AlertDialog.Builder(activity)
            .setTitle("Qual e o seu numero no WhatsApp?")
            .setMessage(
                "O mauxSI responde direto so no chat do dono. Informe o numero com " +
                    "DDI e DDD. Pode pular e preencher depois em Avancado."
            )
            .setView(box)
            .setPositiveButton("Salvar e abrir") { _, _ ->
                val valor = field.text.toString().trim()
                if (valor.isNotEmpty()) WhatsAppBridge.setOwner(activity, valor)
                startConnect()
            }
            .setNegativeButton("Agora nao") { _, _ -> startConnect() }
            .show()
    }

    private fun startConnect() {
        val abriu = WhatsAppBridge.connect(activity)
        if (!abriu) {
            callbacks.toast("WhatsApp nao encontrado neste aparelho.")
        } else {
            callbacks.log("WhatsApp: conexao iniciada")
        }
        callbacks.refresh()
    }

    private fun buildWhatsAppCard(): View {
        val card = ui.card(16f)
        card.addFull(ui.section("WhatsApp"), 0f)

        val ligado = WhatsAppBridge.isEnabled(activity)
        val conectado = WhatsAppBridge.isConnected(activity)
        if (ligado) {
            val head = ui.row()
            head.addView(
                ui.chip(if (conectado) "Conectado" else "Conectado - falta 1 passo", conectado) {}
            )
            card.addFull(head, 6f)
            card.addFull(ui.labelValue("Transporte", WhatsAppBridge.modeLabel(activity)), 2f)
            val numero = WhatsAppBridge.connectionNumber(activity).trim()
            card.addFull(
                ui.labelValue(
                    "Numero do dono",
                    if (numero.isBlank()) "defina em Avancado" else numero
                ),
                2f
            )
            if (WhatsAppBridge.needsNotificationAccess(activity)) {
                card.addFull(
                    ui.caption(
                        "Falta liberar o Acesso a notificacoes. E por ele que o mini " +
                            "Mauricio ve a mensagem e responde no seu chat; sem isso o " +
                            "WhatsApp abre, mas o mauxSI nao recebe nada."
                    ),
                    8f
                )
                card.addFull(
                    ui.ghostButton("Permitir acesso as notificacoes") {
                        WhatsAppBridge.openNotificationSettings(activity)
                    },
                    4f
                )
            }
            card.addFull(
                ui.dangerButton("Desconectar") {
                    WhatsAppBridge.disconnect(activity)
                    callbacks.log("WhatsApp: desconectado")
                    callbacks.refresh()
                },
                10f
            )
        } else {
            card.addFull(
                ui.caption(
                    "Um toque: o mauxSI liga o conector, abre o WhatsApp e, quando voce " +
                        "volta, mostra Conectado com o seu numero. So o seu chat responde " +
                        "direto; terceiros viram rascunho para voce aprovar. O Acesso a " +
                        "notificacoes, quando o Android pedir, e o que deixa o mini " +
                        "Mauricio ver e responder - o app explica esse passo depois."
                ),
                3f
            )
            card.addFull(
                ui.primaryButton("Conectar WhatsApp") { askOwnerThenConnect() },
                10f
            )
        }

        card.addFull(
            ui.ghostButton(if (whatsAppAdvanced) "Avancado (fechar)" else "Avancado") {
                whatsAppAdvanced = !whatsAppAdvanced
                callbacks.refresh()
            },
            8f
        )

        if (whatsAppAdvanced) {
            card.addFull(ui.caption(WhatsAppBridge.statusLine(activity)), 6f)

            // --- transporte -------------------------------------------------
            card.addFull(ui.caption("Transporte", theme.text), 6f)
        val modes = ui.row()
        modes.addView(ui.chip("Notificacoes", WhatsAppBridge.mode(activity) == WhatsAppBridge.MODE_NOTIFICATIONS) {
            WhatsAppBridge.setMode(activity, WhatsAppBridge.MODE_NOTIFICATIONS)
            callbacks.log("WhatsApp: transporte Notificacoes")
            callbacks.refresh()
        })
        modes.addView(ui.chip("Cloud API", WhatsAppBridge.mode(activity) == WhatsAppBridge.MODE_CLOUD) {
            WhatsAppBridge.setMode(activity, WhatsAppBridge.MODE_CLOUD)
            if (WhatsAppBridge.isEnabled(activity)) WhatsAppWebhookServer.ensureStarted(activity)
            callbacks.log("WhatsApp: transporte Cloud API")
            callbacks.refresh()
        })
        modes.addView(ui.chip("Ponte Baileys", WhatsAppBridge.mode(activity) == WhatsAppBridge.MODE_BRIDGE) {
            WhatsAppBridge.setMode(activity, WhatsAppBridge.MODE_BRIDGE)
            callbacks.log("WhatsApp: transporte Ponte Baileys")
            callbacks.refresh()
        })
        card.addFull(modes, 6f)
        card.addFull(
            ui.caption(
                when (WhatsAppBridge.mode(activity)) {
                    WhatsAppBridge.MODE_CLOUD -> "Cloud API oficial da Meta: o webhook recebe mensagens e reacoes, e o envio usa a Graph API. Precisa de tunel HTTPS para a porta 8767."
                    WhatsAppBridge.MODE_BRIDGE -> "Ponte Baileys no PC: pareia pelo QR code e conversa pelo protocolo do WhatsApp Web. A ponte roda em 127.0.0.1 (ou via USB) e usa um token."
                    else -> "Notificacoes do Android: o sistema entrega a notificacao do WhatsApp e o mauxSI responde pelo botao Responder. E por isso que este transporte pede o Acesso a notificacoes; sem ele nada e lido nem respondido."
                }
            ),
            4f
        )

        // --- identidade e regras ---------------------------------------
        card.addFull(ui.caption("Dono e regras", theme.text), 8f)
        val ownerField = ui.editText(
            "Seu numero no WhatsApp (ex.: 5511999999999) ou titulo exato do seu chat",
            WhatsAppBridge.owner(activity)
        )
        card.addFull(ownerField, 6f)
        val chatField = ui.editText(
            "Chat com resposta direta (titulo exato ou numero; vazio = so o dono)",
            WhatsAppBridge.chatFilter(activity)
        )
        card.addFull(chatField, 4f)
        val prefixField = ui.editText("Prefixo das ordens", WhatsAppBridge.prefix(activity), mono = true)
        card.addFull(prefixField, 4f)
        card.addFull(
            ui.checkBox("Ligar conector do WhatsApp", WhatsAppBridge.isEnabled(activity)) { on ->
                WhatsAppBridge.setEnabled(activity, on)
                if (on && WhatsAppBridge.mode(activity) == WhatsAppBridge.MODE_CLOUD) {
                    WhatsAppWebhookServer.ensureStarted(activity)
                }
                if (!on) WhatsAppWebhookServer.stop()
                callbacks.log("WhatsApp: " + (if (on) "ligado" else "desligado"))
                callbacks.refresh()
            },
            8f
        )
        card.addFull(
            ui.checkBox("Enviar as respostas pelo transporte escolhido", WhatsAppBridge.replyEnabled(activity)) { on ->
                WhatsAppBridge.setReplyEnabled(activity, on)
                callbacks.refresh()
            },
            2f
        )
        card.addFull(
            ui.checkBox("Reagir sozinho (coracao, risada, joinha) quando fizer sentido", WhatsAppBridge.autoReaction(activity)) { on ->
                WhatsAppBridge.setAutoReaction(activity, on)
                callbacks.refresh()
            },
            2f
        )
        card.addFull(
            ui.buttonRow(
                ui.primaryButton("Salvar") {
                    WhatsAppBridge.setOwner(activity, ownerField.text.toString())
                    WhatsAppBridge.setChatFilter(activity, chatField.text.toString())
                    WhatsAppBridge.setPrefix(activity, prefixField.text.toString())
                    callbacks.toast("Regras do WhatsApp salvas.")
                    callbacks.log("WhatsApp: dono, chat e prefixo atualizados")
                    callbacks.refresh()
                },
                ui.ghostButton("Acesso a notificacoes") {
                    WhatsAppBridge.openNotificationSettings(activity)
                }
            ),
            8f
        )

        // --- Cloud API --------------------------------------------------
        if (WhatsAppBridge.mode(activity) == WhatsAppBridge.MODE_CLOUD) {
            val cloud = WaCloudConfigStore.load(activity)
            card.addFull(ui.caption("Cloud API (Meta)", theme.text), 10f)
            val phoneField = ui.editText("ID do numero (phone number ID)", cloud.phoneNumberId)
            card.addFull(phoneField, 6f)
            val versionField = ui.editText("Versao da Graph API", cloud.version, mono = true)
            card.addFull(versionField, 4f)
            val tokenField = ui.editText(
                if (cloud.token.isBlank()) "Token permanente da Cloud API" else "Token configurado (vazio mantem)",
                "", password = true
            )
            card.addFull(tokenField, 4f)
            val verifyField = ui.editText("Verify token (voce inventa e cola no painel da Meta)", cloud.verifyToken, mono = true)
            card.addFull(verifyField, 4f)
            val secretField = ui.editText(
                if (cloud.appSecret.isBlank()) "App secret (assinatura do webhook)" else "App secret configurado (vazio mantem)",
                "", password = true
            )
            card.addFull(secretField, 4f)
            val publicField = ui.editText(
                "URL publica do webhook (https://.../whatsapp/webhook)",
                cloud.publicUrl, uri = true
            )
            card.addFull(publicField, 4f)
            card.addFull(
                ui.buttonRow(
                    ui.primaryButton("Salvar Cloud") {
                        WaCloudConfigStore.save(
                            activity,
                            phoneField.text.toString(),
                            tokenField.text.toString().ifBlank { cloud.token },
                            verifyField.text.toString(),
                            secretField.text.toString().ifBlank { cloud.appSecret },
                            versionField.text.toString(),
                            publicField.text.toString()
                        )
                        callbacks.toast("Cloud API salva.")
                        callbacks.log("WhatsApp: Cloud API atualizada")
                        callbacks.refresh()
                    },
                    ui.ghostButton("Iniciar webhook") {
                        val ok = WhatsAppWebhookServer.ensureStarted(activity)
                        callbacks.toast(
                            if (ok) "Webhook local em 127.0.0.1:8767/whatsapp/webhook"
                            else "Webhook nao subiu: " + WhatsAppWebhookServer.lastError
                        )
                        callbacks.refresh()
                    }
                ),
                8f
            )
            card.addFull(
                ui.caption(
                    "Para a Meta alcancar o celular, rode um tunel HTTPS para http://127.0.0.1:8767 e cole a URL no painel. Ex.: cloudflared tunnel --url http://127.0.0.1:8767"
                ),
                4f
            )
        }

        // --- Ponte Baileys ---------------------------------------------
        if (WhatsAppBridge.mode(activity) == WhatsAppBridge.MODE_BRIDGE) {
            card.addFull(ui.caption("Ponte Baileys (PC)", theme.text), 10f)
            val urlField = ui.editText("URL da ponte (127.0.0.1)", WhatsAppBridge.bridgeUrl(activity), uri = true)
            card.addFull(urlField, 6f)
            val bridgeTokenField = ui.editText(
                if (WhatsAppBridge.bridgeToken(activity).isBlank()) "Token da ponte" else "Token configurado (vazio mantem)",
                "", password = true
            )
            card.addFull(bridgeTokenField, 4f)
            card.addFull(
                ui.buttonRow(
                    ui.primaryButton("Salvar ponte") {
                        WhatsAppBridge.setBridgeUrl(activity, urlField.text.toString())
                        val token = bridgeTokenField.text.toString()
                        if (token.isNotBlank()) WhatsAppBridge.setBridgeToken(activity, token)
                        callbacks.toast("Ponte salva.")
                        callbacks.refresh()
                    },
                    ui.ghostButton("Testar ponte") {
                        Thread {
                            val status = WaBridgeClient.status(activity)
                            activity.runOnUiThread { callbacks.toast(status.take(200)) }
                        }.start()
                    }
                ),
                8f
            )
            card.addFull(
                ui.caption("A ponte fica em services/whatsapp-bridge no repositorio. Rode `npm start` no PC, pareie o QR e copie o token do arquivo de configuracao."),
                4f
            )
        }

        // --- teste e foto ----------------------------------------------
        card.addFull(
            ui.buttonRow(
                ui.ghostButton("Testar conector") {
                    Thread {
                        val text = WhatsAppBridge.test(activity)
                        activity.runOnUiThread { callbacks.toast(text.take(220)) }
                    }.start()
                },
                ui.ghostButton("Salvar foto do perfil") {
                    Thread {
                        val caminho = WhatsAppMedia.saveProfilePhoto(activity)
                        activity.runOnUiThread {
                            callbacks.toast(
                                if (caminho == null) "Nao consegui salvar a foto."
                                else "Foto salva em $caminho"
                            )
                        }
                    }.start()
                }
            ),
            10f
        )
        if (WhatsAppBridge.mode(activity) != WhatsAppBridge.MODE_NOTIFICATIONS) {
            card.addFull(
                ui.ghostButton("Enviar teste para mim") {
                    Thread {
                        val r = WhatsAppBridge.sendOwnerTest(activity, "Teste do mauxSI no WhatsApp. Se chegou, o conector esta pronto.")
                        activity.runOnUiThread {
                            callbacks.toast(if (r.ok) "Teste enviado." else "Nao enviei: " + r.error)
                        }
                    }.start()
                },
                4f
            )
        }

        // --- rascunhos --------------------------------------------------
        val drafts = try { WaDraftStore.list(activity).take(6) } catch (_: Exception) { emptyList() }
        card.addFull(ui.caption("Rascunhos para terceiros (${drafts.size})", theme.text), 12f)
        if (drafts.isEmpty()) {
            card.addFull(
                ui.caption("Nenhum pendente. Quando alguem chamar o mauxSI, a resposta vira rascunho e espera sua aprovacao aqui."),
                4f
            )
        } else {
            drafts.forEach { draft ->
                card.addFull(
                    ui.caption("${draft.id} · ${draft.chatName}\n${draft.preview(200)}"),
                    4f
                )
                card.addFull(
                    ui.buttonRow(
                        ui.primaryButton("Aprovar ${draft.id}") {
                            Thread {
                                val r = WhatsAppBridge.approveDraft(activity, draft.id, true)
                                activity.runOnUiThread {
                                    callbacks.toast(if (r.ok) "Rascunho enviado." else "Nao enviei: " + r.error)
                                    callbacks.refresh()
                                }
                            }.start()
                        },
                        ui.dangerButton("Cancelar") {
                            WhatsAppBridge.cancelDraft(activity, draft.id)
                            callbacks.toast("Rascunho cancelado.")
                            callbacks.refresh()
                        }
                    ),
                    4f
                )
            }
        }
        card.addFull(
            ui.ghostButton("Atualizar rascunhos") {
                callbacks.refresh()
            },
            4f
        )
        card.addFull(
            ui.caption("Exemplos: \"mauxsi /status\", \"mauxsi /listar /storage/emulated/0/Download\", \"mauxsi resuma o relatorio.txt\", \"mauxsi /rascunho 5511999999999 oi, tudo bem?\", \"mauxsi /audio bom dia\". O prefixo so e dispensado no chat do dono."),
            8f
        )
        }
        return card
    }

    private fun generatePlan(folder: String) {
        if (folder.isEmpty()) {
            callbacks.toast("Informe a pasta do projeto primeiro.")
            return
        }
        plan = null
        planStatus = "Listando arquivos..."
        renderPlan()
        callbacks.listProjectFiles(folder) { files ->
            activity.runOnUiThread {
                val safe = files.filter { ProjectOrganizer.insideProject(folder, it) }
                plan = ProjectOrganizer.planOrganization(folder, safe)
                planFolder = folder
                planStatus = if (plan.isNullOrEmpty()) {
                    "Nada para organizar: a pasta já está por categorias ou está vazia."
                } else {
                    ""
                }
                renderPlan()
            }
        }
    }

    private fun renderPlan() {
        val host = planHost ?: return
        host.removeAllViews()
        if (planStatus.isNotEmpty()) {
            host.addFull(ui.caption(planStatus), 8f)
        }
        val moves = plan ?: return
        if (moves.isEmpty()) return
        host.addFull(ui.section("Plano (" + moves.size + " arquivo(s))"), 8f)
        moves.take(30).forEach { move ->
            val name = move.from.substringAfterLast('/')
            host.addFull(
                ui.caption(name + "  →  " + move.toFolder.substringAfterLast('/') + "  (" + move.reason + ")"),
                2f
            )
        }
        if (moves.size > 30) {
            host.addFull(ui.caption("... e mais " + (moves.size - 30) + " arquivo(s)."), 2f)
        }
        host.addFull(
            ui.buttonRow(
                ui.primaryButton("Confirmar e mover (" + moves.size + ")") {
                    callbacks.confirm(
                        "Organizar pasta",
                        "Mover " + moves.size + " arquivo(s) para as pastas de categoria dentro de " + planFolder +
                            "?\n\nCada movimento pode ser desfeito (lixeira do agente).",
                        "Mover",
                        danger = true
                    ) {
                        executePlan(moves)
                    }
                },
                ui.ghostButton("Cancelar") {
                    plan = null
                    planStatus = ""
                    renderPlan()
                }
            ),
            10f
        )
    }

    private fun executePlan(moves: List<ProjectOrganizer.PlannedMove>) {
        var done = 0
        var failed = 0
        planStatus = "Movendo 0/" + moves.size + "..."
        renderPlan()
        fun next(index: Int) {
            if (index >= moves.size) {
                activity.runOnUiThread {
                    plan = null
                    planStatus = "Concluído: " + done + " movido(s), " + failed + " falharam."
                    renderPlan()
                    callbacks.log("organizador: " + done + " movido(s), " + failed + " falha(s)")
                }
                return
            }
            val move = moves[index]
            callbacks.executeMove(move.from, move.toFolder) { ok, _ ->
                activity.runOnUiThread {
                    if (ok) done++ else failed++
                    planStatus = "Movendo " + (index + 1) + "/" + moves.size + "..."
                    renderPlan()
                    next(index + 1)
                }
            }
        }
        next(0)
    }
}
