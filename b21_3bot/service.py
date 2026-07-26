"""Windows user service, supervisor/watchdog, status and graceful stop."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .config import ROOT, runtime_root
from .safety import ProcessLock, pid_alive


class ServiceError(RuntimeError):
    pass


def _atomic_write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(value, sort_keys=True) + "\n",
        encoding="utf-8")
    os.replace(temporary, path)


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def status(*, root: Path | None = None) -> dict:
    root = Path(root or runtime_root())
    state = _read(root / "state.json")
    engine_lock = _read(root / "engine.lock")
    supervisor = _read(root / "supervisor.json")
    engine_pid = int(engine_lock.get("pid", -1))
    supervisor_pid = int(supervisor.get("pid", -1))
    heartbeat = int(state.get("heartbeat_ms", 0))
    market_heartbeat = int(
        (state.get("market") or {}).get("heartbeat_ms", 0))
    now = time.time_ns() // 1_000_000
    age = (
        max(0.0, (now - heartbeat) / 1000)
        if heartbeat else None)
    market_age = (
        max(0.0, (now - market_heartbeat) / 1000)
        if market_heartbeat else None)
    authenticated = state.get("authenticated_stream") or {}
    authenticated_age = authenticated.get("last_io_age_seconds")
    operational = state.get("operational_state")
    campaign_running = (
        state.get("mode") == "DEMO"
        and operational == "RUNNING"
        and int(state.get("closed_bar_sync_cycles", 0)) >= 1
        and int(state.get("decision_cycles", 0)) >= 1
        and int(state.get("decisions", 0)) >= 1
        and int(state.get("last_decision_slot", 0)) > 0
        and state.get("regime") not in {None, "UNCLASSIFIED"}
        and (
            int(state.get("abstentions", 0)) >= 1
            or int(state.get("signals", 0)) >= 1
        )
        and (state.get("universe") or {}).get("status") == "PASS"
        and (state.get("clock") or {}).get("healthy") is True
        and state.get("order_transmission") is True
        and state.get("authenticated_demo_host")
        == "https://demo-fapi.binance.com"
        and (state.get("account") or {}).get("reconciliation") == "PASS"
        and (state.get("account") or {}).get("protective_coverage")
        in {"PASS", "NOT_APPLICABLE"}
        and authenticated.get("connected") is True
        and authenticated.get("dropped_events", 1) == 0
        and pid_alive(engine_pid)
        and pid_alive(supervisor_pid)
        and age is not None and age <= 45
        and market_age is not None and market_age <= 45
        and authenticated_age is not None
        and authenticated_age <= 90
    )
    return {
        "classification": (
            "B21_3_DEMO_AGGRESSIVE_CAMPAIGN_RUNNING"
            if campaign_running
            else (
                operational
                if operational in {
                    "DEGRADED_NO_LIVE_DECISION_CYCLE",
                    "DEGRADED_UNIVERSE_INCOMPLETE",
                    "DEGRADED_CLOCK_SYNC",
                }
                and pid_alive(engine_pid)
                else "B21_3_STOPPED_OR_STALE"
            )),
        "operational_state": (
            operational if pid_alive(engine_pid) else "STOPPED"),
        "mode": state.get("mode"),
        "engine_pid": engine_pid,
        "engine_alive": pid_alive(engine_pid),
        "supervisor_pid": supervisor_pid,
        "supervisor_alive": pid_alive(supervisor_pid),
        "heartbeat_age_seconds": age,
        "market_heartbeat_age_seconds": market_age,
        "authenticated_heartbeat_age_seconds": authenticated_age,
        "runtime_root": str(root),
        "state": state,
        "order_transmission": (
            state.get("order_transmission") is True),
        "authenticated_host": state.get("authenticated_demo_host"),
        "evaluated": int(state.get("decisions", 0)) > 0,
        "abstained": int(state.get("abstentions", 0)) > 0,
        "signaled": int(state.get("signals", 0)) > 0,
        "ordered": int(state.get("orders", 0)) > 0,
        "filled": int(state.get("fills", 0)) > 0,
        "blocked": bool(
            (state.get("kill_switches") or {}).get(
                "entries_blocked")),
        "block_reason": (
            (state.get("kill_switches") or {}).get(
                "entries_blocked")),
        "last_decision_slot": int(
            state.get("last_decision_slot", 0)),
        "regime": state.get("regime"),
        "configured_symbols": len(
            (state.get("universe") or {}).get(
                "configured") or []),
        "eligible_symbols": len(
            (state.get("universe") or {}).get(
                "decision_eligible_symbols") or []),
        "mainnet_authenticated": False,
        "real_money": False,
        "profitable_strategy_demonstrated": False,
    }


def _popen(command: list[str], log_path: Path):
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if log_path.is_file() and log_path.stat().st_size > 10 * 1024 * 1024:
        rotated = log_path.with_suffix(log_path.suffix + ".1")
        os.replace(log_path, rotated)
    handle = log_path.open("ab", buffering=0)
    flags = (
        subprocess.CREATE_NO_WINDOW
        if os.name == "nt" else 0)
    try:
        return subprocess.Popen(
            command, cwd=str(ROOT), stdin=subprocess.DEVNULL,
            stdout=handle, stderr=subprocess.STDOUT,
            creationflags=flags, close_fds=True)
    finally:
        handle.close()


def start(*, mode="DEMO", root: Path | None = None) -> dict:
    root = Path(root or runtime_root())
    current = status(root=root)
    if current["supervisor_alive"] or current["engine_alive"]:
        return {**current, "start": "ALREADY_RUNNING"}
    for name in ("stop.request", "supervisor.stop"):
        path = root / name
        if path.is_file():
            path.unlink()
    process = _popen(
        [sys.executable, "-m", "b21_3bot.cli", "supervise",
         "--mode", mode],
        root / "logs" / "supervisor-launch.log")
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        current = status(root=root)
        if (
            current["supervisor_alive"]
            and current["classification"]
            in {
                "B21_3_DEMO_AGGRESSIVE_CAMPAIGN_RUNNING",
                "DEGRADED_NO_LIVE_DECISION_CYCLE",
            }
        ):
            return {**current, "start": "STARTED"}
        if process.poll() is not None:
            raise ServiceError("B21.3 supervisor exited during start")
        time.sleep(0.25)
    raise ServiceError("B21.3 service start timeout")


def stop(*, root: Path | None = None, timeout=30) -> dict:
    root = Path(root or runtime_root())
    root.mkdir(parents=True, exist_ok=True)
    (root / "stop.request").write_text("STOP\n", encoding="ascii")
    (root / "supervisor.stop").write_text("STOP\n", encoding="ascii")
    deadline = time.monotonic() + float(timeout)
    while time.monotonic() < deadline:
        current = status(root=root)
        if not current["engine_alive"] and not current["supervisor_alive"]:
            return {**current, "stop": "STOPPED_GRACEFULLY"}
        time.sleep(0.25)
    return {**status(root=root), "stop": "TIMEOUT"}


def supervise(*, mode="DEMO", root: Path | None = None,
              maximum_restarts=8) -> None:
    root = Path(root or runtime_root())
    root.mkdir(parents=True, exist_ok=True)
    lock = ProcessLock(root / "supervisor.lock")
    with lock:
        restarts = 0
        backoff = [1, 5, 15, 60]
        while not (root / "supervisor.stop").is_file():
            child_started = time.monotonic()
            supervisor = {
                "pid": os.getpid(), "mode": mode,
                "restarts": restarts,
                "heartbeat_ms": time.time_ns() // 1_000_000,
            }
            _atomic_write(root / "supervisor.json", supervisor)
            child = _popen(
                [sys.executable, "-m", "b21_3bot.cli", "run-engine",
                 "--mode", mode],
                root / "logs" / "engine-supervised.log")
            while child.poll() is None:
                if (root / "supervisor.stop").is_file():
                    (root / "stop.request").write_text(
                        "STOP\n", encoding="ascii")
                    break
                snapshot = status(root=root)
                age = snapshot.get("heartbeat_age_seconds")
                if age is not None and age > 90:
                    (root / "stop.request").write_text(
                        "WATCHDOG_STALE\n", encoding="ascii")
                supervisor["heartbeat_ms"] = (
                    time.time_ns() // 1_000_000)
                _atomic_write(root / "supervisor.json", supervisor)
                time.sleep(2)
            try:
                child.wait(timeout=30)
            except subprocess.TimeoutExpired:
                child.terminate()
                child.wait(timeout=10)
            if (root / "supervisor.stop").is_file():
                break
            if time.monotonic() - child_started >= 3600:
                restarts = 0
            restarts += 1
            if restarts > int(maximum_restarts):
                raise ServiceError("B21.3 restart budget exhausted")
            stop_request = root / "stop.request"
            if stop_request.is_file():
                stop_request.unlink()
            time.sleep(backoff[min(restarts - 1, len(backoff) - 1)])


def install_service(*, mode="DEMO", start_now=True,
                    root: Path | None = None) -> dict:
    root = Path(root or runtime_root())
    root.mkdir(parents=True, exist_ok=True)
    launcher = root / "b21-3-service.cmd"
    launcher.write_text(
        "@echo off\r\n"
        f"cd /d \"{ROOT}\"\r\n"
        f"\"{sys.executable}\" -m b21_3bot.cli supervise --mode {mode}\r\n",
        encoding="ascii", newline="")
    startup = Path(os.environ["APPDATA"]) / (
        "Microsoft/Windows/Start Menu/Programs/Startup/"
        "B21_3AggressiveLiveDecisionRuntime.cmd")
    startup.parent.mkdir(parents=True, exist_ok=True)
    startup.write_text(
        "@echo off\r\n"
        f"start \"\" /min \"{launcher}\"\r\n",
        encoding="ascii", newline="")
    result = {
        "installed": True,
        "persistence": "WINDOWS_USER_STARTUP",
        "launcher": str(launcher),
        "startup_entry": str(startup),
        "contains_secret": False,
        "mode": mode,
    }
    if start_now:
        result["runtime"] = start(mode=mode, root=root)
    return result
