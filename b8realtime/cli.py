"""CLI B8 con modos explícitos y rechazo de cualquier operación mainnet."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import sys

from . import config as cfg
from .artifacts import B8RunWriter
from .demo_auth import DemoCredentialError, EnvFileCredentialProvider
from .demo_rest import BinanceDemoRest
from .demo_runtime import run_demo_canary, run_demo_readonly
from .market_stream import PublicMainnetMarketData
from .rest_client import PublicRestClient
from .shadow_runner import InjectionPlan, ShadowRunner
from .supervisor import LocalRuntimeSupervisor

PROHIBITED_FLAGS = frozenset({"--real-money", "--production-orders", "--mainnet-api-key"})
PROHIBITED_MODES = frozenset({"live", "mainnet-trading"})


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
    result.add_argument("--arm-demo-canary", action="store_true")
    result.add_argument("--replay-bars")
    result.add_argument("--output-root")
    return result


def default_run_id() -> str:
    return datetime.now(timezone.utc).strftime("b8-shadow-%Y%m%dT%H%M%SZ")


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    forbidden = PROHIBITED_FLAGS.intersection(raw)
    if forbidden:
        raise SystemExit(f"prohibited B8 option: {sorted(forbidden)[0]}")
    for index, token in enumerate(raw[:-1]):
        if token == "--mode" and raw[index + 1] in PROHIBITED_MODES:
            raise SystemExit("mainnet/live execution mode is prohibited")
    args = parser().parse_args(raw)
    mode = cfg.normalize_mode(args.mode)
    if args.duration_seconds <= 0:
        raise SystemExit("duration must be positive")
    if mode == "REPLAY":
        if not args.replay_bars:
            raise SystemExit("replay mode requires --replay-bars")
        from b6paper.cli import main as b6_main
        mapped_strategy = "SYNTHETIC_PULSE" if args.strategy == "SYNTHETIC_CANARY" else args.strategy
        command = ["run", "--run-id", args.run_id or default_run_id(),
                   "--bars", args.replay_bars, "--strategy", mapped_strategy]
        if args.allow_synthetic_test_signal:
            command.append("--allow-synthetic-test-signal")
        if args.output_root:
            command.extend(["--output-root", args.output_root])
        return b6_main(command)
    document = cfg.load_config()
    run_id = args.run_id or default_run_id()
    runs_root = cfg.repo_root() / document["artifacts"]["root_relative"]
    writer = B8RunWriter(runs_root, run_id)
    if mode in {"DEMO_READONLY", "DEMO_CANARY"}:
        provider = EnvFileCredentialProvider()
        if not provider.available():
            print("B8_DEMO_READY_FOR_DEMO_CREDENTIALS")
            return 3
        try:
            credentials = provider.load()
        except DemoCredentialError:
            print("B8_DEMO_CREDENTIALS_REJECTED")
            return 4
        if mode == "DEMO_CANARY":
            # El token de confirmación puede vivir en el archivo Demo dedicado; el
            # canary sigue exigiendo además el flag explícito --arm-demo-canary.
            provider.export_confirmation()
        writer.prepare(
            config=document,
            endpoint_allowlist={
                "demo_rest": cfg.DEMO_REST, "demo_websocket_base": cfg.DEMO_WS_BASE,
                "authenticated_mainnet": False,
            },
            input_reference={
                "schema": "track-b-b8-input-reference-v1",
                "source": "BINANCE_FUTURES_DEMO", "source_scope": "EXTERNAL_DEMO_ONLY",
            },
        )
        rest = BinanceDemoRest(
            credentials, recv_window_ms=document["demo"]["recv_window_ms"])
        try:
            summary = (run_demo_readonly(rest_client=rest, writer=writer, config=document)
                       if mode == "DEMO_READONLY" else
                       run_demo_canary(rest_client=rest, writer=writer, config=document,
                                       armed=args.arm_demo_canary))
        except Exception as exc:
            print(f"B8_DEMO_HALTED reason={type(exc).__name__}")
            return 5
        print(f"B8_{summary['mode']}_{summary['state']} run_id={run_id}")
        return 0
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
