"""B11-A — campaña de viabilidad económica del reversal intradía 2h-8h.

Reutiliza el motor B10 sin modificarlo (dataset sellado, features causales,
simulador de costos TAKER, cartera beta-neutral). Solo TRAIN; máximo 18 trials
pre-registrados; criterios del gate congelados en
``configs/track_b/b11_cost_aware_intraday_reversal_v1.0.json``.

Autoridad de ejecución: mandato USER B11-A 2026-07-23
(``docs/gates/b11/decisions/B11_A_EXECUTION_MANDATE.md``).
"""
