"""Public benchmark dataset loaders and statistical utilities for SENTINEL."""

from benchmarks.loaders import (
    DEFAULT_SAMPLE_SIZE,
    DEFAULT_SEED,
    load_benchmark_dataset,
    load_halueval_qa,
    load_hotpotqa_rag,
    load_samples_jsonl,
    save_samples_jsonl,
)
from benchmarks.schema import BenchmarkSample
from benchmarks.stats import bootstrap_ci

__all__ = [
    "BenchmarkSample",
    "DEFAULT_SAMPLE_SIZE",
    "DEFAULT_SEED",
    "bootstrap_ci",
    "load_benchmark_dataset",
    "load_halueval_qa",
    "load_hotpotqa_rag",
    "load_samples_jsonl",
    "save_samples_jsonl",
]
