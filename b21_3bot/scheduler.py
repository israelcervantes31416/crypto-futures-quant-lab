"""UTC slot scheduling, closed-bar confirmation and watchdog health for B21.3."""
from __future__ import annotations

import time
from dataclasses import dataclass

M15_MS = 900_000


class SchedulerError(RuntimeError):
    pass


@dataclass(frozen=True)
class GapRecoveryPlan:
    first_missing_slot: int
    latest_closed_slot: int
    missing_slots: int
    previous_completed_slot: int

    def payload(self) -> dict:
        return {
            "first_missing_slot": self.first_missing_slot,
            "latest_closed_slot": self.latest_closed_slot,
            "missing_slots": self.missing_slots,
            "previous_completed_slot": self.previous_completed_slot,
        }


class ClosedBarGap(SchedulerError):
    def __init__(self, plan: GapRecoveryPlan) -> None:
        super().__init__(
            f"closed-bar gap requires recovery: {plan.missing_slots} slots")
        self.plan = plan


@dataclass(frozen=True)
class SlotReservation:
    slot_ms: int
    reserved_ms: int
    source: str = "UTC_SERVER_TIME_REST_CONFIRMED"


class ExchangeClock:
    """Bounded exchange-clock estimator using the midpoint of a REST round trip."""

    def __init__(self, *, local_now_ms=None, monotonic=None,
                 maximum_offset_ms=2_500, stale_after_ms=120_000) -> None:
        self.local_now_ms = local_now_ms or (
            lambda: time.time_ns() // 1_000_000)
        self.monotonic = monotonic or time.monotonic
        self.maximum_offset_ms = int(maximum_offset_ms)
        self.stale_after_ms = int(stale_after_ms)
        self.offset_ms = 0
        self.round_trip_ms = 0
        self.last_sync_local_ms = 0
        self.sync_count = 0
        self.last_error: str | None = None

    def sync(self, server_time_provider) -> dict:
        started_local = int(self.local_now_ms())
        started_mono = float(self.monotonic())
        try:
            server_ms = int(server_time_provider())
        except Exception as exc:
            self.last_error = type(exc).__name__
            raise
        completed_mono = float(self.monotonic())
        completed_local = int(self.local_now_ms())
        round_trip = max(
            0, int(round((completed_mono - started_mono) * 1000)))
        midpoint = (started_local + completed_local) // 2
        offset = server_ms - midpoint
        self.round_trip_ms = round_trip
        self.offset_ms = int(offset)
        self.last_sync_local_ms = completed_local
        self.sync_count += 1
        self.last_error = None
        if abs(self.offset_ms) > self.maximum_offset_ms:
            raise SchedulerError("exchange clock offset outside bound")
        return self.snapshot()

    def exchange_now_ms(self) -> int:
        return int(self.local_now_ms()) + int(self.offset_ms)

    def healthy(self, now_ms: int | None = None) -> bool:
        now = int(self.local_now_ms() if now_ms is None else now_ms)
        return (
            self.last_sync_local_ms > 0
            and now - self.last_sync_local_ms <= self.stale_after_ms
            and abs(self.offset_ms) <= self.maximum_offset_ms
            and self.last_error is None
        )

    def snapshot(self) -> dict:
        now = int(self.local_now_ms())
        return {
            "offset_ms": self.offset_ms,
            "round_trip_ms": self.round_trip_ms,
            "last_sync_local_ms": self.last_sync_local_ms,
            "age_ms": (
                now - self.last_sync_local_ms
                if self.last_sync_local_ms else None),
            "sync_count": self.sync_count,
            "last_error": self.last_error,
            "healthy": self.healthy(now),
        }

    def restore(self, value: dict) -> None:
        self.offset_ms = int(value.get("offset_ms", 0))
        self.round_trip_ms = int(value.get("round_trip_ms", 0))
        self.last_sync_local_ms = int(
            value.get("last_sync_local_ms", 0))
        self.sync_count = max(0, int(value.get("sync_count", 0)))
        error = value.get("last_error")
        self.last_error = str(error) if error else None


class ClosedBarScheduler:
    """Produces each fully closed UTC 15-minute slot at most once."""

    def __init__(self, *, close_tolerance_ms=5_000,
                 maximum_catchup_slots=4) -> None:
        self.close_tolerance_ms = int(close_tolerance_ms)
        self.maximum_catchup_slots = int(maximum_catchup_slots)
        self.last_completed_slot = 0
        self.pending_slot = 0
        self.skipped_slots_total = 0
        self.last_gap_recovery: dict = {}

    def latest_closed_slot(self, exchange_now_ms: int) -> int:
        adjusted = int(exchange_now_ms) - self.close_tolerance_ms
        return max(0, adjusted // M15_MS * M15_MS)

    def due_slots(self, exchange_now_ms: int) -> list[int]:
        latest = self.latest_closed_slot(exchange_now_ms)
        if latest <= 0:
            return []
        if self.pending_slot:
            return [self.pending_slot]
        if not self.last_completed_slot:
            return [latest]
        if latest <= self.last_completed_slot:
            return []
        values = list(range(
            self.last_completed_slot + M15_MS,
            latest + 1,
            M15_MS))
        if len(values) > self.maximum_catchup_slots:
            # Silently taking only the tail lets the runtime decide at t while
            # pretending the omitted interval never existed.  A gap is a
            # distinct recovery state: the runtime must refresh complete closed
            # history, record that no historical orders were emitted, and only
            # then resume on the latest closed bar.
            raise ClosedBarGap(GapRecoveryPlan(
                first_missing_slot=values[0],
                latest_closed_slot=values[-1],
                missing_slots=len(values),
                previous_completed_slot=self.last_completed_slot))
        return values

    def recover_gap(self, plan: GapRecoveryPlan, *, verified_complete: bool,
                    recovered_ms: int) -> dict:
        if not verified_complete:
            raise SchedulerError("closed-bar gap was not fully verified")
        if self.pending_slot:
            raise SchedulerError("cannot recover a gap with a pending slot")
        if int(plan.previous_completed_slot) != self.last_completed_slot:
            raise SchedulerError("closed-bar gap recovery anchor changed")
        # Historical decisions are intentionally not replayed: they could only
        # fill at prices that no longer exist.  The latest slot remains due and
        # will be evaluated once, against refreshed closed history.
        skipped = max(0, int(plan.missing_slots) - 1)
        self.skipped_slots_total += skipped
        self.last_completed_slot = max(
            self.last_completed_slot,
            int(plan.latest_closed_slot) - M15_MS)
        self.last_gap_recovery = {
            **plan.payload(),
            "skipped_historical_decisions": skipped,
            "latest_slot_left_due": int(plan.latest_closed_slot),
            "verified_complete": True,
            "recovered_ms": int(recovered_ms),
        }
        return dict(self.last_gap_recovery)

    def reserve(self, slot_ms: int, now_ms: int) -> SlotReservation:
        slot = int(slot_ms)
        if slot <= self.last_completed_slot:
            raise SchedulerError("decision slot already completed")
        if self.pending_slot not in (0, slot):
            raise SchedulerError("another decision slot is pending")
        self.pending_slot = slot
        return SlotReservation(slot_ms=slot, reserved_ms=int(now_ms))

    def complete(self, slot_ms: int) -> None:
        slot = int(slot_ms)
        if self.pending_slot != slot:
            raise SchedulerError("decision slot was not reserved")
        self.last_completed_slot = max(self.last_completed_slot, slot)
        self.pending_slot = 0

    def snapshot(self) -> dict:
        return {
            "last_completed_slot": self.last_completed_slot,
            "pending_slot": self.pending_slot,
            "close_tolerance_ms": self.close_tolerance_ms,
            "maximum_catchup_slots": self.maximum_catchup_slots,
            "skipped_slots_total": self.skipped_slots_total,
            "last_gap_recovery": dict(self.last_gap_recovery),
        }

    def restore(self, value: dict) -> None:
        self.last_completed_slot = max(
            0, int(value.get("last_completed_slot", 0)))
        self.pending_slot = max(0, int(value.get("pending_slot", 0)))
        self.skipped_slots_total = max(
            0, int(value.get("skipped_slots_total", 0)))
        self.last_gap_recovery = dict(
            value.get("last_gap_recovery") or {})
        if (
            self.pending_slot
            and self.pending_slot <= self.last_completed_slot
        ):
            raise SchedulerError("pending slot is not after completed slot")


def consecutive_slots(slots: list[int]) -> bool:
    values = [int(value) for value in slots]
    return (
        bool(values)
        and len(values) == len(set(values))
        and all(
            right - left == M15_MS
            for left, right in zip(values, values[1:]))
    )
