"""G5 v2 candidate: read-only verification and synthetic mechanics only.

No function in this package can reserve or execute a selection trial. The
candidate requires a future human ratification, freeze hash and independent
audit before an execution surface may exist.
"""
from __future__ import annotations

from .guards import V2CandidateGuard

__all__ = ["V2CandidateGuard"]
