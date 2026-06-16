"""Markdown rendering helpers.

These helpers keep report formatting consistent and guarantee no em dash
characters leak into generated documents.
"""

from __future__ import annotations

from collections.abc import Iterable

EM_DASH = "—"


def sanitize(text: str) -> str:
    """Replace any em dash with a normal hyphen to honour the writing rule."""

    return text.replace(EM_DASH, "-")


def heading(text: str, level: int = 2) -> str:
    return f"{'#' * level} {sanitize(text)}"


def bullet_list(items: Iterable[str]) -> str:
    lines = [f"- {sanitize(item)}" for item in items]
    return "\n".join(lines) if lines else "- None identified."


def numbered_list(items: Iterable[str]) -> str:
    lines = [f"{i}. {sanitize(item)}" for i, item in enumerate(items, start=1)]
    return "\n".join(lines) if lines else "1. None identified."


def table(headers: list[str], rows: list[list[str]]) -> str:
    if not rows:
        return "_No rows._"
    head = "| " + " | ".join(sanitize(h) for h in headers) + " |"
    sep = "| " + " | ".join("---" for _ in headers) + " |"
    body = [
        "| " + " | ".join(sanitize(str(cell)) for cell in row) + " |" for row in rows
    ]
    return "\n".join([head, sep, *body])


def join_sections(sections: list[str]) -> str:
    return sanitize("\n\n".join(s.strip() for s in sections if s and s.strip()) + "\n")
