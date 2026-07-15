# Estado operativo actual

**Estado:** ACTIVE_CANONICAL
**Canónico para:** estado de gates y trabajo autorizado ahora
**Autoridad:** estados G2/G3 legibles por máquina, decisiones ratificadas y cierre humano G3
**Última revisión:** 2026-07-15
**Sustituye:** estado transitorio de `01_EXECUTIVE_SUMMARY.md`, handoffs y changelogs
**No contiene:** teoría, propuestas completas, resultados ni estado remoto de Git

## Corte

- G0: **CERRADO**.
- G1: **CERRADO Y RATIFICADO**; D-20/D-21/D-22 son invariantes.
- G2: **`G2_CLOSED_G3_AUTHORIZED`**. Cerrado, ratificado y congelado; v1.0 y su SHA-256 fueron verificados.
- G3: **`G3_CLOSED_G4_BLOCKED`**. Cerrado tras auditoría final independiente y acto humano condicionado; evidencia en [`../gates/g3/closures/G3_CLOSURE_2026-07-15.md`](../gates/g3/closures/G3_CLOSURE_2026-07-15.md).
- G4: **BLOQUEADO**. No hay autorización de backtesting, señales ni resultados.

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

O-15, O-16 y O-17 permanecen para G4+ y no tienen valores ratificados.

## Cierre resultante de G3

- Corrida `g3run-2026-07-15-376ec39840`, cutoff `2026-07-15T16:00:00Z`.
- 344 snapshots raw y 12 artefactos normalizados conciliados.
- Hash lógico `e128b8b9968d73b3d689fea4b026b761fcdadc3f608ca492731a6bd5dfa0f2fe`.
- Datos reales local-only, fuera de Git; frozen G2 intacto.
- Las limitaciones de tarifa vacía, cobertura preobservada y materialización OKX están registradas sin autorizar G4.

## Acciones prohibidas

MUST NOT alterar la ratificación, el frozen o su manifest; ejecutar estrategia, señales o backtests; observar desempeño; abrir validation/test final; optimizar; usar testnet; enviar órdenes; operar con dinero real; conectar endpoints live ni almacenar secretos.

## Próximo acto humano

No hay siguiente gate autorizado (`next_allowed_gate=null`). Pasar a G4, calcular señales, ejecutar backtests o abrir validation/test final exige un acto humano posterior y explícito.
