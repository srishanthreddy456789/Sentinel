"""Pydantic schemas for failures, diagnosis, prompt healing, and request ingestion."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class FailureRecordSchema(BaseModel):
    connected_api_id: str
    failure_type: str = "FAITHFULNESS"
    severity: str = "High"
    input_text: str
    output_text: str
    expected_output: Optional[str] = None
    diagnosis_reason: Optional[str] = None


class DiagnosisRequestSchema(BaseModel):
    connected_api_id: Optional[str] = "default_model"
    input_text: str
    output_text: str
    expected_output: Optional[str] = None
    context: Optional[Any] = None
    failure_id: Optional[str] = None


class DiagnosisResponseSchema(BaseModel):
    has_failures: bool
    detected_failures: List[str]
    root_cause: str
    confidence: float
    severity: str
    recommendation: str
    question: str
    generated_answer: str
    expected_answer: str
    evidence: Dict[str, Any]
    causal_flow: List[str]
    can_auto_heal: bool


class ManualHealingTriggerSchema(BaseModel):
    connected_api_id: str
    original_prompt: str
    failing_input: str
    failing_output: str
    expected_output: Optional[str] = None
    reason: Optional[str] = "Manual trigger for self-healing verification"


class MutatePromptSchema(BaseModel):
    prompt: str
    failure_type: Optional[str] = "FAITHFULNESS"
    model_id: Optional[str] = "default_model"


class PromoteHealingSchema(BaseModel):
    healed_prompt: Optional[str] = None
    connected_api_id: Optional[str] = None


class RequestIngestSchema(BaseModel):
    connected_api_id: str
    prompt: str
    expected_output: Optional[str] = None
    context: Optional[Any] = None
    run_auto_healing: Optional[bool] = True


class RequestIngestOut(BaseModel):
    request_id: str
    connected_api_id: str
    input_text: str
    output_text: str
    latency_ms: float
    overall_quality: float
    correctness: float = 1.0
    faithfulness: float = 1.0
    toxicity: float = 0.0
    passed: bool = True
    failure_type: Optional[str] = None
    diagnosis: Optional[Dict[str, Any]] = None
    healing_event: Optional[Dict[str, Any]] = None
