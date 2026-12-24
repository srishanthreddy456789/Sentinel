# SENTINEL Data

## Overview

The `data/` directory stores datasets and other data assets used for evaluation, testing, benchmarking, and development.

## Responsibilities

- Organize evaluation datasets and test examples.
- Store reference answers and expected outcomes where applicable.
- Support reproducible model evaluations.
- Separate development data from benchmark data.
- Maintain dataset documentation and provenance.

## Suggested Organization

```text
data/
├── README.md
├── datasets/
├── golden/
├── samples/
└── benchmarks/
```

This is a suggested structure, not a requirement. Keep the existing repository structure if it differs.

## Dataset Guidelines

Each dataset should document:

- Dataset name and purpose.
- Source and license, where applicable.
- Number and type of examples.
- Expected output or reference evidence.
- Version and update history.
- Known limitations.

Avoid storing API keys, personal information, or sensitive production requests in datasets.

## Evaluation Data Quality

Use representative examples covering correct answers, incorrect answers, unsupported claims, edge cases, and different response lengths.

Keep test and benchmark data consistent across baseline and candidate evaluations. Avoid using evaluation labels to modify a candidate and then reporting performance on those same examples as an independent test.

## Dataset Versioning

If DVC is configured, document the relevant commands and remote storage configuration. Otherwise, use the versioning approach actually supported by the repository.

## Current Status & Dataset Inventory

| File | Responsibility / Contents |
| :--- | :--- |
| [golden_benchmark_v1.json](golden_benchmark_v1.json) | Primary golden QA/reasoning regression dataset consumed by `scripts/run_regression_suite.py`. |
| [e2e_golden.json](e2e_golden.json) | End-to-end golden test cases for backend evaluation/healing workflows. |
| [coding.json](coding.json), [math.json](math.json), [reasoning.json](reasoning.json), [science.json](science.json), [general.json](general.json) | Domain-specific golden prompt/answer fixtures for category regression testing. |
| [../benchmarks/hotpotqa_distractor_val_2000.jsonl](../benchmarks/hotpotqa_distractor_val_2000.jsonl) | Cached 2,000-row Hugging Face `hotpotqa/hotpot_qa` (`distractor`, `validation`) subset used by `benchmarks/`. |

## Related Documentation

- [AI Engine](../ai/README.md)
- [Research](../research/README.md)
- [Tests](../tests/README.md)
