"""
Checkpoint 1: Tests for AI modules (OllamaClient, ABExperimentRunner, SentinelBenchmarkFramework,
plus uncovered branches in judge, prompt_healer, rag_healer, and verifier).
"""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ai.benchmarks.benchmark_framework import BenchmarkCategory, SentinelBenchmarkFramework
from ai.evaluation.judge import FaithfulnessJudge
from ai.experiments.ab_experiment import ABExperimentRunner
from ai.healing.prompt_healer import PromptHealer
from ai.healing.rag_healer import RAGHealer
from ai.healing.verifier import HealingVerifier
from ai.llm.ollama_client import OllamaClient, _normalize_base_url


# =============================================================================
# CHECKPOINT 1.1: OllamaClient sync & async paths
# =============================================================================


def test_ollama_url_normalization_and_model_resolution():
    # CHECKPOINT 1.1a: Windows localhost normalization avoids IPv6 resolution delay
    assert _normalize_base_url("http://localhost:11434/") == "http://127.0.0.1:11434"
    client = OllamaClient(base_url="http://localhost:11434/")
    assert client.base_url == "http://127.0.0.1:11434"

    mock_resp = MagicMock(status_code=200)
    mock_resp.json.return_value = {"models": [{"name": "llama3.2:1b"}, {"name": "mistral:latest"}]}
    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value.get.return_value = mock_resp

    with patch("ai.llm.ollama_client.httpx.Client", return_value=mock_ctx):
        assert client._resolve_model_sync("llama3.2:1b") == "llama3.2:1b"
        assert client._resolve_model_sync("mistral") == "mistral:latest"
        assert client._resolve_model_sync("unknown-model") == "unknown-model"

    with patch("ai.llm.ollama_client.httpx.Client", side_effect=RuntimeError("down")):
        assert client._resolve_model_sync("llama3.2:1b") == "llama3.2:1b"


@pytest.mark.asyncio
async def test_ollama_health_check_and_async_generate():
    # CHECKPOINT 1.1b: Async health probe healthy and unavailable fallback
    client = OllamaClient(base_url="http://127.0.0.1:11434")

    healthy_resp = MagicMock(status_code=200)
    healthy_resp.json.return_value = {"models": [{"name": "mistral:latest"}]}
    mock_async = MagicMock()
    mock_async.__aenter__ = AsyncMock(return_value=mock_async)
    mock_async.__aexit__ = AsyncMock(return_value=None)
    mock_async.get = AsyncMock(return_value=healthy_resp)

    with patch("ai.llm.ollama_client.httpx.AsyncClient", return_value=mock_async):
        status = await client.check_health_and_status()
        assert status["status"] == "Healthy"
        assert status["running"] is True
        assert status["models"] == ["mistral:latest"]

    with patch("ai.llm.ollama_client.httpx.AsyncClient", side_effect=ConnectionError("offline")):
        down = await client.check_health_and_status()
        assert down["status"] == "Unavailable"
        assert down["running"] is False

    # CHECKPOINT 1.1c: Async generate_response -> /api/generate, fallback to /api/chat, then simulation/error
    gen_ok = MagicMock(status_code=200, json=lambda: {"response": "Direct answer"})
    mock_async.post = AsyncMock(return_value=gen_ok)
    with patch.object(client, "_resolve_model_sync", return_value="mistral:latest"):
        with patch("ai.llm.ollama_client.httpx.AsyncClient", return_value=mock_async):
            assert await client.generate_response("Hi") == "Direct answer"

        # Empty /api/generate response falls back to /api/chat
        gen_empty = MagicMock(status_code=200, json=lambda: {"response": ""})
        chat_ok = MagicMock(status_code=200, json=lambda: {"message": {"content": "Chat fallback"}})
        mock_async.post = AsyncMock(side_effect=[gen_empty, chat_ok])
        with patch("ai.llm.ollama_client.httpx.AsyncClient", return_value=mock_async):
            assert await client.generate_response("Hi") == "Chat fallback"

        # Network error -> simulation allowed vs disallowed
        with patch("ai.llm.ollama_client.httpx.AsyncClient", side_effect=ConnectionError("err")):
            sim = await client.generate_response("Hi", allow_simulation=True)
            assert "[SENTINEL Simulation Response]" in sim
            with pytest.raises(RuntimeError):
                await client.generate_response("Hi", allow_simulation=False)

        mock_async.post = AsyncMock(return_value=MagicMock(status_code=500))
        with patch("ai.llm.ollama_client.httpx.AsyncClient", return_value=mock_async):
            with pytest.raises(RuntimeError):
                await client.generate_response("Hi", allow_simulation=False)


def test_ollama_generate_strict_success_retry_and_failures():
    # CHECKPOINT 1.1d: Sync strict generation, retry dropping format=json, and empty/error failures
    client = OllamaClient(base_url="http://127.0.0.1:11434")

    ok_resp = MagicMock()
    ok_resp.json.return_value = {"response": '{"faithful": true}'}
    bad_resp = MagicMock()
    bad_resp.raise_for_status.side_effect = RuntimeError("timeout")

    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value.post.side_effect = [bad_resp, ok_resp]

    with patch.object(client, "_resolve_model_sync", return_value="mistral:latest"):
        with patch("ai.llm.ollama_client.time.sleep") as mock_sleep:
            with patch("ai.llm.ollama_client.httpx.Client", return_value=mock_ctx):
                text, latency_ms = client.generate_strict("Prompt", format_json=True)
                assert text == '{"faithful": true}'
                assert latency_ms >= 0.0
                mock_sleep.assert_called_once()

        # Empty response text must raise RuntimeError
        empty_resp = MagicMock(json=lambda: {"response": "   "})
        mock_ctx2 = MagicMock()
        mock_ctx2.__enter__.return_value.post.return_value = empty_resp
        with patch("ai.llm.ollama_client.httpx.Client", return_value=mock_ctx2):
            with pytest.raises(RuntimeError, match="empty response"):
                client.generate_strict("Prompt")

        # 3 failed attempts raise RuntimeError
        mock_ctx3 = MagicMock()
        mock_ctx3.__enter__.return_value.post.side_effect = ConnectionError("down")
        with patch("ai.llm.ollama_client.time.sleep"):
            with patch("ai.llm.ollama_client.httpx.Client", return_value=mock_ctx3):
                with pytest.raises(RuntimeError, match="Ollama generation failed"):
                    client.generate_strict("Prompt")


# =============================================================================
# CHECKPOINT 1.2: ABExperimentRunner & SentinelBenchmarkFramework
# =============================================================================


def test_ab_experiment_runner_and_legacy_benchmark_framework():
    # CHECKPOINT 1.2a: Paired A/B prompt evaluation & statistical reporting
    runner = ABExperimentRunner()
    with pytest.raises(ValueError):
        runner.run_experiment("exp-empty", "A", "B", [])

    dataset = [
        {"input_text": "Refund window?", "expected_output": "30 days", "context": "Refunds within 30 days."}
        for _ in range(10)
    ]
    res = runner.run_experiment("exp-1", "Answer query.", "Answer strictly from context.", dataset)
    d = res.to_dict()
    assert d["experiment_id"] == "exp-1"
    assert d["sample_size"] == 10
    assert d["winner"] in {"Variant A (Baseline)", "Variant B (Candidate)", "Tie"}
    assert len(d["confidence_interval_95"]) == 2

    # CHECKPOINT 1.2b: Legacy 8-category SentinelBenchmarkFramework runner
    fw = SentinelBenchmarkFramework()
    scaled = fw.generate_scaled_benchmark_cases(BenchmarkCategory.RAG.value, 3)
    assert len(scaled) == 3
    assert scaled[0]["id"].startswith("bench-")

    report = fw.run_benchmark(categories=[BenchmarkCategory.GENERAL_QA.value, BenchmarkCategory.RAG.value], limit_per_category=2)
    rep_dict = report.to_dict()
    assert rep_dict["total_cases"] == 4
    assert BenchmarkCategory.RAG.value in rep_dict["category_scores"]


# =============================================================================
# CHECKPOINT 1.3: Additional Judge & Healing edge/fallback coverage
# =============================================================================


@pytest.mark.asyncio
async def test_judge_and_healer_edge_branches():
    # CHECKPOINT 1.3a: Judge JSON parse failure & missing verdict / list-or-str claims
    fake_client = MagicMock()
    fake_client.generate_strict.return_value = ("not json at all", 12.0)
    judge = FaithfulnessJudge(client=fake_client, model_name="llama3.2:1b")
    res = judge.evaluate("Q?", "A", ["ctx"])
    assert res.parse_success is False
    assert res.error == "json_parse_error"

    fake_client.generate_strict.return_value = ("obviously false claim", 9.0)
    res_false = judge.evaluate("Q?", "A", ["ctx"])
    assert res_false.faithful is False
    assert res_false.parse_success is False

    res_missing = judge.parse_response('{"reason": "unclear"}', latency_ms=5.0)
    assert res_missing.error == "missing_verdict_field"
    res_str_claim = judge.parse_response(
        '{"faithful": false, "score": "bad", "unsupported_claims": "claim x", "reason": "bad"}'
    )
    assert res_str_claim.unsupported_claims == ["claim x"]

    # CHECKPOINT 1.3b: PromptHealer async generation (HTTP success + offline fallback) & HealingVerifier reject
    fake_ollama = MagicMock()
    fake_ollama.base_url = "http://127.0.0.1:11434"
    fake_ollama._resolve_model_sync.return_value = "mistral:latest"
    healer = PromptHealer(client=fake_ollama)

    mock_async = MagicMock()
    mock_async.__aenter__ = AsyncMock(return_value=mock_async)
    mock_async.__aexit__ = AsyncMock(return_value=None)
    mock_async.post = AsyncMock(return_value=MagicMock(status_code=200, json=lambda: {"response": "Strict prompt"}))
    with patch("ai.healing.prompt_healer.httpx.AsyncClient", return_value=mock_async):
        healed = await healer.generate_healed_prompt("Orig", "Q?", "Wrong", expected_output="Right")
        assert healed == "Strict prompt"

    verifier = HealingVerifier()
    with patch("ai.healing.verifier.evaluation_engine.evaluate_request") as mock_eval:
        mock_eval.side_effect = [
            SimpleNamespace(overall_score=0.90, toxicity=0.0, latency_ms=10.0),
            SimpleNamespace(overall_score=0.90, toxicity=0.0, latency_ms=10.0),
            SimpleNamespace(overall_score=0.70, toxicity=0.50, latency_ms=500.0),
            SimpleNamespace(overall_score=0.70, toxicity=0.50, latency_ms=500.0),
        ]
        ver = verifier.verify_healing_candidate(
            "Orig", "BadCand", [{"input_text": "Q1", "expected_output": "A1"}, {"input_text": "Q2"}]
        )
        assert ver.decision == "REJECT"
        assert ver.safety_passed is False

    # CHECKPOINT 1.3c: RAGHealer non-LLM expansion + RRF reranking on small vs large candidate sets
    rag_healer = RAGHealer(client=fake_ollama)
    top_docs, queries, llm_calls = rag_healer.heal_retrieval(
        "refund policy",
        ["doc A", "Refund policy allows returns within 30 days.", "doc C"],
        top_k=2,
        use_llm_expansion=False,
    )
    assert llm_calls == 0
    assert len(top_docs) == 2
    assert len(queries) == 5
    assert rag_healer.rerank_multi_query_rrf(["q"], ["only one"], top_k=2) == ["only one"]
