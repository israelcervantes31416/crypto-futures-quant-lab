# Autorización humana separada para G3 — 2026-07-15 UTC

**Estado:** HUMAN_GATE_AUTHORIZATION_RECORD
**Canónico para:** evidencia del acto humano B que cerró G2 y autorizó el inicio controlado de G3
**Autoridad:** USER
**Registrado:** 2026-07-15T05:31:43.2239868Z
**Freeze previo:** v1.0, registrado en `docs/gates/g2/freezes/G2_FREEZE_2026-07-15.md`
**Commit del freeze:** `fab6011345846c074437c3d6756d3c870859bf75`
**Documento frozen:** `docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md`
**SHA-256 verificado:** `4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b`

## Separación temporal y autoridad

El usuario autorizó de forma expresa y separada la transición a G3 solo después de que el freeze v1.0 fue creado, verificado, registrado y comprometido. El timestamp de esta autorización es posterior a `frozen_at`. Estado resultante: `G2_CLOSED_G3_AUTHORIZED`; G2 queda cerrado, ratificado y congelado.

## Alcance permitido de G3

G3 puede comenzar únicamente la fundación y adquisición controlada de datos:

- contratos y adaptadores read-only de datos;
- adquisición read-only de datos oficiales;
- snapshots, checksums, provenance y lineage;
- normalización y validaciones de calidad;
- fixtures sintéticos y golden datasets;
- documentación de cobertura y pruebas de componentes de datos.

## Prohibiciones que permanecen

No se autoriza ejecutar la estrategia, calcular señales históricas utilizables, ejecutar backtests, observar desempeño, abrir validation o el test final, optimizar parámetros, usar testnet, enviar órdenes, operar con dinero real, habilitar endpoints live ni almacenar secretos o credenciales en Git. El test final permanece bloqueado hasta G6 y requiere una única apertura humana.

D-21 continúa condicionado: Binance requiere verificación de elegibilidad México y OKX conserva el fallback automático. O-15/O-16/O-17 siguen abiertas; G3 no inventará capital, apalancamiento, límites de riesgo ni políticas de fallos.

## Invariantes machine-readable

`results_present=false`, `backtests_authorized=false`, `signals_authorized=false`, `test_final_locked=true`, `testnet_authorized=false`, `live_authorized=false` y `real_money_authorized=false`.
