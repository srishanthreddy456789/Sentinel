#!/usr/bin/env bash
set -euo pipefail

# SENTINEL End-to-End Reproducibility Pipeline
# Usage:
#   bash reproduce.sh            # Runs unit tests, coverage, benchmarks, baselines, ablation, and CI gate
#   FAST_CI=1 bash reproduce.sh  # Runs unit tests, coverage, and fast CI gate (< 2 min)

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if [[ -x ".venv/Scripts/python.exe" ]]; then
  PYTHON=".venv/Scripts/python.exe"
elif [[ -x ".venv/bin/python" ]]; then
  PYTHON=".venv/bin/python"
else
  PYTHON="python"
fi

echo "============================================================"
echo "SENTINEL Reproducibility Pipeline (Python: $PYTHON)"
echo "============================================================"

echo "[1/6] Running unit tests and measuring core module coverage..."
"$PYTHON" -m pytest tests/ \
  --cov=ai/evaluation \
  --cov=ai/healing \
  --cov=ai/diagnosis \
  --cov=sdk/sentinel_sdk \
  --cov-report=term-missing \
  -q

if [[ "${FAST_CI:-0}" == "1" ]]; then
  echo "[2/2] FAST_CI=1 set; running fast CI faithfulness gate..."
  "$PYTHON" scripts/evaluation_gate.py --config mlops/evaluation-gate/thresholds.yaml --output results/ci_gate/ci_gate_pass.json
  echo "Done (fast mode)."
  exit 0
fi

echo "[2/6] Materializing Hugging Face benchmark subsets (HaluEval QA + HotpotQA, n=300, seed=42)..."
"$PYTHON" -m benchmarks.run_benchmarks --n-samples 300 --seed 42

echo "[3/6] Running LLM-as-a-Judge validation & calibration report..."
"$PYTHON" -m benchmarks.validate_judge \
  --use-halueval-ground-truth \
  --models llama3.2:1b mistral:latest \
  --seed 42

echo "[4/6] Running SENTINEL vs. DeepEval vs. RAGAS baseline comparison (n=30, seed=42)..."
"$PYTHON" -m benchmarks.run_baselines \
  --use-halueval-ground-truth \
  --n-samples 30 \
  --judge-model llama3.2:1b \
  --seed 42

echo "[5/6] Running 4-configuration self-healing ablation study (n=30, seed=42)..."
"$PYTHON" -m benchmarks.run_healing_ablation --n-samples 30 --seed 42

echo "[6/6] Running CI faithfulness gate..."
"$PYTHON" scripts/evaluation_gate.py --config mlops/evaluation-gate/thresholds.yaml --output results/ci_gate/ci_gate_pass.json

echo "============================================================"
echo "All SENTINEL reproducible benchmarks and gates completed."
echo "Raw outputs saved under: $ROOT_DIR/results"
echo "============================================================"

