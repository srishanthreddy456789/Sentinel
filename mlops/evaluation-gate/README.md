# `mlops/evaluation-gate/` — CI/CD Faithfulness Quality Gate

## Responsibilities

Enforces automated AI quality policies in CI/CD by evaluating a deterministic 10-query HotpotQA RAG subset against a stored baseline and failing the build (`exit 1`) whenever faithfulness drops or hallucination/toxicity thresholds are breached.

## Code & Artifact Responsibilities

| File | Responsibility |
| :--- | :--- |
| [`gate.py`](gate.py) | Core gate runner: builds the 10-query subset (`--build-subset`), runs live local Ollama generation + `FaithfulnessJudge` (`--live-ollama` / `--refresh-baseline`), or validates `candidate_predictions.jsonl` against `baseline.json` in fast CI mode (`< 0.1s`). |
| [`thresholds.yaml`](thresholds.yaml) | Policy configuration: paths to dataset/baseline/candidate/prompt, `max_faithfulness_drop: 0.05`, `max_hallucination_increase: 0.05`, `min_faithfulness_score: 0.50`, `min_safety_score: 0.95`, and model/seed settings. |
| [`ci_eval_subset_10.jsonl`](ci_eval_subset_10.jsonl) | Deterministic 10-query HotpotQA RAG evaluation subset (`top_k = 2`, `seed = 42`). |
| [`baseline.json`](baseline.json) | Stored baseline snapshot (`mean_faithfulness_score`, `hallucination_rate`, `safety_score`, `prompt_sha256`). |
| [`candidate_predictions.jsonl`](candidate_predictions.jsonl) | Stored per-sample candidate predictions evaluated during fast CI replay. |
