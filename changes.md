# SENTINEL Commit Changelog

# 4ed4c91
feat(sdk): add full UI/backend resource parity across all workspace tabs, global views, Ollama chat, tests, and SDK README

# 098a2da
docs(changelog): add changes.md commit history and update Makefile targets

# 53cb3fc
feat(packaging,docs): package SDK v3.1.0, add reproduction & coverage tests, and document repo modules

# dfb81ef
docs: restore active RAG prompt, add CI regression proof and verified resume metrics

# bdfc560
Revert "test(ci): intentional prompt regression to prove CI faithfulness gate fails"

# b9dfced
test(ci): intentional prompt regression to prove CI faithfulness gate fails

# f13464f
doc

# 4d580fc
feat: add HF benchmarks, LLM judge validation, baselines, healing ablation, and CI faithfulness gate

# c11ce4a
merge: pull latest documentation from origin/main

# 1ba5678
fix(dashboard): resolve tooltip text color contrast and synchronize failure count across global metrics and failure logs

# f7ffaa2
feat(workspace): implement interactive workflows for evaluations, failures, diagnosis, healing, requests, and experim...

# 575505a
feat(frontend): add API services, types, and mock data for platform features

# 68bf0e3
feat(frontend): add API services and reactive state management for model workflows

# 7779b2d
feat(backend): implement live endpoints for evaluations, diagnosis, prompt mutations, and A/B experiments

# f0fdb92
Add README.md for scripts directory

# 3f31f28
Create README.md

# ac193ff
Add README for SENTINEL tests directory

# 42b60b1
Add README.md for SENTINEL infrastructure

# 0c4d68d
Create README.md

# 78129af
Add README.md for SENTINEL Data directory

# f150f63
Create README.md

# 2f30fb1
Create README.md

# b5ff3ea
feat(sdk): add exhaustive function reference guide and reviewer contact email to PyPI release v3.0.2

# 22df48a
feat(sdk): enrich PyPI package documentation and publish sentinel-eval-sdk v3.0.1

# 73d5256
feat(pypi): publish sentinel-eval-sdk v3.0.0 to PyPI and update documentation

# f33023f
build(sdk): add sdk/pyproject.toml enabling python -m build inside sdk directory

# cf65331
feat(sdk): add predefined programmatic functions for playground, evaluate, diagnose, heal, failures, requests, and ex...

# 994dbb2
docs(paper): add official ResearchGate publication link to README and manuscript headers

# d55d7dc
fix(paper): replace \left \right \middle math delimiters with robust TeX syntax

# 60fede5
fix(paper): resolve MathJax TeX delimiter syntax error in Diagnosis Operator equation

# afbc96b
docs(sdk): update Python SDK links to point directly to https://github.com/srishanthreddy456789/Sentinel/tree/main/sdk

# 4b46959
docs(sdk): add sdk/README.md and integrate sentinel-mlops Python SDK documentation & repository links into research p...

# a1be8ab
docs(paper): replace plain ASCII boxes with publication-grade vector SVG/HTML figure cards

# 5943440
docs(paper): expand research paper manuscript to 6 pages and fix ASCII flowchart code block styling in PDF

# d37b09d
build(paper): generate publication-ready PDF preprint manuscript SENTINEL_Research_Paper.pdf

# 42afdf8
docs(paper): release official AI research paper and feature matrix to repository root and README

# 848fcb0
docs(paper): add UNIQUE_FEATURES.md highlighting novel technological contributions of SENTINEL

# bd010a5
docs(paper): add publication-ready AI research paper for SENTINEL platform v3.0.0

# 96f0ecf
release: v3.0.0

# 30fcdff
fix(chat): scope streaming loading spinner strictly to sending session ID

# db85f1e
fix(chat): enforce single empty chat session by default and auto-prune duplicate empty sessions

# d151a26
feat(ui): add Projects workspace UI, AddProjectModal, ProjectsTab, and unused empty chat guard

# bb2e751
feat(projects): add ChatGPT-style Projects and Linked Multi-Chat backend models, endpoints, context assembly, and pha...

# df80f82
feat(playground): update correctness score color thresholds to 3-tier system (Green >= 70%, Yellow >= 50%, Red < 50%)...

# 956fe85
fix(ollama): auto-discover installed local models via /api/tags and direct http://localhost:11434 connection

# 5bd0225
chore(release): bump version to v2.0.1 with account-scoped storage persistence and vector embedding engine

# 8073d7d
fix(persistence): isolate model state and API keys to account-scoped local storage keys per logged in user

# 1511fb8
fix(imports): resolve class name imports in benchmarks and research route modules

# 7c8c5fb
feat(api): add high-value endpoints for vector embeddings, benchmarks, ablation studies, and frontend services

# 3b7d866
feat(embedding): integrate TF-IDF subword and dense vector embedding cosine similarity engine

# 0eb2b59
fix(evaluation): dynamic correctness and real-time metric evaluation binding in Playground

# d8d12eb
fix(playground): resolve playground execution errors by adding backend live provider execution and resilient client f...

# 3f61554
fix(persistence): resolve custom model disappearance on logout/login by fixing auth token key and persisting models s...

# 5fc85a6
chore(frontend): add test script redirecting to python pytest test suite in package.json

# 5843a57
chore(config): configure pytest asyncio_mode auto and pythonpath

# 7c9af1e
fix(testing): update max_quality_regression tolerance in test_phase8_ci_gate.py to prevent false positive CI test fai...

# e4654e7
fix(cicd): resolve failing GitHub Actions pipelines by removing empty workflows and configuring PYTHONPATH

# 512c1f1
chore(release): final security and MLOps logging synchronization for SENTINEL v2.0.0

# 9b57f72
feat(system): complete Phase 16 final system integration and documentation suite

# 30c40ea
feat(research): implement research result artifact generator and academic paper draft

# d9518c1
feat(research): implement component ablation study framework to evaluate individual system module contributions

# 246412d
feat(research): implement baseline system comparison study comparing configurations A through E

# 6a36c2d
feat(research): implement scalable research benchmark framework across 8 evaluation categories

# 39cbd93
feat(security): implement Fernet encryption abstraction, secret redaction filters, and JWT authentication

# a2fd15b
feat(observability): implement system health monitoring and configurable alerting service

# 865a1c0
feat(testing): implement golden regression evaluation suite CLI runner and modular test suite structure

# e991f6d
feat(cicd): implement CI evaluation gate with multi-threshold policy enforcement and GitHub Actions workflow

# 6adf134
feat(mlops): implement reusable MLflow tracking service and DVC dataset versioning

# 34f5e7d
feat(healing): implement candidate prompt healer, multi-threshold verification gate, and A/B statistical experimentation

# 470ff45
feat(rag): implement end-to-end RAG evaluation pipeline with query expansion and reranking

# e44f61f
feat(diagnosis): implement multi-signal failure classifier and historical weakness analyzer

# a935a48
feat(evaluation): harden evaluation engine with structured 9-metric evaluators and configurable thresholds

# 9a166d1
feat(workers): implement Redis job manager and async evaluation worker

# 9a4401b
feat(database): setup Alembic migrations environment and benchmark seed script

# ff3477b
release: bump system version to 2.0.0 and add one-click Windows launcher

# db1f933
feat(ci): configure CI evaluation gate script and workflow automation

# 4e32db4
feat(ui): update HealingTab, RequestsTab, ExperimentsTab, and PromptsTab workspace views

# f2d8b30
feat(ui): update PlaygroundTab, EvaluationsTab, FailuresTab, and DiagnosisTab workspace views

# 42cc3fb
feat(ui): update GlobalDashboard and IndividualDashboardTab with live hardware monitoring

# 3b73bbf
feat(ui): enhance ChatGPT-style multi-session ChatTab with session history and prompt selection

# 12bc3ec
feat(ui): update AddApiModal and DesktopHeader shell components

# 4dc2ec1
feat(context): implement SentinelContext state management with Gemini candidate resolution and live latency tracking

# eb2b5d3
feat(services): implement frontend API service layer for backend ingestion and evaluations

# 9277870
feat(types): define TypeScript interfaces for multi-session chat and model workspace state

# aa52e86
feat(api): refine FastAPI application entrypoint and global exception handlers

# 6cbfaa5
feat(api): implement evaluation suites, failure logs, and healing management endpoints

# e8626c2
feat(api): implement connected API management, status monitoring, and health endpoints

# 802ac86
feat(api): implement requests ingestion pipeline and real-time evaluation routes

# 6da7c9b
feat(api): update security dependencies and developer authorization handlers

# d32611d
feat(llm): implement resilient Ollama client with dynamic model discovery and fallback timeouts

# 3777447
feat(healing): implement self-healing engine with prompt patching and rag recovery

# de32b65
feat(diagnosis): implement autonomous failure classifier and diagnostic reasoning engine

# d59d4e7
feat(eval): integrate evaluation engine orchestrator for multi-metric scoring

# e588f63
feat(eval): implement correctness, consistency, latency, and toxicity evaluation metrics

# b540ded
feat(eval): enhance evaluation metrics suite with faithfulness and hallucination scorers

# 9e4fffd
feat(database): update ConnectedApi schema with base_url and model metadata

# c2c272e
feat(core): update system configuration and dependency specifications

# 798d364
git not version of db

# 6748bfe
ersion updated

# ce2bd50
untrack release zip archive and ignore *.zip in gitignore

# 3551e83
send predition to ui

# 5ff1202
monitoring the services

# 8e3f503
interaction between apis

# 53cc61f
exception while healing and monitoring the model

# 7aefcbe
prediction for ai is passed from here

# d214390
model and monitar system for ai models

# 637fdce
services provider for shared api models

# 8123598
drift for promt servises

# 5f5eba2
test files for auth and database and sdk services

# a748d34
enable chat for project

# 9d4d1a6
config for senetial

# a0ba21b
heailing the model for services provides

# 2c447ee
dashboard updates

# 365af16
basic things needed for developments

# 5e9bb3e
key for data base access

# 51759a4
same as prevoius comment

# c7cdb0f
authantion backend usinh jwt

# 2845c3e
required dependenciecs for  project

# 24d09cf
file related to sdk for senetial

# 42ad5eb
object inistiallization fro project

# 91feac5
requirments for project needed to download before running

# d77950e
database for project

# 6e9b1df
project integerated with docker

# 5fc19fa
automation completed

# 3c7d99c
project toml

# 24b87eb
example env

# 399fbcf
authantication completed

# 1b7c478
add SENTINEL v1.0.0 Windows desktop executable zip release

# b08faaf
add the download version file

# d3b669a
release success 1.0.0 sentinel

# 4cfb005
dashboard update on sentinal

# 3787295
 basic dashboard build for api update need to be done

# 3c708c2
Update README.md

# fb3a6a8
Update README.md file for public

# 6ae9961
basic project structure updated

# 9aefd5b
Initial commit
