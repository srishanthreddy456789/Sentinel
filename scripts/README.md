# SENTINEL Scripts

## Overview

The `scripts/` directory contains utility scripts used to automate development, testing, evaluation, data management, and maintenance tasks.

## Responsibilities

Depending on the implemented scripts, this directory may support:

- Development environment setup.
- Backend startup and shutdown.
- Dataset preparation and validation.
- Evaluation suite execution.
- Benchmarking and result analysis.
- Database maintenance.
- Release preparation.

## Usage

Run each script using its documented interpreter and arguments. For Python scripts, an example invocation is:

```bash
python scripts/<script_name>.py --help
```

This command is appropriate only for scripts that support a `--help` argument.

## Script Development Guidelines

- Keep scripts focused on a clearly defined task.
- Validate command-line arguments.
- Return meaningful exit codes.
- Report errors clearly.
- Avoid hardcoded secrets and machine-specific paths.
- Make destructive operations explicit.
- Prefer repeatable and idempotent operations where possible.

## Testing

Test scripts with valid inputs, invalid inputs, missing dependencies, and relevant error conditions. Use temporary or sample data for destructive-operation testing.

## Current Status & Code Responsibilities

| File | Responsibility | Status |
| :--- | :--- | :--- |
| [`evaluation_gate.py`](evaluation_gate.py) | CLI wrapper delegating to `mlops/evaluation-gate/gate.py` (supports `--live-ollama`, `--refresh-baseline`, and fast CI replay) plus legacy `run_ci_evaluation_gate` helper | Implemented |
| [`run_benchmark.py`](run_benchmark.py) | CLI wrapper for legacy `ai/benchmarks/benchmark_framework.py` | Legacy |
| [`run_regression_suite.py`](run_regression_suite.py) | Runs `EvaluationEngine` against `data/golden/golden_benchmark_v1.json` | Implemented |
| [`generate_research_results.py`](generate_research_results.py) | Legacy generator calling `research/experiments/` synthetic tables | Legacy |
| [`generate_paper_pdf.py`](generate_paper_pdf.py) | Builds `SENTINEL_Research_Paper.pdf` from Markdown | Utility |
| `benchmark.py`, `download_models.py`, `initialize_database.py`, `seed_data.py`, `setup.py`, `setup_ollama.py` | Placeholder stubs (`0` bytes) | Unimplemented |
