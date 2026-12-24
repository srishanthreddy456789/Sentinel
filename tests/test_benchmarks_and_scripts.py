"""
Checkpoint 4: Tests for benchmarks/run_benchmarks.py, mlops/evaluation-gate/gate.py
additional branches, scripts/* CLI wrappers, backend database seeding, and
SDK background batch worker internals.
"""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from benchmarks import run_benchmarks as rb
from benchmarks.schema import BenchmarkSample
from sentinel.database import seed as db_seed
from sentinel.database.database import Base
from sentinel_sdk.client import SentinelClient


# =============================================================================
# CHECKPOINT 4.1: benchmarks/run_benchmarks.py summary & CLI runner
# =============================================================================


def test_benchmarks_run_benchmarks_summary_and_cli(tmp_path, capsys):
    # CHECKPOINT 4.1a: summarize_halueval, summarize_hotpotqa, and run_benchmarks output
    halu_samples = [
        BenchmarkSample(
            sample_id="h1",
            dataset="halueval_qa",
            question="Where is Paris?",
            contexts=["Paris is the capital city of France in Europe."],
            supporting_contexts=["Paris is the capital city of France in Europe."],
            expected_answer="France",
            candidate_answer="Paris is the capital city of France.",
            ground_truth_faithful=True,
        ),
        BenchmarkSample(
            sample_id="h2",
            dataset="halueval_qa",
            question="Where is Paris?",
            contexts=["Paris is in France."],
            supporting_contexts=["Paris is in France."],
            expected_answer="France",
            candidate_answer="Paris is on Mars in 3099.",
            ground_truth_faithful=False,
        ),
    ]
    hotpot_samples = [
        BenchmarkSample(
            sample_id="hp1",
            dataset="hotpotqa_distractor",
            question="Who founded SpaceX?",
            contexts=["Elon Musk founded SpaceX.", "Unrelated distractor"],
            supporting_contexts=["Elon Musk founded SpaceX."],
            expected_answer="Elon Musk",
            candidate_answer=None,
            ground_truth_faithful=None,
            metadata={"difficulty": "easy", "question_type": "bridge"},
        )
    ]

    with patch("benchmarks.run_benchmarks.load_halueval_qa", return_value=halu_samples), patch(
        "benchmarks.run_benchmarks.load_hotpotqa_rag", return_value=hotpot_samples
    ):
        out_dir = tmp_path / "bench_out"
        with patch.object(sys, "argv", ["run_benchmarks.py", "--n-samples", "2", "--output-dir", str(out_dir)]):
            rb.main()

    captured = json.loads(capsys.readouterr().out)
    assert captured["n_samples_per_dataset"] == 2
    assert (out_dir / "benchmark_summary.json").exists()
    assert (out_dir / "halueval_qa_2.jsonl").exists()
    assert (out_dir / "hotpotqa_rag_2.jsonl").exists()


# =============================================================================
# CHECKPOINT 4.2: scripts/* CLI wrappers & seed_database
# =============================================================================


def test_scripts_wrappers_and_cli(tmp_path):
    # CHECKPOINT 4.2a: scripts/evaluation_gate.py helper & CLI main (pass + fail exit codes)
    import scripts.evaluation_gate as seg

    assert isinstance(seg.run_ci_evaluation_gate("Be helpful.", "Be helpful and grounded."), bool)

    fake_gate_mod = MagicMock()
    fake_gate_mod.run_gate.return_value = (
        True,
        {
            "baseline_faithfulness_mean": 1.0,
            "candidate_faithfulness_mean": 1.0,
            "faithfulness_drop": 0.0,
            "thresholds": {"max_faithfulness_drop": 0.05},
            "elapsed_seconds": 0.01,
            "failure_reasons": [],
        },
    )
    out_report = tmp_path / "gate_out.json"
    with patch("scripts.evaluation_gate._load_gate_module", return_value=fake_gate_mod), patch.object(
        sys, "argv", ["evaluation_gate.py", "--output", str(out_report)]
    ):
        with pytest.raises(SystemExit) as exc_ok:
            seg.main()
        assert exc_ok.value.code == 0

    fake_gate_mod.run_gate.return_value = (
        False,
        {
            "baseline_faithfulness_mean": 1.0,
            "candidate_faithfulness_mean": 0.2,
            "faithfulness_drop": 0.8,
            "thresholds": {"max_faithfulness_drop": 0.05},
            "elapsed_seconds": 0.01,
            "failure_reasons": ["FAITHFULNESS_REGRESSION"],
        },
    )
    with patch("scripts.evaluation_gate._load_gate_module", return_value=fake_gate_mod), patch.object(
        sys, "argv", ["evaluation_gate.py", "--output", str(out_report)]
    ):
        with pytest.raises(SystemExit) as exc_fail:
            seg.main()
        assert exc_fail.value.code == 1

    # CHECKPOINT 4.2b: scripts/run_benchmark.py CLI writing to tmp_path
    import scripts.run_benchmark as srb

    bench_json = tmp_path / "legacy_bench.json"
    with patch.object(
        sys, "argv", ["run_benchmark.py", "--categories", "General QA", "--limit", "1", "--export-json", str(bench_json)]
    ):
        srb.main()
    assert bench_json.exists()

    # CHECKPOINT 4.2c: scripts/run_regression_suite.py (custom tmp file + missing fallback)
    import scripts.run_regression_suite as srs

    golden_tmp = tmp_path / "golden.json"
    golden_tmp.write_text(
        json.dumps(
            {"records": [{"id": "g1", "input_text": "Hours?", "expected_output": "9 AM to 5 PM.", "category": "QA"}]}
        ),
        encoding="utf-8",
    )
    assert srs.run_golden_regression_suite(str(golden_tmp), baseline_quality_threshold=0.5) is True


@pytest.mark.asyncio
async def test_scripts_research_generator_and_db_seed(tmp_path):
    # CHECKPOINT 4.2d: scripts/generate_research_results.py isolated in tmp_path
    import scripts.generate_research_results as sgr

    orig_root = sgr.project_root
    try:
        sgr.project_root = tmp_path
        await sgr.generate_all_research_artifacts()
        assert (tmp_path / "research" / "results" / "table1_model_performance.md").exists()
        assert (tmp_path / "research" / "results" / "table2_ablations.md").exists()
        assert (tmp_path / "research" / "paper" / "sentinel_paper.md").exists()
    finally:
        sgr.project_root = orig_root

    # CHECKPOINT 4.2e: backend/sentinel/database/seed.py idempotent seeding on temp SQLite DB
    db_file = tmp_path / "seed_test.db"
    test_engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}")
    TestSession = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)

    with patch.object(db_seed, "engine", test_engine), patch.object(db_seed, "AsyncSessionLocal", TestSession):
        await db_seed.seed_database()
        # Calling second time verifies idempotency when rows already exist
        await db_seed.seed_database()

    await test_engine.dispose()


# =============================================================================
# CHECKPOINT 4.3: SDK batch worker flush, close & configure internals
# =============================================================================


def test_sdk_client_batch_send_and_lifecycle():
    # CHECKPOINT 4.3a: Direct _send_batch dispatch, configure(), and close()
    client = SentinelClient(
        api_key="sk_sentinel_batch",
        base_url="http://127.0.0.1:8000",
        start_worker=False,
    )
    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value.post.return_value = MagicMock(status_code=201)

    with patch("sentinel_sdk.client.httpx.Client", return_value=mock_ctx):
        client._send_batch([{"model_id": "m1", "input": {"raw": "q"}, "output": {"raw": "a"}}])
        mock_ctx.__enter__.return_value.post.assert_called_once()

    client.configure(api_key="sk_sentinel_v2", base_url="http://127.0.0.1:9000/", timeout=20.0)
    assert client.api_key == "sk_sentinel_v2"
    assert client.base_url == "http://127.0.0.1:9000"
    assert client.timeout == 20.0
    client.close()
