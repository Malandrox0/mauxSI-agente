// JNI wrapper do motor GGUF nativo (nucleo nativo, v1.11).
//
// Compilado com o NDK no PC (ver CMakeLists.txt ao lado). O .so
// resultante (libllama-android.so) vai para app/src/main/jniLibs/arm64-v8a/
// e entra no APK. O CodeAssist NAO compila C++: este arquivo so e usado
// no build do PC.
//
// API do llama.cpp usada: a API C estavel (llama.h). Fixar a versao do
// llama.cpp no submodule (nao acompanhar `main`, que quebra a API).
// Testado contra a API C do llama.cpp 1.0 (llama_backend_init,
// llama_model_default_params, llama_load_model_from_file,
// llama_context_default_params, llama_new_context_with_model,
// llama_sampler_chain_*, llama_tokenize, llama_decode, llama_sampler_sample).
//
// Fluxo: load -> generate (streaming por token via callback Kotlin) -> free.
// Tudo roda numa thread propria do Kotlin; nunca na thread de UI.

#include <jni.h>
#include <string>
#include <vector>

#include "llama.h"

static llama_model *g_model = nullptr;
static llama_context *g_ctx = nullptr;
static llama_sampler *g_sampler = nullptr;

extern "C" JNIEXPORT jlong JNICALL
Java_ravi_maueve_mauxsi_LlamaEngine_nativeLoad(
        JNIEnv *env, jobject /*thiz*/, jstring jpath, jint threads, jint contextSize) {
    const char *path = env->GetStringUTFChars(jpath, nullptr);
    if (g_model != nullptr) {
        env->ReleaseStringUTFChars(jpath, path);
        return 1; // ja carregado
    }
    llama_backend_init();
    llama_model_params modelParams = llama_model_default_params();
    g_model = llama_load_model_from_file(path, modelParams);
    env->ReleaseStringUTFChars(jpath, path);
    if (g_model == nullptr) {
        return 0;
    }
    llama_context_params ctxParams = llama_context_default_params();
    ctxParams.n_ctx = (uint32_t) contextSize;
    ctxParams.n_threads = (int) threads;
    ctxParams.n_threads_batch = (int) threads;
    g_ctx = llama_new_context_with_model(g_model, ctxParams);
    if (g_ctx == nullptr) {
        llama_free_model(g_model);
        g_model = nullptr;
        return 0;
    }
    g_sampler = llama_sampler_chain_init(llama_sampler_chain_default_params());
    llama_sampler_chain_add(g_sampler, llama_sampler_init_greedy());
    return 1;
}

extern "C" JNIEXPORT void JNICALL
Java_ravi_maueve_mauxsi_LlamaEngine_nativeGenerate(
        JNIEnv *env, jobject /*thiz*/, jstring jprompt, jint maxTokens,
        jfloat /*temperature*/, jobject onToken) {
    if (g_model == nullptr || g_ctx == nullptr || g_sampler == nullptr) return;
    jclass callbackClass = env->GetObjectClass(onToken);
    jmethodID invoke = env->GetMethodID(callbackClass, "invoke", "(Ljava/lang/Object;)Ljava/lang/Object;");
    if (invoke == nullptr) return;

    const char *promptChars = env->GetStringUTFChars(jprompt, nullptr);
    std::string prompt(promptChars);
    env->ReleaseStringUTFChars(jprompt, promptChars);

    const struct llama_vocab *vocab = llama_model_get_vocab(g_model);
    const int nPrompt = -llama_tokenize(vocab, prompt.c_str(), (int) prompt.size(), nullptr, 0, true, true);
    std::vector<llama_token> tokens((size_t) nPrompt);
    if (llama_tokenize(vocab, prompt.c_str(), (int) prompt.size(), tokens.data(), (size_t) tokens.size(), true, true) < 0) {
        return;
    }
    llama_batch batch = llama_batch_get_one(tokens.data(), (int) tokens.size());
    if (llama_decode(g_ctx, batch) != 0) return;

    for (int i = 0; i < (int) maxTokens; i++) {
        llama_token next = llama_sampler_sample(g_sampler, g_ctx, -1);
        if (llama_vocab_is_eog(vocab, next)) break;
        char piece[64];
        int n = llama_token_to_piece(vocab, next, piece, sizeof(piece), 0, true);
        if (n > 0) {
            jstring text = env->NewStringUTF(std::string(piece, (size_t) n).c_str());
            env->CallObjectMethod(onToken, invoke, text);
            env->DeleteLocalRef(text);
        }
        llama_batch nextBatch = llama_batch_get_one(&next, 1);
        if (llama_decode(g_ctx, nextBatch) != 0) break;
    }
}

extern "C" JNIEXPORT void JNICALL
Java_ravi_maueve_mauxsi_LlamaEngine_nativeFree(JNIEnv *env, jobject /*thiz*/) {
    if (g_sampler != nullptr) { llama_sampler_free(g_sampler); g_sampler = nullptr; }
    if (g_ctx != nullptr) { llama_free(g_ctx); g_ctx = nullptr; }
    if (g_model != nullptr) { llama_free_model(g_model); g_model = nullptr; }
}
