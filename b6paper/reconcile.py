"""Reconciliación fail-closed del estado paper local.

Compara la posición derivada de los fills del journal contra la almacenada,
las órdenes aceptadas contra los fills, la unicidad de IDs, el journal contra el
checkpoint, P&L/equity, forced-flat (overnight cero) y los contadores diarios.
Ante cualquier mismatch: estado FAIL (el motor detiene fail-closed y activa el
kill switch).
"""
from __future__ import annotations

from .events import EVENT_SCHEMA_VERSION, ReconciliationResult


def _positions_from_fills(entries: list[dict], symbols: list[str]) -> dict[str, int]:
    positions = {symbol: 0 for symbol in symbols}
    for entry in entries:
        event = entry["event"]
        if event["event_type"] == "FILL_CREATED":
            payload = event["payload"]
            positions[payload["symbol"]] = int(payload["to_exposure"])
    return positions


def reconcile(*, entries: list[dict], checkpoint: dict, live_positions: dict,
              live_equity: str, overnight_positions: int, daily_counters: dict,
              symbols: list[str], run_id: str) -> ReconciliationResult:
    mismatches: list[str] = []

    positions_from_fills = _positions_from_fills(entries, symbols)
    stored = {symbol: int(checkpoint["positions"].get(symbol, 0)) for symbol in symbols}
    live = {symbol: int(live_positions.get(symbol, 0)) for symbol in symbols}
    if positions_from_fills != stored:
        mismatches.append(f"positions_from_fills != checkpoint: {positions_from_fills} != {stored}")
    if positions_from_fills != live:
        mismatches.append(f"positions_from_fills != live: {positions_from_fills} != {live}")

    order_ids = [e["event"]["payload"]["client_order_id"]
                 for e in entries if e["event"]["event_type"] == "ORDER_ACCEPTED"]
    fill_order_ids = [e["event"]["payload"]["client_order_id"]
                      for e in entries if e["event"]["event_type"] == "FILL_CREATED"]
    fill_ids = [e["event"]["payload"]["fill_id"]
                for e in entries if e["event"]["event_type"] == "FILL_CREATED"]
    if len(order_ids) != len(set(order_ids)):
        mismatches.append("duplicate order id in journal")
    if len(fill_ids) != len(set(fill_ids)):
        mismatches.append("duplicate fill id in journal")
    if len(fill_order_ids) != len(set(fill_order_ids)):
        mismatches.append("an order was filled more than once")
    if not set(fill_order_ids) <= set(order_ids):
        mismatches.append("fill without a matching accepted order")
    if len(fill_ids) > len(order_ids):
        mismatches.append("more fills than accepted orders")

    if checkpoint.get("last_sequence_number") != len(entries):
        mismatches.append(
            f"checkpoint sequence != journal length: "
            f"{checkpoint.get('last_sequence_number')} != {len(entries)}")
    if entries and checkpoint.get("last_event_hash") != entries[-1]["event_hash"]:
        mismatches.append("checkpoint last_event_hash != journal tail hash")

    if str(checkpoint.get("equity")) != str(live_equity):
        mismatches.append(
            f"checkpoint equity != live equity: {checkpoint.get('equity')} != {live_equity}")

    if int(checkpoint.get("overnight_positions", -1)) != 0 or int(overnight_positions) != 0:
        mismatches.append("overnight positions are not zero")

    if checkpoint.get("daily_counters") != daily_counters:
        mismatches.append("daily counters differ between checkpoint and live state")

    state = "RECONCILIATION_PASS" if not mismatches else "RECONCILIATION_FAIL"
    return ReconciliationResult(EVENT_SCHEMA_VERSION, run_id, state, mismatches)
