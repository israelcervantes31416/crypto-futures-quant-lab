"""B31 final release candidate: volatility-conditioned reversion in liquid perpetuals.

Isolated from every prior campaign: separate data root, panel, research evidence, logs,
shadow state, locks and status command.  Reads the B24 fifteen-minute research panel and
the B29/B30 artifacts read-only, never touches sealed splits, never touches B27.2R.
No credentials, no order transmission, no mainnet.
"""

__all__ = ["__version__"]

__version__ = "1.0.0"
