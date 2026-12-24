# SENTINEL Python SDK (`sentinel-eval-sdk` v3.1.0)

Official Python client for **SENTINEL** (local-first LLMOps evaluation, diagnosis, and self-healing).

## Installation

Install from PyPI or editable from this repository:

```bash
pip install sentinel-eval-sdk
# or from repo root:
pip install -e ./sdk
```

## Quickstart

```python
import sentinel_sdk as sentinel

# 1. Initialize client (local backend optional; falls back to local scoring if offline)
sentinel.init(api_key="sk_sentinel_dev", base_url="http://127.0.0.1:8000")

# 2. Wrap any callable or model object for background prediction monitoring
@sentinel.monitor(model_id="local_rag_bot")
def answer_query(question: str) -> str:
    return "Refunds are processed within 30 days."

answer = answer_query("What is the refund window?")

# 3. Evaluate a response
metrics = sentinel.evaluate(
    input_text="What is the refund window?",
    output_text=answer,
    expected_output="Refunds are processed within 30 days of purchase.",
    context="Policy: Refunds are accepted within 30 days of purchase.",
)
print(metrics)

# 4. Diagnose failures & synthesize a grounded prompt patch
diagnosis = sentinel.diagnose(
    input_text="What is the refund window?",
    output_text="We offer lifetime returns.",
    context="Policy: Refunds are accepted within 30 days of purchase.",
)
if diagnosis["has_failures"]:
    patched = sentinel.heal(
        prompt="Answer customer questions accurately.",
        failure_type=diagnosis["root_cause"],
    )
    print(patched["healed_prompt"])
```

## Local Verification & Build

```bash
python -m build sdk/
pytest tests/test_sdk.py -v
```

## License

MIT License — see [LICENSE](../LICENSE).
