"""G5 evidence — investigación y adquisición de evidencia point-in-time oficial.

Subfase de remediación de G5-BLK-001/002/003 bajo mandato USER (rama
research/g5-point-in-time-evidence). Este paquete adquiere y verifica
EVIDENCIA (tarifas, metadata de microestructura, specs históricas) desde
fuentes oficiales de Binance; NO ejecuta estrategia, NO calcula señales ni
P&L, NO reserva trials y NO abre validation/test. Todo snapshot es inmutable,
hasheado y con provenance; las suites de prueba corren 100 % offline.
"""
from __future__ import annotations

FORBIDDEN_CAPABILITIES = (
    "run-strategy", "run-selection-trial", "reserve-trial", "evaluate-market",
    "optimize", "tune", "open-validation", "open-test", "connect-testnet",
    "send-order", "live",
)
