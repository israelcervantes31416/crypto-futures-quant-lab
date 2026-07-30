"""Fixed B28 research and execution semantics."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

ACTIVE_SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
FAMILY_IDS = ("H", "S", "L")

M15_MS = 900_000
HOUR_BARS = 4
PRIMARY_HORIZON_BARS = 16
AUXILIARY_HORIZON_BARS = (8, 32)
MAXIMUM_TARGET_HORIZON_BARS = max(
    PRIMARY_HORIZON_BARS, *AUXILIARY_HORIZON_BARS
)

B28_DATA_ROOT = Path(
    r"C:\Users\israe\TradingData\crypto-futures-quant-lab-data\track_b"
)
B28_RESEARCH_ROOT = B28_DATA_ROOT / "b28" / "research"
B28_SHADOW_ROOT = B28_DATA_ROOT / "b28" / "shadow"
B26_ORTHOGONAL_ROOT = B28_DATA_ROOT / "b26_research" / "normalized"
B26_COLLECTOR_ROOT = B28_DATA_ROOT / "b26_shadow"


@dataclass(frozen=True)
class EconomicContract:
    """Conservative, unlevered discovery economics."""

    initial_capital_usdt: float = 10_000.0
    notional_per_trade_usdt: float = 1_000.0
    maximum_simultaneous_positions: int = 2
    taker_fee_bps_per_side: float = 5.0
    minimum_slippage_bps_per_side: float = 0.5
    impact_coefficient_bps: float = 10.0
    adverse_cost_multiplier: float = 1.5
    cost_hurdle_multiplier: float = 1.25
    minimum_probability_cover_cost: float = 0.56
    maximum_change_probability: float = 0.50
    maximum_downside_quantile_fraction: float = 0.03
    minimum_positive_periods: int = 4
    maximum_drawdown_fraction: float = 0.10

    def as_dict(self) -> dict:
        return asdict(self)


ECONOMIC_CONTRACT = EconomicContract()

FAMILY_SPECS = {
    "H": {
        "candidate_id": "B28-H-RELATIVE-MARKED-HAWKES",
        "model": (
            "regularized bivariate exponential-kernel marked Hawkes state "
            "with cross-sectional excitation residual"
        ),
        "decay_per_15m": 0.7788007830714049,
        "ridge_penalty": 12.0,
        "mechanism": (
            "asymmetric self/cross excitation in aggressive buy/sell flow "
            "predicts continuation versus exhaustion"
        ),
    },
    "S": {
        "candidate_id": "B28-S-CALIBRATED-ROBUST-PRESSURE-CP",
        "model": (
            "robust calibrated Kalman pressure filter with causal change score"
        ),
        "state_persistence": 0.97,
        "ridge_penalty": 16.0,
        "mechanism": (
            "latent directional pressure filters noisy return, flow, basis, "
            "funding, liquidity and positioning observations"
        ),
    },
    "L": {
        "candidate_id": "B28-L-SYMBOL-LOCAL-LEAD-LAG-DISTRIBUTION",
        "model": (
            "symbol-local regularized lead-lag regression with conformal abstention"
        ),
        "ridge_penalty": 24.0,
        "conformal_quantile": 0.90,
        "mechanism": (
            "lagged innovations in the liquid cross-asset complex predict "
            "delayed four-hour reactions"
        ),
    },
}


def contract_payload() -> dict:
    return {
        "symbols": list(ACTIVE_SYMBOLS),
        "primary_horizon_bars": PRIMARY_HORIZON_BARS,
        "auxiliary_horizon_bars": list(AUXILIARY_HORIZON_BARS),
        "decision_grid": (
            "confirmed 15m closes at 00/04/08/12/16 UTC; no 20 UTC entry "
            "so every position is flat before the next UTC boundary"
        ),
        "entry": "next 15m open after the decision",
        "exit": "open exactly 16 bars after entry",
        "positioning": "fixed unlevered notional, at most two concurrent positions",
        "economics": ECONOMIC_CONTRACT.as_dict(),
        "families": FAMILY_SPECS,
        "sealed_splits": ["VALIDATION", "TEST"],
        "sealed_splits_opened": [],
    }
