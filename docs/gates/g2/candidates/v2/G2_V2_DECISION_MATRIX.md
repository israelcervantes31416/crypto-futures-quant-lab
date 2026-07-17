# Matriz de decisiones de la candidata v2

**Estado:** CANDIDATE_DECISION_MATRIX
**Canónico para:** separación entre decisiones autorizadas, candidatas y futuras
**Autoridad:** acto USER de transición 2026-07-16
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** resolución humana del shortfall

| Elemento | Estado | Autoridad/acción |
|---|---|---|
| Cierre v1 no ejecutable, N=1 intacto | AUTORIZADO | acto USER 2026-07-16 |
| Fee fija 0.0005 taker por lado | AUTORIZADO | acto USER 2026-07-16 |
| Cantidades/nocionales continuos | AUTORIZADO | acto USER 2026-07-16 |
| Diferir specs exactas a G7 | AUTORIZADO | acto USER 2026-07-16 |
| Base 0.0003, adverse 0.0006, stress 0.0012 | CANDIDATE_PENDING_HUMAN_RATIFICATION | pregunta en ratification packet |
| Freeze v2 | BLOQUEADO | posterior a ratificación explícita |
| Auditoría independiente v2 | BLOQUEADO | sesión/modelo separado posterior al freeze |
| Selection trial v2 | BLOQUEADO | exige ratificación+freeze+hash+auditoría+validación |
| Validation/test/G6/testnet/live | BLOQUEADO | actos de gate futuros separados |

No se reabre ni modifica D-20…D-33. La decisión humana pendiente está acotada
al conjunto exacto de shortfall y a permitir preparar el freeze posterior; no
autoriza trial.
