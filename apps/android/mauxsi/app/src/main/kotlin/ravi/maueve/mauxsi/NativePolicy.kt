package ravi.maueve.mauxsi

import java.io.File

/**
 * Policy Engine nativo do app (nucleo nativo, v1.11).
 *
 * Porte fiel de `packages/security/__init__.py` + `packages/contracts`
 * (matriz autonomia x risco e caminhos bloqueados), para o nucleo rodar
 * DENTRO do app, sem Python e sem Termux.
 *
 * PARIDADE COM O PYTHON (nao mudar um sem mudar o outro):
 * - Matriz: OBSERVADOR READ=allow, resto deny; ASSISTIDO READ=allow,
 *   WRITE/EXECUTE/DESTRUCTIVE=ask; OPERACIONAL WRITE=allow, EXECUTE/
 *   DESTRUCTIVE=ask; AVANCADO EXECUTE=allow, DESTRUCTIVE=ask; TOTAL tudo
 *   allow. PERSONALIZADO usa a regra por categoria, padrao deny.
 * - Bloqueados: /data/app, /data/data, /data/user, /system,
 *   C:\Windows\System32. Seguranca obrigatoria vale ate em TOTAL.
 *
 * Diferenca proposital em relacao ao Python: no Termux o HOME/TMPDIR
 * vivem em /data/data/com.termux/... e precisavam de excecao. Aqui o
 * proprio app vive em /data/data/ravi.maueve.mauxsi/... e a excecao
 * cobre SO o pacote do app (filesDir/cacheDir) + a pasta do projeto
 * escolhida pelo usuario. Dados de OUTROS apps continuam bloqueados.
 */
enum class NativeAutonomy { OBSERVADOR, ASSISTIDO, OPERACIONAL, AVANCADO, TOTAL, PERSONALIZADO }

enum class NativeRisk { READ, WRITE, EXECUTE, DESTRUCTIVE }

enum class NativeDecision { ALLOW, ASK, DENY }

object NativePolicy {

    val BLOCKED_PREFIXES = listOf(
        "/data/app",
        "/data/data",
        "/data/user",
        "/system",
        "C:\\Windows\\System32"
    )

    private val MATRIX: Map<NativeAutonomy, Map<NativeRisk, NativeDecision>> = mapOf(
        NativeAutonomy.OBSERVADOR to mapOf(
            NativeRisk.READ to NativeDecision.ALLOW,
            NativeRisk.WRITE to NativeDecision.DENY,
            NativeRisk.EXECUTE to NativeDecision.DENY,
            NativeRisk.DESTRUCTIVE to NativeDecision.DENY
        ),
        NativeAutonomy.ASSISTIDO to mapOf(
            NativeRisk.READ to NativeDecision.ALLOW,
            NativeRisk.WRITE to NativeDecision.ASK,
            NativeRisk.EXECUTE to NativeDecision.ASK,
            NativeRisk.DESTRUCTIVE to NativeDecision.ASK
        ),
        NativeAutonomy.OPERACIONAL to mapOf(
            NativeRisk.READ to NativeDecision.ALLOW,
            NativeRisk.WRITE to NativeDecision.ALLOW,
            NativeRisk.EXECUTE to NativeDecision.ASK,
            NativeRisk.DESTRUCTIVE to NativeDecision.ASK
        ),
        NativeAutonomy.AVANCADO to mapOf(
            NativeRisk.READ to NativeDecision.ALLOW,
            NativeRisk.WRITE to NativeDecision.ALLOW,
            NativeRisk.EXECUTE to NativeDecision.ALLOW,
            NativeRisk.DESTRUCTIVE to NativeDecision.ASK
        ),
        NativeAutonomy.TOTAL to mapOf(
            NativeRisk.READ to NativeDecision.ALLOW,
            NativeRisk.WRITE to NativeDecision.ALLOW,
            NativeRisk.EXECUTE to NativeDecision.ALLOW,
            NativeRisk.DESTRUCTIVE to NativeDecision.ALLOW
        )
    )

    /** Normaliza caminho para comparar prefixos com seguranca. */
    fun norm(path: String): String {
        val expanded = if (path.startsWith("~/")) {
            System.getProperty("user.home", "") + path.substring(1)
        } else {
            path
        }
        return try {
            File(expanded).canonicalPath.replace("\\", "/")
        } catch (e: Exception) {
            File(expanded).absolutePath.replace("\\", "/")
        }
    }

    /**
     * True se o caminho e protegido. [ownRoots] sao as unicas excecoes
     * dentro de areas bloqueadas: diretorios do proprio app + pasta do
     * projeto escolhida pelo usuario. Nada de outros apps.
     */
    fun isProtected(path: String, ownRoots: List<String> = emptyList()): Boolean {
        if (path.isEmpty()) return false
        val p = norm(path)
        for (root in ownRoots) {
            val r = norm(root).trimEnd('/')
            if (r.isNotEmpty() && (p == r || p.startsWith(r + "/"))) return false
        }
        for (blocked in BLOCKED_PREFIXES) {
            val b = norm(blocked).trimEnd('/')
            if (p == b || p.startsWith(b + "/")) return true
        }
        return false
    }

    /** Decisao do Policy Engine para (nivel, risco, categoria). */
    fun evaluate(
        level: NativeAutonomy,
        risk: NativeRisk,
        category: String = "",
        custom: Map<String, NativeDecision> = emptyMap()
    ): NativeDecision {
        if (level == NativeAutonomy.PERSONALIZADO) {
            return custom[category] ?: NativeDecision.DENY
        }
        return MATRIX[level]?.get(risk) ?: NativeDecision.DENY
    }
}
