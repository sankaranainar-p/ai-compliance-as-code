# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [1.1.0] - 2026-12-01

### Changed
- Removed all fallback-imputed calibration claims (ECE, MCE, REL, RES, UNC, Brier, and RES/UNC) from the manuscript body (Sections 3–6), retaining an explicit limitation note in Section 4 and adding `results/calibration/README.md` to document that archived `results/calibration/metrics.json` is fallback-imputed and excluded from the paper.
- Restructured evaluation research questions to RQ1–RQ3 (removed calibration RQ3 and renumbered Audit Sufficiency & Verdict Reconstructability from RQ4 to RQ3; updated remaining `Contribution C4` labels to `Contribution C3`).
- Documented in Section 4 (RQ2) that Policy 4's routing under the legacy two-point fallback reduces to the deterministic rule "use $F_L$ if non-empty, else $F_S$".
- Removed unused calibration artifacts (`paper/artifacts/table4_calibration_decomposition.tex`, `figure1_reliability_diagram`, `figure2_risk_coverage`) and unused calibration macros in `paper/macros.tex`.

### Added
- Regression test (`test_no_imputed_calibration_claims_in_paper_tex`) failing if any `.tex` file under `paper/` contains `0.6451`, `RES/UNC = 0.020`, or `ECE =`.
- `results/calibration/README.md` archival provenance notice.
- `SECURITY.md` and `CHANGELOG.md`.

## [1.0.0] - 2026-11-30

Initial replication package and benchmark release.

### Added
- `README.md`, `LICENSE` (Apache-2.0), `CITATION.cff`, `CONTRIBUTING.md`, and GitHub Actions CI workflow (`.github/workflows/`).
- Verified benchmark harness (`harness/`), paired symbolic AST + neural LLM predictions on 881 GDPR-Bench-Android instances (`results/`), nested-CV arbitration routing (`arbitration/`), zero-shot MiCA policy transfer benchmark, and leak-controlled W3C PROV verdict reconstruction (`audit/`).
- Self-contained paper verification runner (`paper/verify_from_paper.py`), LaTeX cross-reference/artifact validator (`harness.validate_paper`), and 302-test regression and invariant suite (`tests/`).
- FastAPI service (`api/`), Tree-sitter Java/Kotlin compliance scanner (`scanner/`), declarative rule sets (`rules/`), and VS Code extension prototype (`extension/`).

### Changed
- Cleaned up intermediate results, generated `.bbl` build artifacts, and hardcoded local paths.
- Reconciled empty-LLM subset accounting and serialized `results/arbitration/routes.jsonl`.
