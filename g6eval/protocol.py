"""Pines congelados del contrato G6 v1.1; toda verificación es fail-closed."""
from __future__ import annotations

import json
from pathlib import Path

from g5eval.errors import ProtocolViolation
from g5eval.v2_1.canonical import sha256_file

ROOT = Path(__file__).resolve().parents[1]

FROZEN_REL = "docs/gates/g6/frozen/G6_PREREGISTRATION_v1.1.md"
FROZEN_HASH_REL = "docs/gates/g6/frozen/G6_PREREGISTRATION_v1.1.sha256"
FROZEN_SHA256 = "e27f92bb92334f79bde920c9a0cc44c16b39850e4a561e20df8dee131f24dc89"
FROZEN_V1_0_REL = "docs/gates/g6/frozen/G6_PREREGISTRATION_v1.0.md"
FROZEN_V1_0_SHA256 = "6541037b20db19456909727cb69b1d6c9cef5c89fd96b3d87eeddbda13f2ab76"
FINAL_CONFIG_REL = "configs/g6/g6_final.json"
FINAL_CONFIG_SHA256 = "f8bdea0b92feead11bc6060fc08ad11cb8ec1f69601e7508601c948df93535ac"
STATUS_REL = "docs/gates/g6/G6_STATUS.json"

# Linaje inmutable G5 (solo lectura, jamás input de selección).
G5_FROZEN_V2_1_SHA256 = "2c85d00b582b84793b82f82d4be53cba68ee0255adeade4cf7a46f8185f58a58"
G5_FINAL_CONFIG_SHA256 = "7a02fea915b38539b454d132426f5319e43a83dd8e75782acaefe2bb219ac387"
G5_TRIAL_ID = "g5-v2.1-3e6d0e548c830666ddd6"
G5_RESULT_MANIFEST_SHA256 = "e8080c306a6f9acef589159970def79ef03fe49b75250bfb3650d9694f50e81b"

# Universo congelado heredado de v2.1 (D-35): la evaluabilidad exige
# cobertura causal completa de CADA símbolo; nunca unión ni compensación.
UNIVERSE = ("BTCUSDT", "ETHUSDT")

MIN_COMPLETE_BLOCKS = 12
BLOCK_DAYS = 30
DAY_MS = 86_400_000
BLOCK_MS = BLOCK_DAYS * DAY_MS

CLASSIFICATIONS = ("PASS", "FAIL", "INCONCLUSIVE", "NON_EVALUABLE")

PROHIBITED_MARK_ORIGINS = frozenset({
    "mark_last_proxy", "last_price", "proxy", "synthetic_backfill",
    "backfill", "favorable_reconstruction", "reconstruction",
})
ALLOWED_MARK_ORIGIN = "funding_settlement_observation"

STATES = (
    "G6_DRAFT",
    "G6_HUMAN_RATIFIED",
    "G6_FROZEN",
    "G6_INDEPENDENT_AUDIT_PASSED",
    "G6_EVALUABILITY_DIAGNOSED",
    "G6_VALIDATION_AUTHORIZED",
    "G6_VALIDATION_EXECUTED",
    "G6_RESULTS_AUDITED",
    "G6_TEST_OPEN_AUTHORIZED",
    "G6_TEST_EXECUTED",
    "G6_TEST_AUDITED",
    "G6_CLOSED",
)

RESULT_ARTIFACTS = (
    "evaluability_report",
    "run_manifest",
    "replica_summaries",
    "partition_access_log",
    "classification",
    "post_result_audit",
    "test_opening_record",
    "closure",
)

BUDGETS = ("validation", "test_opening")


def load_config(root: Path = ROOT) -> dict:
    return json.loads((root / FINAL_CONFIG_REL).read_text("utf-8"))


def load_status(root: Path = ROOT) -> dict:
    return json.loads((root / STATUS_REL).read_text("utf-8"))


def verify_frozen(root: Path = ROOT) -> dict:
    """Verifica pines del contrato v1.1 y del linaje; nunca degrada a warning."""
    if sha256_file(root / FROZEN_REL) != FROZEN_SHA256:
        raise ProtocolViolation("G6 frozen v1.1 hash mismatch")
    if sha256_file(root / FROZEN_V1_0_REL) != FROZEN_V1_0_SHA256:
        raise ProtocolViolation("G6 frozen v1.0 lineage mutated")
    manifest = (root / FROZEN_HASH_REL).read_text("ascii")
    if manifest != f"{FROZEN_SHA256}  {FROZEN_REL}\n":
        raise ProtocolViolation("G6 frozen manifest mismatch")
    if sha256_file(root / FINAL_CONFIG_REL) != FINAL_CONFIG_SHA256:
        raise ProtocolViolation("G6 final config hash mismatch")
    config = load_config(root)
    if config.get("objective", {}).get("authority") != "D-27_ONLY":
        raise ProtocolViolation("G6 objective authority is not D-27_ONLY")
    if config.get("evaluability", {}).get("min_complete_30d_blocks") != MIN_COMPLETE_BLOCKS:
        raise ProtocolViolation("G6 evaluability threshold drifted")
    lineage = config.get("g5_lineage", {})
    if (lineage.get("frozen_v2_1_sha256") != G5_FROZEN_V2_1_SHA256 or
            lineage.get("final_config_v2_1_sha256") != G5_FINAL_CONFIG_SHA256 or
            lineage.get("n1_reused") is not False):
        raise ProtocolViolation("G6 lineage pins mismatch or N=1 reuse attempted")
    if list(config.get("states", ())) != list(STATES):
        raise ProtocolViolation("G6 state list drifted from contract")
    return config
