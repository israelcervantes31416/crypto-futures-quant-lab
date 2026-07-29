"""Windows-friendly B20 supervisor, watchdog and scheduled-task service."""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from .config import ROOT, load_config, runtime_root
from .safety import _pid_alive

TASK_NAME = "B20AutonomousMarketIntelligence"
STARTUP_NAME = "B20AutonomousMarketIntelligence.cmd"


class ServiceError(RuntimeError):
    pass


def _atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, sort_keys=True, default=str) + "\n",
        encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def _creation_flags() -> int:
    if os.name != "nt":
        return 0
    return (
        getattr(subprocess, "CREATE_NO_WINDOW", 0)
        | getattr(subprocess, "DETACHED_PROCESS", 0)
        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))


def _checkpoint_state(root: Path) -> dict:
    path = root / "checkpoint.json"
    if not path.is_file():
        return {}
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        return dict(document.get("state") or {})
    except (OSError, UnicodeError, ValueError, TypeError):
        return {}


def status_snapshot(root: Path | None = None) -> dict:
    root = Path(root or runtime_root())
    state = _checkpoint_state(root)
    lock_path = root / load_config()["operations"]["process_lock_name"]
    process = {}
    if lock_path.is_file():
        try:
            process = json.loads(lock_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError, TypeError):
            process = {"unreadable": True}
    counts = {}
    rankings = []
    database = root / "state.sqlite3"
    if database.is_file():
        try:
            connection = sqlite3.connect(
                f"file:{database.as_posix()}?mode=ro", uri=True,
                timeout=5.0)
            connection.row_factory = sqlite3.Row
            counts = {
                table: connection.execute(
                    f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in (
                    "events", "features", "rankings", "decisions",
                    "positions", "fills")}
            row = connection.execute(
                "SELECT MAX(decision_time_ms) AS t FROM rankings").fetchone()
            if row and row["t"] is not None:
                rankings = [
                    json.loads(item["row_json"])
                    for item in connection.execute(
                        """SELECT row_json FROM rankings
                        WHERE decision_time_ms=? ORDER BY rank_no""",
                        (row["t"],)).fetchall()]
            connection.close()
        except (sqlite3.Error, OSError, ValueError):
            counts = {"status": "UNAVAILABLE"}
    heartbeat_ms = int(state.get("heartbeat_ms", 0))
    age_seconds = (
        max(0.0, (time.time_ns() // 1_000_000 - heartbeat_ms) / 1000)
        if heartbeat_ms else None)
    process_alive = (
        _pid_alive(int(process.get("pid", -1)))
        if isinstance(process, dict) else False)
    stale_limit = load_config()["operations"]["watchdog_stale_seconds"]
    if process_alive and age_seconds is not None \
            and age_seconds <= stale_limit:
        operational_state = "RUNNING"
    elif process_alive:
        operational_state = "STALE"
    elif state.get("state") in {"KILLED", "STOPPED"}:
        operational_state = state["state"]
    elif state:
        operational_state = "STOPPED"
    else:
        operational_state = "UNKNOWN"
    return {
        "runtime_root": str(root),
        "state": state,
        "process_lock": process,
        "process_alive": process_alive,
        "operational_state": operational_state,
        "heartbeat_age_seconds": age_seconds,
        "counts": counts,
        "ranked_symbols": len(rankings),
        "decisions": sum(
            row.get("decision") in {"LONG", "SHORT"}
            for row in rankings),
        "abstentions": sum(
            row.get("decision") == "FLAT" for row in rankings),
        "best_symbol": rankings[0]["symbol"] if rankings else None,
        "profitable_strategy_demonstrated": False,
    }


def request_stop(root: Path | None = None) -> dict:
    root = Path(root or runtime_root())
    path = root / "stop.request"
    supervisor_path = root / "supervisor.stop"
    payload = {"requested_ms": time.time_ns() // 1_000_000}
    _atomic_json(path, payload)
    _atomic_json(supervisor_path, payload)
    return {
        "status": "STOP_REQUESTED", "path": str(path),
        "supervisor_path": str(supervisor_path)}


def start_background(*, request_demo=True, root: Path | None = None,
                     popen=subprocess.Popen) -> dict:
    root = Path(root or runtime_root())
    root.mkdir(parents=True, exist_ok=True)
    supervisor_path = root / "supervisor.json"
    if supervisor_path.is_file():
        try:
            current = json.loads(
                supervisor_path.read_text(encoding="utf-8"))
            if not isinstance(current, dict):
                current = {}
            pid = int(current.get("pid", -1))
        except (OSError, UnicodeError, ValueError, TypeError):
            current = {}
            pid = -1
        if _pid_alive(pid):
            return {
                "status": "ALREADY_RUNNING", "pid": pid,
                "mode_requested": current.get("mode_requested"),
            }
    supervisor_stop = root / "supervisor.stop"
    if supervisor_stop.is_file():
        supervisor_stop.unlink()
    command = [
        sys.executable, "-m", "b20bot.cli", "supervise",
        "--demo" if request_demo else "--shadow"]
    log_path = root / "logs" / "supervisor-launch.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(log_path, "a", encoding="utf-8")
    try:
        process = popen(
            command, cwd=str(ROOT), stdout=handle, stderr=handle,
            stdin=subprocess.DEVNULL, creationflags=_creation_flags(),
            close_fds=True)
    finally:
        handle.close()
    record = {
        "status": "STARTED", "pid": int(process.pid),
        "mode_requested": "DEMO" if request_demo else "SHADOW",
        "command": "python -m b20bot.cli supervise",
    }
    _atomic_json(supervisor_path, record)
    return record


def supervise(*, request_demo=True, root: Path | None = None,
              popen=subprocess.Popen, sleep=time.sleep,
              monotonic=time.monotonic) -> dict:
    root = Path(root or runtime_root())
    config = load_config()["operations"]
    stop_path = root / "stop.request"
    supervisor_stop = root / "supervisor.stop"
    backoffs = tuple(config["restart_backoff_seconds"])
    log_path = root / "logs" / "engine-supervised.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    restarts = 0
    while not supervisor_stop.is_file():
        if stop_path.is_file():
            stop_path.unlink()
        command = [
            sys.executable, "-m", "b20bot.cli", "run-engine",
            "--demo" if request_demo else "--shadow"]
        handle = open(log_path, "a", encoding="utf-8")
        started = monotonic()
        try:
            child = popen(
                command, cwd=str(ROOT), stdout=handle, stderr=handle,
                stdin=subprocess.DEVNULL,
                creationflags=(
                    getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    if os.name == "nt" else 0),
                close_fds=True)
            _atomic_json(root / "supervisor.json", {
                "status": "RUNNING", "pid": os.getpid(),
                "child_pid": int(child.pid), "restarts": restarts,
                "mode_requested": (
                    "DEMO" if request_demo else "SHADOW")})
            stop_requested_at = None
            while child.poll() is None:
                if supervisor_stop.is_file() and not stop_path.is_file():
                    _atomic_json(stop_path, {
                        "requested_ms": time.time_ns() // 1_000_000})
                if stop_path.is_file():
                    if stop_requested_at is None:
                        stop_requested_at = monotonic()
                    elif (monotonic() - stop_requested_at
                          > config["watchdog_stale_seconds"]):
                        child.terminate()
                        break
                state = _checkpoint_state(root)
                heartbeat = int(state.get("heartbeat_ms", 0))
                stale_ms = config["watchdog_stale_seconds"] * 1000
                if (monotonic() - started > config["watchdog_stale_seconds"]
                        and heartbeat and time.time_ns() // 1_000_000
                        - heartbeat > stale_ms):
                    child.terminate()
                    break
                sleep(2.0)
            try:
                child.wait(timeout=20)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=10)
        finally:
            handle.close()
        if supervisor_stop.is_file() or stop_path.is_file():
            break
        if monotonic() - started > 300:
            restarts = 0
        else:
            restarts += 1
        delay = float(backoffs[min(restarts, len(backoffs) - 1)])
        sleep(delay)
    _atomic_json(root / "supervisor.json", {
        "status": "STOPPED", "pid": os.getpid(),
        "restarts": restarts})
    return {"status": "STOPPED", "restarts": restarts}


def _write_launcher(root: Path | None = None) -> Path:
    root = Path(root or runtime_root())
    path = root / "b20-service.cmd"
    body = (
        "@echo off\r\n"
        f'cd /d "{ROOT}"\r\n'
        f'"{sys.executable}" -m b20bot.cli supervise --demo\r\n')
    temporary = path.with_suffix(".cmd.tmp")
    temporary.write_text(body, encoding="utf-8", newline="")
    os.replace(temporary, path)
    return path


def _startup_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise ServiceError("APPDATA unavailable for user startup fallback")
    return (
        Path(appdata) / "Microsoft" / "Windows" / "Start Menu"
        / "Programs" / "Startup" / STARTUP_NAME)


def _install_startup_fallback(launcher: Path) -> Path:
    path = _startup_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".cmd.tmp")
    temporary.write_text(
        f'@echo off\r\ncall "{launcher}"\r\n',
        encoding="utf-8", newline="")
    os.replace(temporary, path)
    return path


def install_service(*, root: Path | None = None,
                    run=subprocess.run) -> dict:
    if os.name != "nt":
        raise ServiceError("scheduled-task installation requires Windows")
    root = Path(root or runtime_root())
    launcher = _write_launcher(root)
    create = run([
        "schtasks", "/Create", "/TN", TASK_NAME, "/SC", "ONLOGON",
        "/TR", str(launcher), "/F", "/RL", "LIMITED"],
        capture_output=True, text=True, check=False)
    if create.returncode != 0:
        startup = _install_startup_fallback(launcher)
        background = start_background(
            request_demo=True, root=root)
        return {
            "status": "STARTUP_FALLBACK_INSTALLED_AND_STARTED",
            "task": None, "launcher": str(launcher),
            "startup_launcher": str(startup),
            "background_pid": background["pid"],
            "task_scheduler_error": (
                create.stderr or create.stdout).strip()}
    start = run(
        ["schtasks", "/Run", "/TN", TASK_NAME],
        capture_output=True, text=True, check=False)
    if start.returncode != 0:
        raise ServiceError(
            "scheduled task start failed: "
            + (start.stderr or start.stdout).strip())
    return {
        "status": "INSTALLED_AND_STARTED",
        "task": TASK_NAME, "launcher": str(launcher)}


def uninstall_service(*, root: Path | None = None,
                      run=subprocess.run) -> dict:
    if os.name != "nt":
        raise ServiceError("scheduled-task removal requires Windows")
    root = Path(root or runtime_root())
    request_stop(root)
    (root / "supervisor.stop").touch()
    result = run(
        ["schtasks", "/Delete", "/TN", TASK_NAME, "/F"],
        capture_output=True, text=True, check=False)
    startup = _startup_path()
    startup_removed = False
    if startup.is_file():
        startup.unlink()
        startup_removed = True
    if result.returncode != 0 and not startup_removed:
        raise ServiceError(
            "scheduled task removal failed: "
            + (result.stderr or result.stdout).strip())
    return {
        "status": "UNINSTALLED", "task": TASK_NAME,
        "startup_fallback_removed": startup_removed,
        "scheduled_task_removed": result.returncode == 0}
