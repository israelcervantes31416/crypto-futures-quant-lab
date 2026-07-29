"""Deterministic content identity for frozen research protocols.

A protocol freeze answers two different questions and the campaigns conflated
them.  ``protocol_sha256`` digests the whole payload, ``created_utc`` included,
so re-freezing an unchanged protocol at another instant yields another hash and
the writer refuses to confirm it.  That made the B25 freeze unverifiable by
digest between runs: reproduction had to compare the payload field by field.

``content_digest`` answers the other question — *is this the same protocol?* — by
digesting the payload with the run-scoped fields removed.  It is deliberately a
separate, additive identity: historical freezes are never rewritten and no frozen
economic source is touched, so ``protocol_sha256`` keeps meaning exactly what it
meant when it was written.

Read-only helper: no dataset, no network, no orders.
"""

from __future__ import annotations

import hashlib
import json

#: Fields that legitimately differ between two freezes of the same protocol.
RUN_SCOPED_FIELDS = ("created_utc", "protocol_sha256", "protocol_content_sha256")


def content_digest(payload: dict, *, extra_volatile: tuple[str, ...] = ()) -> str:
    """SHA-256 of a protocol payload without its run-scoped fields."""
    volatile = set(RUN_SCOPED_FIELDS) | set(extra_volatile)
    content = {key: value for key, value in payload.items() if key not in volatile}
    return hashlib.sha256(
        json.dumps(content, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def compare_identity(frozen: dict, recomputed: dict) -> dict:
    """Reconcile a stored freeze against a freshly computed protocol payload."""
    frozen_content = content_digest(frozen)
    recomputed_content = content_digest(recomputed)
    return {
        "frozen_protocol_sha256": frozen.get("protocol_sha256"),
        "recomputed_protocol_sha256": recomputed.get("protocol_sha256"),
        "protocol_sha256_matches": frozen.get("protocol_sha256")
        == recomputed.get("protocol_sha256"),
        "frozen_content_sha256": frozen_content,
        "recomputed_content_sha256": recomputed_content,
        "content_matches": frozen_content == recomputed_content,
        "run_scoped_fields": list(RUN_SCOPED_FIELDS),
    }
