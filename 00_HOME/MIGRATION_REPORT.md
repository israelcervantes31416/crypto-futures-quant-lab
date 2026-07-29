---
id: migration-report
type: log
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-07-28
sources: []
related: ["00_HOME/MIGRATION_PLAN.md", "01_KNOWLEDGE/LOG.md"]
tags: ["migration", "review"]
aliases: ["Migration Report"]
---

# Reporte de migración mínima

## 1. Resumen ejecutivo

Se implementó la foundation mínima y aditiva: portal bajo `00_HOME/`, wiki
derivada bajo `01_KNOWLEDGE/`, routing conciso para agentes, reglas Git para
configuración local y un validador read-only. No se reorganizó ninguna ruta
operativa o canónica.

## 2. Rama creada

`tooling/obsidian-knowledge-foundation`

## 3. Commit base

`868f20848f124e26c740b1cdad17ccf04191f129`

## 4. Archivos creados

- Portal: `00_HOME/START_HERE.md`, `WORKSPACE_MAP.md`, `CURRENT_STATE.md`,
  `OBSIDIAN_GUIDE.md`, `MIGRATION_REPORT.md`.
- Wiki: 30 archivos Markdown bajo `01_KNOWLEDGE/`, exactamente los solicitados
  en la estructura mínima.
- Herramienta: `scripts/validate_knowledge.py`.

Los siete documentos `PLAN_ONLY` se conservaron.

## 5. Archivos modificados

- `.gitignore`
- `AGENTS.md`
- `CLAUDE.md`

No se modificó ningún archivo bajo `docs/`, `configs/`, `schemas/`, `tests/`,
`runtime/`, `artifacts/`, `bibliografia/` o packages `b*/g*`.

## 6. Carpetas creadas

Se crearon 20 directorios contando `01_KNOWLEDGE/` y sus 19 subdirectorios
solicitados. No se crearon `90_ARCHIVE/`, `99_QUARANTINE/` ni una bóveda
`.obsidian` anidada.

## 7. Cachés eliminadas

- 22 directorios `__pycache__`.
- 339 archivos regenerables.
- 6,675,667 bytes.
- 0 archivos rastreados por Git.
- No existía `.pytest_cache/`.

Justificación: caches regenerables y expresamente autorizadas, resueltas
dentro de `Trading/`.

## 8. Nota raíz y Canvas

- `Sin título.canvas`: JSON válido de 2 bytes, sin nodos ni conexiones;
  eliminado definitivamente por autorización humana específica.
- `mejores_indicadores_fusiones_traders_bots_2026.md`: no es el patrón LLM
  Wiki de Karpathy; permanece intacto en la raíz y su disposición queda
  `DEFERRED`.

## 9. Fuentes internas usadas para poblar la wiki

Exactamente ocho:

1. `docs/START_HERE.md`
2. `docs/DOCS_INDEX.md`
3. `docs/CURRENT_STATE.md`
4. `docs/engineering/PRESERVED_CAPABILITIES.md`
5. `docs/consolidation/ACTIVE_CODE_SURFACE.json`
6. `docs/engineering/REJECTED_ECONOMIC_COMPONENTS.md`
7. `bibliografia/README.md`
8. `bibliografia/sources_manifest.csv`

Los archivos de gobierno `AGENTS.md` y `docs/workflows/CHANGE_PROTOCOL.md` se
consultaron para controlar el cambio, no para poblar hechos de la wiki.

## 10. Páginas pobladas

- autoridad y estado;
- campañas y registro `NO_PASS`;
- arquitectura;
- estrategias, ejecución, riesgo y contabilidad;
- datasets sin abrir datos;
- fallos y conceptos;
- decisiones y conflictos;
- investigación;
- fuentes, templates e inbox.

## 11. Hechos no verificables

- campos concretos de datasets no presentes en las fuentes seleccionadas;
- estado externo de datos, bundles y worktrees;
- modo restringido efectivo de Obsidian;
- causa detallada de los `NO_PASS` B22/B24 en las fuentes seleccionadas.

Se marcaron `UNVERIFIED` o se omitieron; no se infirieron.

## 12. Conflictos abiertos

`CONFLICT-BIB-001`:

- README bibliográfico: 18 entradas;
- manifest CSV: 27 filas lógicas;
- estado: `OPEN`;
- no se modificó bibliografía.

## 13. Cambios en `AGENTS.md`

Se añadió `Knowledge routing`: mantiene `docs/START_HERE.md` como canon,
enruta tareas pertinentes por `01_KNOWLEDGE/INDEX.md` y prohíbe promover o
completar hechos derivados sin autoridad.

## 14. Cambios en `CLAUDE.md`

Se añadió una sección equivalente y concisa de `Knowledge routing`, sin
reemplazar el contenido existente.

## 15. Cambios en `.gitignore`

Se añadieron:

```gitignore
.obsidian/
.trash/
**/__pycache__/
```

`.pytest_cache/` ya existía y se conservó.

## 16. `.obsidian`

Codex no escribió ningún archivo de `.obsidian/`. Cuatro archivos conservaron
su tamaño y SHA-256 iniciales. Durante la ejecución,
`.obsidian/workspace.json` cambió concurrentemente de 5,046 a 6,442 bytes y de
SHA-256 `B3A878FD…` a `82C580A3…`, probablemente por Obsidian abierto. Se
conservó ese estado local del usuario sin revertirlo. La carpeta queda ignorada
por Git y fuera del diff.

## 17. Rutas operativas

No se movieron ni renombraron packages, `docs/`, `configs/`, `schemas/`,
`tests/`, `scripts/`, `runtime/`, `artifacts/`, `bibliografia/`, `secrets/`,
datasets o evidencia.

## 18. Datos sellados

No se abrieron VALIDATION, TEST, OOS, datasets, artifacts masivos, gates o
secrets.

## 19. Límite de acceso

No se inspeccionaron rutas del proyecto fuera de `Trading/`. Sólo se leyeron
los attachments explícitamente aportados por el usuario como mandatos de la
tarea.

## 20. `validate_knowledge.py`

PASS:

```text
Knowledge validation passed.
Validated 35 derived Markdown pages.
```

## 21. `git diff --check`

PASS, sin salida.

## 22. `git status --short`

```text
 M .gitignore
 M AGENTS.md
 M CLAUDE.md
?? 00_HOME/
?? 01_KNOWLEDGE/
?? scripts/validate_knowledge.py
```

`.obsidian/` ya no aparece porque está ignorado. No se hizo stage.

## 23. `git diff --stat` y `git diff --name-status`

El diff tracked muestra:

```text
.gitignore |  3 +++
AGENTS.md  | 15 +++++++++++++++
CLAUDE.md  | 15 +++++++++++++++
3 files changed, 33 insertions(+)
```

`git diff --name-status` contiene únicamente:

```text
M .gitignore
M AGENTS.md
M CLAUDE.md
```

Los archivos de la foundation permanecen untracked y por eso no aparecen en
`git diff --stat`.

## 24. Riesgos pendientes

- ajustes de Obsidian aún manuales;
- cambio concurrente local de `.obsidian/workspace.json`, fuera de Git;
- la fuente externa Karpathy no tiene copia estable dentro del workspace;
- la nota raíz permanece sin clasificación final;
- el conflicto bibliográfico continúa `OPEN`;
- la wiki requiere revisión humana antes de cualquier promoción.

## 25. Ajustes manuales pendientes en Obsidian

Aplicar [la guía](OBSIDIAN_GUIDE.md): rutas de notas/templates/adjuntos,
actualización automática de enlaces, papelera, modo restringido, filtro de
grafo y confirmación de OneDrive como único sync. No activar Obsidian Sync.

## 26. Veredicto

`READY_FOR_REVIEW`
