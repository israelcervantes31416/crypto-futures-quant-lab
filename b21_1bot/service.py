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
    return {
        "classification": (
            "B21_1_DEMO_INTRADAY_RUNNING"
            if state.get("mode") == "DEMO"
            and state.get("state") == "RUNNING"
            and state.get("order_transmission") is True
            and state.get("authenticated_demo_host")
            == "https://demo-fapi.binance.com"
            and (state.get("account") or {}).get("reconciliation") == "PASS"
            and pid_alive(engine_pid)
            and age is not None and age <= 45
            and market_age is not None and market_age <= 45
            else "B21_1_STOPPED_OR_STALE"),
        "operational_state": (
            "RUNNING" if pid_alive(engine_pid) else "STOPPED"),
        "mode": state.get("mode"),
        "engine_pid": engine_pid,
        "engine_alive": pid_alive(engine_pid),
        "supervisor_pid": supervisor_pid,
        "supervisor_alive": pid_alive(supervisor_pid),
        "heartbeat_age_seconds": age,
        "market_heartbeat_age_seconds": market_age,
        "runtime_root": str(root),
        "state": state,
        "order_transmission": (
            state.get("order_transmission") is True),
        "authenticated_host": state.get("authenticated_demo_host"),
        "mainnet_authenticated": False,
        "real_money": False,
        "profitable_strategy_demonstrated": False,
    }


def _popen(command: list[str], log_path: Path):
    log_path.parent.mkdir(parents=True, exist_ok=True)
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
        [sys.executable, "-m", "b21_1bot.cli", "supervise",
         "--mode", mode],
        root / "logs" / "supervisor-launch.log")
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        current = status(root=root)
        if (
            current["supervisor_alive"]
            and current["classification"]
            == "B21_1_DEMO_INTRADAY_RUNNING"
        ):
            return {**current, "start": "STARTED"}
        if process.poll() is not None:
            raise ServiceError("B21.1 supervisor exited during start")
        time.sleep(0.25)
    raise ServiceError("B21.1 service start timeout")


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
              maximum_restarts=20) -> None:
    root = Path(root or runtime_root())
    root.mkdir(parents=True, exist_ok=True)
    lock = ProcessLock(root / "supervisor.lock")
    with lock:
        restarts = 0
        backoff = [1, 5, 15, 60]
        while not (root / "supervisor.stop").is_file():
            supervisor = {
                "pid": os.getpid(), "mode": mode,
                "restarts": restarts,
                "heartbeat_ms": time.time_ns() // 1_000_000,
            }
            (root / "supervisor.json").write_text(
                json.dumps(supervisor, sort_keys=True) + "\n",
                encoding="utf-8")
            child = _popen(
                [sys.executable, "-m", "b21_1bot.cli", "run-engine",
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
                (root / "supervisor.json").write_text(
                    json.dumps(supervisor, sort_keys=True) + "\n",
                    encoding="utf-8")
                time.sleep(2)
            try:
                child.wait(timeout=30)
            except subprocess.TimeoutExpired:
                child.terminate()
                child.wait(timeout=10)
            if (root / "supervisor.stop").is_file():
                break
            restarts += 1
            if restarts > int(maximum_restarts):
                raise ServiceError("B21.1 restart budget exhausted")
            stop_request = root / "stop.request"
            if stop_request.is_file():
                stop_request.unlink()
            time.sleep(backoff[min(restarts - 1, len(backoff) - 1)])


def install_service(*, mode="DEMO", start_now=True,
                    root: Path | None = None) -> dict:
    root = Path(root or runtime_root())
    root.mkdir(parents=True, exist_ok=True)
    launcher = root / "b21-1-service.cmd"
    launcher.write_text(
        "@echo off\r\n"
        f"cd /d \"{ROOT}\"\r\n"
        f"\"{sys.executable}\" -m b21_1bot.cli supervise --mode {mode}\r\n",
        encoding="ascii", newline="")
    startup = Path(os.environ["APPDATA"]) / (
        "Microsoft/Windows/Start Menu/Programs/Startup/"
        "B21_1SelfContainedDemoRuntime.cmd")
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
