# Contributing

Contributions, bug reports, and replication feedback are welcome.

## Development Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pip install numpy scipy scikit-learn matplotlib networkx
```

## Running Verification

Before opening a pull request, please verify that all tests and manuscript checks pass:

```bash
pytest
python3 -m harness.validate_paper
python3 paper/verify_from_paper.py
```

## Guidelines

- Keep changes focused and include unit tests for new behavior or bug fixes.
- Do not commit API keys, `.env` files, or machine-specific absolute paths.
- If modifying benchmark metrics or tables, regenerate artifacts via `harness/` and ensure `paper/verify_from_paper.py` reports zero errors.
