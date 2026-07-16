# Veredictos por blocker

**Estado:** ACTIVE_CANONICAL
**Canónico para:** veredicto técnico-científico definitivo de la subfase por blocker
**Autoridad:** mandato USER de remediación de evidencia G5 (2026-07-16); frozen G2 y cierres G3/G4
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** señales, métricas económicas, P&L, clasificación de hipótesis ni reservas de trial

## G5-BLK-001 — `RESOLVED_WITHIN_FROZEN_V1`
Mecanismo íntegramente determinado por el frozen y evidencia oficial no vacía:
backfill = max(0.040 %, 0.050 %) = **0.0005**, aplicado donde la tarifa no sea
verificable (hoy: todo development). Consecuencia congelada documentada:
backfill >20 % del turnover ⇒ INCONCLUSO. Sin decisión humana pendiente sobre
el mecanismo; la aceptación de esa consecuencia se eleva en el Human Decision
Packet. Confianza: ALTA (anuncio 2019 + FAQ vigente, capturas hasheadas).

## G5-BLK-002 — `REQUIRES_HUMAN_PROTOCOL_DECISION`
El frozen no determina dataset, selección temporal, muestreo, estimador,
participación ni tamaño muestral; además L1 oficial solo existe desde
2023-05-16 (≈17.3 % de development). Inventario completo sellado. Cualquier
calibración habría exigido inventar metodología (prohibido). Requiere acto
humano y, con toda probabilidad, preinscripción v2 (cambio material del origen
de calibración). Confianza: ALTA en la disponibilidad; la determinación es
textual del frozen.

## G5-BLK-003 — `PARTIALLY_RESOLVED`
min_notional quedó resuelto con cronología oficial de extremos documentados;
tick_size/step_size/min_qty carecen de toda historia oficial ⇒ cobertura
conjunta 0 % y 0/45 bloques evaluables (<12). El tratamiento de faltantes está
prescrito por el frozen (fill inválido ⇒ bloque no evaluable), así que no hay
discreción nueva; pero ejecutar v1 así produciría 0 bloques ⇒ requiere acto
humano (aceptar inviabilidad v1 o preinscribir v2 con tratamiento etiquetado).

## Global — `G5_EVIDENCE_PARTIALLY_RESOLVED_HUMAN_DECISION_REQUIRED`
