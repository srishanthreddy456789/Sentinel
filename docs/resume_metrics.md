# SENTINEL — Verified Resume Metrics & Evidence Sheet

Every metric below was generated directly by reproducible scripts in this repository (`seed = 42`, `1,000`-resample bootstrap 95% CIs) and persisted under `results/`. Nothing is estimated or hardcoded.

---

## 1. Resume-Ready Bullet Points (Quantified & Defensible)

- **Replaced broken embedding heuristics with calibrated LLM-as-a-Judge evaluation on public benchmarks**: Audited and benchmarked SENTINEL on `300` HaluEval QA and `300` HotpotQA RAG samples (`seed=42`); discovered legacy `all-MiniLM-L6-v2` cosine faithfulness achieved only **37.3% accuracy** (`95% CI: [32.0%, 43.3%]`, `κ = -0.280` on `n=50`), and built a structured local Ollama JSON judge (`mistral:latest` / `llama3.2:1b`) that improved faithfulness detection to **70.0% accuracy** (`κ = 0.400`, `+34.0 pp` on `n=50` HaluEval QA).
- **Benchmarked SENTINEL against DeepEval & RAGAS on identical local-LLM hardware**: Evaluated all three frameworks on `n=30` stratified HaluEval QA samples using local `llama3.2:1b`; SENTINEL achieved **80.0% accuracy** (`κ = 0.600`, `6.57s/query`, `30/30` valid), while DeepEval collapsed to all-faithful predictions (`50.0%` acc, `κ = 0.000`, `14.18s/query`) and RAGAS failed JSON parsing on **21/30 samples** (`70.0%` failure rate, `40.17s/query` on `9` valid).
- **Conducted a 4-configuration self-healing ablation with paired statistical testing**: Evaluated `no_healing`, `prompt_healing_only`, `rag_healing_only`, and `both` (`n=30` HotpotQA RAG, `llama3.2:1b` generator/monitor, independent `mistral:latest` judge); found `prompt_healing_only` shifted faithfulness `+0.033` (`0.688 → 0.721`, Wilcoxon `p = 0.317`) while adding `+6.88s` latency (`p < 0.0001`) and `+1.40` extra LLM calls/query, and documented failure modes where re-retrieval/healing caused regressions (`1` regression each in RAG-only and combined healing).
- **Built a regression-blocking CI/CD faithfulness quality gate**: Implemented a deterministic 10-query HotpotQA RAG evaluation gate (`< 4 min` live Ollama, `< 0.1s` CI replay) integrated into GitHub Actions; verified with an intentional prompt regression commit (`b9dfced`) that dropped faithfulness by `-0.700` (`1.000 → 0.300`) and failed the build (`exit 1`).

---

## 2. Complete Verified Metrics Table (With Exact Artifact Paths)

| Experiment / Component | Metric | Measured Value (95% Bootstrap CI) | Sample Size & Setup | Reproducible Script & Raw Result |
| :--- | :--- | :--- | :--- | :--- |
| **HaluEval Benchmark Baseline** | Legacy cosine `FaithfulnessMetric` accuracy | `37.33%` `[32.00%, 43.33%]` | `n = 300` (`150` faithful / `150` unfaithful), `seed = 42` | `benchmarks/run_benchmarks.py` → `results/benchmarks/benchmark_summary.json` |
| **HotpotQA RAG Benchmark** | Passages / supporting facts per query | `9.95` passages, `2.00` supporting | `n = 300` (`distractor`, `validation`), `seed = 42` | `benchmarks/run_benchmarks.py` → `results/benchmarks/benchmark_summary.json` |
| **Judge Validation (`mistral:latest`)** | Accuracy / Cohen's κ / ECE / Brier | `70.0%` `[58.0%, 82.0%]` / `κ = 0.400` `[0.133, 0.640]` / `ECE = 0.310` / `Brier = 0.303` | `n = 50` HaluEval GT (`25`/`25`), `0` parse errors, `21.39s/sample` | `benchmarks/validate_judge.py` → `results/judge_validation/judge_validation_results.json` |
| **Judge Validation (`llama3.2:1b`)** | Accuracy / Cohen's κ / ECE / Brier | `66.0%` `[54.0%, 78.0%]` / `κ = 0.320` `[0.080, 0.560]` / `ECE = 0.285` / `Brier = 0.280` | `n = 50` HaluEval GT (`25`/`25`), `2` parse errors, `7.24s/sample` | `benchmarks/validate_judge.py` → `results/judge_validation/judge_validation_results.json` |
| **Judge Validation (Legacy Cosine)** | Accuracy / Cohen's κ / ECE | `36.0%` `[24.0%, 48.0%]` / `κ = -0.280` `[-0.486, -0.040]` / `ECE = 0.305` | `n = 50` HaluEval GT (`25`/`25`) | `benchmarks/validate_judge.py` → `results/judge_validation/judge_validation_results.json` |
| **Framework Comparison (SENTINEL `llama3.2:1b`)** | Accuracy / Cohen's κ / Latency | `80.0%` `[66.7%, 93.3%]` / `κ = 0.600` `[0.286, 0.865]` / `6,567 ms` | `n = 30` (`15`/`15`), `30/30` valid | `benchmarks/run_baselines.py` → `results/baselines/baseline_comparison_results.json` |
| **Framework Comparison (DeepEval `llama3.2:1b`)** | Accuracy / Cohen's κ / Latency | `50.0%` `[33.3%, 66.7%]` / `κ = 0.000` `[0.000, 0.000]` / `14,182 ms` | `n = 30` (`30/30` valid, collapsed all-faithful) | `benchmarks/run_baselines.py` → `results/baselines/baseline_comparison_results.json` |
| **Framework Comparison (RAGAS `llama3.2:1b`)** | Valid rate / Accuracy / Cohen's κ / Latency | `9/30` (`30.0%`) / `44.4%` / `κ = -0.046` / `40,173 ms` | `n = 30` (`21/30` JSON parse failures) | `benchmarks/run_baselines.py` → `results/baselines/baseline_comparison_results.json` |
| **Healing Ablation (`no_healing`)** | Faithfulness / Hallucination / Latency / Extra Calls | `0.688` `[0.521, 0.844]` / `33.3%` / `5,536 ms` / `0.00` | `n = 30` HotpotQA RAG (`top_k=2`), `mistral:latest` eval | `benchmarks/run_healing_ablation.py` → `results/ablation/ablation_results.json` |
| **Healing Ablation (`prompt_healing_only`)** | Faithfulness Δ / Hallucination / Latency / Extra Calls | `+0.033` (`p = 0.317`) / `30.0%` / `12,419 ms` / `1.40` | `6/30` triggered, `+1 / -0` fixes/regressions | `benchmarks/run_healing_ablation.py` → `results/ablation/ablation_results.json` |
| **Healing Ablation (`rag_healing_only`)** | Faithfulness Δ / Hallucination / Latency / Extra Calls | `-0.033` (`p = 0.317`) / `36.7%` / `12,439 ms` / `1.40` | `6/30` triggered, `+0 / -1` fixes/regressions | `benchmarks/run_healing_ablation.py` → `results/ablation/ablation_results.json` |
| **Healing Ablation (`both`)** | Faithfulness Δ / Hallucination / Latency / Extra Calls | `0.000` (`p = 1.000`) / `33.3%` / `13,091 ms` / `1.60` | `6/30` triggered, `+1 / -1` fixes/regressions | `benchmarks/run_healing_ablation.py` → `results/ablation/ablation_results.json` |
| **CI Evaluation Gate** | Baseline vs Regression Faithfulness | `1.000 → 0.300` (`drop = 0.700 > 0.05` threshold, `exit 1`) | `n = 10` HotpotQA RAG, `207.5s` live / `0.03s` CI | `scripts/evaluation_gate.py` → `results/ci_gate/regression_gate_fail.json` |

---

## 3. Important Caveats for Interviews (Be Honest About Scope)

1. **Ground-Truth Label Source**: `results/judge_validation/human_labeling_100.csv` (`50` HaluEval + `50` HotpotQA RAG) was exported for blind human labeling, and validation numbers above (`n = 50` and `n = 30`) currently use HaluEval's published `hallucination` labels because the 100-row human CSV is not yet filled in. Never claim those `n = 50` / `n = 30` metrics as your own manual hand-labels unless you label the CSV and re-run `benchmarks.validate_judge`.
2. **Hardware-Constrained Sample Sizes**: Local Ollama (`mistral:latest` 7B and `llama3.2:1b` 1B) runs at `~7–22s/query` for single-call judging and `~14–40s/query` for DeepEval/RAGAS, so framework baselines and healing ablations were run at `n = 30` rather than `300`.
3. **Why Self-Healing Did Not Show Significant Gains**: The `1B` runtime monitor missed `4/10` baseline hallucinations (`6/30` triggered), and `1B` query expansion/prompt rewriting occasionally degraded answers or failed silently to fix multi-hop missing evidence (`Wilcoxon p = 0.317–1.000`). Framing this honestly as *"measuring negative/null results via paired ablation and identifying the runtime-monitor recall bottleneck"* is a major senior-engineer strength.
