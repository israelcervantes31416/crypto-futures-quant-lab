# Resultado TRAIN B5.1-C01

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5.1-C01 (slot 1/3 de la campaña B5.1-RAPID-2026-01)
**Autoridad:** acto USER 2026-07-22, config congelado y manifests locales B34/aggTrades
**Última revisión:** 2026-07-22
**Sustituye:** ninguno
**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución

## Estado del incremento

**PENDING** — pre-corrida. El candidato `B51-C01-FLOW-EXHAUSTION` está congelado
(`CANDIDATE_RUN_STATE = "AUTHORIZED_ONCE"`) y aún no se ha ejecutado. Este archivo
será sustituido por el resultado de la corrida real única TRAIN (BTCUSDT discovery
+ ETHUSDT `LOCKED_PARAMETERS_FROM_BTC`, escenarios BASE/ADVERSE/STRESS) cuando el
runner publique el manifest `COMPLETE`.

- campaña: `B5.1-RAPID-2026-01`; slot `1/3`;
- hipótesis: reversión por agotamiento de flujo (contraria al flujo taker extremo);
- fuentes: B34 180d `b34_analytic_d2c50179e5ff5fcf61fa` y aggTrades 180d
  `b2_aggtrades_180d_edc849c445b1de26`; split económico exclusivo `TRAIN`;
- features y política de cobertura reutilizadas sin cambios de `B5-C06-FLOW15-MICRO`;
- B5.1 se formuló después de observar B5: un PASS TRAIN no sería evidencia
  independiente y exigiría VALIDATION OOS estricta;
- VALIDATION/TEST sellados; testnet, shadow, live, trading y dinero real bloqueados.

El contrato congelado es [`../../../specs/INTRADAY_B5_1_C01_CONTRACT.md`](../../../specs/INTRADAY_B5_1_C01_CONTRACT.md).
