"""Minimal unified diff parser.

The parser extracts changed file paths, added and removed line counts and the
added line content. It is intentionally small and tolerant: it handles standard
`git diff` output well enough to drive analysis without external dependencies.
"""

from __future__ import annotations

from ..models import DiffFile


def parse_diff(diff_text: str) -> list[DiffFile]:
    files: list[DiffFile] = []
    current: DiffFile | None = None
    added_buffer: list[str] = []

    def flush() -> None:
        nonlocal current, added_buffer
        if current is not None:
            current.added_text = "\n".join(added_buffer)
            files.append(current)
        added_buffer = []

    for line in diff_text.splitlines():
        if line.startswith("diff --git"):
            flush()
            path = _path_from_diff_header(line)
            current = DiffFile(path=path)
            continue
        if current is None:
            continue
        if line.startswith("+++ "):
            new_path = line[4:].strip()
            if new_path not in ("/dev/null",):
                current.path = _strip_prefix(new_path)
            continue
        if line.startswith("--- "):
            continue
        if line.startswith("@@"):
            continue
        if line.startswith("+"):
            current.added_lines += 1
            added_buffer.append(line[1:])
        elif line.startswith("-"):
            current.removed_lines += 1

    flush()
    return files


def _path_from_diff_header(line: str) -> str:
    # Format: diff --git a/path b/path
    parts = line.split()
    if len(parts) >= 4:
        return _strip_prefix(parts[3])
    return "unknown"


def _strip_prefix(path: str) -> str:
    for prefix in ("a/", "b/"):
        if path.startswith(prefix):
            return path[len(prefix):]
    return path
