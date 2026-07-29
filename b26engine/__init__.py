"""B26 orthogonal-data, regime-aware mixture-of-experts research engine.

The package is deliberately unable to transmit orders.  It consumes the frozen
B25 research contracts, public market data and external append-only artifacts.
"""

from .paths import (
    B26_DATA_ROOT,
    B26_DEMO_ROOT,
    B26_RESEARCH_ROOT,
    B26_SHADOW_ROOT,
)

__all__ = [
    "B26_DATA_ROOT",
    "B26_RESEARCH_ROOT",
    "B26_SHADOW_ROOT",
    "B26_DEMO_ROOT",
]
