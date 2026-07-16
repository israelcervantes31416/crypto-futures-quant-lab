"""G5 — evaluación preinscrita del protocolo congelado G2 sobre el motor G4.

Autoridad: docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md (protocolo),
D-23…D-33 (decisiones), docs/gates/g5/authorizations/G5_AUTHORIZATION_2026-07-15.md
(acto humano). Este paquete no descarga datos, no contiene endpoints de órdenes,
no optimiza y no puede abrir validation ni el test final.
"""
from __future__ import annotations

FORBIDDEN_IMPORTS = ("socket", "urllib", "http.client", "requests", "aiohttp",
                     "websocket", "websockets", "ssl")
