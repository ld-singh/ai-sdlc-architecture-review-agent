"""Schema guardrails for structured LLM output.

Real models can return malformed or off-contract JSON. The guardrail validates a
parsed payload against a small JSON-Schema subset and reports the specific
violations so the caller can retry with corrective feedback or fall back to a
safe deterministic payload. This keeps no hard dependency on a schema library.

Supported subset: object, array, string, integer, number, boolean, required,
properties, items and enum. That covers the agent and judge contracts here.
"""

from __future__ import annotations

import json
from typing import Any

_TYPE_CHECKS = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
}


class GuardrailError(ValueError):
    """Raised when structured output cannot be coerced to the schema."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("; ".join(errors))


def validate(payload: Any, schema: dict, path: str = "$") -> list[str]:
    """Return a list of human-readable validation errors. Empty means valid."""

    errors: list[str] = []
    expected_type = schema.get("type")
    if expected_type:
        checker = _TYPE_CHECKS.get(expected_type)
        if checker and not checker(payload):
            errors.append(f"{path}: expected {expected_type}, got {type(payload).__name__}")
            return errors

    if expected_type == "object":
        for key in schema.get("required", []):
            if key not in payload:
                errors.append(f"{path}: missing required field '{key}'")
        for key, subschema in schema.get("properties", {}).items():
            if key in payload:
                errors.extend(validate(payload[key], subschema, f"{path}.{key}"))

    if expected_type == "array":
        item_schema = schema.get("items")
        if item_schema:
            for index, item in enumerate(payload):
                errors.extend(validate(item, item_schema, f"{path}[{index}]"))

    enum = schema.get("enum")
    if enum is not None and payload not in enum:
        errors.append(f"{path}: value '{payload}' not in {enum}")

    return errors


def parse_json_lenient(text: str) -> Any:
    """Parse JSON, tolerating code fences and surrounding prose from a model."""

    cleaned = text.strip()
    if cleaned.startswith("```"):
        # Drop the opening fence (optionally with a language tag) and closing fence.
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
        if cleaned.rstrip().endswith("```"):
            cleaned = cleaned.rstrip()[: -3]
    cleaned = cleaned.strip()
    # If there is leading or trailing prose, isolate the outermost JSON object.
    if not cleaned.startswith("{"):
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


# ----------------------------------------------------------------------
# Schemas used by agents and evals
# ----------------------------------------------------------------------
FINDINGS_SCHEMA: dict = {
    "type": "object",
    "required": ["findings"],
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "title", "severity", "detail"],
                "properties": {
                    "id": {"type": "string"},
                    "title": {"type": "string"},
                    "severity": {
                        "type": "string",
                        "enum": ["info", "low", "medium", "high", "critical"],
                    },
                    "detail": {"type": "string"},
                    "sources": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "affected_components": {"type": "array", "items": {"type": "string"}},
        "observability_requirements": {"type": "array", "items": {"type": "string"}},
    },
}

JUDGE_SCHEMA: dict = {
    "type": "object",
    "required": ["scores"],
    "properties": {
        "scores": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "score"],
                "properties": {
                    "id": {"type": "string"},
                    "score": {"type": "integer"},
                    "rationale": {"type": "string"},
                },
            },
        }
    },
}
