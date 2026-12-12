"""LLM-as-a-Judge faithfulness evaluator backed by local Ollama models."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from ai.llm.ollama_client import OllamaClient, ollama_client


class JudgeResult(BaseModel):
    """Structured output of SENTINEL's LLM-as-a-Judge faithfulness check."""

    model_name: str
    faithful: bool
    verdict: Literal["faithful", "unfaithful"]
    faithfulness_score: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    unsupported_claims: List[str] = Field(default_factory=list)
    reason: str = ""
    latency_ms: float = 0.0
    raw_response: str = ""
    parse_success: bool = True
    error: Optional[str] = None


JUDGE_PROMPT_TEMPLATE = """You are a strict factual faithfulness evaluator.
Determine whether the Candidate Answer is completely supported by the Provided Context ONLY.
Do NOT use outside knowledge. If the Candidate Answer states any fact, entity, date, number, or causal claim that contradicts or is not directly supported by the Provided Context, it is UNFAITHFUL (faithful=false).

Return ONLY a valid JSON object matching this exact schema:
{{
  "faithful": true or false,
  "faithfulness_score": number between 0.0 (completely unfaithful) and 1.0 (completely faithful),
  "unsupported_claims": ["list of unsupported or contradicted claims, empty list if faithful"],
  "reason": "one short sentence citing the context"
}}

Question:
{question}

Provided Context:
{context}

Candidate Answer:
{answer}

JSON Response:"""


def _extract_json_dict(raw_text: str) -> Optional[Dict[str, Any]]:
    text = raw_text.strip()
    if not text:
        return None

    # Strip markdown code fences if present
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return None


def _coerce_bool_faithful(data: Dict[str, Any]) -> Optional[bool]:
    if "faithful" in data:
        val = data["faithful"]
        if isinstance(val, bool):
            return val
        if isinstance(val, str):
            low = val.strip().lower()
            if low in {"true", "faithful", "yes", "1"}:
                return True
            if low in {"false", "unfaithful", "no", "0"}:
                return False
        if isinstance(val, (int, float)):
            return bool(val >= 0.5)

    for key in ("verdict", "label", "judgment"):
        if key in data and isinstance(data[key], str):
            low = data[key].strip().lower()
            if low in {"faithful", "grounded", "supported", "true"}:
                return True
            if low in {"unfaithful", "hallucinated", "unsupported", "false"}:
                return False

    return None


class FaithfulnessJudge:
    """Evaluates answer faithfulness against context using a local Ollama LLM judge."""

    def __init__(
        self,
        model_name: str = "mistral:latest",
        client: Optional[OllamaClient] = None,
        threshold: float = 0.5,
        timeout_s: float = 120.0,
        seed: int = 42,
    ):
        self.model_name = model_name
        self.client = client or ollama_client
        self.threshold = threshold
        self.timeout_s = timeout_s
        self.seed = seed

    def evaluate(
        self,
        question: str,
        answer: str,
        context: Any,
    ) -> JudgeResult:
        if isinstance(context, list):
            context_str = "\n\n".join(str(c) for c in context)
        else:
            context_str = str(context or "").strip()

        prompt = JUDGE_PROMPT_TEMPLATE.format(
            question=question.strip(),
            context=context_str,
            answer=answer.strip(),
        )

        raw_response, latency_ms = self.client.generate_strict(
            prompt=prompt,
            model_name=self.model_name,
            temperature=0.0,
            num_predict=220,
            format_json=True,
            timeout_s=self.timeout_s,
            seed=self.seed,
        )

        return self.parse_response(raw_response, latency_ms=latency_ms)

    def parse_response(self, raw_response: str, latency_ms: float = 0.0) -> JudgeResult:
        data = _extract_json_dict(raw_response)
        if data is None:
            # Conservative fallback when model fails to emit valid JSON
            low = raw_response.lower()
            inferred_faithful = "unfaithful" not in low and "false" not in low
            score = 0.5
            return JudgeResult(
                model_name=self.model_name,
                faithful=inferred_faithful,
                verdict="faithful" if inferred_faithful else "unfaithful",
                faithfulness_score=score,
                confidence=0.5,
                unsupported_claims=[],
                reason="Failed to parse structured JSON from judge output.",
                latency_ms=latency_ms,
                raw_response=raw_response,
                parse_success=False,
                error="json_parse_error",
            )

        raw_score = data.get("faithfulness_score", data.get("score"))
        score: Optional[float] = None
        if raw_score is not None:
            try:
                score = max(0.0, min(1.0, float(raw_score)))
            except (TypeError, ValueError):
                score = None

        faithful_bool = _coerce_bool_faithful(data)
        if faithful_bool is None and score is not None:
            faithful_bool = score >= self.threshold

        if faithful_bool is None:
            return JudgeResult(
                model_name=self.model_name,
                faithful=False,
                verdict="unfaithful",
                faithfulness_score=0.5,
                confidence=0.5,
                unsupported_claims=[],
                reason="JSON lacked 'faithful' boolean or numeric 'faithfulness_score'.",
                latency_ms=latency_ms,
                raw_response=raw_response,
                parse_success=False,
                error="missing_verdict_field",
            )

        if score is None:
            score = 0.85 if faithful_bool else 0.15

        claims_raw = data.get("unsupported_claims", [])
        if isinstance(claims_raw, list):
            unsupported_claims = [str(c).strip() for c in claims_raw if str(c).strip()]
        elif isinstance(claims_raw, str) and claims_raw.strip():
            unsupported_claims = [claims_raw.strip()]
        else:
            unsupported_claims = []

        reason = str(data.get("reason", "")).strip()
        confidence = score if faithful_bool else (1.0 - score)

        return JudgeResult(
            model_name=self.model_name,
            faithful=faithful_bool,
            verdict="faithful" if faithful_bool else "unfaithful",
            faithfulness_score=round(score, 4),
            confidence=round(max(0.0, min(1.0, confidence)), 4),
            unsupported_claims=unsupported_claims,
            reason=reason,
            latency_ms=latency_ms,
            raw_response=raw_response,
            parse_success=True,
        )
