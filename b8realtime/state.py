"""Estados explícitos de runtime, health, kill switch y órdenes."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import time

from b2data import artifacts as art


class RuntimeState(str, Enum):
    STARTING = "STARTING"
    BOOTSTRAPPING = "BOOTSTRAPPING"
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    KILL_SWITCH = "KILL_SWITCH"
    RECONCILING = "RECONCILING"
    HALTED = "HALTED"
    STOPPED = "STOPPED"


class OrderState(str, Enum):
    PLANNED = "PLANNED"
    SUBMITTING = "SUBMITTING"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    UNKNOWN = "UNKNOWN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCEL_PENDING = "CANCEL_PENDING"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"
    CLOSE_PENDING = "CLOSE_PENDING"
    CLOSED = "CLOSED"


@dataclass
class Health:
    state: RuntimeState = RuntimeState.STARTING
    reason: str = "INITIALIZING"
    clock_synchronized: bool = False
    bootstrap_complete: bool = False
    gaps_open: int = 0
    stale: bool = True
    connection_generation: int = 0
    reconnects: int = 0
    last_heartbeat_monotonic_ns: int = field(default_factory=time.monotonic_ns)

    def decision_ready(self) -> bool:
        return (self.state is RuntimeState.HEALTHY and self.clock_synchronized
                and self.bootstrap_complete and self.gaps_open == 0 and not self.stale)

    def to_record(self) -> dict:
        return {
            "state": self.state.value, "reason": self.reason,
            "clock_synchronized": self.clock_synchronized,
            "bootstrap_complete": self.bootstrap_complete,
            "gaps_open": self.gaps_open, "stale": self.stale,
            "connection_generation": self.connection_generation,
            "reconnects": self.reconnects,
            "last_heartbeat_monotonic_ns": self.last_heartbeat_monotonic_ns,
            "decision_ready": self.decision_ready(),
        }


class KillSwitch:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.active = self.path.exists()
        self.reason = "PERSISTED" if self.active else None

    def activate(self, reason: str) -> None:
        self.active = True
        self.reason = str(reason)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        art.atomic_replace_json(self.path, {"active": True, "reason": self.reason})

    def allows(self, *, risk_increasing: bool) -> bool:
        return not (self.active and risk_increasing)
