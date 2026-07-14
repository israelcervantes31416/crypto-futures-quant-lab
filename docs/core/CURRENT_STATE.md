# Estado operativo actual

**Estado:** ACTIVE_CANONICAL
**Canónico para:** estado de gates y trabajo autorizado ahora
**Autoridad:** estado G2 legible por máquina y decisiones ratificadas
**Última revisión:** 2026-07-14
**Sustituye:** estado transitorio de `01_EXECUTIVE_SUMMARY.md`, handoffs y changelogs
**No contiene:** teoría, propuestas completas, resultados ni estado remoto de Git

## Corte

- Rama/commit de trabajo informativos: `gate/g2-preregistration` en la migración iniciada desde `a8b1703`. Git, no este documento, es autoridad sobre ramas y remotos.
- G0: **CERRADO**.
- G1: **CERRADO Y RATIFICADO**; D-20/D-21/D-22 son invariantes.
- G2: **`G2_READY_FOR_HUMAN_RATIFICATION` / NO ABIERTO**. El paquete está listo para decisión humana; no está ratificado ni congelado.
- G3: **BLOQUEADO**. Incluso después de ratificar y congelar G2 requiere una autorización humana posterior, explícita y separada.

## Estado G2 vinculante

| Campo | Valor |
|---|---|
| `ratified` | `false` |
| `frozen` | `false` |
| `g3_transition_authorized` | `false` |
| `g3_blocked` | `true` |
| `next_allowed_gate` | `null` |

La fuente legible por máquina es [`../gates/g2/G2_PREREGISTRATION_STATUS.json`](../gates/g2/G2_PREREGISTRATION_STATUS.json). No existe copia frozen ni manifest final.

## Decisiones que deben ratificarse en G2

O-06, O-07, O-08, O-10, O-11, O-12, O-13 y O-14 son todas bloqueantes de G2. Ninguna es preliminar ni puede posponerse a G3. G3 MAY materializar cifras o fechas solo mediante reglas deterministas ya congeladas; MUST NOT introducir discrecionalidad ni seleccionar tras observar desempeño.

O-15, O-16 y O-17 permanecen para G4+ y no tienen valores ratificados.

## Trabajo autorizado ahora

- Revisar el paquete G2 y explicar alternativas al usuario sin elegir por él.
- Corregir documentación, trazabilidad, validadores y pruebas sin alterar decisiones.
- Verificar integridad del repositorio y preparar el registro humano de ratificación.

## Acciones prohibidas

MUST NOT ratificar, congelar, generar el manifest final, autorizar G3, descargar datos de mercado, implementar el recolector, construir el backtester, evaluar estrategias, conectar endpoints de trading ni almacenar secretos.

## Próximo acto humano

El usuario debe resolver O-06/O-07/O-08/O-10/O-11/O-12/O-13/O-14 y firmar una ratificación externa. Después, en actos separados, podrá crear una copia frozen versionada y decidir si autoriza G3. Ninguno de esos actos se presume.
