"""LLM provider abstraction.

Three modes are supported:

1. mock: deterministic local responses so the demo runs offline without keys.
2. openai: uses an OpenAI-compatible API when configured.
3. anthropic: optional implementation with a clear extension point.

The default mode is mock. Agents call `complete` for free-form narrative and
`complete_json` for structured output. `complete_json` applies a schema guardrail:
it validates the parsed payload, retries with corrective feedback on failure and
falls back to a caller-provided deterministic payload if the model cannot comply.
Token usage is tracked for cost and latency accounting.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .config import Settings
from .guardrails import GuardrailError, parse_json_lenient, validate
from .tools.token_estimator import estimate_tokens


@dataclass
class LLMResult:
    text: str
    prompt_tokens: int
    completion_tokens: int


@dataclass
class StructuredResult:
    payload: dict[str, Any]
    prompt_tokens: int
    completion_tokens: int
    used_fallback: bool
    attempts: int


class LLMClient:
    """Thin wrapper that selects a provider and tracks usage and guardrail stats."""

    def __init__(self, settings: Settings, max_structured_attempts: int = 3) -> None:
        self.settings = settings
        self.provider = settings.provider
        self.max_structured_attempts = max_structured_attempts
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.structured_calls = 0
        self.guardrail_fallbacks = 0

    # ------------------------------------------------------------------
    # Free-form completion
    # ------------------------------------------------------------------
    def complete(self, system: str, prompt: str) -> LLMResult:
        if self.provider == "openai":
            result = self._complete_openai(system, prompt)
        elif self.provider == "anthropic":
            result = self._complete_anthropic(system, prompt)
        else:
            result = self._complete_mock(system, prompt)
        self.total_prompt_tokens += result.prompt_tokens
        self.total_completion_tokens += result.completion_tokens
        return result

    # ------------------------------------------------------------------
    # Structured completion with a schema guardrail
    # ------------------------------------------------------------------
    def complete_json(
        self,
        system: str,
        prompt: str,
        schema: dict,
        fallback: dict,
    ) -> StructuredResult:
        """Return a schema-valid payload.

        Mock mode returns the deterministic fallback directly: the fallback is the
        baseline analysis, which also acts as the safe default for real providers.
        Real providers are asked for JSON, validated, and retried with the specific
        errors. If every attempt fails the guardrail, the fallback is used.
        """

        self.structured_calls += 1

        if self.provider == "mock":
            errors = validate(fallback, schema)
            if errors:  # Defensive: the baseline should always be valid.
                raise GuardrailError(errors)
            prompt_tokens = estimate_tokens(system) + estimate_tokens(prompt)
            completion_tokens = estimate_tokens(json.dumps(fallback))
            self.total_prompt_tokens += prompt_tokens
            self.total_completion_tokens += completion_tokens
            return StructuredResult(fallback, prompt_tokens, completion_tokens, False, 1)

        last_errors: list[str] = []
        working_prompt = prompt
        for attempt in range(1, self.max_structured_attempts + 1):
            raw = self.complete(system=_json_system(system, schema), prompt=working_prompt)
            try:
                payload = parse_json_lenient(raw.text)
                errors = validate(payload, schema)
            except (json.JSONDecodeError, ValueError) as exc:
                payload, errors = None, [f"invalid JSON: {exc}"]
            if not errors and isinstance(payload, dict):
                return StructuredResult(
                    payload, raw.prompt_tokens, raw.completion_tokens, False, attempt
                )
            last_errors = errors
            working_prompt = (
                f"{prompt}\n\nThe previous response failed validation with these errors:\n"
                + "\n".join(f"- {e}" for e in errors)
                + "\nReturn corrected JSON only."
            )

        # Guardrail tripped: fall back to the deterministic baseline.
        self.guardrail_fallbacks += 1
        return StructuredResult(fallback, 0, 0, True, self.max_structured_attempts)

    # ------------------------------------------------------------------
    # Mock provider
    # ------------------------------------------------------------------
    def _complete_mock(self, system: str, prompt: str) -> LLMResult:
        summary = _deterministic_summary(prompt)
        prompt_tokens = estimate_tokens(system) + estimate_tokens(prompt)
        completion_tokens = estimate_tokens(summary)
        return LLMResult(summary, prompt_tokens, completion_tokens)

    # ------------------------------------------------------------------
    # OpenAI provider
    # ------------------------------------------------------------------
    def _complete_openai(self, system: str, prompt: str) -> LLMResult:
        if not self.settings.openai_api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not set. Configure it or use AI_SDLC_LLM_PROVIDER=mock."
            )
        try:
            from openai import OpenAI  # type: ignore
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError(
                "The openai package is not installed. Install with: pip install '.[openai]'"
            ) from exc

        client = OpenAI(api_key=self.settings.openai_api_key)
        response = client.chat.completions.create(
            model=self.settings.openai_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
        )
        text = response.choices[0].message.content or ""
        usage = getattr(response, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", estimate_tokens(system + prompt))
        completion_tokens = getattr(usage, "completion_tokens", estimate_tokens(text))
        return LLMResult(text, prompt_tokens, completion_tokens)

    # ------------------------------------------------------------------
    # Anthropic provider
    # ------------------------------------------------------------------
    def _complete_anthropic(self, system: str, prompt: str) -> LLMResult:
        if not self.settings.anthropic_api_key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Configure it or use AI_SDLC_LLM_PROVIDER=mock."
            )
        try:
            import anthropic  # type: ignore
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError(
                "The anthropic package is not installed. Install with: pip install '.[anthropic]'"
            ) from exc

        client = anthropic.Anthropic(api_key=self.settings.anthropic_api_key)
        message = client.messages.create(
            model=self.settings.anthropic_model,
            max_tokens=1500,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(block.text for block in message.content if hasattr(block, "text"))
        usage = getattr(message, "usage", None)
        prompt_tokens = getattr(usage, "input_tokens", estimate_tokens(system + prompt))
        completion_tokens = getattr(usage, "output_tokens", estimate_tokens(text))
        return LLMResult(text, prompt_tokens, completion_tokens)


def _json_system(system: str, schema: dict) -> str:
    return (
        f"{system}\n\nRespond with a single JSON object only, no prose and no code "
        f"fences. The object must conform to this JSON schema:\n{json.dumps(schema)}"
    )


def _deterministic_summary(prompt: str) -> str:
    """Build a stable narrative paragraph from the prompt key points."""

    keypoints: list[str] = []
    subject = "the proposed change"
    for line in prompt.splitlines():
        stripped = line.strip()
        if stripped.startswith("KEYPOINTS:"):
            raw = stripped.split(":", 1)[1]
            keypoints = [p.strip() for p in raw.split(";") if p.strip()]
        elif stripped.startswith("SUBJECT:"):
            subject = stripped.split(":", 1)[1].strip() or subject

    if not keypoints:
        return (
            f"This review assesses {subject}. No additional narrative signals were "
            "supplied, so the structured findings below carry the full assessment."
        )

    joined = ", ".join(keypoints[:-1])
    if len(keypoints) > 1:
        body = f"{joined} and {keypoints[-1]}"
    else:
        body = keypoints[0]
    return (
        f"This review assesses {subject}. The analysis highlights {body}. "
        "Each point is expanded in the structured sections below and should be "
        "confirmed by a human reviewer before delivery."
    )
