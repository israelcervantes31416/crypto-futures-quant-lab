# Estado operativo actual

**Estado:** ACTIVE_CANONICAL
**Canónico para:** estado de gates y trabajo autorizado ahora
**Autoridad:** estado G2 legible por máquina y decisiones ratificadas
**Última revisión:** 2026-07-14
**Sustituye:** estado transitorio de `01_EXECUTIVE_SUMMARY.md`, handoffs y changelogs
**No contiene:** teoría, propuestas completas, resultados ni estado remoto de Git

## Corte

- G0: **CERRADO**.
- G1: **CERRADO Y RATIFICADO**; D-20/D-21/D-22 son invariantes.
- G2: **`G2_RATIFIED_AND_FROZEN`**. D-23…D-30 están ratificadas; v1.0 y su SHA-256 fueron verificados.
- G3: **BLOQUEADO**. El freeze no lo autoriza; requiere un registro humano posterior, explícito y separado.

## Estado G2 vinculante

| Campo | Valor |
|---|---|
| `ratified` | `true` |
| `frozen` | `true` |
| `g3_transition_authorized` | `false` |
| `g3_blocked` | `true` |
| `next_allowed_gate` | `null` |

La fuente legible por máquina es [`../gates/g2/G2_PREREGISTRATION_STATUS.json`](../gates/g2/G2_PREREGISTRATION_STATUS.json). La autoridad científica fija es [`../gates/g2/frozen/G2_PREREGISTRATION_v1.0.md`](../gates/g2/frozen/G2_PREREGISTRATION_v1.0.md), verificada por su manifest externo.

Invariantes de seguridad: `results_present=false`, `backtests_authorized=false`, `signals_authorized=false`, `test_final_locked=true`, `testnet_authorized=false`, `live_authorized=false` y `real_money_authorized=false`.

## Decisiones ratificadas en G2

O-06, O-07, O-08, O-10, O-11, O-12, O-13 y O-14 fueron resueltas por D-23…D-30. Ninguna es preliminar ni puede trasladarse a G3. Tras freeze y autorización separada, G3 MAY materializar cifras o fechas solo mediante reglas deterministas ya congeladas; MUST NOT introducir discrecionalidad ni seleccionar tras observar desempeño.

O-15, O-16 y O-17 permanecen para G4+ y no tienen valores ratificados.

## Trabajo autorizado ahora

- Verificar el frozen y su manifest sin alterar ninguno de sus bytes.
- Corregir documentación, trazabilidad, validadores y pruebas sin alterar decisiones.
- Registrar, solo con autoridad humana explícita y posterior al freeze, la transición controlada a G3.

## Acciones prohibidas

MUST NOT alterar la ratificación, el frozen o su manifest; iniciar G3 antes de su registro separado; descargar datos de mercado; construir el backtester; evaluar estrategias; conectar endpoints de trading ni almacenar secretos.

## Próximo acto humano

El próximo acto posible es registrar una autorización humana separada para G3 después de comprobar nuevamente el SHA-256 y todas las validaciones. El freeze por sí solo no concede ese permiso.
