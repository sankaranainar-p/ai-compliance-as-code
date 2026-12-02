# Calibration Results (Legacy Fallback-Imputed — Not Used in Manuscript)

`metrics.json` in this directory is retained strictly for archival reproducibility of the legacy 881-instance `llama3.2` run.

**Important:** In that initial run, per-finding LLM confidences were not persisted (`llm_confidence: null` across all 881 clean records). Legacy `harness/export_calibration.py` silently imputed `0.85` for non-empty predictions and `0.50` for empty predictions, yielding the two-level bin means (`0.50, 0.50, 0.5716, 0.85, 0.85`), `ECE = 0.6451`, `MCE = 0.8386`, `Brier = 0.4478`, and `RES/UNC = 0.020`.

Because those numbers reflect the two-point fallback rule rather than genuine verbalized LLM probabilities, **they are excluded from the manuscript**. `harness/export_calibration.py` now fails loudly when confidence is missing unless `--allow-imputation` is explicitly passed.
