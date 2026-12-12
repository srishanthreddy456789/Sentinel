import logging
from typing import Optional
import httpx

from ai.llm.ollama_client import OllamaClient, ollama_client

logger = logging.getLogger(__name__)


class PromptHealer:
    """Generates candidate improved prompts when PROMPT_QUALITY or faithfulness failure is diagnosed."""

    def __init__(
        self,
        client: Optional[OllamaClient] = None,
        default_model: str = "llama3.2:1b",
    ):
        self.client = client or ollama_client
        self.default_model = default_model

    def _build_meta_prompt(
        self,
        original_prompt: str,
        failing_input: str,
        failing_output: str,
        expected_output: Optional[str] = None,
        diagnosis_reason: str = "",
    ) -> str:
        return f"""You are an expert Prompt Engineer for SENTINEL Self-Healing System.
The following original prompt failed during execution:

--- ORIGINAL PROMPT ---
{original_prompt}

--- FAILING USER INPUT ---
{failing_input}

--- FAILING MODEL OUTPUT ---
{failing_output}

--- EXPECTED OUTPUT (IF AVAILABLE) ---
{expected_output or 'N/A'}

--- DIAGNOSIS REASON ---
{diagnosis_reason}

Task: Write an improved, clear, unambiguous, and strictly context-grounded system instruction prompt that fixes this failure and prevents unsupported claims.
Return ONLY the healed prompt text without commentary or markdown codeblocks."""

    @staticmethod
    def _heuristic_fallback(original_prompt: str) -> str:
        healed = original_prompt.strip()
        if "System Instructions:" not in healed:
            healed = (
                "System Instructions: Answer strictly using only facts explicitly stated in the provided context. "
                "If the answer is not in the context, state 'Information not provided.'\n\n"
                f"{healed}"
            )
        healed += (
            "\n\nAdditional Guidance: Do not extrapolate or invent dates, entities, or causal links "
            "beyond the provided context."
        )
        return healed

    def generate_healed_prompt_sync(
        self,
        original_prompt: str,
        failing_input: str,
        failing_output: str,
        expected_output: Optional[str] = None,
        diagnosis_reason: str = "",
        model_name: Optional[str] = None,
        seed: int = 42,
        allow_fallback: bool = False,
    ) -> str:
        meta_prompt = self._build_meta_prompt(
            original_prompt=original_prompt,
            failing_input=failing_input,
            failing_output=failing_output,
            expected_output=expected_output,
            diagnosis_reason=diagnosis_reason,
        )
        target_model = model_name or self.default_model
        try:
            candidate, _ = self.client.generate_strict(
                prompt=meta_prompt,
                model_name=target_model,
                temperature=0.0,
                num_predict=200,
                format_json=False,
                timeout_s=90.0,
                seed=seed,
            )
            cleaned = candidate.strip().strip("`").strip()
            if cleaned:
                return cleaned
        except Exception as e:
            if not allow_fallback:
                raise
            logger.info(
                f"Ollama unavailable for sync prompt healing ({e}). Falling back to rule-based prompt healing."
            )

        if not allow_fallback:
            raise RuntimeError("PromptHealer received empty healed prompt from Ollama.")
        return self._heuristic_fallback(original_prompt)

    async def generate_healed_prompt(
        self,
        original_prompt: str,
        failing_input: str,
        failing_output: str,
        expected_output: Optional[str] = None,
        diagnosis_reason: str = "",
        model_name: Optional[str] = None,
    ) -> str:
        meta_prompt = self._build_meta_prompt(
            original_prompt=original_prompt,
            failing_input=failing_input,
            failing_output=failing_output,
            expected_output=expected_output,
            diagnosis_reason=diagnosis_reason,
        )
        target_model = self.client._resolve_model_sync(model_name or self.default_model)
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self.client.base_url}/api/generate",
                    json={
                        "model": target_model,
                        "prompt": meta_prompt,
                        "stream": False,
                        "options": {"temperature": 0.0, "num_predict": 200, "repeat_penalty": 1.1},
                    },
                )
                if resp.status_code == 200:
                    candidate = resp.json().get("response", "").strip()
                    if candidate:
                        return candidate
        except Exception as e:
            logger.info(
                f"Ollama local LLM unavailable for prompt healing generation ({e}). "
                "Falling back to rule-based prompt healing optimizer."
            )

        return self._heuristic_fallback(original_prompt)


prompt_healer = PromptHealer()
