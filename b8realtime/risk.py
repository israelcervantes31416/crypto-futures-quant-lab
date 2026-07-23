"""Controles operativos B8; nunca sizing económico ni aumento por pérdidas."""
from __future__ import annotations

from decimal import Decimal, ROUND_CEILING


class RiskError(RuntimeError):
    pass


class RiskEngine:
    def __init__(self, kill_switch, *, max_notional=Decimal("25")) -> None:
        self.kill_switch = kill_switch
        self.max_notional = Decimal(str(max_notional))
        self.open_symbols: set[str] = set()
        self.openings = 0
        self.risk_increasing_orders = 0

    def authorize(self, *, symbol: str, notional: Decimal, risk_increasing: bool,
                  stale: bool, gap_open: bool) -> None:
        notional = Decimal(str(notional))
        if not notional.is_finite() or notional <= 0 or notional > self.max_notional:
            raise RiskError("DEMO_NOTIONAL_LIMIT")
        if risk_increasing:
            if self.kill_switch.active:
                raise RiskError("KILL_SWITCH_ACTIVE")
            if stale:
                raise RiskError("STALE_DATA")
            if gap_open:
                raise RiskError("GAP_OPEN")
            if self.openings >= 1 or self.risk_increasing_orders >= 2:
                raise RiskError("CANARY_ORDER_BUDGET")
            if self.open_symbols and symbol not in self.open_symbols:
                raise RiskError("MAX_ONE_OPEN_SYMBOL")

    def record(self, *, symbol: str, risk_increasing: bool, filled: bool) -> None:
        if risk_increasing:
            self.risk_increasing_orders += 1
            if filled:
                self.openings += 1
                self.open_symbols.add(symbol)
        elif filled:
            self.open_symbols.discard(symbol)


def ceil_to_step(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        raise RiskError("INVALID_STEP_SIZE")
    return (value / step).to_integral_value(rounding=ROUND_CEILING) * step


def minimum_demo_quantity(*, price: Decimal, min_qty: Decimal, step_size: Decimal,
                          min_notional: Decimal, hard_cap: Decimal = Decimal("25")) -> Decimal:
    values = [Decimal(str(item)) for item in (price, min_qty, step_size, min_notional, hard_cap)]
    price, min_qty, step_size, min_notional, hard_cap = values
    if any(not item.is_finite() for item in values) or price <= 0 or min_qty <= 0 or step_size <= 0:
        raise RiskError("INVALID_EXCHANGE_FILTER")
    quantity = max(min_qty, ceil_to_step(min_notional / price, step_size))
    quantity = ceil_to_step(quantity, step_size)
    if quantity * price > hard_cap:
        raise RiskError("MINIMUM_NOTIONAL_EXCEEDS_HARD_CAP")
    return quantity
