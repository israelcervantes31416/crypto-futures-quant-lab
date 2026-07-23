"""Dataset B10: panel 15m multi-activo, manifest con SHA-256 y splits sellados.

Construcción una sola vez (fail-closed, sin reconstrucción silenciosa); los
splits VALIDATION/TEST quedan en ``sealed/`` con hash y el loader de
investigación se niega estructuralmente a abrirlos.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from b10alpha import download as dl
from b10alpha import universe as uv

DAY_MS = 86_400_000
M15_MS = 900_000
PANEL_FIELDS = ("open", "high", "low", "close", "volume", "quote", "count",
                "taker_buy_base", "taker_buy_quote", "mark_close", "index_close",
                "premium_close", "funding_applied", "adv_usd")


class B10DatasetError(RuntimeError):
    pass


class SealedSplitAccessError(B10DatasetError):
    """Intento de abrir VALIDATION/TEST sellados desde código de investigación."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def grid(config) -> np.ndarray:
    start = dl.PANEL_15M_START_MS
    end = config["window"]["economic_end_ms_exclusive"]
    return np.arange(start, end, M15_MS, dtype=np.int64)


def _load_series_pages(root: Path, series: str, symbol: str) -> list:
    base = root / "raw" / series / symbol
    rows: list = []
    if not base.is_dir():
        return rows
    for page in sorted(base.glob("*.json"), key=lambda p: int(p.stem)):
        rows.extend(json.loads(page.read_text(encoding="utf-8")))
    return rows


def _fill(grid_opens: np.ndarray, rows: list, col: int) -> np.ndarray:
    out = np.full(grid_opens.size, np.nan)
    if not rows:
        return out
    start = int(grid_opens[0])
    for r in rows:
        idx = (int(r[0]) - start) // M15_MS
        if 0 <= idx < out.size and (int(r[0]) - start) % M15_MS == 0:
            out[idx] = float(r[col])
    return out


def _funding_per_bar(grid_opens: np.ndarray, events: list) -> np.ndarray:
    """Evento de funding en F se aplica a la posición mantenida durante la barra
    que TERMINA en F (la barra [F-15m, F)). Sólo funding ya liquidado."""
    out = np.zeros(grid_opens.size)
    start = int(grid_opens[0])
    for e in events:
        f = int(e["fundingTime"])
        # normalizar al límite de barra más cercano (los eventos llegan con ms de jitter)
        f = round(f / M15_MS) * M15_MS
        idx = (f - start) // M15_MS - 1
        if 0 <= idx < out.size:
            out[idx] += float(e["fundingRate"])
    return out


def _adv_per_bar(grid_opens: np.ndarray, daily: dict | None, trailing_days: int = 30) -> np.ndarray:
    """ADV causal: mediana trailing (shift 1 día) del quote volume diario."""
    out = np.full(grid_opens.size, np.nan)
    if daily is None:
        return out
    opens_d, quote_d = daily["opens"], daily["quote"]
    day_of_bar = (grid_opens // DAY_MS) * DAY_MS
    unique_days = np.unique(day_of_bar)
    adv_by_day = {}
    for d in unique_days:
        mask = (opens_d < d) & (opens_d >= d - trailing_days * DAY_MS)
        if int(mask.sum()) >= trailing_days // 2:
            adv_by_day[int(d)] = float(np.median(quote_d[mask]))
    for i, d in enumerate(day_of_bar):
        out[i] = adv_by_day.get(int(d), np.nan)
    return out


def build_symbol_panel(root: Path, symbol: str, grid_opens: np.ndarray) -> dict:
    k15 = _load_series_pages(root, "k15", symbol)
    mark = _load_series_pages(root, "mark15", symbol)
    index = _load_series_pages(root, "index15", symbol)
    prem = _load_series_pages(root, "prem15", symbol)
    funding_rows: list = []
    fbase = root / "raw" / "funding" / symbol
    if fbase.is_dir():
        for page in sorted(fbase.glob("*.json"), key=lambda p: int(p.stem)):
            funding_rows.extend(json.loads(page.read_text(encoding="utf-8")))
    daily = uv.load_daily(root, symbol)
    arrays = {
        "open": _fill(grid_opens, k15, 1), "high": _fill(grid_opens, k15, 2),
        "low": _fill(grid_opens, k15, 3), "close": _fill(grid_opens, k15, 4),
        "volume": _fill(grid_opens, k15, 5), "quote": _fill(grid_opens, k15, 7),
        "count": _fill(grid_opens, k15, 8),
        "taker_buy_base": _fill(grid_opens, k15, 9),
        "taker_buy_quote": _fill(grid_opens, k15, 10),
        "mark_close": _fill(grid_opens, mark, 4),
        "index_close": _fill(grid_opens, index, 4),
        "premium_close": _fill(grid_opens, prem, 4),
        "funding_applied": _funding_per_bar(grid_opens, funding_rows),
        "adv_usd": _adv_per_bar(grid_opens, daily),
    }
    return arrays


def _split_ranges(config, grid_opens: np.ndarray) -> dict:
    s = config["splits"]
    train_end = s["train"]["end_ms_exclusive"]
    val_end = s["validation"]["end_ms_exclusive"]
    return {
        "train": grid_opens < train_end,                      # incluye warm-up pre-económico
        "validation": (grid_opens >= train_end) & (grid_opens < val_end),
        "test": grid_opens >= val_end,
    }


def dataset_id(lineage: dict) -> str:
    import b2data.artifacts as art
    return "b10_multiasset_" + hashlib.sha256(art.canonical_json_bytes(lineage)).hexdigest()[:20]


def build_dataset(*, log=print) -> dict:
    config = dl.load_config()
    root = dl.data_root(config)
    journal = dl.PageJournal(root)
    info = dl.snapshot_exchange_info(root, journal)
    candidates = dl.perpetual_candidates(info, config)
    universe = uv.build_monthly_universe(root, candidates, config)
    symbols = uv.union_symbols(universe)
    grid_opens = grid(config)
    splits = _split_ranges(config, grid_opens)
    out_dir = root / "dataset"
    if (out_dir / "manifest.json").is_file():
        raise B10DatasetError("dataset ya existe; reconstrucción silenciosa prohibida")
    (out_dir / "train").mkdir(parents=True, exist_ok=True)
    (out_dir / "sealed").mkdir(parents=True, exist_ok=True)

    artifacts = []
    coverage = {}
    for symbol in symbols:
        arrays = build_symbol_panel(root, symbol, grid_opens)
        close = arrays["close"]
        available = np.isfinite(close)
        coverage[symbol] = {
            "bars_available": int(available.sum()),
            "bars_total": int(grid_opens.size),
            "first_available_ms": int(grid_opens[available][0]) if available.any() else None,
            "missing_in_train": int((~available & splits["train"]).sum()),
            "funding_events": int(np.count_nonzero(arrays["funding_applied"])),
            "premium_coverage": float(np.isfinite(arrays["premium_close"]).mean()),
        }
        for split_name, mask in splits.items():
            sub = {k: v[mask] for k, v in arrays.items()}
            sub["opens"] = grid_opens[mask]
            folder = "train" if split_name == "train" else "sealed"
            name = f"{folder}/{split_name.upper()}_{symbol}.npz"
            target = out_dir / name
            np.savez_compressed(target, **sub)
            artifacts.append({"relative_path": f"dataset/{name}",
                              "sha256": _sha256(target), "bytes": target.stat().st_size,
                              "split": split_name, "symbol": symbol})
        log(f"panel {symbol}: {coverage[symbol]['bars_available']}/{grid_opens.size} barras", flush=True)

    lineage = {
        "system_id": "B10-SYSTEMATIC-MULTIASSET-ALPHA-V1",
        "source": "BINANCE_USDS_M_PUBLIC_FAPI",
        "series": config["data"]["series"],
        "panel_15m_start_ms": int(grid_opens[0]),
        "economic_start_ms": config["window"]["economic_start_ms"],
        "economic_end_ms_exclusive": config["window"]["economic_end_ms_exclusive"],
        "splits": config["splits"],
        "symbols": symbols,
        "universe_monthly": universe,
        "survivorship_bias_fully_eliminated": False,
    }
    ds_id = dataset_id(lineage)
    manifest = {
        "schema": "track-b-b10-dataset-manifest-v1",
        "state": "COMPLETE",
        "dataset_id": ds_id,
        "lineage": lineage,
        "coverage": coverage,
        "sealed_splits": ["VALIDATION", "TEST"],
        "artifacts": sorted(artifacts, key=lambda a: a["relative_path"]),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    (root / "universe_monthly.json").write_text(json.dumps(universe, indent=1), encoding="utf-8")
    log(f"DATASET_COMPLETE {ds_id} symbols={len(symbols)} bars={grid_opens.size}", flush=True)
    return manifest


# --------------------------------------------------------------------------- #
# Loader de investigación: SOLO TRAIN; sellados rechazados estructuralmente
# --------------------------------------------------------------------------- #
def load_manifest(root: Path) -> dict:
    return json.loads((root / "dataset" / "manifest.json").read_text(encoding="utf-8"))


def assert_research_path_allowed(path: Path) -> None:
    parts = {p.lower() for p in Path(path).parts}
    if "sealed" in parts:
        raise SealedSplitAccessError(f"acceso a split sellado prohibido en B10: {path}")
    name = Path(path).name.upper()
    if name.startswith("VALIDATION_") or name.startswith("TEST_"):
        raise SealedSplitAccessError(f"split sellado prohibido: {path}")


def load_train_panel(*, verify_hashes: bool = True) -> dict:
    config = dl.load_config()
    root = dl.data_root(config)
    manifest = load_manifest(root)
    symbols = manifest["lineage"]["symbols"]
    by_symbol = {}
    for symbol in symbols:
        rel = f"dataset/train/TRAIN_{symbol}.npz"
        path = root / rel
        assert_research_path_allowed(path)
        if verify_hashes:
            entry = [a for a in manifest["artifacts"] if a["relative_path"] == rel]
            if len(entry) != 1 or _sha256(path) != entry[0]["sha256"]:
                raise B10DatasetError(f"hash mismatch en {rel}")
        with np.load(path) as z:
            by_symbol[symbol] = {k: z[k] for k in z.files}
    opens = by_symbol[symbols[0]]["opens"]
    for symbol in symbols:
        if not np.array_equal(by_symbol[symbol]["opens"], opens):
            raise B10DatasetError("grid de barras inconsistente entre símbolos")
    universe = {int(k): v for k, v in manifest["lineage"]["universe_monthly"].items()}
    train_universe = {k: v for k, v in universe.items()
                      if k < config["splits"]["train"]["end_ms_exclusive"]}
    return {"config": config, "manifest": manifest, "symbols": symbols,
            "opens": opens, "panel": by_symbol, "universe": train_universe,
            "dataset_id": manifest["dataset_id"]}
