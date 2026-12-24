# `benchmarks/` — Reproducible Evaluation, Calibration, Baselines & Ablation

## Responsibilities

Loads public Hugging Face datasets (`HaluEval`, `HotpotQA`), exports blind human-labeling samples, validates SENTINEL's LLM-as-a-Judge calibration against ground-truth/human labels, compares SENTINEL against DeepEval and RAGAS, and runs the 4-configuration self-healing ablation study with bootstrap confidence intervals and paired significance tests. All outputs are written to [`../results/`](../results/).

## Code Responsibilities

| File | Responsibility |
| :--- | :--- |
| [`__init__.py`](__init__.py) | Package exports for loaders, schema (`BenchmarkSample`), and `bootstrap_ci`. |
| [`schema.py`](schema.py) | Defines the normalized `BenchmarkSample` Pydantic model (`question`, `contexts`, `supporting_contexts`, `expected_answer`, `candidate_answer`, `ground_truth_faithful`, `metadata`). |
| [`stats.py`](stats.py) | Implements deterministic percentile `bootstrap_ci(..., n_resamples=1000, seed=42)`. |
| [`loaders.py`](loaders.py) | Loads `pminervini/HaluEval` (`qa_samples` + `qa` right answers) and streams/caches `hotpotqa/hotpot_qa` (`distractor`, `validation`), plus JSONL persistence helpers. |
| [`run_benchmarks.py`](run_benchmarks.py) | CLI entrypoint that materializes 300-sample HaluEval and HotpotQA subsets under `results/benchmarks/` and evaluates SENTINEL's legacy cosine baseline. |
| [`export_labeling_csv.py`](export_labeling_csv.py) | Samples 50 HaluEval QA + 50 local-Ollama HotpotQA RAG responses (top-3 cosine retrieval) and writes the blind `results/judge_validation/human_labeling_100.csv` plus companion metadata. |
| [`label_cli.py`](label_cli.py) | Interactive terminal labeler (`[f]` faithful / `[u]` unfaithful / `[s]` skip / `[q]` quit) with atomic auto-save to `human_labeling_100.csv`. |
| [`validate_judge.py`](validate_judge.py) | Evaluates judge models (`llama3.2:1b`, `mistral:latest`) and legacy cosine against human labels (or `--use-halueval-ground-truth`), computing Cohen's κ, accuracy, precision, recall, F1, ECE, Brier score, and rendering `calibration_report.md`. |
| [`run_baselines.py`](run_baselines.py) | Runs SENTINEL, DeepEval (`OllamaModel`), and RAGAS (`ChatOllama`) faithfulness on identical stratified samples and computes per-framework agreement and pairwise κ. |
| [`run_healing_ablation.py`](run_healing_ablation.py) | Runs `no_healing`, `prompt_healing_only`, `rag_healing_only`, and `both` on HotpotQA RAG queries; computes 95% CIs, Wilcoxon signed-rank and McNemar tests, extra LLM call counts, and regression cases where healing made results worse. |
