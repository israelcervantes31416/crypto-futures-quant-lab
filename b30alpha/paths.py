"""External artifact paths for B30, hard-isolated from B27.2R and read-only on B29."""
from __future__ import annotations

import os
from pathlib import Path

from .contracts import REPO_ROOT

_LAB = Path("TradingData") / "crypto-futures-quant-lab-data" / "track_b"


def _forbidden() -> set[Path]:
    return {
        (Path.home() / _LAB / "b27_shadow").resolve(),
        (Path.home() / _LAB / "b27_shadow_quarantine").resolve(),
        (Path.home() / _LAB / "b26_shadow").resolve(),
        (Path.home() / _LAB / "b29").resolve(),
        REPO_ROOT.resolve(),
    }


def data_root() -> Path:
    """Writable B30 root.  Never inside B27/B29 authoritative state."""
    configured = os.environ.get("B30_DATA_ROOT")
    root = (
        Path(configured).expanduser().resolve()
        if configured
        else (Path.home() / _LAB / "b30").resolve()
    )
    lowered = {part.lower() for part in root.parts}
    if root in _forbidden() or lowered & {"b27_shadow", "b27_shadow_quarantine"}:
        raise RuntimeError(f"unsafe B30 data root: {root}")
    return root


def research_root() -> Path:
    return data_root() / "research"


def shadow_root() -> Path:
    return data_root() / "shadow"


def cache_root() -> Path:
    return data_root() / "cache"


def logs_root() -> Path:
    return data_root() / "logs"


def upstream_event_root() -> Path:
    """B29 event dataset directory.  B30 opens it read-only and never writes here."""
    configured = os.environ.get("B30_UPSTREAM_EVENT_ROOT")
    root = (
        Path(configured).expanduser().resolve()
        if configured
        else (Path.home() / _LAB / "b29" / "dataset").resolve()
    )
    if not root.is_dir():
        raise RuntimeError(f"B29 event dataset root is missing: {root}")
    return root
