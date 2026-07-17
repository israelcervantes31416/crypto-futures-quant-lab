"""Benchmarks y controles cerrados D-26 (frozen §8). Ninguno es seleccionable.

- FLAT/cash: retorno cero, sin funding ni tasa inventada.
- LONG permanente por activo (BTC, ETH), neto de fee/funding.
- Portafolio long-only BTC+ETH con los mismos pesos inversos a sigma30.
- Señal sin banda: sign(r90), idéntica en todo lo demás (variant="no_band").
- Control negativo: permutación circular de bloques de 30 días de cada
  trayectoria target, seed determinista por símbolo; sin exploración de seeds.
"""
from __future__ import annotations

from decimal import Decimal

from . import protocol
from .bootstrap import Sha256Counter
from .direction import FLAT, LONG
from .errors import ProtocolViolation

BENCHMARKS = ("flat_cash", "permanent_long_btc", "permanent_long_eth",
              "long_only_portfolio", "no_band_signal", "negative_control")


def flat_cash_return() -> Decimal:
    """FLAT/cash: retorno cero por definición (sin colateral inventado)."""
    return Decimal(0)


def permanent_long_state(symbol_eligible: bool) -> int:
    """LONG permanente mientras el activo sea elegible; FLAT si no lo es."""
    return LONG if symbol_eligible else FLAT


def long_only_states(eligibility: dict[str, bool]) -> dict[str, int]:
    """Portafolio long-only: LONG en cada elegible; pesos inverse-vol idénticos."""
    return {symbol: (LONG if ok else FLAT) for symbol, ok in eligibility.items()}


def circular_permutation_offset(symbol: str, n_blocks: int) -> int:
    """Desplazamiento determinista de la permutación circular (frozen §8).

    seed = primeros 64 bits de SHA-256("G2-CRYPTO-PERP-MVP|O-10|<symbol>|v0.2");
    el offset se deriva con el mismo PRNG declarado (sha256-counter-v1) y es
    único por símbolo: no hay exploración de seeds.
    """
    if n_blocks <= 0:
        raise ProtocolViolation("cannot permute an empty block series")
    rng = Sha256Counter(protocol.control_seed(symbol))
    return rng.next_below(n_blocks)


def permute_blocks_circular(blocks: tuple, offset: int) -> tuple:
    """Permutación circular de la secuencia de bloques de 30 días."""
    if not blocks:
        raise ProtocolViolation("cannot permute an empty block series")
    shift = offset % len(blocks)
    return tuple(blocks[shift:] + blocks[:shift])
