# `benchmarks/` — Reproducible Evaluation, Judge Validation, Baselines & Ablation

## Overview

The `benchmarks/` package is the empirical backbone of SENTINEL. It replaces static/hardcoded mock metrics with a deterministic, scriptable evaluation pipeline built on public Hugging Face datasets (`pminervini/HaluEval` and `hotpotqa/hotpot_qa`), blind human-in-the-loop judge calibration, external framework baselines (`DeepEval` and `RAGAS`), and a controlled 4-configuration ablation of SENTINEL's self-healing loop.

Every metric reported in the project README and `docs/resume_metrics.md` originates from scripts in this directory with fixed random seeds and raw JSON/CSV artifacts saved under `../results/`.

## Responsibilities

- Download, normalize, and persist stratified evaluation subsets (`300` samples each by default) using the unified `BenchmarkSample` schema.
- Export blind CSV worksheets (`human_labeling_100.csv`) for manual human faithfulness labeling (`f` / `u` / `s` / `q`) without exposing ground-truth or model bias.
- Calibrate SENTINEL's LLM-as-a-Judge models (`llama3.2:1b`, `mistral:latest`) and legacy cosine similarity baseline against human/ground-truth labels using Cohen's $\kappa$, accuracy, precision, recall, F1, ECE, and Brier score.
- Benchmark DeepEval (`FaithfulnessMetric`) and RAGAS (`faithfulness`) on the exact same stratified sample set using shared local Ollama models.
- Run a paired 4-arm ablation study (`no_healing`, `prompt_healing_only`, `rag_healing_only`, `both`) reporting 1,000-resample bootstrap 95% confidence intervals, Wilcoxon signed-rank / McNemar $p$-values, extra LLM calls per query, latency overhead, and failure/regression cases where healing degraded output quality.

## Pipeline Architecture

```text
Hugging Face Datasets (HaluEval QA + HotpotQA Distractor)
        │
        ▼  run_benchmarks.py (--n-samples 300 --seed 42)
results/benchmarks/{halueval_qa_300,hotpotqa_rag_300}.jsonl
        │
        ├──► export_labeling_csv.py  ──► label_cli.py (Human Annotation)
        │                                       │
        │                                       ▼
        ├──► validate_judge.py  ◄── human_labeling_100.csv / ground truth
        │         └─ Cohen's κ, Acc, P/R/F1, ECE, Brier + calibration_report.md
        │
        ├──► run_baselines.py   ──► SENTINEL vs DeepEval vs RAGAS agreement
        │
        └──► run_healing_ablation.py
                  └─ 4 configs (none, prompt, rag, both) + 95% CIs + regressions
```

## Statistical & Experimental Rigor

- **Fixed Seeds**: Every sampling and bootstrap step defaults to `seed = 42` for exact repeatability.
- **Bootstrap Confidence Intervals**: `stats.bootstrap_ci(..., n_resamples=1000, seed=42)` computes percentile 95% confidence intervals without normality assumptions.
- **Judge Calibration**: Computes Expected Calibration Error (`ECE`, 5 bins) and Brier score alongside binary classification metrics to expose over-confident failure modes.
- **Honest Regression Tracking**: `run_healing_ablation.py` explicitly isolates and saves concrete cases where healing flips an originally faithful output into an unfaithful one (`results/ablation/ablation_summary.md`).

## CLI Commands (`Makefile` Targets)

```bash
# Step 1: Materialize 300 HaluEval + 300 HotpotQA samples & legacy baseline
make benchmarks        # python -m benchmarks.run_benchmarks --n-samples 300 --seed 42

# Step 2: Export 100-sample blind labeling CSV & label interactively
make judge-export      # python -m benchmarks.export_labeling_csv --n-halueval 50 --n-hotpotqa 50 --seed 42
python -m benchmarks.label_cli

# Step 3: Validate judge models & render calibration report
make judge-validate    # python -m benchmarks.validate_judge --models llama3.2:1b mistral:latest --seed 42

# Step 4: Run DeepEval + RAGAS baseline comparison
make baselines         # python -m benchmarks.run_baselines --use-halueval-ground-truth --n-samples 30 --judge-model llama3.2:1b --seed 42

# Step 5: Run 4-configuration healing ablation with CIs & paired tests
make ablation          # python -m benchmarks.run_healing_ablation --n-samples 30 --seed 42
```

## Code Responsibilities

| File | Responsibility |
| :--- | :--- |
| [`__init__.py`](__init__.py) | Package exports for dataset loaders, normalized `BenchmarkSample` schema, and `bootstrap_ci`. |
| [`schema.py`](schema.py) | Defines `BenchmarkSample` (`sample_id`, `dataset`, `question`, `contexts`, `supporting_contexts`, `expected_answer`, `candidate_answer`, `ground_truth_faithful`, `metadata`). |
| [`stats.py`](stats.py) | Implements deterministic percentile `bootstrap_ci(..., n_resamples=1000, seed=42)`. |
| [`loaders.py`](loaders.py) | Downloads/caches `pminervini/HaluEval` (`qa_samples` + `qa`) and `hotpotqa/hotpot_qa` (`distractor`, `validation`) with JSONL read/write helpers. |
| [`run_benchmarks.py`](run_benchmarks.py) | Materializes 300-sample subsets under `results/benchmarks/` and records SENTINEL's legacy cosine baseline metrics. |
| [`export_labeling_csv.py`](export_labeling_csv.py) | Generates top-3 cosine-retrieved HotpotQA RAG responses via local Ollama and merges 50 HaluEval + 50 HotpotQA items into `results/judge_validation/human_labeling_100.csv`. |
| [`label_cli.py`](label_cli.py) | Interactive terminal labeler (`[f]` faithful / `[u]` unfaithful / `[s]` skip / `[q]` quit) with atomic auto-save. |
| [`validate_judge.py`](validate_judge.py) | Scores `llama3.2:1b`, `mistral:latest`, and cosine similarity against human labels (or `--use-halueval-ground-truth`), computing Cohen's $\kappa$, P/R/F1, ECE, Brier score, and `calibration_report.md`. |
| [`run_baselines.py`](run_baselines.py) | Runs SENTINEL, DeepEval (`OllamaModel`), and RAGAS (`ChatOllama`) faithfulness on identical stratified samples and outputs agreement + pairwise $\kappa$. |
| [`run_healing_ablation.py`](run_healing_ablation.py) | Executes the 4-arm ablation (`no_healing`, `prompt_healing_only`, `rag_healing_only`, `both`), bootstrap 95% CIs, Wilcoxon signed-rank & McNemar tests, LLM cost overhead, and healing regression examples. |

## Generated Artifacts (`../results/`)

- `results/benchmarks/` — Cached 300-sample JSONL subsets and benchmark summary JSON/Markdown.
- `results/judge_validation/` — Blind labeling CSV (`human_labeling_100.csv`), judge calibration JSON, and `calibration_report.md`.
- `results/baselines/` — SENTINEL vs. DeepEval vs. RAGAS comparison outputs (`baselines_report.md` / JSON).
- `results/ablation/` — 4-configuration ablation metrics, statistical test results, and regression examples (`ablation_summary.md` / JSON).

## Related Documentation

- [Root README](../README.md)
- [AI Engine](../ai/README.md)
- [MLOps Evaluation Gate](../mlops/evaluation-gate/README.md)
- [Research (Legacy Experiments)](../research/README.md)
