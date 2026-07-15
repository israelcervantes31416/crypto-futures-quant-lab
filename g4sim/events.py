"""Immutable event envelopes and deterministic hash-chained event log."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .clock import SimulationClock
from .types import (EVENT_PRIORITY, EventType, InvariantBreach,
                    RESULT_CLASSIFICATION, canonical_json_bytes, logical_hash)


@dataclass(frozen=True)
class EventEnvelope:
    event_id: str
    event_type: EventType
    event_time: int
    available_time: int
    sequence: int
    symbol: str | None
    venue: str
    source: str
    source_hash: str
    trial_id: str
    correlation_id: str
    causation_id: str | None
    schema_version: str
    payload: Mapping[str, Any]
    previous_hash: str | None
    record_hash: str
    classification: str = RESULT_CLASSIFICATION

    @classmethod
    def build(cls, *, event_type: EventType, event_time: int, available_time: int,
              sequence: int, symbol: str | None, venue: str, source: str,
              source_hash: str, trial_id: str, correlation_id: str,
              causation_id: str | None, payload: Mapping[str, Any],
              previous_hash: str | None) -> "EventEnvelope":
        if available_time > event_time:
            raise InvariantBreach("event cannot execute before available_time")
        hash_body = {
            "event_type": event_type.value, "event_time": event_time,
            "available_time": available_time, "sequence": sequence,
            "symbol": symbol, "venue": venue, "source": source,
            "source_hash": source_hash, "trial_id": trial_id,
            "correlation_id": correlation_id, "causation_id": causation_id,
            "schema_version": "g4.event.v1", "payload": payload,
            "previous_hash": previous_hash, "classification": RESULT_CLASSIFICATION,
        }
        event_id = logical_hash({"identity": hash_body})
        record_hash = logical_hash({"event_id": event_id, **hash_body})
        return cls(
            event_id=event_id, event_type=event_type, event_time=event_time,
            available_time=available_time, sequence=sequence, symbol=symbol,
            venue=venue, source=source, source_hash=source_hash,
            trial_id=trial_id, correlation_id=correlation_id,
            causation_id=causation_id, schema_version="g4.event.v1",
            payload=payload, previous_hash=previous_hash,
            record_hash=record_hash, classification=RESULT_CLASSIFICATION,
        )

    @property
    def sort_key(self) -> tuple[int, int, int, str]:
        return (self.event_time, EVENT_PRIORITY[self.event_type], self.sequence, self.event_id)


class EventLog:
    def __init__(self, clock: SimulationClock) -> None:
        self.clock = clock
        self._events: list[EventEnvelope] = []
        self._ids: set[str] = set()

    @property
    def events(self) -> tuple[EventEnvelope, ...]:
        return tuple(self._events)

    def append(self, event: EventEnvelope) -> None:
        self.clock.assert_available(event.available_time)
        if event.event_time > self.clock.now:
            raise InvariantBreach("event_time is ahead of simulation clock")
        if event.event_id in self._ids:
            raise InvariantBreach("duplicate event")
        previous = self._events[-1] if self._events else None
        if previous is not None:
            if event.sort_key <= previous.sort_key:
                raise InvariantBreach("event out of causal order")
            if event.previous_hash != previous.record_hash:
                raise InvariantBreach("event hash chain mismatch")
        elif event.previous_hash is not None:
            raise InvariantBreach("genesis event must not have previous_hash")
        expected = EventEnvelope.build(
            event_type=event.event_type, event_time=event.event_time,
            available_time=event.available_time, sequence=event.sequence,
            symbol=event.symbol, venue=event.venue, source=event.source,
            source_hash=event.source_hash, trial_id=event.trial_id,
            correlation_id=event.correlation_id, causation_id=event.causation_id,
            payload=event.payload, previous_hash=event.previous_hash,
        )
        if expected.event_id != event.event_id or expected.record_hash != event.record_hash:
            raise InvariantBreach("event record hash mismatch")
        self._events.append(event)
        self._ids.add(event.event_id)

    def build_and_append(self, **kwargs: Any) -> EventEnvelope:
        kwargs["previous_hash"] = self._events[-1].record_hash if self._events else None
        event = EventEnvelope.build(**kwargs)
        self.append(event)
        return event

    def verify(self) -> None:
        previous: str | None = None
        last_key: tuple[int, int, int, str] | None = None
        seen: set[str] = set()
        for event in self._events:
            if event.event_id in seen or event.previous_hash != previous:
                raise InvariantBreach("event log duplicate or broken chain")
            expected = EventEnvelope.build(
                event_type=event.event_type, event_time=event.event_time,
                available_time=event.available_time, sequence=event.sequence,
                symbol=event.symbol, venue=event.venue, source=event.source,
                source_hash=event.source_hash, trial_id=event.trial_id,
                correlation_id=event.correlation_id, causation_id=event.causation_id,
                payload=event.payload, previous_hash=event.previous_hash,
            )
            if expected.record_hash != event.record_hash:
                raise InvariantBreach("event log edited")
            if last_key is not None and event.sort_key <= last_key:
                raise InvariantBreach("event log order changed")
            seen.add(event.event_id)
            previous, last_key = event.record_hash, event.sort_key

    def logical_hash(self) -> str:
        self.verify()
        return logical_hash(self._events)
