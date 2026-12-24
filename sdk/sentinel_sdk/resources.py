"""
Resource namespaces for the SENTINEL Python SDK.

Each resource class maps directly to a SENTINEL UI view or Model Workspace tab
and delegates transport, authentication, and error/offline handling to the
shared ``SentinelSDKClient`` instance.
"""

import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:
    from sentinel_sdk.client import SentinelSDKClient


def _compact(data: Dict[str, Any]) -> Dict[str, Any]:
    """Drop keys with None values so Pydantic optional fields use server defaults."""
    return {k: v for k, v in data.items() if v is not None}


class _BaseResource:
    """Shared base class for all SENTINEL API resource namespaces."""

    def __init__(self, client: "SentinelSDKClient") -> None:
        self._client = client

    def _api_id(self, connected_api_id: Optional[str]) -> str:
        resolved = connected_api_id or self._client.default_api_id
        if not resolved:
            raise ValueError(
                "connected_api_id is required (pass it directly or set default_api_id in sentinel.init)"
            )
        return resolved

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: Optional[Any] = None,
        params: Optional[Dict[str, Any]] = None,
        fallback: Any = None,
        timeout: Optional[float] = None,
        use_auth: bool = True,
        force_api_key: bool = False,
    ) -> Any:
        if fallback is None:
            return self._client._request(
                method,
                path,
                json=json,
                params=params,
                timeout=timeout,
                use_auth=use_auth,
                force_api_key=force_api_key,
            )
        return self._client._request(
            method,
            path,
            json=json,
            params=params,
            fallback=fallback,
            timeout=timeout,
            use_auth=use_auth,
            force_api_key=force_api_key,
        )


# =============================================================================
# GLOBAL / SIDEBAR MODULES (Auth, Settings/APIs, Integration/Keys, Observability)
# =============================================================================


class AuthResource(_BaseResource):
    """Authentication & developer identity endpoints (Login / Register / Profile)."""

    def register(self, email: str, password: str) -> Dict[str, Any]:
        """Register a new SENTINEL developer account."""
        return self._request(
            "POST",
            "/api/v1/auth/register",
            json={"email": email, "password": password},
            use_auth=False,
        )

    def login(self, email: str, password: str) -> Dict[str, Any]:
        """Authenticate and store the returned JWT ``access_token`` on the client."""
        res = self._request(
            "POST",
            "/api/v1/auth/login",
            json={"email": email, "password": password},
            use_auth=False,
        )
        if isinstance(res, dict) and res.get("access_token"):
            self._client.set_token(res["access_token"])
        return res

    def me(self) -> Dict[str, Any]:
        """Fetch the currently authenticated developer profile."""
        return self._request("GET", "/api/v1/auth/me")

    def set_token(self, access_token: Optional[str]) -> None:
        """Manually attach or clear a JWT Bearer token on the client."""
        self._client.set_token(access_token)


class ApisResource(_BaseResource):
    """Connected APIs / Models management (Sidebar '+ Add API' & Settings tab)."""

    def list(self) -> List[Dict[str, Any]]:
        """List all connected LLM/API workspaces."""
        return self._request("GET", "/api/v1/apis/")

    def add(
        self,
        name: str,
        provider: str,
        *,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        api_key: Optional[str] = None,
        task_type: str = "llm_chat",
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Register a new LLM/API workspace (e.g., Ollama, OpenAI, Custom REST)."""
        payload = _compact(
            {
                "name": name,
                "provider": provider,
                "base_url": base_url,
                "model_name": model_name,
                "api_key": api_key,
                "task_type": task_type,
                "config": config,
            }
        )
        res = self._request("POST", "/api/v1/apis/add", json=payload)
        if isinstance(res, dict) and res.get("id") and not self._client.default_api_id:
            self._client.default_api_id = res["id"]
        return res

    def status(self, api_id: Optional[str] = None) -> Dict[str, Any]:
        """Check live connection health for a registered API workspace."""
        target = self._api_id(api_id)
        return self._request("GET", f"/api/v1/apis/{target}/status")

    def delete(self, api_id: Optional[str] = None) -> Dict[str, Any]:
        """Delete a registered API workspace from SENTINEL."""
        target = self._api_id(api_id)
        res = self._request("DELETE", f"/api/v1/apis/{target}")
        if self._client.default_api_id == target:
            self._client.default_api_id = None
        return res


class KeysResource(_BaseResource):
    """SDK API Key lifecycle management (Integration tab / Developer Keys)."""

    def list(self) -> List[Dict[str, Any]]:
        """List all SDK API keys belonging to the current developer."""
        return self._request("GET", "/api/v1/keys/")

    def generate(self, name: str = "Production SDK Key") -> Dict[str, Any]:
        """Generate a new ``sk_sentinel_...`` SDK ingestion key."""
        return self._request("POST", "/api/v1/keys/generate", json={"name": name})

    def delete(self, key_id: str) -> Dict[str, Any]:
        """Revoke and delete an SDK API key by ID."""
        res = self._request("DELETE", f"/api/v1/keys/{key_id}")
        return res if res is not None else {"status": "deleted", "key_id": key_id}


class DashboardResource(_BaseResource):
    """Global Overview & Model Workspace Dashboard metrics."""

    def global_overview(self) -> Dict[str, Any]:
        """Fetch fleet-wide quality, failure, healing, and latency telemetry."""
        return self._request("GET", "/api/v1/dashboard/global")

    def model_overview(self, connected_api_id: Optional[str] = None) -> Dict[str, Any]:
        """Fetch dashboard KPIs and 9-dimensional quality breakdown for one model."""
        target = self._api_id(connected_api_id)
        return self._request("GET", f"/api/v1/dashboard/model/{target}")

    def system_metrics(self) -> Dict[str, Any]:
        """Fetch host RAM / system hardware metrics shown in the top bar."""
        return self._request("GET", "/api/v1/dashboard/system-metrics")


class HealthResource(_BaseResource):
    """Infrastructure health probes (Backend, DB, Redis, Ollama, MLflow)."""

    def check(self) -> Dict[str, Any]:
        """Basic FastAPI liveness check."""
        return self._request("GET", "/api/v1/health", use_auth=False)

    def database(self) -> Dict[str, Any]:
        """Check PostgreSQL/SQLite database connectivity."""
        return self._request("GET", "/api/v1/health/database", use_auth=False)

    def redis(self) -> Dict[str, Any]:
        """Check Redis queue connectivity."""
        return self._request("GET", "/api/v1/health/redis", use_auth=False)

    def ollama(self) -> Dict[str, Any]:
        """Check local Ollama daemon health and available models."""
        return self._request("GET", "/api/v1/health/ollama", use_auth=False)

    def mlflow(self) -> Dict[str, Any]:
        """Check MLflow tracking server connectivity."""
        return self._request("GET", "/api/v1/health/mlflow", use_auth=False)

    def all(self) -> Dict[str, Any]:
        """Aggregate component status across DB, Redis, Ollama, MLflow, and Backend."""
        return self._request("GET", "/api/v1/health/all", use_auth=False)


class AlertsResource(_BaseResource):
    """Header notification bell alerts history & acknowledgement."""

    def list(self) -> List[Dict[str, Any]]:
        """Fetch active and historical reliability alerts."""
        return self._request("GET", "/api/v1/alerts", use_auth=False)

    def acknowledge(self, alert_id: str) -> Dict[str, Any]:
        """Mark a reliability alert as acknowledged."""
        return self._request("POST", f"/api/v1/alerts/{alert_id}/acknowledge", use_auth=False)


# =============================================================================
# MODEL WORKSPACE TABS (Chat, Projects, Evaluations, Failures, Diagnosis, etc.)
# =============================================================================


class ChatResource(_BaseResource):
    """Interactive Chat tab client powered by local Ollama + SENTINEL evaluator."""

    def send(
        self,
        message: str,
        *,
        model: str = "llama3.2:1b",
        system_prompt: Optional[str] = None,
        history: Optional[List[Dict[str, str]]] = None,
        context: Optional[str] = None,
        temperature: float = 0.2,
        ollama_url: Optional[str] = None,
        evaluate_response: bool = True,
        expected_output: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send a chat turn to local Ollama and optionally evaluate reliability."""
        messages: List[Dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": message})

        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        start_time = time.time()
        raw = self._client._ollama_post("/api/chat", payload, ollama_url=ollama_url)
        latency_ms = round((time.time() - start_time) * 1000, 2)

        assistant_content = raw.get("message", {}).get("content", "")
        eval_result: Optional[Dict[str, Any]] = None
        if evaluate_response and assistant_content:
            eval_result = self._client.evaluate(
                input_text=message,
                output_text=assistant_content,
                expected_output=expected_output,
                context=context,
            )

        return {
            "model": raw.get("model", model),
            "message": assistant_content,
            "latency_ms": latency_ms,
            "prompt_eval_count": raw.get("prompt_eval_count", 0),
            "eval_count": raw.get("eval_count", 0),
            "evaluation": eval_result,
            "raw": raw,
        }


class ProjectsResource(_BaseResource):
    """Projects & Multi-Session Chat Workspace endpoints."""

    def list(self) -> List[Dict[str, Any]]:
        """List all project workspaces."""
        return self._request("GET", "/api/v1/projects/")

    def create(
        self,
        name: str,
        *,
        description: Optional[str] = None,
        system_instructions: Optional[str] = None,
        context_docs: Optional[str] = None,
        default_model_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a project workspace with shared instructions and RAG context."""
        payload = _compact(
            {
                "name": name,
                "description": description,
                "system_instructions": system_instructions,
                "context_docs": context_docs,
                "default_model_id": default_model_id,
            }
        )
        return self._request("POST", "/api/v1/projects/", json=payload)

    def get(self, project_id: str) -> Dict[str, Any]:
        """Fetch project details and chat list by ID."""
        return self._request("GET", f"/api/v1/projects/{project_id}")

    def update(
        self,
        project_id: str,
        *,
        name: Optional[str] = None,
        description: Optional[str] = None,
        system_instructions: Optional[str] = None,
        context_docs: Optional[str] = None,
        default_model_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Update shared settings or grounding documents on a project."""
        payload = _compact(
            {
                "name": name,
                "description": description,
                "system_instructions": system_instructions,
                "context_docs": context_docs,
                "default_model_id": default_model_id,
            }
        )
        return self._request("PATCH", f"/api/v1/projects/{project_id}", json=payload)

    def delete(self, project_id: str) -> Dict[str, Any]:
        """Delete a project workspace."""
        return self._request("DELETE", f"/api/v1/projects/{project_id}")

    def list_chats(self, project_id: str) -> List[Dict[str, Any]]:
        """List all chat sessions inside a project."""
        return self._request("GET", f"/api/v1/projects/{project_id}/chats")

    def create_chat(self, project_id: str, title: str = "New Conversation") -> Dict[str, Any]:
        """Create a new chat session within a project."""
        return self._request(
            "POST", f"/api/v1/projects/{project_id}/chats", json={"title": title}
        )

    def get_chat(self, project_id: str, chat_id: str) -> Dict[str, Any]:
        """Fetch a single project chat session and its full message history."""
        return self._request("GET", f"/api/v1/projects/{project_id}/chats/{chat_id}")

    def delete_chat(self, project_id: str, chat_id: str) -> Dict[str, Any]:
        """Delete a chat session from a project."""
        return self._request("DELETE", f"/api/v1/projects/{project_id}/chats/{chat_id}")

    def send_message(
        self,
        project_id: str,
        chat_id: str,
        content: str,
        *,
        connected_api_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send a user message inside a project chat and receive evaluated reply."""
        payload = _compact(
            {
                "content": content,
                "connected_api_id": connected_api_id or self._client.default_api_id,
            }
        )
        return self._request(
            "POST",
            f"/api/v1/projects/{project_id}/chats/{chat_id}/messages",
            json=payload,
            timeout=60.0,
        )


class EvaluationsResource(_BaseResource):
    """Evaluations tab: Test Suites, Test Cases, Async Jobs, and Quick Evals."""

    def evaluate(
        self,
        input_text: str,
        output_text: str,
        *,
        expected_output: Optional[str] = None,
        context: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Evaluate a single prompt/response pair across SENTINEL quality metrics."""
        return self._client.evaluate(
            input_text=input_text,
            output_text=output_text,
            expected_output=expected_output,
            context=context,
        )

    def list_suites(self, connected_api_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """List saved evaluation test suites for a model workspace."""
        target = self._api_id(connected_api_id)
        return self._request("GET", f"/api/v1/evaluations/suites/{target}")

    def create_suite(
        self,
        name: str,
        *,
        connected_api_id: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a new evaluation test suite."""
        target = self._api_id(connected_api_id)
        payload = _compact(
            {"connected_api_id": target, "name": name, "description": description}
        )
        return self._request("POST", "/api/v1/evaluations/suites", json=payload)

    def add_case(
        self,
        suite_id: str,
        input_text: str,
        *,
        expected_output: Optional[str] = None,
        context: Optional[Any] = None,
        category: str = "general",
    ) -> Dict[str, Any]:
        """Add a test case to an evaluation suite."""
        payload = _compact(
            {
                "input_text": input_text,
                "expected_output": expected_output,
                "context": context,
                "category": category,
            }
        )
        return self._request(
            "POST", f"/api/v1/evaluations/suites/{suite_id}/cases", json=payload
        )

    def run_suite(self, suite_id: str) -> Dict[str, Any]:
        """Enqueue an asynchronous evaluation suite run and return job/run IDs."""
        return self._request("POST", f"/api/v1/evaluations/suites/{suite_id}/run")

    def run_quick(
        self,
        *,
        connected_api_id: Optional[str] = None,
        prompt_version: str = "v1.4",
        sample_count: int = 12,
    ) -> Dict[str, Any]:
        """Run a quick evaluation batch job on a connected model workspace."""
        target = self._api_id(connected_api_id)
        return self._request(
            "POST",
            "/api/v1/evaluations/run-quick",
            json={
                "connected_api_id": target,
                "prompt_version": prompt_version,
                "sample_count": sample_count,
            },
        )

    def list_runs(self, connected_api_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """List historical evaluation runs for a model workspace."""
        target = self._api_id(connected_api_id)
        return self._request("GET", f"/api/v1/evaluations/runs/{target}")

    def get_job(self, job_id: str) -> Dict[str, Any]:
        """Poll background worker status for an enqueued evaluation job."""
        return self._request("GET", f"/api/v1/evaluations/jobs/{job_id}", use_auth=False)


class FailuresResource(_BaseResource):
    """Failures tab: Failure log listing, details, recording, and resolution."""

    def list(
        self, connected_api_id: Optional[str] = None, *, limit: int = 20
    ) -> List[Dict[str, Any]]:
        """List recorded failure incidents for a workspace."""
        return self._client.failures(limit=limit, connected_api_id=connected_api_id)

    def details(self, failure_id: str) -> Dict[str, Any]:
        """Fetch full failure record and linked root-cause diagnosis."""
        return self._request("GET", f"/api/v1/failures/details/{failure_id}")

    def record(
        self,
        input_text: str,
        output_text: str,
        *,
        connected_api_id: Optional[str] = None,
        failure_type: str = "FAITHFULNESS",
        severity: str = "High",
        expected_output: Optional[str] = None,
        diagnosis_reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Manually record a new model failure anomaly in SENTINEL."""
        target = self._api_id(connected_api_id)
        payload = _compact(
            {
                "connected_api_id": target,
                "failure_type": failure_type,
                "severity": severity,
                "input_text": input_text,
                "output_text": output_text,
                "expected_output": expected_output,
                "diagnosis_reason": diagnosis_reason,
            }
        )
        return self._request("POST", "/api/v1/failures/record", json=payload)

    def resolve(self, failure_id: str) -> Dict[str, Any]:
        """Mark a failure incident as resolved and archived."""
        return self._request("POST", f"/api/v1/failures/{failure_id}/resolve")


class DiagnosisResource(_BaseResource):
    """Diagnosis tab: Causal taxonomy & root-cause analysis."""

    def analyze(
        self,
        input_text: str,
        output_text: str,
        *,
        expected_output: Optional[str] = None,
        context: Optional[Any] = None,
        connected_api_id: Optional[str] = None,
        failure_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Run SENTINEL failure taxonomy analysis against the backend or locally."""
        return self._client.diagnose(
            input_text=input_text,
            output_text=output_text,
            context=context,
            expected_output=expected_output,
            connected_api_id=connected_api_id,
            failure_id=failure_id,
        )


class HealingResource(_BaseResource):
    """Healing tab: Prompt self-healing mutations, A/B verification, and promotion."""

    def history(self, connected_api_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """List prompt-healing events for a connected API workspace."""
        target = self._api_id(connected_api_id)
        return self._request("GET", f"/api/v1/healing/{target}")

    def trigger(
        self,
        original_prompt: str,
        failing_input: str,
        failing_output: str,
        *,
        connected_api_id: Optional[str] = None,
        expected_output: Optional[str] = None,
        reason: str = "Manual trigger for self-healing verification",
    ) -> Dict[str, Any]:
        """Run full LLM prompt healing + candidate verification on the backend."""
        target = self._api_id(connected_api_id)
        payload = _compact(
            {
                "connected_api_id": target,
                "original_prompt": original_prompt,
                "failing_input": failing_input,
                "failing_output": failing_output,
                "expected_output": expected_output,
                "reason": reason,
            }
        )
        return self._request("POST", "/api/v1/healing/trigger", json=payload, timeout=30.0)

    def mutate(
        self,
        prompt: str,
        *,
        failure_type: str = "FAITHFULNESS",
        model_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Synthesize an immediate mutated system prompt ``P' = M(P, F)``."""
        return self._client.heal(
            prompt=prompt,
            failure_type=failure_type,
            model_id=model_id or self._client.default_api_id or "default_model",
        )

    def promote(
        self,
        healing_id: str,
        *,
        healed_prompt: Optional[str] = None,
        connected_api_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Promote a verified healing patch to active production prompt."""
        payload = _compact(
            {
                "healed_prompt": healed_prompt,
                "connected_api_id": connected_api_id or self._client.default_api_id,
            }
        )
        return self._request(
            "POST", f"/api/v1/healing/{healing_id}/promote", json=payload or None
        )

    def model_history(self, model_id: str) -> List[Dict[str, Any]]:
        """List autonomous drift-healing logs for an ML model ID."""
        return self._request("GET", f"/api/v1/heal/{model_id}/history")

    def trigger_model_heal(
        self, model_id: str, *, force_fix_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """Trigger autonomous drift remediation for an ML model ID."""
        payload = _compact({"force_fix_type": force_fix_type})
        return self._request("POST", f"/api/v1/heal/{model_id}/trigger", json=payload)


class RequestsResource(_BaseResource):
    """Requests tab: End-to-end evaluated request ingestion & live logs."""

    def ingest(
        self,
        prompt: str,
        *,
        connected_api_id: Optional[str] = None,
        expected_output: Optional[str] = None,
        context: Optional[Any] = None,
        run_auto_healing: bool = True,
    ) -> Dict[str, Any]:
        """Execute a prompt through SENTINEL's full eval -> diagnose -> heal pipeline."""
        target = self._api_id(connected_api_id)
        payload = _compact(
            {
                "connected_api_id": target,
                "prompt": prompt,
                "expected_output": expected_output,
                "context": context,
                "run_auto_healing": run_auto_healing,
            }
        )
        return self._request("POST", "/api/v1/requests/ingest", json=payload, timeout=60.0)

    def logs(
        self, connected_api_id: Optional[str] = None, *, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Fetch evaluated request telemetry logs for a connected workspace."""
        return self._client.requests(limit=limit, connected_api_id=connected_api_id)


class ExperimentsResource(_BaseResource):
    """Experiments tab: Prompt/Model A/B comparisons & winner promotion."""

    def list(self, connected_api_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """List historical A/B experiments for a model workspace."""
        target = self._api_id(connected_api_id)
        return self._request("GET", f"/api/v1/experiments/{target}")

    def run(
        self,
        version_a_prompt: str,
        version_b_prompt: str,
        *,
        connected_api_id: Optional[str] = None,
        name: str = "Candidate Prompt vs Healed Baseline",
        version_a_name: str = "Version A (Baseline)",
        version_b_name: str = "Version B (Healed Variant)",
        test_queries: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """Run a controlled A/B comparison across two prompt variants."""
        target = self._api_id(connected_api_id)
        payload = _compact(
            {
                "connected_api_id": target,
                "name": name,
                "version_a_prompt": version_a_prompt,
                "version_b_prompt": version_b_prompt,
                "version_a_name": version_a_name,
                "version_b_name": version_b_name,
                "test_queries": test_queries,
            }
        )
        return self._request("POST", "/api/v1/experiments/run", json=payload, timeout=30.0)

    def promote(
        self,
        experiment_id: str,
        promoted_prompt: str,
        *,
        winner_version: str = "B",
    ) -> Dict[str, Any]:
        """Promote an experiment's winning prompt variant to the prompt registry."""
        return self._request(
            "POST",
            f"/api/v1/experiments/{experiment_id}/promote",
            json={
                "experiment_id": experiment_id,
                "winner_version": winner_version,
                "promoted_prompt": promoted_prompt,
            },
        )


class PromptsResource(_BaseResource):
    """Prompts tab: Versioned system prompt registry & side-by-side diffing."""

    def list(self, connected_api_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """List stored system prompt versions for a workspace."""
        target = self._api_id(connected_api_id)
        return self._request("GET", f"/api/v1/prompts/{target}")

    def create(
        self,
        content: str,
        *,
        connected_api_id: Optional[str] = None,
        change_summary: str = "Manual prompt version creation",
    ) -> Dict[str, Any]:
        """Create and activate a new immutable prompt version."""
        target = self._api_id(connected_api_id)
        return self._request(
            "POST",
            "/api/v1/prompts/",
            json={
                "connected_api_id": target,
                "content": content,
                "change_summary": change_summary,
            },
        )

    def compare(self, v1_id: str, v2_id: str) -> Dict[str, Any]:
        """Compare two prompt versions and compute quality score delta."""
        return self._request("GET", f"/api/v1/prompts/compare/{v1_id}/{v2_id}")


class IntegrationResource(_BaseResource):
    """Integration tab: Direct SDK prediction telemetry, labeling, and snippets."""

    def track_prediction(
        self,
        model_id: str,
        input_data: Any,
        output_data: Any,
        *,
        actual: Optional[Any] = None,
        confidence: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Synchronously send a single prediction event to ``POST /api/v1/predict``."""
        payload = _compact(
            {
                "model_id": model_id,
                "input": input_data if isinstance(input_data, dict) else {"raw": str(input_data)},
                "output": output_data if isinstance(output_data, dict) else {"raw": str(output_data)},
                "actual": actual if isinstance(actual, dict) or actual is None else {"raw": str(actual)},
                "confidence": confidence,
            }
        )
        return self._request("POST", "/api/v1/predict", json=payload, force_api_key=True)

    def label_prediction(self, prediction_id: str, actual: Any) -> Dict[str, Any]:
        """Attach ground-truth actual label to a logged prediction ID."""
        payload = {
            "prediction_id": prediction_id,
            "actual": actual if isinstance(actual, dict) else {"raw": str(actual)},
        }
        return self._request("POST", "/api/v1/predict/label", json=payload, force_api_key=True)

    def snippet(
        self,
        *,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model_id: Optional[str] = None,
    ) -> str:
        """Return a ready-to-paste Python SDK snippet configured for this workspace."""
        key = api_key or self._client.api_key
        url = base_url or self._client.base_url
        target = model_id or self._client.default_api_id or "your-model-id"
        return (
            "import sentinel_sdk as sentinel\n\n"
            f'sentinel.init(api_key="{key}", base_url="{url}", default_api_id="{target}")\n\n'
            "@sentinel.monitor\n"
            "def call_llm(prompt: str) -> str:\n"
            "    return your_model(prompt)\n"
        )


# =============================================================================
# VECTOR EMBEDDINGS, BENCHMARKS & RESEARCH ABLATION
# =============================================================================


class EmbeddingsResource(_BaseResource):
    """Vector embedding computation & semantic similarity checks."""

    def similarity(self, text1: str, text2: str) -> Dict[str, Any]:
        """Compute semantic cosine similarity & PASS/FAIL verdict between two texts."""
        return self._request(
            "POST", "/api/v1/embeddings/similarity", json={"text1": text1, "text2": text2}
        )

    def vectorize(self, text: str) -> Dict[str, Any]:
        """Convert text into sparse vector embedding representation."""
        return self._request("POST", "/api/v1/embeddings/vectorize", json={"text": text})


class BenchmarksResource(_BaseResource):
    """Research benchmark runner & summary reports."""

    def run(
        self,
        benchmark_name: str = "SENTINEL-8-Category-Master-Suite",
        sample_count: int = 10,
    ) -> Dict[str, Any]:
        """Execute SENTINEL's 8-category research benchmark suite."""
        return self._request(
            "POST",
            "/api/v1/benchmarks/run",
            json={"benchmark_name": benchmark_name, "sample_count": sample_count},
            timeout=60.0,
        )

    def summary(self) -> Dict[str, Any]:
        """Fetch benchmark category summary scores."""
        return self._request("GET", "/api/v1/benchmarks/summary")


class ResearchResource(_BaseResource):
    """Healing ablation & empirical evaluation reports."""

    def ablation(self) -> Dict[str, Any]:
        """Fetch controlled self-healing vs baseline ablation metrics."""
        return self._request("GET", "/api/v1/research/ablation")
