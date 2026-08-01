"""Economic selection for the three B28 families."""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from b25engine.folds import Fold

from .contracts import ECONOMIC_CONTRACT, PRIMARY_HORIZON_BARS
from .features import FeatureBundle
from .mathutils import normal_cdf_approx
from .models import FamilyPrediction


@dataclass(frozen=True)
class Trade:
    family: str
    fold: int
    symbol: str
    decision_ms: int
    entry_ms: int
    exit_ms: int
    side: int
    expected_return: float
    probability_cover_cost: float
    downside_quantile: float
    uncertainty: float
    gross_pnl: float
    fees: float
    spread_slippage: float
    impact: float
    funding: float
    net_pnl: float
    adverse_net_pnl: float

    def as_dict(self) -> dict:
        value = asdict(self)
        value["decision"] = "LONG" if self.side > 0 else "SHORT"
        return value


def _fold_index(folds: tuple[Fold, ...], row: int) -> int:
    for fold in folds:
        if fold.evaluation_start <= row < fold.evaluation_end:
            return fold.index
    raise RuntimeError(f"row {row} is outside evaluation folds")


def _column_execution_costs(
    bundle: FeatureBundle,
    *,
    row: int,
    exit_row: int,
    column: int,
    side: int,
) -> tuple[float, float, float, float]:
    contract = ECONOMIC_CONTRACT
    notional = contract.notional_per_trade_usdt
    exit_reference = exit_row - 1
    entry_spread = float(bundle.spread_bps[row, column])
    exit_spread = float(bundle.spread_bps[exit_reference, column])
    entry_quote = float(bundle.data.fields["quote_volume"][row, column])
    exit_quote = float(
        bundle.data.fields["quote_volume"][exit_reference, column]
    )
    if not all(
        np.isfinite(value) and value > 0.0
        for value in (entry_spread, exit_spread, entry_quote, exit_quote)
    ):
        raise RuntimeError("invalid execution-cost primitive")
    fees = (
        2.0
        * contract.taker_fee_bps_per_side
        / 10_000.0
        * notional
    )
    spread_slippage = (
        max(contract.minimum_slippage_bps_per_side, entry_spread / 2.0)
        + max(contract.minimum_slippage_bps_per_side, exit_spread / 2.0)
    ) / 10_000.0 * notional
    impact = (
        contract.impact_coefficient_bps
        * (
            np.sqrt(notional / entry_quote)
            + np.sqrt(notional / exit_quote)
        )
        / 10_000.0
        * notional
    )
    funding_rate = float(
        np.nansum(
            bundle.data.fields["funding_applied"][
                row + 1 : exit_row, column
            ]
        )
    )
    # Positive funding is paid by longs and received by shorts.
    funding = notional * float(side) * funding_rate
    return (
        float(fees),
        float(spread_slippage),
        float(impact),
        float(funding),
    )


def _maximum_drawdown(trades: list[Trade]) -> float:
    if not trades:
        return 0.0
    by_exit: dict[int, float] = {}
    for trade in trades:
        by_exit[trade.exit_ms] = by_exit.get(trade.exit_ms, 0.0) + trade.net_pnl
    equity = ECONOMIC_CONTRACT.initial_capital_usdt
    peak = equity
    drawdown = 0.0
    for timestamp in sorted(by_exit):
        equity += by_exit[timestamp]
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    return float(drawdown)


def _profit_factor(values: list[float]) -> float | None:
    gains = sum(value for value in values if value > 0.0)
    losses = -sum(value for value in values if value < 0.0)
    if losses <= 0.0:
        return None if gains <= 0.0 else float(gains / 1e-12)
    return float(gains / losses)


def evaluate_family(
    bundle: FeatureBundle,
    prediction: FamilyPrediction,
    folds: tuple[Fold, ...],
) -> dict:
    contract = ECONOMIC_CONTRACT
    target = bundle.targets[PRIMARY_HORIZON_BARS]
    evaluation_rows = np.concatenate(
        [
            bundle.decision_rows[
                (bundle.decision_rows >= fold.evaluation_start)
                & (bundle.decision_rows < fold.evaluation_end)
            ]
            for fold in folds
        ]
    )
    columns = len(bundle.data.symbols)
    trades: list[Trade] = []
    long_count = 0
    short_count = 0
    flat_count = 0
    rejected = {
        "missing": 0,
        "inactive": 0,
        "cost_hurdle": 0,
        "probability": 0,
        "change_point": 0,
        "downside": 0,
        "capacity": 0,
    }
    for row in evaluation_rows:
        candidates = []
        for column in range(columns):
            if not bundle.data.active[row, column]:
                rejected["inactive"] += 1
                continue
            values = (
                prediction.expected_return[row, column],
                prediction.sigma[row, column],
                prediction.uncertainty[row, column],
                prediction.change_probability[row, column],
                bundle.estimated_round_trip_cost[row, column],
                target[row, column],
            )
            if not all(np.isfinite(value) for value in values):
                rejected["missing"] += 1
                continue
            expected = float(prediction.expected_return[row, column])
            sigma = max(float(prediction.sigma[row, column]), 1e-8)
            uncertainty = max(
                float(prediction.uncertainty[row, column]), 1e-8
            )
            change_probability = float(
                prediction.change_probability[row, column]
            )
            estimated_cost = float(
                bundle.estimated_round_trip_cost[row, column]
            )
            if abs(expected) < (
                estimated_cost * contract.cost_hurdle_multiplier
            ):
                rejected["cost_hurdle"] += 1
                continue
            probability = float(
                normal_cdf_approx(
                    np.asarray([(abs(expected) - estimated_cost) / sigma])
                )[0]
            )
            if probability < contract.minimum_probability_cover_cost:
                rejected["probability"] += 1
                continue
            if change_probability > contract.maximum_change_probability:
                rejected["change_point"] += 1
                continue
            downside = abs(expected) - uncertainty
            if (
                downside
                < -contract.maximum_downside_quantile_fraction
            ):
                rejected["downside"] += 1
                continue
            score = (abs(expected) - estimated_cost) / uncertainty
            candidates.append(
                (
                    score,
                    column,
                    1 if expected > 0.0 else -1,
                    expected,
                    sigma,
                    uncertainty,
                    probability,
                )
            )
        candidates.sort(reverse=True)
        selected = candidates[: contract.maximum_simultaneous_positions]
        rejected["capacity"] += max(
            0, len(candidates) - len(selected)
        )
        flat_count += columns - len(selected)
        for (
            _,
            column,
            side,
            expected,
            sigma,
            uncertainty,
            probability,
        ) in selected:
            entry_row = int(row) + 1
            exit_row = entry_row + PRIMARY_HORIZON_BARS
            if exit_row >= bundle.data.bars:
                flat_count += 1
                continue
            try:
                fees, spread_slippage, impact, funding = (
                    _column_execution_costs(
                        bundle,
                        row=int(row),
                        exit_row=exit_row,
                        column=column,
                        side=side,
                    )
                )
            except RuntimeError:
                flat_count += 1
                rejected["missing"] += 1
                continue
            gross = (
                contract.notional_per_trade_usdt
                * side
                * float(target[row, column])
            )
            execution_cost = fees + spread_slippage + impact
            net = gross - execution_cost - funding
            adverse = (
                gross
                - contract.adverse_cost_multiplier * execution_cost
                - funding
            )
            trades.append(
                Trade(
                    family=prediction.family,
                    fold=_fold_index(folds, int(row)),
                    symbol=bundle.data.symbols[column],
                    decision_ms=int(bundle.data.opens[row] + 900_000),
                    entry_ms=int(bundle.data.opens[entry_row]),
                    exit_ms=int(bundle.data.opens[exit_row]),
                    side=side,
                    expected_return=expected,
                    probability_cover_cost=probability,
                    downside_quantile=abs(expected) - uncertainty,
                    uncertainty=uncertainty,
                    gross_pnl=gross,
                    fees=fees,
                    spread_slippage=spread_slippage,
                    impact=impact,
                    funding=funding,
                    net_pnl=net,
                    adverse_net_pnl=adverse,
                )
            )
            if side > 0:
                long_count += 1
            else:
                short_count += 1

    by_symbol = {symbol: 0.0 for symbol in bundle.data.symbols}
    by_period = {str(fold.index): 0.0 for fold in folds}
    for trade in trades:
        by_symbol[trade.symbol] += trade.net_pnl
        by_period[str(trade.fold)] += trade.net_pnl
    best_symbol = max(by_symbol, key=by_symbol.get) if by_symbol else None
    best_period = max(by_period, key=by_period.get) if by_period else None
    worst_period = min(by_period, key=by_period.get) if by_period else None
    gross = float(sum(trade.gross_pnl for trade in trades))
    fees = float(sum(trade.fees for trade in trades))
    spread_slippage = float(
        sum(trade.spread_slippage for trade in trades)
    )
    impact = float(sum(trade.impact for trade in trades))
    funding = float(sum(trade.funding for trade in trades))
    net = float(sum(trade.net_pnl for trade in trades))
    adverse = float(sum(trade.adverse_net_pnl for trade in trades))
    max_drawdown = _maximum_drawdown(trades)
    pf = _profit_factor([trade.net_pnl for trade in trades])
    positive_periods = sum(value > 0.0 for value in by_period.values())
    net_without_best_symbol = (
        net - by_symbol[best_symbol] if best_symbol is not None else net
    )
    net_without_best_period = (
        net - by_period[best_period] if best_period is not None else net
    )
    eligibility = {
        "positive_gross_edge": bool(gross > 0.0),
        "positive_net": bool(net > 0.0),
        "positive_adverse_net": bool(adverse > 0.0),
        "profit_factor_gt_one": bool(
            pf is not None and pf > 1.0
        ),
        "not_best_symbol_dependent": bool(
            net_without_best_symbol > 0.0
        ),
        "not_best_period_dependent": bool(
            net_without_best_period > 0.0
        ),
        "temporal_stability": bool(
            positive_periods >= contract.minimum_positive_periods
        ),
        "drawdown_compatible": bool(
            max_drawdown
            <= contract.initial_capital_usdt
            * contract.maximum_drawdown_fraction
        ),
        "more_than_trivial_sample": bool(len(trades) >= 100),
    }
    return {
        "family": prediction.family,
        "symbols": list(bundle.data.symbols),
        "time_span": {
            "start_ms": int(
                bundle.data.opens[folds[0].evaluation_start]
            ),
            "end_exclusive_ms": int(
                bundle.data.opens[folds[-1].evaluation_end - 1] + 900_000
            ),
        },
        "closed_trades": len(trades),
        "long_count": long_count,
        "short_count": short_count,
        "flat_count": flat_count,
        "gross_pnl": gross,
        "gross_expectancy": (
            gross / len(trades) if trades else 0.0
        ),
        "fees": fees,
        "spread_slippage": spread_slippage,
        "impact": impact,
        "funding": funding,
        "net_pnl": net,
        "adverse_cost_net_pnl": adverse,
        "profit_factor": pf,
        "expectancy": net / len(trades) if trades else 0.0,
        "turnover": (
            2.0 * contract.notional_per_trade_usdt * len(trades)
        ),
        "maximum_drawdown": max_drawdown,
        "return_to_drawdown": (
            net / max_drawdown if max_drawdown > 0.0 else None
        ),
        "best_period": (
            {"fold": int(best_period), "net_pnl": by_period[best_period]}
            if best_period is not None
            else None
        ),
        "worst_period": (
            {"fold": int(worst_period), "net_pnl": by_period[worst_period]}
            if worst_period is not None
            else None
        ),
        "period_net_pnl": by_period,
        "positive_periods": positive_periods,
        "symbol_net_pnl": by_symbol,
        "best_symbol": best_symbol,
        "net_pnl_without_best_symbol": net_without_best_symbol,
        "net_pnl_without_best_period": net_without_best_period,
        "rejected": rejected,
        "eligibility": eligibility,
        "eligible_for_shadow": bool(all(eligibility.values())),
        "trades": [trade.as_dict() for trade in trades],
    }
