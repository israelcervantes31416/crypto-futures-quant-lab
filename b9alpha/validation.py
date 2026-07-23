"""Purged walk-forward validation and cost-aware economic evaluation for B9.

For each trial the TRAIN split is cut into contiguous test folds; the model is
refit on the strictly-prior, purged and embargoed history before each fold and
predicts out-of-fold. The concatenated out-of-fold decisions become a per-bar
LONG/SHORT/FLAT signal, converted to a valid exposure series (no direct flips,
horizon time-stop, day-end forced-flat handled by the frozen backtester) and
scored under BASE/ADVERSE/STRESS costs. All preprocessing is fold-local.
"""
from __future__ import annotations

from decimal import Decimal

import numpy as np

from b34 import backtester
from b9alpha import models as md
from b9alpha import target as tg

DAY_MS = 86_400_000
SCENARIOS = ("BASE", "ADVERSE", "STRESS")


def make_folds(n: int, *, warmup: int, min_train: int, n_folds: int,
               embargo: int, purge: int, max_h: int) -> list[dict]:
    start = max(warmup, min_train)
    if start >= n:
        raise ValueError("insufficient bars for walk-forward")
    edges = np.linspace(start, n, n_folds + 1, dtype=int)
    folds = []
    for i in range(n_folds):
        ts, te = int(edges[i]), int(edges[i + 1])
        train_cutoff = ts - embargo - purge - max_h
        folds.append({"test_start": ts, "test_end": te, "train_cutoff": train_cutoff})
    return folds


def _bt_config(config: dict, scenario: str) -> dict:
    return {
        "interval_ms": config["data"]["interval_ms"],
        "execution": {
            "execution_lag_bars": 1, "same_bar_execution_allowed": False,
            "lookahead_allowed": False, "overnight_allowed": False,
            "force_flat_daily": True, "allowed_exposures": [-1, 0, 1],
        },
        "costs": {
            "fee_taker_per_side": config["costs"]["fee_taker_per_side"],
            "residual_slippage_bps_per_side": config["costs"]["scenarios"][scenario],
        },
    }


def decide(out: dict, barrier: float, uncertainty_max: float) -> np.ndarray:
    """Per-bar raw signal in {-1,0,1} from calibrated probs + cost-aware edge filter."""
    p_long = out["p_long"]; p_short = out["p_short"]; p_flat = out["p_flat"]
    expected = out["expected_return"]
    unc = out["uncertainty"]
    long_ok = (p_long > p_short) & (p_long > p_flat) & (expected > barrier) & (unc <= uncertainty_max)
    short_ok = (p_short > p_long) & (p_short > p_flat) & (expected < -barrier) & (unc <= uncertainty_max)
    signal = np.zeros(p_long.shape[0], dtype=np.int64)
    signal[long_ok] = 1
    signal[short_ok] = -1
    return signal


def positions_from_signal(signal: np.ndarray, time_stop: int) -> list[int]:
    """State machine -> requested exposure series; no direct flips; horizon cap."""
    req = [0] * signal.size
    pos = 0
    held = 0
    for t in range(signal.size):
        s = int(signal[t])
        if pos == 0:
            if s != 0:
                pos, held = s, 1
        else:
            if s == pos and held < time_stop:
                held += 1
            else:
                pos, held = 0, 0
        req[t] = pos
    return req


def _make_model(family: str, config: dict, seed: int):
    if family == "M1":
        return md.M1Logistic(config)
    if family == "M2":
        return md.M2GBT(config, seed=seed)
    if family == "CRG-CAE":
        return md.M3CrgCae(config, seed=seed)
    raise ValueError(f"unknown family {family}")


def _oof_signal_for_symbol(feat: dict, targets: dict, regime: np.ndarray, *,
                           family: str, config: dict, seed: int,
                           drop_groups: tuple[str, ...], uncertainty_max: float) -> np.ndarray:
    X = feat["X"]; valid = feat["valid"]
    n = X.shape[0]
    label = targets["label"]; eligible = targets["eligible"]
    yreg = targets["primary_fwd"]
    barrier = targets["cost_barrier"]
    max_h = max(targets["horizons"])
    time_stop = targets["primary_horizon"]
    wf = config["walkforward"]
    cols = np.array([i for g, idx in feat["groups"].items()
                     for i in idx if g not in drop_groups], dtype=int)
    folds = make_folds(n, warmup=feat["warmup"], min_train=wf["min_train_bars"],
                       n_folds=wf["n_folds"], embargo=wf["embargo_bars"],
                       purge=wf["purge_bars"], max_h=max_h)
    signal = np.zeros(n, dtype=np.int64)
    fold_bounds = []
    for fold in folds:
        tr = np.nonzero(valid & eligible & (np.arange(n) < fold["train_cutoff"]))[0]
        te = np.nonzero(valid & (np.arange(n) >= fold["test_start"]) & (np.arange(n) < fold["test_end"]))[0]
        fold_bounds.append((fold["test_start"], fold["test_end"]))
        if tr.size < 500 or te.size == 0:
            continue
        Xtr = X[np.ix_(tr, cols)]
        model = _make_model(family, config, seed)
        if family == "M1":
            model.fit(Xtr, label[tr], yreg[tr])
            out = model.predict(X[np.ix_(te, cols)])
        elif family == "M2":
            model.fit(Xtr, label[tr], yreg[tr], barrier=barrier)
            out = model.predict(X[np.ix_(te, cols)])
        else:
            model.fit(Xtr, label[tr], yreg[tr], regime[tr], barrier=barrier)
            out = model.predict(X[np.ix_(te, cols)], regime[te])
        signal[te] = decide(out, barrier, uncertainty_max)
    return signal, fold_bounds


def _per_bar_net(rows: list[dict]) -> np.ndarray:
    return np.array([float(Decimal(r["net_return"])) for r in rows], dtype=np.float64)


def evaluate_trial(bundle: dict, feats: dict, targets: dict, regimes: dict, *,
                   family: str, seed: int, drop_groups=(), uncertainty_max=0.6) -> dict:
    """Run the full purged walk-forward + cost-aware backtest for a trial."""
    config = bundle["config"]
    symbols = list(bundle["data"].keys())
    per_symbol = {}
    fold_bounds = None
    for sym in symbols:
        sig, fb = _oof_signal_for_symbol(
            feats[sym], targets[sym], regimes[sym], family=family, config=config,
            seed=seed, drop_groups=tuple(drop_groups), uncertainty_max=uncertainty_max)
        fold_bounds = fb
        req = positions_from_signal(sig, targets[sym]["primary_horizon"])
        rows = bundle["data"][sym].rows
        scen = {}
        for s in SCENARIOS:
            eng = backtester.run_backtest(rows, req, symbol=sym, config=_bt_config(config, s))
            scen[s] = eng
        per_symbol[sym] = {"signal": sig, "req": req, "scen": scen,
                           "opens": bundle["data"][sym].opens}

    # equal-weight portfolio of the per-bar net returns
    metrics = {}
    net_by_scen = {}
    for s in SCENARIOS:
        stacks = [_per_bar_net(per_symbol[sym]["scen"][s]["rows"]) for sym in symbols]
        r_p = np.mean(np.column_stack(stacks), axis=1)
        equity = np.cumprod(1.0 + r_p)
        peak = np.maximum.accumulate(equity)
        maxdd = float(np.max((peak - equity) / peak)) if equity.size else 0.0
        net_by_scen[s] = {"net": float(equity[-1] - 1.0), "maxdd": maxdd, "r_p": r_p}
    r_base = net_by_scen["BASE"]["r_p"]

    opens = per_symbol[symbols[0]]["opens"]
    # gross (sum of per-symbol gross) and cost fraction
    gross = float(np.mean([sum(float(Decimal(r["gross_return"])) for r in per_symbol[sym]["scen"]["BASE"]["rows"]) for sym in symbols]))
    fees = float(np.mean([float(per_symbol[sym]["scen"]["BASE"]["summary"]["total_fees"]) for sym in symbols]))
    slip = float(np.mean([float(per_symbol[sym]["scen"]["BASE"]["summary"]["total_slippage"]) for sym in symbols]))

    # activity, concentration, per fold, sharpe
    active_days = _active_days(per_symbol, symbols)
    day_frac, month_frac = _concentration(r_base, opens)
    fold_nets = _fold_nets(r_base, fold_bounds)
    sharpe = _sharpe(r_base)
    turnover = float(np.mean([float(per_symbol[sym]["scen"]["BASE"]["summary"]["turnover"]) for sym in symbols]))
    entries = int(np.sum([_count_entries(per_symbol[sym]["req"]) for sym in symbols]))

    return {
        "family": family, "seed": seed, "drop_groups": list(drop_groups),
        "uncertainty_max": uncertainty_max,
        "gross_return": gross, "fees": fees, "slippage": slip,
        "net_base": net_by_scen["BASE"]["net"], "net_adverse": net_by_scen["ADVERSE"]["net"],
        "net_stress": net_by_scen["STRESS"]["net"],
        "maxdd_base": net_by_scen["BASE"]["maxdd"], "maxdd_adverse": net_by_scen["ADVERSE"]["maxdd"],
        "turnover": turnover, "entries": entries, "active_days": active_days,
        "max_day_pnl_fraction": day_frac, "max_month_pnl_fraction": month_frac,
        "fold_nets": fold_nets, "sharpe_base": sharpe,
        "cost_fraction_of_gross": (abs(fees + slip) / abs(gross)) if gross != 0 else float("inf"),
        "per_symbol_net_base": {sym: float(per_symbol[sym]["scen"]["BASE"]["summary"]["total_return_net"]) for sym in symbols},
        "r_base": r_base,
    }


def _active_days(per_symbol, symbols) -> int:
    days = set()
    for sym in symbols:
        opens = per_symbol[sym]["opens"]
        req = per_symbol[sym]["req"]
        for t, r in enumerate(req):
            if r != 0:
                days.add(int(opens[t]) // DAY_MS)
    return len(days)


def _count_entries(req) -> int:
    prev = 0
    count = 0
    for r in req:
        if prev == 0 and r != 0:
            count += 1
        prev = r
    return count


def _concentration(r_p: np.ndarray, opens: np.ndarray):
    days = opens // DAY_MS
    months = (opens // (DAY_MS * 30))
    total = float(np.sum(np.abs(r_p)))
    if total <= 0:
        return 0.0, 0.0
    def frac(keys):
        agg = {}
        for k, v in zip(keys, r_p):
            agg[int(k)] = agg.get(int(k), 0.0) + float(v)
        return max((abs(v) for v in agg.values()), default=0.0) / total
    return frac(days), frac(months)


def _fold_nets(r_p: np.ndarray, fold_bounds) -> list[float]:
    nets = []
    for (ts, te) in (fold_bounds or []):
        seg = r_p[ts:te]
        nets.append(float(np.prod(1.0 + seg) - 1.0) if seg.size else 0.0)
    return nets


def _sharpe(r_p: np.ndarray) -> float:
    active = r_p[r_p != 0.0]
    if active.size < 2:
        return 0.0
    mu = float(np.mean(r_p)); sd = float(np.std(r_p))
    if sd <= 1e-12:
        return 0.0
    return mu / sd * np.sqrt(96.0 * 365.0)
