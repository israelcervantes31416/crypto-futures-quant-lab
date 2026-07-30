"""The conditional law of future intraday paths.

Three separable objects, deliberately of very different complexity:

*   the **scale** law may be rich.  log realised variance carries a large, genuinely
    identifiable signal, so a HAR mean over multiscale realised measures driven by a
    robust latent AR(1) log-variance filter is warranted;
*   the **drift** law must be poor.  The effectively independent sample is about three
    non-overlapping 8h windows per day-symbol, so only two free parameters survive
    identification.  The predeclared form is volatility-state-modulated time-series
    momentum, whose coefficient is estimated chronologically and shrunk;
*   the **shape** law is nonparametric.  Barrier and first-passage functionals depend
    on roughness, autocorrelation and jump clustering, which a fitted marginal cannot
    supply at this sample size, so standardised path shapes are resampled from past
    days in a comparable volatility state and rescaled by the forecast scale together
    with an empirical scale-error factor that restores volatility-of-volatility.

Aleatoric, epistemic and structural uncertainty stay separate throughout.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .measures import DecisionState

_EPS = 1e-16


# --------------------------------------------------------------------------- #
# robust latent log-variance filter
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class FilterParameters:
    mean: float
    phi: float
    state_variance: float
    noise_variance: float
    degrees_of_freedom: float

    def as_dict(self) -> dict:
        return {
            "mean": self.mean,
            "phi": self.phi,
            "state_variance": self.state_variance,
            "noise_variance": self.noise_variance,
            "degrees_of_freedom": self.degrees_of_freedom,
        }


def fit_filter(observations: np.ndarray, *, degrees_of_freedom: float = 5.0) -> FilterParameters:
    """Method-of-moments identification of an AR(1)-plus-noise log-variance model.

    With ``y = h + e``, ``h`` an AR(1) of persistence ``phi``:
    ``c1 = phi Var(h)`` and ``c2 = phi^2 Var(h)``, so ``phi = c2/c1``,
    ``Var(h) = c1^2/c2`` and ``Var(e) = Var(y) - Var(h)``.
    """
    y = observations[np.isfinite(observations)]
    if y.size < 200:
        raise ValueError("too few log-variance observations to identify the filter")
    y = y - y.mean() + y.mean()
    centred = y - y.mean()
    total = float(centred.var())
    c1 = float(np.mean(centred[1:] * centred[:-1]))
    c2 = float(np.mean(centred[2:] * centred[:-2]))
    phi = c2 / c1 if c1 > 1e-12 and c2 > 0 else 0.9
    phi = float(np.clip(phi, 0.05, 0.995))
    var_h = c1 * c1 / c2 if c2 > 1e-12 else 0.5 * total
    var_h = float(np.clip(var_h, 1e-6, max(total - 1e-6, 1e-6)))
    var_e = float(max(total - var_h, 1e-6))
    q = float(max(var_h * (1.0 - phi * phi), 1e-8))
    return FilterParameters(
        mean=float(y.mean()),
        phi=phi,
        state_variance=q,
        noise_variance=var_e,
        degrees_of_freedom=float(degrees_of_freedom),
    )


def run_filter(
    observations: np.ndarray, parameters: FilterParameters
) -> tuple[np.ndarray, np.ndarray]:
    """Score-driven robust filter.  Returns filtered state and its posterior variance.

    Runs independently along axis 0 of a ``(series, time)`` array; every value is a
    *filtered* estimate that uses observations up to and including its own index.
    """
    y = np.atleast_2d(observations)
    n_series, n_time = y.shape
    mu, phi = parameters.mean, parameters.phi
    q, s2 = parameters.state_variance, parameters.noise_variance
    nu = parameters.degrees_of_freedom
    state = np.full(n_series, mu, dtype=np.float64)
    variance = np.full(n_series, q / max(1.0 - phi * phi, 1e-6), dtype=np.float64)
    out_state = np.empty_like(y, dtype=np.float64)
    out_variance = np.empty_like(y, dtype=np.float64)
    for index in range(n_time):
        predicted = mu + phi * (state - mu)
        predicted_variance = phi * phi * variance + q
        observation = y[:, index]
        usable = np.isfinite(observation)
        innovation = np.where(usable, observation - predicted, 0.0)
        total = predicted_variance + s2
        weight = (nu + 1.0) / (nu + innovation * innovation / np.maximum(total, _EPS))
        effective_noise = s2 / np.maximum(weight, 1e-6)
        gain = predicted_variance / (predicted_variance + effective_noise)
        gain = np.where(usable, gain, 0.0)
        state = predicted + gain * innovation
        variance = predicted_variance * (1.0 - gain)
        out_state[:, index] = state
        out_variance[:, index] = variance
    if observations.ndim == 1:
        return out_state[0], out_variance[0]
    return out_state, out_variance


# --------------------------------------------------------------------------- #
# chronological ridge with day-block bootstrap
# --------------------------------------------------------------------------- #
@dataclass
class RidgeFit:
    names: tuple[str, ...]
    centre: np.ndarray
    scale: np.ndarray
    coefficients: np.ndarray
    intercept: float
    penalty: float
    ensemble: np.ndarray = field(default_factory=lambda: np.zeros((0, 0)))
    ensemble_intercept: np.ndarray = field(default_factory=lambda: np.zeros(0))

    def predict(self, features: np.ndarray) -> np.ndarray:
        standardised = (features - self.centre) / self.scale
        return standardised @ self.coefficients + self.intercept

    def predict_ensemble(self, features: np.ndarray) -> np.ndarray:
        if self.ensemble.size == 0:
            return np.zeros((0, features.shape[0]))
        standardised = (features - self.centre) / self.scale
        return standardised @ self.ensemble.T + self.ensemble_intercept[None, :]

    def as_dict(self) -> dict:
        order = np.argsort(-np.abs(self.coefficients))[:12]
        return {
            "penalty": self.penalty,
            "intercept": float(self.intercept),
            "features": len(self.names),
            "ensemble_members": int(self.ensemble.shape[0]),
            "largest_standardised_coefficients": {
                self.names[i]: float(self.coefficients[i]) for i in order
            },
        }


def select_penalty(
    features: np.ndarray,
    target: np.ndarray,
    blocks: np.ndarray,
    ladder: tuple[float, ...] = (3.0, 10.0, 30.0, 100.0, 300.0, 1000.0),
    folds: int = 4,
) -> tuple[float, dict]:
    """Day-blocked cross-validation *inside* the training window.

    The number of features is large relative to the number of independent days, so the
    penalty must not be a magic constant.  Blocks are whole days, so no fold can see a
    day that contributed to its own fitting sample.
    """
    finite = np.isfinite(target) & np.isfinite(features).all(axis=1)
    x, y, block = features[finite], target[finite], blocks[finite]
    unique = np.unique(block)
    if unique.size < folds * 2:
        return ladder[len(ladder) // 2], {"selected_by": "insufficient_blocks"}
    assignment = {value: index % folds for index, value in enumerate(unique)}
    fold_of = np.array([assignment[value] for value in block])
    errors = {}
    for penalty in ladder:
        total, count = 0.0, 0
        for fold in range(folds):
            train, test = fold_of != fold, fold_of == fold
            if train.sum() < 10 * x.shape[1] or test.sum() == 0:
                continue
            centre = x[train].mean(axis=0)
            scale = x[train].std(axis=0)
            scale = np.where(scale > 1e-12, scale, 1.0)
            xs = (x[train] - centre) / scale
            intercept = y[train].mean()
            gram = xs.T @ xs + penalty * np.eye(xs.shape[1]) * xs.shape[0] / 1000.0
            beta = np.linalg.solve(gram, xs.T @ (y[train] - intercept))
            predicted = ((x[test] - centre) / scale) @ beta + intercept
            total += float(np.sum((y[test] - predicted) ** 2))
            count += int(test.sum())
        if count:
            errors[penalty] = total / count
    if not errors:
        return ladder[len(ladder) // 2], {"selected_by": "no_usable_fold"}
    best = min(errors, key=errors.get)
    return best, {
        "selected_by": "day_blocked_cv",
        "ladder": list(ladder),
        "mean_squared_error": {str(k): v for k, v in errors.items()},
        "selected": best,
    }


def fit_ridge(
    features: np.ndarray,
    target: np.ndarray,
    names: tuple[str, ...],
    *,
    penalty: float,
    blocks: np.ndarray | None = None,
    ensemble: int = 0,
    seed: int = 0,
) -> RidgeFit:
    finite = np.isfinite(target) & np.isfinite(features).all(axis=1)
    x, y = features[finite], target[finite]
    if x.shape[0] < 10 * x.shape[1]:
        penalty = penalty * 4.0
    centre, scale = x.mean(axis=0), x.std(axis=0)
    scale = np.where(scale > 1e-12, scale, 1.0)
    xs = (x - centre) / scale
    intercept = float(y.mean())
    gram = xs.T @ xs + penalty * np.eye(xs.shape[1]) * xs.shape[0] / 1000.0
    coefficients = np.linalg.solve(gram, xs.T @ (y - intercept))
    members = np.zeros((0, xs.shape[1]))
    member_intercepts = np.zeros(0)
    if ensemble > 0 and blocks is not None:
        block_ids = blocks[finite]
        unique = np.unique(block_ids)
        index_by_block = {b: np.flatnonzero(block_ids == b) for b in unique}
        rng = np.random.default_rng(seed)
        members = np.empty((ensemble, xs.shape[1]))
        member_intercepts = np.empty(ensemble)
        for member in range(ensemble):
            picked = rng.choice(unique, unique.size, replace=True)
            rows = np.concatenate([index_by_block[b] for b in picked])
            xb, yb = xs[rows], y[rows]
            member_intercepts[member] = float(yb.mean())
            gb = xb.T @ xb + penalty * np.eye(xs.shape[1]) * xb.shape[0] / 1000.0
            members[member] = np.linalg.solve(gb, xb.T @ (yb - member_intercepts[member]))
    return RidgeFit(
        names=names,
        centre=centre,
        scale=scale,
        coefficients=coefficients,
        intercept=intercept,
        penalty=penalty,
        ensemble=members,
        ensemble_intercept=member_intercepts,
    )


# --------------------------------------------------------------------------- #
# drift law
# --------------------------------------------------------------------------- #
@dataclass
class DriftFit:
    """``m = (a + b g) T`` on sigma-standardised returns, with a shrinkage prior."""

    a: float
    b: float
    shrinkage: float
    ensemble: np.ndarray = field(default_factory=lambda: np.zeros((0, 2)))

    def design(self, trend: np.ndarray, vol_state: np.ndarray) -> np.ndarray:
        return np.stack([trend, trend * vol_state], axis=-1)

    def predict(self, trend: np.ndarray, vol_state: np.ndarray) -> np.ndarray:
        return self.design(trend, vol_state) @ np.array([self.a, self.b])

    def predict_ensemble(
        self, trend: np.ndarray, vol_state: np.ndarray
    ) -> np.ndarray:
        if self.ensemble.size == 0:
            return np.zeros((0,) + trend.shape)
        return np.tensordot(self.ensemble, self.design(trend, vol_state), axes=([1], [-1]))

    def as_dict(self) -> dict:
        return {
            "a": float(self.a),
            "b": float(self.b),
            "shrinkage": float(self.shrinkage),
            "ensemble_members": int(self.ensemble.shape[0]),
            "form": "m = (a + b * vol_state_percentile) * trend_z",
        }


def fit_drift(
    trend: np.ndarray,
    vol_state: np.ndarray,
    standardised_return: np.ndarray,
    *,
    shrinkage: float,
    blocks: np.ndarray | None = None,
    ensemble: int = 0,
    seed: int = 0,
) -> DriftFit:
    design = np.stack([trend, trend * vol_state], axis=-1)
    finite = np.isfinite(standardised_return) & np.isfinite(design).all(axis=1)
    x, y = design[finite], standardised_return[finite]
    prior = shrinkage * np.eye(2) * x.shape[0] / 1000.0
    beta = np.linalg.solve(x.T @ x + prior, x.T @ y)
    members = np.zeros((0, 2))
    if ensemble > 0 and blocks is not None:
        block_ids = blocks[finite]
        unique = np.unique(block_ids)
        index_by_block = {b: np.flatnonzero(block_ids == b) for b in unique}
        rng = np.random.default_rng(seed)
        members = np.empty((ensemble, 2))
        for member in range(ensemble):
            picked = rng.choice(unique, unique.size, replace=True)
            rows = np.concatenate([index_by_block[b] for b in picked])
            xb, yb = x[rows], y[rows]
            members[member] = np.linalg.solve(
                xb.T @ xb + shrinkage * np.eye(2) * xb.shape[0] / 1000.0, xb.T @ yb
            )
    return DriftFit(a=float(beta[0]), b=float(beta[1]), shrinkage=shrinkage, ensemble=members)


# --------------------------------------------------------------------------- #
# distributional ML residual correction
# --------------------------------------------------------------------------- #
@dataclass
class BoostedResidual:
    """Depth-two gradient-boosted stumps on the sigma-unit drift residual.

    The authorised role of machine learning here is to correct residual misspecification
    of the structural drift, not to replace it.  Capacity is deliberately tiny and the
    number of rounds is chosen by day-blocked validation *inside* the training window, so
    the correction can only survive if it genuinely generalises across days.
    """

    rounds: list[tuple[int, float, float, float]]
    learning_rate: float
    feature_names: tuple[str, ...]
    validation_gain: float

    def predict(self, features: np.ndarray) -> np.ndarray:
        out = np.zeros(features.shape[0])
        for column, threshold, left, right in self.rounds:
            out += self.learning_rate * np.where(
                features[:, column] <= threshold, left, right
            )
        return out

    def as_dict(self) -> dict:
        used = {}
        for column, _, left, right in self.rounds:
            name = self.feature_names[column]
            used[name] = used.get(name, 0) + 1
        return {
            "rounds": len(self.rounds),
            "learning_rate": self.learning_rate,
            "validation_gain": self.validation_gain,
            "splits_per_feature": used,
            "accepted": bool(self.rounds),
        }


def fit_boosted_residual(
    features: np.ndarray,
    residual: np.ndarray,
    blocks: np.ndarray,
    names: tuple[str, ...],
    *,
    learning_rate: float = 0.05,
    maximum_rounds: int = 60,
    minimum_leaf: int = 200,
    candidate_thresholds: int = 8,
) -> BoostedResidual:
    """Fit only as many rounds as strictly improve held-out day blocks."""
    finite = np.isfinite(residual) & np.isfinite(features).all(axis=1)
    x, y, block = features[finite], residual[finite], blocks[finite]
    unique = np.unique(block)
    if unique.size < 6 or x.shape[0] < 4 * minimum_leaf:
        return BoostedResidual([], learning_rate, names, 0.0)
    holdout = set(unique[::3].tolist())
    validate = np.array([value in holdout for value in block])
    train = ~validate
    if train.sum() < 2 * minimum_leaf or validate.sum() < minimum_leaf:
        return BoostedResidual([], learning_rate, names, 0.0)
    grids = [
        np.quantile(x[train, column], np.linspace(0.1, 0.9, candidate_thresholds))
        for column in range(x.shape[1])
    ]
    working = y[train].copy()
    predicted_validation = np.zeros(int(validate.sum()))
    baseline = float(np.mean(y[validate] ** 2))
    best_error, best_rounds = baseline, []
    rounds: list[tuple[int, float, float, float]] = []
    for _ in range(maximum_rounds):
        choice = None
        best_reduction = 0.0
        for column, grid in enumerate(grids):
            values = x[train, column]
            for threshold in grid:
                mask = values <= threshold
                left_count = int(mask.sum())
                right_count = int(mask.size - left_count)
                if left_count < minimum_leaf or right_count < minimum_leaf:
                    continue
                left = float(working[mask].mean())
                right = float(working[~mask].mean())
                reduction = left_count * left * left + right_count * right * right
                if reduction > best_reduction:
                    best_reduction = reduction
                    choice = (column, float(threshold), left, right)
        if choice is None:
            break
        column, threshold, left, right = choice
        rounds.append(choice)
        working -= learning_rate * np.where(x[train, column] <= threshold, left, right)
        predicted_validation += learning_rate * np.where(
            x[validate, column] <= threshold, left, right
        )
        error = float(np.mean((y[validate] - predicted_validation) ** 2))
        if error < best_error:
            best_error, best_rounds = error, list(rounds)
    gain = (baseline - best_error) / max(baseline, _EPS)
    if gain <= 0.0:
        return BoostedResidual([], learning_rate, names, float(gain))
    return BoostedResidual(best_rounds, learning_rate, names, float(gain))


# --------------------------------------------------------------------------- #
# structural break detector
# --------------------------------------------------------------------------- #
def cusum_boundary(
    residuals: np.ndarray,
    *,
    drift: float,
    alarm_rate: float,
    seed: int = 0,
    trials: int = 512,
    length: int = 1024,
) -> float:
    """Boundary whose false-alarm rate on resampled training residuals is ``alarm_rate``.

    The null is "the drift law still holds", so the reference distribution of the CUSUM
    peak is generated by resampling the *training* residuals over a monitoring run of
    ``length`` settled outcomes.  Vectorised across trials.
    """
    values = residuals[np.isfinite(residuals)]
    if values.size < 100:
        return float("inf")
    scale = float(values.std()) or 1.0
    rng = np.random.default_rng(seed)
    draws = rng.choice(values, size=(trials, length), replace=True) / scale
    high = np.zeros(trials)
    low = np.zeros(trials)
    peak = np.zeros(trials)
    for step in range(length):
        value = draws[:, step]
        high = np.maximum(0.0, high + value - drift)
        low = np.maximum(0.0, low - value - drift)
        peak = np.maximum(peak, np.maximum(high, low))
    return float(np.quantile(peak, 1.0 - alarm_rate))


class StructuralMonitor:
    """Two-sided causal CUSUM on settled sigma-standardised drift residuals."""

    def __init__(self, *, drift: float, boundary: float, scale: float) -> None:
        self.drift = drift
        self.boundary = boundary
        self.scale = scale if scale > 0 else 1.0
        self.high = 0.0
        self.low = 0.0
        self.breaks = 0

    def update(self, residual: float) -> bool:
        value = residual / self.scale
        self.high = max(0.0, self.high + value - self.drift)
        self.low = max(0.0, self.low - value - self.drift)
        if max(self.high, self.low) > self.boundary:
            self.breaks += 1
            self.high = self.low = 0.0
            return True
        return False

    @property
    def statistic(self) -> float:
        return float(max(self.high, self.low))

    @property
    def stress(self) -> float:
        if not math.isfinite(self.boundary) or self.boundary <= 0:
            return 0.0
        return float(min(1.0, self.statistic / self.boundary))


# --------------------------------------------------------------------------- #
# analytic baseline: two-sided first passage for Brownian motion with drift
# --------------------------------------------------------------------------- #
def _normal_cdf(x: np.ndarray) -> np.ndarray:
    return 0.5 * (1.0 + np.vectorize(math.erf)(x / math.sqrt(2.0)))


def brownian_barrier_probabilities(
    mu: np.ndarray, sigma: np.ndarray, upper: np.ndarray, lower: np.ndarray,
    *, terms: int = 8
) -> dict[str, np.ndarray]:
    """Probability the upper barrier precedes the lower one, and vice versa.

    Uses the classical image series for arithmetic Brownian motion on a strip over the
    unit horizon.  Interpretable baseline against which the resampled path law is
    scored; it deliberately assumes independent Gaussian increments.
    """
    a = np.maximum(upper, 1e-9)
    b = np.maximum(lower, 1e-9)
    width = a + b
    s = np.maximum(sigma, 1e-9)
    theta = mu / (s * s)
    hit_upper = np.zeros_like(a)
    for n in range(-terms, terms + 1):
        shift = 2.0 * n * width
        hit_upper += np.exp(-2.0 * theta * shift) * (
            _normal_cdf((a - shift - mu) / s) - _normal_cdf((-b - shift - mu) / s)
        )
    ratio = np.where(
        np.abs(theta * width) < 1e-9,
        b / width,
        (1.0 - np.exp(-2.0 * theta * b)) / (1.0 - np.exp(-2.0 * theta * width)),
    )
    ratio = np.clip(ratio, 0.0, 1.0)
    survive = np.clip(hit_upper, 0.0, 1.0)
    return {
        "probability_neither": survive,
        "probability_upper_first": np.clip(ratio * (1.0 - survive), 0.0, 1.0),
        "probability_lower_first": np.clip((1.0 - ratio) * (1.0 - survive), 0.0, 1.0),
    }


# --------------------------------------------------------------------------- #
# nonparametric conditional path generator
# --------------------------------------------------------------------------- #
@dataclass
class ShapePool:
    """Scale-free standardised path shapes plus the empirical scale-error factors."""

    shapes: np.ndarray            # (tercile, draws, steps) cumulative, unit total sd
    scale_errors: np.ndarray      # (tercile, draws) realised sigma / forecast sigma
    terciles: np.ndarray          # tercile edges of the causal vol state
    steps: int

    def tercile_of(self, vol_state: np.ndarray) -> np.ndarray:
        return np.clip(np.searchsorted(self.terciles, vol_state), 0, self.shapes.shape[0] - 1)

    def as_dict(self) -> dict:
        return {
            "terciles": [float(v) for v in self.terciles],
            "draws_per_tercile": int(self.shapes.shape[1]),
            "steps": int(self.steps),
            "scale_error_median": [
                float(np.median(row)) for row in self.scale_errors
            ],
            "scale_error_p95": [
                float(np.quantile(row, 0.95)) for row in self.scale_errors
            ],
        }


def build_shape_pool(
    increments: np.ndarray,
    vol_state: np.ndarray,
    forecast_sigma: np.ndarray,
    *,
    draws: int,
    seed: int,
) -> ShapePool:
    """Standardise past realised windows into shapes, grouped by causal volatility state.

    Each window contributes ``d / sqrt(sum d^2)`` — a unit-quadratic-variation shape that
    preserves roughness, autocorrelation and jump clustering exactly — plus the ratio of
    its realised scale to the scale that was forecast for it, which restores
    volatility-of-volatility to the simulated ensemble.

    Centring is applied to the **pool**, never to the individual shape.  A shape's own
    terminal value *is* its realised drift and carries the aleatoric randomness of the
    terminal return; removing it per shape would collapse the predictive distribution to
    the drift alone.  Removing only the pool-average step drift neutralises the sample's
    systematic directional tilt while leaving every shape's dispersion intact.
    """
    rows = increments.reshape(-1, increments.shape[-1])
    state = vol_state.reshape(-1)
    sigma = forecast_sigma.reshape(-1)
    total = np.sqrt(np.maximum(np.sum(rows * rows, axis=1), _EPS))
    usable = (
        np.isfinite(rows).all(axis=1)
        & np.isfinite(state)
        & (total > 0)
        & (sigma > 0)
    )
    rows, state, sigma, total = rows[usable], state[usable], sigma[usable], total[usable]
    if rows.shape[0] < 3 * draws // 2:
        raise ValueError("shape pool has too few complete past windows")
    shapes = rows / total[:, None]
    errors = total / sigma
    edges = np.quantile(state, [1.0 / 3.0, 2.0 / 3.0])
    rng = np.random.default_rng(seed)
    pooled = np.empty((3, draws, rows.shape[1]))
    pooled_errors = np.empty((3, draws))
    assignment = np.clip(np.searchsorted(edges, state), 0, 2)
    for tercile in range(3):
        members = np.flatnonzero(assignment == tercile)
        if members.size < 20:
            members = np.arange(rows.shape[0])
        picked = rng.choice(members, draws, replace=members.size < draws)
        selected = shapes[picked]
        selected = selected - selected.mean(axis=0, keepdims=True)
        pooled[tercile] = np.cumsum(selected, axis=1)
        pooled_errors[tercile] = errors[picked]
    return ShapePool(
        shapes=pooled,
        scale_errors=pooled_errors,
        terciles=edges,
        steps=int(rows.shape[1]),
    )


@dataclass
class PathEnsemble:
    """Simulated cumulative log-return paths for a chunk of decisions."""

    paths: np.ndarray            # (decisions, draws, steps)
    available: np.ndarray        # (decisions,) usable steps before mandatory flat

    def terminal(self) -> np.ndarray:
        index = np.maximum(self.available - 1, 0)
        return np.take_along_axis(
            self.paths, index[:, None, None].repeat(self.paths.shape[1], 1), axis=2
        )[:, :, 0]

    def running(self) -> tuple[np.ndarray, np.ndarray]:
        mask = np.arange(self.paths.shape[2])[None, None, :] < self.available[:, None, None]
        high = np.where(mask, self.paths, -np.inf).max(axis=2)
        low = np.where(mask, self.paths, np.inf).min(axis=2)
        return high, low


def simulate_paths(
    pool: ShapePool,
    sigma: np.ndarray,
    drift: np.ndarray,
    vol_state: np.ndarray,
    available: np.ndarray,
    *,
    draws: int,
    seed: int,
) -> PathEnsemble:
    """Common-random-number simulation: deterministic given the pool, seed and inputs."""
    tercile = pool.tercile_of(vol_state)
    steps = pool.shapes.shape[2]
    rng = np.random.default_rng(seed)
    columns = rng.integers(0, pool.shapes.shape[1], size=(sigma.size, draws))
    shape = pool.shapes[tercile[:, None], columns]                 # (n, draws, steps)
    error = pool.scale_errors[tercile[:, None], columns]           # (n, draws)
    ramp = np.arange(1, steps + 1, dtype=np.float64) / steps
    scale = (sigma[:, None] * error)[:, :, None]
    mean = (drift * sigma)[:, None, None] * ramp[None, None, :]
    return PathEnsemble(paths=scale * shape + mean, available=available)


# --------------------------------------------------------------------------- #
# the assembled predictive law
# --------------------------------------------------------------------------- #
@dataclass
class PathLaw:
    """Everything needed to price an action at one decision time."""

    sigma: np.ndarray                 # forecast sd of the horizon return
    sigma_epistemic: np.ndarray       # sd of the forecast of log variance / 2
    drift: np.ndarray                 # sigma-unit conditional mean, pre-haircut
    drift_epistemic: np.ndarray       # posterior sd of the sigma-unit mean
    drift_used: np.ndarray            # after the epistemic haircut
    vol_state: np.ndarray             # causal percentile of the filtered log variance
    jump_probability: np.ndarray
    structural_stress: np.ndarray
    ensemble: PathEnsemble

    def functionals(self, cost_bps: float) -> dict[str, np.ndarray]:
        terminal = self.ensemble.terminal()
        high, low = self.ensemble.running()
        quantiles = np.quantile(terminal, [0.05, 0.25, 0.5, 0.75, 0.95], axis=1)
        losses = np.minimum(terminal, 0.0)
        sorted_terminal = np.sort(terminal, axis=1)
        tail = max(1, int(0.05 * terminal.shape[1]))
        return {
            "expected_return": terminal.mean(axis=1),
            "probability_up": (terminal > 0).mean(axis=1),
            "quantile_05": quantiles[0],
            "quantile_25": quantiles[1],
            "median": quantiles[2],
            "quantile_75": quantiles[3],
            "quantile_95": quantiles[4],
            "expected_integrated_variance": np.mean(
                np.sum(np.diff(self.ensemble.paths, axis=2, prepend=0.0) ** 2, axis=2),
                axis=1,
            ),
            "semivariance_up": np.mean(np.maximum(terminal, 0.0) ** 2, axis=1),
            "semivariance_down": np.mean(losses ** 2, axis=1),
            "expected_mfe": high.mean(axis=1),
            "expected_mae": low.mean(axis=1),
            "mfe_quantile_75": np.quantile(high, 0.75, axis=1),
            "mae_quantile_25": np.quantile(low, 0.25, axis=1),
            "expected_shortfall_long": -sorted_terminal[:, :tail].mean(axis=1),
            "expected_shortfall_short": sorted_terminal[:, -tail:].mean(axis=1),
            "probability_cover_cost_long": (terminal > cost_bps / 1e4).mean(axis=1),
            "probability_cover_cost_short": (terminal < -cost_bps / 1e4).mean(axis=1),
        }

    def barrier_probabilities(
        self, take_profit: np.ndarray, stop_loss: np.ndarray, side: int
    ) -> dict[str, np.ndarray]:
        """Resolve the two-sided barrier race path by path, in trade orientation."""
        paths = self.ensemble.paths * side
        steps = paths.shape[2]
        mask = np.arange(steps)[None, None, :] < self.ensemble.available[:, None, None]
        up = (paths >= take_profit[:, None, None]) & mask
        down = (paths <= -stop_loss[:, None, None]) & mask
        first_up = np.where(up.any(axis=2), up.argmax(axis=2), steps)
        first_down = np.where(down.any(axis=2), down.argmax(axis=2), steps)
        win = first_up < first_down
        loss = first_down < first_up
        neither = ~(win | loss)
        index = np.maximum(self.ensemble.available - 1, 0)
        terminal = np.take_along_axis(
            paths, index[:, None, None].repeat(paths.shape[1], 1), axis=2
        )[:, :, 0]
        realised = np.where(
            win, take_profit[:, None], np.where(loss, -stop_loss[:, None], terminal)
        )
        hit = np.minimum(first_up, first_down).astype(np.float64)
        hit = np.where(neither, self.ensemble.available[:, None].astype(np.float64), hit)
        sorted_realised = np.sort(realised, axis=1)
        tail = max(1, int(0.05 * realised.shape[1]))
        return {
            "probability_win": win.mean(axis=1),
            "probability_loss": loss.mean(axis=1),
            "probability_favourable": (realised > 0).mean(axis=1),
            "probability_neither": neither.mean(axis=1),
            "expected_payoff": realised.mean(axis=1),
            "expected_hitting_steps": hit.mean(axis=1),
            "expected_shortfall": -sorted_realised[:, :tail].mean(axis=1),
            "payoff_sd": realised.std(axis=1),
            "payoff_samples": realised,
        }
