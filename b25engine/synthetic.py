"""Synthetic panels for the repair tests.

Real-data tests cannot isolate a single defect: a fold-contamination bug and a
funding bug both show up as "the number moved".  These builders create panels
where exactly one economic fact is true by construction, so a test can assert
that fact and nothing else.
"""
from __future__ import annotations

import numpy as np

from .clock import HOUR_MS, M15_MS
from .data import FIELDS, Panel
from .distribution import ResidualLaw
from .folds import Fold
from .replay import MarketContext, SignalBundle

#: 2021-01-01T00:00:00Z, a whole hour so decision bars land on the hour.
EPOCH_MS = 1_609_459_200_000


def normal_law(samples: int = 8_000, seed: int = 7) -> ResidualLaw:
    generator = np.random.default_rng(seed)
    residual = generator.standard_normal(samples)
    return ResidualLaw.from_residuals(
        residual, np.ones(samples), source="synthetic_standard_normal"
    )


def build_panel(
    close: np.ndarray,
    *,
    symbols: tuple[str, ...],
    open_: np.ndarray | None = None,
    high: np.ndarray | None = None,
    low: np.ndarray | None = None,
    quote_volume: float = 1.0e9,
    funding: np.ndarray | None = None,
) -> Panel:
    bars = close.shape[0]
    opens = EPOCH_MS + np.arange(bars, dtype=np.int64) * M15_MS
    arrays: dict[str, np.ndarray] = {}
    arrays["close"] = close.astype(np.float64)
    arrays["open"] = (close if open_ is None else open_).astype(np.float64)
    arrays["high"] = (
        np.fmax(arrays["open"], arrays["close"]) if high is None else high
    ).astype(np.float64)
    arrays["low"] = (
        np.fmin(arrays["open"], arrays["close"]) if low is None else low
    ).astype(np.float64)
    observed = np.isfinite(arrays["close"])
    for name in FIELDS:
        if name in arrays:
            continue
        if name == "quote_volume":
            arrays[name] = np.where(observed, quote_volume, np.nan)
        elif name == "funding_applied":
            arrays[name] = (
                np.zeros_like(arrays["close"]) if funding is None else funding
            ).astype(np.float64)
        elif name == "trade_count":
            arrays[name] = np.where(observed, 5_000.0, np.nan)
        elif name in ("mark_close", "index_close"):
            arrays[name] = arrays["close"].copy()
        elif name == "premium_close":
            arrays[name] = np.where(observed, 0.0, np.nan)
        else:
            arrays[name] = np.where(observed, quote_volume / 2.0, np.nan)
    universe = {int(opens[0]): symbols}
    panel = Panel(
        dataset_id="synthetic",
        manifest_sha256="synthetic",
        symbols=symbols,
        opens=opens,
        arrays=arrays,
        universe_monthly=universe,
        split="SYNTHETIC",
    )
    panel.assert_regular_grid()
    return panel


def build_context(
    panel: Panel,
    *,
    stop_fraction: float = 0.07,
    stop_probability: float = 0.20,
    funding_forecast: float = 0.0,
    turbulent: float = 0.10,
    break_intensity: float = 0.10,
    tradable: bool = True,
    beta: float = 1.0,
) -> MarketContext:
    shape = (panel.bars, len(panel.symbols))
    ones = np.ones(shape)
    observed = np.isfinite(panel.field("close"))
    return MarketContext(
        spread_bps=ones * 2.0,
        causal_quote_volume=np.where(
            observed, float(panel.field("quote_volume")[observed][0]), 1.0e9
        ),
        stop_fraction=ones * stop_fraction,
        stop_probability=ones * stop_probability,
        funding_forecast=ones * funding_forecast,
        turbulent_posterior=ones * turbulent,
        break_intensity=ones * break_intensity,
        tradable_regime=np.full(shape, tradable),
        universe=observed.copy(),
        beta_exposure=ones * beta,
        regime_codes=np.full(shape, 2, dtype=np.int8),
    )


def build_signals(
    panel: Panel,
    folds: tuple[Fold, ...],
    *,
    mu: float,
    se_mu: float = 0.001,
    sigma: float = 0.02,
    horizon_bars: int = 48,
    decision_every_bars: int = 4,
    law: ResidualLaw | None = None,
    columns: tuple[int, ...] | None = None,
) -> SignalBundle:
    shape = (panel.bars, len(panel.symbols))
    mu_array = np.full(shape, np.nan, dtype=np.float32)
    se_array = np.full(shape, np.nan, dtype=np.float32)
    sigma_array = np.full(shape, np.nan, dtype=np.float32)
    decision = ((panel.opens + M15_MS) % HOUR_MS) == 0
    targets = (
        range(len(panel.symbols)) if columns is None else columns
    )
    for fold in folds:
        rows = np.arange(fold.evaluation_start, fold.evaluation_end)
        rows = rows[decision[rows]]
        for column in targets:
            mu_array[rows, column] = mu
            se_array[rows, column] = se_mu
            sigma_array[rows, column] = sigma
    resolved = law or normal_law()
    return SignalBundle(
        mu=mu_array,
        se_mu=se_array,
        sigma=sigma_array,
        horizon_bars={fold.index: horizon_bars for fold in folds},
        laws={fold.index: resolved for fold in folds},
        folds=folds,
        diagnostics={"synthetic": True},
    )


def two_folds(bars_per_fold: int, *, start: int = 8) -> tuple[Fold, ...]:
    """Two adjacent evaluation windows; fit windows are nominal for tests."""
    return (
        Fold(
            index=0,
            outer_fit_start=0,
            outer_fit_end=start,
            inner_fit_end=start // 2,
            inner_validation_start=start // 2 + 1,
            inner_validation_end=start,
            evaluation_start=start,
            evaluation_end=start + bars_per_fold,
            purge_bars=0,
            embargo_bars=0,
        ),
        Fold(
            index=1,
            outer_fit_start=0,
            outer_fit_end=start,
            inner_fit_end=start // 2,
            inner_validation_start=start // 2 + 1,
            inner_validation_end=start,
            evaluation_start=start + bars_per_fold,
            evaluation_end=start + 2 * bars_per_fold,
            purge_bars=0,
            embargo_bars=0,
        ),
    )
