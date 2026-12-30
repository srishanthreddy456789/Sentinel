"""Pydantic request and response schemas for evaluations, embeddings, benchmarks, and research."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class TestSuiteCreateSchema(BaseModel):
    connected_api_id: str
    name: str
    description: Optional[str] = None


class TestCaseCreateSchema(BaseModel):
    input_text: str
    expected_output: Optional[str] = None
    context: Optional[Any] = None
    category: Optional[str] = "general"


class QuickEvaluationSchema(BaseModel):
    input_text: str
    output_text: str
    expected_output: Optional[str] = None
    context: Optional[Any] = None


class RunEvaluationJobSchema(BaseModel):
    connected_api_id: str
    prompt_version: Optional[str] = "v1.4"
    sample_count: Optional[int] = 12


class EmbeddingRequestSchema(BaseModel):
    text1: str = Field(..., description="First text input (e.g. Model Output)")
    text2: str = Field(..., description="Second text input (e.g. Reference Golden Output / Context)")


class VectorizeRequestSchema(BaseModel):
    text: str = Field(..., description="Input text to convert into vector embedding")


class VectorEmbeddingOut(BaseModel):
    text: str
    dimension: int
    sparse_vector: Dict[str, float]
    non_zero_elements: int


class SimilarityResponseSchema(BaseModel):
    text1: str
    text2: str
    cosine_similarity: float
    vector_dimension: int
    match_verdict: str
    confidence: float
    details: Dict[str, Any]


class BenchmarkRunRequestSchema(BaseModel):
    benchmark_name: Optional[str] = "SENTINEL-8-Category-Master-Suite"
    sample_count: Optional[int] = 10


class BenchmarkSummaryOut(BaseModel):
    benchmark_name: str
    total_samples: int
    categories: List[str]
    configurations: Dict[str, Dict[str, Any]]
    passed_configurations: List[str]


class AblationStudyOut(BaseModel):
    total_configurations: int
    ablation_results: Dict[str, Dict[str, Any]]
    ranking: List[Dict[str, Any]]
    key_takeaway: str
