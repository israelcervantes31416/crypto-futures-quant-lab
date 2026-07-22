"""CLI B8 con modos explícitos y rechazo de cualquier operación mainnet."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone

from . import config as cfg
from .artifacts import B8RunWriter
from .market_stream import PublicMainnetMarketData
from .rest_client import PublicRestClient
from .shadow_runner import InjectionPlan, ShadowRunner
from .supervisor import LocalRuntimeSupervisor


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(prog="python -m b8realtime.cli")
    result.add_argument("--mode", default="shadow-public", choices=sorted(cfg.MODE_ALIASES))
    result.add_argument("--duration-seconds", type=float, default=900.0)
    result.add_argument("--run-id")
    result.add_argument("--strategy", choices=["FLAT", "SYNTHETIC_CANARY"], default="FLAT")
    result.add_argument("--allow-synthetic-test-signal", action="store_true")
    result.add_argument("--inject-duplicate-once", action="store_true")
    result.add_argument("--inject-reconnect-after-seconds", type=float)
    result.add_argument("--inject-checkpoint-recovery-after-seconds", type=float)
    return result


def default_run_id() -> str:
    return datetime.now(timezone.utc).strftime("b8-shadow-%Y%m%dT%H%M%SZ")


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    mode = cfg.normalize_mode(args.mode)
    if mode != "SHADOW_PUBLIC_REALTIME":
        raise SystemExit(f"mode {mode} is isolated and requires its dedicated adapter")
    if args.duration_seconds <= 0:
        raise SystemExit("duration must be positive")
    document = cfg.load_config()
    run_id = args.run_id or default_run_id()
    runs_root = cfg.repo_root() / document["artifacts"]["root_relative"]
    writer = B8RunWriter(runs_root, run_id)
    writer.prepare(
        config=document,
        endpoint_allowlist={
            "mainnet_public_rest": cfg.MAINNET_PUBLIC_REST,
            "mainnet_market_websocket": cfg.MAINNET_MARKET_WS,
            "authenticated_mainnet": False,
        },
        input_reference={
            "schema": "track-b-b8-input-reference-v1",
            "source": "BINANCE_USDS_M_PUBLIC_MAINNET",
            "symbols": document["market"]["symbols"],
            "source_interval": "1m", "closed_klines_only": True,
        },
    )
    feed = PublicMainnetMarketData(
        symbols=tuple(document["market"]["symbols"]),
        max_age_ms=document["market"]["max_event_age_ms"],
        rotation_seconds=document["resilience"]["connection_rotation_seconds"],
    )
    supervisor = LocalRuntimeSupervisor(
        runs_root / ".b8-realtime.lock", writer.path("heartbeat.json"),
        watchdog_seconds=document["market"]["stale_after_ms"] / 1000 + 10,
    )
    runner = ShadowRunner(
        config=document, feed=feed, rest_client=PublicRestClient(), writer=writer,
        supervisor=supervisor, duration_seconds=args.duration_seconds,
        strategy_name=args.strategy,
        allow_synthetic_test_signal=args.allow_synthetic_test_signal,
        injection=InjectionPlan(
            duplicate_once=args.inject_duplicate_once,
            reconnect_after_seconds=args.inject_reconnect_after_seconds,
            checkpoint_recovery_after_seconds=args.inject_checkpoint_recovery_after_seconds,
        ),
    )
    summary = runner.run()
    print(f"B8_SHADOW_{summary['state']} run_id={run_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
