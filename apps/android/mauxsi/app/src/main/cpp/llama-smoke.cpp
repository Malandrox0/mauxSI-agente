// Teste de fumaca do motor GGUF, sem Android/JNI.
//
// Carrega um .gguf, decodifica um prompt e gera N tokens, imprimindo cada
// passo. Serve para separar "problema do llama.cpp/ABI" de "problema do
// app" e para validar uma troca de versao do llama.cpp.
//
// Build (mesmo toolchain do .so):
//   cmake -S app/src/main/cpp -B <build> -DLLAMA_SMOKE=ON ...
//   cmake --build <build> --target llama-smoke
//   adb push llama-smoke /data/local/tmp/ && adb shell /data/local/tmp/llama-smoke /sdcard/model.gguf

#include <cstdio>
#include <string>
#include <vector>

#include "llama.h"

int main(int argc, char **argv) {
    if (argc < 2) {
        std::fprintf(stderr, "uso: %s <modelo.gguf> [prompt] [max_tokens]\n", argv[0]);
        return 2;
    }
    const char *path = argv[1];
    std::string prompt = argc > 2 ? argv[2] : "Once upon a time";
    int maxTokens = argc > 3 ? std::atoi(argv[3]) : 16;
    int batchSize = argc > 4 ? std::atoi(argv[4]) : 0;  // 0 = padrao do llama.cpp

    llama_backend_init();
    std::printf("backend ok\n");

    llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    mp.load_mode = LLAMA_LOAD_MODE_MMAP;
    llama_model *model = llama_model_load_from_file(path, mp);
    if (!model) {
        std::fprintf(stderr, "falha ao carregar %s\n", path);
        return 1;
    }
    std::printf("modelo ok\n");

    llama_context_params cp = llama_context_default_params();
    cp.n_ctx = 2048;
    cp.n_threads = 4;
    cp.n_threads_batch = 4;
    if (batchSize > 0) {
        cp.n_batch = (uint32_t) batchSize;
        cp.n_ubatch = (uint32_t) batchSize;
    }
    llama_context *ctx = llama_init_from_model(model, cp);
    if (!ctx) {
        std::fprintf(stderr, "falha no contexto\n");
        return 1;
    }
    std::printf("contexto ok (n_batch=%u)\n", llama_n_batch(ctx));

    const llama_vocab *vocab = llama_model_get_vocab(model);
    int n = -llama_tokenize(vocab, prompt.c_str(), (int) prompt.size(), nullptr, 0, true, true);
    std::printf("tokens do prompt: %d\n", n);
    std::vector<llama_token> tokens((size_t) n);
    llama_tokenize(vocab, prompt.c_str(), (int) prompt.size(), tokens.data(), tokens.size(), true, true);

    llama_batch_ext *batch = llama_batch_ext_init(ctx);
    if (!batch) {
        std::fprintf(stderr, "batch_ext_init falhou\n");
        return 1;
    }
    std::printf("batch ok\n");
    std::fflush(stdout);

    int n_past = 0;
    llama_batch_ext_clear(batch);
    for (int i = 0; i < n; i++) {
        int idx = llama_batch_ext_add_token(batch, 0, tokens[(size_t) i]);
        llama_pos pos = n_past + i;
        llama_batch_ext_set_pos(batch, idx, &pos);
        llama_batch_ext_set_output_logits(batch, idx, i == n - 1);
    }
    std::printf("processando prompt...\n");
    std::fflush(stdout);
    int rc = llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch);
    std::printf("process rc=%d\n", rc);
    std::fflush(stdout);
    if (rc != 0) return 1;
    n_past += n;

    llama_sampler *chain = llama_sampler_chain_init(llama_sampler_chain_default_params());
    llama_sampler_chain_add(chain, llama_sampler_init_top_k(40));
    llama_sampler_chain_add(chain, llama_sampler_init_top_p(0.95f, 1));
    llama_sampler_chain_add(chain, llama_sampler_init_temp(0.8f));
    llama_sampler_chain_add(chain, llama_sampler_init_dist(LLAMA_DEFAULT_SEED));

    for (int i = 0; i < maxTokens; i++) {
        llama_token next = llama_sampler_sample(chain, ctx, -1);
        if (next == LLAMA_TOKEN_NULL) {
            std::printf("\n[sem token]\n");
            break;
        }
        if (llama_vocab_is_eog(vocab, next)) {
            std::printf("\n[eog]\n");
            break;
        }
        char piece[256];
        int pn = llama_token_to_piece(vocab, next, piece, sizeof(piece), 0, true);
        if (pn > 0) std::fwrite(piece, 1, (size_t) pn, stdout);
        std::fflush(stdout);

        llama_batch_ext_clear(batch);
        int idx = llama_batch_ext_add_token(batch, 0, next);
        llama_pos pos = n_past;
        llama_batch_ext_set_pos(batch, idx, &pos);
        llama_batch_ext_set_output_logits(batch, idx, true);
        rc = llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch);
        if (rc != 0) {
            std::printf("\n[process rc=%d]\n", rc);
            break;
        }
        n_past++;
    }
    std::printf("\nfim (%d tokens no total)\n", n_past);

    llama_sampler_free(chain);
    llama_batch_ext_free(batch);
    llama_free(ctx);
    llama_model_free(model);
    llama_backend_free();
    return 0;
}
