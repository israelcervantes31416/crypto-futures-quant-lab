# Inventario estructural `PLAN_ONLY`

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

**Fecha de observación:** 2026-07-28 (America/Mexico_City)
**Raíz auditada:** `Trading/`
**Estado:** diagnóstico; no es canon ni autoriza una migración
**Veredicto asociado:** `NEEDS_HUMAN_DECISIONS`

## Alcance y método

Se inspeccionaron nombres, metadatos, archivos textuales pequeños y
manifiestos dirigidos. Se usaron comandos Git convencionales, `rg` sin seguir
enlaces y enumeración de metadatos. No se ejecutaron imports, notebooks,
pruebas, validadores, backtests, TRAIN, VALIDATION, TEST, OOS, shadow ni Demo.

Exclusiones deliberadas:

- no se abrió `secrets/`;
- no se abrió ningún split sellado ni contenido bajo `docs/gates/`;
- no se leyó el contenido de PDFs, binarios, datasets o libros aportados;
- no se recorrió `docs/archive/`;
- no se siguieron symlinks, junctions o accesos directos;
- no se accedió a las rutas externas mencionadas por el canon.

Los dos archivos adjuntos indicados expresamente por el usuario se leyeron
como entradas de la solicitud aunque sus rutas de attachment están fuera de
`Trading/`. Después de esa lectura, toda inspección operativa y toda creación
de archivos se limitó a `Trading/`.

Los tamaños son aproximados y proceden de metadatos del filesystem. La
búsqueda de referencias excluyó archivo histórico, gates, material privado,
secretos y cachés; sus conteos son por tanto límites inferiores.

## Resumen de la estructura real

`Trading/` es la raíz de un único repositorio Git y, a la vez, la única bóveda
de Obsidian. El repositorio contiene directamente código, configuración,
tests, documentación, schemas, evidencia sanitizada y bibliografía. Los datos
de mercado mutables y artefactos económicos locales están externalizados y no
hay mounts/junctions presentes.

- Archivos rastreados: **1,187**.
- Archivos no rastreados visibles: **5**, todos dentro de `.obsidian/`.
- Código Python rastreado: **535** archivos.
- Documentación Markdown rastreada: **313** archivos.
- JSON rastreado: **296** archivos.
- Directorios Git detectados: sólo `./.git`.
- Reparse points, symlinks, junctions o `.lnk` detectados: **0**.
- Bibliografía local: aproximadamente **232.16 MiB**; no se leyó su contenido.
- `docs/`: aproximadamente **5.12 MiB**, de los cuales `docs/gates/` representa
  aproximadamente **3.39 MiB** y no fue abierto.
- Cachés `__pycache__`: 22 directorios, 339 archivos, aproximadamente
  **6.36 MiB**.

## Elementos de primer nivel

| Ruta | Clasificación | Archivos / tamaño aprox. | Git | Estado y dependencias |
|---|---|---:|---|---|
| `.agents/` | ACTIVE_CONFIG | 4 / <0.01 MiB | tracked | Skills de gobierno; espejo deliberado con `.claude/skills/`. |
| `.claude/` | ACTIVE_CONFIG | 5 / <0.01 MiB | 4 tracked + local ignored | Skills y `settings.local.json`; preservar alcance local. |
| `.githooks/` | ACTIVE_CONFIG | 1 / <0.01 MiB | tracked | Protección `pre-push`; no mover. |
| `.obsidian/` | ACTIVE_CONFIG | 5 / 0.01 MiB | untracked | Bóveda activa; hace dirty el working tree; decisión Git pendiente. |
| `artifacts/` | EVIDENCE / ARTIFACT | 3 / <0.01 MiB | tracked | Evidencia G6 sanitizada preservada; 148 archivos textuales la mencionan en el escaneo seguro. |
| `b2data/` | ACTIVE_CODE preservado/inactivo | 16 / 0.61 MiB | tracked + cache ignored | Dependencia transversal; 91 referencias seguras. |
| `b34/` | ACTIVE_CODE preservado/inactivo | 10 / 0.16 MiB | tracked + cache ignored | Backtester histórico; 51 referencias seguras. |
| `b5/` | ACTIVE_CODE preservado/inactivo | 28 / 1.39 MiB | tracked + cache ignored | Estrategias históricas; 65 referencias seguras. |
| `b6paper/` | ACTIVE_CODE preservado/inactivo | 36 / 0.32 MiB | tracked + cache ignored | Paper runtime histórico; 14 referencias seguras. |
| `b8realtime/` | ACTIVE_CODE, dependencia inactiva | 46 / 0.30 MiB | tracked + cache ignored | Dependencia runtime; 26 referencias seguras. Demo/shadow bloqueados. |
| `b9alpha/` | ACTIVE_CODE, dependencia inactiva | 18 / 0.22 MiB | tracked + cache ignored | 15 referencias seguras. |
| `b10alpha/` | ACTIVE_CODE, dependencia inactiva | 20 / 0.18 MiB | tracked + cache ignored | 42 referencias seguras. |
| `b11alpha/` | ACTIVE_CODE, dependencia inactiva | 14 / 0.18 MiB | tracked + cache ignored | 18 referencias seguras. |
| `b12alpha/` | ACTIVE_CODE, dependencia inactiva | 18 / 0.22 MiB | tracked + cache ignored | 16 referencias seguras. |
| `b13bot/` | ACTIVE_CODE, dependencia inactiva | 38 / 0.61 MiB | tracked + cache ignored | Dependencia B21; 29 referencias seguras. |
| `b20bot/` | ACTIVE_CODE, dependencia inactiva | 23 / 0.30 MiB | tracked | Dependencia B21; 28 referencias seguras. |
| `b21_1bot/` | ACTIVE_CODE histórico/inactivo | 14 / 0.15 MiB | tracked | Preservación histórica; 12 referencias seguras. |
| `b21_2bot/` | ACTIVE_CODE, dependencia inactiva | 18 / 0.33 MiB | tracked | Dependencia B21.3; 13 referencias seguras. |
| `b21_3bot/` | ACTIVE_CODE, baseline técnica inactiva | 23 / 0.65 MiB | tracked | `CANONICAL_TECHNICAL_RUNTIME_BASELINE`; 45 referencias seguras. |
| `b22lab/` | ACTIVE_CODE histórico/inactivo | 11 / 0.10 MiB | tracked | Tooling `NO_PASS`; 10 referencias seguras. |
| `b24alpha/` | ACTIVE_CODE histórico/inactivo | 17 / 0.13 MiB | tracked | `B24_TRAIN_NO_PASS`; 12 referencias seguras. |
| `b25engine/` | ACTIVE_CODE, baseline estadística inactiva | 46 / 0.53 MiB | tracked + cache ignored | `B25_TRAIN_NO_PASS`; 22 referencias seguras. |
| `b26engine/` | ACTIVE_CODE / collector | 43 / 0.57 MiB | tracked + cache ignored | Sólo collector/durabilidad activos; economía `B26_TRAIN_NO_PASS`; 15 referencias seguras. |
| `bibliografia/` | BIBLIOGRAPHY / RESEARCH_SOURCE | 84 / 232.16 MiB | mixto | Metadatos y notas tracked; PDFs/material aportado local-only; 22 referencias seguras. |
| `configs/` | ACTIVE_CONFIG | 66 / 0.28 MiB | tracked + 1 cache | Contratos G3–G6 y Track B; 130 referencias seguras. |
| `docs/` | CANONICAL_DOC / DERIVED_DOC / ARCHIVE / EVIDENCE | 466 / 5.12 MiB | tracked | Contiene 25 autoridades, historia, gates y evidencia; 162 referencias seguras. |
| `g3data/` | ACTIVE_CODE preservado/inactivo | 28 / 0.19 MiB | tracked + cache ignored | Track A pausado; 21 referencias seguras. |
| `g4sim/` | ACTIVE_CODE preservado/inactivo | 40 / 0.26 MiB | tracked + cache ignored | Track A pausado; 31 referencias seguras. |
| `g5eval/` | ACTIVE_CODE preservado/inactivo | 86 / 0.77 MiB | tracked + caches ignored | G5 cerrado `INCONCLUSIVE`; 66 referencias seguras. |
| `g5evidence/` | EVIDENCE / ACTIVE_CODE preservado | 29 / 0.14 MiB | tracked + cache ignored | Track A pausado; 14 referencias seguras. |
| `g6eval/` | ACTIVE_CODE preservado/inactivo | 18 / 0.09 MiB | tracked + cache ignored | Sin resultado válido ni autorización; 23 referencias seguras. |
| `runtime/` | ACTIVE_CONFIG | 1 / <0.01 MiB | tracked | Estado esperado del collector público; 137 referencias seguras por nombre genérico. |
| `schemas/` | ACTIVE_CONFIG | 61 / 0.41 MiB | tracked | Contratos de artefactos/campañas; 148 referencias seguras. |
| `scripts/` | ACTIVE_CODE / ACTIVE_CONFIG | 7 / 0.02 MiB | tracked | Operación única del collector y estado; 5 referencias seguras. |
| `secrets/` | UNKNOWN sensible | no inspeccionado | un ejemplo sanitizado según canon | Contenido deliberadamente no enumerado ni abierto. |
| `tests/` | ACTIVE_TEST | 228 / 4.05 MiB | tracked + cache ignored | 148 tests tracked; superficie transversal; 137 referencias seguras. |
| `tools/` | ACTIVE_TEST / herramientas | 2 / 0.01 MiB | tracked | Utilidades históricas; 3 referencias seguras. |
| `AGENTS.md` | CANONICAL_DOC | 3.0 KiB | tracked | Gobierno raíz; 10 referencias seguras. |
| `CLAUDE.md` | CANONICAL_DOC | 0.5 KiB | tracked | Router raíz; 6 referencias seguras. |
| `README.md` | CANONICAL_DOC | 1.8 KiB | tracked | Entrada humana. |
| `.gitignore`, `.gitattributes` | ACTIVE_CONFIG | 4.0 KiB | tracked | Políticas de privacidad, datos, caches y bytes congelados. |
| `references.bib` | BIBLIOGRAPHY | 23.0 KiB | tracked | 8 referencias seguras; no mover sin actualizar consumidores. |
| `requirements-b8.txt` | ACTIVE_CONFIG | 24 B | tracked | Dependencia histórica B8; mantener. |
| `mejores_indicadores_fusiones_traders_bots_2026.md` | UNKNOWN / posible RESEARCH_SOURCE | 28.4 KiB | ignored | No leído; 0 referencias seguras; requiere decisión de procedencia. |

## Clasificación de segundo nivel

La clasificación se aplica a todos los hijos inmediatos, agrupados para evitar
convertir el inventario en una copia del árbol:

- En cada paquete `b*/` y `g*/`, los `*.py` son `ACTIVE_CODE` preservado con el
  estado operativo de la tabla anterior; cualquier `__pycache__/` es `CACHE`.
- En `tests/`, todos los `test_*.py` y fixtures son `ACTIVE_TEST`;
  `tests/__pycache__/` es `CACHE`.
- En `configs/`, `g3/`, `g4/`, `g5/`, `g6/` y `track_b/` son `ACTIVE_CONFIG`;
  `configs/track_b/__pycache__/` es `CACHE`.
- En `schemas/`, `g5/`, `g6/` y los schemas Track B son `ACTIVE_CONFIG`.
- En `scripts/`, los siete scripts PowerShell son operación/configuración
  activa del collector o protecciones.
- En `artifacts/`, `g6/` es `EVIDENCE` canónica sanitizada.
- En `docs/`: los archivos raíz, `core/`, `engineering/` y `consolidation/`
  contienen `CANONICAL_DOC` o routing; `specs/` mezcla contratos canónicos e
  históricos; `gates/` y `evidence/` son `EVIDENCE`; `archive/` es `ARCHIVE`;
  `audits/`, `references/`, `releases/`, `roadmap/`, `runbooks/`, `theory/`,
  `tracks/` y `workflows/` son `DERIVED_DOC` o documentación histórica según
  sus manifests. No se reclasificó contenido individual sin leer su autoridad.
- En `bibliografia/`: `notes/` y `manual_acquisition/` son
  `RESEARCH_SOURCE` derivada; `open_access/`, `official_documents/` y
  `user_provided/` son `BIBLIOGRAPHY` local-only; `sources_manifest.csv`,
  `README.md` y `REDISTRIBUTION_POLICY.md` son metadatos/procedencia;
  `__pycache__/` es `CACHE`.
- En `.agents/skills/` y `.claude/skills/`, los skills son `ACTIVE_CONFIG`.
- En `.obsidian/`, los cinco JSON son `ACTIVE_CONFIG` local no rastreada.

## Material bibliográfico local

Sólo se inspeccionaron metadatos:

| Ruta | Archivos | MiB aprox. | Estado |
|---|---:|---:|---|
| `bibliografia/open_access/` | 23 | 24.04 | local-only; contenido no leído |
| `bibliografia/official_documents/` | 4 | 7.60 | local-only; contenido no leído |
| `bibliografia/user_provided/` | 25 | 199.95 | privado/local-only; contenido no leído |
| `bibliografia/user_provided/duplicates/` | 1 | 69.82 | nombre sugiere duplicado; hash no verificado en esta ejecución |
| `bibliografia/notes/` | 24 | 0.10 | notas rastreadas |
| `bibliografia/sources_manifest.csv` | 28 líneas | 0.02 | manifest con procedencia/hash |

No se propone mover físicamente esta biblioteca durante la foundation.

## Duplicados exactos detectados

Se usaron IDs de blob del índice Git, sin rehashear colecciones locales:

1. Seis `__main__.py` idénticos en `b21_1bot`, `b21_2bot`, `b21_3bot`,
   `b24alpha`, `b25engine` y `b26engine`. Son boilerplate funcional en paquetes
   distintos: **KEEP**.
2. Los skills `pre-commit-audit` de `.agents/` y `.claude/` son idénticos:
   espejo deliberado, **KEEP**.
3. Los `agents/openai.yaml` de `quant-research-change` son idénticos entre
   `.agents/` y `.claude/`: espejo deliberado, **KEEP**.
4. Los `agents/openai.yaml` de `pre-commit-audit` son idénticos entre ambos
   árboles: espejo deliberado, **KEEP**.
5. `docs/gates/g2/candidate/G2_PREREGISTRATION_v1.0.md` y
   `docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md` comparten blob. Cumplen
   funciones históricas distintas: **KEEP**, no consolidar.
6. Los skills `quant-research-change` de `.agents/` y `.claude/` son
   idénticos: espejo deliberado, **KEEP**.

Total: **6 grupos / 16 archivos**. Ninguno es candidato automático a borrado.

## Posibles duplicados semánticos

No son duplicados demostrados:

- `AGENTS.md` y `docs/AGENTS.md`, así como sus `CLAUDE.md`, tienen alcances
  distintos y deben conservar precedencia local.
- `docs/CURRENT_STATE.md` y `docs/core/CURRENT_STATE.md`: el segundo es
  histórico según el canon; enlazar al primero, no fusionar automáticamente.
- `README.md`, `docs/START_HERE.md` y `docs/DOCS_INDEX.md` se solapan como
  navegación, pero tienen autoridad/usuarios diferentes.
- `bibliografia/user_provided/duplicates/` requiere comprobación futura contra
  su manifest; el nombre de carpeta no prueba identidad.
- Campañas y freezes con versiones candidate/frozen no deben consolidarse sólo
  por similitud textual.

## Elementos sensibles, desconocidos y temporales

- `secrets/`: no inspeccionado. El canon afirma que sólo existe un ejemplo
  sanitizado rastreado; no se verificó abriendo el directorio.
- La nota Markdown ignorada en la raíz es de procedencia no confirmada.
- `.claude/settings.local.json` es local e ignorado; no se abrió.
- `.obsidian/workspace.json` es estado de interfaz y no debería tratarse como
  conocimiento canónico.
- Los 22 `__pycache__/` son regenerables y candidatos a borrado futuro sólo
  tras aprobación; no se borraron.
- No se detectaron `data/`, `datasets/`, `evidence_local/`, `outputs/`,
  `results/` o `models/` presentes en la raíz. El canon los sitúa fuera del
  repositorio o ausentes fail-closed.

## Controles científicos observados

- `profitable_strategy_demonstrated=false`.
- B21.3.4 es baseline técnica inactiva.
- B22 y B24 son históricos `NO_PASS`.
- B25 es `CANONICAL_STATISTICAL_RESEARCH_BASELINE` y
  `B25_TRAIN_NO_PASS`.
- B26 preserva collector/durabilidad; su economía es
  `B26_TRAIN_NO_PASS` y no mejora B25.
- G5 está cerrado `INCONCLUSIVE`; G6 no tiene resultado válido.
- VALIDATION/TEST de B24/B25/B26 permanecen sellados.
- Shadow, Demo, mainnet autenticado, órdenes, margen, apalancamiento y dinero
  real están bloqueados.

No se recalculó ni reinterpretó ningún resultado.

## Contradicciones y hechos no verificables

Contradicciones:

- La solicitud exige leer dos attachments externos y también exige no acceder
  fuera de `Trading/`. Se trató la lectura de esos dos paths explícitos como
  entrada autorizada; ningún otro path externo fue inspeccionado.
- `bibliografia/README.md` describe 18 filas del manifest y 16/2 archivos en
  `open_access`/`official_documents`; el estado actual observado es 27 filas
  lógicas del CSV y 23/4 archivos por metadatos. El README parece
  desactualizado y debe corregirse en una tarea documental separada, no
  durante `PLAN_ONLY`.
- La foundation solicitada quiere que los agentes lean primero
  `00_HOME/START_HERE.md`, pero el canon vigente declara
  `docs/START_HERE.md` como única lectura inicial. No se resolvió
  unilateralmente.

Hechos no verificables sin salir del alcance:

- existencia/estado actual de bundles, worktrees, datos y evidencia externos;
- contenido real de `secrets/`;
- estado efectivo del modo restringido de Obsidian;
- identidad de los archivos en `bibliografia/user_provided/duplicates/`;
- procedencia de la nota Markdown ignorada de la raíz;
- completitud de referencias dentro de gates/archive/material privado
  excluidos del escaneo seguro.

## Fuentes internas consultadas

- `docs/START_HERE.md`
- `docs/CURRENT_STATE.md`
- `docs/NEXT_MISSION.md`
- `docs/DOCS_INDEX.md`
- `docs/CANONICAL_DOCS.json`
- `docs/engineering/PRESERVED_CAPABILITIES.md`
- `docs/engineering/CANONICAL_BASELINES.md`
- `docs/engineering/REJECTED_ECONOMIC_COMPONENTS.md`
- `docs/consolidation/ACTIVE_CODE_SURFACE.json`
- `docs/consolidation/WORKTREE_DISPOSITION.json`
- `docs/core/LOCAL_DATA_AND_ARTIFACT_POLICY.md`
- `docs/ARCHIVE_INDEX.md`
- `README.md`, `AGENTS.md`, `CLAUDE.md`
- `docs/AGENTS.md`, `docs/CLAUDE.md`
- `.gitignore`, `.gitattributes`
- configuración JSON existente de `.obsidian/`
- `bibliografia/README.md`, `bibliografia/REDISTRIBUTION_POLICY.md` y metadatos
  de `bibliografia/sources_manifest.csv`

No se consultaron fuentes web.
