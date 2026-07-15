"""Fail-closed G4 gate and synthetic-input enforcement."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from .types import GateBlocked, PROHIBITED_TRIAL_CATEGORIES, TrialCategory


FROZEN_G2_SHA = "4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b"
FORBIDDEN_INPUT_TOKENS = (
    "data/normalized", "data/raw", "g3run-", "selection_trial",
    "market_evaluation", "validation", "final_test", "testnet", "live",
    "tsmom", "r90", "signal", "endpoint", "api_key", "secret",
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise GateBlocked(f"invalid gate/config artifact: {path.name}") from exc
    if not isinstance(value, dict):
        raise GateBlocked(f"gate/config artifact must be object: {path.name}")
    return value


def reject_real_or_prohibited_input(value: Any) -> None:
    text = json.dumps(value, sort_keys=True, default=str).replace("\\", "/").lower()
    for token in FORBIDDEN_INPUT_TOKENS:
        if token in text:
            raise GateBlocked(f"prohibited G4 input token: {token}")
    if re.search(r"https?://|wss?://", text):
        raise GateBlocked("network endpoint is prohibited in G4 inputs")


class Gatekeeper:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def verify_repository_gates(self) -> dict[str, Any]:
        frozen = self.root / "docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md"
        g3 = _load_json(self.root / "docs/gates/g3/G3_STATUS.json")
        g4 = _load_json(self.root / "docs/gates/g4/G4_STATUS.json")
        profile = self.root / str(g4.get("profile_path", ""))
        authorization = self.root / str(g4.get("authorized_by", ""))
        if _sha(frozen) != FROZEN_G2_SHA:
            raise GateBlocked("frozen G2 hash mismatch")
        if g3.get("status") != "G3_CLOSED_G4_BLOCKED" or g3.get("g3_closed") is not True:
            raise GateBlocked("G3 is not closed")
        if g4.get("g4_authorized") is not True or g4.get("authorization_authority") != "USER":
            raise GateBlocked("G4 human authorization absent")
        if g4.get("g5_authorized") is not False or g4.get("next_allowed_gate") is not None:
            raise GateBlocked("G5 must remain blocked")
        for flag in ("real_market_execution", "selection_trial_executed", "signals_evaluated",
                     "backtest_market_results_present", "validation_open", "testnet_authorized",
                     "live_authorized", "real_money_authorized"):
            if g4.get(flag) is not False:
                raise GateBlocked(f"prohibited G4 status flag: {flag}")
        if g4.get("test_final_locked") is not True:
            raise GateBlocked("test final must remain locked")
        if not authorization.is_file() or "**Autoridad:** USER" not in authorization.read_text(encoding="utf-8"):
            raise GateBlocked("G4 authorization record invalid")
        if not profile.is_file() or _sha(profile) != g4.get("profile_sha256"):
            raise GateBlocked("G4 profile hash mismatch")
        profile_data = _load_json(profile)
        if profile_data.get("decision_references") != ["D-31", "D-32", "D-33"]:
            raise GateBlocked("G4 decision references incomplete")
        decisions = (self.root / "docs/core/DECISIONS.md").read_text(encoding="utf-8")
        open_decisions = (self.root / "docs/core/OPEN_DECISIONS.md").read_text(encoding="utf-8")
        for decision in ("D-31", "D-32", "D-33"):
            if f"## {decision} —" not in decisions:
                raise GateBlocked(f"ratified G4 decision absent: {decision}")
        for open_id, decision in (("O-15", "D-31"), ("O-16", "D-32"),
                                  ("O-17", "D-33")):
            pattern = rf"(?m)^\|\s*{open_id}\s*\|[^\n]*RESUELTA[^\n]*{decision}\s*\|"
            if not re.search(pattern, open_decisions):
                raise GateBlocked(f"G4 open-decision resolution absent: {open_id}")
        return {"g2_hash": FROZEN_G2_SHA, "g3_status": g3["status"],
                "g4_status": g4["status"], "profile_hash": g4["profile_sha256"],
                "g5_authorized": False}

    def authorize_trial(self, *, category: str, synthetic: bool, input_descriptor: Any,
                        code_commit: str, branch: str, parent_trial_id: str | None = None) -> None:
        self.verify_repository_gates()
        try:
            parsed = TrialCategory(category)
        except ValueError as exc:
            raise GateBlocked("trial category not allowed in G4") from exc
        if category in PROHIBITED_TRIAL_CATEGORIES or not synthetic:
            raise GateBlocked("only allowed synthetic G4 categories may run")
        if parsed is TrialCategory.TECHNICAL_RETRY and not parent_trial_id:
            raise GateBlocked("technical_retry requires parent trial")
        if not code_commit or not (branch == "main" or branch.startswith("gate/g4-")):
            raise GateBlocked("branch/commit audit fields missing")
        reject_real_or_prohibited_input(input_descriptor)
