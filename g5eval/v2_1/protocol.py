"""Single authority for immutable v2.1 constants and bundle verification."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from g5eval.errors import ProtocolViolation

from .canonical import sha256_file

ROOT = Path(__file__).resolve().parents[2]
CANDIDATE_CONFIG_REL = "configs/g5/v2.1/g5_evaluation_v2_1_candidate.json"
FINAL_CONFIG_REL = "configs/g5/v2.1/g5_evaluation_v2_1_final.json"
CONFIG_SCHEMA_REL = "schemas/g5/g5_v2_1_config.schema.json"
FROZEN_REL = "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.1.md"
FROZEN_HASH_REL = "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.1.sha256"
FROZEN_STATUS_REL = "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.1_STATUS.json"
RATIFICATION_REL = "docs/gates/g2/ratifications/G2_V2_1_RATIFICATION.json"
AUDIT_REL = "docs/audits/G2_V2_1_INDEPENDENT_FINAL_AUDIT.json"
SPLIT_REL = "docs/gates/g5/pretrial/G5_SPLIT_MANIFEST.json"

SYMBOLS = ("BTCUSDT", "ETHUSDT")
INTERVALS = ("4h", "1d")
LOOKBACK = {"4h": 540, "1d": 90}
SIGMA_RETURNS = {"4h": 180, "1d": 30}
BLOCK_LENGTH = {"4h": 180, "1d": 30}
FEE = Decimal("0.0005")
SHORTFALL = {
    "base": Decimal("0.0003"),
    "adverse": Decimal("0.0006"),
    "stress": Decimal("0.0012"),
}
BAND = Decimal("0.0022")
INITIAL_WALLET = Decimal("10000")
MAX_GROSS = Decimal("1")
MARGIN_LEVERAGE = Decimal("2")
MIN_BLOCKS = 12
SCENARIOS = ("base", "adverse", "stress")
VARIANTS = ("strategy", "benchmark")

FROZEN_V1_SHA256 = "4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b"
FROZEN_V2_0_SHA256 = "2ce3b43a942cd9b467daf4c3351579068ec3a487f061dfe510de0a880de8b73c"
G3_LOGICAL_SHA256 = "e128b8b9968d73b3d689fea4b026b761fcdadc3f608ca492731a6bd5dfa0f2fe"
G4_CONFIG_SHA256 = "05b9112f26e4ad075dca4433466a26f15b8af78b31fb91b8458e409341c73a20"
SPLIT_LOGICAL_SHA256 = "14c0b35a1759d70be08b5f4bb29a25253379f645dad7c30f8b56de75c50c33e5"


def load_json(rel: str, root: Path = ROOT) -> dict:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def load_config(root: Path = ROOT, *, final: bool = True) -> dict:
    rel = FINAL_CONFIG_REL if final else CANDIDATE_CONFIG_REL
    return load_json(rel, root)


def verify_semantics(config: dict, *, final: bool, root: Path = ROOT) -> None:
    expected = {
        "protocol_version": "2.1",
        "candidate": not final,
        "human_ratified": final,
        "frozen": final,
    }
    mismatches = [key for key, value in expected.items()
                  if config.get(key) != value]
    if mismatches:
        raise ProtocolViolation(f"v2.1 config state mismatch: {mismatches}")
    if tuple(config["strategy"]["symbols"]) != SYMBOLS:
        raise ProtocolViolation("v2.1 universe changed")
    if Decimal(config["strategy"]["band_round_trip"]) != BAND:
        raise ProtocolViolation("v2.1 band is not D-27/D-34 consistent")
    if Decimal(config["costs"]["fee_taker_one_way"]) != FEE:
        raise ProtocolViolation("v2.1 fee changed")
    observed = {name: Decimal(value) for name, value
                in config["costs"]["shortfall_one_way"].items()}
    if observed != SHORTFALL:
        raise ProtocolViolation("v2.1 shortfall set changed")
    if config["objective"]["authority"] != "D-27_ONLY":
        raise ProtocolViolation("D-27 is not sole objective authority")
    if config["objective"]["estimand"] != (
            "arithmetic_mean_of_nonoverlapping_30d_simple_net_portfolio_returns_vs_FLAT_zero"):
        raise ProtocolViolation("v2.1 objective contradicts D-27")
    if final and config["protected_lineage"].get("candidate_config_sha256") != \
            sha256_file(root / CANDIDATE_CONFIG_REL):
        raise ProtocolViolation("v2.1 final config does not pin its candidate")
    if config["data"]["allowed_partitions"] != ["warmup", "development"]:
        raise ProtocolViolation("partition allowlist changed")
    if config["data"]["locked_partitions"] != ["validation", "test"]:
        raise ProtocolViolation("locked partitions changed")
    for key in ("validation_open", "g6_authorized", "testnet_authorized",
                "live_authorized", "real_money_authorized"):
        if config["trial"][key] is not False:
            raise ProtocolViolation(f"prohibited capability enabled: {key}")
    if config["trial"]["final_test_locked"] is not True:
        raise ProtocolViolation("final test unlocked")


def verify_protected_lineage(root: Path = ROOT) -> None:
    protected = {
        "docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md": FROZEN_V1_SHA256,
        "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.0.md": FROZEN_V2_0_SHA256,
        "configs/g4/g4_simulation_profile_v1.json": G4_CONFIG_SHA256,
    }
    for rel, expected in protected.items():
        if sha256_file(root / rel) != expected:
            raise ProtocolViolation(f"protected hash mismatch: {rel}")
    split = load_json(SPLIT_REL, root)
    if split.get("split_manifest_hash") != SPLIT_LOGICAL_SHA256:
        raise ProtocolViolation("split manifest logical hash mismatch")


def verify_candidate(root: Path = ROOT) -> dict:
    verify_protected_lineage(root)
    config = load_config(root, final=False)
    verify_semantics(config, final=False, root=root)
    return config


def verify_frozen(root: Path = ROOT) -> dict:
    verify_protected_lineage(root)
    config = load_config(root, final=True)
    verify_semantics(config, final=True, root=root)
    status = load_json(FROZEN_STATUS_REL, root)
    expected = {
        CANDIDATE_CONFIG_REL: status["candidate_config_sha256"],
        RATIFICATION_REL: status["ratification_sha256"],
        FINAL_CONFIG_REL: status["final_config_sha256"],
        FROZEN_REL: status["frozen_sha256"],
        status["dependency_inventory_path"]: status["dependency_inventory_sha256"],
        status["environment_path"]: status["environment_sha256"],
        status["requirement_test_map_path"]: status["requirement_test_map_sha256"],
    }
    for rel, digest in expected.items():
        if sha256_file(root / rel) != digest:
            raise ProtocolViolation(f"v2.1 frozen bundle hash mismatch: {rel}")
    manifest = (root / FROZEN_HASH_REL).read_text(encoding="ascii")
    if manifest != f"{status['frozen_sha256']}  {FROZEN_REL}\n":
        raise ProtocolViolation("v2.1 frozen manifest mismatch")
    transitions = (root / status["transition_log_path"]).read_text("ascii").splitlines()
    if len(transitions) != 3 or json.loads(transitions[-1]).get("to_state") != "V2_1_FROZEN":
        raise ProtocolViolation("v2.1 frozen state transition evidence mismatch")
    if status.get("human_ratified") is not True or status.get("frozen") is not True:
        raise ProtocolViolation("v2.1 frozen status flags mismatch")
    if status.get("selection_trial_budget_remaining") != 1 or status.get("results_present") is not False:
        raise ProtocolViolation("v2.1 freeze did not preserve N=1")
    return status
