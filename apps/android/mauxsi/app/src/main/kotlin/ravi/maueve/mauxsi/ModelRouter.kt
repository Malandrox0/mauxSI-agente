package ravi.maueve.mauxsi

import android.content.Context

/**
 * Roteador multi-modelo + Organizador da pasta do projeto.
 *
 * Ideia do Mauricio (PR #3, docs/cell/ROADMAP.md secao 8, ainda nao mergeado):
 * 2-3 GGUFs num so servico, trocando o modelo conforme a necessidade:
 * um modelo de visao ve um print e traz um relatorio, um modelo de texto
 * analisa e continua o trabalho, um modelo de voz fala/escuta e o usuario
 * pede por voz para analisar texto e imagens no PC ou no Cell.
 *
 * Regras de seguranca (do usuario):
 * - a pasta do projeto e escolhida manualmente pelo usuario (padrao);
 *   o app so tem acesso TOTAL dentro dela, e a NENHUMA outra pasta.
 * - mover/renomear so com confirmacao do usuario.
 * - testar um GGUF grande e risco do usuario: no maximo trava muito ou o
 *   sistema mata o processo por falta de RAM. Um modelo de 32 GB nao cabe
 *   (RAM total 3,4 GB, livre 1,0-1,2 GB); o modelo local realista segue
 *   sendo o Qwen2.5-1.5B-Instruct Q4_K_M (0,99 GB, ~2 GB de RAM).
 *
 * LIMITES VERIFICADOS (2026-12-10, branch cell/import-apk-v0):
 * - O nucleo atual (runtimes/android/server_min.py) NAO tem inferencia:
 *   so GET /health, POST /echo, GET /tools, POST /tool. gguf.py so le
 *   metadados de GGUF, nunca carrega um modelo na memoria.
 * - ProviderClient (Providers.kt) so faz chat/completions de TEXTO
 *   (OpenAI/Anthropic/Gemini): nao aceita imagem nem audio.
 * - Nao existe modelo de visao nem de voz no app, nem no catalogo
 *   (ModelCatalog.kt). Ou seja: este roteador DESCREVE os papeis e guarda
 *   a escolha do usuario, mas a troca real de modelo GGUF e a visao/voz
 *   dependem de (a) um motor de inferencia GGUF no nucleo (ver
 *   model_router.py, que traz a logica em Python para o servidor) e
 *   (b) um modelo GGUF de visao/voz importado. Nao inventar que funciona.
 */
enum class ModelRole(val label: String) {
    VISION("Visao"),
    TEXT("Texto"),
    VOICE("Voz")
}

/** Um GGUF registrado para um papel. */
data class RouterSlot(
    val role: ModelRole,
    /** Nome de arquivo do GGUF, ex.: "qwen2.5-1.5b-instruct-q4_k_m.gguf". */
    val modelFile: String,
    /** Nome de exibicao, ex.: "Qwen2.5-1.5B-Instruct (texto)". */
    val displayName: String,
    /** Capacidade que este papel precisa (ex.: "visao", "texto", "voz"). */
    val capability: String,
    val enabled: Boolean
)

/**
 * Sugere o papel a partir do pedido do usuario.
 * Regras simples e explicaveis; o usuario pode trocar o papel a mao.
 */
object ModelRouter {
    fun suggestRole(prompt: String): ModelRole {
        val p = prompt.lowercase()
        return when {
            listOf("print", "screenshot", "foto", "imagem", "veja", "olhe", "analise a imagem",
                "o que tem na tela", "descreva a foto").any { it in p } -> ModelRole.VISION
            listOf("fale", "diga", "responda por voz", "escute", "ouca", "por voz").any { it in p } -> ModelRole.VOICE
            else -> ModelRole.TEXT
        }
    }
}

/** Persistencia da escolha do usuario (nunca adivinhada). */
class RouterPrefs(context: Context) {
    private val prefs = context.getSharedPreferences("mauxsi_router", Context.MODE_PRIVATE)

    companion object {
        private const val KEY_VISION = "router_vision_model"
        private const val KEY_TEXT = "router_text_model"
        private const val KEY_VOICE = "router_voice_model"
        private const val KEY_ACTIVE_ROLE = "router_active_role"
        const val KEY_PROJECT_FOLDER = "project_folder_path"
    }

    fun slotFor(role: ModelRole): RouterSlot? {
        val file = prefs.getString(
            when (role) {
                ModelRole.VISION -> KEY_VISION
                ModelRole.TEXT -> KEY_TEXT
                ModelRole.VOICE -> KEY_VOICE
            }, null
        ) ?: return null
        return RouterSlot(role, file, file, role.label.lowercase(), true)
    }

    fun setSlot(slot: RouterSlot) {
        prefs.edit().putString(
            when (slot.role) {
                ModelRole.VISION -> KEY_VISION
                ModelRole.TEXT -> KEY_TEXT
                ModelRole.VOICE -> KEY_VOICE
            }, slot.modelFile
        ).apply()
    }

    fun activeRole(): ModelRole = try {
        ModelRole.valueOf(prefs.getString(KEY_ACTIVE_ROLE, ModelRole.TEXT.name) ?: ModelRole.TEXT.name)
    } catch (_: IllegalArgumentException) {
        ModelRole.TEXT
    }

    fun setActiveRole(role: ModelRole) {
        prefs.edit().putString(KEY_ACTIVE_ROLE, role.name).apply()
    }

    /** Pasta do projeto escolhida pelo usuario; null = ainda nao escolhida. */
    fun projectFolder(): String? = prefs.getString(KEY_PROJECT_FOLDER, null)

    fun setProjectFolder(path: String) {
        prefs.edit().putString(KEY_PROJECT_FOLDER, path).apply()
    }

    fun hasProjectFolder(): Boolean = !projectFolder().isNullOrBlank()
}

/**
 * Organizador da pasta do projeto.
 *
 * Regras (do usuario):
 * - So opera DENTRO da pasta escolhida. Qualquer caminho fora dela e
 *   recusado ANTES de qualquer leitura/escrita (ver [insideProject]).
 * - Nada e movido/renomeado sem confirmacao: [planOrganization] so
 *   MONTA o plano; a execucao (AgentRunner.callTool "move") so acontece
 *   depois de o usuario aprovar o plano na tela.
 * - Familia: reconhecida por foto (nome do arquivo, ex.: mae.jpg,
 *   filho.jpg) ou por metadados do arquivo; NUNCA por reconhecimento
 *   facial automatico sem o usuario pedir.
 */
object ProjectOrganizer {

    data class PlannedMove(val from: String, val toFolder: String, val reason: String)

    /** Categoria de um arquivo, por extensao e por nome. */
    fun categoryFor(fileName: String): String {
        val lower = fileName.lowercase()
        val ext = lower.substringAfterLast('.', "")
        return when {
            // Familia: nome do arquivo indica uma pessoa da familia.
            listOf("mae", "pai", "filho", "filha", "irmao", "irma", "avo", "avó",
                "esposa", "marido", "familia", "família", "evelen", "mauricio")
                .any { it in lower } -> "Familia"
            ext in setOf("jpg", "jpeg", "png", "webp", "gif", "heic", "bmp") -> "Imagens"
            ext in setOf("mp4", "mov", "mkv", "webm", "avi") -> "Videos"
            ext in setOf("mp3", "wav", "ogg", "m4a", "flac") -> "Audios"
            ext in setOf("pdf", "doc", "docx", "txt", "md", "xls", "xlsx", "ppt", "pptx") -> "Documentos"
            ext in setOf("zip", "rar", "7z", "tar", "gz") -> "Compactados"
            ext in setOf("apk", "exe", "msi", "dmg") -> "Apps"
            else -> "Outros"
        }
    }

    /** true so quando [path] esta DENTRO de [projectFolder] (nunca fora). */
    fun insideProject(projectFolder: String, path: String): Boolean {
        val root = projectFolder.trimEnd('/') + "/"
        val p = path.trimEnd('/')
        return p == projectFolder.trimEnd('/') || p.startsWith(root)
    }

    /**
     * Monta o plano de organizacao a partir da lista de arquivos da pasta.
     * Nao move nada: apenas sugere destino + motivo por arquivo.
     * Arquivos ja dentro de uma pasta de categoria sao ignorados.
     */
    fun planOrganization(projectFolder: String, files: List<String>): List<PlannedMove> {
        val categories = setOf("Familia", "Imagens", "Videos", "Audios", "Documentos", "Compactados", "Apps", "Outros")
        return files.mapNotNull { file ->
            val name = file.substringAfterLast('/')
            val parent = file.substringBeforeLast('/', "")
            val parentName = parent.substringAfterLast('/')
            if (parentName in categories) return@mapNotNull null
            val category = categoryFor(name)
            PlannedMove(from = file, toFolder = "$projectFolder/$category", reason = "Categoria: $category")
        }
    }
}
