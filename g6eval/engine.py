"""Fase B: G6 reutiliza el motor causal v2.1 sin re-implementar economía.

Este módulo no ejecuta datos reales: expone el motor congelado y verifica que
los pines de costos del contrato G6 son idénticos a los de v2.1 (D-34).
"""
from __future__ import annotations

from decimal import Decimal

from g5eval.errors import ProtocolViolation
from g5eval.v2_1 import protocol as v21_protocol
from g5eval.v2_1.engine import Bar, FundingEvent, PortfolioEngine  # noqa: F401

from . import protocol


def assert_cost_pins_match_v21() -> None:
    config = protocol.load_config()
    costs = config["costs_risk"]
    if Decimal(costs["fee_one_way"]) != Decimal(str(v21_protocol.FEE)):
        raise ProtocolViolation("G6 fee pin differs from frozen v2.1")
    for scenario, value in costs["shortfall_one_way"].items():
        if Decimal(value) != Decimal(str(v21_protocol.SHORTFALL[scenario])):
            raise ProtocolViolation(
                f"G6 shortfall pin differs from v2.1: {scenario}")
    if costs["funding"] != "g3_series_exact_once_same_all_scenarios":
        raise ProtocolViolation("G6 funding policy differs from v2.1")
