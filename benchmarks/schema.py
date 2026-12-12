"""Normalized schema for benchmark evaluation samples."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class BenchmarkSample(BaseModel):
    """Normalized representation of a QA or RAG benchmark example."""

    sample_id: str
    dataset: str
    question: str
    contexts: List[str] = Field(default_factory=list)
    supporting_contexts: List[str] = Field(default_factory=list)
    expected_answer: Optional[str] = None
    candidate_answer: Optional[str] = None
    ground_truth_faithful: Optional[bool] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
