"""Per-fold model fitting: mean, conditional scale, conformal law, horizon choice.

Nesting is what makes the numbers mean something:

* the conditional mean is fitted on the **inner fit** window only;
* the conditional scale and the conformal residual law come from the **inner
  validation** window, which the mean fit never saw;
* the holding horizon is chosen on that same inner window by an economic
  criterion, never on the evaluation fold.

B24 chose the horizon per observation as ``argmax`` over three horizons of the
quantity it then tested for admissibility, which is a maximum taken over the test
statistic itself.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .distribution import (
    MeanModel,
    PredictiveDistribution,
    ResidualLaw,
    ScaleModel,
    constant_scale,
    fit_mean_model,
    fit_scale_model,
    week_clusters,
)
from .folds import Fold, decision_indices
from .labels import HORIZON_BARS
from .policy import PolicyConfig
from .replay import SignalBundle


class B25ModelError(RuntimeError):
    pass


#: Cap on the number of decision bars entering one fit, applied as a uniform stride
#: so the whole calibration span is still represented.  Frozen before results: at 40
#: symbols this is still ~800,000 pooled observations, far more than a 40-parameter
#: ridge needs, and it keeps the design matrix inside memory.
MAXIMUM_FIT_DECISION_BARS = 20_000


def stride_cap(rows: np.ndarray, maximum: int) -> np.ndarray:
    if rows.size <= maximum:
        return rows
    step = int(np.ceil(rows.size / maximum))
    return rows[::step]


@dataclass(frozen=True)
class Candidate:
    candidate_id: str
    family: str
    economic_hypothesis: str
    features: tuple[str, ...]
    ridge: float
    horizons: tuple[int, ...] = HORIZON_BARS
    scale_kind: str = "HAR"
    target: str = "GROSS_OPEN_TO_OPEN"
    notes: str = ""

    def as_dict(self) -> dict:
        return {
            "candidate_id": self.candidate_id,
            "family": self.family,
            "economic_hypothesis": self.economic_hypothesis,
            "features": list(self.features),
            "ridge": self.ridge,
            "horizons_bars": list(self.horizons),
            "scale_kind": self.scale_kind,
            "target": self.target,
            "notes": self.notes,
        }


@dataclass
class FoldFit:
    fold: int
    horizon_bars: int
    mean_model: MeanModel
    scale_model: ScaleModel
    law: ResidualLaw
    selection: dict = field(default_factory=dict)


def forward_open_return(open_: np.ndarray, horizon: int) -> np.ndarray:
    """open[i+h]/open[i] - 1, indexed by the execution bar i."""
    out = np.full(open_.shape, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        head = open_[:-horizon]
        out[:-horizon] = np.where(head > 0, open_[horizon:] / head - 1.0, np.nan)
    return out


def stack_features(
    features: dict[str, np.ndarray], names: tuple[str, ...], rows: np.ndarray
) -> np.ndarray:
    return np.column_stack(
        [features[name][rows].reshape(-1).astype(np.float64) for name in names]
    )


def scale_design(features: dict[str, np.ndarray], rows: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        volatility = features["ewma_vol_24h"][rows].reshape(-1).astype(np.float64)
        log_variance = np.log(np.maximum(volatility * volatility, 1e-24))
    return np.column_stack(
        [
            features["log_rv_daily"][rows].reshape(-1).astype(np.float64),
            features["log_rv_weekly"][rows].reshape(-1).astype(np.float64),
            features["log_rv_monthly"][rows].reshape(-1).astype(np.float64),
            log_variance,
        ]
    )


def _target_at(rows: np.ndarray, forward: np.ndarray) -> np.ndarray:
    """Label for a decision at row t is the execution-bar label at t+1."""
    return forward[rows + 1].reshape(-1)


def _universe_at(active: np.ndarray, rows: np.ndarray) -> np.ndarray:
    return active[rows].reshape(-1)


def block_permute(target: np.ndarray, rows: int, columns: int, *, seed: int) -> np.ndarray:
    """Shuffle whole time blocks of the fit target: the label-permutation sentinel.

    Blocks rather than individual observations, because permuting single rows would
    also destroy the cross-sectional and serial dependence structure and make the
    null implausibly easy to reject.
    """
    block = 96  # about four days of hourly decision bars
    reshaped = target.reshape(rows, columns).copy()
    order = np.arange(rows)
    blocks = [order[start: start + block] for start in range(0, rows, block)]
    generator = np.random.default_rng(seed)
    generator.shuffle(blocks)
    permuted = np.concatenate(blocks)
    return reshaped[permuted].reshape(-1)


def fit_fold(
    panel,
    features: dict[str, np.ndarray],
    active: np.ndarray,
    candidate: Candidate,
    fold: Fold,
    *,
    policy: PolicyConfig,
    round_trip_cost_fraction: np.ndarray,
    permute_target_seed: int | None = None,
) -> FoldFit:
    open_ = panel.field("open").astype(np.float64)
    columns = len(panel.symbols)
    fit_rows = stride_cap(
        decision_indices(panel.opens, fold.outer_fit_start, fold.inner_fit_end),
        MAXIMUM_FIT_DECISION_BARS,
    )
    inner_rows = decision_indices(
        panel.opens, fold.inner_validation_start, fold.inner_validation_end
    )
    if fit_rows.size < 2_000 or inner_rows.size < 400:
        raise B25ModelError(f"fold {fold.index}: not enough decision bars")

    fit_matrix = stack_features(features, candidate.features, fit_rows)
    fit_universe = _universe_at(active, fit_rows)
    clusters = week_clusters(panel.opens, fit_rows, columns)

    inner_matrix = stack_features(features, candidate.features, inner_rows)
    inner_universe = _universe_at(active, inner_rows)
    inner_scale_design = scale_design(features, inner_rows)
    inner_cost = round_trip_cost_fraction[inner_rows].reshape(-1).astype(np.float64)

    best: tuple[float, int, MeanModel, ScaleModel, ResidualLaw, dict] | None = None
    per_horizon: dict[str, dict] = {}
    for horizon in candidate.horizons:
        forward = forward_open_return(open_, horizon)
        fit_target = _target_at(fit_rows, forward)
        if permute_target_seed is not None:
            fit_target = block_permute(
                fit_target,
                fit_rows.size,
                columns,
                seed=permute_target_seed + horizon + fold.index,
            )
        usable = fit_universe & np.isfinite(fit_target)
        mean_model = fit_mean_model(
            fit_matrix[usable],
            fit_target[usable],
            clusters[usable],
            names=candidate.features,
            ridge=candidate.ridge,
        )
        inner_target = _target_at(inner_rows, forward)
        inner_usable = inner_universe & np.isfinite(inner_target)
        if inner_usable.sum() < 2_000:
            raise B25ModelError(
                f"fold {fold.index} horizon {horizon}: inner window too thin"
            )
        inner_mu = mean_model.mean(inner_matrix[inner_usable])
        residual = inner_target[inner_usable] - inner_mu
        if candidate.scale_kind == "HAR":
            scale_model = fit_scale_model(
                inner_scale_design[inner_usable], residual, kind="HAR"
            )
        elif candidate.scale_kind == "CONSTANT":
            scale_model = constant_scale(residual, inner_scale_design.shape[1])
        else:
            raise B25ModelError(f"unknown scale kind {candidate.scale_kind}")
        sigma = scale_model.sigma(inner_scale_design[inner_usable])
        law = ResidualLaw.from_residuals(
            residual, sigma, source=f"fold{fold.index}_h{horizon}_inner_validation"
        )
        se_mu = mean_model.mean_standard_error(inner_matrix[inner_usable])
        distribution = PredictiveDistribution(
            mu=inner_mu, sigma=sigma, se_mu=se_mu, law=law
        )
        score, detail = _economic_score(
            distribution=distribution,
            outcome=inner_target[inner_usable],
            round_trip_cost_fraction=inner_cost[inner_usable],
            policy=policy,
        )
        detail["horizon_bars"] = horizon
        detail["mean_model_samples"] = mean_model.samples
        detail["mean_model_clusters"] = mean_model.clusters
        detail["law"] = law.summary()
        per_horizon[str(horizon)] = detail
        if best is None or score > best[0]:
            best = (score, horizon, mean_model, scale_model, law, detail)

    if best is None:
        raise B25ModelError(f"fold {fold.index}: no horizon could be fitted")
    score, horizon, mean_model, scale_model, law, detail = best
    return FoldFit(
        fold=fold.index,
        horizon_bars=horizon,
        mean_model=mean_model,
        scale_model=scale_model,
        law=law,
        selection={
            "selected_horizon_bars": horizon,
            "selected_inner_score": score,
            "criterion": "inner-validation net edge over admitted opportunities",
            "per_horizon": per_horizon,
        },
    )


def _economic_score(
    *,
    distribution: PredictiveDistribution,
    outcome: np.ndarray,
    round_trip_cost_fraction: np.ndarray,
    policy: PolicyConfig,
) -> tuple[float, dict]:
    """Total realised net edge over the opportunities the screen would admit."""
    margin = policy.safety_margin_bps / 10_000.0
    mu = distribution.shrunk_mean() if policy.use_shrunk_mean else distribution.mu
    total_cost = round_trip_cost_fraction + margin
    long_net = mu - total_cost
    short_net = -mu - total_cost
    long_lcb = long_net - policy.entry_confidence_z * distribution.se_mu
    short_lcb = short_net - policy.entry_confidence_z * distribution.se_mu
    long_probability = distribution.probability_above(total_cost)
    short_probability = 1.0 - distribution.probability_above(-total_cost)
    admit_long = (long_lcb > 0.0) & (
        long_probability > policy.minimum_probability_net_positive
    )
    admit_short = (short_lcb > 0.0) & (
        short_probability > policy.minimum_probability_net_positive
    )
    admit_short &= ~admit_long
    realised = np.where(
        admit_long,
        outcome - total_cost,
        np.where(admit_short, -outcome - total_cost, 0.0),
    )
    admitted = admit_long | admit_short
    score = float(realised[admitted].sum()) if admitted.any() else 0.0
    return score, {
        "admitted": int(admitted.sum()),
        "admitted_share": float(admitted.mean()) if admitted.size else 0.0,
        "admitted_long": int(admit_long.sum()),
        "admitted_short": int(admit_short.sum()),
        "realised_net_sum_fraction": score,
        "realised_net_mean_bps": (
            float(realised[admitted].mean() * 10_000.0) if admitted.any() else 0.0
        ),
        "mean_se_mu_bps": float(np.nanmean(distribution.se_mu) * 10_000.0),
        "mean_sigma_bps": float(np.nanmean(distribution.sigma) * 10_000.0),
        "mean_abs_mu_bps": float(np.nanmean(np.abs(mu)) * 10_000.0),
        "mean_cost_bps": float(np.nanmean(total_cost) * 10_000.0),
    }


def build_signals(
    panel,
    features: dict[str, np.ndarray],
    active: np.ndarray,
    candidate: Candidate,
    folds: tuple[Fold, ...],
    *,
    policy: PolicyConfig,
    round_trip_cost_fraction: np.ndarray,
    verbose: bool = True,
    permute_target_seed: int | None = None,
) -> SignalBundle:
    columns = len(panel.symbols)
    mu_array = np.full((panel.bars, columns), np.nan, dtype=np.float32)
    se_array = np.full((panel.bars, columns), np.nan, dtype=np.float32)
    sigma_array = np.full((panel.bars, columns), np.nan, dtype=np.float32)
    horizon_by_fold: dict[int, int] = {}
    laws: dict[int, ResidualLaw] = {}
    diagnostics: dict = {"candidate": candidate.as_dict(), "folds": []}

    for fold in folds:
        fit = fit_fold(
            panel,
            features,
            active,
            candidate,
            fold,
            policy=policy,
            round_trip_cost_fraction=round_trip_cost_fraction,
            permute_target_seed=permute_target_seed,
        )
        rows = decision_indices(panel.opens, fold.evaluation_start, fold.evaluation_end)
        matrix = stack_features(features, candidate.features, rows)
        design = scale_design(features, rows)
        universe = _universe_at(active, rows)
        finite = np.isfinite(matrix).all(axis=1) & np.isfinite(design).all(axis=1)
        usable = universe & finite
        mu = np.full(matrix.shape[0], np.nan)
        se_mu = np.full(matrix.shape[0], np.nan)
        sigma = np.full(matrix.shape[0], np.nan)
        if usable.any():
            mu[usable] = fit.mean_model.mean(matrix[usable])
            se_mu[usable] = fit.mean_model.mean_standard_error(matrix[usable])
            sigma[usable] = fit.scale_model.sigma(design[usable])
        shape = (rows.size, columns)
        mu_array[rows] = mu.reshape(shape).astype(np.float32)
        se_array[rows] = se_mu.reshape(shape).astype(np.float32)
        sigma_array[rows] = sigma.reshape(shape).astype(np.float32)
        horizon_by_fold[fold.index] = fit.horizon_bars
        laws[fold.index] = fit.law
        row = {
            "fold": fold.index,
            "evaluation_decision_bars": int(rows.size),
            "usable_opportunities": int(usable.sum()),
            **fit.selection,
        }
        diagnostics["folds"].append(row)
        if verbose:
            print(
                f"  fold {fold.index}: h={fit.horizon_bars}b "
                f"admitted_inner={fit.selection['per_horizon'][str(fit.horizon_bars)]['admitted']} "
                f"se_mu={fit.selection['per_horizon'][str(fit.horizon_bars)]['mean_se_mu_bps']:.2f}bps "
                f"sigma={fit.selection['per_horizon'][str(fit.horizon_bars)]['mean_sigma_bps']:.1f}bps",
                flush=True,
            )
    return SignalBundle(
        mu=mu_array,
        se_mu=se_array,
        sigma=sigma_array,
        horizon_bars=horizon_by_fold,
        laws=laws,
        folds=folds,
        diagnostics=diagnostics,
    )
