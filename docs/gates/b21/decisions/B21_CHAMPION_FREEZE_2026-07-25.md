# B21 — freeze del champion económico para shadow

**Estado:** ACTIVE_CANONICAL
**Clasificación:** B21_ROBUST_HISTORICAL_DEVELOPMENT_CHAMPION_SHADOW_ONLY
**Autoridad:** regla preregistrada B21-D04…D10
**Evidencia:** `../evidence/B21_ROUND1_ECONOMIC_RESULT_2026-07-25.json`
**Config:** `../../../../configs/track_b/b21_ranked_b13_champion_v1.0.json`
**Última revisión:** 2026-07-25

## Dictamen

La ronda 1 ejecutó las ocho variantes sin parada temprana. Cinco cumplieron
los 17 checks simultáneos. La regla congelada eligió
`R1-V02-RANKED-B13-ENSEMBLE` porque maximizó el peor neto de robustez
(`+0.3500655848`) y mantuvo riesgo operativo B21: máximo tres posiciones,
12.5 % observado por símbolo, cero overnight y cero violaciones.

Ronda 2 queda bloqueada: su única condición de apertura era que R1 tuviera
cero candidatos elegibles.

## Definición congelada

- DAY_TSMOM simétrico, 16:00 UTC, `z_entry=1.25`;
- breakout simétrico tras compresión `0.60`, horas 04:00–20:00 UTC;
- ranking por convicción nativa absoluta, desempate por símbolo;
- peso nominal 0.125;
- overlay global top-3 y máximo 20 % por símbolo;
- riesgo abierto máximo 2.5 %, stop diario 3 %, kill DD 8 %;
- sin martingala, grid, adds perdedores ni overnight.

## Alcance del claim

El resultado es diagnóstico `KNOWN_HISTORICAL_DEVELOPMENT`, no OOS limpio. La
promoción autorizada es exclusivamente a shadow observacional, sin órdenes,
sin Demo ejecutor y sin autenticación mainnet.
`profitable_strategy_demonstrated=false` permanece vinculante hasta evidencia
forward limpia suficiente y un acto humano posterior.
