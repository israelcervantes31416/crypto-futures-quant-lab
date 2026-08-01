"""Causal realised measures, cross-market variation and future path functionals.

Every quantity carries an explicit direction in time.  Anything named ``state`` uses
only events through the end of the decision bucket; anything named ``future`` is an
outcome and may never enter a decision.  Windows are aligned to the decision cadence
so that block reductions are exact rather than approximate.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .data import BUCKETS_PER_DAY, EventPanel

WINDOWS = {"5m": 60, "15m": 180, "1h": 720, "4h": 2880}
_EPS = 1e-16


def _cumulative(x: np.ndarray) -> np.ndarray:
    out = np.zeros((x.shape[0], x.shape[1] + 1), dtype=np.float64)
    np.cumsum(x, axis=1, out=out[:, 1:])
    return out


def _window(cum: np.ndarray, at: np.ndarray, width: int) -> np.ndarray:
    """Sum over the ``width`` buckets ending at bucket count ``at`` (inclusive)."""
    return cum[:, at] - cum[:, np.maximum(at - width, 0)]


@dataclass(frozen=True)
class DecisionState:
    """Causal feature block plus the future outcomes used only for evaluation."""

    at: np.ndarray                     # buckets consumed at each decision (1-based)
    names: tuple[str, ...]
    features: np.ndarray               # (groups, times, features)
    entry_log_price: np.ndarray        # (groups, times)
    day_code: np.ndarray
    symbol_code: np.ndarray
    month: np.ndarray
    day_label: np.ndarray
    entry_ms: np.ndarray
    future: dict[str, np.ndarray]      # keyed outcome arrays, (groups, times)
    increments: dict[str, np.ndarray]  # (groups, times, steps) 5-minute future path
    funding_sum: dict[str, np.ndarray]
    horizons: dict[str, int]

    @property
    def groups(self) -> int:
        return self.features.shape[0]

    @property
    def times(self) -> int:
        return self.features.shape[1]

    def column(self, name: str) -> np.ndarray:
        return self.features[:, :, self.names.index(name)]

    def flat(self, array: np.ndarray) -> np.ndarray:
        if array.ndim == 3:
            return array.reshape(-1, array.shape[-1])
        return array.reshape(-1)


def _block_extrema(values: np.ndarray, step: int) -> tuple[np.ndarray, np.ndarray]:
    blocks = values.reshape(values.shape[0], -1, step)
    return blocks.max(axis=2), blocks.min(axis=2)


def _future_extrema(
    log_price: np.ndarray, at: np.ndarray, horizon: int, step: int
) -> tuple[np.ndarray, np.ndarray]:
    """Running max/min of the future window, exactly, using aligned block reductions."""
    block_max, block_min = _block_extrema(log_price, step)
    n_blocks = block_max.shape[1]
    first = at // step                          # first future block per decision
    span = horizon // step
    groups, times = log_price.shape[0], at.size
    hi = np.full((groups, times), -np.inf)
    lo = np.full((groups, times), np.inf)
    for offset in range(span):
        index = first + offset
        valid = index < n_blocks
        if not valid.any():
            break
        take = np.where(valid, index, 0)
        candidate_hi = block_max[:, take]
        candidate_lo = block_min[:, take]
        mask = np.broadcast_to(valid, (groups, times))
        hi = np.where(mask, np.maximum(hi, candidate_hi), hi)
        lo = np.where(mask, np.minimum(lo, candidate_lo), lo)
    return hi, lo


def _first_passage(
    log_price: np.ndarray,
    at: np.ndarray,
    horizon: int,
    step: int,
    entry: np.ndarray,
    level: np.ndarray,
    upward: bool,
) -> np.ndarray:
    """Index of the first future block whose extremum breaches ``level``; -1 if never."""
    block_max, block_min = _block_extrema(log_price, step)
    n_blocks = block_max.shape[1]
    first = at // step
    span = horizon // step
    groups, times = log_price.shape[0], at.size
    out = np.full((groups, times), -1, dtype=np.int32)
    target = entry + level if upward else entry - level
    for offset in range(span):
        index = first + offset
        valid = index < n_blocks
        if not valid.any():
            break
        take = np.where(valid, index, 0)
        series = block_max[:, take] if upward else block_min[:, take]
        hit = (series >= target) if upward else (series <= target)
        hit &= np.broadcast_to(valid, (groups, times)) & (out < 0)
        out = np.where(hit, offset, out)
    return out


def build_state(panel: EventPanel, contract: dict) -> DecisionState:
    clock = contract["decision_clock"]
    step = clock["cadence_seconds"] * 1000 // 5000
    warm = clock["within_day_warmup_buckets"]
    horizons = {
        f"{int(h)}h": int(h) * 3600 * 1000 // 5000
        for h in [contract["horizon"]["primary_hours"], *contract["horizon"]["auxiliary_hours"]]
    }
    shortest = min(horizons.values())

    price = panel.field("price")
    log_perp = np.log(price[:, :, 1])
    log_spot = np.log(price[:, :, 0])
    counts = panel.field("counts").astype(np.float64)
    marks = panel.field("log_marks").astype(np.float64)
    impact = panel.field("signed_impact").astype(np.float64)
    premium = panel.field("premium")
    metrics = panel.field("metrics")
    funding = panel.field("funding")
    funding_event = panel.field("funding_event")

    r_perp = np.zeros_like(log_perp)
    r_perp[:, 1:] = np.diff(log_perp, axis=1)
    r_spot = np.zeros_like(log_spot)
    r_spot[:, 1:] = np.diff(log_spot, axis=1)
    basis = log_perp - log_spot

    up = np.maximum(r_perp, 0.0)
    down = np.minimum(r_perp, 0.0)
    cum = {
        "rv": _cumulative(r_perp ** 2),
        "rs_up": _cumulative(up ** 2),
        "rs_down": _cumulative(down ** 2),
        "bpv": _cumulative(np.abs(r_perp) * np.abs(np.roll(r_perp, 1, axis=1))),
        "rq": _cumulative(r_perp ** 4),
        "abs": _cumulative(np.abs(r_perp)),
        "rv_spot": _cumulative(r_spot ** 2),
        "cov": _cumulative(r_perp * r_spot),
        "lead": _cumulative(r_perp * np.roll(r_spot, 1, axis=1)),
        "lag": _cumulative(np.roll(r_perp, 1, axis=1) * r_spot),
    }
    for index, name in enumerate(("spot_buy", "spot_sell", "perp_buy", "perp_sell")):
        cum[f"n_{name}"] = _cumulative(counts[:, :, index])
        cum[f"m_{name}"] = _cumulative(marks[:, :, index])
        cum[f"i_{name}"] = _cumulative(impact[:, :, index])
    cum["funding_event"] = _cumulative(funding_event)

    at = np.arange(warm, BUCKETS_PER_DAY - shortest + 1, step, dtype=np.int64)
    if at.size == 0:
        raise ValueError("no admissible decision times")
    entry_log_price = log_perp[:, at - 1]

    features: dict[str, np.ndarray] = {}
    for label, width in WINDOWS.items():
        rv = _window(cum["rv"], at, width)
        rs_up = _window(cum["rs_up"], at, width)
        rs_down = _window(cum["rs_down"], at, width)
        bpv = _window(cum["bpv"], at, width) * (np.pi / 2.0)
        rq = _window(cum["rq"], at, width)
        safe_rv = np.maximum(rv, _EPS)
        features[f"lvar_{label}"] = np.log(safe_rv / width)
        features[f"semivar_{label}"] = (rs_up - rs_down) / safe_rv
        features[f"jumpshare_{label}"] = np.clip((rv - bpv) / safe_rv, -1.0, 1.0)
        features[f"lquart_{label}"] = np.log(np.maximum(rq, 1e-24)) - 2.0 * np.log(safe_rv)
        buy_n = _window(cum["n_perp_buy"], at, width)
        sell_n = _window(cum["n_perp_sell"], at, width)
        features[f"ofi_count_{label}"] = (buy_n - sell_n) / np.maximum(buy_n + sell_n, 1.0)
        buy_m = _window(cum["m_perp_buy"], at, width)
        sell_m = _window(cum["m_perp_sell"], at, width)
        features[f"ofi_notional_{label}"] = (buy_m - sell_m) / np.maximum(
            buy_m + sell_m, _EPS
        )
        sbuy_m = _window(cum["m_spot_buy"], at, width)
        ssell_m = _window(cum["m_spot_sell"], at, width)
        features[f"ofi_spot_{label}"] = (sbuy_m - ssell_m) / np.maximum(
            sbuy_m + ssell_m, _EPS
        )
        features[f"impact_{label}"] = (
            _window(cum["i_perp_buy"], at, width) + _window(cum["i_perp_sell"], at, width)
        ) / np.maximum(buy_m + sell_m, _EPS)
        features[f"lintensity_{label}"] = np.log1p(buy_n + sell_n) - np.log(width)
        features[f"ret_{label}"] = entry_log_price - log_perp[:, np.maximum(at - width, 0)]
        rv_spot = np.maximum(_window(cum["rv_spot"], at, width), _EPS)
        features[f"cov_share_{label}"] = _window(cum["cov"], at, width) / np.sqrt(
            safe_rv * rv_spot
        )
        features[f"leadlag_{label}"] = (
            _window(cum["lead"], at, width) - _window(cum["lag"], at, width)
        ) / np.sqrt(safe_rv * rv_spot)

    # volatility of volatility: dispersion of 5-minute variance inside the 1h window
    rv_5m_series = cum["rv"][:, step::step] - cum["rv"][:, :-step:step]
    lrv_5m = np.log(np.maximum(rv_5m_series, _EPS))
    lrv_cum = _cumulative(lrv_5m)
    lrv_sq_cum = _cumulative(lrv_5m ** 2)
    blocks_at = at // step
    for label, width in (("1h", 12), ("4h", 48)):
        mean = _window(lrv_cum, blocks_at, width) / width
        second = _window(lrv_sq_cum, blocks_at, width) / width
        features[f"volvol_{label}"] = np.sqrt(np.maximum(second - mean ** 2, 0.0))
    features["vol_expansion"] = features["lvar_15m"] - features["lvar_4h"]
    features["vol_slope"] = features["lvar_1h"] - features["lvar_4h"]

    features["basis_bps"] = basis[:, at - 1] * 1e4
    features["basis_change_1h"] = (
        basis[:, at - 1] - basis[:, np.maximum(at - 720, 0)]
    ) * 1e4
    basis_mean = _cumulative(basis)[:, at] / np.maximum(at, 1)
    features["basis_deviation_bps"] = (basis[:, at - 1] - basis_mean) * 1e4
    features["premium_bps"] = premium[:, at - 1] * 1e4
    features["funding_bps"] = funding[:, at - 1] * 1e4
    log_oi = np.log(np.maximum(metrics[:, :, 0], _EPS))
    features["oi_change_1h"] = log_oi[:, at - 1] - log_oi[:, np.maximum(at - 720, 0)]
    features["oi_change_4h"] = log_oi[:, at - 1] - log_oi[:, np.maximum(at - 2880, 0)]
    for index, name in enumerate(
        ("toptrader_notional", "toptrader_accounts", "long_short_accounts", "taker_volume"),
        start=2,
    ):
        features[f"ratio_{name}"] = np.log(np.maximum(metrics[:, at - 1, index], _EPS))
    hours = at * 5.0 / 3600.0
    for harmonic in (1, 2):
        features[f"tod_sin{harmonic}"] = np.tile(
            np.sin(2 * np.pi * harmonic * hours / 24.0), (panel.groups, 1)
        )
        features[f"tod_cos{harmonic}"] = np.tile(
            np.cos(2 * np.pi * harmonic * hours / 24.0), (panel.groups, 1)
        )
    features["hours_to_flat"] = np.tile(
        (BUCKETS_PER_DAY - at) * 5.0 / 3600.0, (panel.groups, 1)
    )
    features["is_eth"] = np.repeat(
        (panel.symbol_code == 1).astype(np.float64)[:, None], at.size, axis=1
    )

    names = tuple(sorted(features))
    block = np.stack([features[name] for name in names], axis=-1)
    block = np.nan_to_num(block, nan=0.0, posinf=0.0, neginf=0.0)

    future: dict[str, np.ndarray] = {}
    increments: dict[str, np.ndarray] = {}
    funding_sum: dict[str, np.ndarray] = {}
    for label, horizon in horizons.items():
        end = np.minimum(at + horizon, BUCKETS_PER_DAY)
        future[f"return_{label}"] = log_perp[:, end - 1] - entry_log_price
        future[f"rv_{label}"] = cum["rv"][:, end] - cum["rv"][:, at]
        future[f"rs_up_{label}"] = cum["rs_up"][:, end] - cum["rs_up"][:, at]
        future[f"rs_down_{label}"] = cum["rs_down"][:, end] - cum["rs_down"][:, at]
        bpv = (cum["bpv"][:, end] - cum["bpv"][:, at]) * (np.pi / 2.0)
        future[f"jump_var_{label}"] = np.maximum(
            future[f"rv_{label}"] - bpv, 0.0
        )
        hi, lo = _future_extrema(log_perp, at, horizon, step)
        future[f"mfe_{label}"] = hi - entry_log_price
        future[f"mae_{label}"] = lo - entry_log_price
        future[f"truncated_{label}"] = (at + horizon > BUCKETS_PER_DAY).astype(
            np.float64
        )[None, :] * np.ones((panel.groups, 1))
        steps = horizon // step
        marks_index = (at[:, None] - 1) + step * np.arange(1, steps + 1)[None, :]
        marks_index = np.minimum(marks_index, BUCKETS_PER_DAY - 1)
        path = log_perp[:, marks_index]                    # (groups, times, steps)
        increments[label] = np.diff(
            np.concatenate([entry_log_price[:, :, None], path], axis=2), axis=2
        )
        funding_sum[label] = cum["funding_event"][:, end] - cum["funding_event"][:, at]

    day_label = np.array([panel.days[d] for d in panel.day_code])
    entry_ms = panel.day_start_ms()[:, None] + (at[None, :] * 5000)
    return DecisionState(
        at=at,
        names=names,
        features=block,
        entry_log_price=entry_log_price,
        day_code=panel.day_code,
        symbol_code=panel.symbol_code,
        month=panel.months,
        day_label=day_label,
        entry_ms=entry_ms,
        future=future,
        increments=increments,
        funding_sum=funding_sum,
        horizons=horizons,
    )


def realised_measure_definitions() -> dict:
    """Exact definitions preserved for reproducibility of the frozen specification."""
    return {
        "bucket_seconds": 5,
        "return": "r_i = log P_i - log P_{i-1} on last perpetual event price per bucket",
        "realised_variance": "RV_w = sum of r_i^2 over the w buckets ending at the decision",
        "positive_semivariance": "RS+_w = sum of max(r_i,0)^2",
        "negative_semivariance": "RS-_w = sum of min(r_i,0)^2",
        "semivariance_asymmetry": "(RS+ - RS-) / RV",
        "bipower_variation": "BPV_w = (pi/2) * sum |r_i| |r_{i-1}|",
        "jump_share": "max(RV - BPV, 0) / RV",
        "log_quarticity_ratio": "log(sum r_i^4) - 2 log(RV)",
        "volatility_of_volatility": "sd of log 5-minute realised variance in the window",
        "vol_expansion": "log(RV_15m / 180) - log(RV_4h / 2880)",
        "order_flow_imbalance": "(buy - sell) / (buy + sell) on log1p(notional/1000) marks",
        "signed_impact": "sum of side * |log price change| * log1p(notional/1000)",
        "spot_perp_covariance_share": "RCov / sqrt(RV_perp RV_spot)",
        "lead_lag": "(RCov(perp_t, spot_{t-1}) - RCov(perp_{t-1}, spot_t)) / sqrt(RV RV)",
        "basis": "log(perpetual last price / spot last price)",
        "maximum_favourable_excursion": "max over the future window of log P - log P_entry",
        "maximum_adverse_excursion": "min over the future window of log P - log P_entry",
        "first_passage": "first 5-minute block whose extremum breaches the barrier",
    }
