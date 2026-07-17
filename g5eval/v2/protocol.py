"""Load and verify the immutable G5 v2 draft and frozen protocol surfaces."""
from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

from g4sim.types import decimal
from g5eval.errors import ProtocolViolation

ROOT = Path(__file__).resolve().parents[2]
CONFIG_REL = "configs/g5/v2/g5_evaluation_v2_candidate.json"
COST_REL = "configs/g5/v2/g5_cost_scenarios_v2_candidate.json"
RESEARCH_PROFILE_REL = "configs/g5/v2/g5_research_execution_profile_v2.json"
FINAL_CONFIG_REL = "configs/g5/v2/g5_evaluation_v2_final.json"
FINAL_COST_REL = "configs/g5/v2/g5_cost_scenarios_v2_final.json"
FINAL_RESEARCH_PROFILE_REL = "configs/g5/v2/g5_research_execution_profile_v2_final.json"
VENUE_BOUNDARY_REL = "configs/g5/v2/g5_venue_realistic_testnet_boundary.json"
SCHEMA_REL = "schemas/g5/g5_v2_config.schema.json"
FINAL_SCHEMA_REL = "schemas/g5/g5_v2_final_config.schema.json"
RATIFICATION_SCHEMA_REL = "schemas/g5/g5_v2_ratification.schema.json"
RATIFICATION_REL = "docs/gates/g2/ratifications/G2_V2_RATIFICATION_2026-07-16.json"
FROZEN_REL = "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.0.md"
FROZEN_MANIFEST_REL = "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.0.sha256"
FROZEN_STATUS_REL = "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.0_STATUS.json"

FROZEN_V1_SHA256 = "4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b"
CANDIDATE_CONFIG_SHA256 = "a22a0f6ab88ace54f87b3b2df2378f6831322553402b094717c3179f88915229"
FINAL_CONFIG_SHA256 = "5f30576faf8515f9277947f30be7a5ae9bfd431968eecc5d2c47a61a41dcd7b1"
FROZEN_V2_SHA256 = "2ce3b43a942cd9b467daf4c3351579068ec3a487f061dfe510de0a880de8b73c"
FEE_RATE = Decimal("0.0005")
SHORTFALLS = {
    "base": Decimal("0.0003"),
    "adverse": Decimal("0.0006"),
    "stress": Decimal("0.0012"),
}


def _json(rel: str, root: Path = ROOT) -> dict:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def load_candidate_config(root: Path = ROOT) -> dict:
    return _json(CONFIG_REL, root)


def load_cost_config(root: Path = ROOT) -> dict:
    return _json(COST_REL, root)


def load_final_config(root: Path = ROOT) -> dict:
    return _json(FINAL_CONFIG_REL, root)


def load_final_cost_config(root: Path = ROOT) -> dict:
    return _json(FINAL_COST_REL, root)


def load_frozen_status(root: Path = ROOT) -> dict:
    return _json(FROZEN_STATUS_REL, root)


def sha256_file(rel: str, root: Path = ROOT) -> str:
    return hashlib.sha256((root / rel).read_bytes()).hexdigest()


def candidate_config_sha256(root: Path = ROOT) -> str:
    return sha256_file(CONFIG_REL, root)


def final_config_sha256(root: Path = ROOT) -> str:
    return sha256_file(FINAL_CONFIG_REL, root)


def assert_protocol_invariants(config: dict) -> None:
    expected = {
        "candidate": True,
        "candidate_pending_human_ratification": True,
        "human_ratified": False,
        "frozen": False,
        "strategy_family": "TSMOM_SIMPLE",
        "symbols": ["BTCUSDT", "ETHUSDT"],
        "primary_interval": "4h",
        "control_interval": "1d",
        "portfolio_weights": "inverse_vol_identical_to_v1",
        "fee_rate_per_side": "0.0005",
        "continuous_quantities": True,
        "continuous_notionals": True,
        "historical_exchange_specs_required": False,
        "historical_exchange_rounding": False,
        "exact_exchange_specs_gate": "G7",
        "classification": ["POSITIVE", "NEGATIVE", "INCONCLUSIVE"],
        "trial_budget": 1,
        "validation_open": False,
        "final_test_locked": True,
        "g6_authorized": False,
        "testnet_authorized": False,
        "live_authorized": False,
        "real_money_authorized": False,
    }
    failures = [key for key, value in expected.items() if config.get(key) != value]
    if failures:
        raise ProtocolViolation(f"v2 candidate invariant mismatch: {failures}")
    if config.get("direction_lookback") != {
            "days": 90, "bars_4h": 540, "definition": "identical_to_v1_r90"}:
        raise ProtocolViolation("r90 changed from v1")
    if config.get("volatility_lookback") != {
            "days": 30, "bars_4h": 180,
            "definition": "identical_to_v1_sigma30"}:
        raise ProtocolViolation("sigma30 changed from v1")
    observed = [decimal(config[f"shortfall_{name}_candidate"])
                for name in ("base", "adverse", "stress")]
    if observed != [SHORTFALLS[name] for name in ("base", "adverse", "stress")]:
        raise ProtocolViolation("shortfall candidate mismatch")
    if not Decimal(0) < observed[0] < observed[1] < observed[2]:
        raise ProtocolViolation("shortfall scenarios are not strictly ordered")


def assert_final_protocol_invariants(config: dict) -> None:
    expected = {
        "candidate": False,
        "candidate_pending_human_ratification": False,
        "human_ratified": True,
        "frozen": True,
        "source_candidate_config_sha256": CANDIDATE_CONFIG_SHA256,
        "strategy_family": "TSMOM_SIMPLE",
        "symbols": ["BTCUSDT", "ETHUSDT"],
        "primary_interval": "4h",
        "control_interval": "1d",
        "portfolio_weights": "inverse_vol_identical_to_v1",
        "fee_rate_per_side": "0.0005",
        "continuous_quantities": True,
        "continuous_notionals": True,
        "historical_exchange_specs_required": False,
        "historical_exchange_rounding": False,
        "exact_exchange_specs_gate": "G7",
        "classification": ["POSITIVE", "NEGATIVE", "INCONCLUSIVE"],
        "trial_budget": 1,
        "v2_independent_audit_passed": False,
        "v2_trial_authorized": False,
        "validation_open": False,
        "final_test_locked": True,
        "g6_authorized": False,
        "testnet_authorized": False,
        "live_authorized": False,
        "real_money_authorized": False,
    }
    failures = [key for key, value in expected.items() if config.get(key) != value]
    if failures:
        raise ProtocolViolation(f"v2 frozen invariant mismatch: {failures}")
    if config.get("direction_lookback") != {
            "days": 90, "bars_4h": 540, "definition": "identical_to_v1_r90"}:
        raise ProtocolViolation("r90 changed from v1")
    if config.get("volatility_lookback") != {
            "days": 30, "bars_4h": 180,
            "definition": "identical_to_v1_sigma30"}:
        raise ProtocolViolation("sigma30 changed from v1")
    observed = [decimal(config[f"shortfall_{name}"])
                for name in ("base", "adverse", "stress")]
    if observed != [SHORTFALLS[name] for name in ("base", "adverse", "stress")]:
        raise ProtocolViolation("ratified shortfall mismatch")
    if candidate_config_sha256(ROOT) != CANDIDATE_CONFIG_SHA256:
        raise ProtocolViolation("source candidate config changed after ratification")
    if final_config_sha256(ROOT) != FINAL_CONFIG_SHA256:
        raise ProtocolViolation("final frozen config hash mismatch")
