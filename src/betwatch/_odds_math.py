"""Zero-wire-cost decimal odds formatters and market-margin math helpers.

The Betwatch API transmits strictly decimal odds (`float`). Use these helpers
locally to convert to American or UK fractional display formats, compute
implied probabilities and market overrounds, or devig a set of market prices
into fair probabilities summing to `1.0`.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from fractions import Fraction
from typing import Literal


def _validate_decimal_odds(decimal_odds: float, *, allow_one: bool = False) -> float:
    if isinstance(decimal_odds, bool) or not isinstance(decimal_odds, (int, float)):
        raise TypeError("decimal_odds must be a real number")
    value = float(decimal_odds)
    if not math.isfinite(value):
        raise ValueError("decimal_odds must be finite")
    if allow_one:
        if value < 1.0:
            raise ValueError(f"decimal_odds must be >= 1.0 (got {decimal_odds})")
    elif value <= 1.0:
        raise ValueError(f"decimal_odds must be > 1.0 (got {decimal_odds})")
    return value


def to_american(decimal_odds: float) -> int:
    """Convert decimal odds (> 1.0) to rounded American moneyline odds.

    Examples: `2.0 -> 100`, `2.5 -> 150`, `1.5 -> -200`.
    """
    value = _validate_decimal_odds(decimal_odds)
    if value >= 2.0:
        return round((value - 1.0) * 100.0)
    return round(-100.0 / (value - 1.0))


def to_fractional(decimal_odds: float, *, max_denominator: int = 100) -> str:
    """Convert decimal odds (> 1.0) to a reduced UK/IE fractional string.

    Examples: `2.0 -> "1/1"`, `2.5 -> "3/2"`, `1.5 -> "1/2"`, `3.2 -> "11/5"`.
    For prices very close to `1.0` whose best rational approximation rounds to
    `0/1` under `max_denominator`, clamps the numerator to `1` (`1/{max_denominator}`).
    """
    if max_denominator < 1:
        raise ValueError("max_denominator must be >= 1")
    value = _validate_decimal_odds(decimal_odds)
    frac = Fraction(value - 1.0).limit_denominator(max_denominator)
    if frac.numerator == 0:
        return f"1/{max_denominator}"
    return f"{frac.numerator}/{frac.denominator}"


def implied_prob(decimal_odds: float) -> float:
    """Return raw implied probability `1 / decimal_odds` for decimal odds >= 1.0."""
    value = _validate_decimal_odds(decimal_odds, allow_one=True)
    return 1.0 / value


def overround(prices: Sequence[float]) -> float:
    """Return market overround (vig / hold) `sum(1 / p) - 1.0`.

    A fair zero-margin book (`[2.0, 2.0]`) returns `0.0`; a standard 1.91/1.91
    two-way market returns `~0.0471` (`4.71%`).
    """
    if not prices:
        raise ValueError("prices must be non-empty")
    return sum(implied_prob(price) for price in prices) - 1.0


def devig(
    prices: Sequence[float],
    *,
    method: Literal["proportional", "power"] = "proportional",
) -> list[float]:
    """Remove bookmaker overround from `prices` and return fair probabilities summing to 1.0.

    - `"proportional"` (default): normalizes raw implied probabilities `p_i / sum(p)`.
    - `"power"`: solves `sum((1 / price_i) ** k) == 1.0` for `k > 0`, which
      accounts for favorite-longshot bias across racing and sports markets.
    """
    if not prices:
        raise ValueError("prices must be non-empty")
    raw = [implied_prob(price) for price in prices]
    total = sum(raw)
    if method == "proportional":
        return [prob / total for prob in raw]
    if method != "power":
        raise ValueError(
            f"unsupported devig method {method!r} (expected 'proportional' or 'power')"
        )
    if len(raw) == 1:
        return [1.0]
    if any(prob >= 1.0 for prob in raw):
        raise ValueError("power devig requires every decimal price > 1.0")
    if math.isclose(total, 1.0, rel_tol=1e-12, abs_tol=1e-12):
        return raw

    # Bisect f(k) = sum(p_i ** k) - 1.0 (strictly decreasing in k > 0).
    lo = 0.0
    hi = 1.0
    if total > 1.0:
        lo = 1.0
        hi = 2.0
        while sum(prob**hi for prob in raw) > 1.0:
            hi *= 2.0
    else:
        lo = 0.5
        hi = 1.0
        while sum(prob**lo for prob in raw) < 1.0:
            lo *= 0.5

    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if sum(prob**mid for prob in raw) > 1.0:
            lo = mid
        else:
            hi = mid
    k = 0.5 * (lo + hi)
    fair = [prob**k for prob in raw]
    fair_sum = sum(fair)
    return [prob / fair_sum for prob in fair]
