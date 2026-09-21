"""
tests/test_paper_artifacts.py — Verification suite for Phase 5 Publication Artifacts.

Validates:
  1. LaTeX Booktabs Table Generation & Data Provenance:
     - Environment balance: \\begin{table[*]} / \\end{table[*]}, \\begin{tabular} / \\end{tabular}
     - Booktabs macros: \\toprule, \\midrule, \\bottomrule
     - Captions and cross-reference labels
     - Mathematical escaping and symbol formatting
     - Dynamic sample count in captions ($N_{\\text{evaluated}}$)
     - Visual caveat marker in table notes when $N < 881$:
       "\\textit{Note: Preliminary sample evaluation ($N=...$); final results await completion of full benchmark run.}"
  2. Publication Vector Figure Generation:
     - Figure 1: Reliability diagram + confidence distribution histogram
     - Figure 2: Risk-Coverage curve across rejection thresholds tau
     - Figure 3: Empirical Pareto frontier (Macro-F1 vs. Operational Cost)
     - Figure 4: W3C PROV-DM Receipt DAG (.dot, .pdf, .png)
     - Headless Matplotlib execution ('Agg' backend) without GUI requirement
     - Non-empty output files (> 1000 bytes)
  3. Pure-Python LaTeX Syntax Validator (harness.validate_latex):
     - Validates generated paper artifacts with zero syntax errors.
     - Detects unbalanced environments, column mismatches, missing booktabs rules,
       and unescaped special characters.
  4. CLI Orchestration & Strict Error Handling:
     - export_all_paper_artifacts strictly enforces presence of metrics files
     - Raises FileNotFoundError on missing metrics and ValueError on unparseable JSON
     - CLI flags: --results-dir, --output-dir, --skip-figures
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, Any

import pytest

from harness.paper_artifacts import (
    export_all_paper_artifacts,
    generate_table1_latex,
    generate_table3_latex,
    generate_table4_latex,
    generate_table5_latex,
    main as paper_artifacts_main,
)
from harness.plot_artifacts import (
    generate_all_figures,
    plot_figure1_reliability_diagram,
    plot_figure2_risk_coverage,
    plot_figure3_pareto_frontier,
    plot_figure4_prov_dag,
    main as plot_artifacts_main,
)
from harness.validate_latex import (
    LaTeXValidator,
    parse_tabular_column_count,
    split_cells_by_ampersand,
    validate_latex_content,
    validate_latex_dir,
    validate_latex_file,
    main as validate_latex_main,
)

_ROOT = Path(__file__).resolve().parent.parent
_RESULTS_DIR = _ROOT / "results"


def _load_json(rel_path: str) -> Dict[str, Any]:
    p = _RESULTS_DIR / rel_path
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


FIXTURE_COMPLEMENTARITY = _load_json("complementarity/metrics.json")
FIXTURE_CONTINGENCY = FIXTURE_COMPLEMENTARITY.get("contingency_analysis", {})
FIXTURE_ARBITRATION = _load_json("arbitration/metrics.json")
FIXTURE_POLICIES = FIXTURE_ARBITRATION.get("policies", {})
FIXTURE_ARB_TESTS = FIXTURE_ARBITRATION.get("hypothesis_testing", {})
FIXTURE_CALIBRATION = _load_json("calibration/metrics.json")
FIXTURE_RECONSTRUCTION = _load_json("reconstruction/metrics.json")


# ===========================================================================
# 1. LaTeX Table Syntax & Structure Tests
# ===========================================================================

class TestLaTeXTableGenerators:
    """Verify syntactic correctness and structural integrity of generated LaTeX tables."""

    @staticmethod
    def _assert_latex_balanced(tex: str, table_env: str = "table*") -> None:
        """Assert balanced environments and booktabs structure."""
        begin_table = f"\\begin{{{table_env}}}"
        end_table = f"\\end{{{table_env}}}"
        begin_cnt = tex.count(begin_table)
        end_cnt = tex.count(end_table)
        assert begin_cnt == end_cnt == 1, (
            f"Mismatched {table_env} environments: {begin_cnt} begin vs {end_cnt} end"
        )

        begin_tabular = r"\begin{tabular}"
        end_tabular = r"\end{tabular}"
        begin_tab_cnt = tex.count(begin_tabular)
        end_tab_cnt = tex.count(end_tabular)
        assert begin_tab_cnt == end_tab_cnt == 1, (
            f"Mismatched tabular environments: {begin_tab_cnt} begin vs {end_tab_cnt} end"
        )

        assert "\\toprule" in tex, "Missing \\toprule"
        assert "\\midrule" in tex, "Missing \\midrule"
        assert "\\bottomrule" in tex, "Missing \\bottomrule"

        assert "\\caption{" in tex, "Missing \\caption{...}"
        assert "\\label{" in tex, "Missing \\label{...}"

    def test_table1_full_benchmark_provenance(self):
        """Table 1: Verify 4-cell contingency matrix structure, columns, and percentages for N=881."""
        tex = generate_table1_latex(FIXTURE_CONTINGENCY, sample_count=881)
        self._assert_latex_balanced(tex, table_env="table*")

        assert "Total ($N$)" in tex
        assert "Both Correct" in tex
        assert "Both Incorrect" in tex
        assert "Static Only" in tex
        assert "LLM Only" in tex
        assert "Disagreement Rate" in tex
        assert "N=881" in tex
        assert "Preliminary sample evaluation" not in tex

        unescaped_percents = re.findall(r"(?<!\\)%", tex)
        assert len(unescaped_percents) == 0, f"Found unescaped '%' in Table 1: {unescaped_percents}"

    def test_table1_partial_sample_caveat(self):
        """Table 1: Verify dynamic caption and visual caveat note for N=50 partial sample."""
        tex = generate_table1_latex(FIXTURE_CONTINGENCY, sample_count=50)
        self._assert_latex_balanced(tex, table_env="table*")

        assert "N=50" in tex
        assert "\\textit{Note: Preliminary sample evaluation ($N=50$); final results await completion of full benchmark run.}" in tex

    def test_table3_policy_comparison(self):
        """Table 3: Verify 4-Policy benchmark comparison metrics from 5x3 Nested CV."""
        tex = generate_table3_latex(FIXTURE_POLICIES, sample_count=881, hypothesis_tests=FIXTURE_ARB_TESTS)
        self._assert_latex_balanced(tex, table_env="table*")

        assert "Arbitration Policy" in tex
        assert "Exact Match" in tex
        assert "Wilson CI" in tex
        assert "Macro-F1" in tex
        assert "Operational Cost" in tex
        assert "Abstention" in tex
        assert "Symbolic" in tex
        assert "Neural" in tex
        assert "McNemar $p$" in tex

        assert "Policy 1 (Baseline Fixed Merge)" in tex
        assert "Policy 2 (Cost-Optimal Oracle Selector)" in tex
        assert "Exact-Match DCS Oracle" in tex
        assert "Policy 3 (Heuristic Scoring Router)" in tex
        assert "Policy 4 (Cost-Sensitive Reject)" in tex
        assert "idealized ceiling with no execution charge" in tex
        assert "\\pm" in tex

    def test_table3_partial_sample_caveat(self):
        """Table 3: Verify caveat note when evaluated on partial sample (e.g., N=40)."""
        tex = generate_table3_latex(FIXTURE_POLICIES, sample_count=40)
        self._assert_latex_balanced(tex, table_env="table*")
        assert "N=40" in tex
        assert "\\textit{Note: Preliminary sample evaluation ($N=40$); final results await completion of full benchmark run.}" in tex

    def test_table4_calibration_decomposition(self):
        """Table 4: Verify M=5 quantile calibration table, Wilson MoE, and Murphy decomposition."""
        tex = generate_table4_latex(FIXTURE_CALIBRATION, sample_count=881)
        self._assert_latex_balanced(tex, table_env="table")

        assert "Bin ($m$)" in tex
        assert "Mean Conf. ($\\bar{p}_m$)" in tex
        assert "Emp. Acc. ($\\bar{y}_m$)" in tex
        assert "$\\pm 95\\%$ MoE" in tex
        assert "Murphy Decomposition" in tex
        assert "ECE" in tex
        assert "MCE" in tex
        assert "N=881" in tex
        assert "Preliminary sample evaluation" not in tex

    def test_table4_partial_sample_caveat(self):
        """Table 4: Verify dynamic caption and caveat note on partial sample (N=40)."""
        tex = generate_table4_latex(FIXTURE_CALIBRATION, sample_count=40)
        self._assert_latex_balanced(tex, table_env="table")
        assert "N=40" in tex
        assert "\\textit{Note: Preliminary sample evaluation ($N=40$); final results await completion of full benchmark run.}" in tex

    def test_table5_reconstructability_ablation(self):
        """Table 5: Verify backward minimality ablation table, R* checkmarks, and permutation baseline."""
        tex = generate_table5_latex(FIXTURE_RECONSTRUCTION, sample_count=40)
        self._assert_latex_balanced(tex, table_env="table")

        assert "Configuration" in tex
        assert "Retained Fields" in tex
        assert "Accuracy" in tex
        assert "Retention \\%" in tex
        assert "R^*" in tex
        assert "Permutation baseline:" in tex
        assert "Fallback/timeout reconstructability:" in tex
        assert "Leak-controlled:" in tex
        assert "Real data (label-free):" in tex


# ===========================================================================
# 2. Pure-Python LaTeX Validator Tests (harness.validate_latex)
# ===========================================================================

class TestLaTeXValidator:
    """Verify syntax validator accuracy on valid tables and synthetic negative cases."""

    def test_validator_passes_on_valid_table(self):
        tex = generate_table1_latex(FIXTURE_CONTINGENCY, sample_count=881)
        errors = validate_latex_content(tex, filename="test_table1.tex")
        assert len(errors) == 0, f"Unexpected validation errors: {errors}"

    def test_validator_detects_unmatched_environment(self):
        tex = "\\begin{table}\n\\begin{tabular}{lc}\n\\end{table}\n\\end{tabular}"
        errors = validate_latex_content(tex, filename="bad_env.tex")
        assert any("Mismatched environment" in e for e in errors)

    def test_validator_detects_unclosed_environment(self):
        tex = "\\begin{table*}\n\\centering\nText\n"
        errors = validate_latex_content(tex, filename="unclosed.tex")
        assert any("Unclosed environment" in e for e in errors)

    def test_validator_detects_column_mismatch(self):
        tex = (
            "\\begin{tabular}{lcc}\n"
            "\\toprule\n"
            "Col1 & Col2 \\\\\n"
            "\\bottomrule\n"
            "\\end{tabular}"
        )
        errors = validate_latex_content(tex, filename="bad_cols.tex")
        assert any("Column count mismatch in tabular" in e for e in errors)

    def test_validator_accepts_multicolumn_spanning_full_table(self):
        tex = (
            "\\begin{tabular}{lcc}\n"
            "\\toprule\n"
            "A & B & C \\\\\n"
            "\\midrule\n"
            "\\multicolumn{3}{l}{Note text} \\\\\n"
            "\\bottomrule\n"
            "\\end{tabular}"
        )
        errors = validate_latex_content(tex, filename="good_multi.tex")
        assert len(errors) == 0

    def test_validator_detects_missing_booktabs_rules(self):
        tex = (
            "\\begin{tabular}{lc}\n"
            "A & B \\\\\n"
            "\\midrule\n"
            "C & D \\\\\n"
            "\\end{tabular}"
        )
        errors = validate_latex_content(tex, filename="missing_rules.tex")
        assert any("missing \\toprule" in e.lower() or "missing \\bottomrule" in e.lower() for e in errors)

    def test_validator_detects_unescaped_underscore(self):
        tex = "\\begin{table}\nHere is some_variable that should be escaped\n\\end{table}"
        errors = validate_latex_content(tex, filename="bad_underscore.tex")
        assert any("Unescaped underscore" in e for e in errors)

    def test_validator_permits_underscore_in_math_and_label(self):
        tex = (
            "\\begin{table}\n"
            "\\label{tab:my_label_here}\n"
            "Formula: $x_{1} + y_{2} = z$\n"
            "\\input{sub_file.tex}\n"
            "\\end{table}"
        )
        errors = validate_latex_content(tex, filename="good_underscore.tex")
        assert len(errors) == 0

    def test_validator_detects_unescaped_percent(self):
        tex = "\\begin{table}\nPerformance reached 50% accuracy\n\\end{table}"
        errors = validate_latex_content(tex, filename="bad_pct.tex")
        assert any("Unescaped percent sign" in e for e in errors)

    def test_validator_detects_unescaped_ampersand_outside_tabular(self):
        tex = "\\begin{table}\nWe used Method A & Method B\n\\end{table}"
        errors = validate_latex_content(tex, filename="bad_amp.tex")
        assert any("Unescaped '&' outside tabular" in e for e in errors)


# ===========================================================================
# 3. Vector Figure Generation Tests
# ===========================================================================

class TestFigureGenerators:
    """Verify publication vector figure generation (PDF, PNG, DOT)."""

    def test_figure1_reliability_diagram(self, tmp_path: Path):
        """Figure 1: Reliability diagram and sample distribution histogram generation."""
        fig_path = tmp_path / "figure1_reliability_diagram.pdf"
        res = plot_figure1_reliability_diagram(FIXTURE_CALIBRATION, fig_path)

        assert res.exists()
        assert res.stat().st_size > 1000
        png_path = fig_path.with_suffix(".png")
        assert png_path.exists()
        assert png_path.stat().st_size > 1000

    def test_figure2_risk_coverage(self, tmp_path: Path):
        """Figure 2: Risk-coverage trade-off curve across reject thresholds tau."""
        fig_path = tmp_path / "figure2_risk_coverage.pdf"
        res = plot_figure2_risk_coverage(fig_path, optimal_tau=0.10)

        assert res.exists()
        assert res.stat().st_size > 1000
        png_path = fig_path.with_suffix(".png")
        assert png_path.exists()
        assert png_path.stat().st_size > 1000

    def test_figure3_pareto_frontier(self, tmp_path: Path):
        """Figure 3: Empirical Pareto frontier (Macro-F1 vs. Operational Cost)."""
        fig_path = tmp_path / "figure3_pareto_frontier.pdf"
        res = plot_figure3_pareto_frontier(fig_path)

        assert res.exists()
        assert res.stat().st_size > 1000
        png_path = fig_path.with_suffix(".png")
        assert png_path.exists()
        assert png_path.stat().st_size > 1000

    def test_figure4_prov_dag(self, tmp_path: Path):
        """Figure 4: W3C PROV-DM receipt DAG (.dot, .pdf, .png)."""
        fig_path = tmp_path / "figure4_prov_dag.pdf"
        res = plot_figure4_prov_dag(fig_path)

        assert res.exists()
        assert res.stat().st_size > 1000

        png_path = fig_path.with_suffix(".png")
        assert png_path.exists()
        assert png_path.stat().st_size > 1000

        dot_path = fig_path.with_suffix(".dot")
        assert dot_path.exists()
        dot_content = dot_path.read_text(encoding="utf-8")
        assert "digraph PROV_Receipt" in dot_content
        assert "Entity:" in dot_content
        assert "Activity:" in dot_content
        assert "Agent:" in dot_content


# ===========================================================================
# 4. Master Export Pipeline & Error Handling Tests
# ===========================================================================

class TestPaperArtifactsExportPipeline:
    """Verify end-to-end export orchestrator and strict error handling."""

    def test_export_all_success(self, tmp_path: Path):
        """Verify export_all_paper_artifacts generates tables and figures cleanly."""
        output_dir = tmp_path / "artifacts"

        exported = export_all_paper_artifacts(
            results_dir=_RESULTS_DIR,
            output_dir=output_dir,
            generate_figures=True,
        )

        for t_name in [
            "table1_complementarity.tex",
            "table3_policy_comparison.tex",
            "table4_calibration_decomposition.tex",
            "table5_reconstructability_ablation.tex",
        ]:
            assert (output_dir / t_name).exists(), f"Missing {t_name}"

        val_results = validate_latex_dir(output_dir)
        for p, errs in val_results.items():
            assert len(errs) == 0, f"Validator failed on {p}: {errs}"

        fig_dir = output_dir / "figures"
        for f_num in range(1, 5):
            pdf_matches = list(fig_dir.glob(f"figure{f_num}_*.pdf"))
            png_matches = list(fig_dir.glob(f"figure{f_num}_*.png"))
            assert len(pdf_matches) == 1
            assert len(png_matches) == 1
            assert pdf_matches[0].stat().st_size > 1000
            assert png_matches[0].stat().st_size > 1000

    def test_export_all_missing_metrics_raises_error(self, tmp_path: Path):
        """Verify export_all_paper_artifacts raises FileNotFoundError when metrics are missing."""
        empty_dir = tmp_path / "empty_results"
        empty_dir.mkdir()
        with pytest.raises(FileNotFoundError):
            export_all_paper_artifacts(results_dir=empty_dir, output_dir=tmp_path / "out")

    def test_export_all_unparseable_json_raises_error(self, tmp_path: Path):
        """Verify export_all_paper_artifacts raises ValueError on invalid JSON."""
        corrupt_dir = tmp_path / "corrupt_results"
        comp_dir = corrupt_dir / "complementarity"
        comp_dir.mkdir(parents=True)
        (comp_dir / "metrics.json").write_text("NOT_VALID_JSON{{{", encoding="utf-8")

        with pytest.raises(ValueError):
            export_all_paper_artifacts(results_dir=corrupt_dir, output_dir=tmp_path / "out")

    def test_paper_artifacts_cli(self, tmp_path: Path):
        """Test paper_artifacts CLI execution."""
        out_dir = tmp_path / "cli_out"
        code = paper_artifacts_main(["--results-dir", str(_RESULTS_DIR), "--output-dir", str(out_dir), "--skip-figures"])
        assert code == 0
        assert (out_dir / "table1_complementarity.tex").exists()
        assert (out_dir / "table3_policy_comparison.tex").exists()

    def test_validate_latex_cli(self, tmp_path: Path):
        """Test validate_latex CLI entrypoint."""
        out_dir = tmp_path / "val_cli"
        paper_artifacts_main(["--results-dir", str(_RESULTS_DIR), "--output-dir", str(out_dir), "--skip-figures"])
        code = validate_latex_main([str(out_dir)])
        assert code == 0
