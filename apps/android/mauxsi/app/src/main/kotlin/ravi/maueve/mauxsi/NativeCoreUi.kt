package ravi.maueve.mauxsi

import android.content.Context

/**
 * Ligacao do nucleo nativo na MainActivity (v1.11).
 *
 * O QUE MUDA NA TELA (o OpenCode aplica estes pontos; o codigo novo
 * desta PR ja esta pronto, so falta ligar):
 *
 * 1. `startCoreFromUi()` (MainActivity ~L1937): NAO comecar mais por
 *    `TermuxBridge.installed()` + erro "Termux nao instalado". O novo
 *    fluxo e:
 *        NativeCoreService.start(this)
 *        scheduleCorePoll()   // o /health ja existente, ~30 s
 *    O Termux vira fallback OPCIONAL, so se o servico nativo falhar
 *    E o usuario tocar em "Usar Termux (opcional)" — nunca obrigatorio.
 *
 * 2. Texto do cartao "Nucleo local" (MainActivity ~L1229-1231):
 *    trocar "O cerebro roda no Termux." por
 *    "O cerebro roda dentro do app. Sem Termux, sem outro app."
 *    E o passo a passo "Ligar com um toque" (~L1286-1302) vira:
 *    "1. Toque em Iniciar nucleo. 2. O app liga o cerebro dentro dele
 *     mesmo e confere o /health sozinho." Os botoes "Abrir Termux" e
 *    "Ajustes Termux" saem da tela principal e vao para Mais > Avancado
 *    (fallback opcional).
 *
 * 3. `updateCoreUi()` (~L2198): a mensagem "Pedido enviado ao Termux..."
 *    vira "Ligando o nucleo dentro do app...".
 *    O erro de falha (~L2105-2121) nao pode mais citar o log do Termux
 *    como unico caminho: citar o log do app
 *    (filesDir/.mauxsi/core.log) e o fallback opcional do Termux.
 *
 * 4. `coreDir()` / `editCoreDir()` (~L1901-1934): a pasta do
 *    server_min.py no Termux deixa de ser configuracao principal.
 *    Manter a preferencia so para o fallback Termux; o nucleo nativo
 *    usa filesDir + a pasta do projeto (RouterPrefs).
 *
 * 5. `onCoreStartResult()` (~L2146): passa a ser usado so pelo fallback
 *    Termux. O resultado do nucleo nativo chega pelo /health.
 *
 * 6. `ProviderClient.chat()` (Providers.kt ~L123): quando
 *    `provider.kind == "local"` (LocalProvider.KIND), NAO abrir HTTP:
 *    chamar `LlamaEngine.generate(...)` com streaming e devolver
 *    `AssistantTurn(texto, emptyList())`. Sem modelo carregado, lancar
 *    IllegalStateException("Nenhum modelo local carregado.").
 *
 * 7. Chat/Operar (AgentRunner): antes de chamar o provedor, decidir a
 *    fonte com `OnlineOfflineRouter.choose(...)`; se a escolha for
 *    OFFLINE, usar um Provider kind="local" com o GGUF do papel ativo
 *    (RouterPrefs). Se o provedor online falhar no meio da tarefa,
 *    tentar o fallback com `fallbackAfterOnlineFailure(...)`.
 *
 * 8. Manifest: declarar `NativeCoreService` (foreground) + permissao
 *    `FOREGROUND_SERVICE`. Manter a permissao RUN_COMMAND do Termux
 *    apenas para o fallback opcional.
 */
object NativeCoreUi {

    /** Liga o nucleo nativo dentro do app. Retorna false so se nem o servico subiu. */
    fun startNativeCore(context: Context): Boolean {
        return try {
            NativeCoreService.start(context)
            true
        } catch (e: Exception) {
            false
        }
    }

    fun stopNativeCore(context: Context) {
        NativeCoreService.stop(context)
    }

    /** Texto novo do cartao "Nucleo local" (sem mencionar Termux como requisito). */
    const val CORE_CARD_CAPTION = "O cerebro roda dentro do app. Sem Termux, sem outro app."

    const val CORE_START_STEPS =
        "1. Toque em Iniciar nucleo.\n" +
        "2. O app liga o cerebro dentro dele mesmo e confere o /health sozinho."

    const val CORE_STARTING = "Ligando o nucleo dentro do app..."
}
