"""Read-only GitHub pull request source.

This adapter fetches a pull request diff through the GitHub CLI (`gh`). It is
strictly read-only: it runs `gh pr diff`, which never writes, comments or merges.
This is the dry-run extension point. Any future write action (posting a review
comment) must stay behind the human approval gate and be added deliberately.

The subprocess runner is injectable so the command construction can be tested
without invoking `gh`.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable

Runner = Callable[[list[str]], str]


class GitHubFetchError(RuntimeError):
    """Raised when a pull request diff cannot be fetched."""


def build_pr_diff_command(repo_slug: str, pr_number: int) -> list[str]:
    """Build the read-only gh command for a pull request diff."""

    return ["gh", "pr", "diff", str(pr_number), "--repo", repo_slug]


def _default_runner(command: list[str]) -> str:
    if shutil.which(command[0]) is None:
        raise GitHubFetchError(
            "The GitHub CLI 'gh' is not installed or not on PATH. Install it from "
            "https://cli.github.com/ and run 'gh auth login', or use a local --diff file."
        )
    try:
        result = subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as exc:  # pragma: no cover - needs gh
        message = exc.stderr.strip() or str(exc)
        raise GitHubFetchError(
            f"gh failed to fetch the pull request diff: {message}. "
            "Confirm the repo slug, the PR number and that 'gh auth login' has run."
        ) from exc
    return result.stdout


def fetch_pr_diff(
    repo_slug: str,
    pr_number: int,
    runner: Runner | None = None,
) -> str:
    """Fetch a unified diff for a pull request. Read-only.

    repo_slug is "owner/name". Returns the raw unified diff text, which feeds the
    same review pipeline as a local diff file.
    """

    run = runner or _default_runner
    diff = run(build_pr_diff_command(repo_slug, pr_number))
    if not diff.strip():
        raise GitHubFetchError(
            f"The diff for {repo_slug}#{pr_number} was empty. Confirm the PR exists and has changes."
        )
    return diff
