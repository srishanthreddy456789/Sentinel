"""
SENTINEL SDK — Autonomous LLMOps & Self-Healing Python Client (v3.1.0).

Provides both:
1. Top-level procedural helpers (`sentinel.init`, `sentinel.monitor`, `sentinel.chat`,
   `sentinel.evaluate`, `sentinel.diagnose`, `sentinel.heal`, etc.)
2. Full UI-parity resource namespaces on `SentinelClient` / `get_client()` covering
   every sidebar view and Model Workspace tab (`auth`, `apis`, `keys`, `dashboard`,
   `health`, `alerts`, `chat`, `projects`, `evaluations`, `failures_api`, `diagnosis`,
   `healing`, `requests_api`, `experiments_api`, `prompts`, `integration`,
   `embeddings`, `benchmarks`, `research`).
"""

from typing import Any, Dict, List, Optional

from sentinel_sdk.client import SentinelClient, SentinelClientError, SentinelSDKClient
from sentinel_sdk.wrapper import MonitoredModelWrapper, monitor

__version__ = "3.1.0"


def init(
    api_key: str = "sk_sentinel_default",
    base_url: str = "http://localhost:8000",
    *,
    access_token: Optional[str] = None,
    default_api_id: Optional[str] = None,
    ollama_url: str = "http://127.0.0.1:11434",
    timeout: float = 10.0,
) -> SentinelSDKClient:
    """Initialize or reconfigure the global SENTINEL SDK client."""
    return SentinelSDKClient.initialize(
        api_key=api_key,
        base_url=base_url,
        access_token=access_token,
        default_api_id=default_api_id,
        ollama_url=ollama_url,
        timeout=timeout,
    )


def get_client() -> SentinelSDKClient:
    """Return the active singleton ``SentinelClient`` instance."""
    return SentinelSDKClient.get_instance()


def login(email: str, password: str) -> Dict[str, Any]:
    """Authenticate against SENTINEL and store JWT bearer token on the active client."""
    return get_client().auth.login(email=email, password=password)


def chat(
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
    """Chat with local Ollama and run SENTINEL reliability evaluation."""
    return get_client().chat.send(
        message,
        model=model,
        system_prompt=system_prompt,
        history=history,
        context=context,
        temperature=temperature,
        ollama_url=ollama_url,
        evaluate_response=evaluate_response,
        expected_output=expected_output,
    )


def playground(
    input_text: str,
    expected_output: Optional[str] = None,
    output_text: Optional[str] = None,
    context: Optional[Any] = None,
    model_name: str = "Ollama - Llama 3.1",
) -> Dict[str, Any]:
    """Run Playground execution & quality metric evaluation."""
    return get_client().playground(
        input_text=input_text,
        expected_output=expected_output,
        output_text=output_text,
        context=context,
        model_name=model_name,
    )


def evaluate(
    input_text: str,
    output_text: str,
    expected_output: Optional[str] = None,
    context: Optional[Any] = None,
) -> Dict[str, Any]:
    """Evaluate an input/output pair across SENTINEL quality dimensions."""
    return get_client().evaluate(
        input_text=input_text,
        output_text=output_text,
        expected_output=expected_output,
        context=context,
    )


def diagnose(
    input_text: str,
    output_text: str,
    context: Optional[Any] = None,
    *,
    expected_output: Optional[str] = None,
    connected_api_id: Optional[str] = None,
    failure_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Run root-cause diagnosis & failure taxonomy detection."""
    return get_client().diagnose(
        input_text=input_text,
        output_text=output_text,
        context=context,
        expected_output=expected_output,
        connected_api_id=connected_api_id,
        failure_id=failure_id,
    )


def heal(
    prompt: str,
    failure_type: str = "FAITHFULNESS",
    *,
    model_id: str = "default_model",
) -> Dict[str, Any]:
    """Synthesize a healed prompt mutation ``P' = M(P, F)``."""
    return get_client().heal(prompt=prompt, failure_type=failure_type, model_id=model_id)


def failures(limit: int = 20, connected_api_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Fetch recorded failure incidents log."""
    return get_client().failures(limit=limit, connected_api_id=connected_api_id)


def requests(limit: int = 50, connected_api_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Fetch live request telemetry history entries."""
    return get_client().requests(limit=limit, connected_api_id=connected_api_id)


def experiments(
    model_a: str = "llama3.1:8b",
    model_b: str = "mistral",
    *,
    connected_api_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Fetch workspace experiments or run offline side-by-side comparison."""
    return get_client().experiments(
        model_a=model_a, model_b=model_b, connected_api_id=connected_api_id
    )


class _LazyResourceProxy:
    """Forwards module-level resource access (e.g. ``sentinel.projects.list()``) to active client."""

    def __init__(self, attr: str) -> None:
        self._attr = attr

    def __getattr__(self, item: str) -> Any:
        return getattr(getattr(get_client(), self._attr), item)


auth = _LazyResourceProxy("auth")
apis = _LazyResourceProxy("apis")
keys = _LazyResourceProxy("keys")
dashboard = _LazyResourceProxy("dashboard")
health = _LazyResourceProxy("health")
alerts = _LazyResourceProxy("alerts")
projects = _LazyResourceProxy("projects")
evaluations = _LazyResourceProxy("evaluations")
failures_api = _LazyResourceProxy("failures_api")
diagnosis = _LazyResourceProxy("diagnosis")
healing = _LazyResourceProxy("healing")
requests_api = _LazyResourceProxy("requests_api")
experiments_api = _LazyResourceProxy("experiments_api")
prompts = _LazyResourceProxy("prompts")
integration = _LazyResourceProxy("integration")
embeddings = _LazyResourceProxy("embeddings")
benchmarks = _LazyResourceProxy("benchmarks")
research = _LazyResourceProxy("research")

__all__ = [
    "__version__",
    "SentinelClient",
    "SentinelSDKClient",
    "SentinelClientError",
    "MonitoredModelWrapper",
    "init",
    "get_client",
    "login",
    "monitor",
    "chat",
    "playground",
    "evaluate",
    "diagnose",
    "heal",
    "failures",
    "requests",
    "experiments",
    "auth",
    "apis",
    "keys",
    "dashboard",
    "health",
    "alerts",
    "projects",
    "evaluations",
    "failures_api",
    "diagnosis",
    "healing",
    "requests_api",
    "experiments_api",
    "prompts",
    "integration",
    "embeddings",
    "benchmarks",
    "research",
]
