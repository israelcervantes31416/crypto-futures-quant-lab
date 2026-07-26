# Freeze de misión B21.3 — decisión live y riesgo adaptativo Demo

**Estado:** HUMAN_GATE_AUTHORIZATION_RECORD
**Autoridad:** mandato USER B21.3 de 2026-07-25
**Base:** `695f76ff95bf60e7004dca26c2f43652a4de15a0`
**Frontera:** Binance Futures Demo; mainnet y dinero real prohibidos

## Decisión

Se autoriza construir B21.3 en worktree y rama propios, reutilizando la
infraestructura válida de B21.2 y preservando B21.2/PR #62 como rollback. El
runtime debe demostrar decisiones naturales por slots UTC 15m cerrados,
apalancamiento 2×–6× y riesgo variable bajo el contrato B21.3.

La selección C0–C4 se limita al desarrollo histórico ya conocido; no abre
VALIDATION, TEST u OOS. La actividad es una restricción secundaria y nunca el
objetivo de selección. El único champion operativo se congela en el config
machine-readable y no puede retunearse ni promoverse automáticamente.

## Límites

- Sin operaciones forzadas, martingale, averaging down ni grid sin stop.
- Sin cambios a Track A, B13, PR #61 o presupuestos históricos.
- La sonda autenticada es técnica y no recibe crédito económico.
- Ningún PASS técnico, replay histórico o resultado Demo aislado demuestra
  alpha ni rentabilidad.
- El estado `RUNNING` requiere una decisión natural posterior al arranque
  persistente; heartbeats por sí solos no bastan.

Las decisiones normativas exactas son B21.3-D01…D24 en
[`../../../specs/INTRADAY_B21_3_AGGRESSIVE_LIVE_DECISION_CONTRACT.md`](../../../specs/INTRADAY_B21_3_AGGRESSIVE_LIVE_DECISION_CONTRACT.md).
