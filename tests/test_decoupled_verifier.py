"""
tests/test_decoupled_verifier.py — Unit tests for Decoupled Clean-Room Verifier (Defect M1).

Validates Contribution C3 Decoupled Deductive Engine:
  1. AST Boundary Isolation: audit/reconstruction.py has strictly zero imports from
     scanner/static_scanner.py or scanner rule definition files.
  2. Decoupled Ontology-Matching Deduction: Verifier reconstructs violations strictly
     from the anonymized provenance graph G_AST and risk relations without static predicates.
  3. Null Record Correction: Empty records (Retained Fields: None) predict the empirical
     training label prior / base rate, eliminating artificial 57.5% heuristic artifacts.
  4. Permutation Degradation Gap: Scrambled provenance graphs significantly degrade
     reconstruction accuracy without relying on duplicate rule predicates.
  5. Explicit Metric Separation: Audit Trace Fidelity (V(R) == y_hat) is formally
     and numerically decoupled from Ground-Truth Recovery (V(R) == y*).
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path
from typing import Any, Dict, List

import pytest
from scipy.stats import binomtest

import audit.reconstruction as recon_module
from audit.reconstruction import (
    ARTICLE_METADATA,
    AuditRecord,
    CandidateViolation,
    DecoupledVerifier,
    OntologyMatchingVerifier,
    ReconstructionVerifier,
    build_audit_record,
    evaluate_audit_trace_fidelity,
    evaluate_ground_truth_recovery,
    evaluate_reconstruction_metrics,
    is_empty_record,
)
from harness.reconstruction_bench import (
    load_or_create_audit_records,
    run_permutation_baseline,
)


# ===========================================================================
# 1. AST Boundary Isolation Tests
# ===========================================================================

def test_ast_boundary_isolation_zero_scanner_imports():
    """Verify that audit/reconstruction.py has zero imports from scanner,
    scanner/static_scanner.py, or any rule definition files."""
    module_src = inspect.getsource(recon_module)
    parsed = ast.parse(module_src)

    imported_modules: List[str] = []
    imported_names: List[str] = []

    for node in ast.walk(parsed):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_modules.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported_modules.append(node.module)
            for alias in node.names:
                imported_names.append(alias.name)

    # 1. Assert no imports from scanner or static_scanner
    for mod in imported_modules:
        assert "scanner" not in mod, f"Forbidden scanner module imported: {mod}"
        assert "static_scanner" not in mod, f"Forbidden static_scanner imported: {mod}"
        assert "rule" not in mod.lower(), f"Forbidden rule definition module imported: {mod}"

    # 2. Assert no scanner symbols imported
    for name in imported_names:
        assert "scan" not in name.lower() or name == "scan", f"Potential scanner symbol imported: {name}"
        assert "StaticScanner" not in name, f"StaticScanner imported: {name}"

    # 3. Assert module dictionary contains no scanner references
    assert "static_scanner" not in recon_module.__dict__
    assert "scan" not in recon_module.__dict__


# ===========================================================================
# 2. Decoupled Abstract Ontology-Matching Tests
# ===========================================================================

def test_decoupled_verifier_operates_strictly_on_graph_without_predicates():
    """Verify that OntologyMatchingVerifier successfully deduces candidate violations
    even when static_predicates is completely empty."""
    verifier = OntologyMatchingVerifier()

    # Create an audit record with rich evidence_graph but EMPTY static_predicates
    record, _ = build_audit_record(
        code='public void test(String email) { new URL("http://insecure.site").openConnection(); }',
        ground_truth=[32, 5],
        routing_action="symbolic",
        confidence=0.88,
    )
    # Strip all static predicates to simulate decoupled evaluation
    record.static_predicates = {}

    findings = verifier.verify(record)
    articles = [f.article for f in findings]

    # Must deduce Article 32 (http sink) and Article 5 (pii source) strictly from G_AST
    assert 32 in articles, "Decoupled verifier failed to deduce Art.32 from HTTP graph sink"
    assert 5 in articles, "Decoupled verifier failed to deduce Art.5 from PII graph source"

    # Verify candidate metadata
    for f in findings:
        if f.article == 32:
            assert f.target == "security_processing"
            assert f.severity == "high"
        elif f.article == 5:
            assert f.target == "data_minimisation"
            assert f.severity == "medium"


def test_decoupled_verifier_storage_and_third_party_ontology():
    """Verify decoupled deduction for Article 25 (storage) and Article 6 (third-party)."""
    verifier = OntologyMatchingVerifier()

    record_storage, _ = build_audit_record(
        code="public void track() { logAnalytics(id); }",
        hints_fired=["telemetry_tracking"],
        target_article=25,
    )
    record_storage.static_predicates = {}
    findings_storage = verifier.verify(record_storage)
    assert any(f.article == 25 for f in findings_storage)

    record_tp, _ = build_audit_record(
        code="public void share() { FacebookSDK.send(data); }",
        hints_fired=["third_party_sharing"],
        target_article=6,
    )
    record_tp.static_predicates = {}
    findings_tp = verifier.verify(record_tp)
    assert any(f.article == 6 for f in findings_tp)


# ===========================================================================
# 3. Null Record Correction & Empirical Base Rate Prior Tests
# ===========================================================================

def test_is_empty_record_detection():
    """Verify detection of null / empty audit records."""
    empty_rec = AuditRecord(
        record_id="null_0",
        evidence_graph={},
        static_predicates={},
        decision_provenance={},
        sha256_digests={},
    )
    assert is_empty_record(empty_rec) is True

    populated_rec = AuditRecord(
        record_id="pop_0",
        evidence_graph={"nodes": [{"id": "var_0", "kind": "variable"}]},
        static_predicates={},
        decision_provenance={},
        sha256_digests={},
    )
    assert is_empty_record(populated_rec) is False


def test_null_record_predicts_empirical_base_rate_not_57_5_heuristic():
    """Null Record Correction: An empty record (Retained Fields: None) must predict
    the empirical training label prior or chance level, NOT an artificial 57.5% heuristic."""
    # Define a 4-class training distribution with base rates
    empirical_priors = {5: 0.40, 6: 0.20, 25: 0.20, 32: 0.20}
    verifier = OntologyMatchingVerifier(empirical_priors=empirical_priors, predict_prior_on_empty=True)

    empty_rec = AuditRecord(
        record_id="null_test",
        evidence_graph={},
        static_predicates={},
        decision_provenance={},
        sha256_digests={},
    )

    verdict = verifier.verify(empty_rec)
    assert len(verdict) == 1
    # Mode prior is Article 5 (40% base rate)
    assert verdict[0].article == 5
    assert verdict[0].confidence == 0.40
    assert "empirical training label prior" in verdict[0].rationale

    # Construct a dataset of 100 empty records evaluated against a ground-truth sample
    # matching the 40/20/20/20 distribution:
    # 40 instances of Art 5, 20 of Art 6, 20 of Art 25, 20 of Art 32.
    n_samples = 100
    gt_sample = [5] * 40 + [6] * 20 + [25] * 20 + [32] * 20
    empty_records = [
        AuditRecord(
            record_id=f"empty_{i}",
            evidence_graph={},
            static_predicates={},
            decision_provenance={},
            sha256_digests={},
        )
        for i in range(n_samples)
    ]

    recovery_acc = evaluate_ground_truth_recovery(empty_records, gt_sample, verifier=verifier)

    # The accuracy on empty records MUST equal the empirical base rate of the mode class (40.0%),
    # NOT the artificial 57.5% heuristic.
    assert recovery_acc == pytest.approx(0.40, abs=1e-4)
    assert recovery_acc != pytest.approx(0.575)


def test_null_record_on_synthetic_40_distribution():
    """On the standard 40 synthetic instances (10 Art 5, 10 Art 6, 8 Art 25, 8 Art 32),
    empty record evaluation yields exactly the 25% empirical base rate."""
    _, ground_truths = load_or_create_audit_records(use_synthetic=True)
    # Default empirical priors: {5: 0.25, 6: 0.25, 25: 0.20, 32: 0.20} -> mode is Art 5 (25%)
    verifier = OntologyMatchingVerifier()

    empty_records = [
        AuditRecord(
            record_id=f"null_{i}",
            evidence_graph={},
            static_predicates={},
            decision_provenance={},
            sha256_digests={},
        )
        for i in range(len(ground_truths))
    ]

    recovery_acc = evaluate_ground_truth_recovery(empty_records, ground_truths, verifier=verifier)
    # 10 out of 40 instances match Art 5 -> exactly 25.0%
    assert recovery_acc == pytest.approx(0.25, abs=1e-4)


# ===========================================================================
# 4. Permutation Degradation Gap Without Duplicate Rule Predicates
# ===========================================================================

def test_permutation_gap_without_static_predicates():
    """Verify that scrambled provenance graphs significantly degrade reconstruction accuracy
    compared to intact graphs when static_predicates is stripped from all records."""
    records, ground_truths = load_or_create_audit_records(use_synthetic=True)
    verifier = OntologyMatchingVerifier()

    # Strip static predicates from all records: purely graph-driven evaluation
    for r in records:
        r.static_predicates = {}

    # 1. Intact Decoupled Accuracy
    y_intact = [verifier.matches_ground_truth(verifier.verify(r), gt) for r, gt in zip(records, ground_truths)]
    acc_intact = sum(y_intact) / len(records)
    assert acc_intact >= 0.85, f"Expected high intact graph accuracy, got {acc_intact}"

    # 2. Scrambled / Permuted Baseline
    _, permuted_records = run_permutation_baseline(records, ground_truths, seed=42)
    # Ensure permuted records also have no static predicates
    for pr in permuted_records:
        pr.static_predicates = {}

    y_permuted = [verifier.matches_ground_truth(verifier.verify(pr), gt) for pr, gt in zip(permuted_records, ground_truths)]
    acc_permuted = sum(y_permuted) / len(permuted_records)

    # 3. Degradation Gap Delta_rec
    delta_rec = acc_intact - acc_permuted
    assert delta_rec > 0.20, f"Expected substantial degradation gap (>0.20), got {delta_rec:.4f}"

    # 4. Statistical significance (McNemar exact test on discordant pairs)
    b = sum(1 for yi, yp in zip(y_intact, y_permuted) if yi and not yp)
    c = sum(1 for yi, yp in zip(y_intact, y_permuted) if not yi and yp)
    assert b > c, f"Intact-only correct ({b}) must exceed permuted-only correct ({c})"

    p_val = binomtest(b, b + c, p=0.5, alternative="greater").pvalue
    assert p_val < 0.01, f"Permutation degradation must be statistically significant, got p={p_val}"


# ===========================================================================
# 5. Explicit Metric Separation: Audit Trace Fidelity vs Ground-Truth Recovery
# ===========================================================================

def test_explicit_metric_distinction_fidelity_vs_recovery():
    """Verify formal separation between:
      - Audit Trace Fidelity: V(R) == y_hat (system's own verdict)
      - Ground-Truth Recovery: V(R) == y* (actual legal truth)
    """
    verifier = OntologyMatchingVerifier()

    # Case: Upstream system made a False Positive / Divergent classification
    # System predicted Article 32 (due to unencrypted URL), but Ground Truth was Article 5
    rec, _ = build_audit_record(
        code='public void fn() { new URL("http://api.internal").openConnection(); }',
        target_article=32, # System finding was Article 32
        ground_truth=None, # Ground truth 5 is external and not present in record evidence
    )

    records = [rec]
    system_verdicts = [[32]]
    ground_truths = [[5]]

    # Audit Trace Fidelity measures if V(R) matches system verdict (32) -> should be 1.0
    fidelity = evaluate_audit_trace_fidelity(records, system_verdicts, verifier=verifier)
    assert fidelity == 1.0, f"Expected Audit Trace Fidelity = 1.0, got {fidelity}"

    # Ground-Truth Recovery measures if V(R) matches statutory truth (5) -> should be 0.0
    recovery = evaluate_ground_truth_recovery(records, ground_truths, verifier=verifier)
    assert recovery == 0.0, f"Expected Ground-Truth Recovery = 0.0, got {recovery}"

    # Metrics dictionary captures both
    all_metrics = evaluate_reconstruction_metrics(records, ground_truths, system_verdicts=system_verdicts, verifier=verifier)
    assert all_metrics["audit_trace_fidelity"] == 1.0
    assert all_metrics["ground_truth_recovery"] == 0.0
    assert all_metrics["reconstruction_accuracy"] == 0.0
