"""B25 causal panel loader over the frozen B24 multiyear dataset.

The dataset itself (40 symbols, 5 official feeds, 14,046 hash-verified monthly
archives, WARMUP 2019-09..2019-12, TRAIN 2020..2024, VALIDATION 2025 sealed,
TEST H1-2026 sealed) is *evidence* frozen by B24.  B25 consumes it read-only
with per-artifact hash verification and re-derives everything downstream.

Sealed splits are unreachable from research code: opening VALIDATION or TEST
requires an explicit, on-disk unseal record naming the gate that authorised it.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .clock import M15_MS
from .paths import (
    B25_RESEARCH_ROOT,
    UPSTREAM_DATASET_ROOT,
    UPSTREAM_MANIFEST_PATH,
)

FIELDS = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "trade_count",
    "taker_buy_base",
    "taker_buy_quote",
    "mark_close",
    "index_close",
    "premium_close",
    "funding_applied",
)

RESEARCH_SPLITS = ("WARMUP", "TRAIN")
SEALED_SPLITS = ("VALIDATION", "TEST")

UNSEAL_RECORD_PATH = B25_RESEARCH_ROOT / "protocol/unsealed_splits.json"


class B25DataError(RuntimeError):
    """Dataset integrity or causal-access failure."""


class SealedSplitAccessError(B25DataError):
    """Research code attempted to open a sealed split."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_upstream_manifest() -> dict:
    manifest = json.loads(UPSTREAM_MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest.get("state") != "COMPLETE":
        raise B25DataError("upstream dataset manifest is not COMPLETE")
    if manifest.get("mainnet_authenticated") or manifest.get("real_money"):
        raise B25DataError("upstream dataset claims mainnet or real money")
    if manifest.get("sealed_splits_opened"):
        raise B25DataError(
            "upstream manifest already records an opened sealed split"
        )
    return manifest


def _authorised_sealed_splits() -> frozenset[str]:
    """Sealed splits B25 has been explicitly authorised to open."""
    if not UNSEAL_RECORD_PATH.is_file():
        return frozenset()
    payload = json.loads(UNSEAL_RECORD_PATH.read_text(encoding="utf-8"))
    opened = set()
    for row in payload.get("opened", []):
        name = str(row.get("split", "")).upper()
        if name in SEALED_SPLITS and row.get("gate_passed") and row.get("authorised_by"):
            opened.add(name)
    return frozenset(opened)


def assert_split_accessible(split: str) -> None:
    value = split.upper()
    if value in RESEARCH_SPLITS:
        return
    if value not in SEALED_SPLITS:
        raise B25DataError(f"unknown split: {split}")
    if value not in _authorised_sealed_splits():
        raise SealedSplitAccessError(
            f"B25 split {value} is sealed; a recorded gate pass is required"
        )


@dataclass(frozen=True)
class Panel:
    """A complete regular 15-minute grid; NaN means *never observed*."""

    dataset_id: str
    manifest_sha256: str
    symbols: tuple[str, ...]
    opens: np.ndarray
    arrays: dict[str, np.ndarray]
    universe_monthly: dict[int, tuple[str, ...]]
    split: str

    @property
    def bars(self) -> int:
        return int(self.opens.size)

    def field(self, name: str) -> np.ndarray:
        return self.arrays[name]

    def column_of(self, symbol: str) -> int:
        return self.symbols.index(symbol)

    def assert_regular_grid(self) -> None:
        if self.opens.size < 2:
            raise B25DataError("panel is too short to be a grid")
        steps = np.diff(self.opens)
        if not np.all(steps == M15_MS):
            raise B25DataError("panel timestamps are not a regular 15m grid")

    def universe_mask(self) -> np.ndarray:
        """Point-in-time tradability: monthly selection AND an observed close."""
        mask = np.zeros((self.bars, len(self.symbols)), dtype=bool)
        index_of = {symbol: i for i, symbol in enumerate(self.symbols)}
        months = sorted(self.universe_monthly)
        for i, month in enumerate(months):
            end = months[i + 1] if i + 1 < len(months) else 2**63 - 1
            rows = (self.opens >= month) & (self.opens < end)
            for symbol in self.universe_monthly[month]:
                column = index_of.get(symbol)
                if column is not None:
                    mask[rows, column] = True
        mask &= np.isfinite(self.field("close"))
        return mask


def _load_split(
    split: str, manifest: dict, *, verify_hashes: bool = True
) -> Panel:
    assert_split_accessible(split)
    split = split.upper()
    folder = "research" if split in RESEARCH_SPLITS else "sealed"
    symbols = tuple(manifest["lineage"]["symbols"])
    entries = {row["relative_path"]: row for row in manifest["artifacts"]}
    matrices: dict[str, list[np.ndarray]] = {field: [] for field in FIELDS}
    opens = None
    for symbol in symbols:
        relative = f"dataset/{folder}/{split}_{symbol}.npz"
        path = UPSTREAM_DATASET_ROOT / relative
        if verify_hashes:
            row = entries.get(relative)
            if row is None or sha256_file(path) != row["sha256"]:
                raise B25DataError(f"artifact hash mismatch: {relative}")
        with np.load(path) as data:
            local = data["opens"].copy()
            if opens is None:
                opens = local
            elif not np.array_equal(opens, local):
                raise B25DataError("symbol grids are not identical")
            for field in FIELDS:
                matrices[field].append(data[field].copy())
    arrays = {
        field: np.column_stack(values) for field, values in matrices.items()
    }
    universe_raw = json.loads(
        (UPSTREAM_DATASET_ROOT / "dataset/universe_monthly.json").read_text(
            encoding="utf-8"
        )
    )
    universe = {
        int(month): tuple(names)
        for month, names in universe_raw.items()
        if int(month) <= int(opens[-1])
    }
    return Panel(
        dataset_id=manifest["dataset_id"],
        manifest_sha256=sha256_file(UPSTREAM_MANIFEST_PATH),
        symbols=symbols,
        opens=opens,
        arrays=arrays,
        universe_monthly=universe,
        split=split,
    )


def load_research_panel(*, verify_hashes: bool = True) -> Panel:
    """WARMUP+TRAIN, the only panel research code may see."""
    manifest = load_upstream_manifest()
    warmup = _load_split("WARMUP", manifest, verify_hashes=verify_hashes)
    train = _load_split("TRAIN", manifest, verify_hashes=verify_hashes)
    if warmup.symbols != train.symbols:
        raise B25DataError("warmup/train symbol mismatch")
    arrays = {
        field: np.vstack([warmup.field(field), train.field(field)])
        for field in FIELDS
    }
    panel = Panel(
        dataset_id=train.dataset_id,
        manifest_sha256=train.manifest_sha256,
        symbols=train.symbols,
        opens=np.concatenate([warmup.opens, train.opens]),
        arrays=arrays,
        universe_monthly={
            **warmup.universe_monthly,
            **train.universe_monthly,
        },
        split="WARMUP+TRAIN",
    )
    panel.assert_regular_grid()
    return panel


def load_sealed_panel(split: str, *, verify_hashes: bool = True) -> Panel:
    """VALIDATION or TEST.  Raises unless an unseal record authorises it."""
    manifest = load_upstream_manifest()
    panel = _load_split(split, manifest, verify_hashes=verify_hashes)
    panel.assert_regular_grid()
    return panel
