"""Protocolo de estrategia para B6 paper local v1.

Solo dos estrategias, ambas de infraestructura (``economic_strategy=false``):

- FLAT: exposición objetivo siempre 0; no genera entradas. Predeterminada.
- SYNTHETIC_PULSE: señal sintética determinista SOLO para probar el ciclo de
  vida de órdenes/fills. Requiere la bandera explícita
  ``--allow-synthetic-test-signal``. Sus objetivos están preprogramados por
  índice/tiempo; NO usa precios para buscar alpha y NUNCA se usa para evaluar
  rentabilidad.

Cualquier otro nombre de estrategia es rechazado (fail-closed).
"""
from __future__ import annotations

from .events import validate_exposure

FLAT = "FLAT"
SYNTHETIC_PULSE = "SYNTHETIC_PULSE"
ALLOWED_STRATEGIES = (FLAT, SYNTHETIC_PULSE)
SYNTHETIC_FLAG = "--allow-synthetic-test-signal"


class StrategyError(RuntimeError):
    pass


class Strategy:
    """Interfaz mínima: dada una barra y su índice por símbolo, da la exposición objetivo."""

    name = "ABSTRACT"
    economic_strategy = False

    def target_exposure(self, symbol: str, symbol_bar_index: int, bar) -> int:
        raise NotImplementedError


class FlatStrategy(Strategy):
    name = FLAT
    economic_strategy = False

    def target_exposure(self, symbol: str, symbol_bar_index: int, bar) -> int:
        return 0


class SyntheticPulseStrategy(Strategy):
    """Objetivos preprogramados por índice de barra y símbolo (determinista).

    Programa por defecto y por símbolo (índice de barra del símbolo -> objetivo):
    abre LONG, mantiene, cierra a flat; luego abre SHORT, mantiene, cierra a
    flat. Todas las transiciones de signo pasan por flat. No depende de precios.
    """

    name = SYNTHETIC_PULSE
    economic_strategy = False

    def __init__(self, program: dict[str, dict[int, int]] | None = None) -> None:
        self._program = program if program is not None else self._default_program()

    @staticmethod
    def _default_program() -> dict[str, dict[int, int]]:
        # index -> target; gaps hold the previous target. Sign changes cross flat.
        base = {1: 1, 2: 1, 3: 1, 4: 0, 6: -1, 7: -1, 8: -1, 9: 0}
        return {"BTCUSDT": dict(base), "ETHUSDT": dict(base)}

    def target_exposure(self, symbol: str, symbol_bar_index: int, bar) -> int:
        program = self._program.get(symbol, {})
        target = program.get(symbol_bar_index)
        if target is None:
            return None  # None => hold previous target (no new decision divergence)
        return validate_exposure(target)


def build_strategy(name: str, *, allow_synthetic_test_signal: bool = False,
                   synthetic_program: dict | None = None) -> Strategy:
    if name == FLAT:
        return FlatStrategy()
    if name == SYNTHETIC_PULSE:
        if not allow_synthetic_test_signal:
            raise StrategyError(
                f"{SYNTHETIC_PULSE} requires explicit authorization flag {SYNTHETIC_FLAG}")
        return SyntheticPulseStrategy(program=synthetic_program)
    raise StrategyError(f"unknown/forbidden strategy name: {name!r}")
