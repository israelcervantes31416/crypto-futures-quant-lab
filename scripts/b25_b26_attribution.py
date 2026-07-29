#!/usr/bin/env python3
"""Controlled TRAIN-only economic attribution from frozen B25 to terminal B26.

The driver is research tooling, not a trading engine.  It imports the frozen
economic implementations, creates additional diagnostic routers only in memory,
writes only to an explicit external output directory, and refuses to touch
VALIDATION/TEST/OOS or terminal evidence.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any, Iterator

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
DEFAULT_PREREGISTRATION = (
    REPO_ROOT
    / "docs/gates/b26/attribution/"
    "B25_B26_ATTRIBUTION_PREREGISTRATION_2026-07-29.json"
)
B25_RESULT_PATH = REPO_ROOT / "docs/gates/b25/evidence/B25_TRAIN_RESULT.json"
B25_FREEZE_PATH = REPO_ROOT / "docs/gates/b25/evidence/B25_PROTOCOL_FREEZE.json"
B26_RESULT_PATH = (
    REPO_ROOT
    / "docs/gates/b26/evidence/confirmation_2/"
    "B26_CONFIRMATION_2_TRAIN_RESULT.json"
)
B26_FREEZE_PATH = (
    REPO_ROOT
    / "docs/gates/b26/evidence/confirmation_2/B26_PROTOCOL_FREEZE.json"
)

FROZEN_VARIANTS = (
    "B26-C1-BEST-FIXED-EXPERT",
    "B26-C2-SIMPLE-AVERAGE-MOE",
    "B26-C3-REGIME-MOE-CORE",
    "B26-C4-ORTHOGONAL-REGIME-MOE",
    "B26-A1-WITHOUT-INNER-BEST-EXPERT",
)
CORE_SIMPLE = "ATTR-CORE-SIMPLE"
FLAT = "ATTR-FLAT"
HAZARDS_OFF = "ATTR-C4-HAZARDS-OFF"
REGIME_ELIGIBILITY_OFF = "ATTR-C4-REGIME-ELIGIBILITY-OFF"
ZERO_EXECUTION_COST = "ATTR-C4-ZERO-EXECUTION-COST"
EXPERT_VARIANTS = tuple(f"ATTR-EXPERT-E{index}" for index in range(1, 9))
HORIZON_VARIANTS = tuple(
    f"ATTR-E1-H{horizon}" for horizon in (16, 32, 48, 92)
)
DIAGNOSTIC_MODEL_VARIANTS = (
    CORE_SIMPLE,
    *EXPERT_VARIANTS,
    *HORIZON_VARIANTS,
)

ECONOMIC_METRICS = (
    "gross_pnl_usdt",
    "fees_usdt",
    "execution_cost_usdt",
    "funding_usdt",
    "total_cost_usdt",
    "net_pnl_usdt",
    "profit_factor",
    "expectancy_usdt",
    "round_trips",
    "turnover_equity_units",
    "maximum_drawdown_fraction",
    "positive_fold_share",
    "median_fold_net_usdt",
)


class AttributionError(RuntimeError):
    """A preregistered attribution invariant did not hold."""


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        allow_nan=True,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _json_sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _array_sha256(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(str(array.dtype).encode("ascii"))
    digest.update(_canonical_bytes(list(array.shape)))
    digest.update(array.tobytes())
    return digest.hexdigest()


def _load_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise AttributionError(f"expected JSON object: {path}")
    return value


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        value,
        allow_nan=True,
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    )
    path.write_text(payload + "\n", encoding="utf-8")


def _safe_external_output(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(REPO_ROOT.resolve())
    except ValueError:
        pass
    else:
        raise AttributionError(
            "output directory must be outside the repository so terminal "
            "evidence and the working tree remain untouched"
        )
    if resolved.exists() and any(resolved.iterdir()):
        raise AttributionError(f"output directory is not empty: {resolved}")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _safe_external_input(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(REPO_ROOT.resolve())
    except ValueError:
        pass
    else:
        raise AttributionError(
            "reused controls must come from outside the repository"
        )
    if not resolved.is_dir():
        raise AttributionError(
            f"reused control directory is absent: {resolved}"
        )
    return resolved


def _verify_hash_map(values: dict[str, str]) -> dict[str, str]:
    observed: dict[str, str] = {}
    for relative, expected in sorted(values.items()):
        path = REPO_ROOT / relative
        if not path.is_file():
            raise AttributionError(f"registered source is absent: {relative}")
        actual = _sha256_file(path)
        observed[relative] = actual
        if actual != expected:
            raise AttributionError(
                f"registered source drift: {relative}: {actual} != {expected}"
            )
    return observed


def _assert_train_only(result: dict, label: str) -> None:
    opened = result.get("sealed_splits_opened", [])
    if opened not in ([], None):
        raise AttributionError(f"{label} reports sealed split access: {opened}")
    for key in ("validation", "test"):
        value = result.get(key)
        if value not in (None, False, {}, [], "NOT_OPENED"):
            raise AttributionError(f"{label} has non-empty {key} state: {value}")


def _contract_sha256(value: Any) -> str:
    if dataclasses.is_dataclass(value):
        value = dataclasses.asdict(value)
    return _json_sha256(value)


def _verify_fixed_contract(preregistration: dict) -> dict:
    from b25engine.costs import PROMOTIONAL_SCENARIO
    from b25engine.policy import PolicyConfig
    from b25engine.replay import ReplayConfig

    fixed = preregistration["fixed_economic_contract"]
    observed = {
        "replay_config_sha256": _contract_sha256(ReplayConfig()),
        "policy_sha256": _contract_sha256(PolicyConfig()),
        "execution_scenario_sha256": _contract_sha256(PROMOTIONAL_SCENARIO),
    }
    for key, actual in observed.items():
        if actual != fixed[key]:
            raise AttributionError(
                f"fixed economic contract drift: {key}: "
                f"{actual} != {fixed[key]}"
            )
    return observed


def _verify_preregistration(preregistration_path: Path) -> dict:
    preregistration = _load_json(preregistration_path)
    if preregistration.get("schema") != (
        "b25-b26-economic-attribution-preregistration-v1"
    ):
        raise AttributionError("unsupported attribution preregistration")
    scope = preregistration["scope"]
    if scope.get("split") != "TRAIN":
        raise AttributionError("the preregistered split is not TRAIN")
    forbidden = (
        "validation_opened",
        "test_opened",
        "oos_opened",
        "shadow_trading",
        "demo",
        "order_transmission",
        "real_money",
        "new_models",
        "new_sleeves",
    )
    if any(bool(scope.get(key)) for key in forbidden):
        raise AttributionError("preregistration authorises a forbidden scope")
    if "b26engine/replay.py" not in preregistration["economic_source_sha256"]:
        raise AttributionError(
            "b26engine/replay.py must be explicitly hashed even though it is "
            "absent from B26_ECONOMIC_SOURCES"
        )
    economic = _verify_hash_map(preregistration["economic_source_sha256"])
    evidence = _verify_hash_map(preregistration["evidence_source_sha256"])
    tooling = _verify_hash_map(preregistration["tooling_source_sha256"])
    fixed = _verify_fixed_contract(preregistration)
    b25 = _load_json(B25_RESULT_PATH)
    b26 = _load_json(B26_RESULT_PATH)
    _assert_train_only(b25, "B25")
    _assert_train_only(b26, "B26")
    if b25["dataset_id"] != b26["dataset_id"]:
        raise AttributionError("B25 and B26 dataset identifiers differ")
    endpoint = preregistration["endpoint_contract"]
    if b25["dataset_id"] != endpoint["dataset_id"]:
        raise AttributionError("terminal dataset differs from preregistration")
    if b25["feature_registry_sha256"] != endpoint[
        "b25_feature_registry_sha256"
    ]:
        raise AttributionError("B25 feature registry drift")
    if b26["feature_registry_sha256"] != endpoint[
        "b26_feature_registry_sha256"
    ]:
        raise AttributionError("B26 feature registry drift")
    return {
        "schema": "b25-b26-attribution-preflight-v1",
        "status": "PASS",
        "preregistration_path": str(preregistration_path.resolve()),
        "preregistration_sha256": _sha256_file(preregistration_path),
        "driver_sha256": _sha256_file(Path(__file__).resolve()),
        "economic_source_sha256": economic,
        "evidence_source_sha256": evidence,
        "tooling_source_sha256": tooling,
        "fixed_contract_sha256": fixed,
        "dataset_id": b25["dataset_id"],
        "sealed_splits_opened": [],
    }


def _selected_b25_trial(payload: dict) -> tuple[str, dict]:
    candidate = payload["selected_candidate"]
    return candidate, payload["trials"][candidate]


def _assert_train_runtime_split(split: str) -> None:
    if split not in ("TRAIN", "WARMUP+TRAIN"):
        raise AttributionError(f"loaded split is not TRAIN-scoped: {split}")


def _metric_projection(metrics: dict) -> dict:
    output = {key: metrics.get(key) for key in ECONOMIC_METRICS}
    output["positive_folds"] = int(
        round(float(metrics.get("positive_fold_share", 0.0)) * 7.0)
    )
    output["mode"] = metrics.get("mode")
    output["scenario"] = metrics.get("scenario")
    output["candidate_id"] = metrics.get("candidate_id")
    output["daily_net_usdt"] = metrics.get("daily_net_usdt")
    output["net_by_fold"] = metrics.get("net_by_fold")
    output["trades_by_fold"] = metrics.get("trades_by_fold")
    return output


def _b25_signature(payload: dict) -> dict:
    candidate, trial = _selected_b25_trial(payload)
    audit = trial["audit"]
    return {
        "candidate_id": candidate,
        "isolated": _metric_projection(trial["isolated"]),
        "continuous": _metric_projection(trial["continuous"]),
        "ledger_audit_valid": bool(audit["valid"]),
        "ledger_identity_by_fold": audit["ledger_identity_by_fold"],
    }


def _run_b25_reproduction(
    output: Path,
    *,
    label: str,
) -> tuple[dict, dict]:
    workspace = output / f"b25-{label}-workspace"
    report_path = output / f"b25-{label}-report.json"
    payload_path = output / f"b25-{label}-payload.json"
    command = [
        sys.executable,
        str(REPO_ROOT / "scripts/b25_reproduce.py"),
        "--workspace",
        str(workspace),
        "--report",
        str(report_path),
        "--payload",
        str(payload_path),
    ]
    subprocess.run(command, cwd=REPO_ROOT, check=True)
    report = _load_json(report_path)
    payload = _load_json(payload_path)
    _validate_b25_reproduction_report(report, label=label)
    report["attribution_acceptance"] = {
        "accepted": True,
        "scope": "protocol_sha256 metadata only",
        "economic_identity_verified_separately": True,
    }
    return report, payload


def _validate_b25_reproduction_report(
    report: dict,
    *,
    label: str,
) -> None:
    differences = report.get("differences", [])
    metadata_only = (
        report.get("verdict") == "B25_REPRODUCED_WITH_DIFFERENCES"
        and report.get("difference_count") == 1
        and len(differences) == 1
        and differences[0].get("path") == "protocol_sha256"
    )
    if not metadata_only:
        raise AttributionError(
            f"B25 reproduction {label} has non-metadata differences: "
            f"{report.get('verdict')}: {differences}"
        )
    if not report["terminal_evidence"]["unchanged"]:
        raise AttributionError("B25 reproduction changed terminal evidence")


def _load_b25_reproduction(
    source: Path,
    *,
    label: str,
) -> tuple[dict, dict]:
    report = _load_json(source / f"b25-{label}-report.json")
    payload = _load_json(source / f"b25-{label}-payload.json")
    _validate_b25_reproduction_report(report, label=label)
    report["attribution_acceptance"] = {
        "accepted": True,
        "scope": "protocol_sha256 metadata only",
        "economic_identity_verified_separately": True,
        "reused_after_non_economic_runtime_guard": True,
        "source_report_sha256": _sha256_file(
            source / f"b25-{label}-report.json"
        ),
        "source_payload_sha256": _sha256_file(
            source / f"b25-{label}-payload.json"
        ),
    }
    return report, payload


def _assert_b25_self_test(first: dict, second: dict) -> dict:
    first_signature = _b25_signature(first)
    second_signature = _b25_signature(second)
    first_hash = _json_sha256(first_signature)
    second_hash = _json_sha256(second_signature)
    if first_signature != second_signature:
        raise AttributionError("B25 control-vs-control economic delta is non-zero")
    return {
        "status": "PASS_DELTA_ZERO",
        "first_signature_sha256": first_hash,
        "second_signature_sha256": second_hash,
        "delta_net_usdt": 0.0,
        "ledger_audit_identity_equal": True,
    }


def _one_horizon_router(model, horizon_index: int):
    from b26engine.router import RouterFit

    baseline = model._simple_router(model.COMPATIBILITY, one_expert=0)
    horizon_weights = np.zeros_like(baseline.horizon_weights)
    active_regimes = model.COMPATIBILITY[:, 0] > 0.0
    horizon_weights[active_regimes, horizon_index] = 1.0
    return RouterFit(
        expert_weights=baseline.expert_weights,
        horizon_weights=horizon_weights,
        expert_scores=baseline.expert_scores,
        horizon_scores=baseline.horizon_scores,
        diagnostics={
            "fit_source": "ATTRIBUTION_FIXED_EXPERT_FIXED_HORIZON",
            "one_expert": 0,
            "one_horizon_index": horizon_index,
            "one_horizon_bars": model.HORIZONS[horizon_index],
        },
    )


def _diagnostic_samples(
    inner,
    outcomes: np.ndarray | None,
    *,
    expert_index: int,
    horizon_index: int | None = None,
) -> int:
    if inner is None or outcomes is None:
        return sys.maxsize
    if horizon_index is None:
        prediction = np.isfinite(inner.mu[:, expert_index, :]).any(axis=0)
        target = np.isfinite(outcomes).any(axis=0)
    else:
        prediction = np.isfinite(
            inner.mu[horizon_index, expert_index, :]
        )
        target = np.isfinite(outcomes[horizon_index])
    return int((prediction & target).sum())


@contextmanager
def _diagnostic_router_scope(model) -> Iterator[None]:
    original_ids = model.VARIANT_IDS
    original_router_variants = model._router_variants

    def diagnostic_router_variants(inner, outcomes, costs, regimes):
        variants, diagnostics = original_router_variants(
            inner, outcomes, costs, regimes
        )
        core_compatibility = model.COMPATIBILITY.copy()
        core_compatibility[:, [3, 7]] = 0.0
        variants[CORE_SIMPLE] = model._simple_router(core_compatibility)
        samples: dict[str, int] = {}
        skipped: dict[str, str] = {}
        for index, variant in enumerate(EXPERT_VARIANTS):
            count = _diagnostic_samples(
                inner,
                outcomes,
                expert_index=index,
            )
            samples[variant] = count
            if count >= 2_500:
                variants[variant] = model._simple_router(
                    model.COMPATIBILITY, one_expert=index
                )
            else:
                skipped[variant] = (
                    f"insufficient causal inner OOF/target samples: {count}"
                )
        for index, variant in enumerate(HORIZON_VARIANTS):
            count = _diagnostic_samples(
                inner,
                outcomes,
                expert_index=0,
                horizon_index=index,
            )
            samples[variant] = count
            if count >= 2_500:
                variants[variant] = _one_horizon_router(model, index)
            else:
                skipped[variant] = (
                    f"insufficient causal inner OOF/target samples: {count}"
                )
        return variants, {
            **diagnostics,
            "attribution_diagnostic_variants": list(
                DIAGNOSTIC_MODEL_VARIANTS
            ),
            "attribution_diagnostic_samples": samples,
            "attribution_diagnostic_skipped": skipped,
        }

    model.VARIANT_IDS = (*original_ids, *DIAGNOSTIC_MODEL_VARIANTS)
    model._router_variants = diagnostic_router_variants
    try:
        yield
    finally:
        model.VARIANT_IDS = original_ids
        model._router_variants = original_router_variants


def _no_hazards(**kwargs):
    from b26engine.survival import CompetingHazards

    shape = np.asarray(kwargs["stop_probability"], dtype=float).shape
    zero = np.zeros(shape, dtype=float)
    one = np.ones(shape, dtype=float)
    return CompetingHazards(
        stop_first=zero,
        edge_decay_first=zero,
        regime_break_first=zero,
        liquidity_break_first=zero,
        time_cap_first=zero,
        survival=one,
    )


@contextmanager
def _hazards_off_scope(model) -> Iterator[None]:
    original_ids = model.VARIANT_IDS
    original_router_variants = model._router_variants
    original_competing_hazards = model.competing_hazards

    def selected_router(inner, outcomes, costs, regimes):
        variants, diagnostics = original_router_variants(
            inner, outcomes, costs, regimes
        )
        return {
            "B26-C4-ORTHOGONAL-REGIME-MOE": variants[
                "B26-C4-ORTHOGONAL-REGIME-MOE"
            ]
        }, diagnostics

    model.VARIANT_IDS = ("B26-C4-ORTHOGONAL-REGIME-MOE",)
    model._router_variants = selected_router
    model.competing_hazards = _no_hazards
    try:
        yield
    finally:
        model.VARIANT_IDS = original_ids
        model._router_variants = original_router_variants
        model.competing_hazards = original_competing_hazards


def _flat_bundle(source):
    from b25engine.replay import SignalBundle

    return SignalBundle(
        mu=np.full_like(source.mu, np.nan),
        se_mu=np.full_like(source.se_mu, np.nan),
        sigma=np.full_like(source.sigma, np.nan),
        horizon_bars=source.horizon_bars,
        laws={},
        folds=source.folds,
        diagnostics={
            "candidate_id": FLAT,
            "derived_from": source.diagnostics.get("candidate_id"),
            "operation": "ALL_SIGNALS_UNAVAILABLE_NO_ENTRY_CONTROL",
        },
    )


def _zero_execution_scenario():
    from b25engine.costs import PROMOTIONAL_SCENARIO

    return replace(
        PROMOTIONAL_SCENARIO,
        name="ATTR_ZERO_EXECUTION_COST",
        taker_fee_bps_per_side=0.0,
        maker_fee_bps_per_side=0.0,
        minimum_slippage_bps_per_side=0.0,
        spread_multiplier=0.0,
        impact_coefficient_bps=0.0,
        cost_multiplier=1.0,
        promotional=False,
    )


def _ledger_sha256(result) -> str:
    from b26engine.durable import canonical_json

    digest = hashlib.sha256()
    for trade in result.trades:
        digest.update(canonical_json(trade.__dict__))
    return digest.hexdigest()


def _run_b26_mode(
    *,
    panel,
    signals,
    context,
    candidate_id: str,
    scenario,
    mode,
    config,
    policy,
) -> tuple[Any, dict]:
    from b26engine.campaign import _run

    return _run(
        panel,
        signals,
        context,
        candidate_id=candidate_id,
        scenario=scenario,
        mode=mode,
        config=config,
        policy=policy,
    )


def _run_b26_arm(
    *,
    panel,
    signals,
    context,
    candidate_id: str,
    scenario,
    config,
    policy,
) -> dict:
    from b25engine.audit import audit_replay
    from b25engine.replay import EvaluationMode

    isolated_result, isolated = _run_b26_mode(
        panel=panel,
        signals=signals,
        context=context,
        candidate_id=candidate_id,
        scenario=scenario,
        mode=EvaluationMode.FOLD_ISOLATED,
        config=config,
        policy=policy,
    )
    continuous_result, continuous = _run_b26_mode(
        panel=panel,
        signals=signals,
        context=context,
        candidate_id=candidate_id,
        scenario=scenario,
        mode=EvaluationMode.CONTINUOUS_CAPITAL,
        config=config,
        policy=policy,
    )
    audit = audit_replay(
        isolated_result,
        panel,
        scenario=scenario,
        config=config,
        context=context,
    )
    if not audit["valid"]:
        raise AttributionError(f"ledger audit failed for {candidate_id}")
    return {
        "isolated": isolated,
        "continuous": continuous,
        "isolated_ledger_sha256": _ledger_sha256(isolated_result),
        "continuous_ledger_sha256": _ledger_sha256(continuous_result),
        "ledger_audit": audit,
        "signal_sha256": {
            "mu": _array_sha256(signals.mu),
            "se_mu": _array_sha256(signals.se_mu),
            "sigma": _array_sha256(signals.sigma),
        },
    }


def _assert_b26_self_test(
    *,
    first: dict,
    panel,
    signals,
    context,
    candidate_id: str,
    scenario,
    config,
    policy,
) -> dict:
    from b25engine.replay import EvaluationMode

    result, metrics = _run_b26_mode(
        panel=panel,
        signals=signals,
        context=context,
        candidate_id=candidate_id,
        scenario=scenario,
        mode=EvaluationMode.FOLD_ISOLATED,
        config=config,
        policy=policy,
    )
    first_signature = {
        "metrics": _metric_projection(first["isolated"]),
        "ledger_sha256": first["isolated_ledger_sha256"],
    }
    second_signature = {
        "metrics": _metric_projection(metrics),
        "ledger_sha256": _ledger_sha256(result),
    }
    if first_signature != second_signature:
        raise AttributionError(
            f"{candidate_id} control-vs-control economic delta is non-zero"
        )
    return {
        "status": "PASS_DELTA_ZERO",
        "first_signature_sha256": _json_sha256(first_signature),
        "second_signature_sha256": _json_sha256(second_signature),
        "delta_net_usdt": 0.0,
        "ledger_sha256_equal": True,
    }


def _classification(delta_net_usdt: float) -> str:
    if not math.isfinite(delta_net_usdt):
        return "INCONCLUSIVE"
    if abs(delta_net_usdt) <= 0.01:
        return "ECONOMICALLY_NEUTRAL"
    if delta_net_usdt > 0.0:
        return "ECONOMICALLY_HELPFUL"
    return "ECONOMICALLY_HARMFUL"


def _delta_metrics(control: dict, treatment: dict) -> dict:
    output: dict[str, Any] = {}
    for key in ECONOMIC_METRICS:
        left = control["isolated"].get(key)
        right = treatment["isolated"].get(key)
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            output[key] = float(right) - float(left)
        else:
            output[key] = None
    output["positive_folds"] = int(
        round(float(treatment["isolated"]["positive_fold_share"]) * 7.0)
        - round(float(control["isolated"]["positive_fold_share"]) * 7.0)
    )
    output["continuous_net_pnl_usdt"] = float(
        treatment["continuous"]["net_pnl_usdt"]
    ) - float(control["continuous"]["net_pnl_usdt"])
    output["isolated_ledger_changed"] = (
        treatment["isolated_ledger_sha256"]
        != control["isolated_ledger_sha256"]
    )
    output["classification"] = _classification(output["net_pnl_usdt"])
    return output


def _comparison(
    comparison_id: str,
    *,
    control_id: str,
    treatment_id: str,
    factor: str,
    arms: dict[str, dict],
    self_test_id: str,
    self_tests: dict[str, dict],
) -> dict:
    test = self_tests[self_test_id]
    if test["status"] != "PASS_DELTA_ZERO":
        raise AttributionError(
            f"self-test did not pass before {comparison_id}"
        )
    return {
        "comparison": comparison_id,
        "control": control_id,
        "treatment": treatment_id,
        "only_modified_factor_or_block": factor,
        "control_self_test": self_test_id,
        "delta": _delta_metrics(arms[control_id], arms[treatment_id]),
    }


def _terminal_metric_match(fresh: dict, terminal: dict) -> dict:
    keys = ECONOMIC_METRICS
    observed = {key: fresh["isolated"].get(key) for key in keys}
    expected = {key: terminal["selected_metrics"].get(key) for key in keys}
    delta = {
        key: float(observed[key]) - float(expected[key])
        for key in keys
    }
    exact = observed == expected
    if not exact:
        maximum = max(abs(value) for value in delta.values())
        if maximum > 1e-9:
            raise AttributionError(
                f"fresh B26 C4 does not reproduce terminal metrics: {delta}"
            )
    return {
        "status": "PASS",
        "exact": exact,
        "maximum_absolute_delta": max(abs(value) for value in delta.values()),
        "delta": delta,
    }


def _b25_terminal_metric_match(fresh_payload: dict, terminal: dict) -> dict:
    _, trial = _selected_b25_trial(fresh_payload)
    candidate = terminal["selected_candidate"]
    expected = terminal["trials"][candidate]["isolated"]
    observed = trial["isolated"]
    delta = {
        key: float(observed[key]) - float(expected[key])
        for key in ECONOMIC_METRICS
    }
    maximum = max(abs(value) for value in delta.values())
    if maximum > 1e-9:
        raise AttributionError(
            f"fresh B25 does not reproduce terminal metrics: {delta}"
        )
    return {
        "status": "PASS",
        "exact": all(value == 0.0 for value in delta.values()),
        "maximum_absolute_delta": maximum,
        "delta": delta,
    }


def _arm_summary(arm: dict) -> dict:
    isolated = _metric_projection(arm["isolated"])
    continuous = _metric_projection(arm["continuous"])
    isolated.pop("daily_net_usdt", None)
    continuous.pop("daily_net_usdt", None)
    return {
        "isolated": isolated,
        "continuous": continuous,
        "isolated_ledger_sha256": arm["isolated_ledger_sha256"],
        "continuous_ledger_sha256": arm["continuous_ledger_sha256"],
        "ledger_audit_valid": bool(arm["ledger_audit"]["valid"]),
        "signal_sha256": arm["signal_sha256"],
    }


def _portfolio_path_evidence() -> dict:
    paths = (
        "b26engine/campaign.py",
        "b26engine/campaign2.py",
        "b26engine/model.py",
        "b26engine/replay.py",
    )
    needles = ("greedy_select", "robust_mean_cvar_select")
    occurrences = {
        needle: [
            relative
            for relative in paths
            if needle in (REPO_ROOT / relative).read_text(encoding="utf-8")
        ]
        for needle in needles
    }
    return {
        "checked_paths": list(paths),
        "production_occurrences": occurrences,
        "b26_portfolio_module_exercised": any(occurrences.values()),
        "classification": (
            "INCONCLUSIVE"
            if any(occurrences.values())
            else "ECONOMICALLY_NEUTRAL"
        ),
        "reason": (
            "The proposed B26 robust mean-CVaR/greedy portfolio functions are "
            "not imported or called by the terminal campaign, model or replay. "
            "The executed sizing contract is the unchanged B25 ReplayConfig."
        ),
    }


def _repair_flat_control(
    preregistration_path: Path,
    source_result_path: Path,
) -> dict:
    from b25engine.costs import PROMOTIONAL_SCENARIO
    from b25engine.data import load_research_panel
    from b25engine.folds import build_folds
    from b25engine.policy import PolicyConfig
    from b25engine.replay import ReplayConfig, SignalBundle
    from b26engine.pipeline import build_context, load_or_build_features

    preflight = _verify_preregistration(preregistration_path)
    source_path = source_result_path.resolve()
    _safe_external_input(source_path.parent)
    source = _load_json(source_path)
    if source.get("verdict") != "B25_B26_ATTRIBUTION_COMPLETE":
        raise AttributionError("source attribution result is not complete")
    if not source.get("terminal_evidence", {}).get("unchanged"):
        raise AttributionError("source attribution did not preserve terminal evidence")

    panel = load_research_panel(verify_hashes=True)
    _assert_train_runtime_split(panel.split)
    features, bundle = load_or_build_features(panel, use_cache=True)
    folds = build_folds(panel.opens)
    config = ReplayConfig()
    policy = PolicyConfig()
    context, _ = build_context(
        panel,
        features,
        bundle["context"],
        scenario=PROMOTIONAL_SCENARIO,
        config=config,
    )
    shape = (panel.bars, len(panel.symbols))
    flat = SignalBundle(
        mu=np.full(shape, np.nan, dtype=np.float32),
        se_mu=np.full(shape, np.nan, dtype=np.float32),
        sigma=np.full(shape, np.nan, dtype=np.float32),
        horizon_bars={fold.index: 92 for fold in folds},
        laws={},
        folds=folds,
        diagnostics={
            "candidate_id": FLAT,
            "operation": "ALL_SIGNALS_UNAVAILABLE_NO_ENTRY_CONTROL",
        },
    )
    fresh = _run_b26_arm(
        panel=panel,
        signals=flat,
        context=context,
        candidate_id=FLAT,
        scenario=PROMOTIONAL_SCENARIO,
        config=config,
        policy=policy,
    )
    self_test = _assert_b26_self_test(
        first=fresh,
        panel=panel,
        signals=flat,
        context=context,
        candidate_id=FLAT,
        scenario=PROMOTIONAL_SCENARIO,
        config=config,
        policy=policy,
    )
    for mode in ("isolated", "continuous"):
        metrics = fresh[mode]
        if (
            metrics["round_trips"] != 0
            or metrics["gross_pnl_usdt"] != 0.0
            or metrics["total_cost_usdt"] != 0.0
            or metrics["net_pnl_usdt"] != 0.0
        ):
            raise AttributionError(
                f"corrected flat control is not economically flat in {mode}"
            )

    corrected = json.loads(json.dumps(source, allow_nan=True))
    original_flat = corrected["arms"][FLAT]
    corrected["schema"] = "b25-b26-economic-attribution-run-v2"
    corrected["preflight_after_flat_correction"] = preflight
    corrected["arms"][FLAT] = _arm_summary(fresh)
    corrected["self_tests"][FLAT] = self_test
    for row in corrected["comparisons"]:
        if row.get("control") != FLAT:
            continue
        treatment = row["treatment"]
        row["delta"] = _delta_metrics(
            corrected["arms"][FLAT],
            corrected["arms"][treatment],
        )
        if corrected["arms"][treatment]["isolated"]["round_trips"] == 0:
            row["delta"]["classification"] = "INCONCLUSIVE"
            row["delta"]["classification_reason"] = (
                "the diagnostic expert had no executable OOF arm"
            )
    corrected["flat_control_correction"] = {
        "status": "PASS_DELTA_ZERO_AND_NO_TRADES",
        "source_result": str(source_path),
        "source_result_sha256": _sha256_file(source_path),
        "original_flat_arm_rejected": original_flat,
        "reason": (
            "A zero mean is not a no-entry control under a funding-aware "
            "policy. The corrected control makes every signal unavailable."
        ),
        "multiplicity_note": (
            "The preregistered 19-arm family statistics are unchanged. "
            "E6 and E8 remain counted as attempted but non-executable trials; "
            "their component classifications are INCONCLUSIVE."
        ),
    }
    terminal_after = {
        str(path.relative_to(REPO_ROOT)).replace("\\", "/"): _sha256_file(path)
        for path in (
            B25_RESULT_PATH,
            B25_FREEZE_PATH,
            B26_RESULT_PATH,
            B26_FREEZE_PATH,
        )
    }
    if terminal_after != source["terminal_evidence"]["sha256_after"]:
        raise AttributionError("terminal evidence changed before flat correction")
    corrected["terminal_evidence"]["sha256_after_flat_correction"] = (
        terminal_after
    )
    corrected["terminal_evidence"]["unchanged_after_flat_correction"] = True
    corrected["verdict"] = "B25_B26_ATTRIBUTION_COMPLETE"
    return corrected


def _build_comparisons(
    arms: dict[str, dict],
    self_tests: dict[str, dict],
) -> list[dict]:
    comparisons = [
        _comparison(
            "TOTAL_ENDPOINT",
            control_id="B25_CONTROL",
            treatment_id="B26-C4-ORTHOGONAL-REGIME-MOE",
            factor="entire frozen B26 treatment package",
            arms=arms,
            self_test_id="B25_CONTROL",
            self_tests=self_tests,
        ),
        _comparison(
            "ORTHOGONAL_BLOCK_STRUCTURAL",
            control_id=CORE_SIMPLE,
            treatment_id="B26-C2-SIMPLE-AVERAGE-MOE",
            factor="E4 derivatives and E8 BVOL under the structural router",
            arms=arms,
            self_test_id=CORE_SIMPLE,
            self_tests=self_tests,
        ),
        _comparison(
            "LEARNED_ROUTER_CORE",
            control_id=CORE_SIMPLE,
            treatment_id="B26-C3-REGIME-MOE-CORE",
            factor="inner-validation learned core router",
            arms=arms,
            self_test_id=CORE_SIMPLE,
            self_tests=self_tests,
        ),
        _comparison(
            "ORTHOGONAL_ROUTER_INTERACTION",
            control_id="B26-C3-REGIME-MOE-CORE",
            treatment_id="B26-C4-ORTHOGONAL-REGIME-MOE",
            factor="E4 and E8 inside the learned router",
            arms=arms,
            self_test_id="B26-C3-REGIME-MOE-CORE",
            self_tests=self_tests,
        ),
        _comparison(
            "INNER_BEST_SELECTION",
            control_id="B26-C2-SIMPLE-AVERAGE-MOE",
            treatment_id="B26-A1-WITHOUT-INNER-BEST-EXPERT",
            factor="exclusion of each fold's inner-best expert",
            arms=arms,
            self_test_id="B26-C2-SIMPLE-AVERAGE-MOE",
            self_tests=self_tests,
        ),
        _comparison(
            "FIXED_VERSUS_AVERAGE",
            control_id="B26-C1-BEST-FIXED-EXPERT",
            treatment_id="B26-C2-SIMPLE-AVERAGE-MOE",
            factor="structural expert aggregation",
            arms=arms,
            self_test_id="B26-C1-BEST-FIXED-EXPERT",
            self_tests=self_tests,
        ),
        _comparison(
            "TARGET_HORIZON_AGGREGATION",
            control_id="ATTR-E1-H92",
            treatment_id="ATTR-EXPERT-E1",
            factor="multi-horizon target aggregation",
            arms=arms,
            self_test_id="ATTR-E1-H92",
            self_tests=self_tests,
        ),
        _comparison(
            "COMPETING_HAZARDS",
            control_id=HAZARDS_OFF,
            treatment_id="B26-C4-ORTHOGONAL-REGIME-MOE",
            factor="competing-hazard survival shrinkage",
            arms=arms,
            self_test_id=HAZARDS_OFF,
            self_tests=self_tests,
        ),
        _comparison(
            "REGIME_ELIGIBILITY",
            control_id=REGIME_ELIGIBILITY_OFF,
            treatment_id="B26-C4-ORTHOGONAL-REGIME-MOE",
            factor="B26 replay tradable-regime eligibility mask",
            arms=arms,
            self_test_id=REGIME_ELIGIBILITY_OFF,
            self_tests=self_tests,
        ),
        _comparison(
            "EXECUTION_COSTS",
            control_id=ZERO_EXECUTION_COST,
            treatment_id="B26-C4-ORTHOGONAL-REGIME-MOE",
            factor="fees, slippage/spread and impact",
            arms=arms,
            self_test_id=ZERO_EXECUTION_COST,
            self_tests=self_tests,
        ),
    ]
    for expert in EXPERT_VARIANTS:
        comparisons.append(
            _comparison(
                f"EXPERT_BLOCK_{expert[-2:]}",
                control_id=FLAT,
                treatment_id=expert,
                factor=f"activation of {expert[-2:]} feature/model block",
                arms=arms,
                self_test_id=FLAT,
                self_tests=self_tests,
            )
        )
    capital = {
        "isolated": arms["B26-C4-ORTHOGONAL-REGIME-MOE"]["isolated"],
        "continuous": arms["B26-C4-ORTHOGONAL-REGIME-MOE"]["continuous"],
        "delta_net_pnl_usdt": float(
            arms["B26-C4-ORTHOGONAL-REGIME-MOE"]["continuous"][
                "net_pnl_usdt"
            ]
        )
        - float(
            arms["B26-C4-ORTHOGONAL-REGIME-MOE"]["isolated"][
                "net_pnl_usdt"
            ]
        ),
    }
    comparisons.append(
        {
            "comparison": "CAPITAL_ACCOUNTING",
            "control": "B26 C4 fold-isolated",
            "treatment": "B26 C4 continuous-capital",
            "only_modified_factor_or_block": "capital continuity across folds",
            "control_self_test": "B26-C4-ORTHOGONAL-REGIME-MOE",
            "delta": {
                "net_pnl_usdt": capital["delta_net_pnl_usdt"],
                "classification": _classification(
                    capital["delta_net_pnl_usdt"]
                ),
            },
        }
    )
    return comparisons


def _run_attribution(
    preregistration_path: Path,
    output_path: Path,
    *,
    use_cache: bool,
    b25_control_dir: Path | None,
) -> dict:
    from b25engine.costs import PROMOTIONAL_SCENARIO
    from b25engine.data import load_research_panel
    from b25engine.folds import build_folds
    from b25engine.policy import PolicyConfig
    from b25engine.replay import ReplayConfig
    from b26engine import model
    from b26engine.campaign import _multiplicity
    from b26engine.pipeline import build_context, load_or_build_features

    preflight = _verify_preregistration(preregistration_path)
    terminal_before = {
        str(path.relative_to(REPO_ROOT)).replace("\\", "/"): _sha256_file(path)
        for path in (
            B25_RESULT_PATH,
            B25_FREEZE_PATH,
            B26_RESULT_PATH,
            B26_FREEZE_PATH,
        )
    }
    if b25_control_dir is None:
        b25_report_a, b25_payload_a = _run_b25_reproduction(
            output_path, label="control-a"
        )
        b25_report_b, b25_payload_b = _run_b25_reproduction(
            output_path, label="control-b"
        )
    else:
        source = _safe_external_input(b25_control_dir)
        b25_report_a, b25_payload_a = _load_b25_reproduction(
            source, label="control-a"
        )
        b25_report_b, b25_payload_b = _load_b25_reproduction(
            source, label="control-b"
        )
    b25_self_test = _assert_b25_self_test(
        b25_payload_a, b25_payload_b
    )

    panel = load_research_panel(verify_hashes=True)
    _assert_train_runtime_split(panel.split)
    endpoint = _load_json(preregistration_path)["endpoint_contract"]
    if panel.dataset_id != endpoint["dataset_id"]:
        raise AttributionError("runtime panel dataset drift")
    if panel.bars != endpoint["bars_including_warmup"]:
        raise AttributionError("runtime panel bar count drift")
    if len(panel.symbols) != endpoint["symbol_count"]:
        raise AttributionError("runtime panel symbol count drift")

    features, bundle = load_or_build_features(panel, use_cache=use_cache)
    if bundle["feature_registry_sha256"] != endpoint[
        "b26_feature_registry_sha256"
    ]:
        raise AttributionError("runtime B26 feature registry drift")
    folds = build_folds(panel.opens)
    if len(folds) != endpoint["fold_count"]:
        raise AttributionError("runtime fold count drift")
    config = ReplayConfig()
    policy = PolicyConfig()
    context, round_trip = build_context(
        panel,
        features,
        bundle["context"],
        scenario=PROMOTIONAL_SCENARIO,
        config=config,
    )

    print("[attribution] fitting frozen and diagnostic B26 routers", flush=True)
    with _diagnostic_router_scope(model):
        signals = model.build_signal_variants(
            panel,
            features,
            bundle["context"],
            context.universe & context.tradable_regime,
            folds,
            round_trip_cost_fraction=round_trip,
            stop_probability=context.stop_probability,
        )
    signals[FLAT] = _flat_bundle(
        signals["B26-C4-ORTHOGONAL-REGIME-MOE"]
    )

    print("[attribution] fitting C4 with hazards disabled", flush=True)
    with _hazards_off_scope(model):
        hazards = model.build_signal_variants(
            panel,
            features,
            bundle["context"],
            context.universe & context.tradable_regime,
            folds,
            round_trip_cost_fraction=round_trip,
            stop_probability=context.stop_probability,
        )
    signals[HAZARDS_OFF] = hazards[
        "B26-C4-ORTHOGONAL-REGIME-MOE"
    ]

    zero_scenario = _zero_execution_scenario()
    regime_off_context = replace(
        context,
        tradable_regime=np.asarray(context.universe, dtype=bool).copy(),
    )
    arm_specs: dict[str, tuple[Any, Any, Any]] = {
        name: (signals[name], context, PROMOTIONAL_SCENARIO)
        for name in (
            *FROZEN_VARIANTS,
            *DIAGNOSTIC_MODEL_VARIANTS,
            FLAT,
            HAZARDS_OFF,
        )
    }
    arm_specs[REGIME_ELIGIBILITY_OFF] = (
        signals["B26-C4-ORTHOGONAL-REGIME-MOE"],
        regime_off_context,
        PROMOTIONAL_SCENARIO,
    )
    arm_specs[ZERO_EXECUTION_COST] = (
        signals["B26-C4-ORTHOGONAL-REGIME-MOE"],
        context,
        zero_scenario,
    )

    arms: dict[str, dict] = {}
    b25_candidate, b25_trial = _selected_b25_trial(b25_payload_a)
    arms["B25_CONTROL"] = {
        "isolated": b25_trial["isolated"],
        "continuous": b25_trial["continuous"],
        "isolated_ledger_sha256": _json_sha256(
            b25_trial["audit"]["ledger_identity_by_fold"]
        ),
        "continuous_ledger_sha256": "NOT_PERSISTED_BY_FROZEN_B25_CAMPAIGN",
        "ledger_audit": b25_trial["audit"],
        "signal_sha256": {"frozen_candidate": b25_candidate},
    }
    for index, (name, (signal, arm_context, scenario)) in enumerate(
        arm_specs.items(), start=1
    ):
        print(
            f"[attribution] replay {index}/{len(arm_specs)} {name}",
            flush=True,
        )
        arms[name] = _run_b26_arm(
            panel=panel,
            signals=signal,
            context=arm_context,
            candidate_id=name,
            scenario=scenario,
            config=config,
            policy=policy,
        )

    self_test_controls = (
        CORE_SIMPLE,
        "B26-C3-REGIME-MOE-CORE",
        "B26-C2-SIMPLE-AVERAGE-MOE",
        "B26-C1-BEST-FIXED-EXPERT",
        "ATTR-E1-H92",
        FLAT,
        HAZARDS_OFF,
        REGIME_ELIGIBILITY_OFF,
        ZERO_EXECUTION_COST,
        "B26-C4-ORTHOGONAL-REGIME-MOE",
    )
    self_tests: dict[str, dict] = {"B25_CONTROL": b25_self_test}
    for index, name in enumerate(self_test_controls, start=1):
        signal, arm_context, scenario = arm_specs[name]
        print(
            f"[attribution] zero-delta self-test "
            f"{index}/{len(self_test_controls)} {name}",
            flush=True,
        )
        self_tests[name] = _assert_b26_self_test(
            first=arms[name],
            panel=panel,
            signals=signal,
            context=arm_context,
            candidate_id=name,
            scenario=scenario,
            config=config,
            policy=policy,
        )

    comparisons = _build_comparisons(arms, self_tests)
    structural = next(
        row for row in comparisons
        if row["comparison"] == "ORTHOGONAL_BLOCK_STRUCTURAL"
    )["delta"]["net_pnl_usdt"]
    learned = next(
        row for row in comparisons
        if row["comparison"] == "ORTHOGONAL_ROUTER_INTERACTION"
    )["delta"]["net_pnl_usdt"]
    interaction = {
        "structural_orthogonal_delta_net_usdt": structural,
        "learned_router_orthogonal_delta_net_usdt": learned,
        "sign_changed": (
            structural != 0.0
            and learned != 0.0
            and math.copysign(1.0, structural) != math.copysign(1.0, learned)
        ),
    }
    interaction["classification"] = (
        "INTERACTION_DEPENDENT"
        if interaction["sign_changed"]
        else _classification(learned)
    )

    trial_ids = (
        *FROZEN_VARIANTS,
        CORE_SIMPLE,
        *EXPERT_VARIANTS,
        *HORIZON_VARIANTS,
        HAZARDS_OFF,
    )
    multiplicity = _multiplicity(
        {name: arms[name]["isolated"] for name in trial_ids},
        "B26-C4-ORTHOGONAL-REGIME-MOE",
    )
    terminal_b25 = _load_json(B25_RESULT_PATH)
    terminal_b26 = _load_json(B26_RESULT_PATH)
    reproduction = {
        "b25": _b25_terminal_metric_match(
            b25_payload_a, terminal_b25
        ),
        "b26": _terminal_metric_match(
            arms["B26-C4-ORTHOGONAL-REGIME-MOE"],
            terminal_b26,
        ),
    }
    terminal_after = {
        str(path.relative_to(REPO_ROOT)).replace("\\", "/"): _sha256_file(path)
        for path in (
            B25_RESULT_PATH,
            B25_FREEZE_PATH,
            B26_RESULT_PATH,
            B26_FREEZE_PATH,
        )
    }
    if terminal_after != terminal_before:
        raise AttributionError("terminal evidence changed during attribution")

    data_universe = {
        "dataset_id_equal": terminal_b25["dataset_id"]
        == terminal_b26["dataset_id"]
        == panel.dataset_id,
        "runtime_symbols": list(panel.symbols),
        "runtime_symbol_count": len(panel.symbols),
        "runtime_bars_including_warmup": panel.bars,
        "fold_count": len(folds),
        "classification": "ECONOMICALLY_NEUTRAL",
        "reason": (
            "B25 and B26 use the same B24 TRAIN panel, universe and outer-fold "
            "boundaries. Orthogonal availability is attributed separately via "
            "the E4/E8 structural and learned-router arms."
        ),
    }
    result = {
        "schema": "b25-b26-economic-attribution-run-v1",
        "verdict": "B25_B26_ATTRIBUTION_COMPLETE",
        "preflight": preflight,
        "scope": {
            "split": panel.split,
            "validation_opened": False,
            "test_opened": False,
            "oos_opened": False,
            "sealed_splits_opened": [],
            "shadow_trading": False,
            "demo": False,
            "order_transmission": False,
            "real_money": False,
        },
        "data_universe_panel": data_universe,
        "reproduction": reproduction,
        "b25_control_self_test": b25_self_test,
        "self_tests": self_tests,
        "arms": {name: _arm_summary(value) for name, value in arms.items()},
        "comparisons": comparisons,
        "interactions": interaction,
        "multiplicity": {
            "trial_ids": list(trial_ids),
            "selected_id": "B26-C4-ORTHOGONAL-REGIME-MOE",
            "statistics": multiplicity,
        },
        "b25_multiplicity": b25_payload_a["multiplicity"],
        "portfolio_and_sizing": _portfolio_path_evidence(),
        "source_runtime": {
            "driver_sha256": _sha256_file(Path(__file__).resolve()),
            "preregistration_sha256": _sha256_file(preregistration_path),
            "feature_cache": bundle.get("cache"),
            "feature_registry_sha256": bundle[
                "feature_registry_sha256"
            ],
            "config": dataclasses.asdict(config),
            "policy": dataclasses.asdict(policy),
            "scenario": dataclasses.asdict(PROMOTIONAL_SCENARIO),
            "zero_execution_scenario": dataclasses.asdict(zero_scenario),
            "reused_b25_control_dir": (
                str(b25_control_dir.resolve())
                if b25_control_dir is not None
                else None
            ),
        },
        "terminal_evidence": {
            "sha256_before": terminal_before,
            "sha256_after": terminal_after,
            "unchanged": terminal_before == terminal_after,
        },
        "b25_reproduction_reports": {
            "control_a": b25_report_a,
            "control_b": b25_report_b,
        },
    }
    return result


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="b25_b26_attribution",
        description=__doc__,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    preflight = subparsers.add_parser(
        "preflight", help="verify preregistration, hashes and TRAIN-only scope"
    )
    preflight.add_argument(
        "--preregistration",
        type=Path,
        default=DEFAULT_PREREGISTRATION,
    )
    run = subparsers.add_parser(
        "run", help="recompute B25 and all preregistered B26 TRAIN arms"
    )
    run.add_argument(
        "--preregistration",
        type=Path,
        default=DEFAULT_PREREGISTRATION,
    )
    run.add_argument("--output-dir", type=Path, required=True)
    run.add_argument(
        "--no-cache",
        action="store_true",
        help="rebuild B26 causal features instead of using the source-bound cache",
    )
    run.add_argument(
        "--reuse-b25-controls-from",
        type=Path,
        help=(
            "reuse two already completed external B25 controls after verifying "
            "their reports and exact economic self-test"
        ),
    )
    repair = subparsers.add_parser(
        "repair-flat",
        help=(
            "replace the rejected zero-mean control with a verified no-entry "
            "control without refitting economic arms"
        ),
    )
    repair.add_argument(
        "--preregistration",
        type=Path,
        default=DEFAULT_PREREGISTRATION,
    )
    repair.add_argument("--source-result", type=Path, required=True)
    repair.add_argument("--output-dir", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "preflight":
            result = _verify_preregistration(
                args.preregistration.resolve()
            )
            print(
                json.dumps(result, indent=2, sort_keys=True),
                flush=True,
            )
            return 0
        output = _safe_external_output(args.output_dir)
        try:
            if args.command == "repair-flat":
                result = _repair_flat_control(
                    args.preregistration.resolve(),
                    args.source_result,
                )
            else:
                result = _run_attribution(
                    args.preregistration.resolve(),
                    output,
                    use_cache=not args.no_cache,
                    b25_control_dir=args.reuse_b25_controls_from,
                )
        except Exception as error:
            blocked = {
                "schema": "b25-b26-economic-attribution-blocked-v1",
                "verdict": "B25_B26_ATTRIBUTION_BLOCKED",
                "error_type": type(error).__name__,
                "error": str(error),
                "validation_opened": False,
                "test_opened": False,
                "sealed_splits_opened": [],
            }
            _write_json(output / "B25_B26_ATTRIBUTION_BLOCKED.json", blocked)
            raise
        result_path = output / (
            "B25_B26_ATTRIBUTION_RUN_CORRECTED.json"
            if args.command == "repair-flat"
            else "B25_B26_ATTRIBUTION_RUN.json"
        )
        _write_json(result_path, result)
        print(
            json.dumps(
                {
                    "verdict": result["verdict"],
                    "result_path": str(result_path),
                    "result_sha256": _sha256_file(result_path),
                },
                indent=2,
                sort_keys=True,
            ),
            flush=True,
        )
        return 0
    except (AttributionError, subprocess.CalledProcessError) as error:
        print(f"BLOCKED: {error}", file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
