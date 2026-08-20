# Registro de riesgos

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

**Estado:** `PLAN_ONLY`
**Escala:** probabilidad e impacto `LOW`, `MEDIUM`, `HIGH`; severidad incluye
`BLOCKED`.

| ID | Descripción | Prob. | Impacto | Severidad | Carpetas afectadas | Mitigación | Rollback | Decisión requerida | Estado |
|---|---|---|---|---|---|---|---|---|---|
| R-01 | `.obsidian/` no rastreado hace que el working tree no esté limpio. | HIGH | MEDIUM | HIGH | `.obsidian/` | Decidir tracking/ignore por archivo antes de migrar. | Restaurar copia local o revertir commit dedicado. | Sí | OPEN |
| R-02 | OneDrive y Obsidian Sync activos pueden producir conflictos o duplicados. | MEDIUM | HIGH | HIGH | toda la bóveda | Elegir una capa primaria de sync; cerrar Obsidian durante movimientos; migrar por lotes pequeños. | Recuperación de archivos/OneDrive y snapshot `.obsidian`. | Sí | OPEN |
| R-03 | Mover packages rompe imports, CLIs, tests y tooling. | HIGH | HIGH | BLOCKED | `b*/`, `g*/`, `tests/`, `tools/` | No mover; usar índices y páginas de navegación. | `git mv` inverso desde rama aislada. | Sí para cualquier excepción | BLOCKED |
| R-04 | Mover configs/schemas/runtime rompe manifests y contratos históricos. | HIGH | HIGH | BLOCKED | `configs/`, `schemas/`, `runtime/`, `docs/gates/` | Mantener rutas; sólo enlazar desde la wiki. | Revertir commit y verificar hashes/rutas. | Sí | BLOCKED |
| R-05 | Una wiki derivada puede parecer canon o contradecir resultados terminales. | MEDIUM | HIGH | HIGH | `01_KNOWLEDGE/`, `docs/` | Frontmatter `authority: derived`, citas, registry de conflictos y revisión humana. | Revertir páginas derivadas; el canon permanece intacto. | Sí para promociones | OPEN |
| R-06 | Cambiar la entrada a `00_HOME/START_HERE.md` crea dos autoridades. | HIGH | HIGH | HIGH | `AGENTS.md`, `CLAUDE.md`, `docs/` | Mantener `docs/START_HERE.md` hasta una decisión y cambio de manifest/tests. | Revertir routers y manifest. | Sí | OPEN |
| R-07 | Abrir accidentalmente VALIDATION/TEST/OOS o evidencia sellada durante indexado/lint. | LOW | HIGH | HIGH | `docs/gates/`, configs/splits externos | Denylist explícita; lint sólo de nombres/manifests; no seguir referencias selladas. | Abortar tarea y registrar incidente; no reutilizar información. | No, está prohibido | CONTROLLED |
| R-08 | Bibliografía local privada puede copiarse a Git o perder procedencia/licencia. | MEDIUM | HIGH | HIGH | `bibliografia/`, `01_KNOWLEDGE/10_sources/` | Registrar rutas/manifests, no copiar PDFs; respetar `.gitignore` y política. | Retirar del index/commit y restaurar desde copia local. | Sí para cada fuente | OPEN |
| R-09 | Mover ~232 MiB de bibliografía en OneDrive causa hidratación, conflictos o pérdida. | MEDIUM | HIGH | HIGH | `bibliografia/` | No mover en foundation; futura verificación por manifests y operación aislada. | Mapa old/new, tamaño/hash y Move-Item inverso validado. | Sí | DEFERRED |
| R-10 | Rutas absolutas a TradingData/TradingSecrets/worktrees históricos reducen portabilidad. | HIGH | MEDIUM | HIGH | código/configs/docs/runtime | Tratar como proyecto separado; no reemplazar masivamente; clasificar operativas vs históricas. | Revertir cambios por clase y ejecutar pruebas focales. | Sí | OPEN |
| R-11 | Eliminar duplicados exactos rastreados destruye roles históricos o mirrors. | MEDIUM | HIGH | HIGH | `.agents/`, `.claude/`, packages, `docs/gates/g2/` | Mantener todos; deduplicación sólo semántica y aprobada. | Recuperar por Git/tag. | Sí | CONTROLLED |
| R-12 | Borrar caches mediante un glob amplio puede alcanzar rutas no previstas. | LOW | MEDIUM | MEDIUM | 22 `__pycache__/` | Resolver rutas absolutas dentro de Trading y borrar cada target explícito. | Regenerar caches; no borrar archivos fuente. | Sí | DEFERRED |
| R-13 | Nota ignorada en raíz puede ser fuente valiosa o privada y enviarse a quarantine erróneamente. | MEDIUM | MEDIUM | MEDIUM | archivo Markdown ignorado de raíz | Revisar procedencia/autoría/licencia antes de mover; no leer en batch. | Move-Item inverso con hash/tamaño. | Sí | OPEN |
| R-14 | Crear `90_ARCHIVE/` o `99_QUARANTINE/` vacíos invita a archivar sin autoridad. | MEDIUM | MEDIUM | MEDIUM | nuevas carpetas | Crear sólo con una operación aprobada y manifest. | Eliminar directorio vacío o revertir commit. | Sí | DEFERRED |
| R-15 | Índices de Obsidian sobre código/binarios generan grafo inútil y consumo de recursos. | HIGH | MEDIUM | HIGH | toda la bóveda | Filtros por `path:"01_KNOWLEDGE"` y exclusiones manuales. | Restaurar configuración `.obsidian`. | Sí | OPEN |
| R-16 | Versionar `workspace.json` introduce estado personal y churn frecuente. | HIGH | LOW | MEDIUM | `.obsidian/workspace.json` | Mantenerlo local/ignored; versionar sólo config estable si se aprueba. | Quitar del índice sin borrar el archivo local. | Sí | OPEN |
| R-17 | Un validador nuevo podría recorrer secrets, binarios o datos sellados. | MEDIUM | HIGH | HIGH | repo completo | Allowlist de extensiones/rutas, no follow links, límites de tamaño y denylist. | Deshabilitar/revertir herramienta; registrar incidente. | Sí | OPEN |
| R-18 | Mezclar foundation con renames impide revisión y rollback claro. | MEDIUM | HIGH | HIGH | repo completo | Commits separados; primera fase sin movimientos. | Revertir commit específico. | No | CONTROLLED |
| R-19 | Estado canónico observado puede cambiar antes de ejecutar. | MEDIUM | HIGH | HIGH | `docs/`, Git | Repetir diagnóstico read-only y registrar nuevo HEAD/base. | Abortar y regenerar plan. | No | OPEN |
| R-20 | Archivos locales ignored no quedan protegidos por rollback Git. | HIGH | HIGH | HIGH | bibliografía, configs locales, caches, nota raíz | Manifest de rutas/tamaños/hashes selectivos antes de mover. | Restaurar por mapa y backup local aprobado. | Sí | OPEN |

## Riesgos que impiden la alternativa amplia

R-03, R-04, R-08, R-09 y R-20 convierten la reorganización amplia en
`BLOCKED` bajo el estado actual. Los índices, aliases, manifests y enlaces de
Obsidian proporcionan el beneficio principal con un radio de impacto mucho
menor.

## Operaciones que deben evitarse

- envolver el repo bajo `02_PROJECTS/`;
- mover `.git`;
- mover `docs/gates/`, freezes o evidencia;
- mover bibliografía local junto con cambios de código;
- consolidar candidate/frozen por similitud;
- reemplazar rutas absolutas en masa;
- versionar PDFs, datos, secretos o estado efímero de interfaz;
- poblar la wiki mediante ingestión masiva;
- crear B27, campañas o capacidades cuantitativas.
