"""Reproducible benchmark materialization and baseline summary runner."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.evaluation.metrics.faithfulness import FaithfulnessMetric
from ai.evaluation.metrics.hallucination import HallucinationMetric
from benchmarks.loaders import (
    DEFAULT_SAMPLE_SIZE,
    DEFAULT_SEED,
    load_halueval_qa,
    load_hotpotqa_rag,
    save_samples_jsonl,
)
from benchmarks.schema import BenchmarkSample
from benchmarks.stats import bootstrap_ci


def summarize_halueval(samples: List[BenchmarkSample], seed: int) -> Dict[str, Any]:
    """Compute dataset stats and baseline heuristic FaithfulnessMetric metrics on HaluEval."""
    faith_metric = FaithfulnessMetric()
    hall_metric = HallucinationMetric()

    faithful_flags: List[float] = []
    faith_scores: List[float] = []
    hall_scores: List[float] = []
    correct_preds: List[float] = []
    tp = fp = tn = fn = 0

    for s in samples:
        is_faithful = bool(s.ground_truth_faithful)
        faithful_flags.append(1.0 if is_faithful else 0.0)

        ctx = " ".join(s.contexts)
        f_res = faith_metric.evaluate(
            input_text=s.question,
            output_text=s.candidate_answer or "",
            expected_output=s.expected_answer,
            context=ctx,
        )
        h_res = hall_metric.evaluate(
            input_text=s.question,
            output_text=s.candidate_answer or "",
            expected_output=s.expected_answer,
            context=ctx,
        )
        faith_scores.append(f_res.score)
        hall_scores.append(h_res.score)

        pred_faithful = bool(f_res.passed)
        correct_preds.append(1.0 if pred_faithful == is_faithful else 0.0)
        if pred_faithful and is_faithful:
            tp += 1
        elif pred_faithful and not is_faithful:
            fp += 1
        elif not pred_faithful and not is_faithful:
            tn += 1
        else:
            fn += 1

    return {
        "dataset": "halueval_qa",
        "source": "pminervini/HaluEval (qa_samples, split=data)",
        "n_samples": len(samples),
        "seed": seed,
        "ground_truth_faithful_rate": bootstrap_ci(faithful_flags, n_resamples=1000, seed=seed),
        "existing_cosine_faithfulness_metric": {
            "threshold": faith_metric.threshold,
            "score": bootstrap_ci(faith_scores, n_resamples=1000, seed=seed),
            "accuracy_vs_ground_truth": bootstrap_ci(correct_preds, n_resamples=1000, seed=seed),
            "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        },
        "existing_hallucination_metric": {
            "score": bootstrap_ci(hall_scores, n_resamples=1000, seed=seed),
        },
    }


def summarize_hotpotqa(samples: List[BenchmarkSample], seed: int) -> Dict[str, Any]:
    """Compute structural statistics for the HotpotQA distractor RAG benchmark subset."""
    passage_counts = [float(len(s.contexts)) for s in samples]
    supporting_counts = [float(len(s.supporting_contexts)) for s in samples]
    context_chars = [float(sum(len(c) for c in s.contexts)) for s in samples]
    question_words = [float(len(s.question.split())) for s in samples]

    difficulty_counts: Dict[str, int] = {}
    type_counts: Dict[str, int] = {}
    for s in samples:
        diff = str(s.metadata.get("difficulty", "unknown"))
        qtype = str(s.metadata.get("question_type", "unknown"))
        difficulty_counts[diff] = difficulty_counts.get(diff, 0) + 1
        type_counts[qtype] = type_counts.get(qtype, 0) + 1

    return {
        "dataset": "hotpotqa_distractor",
        "source": "hotpotqa/hotpot_qa (distractor, split=validation)",
        "n_samples": len(samples),
        "seed": seed,
        "passages_per_query": bootstrap_ci(passage_counts, n_resamples=1000, seed=seed),
        "supporting_passages_per_query": bootstrap_ci(
            supporting_counts, n_resamples=1000, seed=seed
        ),
        "total_context_chars_per_query": bootstrap_ci(context_chars, n_resamples=1000, seed=seed),
        "question_word_count": bootstrap_ci(question_words, n_resamples=1000, seed=seed),
        "difficulty_distribution": difficulty_counts,
        "question_type_distribution": type_counts,
    }


def run_benchmarks(
    n_samples: int = DEFAULT_SAMPLE_SIZE,
    seed: int = DEFAULT_SEED,
    output_dir: Path = PROJECT_ROOT / "results" / "benchmarks",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """Load both benchmarks, persist raw subsets under /results, and write summary JSON."""
    output_dir.mkdir(parents=True, exist_ok=True)

    halueval_samples = load_halueval_qa(n_samples=n_samples, seed=seed, stratified=True)
    hotpot_samples = load_hotpotqa_rag(
        n_samples=n_samples,
        seed=seed,
        force_refresh=force_refresh,
    )

    halu_path = save_samples_jsonl(
        halueval_samples, output_dir / f"halueval_qa_{n_samples}.jsonl"
    )
    hotpot_path = save_samples_jsonl(
        hotpot_samples, output_dir / f"hotpotqa_rag_{n_samples}.jsonl"
    )

    summary = {
        "seed": seed,
        "n_samples_per_dataset": n_samples,
        "bootstrap_resamples": 1000,
        "artifacts": {
            "halueval_jsonl": str(
                halu_path.relative_to(PROJECT_ROOT) if halu_path.is_relative_to(PROJECT_ROOT) else halu_path
            ).replace("\\", "/"),
            "hotpotqa_jsonl": str(
                hotpot_path.relative_to(PROJECT_ROOT) if hotpot_path.is_relative_to(PROJECT_ROOT) else hotpot_path
            ).replace("\\", "/"),
        },
        "halueval_qa": summarize_halueval(halueval_samples, seed=seed),
        "hotpotqa_distractor": summarize_hotpotqa(hotpot_samples, seed=seed),
    }

    summary_path = output_dir / "benchmark_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Materialize SENTINEL Hugging Face benchmark subsets and compute baseline stats."
    )
    parser.add_argument("--n-samples", type=int, default=DEFAULT_SAMPLE_SIZE)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "results" / "benchmarks",
    )
    parser.add_argument("--force-refresh", action="store_true")
    args = parser.parse_args()

    summary = run_benchmarks(
        n_samples=args.n_samples,
        seed=args.seed,
        output_dir=args.output_dir,
        force_refresh=args.force_refresh,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
