"""Unit tests for the /benchmarks package (loaders, schema, bootstrap stats)."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from benchmarks.loaders import (
    load_benchmark_dataset,
    load_halueval_qa,
    load_hotpotqa_rag,
    load_samples_jsonl,
    save_samples_jsonl,
)
from benchmarks.schema import BenchmarkSample
from benchmarks.stats import bootstrap_ci


def test_bootstrap_ci_deterministic():
    vals = [1.0] * 60 + [0.0] * 40
    r1 = bootstrap_ci(vals, n_resamples=1000, seed=42)
    r2 = bootstrap_ci(vals, n_resamples=1000, seed=42)
    assert r1 == r2
    assert r1["n"] == 100
    assert r1["mean"] == 0.6
    assert r1["ci_lower"] < 0.6 < r1["ci_upper"]
    assert r1["n_resamples"] == 1000


def test_bootstrap_ci_validation():
    with pytest.raises(ValueError):
        bootstrap_ci([])
    with pytest.raises(ValueError):
        bootstrap_ci([1.0], n_resamples=0)
    with pytest.raises(ValueError):
        bootstrap_ci([1.0], ci=1.0)


def test_jsonl_round_trip(tmp_path: Path):
    samples = [
        BenchmarkSample(
            sample_id="halueval-qa-00001",
            dataset="halueval_qa",
            question="What is X?",
            contexts=["X is Y."],
            supporting_contexts=["X is Y."],
            expected_answer="Y",
            candidate_answer="Y",
            ground_truth_faithful=True,
            metadata={"seed": 42},
        )
    ]
    out_file = save_samples_jsonl(samples, tmp_path / "out.jsonl")
    loaded = load_samples_jsonl(out_file)
    assert loaded == samples


def test_load_halueval_qa_stratified_and_deterministic():
    fake_qa_samples = [
        {
            "knowledge": f"Fact {i}",
            "question": f"Question {i}?",
            "answer": f"Ans {i}",
            "hallucination": "no" if i % 2 == 0 else "yes",
        }
        for i in range(20)
    ]
    fake_qa = [
        {
            "knowledge": f"Fact {i}",
            "question": f"Question {i}?",
            "right_answer": f"Right {i}",
            "hallucinated_answer": f"Hall {i}",
        }
        for i in range(20)
    ]

    def fake_load(name, config, split=None):
        assert name == "pminervini/HaluEval"
        return fake_qa_samples if config == "qa_samples" else fake_qa

    with patch("benchmarks.loaders.load_dataset", side_effect=fake_load):
        s1 = load_halueval_qa(n_samples=10, seed=42, stratified=True)
        s2 = load_halueval_qa(n_samples=10, seed=42, stratified=True)

    assert s1 == s2
    assert len(s1) == 10
    assert sum(1 for s in s1 if s.ground_truth_faithful) == 5
    assert all(s.expected_answer is not None for s in s1)


def test_load_hotpotqa_rag_from_stream_and_cache(tmp_path: Path):
    fake_rows = [
        {
            "id": f"hp{i}",
            "question": f"Q {i}?",
            "answer": f"A {i}",
            "type": "bridge",
            "level": "medium",
            "supporting_facts": {"title": [f"TitleA_{i}"], "sent_id": [0]},
            "context": {
                "title": [f"TitleA_{i}", f"TitleB_{i}"],
                "sentences": [["Supporting sentence."], ["Distractor sentence."]],
            },
        }
        for i in range(12)
    ]

    with patch("benchmarks.loaders.load_dataset", return_value=iter(fake_rows)) as mock_ld:
        s1 = load_hotpotqa_rag(n_samples=6, seed=42, pool_size=10, cache_dir=tmp_path)
        assert mock_ld.call_count == 1
        # Second call reuses cached JSONL pool
        s2 = load_hotpotqa_rag(n_samples=6, seed=42, pool_size=10, cache_dir=tmp_path)
        assert mock_ld.call_count == 1

    assert s1 == s2
    assert len(s1) == 6
    assert all(len(s.contexts) == 2 for s in s1)
    assert all(len(s.supporting_contexts) == 1 for s in s1)


def test_load_benchmark_dataset_invalid():
    with pytest.raises(ValueError):
        load_benchmark_dataset("unknown_dataset")
