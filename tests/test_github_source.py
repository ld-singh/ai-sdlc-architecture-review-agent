import pytest

from ai_sdlc.sources.github import (
    GitHubFetchError,
    build_pr_diff_command,
    fetch_pr_diff,
)

SAMPLE_DIFF = """diff --git a/services/api/app.py b/services/api/app.py
+++ b/services/api/app.py
+    self._publish_order_created(order)
"""


def test_build_command_is_read_only():
    cmd = build_pr_diff_command("acme/orders", 42)
    assert cmd == ["gh", "pr", "diff", "42", "--repo", "acme/orders"]
    # Read-only: no write subcommands sneak in.
    for forbidden in ("merge", "comment", "review", "close", "edit"):
        assert forbidden not in cmd


def test_fetch_uses_injected_runner():
    captured = {}

    def fake_runner(command):
        captured["command"] = command
        return SAMPLE_DIFF

    diff = fetch_pr_diff("acme/orders", 42, runner=fake_runner)
    assert "publish_order_created" in diff
    assert captured["command"] == ["gh", "pr", "diff", "42", "--repo", "acme/orders"]


def test_empty_diff_raises():
    with pytest.raises(GitHubFetchError):
        fetch_pr_diff("acme/orders", 42, runner=lambda cmd: "   ")
