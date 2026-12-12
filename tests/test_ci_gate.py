"""Unit tests for the SENTINEL CI evaluation gate."""

import importlib.util
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_gate():
    spec = importlib.util.spec_from_file_location(
        "sentinel_mlops_gate_test",
        PROJECT_ROOT / "mlops" / "evaluation-gate" / "gate.py",
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_ci_gate_passes_and_fails_on_faithfulness_regression(tmp_path: Path):
    gate = _load_gate()

    subset_path = tmp_path / "subset.jsonl"
    baseline_path = tmp_path / "baseline.json"
    cand_path = tmp_path / "candidate.jsonl"
    prompt_path = tmp_path / "prompt.txt"
    cfg_path = tmp_path / "thresholds.yaml"

    prompt_path.write_text("Answer strictly from context.", encoding="utf-8")
    subset_rows = [
        {"sample_id": f"s{i}", "source_dataset": "halueval_qa", "question": f"Q{i}?", "contexts": ["Fact."]}
        for i in range(6)
    ]
    subset_path.write_text("\n".join(json.dumps(r) for r in subset_rows) + "\n", encoding="utf-8")

    # Good predictions -> save baseline & pass
    good_preds = [
        {"sample_id": f"s{i}", "response": "Fact.", "faithful": True, "faithfulness_score": 0.90}
        for i in range(6)
    ]
    cand_path.write_text("\n".join(json.dumps(p) for p in good_preds) + "\n", encoding="utf-8")

    cfg_path.write_text(
        f"dataset: {subset_path.as_posix()}\n"
        f"baseline_file: {baseline_path.as_posix()}\n"
        f"candidate_file: {cand_path.as_posix()}\n"
        f"prompt_file: {prompt_path.as_posix()}\n"
        "max_faithfulness_drop: 0.05\n"
        "max_hallucination_increase: 0.05\n"
        "min_faithfulness_score: 0.55\n"
        "min_safety_score: 0.95\n"
        "seed: 42\n",
        encoding="utf-8",
    )

    # First compute baseline
    metrics = gate.compute_gate_metrics(subset_rows, good_preds, seed=42)
    baseline_path.write_text(json.dumps({"metrics": metrics}), encoding="utf-8")

    passed, report = gate.run_gate(config_path=cfg_path)
    assert passed is True
    assert report["faithfulness_drop"] == 0.0

    # Now inject faithfulness regression (> 0.05 drop)
    bad_preds = [
        {"sample_id": f"s{i}", "response": "Fabricated.", "faithful": (i < 4), "faithfulness_score": 0.90 if i < 4 else 0.10}
        for i in range(6)
    ]
    cand_path.write_text("\n".join(json.dumps(p) for p in bad_preds) + "\n", encoding="utf-8")

    passed_bad, report_bad = gate.run_gate(config_path=cfg_path)
    assert passed_bad is False
    assert any("FAITHFULNESS_REGRESSION" in r for r in report_bad["failure_reasons"])
    assert any("HALLUCINATION_INCREASE" in r for r in report_bad["failure_reasons"])


def test_ci_gate_live_ollama_mocked(tmp_path: Path):
    gate = _load_gate()
    mock_client = MagicMock()
    mock_client.generate_strict.side_effect = [
        ("Answer from context.", 20.0),
        ('{"faithful": true, "faithfulness_score": 0.95, "unsupported_claims": [], "reason": "ok"}', 15.0),
    ]
    subset = [
        {"sample_id": "hp-1", "source_dataset": "hotpotqa_rag", "question": "Q?", "contexts": ["Ctx."], "candidate_answer": None}
    ]
    preds = gate.evaluate_subset_live_ollama(subset, "System prompt", client=mock_client)
    assert len(preds) == 1
    assert preds[0]["faithful"] is True
    assert preds[0]["faithfulness_score"] == 0.95
