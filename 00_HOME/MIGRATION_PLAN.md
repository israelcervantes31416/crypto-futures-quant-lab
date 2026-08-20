# Plan de reorganización y LLM Wiki

> **DOCUMENTO HISTÓRICO — 2026-07-28**
>
> Es un registro de la etapa de diagnóstico y migración del workspace, no el
> estado actual. La bóveda ya no está en OneDrive y su raíz ya no se llama
> `Trading/`: hoy es la raíz del repositorio
> `crypto-futures-quant-lab`. Para el estado vigente usar
> [`docs/CURRENT_STATE.md`](../docs/CURRENT_STATE.md) y
> [`00_HOME/CURRENT_STATE.md`](CURRENT_STATE.md); para la configuración real de
> Obsidian, [`00_HOME/OBSIDIAN_GUIDE.md`](OBSIDIAN_GUIDE.md).
> Se conserva sin alterar su contenido por trazabilidad.

**Modo:** `PLAN_ONLY`
**Estado:** `PROPOSED`
**Recomendación:** reorganización física mínima
**Veredicto:** `NEEDS_HUMAN_DECISIONS`

## Resumen ejecutivo

El workspace ya es un repositorio canónico consolidado, no un conjunto
desordenado de repositorios. Su código, tests, configs, schemas, documentación
y evidencia están enlazados por cientos de referencias y por una historia Git
reciente. Reorganizar físicamente esos árboles produciría mucho riesgo y poco
beneficio.

La opción recomendada es **añadir una capa de navegación y conocimiento
derivado sin mover ninguna ruta existente**. La futura LLM Wiki debe enlazar al
canon y a las fuentes en sus ubicaciones actuales. El canon no se duplica ni
se reescribe dentro de la wiki.

No se ejecutó ninguna parte de este plan.

## Problemas actuales

1. La raíz mezcla código, documentación, bibliografía y configuración; esto
   genera ruido en Obsidian.
2. El router canónico está bien definido en `docs/`, pero no existe una capa
   separada para síntesis persistente, preguntas y conocimiento derivado.
3. `.obsidian/` está sin rastrear y deja dirty el working tree.
4. Hay caches regenerables dentro de muchos paquetes.
5. Existe una nota Markdown ignorada en la raíz sin procedencia clasificada.
6. Hay rutas absolutas históricas y operativas a datos/worktrees externos.
7. La taxonomía propuesta `00_HOME/01_KNOWLEDGE/...` entra en tensión con
   `docs/START_HERE.md`, que hoy es la única entrada canónica.

## Objetivos

- mejorar navegación humana y recuperación selectiva por Codex/Claude;
- separar fuente, canon, decisión y conocimiento derivado;
- mantener estables imports, scripts, configs, manifests y evidencia;
- no mezclar campañas, datasets, splits o estados económicos;
- preservar OneDrive, Git, Obsidian y rollback;
- hacer que ingest/query/lint de la wiki sean trazables;
- no convertir síntesis LLM en autoridad.

## No objetivos

- no reorganizar por estética;
- no mover el repositorio bajo `02_PROJECTS/`;
- no reactivar investigación económica;
- no abrir o resumir gates/splits sellados;
- no ingerir bibliografía en lote;
- no consolidar duplicados semánticos;
- no alterar canon, freezes, manifests o resultados.

## Alternativa 1 — reorganización física mínima

### Alcance

- conservar todas las rutas actuales;
- añadir `00_HOME/` como portal/planificación;
- añadir `01_KNOWLEDGE/` como wiki derivada;
- crear `90_ARCHIVE/` y `99_QUARANTINE/` sólo cuando exista un caso aprobado;
- configurar Obsidian manualmente para filtrar la capa de conocimiento;
- borrar caches sólo en una tarea separada y aprobada;
- no mover código, configs, docs, bibliografía, artifacts ni tests.

### Evaluación

| Criterio | Resultado |
|---|---|
| Riesgo | LOW–MEDIUM |
| Beneficio | Alto para navegación y contexto |
| Esfuerzo | Bajo/moderado |
| Rutas afectadas | Sólo nuevas rutas y, si se aprueba, routers/config |
| Compatibilidad | Alta |
| Rollback | Borrar/revertir sólo archivos nuevos |
| Impacto Git | Pequeño y auditable |
| Impacto Obsidian | Positivo mediante filtros |
| Impacto Codex/Claude | Positivo si se mantiene un router conciso |

### Limitación

La autoridad de inicio debe decidirse antes de cambiar `AGENTS.md`. Hasta
entonces, `docs/START_HERE.md` continúa siendo la única entrada canónica y
`00_HOME/START_HERE.md` sólo puede ser un portal derivado.

## Alternativa 2 — reorganización física amplia

### Alcance conceptual

- mover bibliografía bajo `05_REFERENCES/`;
- mover artefactos bajo `04_ARTIFACTS/`;
- mover packages/configs/tests bajo una jerarquía de proyecto;
- mover o renombrar campañas para nombres normalizados;
- trasladar documentación a una jerarquía nueva.

### Evaluación

| Criterio | Resultado |
|---|---|
| Riesgo | HIGH / BLOCKED |
| Beneficio | Principalmente cosmético; navegación puede resolverse con índices |
| Esfuerzo | Muy alto |
| Rutas afectadas | Cientos de imports, tests, schemas, manifests y docs |
| Compatibilidad | Baja sin capa temporal compleja |
| Rollback | Difícil por mezcla tracked/local-only y OneDrive |
| Impacto Git | Renames masivos; revisión y blame ruidosos |
| Impacto Obsidian | Árbol más limpio, pero enlaces podrían romperse |
| Impacto Codex/Claude | Coste inicial alto y riesgo de contexto obsoleto |

### Bloqueos concretos

- `artifacts/`, `configs/`, `schemas/`, `tests/`, `runtime/` y los packages
  tienen entre decenas y cientos de referencias.
- La bibliografía ocupa ~232 MiB y contiene material local-only con políticas
  de redistribución.
- Los packages forman dos grafos de dependencias preservados.
- Los gates y freezes dependen de rutas históricas estables.
- Mover la raíz o envolverla bajo `02_PROJECTS/` violaría el límite Git.
- Las rutas absolutas externas requieren una decisión de portabilidad distinta
  de una reorganización de la bóveda.

## Alternativa recomendada

Se recomienda la **Alternativa 1**. Produce la funcionalidad central del patrón
LLM Wiki —conocimiento persistente, interlinks, ingest/query/lint e índice— sin
arriesgar el proyecto científico. La organización lógica sustituye a la
organización física donde mover no aporta un beneficio verificable.

## Estructura futura propuesta

```text
Trading/
├── 00_HOME/
│   ├── START_HERE.md              # portal derivado hasta decisión de autoridad
│   ├── WORKSPACE_MAP.md
│   └── CURRENT_STATE.md           # vista/enlace, no copia del canon
├── 01_KNOWLEDGE/
│   ├── INDEX.md
│   ├── LOG.md
│   ├── 00_inbox/
│   ├── 10_sources/
│   │   ├── SOURCE_REGISTRY.md
│   │   └── attachments/
│   ├── 20_wiki/
│   │   ├── authority/
│   │   ├── campaigns/
│   │   ├── architecture/
│   │   ├── strategies/
│   │   ├── execution/
│   │   ├── risk/
│   │   ├── accounting/
│   │   ├── datasets/
│   │   ├── failures/
│   │   └── concepts/
│   ├── 30_decisions/
│   ├── 40_research/
│   ├── 50_templates/
│   └── 90_logs/
├── 90_ARCHIVE/                    # crear sólo con una operación aprobada
├── 99_QUARANTINE/                 # crear sólo con una operación aprobada
├── [todas las rutas actuales sin cambios]
├── AGENTS.md
├── CLAUDE.md
└── .obsidian/
```

No se propone crear `02_PROJECTS/`, `03_DATA/`, `04_ARTIFACTS/` o
`05_REFERENCES/` en la primera foundation porque quedarían vacíos o
duplicarían la organización existente.

## Diseño de la LLM Wiki

### Capa 1 — fuentes

Las fuentes permanecen inmutables en sus rutas actuales. El registro sólo
almacena:

- `source_id`;
- ruta relativa o referencia de manifest;
- campaña/dataset cuando proceda;
- procedencia y autoridad;
- hash/manifiesto existente;
- licencia/condición de acceso;
- fecha de ingestión;
- estado de verificación.

Los PDFs, datos grandes y evidencia sellada se registran, no se copian ni
abren por defecto.

### Capa 2 — wiki derivada

`01_KNOWLEDGE/20_wiki/` contiene páginas revisables que:

- enlazan a fuentes y canon;
- separan HECHO, DECISIÓN, INFERENCIA, SUPUESTO, LIMITACIÓN y PENDIENTE;
- no sustituyen `docs/CURRENT_STATE.md`;
- registran contradicciones sin resolverlas arbitrariamente;
- preservan estados `PASS`, `NO_PASS`, `INCONCLUSIVE`, `SUPERSEDED`,
  `ARCHIVED` y `UNVERIFIED`;
- jamás describen alpha o rentabilidad sin evidencia canónica.

### Capa 3 — esquema

El esquema futuro reside en `AGENTS.md`, `CLAUDE.md`, convenciones y
templates. Debe definir:

- `ingest`: registrar fuente, hacer lectura dirigida autorizada, crear/actualizar
  páginas, actualizar `INDEX.md`, añadir una entrada append-only a `LOG.md` y
  ejecutar lint seguro;
- `query`: leer primero índices, recuperar páginas mínimas, citar fuente/canon
  y ofrecer guardar sólo síntesis valiosas;
- `lint`: enlaces rotos, huérfanos, IDs duplicados, estados inválidos,
  contradicciones, fuentes inexistentes y frontmatter incompleto.

## Foundation mínima a crear después de aprobación

- `00_HOME/START_HERE.md`
- `00_HOME/WORKSPACE_MAP.md`
- `00_HOME/CURRENT_STATE.md`
- `01_KNOWLEDGE/INDEX.md`
- `01_KNOWLEDGE/LOG.md`
- `01_KNOWLEDGE/10_sources/SOURCE_REGISTRY.md`
- `01_KNOWLEDGE/20_wiki/authority/AUTHORITY_HIERARCHY.md`
- `01_KNOWLEDGE/20_wiki/authority/CURRENT_PROJECT_STATE.md`
- `01_KNOWLEDGE/20_wiki/campaigns/CAMPAIGN_INDEX.md`
- `01_KNOWLEDGE/20_wiki/campaigns/NO_PASS_REGISTRY.md`
- `01_KNOWLEDGE/20_wiki/architecture/SYSTEM_MAP.md`
- `01_KNOWLEDGE/20_wiki/datasets/DATASET_INDEX.md`
- `01_KNOWLEDGE/20_wiki/failures/FAILURE_REGISTRY.md`
- `01_KNOWLEDGE/30_decisions/DECISION_LOG.md`
- `01_KNOWLEDGE/40_research/RESEARCH_INDEX.md`
- siete templates bajo `01_KNOWLEDGE/50_templates/`

La foundation sólo debe contener hechos de alto nivel verificados y enlaces.
No debe poblar toda la historia.

## Frontmatter propuesto

```yaml
---
id:
type:
status: DRAFT
authority: derived
created:
updated:
sources: []
related: []
tags: []
aliases: []
---
```

Estados: `ACTIVE`, `PASS`, `NO_PASS`, `INCONCLUSIVE`, `SUPERSEDED`,
`PROPOSED`, `DRAFT`, `UNVERIFIED`, `ARCHIVED`.

Tipos: `authority`, `campaign`, `strategy`, `component`, `decision`,
`hypothesis`, `dataset`, `source`, `incident`, `failure`, `concept`,
`research`.

Los templates `SOURCE`, `CAMPAIGN`, `DECISION`, `HYPOTHESIS`, `DATASET`,
`INCIDENT` y `CONCEPT` deben exigir ID, estado, autoridad, fuentes, fecha,
relaciones, afirmaciones verificadas, contradicciones y consecuencia.

## Jerarquía de autoridad

La wiki debe documentar esta precedencia práctica:

1. artefactos reproducibles, código y tests como evidencia técnica;
2. documentos canónicos aprobados como autoridad operativa/científica;
3. decisiones humanas registradas;
4. wiki derivada;
5. fuentes externas;
6. conversaciones, propuestas y borradores.

El código no puede rehabilitar un resultado económico rechazado ni anular un
freeze. Ante contradicción, se conserva la fuente, se abre un conflicto y se
solicita decisión humana.

## Cambios mínimos propuestos para `AGENTS.md` y `CLAUDE.md`

No se modifican durante `PLAN_ONLY`.

Fase futura sugerida:

1. conservar todas las prohibiciones actuales;
2. mantener `docs/START_HERE.md` como primera lectura hasta que se apruebe un
   cambio de autoridad;
3. añadir después un enlace a `01_KNOWLEDGE/INDEX.md` sólo para tareas de wiki;
4. indicar que no se recorre toda la bóveda ni se leen datasets grandes;
5. distinguir fuente/canon/decisión/wiki;
6. impedir completar hechos internos con web;
7. exigir actualización de `INDEX.md` y `LOG.md` tras ingest;
8. exigir lint de enlaces/contradicciones;
9. impedir promover wiki derivada a canon sin aprobación;
10. preservar `docs/AGENTS.md` y `docs/CLAUDE.md` como reglas locales.

Cambiar la primera lectura a `00_HOME/START_HERE.md` exige actualizar
`docs/CANONICAL_DOCS.json`, routers, pruebas documentales y autoridad. Se
clasifica como decisión humana, no como cambio automático.

## Carpetas que deben conservarse donde están

- todos los packages `b*/` y `g*/`;
- `configs/`, `schemas/`, `scripts/`, `runtime/`, `tests/`, `tools/`;
- `docs/`, especialmente `docs/gates/` y `docs/archive/`;
- `artifacts/`;
- `bibliografia/`;
- `.agents/`, `.claude/`, `.githooks/`;
- `.git/`;
- `secrets/` sin inspección ni movimiento.

## Carpetas que podrían moverse o renombrarse

En la recomendación actual: **ninguna**.

En la alternativa amplia, `bibliografia/` y `artifacts/` podrían evaluarse,
pero quedan `DEFERRED/BLOCKED` hasta completar referencias, licencias,
manifests y rollback. Los packages no deben renombrarse por estética.

## Archivo, quarantine y borrado propuestos

- **ARCHIVE_PROPOSED:** ninguno; `docs/archive/` ya cumple la función.
- **QUARANTINE_PROPOSED:** la nota ignorada de la raíz sólo si una revisión
  humana confirma que no pertenece a bibliografía ni canon.
- **DELETE_PROPOSED:** sólo `**/__pycache__/` en una tarea separada.
- **DELETE_BLOCKED:** todos los duplicados exactos rastreados, porque tienen
  funciones distintas o son mirrors deliberados.

## Orden de ejecución futuro

1. resolver decisiones humanas y limpiar el working tree;
2. crear rama corta desde el HEAD aprobado;
3. registrar snapshot de Git y manifest de local-only;
4. crear foundation vacía/minimalista;
5. crear registros e índices con hechos canónicos de alto nivel;
6. añadir templates y workflows;
7. actualizar routers sólo después de decidir autoridad;
8. aplicar configuración Obsidian manual aprobada;
9. ejecutar validación focal;
10. auditar diff, commit por clase y abrir PR.

No se autoriza ningún movimiento físico en esta primera ejecución futura. Una
segunda aprobación específica sería necesaria para movimientos.

## Validación propuesta después de una migración

Orden:

1. validar frontmatter, IDs, estados, enlaces y fuentes de la wiki;
2. verificar cada fila ejecutada del mapa de rutas;
3. buscar referencias a rutas antiguas en archivos textuales seguros;
4. validar Markdown links, Wikilinks, JSON/YAML/TOML/INI y scripts;
5. smoke imports sólo si no tienen efectos secundarios;
6. pruebas documentales/focales;
7. suite completa únicamente si cambia una superficie transversal y el
   comando documentado no abre datos sellados ni operaciones live;
8. `git diff --check`, `git status --short`, `git diff --stat` y
   `git diff --name-status`;
9. comprobar ausencia de secretos, datasets duplicados, junctions, bóvedas
   anidadas y enlaces rotos.

Validador local futuro:

- enlaces rotos;
- páginas huérfanas;
- IDs duplicados;
- estados/tipos inválidos;
- fuentes inexistentes;
- páginas sin frontmatter obligatorio;
- conflictos de autoridad no resueltos.

## Criterios de aceptación

- cero cambios en resultados, freezes, manifests o datos;
- cero rutas rotas;
- una sola bóveda y un solo repositorio;
- wiki claramente marcada `derived`;
- fuentes registradas sin copiar material privado;
- `INDEX.md` y `LOG.md` coherentes;
- Obsidian muestra la capa de conocimiento sin indexar masa técnica;
- tests focales y checks documentales aplicables pasan;
- rollback probado en una copia o mediante dry run;
- PR revisable y sin cambios no relacionados.

## Criterios de rollback

Abortar y revertir si:

- cambia un hash/manifest congelado;
- aparece un secreto o dataset nuevo en Git;
- se rompe un import, script operativo o enlace canónico;
- se abre un split sellado;
- OneDrive genera conflictos o archivos duplicados;
- la wiki contradice el canon sin marcar el conflicto;
- el diff incluye una ruta no autorizada;
- el working tree mezcla cambios del usuario.

## Decisiones humanas necesarias

1. ¿Se mantiene `docs/START_HERE.md` como autoridad o se migra a
   `00_HOME/START_HERE.md`?
2. ¿Qué archivos de `.obsidian/` se versionan, ignoran o conservan localmente?
3. ¿Se desactiva Obsidian Sync para evitar doble sincronización con OneDrive?
4. ¿La nota ignorada de la raíz es fuente aceptada, inbox o quarantine?
5. ¿Se aprueba borrar caches regenerables?
6. ¿Se aprueba únicamente la foundation mínima o también algún movimiento
   físico en una fase posterior?
7. ¿La wiki se revisa manualmente en cada ingest o se permite ingest batch?

Hasta resolverlas, no debe ejecutarse la migración.
