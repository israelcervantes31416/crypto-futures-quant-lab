"""Reproducible cause analysis, DEVELOPMENT only.

Run after the frozen confirmation is preserved.  Each row changes exactly one realism
assumption away from the configuration that was confirmed, so the reader can see which
assumption consumed the gross edge rather than taking the conclusion on trust.
"""
from __future__ import annotations

import datetime as dt

import numpy as np

from .contracts import canonical_bytes, contract_hash, sha256_bytes, source_hash
from .economics import evaluate
from .execution import run_portfolio
from .experiment import Engine, atomic_json, sanitize
from .paths import research_root
from .policy import Candidate, eligible

NO_STOP_BPS = 10_000.0


def _opportunities(engine: Engine, candidate: Candidate, block, *,
                   cadence_bars: int = 1, min_bars_elevated: int = 0) -> list[dict]:
    percentile = engine.percentile(candidate.gate_reference)
    allowed = eligible(engine.state, percentile, candidate, engine.contract)
    allowed = allowed & block.mask(engine.screening.opens[engine.state.at])[:, None]
    if cadence_bars > 1:
        allowed = allowed & ((engine.state.bar_of_day % cadence_bars) == 0)[:, None]
    if min_bars_elevated > 0:
        on = (percentile >= candidate.gate_quantile) & np.isfinite(percentile)
        held = np.ones_like(on)
        for lag in range(1, min_bars_elevated + 1):
            shifted = np.zeros_like(on)
            shifted[lag:] = on[:-lag]
            held &= shifted
        allowed = allowed & held
    rows, cols = np.nonzero(allowed)
    order = np.argsort(engine.state.decision_close_ms[rows], kind="stable")
    return [
        {
            "symbol": engine.state.symbols[int(cols[i])],
            "side": int(engine.state.direction[int(rows[i]), int(cols[i])]),
            "decision_close_ms": int(engine.state.decision_close_ms[int(rows[i])]),
            "sigma_bar": float(engine.state.sigma_bar[int(rows[i]), int(cols[i])]),
            "percentile": float(percentile[int(rows[i]), int(cols[i])]),
            "trend": float(engine.state.trend[int(rows[i]), int(cols[i])]),
        }
        for i in order
    ]


def _variant(engine: Engine, label: str, *, candidate: Candidate, cadence_bars: int = 1,
             min_bars_elevated: int = 0, latency: int = 1, stop: float | None = None,
             funding: bool = True, loss_limit: float | None = None) -> dict:
    economics = engine.contract["economics"]
    chances = _opportunities(engine, candidate, engine.blocks["development"],
                             cadence_bars=cadence_bars,
                             min_bars_elevated=min_bars_elevated)
    empty = {s: (np.zeros(0, np.int64), np.zeros(0)) for s in engine.state.symbols}
    trades = run_portfolio(
        chances, engine.minutes, engine.funding if funding else empty, engine.costs,
        hold_minutes=candidate.hold_minutes,
        hard_stop_bps=candidate.hard_stop_bps if stop is None else stop,
        latency_minutes=latency,
        notional=float(economics["notional_per_trade_usdt"]),
        daily_loss_limit=(float(economics["daily_loss_limit_usdt"])
                          if loss_limit is None else loss_limit),
    )
    report = evaluate(trades, engine.contract, label=label)
    return {
        "variant": label,
        "closed_trades": report["closed_trades"],
        "net_pnl": report["net_pnl"],
        "adverse_net_pnl": report["adverse_net_pnl"],
        "gross_expectancy_bps": report.get("gross_expectancy_bps"),
        "net_expectancy_bps": report.get("net_expectancy_bps"),
        "net_t_day_clustered": (report.get("net_expectancy_inference") or {}).get("t"),
        "mean_cost_bps": report.get("mean_cost_bps"),
        "mean_mae_bps": report.get("mean_mae_bps"),
        "hard_stop_exits": (report.get("exit_reasons") or {}).get("hard_stop", 0),
        "profit_factor": report.get("profit_factor"),
    }


def run_diagnosis(*, verbose: bool = True) -> dict:
    engine = Engine(verbose=False)
    base = Candidate("C1", "expanding", 0.95, 4, 300.0)
    rows = [
        _variant(engine, "as_confirmed_15m_cadence_stop_300", candidate=base),
        _variant(engine, "cadence_1h", candidate=base, cadence_bars=4),
        _variant(engine, "no_hard_stop", candidate=base, stop=NO_STOP_BPS),
        _variant(engine, "cadence_1h_and_no_hard_stop", candidate=base,
                 cadence_bars=4, stop=NO_STOP_BPS),
        _variant(engine, "latency_zero_minutes", candidate=base, latency=0),
        _variant(engine, "no_funding_charged", candidate=base, funding=False),
        _variant(engine, "no_daily_loss_limit", candidate=base, loss_limit=1e9),
    ]
    for k in (1, 2, 4, 8):
        rows.append(_variant(engine, f"gate_elevated_at_least_{k}_bars",
                             candidate=base, min_bars_elevated=k))
    for hold in (2, 4, 8):
        rows.append(_variant(
            engine, f"hold_{hold}h_elevated_4_bars_no_stop",
            candidate=Candidate("X", "expanding", 0.95, hold, 300.0),
            min_bars_elevated=4, stop=NO_STOP_BPS,
        ))

    # Is the gross edge monotone in the volatility state, as the thesis claimed?
    chances = _opportunities(engine, base, engine.blocks["development"])
    unmanaged = run_portfolio(
        chances, engine.minutes, engine.funding, engine.costs,
        hold_minutes=240, hard_stop_bps=NO_STOP_BPS, latency_minutes=1,
        notional=100.0, daily_loss_limit=1e9,
    )
    percentile = np.array([t["volatility_percentile"] for t in unmanaged])
    gross = np.array([t["gross_bps"] for t in unmanaged])
    net = np.array([t["net_bps"] for t in unmanaged])
    mae = np.array([t["mae_bps"] for t in unmanaged])
    edges = np.quantile(percentile, [0.0, 0.25, 0.5, 0.75, 1.0]) if unmanaged else []
    buckets = []
    for index in range(len(edges) - 1):
        inside = (percentile >= edges[index]) & (percentile <= edges[index + 1])
        if inside.sum() == 0:
            continue
        buckets.append({
            "percentile_from": float(edges[index]),
            "percentile_to": float(edges[index + 1]),
            "n": int(inside.sum()),
            "gross_expectancy_bps": float(gross[inside].mean()),
            "net_expectancy_bps": float(net[inside].mean()),
            "mean_mae_bps": float(mae[inside].mean()),
        })
    values = [b["gross_expectancy_bps"] for b in buckets]
    monotone = all(later >= earlier for earlier, later in zip(values, values[1:]))
    payload = {
        "schema": "b31-cause-analysis-v1",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "block": "development",
        "note": (
            "Run after the frozen confirmation was preserved. Development only; no "
            "selection or confirmation data is touched and no candidate is re-selected."
        ),
        "variants": rows,
        "gross_edge_by_volatility_quartile": buckets,
        "gross_edge_monotone_in_volatility_state": bool(monotone),
        "thesis_super_linearity_supported": bool(monotone),
        "mean_mae_bps_unmanaged": float(mae.mean()) if unmanaged else None,
    }
    payload = sanitize(payload)
    payload["analysis_sha256"] = sha256_bytes(canonical_bytes(payload))
    atomic_json(research_root() / "cause_analysis.json", payload)
    if verbose:
        header = (f"{'variant':44s}{'n':>6s}{'net':>10s}{'adverse':>10s}"
                  f"{'gross/bp':>10s}{'t':>7s}{'cost':>7s}{'MAE':>9s}{'stops':>7s}")
        print(header)
        print("-" * len(header))
        for row in rows:
            print(f"{row['variant']:44s}{row['closed_trades']:6d}"
                  f"{(row['net_pnl'] or 0):+10.2f}{(row['adverse_net_pnl'] or 0):+10.2f}"
                  f"{(row['gross_expectancy_bps'] or 0):+10.2f}"
                  f"{(row['net_t_day_clustered'] or 0):7.2f}"
                  f"{(row['mean_cost_bps'] or 0):7.1f}{(row['mean_mae_bps'] or 0):9.1f}"
                  f"{row['hard_stop_exits']:7d}")
        print(f"\ngross edge monotone in the volatility state: {monotone}")
        for bucket in buckets:
            print(f"  {bucket['percentile_from']:.4f}-{bucket['percentile_to']:.4f}: "
                  f"n={bucket['n']:5d} gross={bucket['gross_expectancy_bps']:+8.2f} "
                  f"net={bucket['net_expectancy_bps']:+8.2f} "
                  f"MAE={bucket['mean_mae_bps']:+9.1f}")
    return payload
