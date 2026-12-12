"""Deterministic statistical helpers (bootstrap confidence intervals)."""

from typing import Dict, Sequence
import numpy as np


def bootstrap_ci(
    values: Sequence[float],
    n_resamples: int = 1000,
    ci: float = 0.95,
    seed: int = 42,
) -> Dict[str, float]:
    """Compute sample mean and percentile bootstrap confidence interval."""
    arr = np.asarray(list(values), dtype=float)
    if arr.size == 0:
        raise ValueError("Cannot compute bootstrap CI on an empty sequence.")
    if n_resamples < 1:
        raise ValueError("n_resamples must be >= 1.")
    if not (0.0 < ci < 1.0):
        raise ValueError("ci must be strictly between 0 and 1.")

    rng = np.random.default_rng(seed)
    n = arr.size
    indices = rng.integers(0, n, size=(n_resamples, n))
    boot_means = arr[indices].mean(axis=1)

    alpha = (1.0 - ci) / 2.0
    ci_lower = float(np.quantile(boot_means, alpha))
    ci_upper = float(np.quantile(boot_means, 1.0 - alpha))

    return {
        "n": int(n),
        "mean": round(float(arr.mean()), 4),
        "std": round(float(arr.std(ddof=1)) if n > 1 else 0.0, 4),
        "ci_lower": round(ci_lower, 4),
        "ci_upper": round(ci_upper, 4),
        "ci_level": float(ci),
        "n_resamples": int(n_resamples),
        "seed": int(seed),
    }
