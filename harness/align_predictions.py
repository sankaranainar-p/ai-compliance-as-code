"""
harness/align_predictions.py — Dataset Alignment & Parse Failure Imputation.

Phase 5 Step 1:
  - Ingests static benchmark predictions (results/gdpr_full_887/predictions.json).
  - Ingests neural detector predictions (results/gdpr_full_887_llm/predictions.json).
  - Aligns on exact paired instance keys:
      * Clean paired intersection (N=881 instances).
      * Combined imputed dataset (N=887 instances): The 6 LLM parse failures are
        imputed with llm_predicted=[] and parse_failure=True.
  - Saves aligned records to results/gdpr_aligned_paired.json.
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from harness.complementarity import (
    article_to_bucket,
    determine_correctness,
    extract_granularity,
    extract_target_article,
)

logger = logging.getLogger("harness.align_predictions")
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def load_prediction_file(path: Path) -> List[Dict[str, Any]]:
    """Load predictions from json array or jsonl checkpoints."""
    if not path.exists():
        raise FileNotFoundError(f"Prediction file does not exist: {path}")

    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []

    if text.startswith("["):
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Failed to parse JSON array from {path}: {exc}") from exc

    # Parse JSONL lines
    records: List[Dict[str, Any]] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            logger.warning("Skipping malformed JSON line %d in %s: %s", idx, path, exc)
    return records


def build_aligned_record(
    key: str,
    s_rec: Dict[str, Any],
    l_rec: Optional[Dict[str, Any]],
    parse_failure: bool = False,
) -> Dict[str, Any]:
    """Build a unified aligned record containing static and LLM evaluation outputs."""
    granularity = extract_granularity(s_rec)
    s_correct = determine_correctness(s_rec, granularity=granularity)
    gt = s_rec.get("ground_truth", [])

    if l_rec is not None and not parse_failure:
        l_pred = l_rec.get("predicted", [])
        l_correct = determine_correctness(l_rec, granularity=granularity)
        llm_conf = l_rec.get("confidence") or l_rec.get("calibrated_confidence")
    else:
        l_pred = []
        l_correct = False
        llm_conf = 0.0
        parse_failure = True

    target_art = extract_target_article(s_rec) or (extract_target_article(l_rec) if l_rec else None)

    return {
        "key": key,
        "instance_key": key,
        "app_name": s_rec.get("app_name", ""),
        "repo_url": s_rec.get("repo_url", ""),
        "commit_id": s_rec.get("commit_id", ""),
        "code_snippet_path": s_rec.get("code_snippet_path", ""),
        "code_snippet": s_rec.get("code_snippet", ""),
        "ground_truth": gt,
        "static_predicted": s_rec.get("predicted", []),
        "llm_predicted": l_pred,
        "static_correct": bool(s_corr_val := s_correct),
        "llm_correct": bool(l_correct),
        "disagreement": bool(s_corr_val != l_correct),
        "granularity": granularity,
        "target_article": target_art,
        "article_bucket": article_to_bucket(target_art),
        "parse_failure": bool(parse_failure),
        "llm_confidence": float(llm_conf) if llm_conf is not None else None,
        "static_record": s_rec,
        "llm_record": l_rec if l_rec is not None else {
            "key": key,
            "predicted": [],
            "ground_truth": gt,
            "parse_failure": True,
        },
    }


def align_datasets(
    static_preds_path: Path,
    llm_preds_path: Path,
    output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Align static and neural detector runs, handling the 6 parse failures.

    Returns:
        Dictionary containing metadata, clean_881, and imputed_887 record sets.
    """
    s_records = load_prediction_file(static_preds_path)
    l_records = load_prediction_file(llm_preds_path)

    static_map = {r["key"]: r for r in s_records if "key" in r}
    llm_map = {r["key"]: r for r in l_records if "key" in r}

    static_keys = set(static_map.keys())
    llm_keys = set(llm_map.keys())

    matched_keys = sorted(static_keys & llm_keys)
    missing_in_llm = sorted(static_keys - llm_keys)

    logger.info("Found %d static records and %d LLM records", len(static_keys), len(llm_keys))
    logger.info("Clean matched intersection: %d instances", len(matched_keys))
    logger.info("Missing in LLM (parse failures): %d instances", len(missing_in_llm))

    # 1. Clean Intersection (N=881)
    clean_records: List[Dict[str, Any]] = []
    for k in matched_keys:
        clean_records.append(
            build_aligned_record(k, static_map[k], llm_map[k], parse_failure=False)
        )

    # 2. Imputed Combined Dataset (N=887)
    imputed_records: List[Dict[str, Any]] = list(clean_records)
    for k in missing_in_llm:
        imputed_records.append(
            build_aligned_record(k, static_map[k], None, parse_failure=True)
        )

    # Sort imputed records by instance key for deterministic ordering
    imputed_records.sort(key=lambda r: r["key"])

    contingency_clean = {
        "both_correct": sum(1 for r in clean_records if r["static_correct"] and r["llm_correct"]),
        "static_only": sum(1 for r in clean_records if r["static_correct"] and not r["llm_correct"]),
        "llm_only": sum(1 for r in clean_records if not r["static_correct"] and r["llm_correct"]),
        "both_incorrect": sum(1 for r in clean_records if not r["static_correct"] and not r["llm_correct"]),
    }
    contingency_imputed = {
        "both_correct": sum(1 for r in imputed_records if r["static_correct"] and r["llm_correct"]),
        "static_only": sum(1 for r in imputed_records if r["static_correct"] and not r["llm_correct"]),
        "llm_only": sum(1 for r in imputed_records if not r["static_correct"] and r["llm_correct"]),
        "both_incorrect": sum(1 for r in imputed_records if not r["static_correct"] and not r["llm_correct"]),
    }

    result = {
        "metadata": {
            "total_static": len(static_keys),
            "total_llm": len(llm_keys),
            "clean_intersection_count": len(clean_records),
            "imputed_total_count": len(imputed_records),
            "parse_failure_count": len(missing_in_llm),
            "contingency_clean_881": contingency_clean,
            "contingency_imputed_887": contingency_imputed,
        },
        "clean_881": clean_records,
        "imputed_887": imputed_records,
        "records": imputed_records,  # Primary collection
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        logger.info("Saved aligned predictions to %s", output_path)

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Align static and LLM predictions with parse failure imputation.")
    parser.add_argument(
        "--static",
        type=Path,
        default=Path("results/gdpr_full_887/predictions.json"),
        help="Path to static detector predictions.",
    )
    parser.add_argument(
        "--llm",
        type=Path,
        default=Path("results/gdpr_full_887_llm/predictions.json"),
        help="Path to LLM detector predictions.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("results/gdpr_aligned_paired.json"),
        help="Destination path for aligned paired predictions.",
    )
    args = parser.parse_args()
    align_datasets(args.static, args.llm, args.output)


if __name__ == "__main__":
    main()
