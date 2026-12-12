"""Validate SENTINEL's LLM-as-a-Judge against human labels and generate a calibration report."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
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

from ai.evaluation.judge import FaithfulnessJudge, JudgeResult
from ai.evaluation.metrics.faithfulness import FaithfulnessMetric
from benchmarks.loaders import DEFAULT_SEED
from benchmarks.stats import bootstrap_ci


VALID_LABELS = {"faithful", "unfaithful"}


def normalize_human_label(raw: str) -> Optional[str]:
    val = (raw or "").strip().lower()
    if val in VALID_LABELS:
        return val
    return None


def load_raw_csv_rows(csv_path: Path) -> List[Dict[str, str]]:
    """Load CSV rows without requiring human_label (used for precomputing judge predictions)."""
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"CSV is empty: {csv_path}")
    return rows


def load_human_labeled_csv(csv_path: Path) -> List[Dict[str, str]]:
    """Load and strictly validate the human-labeled CSV (`faithful` / `unfaithful`)."""
    raw_rows = load_raw_csv_rows(csv_path)
    rows: List[Dict[str, str]] = []
    invalid: List[tuple[int, str, str]] = []
    for line_no, row in enumerate(raw_rows, start=2):
        norm = normalize_human_label(row.get("human_label", ""))
        if norm is None:
            invalid.append((line_no, row.get("sample_id", ""), row.get("human_label", "")))
        else:
            row["human_label"] = norm
        rows.append(row)

    if invalid:
        preview = ", ".join(f"line {ln} ({sid}): {val!r}" for ln, sid, val in invalid[:5])
        raise ValueError(
            f"{len(invalid)}/{len(rows)} rows in {csv_path} do not have a valid human_label "
            f"('faithful' or 'unfaithful'). Examples: {preview}"
        )
    return rows


def precompute_judge_predictions(
    csv_path: Path,
    models: List[str],
    output_dir: Path = PROJECT_ROOT / "results" / "judge_validation",
    seed: int = DEFAULT_SEED,
    use_cache: bool = True,
) -> Dict[str, Path]:
    """Run judge models on exported samples and cache predictions before human labeling completes."""
    rows = load_raw_csv_rows(csv_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs: Dict[str, Path] = {}
    for model_name in models:
        cache_path = output_dir / f"predictions_{_safe_model_slug(model_name)}.jsonl"
        run_judge_for_model(
            rows=rows,
            model_name=model_name,
            cache_path=cache_path,
            use_cache=use_cache,
            seed=seed,
        )
        outputs[model_name] = cache_path
    return outputs


def _safe_model_slug(model_name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", model_name).strip("_")


def bootstrap_metric_ci(
    y_true: Sequence[int],
    y_pred: Sequence[int],
    metric_fn,
    n_resamples: int = 1000,
    seed: int = DEFAULT_SEED,
) -> Dict[str, float]:
    """Bootstrap percentile 95% CI for paired label classification metrics."""
    yt = np.asarray(list(y_true), dtype=int)
    yp = np.asarray(list(y_pred), dtype=int)
    n = yt.size
    point = float(metric_fn(yt, yp))
    rng = np.random.default_rng(seed)
    boot_vals: List[float] = []
    for _ in range(n_resamples):
        idx = rng.integers(0, n, size=n)
        boot_vals.append(float(metric_fn(yt[idx], yp[idx])))
    ci_low = float(np.quantile(boot_vals, 0.025))
    ci_high = float(np.quantile(boot_vals, 0.975))
    return {
        "value": round(point, 4),
        "ci_lower": round(ci_low, 4),
        "ci_upper": round(ci_high, 4),
        "n": int(n),
        "n_resamples": int(n_resamples),
    }


def compute_calibration_metrics(
    y_true_faithful: Sequence[int],
    pred_probs_faithful: Sequence[float],
    n_bins: int = 5,
) -> Dict[str, Any]:
    """Compute Brier score, Expected Calibration Error (ECE), and per-bin reliability."""
    y = np.asarray(list(y_true_faithful), dtype=float)
    p = np.clip(np.asarray(list(pred_probs_faithful), dtype=float), 0.0, 1.0)
    n = y.size

    brier = float(np.mean((p - y) ** 2))
    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins: List[Dict[str, Any]] = []
    ece = 0.0

    for i in range(n_bins):
        lo, hi = float(bin_edges[i]), float(bin_edges[i + 1])
        if i == n_bins - 1:
            mask = (p >= lo) & (p <= hi)
        else:
            mask = (p >= lo) & (p < hi)
        count = int(np.sum(mask))
        if count == 0:
            bins.append(
                {
                    "bin": f"[{lo:.1f}, {hi:.1f}{']' if i == n_bins - 1 else ')'}",
                    "count": 0,
                    "mean_pred": None,
                    "empirical_faithful_rate": None,
                    "abs_gap": None,
                }
            )
            continue
        mean_pred = float(np.mean(p[mask]))
        emp_rate = float(np.mean(y[mask]))
        gap = abs(mean_pred - emp_rate)
        ece += (count / n) * gap
        bins.append(
            {
                "bin": f"[{lo:.1f}, {hi:.1f}{']' if i == n_bins - 1 else ')'}",
                "count": count,
                "mean_pred": round(mean_pred, 4),
                "empirical_faithful_rate": round(emp_rate, 4),
                "abs_gap": round(gap, 4),
            }
        )

    return {
        "ece": round(float(ece), 4),
        "brier_score": round(brier, 4),
        "n_bins": n_bins,
        "reliability_bins": bins,
    }


def evaluate_predictions_against_human(
    rows: List[Dict[str, str]],
    predictions: List[Dict[str, Any]],
    seed: int = DEFAULT_SEED,
) -> Dict[str, Any]:
    """Compute kappa, accuracy, precision, recall, F1, calibration, and failure slices."""
    y_true_faithful = [1 if r["human_label"] == "faithful" else 0 for r in rows]
    y_pred_faithful = [1 if p["verdict"] == "faithful" else 0 for p in predictions]
    y_true_unfaithful = [1 - v for v in y_true_faithful]
    y_pred_unfaithful = [1 - v for v in y_pred_faithful]
    pred_scores = [float(p["faithfulness_score"]) for p in predictions]

    def _kappa(yt: np.ndarray, yp: np.ndarray) -> float:
        # Handle degenerate constant bootstrap resamples cleanly
        if np.unique(yt).size == 1 and np.unique(yp).size == 1 and yt[0] == yp[0]:
            return 1.0
        val = cohen_kappa_score(yt, yp)
        return 0.0 if np.isnan(val) else float(val)

    def _prec_unfaithful(yt: np.ndarray, yp: np.ndarray) -> float:
        p, _, _, _ = precision_recall_fscore_support(yt, yp, pos_label=1, average="binary", zero_division=0)
        return float(p)

    def _rec_unfaithful(yt: np.ndarray, yp: np.ndarray) -> float:
        _, r, _, _ = precision_recall_fscore_support(yt, yp, pos_label=1, average="binary", zero_division=0)
        return float(r)

    def _f1_unfaithful(yt: np.ndarray, yp: np.ndarray) -> float:
        _, _, f1, _ = precision_recall_fscore_support(yt, yp, pos_label=1, average="binary", zero_division=0)
        return float(f1)

    p_f, r_f, f1_f, _ = precision_recall_fscore_support(
        y_true_faithful, y_pred_faithful, pos_label=1, average="binary", zero_division=0
    )

    tp_u = sum(1 for yt, yp in zip(y_true_unfaithful, y_pred_unfaithful) if yt == 1 and yp == 1)
    fp_u = sum(1 for yt, yp in zip(y_true_unfaithful, y_pred_unfaithful) if yt == 0 and yp == 1)
    tn_u = sum(1 for yt, yp in zip(y_true_unfaithful, y_pred_unfaithful) if yt == 0 and yp == 0)
    fn_u = sum(1 for yt, yp in zip(y_true_unfaithful, y_pred_unfaithful) if yt == 1 and yp == 0)

    calibration = compute_calibration_metrics(y_true_faithful, pred_scores, n_bins=5)

    # Failure slices by source_dataset and context length
    by_dataset: Dict[str, Dict[str, Any]] = {}
    for ds_name in sorted({r["source_dataset"] for r in rows}):
        sub_idx = [i for i, r in enumerate(rows) if r["source_dataset"] == ds_name]
        sub_yt = [y_true_unfaithful[i] for i in sub_idx]
        sub_yp = [y_pred_unfaithful[i] for i in sub_idx]
        sub_p, sub_r, sub_f1, _ = precision_recall_fscore_support(
            sub_yt, sub_yp, pos_label=1, average="binary", zero_division=0
        )
        by_dataset[ds_name] = {
            "n": len(sub_idx),
            "human_unfaithful_rate": round(sum(sub_yt) / len(sub_idx), 4),
            "accuracy": round(float(accuracy_score(sub_yt, sub_yp)), 4),
            "cohens_kappa": round(_kappa(np.array(sub_yt), np.array(sub_yp)), 4),
            "precision_unfaithful": round(float(sub_p), 4),
            "recall_unfaithful": round(float(sub_r), 4),
            "f1_unfaithful": round(float(sub_f1), 4),
        }

    ctx_lengths = [len(r.get("context", "")) for r in rows]
    q33, q66 = float(np.quantile(ctx_lengths, 0.33)), float(np.quantile(ctx_lengths, 0.66))
    by_context_len: Dict[str, Dict[str, Any]] = {}
    for bucket_name, lo, hi in [
        (f"short (<={int(q33)} chars)", -1, q33),
        (f"medium ({int(q33)+1}-{int(q66)} chars)", q33, q66),
        (f"long (>{int(q66)} chars)", q66, float("inf")),
    ]:
        sub_idx = [i for i, ln in enumerate(ctx_lengths) if lo < ln <= hi]
        if not sub_idx:
            continue
        sub_yt = [y_true_unfaithful[i] for i in sub_idx]
        sub_yp = [y_pred_unfaithful[i] for i in sub_idx]
        by_context_len[bucket_name] = {
            "n": len(sub_idx),
            "accuracy": round(float(accuracy_score(sub_yt, sub_yp)), 4),
            "missed_unfaithful_fn": sum(1 for yt, yp in zip(sub_yt, sub_yp) if yt == 1 and yp == 0),
            "false_alarm_fp": sum(1 for yt, yp in zip(sub_yt, sub_yp) if yt == 0 and yp == 1),
        }

    # Collect concrete error examples (highest-confidence mistakes first)
    false_negatives: List[Dict[str, Any]] = []  # human=unfaithful, judge=faithful (missed hallucination)
    false_positives: List[Dict[str, Any]] = []  # human=faithful, judge=unfaithful (false alarm)
    for r, p in zip(rows, predictions):
        if r["human_label"] == "unfaithful" and p["verdict"] == "faithful":
            false_negatives.append(
                {
                    "sample_id": r["sample_id"],
                    "source_dataset": r["source_dataset"],
                    "question": r["question"],
                    "response": r["response"][:240],
                    "judge_score": p["faithfulness_score"],
                    "judge_reason": p.get("reason", ""),
                }
            )
        elif r["human_label"] == "faithful" and p["verdict"] == "unfaithful":
            false_positives.append(
                {
                    "sample_id": r["sample_id"],
                    "source_dataset": r["source_dataset"],
                    "question": r["question"],
                    "response": r["response"][:240],
                    "judge_score": p["faithfulness_score"],
                    "judge_reason": p.get("reason", ""),
                }
            )

    false_negatives.sort(key=lambda x: -x["judge_score"])
    false_positives.sort(key=lambda x: x["judge_score"])
    parse_failures = sum(1 for p in predictions if not p.get("parse_success", True))
    latencies = [float(p.get("latency_ms", 0.0)) for p in predictions]

    return {
        "n_samples": len(rows),
        "human_faithful_count": sum(y_true_faithful),
        "human_unfaithful_count": sum(y_true_unfaithful),
        "parse_failures": parse_failures,
        "cohens_kappa": bootstrap_metric_ci(y_true_unfaithful, y_pred_unfaithful, _kappa, seed=seed),
        "accuracy": bootstrap_metric_ci(
            y_true_unfaithful, y_pred_unfaithful, lambda yt, yp: accuracy_score(yt, yp), seed=seed
        ),
        "unfaithful_positive_class": {
            "precision": bootstrap_metric_ci(y_true_unfaithful, y_pred_unfaithful, _prec_unfaithful, seed=seed),
            "recall": bootstrap_metric_ci(y_true_unfaithful, y_pred_unfaithful, _rec_unfaithful, seed=seed),
            "f1": bootstrap_metric_ci(y_true_unfaithful, y_pred_unfaithful, _f1_unfaithful, seed=seed),
            "confusion_matrix": {"tp": tp_u, "fp": fp_u, "tn": tn_u, "fn": fn_u},
        },
        "faithful_positive_class": {
            "precision": round(float(p_f), 4),
            "recall": round(float(r_f), 4),
            "f1": round(float(f1_f), 4),
        },
        "calibration": calibration,
        "latency_ms": bootstrap_ci(latencies, n_resamples=1000, seed=seed) if latencies else None,
        "slices": {
            "by_source_dataset": by_dataset,
            "by_context_length": by_context_len,
        },
        "failure_examples": {
            "missed_hallucinations_fn": false_negatives[:5],
            "false_alarms_fp": false_positives[:5],
        },
    }


def run_judge_for_model(
    rows: List[Dict[str, str]],
    model_name: str,
    cache_path: Path,
    use_cache: bool = True,
    seed: int = DEFAULT_SEED,
) -> List[Dict[str, Any]]:
    """Run FaithfulnessJudge over all rows, caching per-row results to JSONL."""
    cached_by_id: Dict[str, Dict[str, Any]] = {}
    if use_cache and cache_path.exists():
        with open(cache_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    cached_by_id[rec["sample_id"]] = rec

    judge = FaithfulnessJudge(model_name=model_name, seed=seed)
    results: List[Dict[str, Any]] = []
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    for idx, row in enumerate(rows, start=1):
        sid = row["sample_id"]
        if sid in cached_by_id:
            results.append(cached_by_id[sid])
            continue

        j_res: JudgeResult = judge.evaluate(
            question=row["question"],
            answer=row["response"],
            context=row["context"],
        )
        rec = {
            "sample_id": sid,
            **j_res.model_dump(),
        }
        results.append(rec)
        cached_by_id[sid] = rec
        with open(cache_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(
            f"[{model_name} {idx}/{len(rows)}] {sid} -> {j_res.verdict} "
            f"(score={j_res.faithfulness_score:.2f}, {j_res.latency_ms:.0f}ms)",
            flush=True,
        )

    return results


def run_cosine_baseline(rows: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Evaluate SENTINEL's legacy cosine-similarity FaithfulnessMetric on the same 100 samples."""
    metric = FaithfulnessMetric(use_llm_judge=False)
    preds: List[Dict[str, Any]] = []
    for row in rows:
        res = metric.evaluate(
            input_text=row["question"],
            output_text=row["response"],
            context=row["context"],
        )
        preds.append(
            {
                "sample_id": row["sample_id"],
                "model_name": "cosine_all-MiniLM-L6-v2",
                "faithful": res.passed,
                "verdict": "faithful" if res.passed else "unfaithful",
                "faithfulness_score": res.score,
                "confidence": res.confidence,
                "reason": res.reason,
                "latency_ms": 0.0,
                "parse_success": True,
            }
        )
    return preds


def render_calibration_report(summary: Dict[str, Any]) -> str:
    """Render a detailed Markdown calibration and failure-analysis report."""
    lines = [
        "# SENTINEL LLM-as-a-Judge Validation & Calibration Report",
        "",
        f"- **Human-labeled sample size**: `n = {summary['n_samples']}` "
        f"(`{summary['human_faithful_count']}` faithful, `{summary['human_unfaithful_count']}` unfaithful)",
        f"- **Bootstrap resamples**: `{summary['bootstrap_resamples']}` (`seed = {summary['seed']}`)",
        "",
        "## 1. Agreement Against Human Labels (Positive Class = `unfaithful`)",
        "",
        "| Judge Model | Cohen's kappa (95% CI) | Accuracy (95% CI) | Precision | Recall | F1 | ECE | Brier |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for model_name, m in summary["models"].items():
        k = m["cohens_kappa"]
        acc = m["accuracy"]
        pos = m["unfaithful_positive_class"]
        cal = m["calibration"]
        lines.append(
            f"| `{model_name}` | {k['value']:.3f} [{k['ci_lower']:.3f}, {k['ci_upper']:.3f}] | "
            f"{acc['value']*100:.1f}% [{acc['ci_lower']*100:.1f}%, {acc['ci_upper']*100:.1f}%] | "
            f"{pos['precision']['value']:.3f} | {pos['recall']['value']:.3f} | "
            f"{pos['f1']['value']:.3f} | {cal['ece']:.3f} | {cal['brier_score']:.3f} |"
        )

    for model_name, m in summary["models"].items():
        lines.extend(
            [
                "",
                f"## 2. Calibration & Failure Breakdown: `{model_name}`",
                "",
                f"- **Confusion Matrix (`unfaithful` = positive)**: "
                f"TP={m['unfaithful_positive_class']['confusion_matrix']['tp']}, "
                f"FP={m['unfaithful_positive_class']['confusion_matrix']['fp']}, "
                f"TN={m['unfaithful_positive_class']['confusion_matrix']['tn']}, "
                f"FN={m['unfaithful_positive_class']['confusion_matrix']['fn']} "
                f"(parse failures: `{m['parse_failures']}`)",
                "",
                "### Reliability Bins (`faithfulness_score` vs. empirical human faithful rate)",
                "",
                "| Score Bin | Count | Mean Predicted Score | Empirical Faithful Rate | |Gap| |",
                "| :--- | :---: | :---: | :---: | :---: |",
            ]
        )
        for b in m["calibration"]["reliability_bins"]:
            mp = f"{b['mean_pred']:.3f}" if b["mean_pred"] is not None else "—"
            er = f"{b['empirical_faithful_rate']:.3f}" if b["empirical_faithful_rate"] is not None else "—"
            gp = f"{b['abs_gap']:.3f}" if b["abs_gap"] is not None else "—"
            lines.append(f"| {b['bin']} | {b['count']} | {mp} | {er} | {gp} |")

        lines.extend(["", "### Performance by Source Dataset", ""])
        lines.append("| Dataset | n | Human Unfaithful Rate | Accuracy | Kappa | Precision | Recall |")
        lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: |")
        for ds_name, ds_stats in m["slices"]["by_source_dataset"].items():
            lines.append(
                f"| `{ds_name}` | {ds_stats['n']} | {ds_stats['human_unfaithful_rate']*100:.1f}% | "
                f"{ds_stats['accuracy']*100:.1f}% | {ds_stats['cohens_kappa']:.3f} | "
                f"{ds_stats['precision_unfaithful']:.3f} | {ds_stats['recall_unfaithful']:.3f} |"
            )

        lines.extend(["", "### Performance by Context Length", ""])
        lines.append("| Context Bucket | n | Accuracy | Missed Hallucinations (FN) | False Alarms (FP) |")
        lines.append("| :--- | :---: | :---: | :---: | :---: |")
        for bname, bstats in m["slices"]["by_context_length"].items():
            lines.append(
                f"| {bname} | {bstats['n']} | {bstats['accuracy']*100:.1f}% | "
                f"{bstats['missed_unfaithful_fn']} | {bstats['false_alarm_fp']} |"
            )

        lines.extend(["", "### Top Overconfident Failure Examples", ""])
        fn_list = m["failure_examples"]["missed_hallucinations_fn"]
        fp_list = m["failure_examples"]["false_alarms_fp"]
        if fn_list:
            lines.append("**Missed Hallucinations (Human = `unfaithful`, Judge = `faithful`):**")
            for ex in fn_list:
                lines.append(
                    f"- `{ex['sample_id']}` ({ex['source_dataset']}, score={ex['judge_score']:.2f}): "
                    f"Q: *{ex['question']}* | Judge reason: {ex['judge_reason']}"
                )
        if fp_list:
            lines.append("")
            lines.append("**False Alarms (Human = `faithful`, Judge = `unfaithful`):**")
            for ex in fp_list:
                lines.append(
                    f"- `{ex['sample_id']}` ({ex['source_dataset']}, score={ex['judge_score']:.2f}): "
                    f"Q: *{ex['question']}* | Judge reason: {ex['judge_reason']}"
                )

    return "\n".join(lines) + "\n"


def validate_judges(
    csv_path: Path,
    models: List[str],
    output_dir: Path = PROJECT_ROOT / "results" / "judge_validation",
    seed: int = DEFAULT_SEED,
    use_cache: bool = True,
    include_cosine_baseline: bool = True,
) -> Dict[str, Any]:
    """Run all specified judge models against human labels and export JSON + Markdown report."""
    rows = load_human_labeled_csv(csv_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    model_reports: Dict[str, Any] = {}
    for model_name in models:
        cache_path = output_dir / f"predictions_{_safe_model_slug(model_name)}.jsonl"
        preds = run_judge_for_model(
            rows=rows,
            model_name=model_name,
            cache_path=cache_path,
            use_cache=use_cache,
            seed=seed,
        )
        model_reports[model_name] = evaluate_predictions_against_human(rows, preds, seed=seed)

    if include_cosine_baseline:
        cos_preds = run_cosine_baseline(rows)
        model_reports["sentinel_legacy_cosine"] = evaluate_predictions_against_human(
            rows, cos_preds, seed=seed
        )

    summary = {
        "csv_path": str(csv_path.relative_to(PROJECT_ROOT)).replace("\\", "/")
        if csv_path.is_relative_to(PROJECT_ROOT)
        else str(csv_path),
        "n_samples": len(rows),
        "human_faithful_count": sum(1 for r in rows if r["human_label"] == "faithful"),
        "human_unfaithful_count": sum(1 for r in rows if r["human_label"] == "unfaithful"),
        "seed": seed,
        "bootstrap_resamples": 1000,
        "models": model_reports,
    }

    json_path = output_dir / "judge_validation_results.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    report_md = render_calibration_report(summary)
    report_path = output_dir / "calibration_report.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report_md)

    return summary


def load_halueval_ground_truth_rows(
    csv_path: Path,
    metadata_path: Path,
) -> List[Dict[str, str]]:
    """
    Load the subset of rows from the exported CSV that have published HaluEval
    ground-truth labels in companion metadata (used only when human_label is blank).
    """
    raw_rows = load_raw_csv_rows(csv_path)
    meta_by_id: Dict[str, Dict[str, Any]] = {}
    with open(metadata_path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rec = json.loads(line)
                meta_by_id[rec["sample_id"]] = rec

    gt_rows: List[Dict[str, str]] = []
    for row in raw_rows:
        meta = meta_by_id.get(row["sample_id"], {})
        gt = meta.get("ground_truth_faithful")
        if gt is None:
            continue
        row_copy = dict(row)
        row_copy["human_label"] = "faithful" if bool(gt) else "unfaithful"
        gt_rows.append(row_copy)

    if not gt_rows:
        raise ValueError(f"No rows with ground_truth_faithful found in {metadata_path}")
    return gt_rows


def validate_judges_against_halueval_gt(
    csv_path: Path,
    metadata_path: Path,
    models: List[str],
    output_dir: Path = PROJECT_ROOT / "results" / "judge_validation",
    seed: int = DEFAULT_SEED,
    use_cache: bool = True,
    include_cosine_baseline: bool = True,
) -> Dict[str, Any]:
    """
    Validate judge models against published HaluEval ground-truth labels (`n=50` subset)
    when human labels have not yet been entered into the CSV.
    """
    rows = load_halueval_ground_truth_rows(csv_path, metadata_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    model_reports: Dict[str, Any] = {}
    for model_name in models:
        cache_path = output_dir / f"predictions_{_safe_model_slug(model_name)}.jsonl"
        preds = run_judge_for_model(
            rows=rows,
            model_name=model_name,
            cache_path=cache_path,
            use_cache=use_cache,
            seed=seed,
        )
        model_reports[model_name] = evaluate_predictions_against_human(rows, preds, seed=seed)

    if include_cosine_baseline:
        cos_preds = run_cosine_baseline(rows)
        model_reports["sentinel_legacy_cosine"] = evaluate_predictions_against_human(
            rows, cos_preds, seed=seed
        )

    summary = {
        "label_source": "halueval_published_ground_truth (human_labeling_100.csv not yet hand-labeled; reduced to n=50 HaluEval subset)",
        "csv_path": str(csv_path.relative_to(PROJECT_ROOT)).replace("\\", "/")
        if csv_path.is_relative_to(PROJECT_ROOT)
        else str(csv_path),
        "n_samples": len(rows),
        "human_faithful_count": sum(1 for r in rows if r["human_label"] == "faithful"),
        "human_unfaithful_count": sum(1 for r in rows if r["human_label"] == "unfaithful"),
        "seed": seed,
        "bootstrap_resamples": 1000,
        "models": model_reports,
    }

    json_path = output_dir / "judge_validation_results.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    report_md = render_calibration_report(summary)
    if "label_source" in summary:
        report_md = (
            f"> **Label Source Notice**: `{summary['label_source']}`\n\n"
            + report_md
        )
    report_path = output_dir / "calibration_report.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report_md)

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate SENTINEL LLM-as-a-Judge against hand-labeled CSV."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=PROJECT_ROOT / "results" / "judge_validation" / "human_labeling_100.csv",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        default=["llama3.2:1b", "mistral:latest"],
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "results" / "judge_validation",
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument(
        "--precompute",
        action="store_true",
        help="Run and cache judge predictions without requiring human_label yet.",
    )
    parser.add_argument(
        "--use-halueval-ground-truth",
        action="store_true",
        help="Evaluate against published HaluEval ground_truth_faithful labels (n=50 subset) when human_label is blank.",
    )
    parser.add_argument(
        "--metadata",
        type=Path,
        default=PROJECT_ROOT / "results" / "judge_validation" / "labeling_sample_100_metadata.jsonl",
    )
    args = parser.parse_args()

    if args.precompute:
        outputs = precompute_judge_predictions(
            csv_path=args.csv,
            models=args.models,
            output_dir=args.output_dir,
            seed=args.seed,
            use_cache=not args.no_cache,
        )
        print(json.dumps({k: str(v) for k, v in outputs.items()}, indent=2))
        return

    if args.use_halueval_ground_truth:
        summary = validate_judges_against_halueval_gt(
            csv_path=args.csv,
            metadata_path=args.metadata,
            models=args.models,
            output_dir=args.output_dir,
            seed=args.seed,
            use_cache=not args.no_cache,
        )
        print(json.dumps(summary, indent=2))
        return

    try:
        summary = validate_judges(
            csv_path=args.csv,
            models=args.models,
            output_dir=args.output_dir,
            seed=args.seed,
            use_cache=not args.no_cache,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
