"""Runners acotados para Demo readonly y un único canary deliberado."""
from __future__ import annotations

from decimal import Decimal

from .clock_sync import ClockSynchronizer
from .demo_orders import BinanceDemoExecution
from .demo_reconcile import DemoPositionReconciler
from .demo_user_stream import DemoUserDataStream
from .risk import RiskEngine
from .state import KillSwitch


def configure_demo_clock(rest_client, *, max_abs_offset_ms: int = 1000):
    clock = ClockSynchronizer(rest_client, max_abs_offset_ms=max_abs_offset_ms)
    status = clock.sync()
    rest_client.set_timestamp_provider(clock.adjusted_timestamp_ms)
    return status


def run_demo_readonly(*, rest_client, writer, config: dict,
                      user_stream_factory=DemoUserDataStream) -> dict:
    clock = configure_demo_clock(
        rest_client, max_abs_offset_ms=config["resilience"]["clock_max_abs_offset_ms"])
    reconciler = DemoPositionReconciler(rest_client)
    stream = user_stream_factory(rest_client, reconciler, writer=writer)
    try:
        account = rest_client.account_state()
        position_mode = rest_client.position_mode()
        initial = reconciler.reconcile(require_flat=False)
        writer.append_jsonl("account_snapshots.jsonl", {
            "source": "DEMO_REST", "account": account,
            "position_mode": position_mode,
        })
        writer.append_jsonl("reconciliation.jsonl", {
            "phase": "INITIAL", **initial.to_record(),
        })
        stream.connect()
        if not stream.healthy:
            raise RuntimeError("Demo user stream failed health check")
        stream.keepalive()
        final = reconciler.reconcile(require_flat=False)
        for symbol, amount in final.positions.items():
            writer.append_csv("positions.csv", {
                "symbol": symbol, "exposure": amount,
                "last_fill_bar_open_ms": "", "source": "DEMO_REST_FINAL",
            })
        writer.append_jsonl("reconciliation.jsonl", {
            "phase": "FINAL", **final.to_record(),
        })
        summary = {
            "schema": "track-b-b8-realtime-run-summary-v1",
            "run_id": writer.run_id, "state": "COMPLETE", "mode": "DEMO_READONLY",
            "clock_offset_ms": clock.offset_ms, "user_stream_healthy": True,
            "connection_generations": stream.generation,
            "initial_reconciliation": initial.to_record(),
            "final_reconciliation": final.to_record(),
            "orders_submitted": 0, "real_money_used": False,
        }
    finally:
        stream.close()
    writer.publish(summary)
    return summary


def run_demo_canary(*, rest_client, writer, config: dict, armed: bool,
                    user_stream_factory=DemoUserDataStream) -> dict:
    clock = configure_demo_clock(
        rest_client, max_abs_offset_ms=config["resilience"]["clock_max_abs_offset_ms"])
    reconciler = DemoPositionReconciler(rest_client)
    stream = user_stream_factory(rest_client, reconciler, writer=writer)
    kill_switch = KillSwitch(writer.path("kill_switch.flag"))
    risk = RiskEngine(kill_switch, max_notional=Decimal(config["demo"]["max_notional_usdt"]))
    execution = BinanceDemoExecution(
        rest_client, stream, reconciler, risk, kill_switch, writer=writer,
        consumed_marker=writer.runs_root / "demo_canary.consumed.json")
    try:
        stream.connect()
        result = execution.run_canary(
            run_id=writer.run_id, armed=armed, symbol=config["demo"]["symbol"])
        for symbol, amount in result["final_reconciliation"]["positions"].items():
            writer.append_csv("positions.csv", {
                "symbol": symbol, "exposure": amount,
                "last_fill_bar_open_ms": "", "source": "DEMO_REST_FINAL",
            })
        summary = {
            "schema": "track-b-b8-realtime-run-summary-v1",
            "run_id": writer.run_id, "state": "COMPLETE", "mode": "DEMO_CANARY",
            "clock_offset_ms": clock.offset_ms, "user_stream_healthy": stream.healthy,
            "connection_generations": stream.generation,
            "canary": result, "kill_switch_active": kill_switch.active,
            "economic_strategy": False, "real_money_used": False,
        }
    finally:
        stream.close()
    writer.publish(summary)
    return summary
