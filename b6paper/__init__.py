"""B6 paper-local v1: infraestructura de trading en papel, determinista y local.

Este paquete NO conecta a red, exchanges, testnet ni live; no envía órdenes
reales ni usa dinero real; no evalúa rentabilidad ni ejecuta estrategias
económicas. Solo replay determinista de datos públicos locales y fixtures
sintéticos para probar la mecánica operativa (B6.1 foundation, B6.2 riesgo y
reconciliación, B6.3 replay end-to-end).

Fuente de identidad congelada: ``configs/track_b/b6_paper_v1.0.json``.
"""

PAPER_SYSTEM_ID = "B6-PAPER-LOCAL-V1"
MODE = "PAPER_LOCAL"
