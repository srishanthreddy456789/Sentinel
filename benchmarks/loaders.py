"""Hugging Face dataset loaders for HaluEval (QA) and HotpotQA (RAG)."""

from __future__ import annotations

import json
import os
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from datasets import load_dataset

from benchmarks.schema import BenchmarkSample

DEFAULT_SEED = 42
DEFAULT_SAMPLE_SIZE = 300
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CACHE_DIR = PROJECT_ROOT / "data" / "benchmarks"


def _suppress_hf_symlink_warning() -> None:
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


def load_halueval_qa(
    n_samples: int = DEFAULT_SAMPLE_SIZE,
    seed: int = DEFAULT_SEED,
    stratified: bool = True,
) -> List[BenchmarkSample]:
    """
    Load HaluEval QA subset (`pminervini/HaluEval`, config `qa_samples`, split `data`).

    Each record is enriched with `expected_answer` (`right_answer`) from the `qa` config
    matched on `(question, knowledge)`. When `stratified=True`, samples equally from
    faithful (`hallucination == 'no'`) and unfaithful (`hallucination == 'yes'`) rows.
    """
    if n_samples < 1:
        raise ValueError("n_samples must be >= 1.")

    _suppress_hf_symlink_warning()
    ds_samples = load_dataset("pminervini/HaluEval", "qa_samples", split="data")
    ds_qa = load_dataset("pminervini/HaluEval", "qa", split="data")

    right_answer_lookup: Dict[tuple[str, str], str] = {
        (row["question"], row["knowledge"]): row["right_answer"]
        for row in ds_qa
    }

    all_rows: List[tuple[int, Dict[str, Any]]] = list(enumerate(ds_samples))
    if n_samples > len(all_rows):
        raise ValueError(
            f"Requested {n_samples} samples, but HaluEval qa_samples only has {len(all_rows)} rows."
        )

    rng = random.Random(seed)
    if stratified:
        faithful_rows = [
            item for item in all_rows if str(item[1]["hallucination"]).strip().lower() == "no"
        ]
        hallucinated_rows = [
            item for item in all_rows if str(item[1]["hallucination"]).strip().lower() == "yes"
        ]
        n_faithful = n_samples // 2
        n_hallucinated = n_samples - n_faithful
        chosen = rng.sample(faithful_rows, n_faithful) + rng.sample(
            hallucinated_rows, n_hallucinated
        )
        rng.shuffle(chosen)
    else:
        chosen = rng.sample(all_rows, n_samples)

    samples: List[BenchmarkSample] = []
    for orig_idx, row in chosen:
        question = str(row["question"])
        knowledge = str(row["knowledge"])
        answer = str(row["answer"])
        hall_label = str(row["hallucination"]).strip().lower()
        is_faithful = hall_label == "no"
        expected = right_answer_lookup.get((question, knowledge))

        samples.append(
            BenchmarkSample(
                sample_id=f"halueval-qa-{orig_idx:05d}",
                dataset="halueval_qa",
                question=question,
                contexts=[knowledge],
                supporting_contexts=[knowledge],
                expected_answer=expected,
                candidate_answer=answer,
                ground_truth_faithful=is_faithful,
                metadata={
                    "source": "pminervini/HaluEval",
                    "config": "qa_samples",
                    "split": "data",
                    "original_index": orig_idx,
                    "hallucination_label": hall_label,
                    "seed": seed,
                },
            )
        )
    return samples


def _format_hotpot_passages(row: Dict[str, Any]) -> tuple[List[str], List[str]]:
    context = row.get("context", {})
    titles: List[str] = list(context.get("title", []))
    sentences_list: List[List[str]] = list(context.get("sentences", []))

    supporting_titles = set(row.get("supporting_facts", {}).get("title", []))
    all_passages: List[str] = []
    supporting_passages: List[str] = []

    for title, sents in zip(titles, sentences_list):
        passage = f"{title}: {' '.join(s.strip() for s in sents if s and s.strip())}"
        all_passages.append(passage)
        if title in supporting_titles:
            supporting_passages.append(passage)

    return all_passages, supporting_passages


def load_hotpotqa_rag(
    n_samples: int = DEFAULT_SAMPLE_SIZE,
    seed: int = DEFAULT_SEED,
    pool_size: int = 2000,
    cache_dir: Optional[Path] = None,
    force_refresh: bool = False,
) -> List[BenchmarkSample]:
    """
    Load a deterministic subset of HotpotQA (`hotpotqa/hotpot_qa`, `distractor`, `validation`).

    Streams up to `pool_size` rows via Hugging Face `datasets` (`streaming=True`) to avoid
    downloading the full training archive, caches the raw pool locally as JSONL for fast
    re-runs, and samples `n_samples` rows with `random.Random(seed)`.
    """
    if n_samples < 1:
        raise ValueError("n_samples must be >= 1.")
    if pool_size < n_samples:
        raise ValueError("pool_size must be >= n_samples.")

    _suppress_hf_symlink_warning()
    target_cache_dir = cache_dir or DEFAULT_CACHE_DIR
    target_cache_dir.mkdir(parents=True, exist_ok=True)
    pool_file = target_cache_dir / f"hotpotqa_distractor_val_{pool_size}.jsonl"

    raw_pool: List[Dict[str, Any]] = []
    if pool_file.exists() and not force_refresh:
        with open(pool_file, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    raw_pool.append(json.loads(line))

    if len(raw_pool) < pool_size:
        raw_pool = []
        stream = load_dataset(
            "hotpotqa/hotpot_qa",
            "distractor",
            split="validation",
            streaming=True,
        )
        for row in stream:
            raw_pool.append(
                {
                    "id": str(row["id"]),
                    "question": str(row["question"]),
                    "answer": str(row["answer"]),
                    "type": str(row.get("type", "")),
                    "level": str(row.get("level", "")),
                    "supporting_facts": row.get("supporting_facts", {}),
                    "context": row.get("context", {}),
                }
            )
            if len(raw_pool) >= pool_size:
                break

        with open(pool_file, "w", encoding="utf-8") as f:
            for row in raw_pool:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

    if n_samples > len(raw_pool):
        raise ValueError(
            f"Requested {n_samples} samples, but only loaded {len(raw_pool)} HotpotQA rows."
        )

    rng = random.Random(seed)
    chosen = rng.sample(raw_pool, n_samples)

    samples: List[BenchmarkSample] = []
    for row in chosen:
        all_passages, supporting_passages = _format_hotpot_passages(row)
        samples.append(
            BenchmarkSample(
                sample_id=f"hotpotqa-{row['id']}",
                dataset="hotpotqa_distractor",
                question=row["question"],
                contexts=all_passages,
                supporting_contexts=supporting_passages,
                expected_answer=row["answer"],
                candidate_answer=None,
                ground_truth_faithful=None,
                metadata={
                    "source": "hotpotqa/hotpot_qa",
                    "config": "distractor",
                    "split": "validation",
                    "hotpot_id": row["id"],
                    "question_type": row.get("type"),
                    "difficulty": row.get("level"),
                    "num_passages": len(all_passages),
                    "num_supporting_passages": len(supporting_passages),
                    "seed": seed,
                },
            )
        )
    return samples


def save_samples_jsonl(samples: Sequence[BenchmarkSample], path: Path) -> Path:
    """Persist normalized benchmark samples to JSONL."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for sample in samples:
            f.write(sample.model_dump_json() + "\n")
    return path


def load_samples_jsonl(path: Path) -> List[BenchmarkSample]:
    """Load normalized benchmark samples from JSONL."""
    samples: List[BenchmarkSample] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                samples.append(BenchmarkSample.model_validate_json(line))
    return samples


def load_benchmark_dataset(
    name: str,
    n_samples: int = DEFAULT_SAMPLE_SIZE,
    seed: int = DEFAULT_SEED,
    **kwargs: Any,
) -> List[BenchmarkSample]:
    """Dispatch loader by dataset name (`halueval` / `hotpotqa`)."""
    norm = name.strip().lower()
    if norm in {"halueval", "halueval_qa"}:
        return load_halueval_qa(n_samples=n_samples, seed=seed, **kwargs)
    if norm in {"hotpotqa", "hotpotqa_distractor", "hotpotqa_rag"}:
        return load_hotpotqa_rag(n_samples=n_samples, seed=seed, **kwargs)
    raise ValueError(
        f"Unsupported benchmark dataset '{name}'. Choose from: halueval_qa, hotpotqa_distractor."
    )
