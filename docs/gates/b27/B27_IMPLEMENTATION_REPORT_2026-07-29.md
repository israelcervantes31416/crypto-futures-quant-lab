# B27 — informe de implementación de la fundación prospectiva (2026-07-29)

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** qué construyó la misión B27 y en qué estado quedó
**Autoridad:** mandato USER 2026-07-29
[`docs/missions/B27_PROSPECTIVE_QUARTER_HOUR_ORDER_FLOW_ALPHA_FOUNDATION.md`](../../missions/B27_PROSPECTIVE_QUARTER_HOUR_ORDER_FLOW_ALPHA_FOUNDATION.md)
**Última revisión:** 2026-07-29
**No contiene:** resultado económico, promoción, autorización de Demo/mainnet ni
verificación independiente

Estado final: **`B27_PROSPECTIVE_FOUNDATION_READY_WITH_RESERVATIONS`**.

## 1. Estado canónico verificado antes de tocar nada

| Hecho | Evidencia primaria | Verificado |
|---|---|---|
| `main` = `origin/main` = `946dc22323db84f135ad69372b34dbc0e7a0bbe3` | `git rev-parse` | sí |
| Árbol limpio salvo la misión B27 no versionada | `git status --porcelain` | sí |
| Un solo worktree, sin PR abiertos | `git worktree list`, `gh pr list` | sí |
| Atribución B25→B26 completa | [`B25_B26_ATTRIBUTION_REPORT_2026-07-29.md`](../b26/attribution/B25_B26_ATTRIBUTION_REPORT_2026-07-29.md) | sí |
| B26 ahorró 1 180.534363 USDT de costo y destruyó 1 731.639377 de gross (net −551.105014) | mismo reporte, §1 y §3 | sí |
| `profitable_strategy_demonstrated=false`, B25 `NO_PASS`, B26 `NO_PASS` | `docs/CURRENT_STATE.md`, evidencia terminal | sí |
| E1, H48 y promedio estructural son pistas, no estrategias | reporte de atribución §4.2, §6 | sí |
| Router aprendido y competing hazards descartados | reporte de atribución §4.3, §4.4 | sí |

No se encontró contradicción entre la misión B27 y la evidencia primaria vigente.
La única tensión —`docs/NEXT_MISSION.md` decía que nada se numera como B27
"automáticamente"— se resuelve porque existe mandato USER explícito, que es la
condición que ese documento exigía.

## 2. Auditoría del colector: hallazgo bloqueante

La matriz vinculante está en
[`B27_COLLECTOR_CAPABILITY_MATRIX_2026-07-29.md`](B27_COLLECTOR_CAPABILITY_MATRIX_2026-07-29.md).
Resumen: `bookTicker`, `depth`, `openInterest` y `premiumIndex` están presentes y
usables, con ambos relojes y con secuencia donde corresponde; **`aggTrade` está
ausente del registro durable**, igual que `markPriceUpdate` y `forceOrder`, pese a
estar suscritos en el build en ejecución.

Consecuencia: el mecanismo depende de trades agregados, así que la colección
prospectiva no puede empezar todavía. El bloqueo está declarado como
`B27-BLOCK-1` en la preregistración y la puerta de cobertura es machine-checkable.

Decisión deliberada: **no se modificó `b26engine/collector.py`**. Una corrección
verificable exige una sonda pública en vivo y probablemente reiniciar la instancia
única, lo que introduce una discontinuidad en el registro; ninguna de las dos cosas
entra en el alcance de esta misión ni debe hacerse a ciegas.

## 3. Preregistración congelada antes de cualquier cómputo económico

[`B27_PROSPECTIVE_PREREGISTRATION_2026-07-29.json`](B27_PROSPECTIVE_PREREGISTRATION_2026-07-29.json),
SHA-256 `89f72e2a807df1362254e399692ce2b8e25e99256c7641b2012b3a98df47545c`,
fijado en el código (`b27flow.contracts.PREREGISTRATION_SHA256`) y verificado por
prueba.

Congela: universo de 4 símbolos y su elegibilidad; inicio de colección prospectiva
2026-07-31T00:00Z; desarrollo de 28 días; embargo de 4 h; **confirmación sellada
2026-08-28T04:00Z → 2026-09-25T04:00Z**; definición del evento de cuarto de hora;
ventana de 300 s; retardo de publicación de 1 000 ms; horizonte primario de 4 h y
diagnósticos de 1 h y 2 h; las nueve features con su timestamp y su regla de
publicación; z-score causal con warmup de 500; semántica LONG/SHORT/FLAT y nueve
razones de abstención; ejecución taker conservadora con fees 5 bps por lado, medio
spread observado, 1 bp de slippage y 0.5 bp de impacto; notional 250 USDT y
leverage 1×; purga, embargo, familia de multiplicidad de exactamente 3 variantes,
gates estadísticos y económicos, regla de parada, y mínimos de 2 000 eventos y
28 días.

**No se calculó ningún target, retorno ni métrica económica en esta sesión.**

## 4. Implementación

Paquete nuevo `b27flow` (7 módulos, sin red, sin credenciales, sin órdenes):

| Módulo | Responsabilidad |
|---|---|
| `contracts.py` | carga y fija la preregistración; particiones prospectivas; rejilla de cuarto de hora; regla de no-overnight; `B27SealedPartitionError` |
| `reader.py` | normaliza filas del colector; separa relojes; rechaza filas sin timestamp de exchange; invalida el libro ante gaps; escaneo estático anti-red/orden |
| `features.py` | features causales con abstención explícita y missingness de tres estados |
| `decision.py` | z-score causal de Welford; score de pesos fijos; umbral monótono; ids deterministas |
| `shadow.py` | journal y ledger append-only con fsync; idempotencia por `decision_id`; costos conservadores; contabilidad de fin de día; replay |
| `coverage.py` | auditoría de cobertura del registro durable y puerta de cobertura |
| `__init__.py` | fachada del paquete |

Contratos documentados: [datos](B27_DATA_CONTRACT.md),
[eventos](B27_EVENT_CONTRACT.md), [features](B27_FEATURE_SCHEMA.md),
[shadow](B27_SHADOW_PROTOCOL.md).

## 5. Pruebas y validaciones

33 casos focales nuevos en verde y la validación canónica completa: ver
[`B27_TEST_EVIDENCE_2026-07-29.md`](B27_TEST_EVIDENCE_2026-07-29.md).
Seguridad y particiones: ver
[`B27_SECURITY_AND_SEALED_PARTITION_EVIDENCE_2026-07-29.md`](B27_SECURITY_AND_SEALED_PARTITION_EVIDENCE_2026-07-29.md).

## 6. Límites y reservas

1. `B27-BLOCK-1`: sin `aggTrade` en el registro durable no hay mecanismo medible.
2. `B27-BLOCK-2`: `markPriceUpdate` y `forceOrder` ausentes; `liquidation_intensity`
   queda opcional y su ausencia se registra como faltante, no como cero.
3. Sin medición de deriva de reloj: `/fapi/v1/time` está allowlisted pero no se usa.
4. La cobertura se midió sobre una muestra determinista de 5 de 23 segmentos y
   120 000 filas por segmento, no sobre el total; el veredicto de ausencia es
   robusto porque `aggTrade` tendría frecuencia de decenas por segundo.
5. Ninguna afirmación económica, ninguna promoción, ningún PASS.
6. La verificación independiente corresponde a Codex y no se ha hecho.

## 7. Siguiente paso

Handoff a Codex:
[`B27_CODEX_VERIFICATION_HANDOFF.md`](B27_CODEX_VERIFICATION_HANDOFF.md).
La fundación queda lista; la colección prospectiva empieza cuando la puerta de
cobertura pase, lo que requiere una decisión humana sobre cómo restaurar el stream
de trades.
