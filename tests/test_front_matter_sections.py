"""
tests/test_front_matter_sections.py — Validation of Section 1 (Introduction) and Section 2 (Related Work).

Verifies:
  1. Pure-Python LaTeX validation of:
     - paper/sections/01_introduction.tex
     - paper/sections/02_related_work.tex
     Zero syntax errors, balanced environments, proper escaping, and delimiter matching.
  2. Structural adherence:
     - Section 1 contains \\section{Introduction}, regulatory stakes, the fundamental tension,
       waterfall failure, explicit Contributions C1–C4, and paper organization.
     - Section 2 contains \\section{Related Work}, selective prediction & learning-to-defer,
       LLM-assisted SAST vs. bidirectional arbitration, AI compliance-as-code, and calibration.
  3. Clean-room prose:
     - Zero internal script names, source-code paths, or repository line numbers.
  4. Citation integrity:
     - All \\cite{...} targets resolve to valid entries in paper/references.bib.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from harness.validate_latex import validate_latex_file

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_INTRO_TEX = _PROJECT_ROOT / "paper" / "sections" / "01_introduction.tex"
_RELATED_TEX = _PROJECT_ROOT / "paper" / "sections" / "02_related_work.tex"
_REFERENCES_BIB = _PROJECT_ROOT / "paper" / "references.bib"


class TestFrontMatterSections:
    """Test suite validating Introduction (Section 1) and Related Work (Section 2)."""

    def test_introduction_file_exists(self) -> None:
        """Section 1 LaTeX document must exist and have non-empty content."""
        assert _INTRO_TEX.is_file(), f"Missing {_INTRO_TEX}"
        content = _INTRO_TEX.read_text(encoding="utf-8")
        assert len(content.strip()) > 500, "Section 1 content is unexpectedly brief"

    def test_related_work_file_exists(self) -> None:
        """Section 2 LaTeX document must exist and have non-empty content."""
        assert _RELATED_TEX.is_file(), f"Missing {_RELATED_TEX}"
        content = _RELATED_TEX.read_text(encoding="utf-8")
        assert len(content.strip()) > 500, "Section 2 content is unexpectedly brief"

    def test_front_matter_latex_validation(self) -> None:
        """Both Section 1 and Section 2 must pass LaTeX validation with 0 errors."""
        intro_errors = validate_latex_file(_INTRO_TEX)
        assert intro_errors == [], f"LaTeX validation failed on {_INTRO_TEX.name}: {intro_errors}"

        related_errors = validate_latex_file(_RELATED_TEX)
        assert related_errors == [], f"LaTeX validation failed on {_RELATED_TEX.name}: {related_errors}"

    def test_introduction_section_headers(self) -> None:
        """Section 1 must contain main section header and conceptual subsections."""
        content = _INTRO_TEX.read_text(encoding="utf-8")

        assert r"\section{Introduction}" in content
        assert r"\label{sec:introduction}" in content
        assert r"\subsection{The Fundamental Tension: Symbolic vs. Neural Compliance Verification}" in content
        assert r"\subsection{The Failure of Naive Waterfall Cascades}" in content
        assert r"\subsection{Contributions}" in content
        assert r"\subsection{Paper Organization}" in content

    def test_introduction_regulatory_stakes(self) -> None:
        """Section 1 must anchor motivation in GDPR Article 83(5) and asymmetric loss."""
        content = _INTRO_TEX.read_text(encoding="utf-8")

        assert "Article~83(5)" in content or "Article 83(5)" in content
        assert "4\\%" in content
        assert "c_{FN} \\gg c_{FP}" in content
        assert "false negative" in content.lower()
        assert "false positive" in content.lower()

    def test_introduction_contributions_enumeration(self) -> None:
        """Section 1 must explicitly formalize the core contributions (C1–C3)."""
        content = _INTRO_TEX.read_text(encoding="utf-8")

        # C1
        assert "C1:" in content or "Contribution C1" in content
        assert "887" in content
        assert "contingency" in content.lower()
        assert "C_{\\text{both}} = 0" in content or "2.16\\%" in content

        # C2
        assert "C2:" in content or "Contribution C2" in content
        assert "\\mathcal{A} = \\{S, L, H\\}" in content
        assert "0.28\\%" in content or "0.28%" in content or "2.0526" in content
        assert "5 \\times 3" in content

        # C3
        assert "C3:" in content or "Contribution C3" in content
        assert "C4:" in content or "Contribution C4" in content
        assert "25.0\\%" in content and "10/40" in content
        assert "\\Delta_{\\text{rec}} = +32.5" not in content
        assert "W3C PROV-DM" in content

    def test_related_work_section_headers(self) -> None:
        """Section 2 must contain main header and the four core thematic subsections."""
        content = _RELATED_TEX.read_text(encoding="utf-8")

        assert r"\section{Related Work}" in content
        assert r"\label{sec:related_work}" in content
        assert r"\subsection{Selective Prediction and Learning-to-Defer}" in content
        assert r"\subsection{LLM-Assisted Static Analysis vs. Bidirectional Arbitration}" in content
        assert r"\subsection{AI Compliance-as-Code and Regulatory Telemetry}" in content
        assert r"\subsection{Uncertainty Estimation and Confidence Calibration in Software Engineering}" in content

    def test_related_work_literature_coverage(self) -> None:
        """Section 2 must cover foundations, SAST baselines, compliance prior art, and Murphy decomposition."""
        content = _RELATED_TEX.read_text(encoding="utf-8")

        # Selective prediction & Learning to defer
        assert "Chow" in content
        assert "1970" in content
        assert "Madras" in content
        assert "Mozannar" in content

        # SAST baselines
        assert "LLM4SA" in content
        assert "LLM4FPM" in content
        assert "ZeroFalse" in content
        assert "SAST-Genius" in content
        assert "AdaTaint" in content

        # AI Compliance-as-code
        assert "Paramasivan" in content
        assert "Site Reliability Engineering" in content
        assert "cross-border" in content.lower()

        # Calibration
        assert "Murphy" in content
        assert "Brier score" in content
        assert "\\text{BS} = \\text{REL} - \\text{RES} + \\text{UNC}" in content

    def test_front_matter_no_internal_source_paths(self) -> None:
        """Prose must not reference internal source code file paths, modules, or line numbers."""
        for path in [_INTRO_TEX, _RELATED_TEX]:
            content = path.read_text(encoding="utf-8")
            uncommented_lines = [
                line for line in content.splitlines()
                if not line.strip().startswith("%")
            ]
            uncommented_text = "\n".join(uncommented_lines)

            forbidden_patterns = [
                r"\b[a-zA-Z0-9_-]+\.py\b",
                r"\b[a-zA-Z0-9_-]+\.java\b",
                r"\bharness/",
                r"\bdetectors/",
                r"\barbitration/",
                r"\brules/",
                r"\btests/",
                r"\bline \d+\b",
                r"\blines \d+--\d+\b",
            ]

            for pattern in forbidden_patterns:
                matches = re.findall(pattern, uncommented_text)
                assert matches == [], f"In {path.name}, found internal code path matching '{pattern}': {matches}"

    def test_front_matter_citations(self) -> None:
        """Ensure all citation keys in Section 1 and Section 2 resolve in paper/references.bib."""
        bib_content = _REFERENCES_BIB.read_text(encoding="utf-8")

        for path in [_INTRO_TEX, _RELATED_TEX]:
            content = path.read_text(encoding="utf-8")
            citations = re.findall(r"\\cite\{([^}]+)\}", content)
            cite_keys = [k.strip() for c in citations for k in c.split(",")]

            for key in set(cite_keys):
                pattern = re.compile(rf"@\w+\s*\{{\s*{re.escape(key)}\s*,")
                assert pattern.search(bib_content), f"Citation key '{key}' from {path.name} not found in references.bib"
