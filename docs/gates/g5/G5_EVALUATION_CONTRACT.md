# Contrato de evaluación G5 v2.1

**Estado:** ACTIVE_CANONICAL
**Canónico para:** requisitos normativos de la única evaluación v2.1
**Autoridad:** frozen v2.1 y D-23…D-35
**Sustituye:** contrato ejecutable v1/v2.0; ambos permanecen como linaje no ejecutable
**Última revisión:** 2026-07-16
**No contiene:** resultados ni autorización validation/test/G6

## Alcance

La vía ejecutable es exclusivamente `g5eval/v2_1/`. No integra el motor G4 de
fixtures ni reusa su EventLog: implementa el reloj global, ledger continuo,
funding event-driven, riesgo y artefactos ratificados por D-35, manteniendo G4
intacto. Su única entrada económica es el bundle físico sellado de
warmup/development; el monolito G3, validation y test no son rutas ejecutables.

## Requisitos

| ID | Requisito |
|---|---|
| G5-001 | Split 60/20/20 y warm-up permanecen ligados al manifest lógico `14c0b35a…`; solo warmup/development son accesibles. |
| G5-002 | Manifest y source policy tienen paths/hashes exactos; el policy efectivo incluye listing/delisting. No existe materializador G3 en el runtime. |
| G5-003 | Todo acceso económico, incluido readiness, usa allowlist exacta, no-follow/reparse checks, identidad pre/open/post y log persistente hash-chained; DENY se persiste antes de propagar. |
| G5-004 | D-25 exige listing/delisting point-in-time, endpoints r90 exactos, ≥99 % de completitud, 30d daily quote-volume estrictamente rezagado y nocional ≤`0.0001×mediana`. |
| G5-005 | TSMOM, BTC/ETH, 4h/daily, r90, sigma30, inverse-vol, banda 0.0022 y seis controles D-26 no cambian. |
| G5-006 | El control negativo requiere ≥2 bloques 30d completos y calcula `1 + int(SHA256(seed exacta)) mod (B-1)`, sin wrapper/sufijo, para un offset circular no cero sobre pesos target conjuntos; un solo bloque/tail no puntúa y no hay reweight con sigma contemporánea. |
| G5-007 | Fee taker one-way 0.0005 es separada; shortfall one-way base/adverse/stress es 0.0003/0.0006/0.0012 y solo modifica fill price. No es reconstrucción histórica exacta. |
| G5-008 | Funding usa cada settlement G3 exact-once sobre la posición previa. Los tres escenarios comparten eventos/rates/marks; no hay stress, floors p90/p99 ni receipts=0. |
| G5-009 | Mark/liquidación usan el `funding_settlement.mark_price` no nulo causal con mayor `event_time` disponible; una publicación antigua tardía no lo retrocede. Ausencia causal hace el intervalo no evaluable, nunca FLAT favorable. |
| G5-010 | Todo fill se previsualiza y revalida contra gross, drawdown, free collateral y liquidation distance. Drift por mark/funding solo programa reducción total en el primer precio posterior elegible. |
| G5-011 | D-27 usa retornos simples netos con timestamps. Bloques observados y ventanas bootstrap nunca cruzan gaps/no-evaluable; <12 bloques es INCONCLUSIVE. |
| G5-012 | Un `selection_trial` contiene exactamente 42 réplicas (7 variantes×3 escenarios×2 intervalos); no hay override, preview ni dry-run económico. |
| G5-013 | `control.json` contiene state chain y trial chain. Reserva+`N1_RESERVED` y resultado real verificado+`TRIAL_EXECUTED` son escrituras atómicas únicas; `COMPLETED` exige 8 artefactos exactos, 42 claves en cada mapa, coherencia de conteos/accesos y reclasificación D-27 independiente. Un hash o classification aislada no cuenta. |
| G5-014 | Retry mismo trial solo tras `TechnicalFailure` de output I/O posterior a verificación completa de inputs, sin directorio de resultado visible y con identidad inmutable. Un bundle visible post-rename se reconcilia como éxito o queda no-retryable; un fallo al persistir el claim elimina dicho claim antes del retry. |
| G5-015 | Validation/test/G6/testnet/live/dinero real permanecen bloqueados; ningún resultado abre otro gate automáticamente. |

## Referencias

- Protocolo: `../g2/frozen/G2_PREREGISTRATION_v2.1.md`.
- Mapa implementable: `G5_PROTOCOL_IMPLEMENTATION_MAP.md`.
- Limitaciones ex ante: `G5_LIMITATIONS.md`.
- Pruebas: `configs/g5/v2.1/g5_v2_1_requirement_test_map.json`.
