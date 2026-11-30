# AI Compliance-as-Code

**Replication package and benchmark harness for the accepted ICDLAI 2026 paper:**

> **When Arbitration Cannot Help: Complementarity Sparsity and Oracle Ceilings in Hybrid Symbolic-Neural Regulatory Compliance Detection**
> Sankaranainar Paramasivan — *ICDLAI 2026* (Accepted)

---

## Purpose

Hybrid symbolic-neural pipelines are widely proposed to combine the deterministic precision of static code analyzers with the semantic breadth of Large Language Models (LLMs) for automated regulatory compliance detection. This repository investigates when selective arbitration between a symbolic analyzer and an LLM can—and cannot—improve compliance detection accuracy or compute efficiency.

Evaluating paired symbolic AST and neural LLM predictions across **881 clean instances** of GDPR-Bench-Android (with zero-shot policy transfer checks on MiCA and leak-controlled audit reconstructability experiments), the paper establishes four main findings:

1. **Complementarity Sparsity Bound:** Although the symbolic and neural detectors disagree on **55.51%** of instances ($489/881$), they exhibit complementary correctness on only **2.16%** ($19/881$, McNemar $p = 0.6464$). Under non-abstaining Dynamic Classifier Selection, exact-match accuracy headroom is strictly bounded by complementary correctness.
2. **Calibration Resolution Collapse:** Verbalized LLM confidence carries near-zero sorting resolution ($\text{RES}/\text{UNC} = 0.020$), violating the sorting-resolution precondition ($\ge 0.25$) required for effective selective deferral.
3. **Post-Hoc Routing Accounting Hazard:** Under $5 \times 3$ nested cross-validation, cost-sensitive arbitration yields an unobservable mean cost difference of **0.0055%** ($2.0582$ vs. $2.0584$, Wilcoxon $W = 1.0, p = 1.0000$), differing on a single avoided static false positive. Naive accounting that credits neural token savings ($c_L$) whenever $F_L \subseteq F_S$ spuriously reports $\approx 0.28\%$ compute savings ($p < 10^{-80}$) even though evaluating the routing condition requires invoking the LLM first.
4. **Audit Reconstructability:** Under leak-controlled evaluation, provenance-based verdict reconstructability drops to **25.0%** on synthetic fixtures and **45.9%** on 887 real snippets (below the 49.8% baseline).

---

## Repository Contents

| Path | Description |
| :--- | :--- |
| `arbitration/` | Arbitration policies (cost-sensitive router, fixed-confidence router, Dynamic Classifier Selection oracle, base strategy interfaces). |
| `detectors/` | Symbolic AST analyzer and neural LLM detector wrappers. |
| `scanner/` | Tree-sitter static compliance scanner for Java/Kotlin source code. |
| `rules/` | Declarative compliance rule sets (`gdpr.json`, `mica.json`, `pci_dss.json`). |
| `audit/` | W3C PROV receipt generation, audit sink, and leak-controlled verdict reconstruction. |
| `harness/` | Reproducible benchmark runners (`align_predictions.py`, `complementarity.py`, `arbitration_bench.py`, `export_calibration.py`, `reconstruction_bench.py`, `mica_transfer_bench.py`) and manuscript artifact/validation scripts. |
| `api/` | FastAPI service and fallback orchestration layer. |
| `prompts/` | System and user prompt templates for LLM compliance detection and confidence elicitation. |
| `data/` | Serialized GDPR Task 2 benchmark snippets (`gdpr_task2.jsonl`). |
| `results/` | Serialized paired predictions (`gdpr_aligned_paired.json`), nested-CV routes (`arbitration/routes.jsonl`), and empirical metrics for all experiments. |
| `paper/` | LaTeX manuscript sources (`main.tex`, `main_emse.tex`, `sections/`, `artifacts/`, `references.bib`), compiled `main.pdf`, and self-contained verification runner (`paper/verify_from_paper.py`). See [paper/README.md](paper/README.md) for manuscript details. |
| `tests/` | Regression, metric soundness, calibration, reconstruction, and manuscript invariant test suite (302 test items). |
| `extension/` | VS Code extension prototype for in-editor compliance checks. |

---

## Quickstart & Verification

```bash
# Install dependencies
pip install -r requirements-dev.txt
pip install numpy scipy scikit-learn matplotlib networkx

# Run the full test suite (302 test items)
pytest

# Run the paper recount, 25 manuscript invariants, and pytest suite
python3 paper/verify_from_paper.py

# Validate LaTeX cross-references, citations, and artifact bindings
python3 -m harness.validate_paper
```

---

## Citation

If you use this codebase, benchmark results, or findings in your work, please cite the ICDLAI 2026 paper:

```bibtex
@inproceedings{paramasivan2026arbitration,
  title     = {When Arbitration Cannot Help: Complementarity Sparsity and Oracle Ceilings in Hybrid Symbolic-Neural Regulatory Compliance Detection},
  author    = {Paramasivan, Sankaranainar},
  booktitle = {Proceedings of the International Conference on Deep Learning and Artificial Intelligence (ICDLAI 2026)},
  year      = {2026},
  doi       = {TODO},
  url       = {https://github.com/sankaranainar-p/ai-compliance-as-code}
}
```

See also [CITATION.cff](CITATION.cff).

---

## License

This project is released under the [Apache License 2.0](LICENSE).
