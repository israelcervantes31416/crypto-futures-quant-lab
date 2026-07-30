"""B28 advanced mathematical alpha discovery.

The package is intentionally narrow: three fixed candidate families, one
historical development runner, and (only after an economic PASS) one isolated
public-data shadow.
"""

from .contracts import (
    ACTIVE_SYMBOLS,
    B28_RESEARCH_ROOT,
    B28_SHADOW_ROOT,
    FAMILY_IDS,
    PRIMARY_HORIZON_BARS,
)

__all__ = [
    "ACTIVE_SYMBOLS",
    "B28_RESEARCH_ROOT",
    "B28_SHADOW_ROOT",
    "FAMILY_IDS",
    "PRIMARY_HORIZON_BARS",
]
