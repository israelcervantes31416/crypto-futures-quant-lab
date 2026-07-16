"""Independent synthetic fixtures for v2.1 tests; no market data."""
from __future__ import annotations

from decimal import Decimal

from g5eval.v2_1.engine import Bar, FundingEvent


def synthetic_bars(*, interval: str, count: int, warmup_count: int,
                   future_mutation_from: int | None = None) -> list[Bar]:
    step = 14_400_000 if interval == "4h" else 86_400_000
    start = 1_600_000_000_000
    result: list[Bar] = []
    for symbol_index, symbol in enumerate(("BTCUSDT", "ETHUSDT")):
        base = Decimal("100") if symbol == "BTCUSDT" else Decimal("50")
        for index in range(count):
            trend = Decimal(index) / Decimal("100")
            wobble = Decimal((index % 11) - 5) / Decimal("1000")
            close = base + trend + wobble
            if future_mutation_from is not None and index >= future_mutation_from:
                close += Decimal("500") + Decimal(index)
            event_time = start + (index + 1) * step
            result.append(Bar(
                symbol=symbol, interval=interval, event_time=event_time,
                available_time=event_time + 120_000, close=close,
                quote_volume=Decimal("100000000"),
                record_id=f"{interval}-{symbol}-{index}",
                partition="warmup" if index < warmup_count else "development"))
    return result


def synthetic_funding(*, count_4h: int) -> list[FundingEvent]:
    start = 1_600_000_000_000
    result: list[FundingEvent] = []
    for index in range(1, count_4h + 1, 2):
        event_time = start + index * 14_400_000
        for symbol in ("BTCUSDT", "ETHUSDT"):
            base = Decimal("100") if symbol == "BTCUSDT" else Decimal("50")
            mark = base + Decimal(index) / Decimal("100")
            result.append(FundingEvent(
                symbol=symbol, event_time=event_time,
                available_time=event_time, rate=Decimal("0.0001"),
                mark_price=mark, record_id=f"funding-{symbol}-{index}",
                partition="warmup" if index < 540 else "development"))
    return result


def complete_synthetic_inputs() -> tuple[list[Bar], list[FundingEvent]]:
    bars = synthetic_bars(interval="4h", count=600, warmup_count=540)
    bars += synthetic_bars(interval="1d", count=100, warmup_count=90)
    return bars, synthetic_funding(count_4h=600)
