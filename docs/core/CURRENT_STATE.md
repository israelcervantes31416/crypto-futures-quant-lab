# Estado operativo actual

**Estado:** ACTIVE_CANONICAL
**Canónico para:** estado de gates y trabajo autorizado ahora
**Autoridad:** estados G2/G3/G4 legibles por máquina, decisiones ratificadas y actos humanos de gate
**Última revisión:** 2026-07-16
**Sustituye:** estado transitorio de `01_EXECUTIVE_SUMMARY.md`, handoffs y changelogs
**No contiene:** teoría, propuestas completas, resultados ni estado remoto de Git

## Corte

- G0: **CERRADO**.
- G1: **CERRADO Y RATIFICADO**; D-20/D-21/D-22 son invariantes.
- G2: **`G2_CLOSED_G3_AUTHORIZED`**. Cerrado, ratificado y congelado; v1.0 y su SHA-256 fueron verificados.
- G3: **`G3_CLOSED_G4_BLOCKED`**. Cerrado tras auditoría final independiente y acto humano condicionado; evidencia en [`../gates/g3/closures/G3_CLOSURE_2026-07-15.md`](../gates/g3/closures/G3_CLOSURE_2026-07-15.md).
- G4: **`G4_CLOSED_G5_BLOCKED`**. Cerrado tras implementación causal sintética, tres suites, auditoría adversarial y registro USER condicionado; sin evaluación de mercado.
- G5: **CERRADO; G6 BLOQUEADO** —
  **`G5_V2_1_TRIAL_EXECUTED_INCONCLUSIVE_G5_CLOSED_G6_BLOCKED`**. El trial
  único autorizado `g5-v2.1-3e6d0e548c830666ddd6` se ejecutó exactamente una
  vez sobre warmup/development, fue auditado y clasificó **INCONCLUSIVE**
  (regla congelada D-27: 2 < 12 bloques 30d completos evaluables;
  `experiment_valid=true`). N=1 consumido (`budget_remaining=0`); cierre en
  [`../gates/g5/closures/G5_V2_1_CLOSURE_2026-07-16.json`](../gates/g5/closures/G5_V2_1_CLOSURE_2026-07-16.json)
  y auditoría post-resultado en
  [`../audits/G5_V2_1_POST_RESULT_INDEPENDENT_AUDIT.json`](../audits/G5_V2_1_POST_RESULT_INDEPENDENT_AUDIT.json).
  No se afirma alpha ni rentabilidad. V1 fue
  cerrada como no ejecutable en una determinación pretrial; frozen y config v1
  permanecen intactos, sin reserva/ejecución y con N=1 disponible. V2.0 fue
  ratificada sin resultados observados y congelada con fee 0.0005, cantidades
  continuas y shortfall 3/6/12 bps. La auditoría independiente verificó los
  hashes pero falló la consistencia científica/ejecutable. D-35 y v2.1 fueron
  ratificadas sin resultados: la implementación causal, barrera física, funding
  event-driven, cartera BTC/ETH, runner, registry y writer ya tienen oráculos
  sintéticos. Las rondas independientes 1–4 rechazaron freezes antes de N=1.
  La ronda 4 detectó que `COMPLETED` admitía un bundle mínimo, un claim podía
  quedar huérfano, el seed D-26 efectivo añadía material no congelado y el
  router canónico omitía rondas. Esos cuatro hallazgos están corregidos en
  source commit `9a7bd90…` y el refreeze fija tree lógico `fac5412b…`. La
  quinta ronda (iniciada por Codex, inconclusa) fue sustituida por una
  certificación focal fresh/read-only que verificó el cierre de los cuatro
  hallazgos con **PASS — 0 BLOCKER, 0 MATERIAL**
  ([`../audits/G2_V2_1_INDEPENDENT_FINAL_AUDIT.md`](../audits/G2_V2_1_INDEPENDENT_FINAL_AUDIT.md)).
  **N=1 intacto; sin
  señales, resultados, trial, integración ni autorización de G6.**

  El nuevo código elimina el materializador G3, fija el bundle `0057d85…`,
  unifica control atómico y agrega oráculos D-25/D-26/D-27/riesgo. La suite de
  529 tests y ambos validadores aceptables respaldan el refreeze interno.

## Estado G2 vinculante

| Campo | Valor |
|---|---|
| `ratified` | `true` |
| `frozen` | `true` |
| `g3_transition_authorized` | `true` |
| `g3_blocked` | `false` |
| `next_allowed_gate` | `"G3"` |

La fuente legible por máquina es [`../gates/g2/G2_PREREGISTRATION_STATUS.json`](../gates/g2/G2_PREREGISTRATION_STATUS.json). La autoridad científica fija es [`../gates/g2/frozen/G2_PREREGISTRATION_v1.0.md`](../gates/g2/frozen/G2_PREREGISTRATION_v1.0.md), verificada por su manifest externo.

Invariantes de seguridad: `results_present=false`, `backtests_authorized=false`, `signals_authorized=false`, `test_final_locked=true`, `testnet_authorized=false`, `live_authorized=false` y `real_money_authorized=false`.

## Decisiones ratificadas en G2

O-06, O-07, O-08, O-10, O-11, O-12, O-13 y O-14 fueron resueltas por D-23…D-30. Ninguna es preliminar ni puede trasladarse a G3. Bajo la autorización vigente, G3 MAY materializar cifras o fechas solo mediante reglas deterministas ya congeladas; MUST NOT introducir discrecionalidad ni seleccionar tras observar desempeño.

O-15, O-16 y O-17 fueron resueltas por D-31/D-32/D-33 para G4: capital hipotético 10,000 USDT, exposición efectiva máxima 1× con margin setting isolated 2×, buffers/caps de drawdown y máquina de fallos/rearme cerrada.

O-21 fue resuelta por D-34: shortfall one-way 3/6/12 bps idéntico BTC/ETH,
fee 5 bps y funding G3 separados, quantity/notional Decimal continuo y specs
exactas diferidas a G7. La decisión no autoriza trial.

D-35 gobierna v2.1 y corrige los 12 hallazgos sin editar v2.0. Formaliza D-27
como objetivo único, mark G3 de settlement sin proxy, fill estrictamente
posterior, particiones físicas, funding exact-once, cartera continua y reserva
no falsificable. El mandato USER autoriza el ciclo completo condicionado a una
auditoría independiente v2.1 con cero BLOCKER/MATERIAL antes de N=1.

## Cierre resultante de G3

- Corrida `g3run-2026-07-15-376ec39840`, cutoff `2026-07-15T16:00:00Z`.
- 344 snapshots raw y 12 artefactos normalizados conciliados.
- Hash lógico `e128b8b9968d73b3d689fea4b026b761fcdadc3f608ca492731a6bd5dfa0f2fe`.
- Datos reales local-only, fuera de Git; frozen G2 intacto.
- Las limitaciones de tarifa vacía, cobertura preobservada y materialización OKX están registradas sin autorizar G4.

## Autorización G4 vigente

G4 MAY implementar y probar con fixtures sintéticos el reloj, eventos, sizing,
allocation, riesgo, costos, funding, margen, liquidación, ejecución simulada,
Ledger, posiciones, TrialRegistry, artefactos y orquestación mecánica. El estado
legible por máquina es [`../gates/g4/G4_STATUS.json`](../gates/g4/G4_STATUS.json).

## Cierre resultante de G4

- 60 fixtures sintéticos y 12 golden; 249 pruebas en cada una de tres suites finales.
- Perfil D-31/D-32/D-33 SHA-256 `05b9112f26e4ad075dca4433466a26f15b8af78b31fb91b8458e409341c73a20`.
- Repo validator PASS; local-full PASS WITH WARNINGS solo por Hull histórico.
- Registro USER: [`../gates/g4/closures/G4_CLOSURE_2026-07-15.md`](../gates/g4/closures/G4_CLOSURE_2026-07-15.md).
- Resultado permitido: `MECHANICAL_FIXTURE_ONLY`; no se produjo evidencia de desempeño.

## Estado G5 vinculante

La fuente legible por máquina es
[`../gates/g5/G5_STATUS.json`](../gates/g5/G5_STATUS.json). El cierre v1 está
en [`../gates/g5/v1/G5_V1_EXECUTABILITY_CLOSURE.md`](../gates/g5/v1/G5_V1_EXECUTABILITY_CLOSURE.md)
y los protocolos v2.0/v2.1 en
[`../gates/g2/frozen/G2_PREREGISTRATION_v2.0.md`](../gates/g2/frozen/G2_PREREGISTRATION_v2.0.md).
V1 tuvo 0/45 bloques evaluables. V2 está `human_ratified=true`, `frozen=true`,
`independent_audit_completed=true`, `independent_audit_passed=false` y
`trial_authorized=false`.
V2.1 está `human_ratified=true`, `implemented=true`, `frozen=true`,
`refreeze_required=false`, `independent_audit_completed=true`,
`independent_audit_passed=true` con veredicto `PASS` (ronda 5 focal),
`pretrial_frozen=true` y `trial_authorized=true` por acto USER 2026-07-16
([`../gates/g5/authorizations/G5_V2_1_TRIAL_AUTHORIZATION_2026-07-16.json`](../gates/g5/authorizations/G5_V2_1_TRIAL_AUTHORIZATION_2026-07-16.json));
el pretrial freeze está en
[`../gates/g5/pretrial_v2_1/G5_V2_1_PRETRIAL_FREEZE.json`](../gates/g5/pretrial_v2_1/G5_V2_1_PRETRIAL_FREEZE.json).
Tras el cierre: `selection_trial_reserved=true`,
`selection_trial_executed=true`, `selection_trial_budget_remaining=0`,
`results_present=true`, `g5_closed=true` y `test_final_locked=true`.

## Acciones prohibidas

MUST NOT alterar frozen/manifests v1/v2.0; cargar datos reales como input económico antes de freeze+auditoría+pretrial; ejecutar TSMOM/`r90`, señales, reservar/ejecutar el `selection_trial` o producir resultados antes de readiness; abrir validation/test/G6; optimizar; usar testnet; enviar órdenes; operar dinero real; conectar endpoints live ni almacenar secretos.

## Siguiente acción autorizada

No hay siguiente gate autorizado (`next_allowed_gate=null`). G5 está CERRADO
con resultado INCONCLUSIVE válido y N=1 consumido; no existe rerun. G6,
validation, test final, testnet, live y dinero real permanecen bloqueados y
requieren un mandato humano nuevo.

G6 está congelado en v1.1:
**`G6_V1_1_FROZEN_PENDING_INDEPENDENT_AUDIT_NOT_AUTHORIZED`**
([`../gates/g6/G6_STATUS.json`](../gates/g6/G6_STATUS.json)). El acto USER
2026-07-16 resolvió O-22…O-26 como D-36…D-40 y congeló v1.0 (`6541037b…`);
la auditoría independiente de v1.0 dio **FAIL** (G6A-M01: §16 contradecía
D-40 sobre el gating de G7 —
[`../audits/G6_FROZEN_INDEPENDENT_AUDIT.md`](../audits/G6_FROZEN_INDEPENDENT_AUDIT.md)).
La enmienda autorizada
[`../gates/g6/G6_V1_1_AMENDMENT_2026-07-16.md`](../gates/g6/G6_V1_1_AMENDMENT_2026-07-16.md)
produjo el contrato v1.1 (`e27f92bb…`), con v1.0 inmutable como linaje,
config final byte a byte (`f8bdea0b…`) y cadena extendida. La auditoría
independiente de v1.1 dio **PASS — 0 BLOCKER, 0 MATERIAL**
([`../audits/G6_V1_1_INDEPENDENT_AUDIT.md`](../audits/G6_V1_1_INDEPENDENT_AUDIT.md)):
G6A-M01 resuelto, contrato alineado con D-40 y listo para implementación.
Presupuestos validation=1 y test_opening=1 SIN reservar.
El motor G6 está implementado en `g6eval/` conforme al contrato v1.1 y
verificado SOLO sintéticamente. La auditoría independiente del motor dio
**FAIL** (G6E-M01: la Fase A agrupaba cobertura de mark por unión entre
símbolos —
[`../audits/G6_ENGINE_INDEPENDENT_AUDIT.md`](../audits/G6_ENGINE_INDEPENDENT_AUDIT.md));
la corrección autorizada aplica **intersección por símbolo** sobre el
universo congelado y verificación interna de la attestation (G6E-m01). La
reauditoría independiente dio **PASS — 0 BLOCKER, 0 MATERIAL** (24 sondas
adversariales, suite completa 588 OK;
[`../audits/G6_ENGINE_CORRECTION_REAUDIT.md`](../audits/G6_ENGINE_CORRECTION_REAUDIT.md)):
estado
**`G6_ENGINE_INDEPENDENT_AUDIT_PASSED_READY_FOR_VALIDATION_AUTHORIZATION_NOT_AUTHORIZED`**.
`g6_authorized=false`; cero datos reales, cero economía; la fase de
validation exige acto humano y reserva formal del presupuesto (1); G7
bloqueado por D-40.

El acto USER 2026-07-17 autorizó UNA corrida real sobre validation. La
Fase A se ejecutó y cerró `NON_EVALUABLE` **sin reservar presupuestos ni
producir economía**; la auditoría post-run disputó el veredicto (G6R-M01).
El intento quedó registrado como **PRE_ECONOMIC_EVALUABILITY inválido**
(errata [`../gates/g6/runtime/G6_PHASE_A_ATTEMPT_ERRATA.json`](../gates/g6/runtime/G6_PHASE_A_ATTEMPT_ERRATA.json),
evidencia previa preservada e inmutable) y **G6R-M01 fue corregido**:
la Fase A ahora usa el carry-forward causal congelado D-35 (guarda de
staleness de 1.5 periodos), robusto al jitter de ms; reproducción offline
exact-grid 0 vs D-35 15 bloques. Estado
**`G6_PHASE_A_ATTEMPT_INVALIDATED_TECHNICAL_DEFECT_CORRECTED_PENDING_INDEPENDENT_REAUDIT_NOT_AUTHORIZED`**.
`g6_authorized=false`; budgets validation 1/1 y test_opening 1/1 intactos;
test jamás accedido; G7 bloqueado. Pendiente: reauditoría independiente de
la corrección y nueva autorización humana para una corrida fresca.

Mantenimiento post-cierre 2026-07-16 completado: `guards.git_output` conserva
las columnas porcelain (solo remueve CR/LF finales, con pruebas focales) y el
test de integridad de main dejó de fijar un SHA de punta — ahora exige que el
merge de cierre `a37d4b7…` sea ancestro de main/HEAD, frozen v1/v2.0/G4
intactos, G5 cerrado, N=1 consumido y G6 bloqueado. Sin cambios científicos.
