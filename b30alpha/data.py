"""Read-only causal access to the official event-level panel and the long-history panel.

B30 owns no acquisition path.  The event layer is the hash-verified B29 five-second
causal panel opened read-only; the long-history layer is the B24/B25 WARMUP+TRAIN
15-minute panel, used only for slow volatility and tail priors and never as a source
of same-day information.
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .contracts import ContractError, load_contract, sha256_file
from .paths import upstream_event_root

BUCKET_MS = 5_000
BUCKETS_PER_DAY = 86_400_000 // BUCKET_MS
DIMENSIONS = ("spot_buy", "spot_sell", "perp_buy", "perp_sell")
METRIC_FIELDS = (
    "open_interest",
    "open_interest_value",
    "toptrader_long_short_notional",
    "toptrader_long_short_accounts",
    "long_short_accounts",
    "taker_long_short_volume",
)


class DataError(RuntimeError):
    """Fail-closed B30 data error."""


@dataclass(frozen=True)
class EventPanel:
    """Complete regular five-second grid, one contiguous block per (day, symbol)."""

    dataset_id: str
    dataset_file_sha256: str
    source_manifest_sha256: str
    days: tuple[str, ...]
    symbols: tuple[str, ...]
    arrays: dict[str, np.ndarray]

    @property
    def groups(self) -> int:
        return len(self.days) * len(self.symbols)

    @property
    def day_code(self) -> np.ndarray:
        return self.arrays["day_code"][:, 0].astype(np.int64)

    @property
    def symbol_code(self) -> np.ndarray:
        return self.arrays["symbol_code"][:, 0].astype(np.int64)

    @property
    def months(self) -> np.ndarray:
        return np.array([self.days[d][:7] for d in self.day_code])

    def day_start_ms(self) -> np.ndarray:
        out = np.empty(self.groups, dtype=np.int64)
        for index, day in enumerate(self.day_code):
            stamp = dt.datetime.fromisoformat(self.days[day]).replace(
                tzinfo=dt.timezone.utc
            )
            out[index] = int(stamp.timestamp() * 1000)
        return out

    def field(self, name: str) -> np.ndarray:
        return self.arrays[name]


def load_event_panel(*, verify: bool = True) -> EventPanel:
    contract = load_contract()
    declared = contract["upstream_event_dataset"]
    root = upstream_event_root()
    manifest = json.loads((root / "dataset_manifest.json").read_text(encoding="utf-8"))
    if manifest["dataset_id"] != declared["dataset_id"]:
        raise DataError(
            f"event dataset identity mismatch: {manifest['dataset_id']} "
            f"!= {declared['dataset_id']}"
        )
    if manifest["dataset_file_sha256"] != declared["dataset_file_sha256"]:
        raise DataError("event dataset file hash differs from the B30 contract")
    if manifest["source_manifest_sha256"] != declared["source_manifest_sha256"]:
        raise DataError("event source manifest hash differs from the B30 contract")
    if manifest["bucket_ms"] != declared["bucket_ms"]:
        raise DataError("event clock resolution changed")
    if not manifest.get("decision_clock_causal"):
        raise DataError("upstream event panel does not declare a causal decision clock")
    days = tuple(manifest["days"])
    symbols = tuple(manifest["symbols"])
    if list(symbols) != declared["symbols"]:
        raise DataError("event panel universe changed")
    if len(days) != declared["complete_utc_days"]:
        raise DataError("event panel day count changed")
    arrays_path = Path(manifest["dataset_file"])
    if not arrays_path.is_file():
        arrays_path = root / Path(manifest["dataset_file"]).name
    if not arrays_path.is_file():
        raise DataError(f"event array file is missing: {manifest['dataset_file']}")
    if verify and sha256_file(arrays_path) != manifest["dataset_file_sha256"]:
        raise DataError("event array file hash mismatch")
    groups = len(days) * len(symbols)
    with np.load(arrays_path, allow_pickle=False) as loaded:
        raw = {name: loaded[name] for name in loaded.files}
    if len(raw["day_code"]) != groups * BUCKETS_PER_DAY:
        raise DataError("event panel row count mismatch")
    arrays: dict[str, np.ndarray] = {}
    for name, value in raw.items():
        trailing = value.shape[1:] if value.ndim > 1 else ()
        arrays[name] = value.reshape((groups, BUCKETS_PER_DAY) + trailing)
    _assert_causal_blocks(arrays, days, symbols)
    return EventPanel(
        dataset_id=manifest["dataset_id"],
        dataset_file_sha256=manifest["dataset_file_sha256"],
        source_manifest_sha256=manifest["source_manifest_sha256"],
        days=days,
        symbols=symbols,
        arrays=arrays,
    )


def _assert_causal_blocks(
    arrays: dict[str, np.ndarray], days: tuple[str, ...], symbols: tuple[str, ...]
) -> None:
    """Each block must be exactly one (day, symbol) and carry usable prices."""
    day_code, symbol_code = arrays["day_code"], arrays["symbol_code"]
    if (day_code != day_code[:, :1]).any() or (symbol_code != symbol_code[:, :1]).any():
        raise DataError("event panel blocks mix days or symbols")
    keys = list(zip(day_code[:, 0].tolist(), symbol_code[:, 0].tolist()))
    if len(set(keys)) != len(keys):
        raise DataError("duplicate (day, symbol) blocks in the event panel")
    if set(day_code[:, 0].tolist()) != set(range(len(days))):
        raise DataError("event panel does not cover every declared day")
    if set(symbol_code[:, 0].tolist()) != set(range(len(symbols))):
        raise DataError("event panel does not cover every declared symbol")
    price = arrays["price"]
    warm = load_contract()["decision_clock"]["within_day_warmup_buckets"]
    if not np.isfinite(price[:, warm:, :]).all():
        raise DataError("non-finite prices inside the decision region")
    if (price[:, warm:, :] <= 0).any():
        raise DataError("non-positive prices inside the decision region")


def event_quality(panel: EventPanel) -> dict:
    """Embedded data truths: staleness, coverage, collisions and publication gaps."""
    contract = load_contract()
    warm = contract["decision_clock"]["within_day_warmup_buckets"]
    age = panel.field("age_ms")[:, warm:, :]
    counts = panel.field("counts")
    price = panel.field("price")
    perp_zero = (counts[:, warm:, 2] + counts[:, warm:, 3]) == 0
    spot_zero = (counts[:, warm:, 0] + counts[:, warm:, 1]) == 0
    metrics = panel.field("metrics")
    by_symbol = {}
    for index, symbol in enumerate(panel.symbols):
        mask = panel.symbol_code == index
        by_symbol[symbol] = {
            "days": int(mask.sum()),
            "perp_events": int(counts[mask][:, :, 2:].sum()),
            "spot_events": int(counts[mask][:, :, :2].sum()),
            "median_perp_event_age_ms": float(np.median(age[mask][:, :, 1])),
            "p99_perp_event_age_ms": float(np.percentile(age[mask][:, :, 1], 99)),
            "empty_perp_bucket_share": float(perp_zero[mask].mean()),
            "empty_spot_bucket_share": float(spot_zero[mask].mean()),
        }
    return {
        "dataset_id": panel.dataset_id,
        "groups": panel.groups,
        "buckets_per_day": BUCKETS_PER_DAY,
        "decision_region_finite_prices": bool(
            np.isfinite(price[:, warm:, :]).all()
        ),
        "stale_perp_bucket_share": float(perp_zero.mean()),
        "stale_spot_bucket_share": float(spot_zero.mean()),
        "median_perp_event_age_ms": float(np.median(age[:, :, 1])),
        "p99_perp_event_age_ms": float(np.percentile(age[:, :, 1], 99)),
        "p999_perp_event_age_ms": float(np.percentile(age[:, :, 1], 99.9)),
        "max_perp_event_age_ms": int(age[:, :, 1].max()),
        "metrics_observed_share": float(np.isfinite(metrics[:, warm:, 0]).mean()),
        "funding_observed_share": float(
            np.isfinite(panel.field("funding")[:, warm:]).mean()
        ),
        "historical_receive_time": (
            "UNAVAILABLE_FROM_OFFICIAL_ARCHIVE_NOT_FABRICATED"
        ),
        "exchange_timestamp_resolution": {
            "spot": "microsecond",
            "futures": "millisecond",
        },
        "by_symbol": by_symbol,
    }


def load_long_history_priors() -> dict:
    """Slow volatility, tail and regime priors from the authorised WARMUP+TRAIN panel.

    The panel is only summarised into scale-free constants; no same-day, VALIDATION,
    TEST or OOS information can reach the event layer through this route.
    """
    try:
        from b25engine.data import load_research_panel
    except Exception as error:  # pragma: no cover - optional upstream
        return {"available": False, "reason": f"{type(error).__name__}: {error}"}
    try:
        panel = load_research_panel(verify_hashes=False)
    except Exception as error:
        return {"available": False, "reason": f"{type(error).__name__}: {error}"}
    if panel.split != "WARMUP+TRAIN":
        raise ContractError(f"B30 received unauthorised split {panel.split}")
    symbols = [s for s in load_contract()["upstream_event_dataset"]["symbols"]
               if s in panel.symbols]
    if not symbols:
        return {"available": False, "reason": "declared symbols absent from the panel"}
    columns = [panel.column_of(symbol) for symbol in symbols]
    close = np.asarray(panel.field("close")[:, columns], dtype=np.float64)
    logp = np.log(np.where(close > 0, close, np.nan))
    r15 = np.diff(logp, axis=0)
    out: dict[str, object] = {
        "available": True,
        "dataset_id": panel.dataset_id,
        "manifest_sha256": panel.manifest_sha256,
        "split": panel.split,
        "bars": int(panel.bars),
        "symbols": symbols,
    }
    per_bucket = []
    for column in range(r15.shape[1]):
        series = r15[:, column]
        series = series[np.isfinite(series)]
        if series.size < 5000:
            continue
        window = 32  # 8 hours of 15-minute bars
        usable = (series.size // window) * window
        block = series[:usable].reshape(-1, window)
        rv = np.sum(block ** 2, axis=1)
        lrv = np.log(np.maximum(rv, 1e-16))
        lag = np.corrcoef(lrv[:-1], lrv[1:])[0, 1]
        per_bucket.append(
            {
                "symbol": symbols[column],
                "log_variance_ar1": float(lag),
                "log_variance_sd": float(lrv.std(ddof=1)),
                "abs_return_kurtosis": float(
                    np.mean((series / series.std()) ** 4)
                ),
                "tail_quantile_99_over_sd": float(
                    np.quantile(np.abs(series), 0.99) / series.std()
                ),
            }
        )
    out["slow_volatility_priors"] = per_bucket
    if per_bucket:
        out["prior_log_variance_ar1_8h"] = float(
            np.mean([row["log_variance_ar1"] for row in per_bucket])
        )
        out["prior_return_kurtosis_15m"] = float(
            np.mean([row["abs_return_kurtosis"] for row in per_bucket])
        )
    return out
