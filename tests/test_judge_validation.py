"""Unit tests for LLM-as-a-Judge, labeling CSV export, and judge validation metrics."""

import csv
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from ai.evaluation.judge import FaithfulnessJudge
from ai.evaluation.metrics.faithfulness import FaithfulnessMetric
from benchmarks.export_labeling_csv import build_labeling_sample, export_labeling_files, retrieve_top_k
from benchmarks.label_cli import load_csv_rows, run_interactive_labeling, save_csv_rows
from benchmarks.schema import BenchmarkSample
from benchmarks.validate_judge import (
    compute_calibration_metrics,
    evaluate_predictions_against_human,
    load_human_labeled_csv,
    precompute_judge_predictions,
    validate_judges,
    validate_judges_against_halueval_gt,
)


def test_judge_parses_valid_json_and_fences():
    mock_client = MagicMock()
    mock_client.generate_strict.return_value = (
        '```json\n{"faithful": false, "faithfulness_score": 0.15, '
        '"unsupported_claims": ["Claim X"], "reason": "Contradicts context."}\n```',
        125.0,
    )
    judge = FaithfulnessJudge(model_name="mistral:latest", client=mock_client)
    res = judge.evaluate("What is X?", "Claim X", "Context says Y.")
    assert res.parse_success is True
    assert res.faithful is False
    assert res.verdict == "unfaithful"
    assert res.faithfulness_score == 0.15
    assert res.unsupported_claims == ["Claim X"]
    assert res.latency_ms == 125.0


def test_judge_handles_verdict_string_fallback():
    judge = FaithfulnessJudge(model_name="llama3.2:1b", client=MagicMock())
    res = judge.parse_response('{"verdict": "faithful", "score": 0.9, "reason": "Supported."}', 50.0)
    assert res.parse_success is True
    assert res.faithful is True
    assert res.verdict == "faithful"
    assert res.faithfulness_score == 0.9


def test_judge_handles_malformed_json():
    judge = FaithfulnessJudge(model_name="llama3.2:1b", client=MagicMock())
    res = judge.parse_response("not valid json at all", 10.0)
    assert res.parse_success is False
    assert res.error == "json_parse_error"


def test_faithfulness_metric_with_mock_judge():
    mock_client = MagicMock()
    mock_client.generate_strict.return_value = (
        '{"faithful": true, "faithfulness_score": 0.92, "unsupported_claims": [], "reason": "Grounded."}',
        80.0,
    )
    judge = FaithfulnessJudge(model_name="mistral:latest", client=mock_client)
    metric = FaithfulnessMetric(threshold=0.6, use_llm_judge=True, judge=judge)
    out = metric.evaluate("Q?", "A.", context=["A."])
    assert out.passed is True
    assert out.score == 0.92
    assert out.details["mode"] == "llm_judge"


def test_retrieve_top_k_and_export_blind_csv(tmp_path: Path):
    passages = ["Paris is capital of France.", "Bananas are yellow.", "Eiffel Tower is in Paris."]
    top = retrieve_top_k("Where is Paris?", passages, top_k=2)
    assert len(top) == 2

    halu_path = tmp_path / "halu.jsonl"
    hp_path = tmp_path / "hp.jsonl"
    with open(halu_path, "w", encoding="utf-8") as f:
        for i in range(4):
            s = BenchmarkSample(
                sample_id=f"h-{i}",
                dataset="halueval_qa",
                question=f"Q{i}?",
                contexts=[f"Ctx {i}"],
                expected_answer=f"Exp {i}",
                candidate_answer=f"Ans {i}",
                ground_truth_faithful=(i % 2 == 0),
            )
            f.write(s.model_dump_json() + "\n")
    with open(hp_path, "w", encoding="utf-8") as f:
        for i in range(2):
            s = BenchmarkSample(
                sample_id=f"hp-{i}",
                dataset="hotpotqa_distractor",
                question=f"HQ{i}?",
                contexts=[f"P1 {i}", f"P2 {i}"],
                expected_answer=f"HA{i}",
            )
            f.write(s.model_dump_json() + "\n")

    mock_client = MagicMock()
    mock_client.generate_strict.return_value = ("Generated RAG answer.", 45.0)
    records = build_labeling_sample(
        halueval_path=halu_path,
        hotpotqa_path=hp_path,
        n_halueval=4,
        n_hotpotqa=2,
        seed=42,
        top_k=1,
        client=mock_client,
    )
    assert len(records) == 6
    csv_path, meta_path = export_labeling_files(records, output_dir=tmp_path / "out")
    assert csv_path.exists() and meta_path.exists()
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == [
            "sample_id",
            "source_dataset",
            "question",
            "context",
            "response",
            "human_label",
            "notes",
        ]
        csv_rows = list(reader)
        assert len(csv_rows) == 6
        assert all(r["human_label"] == "" for r in csv_rows)


def test_load_human_labeled_csv_rejects_blank(tmp_path: Path):
    csv_path = tmp_path / "labels.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["sample_id", "source_dataset", "question", "context", "response", "human_label", "notes"]
        )
        writer.writeheader()
        writer.writerow(
            {
                "sample_id": "s1",
                "source_dataset": "halueval_qa",
                "question": "Q?",
                "context": "Ctx",
                "response": "Ans",
                "human_label": "",
                "notes": "",
            }
        )
    with pytest.raises(ValueError, match="do not have a valid human_label"):
        load_human_labeled_csv(csv_path)


def test_calibration_and_validation_metrics(tmp_path: Path):
    rows = [
        {"sample_id": f"s{i}", "source_dataset": "halueval_qa" if i < 5 else "hotpotqa_rag",
         "question": f"Q{i}", "context": "C" * (50 * (i + 1)), "response": f"R{i}",
         "human_label": "faithful" if i % 2 == 0 else "unfaithful", "notes": ""}
        for i in range(10)
    ]
    preds = [
        {
            "sample_id": f"s{i}",
            "model_name": "mock-judge",
            "faithful": (i % 2 == 0) if i != 1 else True,  # 1 FN
            "verdict": "faithful" if (i % 2 == 0 or i == 1) else "unfaithful",
            "faithfulness_score": 0.9 if (i % 2 == 0 or i == 1) else 0.1,
            "reason": "reason",
            "latency_ms": 100.0,
            "parse_success": True,
        }
        for i in range(10)
    ]
    report = evaluate_predictions_against_human(rows, preds, seed=42)
    assert report["n_samples"] == 10
    assert report["accuracy"]["value"] == 0.9
    assert report["cohens_kappa"]["value"] == pytest.approx(0.8, abs=1e-4)
    assert report["unfaithful_positive_class"]["precision"]["value"] == 1.0
    assert report["unfaithful_positive_class"]["recall"]["value"] == 0.8
    assert len(report["failure_examples"]["missed_hallucinations_fn"]) == 1

    cal = compute_calibration_metrics([1, 0, 1, 0], [0.9, 0.1, 0.8, 0.2], n_bins=5)
    assert cal["ece"] >= 0.0
    assert cal["brier_score"] < 0.05

    # End-to-end validate_judges with pre-populated cache
    csv_path = tmp_path / "labeled.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    out_dir = tmp_path / "val_out"
    out_dir.mkdir()
    with open(out_dir / "predictions_mock-judge.jsonl", "w", encoding="utf-8") as f:
        for p in preds:
            f.write(json.dumps(p) + "\n")

    summary = validate_judges(
        csv_path=csv_path,
        models=["mock-judge"],
        output_dir=out_dir,
        seed=42,
        use_cache=True,
        include_cosine_baseline=True,
    )
    assert (out_dir / "judge_validation_results.json").exists()
    assert (out_dir / "calibration_report.md").exists()
    assert "mock-judge" in summary["models"]
    assert "sentinel_legacy_cosine" in summary["models"]


def test_interactive_labeling_cli_round_trip(tmp_path: Path, monkeypatch):
    csv_path = tmp_path / "labels.csv"
    fieldnames = ["sample_id", "source_dataset", "question", "context", "response", "human_label", "notes"]
    rows = [
        {"sample_id": "s1", "source_dataset": "halueval_qa", "question": "Q1?", "context": "C1", "response": "R1", "human_label": "", "notes": ""},
        {"sample_id": "s2", "source_dataset": "hotpotqa_rag", "question": "Q2?", "context": "C2", "response": "R2", "human_label": "", "notes": ""},
    ]
    save_csv_rows(csv_path, fieldnames, rows)

    answers = iter(["f", "", "u", "fabricated date"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))
    run_interactive_labeling(csv_path=csv_path)

    _, updated = load_csv_rows(csv_path)
    assert updated[0]["human_label"] == "faithful"
    assert updated[1]["human_label"] == "unfaithful"
    assert updated[1]["notes"] == "fabricated date"


def test_precompute_judge_predictions_without_human_labels(tmp_path: Path, monkeypatch):
    csv_path = tmp_path / "unlabeled.csv"
    fieldnames = ["sample_id", "source_dataset", "question", "context", "response", "human_label", "notes"]
    save_csv_rows(
        csv_path,
        fieldnames,
        [{"sample_id": "s1", "source_dataset": "halueval_qa", "question": "Q?", "context": "Ctx", "response": "Ans", "human_label": "", "notes": ""}],
    )

    mock_client = MagicMock()
    mock_client.generate_strict.return_value = (
        '{"faithful": true, "faithfulness_score": 0.9, "unsupported_claims": [], "reason": "ok"}',
        25.0,
    )
    monkeypatch.setattr("ai.evaluation.judge.ollama_client", mock_client)
    monkeypatch.setattr(
        "benchmarks.validate_judge.FaithfulnessJudge",
        lambda model_name, seed=42: FaithfulnessJudge(model_name=model_name, client=mock_client, seed=seed),
    )

    outs = precompute_judge_predictions(csv_path=csv_path, models=["mock-m"], output_dir=tmp_path / "cache")
    assert outs["mock-m"].exists()
    cached = json.loads(outs["mock-m"].read_text(encoding="utf-8").strip())
    assert cached["verdict"] == "faithful"


def test_validate_judges_against_halueval_gt(tmp_path: Path):
    csv_path = tmp_path / "unlabeled.csv"
    meta_path = tmp_path / "meta.jsonl"
    fieldnames = ["sample_id", "source_dataset", "question", "context", "response", "human_label", "notes"]
    save_csv_rows(
        csv_path,
        fieldnames,
        [
            {"sample_id": "h1", "source_dataset": "halueval_qa", "question": "Q1?", "context": "Ctx1", "response": "R1", "human_label": "", "notes": ""},
            {"sample_id": "h2", "source_dataset": "halueval_qa", "question": "Q2?", "context": "Ctx2", "response": "R2", "human_label": "", "notes": ""},
            {"sample_id": "hp1", "source_dataset": "hotpotqa_rag", "question": "Q3?", "context": "Ctx3", "response": "R3", "human_label": "", "notes": ""},
        ],
    )
    meta_path.write_text(
        json.dumps({"sample_id": "h1", "ground_truth_faithful": True}) + "\n"
        + json.dumps({"sample_id": "h2", "ground_truth_faithful": False}) + "\n"
        + json.dumps({"sample_id": "hp1", "ground_truth_faithful": None}) + "\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    (out_dir / "predictions_mock-m.jsonl").write_text(
        json.dumps({"sample_id": "h1", "model_name": "mock-m", "faithful": True, "verdict": "faithful", "faithfulness_score": 0.9, "reason": "ok", "latency_ms": 10.0, "parse_success": True}) + "\n"
        + json.dumps({"sample_id": "h2", "model_name": "mock-m", "faithful": False, "verdict": "unfaithful", "faithfulness_score": 0.1, "reason": "bad", "latency_ms": 12.0, "parse_success": True}) + "\n",
        encoding="utf-8",
    )
    summary = validate_judges_against_halueval_gt(
        csv_path=csv_path,
        metadata_path=meta_path,
        models=["mock-m"],
        output_dir=out_dir,
        use_cache=True,
    )
    assert summary["n_samples"] == 2
    assert summary["models"]["mock-m"]["accuracy"]["value"] == 1.0
    assert "Label Source Notice" in (out_dir / "calibration_report.md").read_text(encoding="utf-8")

