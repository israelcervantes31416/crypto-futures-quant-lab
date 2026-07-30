"""Frozen contracts for B27: data, events, features and sealed partitions.

The preregistration JSON is the single source of frozen numbers.  Nothing in this
package may hard-code a threshold that the preregistration also declares: a
divergence between code and freeze is a bug, and ``verify_against_freeze`` exists
to make it fail loudly.

Timestamp discipline used everywhere in B27:

* ``exchange_time_ms`` is the venue clock and the only clock allowed to decide
  whether an input is inside an observation window;
* ``receive_time_ns`` is the local clock and may only be used for diagnostics,
  staleness of the collection process and publication-delay accounting;
* no input whose ``exchange_time_ms`` exceeds the event boundary may enter a
  feature, and no target may be read before the entry reference.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PREREGISTRATION_PATH = (
    REPO_ROOT / "docs/gates/b27/B27_PROSPECTIVE_PREREGISTRATION_2026-07-29.json"
)
#: SHA-256 of the frozen preregistration, pinned so a silent edit fails tests.
PREREGISTRATION_SHA256 = (
    "89f72e2a807df1362254e399692ce2b8e25e99256c7641b2012b3a98df47545c"
)

#: Row schema the B26 public collector writes into its gzip JSONL segments.
COLLECTOR_ROW_SCHEMA = "b26-shadow-event-v1"
#: Streams B27 requires, mapped to the collector event type that carries them.
REQUIRED_STREAMS = {
    "aggTrade": "aggTrade",
    "bookTicker": "bookTicker",
    "depth": "depthUpdate",
}
#: Streams B27 can use when present but must record as missing when absent.
OPTIONAL_STREAMS = {
    "forceOrder": "forceOrder",
    "markPrice": "markPriceUpdate",
    "openInterest": "openInterest",
    "premiumIndex": "premiumIndexRest",
}
#: Maximum age, in milliseconds, of the newest input of each kind at a boundary.
STALENESS_LIMITS_MS = {
    "bookTicker": 2_000,
    "depthUpdate": 2_000,
    "openInterest": 900_000,
    "premiumIndexRest": 900_000,
}
QUARTER_HOUR_SECONDS = 900
DAY_SECONDS = 86_400


class B27ContractError(RuntimeError):
    """A contract was violated by data, configuration or code."""


class B27SealedPartitionError(RuntimeError):
    """Something tried to read the untouched prospective confirmation interval."""


def _parse_utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def load_preregistration(path: Path | None = None) -> dict:
    """Load the freeze and refuse to run against an unpinned edit."""
    target = Path(path) if path is not None else PREREGISTRATION_PATH
    raw = target.read_bytes()
    digest = sha256_bytes(raw)
    payload = json.loads(raw.decode("utf-8"))
    if path is None and digest != PREREGISTRATION_SHA256:
        raise B27ContractError(
            f"preregistration digest {digest} does not match the pinned "
            f"{PREREGISTRATION_SHA256}"
        )
    payload["_sha256"] = digest
    return payload


@dataclass(frozen=True)
class ProspectiveWindows:
    """The three prospective intervals, in exchange-clock UTC."""

    collection_start: datetime
    development_start: datetime
    development_end: datetime
    confirmation_start: datetime
    confirmation_end: datetime
    embargo_hours: int

    def partition_of(self, moment: datetime) -> str:
        if moment < self.collection_start:
            return "PRE_COLLECTION"
        if moment < self.development_end:
            return "DEVELOPMENT"
        if moment < self.confirmation_start:
            return "EMBARGO"
        if moment < self.confirmation_end:
            return "CONFIRMATION_SEALED"
        return "POST_CONFIRMATION"

    def assert_readable(self, moment: datetime) -> None:
        """Fail closed on the sealed partition; there is no unseal record."""
        if self.partition_of(moment) == "CONFIRMATION_SEALED":
            raise B27SealedPartitionError(
                f"{moment.isoformat()} falls inside the sealed prospective "
                "confirmation interval; B27 is not authorized to read it"
            )


@dataclass(frozen=True)
class DecisionContract:
    """Frozen decision semantics."""

    variants: tuple[tuple[str, float, str], ...]
    primary_variant_id: str
    max_relative_spread: float
    min_trade_coverage: float
    warmup_minimum_events: int
    publication_delay_ms: int
    observation_window_seconds: int
    primary_horizon_seconds: int
    diagnostic_horizons_seconds: tuple[int, ...]
    forced_flat_second_of_day: int
    notional_usdt: float
    taker_fee_per_side: float
    slippage_bps_per_side: float
    impact_bps_per_side: float

    def threshold_for(self, variant_id: str) -> float:
        for identifier, threshold, _role in self.variants:
            if identifier == variant_id:
                return threshold
        raise B27ContractError(f"unknown variant: {variant_id}")


@dataclass(frozen=True)
class Contracts:
    """Everything frozen, in one object, derived from the preregistration."""

    preregistration_sha256: str
    symbols: tuple[str, ...]
    windows: ProspectiveWindows
    decision: DecisionContract
    required_features: tuple[str, ...]
    optional_features: tuple[str, ...]


def build_contracts(payload: dict | None = None) -> Contracts:
    freeze = payload if payload is not None else load_preregistration()
    partitions = freeze["prospective_partitions"]
    development = partitions["development_interval"]
    confirmation = partitions["confirmation_interval"]
    events = freeze["event_definition"]
    targets = freeze["targets"]
    costs = freeze["execution_and_costs"]
    decision = freeze["decision_semantics"]
    family = freeze["statistics"]["multiplicity_family"]
    windows = ProspectiveWindows(
        collection_start=_parse_utc(partitions["prospective_collection_start_utc"]),
        development_start=_parse_utc(development["start_utc"]),
        development_end=_parse_utc(development["end_utc"]),
        confirmation_start=_parse_utc(confirmation["start_utc"]),
        confirmation_end=_parse_utc(confirmation["end_utc"]),
        embargo_hours=int(partitions["embargo_after_development_hours"]),
    )
    variants = tuple(
        (item["variant_id"], float(item["threshold"]), item["role"])
        for item in family["variants"]
    )
    primary = [item[0] for item in variants if item[2] == "PRIMARY"]
    if len(primary) != 1:
        raise B27ContractError("the freeze must declare exactly one PRIMARY variant")
    thresholds = freeze["universe"]["eligibility_thresholds"]
    contract = DecisionContract(
        variants=variants,
        primary_variant_id=primary[0],
        max_relative_spread=float(thresholds["max_relative_spread"]),
        min_trade_coverage=float(thresholds["min_trade_coverage_fraction"]),
        warmup_minimum_events=int(freeze["normalization"]["warmup_minimum_events"]),
        publication_delay_ms=int(events["publication_delay_ms"]),
        observation_window_seconds=int(events["observation_window_seconds"]),
        primary_horizon_seconds=int(targets["primary_horizon_seconds"]),
        diagnostic_horizons_seconds=tuple(
            int(value) for value in targets["diagnostic_horizons_seconds"]
        ),
        forced_flat_second_of_day=int(decision["forced_flat_utc_second_of_day"]),
        notional_usdt=float(costs["notional_per_decision_usdt"]),
        taker_fee_per_side=float(costs["taker_fee_fraction_per_side"]),
        slippage_bps_per_side=float(costs["slippage_add_on_bps_per_side"]),
        impact_bps_per_side=float(costs["impact_proxy_bps_per_side"]),
    )
    required = tuple(
        item["name"] for item in freeze["features"] if item.get("required") is True
    )
    optional = tuple(
        item["name"] for item in freeze["features"] if item.get("required") is not True
    )
    return Contracts(
        preregistration_sha256=freeze["_sha256"],
        symbols=tuple(freeze["universe"]["symbols"]),
        windows=windows,
        decision=contract,
        required_features=required,
        optional_features=optional,
    )


def verify_against_freeze(contracts: Contracts) -> list[str]:
    """Return the list of code/freeze divergences; empty means consistent."""
    problems: list[str] = []
    if contracts.decision.observation_window_seconds % 1 != 0:
        problems.append("observation window must be an integral number of seconds")
    if contracts.decision.primary_horizon_seconds != 14_400:
        problems.append("primary horizon is not the preregistered four hours")
    if contracts.windows.development_end >= contracts.windows.confirmation_start:
        problems.append("development interval overlaps the confirmation interval")
    embargo = (
        contracts.windows.confirmation_start - contracts.windows.development_end
    ).total_seconds() / 3600.0
    if embargo < contracts.windows.embargo_hours:
        problems.append("embargo shorter than the preregistered gap")
    if contracts.windows.collection_start > contracts.windows.development_start:
        problems.append("collection starts after the development interval")
    if set(REQUIRED_STREAMS) & set(OPTIONAL_STREAMS):
        problems.append("a stream cannot be both required and optional")
    return problems


def quarter_hour_boundaries(start: datetime, end: datetime) -> list[datetime]:
    """Every UTC quarter-hour boundary in [start, end], exchange clock."""
    if start.tzinfo is None or end.tzinfo is None:
        raise B27ContractError("boundaries require timezone-aware UTC datetimes")
    first = int(start.timestamp())
    aligned = first + (-first) % QUARTER_HOUR_SECONDS
    last = int(end.timestamp())
    return [
        datetime.fromtimestamp(value, tz=timezone.utc)
        for value in range(aligned, last + 1, QUARTER_HOUR_SECONDS)
    ]


def horizon_fits_in_day(boundary: datetime, horizon_seconds: int, contract: DecisionContract) -> bool:
    """No overnight: the exit reference must precede the forced-flat buffer."""
    second_of_day = boundary.hour * 3600 + boundary.minute * 60 + boundary.second
    return second_of_day + horizon_seconds <= contract.forced_flat_second_of_day
