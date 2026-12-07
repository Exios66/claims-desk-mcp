"""USD per million tokens, used when a provider doesn't report the cost of a call itself.

Claude ids: Anthropic first-party list prices (checked 2026-11-03 in the claude-api reference). Cache writes
bill at 1.25x input (5-minute TTL) and cache reads at 0.1x input.

OpenRouter ids: list prices on each model's OpenRouter page (checked 2026-12-06). OpenRouter runs normally use
the cost OpenRouter reports for each call instead (see `episode_cost`); these are the fallback and the basis
for estimates. Models not listed here (for example a model of your own) rely on the reported cost alone.
"""

from __future__ import annotations

from typing import Any

PRICES: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    # OpenRouter
    "anthropic/claude-haiku-5.5": (0.10, 0.50),
    "anthropic/claude-sonnet-5.5": (2.00, 10.00),
    "qwen/qwen4-35b-a3b": (0.06, 0.36),  # first-party Alibaba route; cheapest routes list $0.04 / $0.25
}


def cost_usd(
    model: str, input_tokens: int, output_tokens: int, cache_read: int = 0, cache_write: int = 0
) -> float | None:
    if model not in PRICES:
        return None
    pin, pout = PRICES[model]
    return (input_tokens * pin + cache_write * pin * 1.25 + cache_read * pin * 0.1 + output_tokens * pout) / 1e6


def episode_cost(model: str, usage: dict[str, Any]) -> float | None:
    """Cost of one episode: each call's reported cost, plus list-price cost for calls that reported tokens only.

    None means the cost is unknown (a call returned neither cost nor tokens, or a call needs a price this table
    doesn't have), which `evals.run` treats as a reason to stop when a spend cap is set. Backends that don't count
    calls (the Anthropic one) are priced from their token totals.
    """
    if usage.get("model_calls", 0):
        if usage.get("unaccounted_calls", 0):
            return None
        total = float(usage.get("reported_cost_usd", 0.0))
        ui, uo = usage.get("unreported_input_tokens", 0), usage.get("unreported_output_tokens", 0)
        if ui or uo:
            fallback = cost_usd(model, ui, uo)
            if fallback is None:
                return None
            total += fallback
        return total
    if not usage.get("input_tokens") and not usage.get("output_tokens"):
        return 0.0  # no model call completed, so nothing was billed
    return cost_usd(model, usage.get("input_tokens", 0), usage.get("output_tokens", 0),
                    usage.get("cache_read_tokens", 0), usage.get("cache_write_tokens", 0))
