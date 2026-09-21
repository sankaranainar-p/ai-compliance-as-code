"""
harness/validate_paper.py — Comprehensive Master Manuscript Validator.

Recursively validates paper/main.tex across four global consistency checks:
  1. Citation Resolution: All \\cite{...} keys resolve in paper/references.bib.
  2. Cross-Reference Parity: All \\ref{...} and \\cref{...} keys resolve to \\label{...}.
  3. Artifact Ingestion: All referenced tables and figures exist on disk and have valid syntax.
  4. Delimiter Parity: Zero unescaped '%' signs, balanced braces, matched math mode delimiters,
     and balanced environments.

Usage:
  python -m harness.validate_paper
  python -m harness.validate_paper paper/main.tex
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from harness.validate_latex import LaTeXValidator, validate_latex_file


class ManuscriptValidator:
    """Recursively validates master LaTeX manuscript and all dependencies."""

    def __init__(self, main_path: Path) -> None:
        self.main_path = main_path.resolve()
        self.doc_root = self.main_path.parent
        self.errors: List[str] = []
        self.warnings: List[str] = []

        # Parsed state
        self.ingested_files: List[Path] = []
        self.labels: Dict[str, Path] = {}
        self.duplicate_labels: List[Tuple[str, Path, Path]] = []
        self.references: List[Tuple[str, Path, int]] = []
        self.citations: List[Tuple[str, Path, int]] = []
        self.table_inputs: List[Tuple[Path, Path]] = []  # (target_path, source_file)
        self.figure_inputs: List[Tuple[Path, Path]] = []  # (target_path, source_file)
        self.bib_keys: Set[str] = set()

    def resolve_input_path(self, target_str: str, current_file: Path) -> Optional[Path]:
        """Resolve a LaTeX \\input{...} or \\include{...} target to an existing Path."""
        clean_target = target_str.strip()
        candidates = [
            clean_target,
            clean_target + ".tex" if not clean_target.endswith(".tex") else clean_target,
        ]

        for cand in candidates:
            # 1. Try relative to current file's directory
            p1 = (current_file.parent / cand).resolve()
            if p1.is_file():
                return p1

            # 2. Try relative to document root (paper/)
            p2 = (self.doc_root / cand).resolve()
            if p2.is_file():
                return p2

        return None

    def resolve_figure_path(self, target_str: str, current_file: Path) -> Optional[Path]:
        """Resolve an \\includegraphics{...} path to an existing file."""
        clean_target = target_str.strip()
        candidates = [clean_target]
        if not any(clean_target.endswith(ext) for ext in [".pdf", ".png", ".jpg", ".eps"]):
            candidates.extend([clean_target + ".pdf", clean_target + ".png"])

        for cand in candidates:
            p1 = (current_file.parent / cand).resolve()
            if p1.is_file():
                return p1

            p2 = (self.doc_root / cand).resolve()
            if p2.is_file():
                return p2

        return None

    def load_bibliography_keys(self) -> None:
        """Parse all BibTeX citation keys in the paper's bibliography."""
        bib_path = self.doc_root / "references.bib"
        if not bib_path.is_file():
            self.errors.append(f"Bibliography file not found: {bib_path}")
            return

        content = bib_path.read_text(encoding="utf-8")
        matches = re.findall(r"@\w+\s*\{\s*([^,]+)\s*,", content)
        for key in matches:
            self.bib_keys.add(key.strip())

    def parse_file_recursive(self, file_path: Path) -> None:
        """Recursively parse a LaTeX file, resolving inputs and recording labels/refs/cites."""
        if file_path in self.ingested_files:
            return

        self.ingested_files.append(file_path)
        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception as e:
            self.errors.append(f"Could not read {file_path}: {e}")
            return

        lines = content.splitlines()

        for line_num, line in enumerate(lines, start=1):
            # Strip pure comment lines for scanning
            strip_line = line.strip()
            if strip_line.startswith("%"):
                continue

            code_text = line
            comment_idx = code_text.find("%")
            while comment_idx != -1:
                if comment_idx == 0 or code_text[comment_idx - 1] != "\\":
                    code_text = code_text[:comment_idx]
                    break
                comment_idx = code_text.find("%", comment_idx + 1)

            # 1. Scan \label{...}
            for m in re.finditer(r"\\label\{([^}]+)\}", code_text):
                lbl = m.group(1).strip()
                if lbl in self.labels:
                    self.duplicate_labels.append((lbl, self.labels[lbl], file_path))
                else:
                    self.labels[lbl] = file_path

            # 2. Scan \ref{...}, \cref{...}, \pageref{...}
            for m in re.finditer(r"\\(?:ref|cref|pageref)\{([^}]+)\}", code_text):
                raw = m.group(1)
                for k in raw.split(","):
                    ref_key = k.strip()
                    if ref_key:
                        self.references.append((ref_key, file_path, line_num))

            # 3. Scan \cite{...}
            for m in re.finditer(r"\\cite\{([^}]+)\}", code_text):
                raw = m.group(1)
                for k in raw.split(","):
                    cite_key = k.strip()
                    if cite_key:
                        self.citations.append((cite_key, file_path, line_num))

            # 4. Scan \includegraphics[...]{...}
            for m in re.finditer(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", code_text):
                fig_target = m.group(1).strip()
                resolved_fig = self.resolve_figure_path(fig_target, file_path)
                if resolved_fig:
                    self.figure_inputs.append((resolved_fig, file_path))
                else:
                    self.errors.append(
                        f"[{file_path.name}:{line_num}] Figure not found on disk: '{fig_target}'"
                    )

            # 5. Scan \input{...} and \include{...}
            for m in re.finditer(r"\\(?:input|include)\{([^}]+)\}", code_text):
                input_target = m.group(1).strip()
                resolved_input = self.resolve_input_path(input_target, file_path)
                if resolved_input:
                    if resolved_input.suffix == ".tex" or resolved_input.is_file():
                        self.table_inputs.append((resolved_input, file_path))
                        self.parse_file_recursive(resolved_input)
                else:
                    self.errors.append(
                        f"[{file_path.name}:{line_num}] Input target not found on disk: '{input_target}'"
                    )

    def check_citation_resolution(self) -> None:
        """Check 1: Assert every \\cite{key} exists in paper/references.bib."""
        for cite_key, src_file, line_num in self.citations:
            if cite_key not in self.bib_keys:
                self.errors.append(
                    f"[{src_file.name}:{line_num}] Unresolved citation key: '\\cite{{{cite_key}}}' "
                    f"is not defined in references.bib."
                )

    def check_cross_reference_parity(self) -> None:
        """Check 2: Assert every \\ref{key} and \\cref{key} resolves to an explicit \\label{key}."""
        # Check duplicates
        for lbl, original_file, dup_file in self.duplicate_labels:
            self.errors.append(
                f"Duplicate label '\\label{{{lbl}}}' found in {dup_file.name}, already defined in {original_file.name}."
            )

        # Check unresolved refs
        for ref_key, src_file, line_num in self.references:
            if ref_key not in self.labels:
                self.errors.append(
                    f"[{src_file.name}:{line_num}] Dangling cross-reference: '\\ref{{{ref_key}}}' "
                    f"has no matching \\label in the manuscript."
                )

    def check_artifact_ingestion(self) -> None:
        """Check 3: Assert all referenced tables and figures exist and have valid syntax."""
        # Verify all ingested table files pass LaTeX syntax validator
        for table_path, src_file in self.table_inputs:
            if table_path.suffix == ".tex":
                sub_errors = validate_latex_file(table_path)
                if sub_errors:
                    self.errors.extend(
                        [f"[{table_path.name}] {err}" for err in sub_errors]
                    )

        # Verify figure paths are non-empty files
        for fig_path, src_file in self.figure_inputs:
            if not fig_path.is_file():
                self.errors.append(f"Figure file does not exist: {fig_path}")
            elif fig_path.stat().st_size == 0:
                self.errors.append(f"Figure file is empty (0 bytes): {fig_path}")

    def check_delimiter_parity(self) -> None:
        """Check 4: Run pure-Python validator on each ingested file for syntax and escaping."""
        for file_path in self.ingested_files:
            file_errors = validate_latex_file(file_path)
            for err in file_errors:
                if err not in self.errors:
                    self.errors.append(err)

    def validate(self) -> List[str]:
        """Run all four global checks and return any errors found."""
        self.errors = []
        self.warnings = []

        if not self.main_path.is_file():
            return [f"Main manuscript file not found: {self.main_path}"]

        # Load bibliography
        self.load_bibliography_keys()

        # Parse recursively starting from main.tex
        self.parse_file_recursive(self.main_path)

        # Run Check 1: Citation Resolution
        self.check_citation_resolution()

        # Run Check 2: Cross-Reference Parity
        self.check_cross_reference_parity()

        # Run Check 3: Artifact Ingestion
        self.check_artifact_ingestion()

        # Run Check 4: Delimiter Parity
        self.check_delimiter_parity()

        return self.errors


def validate_paper(main_path: Path) -> List[str]:
    """Public helper function to validate a paper."""
    validator = ManuscriptValidator(main_path)
    return validator.validate()


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint for manuscript validation."""
    parser = argparse.ArgumentParser(description="Global Manuscript LaTeX & Consistency Validator.")
    parser.add_argument(
        "main_file",
        nargs="?",
        default="paper/main.tex",
        help="Path to main.tex (default: paper/main.tex)",
    )
    args = parser.parse_args(argv)

    main_path = Path(args.main_file)
    if not main_path.exists():
        print(f"Error: Main file not found at '{main_path}'")
        return 1

    print(f"\nValidating Master Manuscript: {main_path}...")
    validator = ManuscriptValidator(main_path)
    errors = validator.validate()

    if errors:
        print(f"\n[FAIL] Manuscript validation failed with {len(errors)} error(s):")
        for err in errors:
            print(f"  - {err}")
        return 1

    print(f"\n[PASS] Master manuscript passed all validation checks successfully!")
    print(f"  - Ingested files: {len(validator.ingested_files)}")
    print(f"  - Resolved citations: {len(validator.citations)} (across {len(validator.bib_keys)} bib keys)")
    print(f"  - Cross-references resolved: {len(validator.references)} (across {len(validator.labels)} labels)")
    print(f"  - Verified tables & figures: {len(validator.table_inputs)} tables, {len(validator.figure_inputs)} figures")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
