# `.github/workflows/` — CI/CD Workflows & Repository Automation

## Overview

The `.github/workflows/` directory (together with `../pull_request_template.md`) defines GitHub Actions continuous integration and automated regression-gating pipelines for SENTINEL. Its primary role is to verify code correctness, build the React desktop UI, execute integration tests, and enforce empirical faithfulness quality thresholds on every push and pull request before changes reach `main`.

> **Note:** This documentation lives inside `.github/workflows/` rather than `.github/README.md` so GitHub continues displaying the root `README.md` on the repository landing page.

## Responsibilities

- Trigger automated CI checks on `push` (`main`, `master`, `dev`) and `pull_request` (`main`, `master`) events.
- Cache pip dependencies and execute fast unit tests under `tests/` within a 5-minute budget.
- Enforce SENTINEL's faithfulness, hallucination, and safety quality gate against the stored baseline (`mlops/evaluation-gate/baseline.json`).
- Run full backend/frontend integration pipelines (`npm ci && npm run build` + `backend/tests/test_phase*.py`).
- Upload machine-readable CI gate evaluation reports (`results/ci_gate/ci_gate_report.json`) as build artifacts even when a gate fails.

## CI Pipeline Flow

```text
Push / Pull Request (main, master, dev)
        │
        ├──► sentinel_ci_gate.yml (timeout: 5 min)
        │         ├─ Python 3.11 + pip cache + deps
        │         ├─ pytest tests/ -q
        │         ├─ python scripts/evaluation_gate.py
        │         │      └─ Compare candidate predictions vs baseline.json
        │         └─ Upload results/ci_gate/ci_gate_report.json artifact
        │
        └──► ci.yml (Full Integration Pipeline)
                  ├─ Python 3.11 + backend/requirements.txt
                  ├─ Node.js 20 + cd frontend && npm ci && npm run build
                  ├─ python backend/tests/test_phase2..16_*.py
                  └─ python scripts/evaluation_gate.py
```

## Workflows Summary

| Workflow | Trigger Branches | Key Checks |
| :--- | :--- | :--- |
| **`sentinel_ci_gate.yml`** | Push (`main`, `master`, `dev`), PR (`main`, `master`) | Fast 5-minute suite: installs Python deps (`backend/requirements.txt`, `sentence-transformers`, `pytest`, `pyyaml`, `datasets`), runs `pytest tests/ -q`, executes the 10-query HotpotQA faithfulness gate, and uploads `sentinel-ci-gate-report`. |
| **`ci.yml`** | Push (`main`, `master`, `dev`), PR (`main`, `master`) | Full verification suite: installs Python & Node.js 20 deps, builds `frontend/` via `npm run build`, executes `backend/tests/test_phase2_worker.py` through `test_phase16_e2e_master.py`, and runs the CI evaluation quality gate. |

## Running CI Checks Locally

To reproduce the same checks executed in `sentinel_ci_gate.yml`:

```bash
# 1. Run repository unit tests
python -m pytest tests/ -q

# 2. Run the fast CI faithfulness gate
python scripts/evaluation_gate.py \
  --config mlops/evaluation-gate/thresholds.yaml \
  --output results/ci_gate/ci_gate_report.json
```

Or run the fast reproduction target from the repository root:

```bash
make reproduce-fast
```

## Code Responsibilities

| File | Responsibility |
| :--- | :--- |
| [sentinel_ci_gate.yml](sentinel_ci_gate.yml) | Fast CI quality-gate workflow (`timeout-minutes: 5`), pip dependency caching, `pytest tests/ -q`, `evaluation_gate.py`, and artifact upload of `results/ci_gate/ci_gate_report.json`. |
| [ci.yml](ci.yml) | Full backend + frontend CI workflow (`npm ci`, `npm run build`, 15 phase integration tests, and CI evaluation gate). |
| [../pull_request_template.md](../pull_request_template.md) | Standardized pull-request checklist for contributors under `.github/`. |

## Related Documentation

- [Root README](../../README.md)
- [MLOps Evaluation Gate](../../mlops/evaluation-gate/README.md)
- [Scripts](../../scripts/README.md)
- [Tests](../../tests/README.md)
