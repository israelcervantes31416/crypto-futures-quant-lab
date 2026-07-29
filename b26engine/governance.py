"""Append-only hypothesis registry and exactly-once confirmation claim."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .paths import B26_RESEARCH_ROOT
from .durable import atomic_write, canonical_json

REPO_ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_ROOT = REPO_ROOT / "docs/gates/b26/evidence"
VERSIONED_REGISTRY = EVIDENCE_ROOT / "B26_HYPOTHESIS_REGISTRY.jsonl"
EXTERNAL_REGISTRY = B26_RESEARCH_ROOT / "registry/HYPOTHESIS_REGISTRY.jsonl"
CLAIM_PATH = B26_RESEARCH_ROOT / "protocol/confirmation_claim.json"
CONFIRMATION_2_ROOT = B26_RESEARCH_ROOT / "confirmation_2"
CONFIRMATION_2_VERSIONED_REGISTRY = (
    EVIDENCE_ROOT / "confirmation_2/B26_HYPOTHESIS_REGISTRY.jsonl"
)
CONFIRMATION_2_EXTERNAL_REGISTRY = (
    CONFIRMATION_2_ROOT / "registry/HYPOTHESIS_REGISTRY.jsonl"
)
CONFIRMATION_2_CLAIM_PATH = (
    CONFIRMATION_2_ROOT / "protocol/confirmation_claim.json"
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


HYPOTHESES = (
    {
        "hypothesis_id": "B26-H01-DIMENSIONLESS-REGIME",
        "stage": "EXPLORATION",
        "rationale": "B25 compared four-day drift with one-bar volatility",
        "mathematical_mechanism": "same-horizon trend SNR plus persistent causal posterior",
        "data_required": ["B24 OHLCV", "funding", "basis", "B26 OI where available"],
        "model": "persistent probabilistic classifier",
        "hyperparameters": {"trend_horizon_bars": 384, "persistence": 0.975},
        "predecision": "ACCEPT_FOR_CONFIRMATION",
    },
    {
        "hypothesis_id": "B26-H02-STOCHASTIC-STATE-SPACE",
        "stage": "EXPLORATION",
        "rationale": "latent idiosyncratic drift may persist after factor removal",
        "mathematical_mechanism": "switching dynamic linear state and uncertainty",
        "data_required": ["B24 OHLCV"],
        "model": "robust switching DLM plus ridge observation map",
        "hyperparameters": {"ridge": 100.0},
        "predecision": "ACCEPT_AS_EXPERT",
    },
    {
        "hypothesis_id": "B26-H03-TREND-BREAKOUT",
        "stage": "EXPLORATION",
        "rationale": "directional efficiency distinguishes trend from noisy displacement",
        "mathematical_mechanism": "multiscale momentum, expansion and persistence",
        "data_required": ["B24 OHLCV"],
        "model": "regularised linear expert",
        "hyperparameters": {"ridge": 120.0},
        "predecision": "ACCEPT_AS_EXPERT",
    },
    {
        "hypothesis_id": "B26-H04-MEAN-REVERSION",
        "stage": "EXPLORATION",
        "rationale": "factor residual extremes can revert in range states",
        "mathematical_mechanism": "innovation and cross-sectional residual equilibrium",
        "data_required": ["B24 OHLCV"],
        "model": "regularised linear expert",
        "hyperparameters": {"ridge": 100.0},
        "predecision": "ACCEPT_AS_EXPERT",
    },
    {
        "hypothesis_id": "B26-H05-DERIVATIVES-POSITIONING",
        "stage": "EXPLORATION",
        "rationale": "OI and positioning separate new risk from covering",
        "mathematical_mechanism": "price/OI divergence, crowding, funding and basis",
        "data_required": ["official Binance Futures metrics archive"],
        "model": "domain-gated regularised expert",
        "hyperparameters": {"ridge": 180.0},
        "predecision": "ACCEPT_AS_ORTHOGONAL_EXPERT_WHERE_OBSERVED",
    },
    {
        "hypothesis_id": "B26-H06-MICROSTRUCTURE",
        "stage": "EXPLORATION",
        "rationale": "order-flow and queue state may improve entry quality",
        "mathematical_mechanism": "aggregate flow proxy now; depth/queue after shadow history",
        "data_required": ["B24 aggTrades", "B26 realtime public collector"],
        "model": "aggregate flow expert; book model deferred",
        "hyperparameters": {"ridge": 100.0},
        "predecision": "PARTIAL_ACCEPT_AGGREGATE_ONLY",
    },
    {
        "hypothesis_id": "B26-H07-NONLINEAR-TABULAR",
        "stage": "EXPLORATION",
        "rationale": "crowding and shocks may saturate nonlinearly",
        "mathematical_mechanism": "predefined bounded tanh basis",
        "data_required": ["B24 core", "B26 metrics"],
        "model": "ridge over fixed nonlinear basis",
        "hyperparameters": {"ridge": 220.0, "basis": "tanh"},
        "predecision": "ACCEPT_AS_TRANSPARENT_CHALLENGER",
    },
    {
        "hypothesis_id": "B26-H08-DEEP-SEQUENTIAL",
        "stage": "EXPLORATION",
        "rationale": "a sequence model is justified only after simpler temporal baselines win",
        "mathematical_mechanism": "TCN/GRU/TFT candidate family",
        "data_required": ["stable causal feature sequences"],
        "model": "not fitted",
        "hyperparameters": {},
        "predecision": "REJECT_BEFORE_FIT_NO_INCREMENTAL_EVIDENCE_OR_DEFENSIBLE_SEARCH_BUDGET",
    },
    {
        "hypothesis_id": "B26-H09-CROSS-ASSET-GRAPH",
        "stage": "EXPLORATION",
        "rationale": "relative strength may propagate through a market graph",
        "mathematical_mechanism": "dynamic factor baseline before any neural graph",
        "data_required": ["B24 multiasset panel"],
        "model": "dynamic factor expert; neural graph not fitted",
        "hyperparameters": {"ridge": 140.0},
        "predecision": "ACCEPT_FACTOR_BASELINE_REJECT_NEURAL_GRAPH",
    },
    {
        "hypothesis_id": "B26-H10-OPTIONS-IV",
        "stage": "EXPLORATION",
        "rationale": "implied volatility repricing can signal tail-risk states",
        "mathematical_mechanism": "BTC/ETH BVOL repricing conditions cross-asset forecasts",
        "data_required": ["official option BVOL archive from 2023-06-20"],
        "model": "domain-gated regularised expert",
        "hyperparameters": {"ridge": 140.0},
        "predecision": "ACCEPT_ENHANCED_DOMAIN_ONLY",
    },
    {
        "hypothesis_id": "B26-H11-ONCHAIN",
        "stage": "EXPLORATION",
        "rationale": "slow or retrospectively revised flows are not automatically intraday signals",
        "mathematical_mechanism": "causal publication-time flow surprise",
        "data_required": ["verified intraday publication-time archive"],
        "model": "not fitted",
        "hyperparameters": {},
        "predecision": "REJECT_DATA_COVERAGE_AND_CAUSAL_PUBLICATION_SEMANTICS_INSUFFICIENT",
    },
    {
        "hypothesis_id": "B26-H12-REGIME-MOE",
        "stage": "CONFIRMATION",
        "rationale": "expert usefulness varies by state and horizon",
        "mathematical_mechanism": "OOF state-conditioned shrinkage router over 4/8/12/23h",
        "data_required": ["all promoted expert OOF forecasts"],
        "model": "constrained entropy-regularised mixture",
        "hyperparameters": {"temperature": 1.5, "shrinkage_to_uniform": 0.20},
        "predecision": "FROZEN_CONFIRMATION_CANDIDATE",
    },
    {
        "hypothesis_id": "B26-H13-ROBUST-PORTFOLIO",
        "stage": "EXPLORATION",
        "rationale": "joint mean-CVaR selection may improve over greedy",
        "mathematical_mechanism": "exact subset enumeration with equal-risk weights",
        "data_required": ["OOF downside scenarios"],
        "model": "robust mean-CVaR challenger",
        "hyperparameters": {"maximum_positions": 3, "cvar_aversion": 0.25},
        "predecision": "PROMOTE_ONLY_IF_INNER_OOF_BEATS_GREEDY",
    },
    {
        "hypothesis_id": "B26-H14-HYBRID-EXECUTION",
        "stage": "EXPLORATION",
        "rationale": "maker/taker hybrid may reduce cost only with defensible fills",
        "mathematical_mechanism": "fill, timeout, adverse-selection and fallback model",
        "data_required": ["multiyear queue observations"],
        "model": "stress scenario only",
        "hyperparameters": {},
        "predecision": "REJECT_AS_PROMOTIONAL_KEEP_BASE_TAKER",
    },
    {
        "hypothesis_id": "B26-H15-COMPETING-RISK-EXIT",
        "stage": "EXPLORATION",
        "rationale": "expected edge decays before the 23h protection cap",
        "mathematical_mechanism": "monotone stop/edge/regime/liquidity/time hazards",
        "data_required": ["causal forecasts and state"],
        "model": "discrete competing-risk survival prior",
        "hyperparameters": {"absolute_hard_cap_hours": 23},
        "predecision": "ACCEPT_FOR_CONFIRMATION",
    },
)


def definitions_hash() -> str:
    return _sha256(
        json.dumps(HYPOTHESES, sort_keys=True, separators=(",", ":")).encode()
    )


def _read_rows(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def register_preconfirmation(*, code_hash: str, dataset_hash: str) -> str:
    """Append definitions once and require external/versioned byte parity."""
    timestamp = _now()
    for path in (VERSIONED_REGISTRY, EXTERNAL_REGISTRY):
        path.parent.mkdir(parents=True, exist_ok=True)
        existing = _read_rows(path)
        registered = {
            row["hypothesis_id"]
            for row in existing
            if row.get("record_type") == "HYPOTHESIS_DEFINITION"
        }
        with path.open("a", encoding="utf-8") as handle:
            for hypothesis in HYPOTHESES:
                if hypothesis["hypothesis_id"] in registered:
                    continue
                row = {
                    "record_type": "HYPOTHESIS_DEFINITION",
                    "registered_utc": timestamp,
                    "code_hash": code_hash,
                    "dataset_hash": dataset_hash,
                    "splits": ["WARMUP", "TRAIN"],
                    "result": "PENDING_CONFIRMATION"
                    if hypothesis["stage"] == "CONFIRMATION"
                    else hypothesis["predecision"],
                    **hypothesis,
                }
                handle.write(json.dumps(row, sort_keys=True) + "\n")
    external = EXTERNAL_REGISTRY.read_bytes()
    versioned = VERSIONED_REGISTRY.read_bytes()
    if external != versioned:
        raise RuntimeError("hypothesis registries differ")
    return _sha256(external)


def append_confirmation_result(result: dict) -> None:
    row = {
        "record_type": "CONFIRMATION_RESULT",
        "hypothesis_id": "B26-H12-REGIME-MOE",
        "registered_utc": _now(),
        **result,
    }
    encoded = json.dumps(row, sort_keys=True) + "\n"
    for path in (VERSIONED_REGISTRY, EXTERNAL_REGISTRY):
        with path.open("a", encoding="utf-8") as handle:
            handle.write(encoded)
    if VERSIONED_REGISTRY.read_bytes() != EXTERNAL_REGISTRY.read_bytes():
        raise RuntimeError("hypothesis registries differ after result append")


def claim_confirmation(protocol_sha256: str) -> dict:
    """Create the one allowed confirmation claim without overwriting evidence."""
    CLAIM_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "b26-confirmation-claim-v1",
        "claimed_utc": _now(),
        "protocol_sha256": protocol_sha256,
        "candidate": "B26-C4-ORTHOGONAL-REGIME-MOE",
        "split": "WARMUP+TRAIN",
        "attempt": 1,
    }
    encoded = json.dumps(payload, indent=2, sort_keys=True).encode() + b"\n"
    try:
        descriptor = os.open(
            CLAIM_PATH,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        )
    except FileExistsError as error:
        raise RuntimeError("B26 confirmation already claimed; refusing rerun") from error
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    return payload


def register_confirmation_2(
    *,
    code_hash: str,
    dataset_hash: str,
    parent_protocol_sha256: str,
) -> str:
    """Create a separate immutable Confirmation 2 registry."""
    timestamp = _now()
    rows = []
    for hypothesis in HYPOTHESES:
        rows.append(
            {
                "record_type": "HYPOTHESIS_DEFINITION",
                "registered_utc": timestamp,
                "confirmation": 2,
                "parent_protocol_sha256": parent_protocol_sha256,
                "code_hash": code_hash,
                "dataset_hash": dataset_hash,
                "splits": ["WARMUP", "TRAIN"],
                "result": (
                    "PENDING_CONFIRMATION_2"
                    if hypothesis["stage"] == "CONFIRMATION"
                    else hypothesis["predecision"]
                ),
                **hypothesis,
            }
        )
    encoded = b"".join(canonical_json(row) for row in rows)
    for path in (
        CONFIRMATION_2_VERSIONED_REGISTRY,
        CONFIRMATION_2_EXTERNAL_REGISTRY,
    ):
        atomic_write(path, encoded)
    if (
        CONFIRMATION_2_VERSIONED_REGISTRY.read_bytes()
        != CONFIRMATION_2_EXTERNAL_REGISTRY.read_bytes()
    ):
        raise RuntimeError("Confirmation 2 hypothesis registries differ")
    return _sha256(encoded)


def claim_confirmation_2(protocol_sha256: str) -> dict:
    """Claim the single technically authorised Confirmation 2."""
    CONFIRMATION_2_CLAIM_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "b26-confirmation-claim-v2",
        "claimed_utc": _now(),
        "protocol_sha256": protocol_sha256,
        "candidate": "B26-C4-ORTHOGONAL-REGIME-MOE",
        "split": "WARMUP+TRAIN",
        "attempt": 2,
        "parent_attempt": 1,
        "authority": "USER B26 RECOVERY 2026-07-28",
    }
    encoded = json.dumps(payload, indent=2, sort_keys=True).encode() + b"\n"
    try:
        descriptor = os.open(
            CONFIRMATION_2_CLAIM_PATH,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        )
    except FileExistsError as error:
        raise RuntimeError(
            "B26 Confirmation 2 already claimed; fresh rerun forbidden"
        ) from error
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    return payload


def load_confirmation_2_claim() -> dict:
    if not CONFIRMATION_2_CLAIM_PATH.is_file():
        raise RuntimeError("B26 Confirmation 2 has not been claimed")
    return json.loads(CONFIRMATION_2_CLAIM_PATH.read_text(encoding="utf-8"))


def append_confirmation_2_result(result: dict) -> None:
    """Idempotently append the one terminal result to both C2 registries."""
    row = {
        "record_type": "CONFIRMATION_RESULT",
        "hypothesis_id": "B26-H12-REGIME-MOE",
        "confirmation": 2,
        "registered_utc": result["finished_utc"],
        **result,
    }
    encoded = canonical_json(row)
    for path in (
        CONFIRMATION_2_VERSIONED_REGISTRY,
        CONFIRMATION_2_EXTERNAL_REGISTRY,
    ):
        existing = path.read_bytes()
        lines = existing.splitlines(keepends=True)
        matches = [
            line
            for line in lines
            if json.loads(line).get("record_type") == "CONFIRMATION_RESULT"
        ]
        if matches:
            if matches != [encoded]:
                raise RuntimeError(
                    "a different Confirmation 2 result is already registered"
                )
            continue
        with path.open("ab") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
    if (
        CONFIRMATION_2_VERSIONED_REGISTRY.read_bytes()
        != CONFIRMATION_2_EXTERNAL_REGISTRY.read_bytes()
    ):
        raise RuntimeError("Confirmation 2 registries differ after result")
