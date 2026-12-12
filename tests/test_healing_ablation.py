"""Unit tests for healing ablation, PromptHealer, RAGHealer, and HealingVerifier."""

import json
from pathlib import Path
from unittest.mock import MagicMock

from ai.healing.prompt_healer import PromptHealer
from ai.healing.rag_healer import RAGHealer
from ai.healing.verifier import HealingVerifier
from benchmarks.run_healing_ablation import (
    mcnemar_test,
    paired_significance,
    run_ablation,
)
from benchmarks.schema import BenchmarkSample


def test_prompt_healer_sync_and_fallback():
    mock_client = MagicMock()
    mock_client.generate_strict.return_value = ("Strict grounded prompt.", 30.0)
    healer = PromptHealer(client=mock_client, default_model="llama3.2:1b")
    out = healer.generate_healed_prompt_sync("Base", "Q?", "Bad", allow_fallback=False)
    assert out == "Strict grounded prompt."

    failing_client = MagicMock()
    failing_client.generate_strict.side_effect = RuntimeError("offline")
    healer2 = PromptHealer(client=failing_client)
    fallback = healer2.generate_healed_prompt_sync("Base", "Q?", "Bad", allow_fallback=True)
    assert "System Instructions:" in fallback


def test_rag_healer_heal_retrieval_rrf():
    mock_client = MagicMock()
    mock_client.generate_strict.return_value = (
        '{"queries": ["capital of France", "Paris France city"]}',
        20.0,
    )
    healer = RAGHealer(client=mock_client, default_model="llama3.2:1b")
    docs = [
        "Bananas grow in tropical climates.",
        "Paris is the capital city of France.",
        "Mount Everest is in the Himalayas.",
    ]
    top_docs, queries, calls = healer.heal_retrieval("What is France's capital?", docs, top_k=1)
    assert calls == 1
    assert len(queries) >= 2
    assert top_docs == ["Paris is the capital city of France."]


def test_healing_verifier_with_generator_fn():
    verifier = HealingVerifier()
    cases = [
        {"input_text": "What is refund window?", "expected_output": "30 days", "context": ["Refunds take 30 days."]},
        {"input_text": "What is SLA?", "expected_output": "4 hours", "context": ["SLA is 4 hours."]},
        {"input_text": "Payment methods?", "expected_output": "Credit card", "context": ["We accept credit card."]},
    ]

    def fake_gen(prompt: str, case: dict) -> str:
        if "GOOD" in prompt:
            return case["expected_output"]
        return "unrelated wrong answer"

    res = verifier.verify_healing_candidate(
        original_artifact="BAD prompt",
        candidate_artifact="GOOD prompt",
        test_cases=cases,
        min_improvement=0.03,
        generator_fn=fake_gen,
    )
    assert res.improvement > 0.03
    assert res.decision == "PROMOTE"


def test_paired_significance_and_mcnemar():
    sig = paired_significance([0.0, 0.0, 1.0, 0.0, 0.0], [1.0, 1.0, 1.0, 1.0, 0.0], seed=42)
    assert sig["mean_diff"] > 0.0
    assert sig["n_nonzero_diffs"] == 3

    mc = mcnemar_test([True, False, False, False], [False, True, True, True])
    assert mc["fixed_count"] == 3
    assert mc["worsened_count"] == 1


def test_run_ablation_end_to_end_mocked(tmp_path: Path):
    ds_path = tmp_path / "hotpot.jsonl"
    samples = [
        BenchmarkSample(
            sample_id=f"hp-{i}",
            dataset="hotpotqa_distractor",
            question=f"Where is landmark {i}?",
            contexts=[f"Distractor {i}", f"Landmark {i} is in Rome.", f"Italy {i} info."],
            supporting_contexts=[f"Landmark {i} is in Rome."],
            expected_answer="Rome",
        )
        for i in range(4)
    ]
    ds_path.write_text("\n".join(s.model_dump_json() for s in samples) + "\n", encoding="utf-8")

    mock_client = MagicMock()

    def fake_generate(prompt: str, model_name: str, **kwargs):
        # Judge prompts (format_json=True, not query rewrite)
        if kwargs.get("format_json"):
            if "queries" in prompt:
                return ('{"queries": ["landmark location", "Rome Italy"]}', 15.0)
            # Runtime monitor falsely flags landmark 0 even though eval_judge thinks baseline is faithful
            if model_name == "llama3.2:1b" and "landmark 0" in prompt.lower():
                return ('{"faithful": false, "faithfulness_score": 0.2, "unsupported_claims": ["false alarm"], "reason": "false alarm"}', 18.0)
            if "BaseWrong" in prompt or "WorseHealed" in prompt:
                return ('{"faithful": false, "faithfulness_score": 0.1, "unsupported_claims": ["x"], "reason": "bad"}', 20.0)
            return ('{"faithful": true, "faithfulness_score": 0.95, "unsupported_claims": [], "reason": "good"}', 20.0)
        # Prompt healer meta-prompt
        if "expert Prompt Engineer" in prompt:
            return ("HEALED_PROMPT", 25.0)
        # Generation
        if "HEALED_PROMPT" in prompt and "landmark 0" in prompt.lower():
            return ("WorseHealed answer", 30.0)  # case where healing makes it worse
        if "HEALED_PROMPT" in prompt:
            return ("GoodHealed answer", 30.0)
        if "landmark 0" in prompt.lower():
            return ("BaseGood answer", 25.0)
        return ("BaseWrong answer", 25.0)

    mock_client.generate_strict.side_effect = fake_generate
    out_dir = tmp_path / "ablation_out"
    summary = run_ablation(
        dataset_path=ds_path,
        n_samples=4,
        seed=42,
        top_k=2,
        output_dir=out_dir,
        use_cache=False,
        client=mock_client,
    )
    assert summary["n_samples"] == 4
    assert (out_dir / "ablation_results.json").exists()
    assert (out_dir / "ablation_report.md").exists()
    assert len(summary["worsened_cases"]["prompt_healing_only"]) >= 1
