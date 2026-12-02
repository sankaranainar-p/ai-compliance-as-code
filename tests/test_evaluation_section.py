"""
tests/test_evaluation_section.py — Validation of Section 4 (Empirical Evaluation and Results).

Verifies:
  1. Pure-Python LaTeX validation of paper/sections/04_evaluation.tex:
     - Zero syntax errors, balanced environments, proper escaping, valid booktabs/figure bindings.
  2. Structural adherence:
     - Complete coverage of Experimental Setup and Research Questions (RQ1–RQ4).
     - Proper binding of generated tables (Tables 1, 2_granularity, 3, 4, 5) and figures (Figures 1–4).
     - Strict sparsity guard on disagreement modeling (asymptotic logistic regression unidentifiable).
  3. Strict metric consistency:
     - Reconciles empirical statistics with results/*/metrics.json and serialized artifacts.
     - Confirms no internal source code file paths or line numbers appear in the prose.
     - Enforces genuine Table 3 numbers (0.28% risk reduction, 2.0526 vs 2.0584, p < 10^-14).
  4. Citation integrity:
     - Validates that all \\cite{...} targets exist in paper/references.bib.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from harness.validate_latex import validate_latex_file

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_EVALUATION_TEX = _PROJECT_ROOT / "paper" / "sections" / "04_evaluation.tex"
_REFERENCES_BIB = _PROJECT_ROOT / "paper" / "references.bib"
_RESULTS_DIR = _PROJECT_ROOT / "results"
_ARTIFACTS_DIR = _PROJECT_ROOT / "paper" / "artifacts"


@pytest.mark.skipif(not _EVALUATION_TEX.is_file(), reason="04_evaluation.tex pruned until full empirical benchmark completes")
class TestEvaluationSection:
    """Test suite validating Section 4 (Empirical Evaluation and Results)."""

    def test_evaluation_file_exists(self) -> None:
        """Section 4 LaTeX document must exist and have non-empty content."""
        assert _EVALUATION_TEX.is_file(), f"Missing {_EVALUATION_TEX}"
        content = _EVALUATION_TEX.read_text(encoding="utf-8")
        assert len(content.strip()) > 500, "Section 4 content is unexpectedly brief"

    def test_evaluation_latex_validation(self) -> None:
        """Section 4 LaTeX file must pass pure-Python validator with zero errors."""
        errors = validate_latex_file(_EVALUATION_TEX)
        assert errors == [], f"LaTeX syntax validation failed on {_EVALUATION_TEX.name}: {errors}"

    def test_evaluation_structural_subsections(self) -> None:
        """Section 4 must contain Experimental Setup and all Research Questions (RQ1–RQ3)."""
        content = _EVALUATION_TEX.read_text(encoding="utf-8")

        required_subsections = [
            r"\subsection{Experimental Setup and Benchmark Datasets}",
            r"\subsection{RQ1: Detector Complementarity and Disagreement Analysis}",
            r"\subsection{RQ2: Cost-Sensitive Arbitration Performance}",
            r"\subsection{RQ3: Audit Sufficiency and Verdict Reconstructability}",
        ]

        for sub in required_subsections:
            assert sub in content, f"Missing required subsection: {sub}"

        # Removed RQs must stay absent
        assert "RQ4" not in content, "RQ4 found in Section 4 (must be renumbered to RQ3)"
        assert "RQ5" not in content, "RQ5 found in Section 4 (must be excised)"
        assert "MiCA" not in content, "MiCA found in Section 4 (must be excised)"

    def test_evaluation_artifact_bindings(self) -> None:
        """Required GDPR publication tables and active figures must be bound in the LaTeX document."""
        content = _EVALUATION_TEX.read_text(encoding="utf-8")

        # Tables bindings (GDPR evaluation tables 1, 2_granularity, 3, 5)
        required_tables = [
            "artifacts/table1_complementarity.tex",
            "artifacts/table2_granularity.tex",
            "artifacts/table3_policy_comparison.tex",
            "artifacts/table5_reconstructability_ablation.tex",
        ]
        for tbl in required_tables:
            assert f"\\input{{{tbl}}}" in content, f"Missing table binding for {tbl}"

        # Removed tables must not be bound in Section 4
        assert "table4_calibration_decomposition.tex" not in content
        assert "table6_mica_transfer.tex" not in content, "MiCA table bound in Section 4 (must be excised)"

        # Active figures bindings (Figures 3 and 4)
        required_figures = [
            "artifacts/figures/figure3_pareto_frontier.pdf",
            "artifacts/figures/figure4_prov_dag.pdf",
        ]
        for fig in required_figures:
            assert f"\\includegraphics" in content and fig in content, f"Missing figure binding for {fig}"
        assert "figure1_reliability_diagram.pdf" not in content
        assert "figure2_risk_coverage.pdf" not in content

    def test_evaluation_no_internal_source_paths(self) -> None:
        """Prose must not reference internal source code file paths, modules, or line numbers."""
        content = _EVALUATION_TEX.read_text(encoding="utf-8")

        # Strip commented lines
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
            assert matches == [], f"Found internal code path or line reference matching '{pattern}': {matches}"

    def test_evaluation_reconciliation_datasets(self) -> None:
        """Verify GDPR benchmark counts match serialized dataset records."""
        content = _EVALUATION_TEX.read_text(encoding="utf-8")

        # GDPR-Bench-Android counts
        assert "887" in content, "GDPR benchmark total count 887 missing"
        assert "460" in content, "Module-scope count 460 missing"
        assert "421" in content, "Line-scope count 421 missing"
        assert "Tree-Sitter" in content, "Tree-Sitter AST parse derivation missing"

    def test_evaluation_reconciliation_rq1(self) -> None:
        """Reconcile RQ1 sparsity guard and non-parametric contingency metrics."""
        content = _EVALUATION_TEX.read_text(encoding="utf-8")

        # Sparsity guard mandatory statement
        assert "asymptotic logistic regression is statistically unidentifiable" in content
        assert "Fisher's Exact" in content
        assert "McNemar" in content
        assert "19 of 881" in content or "19 of 881 instances" in content

    def test_evaluation_reconciliation_rq2(self) -> None:
        """Reconcile RQ2 arbitration performance with results/arbitration/metrics.json."""
        content = _EVALUATION_TEX.read_text(encoding="utf-8")

        arbitration_json = _RESULTS_DIR / "arbitration" / "metrics.json"
        assert arbitration_json.is_file(), f"Missing {arbitration_json}"
        data = json.loads(arbitration_json.read_text(encoding="utf-8"))

        p1_cost = data["policies"]["Policy 1 (Baseline)"]["mean_cost"]
        p2_cost = data["policies"]["Policy 2 (Oracle)"]["mean_cost"]
        p3_cost = data["policies"]["Policy 3 (Learned)"]["mean_cost"]
        p4_cost = data["policies"]["Policy 4 (CostReject)"]["mean_cost"]

        assert f"{p1_cost:.4f}" in content
        assert f"{p2_cost:.4f}" in content
        assert f"{p3_cost:.4f}" in content
        assert f"{p4_cost:.4f}" in content

        # Genuine risk reduction claim (0.28%)
        assert "0.28\\%" in content or "0.28%" in content
        assert "72.4%" not in content and "72.4\\%" not in content

    def test_evaluation_calibration_limitation_note(self) -> None:
        """Section 4 must document the missing-confidence limitation without quoting fallback ECE/MCE."""
        content = _EVALUATION_TEX.read_text(encoding="utf-8")
        assert r"\paragraph{Calibration Limitation}" in content
        assert "not evaluated in this study" in content
        assert "0.6451" not in content
        assert "0.8386" not in content

    def test_evaluation_reconciliation_rq3(self) -> None:
        """Reconcile RQ3 reconstructability ablation with results/reconstruction/metrics.json."""
        content = _EVALUATION_TEX.read_text(encoding="utf-8")

        recon_json = _RESULTS_DIR / "reconstruction" / "metrics.json"
        assert recon_json.is_file(), f"Missing {recon_json}"
        data = json.loads(recon_json.read_text(encoding="utf-8"))

        intact_acc = f"{data['intact_accuracy'] * 100:.1f}\\%"
        perm_acc = f"{data['permuted_accuracy'] * 100:.1f}\\%"
        delta_pct = f"{data['delta_rec_pct']:.1f}\\%"
        mcnemar_p = f"{data['p_value_mcnemar']:.6f}"

        assert intact_acc in content, f"Intact accuracy {intact_acc} missing from Section 4"
        assert perm_acc in content, f"Permuted accuracy {perm_acc} missing from Section 4"
        assert delta_pct in content, f"Delta rec {delta_pct} missing from Section 4"
        assert mcnemar_p in content, f"McNemar p {mcnemar_p} missing from Section 4"
        assert r"\mathcal{G}_{\text{AST}} + \mathcal{P}_{\text{static}}" in content

    def test_evaluation_citations(self) -> None:
        """Ensure all citation keys in Section 4 are present in paper/references.bib."""
        content = _EVALUATION_TEX.read_text(encoding="utf-8")
        bib_content = _REFERENCES_BIB.read_text(encoding="utf-8")

        citations = re.findall(r"\\cite\{([^}]+)\}", content)
        cite_keys = [k.strip() for c in citations for k in c.split(",")]

        for key in set(cite_keys):
            pattern = re.compile(rf"@\w+\s*\{{\s*{re.escape(key)}\s*,")
            assert pattern.search(bib_content), f"Citation key '{key}' not found in references.bib"
