"""Authorized B28 development data loader.

Only the B24 WARMUP+TRAIN research panel is reachable.  Orthogonal metrics are
the already-normalized public B26 TRAIN files.  No B27.2R outcome or shadow
ledger is read here.
"""
from __future__ import annotations

import gzip
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from b25engine.data import load_research_panel

from .contracts import ACTIVE_SYMBOLS, B26_ORTHOGONAL_ROOT

ORTHOGONAL_FIELDS = (
    "sum_open_interest",
    "sum_open_interest_value",
    "top_account_ratio",
    "top_position_ratio",
    "global_account_ratio",
    "taker_long_short_ratio",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class DevelopmentData:
    dataset_id: str
    manifest_sha256: str
    split: str
    symbols: tuple[str, ...]
    opens: np.ndarray
    fields: dict[str, np.ndarray]
    active: np.ndarray
    orthogonal: dict[str, np.ndarray]
    provenance: dict

    @property
    def bars(self) -> int:
        return int(self.opens.size)


def _load_orthogonal(
    opens: np.ndarray, symbols: tuple[str, ...]
) -> tuple[dict[str, np.ndarray], list[dict]]:
    arrays = {
        name: np.full((opens.size, len(symbols)), np.nan, dtype=np.float64)
        for name in ORTHOGONAL_FIELDS
    }
    lookup = {int(timestamp): index for index, timestamp in enumerate(opens)}
    inventory: list[dict] = []
    for column, symbol in enumerate(symbols):
        path = (
            B26_ORTHOGONAL_ROOT
            / "futures_um_metrics"
            / f"{symbol}_15m.jsonl.gz"
        )
        if not path.is_file():
            inventory.append(
                {"symbol": symbol, "path": str(path), "present": False}
            )
            continue
        rows = 0
        aligned = 0
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                row = json.loads(line)
                rows += 1
                index = lookup.get(int(row["timestamp_ms"]))
                if index is None:
                    continue
                aligned += 1
                for name in ORTHOGONAL_FIELDS:
                    value = row.get(name)
                    if value is not None:
                        arrays[name][index, column] = float(value)
        inventory.append(
            {
                "symbol": symbol,
                "path": str(path),
                "present": True,
                "sha256": sha256_file(path),
                "rows": rows,
                "aligned_rows": aligned,
            }
        )
    return arrays, inventory


def load_development_data(*, verify_hashes: bool = True) -> DevelopmentData:
    panel = load_research_panel(verify_hashes=verify_hashes)
    if panel.split != "WARMUP+TRAIN":
        raise RuntimeError(f"B28 received unauthorized split {panel.split}")
    columns = tuple(panel.column_of(symbol) for symbol in ACTIVE_SYMBOLS)
    fields = {
        name: np.asarray(panel.field(name)[:, columns], dtype=np.float64)
        for name in panel.arrays
    }
    active = np.asarray(panel.universe_mask()[:, columns], dtype=bool)
    orthogonal, orthogonal_inventory = _load_orthogonal(
        panel.opens, ACTIVE_SYMBOLS
    )
    return DevelopmentData(
        dataset_id=panel.dataset_id,
        manifest_sha256=panel.manifest_sha256,
        split=panel.split,
        symbols=ACTIVE_SYMBOLS,
        opens=np.asarray(panel.opens, dtype=np.int64),
        fields=fields,
        active=active,
        orthogonal=orthogonal,
        provenance={
            "upstream": "B24 hash-verified public WARMUP+TRAIN panel",
            "orthogonal": (
                "B26 official public futures UM metrics normalized causally "
                "to 15 minutes"
            ),
            "orthogonal_inventory": orthogonal_inventory,
            "b27_prospective_outcomes_read": False,
            "sealed_splits_opened": [],
        },
    )
