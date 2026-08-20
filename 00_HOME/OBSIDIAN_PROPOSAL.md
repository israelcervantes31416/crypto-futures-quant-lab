# Propuesta de Obsidian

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

**Estado:** `PLAN_ONLY`; `.obsidian/` no fue modificado
**Bóveda:** `Trading/` debe seguir siendo la única bóveda

## Configuración actual detectada

| Archivo | Observación |
|---|---|
| `.obsidian/app.json` | `{}`; no hay preferencias explícitas persistidas. |
| `.obsidian/appearance.json` | `{}`. |
| `.obsidian/core-plugins.json` | Plugins core configurados; no hay plugins comunitarios observados. |
| `.obsidian/graph.json` | Sin filtro; muestra huérfanos; no muestra attachments. |
| `.obsidian/workspace.json` | Estado local de interfaz; graph abierto; ningún archivo reciente. |

Plugins core solicitados y actualmente activos:

- File explorer;
- Search;
- Backlinks;
- Outgoing links;
- Graph view;
- Templates;
- Properties view;
- File recovery.

También están activos, entre otros, Sync, Daily notes, Canvas, Bases,
Bookmarks y Page preview. No se observó directorio `plugins/` ni
`community-plugins.json`; esto no permite demostrar por sí solo que el modo
restringido esté activo.

## Riesgo principal

La bóveda reside en OneDrive y el plugin core Sync está activo. Usar dos
mecanismos de sincronización sobre los mismos archivos puede aumentar
conflictos, duplicados y churn de `workspace.json`. Se recomienda una decisión
humana explícita sobre cuál es la capa primaria de sincronización. No se
modificó Sync.

## Configuración propuesta

Aplicar manualmente desde la UI después de aprobar la foundation:

| Ajuste | Valor propuesto |
|---|---|
| Ubicación de notas nuevas | `01_KNOWLEDGE/00_inbox` |
| Carpeta de templates | `01_KNOWLEDGE/50_templates` |
| Carpeta de adjuntos | `01_KNOWLEDGE/10_sources/attachments` |
| Actualizar enlaces internos al renombrar | Activado |
| Eliminación | Papelera del sistema o `.trash`, según decisión del usuario |
| Modo restringido | Mantener activado |
| Bóvedas anidadas | Ninguna |
| Formato de enlaces | Relativos y portables; no convertir todo en lote |

No se proponen claves JSON internas porque `app.json` no revela su esquema
actual. Los ajustes deben hacerse en Obsidian y después revisarse como diff.

## Exclusiones propuestas

### Excluir de indexación/búsqueda cuando la UI lo permita

- `.git/`
- `.agents/`
- `.claude/`
- `.githooks/`
- `**/__pycache__/`
- `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`
- `.venv/`, `venv/`, `node_modules/`
- `bibliografia/open_access/`
- `bibliografia/official_documents/`
- `bibliografia/user_provided/`
- `*.parquet`, `*.feather`, `*.h5`, `*.hdf5`
- `*.db`, `*.sqlite*`
- `*.zip`, modelos y binarios
- `outputs/`, `results/`, `models/`, `cache/`, `.cache/`
- temporales, backups y carpetas generadas

No excluir:

- `01_KNOWLEDGE/`;
- Markdown canónico en `docs/`;
- manifests/hashes;
- documentación relevante;
- índices y registros de fuentes.

### Excluir sólo de la vista gráfica de conocimiento

- todo lo que no esté bajo `01_KNOWLEDGE/`;
- `01_KNOWLEDGE/10_sources/attachments/`;
- `01_KNOWLEDGE/90_logs/` si genera ruido.

La búsqueda técnica global puede seguir disponible mediante Search; el grafo
principal debe representar conocimiento, no los 1,187 archivos del repo.

## Filtros guardables propuestos

Usar la sintaxis de búsqueda que exponga la versión instalada y validar cada
consulta manualmente:

- sólo wiki: `path:"01_KNOWLEDGE"`
- campañas: `path:"01_KNOWLEDGE/20_wiki/campaigns"`
- arquitectura: `path:"01_KNOWLEDGE/20_wiki/architecture"`
- datasets: `path:"01_KNOWLEDGE/20_wiki/datasets"`
- decisiones: `path:"01_KNOWLEDGE/30_decisions"`
- estrategias `NO_PASS`: combinar path con propiedad/estado una vez creado el
  frontmatter;
- huérfanos: usar Graph view con `showOrphans` o lint local, restringido a la
  wiki.

No se inventa una sintaxis de Properties/Dataview ni se recomienda instalar
Dataview en esta fase.

## Estrategia de enlaces

1. Preferir enlaces Markdown relativos o Wikilinks portables dentro de la wiki.
2. Enlazar al canon existente; no copiar su contenido.
3. No convertir automáticamente todos los enlaces actuales.
4. Mantener aliases en frontmatter para nombres humanos de campañas sin
   renombrar directorios físicos.
5. Tras cada ingest, validar:
   - links salientes;
   - backlinks;
   - páginas huérfanas;
   - fuentes inexistentes;
   - conflictos de autoridad.

## Estrategia de grafo

El grafo útil debe partir de `01_KNOWLEDGE/INDEX.md` y mostrar:

- autoridad;
- campañas;
- arquitectura;
- datasets;
- decisiones;
- fallos;
- conceptos.

Se recomiendan grupos de color por `type` o por path sólo después de que la
foundation exista. El graph actual no tiene filtros ni grupos de color y
muestra huérfanos; no se cambió.

## Plugins core

Mantener activos:

- File explorer;
- Search;
- Backlinks;
- Outgoing links;
- Graph view;
- Templates;
- Properties view;
- File recovery.

Revisar:

- **Sync:** decidir si se desactiva para evitar doble sync con OneDrive.
- **Daily notes:** puede crear notas fuera del inbox si no se configura.
- **Bases/Canvas:** no son necesarios para la foundation, pero no requieren
  desactivación automática.

## Plugins comunitarios

No instalar plugins comunitarios durante foundation. Mantener modo
restringido. Dataview, linters externos o plugins de importación sólo se
evaluarían después, con revisión de seguridad y una necesidad demostrada.

## Política Git propuesta para `.obsidian/`

Decisión pendiente. Opción recomendada:

- considerar versionables sólo ajustes estables y portables, por ejemplo
  `core-plugins.json` y filtros de grafo una vez revisados;
- mantener `workspace.json` local/ignored por contener layout efímero;
- evaluar `app.json`/`appearance.json` después de que contengan ajustes
  estables;
- no versionar caches, plugins comunitarios ni credenciales de Sync.

No añadir una regla `.gitignore` ni hacer stage antes de que el usuario elija.

## Riesgos de OneDrive

- renames masivos pueden crear copias conflictivas;
- archivos parcialmente hidratados pueden retrasar operaciones;
- Obsidian y OneDrive pueden escribir simultáneamente;
- `workspace.json` cambia con frecuencia;
- combinar Obsidian Sync y OneDrive puede duplicar conflictos.

Mitigación:

1. cerrar Obsidian antes de migrar;
2. esperar estado OneDrive estable;
3. foundation sin movimientos;
4. cambios por lotes pequeños;
5. snapshot de `.obsidian/`;
6. verificar en Obsidian antes de commit.

## Comprobaciones posteriores

- la raíz `Trading/` sigue siendo la única bóveda;
- no existe `.obsidian/` anidado;
- new notes, templates y attachments apuntan a las rutas aprobadas;
- renames actualizan links;
- eliminación va a papelera;
- Search encuentra canon e índices;
- Graph view muestra sólo conocimiento cuando se aplica el filtro;
- File recovery permanece activo;
- modo restringido confirmado manualmente;
- no hay plugins comunitarios;
- no hay conflicto OneDrive/Sync;
- `git status --short` contiene sólo cambios esperados.
