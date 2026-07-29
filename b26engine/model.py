"""Nested multi-horizon experts and the B26 causal mixture router."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from b25engine.distribution import (
    B25DistributionError,
    ResidualLaw,
    fit_mean_model,
    fit_scale_model,
    week_clusters,
)
from b25engine.folds import Fold, decision_indices
from b25engine.model import (
    forward_open_return,
    scale_design,
    stack_features,
    stride_cap,
)
from b25engine.replay import SignalBundle

from .regime import REGIMES
from .router import RouterFit, apply_router, fit_router
from .survival import competing_hazards
from .terminal import executable_next_open, safe_horizon_outcomes

HORIZONS = (16, 32, 48, 92)
MAXIMUM_FIT_DECISION_BARS = 20_000


@dataclass(frozen=True)
class Expert:
    expert_id: str
    family: str
    mechanism: str
    features: tuple[str, ...]
    ridge: float
    availability: str
    promoted: bool = True
    notes: str = ""

    def as_dict(self) -> dict:
        return {
            "expert_id": self.expert_id,
            "family": self.family,
            "mechanism": self.mechanism,
            "features": list(self.features),
            "ridge": self.ridge,
            "availability": self.availability,
            "own_oof_predictions": True,
            "promoted": self.promoted,
            "notes": self.notes,
        }


EXPERTS = (
    Expert(
        "E1_STOCHASTIC_STATE_SPACE",
        "STOCHASTIC_STATE_SPACE",
        "filtered idiosyncratic drift and dynamic factor uncertainty",
        (
            "idiosyncratic_drift_24h",
            "idiosyncratic_drift_uncertainty",
            "innovation_z",
            "beta_state_uncertainty",
            "residual_momentum_4h",
            "residual_momentum_12h",
            "ewma_vol_24h",
        ),
        100.0,
        "CORE_MULTIYEAR",
    ),
    Expert(
        "E2_TREND_BREAKOUT",
        "TREND_BREAKOUT",
        "same-horizon directional persistence plus expansion and breakout",
        (
            "return_4h",
            "return_8h",
            "return_12h",
            "return_24h",
            "directional_efficiency_4h",
            "directional_efficiency_12h",
            "directional_efficiency_24h",
            "return_acceleration_4h_12h",
            "range_expansion_z",
            "break_intensity",
        ),
        120.0,
        "CORE_MULTIYEAR",
    ),
    Expert(
        "E3_MEAN_REVERSION",
        "MEAN_REVERSION",
        "extreme factor residuals and innovations revert toward local equilibrium",
        (
            "innovation_z",
            "xs_innovation_z",
            "xs_residual_momentum_4h",
            "xs_residual_momentum_12h",
            "vol_compression",
            "sign_entropy_24h",
            "range_mean_4h",
        ),
        100.0,
        "CORE_MULTIYEAR",
    ),
    Expert(
        "E4_DERIVATIVES_POSITIONING",
        "DERIVATIVES_POSITIONING",
        "price/OI divergence, positioning crowding, funding and basis identify "
        "new risk, covering and squeeze pressure",
        (
            "oi_change_4h",
            "oi_change_24h",
            "oi_price_divergence_4h",
            "oi_value_surprise",
            "top_account_positioning_z",
            "top_position_positioning_z",
            "global_positioning_z",
            "taker_ratio_z",
            "funding_mean_24h",
            "basis_mark_index",
        ),
        180.0,
        "CORE_MULTIYEAR_ORTHOGONAL_FROM_2020_09_WHERE_OBSERVED",
    ),
    Expert(
        "E5_ORDER_FLOW_PROXY",
        "ORDER_FLOW",
        "aggregate taker-flow persistence and liquidity shocks proxy pressure; "
        "book/queue features remain out of historical domain",
        (
            "flow_imbalance_4h",
            "flow_imbalance_12h",
            "flow_persistence",
            "xs_flow_imbalance_4h",
            "quote_surprise",
            "liquidity_deterioration",
            "range_mean_4h",
        ),
        100.0,
        "CORE_MULTIYEAR_AGGREGATE_ONLY",
    ),
    Expert(
        "E6_NONLINEAR_TABULAR",
        "NONLINEAR_TABULAR",
        "fixed bounded nonlinear basis captures saturation without a hidden "
        "hyperparameter search",
        (
            "innovation_z",
            "oi_price_divergence_4h",
            "taker_ratio_z",
            "range_expansion_z",
            "tanh_innovation_z",
            "tanh_xs_residual_momentum_12h",
            "tanh_oi_price_divergence_4h",
            "tanh_taker_ratio_z",
            "tanh_range_expansion_z",
        ),
        220.0,
        "MIXED_CORE_AND_ORTHOGONAL",
    ),
    Expert(
        "E7_CROSS_ASSET_FACTOR",
        "CROSS_ASSET_DYNAMIC_FACTOR",
        "dynamic BTC/ETH betas and cross-sectional residual strength isolate "
        "relative rather than market-wide movement",
        (
            "beta_btc_dynamic",
            "beta_eth_dynamic",
            "beta_state_uncertainty",
            "xs_residual_momentum_4h",
            "xs_residual_momentum_12h",
            "xs_residual_momentum_24h",
            "xs_vol_compression",
        ),
        140.0,
        "CORE_MULTIYEAR",
    ),
    Expert(
        "E8_OPTIONS_VOLATILITY",
        "OPTIONS_IMPLIED_VOLATILITY",
        "implied-volatility repricing conditions continuation and tail risk",
        (
            "btc_bvol_z",
            "eth_bvol_z",
            "vol_compression",
            "vol_of_vol",
            "range_expansion_z",
            "down_up_semivariance_ratio_24h",
        ),
        140.0,
        "ENHANCED_HISTORICAL_FROM_2023_06_20",
    ),
)


# Structural prior, not fitted to realised outer-fold P&L.  TRANSITION and
# UNKNOWN are deliberately out of domain for every expert; STRESS is observed
# for diagnostics but non-tradable in the replay context.
COMPATIBILITY = np.asarray(
    [
        [0.8, 1.0, 0.2, 0.7, 0.7, 0.6, 0.8, 0.4],  # TREND_UP
        [0.8, 1.0, 0.2, 0.7, 0.7, 0.6, 0.8, 0.4],  # TREND_DOWN
        [0.7, 0.2, 1.0, 0.7, 0.8, 0.7, 0.7, 0.5],  # RANGE
        [0.8, 1.0, 0.1, 1.0, 0.9, 0.7, 0.8, 0.8],  # BREAKOUT
        [0.7, 0.8, 0.2, 0.8, 0.7, 0.8, 0.6, 1.0],  # VOL EXPANSION
        [0.2, 0.2, 0.0, 0.4, 0.2, 0.3, 0.2, 0.8],  # STRESS
        [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],  # TRANSITION
        [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],  # UNKNOWN
    ],
    dtype=np.float64,
)

VARIANT_IDS = (
    "B26-C1-BEST-FIXED-EXPERT",
    "B26-C2-SIMPLE-AVERAGE-MOE",
    "B26-C3-REGIME-MOE-CORE",
    "B26-C4-ORTHOGONAL-REGIME-MOE",
    "B26-A1-WITHOUT-INNER-BEST-EXPERT",
)
CONFIRMATION_CANDIDATE = "B26-C4-ORTHOGONAL-REGIME-MOE"


@dataclass
class _Forecasts:
    mu: np.ndarray
    se: np.ndarray
    sigma: np.ndarray
    available: np.ndarray
    diagnostics: list[dict] = field(default_factory=list)


def _empty_forecasts(observations: int) -> _Forecasts:
    shape = (len(HORIZONS), len(EXPERTS), observations)
    return _Forecasts(
        mu=np.full(shape, np.nan),
        se=np.full(shape, np.nan),
        sigma=np.full(shape, np.nan),
        available=np.zeros((len(HORIZONS), len(EXPERTS)), dtype=bool),
    )


def _target(open_: np.ndarray, rows: np.ndarray, horizon: int) -> np.ndarray:
    outcomes, _ = safe_horizon_outcomes(open_, rows, (horizon,))
    return outcomes[0]


def _fit_experts(
    panel,
    features: dict[str, np.ndarray],
    active: np.ndarray,
    fold: Fold,
    *,
    permute_target_seed: int | None = None,
) -> tuple[_Forecasts, _Forecasts, np.ndarray, np.ndarray, np.ndarray]:
    columns = len(panel.symbols)
    fit_rows = stride_cap(
        decision_indices(panel.opens, fold.outer_fit_start, fold.inner_fit_end),
        MAXIMUM_FIT_DECISION_BARS,
    )
    inner_rows = decision_indices(
        panel.opens, fold.inner_validation_start, fold.inner_validation_end
    )
    evaluation_rows = decision_indices(
        panel.opens, fold.evaluation_start, fold.evaluation_end
    )
    clusters = week_clusters(panel.opens, fit_rows, columns)
    fit_active = active[fit_rows].reshape(-1)
    inner_active = active[inner_rows].reshape(-1)
    evaluation_active = active[evaluation_rows].reshape(-1)
    open_ = panel.field("open").astype(np.float64)
    evaluation_executable = executable_next_open(open_)[
        evaluation_rows
    ].reshape(-1)
    inner = _empty_forecasts(inner_rows.size * columns)
    evaluation = _empty_forecasts(evaluation_rows.size * columns)

    for expert_index, expert in enumerate(EXPERTS):
        fit_matrix = stack_features(features, expert.features, fit_rows)
        inner_matrix = stack_features(features, expert.features, inner_rows)
        evaluation_matrix = stack_features(
            features, expert.features, evaluation_rows
        )
        for horizon_index, horizon in enumerate(HORIZONS):
            fit_target = _target(open_, fit_rows, horizon)
            if permute_target_seed is not None:
                generator = np.random.default_rng(
                    permute_target_seed + 1000 * fold.index + 10 * horizon + expert_index
                )
                fit_target = fit_target.copy()
                generator.shuffle(fit_target)
            usable = (
                fit_active
                & np.isfinite(fit_target)
                & np.isfinite(fit_matrix).all(axis=1)
            )
            try:
                model = fit_mean_model(
                    fit_matrix[usable],
                    fit_target[usable],
                    clusters[usable],
                    names=expert.features,
                    ridge=expert.ridge,
                )
            except (B25DistributionError, np.linalg.LinAlgError) as error:
                inner.diagnostics.append(
                    {
                        "fold": fold.index,
                        "expert": expert.expert_id,
                        "horizon": horizon,
                        "status": "OUT_OF_DOMAIN",
                        "reason": f"{type(error).__name__}: {error}",
                        "fit_samples": int(usable.sum()),
                    }
                )
                continue

            inner_usable = inner_active & np.isfinite(inner_matrix).all(axis=1)
            evaluation_usable = (
                evaluation_active
                & evaluation_executable
                & np.isfinite(evaluation_matrix).all(axis=1)
            )
            inner_mu = model.mean(inner_matrix[inner_usable])
            inner_se = model.mean_standard_error(inner_matrix[inner_usable])
            outcome = _target(open_, inner_rows, horizon)
            residual = outcome[inner_usable] - inner_mu
            residual = residual[np.isfinite(residual)]
            if residual.size < 2_000:
                inner.diagnostics.append(
                    {
                        "fold": fold.index,
                        "expert": expert.expert_id,
                        "horizon": horizon,
                        "status": "OUT_OF_DOMAIN",
                        "reason": "insufficient inner residuals",
                        "fit_samples": model.samples,
                    }
                )
                continue
            residual_scale = float(max(np.std(residual), 1e-8))
            inner.mu[horizon_index, expert_index, inner_usable] = inner_mu
            inner.se[horizon_index, expert_index, inner_usable] = inner_se
            inner.sigma[
                horizon_index, expert_index, inner_usable
            ] = residual_scale
            if evaluation_usable.any():
                evaluation.mu[
                    horizon_index, expert_index, evaluation_usable
                ] = model.mean(evaluation_matrix[evaluation_usable])
                evaluation.se[
                    horizon_index, expert_index, evaluation_usable
                ] = model.mean_standard_error(
                    evaluation_matrix[evaluation_usable]
                )
                evaluation.sigma[
                    horizon_index, expert_index, evaluation_usable
                ] = residual_scale
            inner.available[horizon_index, expert_index] = True
            evaluation.available[horizon_index, expert_index] = True
            inner.diagnostics.append(
                {
                    "fold": fold.index,
                    "expert": expert.expert_id,
                    "horizon": horizon,
                    "status": "FIT",
                    "fit_samples": model.samples,
                    "fit_clusters": model.clusters,
                    "inner_predictions": int(inner_usable.sum()),
                    "evaluation_predictions": int(evaluation_usable.sum()),
                    "inner_residual_scale_bps": residual_scale * 10_000.0,
                }
            )
    outcomes = np.vstack(
        [_target(open_, inner_rows, horizon) for horizon in HORIZONS]
    )
    return inner, evaluation, inner_rows, evaluation_rows, outcomes


def _simple_router(
    compatibility: np.ndarray,
    *,
    one_expert: int | None = None,
    exclude_expert: int | None = None,
) -> RouterFit:
    regimes = compatibility.shape[0]
    expert_weights = np.zeros((regimes, len(HORIZONS), len(EXPERTS)))
    horizon_weights = np.zeros((regimes, len(HORIZONS)))
    for state in range(regimes):
        valid = compatibility[state] > 0.0
        if one_expert is not None:
            valid &= np.arange(len(EXPERTS)) == one_expert
        if exclude_expert is not None:
            valid[exclude_expert] = False
        if valid.any():
            expert_weights[state, :, valid] = 1.0 / valid.sum()
            horizon_weights[state, :] = 1.0 / len(HORIZONS)
    return RouterFit(
        expert_weights=expert_weights,
        horizon_weights=horizon_weights,
        expert_scores=np.full_like(expert_weights, np.nan),
        horizon_scores=np.full_like(horizon_weights, np.nan),
        diagnostics={
            "fit_source": "STRUCTURAL_BASELINE",
            "one_expert": one_expert,
            "exclude_expert": exclude_expert,
        },
    )


def _best_expert_index(fit: RouterFit) -> int:
    score = np.where(np.isfinite(fit.expert_scores), fit.expert_scores, np.nan)
    finite = np.isfinite(score)
    total = np.nansum(score, axis=(0, 1))
    count = finite.sum(axis=(0, 1))
    average = np.divide(
        total,
        count,
        out=np.full(total.shape, np.nan),
        where=count > 0,
    )
    if not np.isfinite(average).any():
        return 0
    return int(np.nanargmax(average))


def _router_variants(
    inner: _Forecasts,
    outcomes: np.ndarray,
    costs: np.ndarray,
    regimes: np.ndarray,
) -> tuple[dict[str, RouterFit], dict]:
    full = fit_router(
        predictions=inner.mu,
        outcomes=outcomes,
        costs=costs,
        regime_probabilities=regimes,
        compatibility=COMPATIBILITY,
    )
    core_compatibility = COMPATIBILITY.copy()
    core_compatibility[:, [3, 7]] = 0.0
    core = fit_router(
        predictions=inner.mu,
        outcomes=outcomes,
        costs=costs,
        regime_probabilities=regimes,
        compatibility=core_compatibility,
    )
    best = _best_expert_index(full)
    variants = {
        "B26-C1-BEST-FIXED-EXPERT": _simple_router(
            COMPATIBILITY, one_expert=best
        ),
        "B26-C2-SIMPLE-AVERAGE-MOE": _simple_router(COMPATIBILITY),
        "B26-C3-REGIME-MOE-CORE": core,
        "B26-C4-ORTHOGONAL-REGIME-MOE": full,
        "B26-A1-WITHOUT-INNER-BEST-EXPERT": _simple_router(
            COMPATIBILITY, exclude_expert=best
        ),
    }
    return variants, {
        "inner_best_expert_index": best,
        "inner_best_expert": EXPERTS[best].expert_id,
        "full_router": full.diagnostics,
        "core_router": core.diagnostics,
    }


def _combine_variant(
    *,
    inner: _Forecasts,
    evaluation: _Forecasts,
    router: RouterFit,
    inner_regime: np.ndarray,
    evaluation_regime: np.ndarray,
    outcomes: np.ndarray,
    scale_matrix_inner: np.ndarray,
    scale_matrix_evaluation: np.ndarray,
    stop_probability_inner: np.ndarray,
    stop_probability_evaluation: np.ndarray,
    liquidity_inner: np.ndarray,
    liquidity_evaluation: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, ResidualLaw, np.ndarray, dict]:
    inner_mu, inner_se, _, inner_horizon_weight, inner_diag = apply_router(
        mu=inner.mu,
        se_mu=inner.se,
        sigma=inner.sigma,
        regime_probabilities=inner_regime,
        fit=router,
    )
    inner_hazards = competing_hazards(
        stop_probability=stop_probability_inner,
        signal_to_noise=np.divide(
            np.abs(inner_mu),
            np.maximum(inner_se, 1e-12),
            out=np.zeros_like(inner_mu),
            where=np.isfinite(inner_mu) & np.isfinite(inner_se),
        ),
        transition_probability=inner_regime[:, 6],
        stress_probability=inner_regime[:, 5],
        liquidity_deterioration=liquidity_inner,
    )
    inner_mu = inner_mu * inner_hazards.survival
    with np.errstate(invalid="ignore"):
        blended_outcome = np.nansum(inner_horizon_weight * outcomes, axis=0)
    valid_weight = inner_horizon_weight.sum(axis=0) > 0.0
    blended_outcome[~valid_weight] = np.nan
    usable = (
        np.isfinite(inner_mu)
        & np.isfinite(blended_outcome)
        & np.isfinite(scale_matrix_inner).all(axis=1)
    )
    residual = blended_outcome[usable] - inner_mu[usable]
    scale_model = fit_scale_model(
        scale_matrix_inner[usable], residual, kind="B26_HAR"
    )
    inner_sigma = scale_model.sigma(scale_matrix_inner[usable])
    law = ResidualLaw.from_residuals(
        residual, inner_sigma, source="B26_INNER_VALIDATION_ROUTED"
    )

    evaluation_mu, evaluation_se, _, horizon_weight, evaluation_diag = apply_router(
        mu=evaluation.mu,
        se_mu=evaluation.se,
        sigma=evaluation.sigma,
        regime_probabilities=evaluation_regime,
        fit=router,
    )
    evaluation_hazards = competing_hazards(
        stop_probability=stop_probability_evaluation,
        signal_to_noise=np.divide(
            np.abs(evaluation_mu),
            np.maximum(evaluation_se, 1e-12),
            out=np.zeros_like(evaluation_mu),
            where=np.isfinite(evaluation_mu) & np.isfinite(evaluation_se),
        ),
        transition_probability=evaluation_regime[:, 6],
        stress_probability=evaluation_regime[:, 5],
        liquidity_deterioration=liquidity_evaluation,
    )
    evaluation_mu = evaluation_mu * evaluation_hazards.survival
    evaluation_sigma = np.full(evaluation_mu.shape, np.nan)
    valid = (
        np.isfinite(evaluation_mu)
        & np.isfinite(scale_matrix_evaluation).all(axis=1)
    )
    evaluation_sigma[valid] = scale_model.sigma(
        scale_matrix_evaluation[valid]
    )
    return (
        evaluation_mu,
        evaluation_se,
        evaluation_sigma,
        law,
        horizon_weight,
        {
            "inner": inner_diag,
            "evaluation": evaluation_diag,
            "calibration_samples": int(usable.sum()),
            "law": law.summary(),
            "mean_inner_horizon_weight": np.nanmean(
                inner_horizon_weight[:, usable], axis=1
            ).tolist(),
            "mean_evaluation_horizon_weight": np.nanmean(
                horizon_weight[:, valid], axis=1
            ).tolist(),
            "competing_risks": {
                "causes": [
                    "STOP_FIRST",
                    "EDGE_DECAY_FIRST",
                    "REGIME_BREAK_FIRST",
                    "LIQUIDITY_BREAK_FIRST",
                    "TIME_CAP_FIRST",
                ],
                "mean_inner_survival": float(
                    np.nanmean(inner_hazards.survival[usable])
                ),
                "mean_evaluation_survival": float(
                    np.nanmean(evaluation_hazards.survival[valid])
                ),
            },
        },
    )


def build_signal_variants(
    panel,
    features: dict[str, np.ndarray],
    extras: dict[str, np.ndarray],
    active: np.ndarray,
    folds: tuple[Fold, ...],
    *,
    round_trip_cost_fraction: np.ndarray,
    stop_probability: np.ndarray,
) -> dict[str, SignalBundle]:
    """Fit every expert once per nested fold and derive all frozen comparisons."""
    columns = len(panel.symbols)
    values = {
        variant: {
            "mu": np.full((panel.bars, columns), np.nan, dtype=np.float32),
            "se": np.full((panel.bars, columns), np.nan, dtype=np.float32),
            "sigma": np.full((panel.bars, columns), np.nan, dtype=np.float32),
            "laws": {},
            "horizon_weights": {},
            "folds": [],
        }
        for variant in VARIANT_IDS
    }
    all_fit_diagnostics: list[dict] = []
    regime_probabilities = np.asarray(
        extras["regime_probabilities"], dtype=np.float64
    )
    for fold in folds:
        inner, evaluation, inner_rows, evaluation_rows, outcomes = _fit_experts(
            panel, features, active, fold
        )
        inner_regime = regime_probabilities[inner_rows].reshape(
            -1, len(REGIMES)
        )
        evaluation_regime = regime_probabilities[evaluation_rows].reshape(
            -1, len(REGIMES)
        )
        costs = round_trip_cost_fraction[inner_rows].reshape(-1)
        routers, router_diagnostics = _router_variants(
            inner, outcomes, costs, inner_regime
        )
        inner_scale = scale_design(features, inner_rows)
        evaluation_scale = scale_design(features, evaluation_rows)
        inner_stop = np.asarray(stop_probability[inner_rows]).reshape(-1)
        evaluation_stop = np.asarray(
            stop_probability[evaluation_rows]
        ).reshape(-1)
        inner_liquidity = np.asarray(
            features["liquidity_deterioration"][inner_rows]
        ).reshape(-1)
        evaluation_liquidity = np.asarray(
            features["liquidity_deterioration"][evaluation_rows]
        ).reshape(-1)
        for variant, router in routers.items():
            (
                mu,
                se,
                sigma,
                law,
                horizon_weight,
                diagnostics,
            ) = _combine_variant(
                inner=inner,
                evaluation=evaluation,
                router=router,
                inner_regime=inner_regime,
                evaluation_regime=evaluation_regime,
                outcomes=outcomes,
                scale_matrix_inner=inner_scale,
                scale_matrix_evaluation=evaluation_scale,
                stop_probability_inner=inner_stop,
                stop_probability_evaluation=evaluation_stop,
                liquidity_inner=inner_liquidity,
                liquidity_evaluation=evaluation_liquidity,
            )
            shape = (evaluation_rows.size, columns)
            values[variant]["mu"][evaluation_rows] = mu.reshape(shape)
            values[variant]["se"][evaluation_rows] = se.reshape(shape)
            values[variant]["sigma"][evaluation_rows] = sigma.reshape(shape)
            values[variant]["laws"][fold.index] = law
            values[variant]["horizon_weights"][fold.index] = horizon_weight
            values[variant]["folds"].append(
                {
                    "fold": fold.index,
                    "router": router_diagnostics,
                    "distribution": diagnostics,
                }
            )
        all_fit_diagnostics.extend(inner.diagnostics)

    bundles: dict[str, SignalBundle] = {}
    for variant, row in values.items():
        bundles[variant] = SignalBundle(
            mu=row["mu"],
            se_mu=row["se"],
            sigma=row["sigma"],
            horizon_bars={fold.index: 92 for fold in folds},
            laws=row["laws"],
            folds=folds,
            diagnostics={
                "candidate_id": variant,
                "confirmation_candidate": variant == CONFIRMATION_CANDIDATE,
                "all_horizons_jointly_modelled": list(HORIZONS),
                "hard_cap_bars": 92,
                "folds": row["folds"],
                "_horizon_weights": row["horizon_weights"],
                "expert_fit_diagnostics": all_fit_diagnostics,
            },
        )
    return bundles


def expert_contract() -> dict:
    return {
        "experts": [expert.as_dict() for expert in EXPERTS],
        "regimes": list(REGIMES),
        "compatibility": COMPATIBILITY.tolist(),
        "horizons_bars": list(HORIZONS),
        "router": {
            "inner_validation_oof_only": True,
            "outer_fold_performance_used_for_weights": False,
            "shrinkage_to_uniform": 0.20,
            "entropy_regularization": True,
            "out_of_domain_weight": 0.0,
        },
        "sequential_deep_model": {
            "promoted": False,
            "reason": "no causal incremental evidence over ridge/state-space "
            "baselines and insufficient trial budget for a defensible nested search",
        },
        "neural_graph_model": {
            "promoted": False,
            "reason": "dynamic-factor baseline must first demonstrate incremental "
            "value; no graph neural model was fitted",
        },
        "microstructure_book_model": {
            "promoted": False,
            "reason": "realtime collection began in B26 and has no multiyear "
            "historical queue/depth coverage",
        },
    }
