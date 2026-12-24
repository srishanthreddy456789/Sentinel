# SENTINEL Python SDK (`sentinel-eval-sdk` v3.1.0)

Official Python client for **SENTINEL** — local-first LLMOps evaluation, root-cause failure diagnosis, and closed-loop prompt/RAG self-healing.

The SDK mirrors **every feature in the SENTINEL Web UI** (Global Overview, Auth, API/Settings Management, API Keys, Infrastructure Health & Alerts, all 13 Model Workspace tabs, Embeddings, Benchmarks, and Research Ablation) and requires only `httpx` and `pydantic`.

---

## Installation

```bash
pip install sentinel-eval-sdk
# Or install editable from the repository root:
pip install -e ./sdk
```

---

## How Authentication Works

SENTINEL uses two complementary credentials:

1. **SDK API Key (`sk_sentinel_...`)** — used for high-throughput background telemetry and prediction ingestion (`sentinel.monitor`, `client.integration.track_prediction`, `client.integration.label_prediction`).
2. **JWT Bearer Token (`access_token`)** — obtained via `client.auth.login(email, password)` (or `sentinel.login(...)`) and automatically attached to all UI/workspace management routes (Projects, Test Suites, Healing, Prompts, Experiments, Keys, Settings). When connected to the local development backend without logging in, FastAPI falls back to the local demo developer account.

---

## Offline vs. Backend Mode

- **Telemetry & Evaluation Primitives** (`evaluate`, `playground`, `diagnose`, `heal`, `failures`, `requests`, `experiments`) automatically try the configured SENTINEL backend first and gracefully fall back to deterministic local scoring/mutation if the backend is offline.
- **Workspace & Persistent Operations** (`projects`, `evaluations.create_suite`, `healing.trigger`, `prompts`, `apis`, `keys`, `auth`, `benchmarks`) target the live FastAPI backend (or local Ollama daemon for `chat`) and raise `SentinelClientError(status_code, detail)` on HTTP or connectivity errors so state mutations never silently fail.

---

## UI Feature → SDK Parity Reference

### Global & Sidebar Modules

| SENTINEL UI View | SDK Interface | Methods |
| :--- | :--- | :--- |
| **Login / Register / Profile** | `client.auth` / `sentinel.auth` | `register(email, password)`, `login(email, password)`, `me()`, `set_token(token)` |
| **Global Dashboard** | `client.dashboard` | `global_overview()`, `system_metrics()` |
| **+ Add API / Settings** | `client.apis` | `list()`, `add(name, provider, ...)`, `status(api_id)`, `delete(api_id)` |
| **API Keys** | `client.keys` | `list()`, `generate(name)`, `delete(key_id)` |
| **Engine Health Bar** | `client.health` | `check()`, `database()`, `redis()`, `ollama()`, `mlflow()`, `all()` |
| **Notification Bell Alerts** | `client.alerts` | `list()`, `acknowledge(alert_id)` |

### Model Workspace Tabs (All 13 Tabs)

| # | UI Tab | SDK Interface | Methods |
| :-: | :--- | :--- | :--- |
| 1 | **Dashboard** | `client.dashboard` | `model_overview(connected_api_id)` |
| 2 | **Chat** | `sentinel.chat(...)` / `client.chat` | `send(message, model=..., system_prompt=..., history=..., context=..., temperature=0.2)` |
| 3 | **Projects** | `client.projects` | `list()`, `create(...)`, `get(id)`, `update(id, ...)`, `delete(id)`, `list_chats(id)`, `create_chat(id, title)`, `get_chat(id, chat_id)`, `delete_chat(id, chat_id)`, `send_message(id, chat_id, content)` |
| 4 | **Playground** | `sentinel.playground(...)` | `playground(input_text, expected_output=..., output_text=..., context=..., model_name=...)` |
| 5 | **Evaluations** | `client.evaluations` | `evaluate(...)`, `list_suites(api_id)`, `create_suite(name, ...)`, `add_case(suite_id, ...)`, `run_suite(suite_id)`, `run_quick(...)`, `list_runs(api_id)`, `get_job(job_id)` |
| 6 | **Failures** | `sentinel.failures()` / `client.failures_api` | `list(api_id, limit=20)`, `details(failure_id)`, `record(input_text, output_text, ...)`, `resolve(failure_id)` |
| 7 | **Diagnosis** | `sentinel.diagnose(...)` / `client.diagnosis` | `analyze(input_text, output_text, expected_output=..., context=..., connected_api_id=...)` |
| 8 | **Healing** | `sentinel.heal(...)` / `client.healing` | `history(api_id)`, `trigger(original_prompt, failing_input, failing_output, ...)`, `mutate(prompt, failure_type=...)`, `promote(healing_id, ...)`, `model_history(model_id)`, `trigger_model_heal(model_id)` |
| 9 | **Requests** | `sentinel.requests()` / `client.requests_api` | `ingest(prompt, expected_output=..., context=..., run_auto_healing=True)`, `logs(api_id, limit=50)` |
| 10 | **Experiments** | `sentinel.experiments()` / `client.experiments_api` | `list(api_id)`, `run(version_a_prompt, version_b_prompt, ...)`, `promote(experiment_id, promoted_prompt, winner_version="B")` |
| 11 | **Prompts** | `client.prompts` | `list(api_id)`, `create(content, change_summary=...)`, `compare(v1_id, v2_id)` |
| 12 | **Integration** | `sentinel.monitor` / `client.integration` | `@monitor`, `track_prediction(model_id, input_data, output_data, ...)`, `label_prediction(prediction_id, actual)`, `snippet(...)` |
| 13 | **Settings** | `client.configure(...)` / `client.apis` | `configure(api_key=..., base_url=..., default_api_id=..., ollama_url=...)`, `apis.status(api_id)`, `apis.delete(api_id)` |

### Research & Embedding Extensions

| Backend Module | SDK Interface | Methods |
| :--- | :--- | :--- |
| **Vector Embeddings** | `client.embeddings` | `similarity(text1, text2)`, `vectorize(text)` |
| **Benchmarks** | `client.benchmarks` | `run(benchmark_name=..., sample_count=10)`, `summary()` |
| **Research Ablation** | `client.research` | `ablation()` |

---

## Quickstart (Singleton Helper Style)

```python
import sentinel_sdk as sentinel

# 1. Initialize client (local backend optional for evaluate/diagnose/heal/failures)
sentinel.init(
    api_key="sk_sentinel_dev",
    base_url="http://127.0.0.1:8000",
    default_api_id="api_local_llama",
    ollama_url="http://127.0.0.1:11434",
)

# 2. Wrap any callable or predictor object for async prediction ingestion
@sentinel.monitor(model_id="local_rag_bot")
def answer_query(question: str) -> str:
    return "Refunds are processed within 30 days."

answer = answer_query("What is the refund window?")

# 3. Evaluate & diagnose a response
metrics = sentinel.evaluate(
    input_text="What is the refund window?",
    output_text=answer,
    expected_output="Refunds are processed within 30 days of purchase.",
    context="Policy: Refunds are accepted within 30 days of purchase.",
)
diag = sentinel.diagnose(
    input_text="What is the refund window?",
    output_text="Shipping is always $99 overnight.",
    context="Policy: Refunds are accepted within 30 days.",
)

# 4. Synthesize a healed prompt directive if failure detected
if diag["has_failures"]:
    patch = sentinel.heal(
        prompt="You are a helpful support agent.",
        failure_type=diag["root_cause"],
    )
    print(patch["healed_prompt"])
```

---

## Full Workspace Example (`SentinelClient`)

```python
from sentinel_sdk import SentinelClient

client = SentinelClient(
    api_key="sk_sentinel_dev",
    base_url="http://127.0.0.1:8000",
)

# Authenticate & register a local Ollama model workspace
client.auth.login("dev@example.com", "secret")
workspace = client.apis.add(
    name="Free Llama Assistant",
    provider="ollama",
    base_url="http://127.0.0.1:11434",
    model_name="llama3.2:1b",
)
api_id = workspace["id"]  # Automatically stored as client.default_api_id

# Chat locally via Ollama with live SENTINEL reliability scoring
reply = client.chat.send(
    "What is SENTINEL's SLA?",
    model="llama3.2:1b",
    context="SENTINEL guarantees 99.9% uptime SLA for production clusters.",
)
print(reply["message"], reply["evaluation"])

# Manage Projects & multi-turn conversations
proj = client.projects.create(
    "Support RAG",
    system_instructions="Answer strictly from policy docs.",
    context_docs="Refunds take 30 days.",
)
chat = client.projects.create_chat(proj["project"]["id"], title="Refund Policy")
client.projects.send_message(proj["project"]["id"], chat["chat"]["id"], "What is the refund window?")

# Create and run an Evaluation Suite
suite = client.evaluations.create_suite("Policy Regression Suite", connected_api_id=api_id)
client.evaluations.add_case(suite["id"], "Refund window?", expected_output="30 days")
job = client.evaluations.run_suite(suite["id"])

# Trigger self-healing, A/B test prompts, and promote winner to Prompt Registry
healed = client.healing.mutate("You are a support assistant.", failure_type="FAITHFULNESS")
exp = client.experiments_api.run(
    version_a_prompt="You are a support assistant.",
    version_b_prompt=healed["healed_prompt"],
)
client.prompts.create(healed["healed_prompt"], change_summary="Promoted healed prompt")

client.close()
```

---

## Documentation

For full project benchmarks, healing ablation metrics, judge validation, and setup scripts, see the repository [README.md](https://github.com/Srishanth11030/SENTINEL).
