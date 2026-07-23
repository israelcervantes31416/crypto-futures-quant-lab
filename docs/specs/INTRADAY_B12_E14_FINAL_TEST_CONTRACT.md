# Contrato B12-E14 — TEST final único fuera de muestra

**Estado:** ACTIVE_CANONICAL
**Canónico para:** protocolo de consumo exact-once de TEST para el E14 original.
**Autoridad:** mandato USER 2026-07-23 (control técnico integral); config `configs/track_b/b12_e14_final_test_v1.0.json`.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** OOS adicional, shadow, Demo, maker, mainnet ni dinero real.

## Protocolo (DECISIÓN)

Candidato único e inmutable `B12-E14-DAY_TSMOM-SYM-H16-Z125` (verificado por
`spec_sha256` contra el registry y contra el resultado de VALIDATION PASS);
precondición: conciliación contable exacta de VALIDATION (identidad aritmética
bruto−costos+funding y de compounding, verificadas desde artefactos
persistidos). Segmento económico **TEST [2026-03-28, 2026-07-19), 113 días**,
abierto exact-once con marker append-only (OPENED antes del primer byte,
`attempts_started=1`, `rerun_allowed=false`); TRAIN y VALIDATION (ya
consumidos) solo como warmup causal; loader por nombre exacto `sealed/TEST_*`
hash-verificado; sin comparación de variantes; exposición 1×;
TAKER_BASE/ADVERSE; 8 bloques; sin OOS adicional.

## Gate (congelado antes de abrir)

PASS exige TODO: bruto>0; netos BASE y ADVERSE >0; Sharpe ≥0.75; MaxDD ≤0.25;
≥55 % meses y bloques positivos; ≥12 símbolos positivos; concentración ≤0.35;
edge/turnover >5.5 bps/u; ≥60 trades; cero leakage/overnight; conciliación
exacta; identidad E14; ejecución única; OOS adicional intacto. Cierres:
`E14_FINAL_TEST_PASS` / `E14_FINAL_TEST_FAIL` / `E14_FINAL_TEST_INVALID_TECHNICAL`.
PASS no demuestra rentabilidad.

**Resultado registrado:** `E14_FINAL_TEST_FAIL` — ver
[closeout](../gates/b12/decisions/B12_E14_FINAL_TEST_CLOSEOUT_2026-07-23.md).
