# Checklist de revisión pre-commit

**Estado:** ACTIVE_CANONICAL
**Canónico para:** auditoría previa a commit de documentación o código futuro
**Autoridad:** AGENTS, contratos y TEST_STRATEGY
**Última revisión:** 2026-07-14
**Sustituye:** checklists dispersos de auditorías históricas
**No contiene:** aprobación científica, autorización de gate ni merge

## Diff y alcance

- [ ] Rama/HEAD/árbol conocidos; cambios no relacionados preservados.
- [ ] Diff corresponde al objetivo y no modifica decisiones humanas sin ADR.
- [ ] `git diff --check` limpio; nombres/rutas canónicos.

## Gates y ciencia

- [ ] G2/G3 y `next_allowed_gate` coherentes.
- [ ] D-20/D-21/D-22 coinciden con `g1-ratified`.
- [ ] O-xx siguen abiertas salvo ratificación humana documentada.
- [ ] Sin resultados/alpha/selección o parámetros inventados.

## Seguridad y repositorio

- [ ] Sin secretos, API keys, endpoints live, adapters de órdenes ni trading.
- [ ] Sin binarios privados staged; solo excepciones históricas permitidas.
- [ ] Sin respaldos `_*/`, archivos local-only o manifest frozen prematuro.

## Documentación

- [ ] Una autoridad por tema; metadata/manifest/enlaces actualizados.
- [ ] Activos no usan archivo como autoridad; archivados tienen banner.
- [ ] Requisitos apuntan a decisiones, evidencia y pruebas.
- [ ] AGENTS/CLAUDE/README siguen breves y sin teoría duplicada.

## Pruebas

- [ ] `py_compile`, unittest, modo repo y local-full ejecutados.
- [ ] Warnings explicados; failures no degradados.
- [ ] Estado final y staged name-status revisados.

## Salida

Reportar archivos, pruebas exactas, warnings, gates, binarios/secretos y árbol. Este checklist no hace push, merge ni autorización.
