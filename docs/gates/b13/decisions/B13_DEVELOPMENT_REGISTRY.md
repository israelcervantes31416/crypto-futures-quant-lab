# B13 — Registro de evaluaciones de desarrollo (pre-registrado)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** presupuesto y registro de las evaluaciones históricas de
desarrollo de B13 (máximo 12), su etiquetado y las reglas de selección.
**Autoridad:** mandato USER 2026-07-23 (bot autónomo para forward shadow).
**Última revisión:** 2026-07-24
**Sustituye:** ninguno.
**No contiene:** resultados (viven en `evidence/B13_DEVELOPMENT_RUNS.jsonl`).

## Marco obligatorio

- TRAIN, VALIDATION y TEST están **todos consumidos**: cualquier evaluación
  aquí es `KNOWN_HISTORICAL_DEVELOPMENT`. **Nada de esto es OOS** y ningún
  resultado se presentará como evidencia fuera de muestra.
- Ventana canónica: panel completo B10 [2025-01-01, 2026-07-23), 568 días,
  35 símbolos,
  universo mensual point-in-time top-12, 15m. Motor B10/B12 sin cambios;
  costos TAKER_BASE/TAKER_ADVERSE; exposición 1×; cero overnight.
- Erratum preservado: DEV-01…DEV-05 usaron
  `[2025-01-01, 2026-07-19)` (564 días) antes de detectar el desfase de cuatro
  días; DEV-06 y robusteces posteriores usan la ventana canónica de 568 días.
  El ledger append-only contiene el registro `ERRATUM`; no se reejecutan ni
  reescriben los slots anteriores.
- Presupuesto: **12 simulaciones máximo**; no existe la simulación 13. Una
  "simulación" = una matriz `decided` evaluada por `evaluate_experiment`.
  La atribución sobre series ya persistidas (por símbolo, por pierna, por
  bloque) NO es una simulación nueva.
- Cada slot se registra en `B13_DEVELOPMENT_RUNS.jsonl` con `phase=REGISTERED`
  **antes** de conocer su resultado; el resultado se sella con `phase=COMPLETED`
  y no se modifica. Las evaluaciones completadas no se editan ni reejecutan.
- La única evidencia OOS futura del candidato será **forward shadow** desde el
  freeze; el freeze ocurre antes de conectar el bot al flujo real.

## Hipótesis principales (máx. 6; ≤2 variantes cada una)

- **H1 — Continuación tardía diversificada** (familia interna `DAY_TSMOM` H16,
  hecho tri-muestra neto positivo; falla conocida: concentración y pierna
  SHORT en TEST). Variantes con peso 0.125 (8 slots) para imponer
  diversificación estructural en la construcción.
- **H2 — Ruptura post-compresión de vol** (familia interna
  `VOL_COMPRESSION_BREAKOUT`, 8/8 folds brutos positivos en TRAIN, robusta a
  0.5×/0.7×, ambas piernas positivas; nunca vista sobre las ventanas
  VALIDATION/TEST — ahora datos de desarrollo conocidos).
- **H3 — Ensemble 50/50** de H1+H2: suma de las dos matrices `decided`
  escaladas 0.5 cada una (gross ≤ 1.0 estructural; concentración por símbolo
  ≤0.25 y por sleeve ≤0.125). La diversificación entre familias con drivers
  distintos es la respuesta directa al modo de fallo de E14.

## Slots

| Slot | Spec | Propósito |
|---|---|---|
| DEV-01 | E14 exacto (H16, z1.25, w0.25) sobre 568d | referencia del rechazado |
| DEV-02 | H1: H16, z1.25, **w0.125** sobre 568d | momentum diversificado |
| DEV-03 | H2: VCB 0.6×, sym, **w0.125** (E21) sobre 568d | breakout en ventanas nuevas |
| DEV-04 | H3: ensemble 0.5·DEV-02 + 0.5·DEV-03 | candidato estructural |
| DEV-05 | H3 variante: momentum z1.0 (E13) en el ensemble | sensibilidad al cliff z |
| DEV-06 | reserva de hipótesis (registrar antes de usar) | — |
| DEV-07..12 | batería de robustez del finalista: exclusión del símbolo dominante, perturbaciones pequeñas (z±, compresión±, hora±1), estrés de costos ×1.5, piernas por separado si exige re-simulación | aceptación |

Selección: exactamente **un** candidato final antes del freeze, evaluado
contra los requisitos de la Fase 5 del mandato (bruto>0, neto BASE y ADVERSE
>0 en la ventana completa y sin colapso en el tramo TEST conocido, edge/turnover
≫ barrera taker, DD aceptable, multi-símbolo, multi-período, robustez a
exclusión y perturbación, cero leakage/overnight, paridad determinista). Si
ningún candidato cumple → `NO_DEPLOYABLE_ALPHA_FOUND` con bot FLAT seguro.
