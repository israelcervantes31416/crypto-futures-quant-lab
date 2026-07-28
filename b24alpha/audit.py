"""Independent B24 replay ledger and causal-contract audit."""
from __future__ import annotations

import numpy as np

from .costs import CostModel, spread_bps_proxy
from .panel import Panel
from .replay import ReplayConfig, ReplayResult


def audit_replay(
    result: ReplayResult,
    panel: Panel,
    *,
    cost: CostModel,
    config: ReplayConfig,
) -> dict:
    spread = spread_bps_proxy(
        panel.field("high"),
        panel.field("low"),
        panel.field("close"),
        panel.field("trade_count"),
    )
    quote = panel.field("quote_volume")
    funding = panel.field("funding_applied")
    maximum_identity_error = 0.0
    maximum_fee_error = 0.0
    maximum_slippage_error = 0.0
    maximum_funding_error = 0.0
    same_close_entries = 0
    quantity_failures = 0
    hard_cap_failures = 0
    stop_fill_failures = 0
    for trade in result.trades:
        column = panel.symbols.index(trade.symbol)
        identity = (
            trade.gross_usdt
            - trade.fees_usdt
            - trade.slippage_usdt
            - trade.funding_usdt
        )
        maximum_identity_error = max(
            maximum_identity_error, abs(identity - trade.net_usdt)
        )
        entry_notional = trade.quantity * trade.entry_mid
        exit_notional = trade.quantity * trade.exit_mid
        expected_fee = (
            entry_notional + exit_notional
        ) * cost.fee_fraction()
        maximum_fee_error = max(
            maximum_fee_error, abs(expected_fee - trade.fees_usdt)
        )
        entry_participation = entry_notional / max(
            float(quote[trade.entry_index, column]),
            entry_notional,
            1e-12,
        )
        exit_participation = exit_notional / max(
            float(quote[trade.exit_index, column]),
            exit_notional,
            1e-12,
        )
        expected_slippage = (
            entry_notional * cost.slippage_fraction(
                float(spread[trade.entry_index, column]),
                entry_participation,
            )
            + exit_notional * cost.slippage_fraction(
                float(spread[trade.exit_index, column]),
                exit_participation,
            )
        )
        maximum_slippage_error = max(
            maximum_slippage_error,
            abs(expected_slippage - trade.slippage_usdt),
        )
        expected_funding = (
            entry_notional
            * trade.side
            * float(np.nansum(funding[
                trade.entry_index:trade.exit_index + 1, column
            ]))
        )
        maximum_funding_error = max(
            maximum_funding_error,
            abs(expected_funding - trade.funding_usdt),
        )
        if trade.entry_index <= trade.signal_index:
            same_close_entries += 1
        quantized = (
            np.floor(
                trade.quantity / config.quantity_step + 1e-12
            ) * config.quantity_step
        )
        if not np.isclose(quantized, trade.quantity, atol=1e-12):
            quantity_failures += 1
        if trade.duration_bars > config.hard_cap_bars:
            hard_cap_failures += 1
        if trade.exit_reason == "STOP":
            if trade.side > 0 and trade.exit_mid > (
                trade.entry_mid * (1.0 - config.minimum_stop_fraction)
            ):
                stop_fill_failures += 1
            if trade.side < 0 and trade.exit_mid < (
                trade.entry_mid * (1.0 + config.minimum_stop_fraction)
            ):
                stop_fill_failures += 1
    valid = (
        maximum_identity_error <= 1e-9
        and maximum_fee_error <= 1e-9
        and maximum_slippage_error <= 1e-9
        and maximum_funding_error <= 1e-9
        and same_close_entries == 0
        and quantity_failures == 0
        and hard_cap_failures == 0
        and stop_fill_failures == 0
    )
    return {
        "valid": valid,
        "maximum_net_identity_error": maximum_identity_error,
        "maximum_fee_recalculation_error": maximum_fee_error,
        "maximum_slippage_recalculation_error": maximum_slippage_error,
        "maximum_funding_recalculation_error": maximum_funding_error,
        "same_close_entries": same_close_entries,
        "quantity_failures": quantity_failures,
        "hard_cap_failures": hard_cap_failures,
        "stop_fill_failures": stop_fill_failures,
    }
