// Copyright (c) 2026 Redouane El Moukhtatifi. MIT.
// Only the engine supplies file paths. This C API is never exposed to WebView or a URL.
#include "llama.h"
#include <algorithm>
#include <atomic>
#include <cstring>
#include <memory>
#include <mutex>
#include <new>
#include <vector>

#define REM_API extern "C" __attribute__((visibility("default")))
struct Job {
    std::atomic<bool> stop{false};
    std::atomic<int> count{0};
};
static std::once_flag initialized;
static std::mutex compute;
static bool cancelled(void * opaque) { return static_cast<Job *>(opaque)->stop.load(); }
static bool progress(float, void * opaque) { return !cancelled(opaque); }
static void silent(ggml_log_level, const char *, void *) {}
REM_API Job * rem_job() noexcept { return new (std::nothrow) Job; }
REM_API void rem_stop(Job * j) noexcept { if (j) j->stop.store(true); }
REM_API int rem_count(Job * j) noexcept { return j ? j->count.load() : 0; }
REM_API void rem_free(Job * j) noexcept { delete j; }

// Return bytes written or an error code. Scoped handles release model, KV state and
// thread buffers on every exit; no user prompts remain in a process-global cache.
REM_API int rem_infer(Job * job, const char * file, const char * prompt, int n_bytes,
                      float temperature, int limit, int workers, char * out, int capacity) noexcept {
    if (!job || !file || !prompt || !out || capacity < 1 || n_bytes < 1 || n_bytes > 131072) return -4;
    if (cancelled(job)) return -1;
    try {
        std::lock_guard<std::mutex> exclusive(compute);
        if (cancelled(job)) return -1;
        std::call_once(initialized, [] { llama_log_set(silent, nullptr); llama_backend_init(); });
        auto m = llama_model_default_params();
        m.n_gpu_layers = 0;
        m.load_mode = LLAMA_LOAD_MODE_MMAP;
        m.use_extra_bufts = false;
        m.progress_callback = progress;
        m.progress_callback_user_data = job;
        std::unique_ptr<llama_model, decltype(&llama_model_free)> model(
            llama_model_load_from_file(file, m), llama_model_free);
        if (!model) return cancelled(job) ? -1 : -2;
        const llama_vocab * vocab = llama_model_get_vocab(model.get());
        int context = std::min(3072, llama_model_n_ctx_train(model.get()));
        if (context < 256 || !vocab) return -2;
        std::vector<llama_token> input(context);
        int length = llama_tokenize(vocab, prompt, n_bytes, input.data(), context, true, true);
        if (length < 1 || length > context - 24) return -3;
        limit = std::clamp(limit, 1, std::min(context - length, 768));
        if (cancelled(job)) return -1;
        auto c = llama_context_default_params();
        c.n_ctx = std::min(context, std::max(512, ((length + limit + 255) / 256) * 256));
        c.n_batch = c.n_ubatch = 128;
        c.n_threads = c.n_threads_batch = std::clamp(workers, 1, 4);
        c.abort_callback = cancelled;
        c.abort_callback_data = job;
        c.no_perf = true;
        std::unique_ptr<llama_context, decltype(&llama_free)> ctx(llama_init_from_model(model.get(), c), llama_free);
        if (!ctx) return -5;
        std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)> sampler(
            llama_sampler_chain_init(llama_sampler_chain_default_params()), llama_sampler_free);
        if (!sampler) return -5;
        llama_sampler_chain_add(sampler.get(), llama_sampler_init_penalties(llama_vocab_n_tokens(vocab), 64, 1.09f, 0, 0));
        if (temperature <= 0.01f) {
            llama_sampler_chain_add(sampler.get(), llama_sampler_init_greedy());
        } else {
            llama_sampler_chain_add(sampler.get(), llama_sampler_init_top_k(40));
            llama_sampler_chain_add(sampler.get(), llama_sampler_init_top_p(0.92f, 1));
            llama_sampler_chain_add(sampler.get(), llama_sampler_init_temp(std::min(temperature, 1.2f)));
            llama_sampler_chain_add(sampler.get(), llama_sampler_init_dist(LLAMA_DEFAULT_SEED));
        }
        std::unique_ptr<llama_batch_ext, decltype(&llama_batch_ext_free)> batch(
            llama_batch_ext_init(ctx.get()), llama_batch_ext_free);
        if (!batch) return -5;
        int offset = 0;
        auto process = [&](const llama_token * tokens, int size) {
            llama_batch_ext_clear(batch.get());
            for (int i = 0; i < size; ++i) {
                int idx = llama_batch_ext_add_token(batch.get(), 0, tokens[i]);
                const llama_pos pos = offset + i;
                if (idx < 0 || !llama_batch_ext_set_pos(batch.get(), idx, &pos)) return false;
            }
            if (!llama_batch_ext_set_output_logits(batch.get(), size - 1, true)) return false;
            offset += size;
            return llama_process(ctx.get(), LLAMA_PROCESS_TYPE_DECODE, batch.get()) == 0;
        };
        while (offset < length) {
            if (cancelled(job)) return -1;
            if (!process(input.data() + offset, std::min(128, length - offset))) return cancelled(job) ? -1 : -4;
        }
        int written = 0;
        for (int i = 0; i < limit; ++i) {
            if (cancelled(job)) return -1;
            llama_token next = llama_sampler_sample(sampler.get(), ctx.get(), -1);
            if (llama_vocab_is_eog(vocab, next)) break;
            int bytes = llama_token_to_piece(vocab, next, out + written, capacity - written, 0, false);
            if (bytes < 0 || bytes > capacity - written) return -4;
            written += bytes;
            job->count.store(i+1);
            if (i + 1 < limit && !process(&next, 1)) return cancelled(job) ? -1 : -4;
        }
        return written;
    } catch (const std::bad_alloc &) { return -5; }
      catch (...) { return -4; }
}
