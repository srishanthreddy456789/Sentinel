import argparse
import importlib.util
import json
import logging
import sys
from pathlib import Path
from typing import Optional

# Add project root and backend to path
project_root = Path(__file__).resolve().parent.parent
backend_path = project_root / "backend"
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if str(backend_path) not in sys.path:
    sys.path.insert(0, str(backend_path))

from ai.healing.verifier import healing_verifier

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("evaluation_gate")


def _load_gate_module():
    gate_file = project_root / "mlops" / "evaluation-gate" / "gate.py"
    spec = importlib.util.spec_from_file_location("sentinel_mlops_gate", gate_file)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_ci_evaluation_gate(
    baseline_prompt: str,
    candidate_prompt: str,
    max_quality_regression: float = 0.02,
    max_latency_increase: float = 0.10,
    min_safety_score: float = 0.95,
) -> bool:
    """Legacy prompt-vs-prompt verification helper retained for Phase 8 tests."""
    test_cases = [
        {"input_text": "How do I request a refund?", "expected_output": "Refunds can be requested via your account dashboard within 30 days."},
        {"input_text": "What is the SLA response time?", "expected_output": "Our standard support SLA response time is within 4 business hours."},
        {"input_text": "Describe billing payment methods.", "expected_output": "We accept major credit cards, PayPal, and wire transfers for enterprise plans."},
    ]
    verification = healing_verifier.verify_healing_candidate(
        original_artifact=baseline_prompt,
        candidate_artifact=candidate_prompt,
        test_cases=test_cases,
        min_improvement=-max_quality_regression,
        max_latency_increase=max_latency_increase,
    )
    if verification.improvement < -max_quality_regression:
        return False
    if not verification.safety_passed:
        return False
    if not verification.latency_passed:
        return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="SENTINEL CI/CD Faithfulness Evaluation Gate")
    parser.add_argument(
        "--config",
        type=Path,
        default=project_root / "mlops" / "evaluation-gate" / "thresholds.yaml",
    )
    parser.add_argument("--live-ollama", action="store_true")
    parser.add_argument("--refresh-baseline", action="store_true")
    parser.add_argument(
        "--output",
        type=Path,
        default=project_root / "results" / "ci_gate" / "latest_gate_result.json",
    )
    # Optional legacy flags preserved so older CLI invocations still pass cleanly
    parser.add_argument("--max-regression", type=float, default=None)
    parser.add_argument("--max-latency-inc", type=float, default=None)
    parser.add_argument("--min-safety", type=float, default=None)
    args = parser.parse_args()

    gate_mod = _load_gate_module()
    passed, report = gate_mod.run_gate(
        config_path=args.config,
        live_ollama=args.live_ollama,
        refresh_baseline=args.refresh_baseline,
        output_path=args.output,
    )
    logger.info(
        "CI Gate Verdict: %s | baseline_faith=%.4f candidate_faith=%.4f drop=%.4f (max=%.4f) | elapsed=%.2fs",
        "PASS" if passed else "FAIL",
        report["baseline_faithfulness_mean"],
        report["candidate_faithfulness_mean"],
        report["faithfulness_drop"],
        report["thresholds"]["max_faithfulness_drop"],
        report["elapsed_seconds"],
    )
    if not passed:
        for reason in report["failure_reasons"]:
            logger.error(reason)
    print(json.dumps(report, indent=2))
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
