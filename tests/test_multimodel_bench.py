"""
tests/test_multimodel_bench.py — Unit tests for Phase B multi-model runner with real confidence elicitation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Tuple

from harness.run_multimodel_bench import parse_model_spec, run_model_evaluation, slugify_model


def test_slugify_model() -> None:
    assert slugify_model("llama3.2:latest") == "llama3.2_latest"
    assert slugify_model("qwen3.8:27b") == "qwen3.8_27b"
    assert slugify_model("deepinfra_deepseek-ai/DeepSeek-V3") == "deepinfra_deepseek-ai_DeepSeek-V3"


def test_parse_model_spec() -> None:
    assert parse_model_spec("deepinfra:deepseek-ai/DeepSeek-V3") == ("deepinfra", "deepseek-ai/DeepSeek-V3")
    assert parse_model_spec("anthropic:claude-sonnet-4-5") == ("anthropic", "claude-sonnet-4-5")
    assert parse_model_spec("gemini:gemini-2.5-flash") == ("gemini", "gemini-2.5-flash")
    assert parse_model_spec("llama3.2:latest", default_provider="ollama") == ("ollama", "llama3.2:latest")


def test_cloud_provider_dispatch_gemini_and_deepinfra(monkeypatch) -> None:
    from unittest.mock import MagicMock
    import api.main as api_main

    fake_json = json.dumps([
        {"rule_id": "GDPR-Art.32", "title": "HTTP", "severity": "high", "violation": "v", "remediation": "r", "confidence": 0.88}
    ])

    # Test Gemini dispatch
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {"candidates": [{"content": {"parts": [{"text": fake_json}]}}]}
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(api_main.httpx, "post", lambda *a, **kw: mock_resp)
    raw, prov = api_main.call_llm("sys", "usr")
    assert prov == "gemini"
    assert json.loads(raw)[0]["confidence"] == 0.88

    # Test DeepInfra dispatch with <think>...</think> stripping (DeepSeek-R1 style)
    mock_di = MagicMock()
    mock_di.raise_for_status.return_value = None
    mock_di.json.return_value = {
        "choices": [{"message": {"content": f"<think>reasoning...</think>\n```json\n{fake_json}\n```"}}]
    }
    monkeypatch.setenv("LLM_PROVIDER", "deepinfra")
    monkeypatch.setenv("DEEPINFRA_API_KEY", "test-key")
    monkeypatch.setattr(api_main.httpx, "post", lambda *a, **kw: mock_di)
    raw2, prov2 = api_main.call_llm("sys", "usr")
    assert prov2 == "deepinfra"
    assert json.loads(raw2)[0]["rule_id"] == "GDPR-Art.32"


def test_run_model_evaluation_real_confidences_and_resume(tmp_path: Path) -> None:
    dataset = tmp_path / "gdpr_mini.jsonl"
    items = [
        {
            "app_name": "AppA",
            "repo_url": "https://example.com/a",
            "commit_id": "c1",
            "code_snippet_path": "A.java:1-5",
            "violated_articles": [32],
            "code_snippet": "String url = \"http://plain.example.com\";",
        },
        {
            "app_name": "AppB",
            "repo_url": "https://example.com/b",
            "commit_id": "c2",
            "code_snippet_path": "B.java:1-5",
            "violated_articles": [6],
            "code_snippet": "collectUserData(email);",
        },
        {
            "app_name": "AppC",
            "repo_url": "https://example.com/c",
            "commit_id": "c3",
            "code_snippet_path": "C.java:1-5",
            "violated_articles": [5],
            "code_snippet": "log(userId);",
        },
    ]
    dataset.write_text("\n".join(json.dumps(x) for x in items) + "\n", encoding="utf-8")

    static_preds = tmp_path / "static_preds.json"
    static_preds.write_text(
        json.dumps([
            {"app_name": "AppA", "commit_id": "c1", "code_snippet_path": "A.java:1-5", "predicted": [32]},
            {"app_name": "AppB", "commit_id": "c2", "code_snippet_path": "B.java:1-5", "predicted": []},
            {"app_name": "AppC", "commit_id": "c3", "code_snippet_path": "C.java:1-5", "predicted": []},
        ]),
        encoding="utf-8",
    )

    responses = iter([
        json.dumps([{"rule_id": "GDPR-Art.32", "title": "HTTP", "severity": "high", "violation": "v", "remediation": "r", "confidence": 0.91}]),
        json.dumps([{"rule_id": "GDPR-Art.6", "title": "Consent", "severity": "high", "violation": "v", "remediation": "r", "confidence": 0.74}]),
        json.dumps([]),
    ])
    calls = 0

    def fake_llm(system_prompt: str, user_turn: str) -> Tuple[str, str]:
        nonlocal calls
        calls += 1
        return next(responses), "ollama:test-model"

    out_dir = tmp_path / "multimodel"
    summary = run_model_evaluation(
        model_name="llama3.2:latest",
        dataset_path=dataset,
        output_dir=out_dir,
        provider="ollama",
        static_predictions_path=static_preds,
        call_llm_fn=fake_llm,
    )
    assert calls == 3
    cfg = summary["evaluation_config"]
    assert cfg["model"] == "llama3.2:latest"
    assert cfg["provider"] == "ollama"
    assert cfg["model_digest"]
    assert cfg["temperature"] == 0.0
    assert cfg["total_evaluated"] == 3
    assert cfg["clean_count"] == 3
    assert cfg["timestamp_utc"]

    # Real verbalized confidences persisted (2 elicited, 1 empty)
    cal = summary["calibration"]
    assert cal["elicited_count"] == 2
    assert cal["empty_prediction_count"] == 1
    assert "exact_match" in cal
    assert "partial_hit" in cal

    # Paired label-level complementarity computed
    comp = summary["label_level_complementarity"]
    assert comp is not None
    assert comp["n_clean"] == 3
    assert comp["partial_hit"]["c_both"] == 1
    assert comp["partial_hit"]["c_l_only"] == 1
    assert comp["partial_hit"]["c_neither"] == 1

    # Resume must make zero additional LLM calls
    summary2 = run_model_evaluation(
        model_name="llama3.2:latest",
        dataset_path=dataset,
        output_dir=out_dir,
        provider="ollama",
        resume=True,
        static_predictions_path=static_preds,
        call_llm_fn=fake_llm,
    )
    assert calls == 3
    assert summary2["evaluation_config"]["total_evaluated"] == 3
