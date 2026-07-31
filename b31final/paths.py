"""External artifact roots for B31, hard-isolated from every prior campaign's state."""
from __future__ import annotations

import os
from pathlib import Path

_LAB = Path("TradingData") / "crypto-futures-quant-lab-data" / "track_b"

#: Roots B31 must never write into.  B27.2R is a live campaign; b24 holds the
#: hash-verified upstream panel and the sealed splits; b29/b30 are closed evidence.
_FORBIDDEN = ("b27_shadow", "b27_shadow_quarantine", "b26_shadow", "b24", "b29", "b30")


def data_root() -> Path:
    configured = os.environ.get("B31_DATA_ROOT")
    root = (
        Path(configured).expanduser().resolve()
        if configured
        else (Path.home() / _LAB / "b31").resolve()
    )
    lowered = {part.lower() for part in root.parts}
    if lowered & set(_FORBIDDEN):
        raise RuntimeError(f"unsafe B31 data root: {root}")
    return root


def raw_root() -> Path:
    return data_root() / "raw"


def panel_root() -> Path:
    return data_root() / "panel"


def research_root() -> Path:
    return data_root() / "research"


def shadow_root() -> Path:
    return data_root() / "shadow"


def logs_root() -> Path:
    return data_root() / "logs"
