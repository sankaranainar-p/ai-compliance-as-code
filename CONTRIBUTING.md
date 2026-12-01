# Contributing

Contributions, bug reports, and replication feedback are welcome.

## Development Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
make install
```

## Running Verification

Before opening a pull request, please verify that all tests, manuscript invariants, and LaTeX checks pass:

```bash
make verify
```

## Guidelines

- Keep changes focused and include unit tests for new behavior or bug fixes.
- Do not commit API keys, `.env` files, or machine-specific absolute paths.
- If modifying benchmark metrics or tables, regenerate artifacts via `harness/` and ensure `make verify` reports zero errors.
