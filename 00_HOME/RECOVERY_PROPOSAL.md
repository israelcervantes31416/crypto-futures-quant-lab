# Propuesta de recuperación y rollback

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

**Estado:** `PLAN_ONLY`; no se creó backup, patch, branch ni commit
**Objetivo:** hacer reversible una foundation y cualquier migración futura

## Principio

La reorganización recomendada añade archivos y evita movimientos. Su rollback
debe consistir principalmente en revertir commits nuevos. Cualquier
movimiento posterior requiere un plan separado, ruta por ruta, porque Git no
protege material ignored/local-only.

## Precondiciones

1. Repetir `git status --short --branch`.
2. Resolver el estado de `.obsidian/`; no mezclar cambios previos del usuario.
3. Registrar:
   - raíz Git;
   - rama;
   - HEAD;
   - remoto/upstream;
   - worktrees/submódulos;
   - archivos tracked modificados;
   - archivos untracked e ignored en alcance.
4. Confirmar que no hay symlinks/junctions.
5. Confirmar que no se abrirán datos sellados, secretos o binarios.
6. Congelar y revisar `PATH_MAP.csv` antes de ejecutar.
7. Cerrar Obsidian y cualquier proceso que escriba en la bóveda.
8. No ejecutar si OneDrive muestra sincronización incompleta/conflictos.
9. Crear rama de mantenimiento desde el HEAD aprobado.

## Respaldo Git

La ejecución futura debe:

1. registrar el commit base completo;
2. comprobar que `origin/main` coincide con el upstream esperado;
3. crear una rama `codex/llm-wiki-foundation`;
4. mantener commits pequeños y separados:
   - foundation;
   - routers/gobierno;
   - configuración Obsidian;
   - movimientos, si se autorizan en otra fase;
5. no usar reset destructivo, force-push, rebase destructivo o squash de
   genealogía;
6. ejecutar `pre-commit-audit` inmediatamente antes del commit;
7. abrir PR y conservar la rama hasta verificar recuperación.

El tag/bundle canónico existente protege la historia previa del proyecto, pero
no sustituye un backup de archivos locales no rastreados.

## Respaldo de archivos no versionados

Antes de mover cualquier archivo local-only:

1. producir un manifest con ruta relativa, tipo, tamaño, mtime y clasificación;
2. usar hashes completos sólo para archivos concretos de tamaño razonable o
   hashes ya presentes en manifests;
3. no rehashear toda la biblioteca de 232 MiB por defecto;
4. preservar el material bibliográfico donde está durante la foundation;
5. para `.obsidian/`, crear una copia/snapshot aprobado antes de cambios;
6. para la nota ignorada de raíz, registrar tamaño y SHA-256 antes/después si
   se aprueba moverla;
7. no copiar secretos ni inspeccionar su contenido.

Sin autorización para salir de `Trading/`, el backup debe residir en una ruta
aprobada dentro de `99_QUARANTINE/recovery/<timestamp>/` y permanecer ignorado
o claramente fuera de commits. Si se autoriza una ubicación externa, debe
registrarse sin asumir que existe.

## Mapa de rutas

La ejecución debe transformar `PATH_MAP_PROPOSED.csv` en un `PATH_MAP.csv`
aprobado con:

- una fila por target real;
- ruta vieja y nueva relativas;
- clasificación;
- repositorio;
- riesgo;
- estado;
- conteo final de referencias;
- tamaño/hash cuando corresponda;
- resultado de dry run;
- resultado de verificación post-move.

No se ejecuta una fila `DEFERRED` o `BLOCKED`.

## Estrategia por tipo de archivo

### Archivos tracked

1. simular con `git mv -n`;
2. revisar colisiones, case-only renames y rutas largas;
3. ejecutar `git mv` sólo en la rama;
4. actualizar referencias por clase de archivo, no mediante reemplazo global;
5. revisar `git diff --name-status` y detección de renames;
6. validar antes del commit.

Rollback:

- preferir `git revert <commit>` después de commit;
- antes de commit, usar `git mv` inverso explícito;
- nunca usar `git reset --hard` para descartar trabajo mezclado.

### Archivos untracked/ignored

1. verificar old/new path absolutos dentro de la raíz autorizada;
2. comprobar que target no existe;
3. registrar tamaño/hash antes;
4. usar `Move-Item` por ruta literal;
5. comprobar tamaño/hash después;
6. conservar un journal append-only de movimientos.

Rollback:

- ejecutar `Move-Item` inverso sólo después de verificar que el old path está
  libre y que el hash del archivo movido coincide;
- no borrar la copia de recuperación hasta la aceptación final.

### Notebooks

No se detectaron notebooks rastreados en el inventario. Si aparecen:

- tratarlos como JSON estructurado;
- no ejecutar;
- no reemplazar bytes indiscriminadamente;
- conservar outputs salvo una política canónica contraria.

## Recuperación de `.obsidian/`

Estado observado:

- cinco JSON no rastreados;
- `app.json` y `appearance.json` vacíos;
- `core-plugins.json`, `graph.json` y `workspace.json` con estado local.

Antes de cambiar:

1. cerrar Obsidian;
2. copiar los cinco archivos a la ubicación de recuperación aprobada;
3. registrar tamaño/hash;
4. cambiar un archivo por vez;
5. abrir la bóveda y verificar navegación.

Rollback:

1. cerrar Obsidian;
2. restaurar los cinco JSON desde el snapshot;
3. reabrir y comprobar file explorer, search, graph, backlinks, outgoing
   links, templates, properties y file recovery;
4. resolver conflictos OneDrive antes de continuar.

`workspace.json` debe considerarse estado personal efímero, no autoridad.

## Verificación posterior

### Estructural

- sólo una `.git/`;
- sólo una `.obsidian/`;
- cero symlinks/junctions cíclicos;
- conteos y tamaños coherentes;
- ninguna copia nueva de datasets/binarios;
- ninguna ruta `old_path` ejecutada sigue activa sin alias documentado.

### Git

```powershell
git status --short
git diff --check
git diff --stat
git diff --name-status
```

### Documental y wiki

- enlaces de `START_HERE` e `INDEX`;
- frontmatter, IDs y estados;
- fuentes existentes;
- páginas huérfanas;
- contradicciones registradas;
- jerarquía de autoridad;
- `LOG.md` append-only.

### Técnica

- validadores read-only;
- smoke imports seguros;
- pruebas focales;
- suite completa sólo si la superficie transversal realmente cambió y no
  requiere secretos, datos sellados o live.

## Condiciones para abortar

Abortar inmediatamente si:

- el working tree base cambia durante la ejecución;
- aparece un target fuera de `Trading/`;
- un path resuelve mediante symlink/junction;
- se detecta contenido sensible;
- un hash congelado cambia;
- una ruta de VALIDATION/TEST/OOS debe abrirse para continuar;
- una operación mezcla campañas/datasets/configs;
- el target ya existe con contenido distinto;
- OneDrive genera conflicto o renombre duplicado;
- una prueba intenta red, credenciales, órdenes o datos sellados;
- el diff incluye archivos no aprobados.

## Rollback por fases

1. **Foundation sólo con archivos nuevos:** revertir el commit o retirar los
   archivos nuevos; ninguna ruta existente cambia.
2. **Routers/config:** revertir el commit dedicado y restaurar `.obsidian`.
3. **Movimientos tracked:** revertir el commit de renames y revalidar.
4. **Movimientos local-only:** aplicar mapa inverso con hashes.
5. **Fallo científico/autoridad:** retirar wiki derivada afectada; nunca
   modificar el canon para hacerla coincidir.

## Cierre de recuperación

No eliminar backups ni cerrar la rama hasta que:

- el PR haya sido revisado;
- las validaciones aplicables pasen;
- Obsidian funcione sin conflicto;
- los paths old/new estén conciliados;
- los manifests/hash relevantes coincidan;
- el usuario acepte el resultado.
