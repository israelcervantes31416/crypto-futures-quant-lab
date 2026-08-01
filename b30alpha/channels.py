"""Drift-channel screening: which non-martingale structures exist at all?

Under the optional-stopping theorem a barrier or stopping policy on a martingale has
exactly zero gross expectancy, so the whole mission depends on a conditional drift
E[R_H | F_t] != 0.  R-squared is a hopeless statistic at this signal size: a genuine
edge of 30 bps against a 220 bps horizon standard deviation is an R-squared of 0.0002,
which a fitted model will lose in its own estimation noise.  The economically sufficient
estimator is E[s_t R_H] in basis points with day-clustered inference, where s_t is a
signal whose sign convention is fixed by theory *before* measurement.

Each channel also reports the decomposition E[s R] = Cov(s, R) + E[s] E[R].  The second
term is a directional tilt that merely bets on the sample's own drift; on these 42
regime-sampled days the monthly 8h mean return alternates by +-40 to 75 bps, so a channel
whose edge is mostly tilt is an artefact and must be visible as one.

This screening is exploratory and runs over the whole span, which is precisely why the
mechanism it selects cannot be treated as clean out-of-sample evidence.
"""
from __future__ import annotations

import datetime as dt

import numpy as np

from .calibration import block_bootstrap_mean
from .contracts import canonical_bytes, contract_hash, load_contract, sha256_bytes
from .data import load_event_panel
from .measures import build_state
from .paths import research_root

SEED = 20260730


def _quantile_gate(values: np.ndarray, level: float, above: bool = True) -> np.ndarray:
    threshold = np.nanquantile(values, level)
    return values > threshold if above else values < threshold


def screen_channels(*, verbose: bool = True) -> dict:
    contract = load_contract()
    panel = load_event_panel(verify=True)
    state = build_state(panel, contract)
    flat = state.flat
    column = lambda name: flat(state.column(name))
    day = flat(np.repeat(state.day_code[:, None], state.times, axis=1))
    month = flat(np.repeat(state.month[:, None], state.times, axis=1))
    cost = float(contract["economics"]["round_trip_cost_bps_baseline"])
    horizons = sorted(state.horizons, key=lambda k: state.horizons[k])
    future = {label: flat(state.future[f"return_{label}"]) * 1e4 for label in horizons}

    variance_1h = np.exp(column("lvar_1h"))
    expansion = column("vol_expansion")
    return_15m, return_1h, return_4h = (
        column("ret_15m"), column("ret_1h"), column("ret_4h")
    )
    open_interest_up = column("oi_change_1h") > 0

    channels: dict[str, tuple[np.ndarray, np.ndarray | None, str]] = {
        "momentum_1h": (return_1h, None, "time-series momentum continues"),
        "momentum_4h": (return_4h, None, "time-series momentum continues"),
        "reversal_15m": (-return_15m, None, "short-horizon reversal"),
        "flow_imbalance_perp_1h": (
            column("ofi_notional_1h"), None, "permanent impact of aggressive flow"
        ),
        "flow_imbalance_spot_1h": (
            column("ofi_spot_1h"), None, "spot flow leads the perpetual"
        ),
        "basis_reversion": (
            -column("basis_deviation_bps"), None, "perpetual reverts toward spot"
        ),
        "premium_reversion": (
            -column("premium_bps"), None, "premium index mean reverts"
        ),
        "funding_carry": (
            -column("funding_bps"), None, "short when longs pay funding"
        ),
        "spot_perp_leadlag": (
            column("leadlag_5m"), None, "cross-market lead-lag is monetisable"
        ),
        "momentum_low_volatility": (
            return_1h, _quantile_gate(variance_1h, 0.30, above=False),
            "momentum in the quiet state",
        ),
        "momentum_high_volatility": (
            return_1h, _quantile_gate(variance_1h, 0.70),
            "momentum in the active state",
        ),
        "momentum_on_volatility_expansion": (
            return_1h, _quantile_gate(expansion, 0.80),
            "volatility expansion with directional persistence",
        ),
        "reversion_after_flow_shock": (
            -return_15m, _quantile_gate(np.abs(return_15m), 0.90),
            "jump or liquidity shock followed by mean reversion",
        ),
        "momentum_with_rising_open_interest": (
            return_1h, open_interest_up,
            "new positioning confirms the trend",
        ),
    }

    rows = []
    for name, (signal, gate, hypothesis) in channels.items():
        sign = np.sign(signal)
        base = sign != 0
        if gate is not None:
            base = base & gate
        entry = {"channel": name, "hypothesis": hypothesis, "n": int(base.sum())}
        for label in horizons:
            outcome = future[label]
            product = (sign * outcome)[base]
            inference = block_bootstrap_mean(
                product, day[base], replicates=2000, seed=SEED
            )
            tilt = float(sign[base].mean() * outcome[base].mean())
            entry[label] = {
                "gross_expectancy_bps": inference["mean"],
                "t_day_clustered": inference["t"],
                "p05_bps": inference["p05"],
                "covariance_component_bps": inference["mean"] - tilt,
                "directional_tilt_bps": tilt,
                "net_expectancy_bps": inference["mean"] - cost,
                "positive_months": int(
                    sum(
                        (sign * outcome)[base & (month == value)].mean() > 0
                        for value in np.unique(month)
                    )
                ),
            }
        rows.append(entry)
        if verbose:
            primary = f"{int(contract['horizon']['primary_hours'])}h"
            cell = entry[primary]
            print(
                f"  {name:36s}{cell['gross_expectancy_bps']:+8.2f}bps "
                f"t={cell['t_day_clustered']:+5.2f} "
                f"cov={cell['covariance_component_bps']:+7.2f} "
                f"tilt={cell['directional_tilt_bps']:+7.2f} "
                f"mo+={cell['positive_months']}/7 n={entry['n']}",
                flush=True,
            )

    # Variance ratios: VR > 1 is trend, VR < 1 is reversion.  A drift that only exists at
    # long horizons should show up here and nowhere else.
    log_price = np.log(panel.field("price")[:, :, 1])
    ratios = {}
    for base_buckets, multiple in ((720, 2), (720, 4), (720, 8), (180, 4), (60, 4)):
        long_index = np.arange(0, log_price.shape[1] - base_buckets * multiple,
                               base_buckets * multiple)
        short_index = np.arange(0, log_price.shape[1] - base_buckets, base_buckets)
        long_return = log_price[:, long_index + base_buckets * multiple] - log_price[:, long_index]
        short_return = log_price[:, short_index + base_buckets] - log_price[:, short_index]
        ratios[f"{base_buckets * 5}s_x{multiple}"] = float(
            long_return.var() / (multiple * short_return.var())
        )

    power = {}
    for label in horizons:
        buckets = state.horizons[label]
        independent = (17280 // buckets) * state.groups
        deviation = float(future[label].std())
        power[label] = {
            "non_overlapping_windows": int(independent),
            "horizon_sd_bps": deviation,
            "sharpe_per_trade_needed_for_cost": cost / deviation,
            "independent_outcomes_needed_for_t2": int((2.0 * deviation / cost) ** 2),
        }

    payload = {
        "schema": "b30-drift-channel-screening-v1",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "contract_sha256": contract_hash(),
        "purpose": (
            "identify which non-martingale structures exist before any policy is built; "
            "exploratory over the whole span and therefore not clean out-of-sample "
            "evidence for the mechanism it selects"
        ),
        "dataset_id": panel.dataset_id,
        "decision_points": int(state.groups * state.times),
        "independent_days": int(np.unique(day).size),
        "round_trip_cost_bps": cost,
        "sign_conventions_fixed_before_measurement": True,
        "channels": rows,
        "variance_ratios": ratios,
        "statistical_power": power,
    }
    payload["screening_sha256"] = sha256_bytes(canonical_bytes(payload))
    from .experiment import atomic_json

    atomic_json(research_root() / "channel_screening.json", payload)
    return payload
