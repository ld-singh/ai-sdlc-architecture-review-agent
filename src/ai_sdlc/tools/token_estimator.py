"""Lightweight token and cost estimation.

The estimator uses a characters-per-token heuristic. It is deliberately simple
so the project has no tokenizer dependency. Real providers report exact usage
through their APIs, which the LLM client prefers when available.

Pricing is keyed by model so the cost model can reason about tiering (cheap model
for low risk changes, larger model for high risk changes). The numbers are
indicative planning figures, not billing data. Mock mode is treated as free.
"""

from __future__ import annotations

# Approximate average characters per token for English plus code.
CHARS_PER_TOKEN = 4

# Indicative planning prices in USD per 1000 tokens (prompt, completion).
# Treat these as planning numbers for the cost model, not billing figures.
MODEL_PRICES: dict[str, tuple[float, float]] = {
    "mock-deterministic-v1": (0.0, 0.0),
    # Anthropic Claude tiers.
    "claude-haiku-4-5-20251001": (0.001, 0.005),
    "claude-sonnet-4-6": (0.003, 0.015),
    "claude-opus-4-8": (0.015, 0.075),
    # OpenAI tiers.
    "gpt-4o-mini": (0.00015, 0.0006),
    "gpt-4o": (0.0025, 0.01),
}

# Fallback prices when a specific model is unknown, keyed by provider.
PROVIDER_PRICES: dict[str, tuple[float, float]] = {
    "mock": (0.0, 0.0),
    "openai": (0.00015, 0.0006),
    "anthropic": (0.001, 0.005),
}

# Relative capability tier, used by the model comparison to recommend escalation.
MODEL_TIER: dict[str, int] = {
    "mock-deterministic-v1": 0,
    "gpt-4o-mini": 1,
    "claude-haiku-4-5-20251001": 1,
    "gpt-4o": 2,
    "claude-sonnet-4-6": 2,
    "claude-opus-4-8": 3,
}


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text) // CHARS_PER_TOKEN)


def _prices(provider: str, model: str | None) -> tuple[float, float]:
    if model and model in MODEL_PRICES:
        return MODEL_PRICES[model]
    return PROVIDER_PRICES.get(provider, (0.0, 0.0))


def estimate_cost_usd(
    provider: str,
    prompt_tokens: int,
    completion_tokens: int,
    model: str | None = None,
) -> float:
    prompt_price, completion_price = _prices(provider, model)
    cost = (prompt_tokens / 1000.0) * prompt_price
    cost += (completion_tokens / 1000.0) * completion_price
    return round(cost, 6)
