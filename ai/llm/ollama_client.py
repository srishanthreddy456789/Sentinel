import logging
import os
import time
from typing import Any, Dict, List, Optional, Tuple
import httpx

try:
    from sentinel.core.config import settings
    _DEFAULT_OLLAMA_URL = getattr(settings, "OLLAMA_BASE_URL", "http://127.0.0.1:11434")
except ImportError:
    _DEFAULT_OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")

logger = logging.getLogger(__name__)


def _normalize_base_url(url: str) -> str:
    # Windows resolves 'localhost' via IPv6 first (~2s delay) before falling back to 127.0.0.1
    return url.replace("://localhost:", "://127.0.0.1:").rstrip("/")


class OllamaClient:
    def __init__(self, base_url: Optional[str] = None):
        raw_url = base_url or _DEFAULT_OLLAMA_URL
        self.base_url = _normalize_base_url(raw_url)

    async def check_health_and_status(self) -> Dict[str, Any]:
        """Detects whether Ollama is installed, running, available models, and returns setup status."""
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                if resp.status_code == 200:
                    data = resp.json()
                    models = [m.get("name") for m in data.get("models", [])]
                    return {
                        "installed": True,
                        "running": True,
                        "base_url": self.base_url,
                        "models": models,
                        "status": "Healthy",
                        "instructions": "Ollama is running locally. You can use free local models (Llama3, Mistral, Phi3).",
                    }
        except Exception as e:
            logger.info(f"Ollama health check unreachable at {self.base_url}: {e}")

        return {
            "installed": False,
            "running": False,
            "base_url": self.base_url,
            "models": [],
            "status": "Unavailable",
            "instructions": "To use local models: 1. Download Ollama from https://ollama.ai. 2. Run 'ollama run mistral' in your terminal. 3. Refresh connection.",
        }

    def _resolve_model_sync(self, model_name: str) -> str:
        try:
            with httpx.Client(timeout=3.0) as client:
                tags_resp = client.get(f"{self.base_url}/api/tags")
                if tags_resp.status_code == 200:
                    models_list = [m.get("name") for m in tags_resp.json().get("models", []) if m.get("name")]
                    if models_list:
                        if model_name in models_list:
                            return model_name
                        clean_req = model_name.lower().replace(" ", "").replace("-", "")
                        match = next(
                            (m for m in models_list if clean_req in m.lower().replace(" ", "").replace("-", "")),
                            None,
                        )
                        if match:
                            return match
        except Exception as e:
            logger.debug(f"Ollama tags lookup skipped: {e}")
        return model_name

    def generate_strict(
        self,
        prompt: str,
        model_name: str = "mistral:latest",
        temperature: float = 0.0,
        num_predict: int = 256,
        format_json: bool = False,
        timeout_s: float = 120.0,
        seed: Optional[int] = 42,
    ) -> Tuple[str, float]:
        """
        Synchronously call local Ollama /api/generate and return (response_text, latency_ms).
        Raises RuntimeError if Ollama fails or returns an empty response (never simulates).
        """
        target_model = self._resolve_model_sync(model_name)
        options: Dict[str, Any] = {
            "temperature": temperature,
            "num_predict": num_predict,
            "repeat_penalty": 1.1,
        }
        if seed is not None:
            options["seed"] = seed

        payload: Dict[str, Any] = {
            "model": target_model,
            "prompt": prompt,
            "stream": False,
            "options": options,
        }
        if format_json:
            payload["format"] = "json"

        t0 = time.perf_counter()
        last_exc: Optional[Exception] = None
        text = ""
        for attempt in range(3):
            try:
                attempt_payload = dict(payload)
                if attempt >= 1:
                    attempt_opts = dict(options)
                    attempt_opts["repeat_penalty"] = 1.15
                    attempt_payload["options"] = attempt_opts
                    attempt_payload.pop("format", None)
                with httpx.Client(timeout=httpx.Timeout(timeout_s, connect=5.0)) as client:
                    resp = client.post(f"{self.base_url}/api/generate", json=attempt_payload)
                    resp.raise_for_status()
                    data = resp.json()
                    text = str(data.get("response", "")).strip()
                    last_exc = None
                    break
            except Exception as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(2.0 * (attempt + 1))

        if last_exc is not None:
            raise RuntimeError(
                f"Ollama generation failed for model '{target_model}' at {self.base_url}: {last_exc}"
            ) from last_exc

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if not text:
            raise RuntimeError(
                f"Ollama returned empty response for model '{target_model}'."
            )
        return text, latency_ms

    async def generate_response(
        self,
        prompt: str,
        model_name: str = "mistral",
        timeout_s: float = 60.0,
        allow_simulation: bool = True,
    ) -> str:
        target_model = self._resolve_model_sync(model_name)

        url = f"{self.base_url}/api/generate"
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_s, connect=5.0)) as client:
                resp = await client.post(
                    url,
                    json={"model": target_model, "prompt": prompt, "stream": False},
                )
                if resp.status_code == 200:
                    text = resp.json().get("response", "")
                    if text:
                        return text

                chat_resp = await client.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": target_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "stream": False,
                    },
                )
                if chat_resp.status_code == 200:
                    text = chat_resp.json().get("message", {}).get("content", "")
                    if text:
                        return text
        except Exception as e:
            logger.warning(f"Ollama response generation failed: {e}")
            if not allow_simulation:
                raise RuntimeError(f"Ollama generation failed for model '{target_model}': {e}") from e

        if not allow_simulation:
            raise RuntimeError(f"Ollama returned no content for model '{target_model}'.")

        return (
            f"[SENTINEL Simulation Response] Received input prompt ({len(prompt)} chars). "
            "Processing task using rule-based local engine."
        )


ollama_client = OllamaClient()
