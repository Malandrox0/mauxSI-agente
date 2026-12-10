package ravi.maueve.mauxsi

import java.io.File

/**
 * Motor de inferencia GGUF nativo (offline, v1.11).
 *
 * Caminho escolhido: llama.cpp compilado com o NDK no PC e empacotado
 * no APK como biblioteca nativa (`libllama.so` em jniLibs/arm64-v8a),
 * chamado por JNI. E o caminho que a comunidade usa para rodar GGUF
 * dentro do app (exemplo oficial `examples/llama.android` do llama.cpp):
 * sem Termux, sem outro app, sem Gradle — o `.so` pre-compilado entra
 * no APK e o CodeAssist compila o Kotlin normalmente.
 *
 * Por que NAO Chaquopy: o Chaquopy e um plugin Gradle e o build do
 * mauxSI nao usa Gradle (CodeAssist sem Gradle; PC com kotlinc direto).
 * Adotar Chaquopy obrigaria a trocar todo o build do app. O motor
 * nativo em C++ e o caminho certo para inferencia; o nucleo de
 * ferramentas ja foi portado para Kotlin puro (NativeCore).
 *
 * Estado nesta PR: a ponte JNI + o wrapper C++ existem (ver
 * `app/src/main/cpp/llama-android.cpp` + `CMakeLists.txt`). O `.so`
 * ainda NAO esta no repositorio: o OpenCode precisa compilar o
 * llama.cpp com o NDK no PC (passo a passo no corpo da PR) e colocar
 * o `.so` em `app/src/main/jniLibs/arm64-v8a/`. Sem o `.so`, [isAvailable]
 * e false e o app diz isso com clareza — nunca finge que o modelo local
 * esta rodando.
 *
 * RAM: no aparelho de teste (3,4 GB total, livre 1,0–1,2 GB) o modelo
 * realista segue sendo o Qwen2.5-1.5B-Instruct Q4_K_M (~2 GB de RAM).
 * [load] recusa carregar quando o arquivo e maior que a RAM livre
 * estimada, e o usuario pode forcar por conta propria (mesma regra
 * que ja existe no app: testar modelo grande e risco do usuario).
 */
object LlamaEngine {

    const val NATIVE_LIB = "llama-android"

    @Volatile private var loaded = false
    @Volatile private var loadedPath: String = ""
    @Volatile private var generating = false

    /** True quando o .so nativo esta no APK e carregou. */
    fun isAvailable(): Boolean {
        return try {
            System.loadLibrary(NATIVE_LIB)
            true
        } catch (e: Throwable) {
            false
        }
    }

    fun isLoaded(): Boolean = loaded

    fun loadedModel(): String = loadedPath

    /**
     * Carrega um GGUF. [forceLarge] ignora o aviso de RAM (risco do
     * usuario, como ja decidido para o app).
     */
    fun load(path: String, threads: Int = 4, contextSize: Int = 2048, forceLarge: Boolean = false): String {
        val file = File(path)
        if (!file.isFile) return "Modelo nao encontrado: $path"
        if (!forceLarge) {
            val free = Runtime.getRuntime().freeMemory()
            if (file.length() > free) {
                return "Modelo grande demais para a RAM livre agora (${file.length() / 1_048_576} MB). " +
                    "Feche outros apps ou ative 'forcar' por sua conta e risco."
            }
        }
        if (!isAvailable()) {
            return "Motor nativo ainda nao instalado neste APK (falta o libllama.so). " +
                "Use um provedor online por enquanto."
        }
        return try {
            val handle = nativeLoad(path, threads, contextSize)
            if (handle == 0L) {
                "Falha ao carregar o modelo (llama.cpp devolveu 0)."
            } else {
                loaded = true
                loadedPath = path
                "Modelo carregado: ${file.name}"
            }
        } catch (e: Throwable) {
            "Falha ao carregar o modelo: ${e.message ?: e.javaClass.simpleName}"
        }
    }

    /** Gera texto com streaming de tokens. Retorna o texto completo. */
    fun generate(prompt: String, maxTokens: Int = 512, temperature: Float = 0.35f, onToken: (String) -> Unit = {}): String {
        if (!loaded) throw IllegalStateException("Nenhum modelo local carregado.")
        if (generating) throw IllegalStateException("Geracao ja em andamento.")
        generating = true
        return try {
            val out = StringBuilder()
            nativeGenerate(prompt, maxTokens, temperature) { token ->
                out.append(token)
                onToken(token)
            }
            out.toString()
        } finally {
            generating = false
        }
    }

    fun unload() {
        if (!loaded) return
        try { nativeFree() } catch (e: Throwable) { /* ja descarregado */ }
        loaded = false
        loadedPath = ""
    }

    // --- JNI (implementado em app/src/main/cpp/llama-android.cpp) ---------
    private external fun nativeLoad(path: String, threads: Int, contextSize: Int): Long
    private external fun nativeGenerate(prompt: String, maxTokens: Int, temperature: Float, onToken: (String) -> Unit)
    private external fun nativeFree()
}
