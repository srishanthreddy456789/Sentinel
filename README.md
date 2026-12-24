# SENTINEL

## Autonomous LLMOps and Self-Healing Evaluation Platform

> **SENTINEL is a local-first LLMOps platform that continuously evaluates Large Language Models, calibrates LLM-as-a-Judge scoring against ground truth, diagnoses failure root causes, attempts prompt/RAG self-healing, and enforces regression gates in CI/CD.**

[![CI Gate](https://img.shields.io/badge/CI_Gate-Faithfulness_%26_Safety-emerald)](.github/workflows/sentinel_ci_gate.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688)](backend/README.md)
[![Ollama](https://img.shields.io/badge/Ollama-local--LLM-black)](https://ollama.com)
[![React](https://img.shields.io/badge/React-frontend-61DAFB)](frontend/README.md)
[![Python SDK](https://img.shields.io/badge/Python%20SDK-sentinel--eval--sdk_v3.1.0-blue.svg)](https://github.com/srishanthreddy456789/Sentinel/tree/main/sdk)
[![PyPI](https://img.shields.io/badge/PyPI-sentinel--eval--sdk-blue.svg)](https://pypi.org/project/sentinel-eval-sdk/)
[![Research Paper](https://img.shields.io/badge/Paper-SENTINEL%20v3.0.0-purple.svg)](RESEARCH_PAPER.md)
[![ResearchGate](https://img.shields.io/badge/ResearchGate-Publication%20414271476-00CCBB.svg?logo=researchgate)](https://www.researchgate.net/publication/414271476_SENTINEL_Autonomous_LLMOps_with_Hybrid_Subword-Dense_Embedding_Cosine_Similarity_Real-Time_Faithfulness_Verification_and_Closed-Loop_Prompt_Self-Healing)
[![Novel Features](https://img.shields.io/badge/Novel%20Features-6%20Unique%20Contributions-emerald.svg)](research/paper/UNIQUE_FEATURES.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-purple)](LICENSE)

> **Empirical Evidence Standard**: Every quantitative metric reported in this README comes directly from reproducible scripts in [`benchmarks/`](benchmarks/) and [`mlops/evaluation-gate/`](mlops/evaluation-gate/), with raw JSON/JSONL/Markdown artifacts persisted under [`results/`](results/) (`seed = 42`, `1,000`-resample bootstrap 95% confidence intervals).

---

## 📜 Official AI Research Paper & Python SDK

- 🌐 **ResearchGate Publication**: [**SENTINEL: Autonomous LLMOps with Hybrid Subword-Dense Embedding Cosine Similarity, Real-Time Faithfulness Verification, and Closed-Loop Prompt Self-Healing**](https://www.researchgate.net/publication/414271476_SENTINEL_Autonomous_LLMOps_with_Hybrid_Subword-Dense_Embedding_Cosine_Similarity_Real-Time_Faithfulness_Verification_and_Closed-Loop_Prompt_Self-Healing)
- 📖 **Full Research Paper (Markdown)**: [**RESEARCH_PAPER.md**](RESEARCH_PAPER.md)
- 📄 **PDF Preprint Manuscript**: [**SENTINEL_Research_Paper.pdf**](SENTINEL_Research_Paper.pdf)
- 💡 **Unique Features & Novel Contributions**: [**Key Differentiators vs Ragas, TruLens, DeepEval & LangSmith**](research/paper/UNIQUE_FEATURES.md)
- 📦 **PyPI Package**: [**`sentinel-eval-sdk` on PyPI**](https://pypi.org/project/sentinel-eval-sdk/)
- 🐍 **Python SDK (`v3.1.0`, full UI parity)**: [**`sdk/`**](sdk/README.md)

---

## 📌 Overview & Problem Statement

Large Language Models can produce incorrect, inconsistent, hallucinated, or poorly grounded responses even when the underlying application compiles and passes software tests.

Traditional CI/CD pipelines verify whether software builds and passes unit tests:

```text
Code ──► Unit Tests ──► Integration Tests ──► Build ──► Deploy
```

An LLM or RAG application can pass every traditional software test while its actual AI quality silently degrades. SENTINEL introduces a **measured, local-first AI quality layer** into the software lifecycle:

```text
Code / Prompt / Model Change
            │
            ▼
     LLM Evaluation (Judge + 8 Metrics)
            │
            ▼
    Failure Detection & Diagnosis
            │
            ▼
   Prompt / RAG Self-Healing Attempt
            │
            ▼
 Paired Verification (Check for Regressions)
            │
            ▼
    CI/CD Quality Gate (Deploy / Block)
```

### What Our Initial Codebase Audit Exposed
Before upgrading the evaluation pipeline, auditing the prototype surfaced three key gaps:
1. **Cosine similarity fails as a faithfulness metric**: SENTINEL's original cosine-similarity `FaithfulnessMetric` (`all-MiniLM-L6-v2`, threshold `0.60`) achieved only **37.33% accuracy** on `300` HaluEval QA samples (`95% CI: [32.00%, 43.33%]`)—worse than random guessing—because concise faithful answers (`"no"`, `"six"`, `"American"`) have low embedding overlap with multi-sentence contexts while fluent hallucinations score high.
2. **Unverified healing & static demo endpoints**: Earlier experiment scripts used hardcoded tables, and several FastAPI/React UI endpoints return demo values.
3. **No statistical rigor**: There was no human/judge agreement metric ($\kappa$), no calibration analysis, no comparison against DeepEval or RAGAS, and no paired significance test for self-healing.

---

## 🎯 Project Goals

| Goal | Capability |
| :--- | :--- |
| **1. Evaluate** | Score LLM and RAG outputs across correctness, faithfulness (Ollama LLM-as-a-Judge + embedding checks), consistency, hallucination, toxicity, and latency. |
| **2. Diagnose** | Isolate likely failure causes (prompt ambiguity, retrieval failure / knowledge gap, or model weakness) with recorded evidence. |
| **3. Self-Heal** | Attempt targeted prompt refinement (`PromptHealer`) or multi-query + RRF reranked retrieval (`RAGHealer`) and measure whether quality actually improves—or regresses. |
| **4. Prevent Regression** | Enforce automated quality gates in GitHub Actions so degraded prompts fail the build before deployment. |

---

## 🧠 Core Capabilities

### 1. Multi-Layer Evaluation Engine (`ai/evaluation/`)
Instead of relying on a single heuristic, SENTINEL combines:
- **Structured LLM-as-a-Judge (`FaithfulnessJudge`)**: Calls local Ollama (`temperature=0.0`) with strict JSON schema output returning a binary faithfulness verdict, calibrated confidence/score, unsupported claims, and reasoning.
- **Golden Test Suites & Semantic Similarity**: Compares responses against expected outputs via sentence embeddings (`all-MiniLM-L6-v2` with TF-IDF fallback).
- **Document Grounding & RAG Metrics (`RAGEvaluator`)**: Measures retrieval relevance, context recall, coverage, faithfulness, and correctness across retrieved chunks.
- **Deterministic Quality Signals**: Correctness, consistency, context completeness, instruction following, toxicity, and latency.

### 2. Failure Diagnosis & Root-Cause Analysis (`ai/diagnosis/`)
Rather than stopping at `Evaluation -> FAIL`, SENTINEL classifies failures into actionable categories:
- **Prompt Ambiguity / Vague Prompt**: Measures semantic variance and disagreement across multiple prompt interpretations or local models.
- **Retrieval Failure / Knowledge Gap**: Checks whether supporting facts exist inside retrieved passages vs. the full corpus.
- **Model Weakness**: Tracks recurring topic-level and category-level failure rates across historical evaluations.

### 3. Self-Healing Strategies (`ai/healing/`)
```text
Failure ──► Diagnosis
               ├── Prompt Ambiguity ──► PromptHealer (Meta-LLM Refinement)
               ├── Retrieval Failure ─► RAGHealer (Query Expansion + RRF Rerank)
               └── Model Weakness  ───► Alert / Alternative Model Recommendation
```
Every candidate patch runs through paired verification before promotion so regressions are surfaced rather than hidden.

---

## 🏗️ System Architecture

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

SENTINEL is built **local-first**: `React + Electron/Tauri` UI + `FastAPI` backend (`SQLite`/`PostgreSQL`, `Redis`/in-memory workers) + `Ollama` (`llama3.2:1b`, `mistral:latest`) + `all-MiniLM-L6-v2` + `ChromaDB`—with zero mandatory external LLM API keys.

---

## 📊 Empirical Evaluation Results (Reproducible from `/results`)

### 1. Public Benchmark Datasets (`benchmarks/`)
Deterministic sampling (`seed = 42`) with `1,000`-resample percentile bootstrap 95% confidence intervals:

| Dataset | Hugging Face Source | Sample Size | Key Properties (`95% Bootstrap CI`) | Artifact |
| :--- | :--- | :---: | :--- | :--- |
| **HaluEval (QA)** | `pminervini/HaluEval` (`qa_samples` + `qa`) | `300` | `50.0%` `[44.7%, 55.3%]` faithful (`150` faithful / `150` hallucinated); legacy cosine accuracy = **`37.33%`** `[32.00%, 43.33%]` | [benchmark_summary.json](results/benchmarks/benchmark_summary.json) |
| **HotpotQA (RAG)** | `hotpotqa/hotpot_qa` (`distractor`, `validation`) | `300` | `9.95` `[9.87, 10.00]` passages/query, `2.00` supporting passages/query (`237` bridge, `63` comparison) | [hotpotqa_rag_300.jsonl](results/benchmarks/hotpotqa_rag_300.jsonl) |

### 2. LLM-as-a-Judge Validation & Calibration
Built [`ai/evaluation/judge.py`](ai/evaluation/judge.py) and exported a blind `100`-sample CSV (`50` HaluEval QA + `50` `llama3.2:1b` HotpotQA RAG responses) at [`results/judge_validation/human_labeling_100.csv`](results/judge_validation/human_labeling_100.csv) with interactive CLI [`benchmarks/label_cli.py`](benchmarks/label_cli.py).

> **Label-Source Disclosure**: `human_labeling_100.csv` currently has `0/100` manual human labels entered, and `mistral:latest` averages `~21.4s/sample` on local hardware. The metrics below come from the **`n = 50` HaluEval QA subset** (`25` faithful / `25` unfaithful) evaluated against HaluEval's published ground truth. Running `python -m benchmarks.validate_judge` scores all `100` samples once `human_label` is filled in.

| Judge Model | Cohen's $\kappa$ (`95% CI`) | Accuracy (`95% CI`) | Precision (`unfaithful`) | Recall (`unfaithful`) | F1 | ECE | Brier | Mean Latency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `mistral:latest` (7B) | **0.400** `[0.133, 0.640]` | **70.0%** `[58.0%, 82.0%]` | **0.778** `[0.546, 0.944]` | 0.560 `[0.364, 0.760]` | 0.651 | 0.310 | 0.303 | 21,388 ms |
| `llama3.2:1b` (1B) | 0.320 `[0.080, 0.560]` | 66.0% `[54.0%, 78.0%]` | 0.643 `[0.462, 0.815]` | **0.720** `[0.536, 0.885]` | **0.679** | **0.285** | **0.280** | 7,236 ms |
| `sentinel_legacy_cosine` | -0.280 `[-0.486, -0.040]` | 36.0% `[24.0%, 48.0%]` | 0.405 `[0.257, 0.553]` | 0.600 `[0.414, 0.793]` | 0.484 | 0.305 | 0.390 | — |

**Where the Judges Fail** (full breakdown in [`results/judge_validation/calibration_report.md`](results/judge_validation/calibration_report.md)):
- **Polarized confidence miscalibration**: `mistral:latest` predicted confidence `1.00` on `32/50` samples where empirical faithfulness was `65.6%` (`|Gap| = 0.344`, `ECE = 0.310`).
- **Subtle numerical/temporal hallucinations**: `mistral:latest` missed `11/25` hallucinations (e.g., `"$4.06"` vs. `"$4.06 billion"`, inverted birth-order answers) and false-alarmed on `4` concise 1–2 word answers.
- **Length degradation & schema failures on 1B**: `llama3.2:1b` accuracy dropped from `70.6%` (`<=275` chars) to `58.8%` (`>391` chars), hit `2` JSON parse failures, and occasionally wrote a contradiction in `reason` while outputting `faithful=True`.

### 3. Framework Baselines: SENTINEL vs. DeepEval vs. RAGAS
Evaluated on the identical stratified **`n = 30`** HaluEval QA subset (`15` faithful / `15` unfaithful, `seed = 42`, threshold `0.50`) using shared local judge `llama3.2:1b` (reduced from `50` due to `~54 min` local multi-step runtime):

| Scorer | Valid / Total | Cohen's $\kappa$ (`95% CI`) | Accuracy (`95% CI`) | Precision | Recall | F1 | Mean Latency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `sentinel_judge (llama3.2:1b)` | **30/30** | **0.600** `[0.286, 0.865]` | **80.0%** `[66.7%, 93.3%]` | **0.800** | **0.800** | **0.800** | **6,567 ms** |
| `sentinel_judge (mistral:latest)` *(cached)* | 30/30 | 0.267 `[-0.086, 0.600]` | 63.3% `[46.7%, 80.0%]` | 0.667 | 0.533 | 0.593 | 22,694 ms |
| `deepeval (llama3.2:1b)` | 30/30 | 0.000 `[0.000, 0.000]` | 50.0% `[33.3%, 66.7%]` | 0.000 | 0.000 | 0.000 | 14,182 ms |
| `ragas (llama3.2:1b)` | 9/30 *(21 failed)* | -0.046 `[-0.528, 0.526]` | 44.4% `[11.1%, 77.8%]` | 0.429 | 0.750 | 0.545 | 40,173 ms |
| `sentinel_legacy_cosine` | 30/30 | -0.333 `[-0.605, 0.000]` | 33.3% `[16.7%, 53.3%]` | 0.381 | 0.533 | 0.444 | — |

See [`results/baselines/baseline_comparison_report.md`](results/baselines/baseline_comparison_report.md). On 1B local hardware, DeepEval predicted `faithful` on all 30 samples (`0.000` unfaithful recall), while RAGAS failed output-parser schema validation on `21/30` (`70.0%`) samples.

### 4. Ablation of Self-Healing
Evaluated four configurations on **`n = 30`** HotpotQA RAG queries (`top_k = 2`, `seed = 42`, generator/monitor = `llama3.2:1b`, independent evaluator = `mistral:latest`; reduced from `300` due to `24m 12s` local runtime):

| Config | Faithfulness (`95% CI`) | Hallucination Rate (`95% CI`) | Support Recall@2 | Serving Latency (ms) | Extra LLM Calls/Query |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `no_healing` | 0.688 `[0.521, 0.844]` | 33.3% `[16.7%, 50.0%]` | **0.600** | **5,536** `[3,892, 8,082]` | **0.00** |
| `prompt_healing_only` | **0.721** `[0.565, 0.867]` | **30.0%** `[13.3%, 46.7%]` | 0.600 | 12,419 `[10,275, 15,526]` | 1.40 `[1.13, 1.73]` |
| `rag_healing_only` | 0.654 `[0.486, 0.811]` | 36.7% `[20.0%, 53.3%]` | 0.583 | 12,439 `[10,288, 15,545]` | 1.40 `[1.13, 1.73]` |
| `both` | 0.688 `[0.521, 0.843]` | 33.3% `[16.7%, 50.0%]` | 0.583 | 13,091 `[10,701, 16,332]` | 1.60 `[1.20, 2.10]` |

**Paired Significance Tests vs. `no_healing`**:

| Config | Faithfulness Δ (`95% CI`) | Wilcoxon $p$ | Hallucination Δ | Fixed / Worsened | McNemar $p$ | Latency Δ | Latency Wilcoxon $p$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `prompt_healing_only` | +0.033 `[+0.000, +0.100]` | 0.3173 | -3.3% | +1 / -0 | 1.0000 | +6,883 ms | <0.0001 |
| `rag_healing_only` | -0.033 `[-0.100, +0.000]` | 0.3173 | +3.3% | +0 / -1 | 1.0000 | +6,903 ms | <0.0001 |
| `both` | +0.000 `[-0.100, +0.100]` | 1.0000 | 0.0% | +1 / -1 | 1.0000 | +7,555 ms | <0.0001 |

**Cases Where Healing Made Results WORSE** (recorded in [`results/ablation/ablation_report.md`](results/ablation/ablation_report.md)):
- **Runtime monitor recall bottleneck**: `llama3.2:1b` triggered healing on only `6/30` queries while `mistral:latest` flagged `10/30` baseline responses.
- **`rag_healing_only` regression (`hotpotqa-5a7df5635542990b8f503b0a`, `1.00 → 0.00`)**: A grounded refusal was falsely flagged by the 1B monitor; re-retrieval shifted context passages and broke evaluator agreement.
- **`both` regression (`hotpotqa-5a8b770f5542995d1e6f13a7`, `1.00 → 0.00`)**: Baseline gave a concise refusal (`"I can't answer that question based on the provided context."`); after prompt + RAG healing, `llama3.2:1b` hallucinated an unsupported privacy-policy refusal.

### 5. CI/CD Evaluation Gate (`mlops/evaluation-gate/`)
[`.github/workflows/sentinel_ci_gate.yml`](.github/workflows/sentinel_ci_gate.yml) runs `pytest tests/ -q` and [`scripts/evaluation_gate.py`](scripts/evaluation_gate.py) against a deterministic `10`-query HotpotQA subset ([`ci_eval_subset_10.jsonl`](mlops/evaluation-gate/ci_eval_subset_10.jsonl)) and baseline ([`baseline.json`](mlops/evaluation-gate/baseline.json)):
- **Execution time**: `207.47s` (`3m 27s`, `< 5 min`) with live Ollama generation; `0.009s` in CI replay mode.
- **Intentional Regression Proof** ([`regression_proof.md`](results/ci_gate/regression_proof.md)): Commit `b9dfced` degraded [`prompts/active_rag_prompt.txt`](prompts/active_rag_prompt.txt), dropping faithfulness from `1.0000` to `0.3000` (`drop = 0.7000 > 0.05` threshold) and raising hallucination rate to `70.0%`, causing the gate to fail (`EXIT_CODE=1`) before reverting in `bdfc560`.

---

## 🐍 Python SDK (`sentinel-eval-sdk` v3.1.0)

`sdk/sentinel_sdk` mirrors every global view and all 13 Model Workspace tabs from the SENTINEL UI (`auth`, `apis`, `keys`, `dashboard`, `health`, `alerts`, `chat`, `projects`, `playground`, `evaluations`, `failures_api`, `diagnosis`, `healing`, `requests_api`, `experiments_api`, `prompts`, `integration`, `embeddings`, `benchmarks`, `research`):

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

See [`sdk/README.md`](sdk/README.md) for full resource documentation, Ollama chat helpers, workspace suite workflows, and `python -m build sdk/` packaging details.

---

## 🧩 Technology Stack

- **AI / ML**: Python, Ollama (`llama3.2:1b`, `mistral:latest`), Sentence Transformers (`all-MiniLM-L6-v2`), Hugging Face `datasets`, DeepEval, RAGAS, `scikit-learn`, `scipy`, `ChromaDB`
- **Backend**: FastAPI, Pydantic, SQLAlchemy (async SQLite / PostgreSQL), Redis / in-memory worker queue
- **Frontend / Desktop**: React, TypeScript, Tailwind CSS, Recharts, Electron / Tauri
- **LLMOps / Infra**: GitHub Actions CI gate, MLflow, DVC, Docker, Docker Compose

---

## 📂 Project Structure

| Directory / File | Responsibility |
| :--- | :--- |
| [`ai/`](ai/README.md) | Core evaluation engine (`EvaluationEngine`, `FaithfulnessJudge`), diagnosis classifier, `PromptHealer` / `RAGHealer`, and Ollama client |
| [`backend/`](backend/README.md) | FastAPI REST APIs, async SQLAlchemy models, SDK ingestion, auth/keys, and background workers |
| [`frontend/`](frontend/README.md) | React + TypeScript UI and desktop workspace (13 workspace tabs, projects, chat, monitoring dashboards) |
| [`sdk/`](sdk/README.md) | Standalone `sentinel-eval-sdk` (`v3.1.0`) Python package with full UI/backend parity |
| [`benchmarks/`](benchmarks/README.md) | Reproducible HF dataset loaders (`HaluEval`, `HotpotQA`), human labeling CLI, judge calibration, DeepEval/RAGAS baselines, and healing ablation |
| [`results/`](results/) | Raw empirical JSON/JSONL/CSV/Markdown outputs backing every reported number |
| [`mlops/evaluation-gate/`](mlops/evaluation-gate/README.md) | Automated CI/CD faithfulness/safety gate (`gate.py`, `thresholds.yaml`, `baseline.json`, 10-query subset) |
| [`prompts/`](prompts/) | Versioned active RAG system prompt monitored by SHA-256 in the CI gate |
| [`data/`](data/golden/README.md) | Golden regression fixtures and cached benchmark data |
| [`research/`](research/README.md) | Research paper drafts, figures, and earlier prototype experiment scripts |
| [`infrastructure/`](infrastructure/README.md) | Dockerfiles and Docker Compose configs (`dev` / `prod`) |
| [`scripts/`](scripts/README.md) | CLI wrappers for CI evaluation gate, regression suites, and PDF paper generation |
| [`docs/`](docs/README.md) | Architecture, design specs, and [`resume_metrics.md`](docs/resume_metrics.md) |
| [`tests/`](tests/README.md) | Unit & integration `pytest` suite (`evaluate`, `judge`, `healing`, `diagnosis`, `auth`, `sdk`) |
| [`.github/workflows/`](.github/workflows/README.md) | GitHub Actions fast CI gate (`sentinel_ci_gate.yml`) and full integration workflow (`ci.yml`) |
| [`changes.md`](changes.md) | Per-commit summary log (`# <commitid>` format) |

---

## ⚙️ How to Reproduce

### Prerequisites
- Python `>= 3.10` with project dependencies installed (`.venv`)
- Local [Ollama](https://ollama.com) running at `http://127.0.0.1:11434` with `llama3.2:1b` and `mistral:latest`:
  ```bash
  ollama pull llama3.2:1b && ollama pull mistral:latest
  ```

### Run Everything
```bash
# Full end-to-end reproduction (tests + coverage + benchmarks + judge validation + baselines + ablation + CI gate)
make reproduce
# or:
bash reproduce.sh

# Fast CI verification without re-running local Ollama (< 2 min)
make reproduce-fast
```

### Individual `Makefile` Targets
```bash
make test             # Run repository unit & SDK tests
make coverage         # Run pytest with line coverage across ai/{evaluation,healing,diagnosis} and sdk/
make benchmarks       # Materialize 300 HaluEval + 300 HotpotQA samples into results/benchmarks/
make judge-export     # Export 100-sample blind CSV for manual human labeling
make judge-validate   # Compute kappa, precision, recall, ECE, Brier against human_labeling_100.csv
make baselines        # Run SENTINEL vs DeepEval vs RAGAS comparison
make ablation         # Run 4-config self-healing ablation + paired significance tests
make ci-gate          # Run CI faithfulness gate vs stored baseline
make build-sdk        # Build wheel & sdist under sdk/dist/
```

---

## ⚠️ Limitations (Honest Scope)

1. **Human Labeling CSV Not Yet Completed**: [`results/judge_validation/human_labeling_100.csv`](results/judge_validation/human_labeling_100.csv) (`50` HaluEval + `50` HotpotQA RAG) currently has `0/100` manual human labels entered; judge calibration and framework comparisons above use HaluEval's published ground truth (`n = 50` / `n = 30`).
2. **Hardware-Constrained Sample Sizes**: Running multi-step LLM judges on local consumer hardware takes `7–40s` per query, forcing `n = 30` for DeepEval/RAGAS baselines and healing ablation and `n = 10` for the `<5 min` CI gate.
3. **Judge Calibration & 1B Fragility**: Local judges exhibit high Expected Calibration Error (`ECE = 0.285–0.310`) with polarized `0.0`/`1.0` predictions, `mistral:latest` misses `11/25` subtle hallucinations, and `llama3.2:1b` fails JSON schema parsing on `2/50` SENTINEL judge calls and `21/30` RAGAS calls.
4. **Healing Overhead vs. Statistical Significance**: On `n = 30` HotpotQA queries with `1B` models, none of the healing arms achieved statistically significant faithfulness improvements (`Wilcoxon p = 0.3173–1.0000`), while adding `+6.9s` to `+7.6s` serving latency (`p < 0.0001`) and `1.40–1.60` extra LLM calls/query. Stronger monitor/healer models and abstention-preserving gates are needed before enabling autonomous healing by default.
5. **Legacy Scaffolds & Demo UI Endpoints**: Outside the upgraded `ai/{evaluation,healing}/`, `benchmarks/`, `mlops/evaluation-gate/`, and `sdk/` modules, several legacy directories retain empty `0`-byte placeholder stubs (e.g., `ai/rag/retriever.py`, `ai/pipelines/*`, `ai/diagnosis/detectors/*`) and certain UI/backend demo endpoints ([`SentinelContext.tsx`](frontend/src/context/SentinelContext.tsx), [`projects.py`](backend/sentinel/api/routes/projects.py), [`healing.py`](backend/sentinel/api/routes/healing.py)) still return hardcoded sample scores.

---

## 📜 License & Status

- **License**: [MIT License](LICENSE)
- **Status**: Active ML Systems Engineering & Research Project — core evaluation, calibration, CI gating, and Python SDK are empirically benchmarked; UI wiring and larger-model healing remain under active development.
