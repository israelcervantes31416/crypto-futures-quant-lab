"""G4 mechanical simulation kernel.

This package accepts synthetic fixtures only.  It contains no strategy, market
reader, network client, order adapter, testnet transport, or live capability.
"""

from .types import RESULT_CLASSIFICATION

__all__ = ["RESULT_CLASSIFICATION"]
__version__ = "1.0.0"
