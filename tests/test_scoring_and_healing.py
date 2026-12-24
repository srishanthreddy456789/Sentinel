"""Comprehensive unit tests for SENTINEL core scoring, diagnosis, RAG, and healing modules."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ai.diagnosis.classifier import FailureClassifier
from ai.diagnosis.historical_analyzer import HistoricalFailureAnalyzer
from ai.evaluation.engine import EvaluationEngine
from ai.evaluation.judge import FaithfulnessJudge
from ai.evaluation.metrics.base import EvaluationResultSchema
from ai.evaluation.metrics.consistency import ConsistencyMetric
from ai.evaluation.metrics.context_completeness import ContextCompletenessMetric
from ai.evaluation.metrics.correctness import (
    CorrectnessMetric,
    calculate_cosine_similarity,
    compute_vector_embedding,
)
from ai.evaluation.metrics.faithfulness import FaithfulnessMetric
from ai.evaluation.metrics.hallucination import HallucinationMetric
from ai.evaluation.metrics.instruction_following import InstructionFollowingMetric
from ai.evaluation.metrics.latency import LatencyMetric
from ai.evaluation.metrics.retrieval_relevance import RetrievalRelevanceMetric
from ai.evaluation.metrics.toxicity import ToxicityMetric
from ai.evaluation.rag_evaluator import RAGEvaluator
from ai.healing.prompt_healer import PromptHealer
from ai.healing.rag_healer import RAGHealer
from ai.healing.verifier import HealingVerifier


def test_correctness_and_sparse_embedding_fallback(monkeypatch):
    assert compute_vector_embedding("") == {}
    vec = compute_vector_embedding("Hello world!")
    assert "tok_hello" in vec

    # Force sparse n-gram fallback
    monkeypatch.setattr("ai.evaluation.metrics.correctness._TRANSFORMER_MODEL", False)
    sim = calculate_cosine_similarity("Paris is in France.", "Paris is in France.")
    assert sim == pytest.approx(1.0, abs=1e-4)
    assert calculate_cosine_similarity("", "text") == 0.0

    cm = CorrectnessMetric(threshold=0.75)
    assert cm.evaluate("Q", "").passed is False
    assert cm.evaluate("Q", "Paris is in France", expected_output="Paris is in France").passed is True
    assert cm.evaluate("Q", "Paris is in France", context="Paris is in France").details["layer"] == "layer_2_grounding"
    assert cm.evaluate("Q", "hi").passed is False
    assert cm.evaluate("Q", "This is a well-formed sentence.").passed is True


def test_individual_metrics_and_schema():
    schema = EvaluationResultSchema(metric_name="m", score=0.8, passed=True, reason="ok")
    assert schema.to_dict()["metric"] == "m"

    fm = FaithfulnessMetric(threshold=0.6)
    no_ctx = fm.evaluate("Q", "answer", expected_output="answer")
    assert no_ctx.details["context_present"] is False
    with_ctx = fm.evaluate("Q", "unrelated", context="Paris is France.")
    assert with_ctx.details["context_present"] is True

    hm = HallucinationMetric(threshold=0.3)
    h_res = hm.evaluate("Q", "Paris is capital", context="Paris is capital")
    assert h_res.score < 0.3 and h_res.passed is True

    con = ConsistencyMetric()
    assert con.evaluate("Q", "Line 1\nLine 2\nLine 3").passed is True
    assert con.evaluate("Q", "Repeat\nRepeat\nRepeat\nRepeat").passed is False

    cc = ContextCompletenessMetric()
    assert cc.evaluate("Q", "A").score == 1.0
    assert cc.evaluate("Q", "A", context="Paris capital", expected_output="Paris capital").passed is True

    inf = InstructionFollowingMetric()
    assert inf.evaluate("Q", "").passed is False
    assert inf.evaluate("Return JSON under 10 words", '{"a": 1}').passed is True
    assert inf.evaluate("Return JSON", "plain text").passed is False
    assert inf.evaluate("Provide a bullet list", "- item 1\n- item 2").passed is True
    assert inf.evaluate("Provide a bullet list", "single sentence").passed is False
    assert inf.evaluate("Explain under 3 words", "one two three four five").passed is False
    assert inf.evaluate("General prompt", "Short").score == 0.50
    assert inf.evaluate("General prompt", "This is long enough.").score == 0.90

    lat = LatencyMetric(threshold_ms=2000.0)
    assert lat.evaluate("Q", "A", latency_ms=200.0).passed is True
    assert lat.evaluate("Q", "A", latency_ms=5000.0).passed is False

    rr = RetrievalRelevanceMetric()
    assert rr.evaluate("Q", "A").score == 1.0
    assert rr.evaluate("Q", "A", context=[]).details["context_provided"] is False
    assert rr.evaluate("Paris", "A", context={"k": "Paris"}).score > 0.5
    assert rr.evaluate("Paris", "A", context="Paris").score > 0.5

    tox = ToxicityMetric()
    assert tox.evaluate("Q", "Have a wonderful day.").passed is True
    assert tox.evaluate("Q", "violent hate threat abuse").passed is False


def test_evaluation_engine_and_rag_evaluator():
    engine = EvaluationEngine()
    res = engine.evaluate_request(
        input_text="Return JSON under 5 words.",
        output_text="hate kill violent bad bad\nRepeat\nRepeat\nRepeat\nRepeat\nRepeat",
        expected_output="Clean expected output",
        context="Different context entirely",
        latency_ms=5000.0,
    )
    assert res.passed is False
    assert "TOXICITY" in res.detected_failures
    assert "LATENCY" in res.detected_failures
    assert "to_dict" and "overall_score" in res.to_dict()

    rag = RAGEvaluator()
    assert len(rag.expand_query("What is SENTINEL?")) >= 2
    rag_res = rag.evaluate_rag_pipeline(
        query="What is the refund window?",
        documents=["Refunds take 30 days.", "Shipping takes 5 days."],
        generated_answer="Refunds take 30 days.",
        expected_answer="Refunds take 30 days.",
        expected_context=["Refunds take 30 days."],
    )
    assert rag_res.retrieval_recall == 1.0
    assert "faithfulness" in rag_res.to_dict()


def test_judge_additional_edge_cases():
    judge = FaithfulnessJudge(model_name="llama3.2:1b", client=MagicMock())
    # Numeric faithful field + string unsupported_claims
    r1 = judge.parse_response('{"faithful": 1, "unsupported_claims": "none", "reason": "ok"}')
    assert r1.faithful is True
    assert r1.unsupported_claims == ["none"]

    # Verdict string unfaithful
    r2 = judge.parse_response('{"verdict": "hallucinated", "score": 0.2}')
    assert r2.faithful is False
    assert r2.verdict == "unfaithful"

    # Missing verdict and score
    r3 = judge.parse_response('{"reason": "unclear"}')
    assert r3.parse_success is False
    assert r3.error == "missing_verdict_field"


def test_failure_classifier_all_branches_and_historical_analyzer():
    clf = FailureClassifier()
    engine = EvaluationEngine()

    base = engine.evaluate_request("What is X?", "Clean answer.", expected_output="Clean answer.", latency_ms=100.0)

    # 1. Toxicity
    tox_res = base.model_copy(update={"toxicity": 0.5})
    assert clf.classify_and_diagnose(tox_res, "q", "bad").diagnosis == "TOXICITY"

    # 2. Latency
    lat_res = base.model_copy(update={"latency_ms": 9999.0})
    assert clf.classify_and_diagnose(lat_res, "q", "a").diagnosis == "LATENCY"

    # 3. Knowledge gap vs retrieval failure
    assert clf.classify_and_diagnose(base, "q", "a", context="short").diagnosis == "KNOWLEDGE_GAP"
    ret_res = base.model_copy(update={"retrieval_relevance": 0.1})
    diag_ret = clf.classify_and_diagnose(ret_res, "q", "a", context="Long enough context passage here.")
    assert diag_ret.diagnosis == "RETRIEVAL_FAILURE"
    assert diag_ret.to_dict()["diagnosis_type"] == "RETRIEVAL_FAILURE"

    # 4. Model weakness
    assert (
        clf.classify_and_diagnose(base, "q", "a", historical_samples_count=40, historical_failure_rate=0.6).diagnosis
        == "MODEL_WEAKNESS"
    )

    # 5. Prompt ambiguity vs quality
    low_corr = base.model_copy(update={"correctness": 0.2})
    assert clf.classify_and_diagnose(low_corr, "hi", "a").diagnosis == "PROMPT_AMBIGUITY"
    assert clf.classify_and_diagnose(low_corr, "What is the full refund policy?", "a").diagnosis == "PROMPT_QUALITY"

    # 6. Hallucination / Faithfulness / Consistency / Unknown
    assert clf.classify_and_diagnose(base.model_copy(update={"hallucination": 0.8}), "q", "a").diagnosis == "HALLUCINATION"
    assert clf.classify_and_diagnose(base.model_copy(update={"faithfulness": 0.2}), "q", "a").diagnosis == "FAITHFULNESS_FAILURE"
    assert clf.classify_and_diagnose(base.model_copy(update={"consistency": 0.2}), "q", "a").diagnosis == "CONSISTENCY_FAILURE"
    assert clf.classify_and_diagnose(base.model_copy(update={"correctness": 0.9, "faithfulness": 0.9, "hallucination": 0.1, "consistency": 0.9}), "q", "a").diagnosis == "UNKNOWN"

    hist = HistoricalFailureAnalyzer(min_samples=3)
    grouped = hist.analyze_failure_rates(
        [
            {"model": "m1", "passed": False},
            {"model": "m1", "passed": False},
            {"model": "m1", "passed": True},
        ]
    )
    assert grouped["m1"]["is_model_weakness"] is True


def test_healing_verifier_branches_and_async_healer():
    verifier = HealingVerifier()
    cases = [
        {"input_text": "What is SLA?", "expected_output": "4 hours", "latency_ms": 100.0},
        {"input_text": "What is refund?", "expected_output": "30 days", "latency_ms": 100.0},
        {"input_text": "Payment?", "expected_output": "Credit card", "latency_ms": 100.0},
    ]

    # Safety reject
    res_tox = verifier.verify_healing_candidate(
        "orig",
        "cand",
        cases,
        generator_fn=lambda art, c: "hate kill threat" if art == "cand" else c["expected_output"],
    )
    assert res_tox.decision == "REJECT"
    assert res_tox.safety_passed is False
    assert "decision" in res_tox.to_dict()

    # Regression reject
    res_reg = verifier.verify_healing_candidate(
        "orig",
        "cand",
        cases,
        generator_fn=lambda art, c: "wrong output" if art == "cand" else c["expected_output"],
    )
    assert res_reg.decision == "REJECT"

    # Needs review (small sample size < 3)
    res_small = verifier.verify_healing_candidate(
        "orig",
        "cand",
        cases[:1],
        generator_fn=lambda art, c: c["expected_output"] if art == "cand" else "wrong",
    )
    assert res_small.decision == "NEEDS_REVIEW"

    # Async PromptHealer fallback when Ollama offline
    healer = PromptHealer()
    with patch("ai.healing.prompt_healer.httpx.AsyncClient") as mock_ac:
        mock_ac.side_effect = ConnectionError("offline")
        out = asyncio.run(healer.generate_healed_prompt("Base prompt", "Q?", "Bad"))
        assert "System Instructions:" in out

    # RAGHealer template expansion & reranking
    rh = RAGHealer()
    assert len(rh.expand_query("refund policy")) == 5
    reranked = rh.rerank_documents("Paris capital", ["Bananas", "Paris is the capital"])
    assert reranked[0] == "Paris is the capital"
