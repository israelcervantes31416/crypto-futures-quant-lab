# Autorización humana de transición G5 v1→v2

**Estado:** HUMAN_TRANSITION_AUTHORIZATION_RECORD
**Canónico para:** alcance autorizado del cierre de ejecutabilidad v1 y creación de candidata v2
**Autoridad:** USER, mandato explícito de 2026-07-16
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** ratificación ni freeze v2; autorización de trial, G6, testnet o live

El USER autorizó cerrar la preinscripción v1 como científicamente no
ejecutable con evidencia oficial disponible, preservando sus bytes, su hash y
su presupuesto N=1; y crear una v2 candidata que conserve la estrategia y
cambie únicamente el tratamiento de fee, shortfall y specs históricas según el
mandato.

La autorización fija `fee_rate_per_side=0.0005` y cantidades/nocionales
continuos para investigación; no autoriza reconstrucción histórica de specs.
Los valores exactos de shortfall quedan expresamente fuera del acto: Codex
puede proponerlos e implementarlos como candidatos, pero solo un acto humano
posterior puede ratificarlos. También se requiere freeze futuro y auditoría
independiente separada antes de cualquier trial.

Permanecen bloqueados: reserva/ejecución del `selection_trial`, validation,
test final, G6, testnet, live y dinero real. Este registro no modifica D-20…D-33
ni el frozen G2 v1.
