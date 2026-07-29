# B13A — freeze de variante agresiva

**Estado:** ACTIVE_CANONICAL; contenido económico congelado
**Canónico para:** selección única B13A y parámetros inmutables previos a Demo
**Autoridad:** mandato USER 2026-07-24 + preregistro de cuatro variantes
**Última revisión:** 2026-07-24
**Sustituye:** ninguno
**No contiene:** evidencia OOS, resultado Demo ni demostración de rentabilidad
**Clasificación:** `B13A_VARIANT_FROZEN_BEFORE_DEMO`

Se congela exactamente una variante: `B_LOWER_THRESHOLD`, identidad
`B13A-INTRADAY-AGGRESSIVE-V1`. Es B13 directo con DAY_TSMOM `z=1.10`; VCB,
causalidad, universo point-in-time, costos y LONG/SHORT permanecen. Los
parámetros completos de señales, símbolos, exits, sizing, apalancamiento y
riesgo están en
`configs/track_b/b13a_intraday_aggressive_v1.0.json`.

La evaluación usa únicamente `KNOWN_HISTORICAL_DEVELOPMENT`. BASE
`+0.326291`, ADVERSE `+0.298202`, 1.8081 round trips/día, edge 27.7909 bps por
unidad, turnover 138 y DD BASE 0.068200. El objetivo 10–30/día **no fue
alcanzado**; no se fuerza actividad. La selección siguió la regla
pre-registrada y ocurrió antes de cualquier resultado Demo B13A.

El commit base de implementación es
`a9be6cd370cad3d6be6acb1f147ac3e33848ec16`; el marker de campaña debe sellar
además el commit ejecutado y el SHA-256 del config. Mainnet, dinero real y
ajuste posterior siguen prohibidos. `profitable_strategy_demonstrated=false`.
