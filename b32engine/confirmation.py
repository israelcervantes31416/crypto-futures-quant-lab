"""Single-use CONFIRMATION and frozen-alpha risk-envelope guards."""
from __future__ import annotations

import json
import os
from pathlib import Path


class ConfirmationError(RuntimeError):
    """A fail-closed confirmation or freeze violation."""


def verify_freeze(selection: dict, freeze: dict) -> None:
    if not selection.get("selection_floor_passed"):
        raise ConfirmationError("SELECTION floor did not pass")
    champion = selection.get("champion")
    if not champion or freeze.get("candidate") != champion:
        raise ConfirmationError("freeze does not match the selected champion")
    for flag in (
        "features_frozen",
        "execution_frozen",
        "costs_frozen",
        "acceptance_frozen",
        "confirmation_single_use",
    ):
        if not freeze.get(flag):
            raise ConfirmationError(f"freeze flag missing: {flag}")
    if freeze.get("confirmation_opened"):
        raise ConfirmationError("freeze already records an opened confirmation")


def open_confirmation_once(
    root: Path, selection: dict, freeze: dict
) -> Path:
    """Create the immutable open marker exactly once after a full floor pass."""
    verify_freeze(selection, freeze)
    root.mkdir(parents=True, exist_ok=True)
    marker = root / "CONFIRMATION_OPENED.json"
    payload = json.dumps(
        {
            "schema": "b32-confirmation-open-v1",
            "candidate": selection["champion"],
            "single_use": True,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    try:
        descriptor = os.open(
            marker,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o444,
        )
    except FileExistsError as error:
        raise ConfirmationError("CONFIRMATION was already opened") from error
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    return marker


def derive_leverage_profiles(
    confirmation: dict, alpha_hash: str, maxima: tuple[int, ...] = (2, 3, 5, 10)
) -> list[dict]:
    """Declare risk envelopes without modifying the confirmed alpha."""
    if not confirmation.get("all_confirmation_floors_pass"):
        raise ConfirmationError("risk profiles require a confirmed base alpha")
    return [
        {
            "name": f"MAX_LEVERAGE_{maximum}X",
            "maximum_leverage": maximum,
            "alpha_hash": alpha_hash,
            "alpha_changed": False,
            "state": "REQUIRES_SEPARATE_SURVIVAL_SIMULATION",
        }
        for maximum in maxima
    ]
