"""Configuración versionable sin secretos para corridas G3."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .canonical import sha256_file

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "configs" / "g3" / "g3_acquisition_config.json"

FORBIDDEN_CONFIG_KEYS = ("api_key", "apikey", "secret", "token", "password", "credential", "listen_key")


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
        return p if p.is_absolute() else REPO_ROOT / p


def load_config(path: Path | None = None) -> G3Config:
    path = path or DEFAULT_CONFIG_PATH
    text = path.read_text(encoding="utf-8")
    lowered = text.lower()
    for key in FORBIDDEN_CONFIG_KEYS:
        if f'"{key}"' in lowered:
            raise ValueError(f"config contains forbidden secret-like key: {key}")
    data = json.loads(text)
    if data.get("active_venue") not in ("binance_usdm", "okx_swap"):
        raise ValueError("active_venue must be binance_usdm or okx_swap")
    return G3Config(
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
