from ai_sdlc.config import Settings
from ai_sdlc.guardrails import (
    FINDINGS_SCHEMA,
    GuardrailError,
    parse_json_lenient,
    validate,
)
from ai_sdlc.llm import LLMClient


def test_validate_accepts_well_formed_findings():
    payload = {
        "findings": [
            {"id": "A1", "title": "t", "severity": "high", "detail": "d", "sources": []}
        ],
        "affected_components": ["api"],
        "observability_requirements": ["lag"],
    }
    assert validate(payload, FINDINGS_SCHEMA) == []


def test_validate_reports_missing_field_and_bad_enum():
    payload = {"findings": [{"id": "A1", "title": "t", "severity": "urgent"}]}
    errors = validate(payload, FINDINGS_SCHEMA)
    assert any("missing required field 'detail'" in e for e in errors)
    assert any("not in" in e for e in errors)


def test_parse_json_lenient_strips_code_fences_and_prose():
    text = "Here is the result:\n```json\n{\"findings\": []}\n```\nThanks."
    assert parse_json_lenient(text) == {"findings": []}


def test_mock_complete_json_returns_fallback_and_counts_tokens():
    llm = LLMClient(Settings(provider="mock"))
    fallback = {"findings": [], "affected_components": [], "observability_requirements": []}
    result = llm.complete_json("sys", "prompt", FINDINGS_SCHEMA, fallback)
    assert result.payload == fallback
    assert result.used_fallback is False
    assert llm.structured_calls == 1
    assert result.prompt_tokens > 0


def test_mock_complete_json_rejects_invalid_fallback():
    llm = LLMClient(Settings(provider="mock"))
    bad_fallback = {"findings": [{"id": "x"}]}  # missing required fields
    try:
        llm.complete_json("sys", "prompt", FINDINGS_SCHEMA, bad_fallback)
    except GuardrailError as exc:
        assert exc.errors
    else:
        raise AssertionError("expected GuardrailError for invalid fallback")
