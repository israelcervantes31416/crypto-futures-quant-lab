"""Action-value policy.  Pure functions shared verbatim by replay and runtime.

The policy never asks "is the point forecast positive".  For every state it prices
four actions and takes the best one, where the price of doing nothing is zero and
is a real competitor:

    U(OPEN)   = mu_net - lambda * shortfall_penalty - opportunity
    U(HOLD)   = mu_remaining_net - expected_funding - stop_hazard_cost - break_cost
    U(REDUCE) = risk_relief - commission - impact - forgone_upside
    U(EXIT)   = -exit_cost, i.e. stop paying to be exposed

Entry additionally requires a pre-frozen conservative screen: a one-sided lower
confidence bound on the *conditional mean* net return must clear zero, and the
calibrated probability of a positive net return must clear its threshold.  Both
thresholds are frozen in the protocol before any candidate result is computed.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

FLAT = "FLAT"
OPEN_LONG = "OPEN_LONG"
OPEN_SHORT = "OPEN_SHORT"
HOLD = "HOLD"
REDUCE = "REDUCE"
EXIT = "EXIT"

ACTIONS = (FLAT, OPEN_LONG, OPEN_SHORT, HOLD, REDUCE, EXIT)


@dataclass(frozen=True)
class PolicyConfig:
    """Every threshold here is frozen before results are observed."""

    #: One-sided z for the lower confidence bound on the conditional mean.
    entry_confidence_z: float = 1.0
    #: Calibrated probability of a positive net return required to open.
    minimum_probability_net_positive: float = 0.520
    #: Extra edge demanded on top of modelled cost, in basis points.
    safety_margin_bps: float = 2.0
    #: Weight on the conditional expected shortfall in the utility.
    shortfall_aversion: float = 0.06
    #: Probability level of the shortfall used in the utility.
    shortfall_probability: float = 0.05
    #: A hold is abandoned once its expected remaining net edge falls below this.
    hold_exit_margin_bps: float = 0.0
    #: Positions are not discretionarily closed before this many bars.
    minimum_hold_bars: int = 4
    #: Probability of touching the stop above which an entry is refused.
    maximum_stop_probability: float = 0.55
    #: Regime posterior of turbulence above which no new risk is taken.
    maximum_turbulent_posterior: float = 0.85
    #: Break intensity above which the state is treated as a transition.
    maximum_break_intensity: float = 0.55
    #: Require the shrunk mean rather than the raw mean for admissibility.
    use_shrunk_mean: bool = True


@dataclass(frozen=True)
class ActionValues:
    action: str
    value: float
    expected_net: float
    lower_confidence_net: float
    probability_net_positive: float
    expected_shortfall: float
    rejection: str | None = None


def utility(
    *, expected_net: float, shortfall: float, config: PolicyConfig
) -> float:
    """Mean minus an asymmetric penalty on the conditional lower tail."""
    penalty = max(0.0, -float(shortfall))
    return float(expected_net) - config.shortfall_aversion * penalty


def evaluate_entry(
    *,
    side: int,
    mu: float,
    se_mu: float,
    sigma: float,
    law,
    round_trip_cost_fraction: float,
    funding_forecast_fraction: float,
    stop_probability: float,
    turbulent_posterior: float,
    break_intensity: float,
    config: PolicyConfig,
) -> ActionValues:
    """Price OPEN against FLAT for one side of one symbol at one bar."""
    margin = config.safety_margin_bps / 10_000.0
    signed_mu = side * float(mu)
    if config.use_shrunk_mean:
        signal = signed_mu * signed_mu
        noise = float(se_mu) * float(se_mu)
        signed_mu = signed_mu * (signal / max(signal + noise, 1e-30))
    expected_net = (
        signed_mu
        - float(round_trip_cost_fraction)
        - side * float(funding_forecast_fraction)
        - margin
    )
    lower_confidence = expected_net - config.entry_confidence_z * float(se_mu)

    threshold = (
        side * (float(round_trip_cost_fraction) + margin)
        + float(funding_forecast_fraction)
    )
    if sigma > 1e-15 and np.isfinite(sigma):
        standardised = (side * threshold - side * float(mu)) / float(sigma)
        probability = float(1.0 - law.cdf(np.asarray(standardised)))
        shortfall = side * float(mu) + float(sigma) * law.expected_shortfall(
            config.shortfall_probability
        )
    else:
        probability = float("nan")
        shortfall = float("nan")

    value = utility(
        expected_net=expected_net, shortfall=shortfall, config=config
    )

    rejection = None
    if not np.isfinite(lower_confidence) or lower_confidence <= 0.0:
        rejection = "MEAN_LOWER_BOUND_DOES_NOT_CLEAR_COST"
    elif not np.isfinite(probability) or (
        probability <= config.minimum_probability_net_positive
    ):
        rejection = "CALIBRATED_PROBABILITY_BELOW_THRESHOLD"
    elif not np.isfinite(value) or value <= 0.0:
        rejection = "UTILITY_OF_OPEN_BELOW_FLAT"
    elif stop_probability > config.maximum_stop_probability:
        rejection = "STOP_PROBABILITY_TOO_HIGH"
    elif (
        np.isfinite(turbulent_posterior)
        and turbulent_posterior > config.maximum_turbulent_posterior
    ):
        rejection = "TURBULENT_REGIME"
    elif (
        np.isfinite(break_intensity)
        and break_intensity > config.maximum_break_intensity
    ):
        rejection = "STRUCTURAL_BREAK_IN_PROGRESS"

    return ActionValues(
        action=OPEN_LONG if side > 0 else OPEN_SHORT,
        value=value,
        expected_net=expected_net,
        lower_confidence_net=lower_confidence,
        probability_net_positive=probability,
        expected_shortfall=shortfall,
        rejection=rejection,
    )


def evaluate_hold(
    *,
    side: int,
    mu: float,
    se_mu: float,
    sigma: float,
    law,
    exit_cost_fraction: float,
    funding_forecast_fraction: float,
    stop_probability: float,
    break_intensity: float,
    held_bars: int,
    config: PolicyConfig,
) -> ActionValues:
    """Price HOLD against EXIT for an open position.

    Holding is not free: it pays funding, it carries stop hazard, and it forgoes
    the option of redeploying the risk budget.  Exiting costs one taker side.
    """
    margin = config.hold_exit_margin_bps / 10_000.0
    remaining = side * float(mu) - side * float(funding_forecast_fraction)
    if sigma > 1e-15 and np.isfinite(sigma):
        shortfall = side * float(mu) + float(sigma) * law.expected_shortfall(
            config.shortfall_probability
        )
        standardised = (0.0 - side * float(mu)) / float(sigma)
        probability = float(1.0 - law.cdf(np.asarray(standardised)))
    else:
        shortfall = float("nan")
        probability = float("nan")
    hazard_cost = float(stop_probability) * abs(float(sigma)) if np.isfinite(sigma) else 0.0
    hold_value = (
        utility(expected_net=remaining, shortfall=shortfall, config=config)
        - hazard_cost * config.shortfall_aversion
        - float(break_intensity) * abs(remaining)
    )
    exit_value = -float(exit_cost_fraction)
    if held_bars < config.minimum_hold_bars:
        action = HOLD
        rejection = "BELOW_MINIMUM_HOLD"
    elif hold_value > exit_value + margin:
        action = HOLD
        rejection = None
    else:
        action = EXIT
        rejection = None
    return ActionValues(
        action=action,
        value=hold_value - exit_value,
        expected_net=remaining,
        lower_confidence_net=remaining - config.entry_confidence_z * float(se_mu),
        probability_net_positive=probability,
        expected_shortfall=shortfall,
        rejection=rejection,
    )


def policy_contract(config: PolicyConfig) -> dict:
    return {
        "actions": list(ACTIONS),
        "entry_requires_all_of": [
            "lower confidence bound on conditional mean net return > 0",
            "calibrated P(net return > 0) > minimum_probability_net_positive",
            "utility(OPEN) > utility(FLAT) = 0",
            "stop probability <= maximum_stop_probability",
            "regime is tradable (not TRANSITION or UNKNOWN)",
        ],
        "utility": "expected net return - shortfall_aversion * max(0, -ES)",
        "entry_confidence_z": config.entry_confidence_z,
        "minimum_probability_net_positive":
            config.minimum_probability_net_positive,
        "safety_margin_bps": config.safety_margin_bps,
        "shortfall_aversion": config.shortfall_aversion,
        "shortfall_probability": config.shortfall_probability,
        "minimum_hold_bars": config.minimum_hold_bars,
        "maximum_stop_probability": config.maximum_stop_probability,
        "maximum_turbulent_posterior": config.maximum_turbulent_posterior,
        "maximum_break_intensity": config.maximum_break_intensity,
        "shrinkage": "empirical Bayes toward zero by signal-to-noise"
        if config.use_shrunk_mean
        else "none",
        "point_forecast_alone_can_open": False,
        "thresholds_frozen_before_results": True,
    }
