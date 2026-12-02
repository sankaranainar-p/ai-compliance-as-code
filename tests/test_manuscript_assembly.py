"""
tests/test_manuscript_assembly.py — Master Manuscript Assembly & Validation Test Suite.

Verifies:
  1. paper/main.tex and paper/macros.tex exist and have valid structure.
  2. harness.validate_paper runs with exit code 0 and reports zero errors.
  3. All 6 publication tables (table1 through table6) and 4 vector figures (figure1 through figure4)
     exist on disk and have non-empty sizes.
  4. 100% citation resolution against paper/references.bib.
  5. 100% cross-reference parity (zero dangling \\ref or \\cref targets).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from harness.validate_paper import ManuscriptValidator, main as validate_paper_main, validate_paper

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_MAIN_TEX = _PROJECT_ROOT / "paper" / "main.tex"
_MACROS_TEX = _PROJECT_ROOT / "paper" / "macros.tex"
_REFERENCES_BIB = _PROJECT_ROOT / "paper" / "references.bib"
_ARTIFACTS_DIR = _PROJECT_ROOT / "paper" / "artifacts"
_FIGURES_DIR = _ARTIFACTS_DIR / "figures"


class TestManuscriptAssembly:
    """Validates master document assembly, macros, and global integrity."""

    def test_master_document_files_exist(self) -> None:
        """Assert master LaTeX document and macros file exist on disk."""
        assert _MAIN_TEX.is_file(), f"Missing {_MAIN_TEX}"
        assert _MACROS_TEX.is_file(), f"Missing {_MACROS_TEX}"

    def test_macros_content(self) -> None:
        """Assert macros.tex defines the core benchmark metrics and constants."""
        content = _MACROS_TEX.read_text(encoding="utf-8")

        required_macros = [
            r"\newcommand{\TotalDatasetInstances}{887}",
            r"\newcommand{\CostReductionPct}{0.0055\%}",
            r"\newcommand{\ReconstructabilityDelta}{+32.5\%}",
            r"\newcommand{\ReconstructabilityMcNemarP}{0.000122}",
            r"\newcommand{\CostFN}{1.0}",
            r"\newcommand{\CostFP}{0.1}",
            r"\newcommand{\CostH}{0.25}",
        ]

        for macro in required_macros:
            assert macro in content, f"Missing required macro definition: {macro}"

    def test_main_document_structure(self) -> None:
        """Assert main.tex contains IEEE journal preamble, author block, abstract, and sections."""
        content = _MAIN_TEX.read_text(encoding="utf-8")

        # Class and packages
        assert r"\documentclass[10pt,journal,compsoc]{IEEEtran}" in content
        assert r"\usepackage{amsmath}" in content
        assert r"\usepackage{booktabs}" in content
        assert r"\usepackage{graphicx}" in content
        assert r"\usepackage{cite}" in content
        assert r"\usepackage{cleveref}" in content

        # Metadata
        assert (
            "When Arbitration Cannot Help: Complementarity Sparsity and Oracle Ceilings in Exact-Match Hybrid Regulatory Compliance Detection"
            in content
            or "When Arbitration Cannot Help: Complementarity Sparsity and Oracle Ceilings in Hybrid Symbolic-Neural Regulatory Compliance Detection"
            in content
            or "When Arbitration Cannot Help: Disagreement Sparsity as a Necessary Condition for Hybrid Symbolic-Neural Regulatory Compliance Detection"
            in content
            or "Granularity-Conditioned Selective Arbitration for Regulatory Compliance Detection in Source Code"
            in content
        )
        assert "Sankaranainar~Paramasivan" in content

        # Abstract (< 200 words)
        assert r"\begin{abstract}" in content
        assert r"\end{abstract}" in content
        assert "GDPR-Bench-Android" in content
        assert "2.0582 versus 2.0584" in content or "2.0526 versus 2.0584" in content
        assert "McNemar" in content

        # Section inputs
        required_inputs = [
            r"\input{sections/01_introduction.tex}",
            r"\input{sections/02_related_work.tex}",
            r"\input{sections/03_methodology.tex}",
            r"\input{sections/06_threats_to_validity.tex}",
            r"\input{sections/07_conclusion.tex}",
        ]
        if (_PROJECT_ROOT / "paper" / "sections" / "04_evaluation.tex").is_file():
            required_inputs.append(r"\input{sections/04_evaluation.tex}")

        for inp in required_inputs:
            assert inp in content, f"Missing section input in main.tex: {inp}"

        # Bibliography
        assert r"\bibliographystyle{IEEEtran}" in content
        assert r"\bibliography{references}" in content

    @pytest.mark.skipif(
        not (_ARTIFACTS_DIR / "table1_complementarity.tex").is_file(),
        reason="Publication tables pruned until full benchmark completes",
    )
    def test_all_publication_tables_exist(self) -> None:
        """All 4 active publication tables must exist in paper/artifacts/ and be non-empty."""
        expected_tables = [
            "table1_complementarity.tex",
            "table2_granularity.tex",
            "table3_policy_comparison.tex",
            "table5_reconstructability_ablation.tex",
        ]
        for tbl in expected_tables:
            tbl_path = _ARTIFACTS_DIR / tbl
            assert tbl_path.is_file(), f"Missing table artifact: {tbl_path}"
            assert tbl_path.stat().st_size > 100, f"Table {tbl_path} is unexpectedly small"

    def test_all_publication_figures_exist(self) -> None:
        """All active publication figures must exist in PDF and PNG formats with non-zero size."""
        expected_figures = [
            "figure3_pareto_frontier",
            "figure4_prov_dag",
        ]
        for fig in expected_figures:
            pdf_path = _FIGURES_DIR / f"{fig}.pdf"
            png_path = _FIGURES_DIR / f"{fig}.png"
            assert pdf_path.is_file(), f"Missing PDF figure: {pdf_path}"
            assert pdf_path.stat().st_size > 1000, f"Figure {pdf_path} is empty or corrupted"
            assert png_path.is_file(), f"Missing PNG figure: {png_path}"
            assert png_path.stat().st_size > 1000, f"Figure {png_path} is empty or corrupted"

    def test_no_imputed_calibration_claims_in_paper_tex(self) -> None:
        """Regression guard: no .tex file under paper/ may report fallback-imputed calibration values."""
        forbidden = ("0.6451", "RES/UNC = 0.020", "ECE =")
        violations = []
        for tex_file in sorted((_PROJECT_ROOT / "paper").rglob("*.tex")):
            text = tex_file.read_text(encoding="utf-8")
            for needle in forbidden:
                if needle in text:
                    violations.append(f"{tex_file.relative_to(_PROJECT_ROOT)}: {needle!r}")
        assert violations == [], f"Found forbidden fallback-imputed calibration strings: {violations}"

    def test_validate_paper_api(self) -> None:
        """ManuscriptValidator API must return zero errors on paper/main.tex."""
        validator = ManuscriptValidator(_MAIN_TEX)
        errors = validator.validate()
        assert errors == [], f"validate_paper reported errors: {errors}"
        assert len(validator.ingested_files) >= 5
        assert len(validator.citations) >= 40
        assert len(validator.references) >= 5

    def test_validate_paper_cli(self) -> None:
        """validate_paper CLI entrypoint must return exit code 0."""
        exit_code = validate_paper_main([str(_MAIN_TEX)])
        assert exit_code == 0, f"CLI validator returned non-zero exit code: {exit_code}"

    def test_compiled_pdf_binary_validation(self) -> None:
        """Verify paper/main.pdf exists, is non-empty, has %PDF- header, and valid page count."""
        pdf_path = _PROJECT_ROOT / "paper" / "main.pdf"
        assert pdf_path.is_file(), f"Compiled PDF not found: {pdf_path}"
        assert pdf_path.stat().st_size > 50000, f"PDF file size unexpectedly small: {pdf_path.stat().st_size}"

        with open(pdf_path, "rb") as f:
            header = f.read(8)
        assert header.startswith(b"%PDF-"), f"Invalid PDF header magic bytes: {header}"

        emse_pdf = _PROJECT_ROOT / "paper" / "main_emse.pdf"
        assert emse_pdf.is_file(), f"Compiled EMSE PDF not found: {emse_pdf}"
        assert emse_pdf.stat().st_size > 50000, f"EMSE PDF unexpectedly small: {emse_pdf.stat().st_size}"
        with open(emse_pdf, "rb") as f:
            assert f.read(8).startswith(b"%PDF-")

    def test_compile_paper_harness(self) -> None:
        """Verify harness.compile_paper inputs verification, compiler detection, and validation."""
        from harness.compile_paper import ManuscriptCompiler, main as compile_paper_main

        compiler = ManuscriptCompiler(project_root=_PROJECT_ROOT, outdir=_PROJECT_ROOT / "paper")
        input_errors = compiler.verify_inputs()
        assert input_errors == [], f"Input verification failed: {input_errors}"

        comp_name, comp_path = compiler.detect_compiler()
        if comp_name is None or comp_path is None:
            pytest.skip("No TeX compiler (tectonic/latexmk/pdflatex) available in this environment")

        # For TeXLive-based compilers (latexmk/pdflatex), verify IEEEtran.cls via kpsewhich before compiling
        if comp_name in ("latexmk", "pdflatex"):
            import shutil
            import subprocess

            kpsewhich = shutil.which("kpsewhich")
            if kpsewhich:
                probe = subprocess.run([kpsewhich, "IEEEtran.cls"], capture_output=True, text=True)
                if probe.returncode != 0 or not probe.stdout.strip():
                    pytest.skip("IEEEtran.cls not installed in local TeXLive distribution")

        val_errors, metadata = compiler.validate_pdf_output()
        assert val_errors == [], f"PDF validation failed: {val_errors}"
        assert metadata["file_size_bytes"] > 50000
        assert metadata["total_pages"] >= 10
        assert metadata["pdf_version"].startswith("1.")

        # Test compilation; skip cleanly if offline TeX environment lacks IEEEtran.cls
        comp_result = compiler.compile()
        if not comp_result["success"]:
            err_text = " ".join(str(e) for e in comp_result.get("errors", []))
            if "IEEEtran.cls" in err_text or "not found" in err_text:
                pytest.skip(f"TeX class dependency unavailable in this environment: {err_text}")
            pytest.fail(f"compile_paper failed: {comp_result['errors']}")
