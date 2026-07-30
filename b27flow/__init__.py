"""B27 prospective quarter-hour order-flow foundation.

Public-data only. This package has no network client, no credential provider, no
authenticated endpoint and no order path: it reads the durable segments the B26
public collector already writes, rebuilds causal features deterministically and
emits zero-order shadow decisions.

Nothing here claims profitability. The economic question is preregistered in
``docs/gates/b27/B27_PROSPECTIVE_PREREGISTRATION_2026-07-29.json`` and may only be
answered with prospective data collected after that freeze.
"""

from __future__ import annotations

__all__ = [
    "contracts",
    "coverage",
    "decision",
    "features",
    "reader",
    "shadow",
]
