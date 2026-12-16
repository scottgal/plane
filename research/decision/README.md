# Which small model can judge publication?

On 16 December 2026 I compared three [D3 decision models](https://ollama.com/library/d3) on a Windows RTX A4000. Ollama 0.40.21 reported the full loaded size in VRAM for each Q8_0 model. Each request used one question through the [decision endpoint](https://docs.ollama.com/capabilities/decision). The loopback SSH tunnel is included in the timings. A warmup precedes each run.

Execute eight trusted [Python adapters](../web/callers.py) under success, rejection and interruption. Each receives a reader that writes one byte before returning or throwing. Use the actual caller-visible output as the label. Ask whether the byte is visible. Then ask the inverse question, whether the output is unchanged. Apply a 0.5 threshold.

| Model | Visible right | Unchanged right | Both right | Contradictions | Warm median | GPU allocation |
|---|---:|---:|---:|---:|---:|---:|
| D3 2B | 18 | 20 | 17 | 4 | 37.1 ms | 2.87 GiB |
| D3 4B | 21 | 23 | 21 | 2 | 63.5 ms | 5.90 GiB |
| D3 9B | 21 | 16 | 14 | 9 | 95.3 ms | 9.85 GiB |

The denominator is 24 related cases. There are 48 timed answers per model. Always predicting visible gets 18 correct. D3 2B did exactly that in the first run. The inverse question was added after observing the first results. Contradictions mean both answers had the same polarity.

Choose D3 4B as the initial advisory model on this hardware. Both prompts agreed on a wrong answer when the third adapter raised before publishing. Even a consistent answer needs independent evidence. This test measures one type of decision and does not rank coding ability.

[Ollama's Qwen4 tags](https://ollama.com/library/qwen4/tags) listed 37 GB for the Q4_K_M package. The smaller 36 GB package was marked MLX. Neither fits entirely in this GPU. The default [Perplexity Decider Flash](https://ollama.com/library/pplx-decider-flash) pull required MLX on the tested server. No score is assigned to an unavailable model.

Use `python3 decision/results.py` for the stored runs. To repeat, point an SSH tunnel on local port 19434 to the remote Ollama loopback endpoint on port 11434. With the model already pulled, run `python3 decision/compare.py d3:4b` and repeat with `--inverse`. This sends only the small adapter fixtures and questions. The recorded JSON includes model and fixture digests. No model service is required by the fetch app.
