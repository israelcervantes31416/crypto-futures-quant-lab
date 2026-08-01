"""External artifact paths isolated from B27.2R."""
from __future__ import annotations

import os
from pathlib import Path

from .contracts import REPO_ROOT


def data_root() -> Path:
    configured = os.environ.get("B29_DATA_ROOT")
    if configured:
        root = Path(configured).expanduser().resolve()
    else:
        root = (
            Path.home()
            / "TradingData"
            / "crypto-futures-quant-lab-data"
            / "track_b"
            / "b29"
        ).resolve()
    forbidden = {
        (
            Path.home()
            / "TradingData"
            / "crypto-futures-quant-lab-data"
            / "track_b"
            / "b27_shadow"
        ).resolve(),
        REPO_ROOT.resolve(),
    }
    if root in forbidden or "b27_shadow" in {part.lower() for part in root.parts}:
        raise RuntimeError(f"unsafe B29 data root: {root}")
    return root


def raw_root() -> Path:
    return data_root() / "raw"


def dataset_root() -> Path:
    return data_root() / "dataset"


def research_root() -> Path:
    return data_root() / "research"


def shadow_root() -> Path:
    return data_root() / "shadow"
