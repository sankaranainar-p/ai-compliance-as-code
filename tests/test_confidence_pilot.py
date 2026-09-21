"""
tests/test_confidence_pilot.py — Unit and integration tests for verbalized confidence calibration pilot.

Validates the 4 core empirical assertions:
  1. Var(c_L) > 0 (non-zero variance in verbalized confidence).
  2. Exact 0.5000 proportion < 25% (absence of flatlined sentinel default).
  3. All confidence scores strictly reside in (0.0, 1.0].
  4. Clean JSON checkpoint schema with per-instance latency, raw prompt/response, and parsed findings.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from harness.pilot_smoke_test import (
    compute_calibration_statistics,
    run_pilot_smoke_test,
    select_representative_snippets,
)


def test_select_representative_snippets():
    """Verify representative snippet selection produces stratified records across apps."""
    dataset_path = Path("data/gdpr_task2.jsonl")
    if not dataset_path.exists():
        pytest.skip("Dataset file not found")

    snippets = select_representative_snippets(dataset_path, count=20)
    assert len(snippets) == 20
    unique_apps = set(s["app_name"] for s in snippets)
    # Stratification ensures at least 10 distinct apps in 20 snippets
    assert len(unique_apps) >= 10
    for s in snippets:
        assert "code_snippet" in s
        assert "violated_articles" in s


def test_compute_calibration_statistics_varied_confidence():
    """Verify statistics computation on continuous, non-trivial confidences."""
    sample_records = [
        {
            "instance_id": f"inst_{i}",
            "confidence": conf,
            "finding_confidences": [conf, min(1.0, conf + 0.05)],
            "findings": [{"rule_id": "GDPR-Art.32", "confidence": conf}],
            "latency_ms": 120.0 + i * 10,
            "raw_prompt": "prompt...",
            "raw_response": "response...",
            "parse_failure": False,
        }
        for i, conf in enumerate([0.95, 0.92, 0.88, 0.75, 0.60, 0.82, 0.90, 0.68, 0.72, 0.85,
                                  0.93, 0.89, 0.77, 0.65, 0.80, 0.86, 0.91, 0.70, 0.74, 0.87])
    ]

    metrics = compute_calibration_statistics(sample_records)
    assertions = metrics["validation_assertions"]

    # 1. Var(c_L) > 0
    assert assertions["variance_greater_than_zero"] is True
    assert metrics["var_confidence"] > 0.001

    # 2. Exact 0.5000 proportion < 25%
    assert assertions["exact_half_proportion_under_25"] is True
    assert metrics["exact_0_50_proportion"] == 0.0

    # 3. All confidences in (0.0, 1.0]
    assert assertions["confidence_in_open_unit_interval"] is True
    assert 0.0 < metrics["min_confidence"] <= 1.0
    assert 0.0 < metrics["max_confidence"] <= 1.0

    # 4. Checkpoints valid
    assert assertions["clean_checkpoints_written"] is True
    assert metrics["unique_confidences_count"] > 10


def test_compute_calibration_statistics_detects_flatline_sentinel():
    """Verify statistics computation flags flatlined 0.50 sentinel distributions as defective."""
    flatline_records = [
        {
            "instance_id": f"inst_{i}",
            "confidence": 0.50,
            "finding_confidences": [0.50],
            "findings": [{"rule_id": "GDPR-Art.32", "confidence": 0.50}],
            "latency_ms": 50.0,
            "raw_prompt": "prompt...",
            "raw_response": "response...",
            "parse_failure": False,
        }
        for i in range(20)
    ]

    metrics = compute_calibration_statistics(flatline_records)
    assertions = metrics["validation_assertions"]

    # Variance must fail
    assert assertions["variance_greater_than_zero"] is False
    assert metrics["var_confidence"] == 0.0

    # Exact 0.5000 proportion must fail
    assert assertions["exact_half_proportion_under_25"] is False
    assert metrics["exact_0_50_proportion"] == 1.0


def test_run_pilot_smoke_test_mock_pipeline(tmp_path: Path):
    """Verify run_pilot_smoke_test produces clean checkpoint files and metrics with valid schema."""
    dataset_path = Path("data/gdpr_task2.jsonl")
    if not dataset_path.exists():
        pytest.skip("Dataset file not found")

    def mock_call_llm(system_prompt: str, user_turn: str):
        # Return valid JSON array with continuous calibrated confidence
        findings_json = [
            {
                "rule_id": "GDPR-Art.32",
                "title": "Security of processing",
                "severity": "high",
                "confidence": 0.92,
                "violation": "Insecure data transmission detected.",
                "remediation": "Use TLS encryption.",
                "references": [],
            },
            {
                "rule_id": "GDPR-Art.5",
                "title": "Principles relating to processing",
                "severity": "medium",
                "confidence": 0.78,
                "violation": "Excessive data collection without explicit purpose.",
                "remediation": "Minimize collected personal data.",
                "references": [],
            }
        ]
        return json.dumps(findings_json), "mock-ollama"

    out_dir = tmp_path / "pilot"
    results, metrics = run_pilot_smoke_test(
        dataset_path=dataset_path,
        output_dir=out_dir,
        limit=20,
        resume=False,
        mock_fn=mock_call_llm,
    )

    assert len(results) == 20
    checkpoint_file = out_dir / "checkpoint.jsonl"
    metrics_file = out_dir / "metrics.json"

    assert checkpoint_file.exists()
    assert metrics_file.exists()

    # Verify per-instance checkpoint fields
    with open(checkpoint_file, "r", encoding="utf-8") as f:
        lines = [json.loads(line) for line in f if line.strip()]
    assert len(lines) == 20

    for record in lines:
        assert "instance_id" in record
        assert "code_snippet_path" in record
        assert "latency_ms" in record
        assert isinstance(record["latency_ms"], (int, float))
        assert "raw_prompt" in record
        assert "raw_response" in record
        assert "findings" in record
        assert len(record["findings"]) == 2
        for f in record["findings"]:
            assert "rule_id" in f
            assert "confidence" in f
            assert 0.0 < f["confidence"] <= 1.0

    # Verify metrics assertions
    assert metrics["validation_assertions"]["variance_greater_than_zero"] is True
    assert metrics["validation_assertions"]["exact_half_proportion_under_25"] is True
    assert metrics["validation_assertions"]["confidence_in_open_unit_interval"] is True
    assert metrics["validation_assertions"]["clean_checkpoints_written"] is True


def test_live_pilot_results_if_present():
    """Verify live pilot execution results satisfy all 4 criteria when results/pilot/ exists."""
    metrics_file = Path("results/pilot/metrics.json")
    checkpoint_file = Path("results/pilot/checkpoint.jsonl")

    if not (metrics_file.exists() and checkpoint_file.exists()):
        pytest.skip("Live pilot results not yet generated; skipping live assertion check")

    with open(metrics_file, "r", encoding="utf-8") as f:
        metrics = json.load(f)

    with open(checkpoint_file, "r", encoding="utf-8") as f:
        checkpoints = [json.loads(line) for line in f if line.strip()]

    assert len(checkpoints) >= 20, f"Expected at least 20 checkpoints, found {len(checkpoints)}"

    # Assertion 1: Var(c_L) > 0
    assert metrics["var_confidence"] > 0.0, f"Variance of c_L must be > 0, got {metrics['var_confidence']}"

    # Assertion 2: Exact 0.5000 proportion < 25%
    assert metrics["exact_0_50_proportion"] < 0.25, (
        f"Proportion of exact 0.5000 ({metrics['exact_0_50_proportion']:.2%}) must be < 25%"
    )

    # Assertion 3: Confidence scores strictly in (0.0, 1.0]
    for cp in checkpoints:
        for f in cp.get("findings", []):
            c = f.get("confidence")
            if c is not None:
                assert 0.0 < c <= 1.0, f"Finding confidence {c} outside (0.0, 1.0]"

    # Assertion 4: Clean checkpoint schema
    for cp in checkpoints:
        assert "instance_id" in cp
        assert "latency_ms" in cp
        assert "raw_prompt" in cp
        assert "raw_response" in cp
        assert "findings" in cp
        assert "parse_failure" in cp
