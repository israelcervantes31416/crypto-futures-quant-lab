# Auditoría adversarial final de la candidata G5 v2

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** segunda revisión read-only de la integración v1→v2 candidata
**Autoridad:** código, configs, schemas, documentos, tests y estado Git de 2026-07-16
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** auditoría independiente post-freeze, ratificación ni autorización de trial

## Método y límite

La revisión confrontó el diff completo con frozen v1, manifest del split,
estados G3/G4/G5, evidencia PR #7, contratos, validator, CLI y tests sintéticos.
No leyó precios restringidos, no calculó señales/P&L y no tocó registry. Esta
auditoría es del mismo trabajo/sesión: **no satisface** la auditoría
independiente que deberá ocurrir después de ratificación y freeze.

## Resultado por perspectiva

| # | Perspectiva | Clasificación | Evidencia/veredicto |
|---|---|---|---|
| 1 | Integridad v1 | NON_BLOCKING — sin defecto | frozen SHA-256 `416493…1db3b` y config v1 `ff906e…520e` coinciden; ningún byte frozen cambió. |
| 2 | Legitimidad v1→v2 | NON_BLOCKING — sin defecto | acto USER 2026-07-16 limita cierre/candidata; O-21 permanece pendiente; no altera D-20…D-33. |
| 3 | Estrategia sin cambios | NON_BLOCKING — sin defecto | config/tests fijan TSMOM, BTC/ETH, 4h/daily, r90=540, sigma30=180, inverse-vol, banda, split, benchmark y clasificación. |
| 4 | Fee exacta | NON_BLOCKING — sin defecto | `0.0005` por fill taker; oráculo independiente `abs(qty×fill_price)×rate`. |
| 5 | Shortfall 3/6/12 | NON_BLOCKING — sin defecto | un solo conjunto config; orden estricto; buy/sell adversos; stress en liquidación. |
| 6 | Doble conteo | NON_BLOCKING — sin defecto | shortfall altera precio; fee se calcula aparte una vez; funding queda fuera; no se suma spread/impact/latency adicional. |
| 7 | Funding separado | NON_BLOCKING — sin defecto | fuente G3 point-in-time, política exact-once; no aparece en shortfall. |
| 8 | Unidades continuas | NON_BLOCKING — sin defecto | Decimal preserva fracciones arbitrarias sin rounding/tick/step/minimums. |
| 9 | Specs diferidas G7 | NON_BLOCKING — sin defecto | research profile no importa `InstrumentSpec`/sizing G7; boundary G7 no es ejecutable y no contiene endpoints. |
| 10 | Causalidad | NON_BLOCKING — sin defecto | lag debe ser positivo; fill anterior a `earliest_fill_time` falla cerrado; no same-close. |
| 11 | N=1 | NON_BLOCKING — sin defecto | registry ausente, reserved/executed false, budget=1 en v1/v2/general. |
| 12 | Guards | NON_BLOCKING — sin defecto | ocho acciones bloqueadas; faltan ratificación, frozen hash, auditoría, config final y validación; CLI no ofrece mutaciones. |
| 13 | Seguridad | NON_BLOCKING — sin defecto | sin secretos, transports, endpoints privados, datos/binaries nuevos ni red en `g5eval/v2`. |
| 14 | Gobierno Git | NON_BLOCKING — sin defecto | main y refs PR #6/#7 conservan OID; rama apilada correcta; sin rebase/force/merge. |
| 15 | Consistencia documental | NON_BLOCKING — sin defecto | fronteras manifest 2024-01-09/2025-04-13, 1379 días, 45 bloques, coberturas 17.3/27.0/76.1 %, 0 evaluables. |
| 16 | Sobreafirmaciones | NON_BLOCKING | fuentes cuantitativas son BTC spot/otro periodo; 3/6/12 se etiqueta escalera de política pre-data, no calibración perpetual ni alpha. |

## Hallazgos finales

- **BLOCKER:** 0.
- **MATERIAL:** 0 tras las correcciones de fronteras/coberturas y la integración
  del estado general.
- **NON_BLOCKING:** (a) la transferibilidad de la evidencia de spread es
  limitada; (b) el SHA de config identifica candidata y no freeze; (c) la
  adaptación continua tiene validación mecánica sintética, no end-to-end
  económica; (d) la auditoría independiente está ausente por diseño.
- **FALSE_POSITIVE:** las cadenas del estado v1 anterior permanecen solo en
  registros históricos y compatibilidad del validator; los nombres de acciones
  en `V2CandidateGuard` son una deny-list probada, no comandos ejecutables.

## Conclusión

La candidata es coherente para revisión humana y permanece técnicamente
bloqueada. No está ratificada, frozen ni autorizada para trial/G6/testnet/live.
El único bloqueo inmediato es O-21; incluso su ratificación futura no elimina
los bloqueos posteriores de freeze+hash y auditoría independiente.
