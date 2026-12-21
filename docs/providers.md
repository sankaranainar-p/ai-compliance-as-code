# LLM Providers & Run Provenance

## Published Paper Baseline Provider

All serialized neural predictions and empirical tables reported in the accompanying manuscript (`results/gdpr_full_887_llm/`, `results/gdpr_aligned_paired.json`, `results/complementarity/`, and `results/arbitration/`) were produced using the **original local Ollama provider**:

| Field | Value |
| :--- | :--- |
| **Provider** | `ollama` (local inference via `http://localhost:11434`) |
| **Model** | `llama3.2:latest` (~3B parameters) |
| **Local Model Digest** | `a80c4f17acd5` |
| **Decoding Temperature** | `0.0` (greedy decoding) |
| **Prompt Template** | Condensed JSON-array compliance prompt (`prompts/system_prompt.py`, `prompt_version: v1`) |

No cloud API provider was used to generate the 881-instance baseline numbers reported in the manuscript.

---

## Optional Providers (Follow-Up & Scaling Studies)

The repository also supports three optional cloud providers (plus larger local Ollama models) in `api/main.py` and `harness/run_multimodel_bench.py` for follow-up scaling and verbalized-confidence calibration studies:

| Provider (`LLM_PROVIDER`) | Default Model | Required Env Vars | Notes |
| :--- | :--- | :--- | :--- |
| `ollama` *(baseline)* | `llama3.2:latest` | `OLLAMA_MODEL`, `OLLAMA_BASE_URL` | Used for all published baseline numbers. Also supports local scaling (`llama3.1:latest`, `qwen3.8:27b` with `"think": false`). |
| `anthropic` *(optional)* | `claude-sonnet-4-5` | `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | Messages API via `anthropic` SDK at `ANTHROPIC_TEMPERATURE=0.0`. |
| `gemini` *(optional)* | `gemini-2.5-flash` | `GEMINI_API_KEY` (or `GOOGLE_API_KEY`), `GEMINI_MODEL` | Google `generateContent` REST API via `httpx` with `responseMimeType: application/json`. |
| `deepinfra` *(optional)* | `deepseek-ai/DeepSeek-V3` | `DEEPINFRA_API_KEY`, `DEEPINFRA_MODEL` | OpenAI-compatible REST endpoint via `httpx`; automatically strips `<think>...</think>` blocks for reasoning models (e.g., DeepSeek-R1). |

Example heterogeneous multi-provider run (resumable, checkpointed per snippet):

```bash
python3 -m harness.run_multimodel_bench \
  --models deepinfra:deepseek-ai/DeepSeek-V3 anthropic:claude-sonnet-4-5 gemini:gemini-2.5-flash \
  --output-dir results/multimodel
```

---

## Run Manifest Provenance Schema

Every evaluation run executed through `harness/evaluate.py` or `harness/run_multimodel_bench.py` records a structured provenance block in `metrics.json` under `evaluation_config`:

```json
{
  "provider": "ollama",
  "model": "llama3.2:latest",
  "model_digest": "a80c4f17acd5",
  "temperature": 0.0,
  "prompt_version": "v1",
  "timestamp_utc": "2026-12-21T00:00:00+00:00"
}
```

- For `ollama` runs, `model_digest` is resolved automatically from the local Ollama `/api/show` metadata (or `MODEL_DIGEST` env override) and falls back to `"unpinned"` when running offline.
- For `static` runs, `model_digest` records the SHA-256 prefix of `rules/gdpr.json`.
- For cloud providers (`anthropic`, `gemini`, `deepinfra`), `model_digest` records the exact pinned `provider:model` snapshot identifier (or explicit `MODEL_DIGEST` env override).
