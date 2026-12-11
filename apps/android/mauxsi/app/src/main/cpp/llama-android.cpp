// JNI wrapper do motor GGUF nativo (nucleo nativo).
//
// Compilado com o NDK no PC. O resultado (libllama-android.so) vai para
// app/src/main/jniLibs/arm64-v8a/ e entra no APK. O build do app no PC
// (build-apk.ps1) apenas empacota o .so pronto; nao ha CMake no CodeAssist.
//
// API do llama.cpp usada: a API C estavel (llama.h) do commit fixado em
// docs/cell/NATIVO.md. Fluxo: load -> generate (streaming por token via
// callback Kotlin) -> free. Tudo roda numa thread propria do Kotlin,
// nunca na thread de UI.
//
// Sem GPU nesta build (CPU only): o .so fica pequeno, que e o "basico"
// que precisa caber no APK. Vulkan/OpenCL/Hexagon entram depois como
// extra opcional, do mesmo jeito que os modelos GGUF sao baixados depois
// da instalacao.

#include <jni.h>
#include <android/log.h>

#include <mutex>
#include <string>
#include <vector>

#include "llama.h"

// llama_batch_get_one/llama_decode estao marcados como deprecated neste
// HEAD, mas continuam funcionando e sao o caminho estavel que usamos.
// A versao do llama.cpp e fixada (ver docs/cell/NATIVO.md).
#pragma GCC diagnostic ignored "-Wdeprecated-declarations"

#define LOG_TAG "llama-android"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

namespace {

std::mutex g_mutex;
llama_model *g_model = nullptr;
llama_context *g_ctx = nullptr;
llama_sampler *g_sampler = nullptr;
volatile bool g_cancel = false;

/** Solta o que estiver carregado. Chamar com g_mutex travado. */
void unloadLocked() {
    if (g_sampler != nullptr) {
        llama_sampler_free(g_sampler);
        g_sampler = nullptr;
    }
    if (g_ctx != nullptr) {
        llama_free(g_ctx);
        g_ctx = nullptr;
    }
    if (g_model != nullptr) {
        llama_model_free(g_model);
        g_model = nullptr;
    }
}

/** Devolve o texto UTF-8 de um token para a lambda Kotlin. */
void emitToken(JNIEnv *env, jobject onToken, jmethodID invoke, const std::string &piece) {
    jstring text = env->NewStringUTF(piece.c_str());
    if (text == nullptr) return;  // OOM/UTF-8 invalido: segue gerando
    env->CallObjectMethod(onToken, invoke, text);
    env->DeleteLocalRef(text);
    if (env->ExceptionCheck()) {
        env->ExceptionClear();
        g_cancel = true;
    }
}

}  // namespace

extern "C" JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM *vm, void *) {
    (void) vm;
    LOGI("libllama-android carregada");
    return JNI_VERSION_1_6;
}

extern "C" JNIEXPORT jlong JNICALL
Java_ravi_maueve_mauxsi_LlamaEngine_nativeLoad(
        JNIEnv *env, jobject /*thiz*/, jstring jpath, jint threads, jint contextSize) {
    const char *path = env->GetStringUTFChars(jpath, nullptr);
    if (path == nullptr) return 0;
    std::string modelPath(path);
    env->ReleaseStringUTFChars(jpath, path);

    std::lock_guard<std::mutex> lock(g_mutex);
    // Recarregar troca de modelo: descarta o anterior em vez de falhar.
    unloadLocked();
    g_cancel = false;

    llama_backend_init();

    llama_model_params modelParams = llama_model_default_params();
    modelParams.n_gpu_layers = 0;   // CPU only nesta build
    modelParams.load_mode = LLAMA_LOAD_MODE_MMAP;  // nao reserva o arquivo inteiro na RAM
    // Sem pre-check de RAM aqui: quem decide (e avisa) e o Kotlin.

    g_model = llama_model_load_from_file(modelPath.c_str(), modelParams);
    if (g_model == nullptr) {
        LOGE("falha ao carregar modelo: %s", modelPath.c_str());
        return 0;
    }

    llama_context_params ctxParams = llama_context_default_params();
    ctxParams.n_ctx = (uint32_t) (contextSize > 0 ? contextSize : 2048);
    // 128 cabe em celular de 3 GB (o compute buffer cresce com n_ubatch).
    ctxParams.n_batch = 128;
    ctxParams.n_ubatch = 128;
    ctxParams.n_threads = threads > 0 ? threads : 4;
    ctxParams.n_threads_batch = threads > 0 ? threads : 4;

    g_ctx = llama_init_from_model(g_model, ctxParams);
    if (g_ctx == nullptr) {
        LOGE("falha ao criar contexto");
        unloadLocked();
        return 0;
    }

    LOGI("modelo carregado: ctx=%u threads=%d", (unsigned) ctxParams.n_ctx, (int) ctxParams.n_threads);
    return 1;
}

extern "C" JNIEXPORT void JNICALL
Java_ravi_maueve_mauxsi_LlamaEngine_nativeGenerate(
        JNIEnv *env, jobject /*thiz*/, jstring jprompt, jint maxTokens,
        jfloat temperature, jobject onToken) {
    std::lock_guard<std::mutex> lock(g_mutex);
    if (g_model == nullptr || g_ctx == nullptr) {
        LOGE("generate sem modelo carregado");
        return;
    }

    jclass callbackClass = env->GetObjectClass(onToken);
    jmethodID invoke = env->GetMethodID(
            callbackClass, "invoke", "(Ljava/lang/Object;)Ljava/lang/Object;");
    if (invoke == nullptr) return;

    const char *promptChars = env->GetStringUTFChars(jprompt, nullptr);
    if (promptChars == nullptr) return;
    std::string prompt(promptChars);
    env->ReleaseStringUTFChars(jprompt, promptChars);

    const llama_vocab *vocab = llama_model_get_vocab(g_model);

    // Tokeniza em duas passadas: tamanho, depois conteudo.
    int nPrompt = -llama_tokenize(
            vocab, prompt.c_str(), (int) prompt.size(), nullptr, 0, true, true);
    if (nPrompt <= 0) {
        LOGE("prompt vazio ou tokenizacao falhou");
        return;
    }
    std::vector<llama_token> tokens((size_t) nPrompt);
    if (llama_tokenize(vocab, prompt.c_str(), (int) prompt.size(), tokens.data(),
                       tokens.size(), true, true) < 0) {
        return;
    }

    const int nCtx = (int) llama_n_ctx(g_ctx);
    LOGI("prompt: %d tokens, ctx %d, max %d", nPrompt, nCtx, (int) maxTokens);
    if (nPrompt >= nCtx - 8) {
        LOGE("prompt maior que o contexto (%d >= %d)", nPrompt, nCtx);
        return;
    }
    if (nPrompt + (int) maxTokens > nCtx) {
        maxTokens = nCtx - nPrompt - 1;
    }

    // Zera o KV cache: cada generate comeca uma conversa nova.
    llama_memory_clear(llama_get_memory(g_ctx), true);

    // API nova do llama.cpp: batch_ext + llama_process. A antiga
    // llama_batch_get_one/llama_decode trava nesta versao.
    llama_batch_ext *batch = llama_batch_ext_init(g_ctx);
    if (batch == nullptr) {
        LOGE("llama_batch_ext_init falhou");
        return;
    }

    int n_past = 0;
    bool ok = true;

    // Decodifica tokens com posicao explicita; logits so no ultimo.
    auto decodeRun = [&](const llama_token *ids, int count) -> bool {
        llama_batch_ext_clear(batch);
        for (int i = 0; i < count; i++) {
            int idx = llama_batch_ext_add_token(batch, 0, ids[i]);
            if (idx < 0) {
                LOGE("batch cheio/ invalido em %d", i);
                return false;
            }
            llama_pos pos = (llama_pos) (n_past + i);
            llama_batch_ext_set_pos(batch, idx, &pos);
            llama_batch_ext_set_output_logits(batch, idx, i == count - 1);
        }
        if (llama_process(g_ctx, LLAMA_PROCESS_TYPE_DECODE, batch) != 0) {
            LOGE("llama_process falhou");
            return false;
        }
        n_past += count;
        return true;
    };

    const int nBatch = (int) llama_n_batch(g_ctx);
    for (int i = 0; i < nPrompt && ok; i += nBatch) {
        int n = nPrompt - i;
        if (n > nBatch) n = nBatch;
        ok = decodeRun(tokens.data() + i, n);
    }
    if (!ok) {
        LOGE("decode do prompt falhou");
        llama_batch_ext_free(batch);
        return;
    }

    g_cancel = false;
    float temp = temperature;

    // Cadeia de amostragem POR CHAMADA: a temperatura vem do Kotlin.
    llama_sampler *chain = llama_sampler_chain_init(llama_sampler_chain_default_params());

    // Pena de repeticao: o problema classico de modelo pequeno (135M) e
    // repetir a mesma frase ate o limite de tokens. Penaliza tokens que ja
    // apareceram nos ultimos 64, sem exagerar (1.18) para nao travar a
    // frase. O Kotlin ainda tem o freio de linha repetida como ultima
    // barreira.
    llama_sampler_chain_add(chain, llama_sampler_init_penalties(
            llama_vocab_n_tokens(vocab), 64, 1.18f, 0.0f, 0.0f));

    if (temp <= 0.05f) {
        llama_sampler_chain_add(chain, llama_sampler_init_greedy());
    } else {
        llama_sampler_chain_add(chain, llama_sampler_init_top_k(40));
        llama_sampler_chain_add(chain, llama_sampler_init_top_p(0.95f, 1));
        llama_sampler_chain_add(chain, llama_sampler_init_temp(temp));
        llama_sampler_chain_add(chain, llama_sampler_init_dist(LLAMA_DEFAULT_SEED));
    }

    int emitted = 0;
    for (int i = 0; i < (int) maxTokens && !g_cancel && ok; i++) {
        llama_token next = llama_sampler_sample(chain, g_ctx, -1);
        if (next == LLAMA_TOKEN_NULL || llama_vocab_is_eog(vocab, next)) break;

        char piece[256];
        int n = llama_token_to_piece(vocab, next, piece, sizeof(piece), 0, true);
        if (n > 0) {
            emitToken(env, onToken, invoke, std::string(piece, (size_t) n));
            emitted++;
        }
        if (g_cancel) break;

        ok = decodeRun(&next, 1);
    }
    LOGI("geracao terminou: %d tokens", emitted);
    llama_sampler_free(chain);
    llama_batch_ext_free(batch);
}

extern "C" JNIEXPORT void JNICALL
Java_ravi_maueve_mauxsi_LlamaEngine_nativeCancel(
        JNIEnv * /*env*/, jobject /*thiz*/) {
    g_cancel = true;
}

extern "C" JNIEXPORT void JNICALL
Java_ravi_maueve_mauxsi_LlamaEngine_nativeFree(
        JNIEnv * /*env*/, jobject /*thiz*/) {
    std::lock_guard<std::mutex> lock(g_mutex);
    g_cancel = true;
    unloadLocked();
}

extern "C" JNIEXPORT jstring JNICALL
Java_ravi_maueve_mauxsi_LlamaEngine_nativeDescribe(
        JNIEnv *env, jobject /*thiz*/) {
    std::lock_guard<std::mutex> lock(g_mutex);
    if (g_model == nullptr) return env->NewStringUTF("");
    char buf[512];
    llama_model_desc(g_model, buf, sizeof(buf));
    return env->NewStringUTF(buf);
}
