# Auditoría independiente G2 v2.1 — ronda 2

**Estado:** ACTIVE_AUDIT_RECORD

**Canónico para:** evidencia FAIL de la segunda ronda independiente v2.1 antes de N=1

**Autoridad:** cuatro contextos fresh/read-only sobre commit exacto

**Última revisión:** 2026-07-16

**Sustituye:** ninguno; el audit final PASS se versionará por separado

**No contiene:** resultados económicos, reserva, autorización de trial ni apertura de G6

**Veredicto:** FAIL
**Target:** commit `8abf2c70a1d1e6368ba7aa033b31d8d10b961106`; tree lógico `86f9815806f5db33d2c4aa3d9e3a599be5f50dee3bf9786b1d5408fad84d6e87`
**Frozen:** `e9ee546ebb2474859ed493a82372852e79e95527254bf8fadfbf47d92ede23cc`
**Config:** `b9894bc2d646ec56dc43fc7dba47a39f24aefd1f106dddf60906e0db33c0bbae`
**Método:** cuatro agentes fresh, read-only y con focos disjuntos
**Efecto:** detiene antes de pretrial/N=1; no autoriza corrección por reinterpretación

## Conteo reportado

| Foco | BLOCKER | MATERIAL | MINOR |
|---|---:|---:|---:|
| causalidad/particiones | 2 | 3 | 1 |
| costos/cartera/riesgo | 2 | 4 | 0 |
| protocolo/trazabilidad | 1 | 5 | 3 |
| runner/registry | 3 | 6 | 0 |
| **Total de reportes** | **8** | **18** | **4** |

Los totales conservan coincidencias entre auditores; no se deduplicaron para
reducir severidad.

## BLOCKER

| ID | Hallazgo |
|---|---|
| G2V21-R2-B01 | `_stream_prefix` podía leer la primera fila validation si faltaba el stop development. |
| G2V21-R2-B02 | Root/path caller-supplied y lstat→open permitían traversal/reparse/TOCTOU. |
| G2V21-R2-B03 | Reducciones, mark y funding no garantizaban los hard limits de riesgo. |
| G2V21-R2-B04 | Retornos/bloques comprimían intervalos inválidos y podían puentear gaps. |
| G2V21-R2-B05 | La reserva creaba el lock antes de readiness y ensuciaba el árbol exigido limpio. |
| G2V21-R2-B06 | Runner releía manifest/eligibility sin comparar identidad cargada con la reserva. |
| G2V21-R2-B07 | El bypass específico de reducing fills omitía preview/post-check. |
| G2V21-R2-B08 | D-27 agrupaba por conteo y podía puntuar bloques sin conjunto elegible. |

## MATERIAL

| ID | Hallazgo |
|---|---|
| G2V21-R2-M01 | Listing/delisting D-25 no estaba ligado al policy efectivo. |
| G2V21-R2-M02 | AccessRecorder era volátil; un DENY podía perderse al lanzar excepción. |
| G2V21-R2-M03 | Schema de input rechazaba el manifest emitido y no se validaba en runtime. |
| G2V21-R2-M04 | Faltaba validar identidad interval_start/end/available_time/record_id. |
| G2V21-R2-M05 | State machine y registry eran archivos separados, no una transición atómica. |
| G2V21-R2-M06 | Control negativo permutaba estados, reponderaba con sigma contemporánea e incluía tail parcial. |
| G2V21-R2-M07 | Faltaba cap nocional D-25 `0.0001×` mediana diaria rezagada. |
| G2V21-R2-M08 | Limitaciones/contrato activos aún describían motor G4 y `mark=last`. |
| G2V21-R2-M09 | Schemas de registry/control omitían campos emitidos, incluido `retryable`. |
| G2V21-R2-M10 | Candidate status tenía hashes obsoletos y verify_frozen omitía candidate doc. |
| G2V21-R2-M11 | No existía matriz de disposición por hallazgo de la ronda 1. |
| G2V21-R2-M12 | Contrato G5 activo contradecía arquitectura event-driven/ledger D-35. |
| G2V21-R2-M13 | DECISIONS/OPEN_DECISIONS/RESEARCH_METHODS/COST metadata estaban stale. |
| G2V21-R2-M14 | Evidencia bibliográfica no distinguía shortfall supuesto de funding. |
| G2V21-R2-M15 | Evidencia de state aceptaba strings no SHA-256 sin artefacto verificable. |
| G2V21-R2-M16 | Cualquier `OSError` podía marcar retryable, incluidos input/integridad/permisos. |
| G2V21-R2-M17 | Mapa de implementación aún declaraba receipts=0 y floors p90/p99. |
| G2V21-R2-M18 | Reserva/completado podían dejar registry y estado divergentes entre dos replaces. |

## MINOR

- G2V21-R2-m01: identidad de intervalo/barra insuficiente.
- G2V21-R2-m02: `frozen_valid_for_trial=true` antes de PASS.
- G2V21-R2-m03: changelog decía 12 réplicas en vez de 42.
- G2V21-R2-m04: Dyhrberg estaba enlazado a un requisito de funding.

## Preservación de gates

La auditoría fue read-only. No creó pretrial freeze, registry, reserva, señales,
métricas, P&L ni resultados; no abrió validation/test/G6 y no consumió N=1.
