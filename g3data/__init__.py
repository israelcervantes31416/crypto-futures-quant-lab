"""g3data — fundación de adquisición read-only de datos (Gate G3).

Alcance autorizado: adquisición oficial read-only, snapshots inmutables,
normalización determinista, calidad, lineage y reportes. Este paquete
MUST NOT calcular señales, pesos, backtests, P&L ni métricas de estrategia.
"""

__version__ = "0.1.0"

# Guardia de gate: módulos de estrategia/backtest no existen y no deben
# importarse desde g3data. tests/test_g3_gate_guards.py lo verifica.
FORBIDDEN_IMPORTS = ("backtest", "strategy", "signal", "tsmom", "pnl")
