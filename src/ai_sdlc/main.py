"""Command line interface for the AI-SDLC review agent.

Commands:

    ai-sdlc review-issue --repo <path> --issue <file>
    ai-sdlc review-pr    --repo <path> --diff  <file>
    ai-sdlc eval         --cases <file>

The default LLM provider is mock, so every command runs offline without keys.
"""

from __future__ import annotations

from pathlib import Path

import typer

from .benchmarks import DEFAULT_SPECS, BenchSpec, run_comparison, write_comparison
from .config import Settings
from .evals.runner import format_summary, run_eval
from .graph import run_review, write_outputs
from .sources.github import GitHubFetchError, fetch_pr_diff

app = typer.Typer(
    add_completion=False,
    help="Agentic SDLC review: turn an issue or PR diff into an architecture decision pack.",
)

DEFAULT_OUTPUT_DIR = "outputs"


def _print_run_banner(settings: Settings) -> None:
    typer.echo(
        f"AI-SDLC review agent. Provider: {settings.provider}. Model: {settings.model_name}. "
        f"Orchestrator: {settings.orchestrator}. Retriever: {settings.retriever}."
    )


def _report_result(result, output_dir: str) -> None:
    written = write_outputs(result, output_dir)
    typer.echo("")
    typer.echo("Generated outputs:")
    for path in written:
        typer.echo(f"  - {path}")
    typer.echo("")
    metrics = result.run_metrics_json
    typer.echo(
        "Metrics: "
        f"agents={metrics['agents_executed']} "
        f"chunks={metrics['retrieved_chunks']} "
        f"critical_risks={metrics['critical_risks']} "
        f"latency_ms={metrics['total_latency_ms']} "
        f"cost_usd={metrics['estimated_cost_usd']}"
    )
    typer.echo("")
    if result.state.human_approval_required:
        typer.secho(
            "HUMAN APPROVAL REQUIRED: critical or high severity risks were found. "
            "Review outputs/pr-review-comment.md. The tool will not post or modify a real PR.",
            fg=typer.colors.YELLOW,
        )
    else:
        typer.secho(
            "Low risk. Human review still recommended before merge. "
            "The tool will not post or modify a real PR.",
            fg=typer.colors.GREEN,
        )


@app.command("review-issue")
def review_issue(
    repo: Path = typer.Option(..., exists=True, file_okay=False, help="Path to the repository."),
    issue: Path = typer.Option(..., exists=True, dir_okay=False, help="Markdown issue file."),
    output_dir: str = typer.Option(DEFAULT_OUTPUT_DIR, help="Directory for generated outputs."),
) -> None:
    """Review a GitHub issue markdown file."""

    settings = Settings.from_env()
    _print_run_banner(settings)
    input_text = issue.read_text(encoding="utf-8")
    result = run_review(
        repo_path=repo,
        input_text=input_text,
        input_type="issue",
        settings=settings,
    )
    _report_result(result, output_dir)


@app.command("review-pr")
def review_pr(
    repo: Path = typer.Option(..., exists=True, file_okay=False, help="Path to the repository for context."),
    diff: Path = typer.Option(
        None, exists=True, dir_okay=False, help="Unified PR diff file (local input)."
    ),
    pr: int = typer.Option(
        None, help="Pull request number to fetch read-only via the GitHub CLI."
    ),
    github_repo: str = typer.Option(
        None, "--github-repo", help="GitHub repo slug 'owner/name' for --pr."
    ),
    output_dir: str = typer.Option(DEFAULT_OUTPUT_DIR, help="Directory for generated outputs."),
) -> None:
    """Review a pull request diff, from a local file or fetched read-only from GitHub."""

    settings = Settings.from_env()
    _print_run_banner(settings)

    if pr is not None:
        if not github_repo:
            raise typer.BadParameter("--pr requires --github-repo 'owner/name'.")
        typer.echo(f"Fetching {github_repo}#{pr} via gh (read-only, dry-run). No PR is modified.")
        try:
            diff_text = fetch_pr_diff(github_repo, pr)
        except GitHubFetchError as exc:
            typer.secho(str(exc), fg=typer.colors.RED)
            raise typer.Exit(code=1)
    elif diff is not None:
        diff_text = diff.read_text(encoding="utf-8")
    else:
        raise typer.BadParameter("Provide either --diff <file> or --pr <number> --github-repo <slug>.")

    result = run_review(
        repo_path=repo,
        input_text=diff_text,
        input_type="pr",
        settings=settings,
        diff_text=diff_text,
    )
    _report_result(result, output_dir)


@app.command("eval")
def eval_command(
    cases: Path = typer.Option(..., exists=True, dir_okay=False, help="Golden cases YAML file."),
    judge: bool = typer.Option(
        False, "--judge", help="Also run the LLM-as-judge rubric scorer on each case."
    ),
) -> None:
    """Run golden case evaluations and print a pass or fail summary."""

    settings = Settings.from_env()
    _print_run_banner(settings)
    summary = run_eval(cases, settings=settings, use_judge=judge)
    typer.echo("")
    typer.echo(format_summary(summary))
    raise typer.Exit(code=0 if summary.all_passed else 1)


@app.command("compare-models")
def compare_models_command(
    repo: Path = typer.Option(..., exists=True, file_okay=False, help="Path to the repository."),
    issue: Path = typer.Option(None, exists=True, dir_okay=False, help="Markdown issue file."),
    diff: Path = typer.Option(None, exists=True, dir_okay=False, help="Unified PR diff file."),
    models: str = typer.Option(
        "", help="Comma-separated model names to compare. Defaults to three Claude tiers."
    ),
    output_dir: str = typer.Option(DEFAULT_OUTPUT_DIR, help="Directory for the comparison output."),
) -> None:
    """Compare cost and latency for the same review across model tiers."""

    if issue is None and diff is None:
        raise typer.BadParameter("Provide either --issue or --diff.")

    settings = Settings.from_env()
    _print_run_banner(settings)

    if models.strip():
        specs = [
            BenchSpec(label=name.strip(), provider="mock", model=name.strip())
            for name in models.split(",")
            if name.strip()
        ]
    else:
        specs = DEFAULT_SPECS

    if diff is not None:
        diff_text = diff.read_text(encoding="utf-8")
        input_text, input_type = diff_text, "pr"
    else:
        input_text, input_type, diff_text = issue.read_text(encoding="utf-8"), "issue", None

    report = run_comparison(
        repo_path=repo,
        input_text=input_text,
        input_type=input_type,
        specs=specs,
        diff_text=diff_text,
    )
    written = write_comparison(report, input_type, output_dir)

    typer.echo("")
    typer.echo("Model comparison:")
    for row in report.rows:
        typer.echo(
            f"  - {row.label} ({row.model}): "
            f"cost_usd={row.estimated_cost_usd:.6f} "
            f"latency_ms={row.latency_ms} "
            f"critical_risks={row.critical_risks}"
        )
    typer.echo("")
    typer.echo(report.recommendation)
    typer.echo("")
    typer.echo("Written:")
    for path in written:
        typer.echo(f"  - {path}")


if __name__ == "__main__":
    app()
