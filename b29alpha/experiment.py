"""Chronological economic development of the single integrated B29 mechanism."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .contracts import REPO_ROOT, canonical_bytes, load_contract
from .data import BUCKET_MS, BUCKETS_PER_DAY, load_dataset
from .economics import (
    evaluate,
    normal_probability_above,
    select_non_overlapping,
)
from .model import (
    base_observations,
    exponential_mark_states,
    fit_hawkes,
    fit_latent,
    hawkes_features,
    latent_features,
    ridge_predict,
    robust_ridge,
)
from .paths import research_root

SOURCE_FILES = (
    "configs/track_b/b29_event_level_v1.json",
    "b29alpha/contracts.py",
    "b29alpha/data.py",
    "b29alpha/model.py",
    "b29alpha/economics.py",
    "b29alpha/experiment.py",
)
HORIZON_BUCKETS = np.asarray([1440, 2880, 4320, 5760], dtype=np.int32)
HORIZON_NAMES = ("2h", "4h", "6h", "8h")
DECISION_START_BUCKET = 360  # 00:30 UTC
DECISION_STOP_BUCKET = 11_520  # strictly before 16:00 UTC
DECISION_STEP_BUCKETS = 60  # five minutes
STOPPING_CONTINUATION_PROBABILITY = 0.45
STOPPING_NEGATIVE_BUFFER_BPS = 5.0


@dataclass(frozen=True)
class DecisionPanel:
    index: np.ndarray
    offset: np.ndarray
    day_code: np.ndarray
    symbol_code: np.ndarray
    target_bps: np.ndarray
    funding_rate_sum: np.ndarray


def _atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_bytes(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False).encode()
        + b"\n"
    )
    os.replace(temporary, path)


def _source_hash() -> str:
    digest = hashlib.sha256()
    for relative in SOURCE_FILES:
        digest.update(relative.encode())
        digest.update((REPO_ROOT / relative).read_bytes())
    return digest.hexdigest()


def _git_head() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
    ).strip()


def build_decision_panel(
    manifest: dict, arrays: dict[str, np.ndarray]
) -> DecisionPanel:
    indices = []
    offsets = []
    day_codes = []
    symbol_codes = []
    targets = []
    funding = []
    groups = len(manifest["days"]) * len(manifest["symbols"])
    for group in range(groups):
        start = group * BUCKETS_PER_DAY
        day_code = int(arrays["day_code"][start])
        symbol_code = int(arrays["symbol_code"][start])
        cumulative_funding = np.cumsum(
            arrays["funding_event"][start : start + BUCKETS_PER_DAY]
        )
        for offset in range(
            DECISION_START_BUCKET,
            DECISION_STOP_BUCKET,
            DECISION_STEP_BUCKETS,
        ):
            index = start + offset
            entry_offset = offset + 1
            entry_price = arrays["price"][start + entry_offset, 1]
            row_targets = []
            row_funding = []
            for horizon in HORIZON_BUCKETS:
                exit_offset = entry_offset + int(horizon)
                exit_price = arrays["price"][start + exit_offset, 1]
                row_targets.append(math.log(exit_price / entry_price) * 10_000.0)
                before = (
                    cumulative_funding[entry_offset - 1]
                    if entry_offset > 0
                    else 0.0
                )
                row_funding.append(cumulative_funding[exit_offset] - before)
            indices.append(index)
            offsets.append(offset)
            day_codes.append(day_code)
            symbol_codes.append(symbol_code)
            targets.append(row_targets)
            funding.append(row_funding)
    return DecisionPanel(
        index=np.asarray(indices, dtype=np.int64),
        offset=np.asarray(offsets, dtype=np.int32),
        day_code=np.asarray(day_codes, dtype=np.int16),
        symbol_code=np.asarray(symbol_codes, dtype=np.int8),
        target_bps=np.asarray(targets, dtype=np.float64),
        funding_rate_sum=np.asarray(funding, dtype=np.float64),
    )


def _folds(days: list[str]) -> list[dict]:
    months = sorted({day[:7] for day in days})
    folds = []
    for month in months[2:]:
        train_days = [index for index, day in enumerate(days) if day[:7] < month]
        test_days = [index for index, day in enumerate(days) if day[:7] == month]
        folds.append(
            {
                "fold": len(folds),
                "train_months": sorted({days[index][:7] for index in train_days}),
                "test_month": month,
                "train_day_codes": train_days,
                "test_day_codes": test_days,
            }
        )
    return folds


def _stage_features(
    raw: np.ndarray,
    hawkes: np.ndarray,
    state: np.ndarray,
    uncertainty: np.ndarray,
    break_probability: np.ndarray,
    symbol_code: np.ndarray,
) -> dict[str, np.ndarray]:
    symbol = symbol_code[:, None].astype(np.float64)
    context = raw[:, 6:12]
    return {
        "raw_flow_baseline": np.column_stack([raw, symbol]),
        "layer_a_intensity": np.column_stack([hawkes, context, symbol]),
        "layer_a_b_latent": np.column_stack(
            [hawkes, context, state, uncertainty, symbol]
        ),
        "complete_a_b_c": np.column_stack(
            [hawkes, context, state, uncertainty, break_probability, symbol]
        ),
        "complete_distribution_fixed_4h": np.column_stack(
            [hawkes, context, state, uncertainty, break_probability, symbol]
        ),
    }


def _complete_features_at(
    indices: np.ndarray,
    raw: np.ndarray,
    hawkes: np.ndarray,
    state: np.ndarray,
    uncertainty: np.ndarray,
    break_probability: np.ndarray,
    symbol_code: np.ndarray,
) -> np.ndarray:
    return np.column_stack(
        [
            hawkes[indices],
            raw[indices, 6:12],
            state[indices],
            uncertainty[indices],
            break_probability[indices],
            symbol_code[indices, None].astype(np.float64),
        ]
    )


def _fixed_horizon_records(
    records: list[dict],
    arrays: dict[str, np.ndarray],
    horizon_buckets: int,
    horizon_label: str,
) -> list[dict]:
    output = []
    for source in records:
        row = dict(source)
        entry = int(row["decision_index"]) + 1
        exit_index = entry + horizon_buckets
        row["gross_bps"] = (
            row["side"]
            * math.log(
                arrays["price"][exit_index, 1] / arrays["price"][entry, 1]
            )
            * 10_000.0
        )
        row["funding_rate_sum"] = float(
            arrays["funding_event"][entry : exit_index + 1].sum()
        )
        row["exit_ms"] = row["entry_ms"] + horizon_buckets * BUCKET_MS
        row["exit_horizon"] = horizon_label
        output.append(row)
    return output


def _adaptive_records(
    records: list[dict],
    arrays: dict[str, np.ndarray],
    raw_all: np.ndarray,
    hawkes_all: np.ndarray,
    state_all: np.ndarray,
    uncertainty_all: np.ndarray,
    cp_all: np.ndarray,
    continuation_models: dict[str, dict[int, tuple]],
    maximum_break_probability: float,
) -> list[dict]:
    """Causal posterior stopping at 2h and 4h, with an 8h terminal cap."""
    if not records:
        return []
    checkpoint_2h = np.asarray(
        [int(row["decision_index"]) + 1440 for row in records], dtype=np.int64
    )
    features_2h = _complete_features_at(
        checkpoint_2h,
        raw_all,
        hawkes_all,
        state_all,
        uncertainty_all,
        cp_all,
        arrays["symbol_code"],
    )
    record_symbols = np.asarray(
        [int(row["symbol_code"]) for row in records], dtype=np.int8
    )

    def symbol_predict(name: str, features: np.ndarray):
        mean = np.zeros(len(features))
        sigma = np.zeros(len(features))
        for symbol_code in (0, 1):
            mask = record_symbols == symbol_code
            mean[mask], sigma[mask] = ridge_predict(
                continuation_models[name][symbol_code], features[mask]
            )
        return mean, sigma

    mean_2h, sigma_2h = symbol_predict("2h", features_2h)
    mean_6h, sigma_6h = symbol_predict("6h", features_2h)
    checkpoint_4h = np.asarray(
        [int(row["decision_index"]) + 2880 for row in records], dtype=np.int64
    )
    features_4h = _complete_features_at(
        checkpoint_4h,
        raw_all,
        hawkes_all,
        state_all,
        uncertainty_all,
        cp_all,
        arrays["symbol_code"],
    )
    mean_4h, sigma_4h = symbol_predict("4h", features_4h)
    output = []
    for position, source in enumerate(records):
        row = dict(source)
        side = row["side"]
        entry = int(row["decision_index"]) + 1
        exit_2h = entry + 1440
        exit_4h = entry + 2880
        exit_8h = entry + 5760
        realized_2h = (
            side
            * math.log(
                arrays["price"][exit_2h, 1] / arrays["price"][entry, 1]
            )
            * 10_000.0
        )
        realized_4h = (
            side
            * math.log(
                arrays["price"][exit_4h, 1] / arrays["price"][entry, 1]
            )
            * 10_000.0
        )
        current_rate_2h = abs(float(arrays["funding"][checkpoint_2h[position]]))
        continuation_4h = (
            side * float(mean_2h[position])
            - current_rate_2h * 10_000.0 * 0.25
        )
        continuation_8h = (
            side * float(mean_6h[position])
            - current_rate_2h * 10_000.0 * 0.75
        )
        probability_4h = normal_probability_above(
            0.0, continuation_4h, float(sigma_2h[position])
        )
        probability_8h = normal_probability_above(
            0.0, continuation_8h, float(sigma_6h[position])
        )
        stale_2h = int(arrays["age_ms"][checkpoint_2h[position]].max()) > BUCKET_MS
        break_2h = float(cp_all[checkpoint_2h[position]])
        if stale_2h or break_2h >= maximum_break_probability:
            horizon = 1440
            reason = "2h_data_or_break_flat"
        elif (
            continuation_4h < -STOPPING_NEGATIVE_BUFFER_BPS
            and continuation_8h < -STOPPING_NEGATIVE_BUFFER_BPS
            and max(probability_4h, probability_8h)
            < STOPPING_CONTINUATION_PROBABILITY
        ):
            horizon = 1440
            reason = "2h_negative_continuation"
        elif (
            probability_8h >= probability_4h
            and continuation_8h >= -STOPPING_NEGATIVE_BUFFER_BPS
        ):
            current_rate_4h = abs(
                float(arrays["funding"][checkpoint_4h[position]])
            )
            remaining_8h = (
                side * float(mean_4h[position])
                - current_rate_4h * 10_000.0 * 0.5
            )
            probability_remaining_8h = normal_probability_above(
                0.0, remaining_8h, float(sigma_4h[position])
            )
            stale_4h = (
                int(arrays["age_ms"][checkpoint_4h[position]].max())
                > BUCKET_MS
            )
            break_4h = float(cp_all[checkpoint_4h[position]])
            if (
                stale_4h
                or break_4h >= maximum_break_probability
                or (
                    remaining_8h < -STOPPING_NEGATIVE_BUFFER_BPS
                    and probability_remaining_8h
                    < STOPPING_CONTINUATION_PROBABILITY
                )
            ):
                horizon = 2880
                reason = "4h_negative_reassessment"
            else:
                horizon = 5760
                reason = "8h_continuation_probability"
        else:
            horizon = 2880
            reason = "4h_primary_horizon"
        exit_index = entry + horizon
        row["gross_bps"] = (
            side
            * math.log(
                arrays["price"][exit_index, 1] / arrays["price"][entry, 1]
            )
            * 10_000.0
        )
        row["funding_rate_sum"] = float(
            arrays["funding_event"][entry : exit_index + 1].sum()
        )
        row["exit_ms"] = row["entry_ms"] + horizon * BUCKET_MS
        row["exit_horizon"] = {
            1440: "2h",
            2880: "4h",
            5760: "8h",
        }[horizon]
        row["stopping_reason"] = reason
        row["checkpoint_2h_break_probability"] = break_2h
        row["checkpoint_2h_continuation_bps"] = [
            continuation_4h,
            continuation_8h,
        ]
        row["checkpoint_2h_continuation_probability"] = [
            probability_4h,
            probability_8h,
        ]
        output.append(row)
    return output


def _candidate_records(
    *,
    stage: str,
    fold: dict,
    contract: dict,
    manifest: dict,
    arrays: dict[str, np.ndarray],
    panel: DecisionPanel,
    train_rows: np.ndarray,
    test_rows: np.ndarray,
    features: np.ndarray,
    trigger: np.ndarray,
    break_probability: np.ndarray,
) -> tuple[list[dict], dict]:
    economics = contract["economics"]
    model = robust_ridge(features[train_rows], panel.target_bps[train_rows, 1])
    prediction, dispersion = ridge_predict(model, features[test_rows])
    train_prediction, _ = ridge_predict(model, features[train_rows])
    trigger_threshold = float(
        np.quantile(
            np.abs(trigger[train_rows]),
            economics["shock_training_quantile"],
        )
    )
    cost_bps = (
        2.0 * economics["taker_fee_bps_per_side"]
        + economics["baseline_spread_slippage_bps_roundtrip"]
        + economics["baseline_impact_bps_roundtrip"]
    )
    material_threshold = cost_bps + economics["entry_buffer_bps"]
    records = []
    eligible_count = 0
    for local, panel_row in enumerate(test_rows):
        index = int(panel.index[panel_row])
        mean = float(prediction[local])
        sigma = float(dispersion[local])
        shock = abs(float(trigger[panel_row]))
        side = 1 if mean > 0 else -1
        probability = normal_probability_above(cost_bps, abs(mean), sigma)
        downside = abs(mean) - 1.2815515655446004 * sigma
        cp = float(break_probability[panel_row])
        current = int(arrays["age_ms"][index].max()) <= BUCKET_MS
        eligible = (
            shock >= trigger_threshold
            and abs(mean) >= material_threshold
            and current
        )
        if stage in ("complete_a_b_c", "complete_distribution_fixed_4h"):
            eligible = eligible and cp < economics["maximum_break_probability"]
        if stage == "complete_distribution_fixed_4h":
            eligible = (
                eligible
                and probability >= economics["minimum_probability_cover_cost"]
                and downside >= economics["minimum_downside_quantile_bps"]
            )
        if not eligible:
            continue
        eligible_count += 1
        day_code = int(panel.day_code[panel_row])
        symbol_code = int(panel.symbol_code[panel_row])
        day = manifest["days"][day_code]
        symbol = manifest["symbols"][symbol_code]
        day_start = int(
            dt.datetime.fromisoformat(day)
            .replace(tzinfo=dt.timezone.utc)
            .timestamp()
            * 1000
        )
        entry_offset = int(panel.offset[panel_row]) + 1
        exit_offset = entry_offset + int(HORIZON_BUCKETS[1])
        records.append(
            {
                "fold": fold["fold"],
                "month": fold["test_month"],
                "day": day,
                "symbol": symbol,
                "symbol_code": symbol_code,
                "decision_index": index,
                "entry_ms": day_start + (entry_offset + 1) * BUCKET_MS,
                "exit_ms": day_start + (exit_offset + 1) * BUCKET_MS,
                "side": side,
                "gross_bps": side * float(panel.target_bps[panel_row, 1]),
                "funding_rate_sum": float(
                    panel.funding_rate_sum[panel_row, 1]
                ),
                "posterior_mean_bps": mean,
                "posterior_sigma_bps": sigma,
                "probability_cover_cost": probability,
                "probability_net_positive": probability,
                "downside_q10_bps": downside,
                "expected_adverse_excursion_bps": (
                    -sigma * math.sqrt(2.0 / math.pi)
                ),
                "break_probability": cp,
                "shock_score": shock,
                "selection_score": (
                    probability
                    * max(abs(mean) - cost_bps, 0.0)
                    / (1.0 + cp)
                ),
            }
        )
    diagnostics = {
        "trigger_threshold": trigger_threshold,
        "train_rows": int(len(train_rows)),
        "test_rows": int(len(test_rows)),
        "eligible_symbol_signals": eligible_count,
        "train_prediction_mean_bps": float(np.mean(train_prediction)),
        "test_prediction_mean_bps": float(np.mean(prediction)),
        "posterior_sigma_bps": float(dispersion[0]) if len(dispersion) else 0.0,
    }
    return records, diagnostics


def run_experiment(*, persist: bool = True) -> dict:
    started = time.perf_counter()
    contract = load_contract()
    manifest, arrays = load_dataset(verify=True)
    panel = build_decision_panel(manifest, arrays)
    observations, raw_all = base_observations(arrays)
    hawkes_states = exponential_mark_states(arrays["log_marks"])
    folds = _folds(manifest["days"])
    stages = (
        "raw_flow_baseline",
        "layer_a_intensity",
        "layer_a_b_latent",
        "complete_a_b_c",
        "complete_distribution_fixed_4h",
    )
    supplemental_stages = (
        "complete_fixed_2h",
        "complete_fixed_8h",
        "complete_adaptive_2_8h",
    )
    stage_records = {
        stage: [] for stage in (*stages, *supplemental_stages)
    }
    fold_diagnostics = []
    for fold in folds:
        fold_started = time.perf_counter()
        train_clock_mask = np.isin(
            arrays["day_code"], fold["train_day_codes"]
        )
        hawkes_fit = fit_hawkes(
            arrays["counts"],
            arrays["log_marks"],
            hawkes_states,
            train_clock_mask,
        )
        _, hawkes_all = hawkes_features(
            hawkes_fit, hawkes_states, arrays["log_marks"]
        )
        latent_fit = fit_latent(
            observations, hawkes_all, train_clock_mask
        )
        state_all, uncertainty_all, cp_all = latent_features(
            latent_fit, observations, hawkes_all
        )
        decision_raw = raw_all[panel.index]
        decision_hawkes = hawkes_all[panel.index]
        decision_state = state_all[panel.index]
        decision_uncertainty = uncertainty_all[panel.index]
        decision_cp = cp_all[panel.index]
        feature_sets = _stage_features(
            decision_raw,
            decision_hawkes,
            decision_state,
            decision_uncertainty,
            decision_cp,
            panel.symbol_code,
        )
        train_rows = np.flatnonzero(
            np.isin(panel.day_code, fold["train_day_codes"])
        )
        test_rows = np.flatnonzero(
            np.isin(panel.day_code, fold["test_day_codes"])
        )
        stage_diagnostics = {}
        complete_entry_records = []
        for stage in stages:
            trigger = (
                decision_raw[:, 2]
                if stage == "raw_flow_baseline"
                else decision_hawkes[:, 2]
            )
            records, diagnostics = _candidate_records(
                stage=stage,
                fold=fold,
                contract=contract,
                manifest=manifest,
                arrays=arrays,
                panel=panel,
                train_rows=train_rows,
                test_rows=test_rows,
                features=feature_sets[stage],
                trigger=trigger,
                break_probability=decision_cp,
            )
            stage_records[stage].extend(records)
            if stage == "complete_distribution_fixed_4h":
                complete_entry_records = records
            stage_diagnostics[stage] = diagnostics
        continuation_models = {"2h": {}, "4h": {}, "6h": {}}
        train_checkpoint_2h = panel.index[train_rows] + 1440
        train_checkpoint_4h = panel.index[train_rows] + 2880
        continuation_features_2h = _complete_features_at(
            train_checkpoint_2h,
            raw_all,
            hawkes_all,
            state_all,
            uncertainty_all,
            cp_all,
            arrays["symbol_code"],
        )
        continuation_features_4h = _complete_features_at(
            train_checkpoint_4h,
            raw_all,
            hawkes_all,
            state_all,
            uncertainty_all,
            cp_all,
            arrays["symbol_code"],
        )
        remaining_targets = {
            "2h": panel.target_bps[train_rows, 1]
            - panel.target_bps[train_rows, 0],
            "6h": panel.target_bps[train_rows, 3]
            - panel.target_bps[train_rows, 0],
            "4h": panel.target_bps[train_rows, 3]
            - panel.target_bps[train_rows, 1],
        }
        for symbol_code in (0, 1):
            symbol_mask = panel.symbol_code[train_rows] == symbol_code
            continuation_models["2h"][symbol_code] = robust_ridge(
                continuation_features_2h[symbol_mask],
                remaining_targets["2h"][symbol_mask],
            )
            continuation_models["6h"][symbol_code] = robust_ridge(
                continuation_features_2h[symbol_mask],
                remaining_targets["6h"][symbol_mask],
            )
            continuation_models["4h"][symbol_code] = robust_ridge(
                continuation_features_4h[symbol_mask],
                remaining_targets["4h"][symbol_mask],
            )
        stage_records["complete_fixed_2h"].extend(
            _fixed_horizon_records(
                complete_entry_records, arrays, 1440, "2h"
            )
        )
        stage_records["complete_fixed_8h"].extend(
            _fixed_horizon_records(
                complete_entry_records, arrays, 5760, "8h"
            )
        )
        stage_records["complete_adaptive_2_8h"].extend(
            _adaptive_records(
                complete_entry_records,
                arrays,
                raw_all,
                hawkes_all,
                state_all,
                uncertainty_all,
                cp_all,
                continuation_models,
                contract["economics"]["maximum_break_probability"],
            )
        )
        fold_diagnostics.append(
            {
                **fold,
                "hawkes": {
                    "decays": hawkes_fit.decays.tolist(),
                    "branching_matrix": hawkes_fit.branching.tolist(),
                    "spectral_radius_raw": hawkes_fit.spectral_radius_raw,
                    "spectral_radius": hawkes_fit.spectral_radius,
                    "train_log_likelihood": hawkes_fit.train_log_likelihood,
                },
                "latent": {
                    "phi": latent_fit.phi.tolist(),
                    "process_variance": latent_fit.process_variance.tolist(),
                    "observation_variance": latent_fit.observation_variance.tolist(),
                    "cusum_threshold": latent_fit.cusum_threshold,
                },
                "stages": stage_diagnostics,
                "runtime_seconds": time.perf_counter() - fold_started,
            }
        )
        print(
            f"experiment fold={fold['fold']} test={fold['test_month']} "
            f"rho={hawkes_fit.spectral_radius:.4f} "
            f"seconds={time.perf_counter() - fold_started:.1f}",
            flush=True,
        )
    comparison = []
    for stage in (*stages, *supplemental_stages):
        selected = select_non_overlapping(stage_records[stage])
        row = evaluate(selected, contract, stage=stage)
        row["flat_decisions"] = int(
            sum(
                np.isin(panel.day_code, fold["test_day_codes"]).sum()
                for fold in folds
            )
            - len(stage_records[stage])
        )
        comparison.append(row)
    complete_fixed = next(
        row
        for row in comparison
        if row["stage"] == "complete_distribution_fixed_4h"
    )
    adaptive_required = (
        complete_fixed["closed_trades"] > 0
        and complete_fixed["gross_pnl"] > 0
    )
    eligible = [
        row
        for row in comparison
        if row["stage"] == "complete_adaptive_2_8h"
        and row["eligible_for_shadow"]
    ]
    selected = max(
        eligible,
        key=lambda row: (
            row["adverse_cost_net_pnl"],
            row["net_pnl"],
            -row["maximum_drawdown"],
        ),
        default=None,
    )
    final_status = (
        "B29_CANDIDATE_POSITIVE_SHADOW_BLOCKED"
        if selected is not None
        else "B29_ECONOMIC_NO_PASS"
    )
    result = {
        "schema": "b29-integrated-event-level-result-v1",
        "mission": "B29",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "authority": "USER 2026-07-29",
        "git_head_at_run": _git_head(),
        "source_sha256": _source_hash(),
        "dataset": {
            "dataset_id": manifest["dataset_id"],
            "source_manifest_sha256": manifest["source_manifest_sha256"],
            "dataset_file_sha256": manifest["dataset_file_sha256"],
            "symbols": manifest["symbols"],
            "days": manifest["days"],
            "native_timestamp_preserved_in_raw": True,
            "event_clock_ms": BUCKET_MS,
            "sealed_splits_opened": [],
            "b27_prospective_outcomes_used": False,
        },
        "chronology": {
            "folds": [
                {
                    "fold": fold["fold"],
                    "train_months": fold["train_months"],
                    "test_month": fold["test_month"],
                }
                for fold in folds
            ],
            "decision_cadence": "5m shock decisions from causal 5s state",
            "entry": "last event price in next 5s bucket",
            "primary_exit": "fixed 4h",
            "auxiliary_targets": ["2h", "8h"],
            "stopping_continuation_target": "6h from 2h checkpoint",
            "mandatory_daily_flat": True,
        },
        "mechanism": {
            "layer_a": "four-dimensional marked nonnegative two-kernel Hawkes quasi-likelihood with spectral-radius stability projection",
            "layer_b": "six-state Student-t robust causal dynamic linear filter with explicit posterior covariance",
            "layer_c": "two-sided sequential CUSUM on common-price innovation, train-calibrated and used to force FLAT",
            "posterior": "Huber-ridge conditional mean plus conservative train residual dispersion",
            "adaptive_exit_required": adaptive_required,
            "adaptive_exit_evaluated": adaptive_required,
            "adaptive_exit": "symbol-calibrated causal posterior-probability stopping at 2h and 4h with 8h terminal cap; early exit only for stale/break or jointly negative continuation",
        },
        "fold_diagnostics": fold_diagnostics,
        "economic_comparison": comparison,
        "selected_stage": selected["stage"] if selected else None,
        "candidate_hash": None,
        "shadow_state": (
            "NOT_STARTED_CANDIDATE_PENDING_FREEZE"
            if selected
            else "NOT_STARTED_ECONOMIC_NO_PASS"
        ),
        "demo_state": "BLOCKED",
        "profitable_strategy_demonstrated": bool(selected),
        "final_status": final_status,
        "runtime_seconds": time.perf_counter() - started,
        "orders_transmitted": False,
        "mainnet_authenticated": False,
        "real_money": False,
    }
    if selected is not None:
        frozen = {
            "schema": "b29-frozen-candidate-v1",
            "mission": "B29",
            "source_sha256": result["source_sha256"],
            "dataset_id": manifest["dataset_id"],
            "stage": selected["stage"],
            "contract": contract,
            "historical_metrics": {
                key: selected[key]
                for key in (
                    "closed_trades",
                    "trading_days",
                    "gross_pnl",
                    "net_pnl",
                    "adverse_cost_net_pnl",
                    "profit_factor",
                    "maximum_drawdown",
                    "net_without_best_symbol",
                    "net_without_best_month",
                )
            },
        }
        frozen["candidate_hash"] = hashlib.sha256(
            canonical_bytes(frozen)
        ).hexdigest()
        result["candidate_hash"] = frozen["candidate_hash"]
        result["frozen_candidate"] = frozen
    if persist:
        root = research_root()
        root.mkdir(parents=True, exist_ok=True)
        _atomic_json(root / "historical_result.json", result)
        with (root / "trial_registry.jsonl").open(
            "a", encoding="utf-8", newline="\n"
        ) as handle:
            for row in comparison:
                compact = {
                    "created_utc": result["created_utc"],
                    "source_sha256": result["source_sha256"],
                    "dataset_id": manifest["dataset_id"],
                    "stage": row["stage"],
                    "gross_pnl": row["gross_pnl"],
                    "net_pnl": row["net_pnl"],
                    "adverse_cost_net_pnl": row["adverse_cost_net_pnl"],
                    "closed_trades": row["closed_trades"],
                    "eligible_for_shadow": row["eligible_for_shadow"],
                }
                handle.write(json.dumps(compact, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
    return result
