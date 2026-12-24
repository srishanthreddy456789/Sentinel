# SENTINEL

**Local-First LLMOps Evaluation, Judge Calibration, and Prompt/RAG Self-Healing Platform**

[![CI Gate](https://img.shields.io/badge/CI_Gate-Faithfulness_%26_Safety-emerald)](.github/workflows/sentinel_ci_gate.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](pyproject.toml)
[![SDK](https://img.shields.io/badge/SDK-sentinel--eval--sdk_v3.1.0-blue)](sdk/pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-purple)](LICENSE)

> **All metrics reported in this README come directly from reproducible scripts in `/benchmarks` and `/mlops`, with raw JSON/JSONL/Markdown artifacts persisted under `/results` (`seed = 42`, `1,000`-resample bootstrap 95% confidence intervals).**

---

## 1. Problem

Traditional CI/CD pipelines verify whether application code compiles and passes unit tests, but an LLM or RAG system can pass all software checks while silently hallucinating or drifting out of context grounding.

An initial audit of SENTINEL revealed three critical gaps common in prototype LLMOps platforms:
1. **Embedding similarity fails as a faithfulness metric**: SENTINEL's original cosine-similarity `FaithfulnessMetric` (`all-MiniLM-L6-v2`, threshold `0.60`) achieved only **37.33% accuracy** on `300` HaluEval QA samples (`95% CI: [32.00%, 43.33%]`)—worse than random guessing—because concise faithful answers (`"no"`, `"six"`, `"American"`) have near-zero cosine overlap with multi-sentence contexts while fluent hallucinations score high.
2. **Unverified healing & placeholder stubs**: Healing verification concatenated prompt strings instead of running an LLM, and earlier experiment scripts output hardcoded numbers.
3. **Lack of statistical rigor**: No human/judge agreement metrics (`κ`), no calibration analysis, no comparison against established baselines (DeepEval, RAGAS), and no paired significance tests for self-healing.

This repository upgrades SENTINEL's evaluation, judge validation, self-healing, and CI gating into a strictly measured, reproducible engineering pipeline.

---

## 2. System Architecture

```mermaid
flowchart TD
    A["Public Benchmarks (HF datasets)<br/>HaluEval QA (n=300) · HotpotQA RAG (n=300)"] --> B["Local RAG & Generation (Ollama)<br/>Top-k Cosine Retriever + llama3.2:1b"]
    B --> C["Multi-Layer Evaluation Engine<br/>FaithfulnessJudge (Ollama JSON) + 8 Deterministic Metrics"]
    C --> D{"Runtime Monitor<br/>Faithful?"}
    D -- Yes --> E["Accept Response"]
    D -- No --> F["Failure Diagnosis Classifier<br/>Prompt Ambiguity · Retrieval Failure · Knowledge Gap"]
    F --> G["Self-Healing Strategies<br/>PromptHealer (Meta-LLM) · RAGHealer (Query Expansion + RRF)"]
    G --> H["Verification & Paired A/B Gate<br/>Wilcoxon / McNemar · Regression Tracking"]
    H --> I["CI/CD Evaluation Gate (GitHub Actions)<br/>10-Query HotpotQA Subset vs. Baseline (Exit 1 on Drop > 0.05)"]
```

---

## 3. Benchmark Datasets

Implemented in [`benchmarks/`](benchmarks/) with deterministic sampling (`seed = 42`) and 1,000-resample bootstrap CIs:

| Dataset | Hugging Face Source | Sample Size | Key Properties (`95% Bootstrap CI`) | Artifact |
| :--- | :--- | :---: | :--- | :--- |
| **HaluEval (QA)** | `pminervini/HaluEval` (`qa_samples` + `qa`) | `300` | `50.0%` `[44.7%, 55.3%]` faithful (`150` faithful / `150` hallucinated); legacy cosine accuracy = **`37.33%`** `[32.00%, 43.33%]` | [benchmark_summary.json](results/benchmarks/benchmark_summary.json) |
| **HotpotQA (RAG)** | `hotpotqa/hotpot_qa` (`distractor`, `validation`) | `300` | `9.95` `[9.87, 10.00]` passages/query, `2.00` supporting passages/query (`237` bridge, `63` comparison) | [hotpotqa_rag_300.jsonl](results/benchmarks/hotpotqa_rag_300.jsonl) |

---

## 4. Judge Validation & Calibration

Built [`ai/evaluation/judge.py`](ai/evaluation/judge.py) (`FaithfulnessJudge`, strict Ollama JSON output, `temperature=0.0`) and exported a blind `100`-sample CSV (`50` HaluEval QA + `50` `llama3.2:1b` HotpotQA RAG responses) at [`results/judge_validation/human_labeling_100.csv`](results/judge_validation/human_labeling_100.csv) along with an interactive CLI ([`benchmarks/label_cli.py`](benchmarks/label_cli.py)).

> **Label-Source Disclosure**: `human_labeling_100.csv` currently has `0/100` manual human entries filled in, and `mistral:latest` averages `~21.4s/sample` on local hardware. The table below reports validation on the **`n = 50` HaluEval QA subset** (`25` faithful / `25` unfaithful) against HaluEval's published ground truth. Running `python -m benchmarks.validate_judge` scores all `100` samples automatically once `human_label` is populated.

| Judge Model | Cohen's κ (`95% CI`) | Accuracy (`95% CI`) | Precision (`unfaithful`) | Recall (`unfaithful`) | F1 | ECE | Brier | Mean Latency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `mistral:latest` (7B) | **0.400** `[0.133, 0.640]` | **70.0%** `[58.0%, 82.0%]` | **0.778** `[0.546, 0.944]` | 0.560 `[0.364, 0.760]` | 0.651 | 0.310 | 0.303 | 21,388 ms |
| `llama3.2:1b` (1B) | 0.320 `[0.080, 0.560]` | 66.0% `[54.0%, 78.0%]` | 0.643 `[0.462, 0.815]` | **0.720** `[0.536, 0.885]` | **0.679** | **0.285** | **0.280** | 7,236 ms |
| `sentinel_legacy_cosine` | -0.280 `[-0.486, -0.040]` | 36.0% `[24.0%, 48.0%]` | 0.405 `[0.257, 0.553]` | 0.600 `[0.414, 0.793]` | 0.484 | 0.305 | 0.390 | — |

**Where the Judges Fail** (details in [`results/judge_validation/calibration_report.md`](results/judge_validation/calibration_report.md)):
- **Polarized confidence miscalibration**: `mistral:latest` predicted `1.00` on `32/50` samples where empirical faithfulness was `65.6%` (`|Gap| = 0.344`, `ECE = 0.310`).
- **Subtle numerical/temporal hallucinations**: `mistral:latest` missed `11/25` hallucinations (e.g., `"$4.06"` vs `"$4.06 billion"`, inverted birth-order answers) and false-alarmed on `4` concise 1–2 word answers.
- **Length degradation & reasoning contradictions on 1B**: `llama3.2:1b` accuracy dropped from `70.6%` (`<=275` chars) to `58.8%` (`>391` chars), hit `2` JSON parse failures, and occasionally explained a contradiction in `reason` while outputting `faithful=True`.

---

## 5. Baselines: SENTINEL vs. DeepEval vs. RAGAS

Evaluated all three frameworks on the identical stratified **`n = 30`** HaluEval QA subset (`15` faithful / `15` unfaithful, `seed = 42`, threshold `0.50`) using shared local judge `llama3.2:1b` (reduced from `50` due to local multi-step runtime: ~54 min total).

| Scorer | Valid / Total | Cohen's κ (`95% CI`) | Accuracy (`95% CI`) | Precision | Recall | F1 | Mean Latency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `sentinel_judge (llama3.2:1b)` | **30/30** | **0.600** `[0.286, 0.865]` | **80.0%** `[66.7%, 93.3%]` | **0.800** | **0.800** | **0.800** | **6,567 ms** |
| `sentinel_judge (mistral:latest)` *(cached)* | 30/30 | 0.267 `[-0.086, 0.600]` | 63.3% `[46.7%, 80.0%]` | 0.667 | 0.533 | 0.593 | 22,694 ms |
| `deepeval (llama3.2:1b)` | 30/30 | 0.000 `[0.000, 0.000]` | 50.0% `[33.3%, 66.7%]` | 0.000 | 0.000 | 0.000 | 14,182 ms |
| `ragas (llama3.2:1b)` | 9/30 *(21 failed)* | -0.046 `[-0.528, 0.526]` | 44.4% `[11.1%, 77.8%]` | 0.429 | 0.750 | 0.545 | 40,173 ms |
| `sentinel_legacy_cosine` | 30/30 | -0.333 `[-0.605, 0.000]` | 33.3% `[16.7%, 53.3%]` | 0.381 | 0.533 | 0.444 | — |

Raw predictions and pairwise agreement tables are saved in [`results/baselines/baseline_comparison_report.md`](results/baselines/baseline_comparison_report.md). On 1B local hardware, DeepEval collapsed to predicting `faithful` on all 30 samples (`0.000` unfaithful recall), while RAGAS failed output-parser schema validation on `21/30` (`70.0%`) samples.

---

## 6. Ablation of Self-Healing

Evaluated four configurations on the same **`n = 30`** HotpotQA RAG queries (`top_k = 2`, `seed = 42`, generator/monitor = `llama3.2:1b`, independent evaluator = `mistral:latest`; reduced from `300` due to `24m 12s` local Ollama runtime).

| Config | Faithfulness (`95% CI`) | Hallucination Rate (`95% CI`) | Support Recall@2 | Serving Latency (ms) | Extra LLM Calls/Query |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `no_healing` | 0.688 `[0.521, 0.844]` | 33.3% `[16.7%, 50.0%]` | **0.600** | **5,536** `[3,892, 8,082]` | **0.00** |
| `prompt_healing_only` | **0.721** `[0.565, 0.867]` | **30.0%** `[13.3%, 46.7%]` | 0.600 | 12,419 `[10,275, 15,526]` | 1.40 `[1.13, 1.73]` |
| `rag_healing_only` | 0.654 `[0.486, 0.811]` | 36.7% `[20.0%, 53.3%]` | 0.583 | 12,439 `[10,288, 15,545]` | 1.40 `[1.13, 1.73]` |
| `both` | 0.688 `[0.521, 0.843]` | 33.3% `[16.7%, 50.0%]` | 0.583 | 13,091 `[10,701, 16,332]` | 1.60 `[1.20, 2.10]` |

### Paired Significance Tests vs. `no_healing`

| Config | Faithfulness Δ (`95% CI`) | Wilcoxon p | Hallucination Δ | Fixed / Worsened | McNemar p | Latency Δ | Latency Wilcoxon p |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `prompt_healing_only` | +0.033 `[+0.000, +0.100]` | 0.3173 | -3.3% | +1 / -0 | 1.0000 | +6,883 ms | <0.0001 |
| `rag_healing_only` | -0.033 `[-0.100, +0.000]` | 0.3173 | +3.3% | +0 / -1 | 1.0000 | +6,903 ms | <0.0001 |
| `both` | +0.000 `[-0.100, +0.100]` | 1.0000 | 0.0% | +1 / -1 | 1.0000 | +7,555 ms | <0.0001 |

### Cases Where Healing Made Results WORSE
- **Runtime monitor recall bottleneck**: `llama3.2:1b` triggered healing on only `6/30` queries despite `mistral:latest` flagging `10/30` baseline responses.
- **`rag_healing_only` regression (`hotpotqa-5a7df5635542990b8f503b0a`, `1.00 → 0.00`)**: A valid baseline refusal (`"I'm sorry, but I cannot provide information on a future book release..."`) was falsely flagged by the 1B monitor; re-retrieval altered the passages and caused the independent evaluator to reject the unchanged refusal against the new context.
- **`both` regression (`hotpotqa-5a8b770f5542995d1e6f13a7`, `1.00 → 0.00`)**: Baseline returned a grounded refusal (`"I can't answer that question based on the provided context."`). After prompt + RAG healing, `llama3.2:1b` fabricated a privacy-policy refusal referencing a `"private citizen's personal life"` absent from the Raz-B context.

Full per-query data and report: [`results/ablation/ablation_results.json`](results/ablation/ablation_results.json), [`results/ablation/ablation_report.md`](results/ablation/ablation_report.md).

---

## 7. CI/CD Evaluation Gate

[`.github/workflows/sentinel_ci_gate.yml`](.github/workflows/sentinel_ci_gate.yml) runs the `tests/` unit suite and [`scripts/evaluation_gate.py`](scripts/evaluation_gate.py) against a deterministic `10`-query HotpotQA RAG subset ([`mlops/evaluation-gate/ci_eval_subset_10.jsonl`](mlops/evaluation-gate/ci_eval_subset_10.jsonl)) and stored baseline ([`mlops/evaluation-gate/baseline.json`](mlops/evaluation-gate/baseline.json)):
- **Live Ollama check**: `207.47s` (`3m 27s`, `< 5 min`); **CI replay check**: `0.009s`.
- **Intentional Regression Proof** ([`results/ci_gate/regression_proof.md`](results/ci_gate/regression_proof.md)): Commit `b9dfced` degraded [`prompts/active_rag_prompt.txt`](prompts/active_rag_prompt.txt) (`"Answer creatively from general knowledge..."`), dropping faithfulness from `1.0000` to `0.3000` (`drop = 0.7000 > 0.05` threshold) and raising hallucination rate to `70.0%`, causing the gate to fail with `EXIT_CODE=1` before being reverted in `bdfc560`.

---

## 8. Python SDK (`sentinel-eval-sdk` v3.1.0)

```bash
pip install -e ./sdk
```

```python
import sentinel_sdk as sentinel

sentinel.init(api_key="sk_sentinel_dev", base_url="http://127.0.0.1:8000")

@sentinel.monitor(model_id="local_rag_bot")
def answer_query(q: str) -> str:
    return "Refunds are processed within 30 days."

res = sentinel.evaluate(
    input_text="What is the refund window?",
    output_text=answer_query("What is the refund window?"),
    expected_output="Refunds are processed within 30 days of purchase.",
    context="Policy: Refunds are accepted within 30 days of purchase.",
)
```

See [`sdk/README.md`](sdk/README.md) for the full SDK reference and `python -m build sdk/` build instructions.

---

## 9. How to Reproduce

### Prerequisites
- Python `>= 3.10` with dependencies installed (`.venv`)
- Local [Ollama](https://ollama.com) running at `http://127.0.0.1:11434` with `llama3.2:1b` and `mistral:latest` pulled (`ollama pull llama3.2:1b && ollama pull mistral:latest`)

### Run Everything
```bash
# Full pipeline (tests + coverage + benchmarks + judge validation + baselines + ablation + CI gate)
make reproduce
# or directly:
bash reproduce.sh

# Fast CI verification without re-running Ollama (< 2 min)
make reproduce-fast
```

### Individual Targets
```bash
make test             # Run unit tests
make coverage         # Run unit tests with coverage across ai/{evaluation,healing,diagnosis} and sdk/
make benchmarks       # Materialize 300 HaluEval + 300 HotpotQA samples into results/benchmarks/
make judge-export     # Export 100-sample blind CSV for human labeling
make judge-validate   # Compute kappa, precision, recall, ECE, Brier against human_labeling_100.csv
make baselines        # Run SENTINEL vs DeepEval vs RAGAS comparison
make ablation         # Run 4-config self-healing ablation + paired significance tests
make ci-gate          # Run CI faithfulness gate vs stored baseline
make build-sdk        # Build wheel & sdist under sdk/dist/
```

---

## 10. Limitations (Honest Scope)

1. **Human Labeling CSV Not Yet Completed**: [`results/judge_validation/human_labeling_100.csv`](results/judge_validation/human_labeling_100.csv) (`50` HaluEval + `50` HotpotQA RAG) has `0/100` manual human labels entered; Steps 2–3 agreement metrics currently evaluate against HaluEval's published ground truth (`n = 50` / `n = 30`).
2. **Hardware-Constrained Sample Sizes**: Running multi-step LLM judges locally on CPU/consumer GPU takes `7–40s` per query, forcing `n = 30` for DeepEval/RAGAS baselines and healing ablation and `n = 10` for the `<5 min` CI gate.
3. **Judge Calibration & 1B Fragility**: Both local judges exhibit high Expected Calibration Error (`ECE = 0.285–0.310`) with polarized `0.0`/`1.0` outputs, `mistral:latest` misses `11/25` subtle hallucinations, and `llama3.2:1b` fails JSON parsing on `2/50` SENTINEL judge calls and `21/30` RAGAS calls.
4. **Healing Overhead vs. Effectiveness**: On `n = 30` HotpotQA queries with `1B` models, none of the healing configurations produced statistically significant faithfulness gains (`Wilcoxon p = 0.3173–1.0000`), while adding `+6.9s` to `+7.6s` serving latency (`p < 0.0001`) and `1.40–1.60` extra LLM calls/query. Stronger monitor/healer models and abstention-preserving verification are required before enabling autonomous healing in production.
5. **Legacy Scaffold & UI/Backend Placeholders**: Outside the upgraded `ai/evaluation/`, `ai/healing/`, `benchmarks/`, `mlops/evaluation-gate/`, and `sdk/` modules, several legacy directories retain empty `0`-byte placeholder files (e.g., `ai/rag/retriever.py`, `ai/pipelines/*`, `ai/diagnosis/detectors/*`) and the React/FastAPI demo UI ([`SentinelContext.tsx`](frontend/src/context/SentinelContext.tsx), [`projects.py`](backend/sentinel/api/routes/projects.py), [`healing.py`](backend/sentinel/api/routes/healing.py)) still contains hardcoded display metrics (`faithfulness: 100.0`) that are not wired to `FaithfulnessJudge`.
