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
              live_equity: str, live_realized_pnl: str,
              live_open_order_ids: set[str], overnight_positions: int,
              daily_counters: dict, symbols: list[str],
              run_id: str) -> ReconciliationResult:
    mismatches: list[str] = []

    if checkpoint.get("run_id") != run_id:
        mismatches.append(
            f"checkpoint run_id != runtime: {checkpoint.get('run_id')} != {run_id}")

    positions_from_fills = _positions_from_fills(entries, symbols)
    checkpoint_positions = checkpoint.get("positions")
    stored: dict[str, int] = {}
    if not isinstance(checkpoint_positions, dict):
        mismatches.append("checkpoint positions is not an object")
    else:
        try:
            stored = {symbol: int(checkpoint_positions.get(symbol, 0))
                      for symbol in symbols}
        except (TypeError, ValueError):
            mismatches.append("checkpoint positions contains a non-integer value")
    try:
        live = {symbol: int(live_positions.get(symbol, 0)) for symbol in symbols}
    except (AttributeError, TypeError, ValueError):
        live = {}
        mismatches.append("live positions is invalid")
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
    cancelled_order_ids = [e["event"]["payload"]["client_order_id"]
                           for e in entries
                           if (e["event"]["event_type"] == "ORDER_REJECTED"
                               and "client_order_id" in e["event"]["payload"])]
    if len(order_ids) != len(set(order_ids)):
        mismatches.append("duplicate order id in journal")
    if len(fill_ids) != len(set(fill_ids)):
        mismatches.append("duplicate fill id in journal")
    if len(fill_order_ids) != len(set(fill_order_ids)):
        mismatches.append("an order was filled more than once")
    if len(cancelled_order_ids) != len(set(cancelled_order_ids)):
        mismatches.append("an order was cancelled more than once")
    if not set(fill_order_ids) <= set(order_ids):
        mismatches.append("fill without a matching accepted order")
    if not set(cancelled_order_ids) <= set(order_ids):
        mismatches.append("cancellation without a matching accepted order")
    if set(fill_order_ids) & set(cancelled_order_ids):
        mismatches.append("an accepted order was both filled and cancelled")
    if len(fill_ids) > len(order_ids):
        mismatches.append("more fills than accepted orders")

    checkpoint_open_ids: set[str] = set()
    checkpoint_open = checkpoint.get("open_orders")
    if not isinstance(checkpoint_open, dict):
        mismatches.append("checkpoint open_orders is not an object")
    else:
        for order in checkpoint_open.values():
            if order is not None:
                order_id = order.get("client_order_id") if isinstance(order, dict) else None
                if not isinstance(order_id, str):
                    mismatches.append("checkpoint open order payload is invalid")
                else:
                    checkpoint_open_ids.add(order_id)
    unresolved = set(order_ids) - set(fill_order_ids) - set(cancelled_order_ids)
    if unresolved != checkpoint_open_ids:
        mismatches.append(
            f"unresolved accepted orders != checkpoint open orders: "
            f"{sorted(unresolved)} != {sorted(checkpoint_open_ids)}")
    if checkpoint_open_ids != set(live_open_order_ids):
        mismatches.append(
            f"checkpoint open orders != live open orders: "
            f"{sorted(checkpoint_open_ids)} != {sorted(live_open_order_ids)}")

    if checkpoint.get("last_sequence_number") != len(entries):
        mismatches.append(
            f"checkpoint sequence != journal length: "
            f"{checkpoint.get('last_sequence_number')} != {len(entries)}")
    if entries and checkpoint.get("last_event_hash") != entries[-1]["event_hash"]:
        mismatches.append("checkpoint last_event_hash != journal tail hash")

    if str(checkpoint.get("equity")) != str(live_equity):
        mismatches.append(
            f"checkpoint equity != live equity: {checkpoint.get('equity')} != {live_equity}")
    if str(checkpoint.get("daily_realized_pnl")) != str(live_realized_pnl):
        mismatches.append(
            "checkpoint realized P&L != live realized P&L: "
            f"{checkpoint.get('daily_realized_pnl')} != {live_realized_pnl}")

    try:
        overnight_mismatch = (
            int(checkpoint.get("overnight_positions", -1)) != 0
            or int(overnight_positions) != 0)
    except (TypeError, ValueError):
        overnight_mismatch = True
    if overnight_mismatch:
        mismatches.append("overnight positions are not zero")

    if checkpoint.get("daily_counters") != daily_counters:
        mismatches.append("daily counters differ between checkpoint and live state")

    state = "RECONCILIATION_PASS" if not mismatches else "RECONCILIATION_FAIL"
    return ReconciliationResult(EVENT_SCHEMA_VERSION, run_id, state, mismatches)
