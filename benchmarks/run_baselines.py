"""Compare SENTINEL Faithfulness against DeepEval and RAGAS on the same samples."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import random
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
from sklearn.metrics import accuracy_score, cohen_kappa_score, precision_recall_fscore_support

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from benchmarks.loaders import DEFAULT_SEED
from benchmarks.stats import bootstrap_ci
from benchmarks.validate_judge import (
    bootstrap_metric_ci,
    load_halueval_ground_truth_rows,
    load_human_labeled_csv,
    run_cosine_baseline,
    run_judge_for_model,
)


def _slug(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", name).strip("_")


def select_stratified_rows(
    rows: List[Dict[str, str]],
    n_samples: Optional[int],
    seed: int = DEFAULT_SEED,
) -> List[Dict[str, str]]:
    """Deterministically select a class-balanced subset when n_samples < len(rows)."""
    if n_samples is None or n_samples >= len(rows):
        return list(rows)
    if n_samples < 2:
        raise ValueError("n_samples must be >= 2.")

    rng = random.Random(seed)
    faithful = [r for r in rows if r["human_label"] == "faithful"]
    unfaithful = [r for r in rows if r["human_label"] == "unfaithful"]
    n_f = min(len(faithful), n_samples // 2)
    n_u = min(len(unfaithful), n_samples - n_f)
    chosen = rng.sample(faithful, n_f) + rng.sample(unfaithful, n_u)
    rng.shuffle(chosen)
    return chosen


def run_deepeval_for_rows(
    rows: List[Dict[str, str]],
    model_name: str,
    cache_path: Path,
    threshold: float = 0.5,
    use_cache: bool = True,
) -> List[Dict[str, Any]]:
    """Run DeepEval FaithfulnessMetric backed by local OllamaModel with JSONL caching."""
    cached: Dict[str, Dict[str, Any]] = {}
    if use_cache and cache_path.exists():
        with open(cache_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    cached[rec["sample_id"]] = rec

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    de_metric = None
    LLMTestCase = None

    results: List[Dict[str, Any]] = []
    for idx, row in enumerate(rows, start=1):
        sid = row["sample_id"]
        if sid in cached:
            results.append(cached[sid])
            continue

        if de_metric is None:
            from deepeval.metrics import FaithfulnessMetric as DEFaithfulness
            from deepeval.models import OllamaModel
            from deepeval.test_case import LLMTestCase as _LLMTestCase

            LLMTestCase = _LLMTestCase
            de_llm = OllamaModel(
                model=model_name,
                base_url="http://127.0.0.1:11434",
                temperature=0.0,
                generation_kwargs={"num_predict": 256, "repeat_penalty": 1.15},
            )
            de_metric = DEFaithfulness(
                threshold=threshold,
                model=de_llm,
                include_reason=False,
                async_mode=False,
            )

        tc = LLMTestCase(
            input=row["question"],
            actual_output=row["response"],
            retrieval_context=[row["context"]],
        )
        t0 = time.perf_counter()
        try:
            de_metric.measure(tc)
            lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            raw_score = de_metric.score
            if raw_score is None or (isinstance(raw_score, float) and math.isnan(raw_score)):
                raise ValueError("DeepEval returned NaN/None score")
            score = max(0.0, min(1.0, float(raw_score)))
            verdict = "faithful" if score >= threshold else "unfaithful"
            rec = {
                "sample_id": sid,
                "framework": "deepeval",
                "model_name": model_name,
                "score": round(score, 4),
                "verdict": verdict,
                "reason": str(getattr(de_metric, "reason", "") or ""),
                "latency_ms": lat_ms,
                "success": True,
                "error": None,
            }
        except Exception as exc:
            lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            rec = {
                "sample_id": sid,
                "framework": "deepeval",
                "model_name": model_name,
                "score": None,
                "verdict": None,
                "reason": "",
                "latency_ms": lat_ms,
                "success": False,
                "error": f"{type(exc).__name__}: {str(exc)[:240]}",
            }

        results.append(rec)
        cached[sid] = rec
        with open(cache_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(
            f"[DeepEval {model_name} {idx}/{len(rows)}] {sid} -> "
            f"{rec['verdict']} (score={rec['score']}, ok={rec['success']}, {rec['latency_ms']:.0f}ms)",
            flush=True,
        )

    return results


def run_ragas_for_rows(
    rows: List[Dict[str, str]],
    model_name: str,
    cache_path: Path,
    threshold: float = 0.5,
    use_cache: bool = True,
) -> List[Dict[str, Any]]:
    """Run RAGAS Faithfulness backed by ChatOllama with JSONL caching."""
    cached: Dict[str, Dict[str, Any]] = {}
    if use_cache and cache_path.exists():
        with open(cache_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    cached[rec["sample_id"]] = rec

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    rg_metric = None
    SingleTurnSample = None

    results: List[Dict[str, Any]] = []
    for idx, row in enumerate(rows, start=1):
        sid = row["sample_id"]
        if sid in cached:
            results.append(cached[sid])
            continue

        if rg_metric is None:
            from langchain_ollama import ChatOllama
            from ragas.dataset_schema import SingleTurnSample as _SingleTurnSample
            from ragas.llms import LangchainLLMWrapper
            from ragas.metrics import Faithfulness as RagasFaithfulness

            SingleTurnSample = _SingleTurnSample
            rg_llm = LangchainLLMWrapper(
                ChatOllama(
                    model=model_name,
                    base_url="http://127.0.0.1:11434",
                    temperature=0.0,
                    num_predict=256,
                    repeat_penalty=1.15,
                )
            )
            rg_metric = RagasFaithfulness(llm=rg_llm)

        sample = SingleTurnSample(
            user_input=row["question"],
            response=row["response"],
            retrieved_contexts=[row["context"]],
        )
        t0 = time.perf_counter()
        try:
            raw_score = asyncio.run(rg_metric.single_turn_ascore(sample))
            lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            if raw_score is None or (isinstance(raw_score, float) and math.isnan(raw_score)):
                raise ValueError("RAGAS returned NaN/None score")
            score = max(0.0, min(1.0, float(raw_score)))
            verdict = "faithful" if score >= threshold else "unfaithful"
            rec = {
                "sample_id": sid,
                "framework": "ragas",
                "model_name": model_name,
                "score": round(score, 4),
                "verdict": verdict,
                "reason": "",
                "latency_ms": lat_ms,
                "success": True,
                "error": None,
            }
        except Exception as exc:
            lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            rec = {
                "sample_id": sid,
                "framework": "ragas",
                "model_name": model_name,
                "score": None,
                "verdict": None,
                "reason": "",
                "latency_ms": lat_ms,
                "success": False,
                "error": f"{type(exc).__name__}: {str(exc)[:240]}",
            }

        results.append(rec)
        cached[sid] = rec
        with open(cache_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(
            f"[RAGAS {model_name} {idx}/{len(rows)}] {sid} -> "
            f"{rec['verdict']} (score={rec['score']}, ok={rec['success']}, {rec['latency_ms']:.0f}ms)",
            flush=True,
        )

    return results


def summarize_framework_agreement(
    rows: List[Dict[str, str]],
    preds: List[Dict[str, Any]],
    seed: int = DEFAULT_SEED,
) -> Dict[str, Any]:
    """Compute kappa, accuracy, precision, recall, F1, and latency on valid predictions."""
    paired = [
        (r, p) for r, p in zip(rows, preds) if p.get("success", True) and p.get("verdict") in {"faithful", "unfaithful"}
    ]
    failed_count = len(rows) - len(paired)
    if not paired:
        return {
            "n_total": len(rows),
            "n_valid": 0,
            "n_failed": failed_count,
            "error": "All predictions failed",
        }

    yt_u = [1 if r["human_label"] == "unfaithful" else 0 for r, _ in paired]
    yp_u = [1 if p["verdict"] == "unfaithful" else 0 for _, p in paired]
    scores = [float(p["score"]) for _, p in paired if p.get("score") is not None]
    latencies = [float(p.get("latency_ms", 0.0)) for _, p in paired if p.get("latency_ms") is not None]

    def _kappa(yt: np.ndarray, yp: np.ndarray) -> float:
        if np.unique(yt).size == 1 and np.unique(yp).size == 1 and yt[0] == yp[0]:
            return 1.0
        val = cohen_kappa_score(yt, yp)
        return 0.0 if np.isnan(val) else float(val)

    def _prec(yt: np.ndarray, yp: np.ndarray) -> float:
        p, _, _, _ = precision_recall_fscore_support(yt, yp, pos_label=1, average="binary", zero_division=0)
        return float(p)

    def _rec(yt: np.ndarray, yp: np.ndarray) -> float:
        _, r, _, _ = precision_recall_fscore_support(yt, yp, pos_label=1, average="binary", zero_division=0)
        return float(r)

    def _f1(yt: np.ndarray, yp: np.ndarray) -> float:
        _, _, f1, _ = precision_recall_fscore_support(yt, yp, pos_label=1, average="binary", zero_division=0)
        return float(f1)

    tp = sum(1 for t, p in zip(yt_u, yp_u) if t == 1 and p == 1)
    fp = sum(1 for t, p in zip(yt_u, yp_u) if t == 0 and p == 1)
    tn = sum(1 for t, p in zip(yt_u, yp_u) if t == 0 and p == 0)
    fn = sum(1 for t, p in zip(yt_u, yp_u) if t == 1 and p == 0)

    return {
        "n_total": len(rows),
        "n_valid": len(paired),
        "n_failed": failed_count,
        "cohens_kappa": bootstrap_metric_ci(yt_u, yp_u, _kappa, seed=seed),
        "accuracy": bootstrap_metric_ci(yt_u, yp_u, lambda yt, yp: accuracy_score(yt, yp), seed=seed),
        "unfaithful_precision": bootstrap_metric_ci(yt_u, yp_u, _prec, seed=seed),
        "unfaithful_recall": bootstrap_metric_ci(yt_u, yp_u, _rec, seed=seed),
        "unfaithful_f1": bootstrap_metric_ci(yt_u, yp_u, _f1, seed=seed),
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "mean_faithfulness_score": bootstrap_ci(scores, n_resamples=1000, seed=seed) if scores else None,
        "latency_ms": bootstrap_ci(latencies, n_resamples=1000, seed=seed) if latencies else None,
    }


def compute_pairwise_agreement(
    framework_preds: Dict[str, List[Dict[str, Any]]],
) -> Dict[str, Dict[str, Any]]:
    """Compute pairwise Cohen's kappa and raw agreement between every pair of scorers."""
    names = list(framework_preds.keys())
    by_name_id = {
        name: {p["sample_id"]: p for p in preds if p.get("success", True) and p.get("verdict") in {"faithful", "unfaithful"}}
        for name, preds in framework_preds.items()
    }
    pairwise: Dict[str, Dict[str, Any]] = {}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            shared_ids = sorted(set(by_name_id[a]).intersection(by_name_id[b]))
            if not shared_ids:
                continue
            va = [1 if by_name_id[a][sid]["verdict"] == "unfaithful" else 0 for sid in shared_ids]
            vb = [1 if by_name_id[b][sid]["verdict"] == "unfaithful" else 0 for sid in shared_ids]
            raw_agree = sum(1 for x, y in zip(va, vb) if x == y) / len(shared_ids)
            kappa = 1.0 if len(set(va)) == 1 and len(set(vb)) == 1 and va[0] == vb[0] else cohen_kappa_score(va, vb)
            pairwise[f"{a}__vs__{b}"] = {
                "n_shared": len(shared_ids),
                "raw_agreement": round(float(raw_agree), 4),
                "cohens_kappa": round(0.0 if np.isnan(kappa) else float(kappa), 4),
            }
    return pairwise


def render_baseline_report(summary: Dict[str, Any]) -> str:
    lines = [
        "# SENTINEL vs. DeepEval vs. RAGAS Faithfulness Baseline Comparison",
        "",
        f"- **Label Source**: `{summary['label_source']}`",
        f"- **Sample Size**: `n = {summary['n_samples']}` "
        f"(`{summary['human_faithful_count']}` faithful, `{summary['human_unfaithful_count']}` unfaithful)",
        f"- **Shared Local Judge LLM**: `{summary['judge_model']}` (`seed = {summary['seed']}`, `1000` bootstrap resamples)",
        "",
        "## 1. Agreement Against Reference Labels (Positive Class = `unfaithful`)",
        "",
        "| Scorer | Valid / Total | Cohen's kappa (95% CI) | Accuracy (95% CI) | Precision | Recall | F1 | Mean Latency |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for name, m in summary["frameworks"].items():
        if m.get("n_valid", 0) == 0:
            lines.append(f"| `{name}` | 0/{m['n_total']} | — | — | — | — | — | — |")
            continue
        k = m["cohens_kappa"]
        acc = m["accuracy"]
        lat = f"{m['latency_ms']['mean']:.0f} ms" if m.get("latency_ms") else "—"
        lines.append(
            f"| `{name}` | {m['n_valid']}/{m['n_total']} | "
            f"{k['value']:.3f} [{k['ci_lower']:.3f}, {k['ci_upper']:.3f}] | "
            f"{acc['value']*100:.1f}% [{acc['ci_lower']*100:.1f}%, {acc['ci_upper']*100:.1f}%] | "
            f"{m['unfaithful_precision']['value']:.3f} | "
            f"{m['unfaithful_recall']['value']:.3f} | "
            f"{m['unfaithful_f1']['value']:.3f} | {lat} |"
        )

    lines.extend(["", "## 2. Pairwise Inter-Framework Agreement", ""])
    lines.append("| Pair | Shared Valid Samples | Raw Agreement | Cohen's kappa |")
    lines.append("| :--- | :---: | :---: | :---: |")
    for pair_key, stats in summary["pairwise_agreement"].items():
        a, b = pair_key.split("__vs__")
        lines.append(
            f"| `{a}` vs `{b}` | {stats['n_shared']} | {stats['raw_agreement']*100:.1f}% | {stats['cohens_kappa']:.3f} |"
        )

    return "\n".join(lines) + "\n"


def run_baselines(
    csv_path: Path = PROJECT_ROOT / "results" / "judge_validation" / "human_labeling_100.csv",
    metadata_path: Path = PROJECT_ROOT / "results" / "judge_validation" / "labeling_sample_100_metadata.jsonl",
    judge_model: str = "llama3.2:1b",
    n_samples: Optional[int] = 30,
    seed: int = DEFAULT_SEED,
    use_halueval_ground_truth: bool = False,
    judge_cache_dir: Path = PROJECT_ROOT / "results" / "judge_validation",
    output_dir: Path = PROJECT_ROOT / "results" / "baselines",
    use_cache: bool = True,
) -> Dict[str, Any]:
    """Run SENTINEL, DeepEval, and RAGAS on the exact same samples and compare against labels."""
    if use_halueval_ground_truth:
        all_rows = load_halueval_ground_truth_rows(csv_path, metadata_path)
        label_source = "halueval_published_ground_truth (human_labeling_100.csv blank)"
    else:
        all_rows = load_human_labeled_csv(csv_path)
        label_source = "human_labels"

    rows = select_stratified_rows(all_rows, n_samples=n_samples, seed=seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. SENTINEL LLM-as-a-Judge (using shared judge_model, plus mistral:latest if cached or requested)
    sentinel_raw = run_judge_for_model(
        rows=rows,
        model_name=judge_model,
        cache_path=judge_cache_dir / f"predictions_{_slug(judge_model)}.jsonl",
        use_cache=use_cache,
        seed=seed,
    )
    sentinel_preds = [
        {
            "sample_id": p["sample_id"],
            "framework": "sentinel_llm_judge",
            "model_name": judge_model,
            "score": p["faithfulness_score"],
            "verdict": p["verdict"],
            "reason": p.get("reason", ""),
            "latency_ms": p.get("latency_ms", 0.0),
            "success": True,
            "error": None,
        }
        for p in sentinel_raw
    ]

    # 2. SENTINEL Legacy Cosine Baseline
    cos_raw = run_cosine_baseline(rows)
    cos_preds = [
        {
            "sample_id": p["sample_id"],
            "framework": "sentinel_legacy_cosine",
            "model_name": p["model_name"],
            "score": p["faithfulness_score"],
            "verdict": p["verdict"],
            "reason": p.get("reason", ""),
            "latency_ms": 0.0,
            "success": True,
            "error": None,
        }
        for p in cos_raw
    ]

    # 3. DeepEval Faithfulness
    de_preds = run_deepeval_for_rows(
        rows=rows,
        model_name=judge_model,
        cache_path=output_dir / f"deepeval_{_slug(judge_model)}.jsonl",
        use_cache=use_cache,
    )

    # 4. RAGAS Faithfulness
    rg_preds = run_ragas_for_rows(
        rows=rows,
        model_name=judge_model,
        cache_path=output_dir / f"ragas_{_slug(judge_model)}.jsonl",
        use_cache=use_cache,
    )

    framework_preds = {
        f"sentinel_judge ({judge_model})": sentinel_preds,
        f"deepeval ({judge_model})": de_preds,
        f"ragas ({judge_model})": rg_preds,
        "sentinel_legacy_cosine": cos_preds,
    }

    # Include mistral:latest SENTINEL judge if already cached on all selected rows
    mistral_cache = judge_cache_dir / "predictions_mistral_latest.jsonl"
    if judge_model != "mistral:latest" and mistral_cache.exists():
        cached_m: Dict[str, Dict[str, Any]] = {}
        with open(mistral_cache, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    cached_m[rec["sample_id"]] = rec
        if all(r["sample_id"] in cached_m for r in rows):
            framework_preds["sentinel_judge (mistral:latest)"] = [
                {
                    "sample_id": r["sample_id"],
                    "framework": "sentinel_llm_judge",
                    "model_name": "mistral:latest",
                    "score": cached_m[r["sample_id"]]["faithfulness_score"],
                    "verdict": cached_m[r["sample_id"]]["verdict"],
                    "reason": cached_m[r["sample_id"]].get("reason", ""),
                    "latency_ms": cached_m[r["sample_id"]].get("latency_ms", 0.0),
                    "success": True,
                    "error": None,
                }
                for r in rows
            ]

    frameworks_summary = {
        name: summarize_framework_agreement(rows, preds, seed=seed)
        for name, preds in framework_preds.items()
    }
    pairwise = compute_pairwise_agreement(framework_preds)

    summary = {
        "label_source": label_source,
        "n_samples": len(rows),
        "human_faithful_count": sum(1 for r in rows if r["human_label"] == "faithful"),
        "human_unfaithful_count": sum(1 for r in rows if r["human_label"] == "unfaithful"),
        "judge_model": judge_model,
        "seed": seed,
        "bootstrap_resamples": 1000,
        "frameworks": frameworks_summary,
        "pairwise_agreement": pairwise,
    }

    with open(output_dir / "baseline_comparison_results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    with open(output_dir / "baseline_comparison_report.md", "w", encoding="utf-8") as f:
        f.write(render_baseline_report(summary))

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run SENTINEL, DeepEval, and RAGAS faithfulness baselines on identical samples."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=PROJECT_ROOT / "results" / "judge_validation" / "human_labeling_100.csv",
    )
    parser.add_argument(
        "--metadata",
        type=Path,
        default=PROJECT_ROOT / "results" / "judge_validation" / "labeling_sample_100_metadata.jsonl",
    )
    parser.add_argument("--judge-model", type=str, default="llama3.2:1b")
    parser.add_argument("--n-samples", type=int, default=30)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--use-halueval-ground-truth", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "results" / "baselines")
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()

    summary = run_baselines(
        csv_path=args.csv,
        metadata_path=args.metadata,
        judge_model=args.judge_model,
        n_samples=args.n_samples,
        seed=args.seed,
        use_halueval_ground_truth=args.use_halueval_ground_truth,
        output_dir=args.output_dir,
        use_cache=not args.no_cache,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

