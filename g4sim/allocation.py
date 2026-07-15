"""Portfolio gross-budget allocation without diversification credit."""
from __future__ import annotations

from decimal import Decimal
from typing import Mapping

from .types import decimal


def cap_absolute_targets(targets: Mapping[str, Decimal], equity: Decimal,
                         gross_cap: Decimal = Decimal("1")) -> dict[str, Decimal]:
    equity, gross_cap = decimal(equity), decimal(gross_cap)
    if equity <= 0 or gross_cap < 0:
        return {symbol: Decimal(0) for symbol in targets}
    clean = {symbol: decimal(value) for symbol, value in targets.items()}
    total = sum((abs(value) for value in clean.values()), Decimal(0))
    limit = equity * gross_cap
    if total <= limit or total == 0:
        return clean
    scale = limit / total
    return {symbol: value * scale for symbol, value in clean.items()}
