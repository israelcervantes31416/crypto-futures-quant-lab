"""Single authority for immutable v2.1 constants and bundle verification."""
from __future__ import annotations

import json
import subprocess
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from pathlib import Path

from g5eval.errors import ProtocolViolation

from .canonical import logical_hash, sha256_file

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
SEALED_INPUT_ID = "0057d85f455adcc59975b53d9cb07f440f81cc962c881850287d46fe4d4221e2"
SEALED_INPUT_ROOT_REL = f"artifacts/g5/v2_1/inputs/{SEALED_INPUT_ID}"
SEALED_INPUT_MANIFEST_REL = f"{SEALED_INPUT_ROOT_REL}/input_manifest.json"
SEALED_POLICY_REL = f"{SEALED_INPUT_ROOT_REL}/partition_access_policy.json"
SEALED_INPUT_MANIFEST_SHA256 = "e8a38b7bf9e25ca2fffc8b3e3789fb40569c35a809b60858150737e56600ade6"
SEALED_POLICY_BYTE_SHA256 = "f3ce36eb2ab98b99e3dcbff7ec7137ad9f8ed0e3fb4748a751cf2ef12fa4a347"
SEALED_POLICY_LOGICAL_SHA256 = "0e54757834decfe8c59b33ff7aa0d6d57be89bbdc8dd2b76c920467cd4e63a36"
SEALED_ELIGIBILITY = {
    "listing_time": {"BTCUSDT": 1567965300000, "ETHUSDT": 1574840700000},
    "delisting_time": {"BTCUSDT": None, "ETHUSDT": None},
    "continuous_research_profile": True,
    "exact_exchange_specs_deferred_to": "G7",
}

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
VARIANTS = (
    "strategy",
    "flat_cash",
    "permanent_long_btc",
    "permanent_long_eth",
    "long_only_portfolio",
    "no_band_signal",
    "negative_control",
)
RESULT_ARTIFACTS = (
    "run_manifest",
    "classification",
    "replica_summary",
    "decisions",
    "fills",
    "funding",
    "equity",
    "partition_access_log",
)
REPLICA_KEYS = tuple(
    f"{variant}__{scenario}__{interval}"
    for variant in VARIANTS
    for scenario in SCENARIOS
    for interval in INTERVALS
)
NEGATIVE_CONTROL_SEED_MATERIAL = (
    "G2-CRYPTO-PERP-MVP|D-26|joint-target-weight-block-permutation|v2.1")
NEGATIVE_CONTROL_MIN_COMPLETE_BLOCKS = 2
DECIMAL_CONTEXT = Context(prec=34, rounding=ROUND_HALF_EVEN)
PARTITION_BOUNDS = {
    "warmup": (1577836800000, 1585612800000),
    "development": (1585612800000, 1704758400000),
}
G3_RUN_MANIFEST_REL = "data/runs/g3run-2026-07-15-376ec39840/run_manifest.json"
G3_RUN_MANIFEST_SHA256 = "241b28293c82196673d355bcf9b1e15c5dd0b0261432fe2747f511f102af512d"
G3_EXPECTED_ARTIFACTS = {
    "bars.BTCUSDT.4h": ("51eee1a4b604f3f1428e52fdad69b5b55e8c5ebbd73b3b7dafb960c71fede850", 14326, "15fa87bbdf948defedb15c1bad5768ef2e4d7b4945abeaf8f4e685f7ad88a55a"),
    "bars.BTCUSDT.1d": ("5b439bc576550c8ee835c0c82b9b410c2c85c81ff04a4e87e3aacbaa7d337aa9", 2387, "00d2c86a46a9f19cb05c6f6d55b9e72bb971ab179765afe6cad7f4caab0e3a16"),
    "bars.ETHUSDT.4h": ("925e213ff8855b9faedaeda493af36452e4c3e9125f4054e4b8374d7a742619b", 14326, "b2f5069c87bebf3496fe4b52153de14fdf073dc306666cd196a53b6080a13379"),
    "bars.ETHUSDT.1d": ("214bfa20ea921461969a5baabfe3e10a71426d4fa9b0633d556c37e6e386b06c", 2387, "223a2901bf04f47c6594ccfa6456fe21101d852e58e5bd98b63598964332439f"),
    "funding_settlement.BTCUSDT": ("0f2b37119423c3d52b8d43a28445658d3e28ca82f4d7b958c3c874f74cc1cab3", 7501, "ccc8f0a224bbf085d59a83af5d8460aa4777dab5f7be9649470d04173fd0f046"),
    "funding_settlement.ETHUSDT": ("ad8bed91906747d82c5fa732bf6f350d08ea468a480abb6b37cbc5a717730712", 7267, "08aea221be365f945303ad16893c4c913a82c03b0eb323457ee4d8ff602f247c"),
    "listing_evidence.BTCUSDT": ("4ff0afc63b1883fabeb95c8fb56e8e62da1f9b4c9c3542a350011c8ca2c6fda5", 1, "d08b273fe98f392f4bb46bbc22d2f67e334550e75bddb83e8287c9b1655bd5a2"),
    "listing_evidence.ETHUSDT": ("62d7de1effa01250dcd07e4f18d4a69fe94d06485ec2a6b523a506580547f79c", 1, "5ea969925dde071c8a7e12583ddff705c650434a11590b4450e6d199168c1395"),
}
PREFIX_LAST_EVENT = {
    "bars.BTCUSDT.4h": 1704744000000,
    "bars.BTCUSDT.1d": 1704672000000,
    "bars.ETHUSDT.4h": 1704744000000,
    "bars.ETHUSDT.1d": 1704672000000,
    "funding_settlement.BTCUSDT": 1704729600000,
    "funding_settlement.ETHUSDT": 1704729600000,
}
LISTING_TIME = {"BTCUSDT": 1567965300000, "ETHUSDT": 1574840700000}
PREFIX_PARTITION_PINS = {
    "development/bars.BTCUSDT.1d.jsonl": ("8260f8eb39a758e93f6a02c0c51952dfd7fd2783c0fa877d084f29156b60402d", "12dc0aee68dfd1c41d1e1c0233b2cd8e55dcd89bcab2646290a837be31b74b61", 1379, 1585612800000, 1704672000000),
    "development/bars.BTCUSDT.4h.jsonl": ("ed1251587296ea8bb99f51eeebea2b8fe7fe61e969959450f0eb505dc71dfd26", "e5392473a405dd368a27c2c8b2ac00c152670fb19c7e9d19aae6e1fbb959514a", 8274, 1585612800000, 1704744000000),
    "development/bars.ETHUSDT.1d.jsonl": ("338d042bf320926c799e5d9052148d9d3c321b1b6b97aa36e11765517e703ca7", "1f5985685af821a22ec8b5288ca4f4e27ac4f9dc64258e77c4eafdf641583738", 1379, 1585612800000, 1704672000000),
    "development/bars.ETHUSDT.4h.jsonl": ("fef5ee5ca1d28eab54699ff60cbdae0e005a6ed5ce9fb381cbb633bf2c4a649c", "ea6c107f89bd76bc5f5fe9d128e10d4adeccdb9812564509e19c7675860006d9", 8274, 1585612800000, 1704744000000),
    "development/funding_settlement.BTCUSDT.na.jsonl": ("0eb5c143f13fe730ba245b07e78b20d8ce1b8dfeedf941368592fefc7570743a", "76c0907e572230cc6f7619b1d97e311d9ed51b1d77543a993554ba54baba93f1", 4137, 1585612800000, 1704729600000),
    "development/funding_settlement.ETHUSDT.na.jsonl": ("709570e5e83eb618e8c00b5fe3abf26f1f90b2d2bae38f9a74c708f7d8c0e6a2", "c0566f9172d3c9414e9292c78f363c0700121ff2bd93d91b42f68d9cdc247943", 4137, 1585612800000, 1704729600000),
    "warmup/bars.BTCUSDT.1d.jsonl": ("74b8b5dfb793f6ad0a28ae60f5cdfa5ca5f2070c01e128c9210b2b23439aed13", "fb9aa6cb2f3c8b450dc5371ea3e3ffa162f64d6dd9b11e4bbff161bea80fe389", 89, 1577923200000, 1585526400000),
    "warmup/bars.BTCUSDT.4h.jsonl": ("05e721c2239050f13d788ecaf0d1014b93c1e75821f4b4c99b9610eb5541f3c1", "3bfefaf923e1a5be7dc2fa8bb9167e54095fa505baaf1e2b4b53baa0a689408f", 539, 1577851200000, 1585598400000),
    "warmup/bars.ETHUSDT.1d.jsonl": ("53e7a6fec7cbc167baf4da389cbc0c63f5e2ed76838441bf6a26448c7a4611e6", "a8e84d8e16859b49af89ad9f8a411f2147bc8801089796d4e47d4a8cbc4f51a9", 89, 1577923200000, 1585526400000),
    "warmup/bars.ETHUSDT.4h.jsonl": ("33d44eaa4a1d6a9a685e28c5d8f4a2dfdf51e10d153bf50f1d82c86a802fe382", "1363a165e8a7de587ed713ad5eecb3259ebad6f9d9af13c0e63122cba361a15a", 539, 1577851200000, 1585598400000),
    "warmup/funding_settlement.BTCUSDT.na.jsonl": ("0976ca62a3350915294c26007ff46b85dbec54ced026260bc6bf823d6815f984", "15fde9c7f46f437442c6d8fc01997512e6bc3a10ee92f9a475a6255df47601fd", 270, 1577836800000, 1585584000000),
    "warmup/funding_settlement.ETHUSDT.na.jsonl": ("9065b281c51cf389c24bf594d288a6d787623266a77bc78597bf75041062a58a", "73a38b58010e1834e3008b37439d3cff6f8e3d0d44e6e5a302c69bf04bd38b96", 270, 1577836800000, 1585584000000),
}

FROZEN_V1_SHA256 = "4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b"
FROZEN_V2_0_SHA256 = "2ce3b43a942cd9b467daf4c3351579068ec3a487f061dfe510de0a880de8b73c"
G3_LOGICAL_SHA256 = "e128b8b9968d73b3d689fea4b026b761fcdadc3f608ca492731a6bd5dfa0f2fe"
G4_CONFIG_SHA256 = "05b9112f26e4ad075dca4433466a26f15b8af78b31fb91b8458e409341c73a20"
SPLIT_LOGICAL_SHA256 = "14c0b35a1759d70be08b5f4bb29a25253379f645dad7c30f8b56de75c50c33e5"


def decimal_scope():
    return localcontext(DECIMAL_CONTEXT)


def schema_bundle(root: Path = ROOT) -> tuple[list[str], str]:
    paths = sorted(
        path.relative_to(root).as_posix()
        for path in (root / "schemas/g5").glob("g5_v2_1_*.schema.json"))
    # Schemas are scientific structure, not platform-specific checkout bytes.
    # Hash parsed JSON so LF/CRLF conversion cannot change the logical bundle.
    return paths, logical_hash([
        (rel, logical_hash(json.loads((root / rel).read_text(encoding="utf-8"))))
        for rel in paths
    ])


def commit_tree_hash(root: Path, commit: str) -> str:
    listing = subprocess.run(
        ["git", "ls-tree", "-r", "-z", "--full-tree", commit], cwd=root,
        check=True, capture_output=True).stdout
    records: list[tuple[str, str]] = []
    for raw in listing.split(b"\x00"):
        if not raw:
            continue
        metadata, name = raw.split(b"\t", 1)
        mode, kind, object_id = metadata.decode("ascii").split()
        if kind == "blob":
            records.append((name.decode("utf-8"), object_id))
    return logical_hash(records)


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
    strategy_expected = {
        "family": "TSMOM_SIMPLE",
        "primary_interval": "4h",
        "daily_control_interval": "1d",
        "direction_lookback_bars": {"4h": 540, "1d": 90},
        "volatility_lookback_returns": {"4h": 180, "1d": 30},
        "volatility_ddof": 1,
        "states": ["LONG", "SHORT", "FLAT"],
        "weights": "inverse_vol_gross_normalized",
        "benchmarks_and_controls": list(VARIANTS[1:]),
        "negative_control_seed_material": NEGATIVE_CONTROL_SEED_MATERIAL,
        "negative_control_min_complete_blocks": NEGATIVE_CONTROL_MIN_COMPLETE_BLOCKS,
        "negative_control_nonzero_offset_required": True,
    }
    for key, value in strategy_expected.items():
        if config["strategy"].get(key) != value:
            raise ProtocolViolation(f"v2.1 strategy invariant changed: {key}")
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
    objective_expected = {
        "block_length": {"4h": 180, "1d": 30},
        "minimum_complete_blocks": 12,
        "bootstrap_replications": 10000,
        "bootstrap_percentiles": ["2.5", "97.5"],
        "bootstrap_seed_material": "G2-CRYPTO-PERP-MVP|O-11|v0.2",
        "bootstrap_generator": "sha256-counter-v1",
    }
    for key, value in objective_expected.items():
        if config["objective"].get(key) != value:
            raise ProtocolViolation(f"v2.1 objective invariant changed: {key}")
    if final and config["protected_lineage"].get("candidate_config_sha256") != \
            sha256_file(root / CANDIDATE_CONFIG_REL):
        raise ProtocolViolation("v2.1 final config does not pin its candidate")
    if config["data"]["allowed_partitions"] != ["warmup", "development"]:
        raise ProtocolViolation("partition allowlist changed")
    if config["data"]["locked_partitions"] != ["validation", "test"]:
        raise ProtocolViolation("locked partitions changed")
    if (config["data"].get("g3_run_manifest_sha256") != G3_RUN_MANIFEST_SHA256 or
            config["data"].get("prefix_partition_pins_sha256") !=
            logical_hash(PREFIX_PARTITION_PINS)):
        raise ProtocolViolation("G3 physical prefix pins changed")
    sealed_expected = {
        "sealed_input_id": SEALED_INPUT_ID,
        "sealed_input_manifest_sha256": SEALED_INPUT_MANIFEST_SHA256,
        "sealed_source_policy_sha256": SEALED_POLICY_BYTE_SHA256,
        "effective_partition_eligibility_policy_sha256": SEALED_POLICY_LOGICAL_SHA256,
        "runtime_monolithic_g3_materializer": False,
    }
    for key, value in sealed_expected.items():
        if config["data"].get(key) != value:
            raise ProtocolViolation(f"sealed input invariant changed: {key}")
    eligibility = config["data"].get("eligibility", {})
    if (eligibility.get("listing_time") != SEALED_ELIGIBILITY["listing_time"] or
            eligibility.get("delisting_time") != SEALED_ELIGIBILITY["delisting_time"] or
            eligibility.get("max_notional_fraction_of_lagged_daily_median") != "0.0001" or
            eligibility.get("exact_exchange_specs_deferred_to") != "G7"):
        raise ProtocolViolation("D-25 sealed eligibility/capacity changed")
    if "no contemporary sigma reweighting" not in config["strategy"].get(
            "negative_control", ""):
        raise ProtocolViolation("D-26 negative-control trajectory changed")
    if (config["portfolio"].get("all_fills_pre_and_post_risk_checked") is not True or
            config["portfolio"].get("mark_or_funding_drift_action") !=
            "full risk-only reduction at first strictly later eligible bar"):
        raise ProtocolViolation("D-32 drift/fill risk contract changed")
    if "no block/bootstrap window may cross" not in config["objective"].get(
            "gap_policy", ""):
        raise ProtocolViolation("D-27 gap policy changed")
    if (config["trial"].get("replica_count") != 42 or
            config["trial"].get("required_result_artifacts") !=
            list(RESULT_ARTIFACTS) or
            config["trial"].get(
                "classification_recomputed_before_completed") is not True or
            config["trial"].get("atomic_runtime_control_path") !=
            "docs/gates/g5/runtime_v2_1/control.json" or
            not config["trial"].get("retryable_exception", "").startswith(
                "TechnicalFailure")):
        raise ProtocolViolation("N=1 runtime control contract changed")
    for key in ("validation_open", "g6_authorized", "testnet_authorized",
                "live_authorized", "real_money_authorized"):
        if config["trial"][key] is not False:
            raise ProtocolViolation(f"prohibited capability enabled: {key}")
    if config["trial"]["final_test_locked"] is not True:
        raise ProtocolViolation("final test unlocked")
    if tuple(config["trial"].get("variants_in_same_trial", ())) != VARIANTS:
        raise ProtocolViolation("D-26 controls are incomplete or reordered")
    if config["trial"].get("scenarios_in_same_trial") != list(SCENARIOS):
        raise ProtocolViolation("cost scenarios changed")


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
    schema_paths, schema_hash = schema_bundle(root)
    if (status.get("schema_paths") != schema_paths or
            status.get("schema_bundle_sha256") != schema_hash):
        raise ProtocolViolation("v2.1 schema bundle mismatch")
    expected = {
        status["candidate_path"]: status["candidate_sha256"],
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
    transitions = [json.loads(line) for line in
                   (root / status["transition_log_path"]).read_text("ascii").splitlines()]
    expected_states = ("V2_1_DRAFT", "V2_1_HUMAN_RATIFIED", "V2_1_FROZEN")
    previous_hash = None
    previous_state = None
    valid_chain = len(transitions) == len(expected_states)
    for sequence, item in enumerate(transitions):
        body = {key: item[key] for key in
                ("sequence", "from_state", "to_state", "evidence", "previous_hash")}
        valid_chain = (valid_chain and item.get("sequence") == sequence and
                       item.get("from_state") == previous_state and
                       item.get("to_state") == expected_states[sequence] and
                       item.get("previous_hash") == previous_hash and
                       item.get("record_hash") == logical_hash(body))
        previous_hash = item.get("record_hash")
        previous_state = item.get("to_state")
    if not valid_chain:
        raise ProtocolViolation("v2.1 frozen state transition evidence mismatch")
    if status.get("human_ratified") is not True or status.get("frozen") is not True:
        raise ProtocolViolation("v2.1 frozen status flags mismatch")
    if status.get("selection_trial_budget_remaining") != 1 or status.get("results_present") is not False:
        raise ProtocolViolation("v2.1 freeze did not preserve N=1")
    source_commit = status.get("implementation_source_commit", "")
    if (not source_commit or commit_tree_hash(root, source_commit) !=
            status.get("implementation_source_tree_sha256")):
        raise ProtocolViolation("v2.1 implementation source pin mismatch")
    return status
