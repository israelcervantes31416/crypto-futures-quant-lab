# Registro de ratificación humana G2 — 2026-07-15 UTC

**Estado:** HUMAN_RATIFICATION_RECORD
**Canónico para:** evidencia del acto humano que resolvió O-06/O-07/O-08/O-10/O-11/O-12/O-13/O-14
**Autoridad:** declaración explícita del usuario
**Registrado:** 2026-07-15T04:56:30Z
**Documento ratificado:** `docs/gates/g2/G2_PREREGISTRATION_TEMPLATE.md`, versión 0.3-draft
**No contiene:** freeze, SHA-256, autorización G3, apertura del test, datos, resultados, backtests, señales ni permiso operativo

## Declaración íntegra del usuario

> Ratifico, sin haber observado resultados, backtests ni señales, las propuestas O-06, O-07, O-08, O-10, O-11, O-12, O-13 y O-14 descritas íntegramente en docs/gates/g2/G2_PREREGISTRATION_TEMPLATE.md versión 0.3-draft: TSMOM 90 días LONG/SHORT/FLAT con b(i,t) por símbolo, delta_k de portafolio y ponderación inversa a volatilidad; BTCUSDT+ETHUSDT point-in-time; benchmark sin banda con idéntico sizing y control determinista; objetivo neto a 30 días, moving-block bootstrap de 180 retornos 4h con composición geométrica y clasificación POSITIVO/NEGATIVO/INCONCLUSO; partición cronológica 60/20/20 y una única apertura humana del test; un trial de selección; y costos point-in-time base/adverso/stress con el único fallback CONSERVATIVE_FEE_BACKFILL. Autorizo registrar estas ocho decisiones y preparar una copia versionada para freeze. Esta ratificación no congela por sí sola el documento, no autoriza G3, no abre el test final y no autoriza datos, backtests, testnet, trading ni live.

## Efecto registrado

- O-06, O-07, O-08, O-10, O-11, O-12, O-13 y O-14 quedan resueltas por D-23…D-30.
- El estado pasa a `G2_RATIFIED_PENDING_FREEZE`.
- Se autoriza preparar una copia versionada candidata para freeze.
- `frozen=false`, `g3_transition_authorized=false`, `g3_blocked=true` y `next_allowed_gate=null`.
- El freeze, su hash y cualquier autorización de G3 requieren actos posteriores separados.
