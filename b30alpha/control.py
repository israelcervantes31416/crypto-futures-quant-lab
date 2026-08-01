"""From the path law to an action: barriers, utility, sizing, stopping, ruin.

The path law supplies probabilities; this module supplies the economics.  Nothing here
may create edge — under the optional-stopping theorem a barrier policy on a driftless
price has exactly zero gross expectancy — so the honest role of this layer is to decide
*whether* the forecast drift is large enough to clear the fixed round-trip cost, *how
much* to risk given three separate uncertainties, and *when* the remaining conditional
drift no longer justifies the remaining path risk.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .pathlaw import PathLaw

_EPS = 1e-12


@dataclass(frozen=True)
class CostModel:
    """Every cost the mission requires, in basis points of notional."""

    fee_bps_per_side: float
    spread_bps_roundtrip: float
    impact_bps_roundtrip: float
    adverse_multiplier: float

    @property
    def fixed_bps(self) -> float:
        return 2.0 * self.fee_bps_per_side

    @property
    def variable_bps(self) -> float:
        return self.spread_bps_roundtrip + self.impact_bps_roundtrip

    @property
    def baseline_bps(self) -> float:
        return self.fixed_bps + self.variable_bps

    @property
    def adverse_bps(self) -> float:
        return self.fixed_bps + self.adverse_multiplier * self.variable_bps

    def funding_bps(self, side: int, funding_sum: np.ndarray) -> np.ndarray:
        """Realised funding cash flow over the holding period, cost-positive."""
        return side * np.asarray(funding_sum, dtype=np.float64) * 1e4

    @classmethod
    def from_contract(cls, economics: dict) -> "CostModel":
        return cls(
            fee_bps_per_side=float(economics["taker_fee_bps_per_side"]),
            spread_bps_roundtrip=float(economics["baseline_spread_slippage_bps_roundtrip"]),
            impact_bps_roundtrip=float(economics["baseline_impact_bps_roundtrip"]),
            adverse_multiplier=float(economics["adverse_variable_cost_multiplier"]),
        )


@dataclass(frozen=True)
class BarrierFamily:
    """A bounded, economically interpretable set of barriers, never a tuned grid.

    ``minimum_stop_bps`` is an execution-feasibility clamp, not a tuned parameter: a stop
    placed closer than a few round trips of cost is not a risk control but a cost
    generator, since ordinary microstructure noise triggers it and every trigger pays the
    full round trip again.
    """

    name: str
    take_profit_sigma: float
    stop_loss_sigma: float
    hard_maximum_loss_bps: float
    minimum_stop_bps: float = 0.0

    def levels(self, sigma: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        take = (
            np.full_like(sigma, np.inf)
            if not math.isfinite(self.take_profit_sigma)
            else self.take_profit_sigma * sigma
        )
        stop = (
            np.full_like(sigma, np.inf)
            if not math.isfinite(self.stop_loss_sigma)
            else self.stop_loss_sigma * sigma
        )
        stop = np.maximum(stop, self.minimum_stop_bps / 1e4)
        if math.isfinite(self.hard_maximum_loss_bps):
            stop = np.minimum(stop, self.hard_maximum_loss_bps / 1e4)
        return take, stop

    def as_dict(self) -> dict:
        finite = math.isfinite
        return {
            "name": self.name,
            "take_profit_sigma": (
                None if not finite(self.take_profit_sigma) else float(self.take_profit_sigma)
            ),
            "stop_loss_sigma": (
                None if not finite(self.stop_loss_sigma) else float(self.stop_loss_sigma)
            ),
            "hard_maximum_loss_bps": float(self.hard_maximum_loss_bps),
            "minimum_stop_bps": float(self.minimum_stop_bps),
        }


def barrier_family_from_training(
    mfe_over_sigma: np.ndarray,
    mae_over_sigma: np.ndarray,
    contract: dict,
) -> list[BarrierFamily]:
    """Derive the barrier family from the *training* path distribution, once."""
    barriers = contract["barriers"]
    hard = float(barriers["hard_maximum_loss_bps"])
    minimum = float(barriers["minimum_stop_bps"])
    up = mfe_over_sigma[np.isfinite(mfe_over_sigma)]
    down = mae_over_sigma[np.isfinite(mae_over_sigma)]
    symmetric = float(np.median(up))
    # hold_to_horizon carries no volatility-scaled barrier at all: the only exit before
    # the horizon or mandatory daily flat is the absolute hard loss cap.
    family = [BarrierFamily("hold_to_horizon", math.inf, math.inf, hard, minimum)]
    if "symmetric_volatility_scaled" in barriers["family"]:
        family.append(
            BarrierFamily(
                "symmetric_volatility_scaled", symmetric, symmetric, hard, minimum
            )
        )
    if "posterior_quantile_asymmetric" in barriers["family"]:
        family.append(
            BarrierFamily(
                "posterior_quantile_asymmetric",
                float(np.quantile(up, 0.70)),
                float(np.quantile(down, 0.55)),
                hard,
                minimum,
            )
        )
    return family


def certainty_equivalent(pnl: np.ndarray, risk_aversion: float) -> np.ndarray:
    """CARA certainty equivalent, computed stably across the sample axis."""
    scaled = -risk_aversion * pnl
    peak = scaled.max(axis=-1, keepdims=True)
    log_mean = peak[:, 0] + np.log(np.mean(np.exp(scaled - peak), axis=-1))
    return -log_mean / risk_aversion


def expected_shortfall(pnl: np.ndarray, alpha: float) -> np.ndarray:
    ordered = np.sort(pnl, axis=-1)
    tail = max(1, int(round((1.0 - alpha) * ordered.shape[-1])))
    return -ordered[:, :tail].mean(axis=-1)


@dataclass
class SizingRule:
    name: str
    kelly_fraction: float
    maximum_notional: float
    target_sigma_bps: float

    def notional(
        self,
        *,
        capital: np.ndarray,
        sigma: np.ndarray,
        expected_bps: np.ndarray,
        variance_bps2: np.ndarray,
        shrink: np.ndarray,
    ) -> np.ndarray:
        cap = np.minimum(self.maximum_notional, np.maximum(capital, 0.0))
        if self.name == "fixed_small_notional":
            size = np.full_like(sigma, self.maximum_notional)
        elif self.name == "volatility_target":
            size = self.maximum_notional * self.target_sigma_bps / np.maximum(sigma * 1e4, 1.0)
        elif self.name == "robust_fractional_kelly":
            edge = np.maximum(expected_bps, 0.0) / 1e4
            variance = np.maximum(variance_bps2, 1.0) / 1e8
            size = self.kelly_fraction * capital * edge / variance
        else:
            raise ValueError(f"unknown sizing rule {self.name}")
        return np.clip(size * shrink, 0.0, cap)


@dataclass
class ActionQuote:
    """The evaluated economics of one admissible action at one decision time."""

    side: int
    barrier: str
    notional: np.ndarray
    objective: np.ndarray
    certainty_equivalent: np.ndarray
    expected_net_bps: np.ndarray
    expected_shortfall: np.ndarray
    probability_win: np.ndarray
    probability_loss: np.ndarray
    probability_favourable: np.ndarray
    probability_neither: np.ndarray
    expected_hitting_steps: np.ndarray
    take_profit: np.ndarray
    stop_loss: np.ndarray


def quote_action(
    law: PathLaw,
    barrier: BarrierFamily,
    side: int,
    *,
    costs: CostModel,
    funding_sum: np.ndarray,
    contract: dict,
    sizing: SizingRule,
    capital: np.ndarray,
    epistemic_shrink: np.ndarray,
) -> ActionQuote:
    control = contract["control"]
    take, stop = barrier.levels(law.sigma)
    outcome = law.barrier_probabilities(take, stop, side)
    funding_bps = costs.funding_bps(side, funding_sum)
    gross_bps = outcome["payoff_samples"] * 1e4
    net_bps = gross_bps - costs.baseline_bps - funding_bps[:, None]
    expected_net = net_bps.mean(axis=1)
    variance = net_bps.var(axis=1)
    notional = sizing.notional(
        capital=capital,
        sigma=law.sigma,
        expected_bps=expected_net,
        variance_bps2=variance,
        shrink=epistemic_shrink,
    )
    pnl = net_bps * notional[:, None] / 1e4
    equivalent = certainty_equivalent(pnl, float(control["risk_aversion_per_usdt"]))
    shortfall = expected_shortfall(pnl, float(control["expected_shortfall_alpha"]))
    # The CARA certainty equivalent already prices dispersion and tail thickness, so a
    # linear lambda * ES term would double-count risk aversion and, at these magnitudes,
    # would dominate any realistic expectancy.  The economically meaningful object is a
    # tail-risk *budget* relative to reference capital; lambda is then the Lagrange
    # multiplier on that constraint and bites only where the budget is exceeded.
    budget = float(control["expected_shortfall_budget_fraction"]) * float(
        contract["economics"]["starting_capital_usdt"]
    )
    excess = np.maximum(shortfall - budget, 0.0)
    penalty = (
        float(control["uncertainty_penalty_weight"])
        * notional
        * law.sigma
        * (law.drift_epistemic + law.structural_stress)
    )
    objective = (
        equivalent
        - float(control["expected_shortfall_weight"]) * excess
        - penalty
    )
    return ActionQuote(
        side=side,
        barrier=barrier.name,
        notional=notional,
        objective=objective,
        certainty_equivalent=equivalent,
        expected_net_bps=expected_net,
        expected_shortfall=shortfall,
        probability_win=outcome["probability_win"],
        probability_loss=outcome["probability_loss"],
        probability_favourable=outcome["probability_favourable"],
        probability_neither=outcome["probability_neither"],
        expected_hitting_steps=outcome["expected_hitting_steps"],
        take_profit=take,
        stop_loss=stop,
    )


def choose_action(quotes: list[ActionQuote]) -> tuple[np.ndarray, list[ActionQuote]]:
    """FLAT is the default: an action is taken only if its objective is positive."""
    stacked = np.stack([quote.objective for quote in quotes], axis=0)
    best = np.argmax(stacked, axis=0)
    value = np.take_along_axis(stacked, best[None, :], axis=0)[0]
    chosen = np.where(value > 0.0, best, -1)
    return chosen, quotes


@dataclass
class ContinuationPolicy:
    """Causal optimal stopping evaluated at the checkpoint's own state.

    The continuation value of an open position is the conditional drift over the time
    that actually remains, priced by the drift and scale laws whose target horizon is
    the closest one at or below that remaining time.  The round-trip exit cost is paid
    whether we exit now or later, so it cancels and must not enter the comparison; only
    the remaining funding cash flow does.
    """

    horizons: dict[str, int]
    minimum_continuation_bps: float

    def horizon_for(self, remaining_buckets: int) -> str | None:
        usable = [
            (buckets, label)
            for label, buckets in self.horizons.items()
            if buckets <= remaining_buckets
        ]
        if not usable:
            return None
        return max(usable)[1]

    def exit_now(
        self,
        *,
        side: int,
        sigma: float,
        drift: float,
        funding_bps: float,
        structural_break: bool,
    ) -> bool:
        if structural_break:
            return True
        continuation_bps = side * drift * sigma * 1e4 - funding_bps
        return continuation_bps < self.minimum_continuation_bps


def risk_of_ruin(
    trade_pnl: np.ndarray,
    blocks: np.ndarray,
    *,
    capital: float,
    floor: float,
    replicates: int = 4000,
    seed: int = 0,
) -> dict:
    """Day-block bootstrap of the realised trade sequence.  No IID resampling."""
    if trade_pnl.size == 0:
        return {
            "replicates": 0,
            "probability_below_floor": 0.0,
            "median_maximum_drawdown": 0.0,
            "p95_maximum_drawdown": 0.0,
            "median_final_equity": capital,
            "p05_final_equity": capital,
            "expected_longest_losing_streak": 0.0,
            "median_recovery_trades": 0.0,
        }
    unique = np.unique(blocks)
    grouped = [trade_pnl[blocks == block] for block in unique]
    rng = np.random.default_rng(seed)
    breaches = 0
    drawdowns = np.empty(replicates)
    finals = np.empty(replicates)
    streaks = np.empty(replicates)
    recoveries = np.empty(replicates)
    for replicate in range(replicates):
        picked = rng.integers(0, len(grouped), len(grouped))
        sequence = np.concatenate([grouped[index] for index in picked])
        equity = capital + np.cumsum(sequence)
        peak = np.maximum.accumulate(np.concatenate([[capital], equity]))[1:]
        drawdowns[replicate] = float((peak - equity).max())
        finals[replicate] = float(equity[-1])
        breaches += int(equity.min() < floor)
        losing = sequence < 0
        best = current = 0
        for value in losing:
            current = current + 1 if value else 0
            best = max(best, current)
        streaks[replicate] = best
        under = equity < peak
        run = longest = 0
        for value in under:
            run = run + 1 if value else 0
            longest = max(longest, run)
        recoveries[replicate] = longest
    return {
        "replicates": replicates,
        "probability_below_floor": breaches / replicates,
        "median_maximum_drawdown": float(np.median(drawdowns)),
        "p95_maximum_drawdown": float(np.quantile(drawdowns, 0.95)),
        "median_final_equity": float(np.median(finals)),
        "p05_final_equity": float(np.quantile(finals, 0.05)),
        "expected_longest_losing_streak": float(streaks.mean()),
        "median_recovery_trades": float(np.median(recoveries)),
    }


def select_non_overlapping(records: list[dict]) -> list[dict]:
    """One unlevered position, highest objective wins, reset at mandatory daily flat."""
    by_time: dict[int, list[dict]] = {}
    for record in records:
        by_time.setdefault(record["entry_ms"], []).append(record)
    selected: list[dict] = []
    open_until = -1
    current_day = None
    for stamp in sorted(by_time):
        candidates = by_time[stamp]
        day = candidates[0]["day"]
        if day != current_day:
            current_day, open_until = day, -1
        if stamp < open_until:
            continue
        choice = max(candidates, key=lambda row: (row["objective"], -row["symbol_code"]))
        selected.append(choice)
        open_until = choice["exit_ms"]
    return selected
