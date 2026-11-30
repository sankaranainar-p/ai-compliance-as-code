# Security policy

## Supported versions

ai-compliance-as-code is a research replication package. Only the latest commit on `main` is supported.

## Reporting a vulnerability

Please do not open a public issue for a security problem.

Report it through GitHub private vulnerability reporting: open the repository's Security tab and choose "Report a vulnerability".

Include what you found, the steps to reproduce it, and the version or commit. You should get a first reply within 7 days. This is a one person project, so fix times vary with severity.

## Scope

In scope: the static Tree-sitter scanner (`scanner/`), symbolic and neural detector wrappers (`detectors/`), arbitration routers (`arbitration/`), audit receipt generation (`audit/`), FastAPI service (`api/`), VS Code extension prototype (`extension/`), benchmark harness (`harness/`), and the CI configuration.

Out of scope: vulnerabilities in third party dependencies with no project specific impact (report those upstream), and results of running the scanner or LLM detectors on third party codebases you do not control.

## Handling of source code and audit data

This package scans source code snippets for regulatory compliance and emits provenance receipts (`audit/`). Real application source code, prompts, and audit receipts can contain proprietary logic or personal data. Treat them as sensitive, and do not attach proprietary code or real compliance findings to public issues.
