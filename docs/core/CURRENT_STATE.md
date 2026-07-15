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
- G2: **`G2_RATIFIED_PENDING_FREEZE`**. D-23…D-30 están ratificadas; existe una copia candidata, pero no hay freeze ni hash.
- G3: **BLOQUEADO**. Incluso después de congelar G2 requiere una autorización humana posterior, explícita y separada.

## Estado G2 vinculante

| Campo | Valor |
|---|---|
| `ratified` | `true` |
| `frozen` | `false` |
| `g3_transition_authorized` | `false` |
| `g3_blocked` | `true` |
| `next_allowed_gate` | `null` |

La fuente legible por máquina es [`../gates/g2/G2_PREREGISTRATION_STATUS.json`](../gates/g2/G2_PREREGISTRATION_STATUS.json). Existe una copia candidata versionada; no existe copia frozen ni manifest final.

## Decisiones ratificadas en G2

O-06, O-07, O-08, O-10, O-11, O-12, O-13 y O-14 fueron resueltas por D-23…D-30. Ninguna es preliminar ni puede trasladarse a G3. Tras freeze y autorización separada, G3 MAY materializar cifras o fechas solo mediante reglas deterministas ya congeladas; MUST NOT introducir discrecionalidad ni seleccionar tras observar desempeño.

O-15, O-16 y O-17 permanecen para G4+ y no tienen valores ratificados.

## Trabajo autorizado ahora

- Revisar la copia candidata contra el protocolo ratificado sin alterar D-23…D-30.
- Corregir documentación, trazabilidad, validadores y pruebas sin alterar decisiones.
- Verificar integridad del repositorio y preparar el acto separado de freeze, sin ejecutarlo.

## Acciones prohibidas

MUST NOT alterar la ratificación, congelar, generar el manifest final, autorizar G3, descargar datos de mercado, implementar el recolector, construir el backtester, evaluar estrategias, conectar endpoints de trading ni almacenar secretos.

## Próximo acto humano

El próximo acto humano posible es autorizar el freeze de una copia versionada y su hash. Después, otro acto separado podrá autorizar G3. Ninguno de esos actos se presume ni está contenido en la ratificación registrada.
