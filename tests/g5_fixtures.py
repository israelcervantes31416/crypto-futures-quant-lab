"""Fixtures sintéticos deterministas para la suite G5 (sin mercado real).

Todos los valores son artificiales y redondos; ningún caso descarga red ni lee
`data/` real salvo los tests de integración de solo-timestamps explícitamente
marcados. Los builders de archivos replican la forma normalizada G3 usando el
propio canónico de g3data (hash lógico y byte hash reales).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import json
from decimal import Decimal

from g3data.canonical import normalized_logical_hash, write_canonical_jsonl
from g4sim.margin import MaintenanceTier
from g4sim.types import InstrumentSpec

from g5eval.band import (CostCalibrationSet, FeeCalibration, Provenance,
                         ShortfallCalibration)
from g5eval.dataio import Bar, FundingRow
from g5eval.engineadapter import SymbolMarket

HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
BAR_MS = 4 * HOUR_MS
T0 = 1_599_955_200_000            # 2020-09-13T00:00:00Z, alineado a día y 4h
LATENCY = 120_000

PROV = Provenance(source_url="synthetic://fixture", as_of_utc="2020-09-01T00:00:00Z",
                  observed_at_utc="2020-09-01T00:00:00Z",
                  sha256="f" * 64, venue="synthetic", detail="fixture")


def bar(symbol: str, index: int, close: Decimal, *, interval: str = "4h",
        start: int = T0, quote_volume: Decimal = Decimal(1000)) -> Bar:
    step = BAR_MS if interval == "4h" else DAY_MS
    t_start = start + index * step
    return Bar(symbol=symbol, interval=interval, interval_start=t_start,
               interval_end=t_start + step, event_time=t_start + step,
               available_time=t_start + step + LATENCY,
               open=close, high=close, low=close, close=close,
               base_volume=Decimal(10), quote_volume=quote_volume,
               record_id=f"{symbol}.{interval}.{t_start}")


def bars_path(symbol: str, closes: list[Decimal], *, interval: str = "4h",
              start: int = T0) -> tuple[Bar, ...]:
    return tuple(bar(symbol, i, c, interval=interval, start=start)
                 for i, c in enumerate(closes))


def flat_then_trend(n: int, *, flat: int, level: str = "100",
                    drift: str = "1.001") -> list[Decimal]:
    """`flat` barras constantes y después deriva geométrica determinista."""
    closes: list[Decimal] = []
    price = Decimal(level)
    growth = Decimal(drift)
    for i in range(n):
        if i >= flat:
            price = price * growth
        closes.append(price)
    return closes


def wobble(n: int, *, level: str = "100", amplitude: str = "0.02") -> list[Decimal]:
    """Serie con variación alternante (sigma válida) y r90 ~ 0."""
    base = Decimal(level)
    amp = Decimal(amplitude)
    return [base + (amp if i % 2 else -amp) for i in range(n)]


def daily_from_4h(symbol: str, n_days: int, *, level: str = "100",
                  start: int = T0, quote_volume: Decimal = Decimal(50000)) -> tuple[Bar, ...]:
    return tuple(bar(symbol, j, Decimal(level), interval="1d", start=start,
                     quote_volume=quote_volume) for j in range(n_days))


def spec(symbol: str) -> InstrumentSpec:
    return InstrumentSpec(symbol=symbol, venue="synthetic",
                          tick_size=Decimal("0.1"), step_size=Decimal("0.001"),
                          min_qty=Decimal("0.001"), max_qty=Decimal("1000000"),
                          min_notional=Decimal("10"),
                          contract_multiplier=Decimal(1), valid_from=0,
                          valid_to=None, available_time=0, source_hash="fx-spec")


def tier() -> MaintenanceTier:
    return MaintenanceTier(tier_id="fx-tier", notional_floor=Decimal(0),
                           notional_cap=None, maintenance_rate=Decimal("0.004"),
                           maintenance_amount=Decimal(0), valid_from=0,
                           available_time=0, source_hash="fx-tier")


def calibrations(symbols=("BTCUSDT", "ETHUSDT"), *, fee="0.0005", p50="0.0001",
                 p90="0.0003", worst="0.001", window=(T0, T0 + DAY_MS),
                 point_in_time=True) -> CostCalibrationSet:
    fees = {s: FeeCalibration(taker_rate=Decimal(fee), provenance=PROV,
                              point_in_time=point_in_time,
                              label=None if point_in_time
                              else "CONSERVATIVE_FEE_BACKFILL")
            for s in symbols}
    shortfalls = {s: ShortfallCalibration(
        symbol=s, p50=Decimal(p50), p90=Decimal(p90), worst=Decimal(worst),
        sample_window_start_ms=window[0], sample_window_end_ms=window[1],
        buckets_covered=(0, 1, 2, 3, 4, 5), provenance=PROV) for s in symbols}
    return CostCalibrationSet(fees=fees, shortfalls=shortfalls)


def market(symbol: str, closes: list[Decimal], *, funding: tuple[FundingRow, ...] = (),
           n_days: int = 130, eligible_flags=(True, True, True)) -> SymbolMarket:
    spec_pit, fee_ok, funding_ok = eligible_flags
    return SymbolMarket(
        symbol=symbol, bars_4h=bars_path(symbol, closes),
        daily_bars=daily_from_4h(symbol, n_days), funding=funding,
        spec=spec(symbol), tier=tier(), spec_known_pit=spec_pit,
        fee_provenance_ok=fee_ok, funding_provenance_ok=funding_ok)


def funding_row(symbol: str, funding_time: int, rate: str,
                mark: str | None = "100") -> FundingRow:
    return FundingRow(symbol=symbol, funding_time=funding_time,
                      available_time=funding_time, funding_rate=Decimal(rate),
                      mark_price=None if mark is None else Decimal(mark),
                      record_id=f"fund.{symbol}.{funding_time}")


# ---- builders de archivos con forma normalizada G3 --------------------------

def bar_record(symbol: str, index: int, close: str, *, interval: str = "4h",
               start: int = T0, venue: str = "binance_usdm") -> dict:
    step = BAR_MS if interval == "4h" else DAY_MS
    t_start = start + index * step
    return {
        "venue": venue, "product_type": "perpetual_linear",
        "instrument_id": f"{venue}:{symbol}:perp", "symbol": symbol,
        "interval": interval, "interval_start": t_start,
        "interval_end": t_start + step, "event_time": t_start + step,
        "available_time": t_start + step + LATENCY,
        "source_close_time": t_start + step - 1,
        "open": close, "high": close, "low": close, "close": close,
        "base_volume": "10", "quote_volume": "1000", "trade_count": 5,
        "source_snapshot_id": "fx-snap", "source_version": "fixture://bars",
        "ingested_at": T0 + 400 * DAY_MS, "schema_version": "bars.v1",
        "record_id": f"{symbol}.{interval}.{t_start}",
    }


def write_artifact(data_root: Path, *, venue: str, dataset: str, symbol: str,
                   leaf: str, records: list[dict]) -> dict:
    directory = data_root / "normalized" / venue / dataset / symbol
    path = directory / f"{symbol}.{leaf}.{dataset}.jsonl"
    byte_hash = write_canonical_jsonl(path, records)
    manifest = {
        "schema": "g3.normalized_manifest.v1",
        "artifact_byte_hash": byte_hash,
        "normalized_logical_hash": normalized_logical_hash(records),
        "record_count": len(records),
        "venue": venue, "dataset": dataset, "symbol": symbol,
    }
    (directory / f"{symbol}.{leaf}.{dataset}.manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=1) + "\n", encoding="ascii")
    return manifest
