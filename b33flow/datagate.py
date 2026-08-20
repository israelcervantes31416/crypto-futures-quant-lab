"""B33 verifiable data gate.

The gate answers what information actually exists, with what coverage, and what
can be reconstructed causally.  It probes the public archive for the categories
the mission names, records the ones that do not exist as hard evidence, and
refuses to let a family be designed around a source it has not verified.
"""
from __future__ import annotations

import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .contracts import canonical_json_bytes, load_contract, sha256_file
from .panel import BAR_MS, ALL_FIELDS, build_grid, load_symbol, panel_path
from .paths import data_root, raw_root

LISTING_ENDPOINT = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
TERMS = (
    "Binance public market data archive, https://data.binance.vision — free "
    "public download, no credentials, no authenticated endpoint, no order "
    "transmission."
)

PROBE_TARGETS = {
    "FUTURES_UM_LIQUIDATION_SNAPSHOT": "data/futures/um/daily/liquidationSnapshot/BTCUSDT/",
    "FUTURES_UM_BOOK_TICKER": "data/futures/um/daily/bookTicker/BTCUSDT/",
    "FUTURES_UM_BOOK_DEPTH": "data/futures/um/daily/bookDepth/BTCUSDT/",
    "FUTURES_CM_LIQUIDATION_SNAPSHOT": "data/futures/cm/daily/liquidationSnapshot/BTCUSD_PERP/",
}


class B33DataGateError(RuntimeError):
    pass


def _list_keys(prefix: str, *, limit_pages: int = 200) -> list[str]:
    keys: list[str] = []
    token: str | None = None
    for _ in range(limit_pages):
        params = {"list-type": "2", "prefix": prefix, "max-keys": "1000"}
        if token:
            params["continuation-token"] = token
        url = LISTING_ENDPOINT + "?" + urllib.parse.urlencode(params)
        with urllib.request.urlopen(url, timeout=90) as response:
            body = response.read().decode("utf-8")
        keys.extend(re.findall(r"<Key>([^<]+)</Key>", body))
        match = re.search(r"<NextContinuationToken>([^<]+)</NextContinuationToken>", body)
        if "<IsTruncated>true</IsTruncated>" in body and match:
            token = match.group(1)
            continue
        break
    return keys


def probe_availability() -> dict:
    out: dict[str, dict] = {}
    for name, prefix in PROBE_TARGETS.items():
        try:
            keys = [k for k in _list_keys(prefix) if k.endswith(".zip")]
        except Exception as exc:  # noqa: BLE001
            out[name] = {"status": "PROBE_ERROR", "error": f"{type(exc).__name__}: {exc}"}
            continue
        periods = sorted({m for k in keys for m in re.findall(r"(\d{4}-\d{2}-\d{2})\.zip", k)})
        if not periods:
            out[name] = {
                "status": "NOT_PUBLISHED",
                "prefix": prefix,
                "objects": len(keys),
            }
            continue
        out[name] = {
            "status": "PUBLISHED",
            "prefix": prefix,
            "objects": len(keys),
            "first": periods[0],
            "last": periods[-1],
            "days": len(periods),
        }
    return out


def _runs_of_missing(mask: np.ndarray) -> list[tuple[int, int]]:
    """Return (start_index, length) for each contiguous missing run."""
    if mask.all():
        return []
    missing = ~mask
    idx = np.flatnonzero(missing)
    if idx.size == 0:
        return []
    breaks = np.flatnonzero(np.diff(idx) > 1)
    starts = np.concatenate(([idx[0]], idx[breaks + 1]))
    ends = np.concatenate((idx[breaks], [idx[-1]]))
    return [(int(s), int(e - s + 1)) for s, e in zip(starts, ends)]


def _iso(ms: int) -> str:
    return (
        datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def _archive_inventory(symbol: str, product: str) -> dict:
    directory = raw_root() / product / symbol
    files = sorted(directory.glob("*.zip")) if directory.exists() else []
    return {
        "files": len(files),
        "bytes": int(sum(f.stat().st_size for f in files)),
        "inventory_sha256": sha256_file(files[0]) if len(files) == 1 else None,
    }


def run_data_gate(contract: dict | None = None) -> dict:
    contract = contract or load_contract()
    grid = build_grid(contract)
    root = data_root()
    root.mkdir(parents=True, exist_ok=True)

    availability = probe_availability()
    symbols: dict[str, dict] = {}
    blocking: list[str] = []

    for symbol in contract["universe"]["symbols"]:
        if not panel_path(symbol).exists():
            raise B33DataGateError(f"panel missing for {symbol}; run build-panel first")
        panel = load_symbol(symbol, contract)
        entry: dict[str, object] = {
            "bars": int(grid.size),
            "first_boundary_utc": _iso(int(grid[0])),
            "last_boundary_utc": _iso(int(grid[-1])),
            "resolution_minutes": BAR_MS // 60000,
            "timezone": "UTC",
            "panel_sha256": sha256_file(panel_path(symbol)),
            "archives": {
                product: _archive_inventory(symbol, product)
                for product in contract["products"]
            },
            "fields": {},
        }
        for field in ALL_FIELDS:
            mask = np.isfinite(panel.values[field])
            runs = _runs_of_missing(mask)
            longest = max((length for _, length in runs), default=0)
            entry["fields"][field] = {  # type: ignore[index]
                "coverage": float(mask.mean()),
                "missing_bars": int((~mask).sum()),
                "missing_runs": len(runs),
                "longest_missing_run_bars": longest,
                "first_valid_utc": _iso(int(grid[int(np.argmax(mask))])) if mask.any() else None,
            }
        funding = panel.funding_time
        duplicates = int(funding.size - np.unique(funding).size)
        monotonic = bool(np.all(np.diff(funding) > 0)) if funding.size > 1 else True
        entry["funding"] = {
            "events": int(funding.size),
            "duplicate_timestamps": duplicates,
            "strictly_increasing": monotonic,
            "first_utc": _iso(int(funding[0])) if funding.size else None,
            "last_utc": _iso(int(funding[-1])) if funding.size else None,
            "rate_min": float(np.nanmin(panel.funding_rate)) if funding.size else None,
            "rate_max": float(np.nanmax(panel.funding_rate)) if funding.size else None,
        }
        symbols[symbol] = entry

        close_coverage = entry["fields"]["close"]["coverage"]  # type: ignore[index]
        oi_coverage = entry["fields"]["open_interest"]["coverage"]  # type: ignore[index]
        if close_coverage < 0.98:
            blocking.append(f"{symbol}: price coverage {close_coverage:.4f} below 0.98")
        if oi_coverage < 0.95:
            blocking.append(f"{symbol}: open interest coverage {oi_coverage:.4f} below 0.95")
        if duplicates:
            blocking.append(f"{symbol}: {duplicates} duplicate funding timestamps")
        if not monotonic:
            blocking.append(f"{symbol}: funding timestamps not strictly increasing")

    manifest = {
        "schema": "b33-data-gate-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "provider": "Binance",
        "endpoint": contract["archive_base"],
        "terms_of_use": TERMS,
        "market": contract["market"],
        "spot_used": False,
        "credentials_used": False,
        "orders_transmitted": False,
        "products": contract["products"],
        "universe": contract["universe"],
        "window": {
            "first": contract["panel"]["first"],
            "last_exclusive": contract["panel"]["last_exclusive"],
            "timezone": "UTC",
            "resolution_minutes": contract["panel"]["resolution_minutes"],
        },
        "event_and_availability_timestamps": {
            "klines": "open_time is the event boundary; the bar is only available after close_time",
            "metrics": "create_time is an instantaneous snapshot; features lag it by one full bar",
            "funding": "calc_time is the settlement instant; funding is charged to positions held across it",
            "premium_and_mark": "kline close at the boundary; used only after the boundary closes",
        },
        "alignment_rules": {
            "grid": "left-closed five-minute UTC boundaries",
            "decision_boundary": "a decision at boundary i uses only bars with index <= i",
            "no_forward_fill": True,
            "no_gap_imputation": True,
        },
        "transformations": [
            "parse official CSV inside each verified ZIP",
            "map every row onto the exact five-minute grid index",
            "keep NaN where the archive publishes nothing",
        ],
        "availability_probe": availability,
        "known_limitations": [
            "USD-M liquidation history is not published; forced-flow events are proxied by open interest change and never fabricated.",
            "USD-M best bid/ask is published only for a bounded 2023-2024 window; continuous spread and queue history do not exist for this panel.",
            "No L2 depth deltas are published; queue position is never inferred and maker fills are not modelled.",
            "Open interest is a five-minute net snapshot; it cannot separate one large forced close from many voluntary closes.",
            "The universe conditions on contracts still listed today, which is survivorship conditioning; selection floors are not relaxed to compensate.",
            "The metrics archive starts 2020-09-01 for BTCUSDT and 2021-12-01 for the remaining symbols, which sets the panel start.",
        ],
        "symbols": symbols,
        "blocking_findings": blocking,
        "status": "PASS" if not blocking else "BLOCKED",
    }
    path = root / "data_gate.json"
    path.write_bytes(canonical_json_bytes(manifest))
    return {
        "status": manifest["status"],
        "data_gate": str(path),
        "data_gate_sha256": sha256_file(path),
        "blocking_findings": blocking,
        "availability_probe": availability,
        "coverage": {
            symbol: {
                "close": entry["fields"]["close"]["coverage"],  # type: ignore[index]
                "open_interest": entry["fields"]["open_interest"]["coverage"],  # type: ignore[index]
                "premium": entry["fields"]["premium"]["coverage"],  # type: ignore[index]
                "global_account_ratio": entry["fields"]["global_account_ratio"]["coverage"],  # type: ignore[index]
                "funding_events": entry["funding"]["events"],  # type: ignore[index]
            }
            for symbol, entry in symbols.items()
        },
    }
