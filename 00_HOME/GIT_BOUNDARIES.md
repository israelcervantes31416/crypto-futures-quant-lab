# Límites Git `PLAN_ONLY`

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

**Fecha:** 2026-07-28
**Estado:** diagnóstico read-only; no se ejecutaron cambios Git

## Repositorio detectado

| Campo | Valor observado |
|---|---|
| Estructura | Un único repositorio con working tree en la raíz `Trading/` |
| Git dir | `Trading/.git/` |
| Rama | `main` |
| HEAD | `868f20848f124e26c740b1cdad17ccf04191f129` |
| Upstream | `origin/main` |
| Ahead / behind | `0 / 0` |
| Remoto | `origin` → repositorio GitHub `crypto-futures-quant-lab.git` |
| Archivos rastreados | 1,187 |
| Submódulos | Ninguno observado |
| Worktrees actuales | Uno: `Trading/` |
| Repositorios anidados | Ninguno detectado hasta profundidad 5, excluyendo datos/caches/artefactos grandes |
| Symlinks/junctions | Ninguno detectado |

No se inspeccionó internamente `.git`; sólo se usaron comandos Git
convencionales.

## Estado del working tree

La rama está sincronizada con `origin/main`, pero el working tree no está
limpio:

```text
?? .obsidian/
```

Archivos no rastreados:

- `.obsidian/app.json`
- `.obsidian/appearance.json`
- `.obsidian/core-plugins.json`
- `.obsidian/graph.json`
- `.obsidian/workspace.json`

No había cambios tracked al inicio de `PLAN_ONLY`. También existen elementos
ignored deliberados: caches Python, configuración local de Claude, PDFs y
material bibliográfico privado/local-only, y una nota Markdown en la raíz.
Estos elementos no aparecen como cambios Git normales y deben recibir un
tratamiento separado.

La creación autorizada de `00_HOME/` durante esta ejecución añadirá únicamente
los siete archivos de planificación. No se hizo stage, commit, push, branch,
checkout, fetch, pull, merge, rebase ni PR.

## Límite real del repositorio

`Trading/` no es un contenedor de repositorios: es el working tree del proyecto
completo. Por ello:

- no debe envolverse dentro de `02_PROJECTS/`;
- no debe moverse o separarse `Trading/.git`;
- no debe inicializarse otro repositorio en `Trading/` o bajo
  `01_KNOWLEDGE/`;
- código, tests, schemas, configs, scripts y documentación rastreada deben
  permanecer en el mismo repositorio salvo una migración única,
  completamente referenciada y aprobada;
- los datos y artefactos locales externos no deben reintroducirse en Git.

## Historia y worktrees

`docs/consolidation/WORKTREE_DISPOSITION.json` registra múltiples worktrees
históricos que existían antes de la consolidación. El comando actual
`git worktree list --porcelain` muestra sólo el working tree raíz. No se
accedió a ninguna ruta histórica externa y no se verificó su existencia.

La historia de recuperación está publicada mediante tags y un bundle externo
registrado en `docs/ARCHIVE_INDEX.md`. Su verificación previa consta en el
canon, pero el bundle no se abrió ni revalidó durante `PLAN_ONLY`.

## Elementos versionados y no versionados

### Versionados

- código y tests;
- schemas y configs;
- 25 documentos canónicos y documentación histórica;
- manifests, hashes y evidencia sanitizada;
- scripts operativos;
- mirrors de skills para Codex y Claude;
- un ejemplo sanitizado bajo `secrets/`, según el manifest canónico.

### Local-only / ignored

- PDFs y material aportado en `bibliografia/`;
- caches Python;
- `.claude/settings.local.json`;
- la nota Markdown ignorada de la raíz;
- datos, modelos, outputs y evidencia local cuando existan;
- secretos reales, que el canon sitúa fuera del repositorio.

### No rastreado y no ignorado

- `.obsidian/`, pendiente de decisión humana.

## Riesgo de mover raíces o fronteras Git

Mover la raíz completa o crear un repo anidado es `BLOCKED` porque:

1. separaría o desplazaría `.git` respecto de su working tree;
2. cambiaría rutas hardcoded y rutas de operación;
3. afectaría OneDrive, scripts y herramientas;
4. introduciría una frontera Git nueva sin necesidad;
5. complicaría tags, bundle, recovery y trazabilidad.

## Política Git propuesta para una ejecución futura

Precondiciones:

1. decidir qué archivos de `.obsidian/` se preservan y cuáles quedan locales;
2. dejar el working tree limpio o documentar explícitamente cada cambio;
3. registrar como base el HEAD aprobado;
4. crear una rama corta de mantenimiento, sugerida:
   `codex/llm-wiki-foundation`;
5. no crear una rama económica ni B27;
6. mantener una sola rama activa y cerrar la rama tras integrar o rechazar.

Secuencia:

1. crear únicamente la foundation Markdown sin mover código/datos;
2. separar en un commit la foundation de conocimiento;
3. si se aprueban ajustes de gobierno/Obsidian, hacerlos en commits distintos;
4. usar `git mv -n` antes de cualquier movimiento tracked futuro;
5. dividir commits por clase: navegación, wiki, configuración, movimientos;
6. no mezclar archivos local-only con commits;
7. ejecutar auditoría `pre-commit-audit` inmediatamente antes de cada commit;
8. abrir PR y no hacer merge automático.

## Condición de bloqueo

Una migración física futura permanece bloqueada mientras:

- `.obsidian/` no tenga una disposición decidida;
- el working tree no esté limpio;
- no se apruebe la autoridad entre `docs/START_HERE.md` y el portal propuesto
  en `00_HOME/START_HERE.md`;
- no exista un mapa completo de referencias para cualquier ruta que se quiera
  mover;
- se pretenda mover código, gates, evidencia o bibliografía local en el mismo
  cambio que la foundation.
