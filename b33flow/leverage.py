"""Commercial leverage envelopes derived from a confirmed base result.

Leverage is never used to rescue a negative expectancy, and it never touches the
alpha: signals, entries, exits and holding times are byte-identical to the
confirmed run.  A profile only rescales notional, and therefore rescales fees,
funding, impact, drawdown, Expected Shortfall and — the part that is not linear —
the distance to liquidation.

The catastrophic stop sits at a fixed fraction of notional.  Above the leverage
where the liquidation distance falls inside that stop, the stop stops protecting
and the exchange closes the position first.  That crossover is the whole point
of evaluating profiles separately, and it is reported rather than smoothed away.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .economics import risk_of_ruin
from .replay import Campaign

MAINTENANCE_MARGIN_RATE = 0.004
PROFILES = (2.0, 3.0, 5.0, 10.0)


@dataclass(frozen=True)
class LeverageProfile:
    max_leverage: float
    eligible: bool
    liquidation_distance_fraction: float
    stop_protects: bool
    liquidated_campaigns: int
    net_quote: float
    profit_factor: float
    max_drawdown_fraction: float
    expected_shortfall_fraction: float
    risk_of_ruin: float
    reasons: tuple[str, ...]


def _impact_penalty(base_spread_slippage: float, leverage: float) -> float:
    """Square-root impact means cost grows as ``L * sqrt(L)``, not ``L``."""
    return base_spread_slippage * leverage * float(np.sqrt(leverage))


def evaluate_profile(
    campaigns: list[Campaign],
    leverage: float,
    reference_capital: float,
    *,
    catastrophic_stop_fraction: float,
    max_drawdown_fraction_limit: float,
    expected_shortfall_limit: float,
    risk_of_ruin_limit: float,
    seed: int = 330077,
) -> LeverageProfile:
    liquidation_distance = 1.0 / leverage - MAINTENANCE_MARGIN_RATE
    stop_protects = liquidation_distance > catastrophic_stop_fraction

    scaled: list[tuple[int, float]] = []
    liquidated = 0
    for campaign in campaigns:
        notional = campaign.entry_quote
        if notional <= 0:
            continue
        adverse_fraction = -campaign.max_adverse_quote / notional
        if adverse_fraction >= liquidation_distance:
            liquidated += 1
            pnl = -notional * leverage * liquidation_distance
        else:
            linear = (
                campaign.gross_quote - campaign.fees_quote - campaign.funding_quote
            ) * leverage
            pnl = linear - _impact_penalty(campaign.spread_slippage_quote, leverage)
        scaled.append((campaign.close_ms, pnl))

    if not scaled:
        return LeverageProfile(
            max_leverage=leverage,
            eligible=False,
            liquidation_distance_fraction=liquidation_distance,
            stop_protects=stop_protects,
            liquidated_campaigns=0,
            net_quote=0.0,
            profit_factor=0.0,
            max_drawdown_fraction=0.0,
            expected_shortfall_fraction=0.0,
            risk_of_ruin=1.0,
            reasons=("no campaigns",),
        )

    scaled.sort()
    values = np.array([pnl for _, pnl in scaled])
    equity = np.cumsum(values)
    peak = np.maximum.accumulate(np.concatenate(([0.0], equity)))[1:]
    drawdown = float(np.max(peak - equity))
    wins = float(values[values > 0].sum())
    losses = float(-values[values < 0].sum())

    daily: dict[int, float] = {}
    for close_ms, pnl in scaled:
        day = int(close_ms // 86_400_000)
        daily[day] = daily.get(day, 0.0) + pnl
    ordered_days = sorted(daily)
    daily_series = np.array(
        [daily.get(d, 0.0) for d in range(ordered_days[0], ordered_days[-1] + 1)]
    )
    cutoff = float(np.quantile(daily_series, 0.025)) if daily_series.size else 0.0
    tail = daily_series[daily_series <= cutoff]
    es = float(-tail.mean()) if tail.size else float(-cutoff)
    ruin = risk_of_ruin(daily_series, reference_capital, seed=seed)

    net = float(values.sum())
    drawdown_fraction = drawdown / reference_capital
    es_fraction = es / reference_capital
    reasons: list[str] = []
    if net <= 0:
        reasons.append("net PnL not positive under the profile")
    if drawdown_fraction > max_drawdown_fraction_limit:
        reasons.append("maximum drawdown exceeds the confirmed limit")
    if es_fraction > expected_shortfall_limit:
        reasons.append("daily Expected Shortfall exceeds the confirmed limit")
    if ruin["probability"] >= risk_of_ruin_limit:
        reasons.append("annual risk of ruin at or above the limit")
    if not stop_protects:
        reasons.append(
            "liquidation distance falls inside the catastrophic stop, so the stop no longer protects"
        )
    if liquidated:
        reasons.append(f"{liquidated} campaigns would have been liquidated")

    return LeverageProfile(
        max_leverage=leverage,
        eligible=not reasons,
        liquidation_distance_fraction=liquidation_distance,
        stop_protects=stop_protects,
        liquidated_campaigns=liquidated,
        net_quote=net,
        profit_factor=(wins / losses) if losses > 0 else float("inf"),
        max_drawdown_fraction=drawdown_fraction,
        expected_shortfall_fraction=es_fraction,
        risk_of_ruin=ruin["probability"],
        reasons=tuple(reasons),
    )


def evaluate_all(
    campaigns: list[Campaign], contract: dict, catastrophic_stop_fraction: float
) -> dict:
    floor = contract["selection_floor"]
    capital = contract["risk"]["reference_capital"]
    out = {}
    for leverage in PROFILES:
        profile = evaluate_profile(
            campaigns,
            leverage,
            capital,
            catastrophic_stop_fraction=catastrophic_stop_fraction,
            max_drawdown_fraction_limit=floor["max_drawdown_fraction_of_reference_capital"],
            expected_shortfall_limit=floor["expected_shortfall_975_daily_fraction"],
            risk_of_ruin_limit=floor["annual_risk_of_ruin_max_exclusive"],
        )
        out[f"MAX_LEVERAGE_{int(leverage)}X"] = {
            "eligible": profile.eligible,
            "status": "ELIGIBLE" if profile.eligible else "NOT_ELIGIBLE",
            "liquidation_distance_fraction": profile.liquidation_distance_fraction,
            "catastrophic_stop_still_protects": profile.stop_protects,
            "liquidated_campaigns": profile.liquidated_campaigns,
            "net_quote": profile.net_quote,
            "profit_factor": profile.profit_factor,
            "max_drawdown_fraction": profile.max_drawdown_fraction,
            "expected_shortfall_fraction": profile.expected_shortfall_fraction,
            "risk_of_ruin": profile.risk_of_ruin,
            "reasons": list(profile.reasons),
        }
    return out
