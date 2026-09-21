#!/usr/bin/env bash
# paper/run_tests.sh — Convenience script to run tests and verification from paper/
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
REPO_ROOT="$(dirname "$DIR")"

echo "======================================================="
echo "Running complete test suite (302 tests) from paper/ ..."
echo "Repository root: $REPO_ROOT"
echo "======================================================="

python3 "$DIR/verify_from_paper.py"
