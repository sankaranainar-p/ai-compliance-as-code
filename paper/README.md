# Manuscript Directory & Replication Guide

This directory (`paper/`) contains the LaTeX source files, compiled PDFs, and empirical publication artifacts for the paper:
> **"When Arbitration Cannot Help: Complementarity Sparsity and Oracle Ceilings in Exact-Match Hybrid Regulatory Compliance Detection"**

---

## 1. Repository Layout & Directory Structure

The research codebase is organized with the empirical evaluation harnesses, test suites, and serialized datasets located at the repository root (`../`), while the manuscript source is isolated in `paper/`:

```
ai-compliance-as-code/                     <-- REPOSITORY ROOT
├── paper/                                 <-- THIS DIRECTORY (Manuscript)
│   ├── main.tex                           <-- Master LaTeX document (IEEEtran style, compiled via tectonic)
│   ├── main_emse.tex                      <-- EMSE / Springer Nature submission manuscript (sn-jnl style)
│   ├── main.pdf                           <-- Compiled 21-page publication PDF
│   ├── macros.tex                         <-- Centralized benchmark constants & metrics
│   ├── references.bib                     <-- Complete bibliography (38/38 cited references)
│   ├── sections/                          <-- Modular LaTeX section files (01 through 07)
│   ├── artifacts/                         <-- Publication tables (Table 1 through 5) and Figures (1 through 4)
│   ├── verify_from_paper.py               <-- Self-contained replication & test runner (runs from paper/)
│   └── README.md                          <-- This replication guide
├── tests/                                 <-- Complete Pytest Test Suite (302 test items)
├── harness/                               <-- Benchmark compilation, evaluation, and artifact generators
├── results/                               <-- Serialized benchmark datasets and metrics
│   ├── gdpr_aligned_paired.json           <-- 881 clean paired detector predictions (ground truth)
│   ├── arbitration/metrics.json           <-- 5x3 Nested CV arbitration results & hypothesis testing
│   ├── calibration/metrics.json           <-- Murphy decomposition & reliability metrics
│   └── reconstruction/metrics.json        <-- Leak-controlled verdict reconstructability
├── rules/                                 <-- Static compliance rule definitions
├── detectors/                             <-- AST symbolic analyzer and LLM detector interfaces
├── pytest.ini                             <-- Pytest configuration (anchored at repository root)
└── requirements.txt                       <-- Python environment dependencies
```

---

## 2. Verification from Inside `paper/`

To verify the benchmark metrics and run all 302 tests directly from within this `paper/` directory:

```bash
# From within the paper/ directory:
python3 verify_from_paper.py
```

This single command automatically:
1. **Recounts Finding-Set Disagreements & Bypass Math:** Reads `../results/gdpr_aligned_paired.json` and verifies the exact 489 count ($55.51\%$) and 493 empty-neural / 497 subset counts.
2. **Audits All 22 Manuscript Invariants:** Scans `main.tex`, `main_emse.tex`, `sections/*.tex`, and `artifacts/table3_policy_comparison.tex`.
3. **Executes All 302 Tests:** Invokes pytest anchored at the repository root, verifying 100% pass rate.

---

## 3. Verification from Repository Root

If you are at the repository root (`ai-compliance-as-code/`), you can execute each verification step individually:

```bash
# 1. Run the full 302-test regression suite:
pytest -v

# 2. Compile the master manuscript (produces paper/main.pdf):
python3 -m harness.compile_paper

# 3. Validate manuscript cross-references, citations, and table/figure bindings:
python3 -m harness.validate_paper

# 4. Run the complete recount and invariant verification:
python3 paper/verify_from_paper.py
```

---

## 4. The 489 Recount Breakdown & Methodological Hazard

### Finding-Set Prediction Disagreement ($F_S \neq F_L$):
Evaluating the serialized predictions of the symbolic AST analyzer ($F_S$) and LLM ($F_L$) across all $N = 881$ paired instances:

| Metric | Instance Count | Percentage |
| :--- | :---: | :---: |
| **Total Clean Paired Instances ($N$)** | **881** | **100.00%** |
| **Finding Sets Differ ($F_S \neq F_L$)** | **489** | **55.51%** |
| **Finding Sets Identical ($F_S == F_L$, Agreement $\mathcal{M}$)** | **392** | **44.49%** |
| $\quad\bullet$ Consensus null ($F_S = F_L = \emptyset$) | 388 | 44.04% |
| $\quad\bullet$ Consensus non-null ($F_S = F_L \neq \emptyset$) | 4 | 0.45% |
| **Neural Detector Emits Empty Findings ($F_L = \emptyset$)** | **493** | **55.96%** |
| $\quad\bullet$ Consensus null ($F_S = F_L = \emptyset$) | 388 | 44.04% |
| $\quad\bullet$ Disagreement where $F_L = \emptyset$ ($F_L \subset F_S$) | 105 | 11.92% |
| $\quad\bullet$ Sum: $388 + 105 =$ | 493 | 55.96% |
| **Subset Condition ($F_L \subseteq F_S$)** | **497** | **56.41%** |
| $\quad\bullet$ All empty LLM instances ($F_L = \emptyset$) | 493 | 55.96% |
| $\quad\bullet$ Consensus non-null ($F_S = F_L \neq \emptyset$) | 4 | 0.45% |
| $\quad\bullet$ Sum: $493 + 4 =$ | 497 | 56.41% |
| **Disagreement Breakdown ($F_S \neq F_L$, $N = 489$):** | | |
| $\quad\bullet$ $F_L = \emptyset$ and $F_S \neq \emptyset$ | 105 | 11.92% |
| $\quad\bullet$ $F_S = \emptyset$ and $F_L \neq \emptyset$ | 361 | 40.98% |
| $\quad\bullet$ Both $F_S, F_L \neq \emptyset$ but differ | 23 | 2.61% |

### Execution-Channel Accounting and the Methodological Hazard:
Policy 1 takes the union: $\mathcal{F}_{\text{P1}}(x) = F_S(x) \cup F_L(x)$.
Policy 4 routes to symbolic analysis: $\mathcal{F}_{\text{P4}}(x) = F_S(x)$.
Whenever $F_L(x) = \emptyset$, the union simplifies to $F_S(x) \cup \emptyset = F_S(x)$, meaning Policy 4 and Policy 1 emit **strictly identical predictions**:
- **493 instances** where the neural detector emits empty findings ($F_L = \emptyset$): 388 consensus null + 105 where $F_L = \emptyset \subset F_S$.
- Policy 4 routes all 493 instances to symbolic ($F_S$), matching Policy 1's prediction ($F_S$).
- The broader subset condition $\{F_L \subseteq F_S\}$ comprises **497 instances** (the 493 empty-neural instances plus 4 consensus non-null instances that Policy 4 routes to neural).

**Accounting Fallacy Hazard:**
If a pipeline credits routing to $S$ on these instances with bypassing neural token cost $c_L = 0.01$, it would spuriously claim $\approx 0.28\%$ compute savings at $p < 10^{-80}$. However, because Policy 4 computes conditional risk $R(L \mid x)$ directly from the LLM's candidate findings $F_L(x)$ and verbalized confidence $\hat{p}_L(x)$, the neural model was necessarily invoked on every instance prior to routing. When $c_L = 0.01$ is charged on every instance where routing reads neural outputs:
- Token savings are **zero** on all 881 instances ($c_L$ is charged across all instances).
- The sole cost difference is on **1 instance** where routing to neural avoids a static false positive (Article 32) carried by Policy 1's union ($c_{FP} = 0.10$).
- **Total instances Policy 4 is cheaper than Policy 1:** $\mathbf{1 \text{ instance}}$ (cost difference $0.10 / 881 \approx 0.000114$).
- **Total instances tied with Policy 1:** $881 - 1 = \mathbf{880 \text{ instances}}$.
- **Wilcoxon signed-rank test:** $W = 1.0, p = 1.0000$ (non-significant).
- **Takeaway:** When routing depends on neural output, arbitration buys neither correctness nor compute.

---

## 5. Submission Documents

This directory maintains two manuscript entrypoints sharing the same modular sections (`sections/01_introduction.tex` through `sections/07_conclusion.tex`), centralized benchmark macros (`macros.tex`), bibliography (`references.bib`), and generated tables/figures (`artifacts/`):

- **IEEEtran Working Manuscript — [`main.tex`](main.tex):** Master IEEEtran manuscript (`\documentclass[10pt,journal,compsoc]{IEEEtran}`) compiled via Tectonic into `main.pdf` (21 pages).
- **EMSE Journal Manuscript — [`main_emse.tex`](main_emse.tex):** Journal submission wrapper formatted for *Empirical Software Engineering* (EMSE) using Springer Nature's `sn-jnl.cls` template (`\documentclass[pdflatex,sn-basic,Numbered]{sn-jnl}`).

> **Preprint / Published Version & Compiled PDFs Notice:** The archival artifact is deposited on Zenodo ([DOI: 10.5281/zenodo.24727093](https://doi.org/10.5281/zenodo.24727093)); a link to the published journal version / preprint will be added here upon publication. If compiled PDFs (`paper/main.pdf`, `paper/main_emse.pdf`) are removed to comply with publisher copyright rules or double-blind review anonymity, both PDFs can be regenerated directly from the LaTeX sources via `tectonic --outdir paper paper/main.tex` and `tectonic --outdir paper paper/main_emse.tex`.
