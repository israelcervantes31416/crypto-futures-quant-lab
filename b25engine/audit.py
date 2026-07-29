"""Independent ledger and contract audit.

B24's audit recomputed ``net`` from the very fields the replay had already
combined, so its "accounting identity" was an identity in the algebraic sense and
could never fail.  Here every component is rebuilt from **panel primitives**
(prices, quantity, the scenario's rate card, the funding series, the observed
quote volumes) and only then compared with what the replay booked.

The quantization check is also rewritten.  B24 re-floored an already-quantized
quantity: ``floor(0.123 / 0.001)`` is 122 in IEEE-754, so a legal quantity was
reported as a step violation.  Distance from the step grid is measured instead,
and numerical tolerance is reported separately from a genuine violation.
"""
from __future__ import annotations

import numpy as np

from .clock import ABSOLUTE_HARD_CAP_MS
from .costs import (
    ExecutionScenario,
    on_step_grid,
    participation_of,
    steps_off_grid,
)
from .replay import EvaluationMode, ReplayConfig, ReplayResult

#: USDT tolerance for the ledger identity, generous relative to 5,000 of equity.
LEDGER_TOLERANCE = 1e-6


def audit_replay(
    result: ReplayResult,
    panel,
    *,
    scenario: ExecutionScenario,
    config: ReplayConfig,
    context,
) -> dict:
    quote = panel.field("quote_volume")
    funding = panel.field("funding_applied")
    open_ = panel.field("open")
    opens = panel.opens

    entry_price_mismatches = 0
    exit_price_mismatches = 0
    maximum_net_error = 0.0
    maximum_fee_error = 0.0
    maximum_execution_error = 0.0
    maximum_funding_error = 0.0
    maximum_participation_error = 0.0
    same_close_entries = 0
    step_violations = 0
    numeric_tolerance_notes = 0
    below_minimum_notional = 0
    hard_cap_violations = 0
    stop_fill_violations = 0
    negative_quantity = 0
    stale_exits = 0

    for trade in result.trades:
        column = trade.column
        entry_notional = trade.quantity * trade.entry_price
        exit_notional = trade.quantity * trade.exit_price

        entry_volume = float(quote[trade.entry_index, column])
        if not np.isfinite(entry_volume) or entry_volume <= 0.0:
            entry_volume = float(
                context.causal_quote_volume[trade.entry_index, column]
            )
        exit_volume = float(quote[trade.exit_index, column])
        if not np.isfinite(exit_volume) or exit_volume <= 0.0:
            exit_volume = float(
                context.causal_quote_volume[trade.exit_index, column]
            )
        if not np.isfinite(exit_volume) or exit_volume <= 0.0:
            exit_volume = max(exit_notional, 1.0)

        entry_participation = participation_of(
            quote_notional=entry_notional, bar_quote_volume=entry_volume
        )
        exit_participation = participation_of(
            quote_notional=exit_notional, bar_quote_volume=exit_volume
        )
        maximum_participation_error = max(
            maximum_participation_error,
            abs(entry_participation - trade.entry_participation),
            abs(exit_participation - trade.exit_participation),
        )

        expected_fee = entry_notional * scenario.fee_fraction(
            maker=trade.entry_maker
        ) + exit_notional * scenario.fee_fraction(maker=trade.exit_maker)
        expected_execution = entry_notional * scenario.execution_fraction(
            trade.entry_spread_bps, entry_participation, maker=trade.entry_maker
        ) + exit_notional * scenario.execution_fraction(
            trade.exit_spread_bps, exit_participation, maker=trade.exit_maker
        )
        # A settlement carried by bar i lands on that bar's close, so a position
        # closed at the open of its exit bar never reaches it: the window is
        # half-open, [entry_index, exit_index).
        settled = funding[trade.entry_index: trade.exit_index, column]
        expected_funding = (
            entry_notional * trade.side * float(np.nansum(settled))
        )
        expected_gross = (
            trade.side * (trade.exit_price - trade.entry_price) * trade.quantity
        )
        expected_net = (
            expected_gross - expected_fee - expected_execution - expected_funding
        )

        maximum_fee_error = max(
            maximum_fee_error, abs(expected_fee - trade.fees_usdt)
        )
        maximum_execution_error = max(
            maximum_execution_error, abs(expected_execution - trade.execution_usdt)
        )
        maximum_funding_error = max(
            maximum_funding_error, abs(expected_funding - trade.funding_usdt)
        )
        maximum_net_error = max(maximum_net_error, abs(expected_net - trade.net_usdt))

        if trade.entry_index <= trade.signal_index:
            same_close_entries += 1
        # The declared contract is "fill at the open of the execution bar".  An
        # index one bar later is not enough: the *price* must be that bar's open,
        # otherwise a close-to-close fill hides behind a correct-looking index.
        contract_entry = float(open_[trade.entry_index, column])
        if not np.isfinite(contract_entry) or abs(
            contract_entry - trade.entry_price
        ) > 1e-9 * max(1.0, abs(contract_entry)):
            entry_price_mismatches += 1
        if trade.exit_price_source == "OPEN":
            contract_exit = float(open_[trade.exit_index, column])
            if not np.isfinite(contract_exit) or abs(
                contract_exit - trade.exit_price
            ) > 1e-9 * max(1.0, abs(contract_exit)):
                exit_price_mismatches += 1
        off_grid = steps_off_grid(trade.quantity, config.quantity_step)
        if not on_step_grid(trade.quantity, config.quantity_step):
            step_violations += 1
        elif off_grid > 0.0:
            numeric_tolerance_notes += 1
        if trade.quantity <= 0.0:
            negative_quantity += 1
        if entry_notional < config.minimum_notional_usdt - 1e-9:
            below_minimum_notional += 1
        if int(opens[trade.exit_index]) - int(opens[trade.entry_index]) > (
            ABSOLUTE_HARD_CAP_MS
        ):
            hard_cap_violations += 1
        # A protective stop fills at the barrier, not at the bar's open; that is the
        # declared contract, not a stale price.  Only exits priced from an
        # unobservable bar are stale.
        if trade.exit_price_source in (
            "LAST_OBSERVED_CLOSE",
            "ENTRY_PRICE_NO_OBSERVATION",
        ):
            stale_exits += 1
        if trade.exit_reason == "STOP":
            expected_stop = trade.entry_price * (
                1.0 - trade.stop_fraction
                if trade.side > 0
                else 1.0 + trade.stop_fraction
            )
            if trade.side > 0 and trade.exit_price > expected_stop + 1e-9:
                stop_fill_violations += 1
            if trade.side < 0 and trade.exit_price < expected_stop - 1e-9:
                stop_fill_violations += 1

    # Ledger identity, per fold when the folds are isolated.
    ledger_errors: dict[str, float] = {}
    if result.mode == EvaluationMode.FOLD_ISOLATED.value:
        for fold, final in result.fold_equity.items():
            initial = result.fold_initial_equity.get(
                fold, config.initial_equity_usdt
            )
            booked = sum(
                trade.net_usdt for trade in result.trades if trade.fold == fold
            )
            ledger_errors[str(fold)] = abs(initial + booked - final)
    else:
        booked = sum(trade.net_usdt for trade in result.trades)
        final = (
            float(result.equity_curve[-1])
            if result.equity_curve.size
            else config.initial_equity_usdt
        )
        ledger_errors["continuous"] = abs(
            config.initial_equity_usdt + booked - final
        )
    maximum_ledger_error = max(ledger_errors.values()) if ledger_errors else 0.0

    isolation_valid = True
    isolation_note = None
    if result.mode == EvaluationMode.FOLD_ISOLATED.value:
        expected_initial = set(result.fold_initial_equity.values())
        if len(expected_initial) > 1 or (
            expected_initial
            and abs(next(iter(expected_initial)) - config.initial_equity_usdt) > 1e-9
        ):
            isolation_valid = False
            isolation_note = "folds did not all start from the initial equity"

    valid = (
        maximum_net_error <= LEDGER_TOLERANCE
        and maximum_fee_error <= LEDGER_TOLERANCE
        and maximum_execution_error <= LEDGER_TOLERANCE
        and maximum_funding_error <= LEDGER_TOLERANCE
        and maximum_participation_error <= 1e-9
        and maximum_ledger_error <= LEDGER_TOLERANCE
        and same_close_entries == 0
        and entry_price_mismatches == 0
        and exit_price_mismatches == 0
        and step_violations == 0
        and negative_quantity == 0
        and below_minimum_notional == 0
        and hard_cap_violations == 0
        and stop_fill_violations == 0
        and isolation_valid
    )
    return {
        "valid": valid,
        "trades": len(result.trades),
        "maximum_net_recomputation_error": maximum_net_error,
        "maximum_fee_recomputation_error": maximum_fee_error,
        "maximum_execution_recomputation_error": maximum_execution_error,
        "maximum_funding_recomputation_error": maximum_funding_error,
        "maximum_participation_recomputation_error": maximum_participation_error,
        "maximum_ledger_identity_error": maximum_ledger_error,
        "ledger_identity_by_fold": ledger_errors,
        "same_close_entries": same_close_entries,
        "entry_price_contract_mismatches": entry_price_mismatches,
        "exit_price_contract_mismatches": exit_price_mismatches,
        "quantity_step_violations": step_violations,
        "quantity_numeric_tolerance_notes": numeric_tolerance_notes,
        "quantity_non_positive": negative_quantity,
        "below_minimum_notional": below_minimum_notional,
        "hard_cap_violations": hard_cap_violations,
        "stop_fill_violations": stop_fill_violations,
        "stale_price_exits": stale_exits,
        "fold_isolation_valid": isolation_valid,
        "fold_isolation_note": isolation_note,
        "recomputed_from": "panel primitives, not from the replay's own net field",
    }
