"""Windows user service, supervisor/watchdog, status and graceful stop."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .config import ROOT, runtime_root
from .safety import AccountBusy, ProcessLock, pid_alive


class ServiceError(RuntimeError):
    pass


def _atomic_write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(
                json.dumps(value, sort_keys=True).encode("utf-8") + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.is_file():
            temporary.unlink()


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


HEARTBEAT_STALE_SECONDS = 45
AUTHENTICATED_STALE_SECONDS = 90

#: The running classification names the contract that is actually running, so a
#: campaign cannot be reported under a predecessor's name.  The legacy string is
#: kept as an alias because B21.3's committed evidence is written in it and that
#: evidence is preserved, not rewritten.
CAMPAIGN_RUNNING = "B21_3_4_DEMO_CAMPAIGN_RUNNING"
#: Procesos vivos, campana economicamente bloqueada. B21.3.2 podia anunciar una
#: campana profit-seeking activa mientras el bloqueo de reconciliacion seguia
#: pegado y no podia abrir nada: eso es una afirmacion falsa sobre lo que el bot
#: es capaz de hacer, y esta clasificacion existe para no volver a hacerla.
ECONOMIC_CAMPAIGN_BLOCKED = "ECONOMIC_CAMPAIGN_BLOCKED"
LEGACY_CAMPAIGN_RUNNING = "B21_3_DEMO_AGGRESSIVE_CAMPAIGN_RUNNING"
RUNNING_CLASSIFICATIONS = frozenset({
    CAMPAIGN_RUNNING, LEGACY_CAMPAIGN_RUNNING})

STARTED = "STARTED"
ALREADY_RUNNING = "ALREADY_RUNNING"
START_REFUSED_IN_PROGRESS = "START_REFUSED_IN_PROGRESS"
START_REFUSED_UNATTRIBUTED_LOCK = "START_REFUSED_UNATTRIBUTED_LOCK"
START_FAILED_SUPERVISOR_EXIT = "START_FAILED_SUPERVISOR_EXIT"
START_TIMEOUT = "START_TIMEOUT"


def status(*, root: Path | None = None) -> dict:
    """Honest operational projection.

    The persisted snapshot is the *last observed* state; it is not evidence
    that anything is still running.  After a graceful stop the snapshot still
    contains ``authenticated_stream.connected=true``, a listen key, an
    ``order_transmission`` flag and the pid of the process that wrote it.  So
    every capability reported here is gated on measured process liveness and
    data freshness, while the raw snapshot is preserved and explicitly
    labelled historical.
    """
    root = Path(root or runtime_root())
    state = _read(root / "state.json")
    engine_ownership = ProcessLock.inspect(
        root / "engine.lock",
        lease_path=root / "engine.lease.json")
    supervisor_ownership = ProcessLock.inspect(
        root / "supervisor.lock",
        lease_path=root / "supervisor.lease.json")
    supervisor_snapshot = _read(root / "supervisor.json")
    engine_identity = (
        engine_ownership["lease"] or engine_ownership["owner"] or {})
    supervisor_identity = (
        supervisor_ownership["lease"]
        or supervisor_ownership["owner"]
        or supervisor_snapshot or {})
    engine_pid = int(engine_identity.get("pid", -1))
    supervisor_pid = int(supervisor_identity.get("pid", -1))
    engine_v4 = engine_identity.get("schema") == (
        "b21-3-4-process-owner-v1")
    supervisor_v4 = supervisor_identity.get("schema") == (
        "b21-3-4-process-owner-v1")
    engine_alive = bool(
        engine_ownership["held"]
        and engine_ownership["identity_matches"]
        if engine_v4 else pid_alive(engine_pid))
    supervisor_alive = bool(
        supervisor_ownership["held"]
        and supervisor_ownership["identity_matches"]
        if supervisor_v4 else pid_alive(supervisor_pid))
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
    snapshot_pid = int((state.get("process") or {}).get("pid", -1) or -1)

    heartbeat_stale = age is None or age > HEARTBEAT_STALE_SECONDS
    market_stale = market_age is None or market_age > HEARTBEAT_STALE_SECONDS
    authenticated_stale = (
        authenticated_age is None
        or float(authenticated_age) > AUTHENTICATED_STALE_SECONDS)
    # A capability requires a live engine AND fresh evidence.  Absence of
    # either makes the capability unavailable, never "inherited".
    live = engine_alive and not heartbeat_stale
    transmission_live = bool(
        state.get("order_transmission") is True and live)
    entries_live = bool(
        state.get("new_entries_allowed") is True and live)
    stream_live = bool(
        authenticated.get("connected") is True
        and live and not authenticated_stale)
    listen_key_live = bool(
        authenticated.get("listen_key_present") is True and stream_live)
    economic_campaign = state.get("economic_campaign") or {}
    # Solo un bloqueo ECONOMICO se anuncia como campana economica bloqueada:
    # un proceso calentando no tiene un problema de contabilidad, y decir que lo
    # tiene entrena a quien lee el estado a no creerselo.
    economically_blocked = bool(
        economic_campaign
        and economic_campaign.get("economic_campaign_state") != "ACTIVE"
        and economic_campaign.get("block_kind") == "ECONOMIC")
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
        and engine_alive
        and supervisor_alive
        and age is not None and age <= HEARTBEAT_STALE_SECONDS
        and market_age is not None and market_age <= HEARTBEAT_STALE_SECONDS
        and authenticated_age is not None
        and authenticated_age <= AUTHENTICATED_STALE_SECONDS
    )
    current_operational_state = operational if engine_alive else "STOPPED"
    projection = {
        # 1. what was last observed, explicitly historical
        "last_known_state": {
            "operational_state": operational,
            "state": state.get("state"),
            "recorded_heartbeat_ms": heartbeat or None,
            "process_pid_at_snapshot": (
                snapshot_pid if snapshot_pid > 0 else None),
            "authenticated_host_at_snapshot": state.get(
                "authenticated_demo_host"),
            "authenticated_stream_at_snapshot": dict(authenticated),
            "order_transmission_at_snapshot": (
                state.get("order_transmission") is True),
            "new_entries_allowed_at_snapshot": (
                state.get("new_entries_allowed") is True),
            "economics": state.get("economics"),
            "account": state.get("account"),
            "is_historical_not_current": not engine_alive,
        },
        # 2. what is true now
        "current_operational_state": current_operational_state,
        # 3. how fresh the evidence is
        "data_freshness": {
            "heartbeat_age_seconds": age,
            "heartbeat_stale": heartbeat_stale,
            "market_heartbeat_age_seconds": market_age,
            "market_feed_stale": market_stale,
            "authenticated_heartbeat_age_seconds": authenticated_age,
            "authenticated_stream_stale": authenticated_stale,
            "stale_threshold_seconds": HEARTBEAT_STALE_SECONDS,
            "authenticated_stale_threshold_seconds":
                AUTHENTICATED_STALE_SECONDS,
        },
        # 4. which processes actually exist
        "process_liveness": {
            "engine_pid": engine_pid if engine_alive else None,
            "engine_pid_at_snapshot": engine_pid,
            "engine_alive": engine_alive,
            "supervisor_pid": supervisor_pid if supervisor_alive else None,
            "supervisor_pid_at_snapshot": supervisor_pid,
            "supervisor_alive": supervisor_alive,
            "any_alive": engine_alive or supervisor_alive,
            "engine_kernel_lock_held": engine_ownership["held"],
            "engine_owner_identity_matches":
                engine_ownership["identity_matches"],
            "supervisor_kernel_lock_held":
                supervisor_ownership["held"],
            "supervisor_owner_identity_matches":
                supervisor_ownership["identity_matches"],
        },
        "single_writer": {
            "engine": engine_ownership,
            "supervisor": supervisor_ownership,
            "journal": ProcessLock.inspect(
                root / "journal.writer.lock",
                lease_path=root / "journal.writer.lease.json"),
        },
        # 5. the account as last measured
        "account_state": {
            **(state.get("account") or {}),
            "measured_at_ms": heartbeat or None,
            "measurement_stale": heartbeat_stale,
        },
        # 6. what the runtime can actually do right now
        "execution_capability": {
            "order_transmission": transmission_live,
            "new_entries_allowed": entries_live,
            "authenticated_stream_connected": stream_live,
            "listen_key_active": listen_key_live,
            "authenticated_host": (
                state.get("authenticated_demo_host") if live else None),
            "mainnet_authenticated": False,
            "real_money": False,
        },
    }
    if not engine_alive:
        # Defensive floor, not an assertion: asserts vanish under -O, and a
        # STOPPED runtime must never advertise a capability under any build.
        projection["execution_capability"].update({
            "order_transmission": False,
            "new_entries_allowed": False,
            "authenticated_stream_connected": False,
            "listen_key_active": False,
            "authenticated_host": None,
        })
        projection["current_operational_state"] = "STOPPED"
        transmission_live = False
        entries_live = False
        stream_live = False
        listen_key_live = False
        live = False
    return {
        **projection,
        "process_state": "RUNNING" if (
            engine_alive and supervisor_alive) else "STOPPED",
        "economic_campaign_state": economic_campaign.get(
            "economic_campaign_state",
            "UNKNOWN" if live else "STOPPED"),
        "block_reason": economic_campaign.get("block_reason"),
        "block_kind": economic_campaign.get("block_kind"),
        "block_reasons": economic_campaign.get("block_reasons") or [],
        "campaign_id": economic_campaign.get("campaign_id"),
        "baseline_equity": economic_campaign.get("baseline_equity"),
        "strategy_economics": state.get("strategy_economics"),
        "technical_economics": state.get("technical_economics"),
        "attribution_buckets": state.get("attribution_buckets"),
        "dual_reconciliation": (state.get("account") or {}).get(
            "dual_reconciliation"),
        "classification": (
            # Procesos vivos pero sin poder operar NO es una campana activa.
            ECONOMIC_CAMPAIGN_BLOCKED
            if (live and economically_blocked)
            else CAMPAIGN_RUNNING
            if campaign_running
            else (
                operational
                if operational in {
                    "DEGRADED_NO_LIVE_DECISION_CYCLE",
                    "DEGRADED_UNIVERSE_INCOMPLETE",
                    "DEGRADED_CLOCK_SYNC",
                    "DEGRADED_GAP_RECOVERY",
                }
                and engine_alive
                else "B21_3_STOPPED_OR_STALE"
            )),
        "operational_state": current_operational_state,
        "mode": state.get("mode"),
        "engine_pid": engine_pid if engine_alive else -1,
        "engine_alive": engine_alive,
        "supervisor_pid": supervisor_pid if supervisor_alive else -1,
        "supervisor_alive": supervisor_alive,
        "heartbeat_age_seconds": age,
        "heartbeat_stale": heartbeat_stale,
        "market_heartbeat_age_seconds": market_age,
        "market_feed_stale": market_stale,
        "authenticated_heartbeat_age_seconds": authenticated_age,
        "authenticated_stream_stale": authenticated_stale,
        "runtime_root": str(root),
        # Preserved verbatim as history; `last_known_state` marks it as such.
        "state": state,
        "snapshot_is_historical": not engine_alive,
        "order_transmission": transmission_live,
        "new_entries_allowed": entries_live,
        "authenticated_stream_connected": stream_live,
        "listen_key_active": listen_key_live,
        "authenticated_host": (
            state.get("authenticated_demo_host") if live else None),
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
        "runtime_contract": state.get("runtime_contract") or {},
        "position_plans": state.get("position_plans") or {},
        "holding_schedule": state.get("holding_schedule") or {},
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
    root.mkdir(parents=True, exist_ok=True)
    guard = ProcessLock(
        root / "start.lock",
        lease_path=root / "start.lease.json",
        role="start", runtime_root=root,
        command=[sys.executable, "-m", "b21_3bot.cli",
                 "start", "--mode", mode])
    try:
        guard.acquire()
    except AccountBusy:
        current = status(root=root)
        classification = (
            ALREADY_RUNNING
            if current["supervisor_alive"] or current["engine_alive"]
            else START_REFUSED_IN_PROGRESS)
        return {**current, "start": classification}
    try:
        current = status(root=root)
        if current["supervisor_alive"] or current["engine_alive"]:
            return {**current, "start": ALREADY_RUNNING}
        locks = current["single_writer"]
        if (
            locks["engine"]["held"]
            or locks["supervisor"]["held"]
            or locks["journal"]["held"]
        ):
            return {
                **current,
                "start": START_REFUSED_UNATTRIBUTED_LOCK,
            }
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
                and current["engine_alive"]
                and current["classification"]
                in (
                    RUNNING_CLASSIFICATIONS
                    | {"DEGRADED_NO_LIVE_DECISION_CYCLE",
                       "DEGRADED_GAP_RECOVERY"})
            ):
                return {**current, "start": STARTED}
            if process.poll() is not None:
                return {
                    **current,
                    "start": START_FAILED_SUPERVISOR_EXIT,
                    "supervisor_returncode": process.returncode,
                }
            guard.heartbeat(
                state="STARTING",
                child_pid=process.pid,
                mode=mode)
            time.sleep(0.25)
        return {**status(root=root), "start": START_TIMEOUT}
    finally:
        guard.release()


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
    lock = ProcessLock(
        root / "supervisor.lock",
        lease_path=root / "supervisor.lease.json",
        role="supervisor", runtime_root=root,
        command=[sys.executable, "-m", "b21_3bot.cli",
                 "supervise", "--mode", mode])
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
            lock.heartbeat(
                mode=mode, restarts=restarts,
                operational_state="STARTING_ENGINE")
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
                lock.heartbeat(
                    mode=mode, restarts=restarts,
                    child_pid=child.pid,
                    operational_state="SUPERVISING")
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


#: The autostart entry is named after the runtime contract, not after the
#: family.  B21.3 and B21.3.1 shared one filename, so installing a successor
#: silently replaced whatever the previous gate had left running on boot.  A
#: distinct name per contract keeps each gate's autostart auditable, and an
#: existing entry is preserved rather than overwritten.
STARTUP_ENTRY_NAME = "B21_3_4SingleWriterRecoveryRuntime.cmd"
LAUNCHER_NAME = "b21-3-4-service.cmd"
PREDECESSOR_STARTUP_ENTRY_NAMES = (
    "B21_3_2AutonomousProfitSeekingRuntime.cmd",
)


def _preserve_startup_entry(path: Path) -> Path:
    """Move one autostart entry aside without overwriting prior evidence."""
    base = path.with_suffix(
        path.suffix + ".superseded-by-b21-3-4")
    candidate = base
    sequence = 0
    while candidate.exists():
        sequence += 1
        candidate = base.with_name(f"{base.name}.{sequence}")
    path.replace(candidate)
    return candidate


def _rollback_startup_cutover(
    *, startup: Path, body: str,
    preserved_current: Path | None,
    preserved_predecessors: list[tuple[Path, Path]],
) -> list[str]:
    """Restore the exact pre-install Startup state after a failed start."""
    restored = []
    if startup.is_file():
        with startup.open("r", encoding="ascii", newline="") as handle:
            installed_body = handle.read()
        if installed_body == body:
            startup.unlink()
    if preserved_current is not None and not startup.exists():
        preserved_current.replace(startup)
        restored.append(str(startup))
    for predecessor, preserved in reversed(preserved_predecessors):
        if preserved.is_file() and not predecessor.exists():
            preserved.replace(predecessor)
            restored.append(str(predecessor))
    return restored


def install_service(*, mode="DEMO", start_now=True,
                    root: Path | None = None,
                    startup_directory: Path | None = None) -> dict:
    root = Path(root or runtime_root())
    root.mkdir(parents=True, exist_ok=True)
    launcher = root / LAUNCHER_NAME
    launcher.write_text(
        "@echo off\r\n"
        f"cd /d \"{ROOT}\"\r\n"
        f"\"{sys.executable}\" -m b21_3bot.cli supervise --mode {mode}\r\n",
        encoding="ascii", newline="")
    startup_root = Path(startup_directory) if startup_directory else (
        Path(os.environ["APPDATA"])
        / "Microsoft/Windows/Start Menu/Programs/Startup")
    startup = startup_root / STARTUP_ENTRY_NAME
    startup.parent.mkdir(parents=True, exist_ok=True)
    body = (
        "@echo off\r\n"
        f"start \"\" /min \"{launcher}\"\r\n")
    preserved = None
    # Read without newline translation: read_text() would turn our own \r\n
    # into \n and make every reinstall look like a foreign entry, accumulating
    # a backup copy each time.
    existing = None
    if startup.is_file():
        with startup.open("r", encoding="ascii", newline="") as handle:
            existing = handle.read()
    if existing is not None and existing != body:
        preserved = _preserve_startup_entry(startup)
    startup.write_text(body, encoding="ascii", newline="")
    preserved_predecessors = []
    for name in PREDECESSOR_STARTUP_ENTRY_NAMES:
        predecessor = startup_root / name
        if predecessor.is_file():
            preserved_predecessors.append(
                (predecessor, _preserve_startup_entry(predecessor)))
    result = {
        "installed": True,
        "persistence_cutover_committed": True,
        "persistence": "WINDOWS_USER_STARTUP",
        "launcher": str(launcher),
        "startup_entry": str(startup),
        "preserved_previous_entry": (
            str(preserved) if preserved else None),
        "preserved_predecessor_entries": [
            str(kept) for _, kept in preserved_predecessors],
        "reversal": (
            f"delete {startup} and restore each preserved predecessor entry; "
            "the runtime root and its journal are untouched by that reversal"),
        "contains_secret": False,
        "mode": mode,
    }
    if start_now:
        try:
            runtime_result = start(mode=mode, root=root)
        except Exception:
            _rollback_startup_cutover(
                startup=startup, body=body,
                preserved_current=preserved,
                preserved_predecessors=preserved_predecessors)
            raise
        result["runtime"] = runtime_result
        if runtime_result.get("start") not in {STARTED, ALREADY_RUNNING}:
            result["installed"] = False
            result["persistence_cutover_committed"] = False
            result["rollback_restored_entries"] = (
                _rollback_startup_cutover(
                    startup=startup, body=body,
                    preserved_current=preserved,
                    preserved_predecessors=preserved_predecessors))
    return result
