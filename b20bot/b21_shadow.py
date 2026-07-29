"""Orderless B21 shadow overlay on the existing B13 public 15m journal."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from b2data.artifacts import canonical_json_bytes
from b10alpha.download import data_root, load_config as load_b10_config
from b13bot.journal13 import CheckpointStore13, HashChainJournal

from .config import ROOT
from .safety import ProcessLock, _pid_alive
from .service import _atomic_json, _creation_flags

CHAMPION_PATH = ROOT / (
    "configs/track_b/b21_ranked_b13_champion_v1.0.json")
CHAMPION_CONFIG_SHA256 = (
    "be70e0f0548be8553688a29f4fe194704ce484cc979d28f4a562102ad7095b87")
CLASSIFICATION = "B21_AMBITIOUS_ROBUST_CHAMPION_SHADOW_RUNNING"
TASK_NAME = "B21AmbitiousEconomicChampion"
STARTUP_NAME = "B21AmbitiousEconomicChampion.cmd"
HEARTBEAT_SECONDS = 5.0
WATCHDOG_SECONDS = 30.0
SOURCE_STALE_SECONDS = 1_200.0


class B21ShadowError(RuntimeError):
    pass


def runtime_root() -> Path:
    root = data_root(load_b10_config()) / "b21" / "shadow"
    root.mkdir(parents=True, exist_ok=True)
    return root


def source_journal_path() -> Path:
    return (
        data_root(load_b10_config())
        / "b13" / "shadow" / "forward" / "journal.jsonl")


def load_champion() -> dict:
    try:
        document = json.loads(CHAMPION_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise B21ShadowError(f"invalid champion config: {exc}") from None
    digest = hashlib.sha256(canonical_json_bytes(document)).hexdigest()
    if digest != CHAMPION_CONFIG_SHA256:
        raise B21ShadowError(f"champion config drift: {digest}")
    if (document.get("champion_id")
            != "R1-V02-RANKED-B13-ENSEMBLE"):
        raise B21ShadowError("unexpected B21 champion identity")
    shadow = document.get("shadow", {})
    if (shadow.get("mode") != "SHADOW"
            or shadow.get("order_transmission") is not False
            or shadow.get("demo_execution") is not False
            or shadow.get("authenticated_requests") is not False
            or shadow.get("mainnet_authenticated") is not False):
        raise B21ShadowError("B21 orderless shadow boundary violated")
    if document.get("profitable_strategy_demonstrated") is not False:
        raise B21ShadowError("profitability claim must remain false")
    risk = document["risk"]
    if (risk["maximum_initial_positions"] != 3
            or risk["maximum_symbol_fraction"] != 0.2
            or risk["maximum_open_risk_fraction"] != 0.025
            or risk["daily_stop_fraction"] != 0.03
            or risk["drawdown_kill_fraction"] != 0.08):
        raise B21ShadowError("B21 risk freeze drift")
    return document


def _strength(symbol: str, diagnostics: dict) -> float:
    values = diagnostics.get(symbol, {})
    z_score = abs(float(values.get("z_daymom", 0.0)))
    compression_bonus = 0.25 if values.get("vol_compressed") else 0.0
    return z_score + compression_bonus


def rank_shadow_decision(payload: dict, champion: dict) -> dict:
    raw_targets = dict(payload.get("targets") or {})
    diagnostics = dict(payload.get("diagnostics") or {})
    candidates = []
    for symbol, raw_target in raw_targets.items():
        target = float(raw_target)
        if abs(target) <= 1e-12:
            continue
        values = diagnostics.get(symbol, {})
        if values and values.get("active") is False:
            continue
        candidates.append((
            -_strength(symbol, diagnostics), symbol,
            1.0 if target > 0 else -1.0))
    candidates.sort()
    maximum_positions = int(
        champion["risk"]["maximum_initial_positions"])
    weight = float(champion["definition"]["ranking"]["weight"])
    symbol_cap = float(champion["risk"]["maximum_symbol_fraction"])
    risk_per_position = float(
        champion["risk"]["risk_fraction_per_initial_position"])
    targets = {}
    risk = {}
    ranking = []
    for rank, (negative_strength, symbol, side) in enumerate(
            candidates[:maximum_positions], start=1):
        targets[symbol] = side * min(weight, symbol_cap)
        risk[symbol] = risk_per_position
        ranking.append({
            "rank": rank, "symbol": symbol,
            "side": "LONG" if side > 0 else "SHORT",
            "native_conviction": -negative_strength,
        })
    total_risk = sum(risk.values())
    if (len(targets) > maximum_positions
            or any(abs(value) > symbol_cap for value in targets.values())
            or total_risk > champion["risk"][
                "maximum_open_risk_fraction"] + 1e-12):
        raise B21ShadowError("B21 shadow risk overlay failed closed")
    return {
        "slot_ms": int(payload.get("slot_ms", 0)),
        "hour_utc_close": payload.get("hour_utc_close"),
        "champion_id": champion["champion_id"],
        "targets": targets,
        "risk_fraction": risk,
        "total_open_risk_fraction": total_risk,
        "ranking": ranking,
        "abstained": not bool(targets),
        "abstention_reason": (
            "NO_PREREGISTERED_SIGNAL" if not targets else None),
        "source": "B13_PUBLIC_MAINNET_WS_15M_JOURNAL_READ_ONLY",
        "source_data_public": True,
        "mode": "SHADOW",
        "transmission_possible": False,
    }


def _read_records(path: Path) -> list[dict]:
    if not path.is_file():
        raise B21ShadowError(f"B13 public source absent: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise B21ShadowError(f"B13 public source unreadable: {exc}") from None
    records = []
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            if index == len(lines) - 1 and not text.endswith("\n"):
                break
            raise B21ShadowError(
                f"invalid source JSON at line {index + 1}") from None
        records.append(record)
    return records


def _verify_records(records: list[dict]) -> dict:
    prior = "0" * 64
    for expected_seq, original in enumerate(records, start=1):
        record = dict(original)
        claimed = record.pop("record_sha256", None)
        if record.get("seq") != expected_seq:
            raise B21ShadowError(
                f"source sequence discontinuity at {expected_seq}")
        if record.get("prev_sha256") != prior:
            raise B21ShadowError(
                f"source hash predecessor mismatch at {expected_seq}")
        digest = hashlib.sha256(
            json.dumps(
                record, sort_keys=True, ensure_ascii=True,
                separators=(",", ":"), default=str).encode("ascii")
        ).hexdigest()
        if claimed != digest:
            raise B21ShadowError(
                f"source hash mismatch at {expected_seq}")
        prior = claimed
    return {
        "status": "PASS",
        "records": len(records),
        "last_sha256": prior,
    }


class B21ShadowEngine:
    def __init__(self, *, root: Path | None = None,
                 source_path: Path | None = None,
                 now_ms=None, sleep=None) -> None:
        self.root = Path(root or runtime_root())
        self.source_path = Path(source_path or source_journal_path())
        self.now_ms = now_ms or (lambda: time.time_ns() // 1_000_000)
        self.sleep = sleep or time.sleep
        self.champion = load_champion()
        self.lock = ProcessLock(self.root / "process.lock")
        self.checkpoints = CheckpointStore13(self.root / "checkpoint.json")
        self.evidence = HashChainJournal(
            self.root / "shadow-evidence.jsonl")
        checkpoint = self.checkpoints.read() or {}
        self.state = dict(checkpoint.get("state") or {})
        expected_journal = checkpoint.get("journal_last_sha256")
        chain = (
            self.evidence.verify_chain()
            if self.evidence.path.is_file()
            else {
                "ok": True, "records": 0,
                "last_sha256": "0" * 64,
            })
        if not chain["ok"]:
            raise B21ShadowError("B21 evidence chain corrupt")
        if expected_journal and expected_journal != chain["last_sha256"]:
            raise B21ShadowError("B21 checkpoint/evidence mismatch")
        self.source_seq = int(self.state.get("source_seq", 0))
        self.source_hash = str(
            self.state.get("source_hash", "0" * 64))
        self.decisions_observed = int(
            self.state.get("decisions_observed", 0))
        self.signals_observed = int(
            self.state.get("signals_observed", 0))
        self.abstentions = int(self.state.get("abstentions", 0))
        self.last_decision = dict(
            self.state.get("last_decision") or {})

    def preflight(self) -> dict:
        records = _read_records(self.source_path)
        verification = _verify_records(records)
        source_age = max(
            0.0, time.time() - self.source_path.stat().st_mtime)
        return {
            "status": "PASS",
            "classification": CLASSIFICATION,
            "champion_id": self.champion["champion_id"],
            "champion_config_sha256": CHAMPION_CONFIG_SHA256,
            "source": str(self.source_path),
            "source_chain": verification,
            "source_age_seconds": source_age,
            "source_state": (
                "FRESH" if source_age <= SOURCE_STALE_SECONDS
                else "STALE"),
            "mode": "SHADOW",
            "order_transmission": False,
            "authenticated_requests": False,
            "profitable_strategy_demonstrated": False,
        }

    def _process_new_records(self) -> int:
        records = _read_records(self.source_path)
        _verify_records(records)
        if self.source_seq > len(records):
            raise B21ShadowError("source journal truncated")
        if self.source_seq:
            prior = records[self.source_seq - 1]["record_sha256"]
            if prior != self.source_hash:
                raise B21ShadowError("source history changed before checkpoint")
        processed = 0
        for record in records[self.source_seq:]:
            expected = self.source_seq + 1
            if (record.get("seq") != expected
                    or record.get("prev_sha256") != self.source_hash):
                raise B21ShadowError("new source record is not contiguous")
            self.source_seq = int(record["seq"])
            self.source_hash = str(record["record_sha256"])
            processed += 1
            if record.get("kind") != "DECISION":
                continue
            decision = rank_shadow_decision(
                dict(record.get("payload") or {}), self.champion)
            decision["source_seq"] = self.source_seq
            decision["source_record_sha256"] = self.source_hash
            self.evidence.append("CHAMPION_SHADOW_DECISION", decision)
            self.decisions_observed += 1
            if decision["abstained"]:
                self.abstentions += 1
            else:
                self.signals_observed += 1
            self.last_decision = decision
        return processed

    def _write_checkpoint(self, state_name: str) -> dict:
        now = int(self.now_ms())
        source_age = (
            max(0.0, time.time() - self.source_path.stat().st_mtime)
            if self.source_path.is_file() else None)
        state = {
            "classification": CLASSIFICATION,
            "state": state_name,
            "mode": "SHADOW",
            "champion_id": self.champion["champion_id"],
            "champion_config_sha256": CHAMPION_CONFIG_SHA256,
            "heartbeat_ms": now,
            "source_path": str(self.source_path),
            "source_seq": self.source_seq,
            "source_hash": self.source_hash,
            "source_age_seconds": source_age,
            "source_state": (
                "UNAVAILABLE" if source_age is None else
                "FRESH" if source_age <= SOURCE_STALE_SECONDS else "STALE"),
            "decisions_observed": self.decisions_observed,
            "signals_observed": self.signals_observed,
            "abstentions": self.abstentions,
            "last_decision": self.last_decision,
            "order_transmission": False,
            "authenticated_requests": False,
            "demo_execution": False,
            "mainnet_authenticated": False,
            "profitable_strategy_demonstrated": False,
        }
        self.checkpoints.write({
            "state": state,
            "journal_last_sha256": self.evidence.last_hash,
        })
        self.state = state
        return state

    def run(self, *, once: bool = False) -> dict:
        self.root.mkdir(parents=True, exist_ok=True)
        stop_path = self.root / "stop.request"
        with self.lock:
            preflight = self.preflight()
            self.evidence.append("PREFLIGHT", preflight)
            self._write_checkpoint("RUNNING")
            while True:
                self._process_new_records()
                state = self._write_checkpoint(
                    "RUNNING" if not once else "ONCE_COMPLETE")
                if once or stop_path.is_file():
                    break
                self.sleep(HEARTBEAT_SECONDS)
            if stop_path.is_file():
                stop_path.unlink()
                state = self._write_checkpoint("STOPPED")
            return state


def _checkpoint_state(root: Path) -> dict:
    path = root / "checkpoint.json"
    if not path.is_file():
        return {}
    try:
        return dict(
            json.loads(path.read_text(encoding="utf-8")).get("state") or {})
    except (OSError, UnicodeError, ValueError, TypeError):
        return {}


def status_snapshot(root: Path | None = None) -> dict:
    root = Path(root or runtime_root())
    state = _checkpoint_state(root)
    process = {}
    lock_path = root / "process.lock"
    if lock_path.is_file():
        try:
            process = json.loads(lock_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError, TypeError):
            process = {"unreadable": True}
    pid = int(process.get("pid", -1)) if isinstance(process, dict) else -1
    alive = _pid_alive(pid)
    heartbeat = int(state.get("heartbeat_ms", 0))
    age = (
        max(0.0, (time.time_ns() // 1_000_000 - heartbeat) / 1_000)
        if heartbeat else None)
    if alive and age is not None and age <= WATCHDOG_SECONDS:
        operational = "RUNNING"
    elif alive:
        operational = "STALE"
    elif state.get("state") in {"STOPPED", "ONCE_COMPLETE"}:
        operational = state["state"]
    elif state:
        operational = "STOPPED"
    else:
        operational = "UNKNOWN"
    return {
        "classification": state.get("classification", CLASSIFICATION),
        "operational_state": operational,
        "process_alive": alive,
        "heartbeat_age_seconds": age,
        "runtime_root": str(root),
        "process_lock": process,
        "state": state,
        "mode": "SHADOW",
        "order_transmission": False,
        "authenticated_requests": False,
        "profitable_strategy_demonstrated": False,
    }


def request_stop(root: Path | None = None) -> dict:
    root = Path(root or runtime_root())
    payload = {"requested_ms": time.time_ns() // 1_000_000}
    _atomic_json(root / "stop.request", payload)
    _atomic_json(root / "supervisor.stop", payload)
    return {"status": "STOP_REQUESTED", "runtime_root": str(root)}


def start_background(*, root: Path | None = None,
                     popen=subprocess.Popen) -> dict:
    root = Path(root or runtime_root())
    root.mkdir(parents=True, exist_ok=True)
    supervisor_path = root / "supervisor.json"
    if supervisor_path.is_file():
        try:
            current = json.loads(
                supervisor_path.read_text(encoding="utf-8"))
            pid = int(current.get("pid", -1))
        except (OSError, UnicodeError, ValueError, TypeError):
            current, pid = {}, -1
        if _pid_alive(pid):
            return {"status": "ALREADY_RUNNING", "pid": pid}
    for name in ("stop.request", "supervisor.stop"):
        path = root / name
        if path.is_file():
            path.unlink()
    log_path = root / "logs" / "supervisor-launch.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(log_path, "a", encoding="utf-8")
    try:
        process = popen(
            [sys.executable, "-m", "b20bot.b21_shadow", "supervise"],
            cwd=str(ROOT), stdout=handle, stderr=handle,
            stdin=subprocess.DEVNULL, creationflags=_creation_flags(),
            close_fds=True)
    finally:
        handle.close()
    record = {
        "status": "STARTED", "pid": int(process.pid),
        "mode": "SHADOW",
        "command": "python -m b20bot.b21_shadow supervise",
    }
    _atomic_json(supervisor_path, record)
    return record


def supervise(*, root: Path | None = None,
              popen=subprocess.Popen, sleep=time.sleep) -> dict:
    root = Path(root or runtime_root())
    supervisor_stop = root / "supervisor.stop"
    stop_path = root / "stop.request"
    log_path = root / "logs" / "engine-supervised.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    restarts = 0
    while not supervisor_stop.is_file():
        if stop_path.is_file():
            stop_path.unlink()
        handle = open(log_path, "a", encoding="utf-8")
        try:
            child = popen(
                [sys.executable, "-m", "b20bot.b21_shadow", "run-engine"],
                cwd=str(ROOT), stdout=handle, stderr=handle,
                stdin=subprocess.DEVNULL,
                creationflags=(
                    getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    if os.name == "nt" else 0),
                close_fds=True)
            _atomic_json(root / "supervisor.json", {
                "status": "RUNNING", "pid": os.getpid(),
                "child_pid": int(child.pid), "restarts": restarts,
                "mode": "SHADOW",
            })
            stop_requested_at = None
            while child.poll() is None:
                if supervisor_stop.is_file() and not stop_path.is_file():
                    _atomic_json(stop_path, {
                        "requested_ms": time.time_ns() // 1_000_000})
                if stop_path.is_file():
                    if stop_requested_at is None:
                        stop_requested_at = time.monotonic()
                    elif time.monotonic() - stop_requested_at > 15:
                        child.terminate()
                        break
                state = _checkpoint_state(root)
                heartbeat = int(state.get("heartbeat_ms", 0))
                if (heartbeat and time.time_ns() // 1_000_000
                        - heartbeat > WATCHDOG_SECONDS * 1_000):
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
        restarts += 1
        sleep(float((3, 10, 30)[min(restarts - 1, 2)]))
    _atomic_json(root / "supervisor.json", {
        "status": "STOPPED", "pid": os.getpid(),
        "restarts": restarts, "mode": "SHADOW",
    })
    return {"status": "STOPPED", "restarts": restarts}


def _startup_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise B21ShadowError("APPDATA unavailable")
    return (
        Path(appdata) / "Microsoft" / "Windows" / "Start Menu"
        / "Programs" / "Startup" / STARTUP_NAME)


def _write_launcher(root: Path) -> Path:
    path = root / "b21-shadow-service.cmd"
    temporary = path.with_suffix(".cmd.tmp")
    temporary.write_text(
        "@echo off\r\n"
        f'cd /d "{ROOT}"\r\n'
        f'"{sys.executable}" -m b20bot.b21_shadow supervise\r\n',
        encoding="utf-8", newline="")
    os.replace(temporary, path)
    return path


def install_service(*, root: Path | None = None,
                    run=subprocess.run) -> dict:
    if os.name != "nt":
        raise B21ShadowError("B21 service installation requires Windows")
    root = Path(root or runtime_root())
    launcher = _write_launcher(root)
    created = run([
        "schtasks", "/Create", "/TN", TASK_NAME, "/SC", "ONLOGON",
        "/TR", str(launcher), "/F", "/RL", "LIMITED",
    ], capture_output=True, text=True, check=False)
    if created.returncode != 0:
        startup = _startup_path()
        startup.parent.mkdir(parents=True, exist_ok=True)
        temporary = startup.with_suffix(".cmd.tmp")
        temporary.write_text(
            f'@echo off\r\ncall "{launcher}"\r\n',
            encoding="utf-8", newline="")
        os.replace(temporary, startup)
        background = start_background(root=root)
        return {
            "status": "STARTUP_FALLBACK_INSTALLED_AND_STARTED",
            "launcher": str(launcher),
            "startup_launcher": str(startup),
            "background_pid": background["pid"],
            "task_scheduler_error": (
                created.stderr or created.stdout).strip(),
        }
    started = run(
        ["schtasks", "/Run", "/TN", TASK_NAME],
        capture_output=True, text=True, check=False)
    if started.returncode != 0:
        raise B21ShadowError(
            "scheduled B21 task start failed: "
            + (started.stderr or started.stdout).strip())
    return {
        "status": "INSTALLED_AND_STARTED",
        "task": TASK_NAME, "launcher": str(launcher),
    }


def _print(value) -> None:
    print(json.dumps(value, indent=1, sort_keys=True, default=str))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="b21-shadow")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preflight")
    commands.add_parser("start")
    commands.add_parser("status")
    commands.add_parser("stop")
    commands.add_parser("install-service")
    commands.add_parser("run-once")
    commands.add_parser("run-engine", help=argparse.SUPPRESS)
    commands.add_parser("supervise", help=argparse.SUPPRESS)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "preflight":
        engine = B21ShadowEngine()
        _print(engine.preflight())
    elif args.command == "start":
        _print(start_background())
    elif args.command == "status":
        _print(status_snapshot())
    elif args.command == "stop":
        _print(request_stop())
    elif args.command == "install-service":
        _print(install_service())
    elif args.command == "run-once":
        _print(B21ShadowEngine().run(once=True))
    elif args.command == "run-engine":
        _print(B21ShadowEngine().run())
    elif args.command == "supervise":
        _print(supervise())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
