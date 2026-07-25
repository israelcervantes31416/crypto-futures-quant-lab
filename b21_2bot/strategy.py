"""Live causal implementation of the frozen R1-V02 champion."""
from __future__ import annotations

import hashlib
import math
import statistics
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from .config import canonical_json_bytes
from .market import Kline

DAY_MS = 86_400_000
HOUR_MS = 3_600_000
M15_MS = 900_000
CHAMPION_ID = "R1-V02-RANKED-B13-ENSEMBLE"
CHAMPION_CONFIG_SHA256 = (
    "be70e0f0548be8553688a29f4fe194704ce484cc979d28f4a562102ad7095b87")


@dataclass(frozen=True)
class Signal:
    symbol: str
    side: str
    native_conviction: float
    engine: str
    close_time_ms: int
    gross_edge: float
    estimated_cost: float
    net_edge: float


@dataclass(frozen=True)
class Decision:
    decision_id: str
    slot_ms: int
    champion_id: str
    ranking: tuple[Signal, ...]
    targets: dict[str, float]
    risk_fraction: dict[str, float]
    abstained: bool
    abstention_reason: str | None

    def payload(self) -> dict:
        value = asdict(self)
        value["ranking"] = [asdict(row) for row in self.ranking]
        return value


def _returns(closes: list[float]) -> list[float]:
    output = []
    for left, right in zip(closes, closes[1:]):
        if left > 0 and right > 0:
            output.append(math.log(right / left))
    return output


def _rolling_rv24(rows: list[Kline]) -> list[float]:
    returns = _returns([row.close for row in rows])
    output = []
    for end in range(96, len(returns) + 1):
        window = returns[end - 96:end]
        output.append(statistics.pstdev(window))
    return output


def _decision_id(slot_ms: int, ranking: list[Signal]) -> str:
    digest = hashlib.sha256(canonical_json_bytes({
        "champion": CHAMPION_ID,
        "slot_ms": int(slot_ms),
        "ranking": [asdict(row) for row in ranking],
    })).hexdigest()
    return f"b21-2-decision-{digest[:20]}"


class FrozenChampion:
    def __init__(self, *, z_entry=1.25, compression_factor=0.6,
                 weight=0.125, maximum_positions=3,
                 risk_per_position=0.008333333333333333,
                 symbol_order=()) -> None:
        self.z_entry = float(z_entry)
        self.compression_factor = float(compression_factor)
        self.weight = float(weight)
        self.maximum_positions = int(maximum_positions)
        self.risk_per_position = float(risk_per_position)
        self.entered_day: dict[str, int] = {}
        self.book: dict[str, Signal] = {}
        self.book_day: int | None = None
        self.symbol_index = {
            symbol: index for index, symbol in enumerate(symbol_order)}

    def evaluate(self, histories: dict[str, list[Kline]],
                 latest: dict[str, dict], slot_ms: int,
                 eligible_symbols: set[str] | None = None) -> Decision:
        day_id = int(slot_ms) // DAY_MS
        if self.book_day != day_id:
            self.book.clear()
            self.book_day = day_id
        # Exact B21 forced-flat decision: the decision at 23:45 UTC is
        # effective in the final 15m bar and closes before midnight.
        if int(slot_ms) % DAY_MS == DAY_MS - M15_MS:
            self.book.clear()
            return Decision(
                decision_id=_decision_id(slot_ms, []),
                slot_ms=int(slot_ms), champion_id=CHAMPION_ID,
                ranking=(), targets={}, risk_fraction={},
                abstained=True, abstention_reason="HISTORICAL_FORCED_FLAT")
        candidates: list[Signal] = []
        warm = 0
        for symbol in sorted(histories):
            if eligible_symbols is not None and symbol not in eligible_symbols:
                continue
            rows = list(histories[symbol])
            if (
                len(rows) < 2977
                or rows[-1].open_time_ms + M15_MS != int(slot_ms)
            ):
                continue
            warm += 1
            candidates.extend(
                self._symbol_signals(symbol, rows, latest.get(symbol, {})))
        ordered = sorted(
            candidates,
            key=lambda row: (-abs(row.native_conviction), row.symbol))
        seen = set(self.book)
        for signal in ordered:
            if signal.symbol in seen:
                continue
            if self.entered_day.get(signal.symbol) == day_id:
                continue
            side = 1 if signal.side == "LONG" else -1
            if sum(
                1 for row in self.book.values()
                if (1 if row.side == "LONG" else -1) == side
            ) >= 4:
                continue
            if (len(self.book) + 1) * self.weight > 1.0 + 1e-12:
                continue
            self.book[signal.symbol] = signal
            self.entered_day[signal.symbol] = day_id
            seen.add(signal.symbol)
        # Frozen B21 global overlay: equal target magnitudes, stable
        # historical universe index as the final tie break.
        active = sorted(
            self.book.values(),
            key=lambda row: (
                self.symbol_index.get(row.symbol, 10**9), row.symbol,
            ))[:self.maximum_positions]
        targets = {
            row.symbol: self.weight * (1 if row.side == "LONG" else -1)
            for row in active}
        risks = {
            row.symbol: self.risk_per_position for row in active}
        reason = None
        if not active:
            reason = "WARMUP" if warm == 0 else "NO_FROZEN_CHAMPION_SIGNAL"
        decision_id = _decision_id(slot_ms, active)
        return Decision(
            decision_id=decision_id, slot_ms=int(slot_ms),
            champion_id=CHAMPION_ID, ranking=tuple(active),
            targets=targets, risk_fraction=risks,
            abstained=not bool(active), abstention_reason=reason)

    def mark_entered(self, symbol: str, fill_time_ms: int) -> None:
        self.entered_day[symbol] = int(fill_time_ms) // DAY_MS

    def snapshot(self) -> dict:
        return {
            "entered_day": dict(self.entered_day),
            "book_day": self.book_day,
            "book": {
                symbol: asdict(signal)
                for symbol, signal in self.book.items()
            },
        }

    def restore(self, value: dict) -> None:
        self.entered_day = {
            str(symbol): int(day)
            for symbol, day in (value.get("entered_day") or {}).items()
        }
        raw_day = value.get("book_day")
        self.book_day = None if raw_day is None else int(raw_day)
        self.book = {
            str(symbol): Signal(**payload)
            for symbol, payload in (value.get("book") or {}).items()
        }

    def _symbol_signals(self, symbol: str, rows: list[Kline],
                        latest: dict) -> list[Signal]:
        current = rows[-1]
        close_hour = int(
            ((current.open_time_ms + M15_MS) // HOUR_MS) % 24)
        closes_on_hour = (
            (current.open_time_ms + M15_MS) % HOUR_MS == 0)
        if not closes_on_hour:
            return []
        output: list[Signal] = []
        returns = _returns([row.close for row in rows[-97:]])
        if len(returns) < 96:
            return []
        rv24 = statistics.pstdev(returns)
        sigma_day = rv24 * math.sqrt(96)
        day_id = current.open_time_ms // DAY_MS
        prior = [
            row for row in rows
            if row.open_time_ms // DAY_MS < day_id]
        if close_hour == 16 and prior and sigma_day > 1e-12:
            anchor = prior[-1].close
            dsf = current.close / anchor - 1
            z = dsf / sigma_day
            if abs(z) >= self.z_entry:
                output.append(self._signal(
                    symbol, "LONG" if z > 0 else "SHORT",
                    abs(z), "DAY_TSMOM", current, latest))
        if 4 <= close_hour <= 20 and rv24 > 1e-12:
            trailing = rows[-97:-1]
            hi = max(row.high for row in trailing)
            lo = min(row.low for row in trailing)
            rv_series = _rolling_rv24(rows[-3072:])
            rv_mean_30d = (
                statistics.fmean(rv_series[-2880:])
                if len(rv_series) >= 2880 else math.nan)
            compressed = (
                math.isfinite(rv_mean_30d)
                and rv24 < self.compression_factor * rv_mean_30d)
            if compressed and current.close > hi:
                strength = (current.close / hi - 1) / rv24
                output.append(self._signal(
                    symbol, "LONG", strength, "BREAKOUT",
                    current, latest))
            elif compressed and current.close < lo:
                strength = (lo / current.close - 1) / rv24
                output.append(self._signal(
                    symbol, "SHORT", strength, "BREAKOUT",
                    current, latest))
        return output

    @staticmethod
    def _signal(symbol: str, side: str, strength: float, engine: str,
                current: Kline, latest: dict) -> Signal:
        bid = float(latest.get("bid_price", current.close))
        ask = float(latest.get("ask_price", current.close))
        spread = max(0.0, ask - bid) / max(current.close, 1e-12)
        fee = 0.0005 * 2
        slippage = min(0.0008, spread * 0.5 + 0.0001)
        funding = abs(float(latest.get("funding_rate", 0.0)))
        estimated_cost = fee + spread + slippage + funding
        gross_edge = abs(float(strength)) * 0.001
        return Signal(
            symbol=symbol, side=side,
            native_conviction=float(strength), engine=engine,
            close_time_ms=current.open_time_ms + M15_MS,
            gross_edge=gross_edge, estimated_cost=estimated_cost,
            net_edge=gross_edge - estimated_cost)
