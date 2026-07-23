"""B9 realtime predictive shadow (diagnostic-only unless a TRAIN_PASS is frozen).

Reuses the validated B8 realtime shadow loop (feed, bar aggregation, health,
reconnect, checkpoint, reconciliation) and adds a per-15m-bar B9 forecast journal
by subclassing ``ShadowRunner`` — B8 code is not modified. Predictive signals are
NEVER connected to Binance Demo or mainnet; with B9_CLOSED_NO_PASS no paper order
from the model is ever emitted (asserted by tests).

Realtime feature parity: only OHLCV-derivable families (A price/trend, B
volatility, E classic, and the non-cross-symbol part of F structure) are
available from the public feed; microstructure/funding/basis are excluded rather
than imputed, and the engine abstains (FLAT) when they or sufficient history are
missing.
"""
from __future__ import annotations

import argparse
import math

import numpy as np

from b8realtime import config as b8cfg
from b8realtime.artifacts import B8RunWriter
from b8realtime.journal import JsonlJournal
from b8realtime.market_stream import PublicMainnetMarketData
from b8realtime.rest_client import PublicRestClient
from b8realtime.shadow_runner import ShadowRunner
from b8realtime.supervisor import LocalRuntimeSupervisor
from b9alpha import dataset as ds
from b9alpha import features as ft
from b9alpha import models as md
from b9alpha import target as tg
from b9alpha import validation as val

DIAGNOSTIC = "B9_DIAGNOSTIC_FORECAST"
FROZEN_PAPER = "B9_FROZEN_PAPER"
INTERVAL_MS = 900_000


def _sd_from_window(symbol, opens, o, h, l, c, v):
    n = len(c)
    ones = np.ones(n)
    return ds.SymbolData(
        symbol=symbol, opens=np.asarray(opens, dtype=np.int64),
        t_open=o, t_high=h, t_low=l, t_close=c, volume=v, quote_volume=v * c, trade_count=ones,
        mark_open=o, mark_high=h, mark_low=l, mark_close=c, basis=np.zeros(n), funding=np.zeros(n),
        agg_base=v, agg_quote=v * c, taker_buy=v * 0.5, taker_sell=v * 0.5, rows=[])


class B9DiagnosticForecaster:
    """Causal diagnostic forecaster. Emits forecasts; never issues orders."""

    def __init__(self, config: dict, warm: dict | None = None):
        self.config = config
        self.warmup = int(config["features"]["warmup_bars"])
        self.symbols = list(config["data"]["symbols"])
        self.barrier = {s: tg.cost_barrier_bps(s, config) for s in self.symbols}
        self.win = {s: {"opens": [], "o": [], "h": [], "l": [], "c": [], "v": []} for s in self.symbols}
        if warm:
            for s, bars in warm.items():
                for row in bars:
                    self.observe(s, *row)

    def observe(self, symbol, bar_open_ms, o, h, l, c, v):
        w = self.win[symbol]
        w["opens"].append(int(bar_open_ms))
        w["o"].append(float(o)); w["h"].append(float(h)); w["l"].append(float(l))
        w["c"].append(float(c)); w["v"].append(max(float(v), 0.0))

    def _abstain(self, symbol, bar_open_ms, reason):
        return {
            "schema": "track-b-b9-forecast-v1",
            "forecast_ts_ms": int(bar_open_ms) + INTERVAL_MS, "symbol": symbol,
            "horizon_bars": int(self.config["target"]["primary_horizon_bars"]),
            "feature_availability": reason, "regime": "NEUTRAL",
            "p_long": 0.0, "p_short": 0.0, "p_flat": 1.0,
            "expected_return": 0.0, "q10": 0.0, "q50": 0.0, "q90": 0.0,
            "volatility": 0.0, "cost_barrier": self.barrier[symbol], "uncertainty": 1.0,
            "decision": "FLAT", "abstention_reason": reason, "stale": False, "gaps": 0,
            "paper_order": False, "paper_fill": False,
            "model": "DIAGNOSTIC_HEURISTIC_NO_TRAIN_PASS",
        }

    def forecast(self, symbol, bar_open_ms):
        w = self.win[symbol]
        n = len(w["c"])
        if n < self.warmup + 2:
            return self._abstain(symbol, bar_open_ms, "INSUFFICIENT_HISTORY")
        sd = _sd_from_window(symbol, np.array(w["opens"]), np.array(w["o"]), np.array(w["h"]),
                             np.array(w["l"]), np.array(w["c"]), np.array(w["v"]))
        f = ft.single_symbol_features(sd, self.config)
        t = n - 1
        if not f["valid"][t]:
            return self._abstain(symbol, bar_open_ms, "FEATURES_INVALID")
        idx = {nm: i for i, nm in enumerate(f["names"])}
        row = f["X"][t]
        regime = int(md.detect_regime(f)[t])
        rv = float(row[idx["rv16"]])
        scale = max(rv, 1e-6)
        # diagnostic causal heuristic (NOT a validated model): trend + mean-reversion, vol-scaled
        er = math.tanh(0.6 * float(np.clip(row[idx["mom_vol_norm"]], -3, 3))
                       + 8.0 * float(row[idx["ema_cross"]])
                       - 0.4 * float(row[idx["bb_pos20"]])) * scale * 0.5
        barrier = self.barrier[symbol]
        proba = md._edge_to_proba(np.array([er]), scale, barrier)[0]
        # unavailable microstructure/funding raise uncertainty toward abstention (honest)
        uncertainty = float(np.clip((1.0 - proba.max()) + 0.30, 0.0, 1.0))
        out = {"p_long": np.array([proba[2]]), "p_short": np.array([proba[0]]),
               "p_flat": np.array([proba[1]]), "expected_return": np.array([er]),
               "uncertainty": np.array([uncertainty])}
        decision = int(val.decide(out, barrier, 0.6)[0])
        dtxt = {1: "LONG", -1: "SHORT", 0: "FLAT"}[decision]
        return {
            "schema": "track-b-b9-forecast-v1",
            "forecast_ts_ms": int(bar_open_ms) + INTERVAL_MS, "symbol": symbol,
            "horizon_bars": int(self.config["target"]["primary_horizon_bars"]),
            "feature_availability": "PARTIAL_OHLCV_ONLY", "regime": md.REGIMES[regime],
            "p_long": float(proba[2]), "p_short": float(proba[0]), "p_flat": float(proba[1]),
            "expected_return": float(er), "q10": float(er - 1.2816 * scale),
            "q50": float(er), "q90": float(er + 1.2816 * scale),
            "volatility": rv, "cost_barrier": barrier, "uncertainty": uncertainty,
            "decision": dtxt,
            "abstention_reason": "" if dtxt != "FLAT" else "COST_BARRIER_OR_UNCERTAINTY",
            "stale": False, "gaps": 0, "paper_order": False, "paper_fill": False,
            "model": "DIAGNOSTIC_HEURISTIC_NO_TRAIN_PASS",
        }


class B9ShadowRunner(ShadowRunner):
    """B8 realtime shadow + B9 forecast journal. Diagnostic mode blocks model orders."""

    def __init__(self, *, b9_forecaster: B9DiagnosticForecaster, b9_mode: str,
                 model_paper_allowed: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.b9 = b9_forecaster
        self.b9_mode = b9_mode
        self.model_paper_allowed = model_paper_allowed
        self.b9_counts = {"forecasts": 0, "abstentions": 0, "paper_orders_from_model": 0,
                          "long": 0, "short": 0}

    def _accept_event(self, event) -> None:
        self.counts["market_events"] += 1
        self.counts["bars_1m"] += 1
        self.writer.append_jsonl("market_events.jsonl", event.to_record())
        self.writer.append_csv("bars_1m.csv", event.to_record())
        bar = self.builder.add(event)
        if bar is not None:
            self.counts["bars_15m"] += 1
            self.writer.append_csv("bars_15m.csv", bar.to_record())
            self._b9_on_bar(bar)
            if self.health.decision_ready():
                self.paper.on_bar(bar)  # strategy FLAT -> zero orders
        self._write_checkpoint()

    def _b9_on_bar(self, bar) -> None:
        self.b9.observe(bar.symbol, bar.bar_open_time_ms, bar.open, bar.high,
                        bar.low, bar.close, bar.volume)
        rec = self.b9.forecast(bar.symbol, bar.bar_open_time_ms)
        rec["model_paper_orders_allowed"] = bool(self.model_paper_allowed)
        # B9_CLOSED_NO_PASS => never emit a model paper order, whatever the decision
        self.b9_counts["forecasts"] += 1
        if rec["decision"] == "FLAT":
            self.b9_counts["abstentions"] += 1
        elif rec["decision"] == "LONG":
            self.b9_counts["long"] += 1
        else:
            self.b9_counts["short"] += 1
        JsonlJournal(self.writer.path("b9_forecasts.jsonl")).append(rec)


def _warm_from_rest(rest: PublicRestClient, symbols, minutes: int) -> dict:
    """Backfill recent public 1m klines, aggregate complete 15m buckets to warm."""
    minute, interval = 60_000, 900_000
    warm: dict = {s: [] for s in symbols}
    try:
        now = rest.server_time()
    except Exception:
        return warm
    span = min(max(minutes, 300), 2000) * minute
    start = ((now - span) // interval) * interval
    for symbol in symbols:
        one_min: list = []
        cur = start
        try:
            while cur < now:
                end = min(cur + 1000 * minute, now)
                ks = rest.klines(symbol, interval="1m", start_time=cur, end_time=end, limit=1000)
                if not ks:
                    break
                one_min.extend(ks)
                cur = int(ks[-1][0]) + minute
        except Exception:
            warm[symbol] = []
            continue
        buckets: dict = {}
        for k in one_min:
            buckets.setdefault((int(k[0]) // interval) * interval, []).append(k)
        bars = []
        for b in sorted(buckets):
            grp = sorted(buckets[b], key=lambda x: int(x[0]))
            if len(grp) != 15:
                continue
            bars.append((b, float(grp[0][1]), max(float(x[2]) for x in grp),
                         min(float(x[3]) for x in grp), float(grp[-1][4]),
                         sum(float(x[5]) for x in grp)))
        warm[symbol] = bars
    return warm


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m b9alpha.shadow")
    parser.add_argument("--duration-seconds", type=float, default=3600.0)
    parser.add_argument("--strategy", default=DIAGNOSTIC, choices=[DIAGNOSTIC, FROZEN_PAPER])
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--warm-minutes", type=int, default=1500)
    parser.add_argument("--no-warm", action="store_true")
    args = parser.parse_args(argv)

    base = ds.repo_root()
    b9config = ds.load_config(base)
    b8config = b8cfg.load_config()
    from datetime import datetime, timezone
    run_id = args.run_id or datetime.now(timezone.utc).strftime("b9-shadow-%Y%m%dT%H%M%SZ")
    runs_root = base / "data/track_b/b9/shadow/runs"
    writer = B8RunWriter(runs_root, run_id)
    writer.prepare(
        config=b8config,
        endpoint_allowlist={"mainnet_public_rest": b8cfg.MAINNET_PUBLIC_REST,
                            "mainnet_market_websocket": b8cfg.MAINNET_MARKET_WS,
                            "authenticated_mainnet": False},
        input_reference={"schema": "track-b-b9-shadow-input-v1",
                         "source": "BINANCE_USDS_M_PUBLIC_MAINNET",
                         "symbols": b8config["market"]["symbols"],
                         "b9_strategy": args.strategy, "model_paper_allowed": False})

    rest = PublicRestClient()
    warm = None
    if not args.no_warm:
        warm = _warm_from_rest(rest, b9config["data"]["symbols"], args.warm_minutes)
    forecaster = B9DiagnosticForecaster(b9config, warm=warm)

    feed = PublicMainnetMarketData(
        symbols=tuple(b8config["market"]["symbols"]),
        max_age_ms=b8config["market"]["max_event_age_ms"],
        rotation_seconds=b8config["resilience"]["connection_rotation_seconds"])
    supervisor = LocalRuntimeSupervisor(
        runs_root / ".b9-shadow.lock", writer.path("heartbeat.json"),
        watchdog_seconds=b8config["market"]["stale_after_ms"] / 1000 + 10)
    runner = B9ShadowRunner(
        config=b8config, feed=feed, rest_client=rest, writer=writer,
        supervisor=supervisor, duration_seconds=args.duration_seconds,
        strategy_name="FLAT", b9_forecaster=forecaster, b9_mode=args.strategy,
        model_paper_allowed=False)
    summary = runner.run()
    JsonlJournal(writer.path("b9_summary.jsonl")).append({
        "schema": "track-b-b9-shadow-summary-v1", "run_id": run_id,
        "b9_strategy": args.strategy, "b9_counts": runner.b9_counts,
        "exchange_orders": 0, "mainnet_authenticated": False, "real_money_used": False,
        "model_paper_orders_allowed": False,
        "shadow_state": summary.get("state"),
    })
    print(f"B9_SHADOW_{summary.get('state')} run_id={run_id} forecasts={runner.b9_counts['forecasts']} "
          f"abstentions={runner.b9_counts['abstentions']} paper_orders_from_model="
          f"{runner.b9_counts['paper_orders_from_model']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
