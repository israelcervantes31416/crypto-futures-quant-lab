"""Track B · B2.1 — adquisición pública read-only de datos intradía.

Paquete de fundamento REST público para Binance USDⓈ-M Futures. Solo endpoints
públicos (server time, exchangeInfo, klines 1m), sin credenciales, sin órdenes,
sin WebSocket y sin descarga histórica masiva. Autoridad narrativa:
`docs/specs/INTRADAY_B2_DATA_CONTRACT.md`; contrato machine-readable:
`configs/track_b/b2_data_v1.0.json`.

Neutral al track: reutiliza patrones técnicos de adquisición read-only sin
copiar lógica científica, estado ni nombres de Track A.
"""
from __future__ import annotations

__all__ = ["artifacts", "binance_usdm_public", "cli"]
__version__ = "0.1.0"
