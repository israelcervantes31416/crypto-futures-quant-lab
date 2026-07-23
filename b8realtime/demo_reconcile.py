"""Reconciliación REST autoritativa para estado Demo después de desconexiones."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


class ReconciliationError(RuntimeError):
    pass


def _decimal(value, label: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ReconciliationError(f"invalid Demo {label}") from None
    if not result.is_finite():
        raise ReconciliationError(f"non-finite Demo {label}")
    return result


@dataclass(frozen=True)
class ReconciliationResult:
    status: str
    positions: dict[str, str]
    open_order_ids: tuple[str, ...]
    flat: bool
    reason: str

    def to_record(self) -> dict:
        return {
            "status": self.status, "positions": self.positions,
            "open_order_ids": list(self.open_order_ids), "flat": self.flat,
            "reason": self.reason,
        }


class DemoPositionReconciler:
    def __init__(self, rest_client, *, symbols=("BTCUSDT", "ETHUSDT")) -> None:
        self.rest = rest_client
        self.symbols = tuple(symbols)

    def reconcile(self, *, require_flat: bool = False) -> ReconciliationResult:
        raw_positions = self.rest.positions()
        raw_orders = self.rest.open_orders()
        if not isinstance(raw_positions, list) or not isinstance(raw_orders, list):
            raise ReconciliationError("Demo reconciliation response shape invalid")
        positions = {symbol: Decimal("0") for symbol in self.symbols}
        for item in raw_positions:
            symbol = item.get("symbol")
            if symbol in positions:
                positions[symbol] += _decimal(item.get("positionAmt", "0"), "position amount")
        order_ids = []
        for item in raw_orders:
            symbol = item.get("symbol")
            if symbol in self.symbols:
                order_id = item.get("clientOrderId")
                if not isinstance(order_id, str) or not order_id:
                    raise ReconciliationError("Demo open order lacks clientOrderId")
                order_ids.append(order_id)
        flat = all(value == 0 for value in positions.values()) and not order_ids
        status = "PASS" if (flat or not require_flat) else "FAIL"
        reason = "REST_RECONCILED" if status == "PASS" else "NON_FLAT_OR_OPEN_ORDERS"
        return ReconciliationResult(
            status=status,
            positions={key: format(value, "f") for key, value in positions.items()},
            open_order_ids=tuple(sorted(order_ids)), flat=flat, reason=reason,
        )
