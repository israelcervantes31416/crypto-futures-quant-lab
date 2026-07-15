"""Independent hand-calculation oracles for G4 mechanical tests.

This module deliberately imports no production accounting implementation.
"""
from __future__ import annotations

from decimal import Decimal


def linear_pnl(signed_qty: str, entry: str, exit_price: str,
               multiplier: str = "1") -> Decimal:
    return (Decimal(signed_qty) * (Decimal(exit_price) - Decimal(entry))
            * Decimal(multiplier))


def fee(qty: str, price: str, rate: str, multiplier: str = "1") -> Decimal:
    return abs(Decimal(qty) * Decimal(price) * Decimal(rate)
               * Decimal(multiplier))


def funding(signed_qty: str, mark: str, rate: str,
            multiplier: str = "1") -> Decimal:
    return -(Decimal(signed_qty) * Decimal(mark) * Decimal(rate)
             * Decimal(multiplier))


def equity(wallet: str, signed_qty: str, entry: str, mark: str,
           pending: str = "0", multiplier: str = "1") -> Decimal:
    return (Decimal(wallet) + linear_pnl(signed_qty, entry, mark, multiplier)
            + Decimal(pending))
