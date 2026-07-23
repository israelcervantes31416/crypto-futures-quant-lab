# Contrato B12-E14 — Validación única fuera de muestra

**Estado:** ACTIVE_CANONICAL
**Canónico para:** protocolo de consumo exact-once de VALIDATION para el candidato E14.
**Autoridad:** mandato USER 2026-07-23 (apertura de VALIDATION exclusiva para E14); config `configs/track_b/b12_e14_validation_v1.0.json`.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** TEST, OOS, shadow, Demo, maker, apalancamiento como criterio, mainnet ni dinero real.

## Candidato único (DECISIÓN)

`B12-E14-DAY_TSMOM-SYM-H16-Z125` — extraído del registry B12 versionado y
verificado por `spec_sha256`
`adfc4d9e1d1ac5cfae98f6bd685230c479caefbf1ea1fab19f343daf6fd9585c`:
continuación del día en curso decidida al cierre de las 16:00 UTC con
`|z| ≥ 1.25` (z = retorno día-en-curso / vol diaria trailing), ambos lados,
peso fijo 0.25, máx 4 por lado y gross ≤ 1 (exposición base 1×), tenencia
hasta el forced-flat diario, universo mensual point-in-time B10, costos
TAKER_BASE/ADVERSE del modelo B10. **Configuración inmutable: cero variantes,
cero horarios alternativos, cero cambios de umbral/pesos/filtros/lados.**

## Datos y apertura (DECISIÓN)

Dataset `b10_multiasset_6d0133d5494d6aa2a3a0` (manifest verificado). Segmento
económico: **VALIDATION [2025-12-08, 2026-03-28) UTC, 114 días, 10 944 barras
15m**, abierto **exact-once** con marker append-only versionado
(`attempts_started=1`, `rerun_allowed=false`) escrito ANTES de leer el primer
byte sellado. Los bares TRAIN (split ya consumido) se usan exclusivamente como
warmup causal de features trailing. El loader construye únicamente rutas
`sealed/VALIDATION_*` verificadas por hash; **TEST y OOS permanecen sellados**
y una segunda evaluación económica queda estructuralmente rechazada
(reanudación solo ante apertura interrumpida con el mismo hash de config).

## Gate de VALIDATION (congelado antes de abrir)

`B12_E14_VALIDATION_PASS` exige TODO: bruto>0; neto BASE>0; neto ADVERSE>0;
Sharpe BASE ≥0.75; MaxDD BASE ≤0.25; ≥55 % meses netos positivos; ≥55 % de los
8 bloques temporales positivos; ≥12 símbolos con contribución positiva; ningún
símbolo >35 % del |P&L|; edge bruto por turnover > 5.5 bps/u; ≥60 trades; cero
leakage; cero overnight; conciliación exacta; identidad de configuración; cero
TEST/OOS. NO se exige repetir TRAIN, Sharpe 2.0 ni ambas piernas positivas,
pero LONG/SHORT, concentración, estabilidad, costos y degradación vs TRAIN se
registran obligatoriamente. Cierres posibles: `PASS`, `FAIL`,
`INVALID_TECHNICAL`. **PASS no autoriza TEST ni demuestra rentabilidad.**
