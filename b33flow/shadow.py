"""Shadow runtime surface for a confirmed B33 champion.

Shadow records what the frozen champion *would* have done.  It never transmits
an order, never authenticates, never touches Demo or mainnet, and never edits the
champion.  A restart must recover state and reconcile position and orders from
the durable journal rather than from memory.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .contracts import canonical_json_bytes, source_hash
from .engine import ACTIONS, PolicyParams
from .paths import shadow_root

MAINNET_ALLOWED = False
DEMO_ALLOWED = False
ORDERS_ALLOWED = False


class ShadowRefusal(RuntimeError):
    """Raised whenever something tries to leave the simulated boundary."""


@dataclass
class ShadowEvent:
    boundary_ms: int
    symbol: str
    action: str
    side: int
    quote: float
    reference_price: float
    features: dict[str, float] = field(default_factory=dict)
    health_state: str = "HEALTHY"
    note: str = ""

    def validate(self) -> None:
        if self.action not in ACTIONS:
            raise ShadowRefusal(f"unknown action {self.action}")
        if self.side not in (-1, 0, 1):
            raise ShadowRefusal(f"invalid side {self.side}")


@dataclass
class ShadowState:
    epoch: str
    champion_identity: str
    source_sha256: str
    positions: dict[str, dict] = field(default_factory=dict)
    events: int = 0
    last_boundary_ms: int = 0


class ShadowJournal:
    """Append-only JSONL journal; the only authority on shadow state."""

    def __init__(self, epoch: str, champion: PolicyParams, root: Path | None = None) -> None:
        self.root = (root or shadow_root()) / epoch
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "events.jsonl"
        self.state_path = self.root / "state.json"
        self.state = ShadowState(
            epoch=epoch,
            champion_identity=champion.identity(),
            source_sha256=source_hash(),
        )
        manifest = self.root / "champion.json"
        if not manifest.exists():
            manifest.write_bytes(
                canonical_json_bytes(
                    {
                        "schema": "b33-shadow-champion-v1",
                        "epoch": epoch,
                        "frozen_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        "identity": champion.identity(),
                        "params": asdict(champion),
                        "source_sha256": self.state.source_sha256,
                        "orders_allowed": ORDERS_ALLOWED,
                        "demo_allowed": DEMO_ALLOWED,
                        "mainnet_allowed": MAINNET_ALLOWED,
                    }
                )
            )

    def append(self, event: ShadowEvent) -> None:
        event.validate()
        if event.boundary_ms < self.state.last_boundary_ms:
            raise ShadowRefusal("shadow events must be non-decreasing in time")
        with self.path.open("a", encoding="ascii") as handle:
            handle.write(json.dumps(asdict(event), sort_keys=True) + "\n")
        self.state.events += 1
        self.state.last_boundary_ms = event.boundary_ms
        self._apply(event)
        self.state_path.write_bytes(canonical_json_bytes(asdict(self.state)))

    def _apply(self, event: ShadowEvent) -> None:
        book = self.state.positions
        if event.action in ("OPEN_LONG", "OPEN_SHORT", "ADD"):
            entry = book.setdefault(event.symbol, {"side": event.side, "quote": 0.0})
            entry["side"] = event.side
            entry["quote"] += event.quote
        elif event.action in ("REDUCE",):
            entry = book.get(event.symbol)
            if entry:
                entry["quote"] = max(0.0, entry["quote"] - event.quote)
                if entry["quote"] <= 0.0:
                    book.pop(event.symbol, None)
        elif event.action in ("CLOSE", "FLAT"):
            book.pop(event.symbol, None)
        elif event.action == "REVERSE":
            book[event.symbol] = {"side": -event.side, "quote": event.quote}

    def recover(self) -> ShadowState:
        """Rebuild state from the journal; memory is never the authority."""
        self.state.positions = {}
        self.state.events = 0
        self.state.last_boundary_ms = 0
        if not self.path.exists():
            return self.state
        with self.path.open("r", encoding="ascii") as handle:
            for line in handle:
                if not line.strip():
                    continue
                event = ShadowEvent(**json.loads(line))
                event.validate()
                self.state.events += 1
                self.state.last_boundary_ms = event.boundary_ms
                self._apply(event)
        return self.state

    def reconcile(self, observed_positions: dict[str, dict]) -> dict:
        recovered = self.recover().positions
        mismatches = []
        for symbol in sorted(set(recovered) | set(observed_positions)):
            a = recovered.get(symbol)
            b = observed_positions.get(symbol)
            if a is None or b is None or a["side"] != b["side"] or abs(a["quote"] - b["quote"]) > 1e-6:
                mismatches.append({"symbol": symbol, "journal": a, "observed": b})
        return {
            "status": "PASS" if not mismatches else "FAIL",
            "mismatches": mismatches,
            "events": self.state.events,
        }


def refuse_live_transmission(*_args, **_kwargs) -> None:
    """The only order-transmission entry point B33 exposes, and it always refuses."""
    raise ShadowRefusal(
        "B33 shadow never transmits orders; Demo and mainnet require explicit human authorization"
    )
