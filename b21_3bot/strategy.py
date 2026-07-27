"""Frozen B21.3 operational champion and adaptive isolated-risk policy."""
from __future__ import annotations

import hashlib
import math
import statistics
from dataclasses import asdict, dataclass

from .config import canonical_json_bytes
from .market import Kline

DAY_MS = 86_400_000
HOUR_MS = 3_600_000
M15_MS = 900_000
CHAMPION_ID = "B21_3_OPERATIONAL_CHAMPION"
SELECTED_CANDIDATE = "C2_LARGER_TOP_K"
CHAMPION_CONFIG_SHA256 = (
    "f7da639e917dd6fb6212c0e2411601a1373f666e71c6fb1a24094335f0e1188a")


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
    quality_score: float
    quality_components: dict
    leverage_level: int
    leverage: int
    risk_fraction: float
    maximum_notional_fraction: float
    blocks: tuple[str, ...] = ()


@dataclass(frozen=True)
class Opportunity:
    symbol: str
    quality_score: float
    raw_score_not_probability: bool
    direction: str
    native_conviction: float
    gross_edge: float
    estimated_cost: float
    net_edge: float
    stability: float
    regime_fit: float
    liquidity: float
    uncertainty: float
    correlation_penalty: float
    tail_risk_penalty: float
    eligible_for_signal: bool
    block_reasons: tuple[str, ...]


@dataclass(frozen=True)
class Decision:
    """Result of one slot evaluation.

    ``entry_signals`` and ``entry_targets`` describe NEW entry candidates for
    this slot only.  They are deliberately *not* a statement about which
    positions should remain open: the frozen champion only emits entry
    candidates on hourly closes, so an empty ``entry_targets`` at 16:15 means
    "no new entry", never "close what is open".  Position maintenance lives in
    ``b21_3bot.intent`` and is driven by durable records.
    """

    decision_id: str
    slot_ms: int
    champion_id: str
    candidate_id: str
    regime: str
    ranking: tuple[Opportunity, ...]
    entry_signals: tuple[Signal, ...]
    entry_targets: dict[str, float]
    risk_fraction: dict[str, float]
    leverage_levels: dict[str, int]
    abstained: bool
    abstention_reason: str | None
    entry_window_open: bool = False
    entry_candidates: tuple[str, ...] = ()

    def payload(self) -> dict:
        value = asdict(self)
        value["ranking"] = [asdict(row) for row in self.ranking]
        value["entry_signals"] = [asdict(row) for row in self.entry_signals]
        return value


@dataclass(frozen=True)
class LeverageLevel:
    level: int
    leverage: int
    risk_fraction: float
    maximum_notional_fraction: float


LEVERAGE_LEVELS = {
    0: LeverageLevel(0, 1, 0.0, 0.0),
    1: LeverageLevel(1, 2, 0.0035, 0.125),
    2: LeverageLevel(2, 3, 0.0065, 0.175),
    3: LeverageLevel(3, 4, 0.0100, 0.225),
    4: LeverageLevel(4, 5, 0.0125, 0.275),
    5: LeverageLevel(5, 6, 0.0150, 0.300),
}


# Levels 4 (5x) and 5 (6x) are "high leverage": they additionally require a
# positive lower confidence bound on the net edge, never a bare point estimate.
HIGH_LEVERAGE_LEVEL = 4

# Fraction of the modelled cost treated as cost-model error, plus the share of
# the gross edge treated as signal estimation error.  Both erode the edge.
COST_MODEL_ERROR_FRACTION = 0.25
SIGNAL_ESTIMATION_ERROR_WEIGHT = 0.50


def net_edge_lower_bound(*, gross_edge: float, estimated_cost: float,
                         uncertainty: float,
                         confidence_multiplier: float = 1.0) -> float:
    """Conservative lower bound on the net edge.

    ``quality_score`` is a heuristic index, not a calibrated probability, so
    the bound is built from explicit error terms instead of a distributional
    assumption: modelled costs may be understated, and the conviction that
    produced ``gross_edge`` carries estimation error.
    """
    point = float(gross_edge) - float(estimated_cost)
    error = (
        float(estimated_cost) * COST_MODEL_ERROR_FRACTION
        + float(gross_edge) * _clip(uncertainty)
        * SIGNAL_ESTIMATION_ERROR_WEIGHT)
    return point - float(confidence_multiplier) * error


class LossDiscipline:
    """Derives the maximum permitted leverage level from realised losses.

    Losses may only ever reduce the cap.  This class is the single place that
    answers "how much leverage is currently allowed", so the runtime cannot
    silently keep offering level 5 after a drawdown.
    """

    def __init__(self, *, drawdown_step=0.02, daily_loss_step=0.01,
                 consecutive_loss_step=2) -> None:
        self.drawdown_step = float(drawdown_step)
        self.daily_loss_step = float(daily_loss_step)
        self.consecutive_loss_step = int(consecutive_loss_step)

    def maximum_level(self, *, drawdown=0.0, daily_return=0.0,
                      consecutive_losses=0, ceiling=5) -> dict:
        reductions = {
            "drawdown": int(
                max(0.0, float(drawdown)) // max(self.drawdown_step, 1e-12)),
            "daily_loss": int(
                max(0.0, -float(daily_return))
                // max(self.daily_loss_step, 1e-12)),
            "consecutive_losses": int(
                max(0, int(consecutive_losses))
                // max(self.consecutive_loss_step, 1)),
        }
        total = sum(reductions.values())
        level = max(0, int(ceiling) - total)
        return {
            "maximum_level_allowed": level,
            "reductions": reductions,
            "ceiling": int(ceiling),
            "increase_after_loss_possible": False,
        }


class AdaptiveLeveragePolicy:
    """Maps quality to bounded leverage and only allows downward modifiers."""

    thresholds = (
        (0.88, 5),
        (0.78, 4),
        (0.65, 3),
        (0.50, 2),
        (0.35, 1),
    )

    def select(
            self, quality_score: float, *, net_edge: float,
            volatility_penalty=0.0, spread_penalty=0.0,
            depth_penalty=0.0, correlation_penalty=0.0,
            beta_penalty=0.0, expected_shortfall_penalty=0.0,
            loss_state=0.0, current_level: int | None = None,
            adding_to_loser=False, level5_already_open=False,
            maximum_level_allowed: int | None = None,
            net_edge_lower_bound: float | None = None) -> dict:
        raw_level = 0
        if float(net_edge) > 0:
            for threshold, level in self.thresholds:
                if float(quality_score) >= threshold:
                    raw_level = level
                    break
        penalties = {
            "volatility": max(0.0, float(volatility_penalty)),
            "spread": max(0.0, float(spread_penalty)),
            "depth": max(0.0, float(depth_penalty)),
            "correlation": max(0.0, float(correlation_penalty)),
            "beta": max(0.0, float(beta_penalty)),
            "expected_shortfall": max(
                0.0, float(expected_shortfall_penalty)),
        }
        reduction = sum(
            1 for value in penalties.values() if value >= 0.50)
        level = max(0, raw_level - reduction)
        blocks = []
        if adding_to_loser:
            level = 0
            blocks.append("ADD_TO_LOSER_PROHIBITED")
        if level == 5 and level5_already_open:
            level = 4
            blocks.append("MAXIMUM_ONE_LEVEL_5")
        if float(loss_state) < 0 and current_level is not None:
            # Losses may reduce exposure, never increase it.
            level = min(level, max(0, int(current_level)))
        if maximum_level_allowed is not None:
            capped = max(0, int(maximum_level_allowed))
            if level > capped:
                level = capped
                blocks.append("LOSS_DISCIPLINE_LEVEL_CAP")
        # Edge safety margin: high leverage demands a positive lower bound on
        # the net edge, not merely a positive point estimate.
        if (
            level >= HIGH_LEVERAGE_LEVEL
            and net_edge_lower_bound is not None
            and float(net_edge_lower_bound) <= 0
        ):
            level = HIGH_LEVERAGE_LEVEL - 1
            blocks.append("EDGE_LOWER_BOUND_NOT_POSITIVE")
        selected = LEVERAGE_LEVELS[level]
        return {
            **asdict(selected),
            "raw_level": raw_level,
            "penalties": penalties,
            "loss_state_used_for_increase": False,
            "maximum_level_allowed": (
                None if maximum_level_allowed is None
                else int(maximum_level_allowed)),
            "net_edge_lower_bound": (
                None if net_edge_lower_bound is None
                else float(net_edge_lower_bound)),
            "blocks": blocks,
        }

    @staticmethod
    def aggregate_allowed(
            proposed: LeverageLevel, open_levels: list[int],
            open_risk_fractions: list[float]) -> tuple[bool, tuple[str, ...]]:
        blocks = []
        if len(open_levels) >= 3:
            blocks.append("MAXIMUM_THREE_POSITIONS")
        if (
            sum(float(value) for value in open_risk_fractions)
            + proposed.risk_fraction > 0.04 + 1e-12
        ):
            blocks.append("MAXIMUM_TOTAL_OPEN_RISK_4_PERCENT")
        if proposed.level == 5 and 5 in open_levels:
            blocks.append("MAXIMUM_ONE_LEVEL_5")
        return not blocks, tuple(blocks)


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
        output.append(statistics.pstdev(returns[end - 96:end]))
    return output


def _clip(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _absolute_correlation(
        left: list[float], right: list[float]) -> float:
    size = min(len(left), len(right))
    if size < 32:
        return 0.0
    left_tail = left[-size:]
    right_tail = right[-size:]
    left_mean = statistics.fmean(left_tail)
    right_mean = statistics.fmean(right_tail)
    left_std = statistics.pstdev(left_tail)
    right_std = statistics.pstdev(right_tail)
    if left_std <= 0 or right_std <= 0:
        return 0.0
    covariance = statistics.fmean(
        (left_value - left_mean) * (right_value - right_mean)
        for left_value, right_value in zip(left_tail, right_tail))
    return _clip(abs(covariance / (left_std * right_std)))


def _decision_id(slot_ms: int, signals: list[Signal]) -> str:
    digest = hashlib.sha256(canonical_json_bytes({
        "champion": CHAMPION_ID,
        "candidate": SELECTED_CANDIDATE,
        "slot_ms": int(slot_ms),
        "signals": [asdict(row) for row in signals],
    })).hexdigest()
    return f"b21-3-decision-{digest[:20]}"


class FrozenChampion:
    """C2 source surface plus the frozen B21.3 adaptive-risk overlay."""

    def __init__(self, *, maximum_positions=3, symbol_order=()) -> None:
        self.maximum_positions = int(maximum_positions)
        self.entered_day: dict[str, int] = {}
        self.book: dict[str, Signal] = {}
        self.book_day: int | None = None
        self.symbol_index = {
            symbol: index for index, symbol in enumerate(symbol_order)}
        self.leverage_policy = AdaptiveLeveragePolicy()
        self.loss_discipline = LossDiscipline()

    @staticmethod
    def classify_regime(histories: dict[str, list[Kline]]) -> str:
        controls = []
        for symbol in ("BTCUSDT", "ETHUSDT"):
            rows = histories.get(symbol, [])
            if len(rows) < 193:
                continue
            returns = _returns([row.close for row in rows[-193:]])
            if len(returns) < 192:
                continue
            short = statistics.pstdev(returns[-96:])
            long = statistics.pstdev(returns)
            trend = sum(returns[-16:])
            controls.append((short, long, trend))
        if not controls:
            return "INSUFFICIENT_CONTROL_HISTORY"
        volatility_ratio = statistics.fmean(
            short / max(long, 1e-12)
            for short, long, _ in controls)
        directional = statistics.fmean(
            abs(trend) / max(short * math.sqrt(16), 1e-12)
            for short, _, trend in controls)
        if volatility_ratio >= 1.35:
            return "HIGH_VOLATILITY"
        if directional >= 1.0:
            return "DIRECTIONAL"
        if volatility_ratio <= 0.75:
            return "COMPRESSED"
        return "BALANCED"

    def evaluate(
            self, histories: dict[str, list[Kline]],
            latest: dict[str, dict], slot_ms: int,
            eligible_symbols: set[str] | None = None,
            portfolio_context: dict | None = None) -> Decision:
        day_id = int(slot_ms) // DAY_MS
        if self.book_day != day_id:
            self.book.clear()
            self.book_day = day_id
        regime = self.classify_regime(histories)
        opportunities = []
        signal_candidates = []
        eligible = (
            set(histories) if eligible_symbols is None
            else set(eligible_symbols))
        control_returns = {
            symbol: _returns([
                row.close for row in histories.get(symbol, [])[-97:]])
            for symbol in ("BTCUSDT", "ETHUSDT")
        }
        for symbol in sorted(eligible):
            rows = list(histories.get(symbol, []))
            if (
                len(rows) < 2977
                or rows[-1].open_time_ms + M15_MS != int(slot_ms)
            ):
                continue
            symbol_returns = _returns([row.close for row in rows[-97:]])
            correlation_penalty = max((
                _absolute_correlation(symbol_returns, control_values)
                for control_symbol, control_values
                in control_returns.items()
                if control_symbol != symbol
            ), default=0.0)
            opportunity, raw_signals = self._symbol_opportunity(
                symbol, rows, latest.get(symbol, {}), regime,
                correlation_penalty=correlation_penalty)
            opportunities.append(opportunity)
            signal_candidates.extend(raw_signals)
        ranking = sorted(
            opportunities,
            key=lambda row: (-row.quality_score, row.symbol))
        # The 23:45 decision is the final effective bar before midnight.
        forced_flat = int(slot_ms) % DAY_MS == DAY_MS - M15_MS
        if forced_flat:
            self.book.clear()
            signal_candidates = []
        context = dict(portfolio_context or {})
        open_levels = list(context.get("open_levels") or [])
        open_risks = list(context.get("open_risk_fractions") or [])
        level5_open = 5 in open_levels
        # Real loss discipline: the cap can only ever be lowered by realised
        # losses.  These values arrive from the live risk book (or the replay's
        # identical book), never from defaults.
        loss_discipline = self.loss_discipline.maximum_level(
            drawdown=float(context.get("drawdown", 0.0)),
            daily_return=float(context.get("daily_return", 0.0)),
            consecutive_losses=int(context.get("consecutive_losses", 0)))
        maximum_level_allowed = loss_discipline["maximum_level_allowed"]
        loss_state = float(context.get("loss_state", 0.0))
        losing_symbols = set(context.get("losing_symbols") or ())
        selected = []
        ordered_signals = sorted(
            signal_candidates,
            key=lambda row: (-row.quality_score, row.symbol))
        considered_by_side = {"LONG": 0, "SHORT": 0}
        for signal in ordered_signals:
            if considered_by_side[signal.side] >= 5:
                continue
            considered_by_side[signal.side] += 1
            if self.entered_day.get(signal.symbol) == day_id:
                continue
            lower_bound = net_edge_lower_bound(
                gross_edge=signal.gross_edge,
                estimated_cost=signal.estimated_cost,
                uncertainty=signal.quality_components["uncertainty"])
            level_result = self.leverage_policy.select(
                signal.quality_score,
                net_edge=signal.net_edge,
                volatility_penalty=(
                    0.75 if regime == "HIGH_VOLATILITY" else 0.0),
                spread_penalty=signal.quality_components["spread_penalty"],
                depth_penalty=signal.quality_components["depth_penalty"],
                correlation_penalty=signal.quality_components[
                    "correlation_penalty"],
                beta_penalty=float(context.get("beta_penalty", 0)),
                expected_shortfall_penalty=float(
                    context.get("expected_shortfall_penalty", 0)),
                loss_state=loss_state,
                current_level=context.get("current_level"),
                adding_to_loser=signal.symbol in losing_symbols,
                level5_already_open=level5_open,
                maximum_level_allowed=maximum_level_allowed,
                net_edge_lower_bound=lower_bound,
            )
            level = LEVERAGE_LEVELS[level_result["level"]]
            allowed, aggregate_blocks = (
                self.leverage_policy.aggregate_allowed(
                    level, open_levels, open_risks))
            if (
                not allowed
                or level.level == 0
                or signal.net_edge <= 0
            ):
                continue
            enriched = Signal(
                **{
                    **asdict(signal),
                    "leverage_level": level.level,
                    "leverage": level.leverage,
                    "risk_fraction": level.risk_fraction,
                    "maximum_notional_fraction":
                        level.maximum_notional_fraction,
                    "blocks": tuple(
                        level_result["blocks"]) + aggregate_blocks,
                })
            selected.append(enriched)
            open_levels.append(level.level)
            open_risks.append(level.risk_fraction)
            level5_open = level5_open or level.level == 5
            if len(selected) >= self.maximum_positions:
                break
        active = [] if forced_flat else selected
        targets = {
            row.symbol: row.maximum_notional_fraction * (
                1 if row.side == "LONG" else -1)
            for row in active}
        risks = {row.symbol: row.risk_fraction for row in active}
        levels = {row.symbol: row.leverage_level for row in active}
        # The frozen champion only evaluates entry candidates on hourly
        # closes.  Reporting "no positive net edge" when nothing was even
        # evaluated would be a diagnostic falsehood.
        entry_window_open = int(slot_ms) % HOUR_MS == 0
        reason = None
        if not active:
            if forced_flat:
                reason = "HISTORICAL_FORCED_FLAT"
            elif not ranking:
                reason = "NO_ELIGIBLE_UNIVERSE"
            elif not entry_window_open:
                reason = "OUTSIDE_ENTRY_WINDOW"
            elif not signal_candidates:
                reason = "NO_ENTRY_CANDIDATE_IN_WINDOW"
            else:
                reason = "NO_POSITIVE_NET_EDGE_AT_FROZEN_THRESHOLD"
        decision_id = _decision_id(slot_ms, active)
        return Decision(
            decision_id=decision_id,
            slot_ms=int(slot_ms),
            champion_id=CHAMPION_ID,
            candidate_id=SELECTED_CANDIDATE,
            regime=regime,
            ranking=tuple(ranking),
            entry_signals=tuple(active),
            entry_targets=targets,
            risk_fraction=risks,
            leverage_levels=levels,
            abstained=not bool(active),
            abstention_reason=reason,
            entry_window_open=entry_window_open,
            entry_candidates=tuple(sorted({
                row.symbol for row in signal_candidates})))

    def mark_entered(self, symbol: str, fill_time_ms: int) -> None:
        self.entered_day[symbol] = int(fill_time_ms) // DAY_MS

    def snapshot(self) -> dict:
        return {
            "entered_day": dict(self.entered_day),
            "book_day": self.book_day,
            "book": {
                symbol: asdict(signal)
                for symbol, signal in self.book.items()},
        }

    def restore(self, value: dict) -> None:
        self.entered_day = {
            str(symbol): int(day)
            for symbol, day in (value.get("entered_day") or {}).items()}
        raw_day = value.get("book_day")
        self.book_day = None if raw_day is None else int(raw_day)
        self.book = {
            str(symbol): Signal(**payload)
            for symbol, payload in (value.get("book") or {}).items()}

    def _symbol_opportunity(
            self, symbol: str, rows: list[Kline],
            latest: dict, regime: str, *,
            correlation_penalty: float) -> tuple[Opportunity, list[Signal]]:
        current = rows[-1]
        returns = _returns([row.close for row in rows[-193:]])
        rv = statistics.pstdev(returns[-96:]) if len(returns) >= 96 else 0
        momentum = sum(returns[-16:]) if len(returns) >= 16 else 0
        conviction = abs(momentum) / max(rv * math.sqrt(16), 1e-12)
        direction = "LONG" if momentum > 0 else "SHORT"
        bid = float(latest.get("bid_price", current.close) or current.close)
        ask = float(latest.get("ask_price", current.close) or current.close)
        spread = max(0.0, ask - bid) / max(current.close, 1e-12)
        depth = min(
            float(latest.get("bid_quantity", 0) or 0),
            float(latest.get("ask_quantity", 0) or 0))
        fee = 0.001
        slippage = min(0.0008, spread * 0.5 + 0.0001)
        funding = abs(float(latest.get("funding_rate", 0.0) or 0.0))
        estimated_cost = fee + spread + slippage + funding
        gross_edge = conviction * 0.001
        net_edge = gross_edge - estimated_cost
        stability = _clip(1 - min(1.0, rv * 100))
        regime_fit = {
            "DIRECTIONAL": _clip(conviction / 2),
            "COMPRESSED": _clip(1 - conviction / 3),
            "BALANCED": 0.60,
            "HIGH_VOLATILITY": 0.25,
        }.get(regime, 0.0)
        liquidity = _clip(
            math.log10(max(current.quote_volume, 1)) / 8)
        uncertainty = _clip(1 / (1 + conviction))
        spread_penalty = _clip(spread / 0.002)
        depth_penalty = 0.0 if depth > 0 else 1.0
        correlation_penalty = _clip(correlation_penalty)
        tail_risk_penalty = _clip(rv / 0.02)
        payoff = _clip(
            max(0.0, net_edge)
            / max(estimated_cost + abs(net_edge), 1e-12))
        quality = _clip(
            0.22 * _clip(conviction / 3)
            + 0.20 * payoff
            + 0.15 * stability
            + 0.13 * regime_fit
            + 0.12 * liquidity
            + 0.08 * (1 - uncertainty)
            + 0.05 * (1 - correlation_penalty)
            + 0.05 * (1 - tail_risk_penalty)
            - 0.05 * spread_penalty
            - 0.03 * depth_penalty)
        blocks = []
        if net_edge <= 0:
            blocks.append("NON_POSITIVE_NET_EDGE")
        if spread_penalty >= 1:
            blocks.append("SPREAD_TOO_WIDE")
        opportunity = Opportunity(
            symbol=symbol,
            quality_score=quality,
            raw_score_not_probability=True,
            direction=direction,
            native_conviction=conviction,
            gross_edge=gross_edge,
            estimated_cost=estimated_cost,
            net_edge=net_edge,
            stability=stability,
            regime_fit=regime_fit,
            liquidity=liquidity,
            uncertainty=uncertainty,
            correlation_penalty=correlation_penalty,
            tail_risk_penalty=tail_risk_penalty,
            eligible_for_signal=not blocks,
            block_reasons=tuple(blocks))
        signals = []
        close_hour = int(
            ((current.open_time_ms + M15_MS) // HOUR_MS) % 24)
        closes_on_hour = (
            (current.open_time_ms + M15_MS) % HOUR_MS == 0)
        if closes_on_hour:
            raw = self._frozen_raw_signals(
                symbol, rows, latest, close_hour)
            components = {
                "champion_score": _clip(conviction / 3),
                "net_edge_after_costs": net_edge,
                "expected_payoff": payoff,
                "stability": stability,
                "regime_fit": regime_fit,
                "liquidity": liquidity,
                "uncertainty": uncertainty,
                "correlation_penalty": correlation_penalty,
                "tail_risk_penalty": tail_risk_penalty,
                "spread_penalty": spread_penalty,
                "depth_penalty": depth_penalty,
                "raw_score_not_probability": True,
            }
            for base in raw:
                signals.append(Signal(
                    **base,
                    quality_score=quality,
                    quality_components=components,
                    leverage_level=0,
                    leverage=1,
                    risk_fraction=0.0,
                    maximum_notional_fraction=0.0,
                    blocks=tuple(blocks)))
        return opportunity, signals

    @staticmethod
    def _frozen_raw_signals(
            symbol: str, rows: list[Kline],
            latest: dict, close_hour: int) -> list[dict]:
        current = rows[-1]
        values = []
        returns = _returns([row.close for row in rows[-97:]])
        if len(returns) < 96:
            return values
        rv24 = statistics.pstdev(returns)
        sigma_day = rv24 * math.sqrt(96)
        day_id = current.open_time_ms // DAY_MS
        prior = [
            row for row in rows
            if row.open_time_ms // DAY_MS < day_id]
        candidates = []
        if close_hour == 16 and prior and sigma_day > 1e-12:
            z = (current.close / prior[-1].close - 1) / sigma_day
            if abs(z) >= 1.10:
                candidates.append((
                    "LONG" if z > 0 else "SHORT",
                    abs(z), "DAY_TSMOM"))
        if 4 <= close_hour <= 20 and rv24 > 1e-12:
            trailing = rows[-97:-1]
            high = max(row.high for row in trailing)
            low = min(row.low for row in trailing)
            series = _rolling_rv24(rows[-3072:])
            mean = (
                statistics.fmean(series[-2880:])
                if len(series) >= 2880 else math.nan)
            compressed = (
                math.isfinite(mean) and rv24 < 0.65 * mean)
            if compressed and current.close > high:
                candidates.append((
                    "LONG", (current.close / high - 1) / rv24,
                    "BREAKOUT"))
            elif compressed and current.close < low:
                candidates.append((
                    "SHORT", (low / current.close - 1) / rv24,
                    "BREAKOUT"))
        bid = float(latest.get("bid_price", current.close) or current.close)
        ask = float(latest.get("ask_price", current.close) or current.close)
        spread = max(0.0, ask - bid) / max(current.close, 1e-12)
        estimated_cost = (
            0.001 + spread + min(0.0008, spread * 0.5 + 0.0001)
            + abs(float(latest.get("funding_rate", 0.0) or 0.0)))
        for side, strength, engine in candidates:
            gross_edge = abs(float(strength)) * 0.001
            values.append({
                "symbol": symbol,
                "side": side,
                "native_conviction": float(strength),
                "engine": engine,
                "close_time_ms": current.open_time_ms + M15_MS,
                "gross_edge": gross_edge,
                "estimated_cost": estimated_cost,
                "net_edge": gross_edge - estimated_cost,
            })
        return values
