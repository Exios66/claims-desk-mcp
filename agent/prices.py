"""USD per million tokens, Anthropic first-party list prices (checked 2026-12-07 in the claude-api reference).

Each entry is (input, output, cache read). Cache reads are no longer a fixed share of the input price:
Claude Opus 5.5 and Claude Sonnet 5.5 bill them at 0.05x input ($0.20 and $0.10), Claude Haiku 5.5 at the
usual 0.1x. Cache writes bill at 1.25x input (5-minute TTL), which is the TTL the harness uses.

Claude Haiku 5.5's prices are for prompts of 100K tokens or fewer; eval prompts stay far below that.
"""

PRICES: dict[str, tuple[float, float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
}
CACHE_WRITE_MULTIPLIER = 1.25


def list_prices(model: str) -> tuple[float, float, float] | None:
    """(input, output, cache read) in USD per million tokens: direct Anthropic models, then the OpenRouter roster."""
    if model in PRICES:
        return PRICES[model]
    from evals.registry import roster

    m = roster().get(model)
    if m is None:
        return None
    return m.price_input, m.price_output, m.price_cache_read if m.price_cache_read is not None else m.price_input


def cost_usd(
    model: str, input_tokens: int, output_tokens: int, cache_read: int = 0, cache_write: int = 0
) -> float | None:
    """List-price cost. `input_tokens` excludes cached tokens, which are passed as `cache_read`."""
    prices = list_prices(model)
    if prices is None:
        return None
    pin, pout, pread = prices
    return (input_tokens * pin + cache_write * pin * CACHE_WRITE_MULTIPLIER + cache_read * pread
            + output_tokens * pout) / 1e6
