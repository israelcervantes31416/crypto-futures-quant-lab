"""Checkpoint atómico de estado paper local.

Persiste, por escritura atómica (temp+fsync+replace), el estado necesario para
reanudar: run_id, último sequence_number y event_hash del journal, último bar por
símbolo, órdenes abiertas, fills conocidos, posiciones, P&L diario, equity,
high-water mark, estado del kill switch y contadores diarios. Incluye el SHA-256
del config congelado para impedir reanudar con un config distinto.

El journal append-only es la fuente de verdad para la recuperación; el checkpoint
es estado de conveniencia y se usa en la reconciliación fail-closed.
"""
from __future__ import annotations

import json
from pathlib import Path

from b2data import artifacts as art

CHECKPOINT_SCHEMA = "track-b-b6-paper-checkpoint-v1"


class CheckpointError(RuntimeError):
    pass


class CheckpointStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def write(self, state: dict) -> None:
        if state.get("schema") != CHECKPOINT_SCHEMA:
            raise CheckpointError("checkpoint schema marker missing")
        art.atomic_replace_json(self.path, state)

    def read(self) -> dict | None:
        if not self.path.exists():
            return None
        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            raise CheckpointError(f"corrupt checkpoint: {exc}") from None
        if not isinstance(document, dict) or document.get("schema") != CHECKPOINT_SCHEMA:
            raise CheckpointError("checkpoint schema marker invalid")
        return document


def build_checkpoint(*, run_id, config_sha256, journal, portfolio, kill_switch,
                     risk, pending_by_symbol, known_fill_ids, last_bar_open_by_symbol,
                     symbol_bar_index, overnight_positions, duplicate_count) -> dict:
    snapshot = portfolio.snapshot()
    open_orders = {
        symbol: (order.to_payload() if order is not None else None)
        for symbol, order in pending_by_symbol.items()
    }
    return {
        "schema": CHECKPOINT_SCHEMA,
        "run_id": run_id,
        "config_sha256": config_sha256,
        "last_sequence_number": journal.sequence,
        "last_event_hash": journal.last_hash,
        "last_bar_open_ms_by_symbol": dict(sorted(last_bar_open_by_symbol.items())),
        "open_orders": open_orders,
        "known_fill_ids": sorted(known_fill_ids),
        "positions": dict(sorted(portfolio.positions.items())),
        "daily_realized_pnl": snapshot["realized_pnl"],
        "equity": snapshot["equity"],
        "high_water_mark": snapshot["high_water_mark"],
        "daily_start_equity": snapshot["daily_start_equity"],
        "current_utc_day": snapshot["current_utc_day"],
        "kill_switch_state": kill_switch.state(),
        "daily_counters": risk.counters(),
        "symbol_bar_index": dict(sorted(symbol_bar_index.items())),
        "overnight_positions": overnight_positions,
        "duplicate_count": duplicate_count,
    }
