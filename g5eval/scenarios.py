"""Escenarios de costos preinscritos (frozen §12, D-30): base/adverse/stress.

Mismos datos, mismas señales, mismo sizing; solo cambian los componentes de
costo autorizados:
- base:    fee taker + funding observado + shortfall p50 development.
- adverse: fee taker + receipts de funding = 0, pagos = max(observado, p90
           pagador development) + shortfall p90.
- stress:  fee taker + receipts = 0, pagos = max(observado, p99 pagador
           development) + peor shortfall development (diagnóstico; nunca
           mejora clasificación).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from . import protocol
from .band import CostCalibrationSet
from .errors import ProtocolViolation


@dataclass(frozen=True)
class FundingScenarioPolicy:
    """Transformación contractual del cashflow de funding por escenario.

    El cashflow del motor es CF = -s·q·mark·rate. `receipts_zeroed` anula los
    cobros (CF > 0). `payer_rate_floor` eleva la tasa en magnitud cuando la
    posición paga, nunca cuando cobra.
    """
    name: str
    receipts_zeroed: bool
    payer_rate_floor: Decimal | None

    def effective_rate(self, *, signed_qty: Decimal, rate: Decimal) -> Decimal:
        if signed_qty == 0:
            return rate
        pays = (signed_qty > 0 and rate > 0) or (signed_qty < 0 and rate < 0)
        if pays:
            if self.payer_rate_floor is None:
                return rate
            floor = abs(self.payer_rate_floor)
            magnitude = max(abs(rate), floor)
            return magnitude if rate > 0 else -magnitude
        if self.receipts_zeroed:
            return Decimal(0)
        return rate


@dataclass(frozen=True)
class ScenarioCosts:
    name: str
    shortfall_percentile_key: str
    funding_policy: FundingScenarioPolicy


def scenario_costs(name: str, *, payer_p90: Decimal | None,
                   payer_p99: Decimal | None) -> ScenarioCosts:
    if name not in protocol.SCENARIOS:
        raise ProtocolViolation(f"unknown scenario: {name}")
    key = protocol.SHORTFALL_PERCENTILE_BY_SCENARIO[name]
    if name == "base":
        policy = FundingScenarioPolicy("base", receipts_zeroed=False,
                                       payer_rate_floor=None)
    elif name == "adverse":
        if payer_p90 is None:
            raise ProtocolViolation("adverse scenario requires development payer p90")
        policy = FundingScenarioPolicy("adverse", receipts_zeroed=True,
                                       payer_rate_floor=payer_p90)
    else:
        if payer_p99 is None:
            raise ProtocolViolation("stress scenario requires development payer p99")
        policy = FundingScenarioPolicy("stress", receipts_zeroed=True,
                                       payer_rate_floor=payer_p99)
    return ScenarioCosts(name=name, shortfall_percentile_key=key,
                         funding_policy=policy)


def scenario_shortfall_rate(calibration_percentiles: dict[str, Decimal],
                            scenario: ScenarioCosts) -> Decimal:
    try:
        return calibration_percentiles[scenario.shortfall_percentile_key]
    except KeyError as exc:
        raise ProtocolViolation(
            f"shortfall percentile missing for scenario {scenario.name}") from exc
