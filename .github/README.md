# `.github/` — CI/CD Workflows & Repository Automation

## Responsibilities

Automates continuous integration, fast regression testing, and faithfulness quality gating on pushes and pull requests to `main`, `master`, and `dev`.

## Code Responsibilities

| File | Responsibility |
| :--- | :--- |
| [workflows/sentinel_ci_gate.yml](workflows/sentinel_ci_gate.yml) | Fast CI pipeline (`timeout-minutes: 5`): installs dependencies, runs `pytest tests/ -q`, executes the 10-query faithfulness gate via `scripts/evaluation_gate.py` against `mlops/evaluation-gate/baseline.json`, and uploads `results/ci_gate/ci_gate_report.json`. |
| [workflows/ci.yml](workflows/ci.yml) | Full CI pipeline: installs backend and frontend dependencies, builds the React frontend (`npm run build`), runs the `backend/tests/test_phase*.py` integration suite, and runs the CI evaluation quality gate. |
| [pull_request_template.md](pull_request_template.md) | Standardized pull-request checklist for contributors. |
