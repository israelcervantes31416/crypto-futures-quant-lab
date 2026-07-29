"""B26 economic and distributional evaluation helpers."""
from __future__ import annotations

from collections import defaultdict

import numpy as np

from b25engine.calibration import (
    brier_score,
    calibration_report,
    coverage,
    expected_calibration_error,
)
from b25engine.distribution import PredictiveDistribution
from b25engine.folds import decision_indices
from b25engine.metrics import (
    compute_metrics,
    concentration,
    net_excluding,
)
from .model import HORIZONS
from .regime import REGIMES
from .terminal import HORIZON_MASK_NAMES, routed_outcome, safe_horizon_outcomes


def compute_b26_metrics(
    result,
    panel,
    context,
    *,
    initial_equity: float,
    folds,
) -> dict:
    """Inherited full battery plus correctly labelled B26 regime attribution."""
    metrics = compute_metrics(
        result,
        panel,
        context,
        initial_equity=initial_equity,
        folds=folds,
    )
    by_regime: dict[str, float] = defaultdict(float)
    by_regime_count: dict[str, int] = defaultdict(int)
    for trade in result.trades:
        code = int(context.regime_codes[trade.signal_index, trade.column])
        name = REGIMES[code] if 0 <= code < len(REGIMES) else "UNKNOWN"
        by_regime[name] += trade.net_usdt
        by_regime_count[name] += 1
    total = float(metrics["net_pnl_usdt"])
    regime_concentration = concentration(by_regime)
    metrics["net_by_regime"] = dict(sorted(by_regime.items()))
    metrics["trade_count_by_regime"] = dict(sorted(by_regime_count.items()))
    metrics["regime_concentration"] = regime_concentration
    metrics["net_without_best_regime"] = net_excluding(
        by_regime, total, regime_concentration["largest_key"]
    )
    years = metrics["net_by_year"]
    metrics["positive_year_share"] = (
        float(np.mean(np.asarray(list(years.values())) > 0.0)) if years else 0.0
    )
    metrics["worst_year_net_usdt"] = (
        float(min(years.values())) if years else 0.0
    )
    return metrics


def _group_report(
    outcome: np.ndarray,
    mu: np.ndarray,
    threshold: np.ndarray,
    probability: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
    group: np.ndarray,
    *,
    minimum: int = 500,
) -> dict:
    rows = {}
    for name in np.unique(group):
        mask = group == name
        if int(mask.sum()) < minimum:
            continue
        event = (outcome[mask] > threshold[mask]).astype(np.float64)
        rows[str(name)] = {
            "central_90_coverage": coverage(
                outcome[mask], lower[mask], upper[mask]
            ),
            "expected_calibration_error": expected_calibration_error(
                probability[mask], event
            ),
            "brier": brier_score(probability[mask], event),
            "mean_absolute_error": float(
                np.mean(np.abs(mu[mask] - outcome[mask]))
            ),
            "observations": int(mask.sum()),
        }
    return rows


def calibration_for_signals(
    panel,
    signals,
    round_trip_cost_fraction: np.ndarray,
    context,
) -> dict:
    """Score the routed outcome implied by per-observation horizon weights."""
    open_ = panel.field("open").astype(np.float64)
    pooled = {
        "outcome": [],
        "mu": [],
        "se": [],
        "sigma": [],
        "cost": [],
        "probability": [],
        "lower": [],
        "upper": [],
        "year": [],
        "regime": [],
        "symbol": [],
        "horizon": [],
        "side": [],
        "volatility": [],
        "liquidity": [],
    }
    per_fold = {}
    terminal_counts = {
        HORIZON_MASK_NAMES[horizon]: {"executable": 0, "excluded": 0}
        for horizon in HORIZONS
    }
    columns = len(panel.symbols)
    for fold in signals.folds:
        rows = decision_indices(
            panel.opens, fold.evaluation_start, fold.evaluation_end
        )
        weights = signals.diagnostics["_horizon_weights"][fold.index]
        outcomes, executable = safe_horizon_outcomes(open_, rows)
        for index, horizon in enumerate(HORIZONS):
            name = HORIZON_MASK_NAMES[horizon]
            terminal_counts[name]["executable"] += int(executable[index].sum())
            terminal_counts[name]["excluded"] += int(
                executable.shape[1] - executable[index].sum()
            )
        outcome, complete_routed_label = routed_outcome(
            outcomes, executable, weights
        )
        mu = signals.mu[rows].reshape(-1).astype(np.float64)
        se = signals.se_mu[rows].reshape(-1).astype(np.float64)
        sigma = signals.sigma[rows].reshape(-1).astype(np.float64)
        cost = round_trip_cost_fraction[rows].reshape(-1).astype(np.float64)
        usable = (
            np.isfinite(outcome)
            & np.isfinite(mu)
            & np.isfinite(se)
            & np.isfinite(sigma)
            & np.isfinite(cost)
            & complete_routed_label
        )
        if usable.sum() < 500:
            continue
        law = signals.laws[fold.index]
        distribution = PredictiveDistribution(
            mu=mu[usable],
            se_mu=se[usable],
            sigma=sigma[usable],
            law=law,
        )
        per_fold[str(fold.index)] = {
            **calibration_report(
                outcome=outcome[usable],
                distribution=distribution,
                threshold=cost[usable],
            ),
            "observations": int(usable.sum()),
        }
        probability = distribution.probability_above(cost[usable])
        lower = distribution.quantile(0.05)
        upper = distribution.quantile(0.95)
        stamps = np.repeat(panel.opens[rows], columns)
        years = np.asarray([str(np.datetime64(int(x), "ms"))[:4] for x in stamps])
        regimes = context.regime_codes[rows].reshape(-1)
        symbols = np.tile(np.asarray(panel.symbols), rows.size)
        dominant = np.asarray(HORIZONS)[np.argmax(weights, axis=0)]
        volatility = np.asarray(context.stop_fraction[rows]).reshape(-1)
        liquidity = np.asarray(context.causal_quote_volume[rows]).reshape(-1)
        pooled["outcome"].append(outcome[usable])
        pooled["mu"].append(mu[usable])
        pooled["se"].append(se[usable])
        pooled["sigma"].append(sigma[usable])
        pooled["cost"].append(cost[usable])
        pooled["probability"].append(probability)
        pooled["lower"].append(lower)
        pooled["upper"].append(upper)
        pooled["year"].append(years[usable])
        pooled["regime"].append(
            np.asarray(
                [
                    REGIMES[int(code)] if 0 <= int(code) < len(REGIMES)
                    else "UNKNOWN"
                    for code in regimes[usable]
                ]
            )
        )
        pooled["symbol"].append(symbols[usable])
        pooled["horizon"].append(dominant[usable].astype(str))
        pooled["side"].append(np.where(mu[usable] >= 0.0, "LONG", "SHORT"))
        pooled["volatility"].append(volatility[usable])
        pooled["liquidity"].append(liquidity[usable])
    if not pooled["outcome"]:
        return {
            "pooled": {},
            "by_fold": per_fold,
            "terminal_horizon_masks": terminal_counts,
        }

    values = {name: np.concatenate(parts) for name, parts in pooled.items()}
    # Reporting buckets are derived only from the scored TRAIN outer observations;
    # they do not feed a threshold or model choice.
    for name in ("volatility", "liquidity"):
        x = values[name]
        q1, q2 = np.nanquantile(x, [1.0 / 3.0, 2.0 / 3.0])
        values[name] = np.where(
            x <= q1, "LOW", np.where(x <= q2, "MID", "HIGH")
        )
    # Quantiles and probabilities were computed with their own fold-specific law
    # before pooling.  No fold's conformal residuals are applied to another.
    total = sum(row["observations"] for row in per_fold.values())
    coverage = sum(
        row["observations"] * row["central_90_coverage"]["coverage"]
        for row in per_fold.values()
    ) / max(total, 1)
    ece = sum(
        row["observations"] * row["expected_calibration_error"]
        for row in per_fold.values()
    ) / max(total, 1)
    report = {
        "observations": int(total),
        "central_90_coverage": {"coverage": float(coverage), "samples": int(total)},
        "expected_calibration_error": float(ece),
        "aggregation": "sample-weighted fold-specific conformal laws",
    }
    grouped = {}
    for name in (
        "year",
        "regime",
        "symbol",
        "horizon",
        "side",
        "volatility",
        "liquidity",
    ):
        grouped[name] = _group_report(
            values["outcome"],
            values["mu"],
            values["cost"],
            values["probability"],
            values["lower"],
            values["upper"],
            values[name],
        )
    return {
        "pooled": report,
        "by_fold": per_fold,
        "by_group": grouped,
        "fold_specific_laws_preserved": True,
        "terminal_horizon_masks": terminal_counts,
    }
