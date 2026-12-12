"""4-configuration healing ablation study on HotpotQA RAG with 95% CIs and paired significance tests."""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
from scipy import stats

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.evaluation.judge import FaithfulnessJudge
from ai.healing.prompt_healer import PromptHealer
from ai.healing.rag_healer import RAGHealer
from ai.llm.ollama_client import OllamaClient, ollama_client
from benchmarks.export_labeling_csv import retrieve_top_k
from benchmarks.loaders import DEFAULT_SEED, load_samples_jsonl
from benchmarks.schema import BenchmarkSample
from benchmarks.stats import bootstrap_ci


BASELINE_SYSTEM_PROMPT = "Answer the question concisely using the provided context."
CONFIG_NAMES = ["no_healing", "prompt_healing_only", "rag_healing_only", "both"]


def generate_answer(
    system_prompt: str,
    question: str,
    passages: List[str],
    model_name: str,
    client: OllamaClient,
    seed: int = DEFAULT_SEED,
) -> tuple[str, float]:
    """Generate a single RAG response given system instructions and retrieved passages."""
    ctx_block = "\n\n".join(f"[{i + 1}] {p}" for i, p in enumerate(passages))
    full_prompt = (
        f"{system_prompt.strip()}\n\n"
        f"Context:\n{ctx_block}\n\n"
        f"Question: {question.strip()}\n"
        "Answer:"
    )
    return client.generate_strict(
        prompt=full_prompt,
        model_name=model_name,
        temperature=0.0,
        num_predict=128,
        format_json=False,
        timeout_s=120.0,
        seed=seed,
    )


def supporting_recall_at_k(retrieved: List[str], supporting: List[str]) -> float:
    if not supporting:
        return 1.0
    ret_set = set(retrieved)
    hits = sum(1 for s in supporting if s in ret_set)
    return round(hits / len(supporting), 4)


def paired_significance(
    baseline_vals: Sequence[float],
    candidate_vals: Sequence[float],
    n_resamples: int = 1000,
    seed: int = DEFAULT_SEED,
) -> Dict[str, Any]:
    """Compute paired mean difference, 95% bootstrap CI, and Wilcoxon signed-rank p-value."""
    a = np.asarray(list(baseline_vals), dtype=float)
    b = np.asarray(list(candidate_vals), dtype=float)
    if a.size != b.size or a.size == 0:
        raise ValueError("Paired arrays must have the same non-zero length.")

    diffs = b - a
    diff_ci = bootstrap_ci(diffs.tolist(), n_resamples=n_resamples, seed=seed)

    non_zero = diffs[diffs != 0.0]
    if non_zero.size == 0:
        wilcoxon_stat, wilcoxon_p = 0.0, 1.0
    else:
        res = stats.wilcoxon(a, b, zero_method="wilcox", alternative="two-sided")
        wilcoxon_stat = float(res.statistic)
        wilcoxon_p = float(res.pvalue)

    return {
        "n_paired": int(a.size),
        "n_nonzero_diffs": int(non_zero.size),
        "mean_diff": diff_ci["mean"],
        "diff_ci_lower": diff_ci["ci_lower"],
        "diff_ci_upper": diff_ci["ci_upper"],
        "wilcoxon_statistic": round(wilcoxon_stat, 4),
        "wilcoxon_p_value": round(wilcoxon_p, 6),
        "significant_at_0_05": bool(wilcoxon_p < 0.05),
    }


def mcnemar_test(
    baseline_faithful: Sequence[bool],
    candidate_faithful: Sequence[bool],
) -> Dict[str, Any]:
    """Exact binomial McNemar test on paired binary faithfulness outcomes."""
    b_only_faithful = sum(1 for b, c in zip(baseline_faithful, candidate_faithful) if b and not c)  # regressions
    c_only_faithful = sum(1 for b, c in zip(baseline_faithful, candidate_faithful) if not b and c)  # fixes
    n_discordant = b_only_faithful + c_only_faithful
    if n_discordant == 0:
        p_val = 1.0
    else:
        p_val = float(stats.binomtest(min(b_only_faithful, c_only_faithful), n=n_discordant, p=0.5).pvalue)
    return {
        "fixed_count": c_only_faithful,
        "worsened_count": b_only_faithful,
        "discordant_count": n_discordant,
        "exact_p_value": round(p_val, 6),
        "significant_at_0_05": bool(p_val < 0.05),
    }


def run_ablation(
    dataset_path: Path = PROJECT_ROOT / "results" / "benchmarks" / "hotpotqa_rag_300.jsonl",
    n_samples: int = 30,
    seed: int = DEFAULT_SEED,
    top_k: int = 2,
    generator_model: str = "llama3.2:1b",
    monitor_model: str = "llama3.2:1b",
    eval_judge_model: str = "mistral:latest",
    output_dir: Path = PROJECT_ROOT / "results" / "ablation",
    use_cache: bool = True,
    client: OllamaClient = ollama_client,
) -> Dict[str, Any]:
    """Run all 4 healing configurations on the exact same n_samples HotpotQA RAG queries."""
    all_samples: List[BenchmarkSample] = load_samples_jsonl(dataset_path)
    rng = random.Random(seed)
    samples = rng.sample(all_samples, min(n_samples, len(all_samples)))

    output_dir.mkdir(parents=True, exist_ok=True)
    raw_cache_path = output_dir / "ablation_raw_runs.jsonl"

    cached_by_id: Dict[str, Dict[str, Any]] = {}
    if use_cache and raw_cache_path.exists():
        with open(raw_cache_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    cached_by_id[rec["sample_id"]] = rec

    monitor_judge = FaithfulnessJudge(model_name=monitor_model, client=client, seed=seed)
    eval_judge = FaithfulnessJudge(model_name=eval_judge_model, client=client, seed=seed)
    prompt_healer = PromptHealer(client=client, default_model=generator_model)
    rag_healer = RAGHealer(client=client, default_model=generator_model)

    records: List[Dict[str, Any]] = []
    for idx, sample in enumerate(samples, start=1):
        sid = sample.sample_id
        if sid in cached_by_id:
            records.append(cached_by_id[sid])
            continue

        # 1. Baseline retrieval & generation (no_healing)
        t_ret0 = time.perf_counter()
        base_passages = retrieve_top_k(sample.question, sample.contexts, top_k=top_k)
        ret_ms = (time.perf_counter() - t_ret0) * 1000.0
        base_answer, base_gen_ms = generate_answer(
            system_prompt=BASELINE_SYSTEM_PROMPT,
            question=sample.question,
            passages=base_passages,
            model_name=generator_model,
            client=client,
            seed=seed,
        )
        base_eval = eval_judge.evaluate(sample.question, base_answer, base_passages)
        base_recall = supporting_recall_at_k(base_passages, sample.supporting_contexts)

        # 2. Runtime monitor check (shared trigger signal for the 3 healing configs)
        mon_res = monitor_judge.evaluate(sample.question, base_answer, base_passages)
        triggered = not mon_res.faithful

        # Config A: no_healing
        cfg_no = {
            "answer": base_answer,
            "passages": base_passages,
            "prompt": BASELINE_SYSTEM_PROMPT,
            "triggered_healing": False,
            "extra_llm_calls": 0,
            "serving_latency_ms": round(ret_ms + base_gen_ms, 2),
            "supporting_recall": base_recall,
            "eval_faithful": base_eval.faithful,
            "eval_faithfulness_score": base_eval.faithfulness_score,
            "eval_reason": base_eval.reason,
        }

        if not triggered:
            # Healing not triggered -> reuse baseline answer and independent judge score,
            # while accounting for the runtime monitor call (+1 extra LLM call + monitor latency).
            base_with_mon_lat = round(ret_ms + base_gen_ms + mon_res.latency_ms, 2)
            cfg_prompt = {
                **cfg_no,
                "extra_llm_calls": 1,
                "serving_latency_ms": base_with_mon_lat,
            }
            cfg_rag = {
                **cfg_no,
                "extra_llm_calls": 1,
                "serving_latency_ms": base_with_mon_lat,
            }
            cfg_both = {
                **cfg_no,
                "extra_llm_calls": 1,
                "serving_latency_ms": base_with_mon_lat,
            }
        else:
            # Config B: prompt_healing_only
            t_ph0 = time.perf_counter()
            healed_prompt = prompt_healer.generate_healed_prompt_sync(
                original_prompt=BASELINE_SYSTEM_PROMPT,
                failing_input=sample.question,
                failing_output=base_answer,
                diagnosis_reason=mon_res.reason or "Runtime monitor flagged unfaithful claim.",
                model_name=generator_model,
                seed=seed,
                allow_fallback=False,
            )
            ph_gen_prompt_ms = (time.perf_counter() - t_ph0) * 1000.0
            ph_answer, ph_regen_ms = generate_answer(
                system_prompt=healed_prompt,
                question=sample.question,
                passages=base_passages,
                model_name=generator_model,
                client=client,
                seed=seed,
            )
            ph_eval = eval_judge.evaluate(sample.question, ph_answer, base_passages)
            cfg_prompt = {
                "answer": ph_answer,
                "passages": base_passages,
                "prompt": healed_prompt,
                "triggered_healing": True,
                "extra_llm_calls": 3,  # monitor + meta-prompt + regen
                "serving_latency_ms": round(
                    ret_ms + base_gen_ms + mon_res.latency_ms + ph_gen_prompt_ms + ph_regen_ms, 2
                ),
                "supporting_recall": base_recall,
                "eval_faithful": ph_eval.faithful,
                "eval_faithfulness_score": ph_eval.faithfulness_score,
                "eval_reason": ph_eval.reason,
            }

            # Config C: rag_healing_only
            t_rh0 = time.perf_counter()
            healed_passages, exp_queries, rag_llm_calls = rag_healer.heal_retrieval(
                query=sample.question,
                documents=sample.contexts,
                top_k=top_k,
                use_llm_expansion=True,
                model_name=generator_model,
                seed=seed,
            )
            rh_ms = (time.perf_counter() - t_rh0) * 1000.0
            rag_answer, rag_regen_ms = generate_answer(
                system_prompt=BASELINE_SYSTEM_PROMPT,
                question=sample.question,
                passages=healed_passages,
                model_name=generator_model,
                client=client,
                seed=seed,
            )
            rag_eval = eval_judge.evaluate(sample.question, rag_answer, healed_passages)
            cfg_rag = {
                "answer": rag_answer,
                "passages": healed_passages,
                "expanded_queries": exp_queries,
                "prompt": BASELINE_SYSTEM_PROMPT,
                "triggered_healing": True,
                "extra_llm_calls": 1 + rag_llm_calls + 1,  # monitor + query_exp + regen
                "serving_latency_ms": round(
                    ret_ms + base_gen_ms + mon_res.latency_ms + rh_ms + rag_regen_ms, 2
                ),
                "supporting_recall": supporting_recall_at_k(healed_passages, sample.supporting_contexts),
                "eval_faithful": rag_eval.faithful,
                "eval_faithfulness_score": rag_eval.faithfulness_score,
                "eval_reason": rag_eval.reason,
            }

            # Config D: both (RAG healing + Prompt healing)
            both_answer, both_regen_ms = generate_answer(
                system_prompt=healed_prompt,
                question=sample.question,
                passages=healed_passages,
                model_name=generator_model,
                client=client,
                seed=seed,
            )
            both_eval = eval_judge.evaluate(sample.question, both_answer, healed_passages)
            cfg_both = {
                "answer": both_answer,
                "passages": healed_passages,
                "expanded_queries": exp_queries,
                "prompt": healed_prompt,
                "triggered_healing": True,
                "extra_llm_calls": 1 + rag_llm_calls + 1 + 1,  # monitor + query_exp + meta-prompt + regen
                "serving_latency_ms": round(
                    ret_ms
                    + base_gen_ms
                    + mon_res.latency_ms
                    + ph_gen_prompt_ms
                    + rh_ms
                    + both_regen_ms,
                    2,
                ),
                "supporting_recall": supporting_recall_at_k(healed_passages, sample.supporting_contexts),
                "eval_faithful": both_eval.faithful,
                "eval_faithfulness_score": both_eval.faithfulness_score,
                "eval_reason": both_eval.reason,
            }

        row_rec = {
            "sample_id": sid,
            "question": sample.question,
            "expected_answer": sample.expected_answer,
            "monitor_triggered": triggered,
            "monitor_reason": mon_res.reason,
            "configs": {
                "no_healing": cfg_no,
                "prompt_healing_only": cfg_prompt,
                "rag_healing_only": cfg_rag,
                "both": cfg_both,
            },
        }
        records.append(row_rec)
        cached_by_id[sid] = row_rec
        with open(raw_cache_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row_rec, ensure_ascii=False) + "\n")
        print(
            f"[Ablation {idx}/{len(samples)}] {sid} triggered={triggered} | "
            f"faith(no={cfg_no['eval_faithfulness_score']:.2f}, p={cfg_prompt['eval_faithfulness_score']:.2f}, "
            f"r={cfg_rag['eval_faithfulness_score']:.2f}, both={cfg_both['eval_faithfulness_score']:.2f})",
            flush=True,
        )

    summary = summarize_ablation_records(
        records=records,
        n_samples=len(records),
        seed=seed,
        top_k=top_k,
        generator_model=generator_model,
        monitor_model=monitor_model,
        eval_judge_model=eval_judge_model,
    )

    with open(output_dir / "ablation_results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    with open(output_dir / "ablation_report.md", "w", encoding="utf-8") as f:
        f.write(render_ablation_report(summary))

    return summary


def summarize_ablation_records(
    records: List[Dict[str, Any]],
    n_samples: int,
    seed: int,
    top_k: int,
    generator_model: str,
    monitor_model: str,
    eval_judge_model: str,
) -> Dict[str, Any]:
    """Aggregate per-config 95% CIs, paired tests vs no_healing, and regression examples."""
    configs_summary: Dict[str, Any] = {}
    paired_vs_baseline: Dict[str, Any] = {}
    worsened_cases: Dict[str, List[Dict[str, Any]]] = {}

    base_scores = [float(r["configs"]["no_healing"]["eval_faithfulness_score"]) for r in records]
    base_faithful = [bool(r["configs"]["no_healing"]["eval_faithful"]) for r in records]
    base_halluc = [0.0 if b else 1.0 for b in base_faithful]
    base_lats = [float(r["configs"]["no_healing"]["serving_latency_ms"]) for r in records]

    for cfg in CONFIG_NAMES:
        scores = [float(r["configs"][cfg]["eval_faithfulness_score"]) for r in records]
        faithful_flags = [bool(r["configs"][cfg]["eval_faithful"]) for r in records]
        halluc_flags = [0.0 if f else 1.0 for f in faithful_flags]
        lats = [float(r["configs"][cfg]["serving_latency_ms"]) for r in records]
        extra_calls = [float(r["configs"][cfg]["extra_llm_calls"]) for r in records]
        recalls = [float(r["configs"][cfg]["supporting_recall"]) for r in records]
        trig_count = sum(1 for r in records if r["configs"][cfg]["triggered_healing"])

        configs_summary[cfg] = {
            "n_samples": len(records),
            "healing_triggered_count": trig_count,
            "faithfulness_score": bootstrap_ci(scores, n_resamples=1000, seed=seed),
            "faithful_rate": bootstrap_ci([1.0 if f else 0.0 for f in faithful_flags], n_resamples=1000, seed=seed),
            "hallucination_rate": bootstrap_ci(halluc_flags, n_resamples=1000, seed=seed),
            "supporting_recall_at_k": bootstrap_ci(recalls, n_resamples=1000, seed=seed),
            "serving_latency_ms": bootstrap_ci(lats, n_resamples=1000, seed=seed),
            "extra_llm_calls_per_query": bootstrap_ci(extra_calls, n_resamples=1000, seed=seed),
        }

        if cfg != "no_healing":
            paired_vs_baseline[cfg] = {
                "faithfulness_score": paired_significance(base_scores, scores, seed=seed),
                "hallucination_rate": paired_significance(base_halluc, halluc_flags, seed=seed),
                "serving_latency_ms": paired_significance(base_lats, lats, seed=seed),
                "mcnemar_faithfulness": mcnemar_test(base_faithful, faithful_flags),
            }

            worse: List[Dict[str, Any]] = []
            for r in records:
                b_rec = r["configs"]["no_healing"]
                c_rec = r["configs"][cfg]
                score_dropped = c_rec["eval_faithfulness_score"] < b_rec["eval_faithfulness_score"]
                flipped_unfaithful = b_rec["eval_faithful"] and not c_rec["eval_faithful"]
                if flipped_unfaithful or score_dropped:
                    worse.append(
                        {
                            "sample_id": r["sample_id"],
                            "question": r["question"],
                            "flipped_to_unfaithful": flipped_unfaithful,
                            "score_before": b_rec["eval_faithfulness_score"],
                            "score_after": c_rec["eval_faithfulness_score"],
                            "delta": round(c_rec["eval_faithfulness_score"] - b_rec["eval_faithfulness_score"], 4),
                            "baseline_answer": b_rec["answer"][:200],
                            "healed_answer": c_rec["answer"][:200],
                            "eval_reason_after": c_rec["eval_reason"],
                        }
                    )
            worse.sort(key=lambda x: x["delta"])
            worsened_cases[cfg] = worse

    return {
        "dataset": "hotpotqa_distractor_rag",
        "n_samples": n_samples,
        "seed": seed,
        "top_k": top_k,
        "generator_model": generator_model,
        "runtime_monitor_model": monitor_model,
        "independent_eval_judge_model": eval_judge_model,
        "bootstrap_resamples": 1000,
        "monitor_triggered_count": sum(1 for r in records if r["monitor_triggered"]),
        "configs": configs_summary,
        "paired_vs_no_healing": paired_vs_baseline,
        "worsened_cases": worsened_cases,
    }


def render_ablation_report(summary: Dict[str, Any]) -> str:
    lines = [
        "# SENTINEL Self-Healing Ablation Study",
        "",
        f"- **Dataset**: `{summary['dataset']}` (`n = {summary['n_samples']}`, `top_k = {summary['top_k']}`, `seed = {summary['seed']}`)",
        f"- **Models**: generator/healer=`{summary['generator_model']}`, runtime monitor=`{summary['runtime_monitor_model']}`, independent evaluator=`{summary['independent_eval_judge_model']}`",
        f"- **Healing Triggered**: `{summary['monitor_triggered_count']}/{summary['n_samples']}` queries flagged by runtime monitor",
        "",
        "## 1. Configuration Comparison (Mean and 95% Bootstrap CI, 1,000 resamples)",
        "",
        "| Config | Faithfulness Score (95% CI) | Hallucination Rate (95% CI) | Support Recall@2 | Serving Latency (ms) | Extra LLM Calls/Query |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for cfg in CONFIG_NAMES:
        m = summary["configs"][cfg]
        fs = m["faithfulness_score"]
        hr = m["hallucination_rate"]
        sr = m["supporting_recall_at_k"]
        lt = m["serving_latency_ms"]
        ec = m["extra_llm_calls_per_query"]
        lines.append(
            f"| `{cfg}` | {fs['mean']:.3f} [{fs['ci_lower']:.3f}, {fs['ci_upper']:.3f}] | "
            f"{hr['mean']*100:.1f}% [{hr['ci_lower']*100:.1f}%, {hr['ci_upper']*100:.1f}%] | "
            f"{sr['mean']:.3f} | {lt['mean']:.0f} [{lt['ci_lower']:.0f}, {lt['ci_upper']:.0f}] | "
            f"{ec['mean']:.2f} [{ec['ci_lower']:.2f}, {ec['ci_upper']:.2f}] |"
        )

    lines.extend(["", "## 2. Paired Significance Tests vs. `no_healing`", ""])
    lines.append(
        "| Config | Faithfulness Δ (95% CI) | Wilcoxon p (Faithfulness) | Hallucination Δ (95% CI) | Fixed / Worsened | McNemar p |"
    )
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: |")
    for cfg in ["prompt_healing_only", "rag_healing_only", "both"]:
        p = summary["paired_vs_no_healing"][cfg]
        fd = p["faithfulness_score"]
        hd = p["hallucination_rate"]
        mc = p["mcnemar_faithfulness"]
        lines.append(
            f"| `{cfg}` | {fd['mean_diff']:+.3f} [{fd['diff_ci_lower']:+.3f}, {fd['diff_ci_upper']:+.3f}] | "
            f"{fd['wilcoxon_p_value']:.4f} | "
            f"{hd['mean_diff']*100:+.1f}% [{hd['diff_ci_lower']*100:+.1f}%, {hd['diff_ci_upper']*100:+.1f}%] | "
            f"+{mc['fixed_count']} / -{mc['worsened_count']} | {mc['exact_p_value']:.4f} |"
        )

    lines.extend(["", "## 3. Cases Where Healing Made Results WORSE", ""])
    for cfg in ["prompt_healing_only", "rag_healing_only", "both"]:
        worse = summary["worsened_cases"][cfg]
        lines.append(f"### `{cfg}` ({len(worse)} worsened / score-regressed cases)")
        if not worse:
            lines.append("- None observed in this run.")
            continue
        for ex in worse[:5]:
            lines.append(
                f"- `{ex['sample_id']}` (score `{ex['score_before']:.2f}` -> `{ex['score_after']:.2f}`, "
                f"flipped_unfaithful=`{ex['flipped_to_unfaithful']}`): *{ex['question']}* | "
                f"Before: `{ex['baseline_answer']}` | After: `{ex['healed_answer']}` | "
                f"Judge: {ex['eval_reason_after']}"
            )
        lines.append("")

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 4-config SENTINEL healing ablation study.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=PROJECT_ROOT / "results" / "benchmarks" / "hotpotqa_rag_300.jsonl",
    )
    parser.add_argument("--n-samples", type=int, default=30)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--top-k", type=int, default=2)
    parser.add_argument("--generator-model", type=str, default="llama3.2:1b")
    parser.add_argument("--monitor-model", type=str, default="llama3.2:1b")
    parser.add_argument("--eval-judge-model", type=str, default="mistral:latest")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "results" / "ablation")
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()

    summary = run_ablation(
        dataset_path=args.dataset,
        n_samples=args.n_samples,
        seed=args.seed,
        top_k=args.top_k,
        generator_model=args.generator_model,
        monitor_model=args.monitor_model,
        eval_judge_model=args.eval_judge_model,
        output_dir=args.output_dir,
        use_cache=not args.no_cache,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
