# SENTINEL AI Engine

## Overview

The `ai/` directory contains the AI-related logic used to evaluate LLM outputs, identify potential quality failures, diagnose their causes, and test possible remediation strategies.

## Core Responsibilities

- Evaluate generated responses against reference information or test cases.
- Detect potential hallucinations and unsupported claims.
- Assess correctness, faithfulness, consistency, toxicity, and latency where supported.
- Diagnose possible causes of evaluation failures.
- Generate candidate prompt or retrieval improvements.
- Verify proposed changes against an evaluation suite.

## Conceptual Workflow

```text
LLM Response
     |
     v
Evaluation Engine
     |
     v
Failure Classification
     |
     v
Diagnosis
     |
     v
Candidate Remediation
     |
     v
Evaluation Against Same Test Suite
     |
     v
Promote or Reject Candidate
```

## Main Components

### Evaluation

Evaluates model outputs using the metrics and evaluation methods implemented in the repository.

### Diagnosis

Analyzes evaluation failures and assigns possible failure categories. A diagnosis should include supporting evidence and confidence information where available.

### Healing

Generates potential improvements, such as prompt revisions or retrieval changes. A candidate should not be considered successful until its performance has been evaluated.

### LLM Integrations

Provides interfaces for interacting with supported model providers and local inference systems.

## Hallucination Detection

Hallucination detection should compare individual factual claims against reference evidence when available.

Natural Language Inference (NLI) can classify the relationship between a premise and a claim as:

- **Entailment:** The evidence supports the claim.
- **Contradiction:** The evidence conflicts with the claim.
- **Neutral:** The evidence does not establish the claim.

Neutral does not necessarily mean the claim is false. Detection results are estimates and should not be presented as guaranteed factual verification.

## Evaluation and Verification

A proposed remediation should be tested against the same evaluation dataset used for the baseline. Track changes in relevant metrics and identify regressions before promoting a candidate.

## Development Guidelines

- Keep evaluation, diagnosis, and healing logic modular.
- Separate model-provider code from evaluation logic.
- Use reproducible test cases.
- Record evidence for detected failures.
- Avoid treating model-generated confidence as calibrated probability without validation.
- Do not claim an improvement without experimental evidence.

## Testing

Use the repository's available unit and integration tests. Add tests for supported metrics, diagnosis categories, model failures, edge cases, and remediation regressions.

## Current Status & Code Responsibilities

| Module | Responsibility | Status |
| :--- | :--- | :--- |
| `ai/evaluation/engine.py` | 9-metric `EvaluationEngine` aggregator (`AggregateEvaluationResult`) | Implemented |
| `ai/evaluation/judge.py` | `FaithfulnessJudge` structured JSON evaluator backed by local Ollama (`127.0.0.1:11434`) | Implemented |
| `ai/evaluation/rag_evaluator.py` | `RAGEvaluator` (retrieval relevance, recall, coverage, faithfulness, correctness) | Implemented |
| `ai/evaluation/metrics/*.py` | Individual metrics (`correctness`, `faithfulness` with cosine or LLM-judge mode, `hallucination`, `consistency`, `context_completeness`, `instruction_following`, `latency`, `retrieval_relevance`, `toxicity`) | Implemented (`semantic_similarity.py` empty) |
| `ai/diagnosis/classifier.py`, `historical_analyzer.py` | Rule-based `FailureClassifier` and group-level `HistoricalFailureAnalyzer` | Implemented (`engine.py`, `confidence.py`, `detectors/*` empty) |
| `ai/healing/prompt_healer.py` | `PromptHealer` meta-LLM prompt optimizer (sync strict + async with heuristic fallback) | Implemented |
| `ai/healing/rag_healer.py` | `RAGHealer` (LLM multi-query decomposition + Reciprocal Rank Fusion reranking) | Implemented |
| `ai/healing/verifier.py` | `HealingVerifier` multi-threshold promotion gate (`PROMOTE`, `REJECT`, `NEEDS_REVIEW`) | Implemented (`engine.py`, `model_recommender.py` empty) |
| `ai/llm/ollama_client.py` | `OllamaClient` (`generate_strict` with retry/repeat-penalty + async `generate_response`) | Implemented (`base.py`, `model_manager.py`, `model_registry.py` empty) |
| `ai/experiments/ab_experiment.py` | `ABExperimentRunner` paired prompt evaluation | Implemented (`ab_testing.py`, `baseline.py`, `statistical_analysis.py` empty) |
| `ai/benchmarks/benchmark_framework.py` | Legacy synthetic 8-category template runner (superseded by root [`benchmarks/`](../benchmarks/README.md)) | Legacy |
| `ai/embeddings/*`, `ai/pipelines/*`, `ai/rag/*` | Placeholder stubs (`0` bytes) | Unimplemented |

## Related Documentation

- [Backend](../backend/README.md)
- [Research](../research/README.md)
- [Tests](../tests/README.md)
