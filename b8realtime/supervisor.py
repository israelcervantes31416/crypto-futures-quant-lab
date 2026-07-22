"""Supervisor local: instancia única, heartbeat, señales y cierre ordenado."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import time

from b2data import artifacts as art

from .state import RuntimeState


class SupervisorError(RuntimeError):
    pass


def _process_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            process_query_limited_information = 0x1000
            handle = ctypes.windll.kernel32.OpenProcess(
                process_query_limited_information, False, pid)
            if not handle:
                return False
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        except (AttributeError, OSError):
            return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


class LocalRuntimeSupervisor:
    def __init__(self, lock_path: Path, heartbeat_path: Path,
                 *, watchdog_seconds: float = 190.0, monotonic=None) -> None:
        self.lock_path = Path(lock_path)
        self.heartbeat_path = Path(heartbeat_path)
        self.watchdog_seconds = float(watchdog_seconds)
        self.monotonic = monotonic or time.monotonic
        self._state = RuntimeState.STARTING
        self.reason = "INITIALIZING"
        self.stop_requested = False
        self._last_heartbeat = self.monotonic()
        self._previous_handlers = {}

    @property
    def state(self) -> str:
        return self._state.value

    def acquire(self) -> None:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        if self.lock_path.exists():
            try:
                existing = json.loads(self.lock_path.read_text(encoding="utf-8"))
                pid = int(existing.get("pid", -1))
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                pid = -1
            if _process_alive(pid):
                raise SupervisorError("another B8 runtime instance is active")
            self.lock_path.unlink(missing_ok=True)
        try:
            with open(self.lock_path, "x", encoding="ascii") as stream:
                json.dump({"pid": os.getpid(), "schema": "b8-single-instance-v1"}, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError:
            raise SupervisorError("B8 runtime lock acquisition raced") from None
        self._install_signal_handlers()

    def _install_signal_handlers(self) -> None:
        signals = (signal.SIGINT, signal.SIGTERM)
        for item in signals:
            try:
                self._previous_handlers[item] = signal.getsignal(item)
                signal.signal(item, self._handle_signal)
            except (ValueError, OSError):
                pass

    def _handle_signal(self, signum, _frame) -> None:
        self.stop_requested = True
        self.reason = f"SIGNAL_{signum}"

    def transition(self, state: RuntimeState, reason: str) -> None:
        self._state = state
        self.reason = str(reason)
        self.heartbeat()

    def heartbeat(self) -> None:
        self._last_heartbeat = self.monotonic()
        art.atomic_replace_json(self.heartbeat_path, {
            "schema": "b8-heartbeat-v1", "pid": os.getpid(),
            "state": self.state, "reason": self.reason,
            "monotonic_ns": time.monotonic_ns(),
        })

    def watchdog_ok(self) -> bool:
        return self.monotonic() - self._last_heartbeat <= self.watchdog_seconds

    def halt(self, reason: str) -> None:
        self.stop_requested = True
        self.transition(RuntimeState.HALTED, reason)

    def close(self) -> None:
        for item, handler in self._previous_handlers.items():
            try:
                signal.signal(item, handler)
            except (ValueError, OSError):
                pass
        self._previous_handlers.clear()
        try:
            if self.lock_path.exists():
                document = json.loads(self.lock_path.read_text(encoding="utf-8"))
                if int(document.get("pid", -1)) == os.getpid():
                    self.lock_path.unlink(missing_ok=True)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
