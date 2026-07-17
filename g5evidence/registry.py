"""Registro de afirmaciones de evidencia (tracked) ligado a snapshots (local).

El archivo docs/evidence/g5_point_in_time/G5_OFFICIAL_SOURCE_REGISTRY.json es
la única fuente de afirmaciones; cada afirmación cita snapshot_ids que deben
existir y verificar en el almacén local. Afirmaciones huérfanas = FAIL.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from .errors import EvidenceError
from .feehistory import FeeClaim, FeeEvidence
from .shortfallmeta import DatasetAvailability
from .specshistory import SpecClaim, SpecsEvidence

REGISTRY_REL = "docs/evidence/g5_point_in_time/G5_OFFICIAL_SOURCE_REGISTRY.json"


@dataclass(frozen=True)
class EvidenceRegistry:
    fee_claims: tuple[FeeClaim, ...]
    spec_claims: tuple[SpecClaim, ...]
    dataset_availability: tuple[DatasetAvailability, ...]
    raw: dict

    @classmethod
    def load(cls, root: Path) -> "EvidenceRegistry":
        path = root / REGISTRY_REL
        if not path.is_file():
            raise EvidenceError(f"evidence registry missing: {REGISTRY_REL}")
        data = json.loads(path.read_text(encoding="utf-8"))
        fee_claims = tuple(FeeClaim(
            claim_id=c["claim_id"], taker_rate=Decimal(c["taker_rate"]),
            basis=c["basis"], valid_from_ms=c.get("valid_from_ms"),
            valid_to_ms=c.get("valid_to_ms"),
            observed_at_utc=c["observed_at_utc"],
            snapshot_ids=tuple(c["snapshot_ids"]), detail=c.get("detail", ""),
        ) for c in data.get("fee_claims", []))
        spec_claims = tuple(SpecClaim(
            claim_id=c["claim_id"], symbol=c["symbol"], field=c["field"],
            value=c["value"], certainty=c["certainty"],
            valid_from_ms=c.get("valid_from_ms"), valid_to_ms=c.get("valid_to_ms"),
            observed_at_utc=c["observed_at_utc"],
            snapshot_ids=tuple(c["snapshot_ids"]), detail=c.get("detail", ""),
        ) for c in data.get("spec_claims", []))
        availability = tuple(DatasetAvailability(
            dataset=d["dataset"], symbol=d["symbol"], cadence=d["cadence"],
            granularity=d["granularity"], fields=tuple(d["fields"]),
            first_available_date=d["first_available_date"],
            first_available_ms=int(d["first_available_ms"]),
            typical_size_bytes=d.get("typical_size_bytes"),
            snapshot_ids=tuple(d["snapshot_ids"]),
            limitations=d.get("limitations", ""),
        ) for d in data.get("dataset_availability", []))
        return cls(fee_claims=fee_claims, spec_claims=spec_claims,
                   dataset_availability=availability, raw=data)

    def bind(self, known_snapshot_ids: set[str]) -> tuple[FeeEvidence, SpecsEvidence]:
        return (FeeEvidence(self.fee_claims, known_snapshot_ids),
                SpecsEvidence(self.spec_claims, known_snapshot_ids))
