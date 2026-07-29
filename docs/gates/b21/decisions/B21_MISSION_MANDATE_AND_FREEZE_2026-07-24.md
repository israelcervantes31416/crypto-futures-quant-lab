# B21 — mandato humano y freeze económico

**Estado:** HUMAN_GATE_AUTHORIZATION_RECORD
**Canónico para:** autoridad, alcance, fronteras y regla de promoción B21
**Autoridad:** mandato USER «B21 AMBITIOUS AUTONOMOUS ECONOMIC CHAMPION» de 2026-07-24
**Última revisión:** 2026-07-24
**Base:** `bot/b20-autonomous-market-intelligence@76f9b41433be9c26dad21bd2b52cd84baf8f833d`
**No contiene:** evidencia OOS limpia, autorización mainnet ni permiso de transmitir órdenes

## Decisiones vinculantes

| ID | Decisión humana |
|---|---|
| B21-D01 | B21 se construye en worktree y rama propios, apilado sobre B20; B13, B13A y B20 no se modifican. |
| B21-D02 | Todo histórico disponible es `KNOWN_HISTORICAL_DEVELOPMENT`; TEST no se reutiliza como selector ni se reclama OOS limpio. |
| B21-D03 | La reproducción B20, la comparación B13A/B20, la auditoría forense, los controles de signo/costos/sizing/leakage y las ablations preceden a la selección. |
| B21-D04 | Ronda 1 contiene exactamente ocho variantes preregistradas. Ronda 2 sólo se abre si ninguna pasa y contiene como máximo seis mecanismos nuevos, no microajustes. |
| B21-D05 | Un candidato sólo es válido si todos los gates económicos, de estabilidad, concentración, actividad, causalidad y operación pasan simultáneamente. |
| B21-D06 | Entre candidatos elegibles se maximiza determinísticamente el peor neto de robustez; los desempates están congelados en el config. |
| B21-D07 | B21 inicia y permanece `SHADOW`; no puede transmitir órdenes, adquirir permisos Demo de ejecución ni tocar posiciones/órdenes de otras campañas. |
| B21-D08 | Mainnet autenticado, dinero real, transferencias, retiros, secretos y endpoints de órdenes quedan bloqueados. |
| B21-D09 | Si no existe candidato válido después de las dos rondas, la clasificación obligatoria es `B21_NO_ROBUST_ALPHA_FOUND` y B20 continúa `SHADOW`. |
| B21-D10 | Si existe candidato válido, la clasificación máxima inicial es `B21_AMBITIOUS_ROBUST_CHAMPION_SHADOW_RUNNING`; no implica rentabilidad futura ni autorización Demo/live. |

## Gates económicos simultáneos

El mismo candidato, sin reinterpretación posterior, MUST cumplir:

1. neto BASE `> 0`;
2. neto ADVERSE `> 0`;
3. neto con costos ×1.5 y decisiones fijas `> 0`;
4. mediana de ocho folds `> 0`;
5. al menos seis de ocho folds positivos;
6. profit factor neto BASE `>= 1.25`;
7. expectancy neta por round trip `> 0`;
8. MaxDD BASE `<= 0.15`;
9. Calmar anualizado `>= 1.5`;
10. contribución absoluta del símbolo dominante `<= 0.35`;
11. neto BASE excluyendo el mejor símbolo `> 0`;
12. neto BASE con entrada retrasada una barra de 15 minutos `>= 0`;
13. las dos perturbaciones de vecindad preregistradas conservan neto BASE `> 0`;
14. al menos 600 round trips instrumentales y 250 días activos;
15. cero leakage, overnight, datos futuros o violaciones operativas.

## Riesgo y operación

- riesgo abierto máximo: 2.5 %;
- máximo inicial: tres posiciones;
- concentración por símbolo: 20 %;
- stop diario: 3 %;
- kill por drawdown: 8 %;
- `profitable_strategy_demonstrated=false`;
- toda integración final es shadow, sin métodos de transmisión.

## Prohibición de fuente

El archivo `mejores_indicadores_fusiones_traders_bots_2026.md` no se abre,
lee, copia ni hashea. Tampoco se incorporan paquetes externos B20.1.
