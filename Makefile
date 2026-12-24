.PHONY: reproduce reproduce-fast test coverage benchmarks judge-export judge-validate baselines ablation ci-gate build-sdk changelog

PYTHON ?= $(shell if [ -x .venv/Scripts/python.exe ]; then echo .venv/Scripts/python.exe; elif [ -x .venv/bin/python ]; then echo .venv/bin/python; else echo python; fi)

reproduce:
	bash reproduce.sh

reproduce-fast:
	FAST_CI=1 bash reproduce.sh

test:
	$(PYTHON) -m pytest tests/ -v

coverage:
	$(PYTHON) -m pytest tests/ --cov=ai/evaluation --cov=ai/healing --cov=ai/diagnosis --cov=sdk/sentinel_sdk --cov-report=term-missing

benchmarks:
	$(PYTHON) -m benchmarks.run_benchmarks --n-samples 300 --seed 42

judge-export:
	$(PYTHON) -m benchmarks.export_labeling_csv --n-halueval 50 --n-hotpotqa 50 --seed 42

judge-validate:
	$(PYTHON) -m benchmarks.validate_judge --models llama3.2:1b mistral:latest --seed 42

baselines:
	$(PYTHON) -m benchmarks.run_baselines --use-halueval-ground-truth --n-samples 30 --judge-model llama3.2:1b --seed 42

ablation:
	$(PYTHON) -m benchmarks.run_healing_ablation --n-samples 30 --seed 42

ci-gate:
	$(PYTHON) scripts/evaluation_gate.py --config mlops/evaluation-gate/thresholds.yaml --output results/ci_gate/ci_gate_pass.json

build-sdk:
	$(PYTHON) -m build sdk/

changelog:
	$(PYTHON) -c "import subprocess, pathlib; raw=subprocess.check_output(['git','log','--format=%h\t%s'],text=True,encoding='utf-8'); lines=['# SENTINEL Commit Changelog\n']+[f'# {c}\n{m[:117].rstrip()+\"...\" if len(m)>120 else m}\n' for c,m in (r.split('\t',1) for r in raw.splitlines() if r.strip())]; pathlib.Path('changes.md').write_text('\n'.join(lines),encoding='utf-8')"
changelog:
	$(PYTHON) -c "import subprocess, pathlib; raw=subprocess.check_output(['git','log','--format=%h\t%s'],text=True,encoding='utf-8'); lines=['# SENTINEL Commit Changelog\n']+[f'# {c}\n{m[:117].rstrip()+\"...\" if len(m)>120 else m}\n' for c,m in (r.split('\t',1) for r in raw.splitlines() if r.strip())]; pathlib.Path('changes.md').write_text('\n'.join(lines),encoding='utf-8')"

