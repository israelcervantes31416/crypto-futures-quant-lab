# Paquete de decisión G6 — RESUELTO por acto USER 2026-07-16

> Resuelto: O-22…O-26 fueron ratificadas como D-36…D-40; ver
> [`ratifications/G6_RATIFICATION_2026-07-16.md`](ratifications/G6_RATIFICATION_2026-07-16.md).
> Este packet queda como linaje de las alternativas consideradas.

**Estado:** ACTIVE_DECISION_PACKET
**Canónico para:** decisiones humanas abiertas que G6 requiere antes de cualquier autorización
**Autoridad:** usuario; los agentes no resuelven estas filas
**Última revisión:** 2026-07-16
**Sustituye:** ninguno
**No contiene:** resultados ni recomendaciones vinculantes

## Ya resuelto por canon (sin acto nuevo)

- Propósito de G6: diagnósticos multiplicidad/sensibilidad + apertura única de
  test (ROADMAP §G6; D-28).
- Particiones y apertura única del test con timestamp/log: D-28.
- Estimando y clasificación: D-27 como única autoridad (D-35 lo formaliza).
- Costos/funding/riesgo/causalidad: D-31…D-35 congelados en v2.1.
- N=1 de G5: consumido; no reutilizable (cierre G5 2026-07-16).

## Decisiones abiertas que requieren ratificación USER

| ID | Pregunta | Propuesta candidata (no vigente) | Bloquea |
|---|---|---|---|
| O-22 | ¿Se ratifica el preregistro G6 (objetivo, fases, umbrales, estados)? | `G6_PREREGISTRATION_DRAFT.md` tal cual | freeze/auditoría G6 |
| O-23 | ¿Presupuesto experimental G6? | validation=1, test=1 (apertura única D-28), actos humanos separados por consumo | toda fase económica |
| O-24 | ¿Remediación de cobertura causal de mark antes de la Fase B? | decidir entre: aceptar cobertura actual y dejar que Fase A decida; o mandato separado para densificar `funding_settlement` en G3 (nueva adquisición point-in-time, sin tocar frozen) | Fase B si Fase A < 12 bloques |
| O-25 | ¿Umbral de apertura de test? | solo POSITIVE en validation habilita solicitar la apertura única | Fase C |
| O-26 | ¿Qué constituye cierre válido de G6 para efectos de G7? | cualquier cierre auditado (POSITIVE/NEGATIVE/INCONCLUSIVE/NON_EVALUABLE) + mandato humano nuevo para G7 | G7 |

## Reglas del packet

- Ninguna fila se resuelve por defecto ni por herencia.
- Ratificar O-22/O-23 permite freeze + auditoría independiente de G6; no abre
  validation ni test.
- La implementación del motor G6 solo procede tras ratificación y freeze; hoy
  no existe (`engine_implemented=false`).
- Testnet/live/dinero real permanecen fuera de alcance de todo este packet.
