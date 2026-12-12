"""Sample 100 responses (50 HaluEval QA + 50 local-Ollama HotpotQA RAG) and export CSV for human labeling."""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.evaluation.metrics.correctness import calculate_cosine_similarity
from ai.llm.ollama_client import OllamaClient, ollama_client
from benchmarks.loaders import DEFAULT_SEED, load_samples_jsonl
from benchmarks.schema import BenchmarkSample


def retrieve_top_k(query: str, passages: List[str], top_k: int = 3) -> List[str]:
    """Select top-k passages using SENTINEL's cosine similarity encoder."""
    if len(passages) <= top_k:
        return list(passages)
    scored = [(calculate_cosine_similarity(query, p), idx, p) for idx, p in enumerate(passages)]
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [item[2] for item in scored[:top_k]]


def generate_rag_response(
    question: str,
    retrieved_contexts: List[str],
    model_name: str = "llama3.2:1b",
    client: OllamaClient = ollama_client,
    seed: int = DEFAULT_SEED,
) -> tuple[str, float]:
    """Generate a concise RAG answer using local Ollama."""
    ctx_block = "\n\n".join(f"[{i + 1}] {p}" for i, p in enumerate(retrieved_contexts))
    prompt = (
        "Answer the question concisely using ONLY the provided context. "
        "If the context does not contain the answer, say 'Information not provided.'\n\n"
        f"Context:\n{ctx_block}\n\n"
        f"Question: {question}\n"
        "Answer:"
    )
    return client.generate_strict(
        prompt=prompt,
        model_name=model_name,
        temperature=0.0,
        num_predict=128,
        format_json=False,
        timeout_s=120.0,
        seed=seed,
    )


def build_labeling_sample(
    halueval_path: Path = PROJECT_ROOT / "results" / "benchmarks" / "halueval_qa_300.jsonl",
    hotpotqa_path: Path = PROJECT_ROOT / "results" / "benchmarks" / "hotpotqa_rag_300.jsonl",
    n_halueval: int = 50,
    n_hotpotqa: int = 50,
    seed: int = DEFAULT_SEED,
    top_k: int = 3,
    rag_generator_model: str = "llama3.2:1b",
    client: OllamaClient = ollama_client,
) -> List[Dict[str, Any]]:
    """Build a deterministic 100-item mixed sample for blind human faithfulness labeling."""
    rng = random.Random(seed)
    records: List[Dict[str, Any]] = []

    if n_halueval > 0:
        halu_samples: List[BenchmarkSample] = load_samples_jsonl(halueval_path)
        faithful = [s for s in halu_samples if s.ground_truth_faithful is True]
        unfaithful = [s for s in halu_samples if s.ground_truth_faithful is False]
        n_f = n_halueval // 2
        n_u = n_halueval - n_f
        chosen_halu = rng.sample(faithful, n_f) + rng.sample(unfaithful, n_u)
        for s in chosen_halu:
            ctx_str = "\n\n".join(s.contexts)
            records.append(
                {
                    "sample_id": s.sample_id,
                    "source_dataset": "halueval_qa",
                    "question": s.question,
                    "context": ctx_str,
                    "response": s.candidate_answer or "",
                    "expected_answer": s.expected_answer,
                    "ground_truth_faithful": s.ground_truth_faithful,
                    "generator_model": "HaluEval-dataset",
                    "generation_latency_ms": 0.0,
                    "num_context_passages": len(s.contexts),
                    "context_chars": len(ctx_str),
                }
            )

    if n_hotpotqa > 0:
        hotpot_samples: List[BenchmarkSample] = load_samples_jsonl(hotpotqa_path)
        chosen_hp = rng.sample(hotpot_samples, n_hotpotqa)
        for idx, s in enumerate(chosen_hp, start=1):
            retrieved = retrieve_top_k(s.question, s.contexts, top_k=top_k)
            ctx_str = "\n\n".join(retrieved)
            answer, lat_ms = generate_rag_response(
                question=s.question,
                retrieved_contexts=retrieved,
                model_name=rag_generator_model,
                client=client,
                seed=seed,
            )
            print(
                f"[HotpotQA RAG {idx}/{n_hotpotqa}] {s.sample_id} ({lat_ms:.0f}ms)",
                flush=True,
            )
            records.append(
                {
                    "sample_id": s.sample_id,
                    "source_dataset": "hotpotqa_rag",
                    "question": s.question,
                    "context": ctx_str,
                    "response": answer,
                    "expected_answer": s.expected_answer,
                    "ground_truth_faithful": None,
                    "generator_model": rag_generator_model,
                    "generation_latency_ms": lat_ms,
                    "num_context_passages": len(retrieved),
                    "context_chars": len(ctx_str),
                }
            )

    rng.shuffle(records)
    return records


def export_labeling_files(
    records: List[Dict[str, Any]],
    output_dir: Path = PROJECT_ROOT / "results" / "judge_validation",
) -> tuple[Path, Path]:
    """Write blind human-labeling CSV and companion metadata JSONL."""
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "human_labeling_100.csv"
    meta_path = output_dir / "labeling_sample_100_metadata.jsonl"

    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "sample_id",
                "source_dataset",
                "question",
                "context",
                "response",
                "human_label",
                "notes",
            ],
        )
        writer.writeheader()
        for rec in records:
            writer.writerow(
                {
                    "sample_id": rec["sample_id"],
                    "source_dataset": rec["source_dataset"],
                    "question": rec["question"],
                    "context": rec["context"],
                    "response": rec["response"],
                    "human_label": "",
                    "notes": "",
                }
            )

    with open(meta_path, "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return csv_path, meta_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sample 100 responses and export CSV for human faithfulness labeling."
    )
    parser.add_argument("--n-halueval", type=int, default=50)
    parser.add_argument("--n-hotpotqa", type=int, default=50)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--rag-model", type=str, default="llama3.2:1b")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "results" / "judge_validation",
    )
    args = parser.parse_args()

    records = build_labeling_sample(
        n_halueval=args.n_halueval,
        n_hotpotqa=args.n_hotpotqa,
        seed=args.seed,
        top_k=args.top_k,
        rag_generator_model=args.rag_model,
    )
    csv_path, meta_path = export_labeling_files(records, output_dir=args.output_dir)
    print(f"Exported {len(records)} samples for hand-labeling -> {csv_path}")
    print(f"Saved companion metadata -> {meta_path}")


if __name__ == "__main__":
    main()
