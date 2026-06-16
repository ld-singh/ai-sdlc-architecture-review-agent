"""Load relevant repository files for context retrieval.

The loader walks a fixed set of glob targets that matter for architecture and
delivery review. Binary and oversized files are skipped. The set is easy to
extend as the sample repo grows.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# Globs that influence architecture, CI/CD, security and operations decisions.
TARGET_GLOBS = [
    "README.md",
    "docs/adr/*.md",
    "docs/runbooks/*.md",
    ".github/workflows/*.yaml",
    ".github/workflows/*.yml",
    "infra/terraform/*.tf",
    "infra/k8s/*.yaml",
    "infra/k8s/*.yml",
    "services/*/README.md",
    "services/*/*.py",
]

MAX_FILE_BYTES = 200_000


@dataclass
class RepoFile:
    path: str  # repo-relative path
    text: str


def load_repo_files(repo_path: str | Path) -> list[RepoFile]:
    root = Path(repo_path)
    if not root.exists():
        raise FileNotFoundError(f"Repository path does not exist: {root}")

    seen: set[Path] = set()
    files: list[RepoFile] = []
    for pattern in TARGET_GLOBS:
        for match in sorted(root.glob(pattern)):
            if not match.is_file() or match in seen:
                continue
            seen.add(match)
            try:
                if match.stat().st_size > MAX_FILE_BYTES:
                    continue
                text = match.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            files.append(RepoFile(path=str(match.relative_to(root)), text=text))
    return files
