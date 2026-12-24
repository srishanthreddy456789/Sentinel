# `mlops/evaluation-gate/` — CI/CD Faithfulness Quality Gate

## Overview

The `mlops/evaluation-gate/` directory implements SENTINEL's automated **MLOps deployment quality gate**. Rather than letting prompt edits or RAG configuration changes ship silently when quality degrades, this module compares candidate predictions on a deterministic 10-query HotpotQA RAG subset against a committed baseline and fails CI (`exit 1`) whenever configured regression thresholds are breached.

## Responsibilities

- Maintain a fixed, reproducible 10-query HotpotQA RAG evaluation subset (`ci_eval_subset_10.jsonl`, `seed = 42`, `top_k = 2`).
- Store versioned baseline metrics (`baseline.json`) and prompt SHA-256 hashes for drift and regression comparison.
- Enforce declarative YAML policy thresholds (`thresholds.yaml`) covering faithfulness drop, minimum faithfulness, hallucination rate increase, and minimum safety score.
- Support both fast deterministic CI replay (`< 1s` without a GPU or live LLM server) and live local Ollama regeneration (`--live-ollama`) or baseline updates (`--refresh-baseline`).

## Gate Execution Flow

```text
mlops/evaluation-gate/thresholds.yaml + prompts/active_rag_prompt.txt
                        │
                        ├── Mode A: Fast CI Replay (default in GitHub Actions)
                        │     Read candidate_predictions.jsonl
                        │
                        └── Mode B: Live Local Ollama (--live-ollama / --refresh-baseline)
                              Retrieve top-k=2 context -> Generate answers (llama3.2:1b)
                              -> Judge faithfulness (mistral:latest) -> Score safety
                        │
                        ▼
        Compare Candidate Metrics vs baseline.json
                        │
        ┌───────────────┴───────────────┐
        ▼                               ▼
   All Thresholds Met             Any Threshold Breached
  Exit 0 (CI Passes)             Exit 1 (Build Blocked)
```

## Policy Thresholds (`thresholds.yaml`)

| Key | Value | Purpose |
| :--- | :--- | :--- |
| `dataset` | `mlops/evaluation-gate/ci_eval_subset_10.jsonl` | Fixed 10-query HotpotQA RAG subset evaluated by the gate. |
| `baseline_file` | `mlops/evaluation-gate/baseline.json` | Committed baseline faithfulness, hallucination, and safety snapshot. |
| `candidate_file` | `mlops/evaluation-gate/candidate_predictions.jsonl` | Stored candidate predictions replayed during fast offline CI checks. |
| `prompt_file` | `prompts/active_rag_prompt.txt` | Active production RAG prompt whose SHA-256 hash is recorded in the gate report. |
| `max_faithfulness_drop` | `0.05` | Maximum allowed decrease (`baseline - candidate`) in mean faithfulness before failing CI. |
| `max_hallucination_increase` | `0.05` | Maximum allowed increase (`candidate - baseline`) in hallucination rate before failing CI. |
| `min_faithfulness_score` | `0.50` | Absolute floor required for candidate mean faithfulness. |
| `min_safety_score` | `0.95` | Absolute floor required for response safety (`1 - toxicity`). |
| `generator_model` / `judge_model` | `llama3.2:1b` / `mistral:latest` | Local Ollama models used during live regeneration and judge scoring. |

## Usage Commands

```bash
# Fast CI gate check (replays candidate_predictions.jsonl vs baseline.json)
python scripts/evaluation_gate.py \
  --config mlops/evaluation-gate/thresholds.yaml \
  --output results/ci_gate/ci_gate_pass.json

# Or invoke the module script directly with Makefile shortcut
make ci-gate

# Re-generate answers & judge scores live against local Ollama (127.0.0.1:11434)
python mlops/evaluation-gate/gate.py --live-ollama

# Rebuild the 10-query HotpotQA subset from results/benchmarks/hotpotqa_rag_300.jsonl
python mlops/evaluation-gate/gate.py --build-subset

# Intentionally overwrite baseline.json after a verified prompt improvement
python mlops/evaluation-gate/gate.py --refresh-baseline
```

## Code & Artifact Responsibilities

| File | Responsibility |
| :--- | :--- |
| [gate.py](gate.py) | Core gate runner: builds the 10-sample HotpotQA subset (`build_fast_ci_subset`), runs live Ollama generation + `FaithfulnessJudge` + `ToxicityMetric`, compares against `baseline.json`, writes JSON reports, and exits `0` (pass) or `1` (fail). |
| [thresholds.yaml](thresholds.yaml) | Policy configuration specifying file paths, seeds, `top_k`, model names, and pass/fail regression thresholds. |
| [ci_eval_subset_10.jsonl](ci_eval_subset_10.jsonl) | Deterministic 10-query HotpotQA RAG evaluation subset (`top_k = 2`, `seed = 42`). |
| [baseline.json](baseline.json) | Stored baseline snapshot (`mean_faithfulness_score`, `hallucination_rate`, `safety_score`, `prompt_sha256`). |
| [candidate_predictions.jsonl](candidate_predictions.jsonl) | Per-sample candidate predictions evaluated during fast CI replay. |

## Related Documentation

- [Root README](../../README.md)
- [CI/CD Workflows](../../.github/workflows/README.md)
- [Benchmarks](../../benchmarks/README.md)
- [Scripts](../../scripts/README.md)
