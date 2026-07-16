# Estado operativo actual

**Estado:** ACTIVE_CANONICAL
**Canónico para:** estado de gates y trabajo autorizado ahora
**Autoridad:** estados G2/G3/G4 legibles por máquina, decisiones ratificadas y actos humanos de gate
**Última revisión:** 2026-07-15
**Sustituye:** estado transitorio de `01_EXECUTIVE_SUMMARY.md`, handoffs y changelogs
**No contiene:** teoría, propuestas completas, resultados ni estado remoto de Git

## Corte

- G0: **CERRADO**.
- G1: **CERRADO Y RATIFICADO**; D-20/D-21/D-22 son invariantes.
- G2: **`G2_CLOSED_G3_AUTHORIZED`**. Cerrado, ratificado y congelado; v1.0 y su SHA-256 fueron verificados.
- G3: **`G3_CLOSED_G4_BLOCKED`**. Cerrado tras auditoría final independiente y acto humano condicionado; evidencia en [`../gates/g3/closures/G3_CLOSURE_2026-07-15.md`](../gates/g3/closures/G3_CLOSURE_2026-07-15.md).
- G4: **`G4_CLOSED_G5_BLOCKED`**. Cerrado tras implementación causal sintética, tres suites, auditoría adversarial y registro USER condicionado; sin evaluación de mercado.
- G5: **`G5_BLOCKED_BEFORE_SELECTION_TRIAL`**. Autorizado por acto USER e
  implementado (`g5eval/`, particiones bloqueadas, suite sintética); el único
  `selection_trial` de G5 sigue BLOQUEADO antes de consumo por tres fuentes
  point-in-time ausentes (G5-BLK-001/002/003). **N=1 intacto; sin señales ni
  resultados sobre datos reales.**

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
[`../gates/g5/G5_STATUS.json`](../gates/g5/G5_STATUS.json); la superficie es
[`../gates/g5/README.md`](../gates/g5/README.md). La determinación formal del
bloqueo (tarifas sin documentación oficial verificable, shortfall sin
calibración development y specs sin snapshot point-in-time) está en
[`../gates/g5/G5_SELECTION_TRIAL_REPORT.md`](../gates/g5/G5_SELECTION_TRIAL_REPORT.md),
con la ruta de desbloqueo que exige actos humanos nuevos.
`selection_trial_budget_remaining=1`; `results_present=false`;
`test_final_locked=true`.

## Acciones prohibidas

MUST NOT alterar la ratificación, el frozen o su manifest; cargar datos reales en el motor como input económico; ejecutar TSMOM/`r90`, señales, el `selection_trial` o resultados de mercado mientras persista el bloqueo; abrir validation/test final; optimizar; usar testnet; enviar órdenes; operar con dinero real; conectar endpoints live ni almacenar secretos.

## Próximo acto humano

No hay siguiente gate autorizado (`next_allowed_gate=null`). Desbloquear el
`selection_trial` exige actos humanos nuevos (adquisición autorizada de
evidencia oficial de tarifas, microestructura del periodo development y/o
preinscripción v2/ADR); abrir validation/test final o G6 exige actos humanos
distintos y posteriores.
