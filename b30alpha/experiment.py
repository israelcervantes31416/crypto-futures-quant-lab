"""Chronological, purged, progressive economic ablation of the B30 path law.

One integrated mechanism is built up in eight stages.  Every stage is estimated on
strictly prior months, applied to the next month, and judged on the same probabilistic
and economic questions, so a component that adds complexity without adding calibration
or net economics can be killed rather than admired.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import calibration as cal
from .contracts import (
    canonical_bytes,
    contract_hash,
    load_contract,
    sha256_bytes,
    source_hash,
)
from .control import (
    BarrierFamily,
    ContinuationPolicy,
    CostModel,
    SizingRule,
    barrier_family_from_training,
    quote_action,
    select_non_overlapping,
)
from .data import BUCKETS_PER_DAY, event_quality, load_event_panel, load_long_history_priors
from .economics import benchmark, evaluate, stress
from .measures import build_state, realised_measure_definitions
from .pathlaw import (
    PathEnsemble,
    PathLaw,
    StructuralMonitor,
    build_shape_pool,
    cusum_boundary,
    fit_boosted_residual,
    fit_drift,
    fit_filter,
    fit_ridge,
    run_filter,
    select_penalty,
    simulate_paths,
)
from .paths import research_root

SEED = 20260730
_EPS = 1e-16
SYMBOL_NAMES = ("BTCUSDT", "ETHUSDT")

HARQ_KEEP = ("lvar_", "lquart_", "semivar_", "tod_", "hours_to_flat", "is_eth")
LATENT_KEEP = ("volvol_", "vol_expansion", "vol_slope")
FULL_KEEP = (
    "jumpshare_", "ofi_", "impact_", "lintensity_", "cov_share_", "leadlag_",
    "basis_", "premium_bps", "funding_bps", "oi_change_", "ratio_", "ret_",
)

ALL_BARRIERS = (
    "hold_to_horizon",
    "symmetric_volatility_scaled",
    "posterior_quantile_asymmetric",
)

BASE_DESIGN = {
    "scale": "harq",
    "latent": False,
    "vol_state_drift": False,
    "path": "gaussian",
    "uncertainty": False,
    "barriers": ("hold_to_horizon",),
    "sizing": "fixed_small_notional",
    "stopping": False,
    "residual_ml": False,
}

# One increment per step, in the order declared by the contract.  A component is kept only
# if it earns its place under the predeclared kill rule; otherwise the next increment is
# trialled against the unchanged kept design.  No step is chosen retrospectively.
INCREMENTS = (
    ("latent_stochastic_volatility", {"scale": "latent", "latent": True}),
    ("event_intensity_scale", {"scale": "full"}),
    ("volatility_state_drift", {"vol_state_drift": True}),
    ("uncertainty_decomposition", {"uncertainty": True}),
    ("resampled_path_law", {"path": "resampled"}),
    ("distributional_ml_residual", {"residual_ml": True}),
    ("barrier_policy", {"barriers": ALL_BARRIERS}),
    ("uncertainty_aware_sizing", {"sizing": "robust_fractional_kelly"}),
    ("causal_optimal_stopping", {"stopping": True}),
)

STAGES = tuple(
    [{"name": "harq_baseline", **BASE_DESIGN}]
    + [{"name": name, **BASE_DESIGN, **patch} for name, patch in INCREMENTS]
)


def sanitize(value):
    """JSON-safe evidence: non-finite numbers become null rather than crashing a run."""
    if isinstance(value, dict):
        return {str(k): sanitize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if np.isfinite(number) else None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, np.ndarray):
        return sanitize(value.tolist())
    return value


def atomic_json(path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_bytes(
        json.dumps(sanitize(value), indent=2, sort_keys=True, allow_nan=False).encode()
        + b"\n"
    )
    os.replace(temporary, path)


def _keep_mask(names: tuple[str, ...], keep: tuple[str, ...]) -> np.ndarray:
    return np.array(
        [any(n == k or n.startswith(k) for k in keep) for n in names], dtype=bool
    )


@dataclass(frozen=True)
class Fold:
    month: str
    train: np.ndarray
    test: np.ndarray


@dataclass
class FoldModel:
    """Every fitted object of one fold, kept so stages can share estimation work."""

    filtered: np.ndarray
    filter_variance: np.ndarray
    filter_parameters: dict
    vol_state: np.ndarray
    trend: np.ndarray
    sigma: dict[str, np.ndarray]
    scale_report: dict[str, dict]
    residual_variance: dict[str, float]
    drift: dict[str, np.ndarray]
    drift_used: dict[str, np.ndarray]
    drift_epistemic: dict[str, np.ndarray]
    drift_report: dict[str, dict]
    residual_report: dict[str, dict]


class Pipeline:
    """Shared causal estimation.  Stages differ only by which parts they switch on."""

    def __init__(self, state, contract: dict, *, draws: int, verbose: bool = True):
        self.state = state
        self.contract = contract
        self.draws = draws
        self.verbose = verbose
        self.costs = CostModel.from_contract(contract["economics"])
        self.primary = f"{int(contract['horizon']['primary_hours'])}h"
        self.horizons = dict(state.horizons)
        self.step = contract["decision_clock"]["cadence_seconds"] * 1000 // 5000
        self.times = state.times
        flat = state.flat
        repeat = lambda a: np.repeat(a[:, None], state.times, axis=1).reshape(-1)
        self.features = flat(state.features)
        self.names = state.names
        self.month = repeat(state.month)
        self.day = repeat(state.day_code)
        self.day_label = repeat(state.day_label)
        self.symbol = repeat(state.symbol_code)
        self.entry_ms = flat(state.entry_ms)
        self.at = np.tile(state.at, (state.groups, 1)).reshape(-1)
        self.available = {
            label: np.minimum(horizon, BUCKETS_PER_DAY - self.at)
            for label, horizon in self.horizons.items()
        }
        self.future = {k: flat(v) for k, v in state.future.items()}
        self.funding_sum = {k: flat(v) for k, v in state.funding_sum.items()}
        self.increments = {
            k: v.reshape(-1, v.shape[-1]) for k, v in state.increments.items()
        }
        self.columns = {name: self.features[:, i] for i, name in enumerate(state.names)}
        self._models: dict[tuple[str, bool, bool, bool], FoldModel] = {}
        self._pools: dict[tuple[str, str], object] = {}

    # ------------------------------------------------------------------ #
    def folds(self) -> list[Fold]:
        chronology = self.contract["chronology"]
        purge_ms = int(chronology["purge_hours"]) * 3_600_000
        out = []
        for month in chronology["test_months"]:
            test = self.month == month
            if not test.any():
                continue
            boundary = int(self.entry_ms[test].min())
            outcome_end = self.entry_ms + self.available[self.primary] * 5000
            train = (self.month < month) & (outcome_end + purge_ms <= boundary)
            if train.sum() < 2000:
                continue
            out.append(Fold(month=month, train=train, test=test))
        return out

    # ------------------------------------------------------------------ #
    def model(self, fold: Fold, stage: dict) -> FoldModel:
        key = (
            fold.month, stage["scale"], stage["latent"], stage["uncertainty"],
            stage["vol_state_drift"], stage["residual_ml"],
        )
        if key in self._models:
            return self._models[key]
        observed = self.state.column("lvar_5m")
        parameters = fit_filter(observed.reshape(-1)[fold.train])
        filtered, variance = run_filter(observed, parameters)
        filtered, variance = filtered.reshape(-1), variance.reshape(-1)
        # Without the latent filter the volatility state falls back to the observable
        # trailing log variance, so a design that drops the filter drops it everywhere.
        level = filtered if stage["latent"] else self.columns["lvar_1h"]
        reference = np.sort(level[fold.train])
        vol_state = np.clip(
            np.searchsorted(reference, level, side="right") / max(reference.size, 1),
            0.0, 1.0,
        )
        per_bucket = np.exp(level)
        trend = np.clip(
            0.5 * sum(
                self.columns[f"ret_{label}"] / np.sqrt(np.maximum(per_bucket * width, _EPS))
                for label, width in (("1h", 720), ("4h", 2880))
            ),
            -3.0, 3.0,
        )
        keep = HARQ_KEEP
        if stage["scale"] in ("latent", "full"):
            keep = keep + LATENT_KEEP
        if stage["scale"] == "full":
            keep = keep + FULL_KEEP
        mask = _keep_mask(self.names, keep)
        design = self.features[:, mask]
        names = tuple(n for n, m in zip(self.names, mask) if m)
        if stage["latent"]:
            design = np.concatenate(
                [design, filtered[:, None], np.log(np.maximum(variance, _EPS))[:, None]],
                axis=1,
            )
            names = names + ("filtered_state", "log_filter_variance")
        members = 48 if stage["uncertainty"] else 0
        sigma, scale_report, residual_variance = {}, {}, {}
        drift, drift_used, drift_epistemic = {}, {}, {}
        drift_report, residual_report = {}, {}
        for label in self.horizons:
            available = np.maximum(self.available[label], 1)
            target = np.log(np.maximum(self.future[f"rv_{label}"], _EPS) / available)
            penalty, penalty_report = select_penalty(
                design[fold.train], target[fold.train], self.day[fold.train]
            )
            fit = fit_ridge(
                design[fold.train], target[fold.train], names,
                penalty=penalty, blocks=self.day[fold.train], ensemble=0, seed=SEED,
            )
            resid = float(np.var(target[fold.train] - fit.predict(design[fold.train])))
            raw = np.sqrt(np.exp(fit.predict(design) + 0.5 * resid) * available)
            # sqrt(E[quadratic variation]) is not the sd of the horizon return, so the
            # scale is closed with one chronological factor: the training sd of the
            # standardised return.  Without it every barrier probability is biased.
            standardised_train = (
                self.future[f"return_{label}"][fold.train]
                / np.maximum(raw[fold.train], _EPS)
            )
            factor = float(np.std(standardised_train))
            factor = float(np.clip(factor if np.isfinite(factor) else 1.0, 0.5, 2.0))
            sigma[label] = raw * factor
            scale_report[label] = fit.as_dict() | {
                "scale_closure_factor": factor,
                "penalty_selection": penalty_report,
            }
            residual_variance[label] = resid
            standardised = self.future[f"return_{label}"] / np.maximum(sigma[label], _EPS)
            state_input = vol_state if stage["vol_state_drift"] else np.zeros_like(vol_state)
            drift_fit = fit_drift(
                trend[fold.train], state_input[fold.train], standardised[fold.train],
                shrinkage=40.0, blocks=self.day[fold.train], ensemble=members,
                seed=SEED + 1,
            )
            structural_drift = drift_fit.predict(trend, state_input)
            if members and drift_fit.ensemble.size:
                drift_epistemic[label] = drift_fit.predict_ensemble(
                    trend, state_input
                ).std(axis=0)
            else:
                drift_epistemic[label] = np.zeros_like(structural_drift)
            drift_report[label] = drift_fit.as_dict()
            correction = np.zeros_like(structural_drift)
            if stage["residual_ml"]:
                ml_names = (
                    "trend", "vol_state", "vol_expansion", "semivar_1h",
                    "jumpshare_15m", "ofi_notional_1h", "basis_deviation_bps",
                    "hours_to_flat",
                )
                ml_features = np.stack(
                    [trend, vol_state]
                    + [self.columns[n] for n in ml_names[2:]],
                    axis=-1,
                )
                booster = fit_boosted_residual(
                    ml_features[fold.train],
                    (standardised - structural_drift)[fold.train],
                    self.day[fold.train],
                    ml_names,
                )
                residual_report[label] = booster.as_dict()
                if booster.rounds:
                    correction = booster.predict(ml_features)
            drift[label] = structural_drift + correction
            drift_used[label] = (
                np.sign(drift[label])
                * np.maximum(np.abs(drift[label]) - drift_epistemic[label], 0.0)
                if stage["uncertainty"]
                else drift[label]
            )
        model = FoldModel(
            filtered=filtered,
            filter_variance=variance,
            filter_parameters=parameters.as_dict(),
            vol_state=vol_state,
            trend=trend,
            sigma=sigma,
            scale_report=scale_report,
            residual_variance=residual_variance,
            drift=drift,
            drift_used=drift_used,
            drift_epistemic=drift_epistemic,
            drift_report=drift_report,
            residual_report=residual_report,
        )
        self._models[key] = model
        return model

    # ------------------------------------------------------------------ #
    def structural_stress(self, fold: Fold, model: FoldModel, *, enabled: bool):
        stress = np.zeros(self.features.shape[0])
        if not enabled:
            return stress, {"enabled": False}
        label = self.primary
        residual = (
            self.future[f"return_{label}"] / np.maximum(model.sigma[label], _EPS)
            - model.drift[label]
        )
        boundary = cusum_boundary(
            residual[fold.train], drift=0.25, alarm_rate=0.05, seed=SEED + 3
        )
        scale = float(np.std(residual[fold.train])) or 1.0
        monitor = StructuralMonitor(drift=0.25, boundary=boundary, scale=scale)
        index = np.flatnonzero(fold.test)
        order = index[np.argsort(self.entry_ms[index], kind="stable")]
        settle_ms = self.entry_ms + self.available[label] * 5000
        pending: list[tuple[int, int]] = []
        cursor = 0
        for position in order:
            now = self.entry_ms[position]
            while cursor < len(pending) and pending[cursor][0] <= now:
                monitor.update(float(residual[pending[cursor][1]]))
                cursor += 1
            stress[position] = monitor.stress
            pending.append((int(settle_ms[position]), int(position)))
        return stress, {
            "enabled": True,
            "boundary": boundary,
            "residual_scale": scale,
            "breaks": monitor.breaks,
            "flat_share": float(np.mean(stress[fold.test] >= 1.0)),
        }

    def pool_for(self, fold: Fold, model: FoldModel, label: str):
        key = (fold.month, label)
        if key in self._pools:
            return self._pools[key]
        complete = fold.train & (self.available[label] == self.horizons[label])
        pool = build_shape_pool(
            self.increments[label][complete],
            model.vol_state[complete],
            model.sigma[label][complete],
            draws=max(384, self.draws),
            seed=SEED + 7,
        )
        self._pools[key] = pool
        return pool

    def barrier_family(self, fold: Fold, model: FoldModel, stage: dict):
        hard = float(self.contract["barriers"]["hard_maximum_loss_bps"])
        minimum = float(self.contract["barriers"]["minimum_stop_bps"])
        if tuple(stage["barriers"]) == ("hold_to_horizon",):
            return [BarrierFamily("hold_to_horizon", np.inf, np.inf, hard, minimum)]
        label = self.primary
        sigma = np.maximum(model.sigma[label], _EPS)
        mfe = self.future[f"mfe_{label}"] / sigma
        mae = -self.future[f"mae_{label}"] / sigma
        family = barrier_family_from_training(
            mfe[fold.train], mae[fold.train], self.contract
        )
        return [b for b in family if b.name in stage["barriers"]]

    def gaussian_ensemble(self, sigma, drift, available, label, seed):
        steps = self.horizons[label] // self.step
        rng = np.random.default_rng(seed)
        noise = rng.standard_normal((sigma.size, self.draws, steps)) / np.sqrt(steps)
        ramp = np.arange(1, steps + 1) / steps
        paths = sigma[:, None, None] * np.cumsum(noise, axis=2) + (
            drift * sigma
        )[:, None, None] * ramp[None, None, :]
        return PathEnsemble(
            paths=paths, available=np.maximum(available // self.step, 1)
        )


def _continuation_grid(pipeline: Pipeline, model: FoldModel) -> dict:
    """Continuation value in bps at every decision point, per remaining-horizon band.

    A checkpoint with ``tau`` buckets remaining is priced by the drift and scale laws
    whose *own* target horizon is the largest available one not exceeding ``tau``.  Those
    laws were fitted on outcomes measured forward from states exactly like the
    checkpoint's, which is what makes them legitimate continuation values rather than a
    reused entry model.

    The continuation value uses the *epistemically haircut* drift, exactly as entry does.
    Using the raw drift makes the rule fire on every noise-driven sign flip and destroys
    the position before its edge can accrue; requiring the adverse drift to survive its
    own posterior uncertainty is both consistent with entry and the correct treatment of
    an estimated continuation value.
    """
    primary = pipeline.horizons[pipeline.primary]
    ladder = sorted(
        (buckets, label) for label, buckets in pipeline.horizons.items() if buckets < primary
    )
    grid = {}
    for buckets, label in ladder:
        grid[buckets] = model.drift_used[label] * model.sigma[label] * 1e4
    return {"ladder": ladder, "value_bps": grid}


def run_stage(pipeline: Pipeline, stage: dict, folds: list[Fold]) -> dict:
    contract = pipeline.contract
    control, economics = contract["control"], contract["economics"]
    label = pipeline.primary
    cost = pipeline.costs.baseline_bps
    minimum_continuation = 0.0
    records: list[dict] = []
    diagnostics: list[dict] = []
    store: dict[str, list[np.ndarray]] = {
        k: [] for k in (
            "sigma", "outcome", "vol_state", "drift", "terminal_samples",
            "quantile_05", "quantile_25", "quantile_75", "quantile_95",
            "probability_up", "probability_win", "realised_win", "day",
            "gate_gross_bps", "gate_day", "gate_month", "gate_symbol",
        )
    }
    started = time.perf_counter()
    for fold in folds:
        model = pipeline.model(fold, stage)
        stress, stress_report = pipeline.structural_stress(
            fold, model, enabled=stage["uncertainty"]
        )
        sigma = model.sigma[label]
        drift_raw = model.drift[label]
        epistemic = model.drift_epistemic[label]
        drift_used = model.drift_used[label]
        gate = (
            fold.test
            & np.isfinite(sigma) & (sigma > 0)
            & (np.abs(drift_used) * sigma * 1e4 > cost)
            & (stress < 1.0)
        )
        index = np.flatnonzero(gate)
        if index.size == 0:
            diagnostics.append({"month": fold.month, "candidates": 0})
            continue
        pool = pipeline.pool_for(fold, model, label) if stage["path"] == "resampled" else None
        barriers = pipeline.barrier_family(fold, model, stage)
        available = pipeline.available[label][index]
        steps_available = np.maximum(available // pipeline.step, 1)
        if pool is not None:
            ensemble = simulate_paths(
                pool, sigma[index], drift_used[index], model.vol_state[index],
                steps_available, draws=pipeline.draws, seed=SEED + 11,
            )
        else:
            ensemble = pipeline.gaussian_ensemble(
                sigma[index], drift_used[index], available, label, SEED + 13
            )
        law = PathLaw(
            sigma=sigma[index],
            sigma_epistemic=np.sqrt(model.filter_variance[index]) / 2.0,
            drift=drift_raw[index],
            drift_epistemic=epistemic[index],
            drift_used=drift_used[index],
            vol_state=model.vol_state[index],
            jump_probability=np.clip(pipeline.columns["jumpshare_15m"][index], 0.0, 1.0),
            structural_stress=stress[index],
            ensemble=ensemble,
        )
        shrink = np.ones(index.size)
        if stage["uncertainty"]:
            shrink = 1.0 / (
                1.0 + epistemic[index] / np.maximum(np.abs(drift_used[index]), 1e-6)
            )
            shrink = shrink * (1.0 - np.clip(stress[index], 0.0, 1.0))
        sizing = SizingRule(
            name=stage["sizing"],
            kelly_fraction=float(control["kelly_fraction_cap"]),
            maximum_notional=float(economics["maximum_notional_usdt"]),
            target_sigma_bps=150.0,
        )
        capital = np.full(index.size, float(economics["starting_capital_usdt"]))
        quotes = []
        for barrier in barriers:
            for side in (1, -1):
                quotes.append(
                    quote_action(
                        law, barrier, side,
                        costs=pipeline.costs,
                        funding_sum=pipeline.funding_sum[label][index],
                        contract=contract,
                        sizing=sizing,
                        capital=capital,
                        epistemic_shrink=shrink,
                    )
                )
        stacked = np.stack([q.objective for q in quotes], axis=0)
        best = np.argmax(stacked, axis=0)
        value = np.take_along_axis(stacked, best[None, :], axis=0)[0]
        chosen = np.where(value > 0.0, best, -1)
        continuation = _continuation_grid(pipeline, model) if stage["stopping"] else None
        fold_records = _settle(
            pipeline, index, chosen, quotes, law, label, continuation,
            minimum_continuation,
        )
        records.extend(fold_records)
        outcome = pipeline.future[f"return_{label}"][index]
        terminal = ensemble.terminal()
        store["sigma"].append(law.sigma)
        store["outcome"].append(outcome)
        store["vol_state"].append(law.vol_state)
        store["drift"].append(law.drift)
        store["terminal_samples"].append(terminal)
        store["day"].append(pipeline.day[index])
        store["probability_up"].append((terminal > 0).mean(axis=1))
        # Every gated decision, not only the ones the one-position constraint let through.
        # The selected trades are the economics; the gated population is the statistics.
        store["gate_gross_bps"].append(np.sign(drift_used[index]) * outcome * 1e4)
        store["gate_day"].append(pipeline.day[index])
        store["gate_month"].append(pipeline.month[index])
        store["gate_symbol"].append(pipeline.symbol[index])
        for level, key in ((0.05, "quantile_05"), (0.25, "quantile_25"),
                           (0.75, "quantile_75"), (0.95, "quantile_95")):
            store[key].append(np.quantile(terminal, level, axis=1))
        taken = np.flatnonzero(chosen >= 0)
        if taken.size:
            # Reliability is scored on the event that actually pays: a favourable
            # realised payoff in trade orientation.  Scoring only take-profit hits would
            # be vacuous for the hold-to-horizon action, which has no take profit.
            store["probability_win"].append(
                np.array([quotes[chosen[p]].probability_favourable[p] for p in taken])
            )
            store["realised_win"].append(
                np.array([1.0 if r["gross_bps"] > 0 else 0.0 for r in fold_records])
            )
        diagnostics.append(
            {
                "month": fold.month,
                "train_points": int(fold.train.sum()),
                "test_points": int(fold.test.sum()),
                "candidates": int(index.size),
                "actionable": int(taken.size),
                "gate_share": float(index.size / max(int(fold.test.sum()), 1)),
                "scale": model.scale_report[label],
                "drift": model.drift_report[label],
                "filter": model.filter_parameters,
                "residual_log_variance": model.residual_variance[label],
                "shape_pool": pool.as_dict() if pool is not None else None,
                "barriers": [b.as_dict() for b in barriers],
                "structural": stress_report,
                "mean_drift_epistemic": float(epistemic[fold.test].mean()),
                "mean_notional": float(
                    np.mean([r["notional"] for r in fold_records]) if fold_records else 0.0
                ),
            }
        )
        if pipeline.verbose:
            print(
                f"  [{stage['name']}] {fold.month} gate={index.size} "
                f"taken={taken.size} {time.perf_counter() - started:.1f}s",
                flush=True,
            )
    selected = select_non_overlapping(records)
    return {
        "stage": stage["name"],
        "design": {k: (list(v) if isinstance(v, tuple) else v) for k, v in stage.items()},
        "folds": diagnostics,
        "records": selected,
        "candidate_records": len(records),
        "predictive": {
            k: (np.concatenate(v) if v else np.zeros((0,) if k != "terminal_samples" else (0, 1)))
            for k, v in store.items()
        },
        "seconds": time.perf_counter() - started,
    }


def _settle(pipeline, index, chosen, quotes, law, label, continuation, minimum_continuation):
    """Resolve every taken action against the realised five-minute path, causally."""
    step = pipeline.step
    primary = pipeline.horizons[label]
    increments = pipeline.increments[label][index]
    realised = np.cumsum(increments, axis=1)
    available = np.maximum(pipeline.available[label][index] // step, 1)
    records = []
    for position in np.flatnonzero(chosen >= 0):
        quote = quotes[chosen[position]]
        side = quote.side
        take = float(quote.take_profit[position])
        stop = float(quote.stop_loss[position])
        steps = int(available[position])
        path = realised[position, :steps] * side
        flat_index = int(index[position])
        group, slot = divmod(flat_index, pipeline.times)
        exit_step, reason = steps - 1, "horizon_or_daily_flat"
        gross = float(path[-1])
        for k in range(steps):
            if np.isfinite(take) and path[k] >= take:
                gross, exit_step, reason = take, k, "take_profit"
                break
            if path[k] <= -stop:
                gross, exit_step, reason = -stop, k, "stop_loss"
                break
            if continuation is not None and k < steps - 1:
                remaining = primary - (k + 1) * step
                usable = [b for b, _ in continuation["ladder"] if b <= remaining]
                if usable:
                    checkpoint = group * pipeline.times + slot + (k + 1)
                    if checkpoint < pipeline.features.shape[0] and (
                        slot + k + 1 < pipeline.times
                    ):
                        value = side * continuation["value_bps"][max(usable)][checkpoint]
                        if value < minimum_continuation:
                            gross, exit_step, reason = (
                                float(path[k]), k, "continuation_exit"
                            )
                            break
        exit_buckets = (exit_step + 1) * step
        funding = float(pipeline.funding_sum[label][flat_index])
        if reason != "horizon_or_daily_flat":
            funding *= (exit_step + 1) / max(steps, 1)
        records.append(
            {
                "entry_ms": int(pipeline.entry_ms[flat_index]),
                "exit_ms": int(pipeline.entry_ms[flat_index] + exit_buckets * 5000),
                "day": str(pipeline.day_label[flat_index]),
                "month": str(pipeline.month[flat_index]),
                "symbol_code": int(pipeline.symbol[flat_index]),
                "symbol": SYMBOL_NAMES[int(pipeline.symbol[flat_index])],
                "side": int(side),
                "barrier": quote.barrier,
                "notional": float(quote.notional[position]),
                "gross_bps": float(gross * 1e4),
                "funding_rate_sum": funding,
                "exit_reason": reason,
                "holding_minutes": float(exit_buckets * 5 / 60.0),
                "objective": float(quote.objective[position]),
                "expected_net_bps": float(quote.expected_net_bps[position]),
                "sigma_bps": float(law.sigma[position] * 1e4),
                "drift_sigma_units": float(law.drift[position]),
                "drift_epistemic": float(law.drift_epistemic[position]),
                "vol_state": float(law.vol_state[position]),
                "jump_probability": float(law.jump_probability[position]),
                "structural_stress": float(law.structural_stress[position]),
                "probability_win": float(quote.probability_win[position]),
                "probability_loss": float(quote.probability_loss[position]),
                "probability_favourable": float(quote.probability_favourable[position]),
                "probability_neither": float(quote.probability_neither[position]),
                "expected_hitting_minutes": float(
                    quote.expected_hitting_steps[position] * 5.0
                ),
                "expected_shortfall": float(quote.expected_shortfall[position]),
                "take_profit_bps": float(take * 1e4) if np.isfinite(take) else None,
                "stop_loss_bps": float(stop * 1e4),
                "selection_score": float(quote.objective[position]),
            }
        )
    return records


def calibration_report(predictive: dict) -> dict:
    """Probabilistic truth of the predictive law, before any economic selection."""
    outcome = predictive["outcome"]
    if outcome.size == 0:
        return {"n": 0}
    samples = predictive["terminal_samples"]
    sigma = predictive["sigma"]
    day = predictive["day"]
    crps = cal.continuous_ranked_probability_score(samples, outcome)
    reference = np.random.default_rng(SEED).standard_normal(samples.shape) * sigma[:, None]
    crps_reference = cal.continuous_ranked_probability_score(reference, outcome)
    pit = cal.probability_integral_transform(samples, outcome)
    report = {
        "n": int(outcome.size),
        "crps_bps": float(crps.mean() * 1e4),
        "crps_bps_zero_drift_gaussian": float(crps_reference.mean() * 1e4),
        "crps_skill_vs_gaussian": float(1.0 - crps.mean() / max(crps_reference.mean(), _EPS)),
        "log_score": float(cal.log_predictive_score(samples, outcome).mean()),
        "pit": cal.pit_uniformity(pit),
        "coverage_50": cal.interval_coverage(
            predictive["quantile_25"], predictive["quantile_75"], outcome, 0.50
        ),
        "coverage_90": cal.interval_coverage(
            predictive["quantile_05"], predictive["quantile_95"], outcome, 0.90
        ),
        "tail_05": cal.tail_exceedance(predictive["quantile_05"], outcome, 0.05),
        "tail_95": cal.tail_exceedance(predictive["quantile_95"], outcome, 0.95),
        "quantile_loss_05": cal.quantile_loss(predictive["quantile_05"], outcome, 0.05),
        "quantile_loss_50_bps": float(
            cal.quantile_loss(np.quantile(samples, 0.5, axis=1), outcome, 0.5) * 1e4
        ),
        "quantile_loss_95": cal.quantile_loss(predictive["quantile_95"], outcome, 0.95),
        "direction_reliability": cal.reliability(
            predictive["probability_up"], (outcome > 0).astype(float)
        ),
        "scale_by_regime": cal.scale_calibration_by_regime(
            sigma, outcome, predictive["vol_state"]
        ),
        "standardised_residual": {
            "sd": float(np.std(outcome / np.maximum(sigma, _EPS))),
            "mean": float(np.mean(outcome / np.maximum(sigma, _EPS))),
            "kurtosis": float(
                np.mean(((outcome / np.maximum(sigma, _EPS)) - np.mean(outcome / np.maximum(sigma, _EPS))) ** 4)
                / max(np.var(outcome / np.maximum(sigma, _EPS)) ** 2, _EPS)
            ),
        },
        "sigma_forecast_inference": cal.block_bootstrap_mean(
            np.abs(outcome) * 1e4, day, seed=SEED
        ),
    }
    win = predictive["probability_win"]
    realised = predictive["realised_win"]
    if win.size and realised.size == win.size:
        usable = np.isfinite(realised)
        report["barrier_reliability"] = cal.reliability(win[usable], realised[usable])
    else:
        report["barrier_reliability"] = {"n": 0}
    return report


def gate_population_report(predictive: dict, cost_bps: float) -> dict:
    """Statistical power lives in every gated decision, not in the selected trade list.

    The one-position, mandatory-daily-flat constraint keeps only a few dozen trades, which
    is far too few to establish anything.  The gate population is the same policy evaluated
    at every eligible decision time, so its day-clustered inference is the honest measure
    of whether the drift the policy trades on is real.
    """
    gross = predictive.get("gate_gross_bps")
    if gross is None or gross.size == 0:
        return {"n": 0}
    day = predictive["gate_day"]
    month = predictive["gate_month"]
    symbol = predictive["gate_symbol"]
    inference = cal.block_bootstrap_mean(gross, day, seed=SEED + 21)
    net = gross - cost_bps
    by_month = {}
    for value in np.unique(month):
        mask = month == value
        by_month[str(value)] = {
            "n": int(mask.sum()),
            "gross_bps": float(gross[mask].mean()),
            "net_bps": float(net[mask].mean()),
        }
    by_symbol = {}
    for value in np.unique(symbol):
        mask = symbol == value
        by_symbol[SYMBOL_NAMES[int(value)]] = {
            "n": int(mask.sum()),
            "gross_bps": float(gross[mask].mean()),
            "net_bps": float(net[mask].mean()),
            "t": cal.block_bootstrap_mean(gross[mask], day[mask], replicates=1500,
                                          seed=SEED + 22)["t"],
        }
    return {
        "n": int(gross.size),
        "independent_days": int(np.unique(day).size),
        "gross_expectancy_bps": inference["mean"],
        "gross_t_day_clustered": inference["t"],
        "gross_p05_bps": inference["p05"],
        "gross_p95_bps": inference["p95"],
        "net_expectancy_bps": float(net.mean()),
        "cost_bps": cost_bps,
        "share_positive": float(np.mean(gross > 0)),
        "share_covering_cost": float(np.mean(gross > cost_bps)),
        "positive_months": int(sum(v["net_bps"] > 0 for v in by_month.values())),
        "by_month": by_month,
        "by_symbol": by_symbol,
    }


def _naive_benchmarks(pipeline: Pipeline, folds: list[Fold]) -> dict:
    """Always-long, always-short and unconditional-momentum comparators.

    The 42 regime-sampled days carry a large alternating monthly drift, so a candidate
    that merely inherits a directional tilt must be visible as such.
    """
    label = pipeline.primary
    universe: dict[str, list[dict]] = {"always_long": [], "always_short": [],
                                       "unconditional_momentum": []}
    test = np.zeros(pipeline.features.shape[0], dtype=bool)
    for fold in folds:
        test |= fold.test
    index = np.flatnonzero(test)
    trend_sign = np.sign(pipeline.columns["ret_1h"])
    for name in universe:
        for position in index:
            if name == "always_long":
                side = 1
            elif name == "always_short":
                side = -1
            else:
                side = int(trend_sign[position]) or 1
            gross = side * pipeline.future[f"return_{label}"][position] * 1e4
            universe[name].append(
                {
                    "entry_ms": int(pipeline.entry_ms[position]),
                    "exit_ms": int(
                        pipeline.entry_ms[position]
                        + pipeline.available[label][position] * 5000
                    ),
                    "day": str(pipeline.day_label[position]),
                    "month": str(pipeline.month[position]),
                    "symbol_code": int(pipeline.symbol[position]),
                    "symbol": SYMBOL_NAMES[int(pipeline.symbol[position])],
                    "side": side,
                    "barrier": "hold_to_horizon",
                    "notional": 100.0,
                    "gross_bps": float(gross),
                    "funding_rate_sum": float(pipeline.funding_sum[label][position]),
                    "exit_reason": "horizon_or_daily_flat",
                    "holding_minutes": float(
                        pipeline.available[label][position] * 5 / 60.0
                    ),
                    "objective": 0.0,
                    "selection_score": 0.0,
                }
            )
    return {
        name: select_non_overlapping(rows) for name, rows in universe.items()
    }


def export_evidence() -> dict:
    """Write the compact in-repository evidence record from the full research result."""
    result = json.loads(
        (research_root() / "historical_result.json").read_text(encoding="utf-8")
    )
    final = result["final_evaluation"]
    keep = (
        "closed_trades", "long_count", "short_count", "trading_days", "gross_pnl",
        "gross_expectancy_bps", "net_pnl", "adverse_cost_net_pnl", "profit_factor",
        "maximum_drawdown", "positive_test_months", "net_by_month", "net_by_symbol",
        "net_without_best_month", "net_without_best_symbol", "net_without_best_day",
        "exit_reasons", "mean_holding_minutes", "certainty_equivalent_usdt",
        "acceptance_checks", "eligible_for_shadow",
    )
    compact = {
        "schema": "b30-compact-historical-result-v1",
        "mission": "B30",
        "created_utc": result["created_utc"],
        "authority": "USER 2026-07-30; Claude Code scientific ownership",
        "contract_sha256": result["contract_sha256"],
        "source_sha256": result["source_sha256"],
        "result_sha256": result["result_sha256"],
        "dataset": {
            key: result["dataset"][key]
            for key in (
                "dataset_id", "dataset_file_sha256", "source_manifest_sha256",
                "symbols", "days", "decision_points",
                "decision_points_per_day_symbol", "features", "primary_horizon",
            )
        },
        "data_quality": {
            key: result["dataset"]["quality"][key]
            for key in (
                "stale_perp_bucket_share", "median_perp_event_age_ms",
                "p99_perp_event_age_ms", "max_perp_event_age_ms",
                "historical_receive_time", "exchange_timestamp_resolution",
            )
        },
        "chronology": result["chronology"],
        "ablation_protocol": result["ablation_protocol"],
        "component_selection": {
            key: result["component_selection"][key]
            for key in (
                "designs_trialled_on_selection_months", "elimination_rounds_used",
                "elimination_converged", "kept_components", "killed_components",
                "mandatory_components", "selection_pressure_note",
            )
        },
        "kept_design": result["kept_design"],
        "economic_ablation_on_selection_months": [
            {k: row.get(k) for k in ("stage", "phase", "kept", "closed_trades",
                                     "gross_pnl", "net_pnl", "adverse_cost_net_pnl",
                                     "profit_factor", "eligible_for_shadow")}
            for row in result["economic_ablation"]
            if row.get("phase") == "cumulative"
        ],
        "final_evaluation": {k: final.get(k) for k in keep},
        "final_evaluation_risk_of_ruin": final.get("risk_of_ruin"),
        "evaluation_reference_designs": {
            name: {k: row.get(k) for k in (
                "closed_trades", "gross_pnl", "net_pnl", "adverse_cost_net_pnl",
                "profit_factor", "gross_expectancy_bps",
            )}
            for name, row in result["evaluation_reference_designs"].items()
        },
        "gate_population_on_evaluation_months": {
            name: result["gate_population"][name]
            for name in list(result["evaluation_reference_designs"])
            + ["selected_candidate_evaluation"]
            if name in result["gate_population"]
        },
        "horizon_stability_on_evaluation_months": result["horizon_stability"],
        "concentration_and_stress": result["concentration_and_stress"],
        "naive_benchmarks": result["naive_benchmarks"],
        "calibration_of_selected_design": {
            key: result["calibration"]["selected_candidate_evaluation"][key]
            for key in (
                "n", "crps_bps", "crps_skill_vs_gaussian", "pit", "coverage_50",
                "coverage_90", "tail_05", "tail_95", "direction_reliability",
                "scale_by_regime", "standardised_residual",
            )
        },
        "long_history_priors": result["long_history_priors"],
        "realised_measure_definitions": result["realised_measure_definitions"],
        "selected_stage": result["selected_stage"],
        "shadow_state": "NOT_STARTED_ECONOMIC_NO_PASS",
        "demo_state": "BLOCKED_ECONOMIC_NO_PASS",
        "profitable_strategy_demonstrated": False,
        "orders_transmitted": False,
        "mainnet_authenticated": False,
        "real_money": False,
        "credentials_used": False,
        "sealed_splits_opened": [],
        "b27_prospective_outcomes_used": False,
        "final_status": result["final_state"],
    }
    compact["compact_sha256"] = sha256_bytes(canonical_bytes(sanitize(compact)))
    atomic_json(
        Path(__file__).resolve().parents[1] / "docs" / "evidence"
        / "B30_HISTORICAL_RESULT.json",
        compact,
    )
    return compact


def _horizon_stability(pipeline: Pipeline, folds: list[Fold], design: dict) -> dict:
    """The same law evaluated at every horizon in the envelope, at the gate level.

    The primary horizon was fixed in advance from the cost geometry, so this table exists
    to show whether the mechanism is a horizon-specific accident or a coherent effect that
    strengthens with horizon exactly as a fixed cost against a sqrt(H) payoff predicts.
    """
    stage = {"name": "horizon_stability", **design}
    cost = pipeline.costs.baseline_bps
    out = {}
    for label in sorted(pipeline.horizons, key=lambda k: pipeline.horizons[k]):
        gross, day, symbol = [], [], []
        for fold in folds:
            model = pipeline.model(fold, stage)
            sigma = model.sigma[label]
            used = model.drift_used[label]
            gate = (
                fold.test & np.isfinite(sigma) & (sigma > 0)
                & (np.abs(used) * sigma * 1e4 > cost)
            )
            index = np.flatnonzero(gate)
            if index.size == 0:
                continue
            gross.append(
                np.sign(used[index]) * pipeline.future[f"return_{label}"][index] * 1e4
            )
            day.append(pipeline.day[index])
            symbol.append(pipeline.symbol[index])
        if not gross:
            out[label] = {"n": 0}
            continue
        gross = np.concatenate(gross)
        day = np.concatenate(day)
        symbol = np.concatenate(symbol)
        inference = cal.block_bootstrap_mean(gross, day, replicates=1500, seed=SEED + 31)
        out[label] = {
            "n": int(gross.size),
            "gross_expectancy_bps": inference["mean"],
            "gross_t_day_clustered": inference["t"],
            "gross_p05_bps": inference["p05"],
            "net_expectancy_bps": float(gross.mean() - cost),
            "cost_bps": cost,
            "share_covering_cost": float(np.mean(gross > cost)),
            "by_symbol_gross_bps": {
                SYMBOL_NAMES[int(value)]: float(gross[symbol == value].mean())
                for value in np.unique(symbol)
            },
        }
    return out


def run_experiment(*, draws: int = 384, stages=None, verbose: bool = True) -> dict:
    """Execute the full chronological ablation and write compact evidence."""
    contract = load_contract()
    panel = load_event_panel(verify=True)
    quality = event_quality(panel)
    priors = load_long_history_priors()
    if verbose:
        print("building causal decision state ...", flush=True)
    state = build_state(panel, contract)
    pipeline = Pipeline(state, contract, draws=draws, verbose=verbose)
    folds = pipeline.folds()
    if not folds:
        raise RuntimeError("no admissible chronological folds")
    ablation, calibrations, reports, gates = [], {}, {}, {}
    increments = (
        INCREMENTS
        if stages is None
        else tuple((n, p) for n, p in INCREMENTS if n in set(stages))
    )

    selection_folds = [
        f for f in folds if f.month in contract["chronology"]["design_selection_months"]
    ]
    evaluation_folds = [
        f for f in folds if f.month in contract["chronology"]["evaluation_months"]
    ]
    if not selection_folds or not evaluation_folds:
        raise RuntimeError("the nested chronology has an empty phase")

    def trial(name: str, design: dict, fold_set: list[Fold] | None = None) -> dict:
        stage = {"name": name, **design}
        if verbose:
            print(f"stage {name}", flush=True)
        output = run_stage(pipeline, stage, fold_set if fold_set is not None else folds)
        calibrations[name] = calibration_report(output["predictive"])
        report = evaluate(
            output["records"], contract, stage=name, seed=SEED,
            calibration=calibrations[name],
        )
        gates[name] = gate_population_report(
            output["predictive"], pipeline.costs.baseline_bps
        )
        reports[name] = report
        row = {k: v for k, v in report.items() if k != "trades"}
        row["candidate_records"] = output["candidate_records"]
        row["seconds"] = output["seconds"]
        row["folds"] = output["folds"]
        row["gate_population"] = gates[name]
        row["design"] = {
            k: (list(v) if isinstance(v, tuple) else v) for k, v in design.items()
        }
        ablation.append(row)
        if verbose:
            print(
                f"  -> trades={report['closed_trades']} "
                f"gross={report['gross_pnl']:+.3f} net={report['net_pnl']:+.3f} "
                f"adverse={report['adverse_cost_net_pnl']:+.3f} "
                f"pf={report['profit_factor']}",
                flush=True,
            )
        return row

    def compose(active: list[str]) -> dict:
        design = dict(BASE_DESIGN)
        for name, patch in INCREMENTS:
            if name in active:
                design = design | patch
        return design

    def gates_pass(name: str) -> bool:
        return all(
            (reports[name].get("calibration_gates") or {}).get(key, False)
            for key in (
                "interval_calibration_acceptable",
                "direction_calibration_acceptable",
            )
        )

    # ---- phase one: the coherent cumulative progression, on selection months only ----
    base_row = trial("harq_baseline", dict(BASE_DESIGN), selection_folds)
    base_row["phase"] = "cumulative"
    base_row["kept"] = True
    active = [name for name, _ in increments]
    for position, (name, _) in enumerate(increments):
        row = trial(name, compose(active[: position + 1]), selection_folds)
        row["phase"] = "cumulative"
        row["kept"] = True
    incumbent = ablation[-1]

    # ---- phase two: backward elimination, still on selection months only ----
    kill_log = []
    maximum_rounds = int(contract["ablation"]["elimination_rounds_maximum"])
    mandatory = set(contract["ablation"]["mandatory_components"])
    converged = False
    rounds_used = 0
    for elimination_round in range(1, maximum_rounds + 1):
        rounds_used = elimination_round
        best_row, best_name, best_active = None, None, None
        for name in [n for n in active if n not in mandatory]:
            trimmed = [other for other in active if other != name]
            label = f"without_{name}_r{elimination_round}"
            row = trial(label, compose(trimmed), selection_folds)
            row["phase"] = f"elimination_round_{elimination_round}"
            row["removed_component"] = name
            row["kept"] = False
            improves = row["adverse_cost_net_pnl"] > incumbent["adverse_cost_net_pnl"]
            kill_log.append(
                {
                    "round": elimination_round,
                    "removed": name,
                    "adverse_cost_net_pnl_without_it": row["adverse_cost_net_pnl"],
                    "incumbent_adverse_cost_net_pnl": incumbent["adverse_cost_net_pnl"],
                    "calibration_gates_pass_reported_only": gates_pass(label),
                    "removal_helps": bool(improves),
                }
            )
            if improves and (
                best_row is None
                or row["adverse_cost_net_pnl"] > best_row["adverse_cost_net_pnl"]
            ):
                best_row, best_name, best_active = row, name, trimmed
        if best_row is None:
            converged = True
            rounds_used = elimination_round - 1
            if verbose:
                print(
                    f"backward elimination converged after {rounds_used} removals",
                    flush=True,
                )
            break
        best_row["kept"] = True
        active = best_active
        incumbent = best_row
        if verbose:
            print(f"round {elimination_round}: killed {best_name}", flush=True)
    kept_design = compose(active)
    killed = [name for name, _ in INCREMENTS if name not in active]
    designs_trialled = len(ablation)

    # ---- phase three: one evaluation of the surviving design, on unseen months ----
    if verbose:
        print(
            f"phase three: evaluating the surviving design on "
            f"{','.join(f.month for f in evaluation_folds)}",
            flush=True,
        )
    final_name = "selected_candidate_evaluation"
    final_row = trial(final_name, kept_design, evaluation_folds)
    final_row["phase"] = "evaluation"
    final_row["kept"] = True
    # Reference designs fixed a priori, evaluated on the same clean window purely to
    # localise any failure.  They are reported, never chosen: the candidate is whatever
    # backward elimination produced, and picking a reference design after seeing these
    # numbers would reintroduce exactly the selection the nested protocol removes.
    reference_designs = {
        "reference_base_design": dict(BASE_DESIGN),
        "reference_complete_cumulative_design": compose([n for n, _ in INCREMENTS]),
        "reference_drift_only_no_control_layer": compose(
            ["latent_stochastic_volatility", "event_intensity_scale",
             "volatility_state_drift", "uncertainty_decomposition"]
        ),
    }
    references = {}
    for name, design in reference_designs.items():
        row = trial(name, design, evaluation_folds)
        row["phase"] = "evaluation_reference"
        row["kept"] = False
        row["is_candidate"] = False
        references[name] = {
            k: v for k, v in row.items() if k not in {"folds", "design"}
        }
    benchmarks = benchmark(
        _naive_benchmarks(pipeline, evaluation_folds), contract
    )
    horizon_stability = _horizon_stability(pipeline, evaluation_folds, kept_design)
    selected = final_name if final_row.get("eligible_for_shadow") else None
    stress_report = stress(reports[final_name]["trades"], contract)
    payload = {
        "schema": "b30-volatility-first-historical-result-v1",
        "mission": "B30",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "dataset": {
            "dataset_id": panel.dataset_id,
            "dataset_file_sha256": panel.dataset_file_sha256,
            "source_manifest_sha256": panel.source_manifest_sha256,
            "symbols": list(panel.symbols),
            "days": list(panel.days),
            "decision_points": int(pipeline.features.shape[0]),
            "decision_points_per_day_symbol": int(state.times),
            "features": len(state.names),
            "primary_horizon": pipeline.primary,
            "quality": quality,
        },
        "long_history_priors": priors,
        "realised_measure_definitions": realised_measure_definitions(),
        "chronology": {
            "folds": [f.month for f in folds],
            "train_points": [int(f.train.sum()) for f in folds],
            "test_points": [int(f.test.sum()) for f in folds],
            "purge_hours": contract["chronology"]["purge_hours"],
            "design_selection_months": [f.month for f in selection_folds],
            "evaluation_months": [f.month for f in evaluation_folds],
        },
        "ablation_protocol": contract["ablation"],
        "economic_ablation": ablation,
        "component_selection": {
            "designs_trialled_on_selection_months": designs_trialled,
            "elimination_rounds_used": rounds_used,
            "elimination_converged": converged,
            "kept_components": active,
            "killed_components": killed,
            "mandatory_components": sorted(mandatory),
            "kill_log": kill_log,
            "selection_pressure_note": (
                f"{designs_trialled} designs were scored on the design-selection months, "
                "so their reported economics are selected and must not be read as clean "
                "out-of-sample results. Only the evaluation-month row is unselected."
            ),
        },
        "kept_design": {
            k: (list(v) if isinstance(v, tuple) else v) for k, v in kept_design.items()
        },
        "calibration": calibrations,
        "gate_population": gates,
        "naive_benchmarks": benchmarks,
        "horizon_stability": horizon_stability,
        "concentration_and_stress": stress_report,
        "selected_stage": selected,
        "final_evaluation": {
            k: v for k, v in final_row.items() if k not in {"folds", "design"}
        },
        "evaluation_reference_designs": references,
        "final_state": (
            "B30_SHADOW_RUNNING_NET_POSITIVE_HISTORICALLY"
            if selected
            else "B30_ECONOMIC_NO_PASS"
        ),
        "profitable_strategy_demonstrated": False,
        "orders_transmitted": False,
        "mainnet_authenticated": False,
        "real_money": False,
        "sealed_splits_opened": [],
        "b27_prospective_outcomes_used": False,
    }
    payload = sanitize(payload)
    payload["result_sha256"] = sha256_bytes(canonical_bytes(payload))
    atomic_json(research_root() / "historical_result.json", payload)
    # Always rewritten, with an explicit acceptance flag, so a stale file from an earlier
    # run can never be mistaken for an accepted candidate.
    atomic_json(
        research_root() / "evaluation_trades.json",
        {
            "stage": final_name,
            "accepted": bool(selected),
            "final_state": payload["final_state"],
            "trades": reports[final_name]["trades"],
        },
    )
    return payload
