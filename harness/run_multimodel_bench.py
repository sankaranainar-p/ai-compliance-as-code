"""
harness/run_multimodel_bench.py — Resumable Multi-Model Benchmark Runner with Real Confidence Elicitation.

Runs one or more local Ollama (or cloud) LLM models across data/gdpr_task2.jsonl at T=0.0,
persisting per-instance verbalized confidences, raw responses, latencies, and full provenance
metadata (model, provider, temperature, prompt_version, timestamp_utc).

After each model finishes, computes:
  1. Exact-match and multi-label Micro/Macro-F1 metrics.
  2. Paired complementarity against results/gdpr_full_887/predictions.json (both exact-match
     and label-level partial-hit complementarity).
  3. Real verbalized confidence calibration (Murphy Brier decomposition + ECE) strictly on
     instances with non-null elicited confidence (no silent imputation).

Usage:
  python3 -m harness.run_multimodel_bench --models llama3.2:latest llama3.1:latest qwen3.8:27b
  python3 -m harness.run_multimodel_bench --models llama3.2:latest --limit 5 --output-dir /tmp/mm_smoke
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import httpx
from dotenv import load_dotenv

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from detectors.llm import LLMDetector
from harness.complementarity import compute_label_level_complementarity
from harness.label_mapper import LabelMapper
from harness.metrics import compute_calibration_analysis, compute_multilabel_metrics

logger = logging.getLogger("harness.run_multimodel_bench")

DEFAULT_MODELS = ["llama3.2:latest", "llama3.1:latest", "qwen3.8:27b"]

_PROVIDER_MODEL_ENV = {
    "ollama": "OLLAMA_MODEL",
    "anthropic": "ANTHROPIC_MODEL",
    "gemini": "GEMINI_MODEL",
    "deepinfra": "DEEPINFRA_MODEL",
}


def parse_model_spec(spec: str, default_provider: str = "ollama") -> Tuple[str, str]:
    """Parse 'provider:model' (e.g. 'deepinfra:deepseek-ai/DeepSeek-V3') into (provider, model)."""
    for known in _PROVIDER_MODEL_ENV:
        prefix = f"{known}:"
        if spec.startswith(prefix):
            return known, spec[len(prefix):]
    return default_provider, spec


def resolve_model_digest(provider: str, model_name: Optional[str]) -> str:
    """Resolve a reproducible model/rule-pack digest for run manifests without failing offline."""
    explicit = os.environ.get("MODEL_DIGEST")
    if explicit:
        return explicit.strip()

    prov = (provider or "").lower().strip()
    if prov == "static":
        rule_file = _ROOT / "rules" / "gdpr.json"
        if rule_file.is_file():
            digest = hashlib.sha256(rule_file.read_bytes()).hexdigest()[:16]
            return f"sha256:{digest}"
        return "static:unpinned"

    if prov == "ollama" and model_name:
        base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        try:
            resp = httpx.post(f"{base_url}/api/show", json={"name": model_name}, timeout=2.0)
            if resp.status_code == 200:
                payload = resp.json()
                for key in ("digest", "modified_at"):
                    val = payload.get(key)
                    if isinstance(val, str) and val.strip():
                        return val.strip()
        except Exception:
            pass
        return f"ollama:{model_name}:unpinned"

    if model_name:
        return f"{prov}:{model_name}" if prov else str(model_name)
    return "unpinned"


def slugify_model(model_name: str) -> str:
    """Convert a model identifier like 'qwen3.8:27b' into a safe directory slug."""
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", model_name).strip("_")


def load_gdpr_jsonl(dataset_path: Path, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Load Task 2 records from data/gdpr_task2.jsonl."""
    records: List[Dict[str, Any]] = []
    with dataset_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
            if limit is not None and len(records) >= limit:
                break
    return records


def _make_key(item: Dict[str, Any], idx: int) -> str:
    commit = item.get("commit_id") or item.get("Commit_ID") or "unknown"
    return f"{item.get('app_name', 'unknown')}::{commit}::{item.get('code_snippet_path', 'unknown')}::{idx}"


def run_model_evaluation(
    model_name: str,
    dataset_path: Path,
    output_dir: Path,
    *,
    provider: str = "ollama",
    limit: Optional[int] = None,
    resume: bool = True,
    static_predictions_path: Optional[Path] = None,
    call_llm_fn: Optional[Callable[[str, str], Tuple[str, str]]] = None,
) -> Dict[str, Any]:
    """Run resumable evaluation for a single model with real verbalized confidence capture."""
    model_dir = output_dir / slugify_model(f"{provider}_{model_name}" if provider != "ollama" else model_name)
    model_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_file = model_dir / "checkpoints.jsonl"
    predictions_file = model_dir / "predictions.json"
    metrics_file = model_dir / "metrics.json"

    model_env_key = _PROVIDER_MODEL_ENV.get(provider, "OLLAMA_MODEL")
    prev_provider = os.environ.get("LLM_PROVIDER")
    prev_model = os.environ.get(model_env_key)
    os.environ["LLM_PROVIDER"] = provider
    os.environ[model_env_key] = model_name

    try:
        items = load_gdpr_jsonl(dataset_path, limit=limit)
        completed: Dict[str, Dict[str, Any]] = {}
        if resume and checkpoint_file.exists():
            with checkpoint_file.open("r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                        if rec.get("key"):
                            completed[rec["key"]] = rec
                    except json.JSONDecodeError:
                        continue

        mapper = LabelMapper()
        detector = LLMDetector(call_llm_fn=call_llm_fn)
        ordered_records: List[Dict[str, Any]] = []

        for idx, item in enumerate(items):
            key = _make_key(item, idx)
            if key in completed:
                ordered_records.append(completed[key])
                continue

            code = item.get("code_snippet", "")
            code_path = item.get("code_snippet_path", "Sample.java")
            gt_raw = item.get("violated_articles", [])
            gt = sorted(int(a) for a in gt_raw) if isinstance(gt_raw, list) else ([int(gt_raw)] if gt_raw is not None else [])

            detailed = None
            last_exc: Optional[Exception] = None
            for attempt in range(3):
                try:
                    detailed = detector.detect_detailed(code, file_path=code_path)
                    break
                except Exception as exc:
                    last_exc = exc
                    msg = str(exc).lower()
                    if attempt < 2 and any(tok in msg for tok in ("429", "500", "502", "503", "504", "timeout", "rate")):
                        time.sleep(2.0 ** attempt)
                        continue
                    break

            if detailed is not None:
                findings = detailed["findings"]
                latency_ms = detailed["latency_ms"]
                provider_label = detailed["provider"]
                parse_failure = False
            else:
                logger.warning("[%s/%s] item %d failed: %s", provider, model_name, idx, last_exc)
                findings = []
                latency_ms = 0.0
                provider_label = f"{provider}:error"
                parse_failure = True

            predicted: List[int] = []
            finding_confs: List[float] = []
            for f in findings:
                art = mapper.rule_to_article(f.rule_id)
                if art is not None and art not in predicted:
                    predicted.append(art)
                if f.confidence is not None:
                    finding_confs.append(float(f.confidence))
            predicted.sort()

            inst_conf: Optional[float] = max(finding_confs) if finding_confs else None
            rec = {
                "key": key,
                "app_name": item.get("app_name", ""),
                "repo_url": item.get("repo_url", ""),
                "commit_id": item.get("commit_id") or item.get("Commit_ID", ""),
                "code_snippet_path": code_path,
                "ground_truth": gt,
                "predicted": predicted,
                "confidence": inst_conf,
                "finding_confidences": finding_confs,
                "num_findings": len(findings),
                "latency_ms": latency_ms,
                "provider": provider_label,
                "model": model_name,
                "temperature": 0.0,
                "parse_failure": parse_failure,
            }

            with checkpoint_file.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
                fh.flush()

            completed[key] = rec
            ordered_records.append(rec)

        predictions_file.write_text(json.dumps(ordered_records, indent=2), encoding="utf-8")

        clean = [r for r in ordered_records if not r.get("parse_failure")]
        ml_metrics = compute_multilabel_metrics(
            [r["predicted"] for r in clean],
            [r["ground_truth"] for r in clean],
        ).to_dict() if clean else {}

        # Real verbalized confidence calibration (strictly on non-null elicited confidences)
        elicited = [r for r in clean if r.get("confidence") is not None]
        calibration_summary: Dict[str, Any] = {
            "elicited_count": len(elicited),
            "empty_prediction_count": len(clean) - len(elicited),
        }
        if len(elicited) >= 2:
            confs = [float(r["confidence"]) for r in elicited]
            exact_labels = [1 if set(r["predicted"]) == set(r["ground_truth"]) else 0 for r in elicited]
            partial_labels = [1 if (set(r["predicted"]) & set(r["ground_truth"])) else 0 for r in elicited]
            num_bins = min(5, len(elicited))
            calibration_summary["exact_match"] = compute_calibration_analysis(
                confs, exact_labels, num_bins=num_bins, strategy="quantile"
            ).to_dict()
            calibration_summary["partial_hit"] = compute_calibration_analysis(
                confs, partial_labels, num_bins=num_bins, strategy="quantile"
            ).to_dict()

        # Optional paired label-level complementarity against static predictions
        paired_summary: Optional[Dict[str, Any]] = None
        if static_predictions_path and static_predictions_path.is_file():
            static_raw = json.loads(static_predictions_path.read_text(encoding="utf-8"))
            static_by_key = {
                f"{r.get('app_name','')}::{r.get('commit_id','')}::{r.get('code_snippet_path','')}": r
                for r in static_raw
                if isinstance(r, dict)
            }
            paired: List[Dict[str, Any]] = []
            for r in clean:
                skey = f"{r['app_name']}::{r['commit_id']}::{r['code_snippet_path']}"
                srec = static_by_key.get(skey)
                if srec is not None:
                    paired.append({
                        "ground_truth": r["ground_truth"],
                        "static_predicted": srec.get("predicted", []),
                        "llm_predicted": r["predicted"],
                        "parse_failure": False,
                    })
            if paired:
                paired_summary = compute_label_level_complementarity(paired)

        latencies = [r["latency_ms"] for r in clean if r.get("latency_ms")]
        model_digest = resolve_model_digest(provider, model_name)
        summary = {
            "evaluation_config": {
                "provider": provider,
                "model": model_name,
                "model_digest": model_digest,
                "temperature": 0.0,
                "prompt_version": "v1",
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "dataset_path": str(dataset_path),
                "total_evaluated": len(ordered_records),
                "clean_count": len(clean),
                "parse_failure_count": len(ordered_records) - len(clean),
                "mean_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
            },
            "multilabel_metrics": ml_metrics,
            "calibration": calibration_summary,
            "label_level_complementarity": paired_summary,
        }
        metrics_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return summary
    finally:
        if prev_provider is None:
            os.environ.pop("LLM_PROVIDER", None)
        else:
            os.environ["LLM_PROVIDER"] = prev_provider
        if prev_model is None:
            os.environ.pop(model_env_key, None)
        else:
            os.environ[model_env_key] = prev_model


def main(argv: Optional[Sequence[str]] = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description="Run resumable multi-model GDPR-Bench-Android evaluation with real confidence elicitation."
    )
    parser.add_argument(
        "--models",
        nargs="+",
        default=DEFAULT_MODELS,
        help="Model names or provider:model specs (e.g. deepinfra:deepseek-ai/DeepSeek-V3 anthropic:claude-sonnet-4-5 gemini:gemini-2.5-flash).",
    )
    parser.add_argument("--provider", type=str, default="ollama", help="Default LLM provider (ollama, anthropic, gemini, deepinfra).")
    parser.add_argument("--dataset", type=str, default="data/gdpr_task2.jsonl", help="Path to GDPR Task 2 JSONL.")
    parser.add_argument("--static-predictions", type=str, default="results/gdpr_full_887/predictions.json")
    parser.add_argument("--output-dir", type=str, default="results/multimodel", help="Output directory.")
    parser.add_argument("--limit", type=int, default=None, help="Optional limit on instances per model.")
    parser.add_argument("--no-resume", action="store_true", help="Restart from scratch instead of resuming.")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    dataset_path = Path(args.dataset)
    static_path = Path(args.static_predictions)
    out_dir = Path(args.output_dir)

    all_summaries: Dict[str, Any] = {}
    for spec in args.models:
        prov, model = parse_model_spec(spec, default_provider=args.provider)
        logger.info("=== Running %s:%s (limit=%s) ===", prov, model, args.limit)
        all_summaries[f"{prov}:{model}"] = run_model_evaluation(
            model_name=model,
            dataset_path=dataset_path,
            output_dir=out_dir,
            provider=prov,
            limit=args.limit,
            resume=not args.no_resume,
            static_predictions_path=static_path if static_path.is_file() else None,
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "comparison_summary.json").write_text(json.dumps(all_summaries, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
