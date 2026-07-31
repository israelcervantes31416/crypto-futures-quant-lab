"""Hard-isolated external artifact roots for B33."""
from __future__ import annotations

import os
from pathlib import Path

_DEFAULT = (
    Path.home().joinpath("TradingData")
    / "crypto-futures-quant-lab-data"
    / "track_b"
    / "b33"
)
_FORBIDDEN = {
    "b24",
    "b25",
    "b26",
    "b27_shadow",
    "b27_shadow_quarantine",
    "b28",
    "b29",
    "b30",
    "b31",
    "b32",
}


def data_root() -> Path:
    configured = os.environ.get("B33_DATA_ROOT")
    root = Path(configured).expanduser().resolve() if configured else _DEFAULT.resolve()
    if {part.lower() for part in root.parts} & _FORBIDDEN:
        raise RuntimeError(f"unsafe B33 data root: {root}")
    return root


def raw_root() -> Path:
    return data_root() / "raw"


def panel_root() -> Path:
    return data_root() / "panel"


def research_root() -> Path:
    return data_root() / "research"


def shadow_root() -> Path:
    return data_root() / "shadow"
