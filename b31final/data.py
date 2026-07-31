"""Read-only access to the fifteen-minute research panel and the one-minute fill panel.

Two resolutions with two distinct jobs.  The B24 fifteen-minute WARMUP+TRAIN panel supplies
statistical power: forty symbols over five consecutive years at natural day frequency, which
is what every prior economic campaign lacked.  The one-minute panel supplies execution
truth: the first price actually reachable after a decision, the ordering of barrier touches
inside a hold, and a worst-case slippage bound taken from observed highs and lows.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .contracts import ContractError, load_contract, sha256_file
from .paths import panel_root

BAR_MS = 900_000
MINUTE_MS = 60_000
DAY_MS = 86_400_000
BARS_PER_DAY = DAY_MS // BAR_MS


class DataError(RuntimeError):
    """Fail-closed B31 data error."""


@dataclass(frozen=True)
class Screening:
    """The fifteen-minute research panel, one regular grid shared by every symbol."""

    dataset_id: str
    manifest_sha256: str
    symbols: tuple[str, ...]
    opens: np.ndarray
    close: np.ndarray
    open_: np.ndarray
    high: np.ndarray
    low: np.ndarray
    quote_volume: np.ndarray
    tradable: np.ndarray

    @property
    def bars(self) -> int:
        return int(self.opens.size)

    def column(self, symbol: str) -> int:
        return self.symbols.index(symbol)

    def day(self) -> np.ndarray:
        return self.opens // DAY_MS


def load_screening(*, verify_hashes: bool = False) -> Screening:
    """WARMUP+TRAIN only.  The loader itself refuses VALIDATION and TEST."""
    from b25engine.data import load_research_panel

    panel = load_research_panel(verify_hashes=verify_hashes)
    if panel.split != "WARMUP+TRAIN":
        raise ContractError(f"B31 received unauthorised split {panel.split}")
    panel.assert_regular_grid()
    if int(np.diff(panel.opens)[0]) != BAR_MS:
        raise DataError("screening panel is not a fifteen-minute grid")
    return Screening(
        dataset_id=panel.dataset_id,
        manifest_sha256=panel.manifest_sha256,
        symbols=tuple(panel.symbols),
        opens=np.asarray(panel.opens, dtype=np.int64),
        close=np.asarray(panel.field("close"), dtype=np.float64),
        open_=np.asarray(panel.field("open"), dtype=np.float64),
        high=np.asarray(panel.field("high"), dtype=np.float64),
        low=np.asarray(panel.field("low"), dtype=np.float64),
        quote_volume=np.asarray(panel.field("quote_volume"), dtype=np.float64),
        tradable=panel.universe_mask(),
    )


@dataclass(frozen=True)
class Minutes:
    """The one-minute execution panel: what a live bot could actually have traded."""

    dataset_id: str
    panel_file_sha256: str
    symbols: tuple[str, ...]
    opens: np.ndarray
    open_: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray

    def index_of(self, stamp_ms: int) -> int:
        """Row of the minute that starts at ``stamp_ms``; -1 when outside the panel."""
        if stamp_ms < self.opens[0] or stamp_ms > self.opens[-1]:
            return -1
        return int((stamp_ms - int(self.opens[0])) // MINUTE_MS)

    def column(self, symbol: str) -> int:
        return self.symbols.index(symbol)


def load_minutes(*, verify: bool = True) -> Minutes:
    manifest_path = panel_root() / "minute_panel_manifest.json"
    if not manifest_path.is_file():
        raise DataError("minute panel is missing: run acquire-minutes then build-panel")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    array_path = Path(manifest["panel_file"])
    if not array_path.is_file():
        array_path = panel_root() / Path(manifest["panel_file"]).name
    if not array_path.is_file():
        raise DataError(f"minute panel file is missing: {manifest['panel_file']}")
    if verify and sha256_file(array_path) != manifest["panel_file_sha256"]:
        raise DataError("minute panel hash mismatch")
    with np.load(array_path, allow_pickle=False) as loaded:
        arrays = {name: loaded[name] for name in loaded.files}
    opens = arrays["opens"].astype(np.int64)
    if opens.size > 1 and int(np.diff(opens)[0]) != MINUTE_MS:
        raise DataError("minute panel is not a one-minute grid")
    if not np.array_equal(np.diff(opens), np.full(opens.size - 1, MINUTE_MS)):
        raise DataError("minute panel grid is irregular")
    declared = tuple(str(s) for s in arrays["symbols"])
    if list(declared) != load_contract()["universe"]["symbols"]:
        raise DataError("minute panel universe differs from the contract")
    return Minutes(
        dataset_id=manifest["dataset_id"],
        panel_file_sha256=manifest["panel_file_sha256"],
        symbols=declared,
        opens=opens,
        open_=arrays["open"],
        high=arrays["high"],
        low=arrays["low"],
        close=arrays["close"],
    )


def load_funding(symbols: tuple[str, ...]) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Public funding history as (timestamp_ms, rate) per symbol."""
    from .paths import raw_root

    out = {}
    for symbol in symbols:
        path = raw_root() / "funding" / f"{symbol}.json"
        if not path.is_file():
            out[symbol] = (np.zeros(0, dtype=np.int64), np.zeros(0))
            continue
        rows = json.loads(path.read_text(encoding="utf-8"))
        stamps = np.array([int(r["fundingTime"]) for r in rows], dtype=np.int64)
        rates = np.array([float(r["fundingRate"]) for r in rows], dtype=np.float64)
        order = np.argsort(stamps, kind="stable")
        out[symbol] = (stamps[order], rates[order])
    return out


def screening_quality(panel: Screening, contract: dict) -> dict:
    """Embedded data truths for the two symbols the candidate actually trades."""
    columns = [panel.column(s) for s in contract["universe"]["symbols"]]
    close = panel.close[:, columns]
    observed = np.isfinite(close)
    dates = panel.opens.astype("datetime64[ms]")
    out = {
        "dataset_id": panel.dataset_id,
        "bars": panel.bars,
        "symbols_in_panel": len(panel.symbols),
        "first_bar": str(dates[0]),
        "last_bar": str(dates[-1]),
        "resolution_ms": BAR_MS,
        "sealed_splits_opened": [],
        "by_symbol": {},
    }
    for k, symbol in enumerate(contract["universe"]["symbols"]):
        column = columns[k]
        out["by_symbol"][symbol] = {
            "observed_share": float(observed[:, k].mean()),
            "tradable_share": float(panel.tradable[:, column].mean()),
            "median_daily_quote_volume_usdt": float(
                np.nanmedian(
                    np.nansum(
                        panel.quote_volume[:, column][: (panel.bars // BARS_PER_DAY)
                                                       * BARS_PER_DAY]
                        .reshape(-1, BARS_PER_DAY),
                        axis=1,
                    )
                )
            ),
        }
    return out
