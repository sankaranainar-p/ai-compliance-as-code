"""
tests/test_metric_soundness.py — Phase 3 Mathematical Formalism & Metric Soundness Tests.

Verifies:
  1. Oracle Policy (Policy 2) Action Space & Abstention Rate:
     - Restricted strictly to binary choice A_oracle in {S, L}.
     - Abstention rate is strictly 0.0% (never defers to human review).
  2. Macro-F1 Metric Soundness:
     - Evaluates strictly over positive statutory violation classes (e.g. {5, 6, 25, 32, ...}).
     - Excludes true-negative / 'no-violation' majority class from macro average.
     - When Precision = 0.0 and Recall = 0.0, Macro-F1 is strictly 0.0000.
  3. Disagreement Sparsity Guard for Logistic Regression (Defect B2):
     - Raises InsufficientDisagreementError when strict=True with N_disagree < 50 or zero contingency cells.
     - Gracefully emits structured non-parametric sparsity report (Fisher exact, McNemar, qualitative notes)
       when strict=False.
     - Does NOT fit the 12-parameter Wald model on sparse data.
  4. Decision-Theoretic Conditional Risk (Defect M5):
     - Strictly follows linear loss equations:
         R(S | x) = c_FP * (1 - p_hat_S(x)) + c_S
         R(L | x) = c_FP * (1 - p_hat_L(x)) + c_L
     - Eliminates ad-hoc averaging heuristic ((1 - P) + (1 - c_S)) / 2.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List

import numpy as np
import pytest

from api.schemas import ComplianceFinding
from arbitration.cost_router import CostSensitiveRejectRouter
from arbitration.oracle import OracleRouter, simulate_oracle_instance
from harness.arbitration_bench import evaluate_policy_predictions
from harness.complementarity import (
    DisagreementModelResult,
    InsufficientDisagreementError,
    fit_disagreement_model,
    fit_logistic_regression,
)
from harness.metrics import (
    GDPR_BENCHMARK_ARTICLES,
    compute_multilabel_metrics,
    is_positive_statutory_class,
)


# ===========================================================================
# 1. Oracle Policy & Abstention Rate Tests (Defect B4)
# ===========================================================================

class TestOraclePolicySoundness:
    """Verifies that Policy 2 (Clairvoyant Oracle) has strictly binary action space and 0.0% abstention."""

    def test_oracle_action_space_is_strictly_binary(self) -> None:
        """Assert oracle only selects between 'symbolic' and 'neural', never 'abstain'."""
        records = [
            # Both correct: S=1, L=1
            {"ground_truth": [32], "static_record": {"predicted": [32]}, "llm_record": {"predicted": [32]}},
            # Both incorrect: S=0, L=0 (very high loss where human deferral was previously triggered)
            {"ground_truth": [5, 6, 25, 32], "static_record": {"predicted": []}, "llm_record": {"predicted": []}},
            # S correct, L incorrect
            {"ground_truth": [25], "static_record": {"predicted": [25]}, "llm_record": {"predicted": [99]}},
            # L correct, S incorrect
            {"ground_truth": [6], "static_record": {"predicted": [99]}, "llm_record": {"predicted": [6]}},
            # Zero ground truth (no violations)
            {"ground_truth": [], "static_record": {"predicted": []}, "llm_record": {"predicted": [32]}},
        ]

        for r in records:
            # Test under varied cost configurations including zero human cost
            for ch in (0.0, 0.1, 0.25, 1e9):
                pred, loss, act = simulate_oracle_instance(r, c_h=ch, c_fn=1.0, c_fp=0.1, c_l=0.01, c_s=0.0)
                assert act in ("symbolic", "neural"), f"Oracle action must be 'symbolic' or 'neural', got {act}"
                assert act != "abstain", "Oracle must never defer to human review"
                assert loss >= 0.0

    def test_oracle_abstention_rate_is_strictly_zero_in_aggregate(self) -> None:
        """Assert Policy 2 aggregate evaluation guarantees abstention_rate == 0.0."""
        # Simulate 100 varied instances
        rng = np.random.RandomState(42)
        simulated_preds: List[List[int]] = []
        simulated_gts: List[List[int]] = []
        simulated_costs: List[float] = []
        simulated_actions: List[str] = []

        for i in range(100):
            art = int(rng.choice(GDPR_BENCHMARK_ARTICLES))
            gt = [art]
            s_pred = [art] if rng.rand() > 0.4 else []
            l_pred = [art] if rng.rand() > 0.3 else []

            rec = {
                "ground_truth": gt,
                "static_record": {"predicted": s_pred},
                "llm_record": {"predicted": l_pred},
            }
            pred, loss, act = simulate_oracle_instance(rec, c_h=0.01)  # tiny c_h to stress-test
            simulated_preds.append(pred)
            simulated_gts.append(gt)
            simulated_costs.append(loss)
            simulated_actions.append(act)

        result = evaluate_policy_predictions(
            predictions=simulated_preds,
            ground_truths=simulated_gts,
            costs=simulated_costs,
            actions=simulated_actions,
            policy_name="Policy 2 (Oracle)",
        )

        assert result.abstention_rate == 0.0
        assert result.symbolic_routing_rate + result.neural_routing_rate == pytest.approx(1.0)
        assert result.name == "Policy 2 (Oracle)"

    def test_oracle_router_class_protocol_and_abstention(self) -> None:
        """Assert OracleRouter class obeys ArbitrationStrategy protocol with 0.0% abstention."""
        router = OracleRouter(c_fn=1.0, c_fp=0.1, c_l=0.01, c_s=0.0)
        sf = [
            ComplianceFinding(
                rule_id="GDPR-Art.32",
                title="TLS",
                severity="high",
                line_start=1,
                line_end=1,
                violation="Insecure connection.",
                remediation="Use TLS.",
            )
        ]
        lf = [
            ComplianceFinding(
                rule_id="GDPR-Art.5",
                title="Minimisation",
                severity="medium",
                line_start=2,
                line_end=2,
                violation="Excessive logging.",
                remediation="Minimise data.",
            )
        ]

        # Under ground truth Art.32, S should be chosen
        dec_s = router.decide(sf, lf, ground_truth_rules=["GDPR-Art.32"])
        assert dec_s.action == "symbolic"
        assert dec_s.abstention_rate == 0.0
        assert len(dec_s.findings) == 1
        assert dec_s.findings[0].rule_id == "GDPR-Art.32"

        # Under ground truth Art.5, L should be chosen
        dec_l = router.decide(sf, lf, ground_truth_rules=["GDPR-Art.5"])
        assert dec_l.action == "neural"
        assert dec_l.abstention_rate == 0.0
        assert len(dec_l.findings) == 1
        assert dec_l.findings[0].rule_id == "GDPR-Art.5"


# ===========================================================================
# 2. Macro-F1 Metric Soundness Tests (Defect B4)
# ===========================================================================

class TestMacroF1Soundness:
    """Verifies that Macro-F1 strictly evaluates positive statutory violation classes."""

    def test_macro_f1_strictly_zero_when_precision_and_recall_are_zero(self) -> None:
        """When detector makes zero correct predictions (P=0, R=0), Macro-F1 must be strictly 0.0000."""
        # Ground truths with statutory breaches
        gts = [[5], [6], [25], [32]]
        # Detector outputs empty predictions (missed all violations)
        preds_empty = [[], [], [], []]

        metrics_empty = compute_multilabel_metrics(preds_empty, gts, classes=[5, 6, 25, 32])
        assert metrics_empty.macro_precision == 0.0
        assert metrics_empty.macro_recall == 0.0
        assert metrics_empty.macro_f1 == 0.0
        assert metrics_empty.exact_match_accuracy == 0.0

        # Detector outputs completely wrong/unmapped predictions
        preds_wrong = [[999], [888], [777], [666]]
        metrics_wrong = compute_multilabel_metrics(preds_wrong, gts, classes=[5, 6, 25, 32])
        assert metrics_wrong.macro_precision == 0.0
        assert metrics_wrong.macro_recall == 0.0
        assert metrics_wrong.macro_f1 == 0.0

    def test_macro_f1_excludes_true_negative_no_violation_majority_class(self) -> None:
        """Ensure non-violation / majority class (0 / 'no-violation') is NOT in macro average."""
        # 100 instances:
        # 90 instances compliant (no violation, label 0)
        # 10 instances with Article 32 violation
        gts: List[List[int]] = [[0]] * 90 + [[32]] * 10
        # Trivial majority baseline: always predicts 0 (no violation)
        preds: List[List[int]] = [[0]] * 100

        # With positive statutory class filtering, class 0 is excluded from Macro-F1
        metrics = compute_multilabel_metrics(preds, gts, classes=[0, 32])

        # Only Article 32 is in global_classes; class 0 is excluded
        assert 0 not in metrics.classes
        assert metrics.classes == [32]
        # For Article 32, TP=0, FP=0, FN=10 -> P=0, R=0, F1=0
        assert metrics.macro_precision == 0.0
        assert metrics.macro_recall == 0.0
        assert metrics.macro_f1 == 0.0

    def test_is_positive_statutory_class_helper(self) -> None:
        """Verify positive statutory class identifier."""
        assert is_positive_statutory_class(5) is True
        assert is_positive_statutory_class(32) is True
        assert is_positive_statutory_class("GDPR-Art.25") is True
        assert is_positive_statutory_class("6") is True

        # Non-positive and no-violation classes must return False
        assert is_positive_statutory_class(0) is False
        assert is_positive_statutory_class(-1) is False
        assert is_positive_statutory_class("0") is False
        assert is_positive_statutory_class("no-violation") is False
        assert is_positive_statutory_class("compliant") is False
        assert is_positive_statutory_class("none") is False


# ===========================================================================
# 3. Disagreement Sparsity Guard Tests (Defect B2)
# ===========================================================================

class TestDisagreementSparsityGuard:
    """Verifies that logistic regression is guarded when disagreement rows < 50 or cells are empty."""

    def test_strict_mode_raises_insufficient_disagreement_error_below_50(self) -> None:
        """Assert InsufficientDisagreementError is raised when N < 50 under strict=True."""
        rng = np.random.RandomState(42)
        n = 25  # Fewer than 50 rows
        X = rng.randn(n, 4)
        y = np.array([1] * 15 + [0] * 10)
        feature_names = ["feat1", "feat2", "feat3", "feat4"]

        with pytest.raises(InsufficientDisagreementError) as exc_info:
            fit_logistic_regression(
                X=X,
                y=y,
                feature_names=feature_names,
                excluded_features={},
                min_disagreements=50,
                strict=True,
            )

        err = exc_info.value
        assert "insufficient" in str(err).lower() or "< 50" in str(err)
        assert err.sparsity_report is not None
        rep = err.sparsity_report
        assert "fisher_exact" in rep
        assert "mcnemar" in rep
        assert "qualitative_failure_mode_notes" in rep
        assert rep["n_disagreements"] == 25
        assert rep["static_wins"] == 15
        assert rep["llm_wins"] == 10

    def test_graceful_fallback_to_nonparametric_report_below_50(self) -> None:
        """Assert graceful fallback to non-parametric report when strict=False (default)."""
        rng = np.random.RandomState(42)
        n = 30  # Fewer than 50 rows
        X = rng.randn(n, 3)
        y = np.array([1] * 18 + [0] * 12)
        feature_names = ["f1", "f2", "f3"]

        res = fit_logistic_regression(
            X=X,
            y=y,
            feature_names=feature_names,
            excluded_features={},
            min_disagreements=50,
            strict=False,
        )

        assert res.status == "statistically_unidentifiable"
        assert res.num_disagreements == 30
        assert res.num_features == 0
        assert len(res.features) == 0
        assert res.sparsity_report is not None
        rep = res.sparsity_report
        assert "fisher_exact" in rep
        assert "odds_ratio" in rep["fisher_exact"]
        assert "p_value" in rep["fisher_exact"]
        assert "mcnemar" in rep
        assert "statistic" in rep["mcnemar"]
        assert "p_value" in rep["mcnemar"]
        assert "quasi-complete separation" in rep["qualitative_failure_mode_notes"]

    def test_guard_triggers_on_zero_contingency_cell(self) -> None:
        """Assert guard triggers when one contingency cell has zero observations (even if N >= 50)."""
        n = 60
        X = np.ones((n, 2))
        # Complete separation: all 1s, 0 zeros
        y = np.ones(n, dtype=float)

        # strict=True raises InsufficientDisagreementError
        with pytest.raises(InsufficientDisagreementError):
            fit_logistic_regression(
                X=X,
                y=y,
                feature_names=["f1", "f2"],
                excluded_features={},
                min_disagreements=50,
                strict=True,
            )

        # strict=False returns degenerate/unidentifiable with sparsity report
        res = fit_logistic_regression(
            X=X,
            y=y,
            feature_names=["f1", "f2"],
            excluded_features={},
            min_disagreements=50,
            strict=False,
        )
        assert res.status in ("degenerate_outcome", "statistically_unidentifiable")
        assert res.num_llm_wins == 0
        assert res.sparsity_report is not None


# ===========================================================================
# 4. Decision-Theoretic Conditional Risk Tests (Defect M5)
# ===========================================================================

class TestDecisionTheoreticConditionalRisk:
    """Verifies that conditional risks follow linear loss equations without ad-hoc averaging."""

    def test_conditional_risks_follow_linear_loss_equations(self) -> None:
        """R(S|x) = c_FP * (1 - p_hat_S) + c_S and R(L|x) = c_FP * (1 - p_hat_L) + c_L."""
        c_fp = 0.1
        c_s = 0.0
        c_l = 0.01
        c_fn = 1.0
        c_h = 0.25
        eps_h = 0.02

        router = CostSensitiveRejectRouter(
            c_fn=c_fn, c_fp=c_fp, c_h=c_h, c_l=c_l, c_s=c_s, epsilon_h=eps_h
        )

        test_points = [
            (0.80, 0.90),
            (0.60, 0.85),
            (0.00, 0.50),
            (0.85, 0.88),
            (0.50, 0.50),
        ]

        for p_s, p_l in test_points:
            rs, rl, rh, _ = router.compute_risks(
                static_findings=[],
                llm_findings=[],
                features={"Intercept": 0.0},
                p_hat_s=p_s,
                p_hat_l=p_l,
            )

            expected_rs = c_fp * (1.0 - p_s) + c_s
            expected_rl = c_fp * (1.0 - p_l) + c_l
            expected_rh = c_h + (eps_h * ((c_fn + c_fp) / 2.0))

            assert rs == pytest.approx(expected_rs, rel=1e-6)
            assert rl == pytest.approx(expected_rl, rel=1e-6)
            assert rh == pytest.approx(expected_rh, rel=1e-6)

    def test_absence_of_adhoc_averaging(self) -> None:
        """Verify that risk does NOT average (1-P) and (1-c) via heuristic formula."""
        router = CostSensitiveRejectRouter(c_fp=0.1, c_s=0.0, c_l=0.01)

        # Suppose p_hat_s is 0.80. Linear formula gives: 0.1 * 0.20 + 0 = 0.020
        # Old ad-hoc formula with prob_s = 0.50 would give:
        # p_err_s = ((1 - 0.50) + (1 - 0.80)) / 2 = (0.50 + 0.20) / 2 = 0.35
        # risk_s = 0.0 + 0.35 * 0.1 = 0.035 != 0.020
        rs, _, _, _ = router.compute_risks(
            static_findings=[],
            llm_findings=[],
            features={"Intercept": 0.0},  # gives prob_s = 0.5
            p_hat_s=0.80,
            p_hat_l=0.50,
        )

        # Must strictly equal the linear equation 0.020, NOT the ad-hoc 0.035
        assert rs == pytest.approx(0.020, abs=1e-5)
        assert not math.isclose(rs, 0.035, abs_tol=1e-3)
