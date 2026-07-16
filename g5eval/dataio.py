"""Loader read-only, verificado por hash y confinado por particiones.

Solo lee los artefactos normalizados cerrados de G3 (`data/normalized/`); no
descarga, no rellena huecos, no interpola y rechaza: venue distinto de
`binance_usdm` como input económico, filas posteriores al cutoff, barras
parciales, huecos y artefactos cuyo hash no concilia con su manifest.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from g3data.canonical import normalized_logical_hash

from . import protocol
from .errors import DataIntegrityError
from .partitions import PartitionGuard

INTERVAL_MS = {"4h": protocol.BAR_4H_MS, "1d": protocol.DAY_MS}


@dataclass(frozen=True)
class Bar:
    symbol: str
    interval: str
    interval_start: int
    interval_end: int
    event_time: int
    available_time: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    base_volume: Decimal
    quote_volume: Decimal
    record_id: str


@dataclass(frozen=True)
class FundingRow:
    symbol: str
    funding_time: int
    available_time: int
    funding_rate: Decimal
    mark_price: Decimal | None
    record_id: str


def _read_manifest(artifact_path: Path) -> dict:
    manifest_path = artifact_path.with_name(
        artifact_path.name.replace(".jsonl", ".manifest.json"))
    if not manifest_path.is_file():
        raise DataIntegrityError(f"manifest missing for {artifact_path.name}")
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def _verify_artifact(artifact_path: Path, records: list[dict]) -> dict:
    manifest = _read_manifest(artifact_path)
    raw = artifact_path.read_bytes()
    byte_hash = hashlib.sha256(raw).hexdigest()
    if manifest.get("artifact_byte_hash") != byte_hash:
        raise DataIntegrityError(f"artifact byte hash mismatch: {artifact_path.name}")
    logical = normalized_logical_hash(records)
    if manifest.get("normalized_logical_hash") != logical:
        raise DataIntegrityError(f"artifact logical hash mismatch: {artifact_path.name}")
    if manifest.get("record_count") != len(records):
        raise DataIntegrityError(f"record count mismatch: {artifact_path.name}")
    return manifest


def _load_jsonl(artifact_path: Path) -> list[dict]:
    if not artifact_path.is_file():
        raise DataIntegrityError(f"normalized artifact missing: {artifact_path}")
    records = []
    for line in artifact_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


class G3DataReader:
    """Acceso read-only al dataset cerrado de G3 bajo un PartitionGuard."""

    def __init__(self, data_root: Path, cutoff_ms: int,
                 expected_artifacts: dict[str, dict] | None = None) -> None:
        self.root = data_root
        self.cutoff_ms = cutoff_ms
        self.expected = expected_artifacts or {}

    def _artifact_path(self, dataset: str, symbol: str, interval: str) -> Path:
        leaf = "na" if dataset != "bars" else interval
        return (self.root / "normalized" / protocol.VENUE / dataset / symbol
                / f"{symbol}.{leaf}.{dataset}.jsonl")

    def _check_expected(self, key: str, manifest: dict) -> None:
        pin = self.expected.get(key)
        if pin is None:
            return
        for field in ("normalized_logical_hash", "record_count"):
            if pin.get(field) is not None and manifest.get(field) != pin[field]:
                raise DataIntegrityError(
                    f"{key}: {field} does not match the pinned G3 identity")

    def load_bars(self, guard: PartitionGuard, symbol: str, interval: str,
                  *, purpose: str) -> tuple[Bar, ...]:
        if symbol not in protocol.UNIVERSE:
            raise DataIntegrityError(f"symbol outside frozen universe: {symbol}")
        path = self._artifact_path("bars", symbol, interval)
        records = [r for r in _load_jsonl(path) if r.get("interval") == interval]
        manifest = _verify_artifact_interval(path, interval, records)
        self._check_expected(f"bars.{symbol}.{interval}", manifest)
        step = INTERVAL_MS[interval]
        bars: list[Bar] = []
        previous_end = None
        seen: set[str] = set()
        for rec in records:
            if rec.get("venue") != protocol.VENUE:
                raise DataIntegrityError(
                    f"venue mix rejected in {path.name}: {rec.get('venue')}")
            start, end = int(rec["interval_start"]), int(rec["interval_end"])
            event, available = int(rec["event_time"]), int(rec["available_time"])
            if end - start != step:
                raise DataIntegrityError(f"partial/malformed bar at {start} in {path.name}")
            if event != end or available < event:
                raise DataIntegrityError(f"causality fields invalid at {start}")
            if event > self.cutoff_ms:
                raise DataIntegrityError(
                    f"bar beyond cutoff detected at event_time {event}")
            if previous_end is not None and start != previous_end:
                raise DataIntegrityError(
                    f"gap or disorder at {start} in {path.name}; no ffill allowed")
            if rec["record_id"] in seen:
                raise DataIntegrityError(f"duplicate record_id in {path.name}")
            seen.add(rec["record_id"])
            previous_end = end
            bars.append(Bar(
                symbol=symbol, interval=interval, interval_start=start,
                interval_end=end, event_time=event, available_time=available,
                open=Decimal(rec["open"]), high=Decimal(rec["high"]),
                low=Decimal(rec["low"]), close=Decimal(rec["close"]),
                base_volume=Decimal(rec["base_volume"]),
                quote_volume=Decimal(rec["quote_volume"]),
                record_id=rec["record_id"],
            ))
        if not bars:
            raise DataIntegrityError(f"empty bars artifact: {path.name}")
        for name in guard.allowed:
            guard.authorize(partition=name, dataset=f"bars.{interval}", symbol=symbol,
                            fields=("ohlcv", "timestamps"), purpose=purpose)
        allowed_end = max(guard.partitions[name].end_ms for name in guard.allowed)
        visible = tuple(bar for bar in bars if bar.event_time < allowed_end)
        for bar in visible:
            guard.assert_within_allowed(bar.event_time)
        return visible

    def load_funding(self, guard: PartitionGuard, symbol: str, *, purpose: str
                     ) -> tuple[FundingRow, ...]:
        path = self._artifact_path("funding_settlement", symbol, "na")
        records = _load_jsonl(path)
        manifest = _verify_artifact(path, records)
        self._check_expected(f"funding_settlement.{symbol}", manifest)
        rows: list[FundingRow] = []
        previous = None
        for rec in records:
            if rec.get("venue") != protocol.VENUE:
                raise DataIntegrityError(f"venue mix rejected in {path.name}")
            ftime, available = int(rec["funding_time"]), int(rec["available_time"])
            if available > ftime:
                raise DataIntegrityError("funding available before settlement is invalid")
            if ftime > self.cutoff_ms:
                raise DataIntegrityError("funding beyond cutoff detected")
            if previous is not None and ftime <= previous:
                raise DataIntegrityError("funding disorder/duplicate detected")
            previous = ftime
            mark = rec.get("mark_price")
            rows.append(FundingRow(
                symbol=symbol, funding_time=ftime, available_time=available,
                funding_rate=Decimal(rec["funding_rate"]),
                mark_price=None if mark is None else Decimal(mark),
                record_id=rec["record_id"],
            ))
        for name in guard.allowed:
            guard.authorize(partition=name, dataset="funding_settlement",
                            symbol=symbol, fields=("funding_rate", "timestamps"),
                            purpose=purpose)
        allowed_end = max(guard.partitions[name].end_ms for name in guard.allowed)
        return tuple(row for row in rows if row.funding_time < allowed_end)

    def timestamp_index(self, symbol: str, interval: str) -> tuple[tuple[int, str], ...]:
        """(event_time, record_id) por barra — sin exponer precios (split)."""
        path = self._artifact_path("bars", symbol, interval)
        records = [r for r in _load_jsonl(path) if r.get("interval") == interval]
        _verify_artifact_interval(path, interval, records)
        return tuple((int(r["event_time"]), str(r["record_id"])) for r in records)


def _verify_artifact_interval(path: Path, interval: str, filtered: list[dict]) -> dict:
    """Verifica el artefacto completo (todas las filas) y devuelve su manifest.

    Los artefactos de barras G3 son un archivo por (símbolo, intervalo); el
    filtrado por intervalo debe ser la identidad. Cualquier discrepancia entre
    filas totales y filtradas es mezcla de intervalos y falla cerrado.
    """
    records = _load_jsonl(path)
    if len(records) != len(filtered):
        raise DataIntegrityError(f"interval mix inside artifact {path.name}")
    return _verify_artifact(path, records)
