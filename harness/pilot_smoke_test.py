"""
harness/pilot_smoke_test.py — Pilot benchmark smoke test for verbalized confidence elicitation.

Executes 20 representative code snippets from data/gdpr_task2.jsonl through the local
LLM detector pipeline (Ollama / llama3.2), records per-instance latency, raw prompts,
raw responses, and parsed findings to results/pilot/checkpoint.jsonl, and calculates
summary calibration statistics in results/pilot/metrics.json.

Asserts:
  1. Var(c_L) > 0 (non-zero variance in verbalized epistemic confidence).
  2. Exact 0.5000 proportion < 25% (absence of flatline sentinel defaults).
  3. All confidence scores strictly reside in (0.0, 1.0].
  4. Clean JSON checkpoint emission with latency_ms, raw_prompt, raw_response, findings.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Bootstrap project root
_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from api.schemas import ComplianceFinding
from detectors.llm import LLMDetector
from harness.label_mapper import LabelMapper

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("harness.pilot_smoke_test")


def select_representative_snippets(dataset_path: Path, count: int = 20) -> List[Dict[str, Any]]:
    """Select a stratified, representative set of snippets across apps and articles."""
    if not dataset_path.exists():
        raise FileNotFoundError(f"Dataset file not found: {dataset_path}")

    with open(dataset_path, "r", encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]

    by_app: Dict[str, List[Dict[str, Any]]] = {}
    for r in records:
        app = r.get("app_name", "unknown")
        by_app.setdefault(app, []).append(r)

    selected: List[Dict[str, Any]] = []
    # Stratified round-robin across distinct apps
    while len(selected) < count and any(by_app.values()):
        for app in list(by_app.keys()):
            if by_app[app]:
                selected.append(by_app[app].pop(0))
                if len(selected) == count:
                    break

    return selected


def compute_calibration_statistics(
    records: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute mean, std dev, variance, min, max, unique values, and sentinel frequency."""
    finding_confidences: List[float] = []
    instance_confidences: List[float] = []
    parse_failures = 0

    for r in records:
        if r.get("parse_failure", False):
            parse_failures += 1

        c_inst = r.get("confidence")
        if c_inst is not None and isinstance(c_inst, (int, float)):
            instance_confidences.append(float(c_inst))

        for conf in r.get("finding_confidences", []):
            if conf is not None and isinstance(conf, (int, float)):
                finding_confidences.append(float(conf))

    # All evaluated confidences
    target_confidences = finding_confidences if finding_confidences else instance_confidences

    if not target_confidences:
        return {
            "total_instances": len(records),
            "total_findings": 0,
            "finding_confidences_count": 0,
            "instance_confidences_count": len(instance_confidences),
            "mean_confidence": 0.0,
            "std_confidence": 0.0,
            "var_confidence": 0.0,
            "min_confidence": 0.0,
            "max_confidence": 0.0,
            "unique_confidences_count": 0,
            "unique_confidences": [],
            "exact_0_50_count": 0,
            "exact_0_50_proportion": 0.0,
            "mean_latency_ms": 0.0,
            "parse_failure_count": parse_failures,
            "parse_failure_rate": parse_failures / max(1, len(records)),
            "validation_assertions": {
                "variance_greater_than_zero": False,
                "exact_half_proportion_under_25": False,
                "confidence_in_open_unit_interval": False,
                "clean_checkpoints_written": len(records) > 0,
            },
        }

    n = len(target_confidences)
    mean_c = sum(target_confidences) / n
    var_c = sum((c - mean_c) ** 2 for c in target_confidences) / n
    std_c = math.sqrt(var_c)
    min_c = min(target_confidences)
    max_c = max(target_confidences)
    unique_c = sorted(list(set(round(c, 4) for c in target_confidences)))

    # Frequency of exact 0.5000 sentinel
    exact_half_count = sum(1 for c in target_confidences if abs(c - 0.50) < 1e-6)
    exact_half_prop = exact_half_count / n

    latencies = [r.get("latency_ms", 0.0) for r in records if r.get("latency_ms") is not None]
    mean_latency = (sum(latencies) / len(latencies)) if latencies else 0.0

    in_unit_interval = all(0.0 < c <= 1.0 for c in target_confidences)

    assertions = {
        "variance_greater_than_zero": bool(var_c > 0.0),
        "exact_half_proportion_under_25": bool(exact_half_prop < 0.25),
        "confidence_in_open_unit_interval": bool(in_unit_interval),
        "clean_checkpoints_written": bool(len(records) >= 20),
    }

    return {
        "total_instances": len(records),
        "total_findings": sum(len(r.get("findings", [])) for r in records),
        "finding_confidences_count": len(finding_confidences),
        "instance_confidences_count": len(instance_confidences),
        "mean_confidence": round(mean_c, 4),
        "std_confidence": round(std_c, 4),
        "var_confidence": round(var_c, 6),
        "min_confidence": round(min_c, 4),
        "max_confidence": round(max_c, 4),
        "unique_confidences_count": len(unique_c),
        "unique_confidences": unique_c,
        "exact_0_50_count": exact_half_count,
        "exact_0_50_proportion": round(exact_half_prop, 4),
        "mean_latency_ms": round(mean_latency, 2),
        "parse_failure_count": parse_failures,
        "parse_failure_rate": round(parse_failures / max(1, len(records)), 4),
        "validation_assertions": assertions,
    }


def run_pilot_smoke_test(
    dataset_path: Path,
    output_dir: Path,
    limit: int = 20,
    resume: bool = True,
    mock_fn: Optional[Any] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Execute the pilot smoke test on `limit` snippets and persist checkpoints and metrics."""
    output_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_file = output_dir / "checkpoint.jsonl"
    metrics_file = output_dir / "metrics.json"

    snippets = select_representative_snippets(dataset_path, count=limit)
    logger.info("Selected %d representative snippets from %s", len(snippets), dataset_path)

    # Load existing checkpoint if resuming
    completed_map: Dict[str, Dict[str, Any]] = {}
    if resume and checkpoint_file.exists():
        with open(checkpoint_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        record = json.loads(line)
                        iid = record.get("instance_id")
                        if iid:
                            completed_map[iid] = record
                    except json.JSONDecodeError:
                        continue
        logger.info("Loaded %d existing records from %s", len(completed_map), checkpoint_file)

    mapper = LabelMapper()
    detector = LLMDetector(call_llm_fn=mock_fn)

    results: List[Dict[str, Any]] = []

    for i, s in enumerate(snippets):
        app_name = s.get("app_name", "unknown")
        commit_id = s.get("commit_id") or s.get("Commit_ID", "unknown")
        code_path = s.get("code_snippet_path", "unknown")
        instance_id = f"{app_name}::{commit_id}::{code_path}"

        if instance_id in completed_map:
            logger.info("[%d/%d] Skipping already completed instance: %s", i + 1, len(snippets), instance_id)
            results.append(completed_map[instance_id])
            continue

        raw_code = s.get("code_snippet", "")
        gt_raw = s.get("violated_articles", [])
        if isinstance(gt_raw, list):
            gt_articles = [int(x) for x in gt_raw]
        elif gt_raw is not None:
            gt_articles = [int(gt_raw)]
        else:
            gt_articles = []

        logger.info("[%d/%d] Processing %s (%s)...", i + 1, len(snippets), app_name, code_path)

        try:
            detailed = detector.detect_detailed(raw_code, file_path=code_path)
            findings: List[ComplianceFinding] = detailed["findings"]
            provider = detailed["provider"]
            raw_prompt = detailed["raw_prompt"]
            raw_response = detailed["raw_response"]
            latency_ms = detailed["latency_ms"]
            parse_failure = False
        except Exception as exc:
            logger.warning("Error processing instance %s: %s", instance_id, exc)
            findings = []
            provider = "error"
            raw_prompt = ""
            raw_response = str(exc)
            latency_ms = 0.0
            parse_failure = True

        finding_confs: List[float] = [
            float(f.confidence) for f in findings if f.confidence is not None
        ]
        inst_conf: Optional[float] = max(finding_confs) if finding_confs else None

        predicted_articles: List[int] = []
        for f in findings:
            art = mapper.rule_to_article(f.rule_id)
            if art is not None and art not in predicted_articles:
                predicted_articles.append(art)
        predicted_articles.sort()

        record = {
            "instance_id": instance_id,
            "app_name": app_name,
            "repo_url": s.get("repo_url", ""),
            "commit_id": commit_id,
            "code_snippet_path": code_path,
            "ground_truth": sorted(gt_articles),
            "predicted": predicted_articles,
            "confidence": inst_conf,
            "finding_confidences": finding_confs,
            "findings": [f.model_dump() for f in findings],
            "latency_ms": latency_ms,
            "raw_prompt": raw_prompt,
            "raw_response": raw_response,
            "provider": provider,
            "parse_failure": parse_failure,
        }

        # Flush record immediately to checkpoint file
        with open(checkpoint_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
            f.flush()
            os.fsync(f.fileno())

        results.append(record)
        completed_map[instance_id] = record

    metrics = compute_calibration_statistics(results)

    with open(metrics_file, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    logger.info("Saved pilot checkpoint to %s and metrics to %s", checkpoint_file, metrics_file)
    return results, metrics


def print_summary_table(metrics: Dict[str, Any]) -> None:
    """Pretty print summary calibration and performance statistics."""
    assertions = metrics.get("validation_assertions", {})
    print("\n" + "=" * 70)
    print("      PILOT BENCHMARK SMOKE TEST SUMMARY (N=20)")
    print("=" * 70)
    print(f"Total Instances Evaluated : {metrics.get('total_instances')}")
    print(f"Total Findings Detected   : {metrics.get('total_findings')}")
    print(f"Finding Confidences Count : {metrics.get('finding_confidences_count')}")
    print(f"Mean Confidence           : {metrics.get('mean_confidence'):.4f}")
    print(f"Confidence Std Dev (σ)    : {metrics.get('std_confidence'):.4f}")
    print(f"Confidence Variance (σ²)  : {metrics.get('var_confidence'):.6f}")
    print(f"Min / Max Confidence      : {metrics.get('min_confidence'):.4f} / {metrics.get('max_confidence'):.4f}")
    print(f"Unique Confidence Values  : {metrics.get('unique_confidences_count')}")
    print(f"Unique Confidences        : {metrics.get('unique_confidences')}")
    print(f"Exact 0.5000 Sentinel %   : {metrics.get('exact_0_50_proportion') * 100:.2f}% (Count: {metrics.get('exact_0_50_count')})")
    print(f"Mean Latency per Snippet  : {metrics.get('mean_latency_ms'):.1f} ms")
    print(f"Parse Failure Rate        : {metrics.get('parse_failure_rate') * 100:.2f}%")
    print("-" * 70)
    print("VALIDATION ASSERTIONS:")
    for k, passed in assertions.items():
        symbol = "✓ PASS" if passed else "✗ FAIL"
        print(f"  [{symbol}] {k}")
    print("=" * 70 + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Pilot Benchmark Smoke Test")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=_ROOT / "data" / "gdpr_task2.jsonl",
        help="Path to GDPR-Bench-Android Task 2 JSONL dataset",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=_ROOT / "results" / "pilot",
        help="Directory to save checkpoint.jsonl and metrics.json",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Number of snippets to evaluate (default: 20)",
    )
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Overwrite existing checkpoint instead of resuming",
    )
    args = parser.parse_args()

    results, metrics = run_pilot_smoke_test(
        dataset_path=args.dataset,
        output_dir=args.output_dir,
        limit=args.limit,
        resume=not args.no_resume,
    )
    print_summary_table(metrics)


if __name__ == "__main__":
    main()
