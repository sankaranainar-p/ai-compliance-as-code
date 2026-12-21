# AI Compliance-as-Code

[![CI](https://github.com/sankaranainar-p/ai-compliance-as-code/actions/workflows/ci.yml/badge.svg)](https://github.com/sankaranainar-p/ai-compliance-as-code/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/badge/coverage-pytest--cov_in_CI-brightgreen.svg)](https://github.com/sankaranainar-p/ai-compliance-as-code/actions/workflows/ci.yml)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24727093.svg)](https://doi.org/10.5281/zenodo.24727093)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

## Purpose

Hybrid symbolic-neural pipelines are widely proposed to combine the deterministic precision of static code analyzers with the semantic breadth of Large Language Models (LLMs) for automated regulatory compliance detection. This repository investigates when selective arbitration between a symbolic analyzer and an LLM can—and cannot—improve **exact-match multi-label** compliance detection accuracy or compute efficiency.

Evaluating paired symbolic AST and neural LLM (`Ollama llama3.2:latest`, 3B, $T=0.0$) predictions across **881 clean instances** of GDPR-Bench-Android (alongside leak-controlled audit reconstructability experiments), the accompanying manuscript establishes three main findings:

1. **Exact-Match Complementarity Sparsity Bound:** Although the symbolic and neural detectors disagree on **55.51%** of instances ($489/881$) and partial-hit localization ($\ge 1$ correct article) reaches **22.25%** complementary hits ($196/881$), under strict exact-match multi-label recovery they exhibit complementary correctness on only **2.16%** ($19/881$, McNemar $p = 0.6464$). Under non-abstaining Dynamic Classifier Selection, exact-match accuracy headroom is strictly bounded by complementary correctness.
2. **Post-Hoc Routing Accounting Hazard:** Under $5 \times 3$ nested cross-validation, cost-sensitive arbitration yields an unobservable mean cost difference of **0.0055%** ($2.0582$ vs. $2.0584$, Wilcoxon $W = 1.0, p = 1.0000$), differing on a single avoided static false positive. Naive accounting that credits neural token savings ($c_L$) whenever $F_L \subseteq F_S$ spuriously reports $\approx 0.28\%$ compute savings ($p < 10^{-80}$) even though evaluating the routing condition requires invoking the LLM first.
3. **Audit Reconstructability:** Under leak-controlled evaluation, provenance-based verdict reconstructability drops to **25.0%** on synthetic fixtures and **45.9%** on 887 real snippets (below the 49.8% baseline).

> **Note on Calibration:** In the initial 881-instance `llama3.2` run, per-finding confidences were not persisted in the legacy checkpoint schema and fell back to a two-point imputation (`0.85`/`0.50`). `harness/export_calibration.py` now fails loudly when confidence is missing, and `harness/run_multimodel_bench.py` supports continuous verbalized confidence elicitation across larger models as future work.

---

## Repository Contents

### Core Replication Artifacts

| Path | Description |
| :--- | :--- |
| `arbitration/` | Arbitration policies (cost-sensitive router, fixed-confidence router, Dynamic Classifier Selection oracle, base strategy interfaces). |
| `detectors/` | Symbolic AST analyzer and neural LLM detector wrappers. |
| `scanner/` | Tree-sitter static compliance scanner for Java/Kotlin source code. |
| `rules/` | Declarative compliance rule sets (`gdpr.json`, `mica.json`, `pci_dss.json`). |
| `audit/` | W3C PROV receipt generation, audit sink, and leak-controlled verdict reconstruction. |
| `harness/` | Reproducible benchmark runners (`align_predictions.py`, `complementarity.py`, `arbitration_bench.py`, `export_calibration.py`, `reconstruction_bench.py`, `run_multimodel_bench.py`) and manuscript artifact/validation scripts. |
| `prompts/` | System and user prompt templates for LLM compliance detection and confidence elicitation. |
| `data/` | Serialized GDPR Task 2 benchmark snippets (`gdpr_task2.jsonl`) derived from GDPR-Bench-Android (MIT License; see [data/THIRD_PARTY_LICENSES.md](data/THIRD_PARTY_LICENSES.md)). |
| `results/` | Serialized paired predictions (`gdpr_aligned_paired.json`), nested-CV routes (`arbitration/routes.jsonl`), and empirical metrics for all experiments. |
| `paper/` | LaTeX manuscript sources (`main.tex` in IEEEtran format, `main_emse.tex` formatted for *Empirical Software Engineering*, `sections/`, `artifacts/`, `references.bib`), compiled `main.pdf`, and self-contained verification runner (`paper/verify_from_paper.py`). See [paper/README.md](paper/README.md) for manuscript details. |
| `tests/` | Regression, metric soundness, calibration, reconstruction, and manuscript invariant test suite. |

### Auxiliary Prototypes

| Path | Description |
| :--- | :--- |
| `api/` | FastAPI service and fallback orchestration prototype for interactive compliance scanning. |
| `extension/` | VS Code extension prototype for in-editor compliance checks. |

---

## Quickstart & Verification

```bash
# Install the pinned environment in one command (Python 3.10–3.12; CI uses 3.11)
make install

# Run the full verification gate (pytest suite, 25 manuscript invariants, and LaTeX validation)
make verify

# Or run the pytest suite alone
make test
```

For containerized reproduction (`Dockerfile`), claims-to-artifact mappings, and SHA-256 dataset checksums, see [REPRODUCIBILITY.md](REPRODUCIBILITY.md). For LLM provider configuration and run-manifest provenance (`provider`, `model`, `model_digest`), see [docs/providers.md](docs/providers.md).

---

## Related Work

The empirical limits established in this repository—specifically **exact-match complementarity sparsity** (2.16% oracle headroom) and **post-hoc routing accounting hazards**—demonstrate that post-hoc probabilistic routing over LLM outputs cannot reliably bound compliance risk or save inference compute. Those findings directly motivated the purely deterministic runtime invariant engine in [agent-invariant-eval](https://github.com/sankaranainar-p/agent-invariant-eval), which replaces confidence-gated neural arbitration with formal, deterministic runtime policy checks.

---

## Dataset Attribution

The benchmark snippets in `data/gdpr_task2.jsonl` are derived from **GDPR-Bench-Android** (Ran et al., 2025; arXiv:2511.00619) and redistributed under its upstream **MIT License** (`Copyright (c) 2025 GDPR-Bench-Android Contributors`). See [data/THIRD_PARTY_LICENSES.md](data/THIRD_PARTY_LICENSES.md) for the full license text.

---

## Citation

If you use this codebase, benchmark results, or findings in your work, please cite the accompanying manuscript:

```bibtex
@article{parmasivan2026arbitration,
  title   = {When Arbitration Cannot Help: Complementarity Sparsity and Oracle Ceilings in Exact-Match Hybrid Regulatory Compliance Detection},
  author  = {Parmasivan, Sankaranainar},
  journal = {Empirical Software Engineering (Manuscript in preparation)},
  year    = {2026},
  doi     = {10.5281/zenodo.24727093},
  url     = {https://github.com/sankaranainar-p/ai-compliance-as-code}
}
```

See also [CITATION.cff](CITATION.cff).

---

## License

This project is released under the [Apache License 2.0](LICENSE).
