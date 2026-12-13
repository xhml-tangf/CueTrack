// SPDX-License-Identifier: AGPL-3.0-only
// One model per worker process. The worker owns all contexts until shutdown.
#include <string.h>
#include "ggml-backend.h"
#include "mtmd-helper.h"

static struct llama_model *model;
static struct llama_context *ctx;
static mtmd_context *projector;

__declspec(dllexport) int cue_init_progress(const char *weights, const char *audio, int gpu,
                                           llama_progress_callback progress) {
    ggml_backend_load_all_from_path(".");
    llama_backend_init();
    if (gpu && !llama_supports_gpu_offload()) return -1;
    struct llama_model_params m = llama_model_default_params();
    m.n_gpu_layers = gpu ? 999 : 0;
    m.progress_callback = progress;
    m.progress_callback_user_data = NULL;
    model = llama_model_load_from_file(weights, m);
    if (!model) return -2;
    struct llama_context_params c = llama_context_default_params();
    c.n_ctx = 4096;
    c.n_batch = 1024;
    c.n_ubatch = 512;
    c.n_threads = c.n_threads_batch = 4;
    c.offload_kqv = gpu;
    ctx = llama_init_from_model(model, c);
    if (!ctx) return -3;
    struct mtmd_context_params a = mtmd_context_params_default();
    a.use_gpu = gpu;
    a.n_threads = 4;
    a.warmup = false;
    a.progress_callback = progress;
    a.progress_callback_user_data = (void *)1;
    projector = mtmd_init_from_file(audio, model, a);
    if (!projector || !mtmd_support_audio(projector)) return -4;
    return 0;
}

__declspec(dllexport) const char *cue_marker(void) { return mtmd_default_marker(); }

__declspec(dllexport) int cue_transcribe(const float *samples, int count, const char *prompt,
                                        int limit, char *output, int capacity) {
    llama_memory_clear(llama_get_memory(ctx), true);
    mtmd_input_text input = {prompt, strlen(prompt), true, true};
    mtmd_bitmap *bitmap = mtmd_bitmap_init_from_audio(count, samples);
    if (!bitmap) return -1;
    const mtmd_bitmap *media[] = {bitmap};
    mtmd_input_chunks *parts = mtmd_input_chunks_init();
    int rc = mtmd_tokenize(projector, parts, &input, media, 1);
    llama_pos pos = 0;
    if (!rc) rc = mtmd_helper_eval_chunks(projector, ctx, parts, 0, 0, 1024, true, &pos);
    mtmd_input_chunks_free(parts);
    mtmd_bitmap_free(bitmap);
    if (rc) return -2;
    const struct llama_vocab *vocab = llama_model_get_vocab(model);
    struct llama_sampler *sampler = llama_sampler_init_greedy();
    int len = 0;
    for (int i = 0; i < limit; i++) {
        llama_token id = llama_sampler_sample(sampler, ctx, -1);
        if (llama_vocab_is_eog(vocab, id)) break;
        int n = llama_token_to_piece(vocab, id, output + len, capacity - len, 0, false);
        if (n < 0) { len = -3; break; }
        len += n;
        if (i+1 < limit && llama_decode(ctx, llama_batch_get_one(&id, 1))) {
            len = -4;
            break;
        }
    }
    llama_sampler_free(sampler);
    return len;
}
