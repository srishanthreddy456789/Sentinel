"""Unit tests for DeepEval / RAGAS / SENTINEL baseline comparison runner."""

import csv
import json
from pathlib import Path

from benchmarks.run_baselines import (
    compute_pairwise_agreement,
    run_baselines,
    select_stratified_rows,
    summarize_framework_agreement,
)


def test_select_stratified_rows_balanced():
    rows = [
        {"sample_id": f"s{i}", "human_label": "faithful" if i % 2 == 0 else "unfaithful"}
        for i in range(20)
    ]
    sub1 = select_stratified_rows(rows, n_samples=10, seed=42)
    sub2 = select_stratified_rows(rows, n_samples=10, seed=42)
    assert sub1 == sub2
    assert len(sub1) == 10
    assert sum(1 for r in sub1 if r["human_label"] == "faithful") == 5


def test_summarize_framework_handles_failures():
    rows = [
        {"sample_id": "s1", "human_label": "faithful"},
        {"sample_id": "s2", "human_label": "unfaithful"},
        {"sample_id": "s3", "human_label": "unfaithful"},
    ]
    preds = [
        {"sample_id": "s1", "score": 0.9, "verdict": "faithful", "latency_ms": 100.0, "success": True},
        {"sample_id": "s2", "score": 0.1, "verdict": "unfaithful", "latency_ms": 120.0, "success": True},
        {"sample_id": "s3", "score": None, "verdict": None, "latency_ms": 50.0, "success": False},
    ]
    summary = summarize_framework_agreement(rows, preds, seed=42)
    assert summary["n_total"] == 3
    assert summary["n_valid"] == 2
    assert summary["n_failed"] == 1
    assert summary["accuracy"]["value"] == 1.0


def test_pairwise_agreement_and_cached_run_baselines(tmp_path: Path):
    rows = [
        {
            "sample_id": f"h{i}",
            "source_dataset": "halueval_qa",
            "question": f"Q{i}?",
            "context": "Paris is the capital of France.",
            "response": "Paris is the capital of France." if i % 2 == 0 else "Lyon is the capital.",
            "human_label": "faithful" if i % 2 == 0 else "unfaithful",
            "notes": "",
        }
        for i in range(6)
    ]
    csv_path = tmp_path / "labels.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    judge_dir = tmp_path / "judge"
    out_dir = tmp_path / "baselines"
    judge_dir.mkdir()
    out_dir.mkdir()

    (judge_dir / "predictions_mock-m.jsonl").write_text(
        "\n".join(
            json.dumps(
                {
                    "sample_id": r["sample_id"],
                    "model_name": "mock-m",
                    "faithful": r["human_label"] == "faithful",
                    "verdict": r["human_label"],
                    "faithfulness_score": 0.95 if r["human_label"] == "faithful" else 0.05,
                    "reason": "ok",
                    "latency_ms": 50.0,
                    "parse_success": True,
                }
            )
            for r in rows
        )
        + "\n",
        encoding="utf-8",
    )
    (out_dir / "deepeval_mock-m.jsonl").write_text(
        "\n".join(
            json.dumps(
                {
                    "sample_id": r["sample_id"],
                    "framework": "deepeval",
                    "model_name": "mock-m",
                    "score": 0.9 if r["human_label"] == "faithful" else 0.1,
                    "verdict": r["human_label"],
                    "reason": "de",
                    "latency_ms": 200.0,
                    "success": True,
                    "error": None,
                }
            )
            for r in rows
        )
        + "\n",
        encoding="utf-8",
    )
    (out_dir / "ragas_mock-m.jsonl").write_text(
        "\n".join(
            json.dumps(
                {
                    "sample_id": r["sample_id"],
                    "framework": "ragas",
                    "model_name": "mock-m",
                    "score": 1.0 if r["human_label"] == "faithful" else 0.0,
                    "verdict": r["human_label"],
                    "reason": "",
                    "latency_ms": 180.0,
                    "success": True,
                    "error": None,
                }
            )
            for r in rows
        )
        + "\n",
        encoding="utf-8",
    )

    summary = run_baselines(
        csv_path=csv_path,
        judge_model="mock-m",
        n_samples=6,
        seed=42,
        use_halueval_ground_truth=False,
        judge_cache_dir=judge_dir,
        output_dir=out_dir,
        use_cache=True,
    )
    assert summary["n_samples"] == 6
    assert summary["frameworks"]["sentinel_judge (mock-m)"]["accuracy"]["value"] == 1.0
    assert summary["frameworks"]["deepeval (mock-m)"]["accuracy"]["value"] == 1.0
    assert summary["frameworks"]["ragas (mock-m)"]["accuracy"]["value"] == 1.0
    assert (out_dir / "baseline_comparison_results.json").exists()
    assert (out_dir / "baseline_comparison_report.md").exists()

    pw = compute_pairwise_agreement(
        {
            "a": [{"sample_id": "1", "verdict": "faithful", "success": True}, {"sample_id": "2", "verdict": "unfaithful", "success": True}],
            "b": [{"sample_id": "1", "verdict": "faithful", "success": True}, {"sample_id": "2", "verdict": "faithful", "success": True}],
        }
    )
    assert pw["a__vs__b"]["raw_agreement"] == 0.5

