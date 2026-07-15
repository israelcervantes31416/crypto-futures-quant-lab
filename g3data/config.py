"""Configuración versionable sin secretos para corridas G3."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .canonical import sha256_file

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "configs" / "g3" / "g3_acquisition_config.json"

FORBIDDEN_CONFIG_KEYS = ("api_key", "apikey", "secret", "token", "password", "credential", "listen_key")
AUTHORIZED_SYMBOLS = ("BTCUSDT", "ETHUSDT")
AUTHORIZED_INTERVALS = ("4h", "1d")
AUTHORIZED_DATA_ROOT = (REPO_ROOT / "data").resolve()


@dataclass(frozen=True)
class G3Config:
    active_venue: str
    symbols: tuple[str, ...]
    intervals: tuple[str, ...]
    data_root: str
    publication_latency_ms: int
    http_min_interval_ms: int
    http_timeout_s: int
    http_max_retries: int
    max_response_bytes: int
    l1_sample_policy: dict
    config_path: str = ""
    config_hash: str = ""
    raw: dict = field(default_factory=dict, repr=False)

    @property
    def data_root_path(self) -> Path:
        p = Path(self.data_root)
        return (p if p.is_absolute() else REPO_ROOT / p).resolve()


def _walk_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield str(key).lower()
            yield from _walk_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_keys(child)


def load_config(path: Path | None = None) -> G3Config:
    path = path or DEFAULT_CONFIG_PATH
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    for candidate in _walk_keys(data):
        if any(token in candidate for token in FORBIDDEN_CONFIG_KEYS):
            raise ValueError(f"config contains forbidden secret-like key: {candidate}")
    if data.get("active_venue") not in ("binance_usdm", "okx_swap"):
        raise ValueError("active_venue must be binance_usdm or okx_swap")
    cfg = G3Config(
        active_venue=data["active_venue"],
        symbols=tuple(data["symbols"]),
        intervals=tuple(data["intervals"]),
        data_root=data.get("data_root", "data"),
        publication_latency_ms=int(data.get("publication_latency_ms", 120_000)),
        http_min_interval_ms=int(data.get("http_min_interval_ms", 350)),
        http_timeout_s=int(data.get("http_timeout_s", 30)),
        http_max_retries=int(data.get("http_max_retries", 5)),
        max_response_bytes=int(data.get("max_response_bytes", 64 * 1024 * 1024)),
        l1_sample_policy=data.get("l1_sample_policy", {}),
        config_path=str(path),
        config_hash=sha256_file(path),
        raw=data,
    )
    if cfg.symbols != AUTHORIZED_SYMBOLS:
        raise ValueError(f"symbols must remain frozen as {AUTHORIZED_SYMBOLS}")
    if cfg.intervals != AUTHORIZED_INTERVALS:
        raise ValueError(f"intervals must remain frozen as {AUTHORIZED_INTERVALS}")
    if cfg.data_root_path != AUTHORIZED_DATA_ROOT:
        raise ValueError(f"data_root must resolve to authorized root {AUTHORIZED_DATA_ROOT}")
    if cfg.publication_latency_ms < 0:
        raise ValueError("publication_latency_ms must be non-negative")
    if not 0 <= cfg.http_min_interval_ms <= 60_000:
        raise ValueError("http_min_interval_ms outside safe bounds")
    if not 1 <= cfg.http_timeout_s <= 120 or not 1 <= cfg.http_max_retries <= 10:
        raise ValueError("HTTP timeout/retry policy outside safe bounds")
    if not 1 <= cfg.max_response_bytes <= 128 * 1024 * 1024:
        raise ValueError("max_response_bytes outside safe bounds")
    samples = int(cfg.l1_sample_policy.get("book_ticker_samples", 12))
    trades = int(cfg.l1_sample_policy.get("agg_trades_limit", 1000))
    if not 1 <= samples <= 100 or not 1 <= trades <= 1000:
        raise ValueError("L1 sample policy outside strict bounds")
    return cfg
