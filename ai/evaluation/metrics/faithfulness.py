from typing import Any, Dict, Optional
from ai.evaluation.metrics.base import BaseMetric, EvaluationResultSchema
from ai.evaluation.metrics.correctness import calculate_cosine_similarity
from ai.evaluation.judge import FaithfulnessJudge

try:
    from sentinel.core.config import settings
    _DEFAULT_FAITH_THRESHOLD = getattr(settings, "RAG_SIMILARITY_THRESHOLD", 0.60)
except ImportError:
    _DEFAULT_FAITH_THRESHOLD = 0.60


class FaithfulnessMetric(BaseMetric):
    """Evaluates whether generated claims are grounded in retrieved contexts/references."""

    def __init__(
        self,
        threshold: Optional[float] = None,
        use_llm_judge: bool = False,
        judge_model: str = "mistral:latest",
        judge: Optional[FaithfulnessJudge] = None,
    ):
        super().__init__(threshold=threshold if threshold is not None else _DEFAULT_FAITH_THRESHOLD)
        self.use_llm_judge = use_llm_judge
        self.judge_model = judge_model
        self._judge = judge

    def evaluate(
        self,
        input_text: str,
        output_text: str,
        expected_output: Optional[str] = None,
        context: Optional[Any] = None,
        latency_ms: float = 0.0,
    ) -> EvaluationResultSchema:
        if self.use_llm_judge and context:
            judge = self._judge or FaithfulnessJudge(
                model_name=self.judge_model,
                threshold=self.threshold,
            )
            j_res = judge.evaluate(
                question=input_text,
                answer=output_text,
                context=context,
            )
            passed = j_res.faithful and j_res.faithfulness_score >= self.threshold
            return EvaluationResultSchema(
                metric_name="faithfulness",
                score=round(j_res.faithfulness_score, 4),
                passed=passed,
                confidence=j_res.confidence,
                reason=j_res.reason or f"LLM judge verdict: {j_res.verdict}.",
                evidence=j_res.unsupported_claims,
                details={
                    "mode": "llm_judge",
                    "judge_model": j_res.model_name,
                    "verdict": j_res.verdict,
                    "parse_success": j_res.parse_success,
                    "judge_latency_ms": j_res.latency_ms,
                },
            )

        if not context:
            # If no context, evaluate against expected output or input
            ref_text = expected_output or input_text
            score = calculate_cosine_similarity(output_text, ref_text)
            passed = score >= self.threshold
            return EvaluationResultSchema(
                metric_name="faithfulness",
                score=round(score, 4),
                passed=passed,
                confidence=0.7,
                reason=f"Faithfulness evaluated against input/reference (score: {score:.2f}).",
                details={"mode": "cosine_similarity", "context_present": False},
            )

        context_str = str(context)
        similarity = calculate_cosine_similarity(output_text, context_str)
        passed = similarity >= self.threshold

        return EvaluationResultSchema(
            metric_name="faithfulness",
            score=round(similarity, 4),
            passed=passed,
            confidence=0.85,
            reason=f"Context faithfulness score is {similarity:.2f} (threshold: {self.threshold}).",
            details={"mode": "cosine_similarity", "context_present": True, "similarity": similarity},
        )
