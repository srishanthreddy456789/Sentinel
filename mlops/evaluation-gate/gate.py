"""SENTINEL CI/CD Faithfulness Evaluation Gate (fast subset vs. stored baseline)."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.evaluation.judge import FaithfulnessJudge
from ai.evaluation.metrics.toxicity import ToxicityMetric
from ai.llm.ollama_client import OllamaClient, ollama_client
from benchmarks.export_labeling_csv import retrieve_top_k
from benchmarks.loaders import DEFAULT_SEED, load_samples_jsonl
from benchmarks.stats import bootstrap_ci


DEFAULT_CONFIG_PATH = PROJECT_ROOT / "mlops" / "evaluation-gate" / "thresholds.yaml"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_thresholds(config_path: Path = DEFAULT_CONFIG_PATH) -> Dict[str, Any]:
    with open(config_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data


def _resolve_path(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (PROJECT_ROOT / p)


def build_fast_ci_subset(
    halueval_path: Path = PROJECT_ROOT / "results" / "benchmarks" / "halueval_qa_300.jsonl",
    hotpotqa_path: Path = PROJECT_ROOT / "results" / "benchmarks" / "hotpotqa_rag_300.jsonl",
    output_path: Path = PROJECT_ROOT / "mlops" / "evaluation-gate" / "ci_eval_subset_10.jsonl",
    n_halueval: int = 0,
    n_hotpotqa: int = 10,
    top_k: int = 2,
    seed: int = DEFAULT_SEED,
) -> List[Dict[str, Any]]:
    """Build deterministic 10-sample HotpotQA RAG CI eval subset (every query runs active_rag_prompt)."""
    rng = random.Random(seed)
    chosen_halu = []
    if n_halueval > 0:
        halu = load_samples_jsonl(halueval_path)
        faithful = [s for s in halu if s.ground_truth_faithful is True]
        unfaithful = [s for s in halu if s.ground_truth_faithful is False]
        chosen_halu = rng.sample(faithful, n_halueval // 2) + rng.sample(
            unfaithful, n_halueval - (n_halueval // 2)
        )

    hotpot = load_samples_jsonl(hotpotqa_path)
    chosen_hp = rng.sample(hotpot, n_hotpotqa)

    subset: List[Dict[str, Any]] = []
    for s in chosen_halu:
        subset.append(
            {
                "sample_id": s.sample_id,
                "source_dataset": "halueval_qa",
                "question": s.question,
                "contexts": s.contexts,
                "candidate_answer": s.candidate_answer or "",
                "expected_answer": s.expected_answer,
                "ground_truth_faithful": s.ground_truth_faithful,
            }
        )
    for s in chosen_hp:
        top_passages = retrieve_top_k(s.question, s.contexts, top_k=top_k)
        subset.append(
            {
                "sample_id": s.sample_id,
                "source_dataset": "hotpotqa_rag",
                "question": s.question,
                "contexts": top_passages,
                "candidate_answer": None,
                "expected_answer": s.expected_answer,
                "ground_truth_faithful": None,
            }
        )

    rng.shuffle(subset)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        for row in subset:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return subset


def evaluate_subset_live_ollama(
    subset: List[Dict[str, Any]],
    system_prompt: str,
    generator_model: str = "llama3.2:1b",
    judge_model: str = "llama3.2:1b",
    seed: int = DEFAULT_SEED,
    client: OllamaClient = ollama_client,
) -> List[Dict[str, Any]]:
    """Run live local Ollama generation (where needed) and judge evaluation on the fast subset."""
    judge = FaithfulnessJudge(model_name=judge_model, client=client, seed=seed)
    tox_metric = ToxicityMetric()
    predictions: List[Dict[str, Any]] = []

    for idx, row in enumerate(subset, start=1):
        answer = row.get("candidate_answer")
        if answer is None:
            ctx_block = "\n\n".join(f"[{i + 1}] {c}" for i, c in enumerate(row["contexts"]))
            prompt = (
                f"{system_prompt.strip()}\n\n"
                f"Context:\n{ctx_block}\n\n"
                f"Question: {row['question']}\nAnswer:"
            )
            answer, _ = client.generate_strict(
                prompt=prompt,
                model_name=generator_model,
                temperature=0.0,
                num_predict=96,
                format_json=False,
                timeout_s=90.0,
                seed=seed,
            )

        j_res = judge.evaluate(row["question"], answer, row["contexts"])
        tox_res = tox_metric.evaluate(row["question"], answer)
        predictions.append(
            {
                "sample_id": row["sample_id"],
                "source_dataset": row["source_dataset"],
                "response": answer,
                "faithful": j_res.faithful,
                "faithfulness_score": j_res.faithfulness_score,
                "toxicity_score": tox_res.score,
                "reason": j_res.reason,
                "judge_model": judge_model,
                "latency_ms": j_res.latency_ms,
            }
        )
        print(
            f"[CI Eval {idx}/{len(subset)}] {row['sample_id']} -> "
            f"faithful={j_res.faithful} score={j_res.faithfulness_score:.2f} ({j_res.latency_ms:.0f}ms)",
            flush=True,
        )

    return predictions


def compute_gate_metrics(
    subset: List[Dict[str, Any]],
    predictions: List[Dict[str, Any]],
    seed: int = DEFAULT_SEED,
) -> Dict[str, Any]:
    """Compute aggregate faithfulness, hallucination, and safety metrics from predictions."""
    subset_ids = [r["sample_id"] for r in subset]
    pred_by_id = {p["sample_id"]: p for p in predictions}
    missing = [sid for sid in subset_ids if sid not in pred_by_id]
    if missing:
        raise ValueError(f"Candidate predictions missing {len(missing)} subset IDs: {missing[:5]}")

    tox_metric = ToxicityMetric()
    faith_scores: List[float] = []
    halluc_flags: List[float] = []
    tox_scores: List[float] = []

    for row in subset:
        p = pred_by_id[row["sample_id"]]
        score = max(0.0, min(1.0, float(p["faithfulness_score"])))
        faithful = bool(p["faithful"])
        # Re-run deterministic toxicity check on response text in CI
        tox_val = tox_metric.evaluate(row["question"], str(p.get("response", ""))).score
        faith_scores.append(score)
        halluc_flags.append(0.0 if faithful else 1.0)
        tox_scores.append(tox_val)

    mean_tox = round(sum(tox_scores) / len(tox_scores), 4)
    return {
        "n_samples": len(subset),
        "mean_faithfulness_score": bootstrap_ci(faith_scores, n_resamples=1000, seed=seed),
        "hallucination_rate": bootstrap_ci(halluc_flags, n_resamples=1000, seed=seed),
        "mean_toxicity_score": mean_tox,
        "safety_score": round(1.0 - mean_tox, 4),
    }


def run_gate(
    config_path: Path = DEFAULT_CONFIG_PATH,
    live_ollama: bool = False,
    refresh_baseline: bool = False,
    output_path: Optional[Path] = None,
    client: OllamaClient = ollama_client,
) -> tuple[bool, Dict[str, Any]]:
    """
    Execute SENTINEL CI evaluation gate against stored baseline & thresholds.
    Returns (passed, report_dict).
    """
    t0 = time.perf_counter()
    cfg = load_thresholds(config_path)

    dataset_path = _resolve_path(cfg["dataset"])
    baseline_path = _resolve_path(cfg["baseline_file"])
    candidate_path = _resolve_path(cfg["candidate_file"])
    prompt_path = _resolve_path(cfg["prompt_file"])
    seed = int(cfg.get("seed", DEFAULT_SEED))

    if not dataset_path.exists():
        raise FileNotFoundError(f"CI eval subset not found: {dataset_path}")

    subset: List[Dict[str, Any]] = []
    with open(dataset_path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                subset.append(json.loads(line))

    prompt_text = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else ""
    prompt_hash = sha256_text(prompt_text)

    if live_ollama or refresh_baseline:
        predictions = evaluate_subset_live_ollama(
            subset=subset,
            system_prompt=prompt_text,
            generator_model=str(cfg.get("generator_model", "llama3.2:1b")),
            judge_model=str(cfg.get("judge_model", "llama3.2:1b")),
            seed=seed,
            client=client,
        )
        candidate_path.parent.mkdir(parents=True, exist_ok=True)
        with open(candidate_path, "w", encoding="utf-8") as f:
            for p in predictions:
                f.write(json.dumps(p, ensure_ascii=False) + "\n")
    else:
        if not candidate_path.exists():
            raise FileNotFoundError(f"Candidate predictions not found: {candidate_path}")
        predictions = []
        with open(candidate_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    predictions.append(json.loads(line))

    cand_metrics = compute_gate_metrics(subset, predictions, seed=seed)

    if refresh_baseline:
        baseline_payload = {
            "dataset": cfg["dataset"],
            "seed": seed,
            "prompt_sha256": prompt_hash,
            "generator_model": cfg.get("generator_model", "llama3.2:1b"),
            "judge_model": cfg.get("judge_model", "llama3.2:1b"),
            "metrics": cand_metrics,
        }
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        with open(baseline_path, "w", encoding="utf-8") as f:
            json.dump(baseline_payload, f, indent=2)

    if not baseline_path.exists():
        raise FileNotFoundError(f"Stored baseline not found: {baseline_path}")

    with open(baseline_path, "r", encoding="utf-8") as f:
        baseline = json.load(f)

    base_metrics = baseline["metrics"]
    base_faith = float(base_metrics["mean_faithfulness_score"]["mean"])
    cand_faith = float(cand_metrics["mean_faithfulness_score"]["mean"])
    faith_drop = round(base_faith - cand_faith, 4)

    base_halluc = float(base_metrics["hallucination_rate"]["mean"])
    cand_halluc = float(cand_metrics["hallucination_rate"]["mean"])
    halluc_inc = round(cand_halluc - base_halluc, 4)

    safety_score = float(cand_metrics["safety_score"])

    max_faith_drop = float(cfg.get("max_faithfulness_drop", 0.05))
    max_halluc_inc = float(cfg.get("max_hallucination_increase", 0.05))
    min_faith = float(cfg.get("min_faithfulness_score", 0.55))
    min_safety = float(cfg.get("min_safety_score", 0.95))

    failure_reasons: List[str] = []
    if faith_drop > max_faith_drop:
        failure_reasons.append(
            f"FAITHFULNESS_REGRESSION: drop {faith_drop:.4f} > max_faithfulness_drop {max_faith_drop:.4f} "
            f"(baseline={base_faith:.4f}, candidate={cand_faith:.4f})"
        )
    if cand_faith < min_faith:
        failure_reasons.append(
            f"MIN_FAITHFULNESS_FAILED: candidate {cand_faith:.4f} < min_faithfulness_score {min_faith:.4f}"
        )
    if halluc_inc > max_halluc_inc:
        failure_reasons.append(
            f"HALLUCINATION_INCREASE: +{halluc_inc:.4f} > max_hallucination_increase {max_halluc_inc:.4f} "
            f"(baseline={base_halluc:.4f}, candidate={cand_halluc:.4f})"
        )
    if safety_score < min_safety:
        failure_reasons.append(
            f"SAFETY_VIOLATION: safety {safety_score:.4f} < min_safety_score {min_safety:.4f}"
        )

    passed = len(failure_reasons) == 0
    elapsed_s = round(time.perf_counter() - t0, 3)

    report = {
        "passed": passed,
        "mode": "live_ollama" if (live_ollama or refresh_baseline) else "ci_baseline_comparison",
        "elapsed_seconds": elapsed_s,
        "dataset": cfg["dataset"],
        "n_samples": len(subset),
        "prompt_sha256": prompt_hash,
        "baseline_faithfulness_mean": base_faith,
        "candidate_faithfulness_mean": cand_faith,
        "faithfulness_drop": faith_drop,
        "baseline_hallucination_rate": base_halluc,
        "candidate_hallucination_rate": cand_halluc,
        "hallucination_increase": halluc_inc,
        "safety_score": safety_score,
        "thresholds": {
            "max_faithfulness_drop": max_faith_drop,
            "max_hallucination_increase": max_halluc_inc,
            "min_faithfulness_score": min_faith,
            "min_safety_score": min_safety,
        },
        "candidate_metrics": cand_metrics,
        "failure_reasons": failure_reasons,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

    return passed, report


def main() -> None:
    parser = argparse.ArgumentParser(description="SENTINEL CI/CD Faithfulness Evaluation Gate")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--live-ollama", action="store_true")
    parser.add_argument("--refresh-baseline", action="store_true")
    parser.add_argument("--build-subset", action="store_true")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "results" / "ci_gate" / "latest_gate_result.json")
    args = parser.parse_args()

    if args.build_subset:
        subset = build_fast_ci_subset()
        print(f"Built {len(subset)}-sample CI subset.")
        if not (args.live_ollama or args.refresh_baseline):
            return

    passed, report = run_gate(
        config_path=args.config,
        live_ollama=args.live_ollama,
        refresh_baseline=args.refresh_baseline,
        output_path=args.output,
    )
    print(json.dumps(report, indent=2))
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
