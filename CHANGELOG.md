# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- `SECURITY.md` and `CHANGELOG.md`.

## [1.0.0] - 2026-11-30

ICDLAI 2026 camera-ready replication package and benchmark release.

### Added
- `README.md`, `LICENSE` (Apache-2.0), `CITATION.cff`, `CONTRIBUTING.md`, and GitHub Actions CI workflow (`.github/workflows/`).
- Verified benchmark harness (`harness/`), paired symbolic AST + neural LLM predictions on 881 GDPR-Bench-Android instances (`results/`), nested-CV arbitration routing (`arbitration/`), zero-shot MiCA policy transfer benchmark, and leak-controlled W3C PROV verdict reconstruction (`audit/`).
- Self-contained paper verification runner (`paper/verify_from_paper.py`), LaTeX cross-reference/artifact validator (`harness.validate_paper`), and 302-test regression and invariant suite (`tests/`).
- FastAPI service (`api/`), Tree-sitter Java/Kotlin compliance scanner (`scanner/`), declarative rule sets (`rules/`), and VS Code extension prototype (`extension/`).

### Changed
- Cleaned up intermediate results, generated `.bbl` build artifacts, and hardcoded local paths.
- Reconciled empty-LLM subset accounting and serialized `results/arbitration/routes.jsonl`.
