"""Exact causal replay: the only artefact allowed to make an economic claim.

The replay walks boundaries in order across the whole universe with one shared
book.  A decision taken at the close of bar ``i`` can only be filled at the open
of bar ``i + latency``; capacity limits the executed notional to a slice of the
fill bar, the remainder is retried and then cancelled; fees are charged on
executed notional; the spread is crossed once per side; impact scales with real
participation; funding is charged per settled event against the signed notional
at the contemporaneous mark; and a catastrophic stop lives outside the model.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .costs import CostScenario, fee_quote, fill_price, max_fillable_quote
from .engine import PolicyParams, Position, build_signals, decide
from .features import FeatureSet

BPS = 1e-4
MAX_FILL_RETRY_BARS = 3


@dataclass
class Campaign:
    symbol: str
    side: int
    open_index: int
    open_ms: int
    entry_quote: float = 0.0
    entry_price: float = 0.0
    close_index: int = -1
    close_ms: int = 0
    gross_quote: float = 0.0
    fees_quote: float = 0.0
    spread_slippage_quote: float = 0.0
    impact_quote: float = 0.0
    funding_quote: float = 0.0
    net_quote: float = 0.0
    exit_reason: str = ""
    units: int = 0
    partial_fills: int = 0
    cancelled_quote: float = 0.0
    max_adverse_quote: float = 0.0
    max_favourable_quote: float = 0.0
    entry_capacity_quote: float = 0.0


@dataclass
class ReplayResult:
    campaigns: list[Campaign]
    daily_pnl: dict[int, float]
    actions: dict[str, int]
    abstentions: int
    fill_requests: int
    filled_requests: int
    partial_requests: int
    cancelled_quote: float
    reference_capital: float
    scenario: str

    def net_quote(self) -> float:
        return float(sum(c.net_quote for c in self.campaigns))


@dataclass
class _Book:
    position: Position = field(default_factory=Position)
    campaign: Campaign | None = None
    pending_side: int = 0
    pending_quote: float = 0.0
    pending_bars: int = 0
    pending_is_exit: bool = False
    stop_price: float = 0.0
    reverse_to_side: int = 0


def _day_key(ms: int) -> int:
    return int(ms // 86_400_000)


def run_replay(
    feature_sets: dict[str, FeatureSet],
    params: PolicyParams,
    scenario: CostScenario,
    contract: dict,
    mask_by_symbol: dict[str, np.ndarray],
    *,
    signal_override: dict[str, np.ndarray] | None = None,
) -> ReplayResult:
    reference_capital = float(contract["risk"]["reference_capital"])
    gross_cap = float(contract["risk"]["base_gross_exposure_cap"]) * reference_capital
    per_symbol_cap = (
        float(contract["risk"]["per_symbol_exposure_cap"]) * reference_capital
    )
    unit_quote = min(params.unit_fraction * reference_capital, per_symbol_cap)

    symbols = sorted(feature_sets)
    signals = {s: build_signals(feature_sets[s], params) for s in symbols}
    if signal_override is not None:
        for symbol, entry in signal_override.items():
            signals[symbol].entry[:] = entry
    books = {s: _Book() for s in symbols}
    campaigns: list[Campaign] = []
    daily: dict[int, float] = {}
    actions = {name: 0 for name in ("OPEN_LONG", "OPEN_SHORT", "HOLD", "ADD", "REDUCE", "CLOSE", "REVERSE", "FLAT")}
    abstentions = 0
    fill_requests = 0
    filled_requests = 0
    partial_requests = 0
    cancelled_total = 0.0

    grid = feature_sets[symbols[0]].grid
    n = grid.size
    for symbol in symbols:
        if feature_sets[symbol].grid.size != n:
            raise RuntimeError("panels are not aligned on a common grid")

    stop_fraction = params.catastrophic_stop_fraction

    for i in range(n):
        gross_open = sum(
            abs(books[s].position.quote) for s in symbols if books[s].position.side
        )
        for symbol in symbols:
            book = books[symbol]
            fs = feature_sets[symbol]
            sig = signals[symbol]
            in_window = mask_by_symbol[symbol][i]
            price_open = fs.open_[i]
            price_close = fs.close[i]
            tradable = fs.tradable[i]

            # ---- settle any pending order at this bar's open ------------------
            if book.pending_quote > 0 and tradable:
                fill_requests += 1
                capacity = max_fillable_quote(fs.quote_volume[i])
                executed = min(book.pending_quote, capacity)
                if executed <= 0:
                    book.pending_bars += 1
                    if book.pending_bars > MAX_FILL_RETRY_BARS:
                        cancelled_total += book.pending_quote
                        if book.campaign is not None:
                            book.campaign.cancelled_quote += book.pending_quote
                        book.pending_quote = 0.0
                        book.pending_side = 0
                        book.pending_is_exit = False
                else:
                    side = book.pending_side
                    price = fill_price(
                        price_open, side, executed, fs.quote_volume[i], scenario
                    )
                    reference_cost = abs(executed) * abs(price / price_open - 1.0)
                    fee = fee_quote(executed, scenario)
                    campaign = book.campaign
                    if campaign is None:
                        raise RuntimeError("pending order without a campaign")
                    campaign.fees_quote += fee
                    campaign.spread_slippage_quote += reference_cost
                    if book.pending_is_exit:
                        realised = (
                            book.position.side
                            * (price / book.position.entry_price - 1.0)
                            * executed
                        )
                        campaign.gross_quote += realised
                        book.position.quote -= executed
                        if book.position.quote <= 1e-9:
                            book.position = Position()
                            campaign.close_index = i
                            campaign.close_ms = int(grid[i])
                            campaign.net_quote = (
                                campaign.gross_quote
                                - campaign.fees_quote
                                - campaign.spread_slippage_quote
                                - campaign.funding_quote
                            )
                            campaigns.append(campaign)
                            day = _day_key(int(grid[i]))
                            daily[day] = daily.get(day, 0.0) + campaign.net_quote
                            book.campaign = None
                            if book.reverse_to_side:
                                # A genuine flip: the closing fill has settled, so
                                # the mirrored entry is queued for the next bar's
                                # open and pays its own full round trip.
                                mirrored = Campaign(
                                    symbol=symbol,
                                    side=book.reverse_to_side,
                                    open_index=i,
                                    open_ms=int(grid[i]),
                                )
                                book.campaign = mirrored
                                book.pending_side = book.reverse_to_side
                                book.pending_quote = unit_quote
                                book.pending_is_exit = False
                                book.pending_bars = 0
                                book.reverse_to_side = 0
                                continue
                    else:
                        previous = book.position.quote
                        blended = (
                            (book.position.entry_price * previous + price * executed)
                            / (previous + executed)
                            if previous > 0
                            else price
                        )
                        book.position.side = side
                        book.position.quote = previous + executed
                        book.position.entry_price = blended
                        book.position.units += 1
                        if book.position.entry_index < 0:
                            book.position.entry_index = i
                        campaign.entry_quote += executed
                        campaign.entry_price = blended
                        campaign.units = book.position.units
                        campaign.entry_capacity_quote = max(
                            campaign.entry_capacity_quote, capacity
                        )
                        book.stop_price = blended * (1.0 - side * stop_fraction)
                    remainder = book.pending_quote - executed
                    if remainder > 1e-9:
                        partial_requests += 1
                        campaign.partial_fills += 1
                        book.pending_quote = remainder
                        book.pending_bars += 1
                        if book.pending_bars > MAX_FILL_RETRY_BARS:
                            cancelled_total += remainder
                            campaign.cancelled_quote += remainder
                            book.pending_quote = 0.0
                            book.pending_side = 0
                            book.pending_is_exit = False
                    else:
                        filled_requests += 1
                        book.pending_quote = 0.0
                        book.pending_side = 0
                        book.pending_is_exit = False
                        book.pending_bars = 0

            position = book.position
            if position.side == 0:
                if not in_window or not tradable:
                    continue
                if book.pending_quote > 0:
                    continue
                action = decide(
                    i,
                    position,
                    sig,
                    params,
                    stop_hit=False,
                    take_profit_hit=False,
                    risk_veto=gross_open + unit_quote > gross_cap,
                )
                actions[action] += 1
                if action == "FLAT":
                    if sig.entry[i]:
                        abstentions += 1
                    continue
                campaign = Campaign(
                    symbol=symbol,
                    side=params.side,
                    open_index=i,
                    open_ms=int(grid[i]),
                )
                book.campaign = campaign
                book.pending_side = params.side
                book.pending_quote = unit_quote
                book.pending_is_exit = False
                book.pending_bars = 0
                gross_open += unit_quote
                continue

            # ---- mark to market, funding and stop for an open position --------
            campaign = book.campaign
            if campaign is None:
                raise RuntimeError("open position without a campaign")
            funding_rate = fs.get("funding_charged")[i]
            if funding_rate:
                campaign.funding_quote += position.side * position.quote * float(
                    funding_rate
                )
            # Excursions use the bar's extremes, not its close: a leverage
            # profile is judged by how close the position came to liquidation,
            # and the close hides exactly the move that would have caused it.
            worst = fs.low[i] if position.side > 0 else fs.high[i]
            best = fs.high[i] if position.side > 0 else fs.low[i]
            if np.isfinite(worst):
                campaign.max_adverse_quote = min(
                    campaign.max_adverse_quote,
                    position.side
                    * (worst / position.entry_price - 1.0)
                    * position.quote,
                )
            if np.isfinite(best):
                campaign.max_favourable_quote = max(
                    campaign.max_favourable_quote,
                    position.side
                    * (best / position.entry_price - 1.0)
                    * position.quote,
                )

            stop_hit = False
            if position.side > 0 and np.isfinite(fs.low[i]):
                stop_hit = fs.low[i] <= book.stop_price
            elif position.side < 0 and np.isfinite(fs.high[i]):
                stop_hit = fs.high[i] >= book.stop_price

            take_profit_hit = False
            if params.take_profit_sigma > 0 and np.isfinite(price_close):
                rv = fs.get("rv_12d")[i]
                held = max(1, i - position.entry_index)
                if np.isfinite(rv) and rv > 0:
                    move = position.side * np.log(price_close / position.entry_price)
                    take_profit_hit = move >= params.take_profit_sigma * rv * np.sqrt(held)

            if book.pending_quote > 0:
                continue
            action = decide(
                i,
                position,
                sig,
                params,
                stop_hit=stop_hit,
                take_profit_hit=take_profit_hit,
                risk_veto=gross_open + unit_quote > gross_cap,
            )
            actions[action] += 1
            if action in ("CLOSE", "REVERSE"):
                book.pending_side = -position.side
                book.pending_quote = position.quote
                book.pending_is_exit = True
                book.pending_bars = 0
                book.reverse_to_side = -position.side if action == "REVERSE" else 0
                campaign.exit_reason = (
                    "CATASTROPHIC_STOP"
                    if stop_hit
                    else "TAKE_PROFIT"
                    if take_profit_hit
                    else "MAX_HOLD"
                    if i - position.entry_index >= params.max_hold_bars
                    else action
                )
            elif action == "REDUCE":
                reduce_quote = position.quote / max(1, position.units)
                book.pending_side = -position.side
                book.pending_quote = min(reduce_quote, position.quote)
                book.pending_is_exit = True
                book.pending_bars = 0
                campaign.exit_reason = campaign.exit_reason or "REDUCE"
            elif action == "ADD":
                book.pending_side = position.side
                book.pending_quote = unit_quote
                book.pending_is_exit = False
                book.pending_bars = 0
                gross_open += unit_quote

    # force-close anything still open at the end of the window
    for symbol in symbols:
        book = books[symbol]
        if book.position.side and book.campaign is not None:
            fs = feature_sets[symbol]
            last = n - 1
            reference = fs.close[last]
            if np.isfinite(reference):
                campaign = book.campaign
                # the forced close pays the same spread, slippage and impact as
                # any other exit; a free liquidation at the last close would
                # flatter every candidate that ends the window still holding
                price = fill_price(
                    reference,
                    -book.position.side,
                    book.position.quote,
                    fs.quote_volume[last],
                    scenario,
                )
                campaign.gross_quote += (
                    book.position.side
                    * (price / book.position.entry_price - 1.0)
                    * book.position.quote
                )
                campaign.spread_slippage_quote += book.position.quote * abs(
                    price / reference - 1.0
                )
                campaign.fees_quote += fee_quote(book.position.quote, scenario)
                campaign.close_index = last
                campaign.close_ms = int(fs.grid[last])
                campaign.exit_reason = "WINDOW_END"
                campaign.net_quote = (
                    campaign.gross_quote
                    - campaign.fees_quote
                    - campaign.spread_slippage_quote
                    - campaign.funding_quote
                )
                campaigns.append(campaign)
                day = _day_key(int(fs.grid[last]))
                daily[day] = daily.get(day, 0.0) + campaign.net_quote

    campaigns.sort(key=lambda c: (c.close_ms, c.symbol))
    return ReplayResult(
        campaigns=campaigns,
        daily_pnl=daily,
        actions=actions,
        abstentions=abstentions,
        fill_requests=fill_requests,
        filled_requests=filled_requests,
        partial_requests=partial_requests,
        cancelled_quote=cancelled_total,
        reference_capital=reference_capital,
        scenario=scenario.name,
    )
