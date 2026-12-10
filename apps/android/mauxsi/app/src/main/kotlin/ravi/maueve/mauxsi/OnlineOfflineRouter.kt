package ravi.maueve.mauxsi

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities

/**
 * Roteador online <-> offline (v1.11).
 *
 * O app precisa funcionar nos dois mundos, e o usuario pediu isso
 * explicitamente: online com API, offline com GGUF local, sem depender
 * de outro app em nenhum dos dois.
 *
 * ONLINE (ja existe no app, sem Termux): [ProviderClient] chama
 * OpenAI-compativel / Anthropic / Gemini direto do app, com a chave
 * cifrada no [SecureStore] (Keystore) — nunca no APK, nunca em log.
 * Um provedor com kind "local" NAO e um provedor de rede: e o modelo
 * GGUF local (ver [LocalProvider]).
 *
 * OFFLINE: [LlamaEngine] (llama.cpp nativo via JNI) roda o GGUF
 * importado, sem rede e sem Termux.
 *
 * Regra de escolha (AUTO, padrao):
 * 1. Se ha rede E o provedor online escolhido responde -> ONLINE.
 * 2. Se nao ha rede OU o provedor falhou -> OFFLINE, se houver um
 *    modelo local carregado; senao, erro claro dizendo o que falta
 *    (rede ou modelo local), nunca um erro generico de "Termux".
 * 3. O usuario pode fixar ONLINE ou OFFLINE por conversa; o AUTO
 *    so volta para ONLINE quando a rede voltar.
 *
 * Os papeis do roteador (visao/texto/voz, ModelRouter.kt) ganham uma
 * fonte por papel: cada papel pode ser ONLINE (provedor) ou OFFLINE
 * (GGUF local). A troca real de modelo GGUF depende do motor nativo
 * (LlamaEngine); sem ele, o papel fica marcado como "sem motor".
 */
enum class ModelSource { ONLINE, OFFLINE, AUTO }

object LocalProvider {
    /** kind usado nos provedores para marcar o modelo GGUF local. */
    const val KIND = "local"
    /** baseUrl ficticio: ProviderClient nunca abre HTTP para kind=local. */
    const val BASE_URL = "local://llama"
}

object OnlineOfflineRouter {

    fun hasNetwork(context: Context): Boolean {
        return try {
            val manager = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
            val network = manager.activeNetwork ?: return false
            val caps = manager.getNetworkCapabilities(network) ?: return false
            caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) &&
                caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
        } catch (e: Exception) {
            false
        }
    }

    data class Choice(
        val source: ModelSource,
        val reason: String
    )

    /**
     * Decide a fonte para a proxima chamada. [preferred] e a escolha
     * do usuario (AUTO por padrao). [localReady] e true quando o
     * LlamaEngine tem um modelo carregado.
     */
    fun choose(
        preferred: ModelSource,
        networkUp: Boolean,
        localReady: Boolean,
        onlineConfigured: Boolean
    ): Choice {
        return when (preferred) {
            ModelSource.ONLINE -> {
                if (!onlineConfigured) Choice(ModelSource.ONLINE, "Nenhum provedor online cadastrado — cadastre um em Mais > Provedores.")
                else if (!networkUp) Choice(ModelSource.OFFLINE, "Sem rede: tentando o modelo local.")
                else Choice(ModelSource.ONLINE, "Online (provedor).")
            }
            ModelSource.OFFLINE -> {
                if (!localReady) Choice(ModelSource.OFFLINE, "Nenhum modelo local carregado — importe um GGUF em Mais > Modelos.")
                else Choice(ModelSource.OFFLINE, "Offline (modelo local).")
            }
            ModelSource.AUTO -> {
                if (networkUp && onlineConfigured) Choice(ModelSource.ONLINE, "Online (rede + provedor).")
                else if (localReady) Choice(ModelSource.OFFLINE, "Offline (modelo local; sem rede ou sem provedor).")
                else if (!networkUp) Choice(ModelSource.OFFLINE, "Sem rede e sem modelo local — importe um GGUF para usar offline.")
                else Choice(ModelSource.ONLINE, "Online (provedor).")
            }
        }
    }

    /** Depois de uma falha do provedor online, o que tentar em seguida. */
    fun fallbackAfterOnlineFailure(localReady: Boolean): Choice {
        return if (localReady) {
            Choice(ModelSource.OFFLINE, "Provedor online falhou: tentando o modelo local.")
        } else {
            Choice(ModelSource.ONLINE, "Provedor online falhou e nao ha modelo local carregado.")
        }
    }
}
