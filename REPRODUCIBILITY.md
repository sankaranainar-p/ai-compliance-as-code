# Artifact Evaluation & Reproducibility Guide

This guide documents how to independently verify all claims, statistical tests, LaTeX tables/figures, and compiled manuscripts in `ai-compliance-as-code` (Zenodo DOI: `10.5281/zenodo.24727093`).

---

## 1. Environment & Resource Requirements

- **OS:** Linux (`ubuntu-latest` verified in CI) or macOS
- **Python:** 3.10–3.12 (CI and Docker use **Python 3.11**)
- **LaTeX Engine:** [Tectonic](https://tectonic-typesetting.github.io/) (or TeXLive with `IEEEtran.cls` and `paper/sn-jnl.cls`)
- **Hardware:** Standard CPU (no GPU required for offline verification of serialized predictions; local Ollama inference requires ~8–24 GB RAM depending on model size)
- **Expected Runtime (`make verify`):** ~15–30 seconds on CPU

---

## 2. One-Command Reproduction

### Local Python Environment
```bash
make install
make verify
```

### Containerized Reproduction (Docker)
```bash
docker build -t ai-compliance-as-code .
docker run --rm ai-compliance-as-code
```

### Manuscript Compilation
```bash
# IEEEtran working manuscript (21 pages)
tectonic --outdir paper paper/main.tex

# Empirical Software Engineering (EMSE / Springer Nature sn-jnl) manuscript (44 pages)
tectonic --outdir paper paper/main_emse.tex
```

---

## 3. Claims-to-Artifact Mapping

| Paper Claim / Result | Verification Command / Source | Serialized Artifact |
| :--- | :--- | :--- |
| **RQ1:** 489/881 (55.51%) finding-set disagreement; 19/881 (2.16%) exact-match complementarity; $C_{\text{both}} = 0$ ($P = 90.5\%$ under independence); McNemar $p = 0.6464$ | `python3 paper/verify_from_paper.py` | `results/gdpr_aligned_paired.json`, `results/complementarity/metrics.json`, `paper/artifacts/table1_complementarity.tex`, `paper/artifacts/table2_granularity.tex` |
| **RQ1 (Partial-Hit):** 81/881 static hits, 139/881 LLM hits, 12 joint, 196/881 (22.25%) complementary hits | `pytest tests/test_complementarity.py` | `results/gdpr_aligned_paired.json` |
| **RQ2:** $5 \times 3$ Nested CV Policy 4 mean cost `2.0582` vs Policy 1 `2.0584` (`0.0055%`, 1 avoided static FP, 880 ties, Wilcoxon $W = 1.0, p = 1.0000$); 0 token savings under post-hoc routing | `python3 paper/verify_from_paper.py` | `results/arbitration/metrics.json`, `results/arbitration/routes.jsonl`, `paper/artifacts/table3_policy_comparison.tex`, `paper/artifacts/figures/figure3_pareto_frontier.pdf` |
| **RQ3:** Leak-controlled verdict reconstructability drops from 90.0% to 25.0% (synthetic fixture) and 45.9% on 887 real snippets (below 49.8% baseline) | `pytest tests/test_reconstruction.py tests/test_decoupled_verifier.py` | `results/reconstruction/metrics.json`, `paper/artifacts/table5_reconstructability_ablation.tex`, `paper/artifacts/figures/figure4_prov_dag.pdf` |
| **Calibration Guard:** Fail-loud guards prevent silent fallback imputation in both calibration export and Policy 4 router | `pytest tests/test_calibration.py tests/test_arbitration.py` | `harness/export_calibration.py`, `arbitration/cost_router.py`, `results/calibration/README.md` |
| **Manuscript Integrity:** 25 content invariants, 0 fallback calibration strings in `.tex`, 100% citation & cross-reference resolution | `python3 -m harness.validate_paper paper/main.tex` & `paper/main_emse.tex` | `paper/main.pdf`, `paper/main_emse.pdf` |

---

## 4. Artifact Integrity Checksums (SHA-256)

```text
4ae4454a3a0f24a53f182869e5046fc6d17a2b9be4ef2bad11fc751827793413  data/gdpr_task2.jsonl
40aebb26c164775f4d076f100fb592d784774b2ffe20459588e9f1c8d1e07998  results/gdpr_aligned_paired.json
5508abfeca8555ea6a814122aa2f787dfa33b10f3aa4ba9ed4ba0489d15e0e4b  results/arbitration/metrics.json
b89311909708b3c4a2d883a4a7870df51ea5fc4631dd91cde2e8859a16e2a41b  results/arbitration/routes.jsonl
458fb24a548ce6e792bc85f07344e9ca02c7be03ff45bc675c41186ec132d745  results/complementarity/metrics.json
0ee0488a841d014db73c5e2bb1cbb3725b0aae3429a66ce1848bda166174b57b  results/reconstruction/metrics.json
```
