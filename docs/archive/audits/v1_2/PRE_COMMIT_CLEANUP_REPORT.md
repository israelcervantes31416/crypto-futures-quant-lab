> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/DOCS_INDEX.md`.

# Reporte de limpieza pre-commit — v1.2

**Fecha:** 2026-07-12 · **Alcance:** depuración, reorganización y preparación para el primer `git init` (que ejecutará el usuario, no un agente).

## 1. Estado recibido y verificación

v1.1 verificado antes de tocar nada: validador reproducía `PASS: 29 BibTeX; 29 citadas; 18 descargas; 14 ADR; 6 notas P0; 19 decisiones abiertas`; sin Git; 94 archivos totales; tres respaldos previos intactos; PDF originales íntegros por SHA-256 contra baseline. Único contenido no registrado: `.claude/` (configuración local de herramienta; excluida de Git).

## 2. Respaldo v1.2

`_pre_v12_cleanup_20260712_081325/` — 47 archivos (todo el estado activo v1.1, sin respaldos anidados) + `PRE_V12_MANIFEST.txt` con SHA-256, tamaño, fecha, categoría y estado por archivo.

## 3. Movimientos (11, todos con hash verificado antes/después; log JSON: `_moves_log.json`)

| Ruta anterior (raíz) | Ruta nueva | Motivo |
|---|---|---|
| 00_AUDIT_REPORT.md | docs/audit/v1/ | histórico de la auditoría v1 |
| 06_CLAUDE_REVIEW_REPORT.md · 07_REMEDIATION_LOG.md · VALIDATION_REPORT_RESEARCH_V1_1.md | docs/audit/v1_1/ | auditoría/validación v1.1 |
| CHANGELOG_RESEARCH_V1.md · CHANGELOG_RESEARCH_V1_1.md | docs/history/ | historia por fase |
| TRADING_RESEARCH_V1_1_HANDOFF.md | docs/handoffs/ | handoff histórico |
| DOCUMENTATION_ARCHITECTURE_PROPOSAL.md | docs/architecture/ | decisión documental v1.1 |
| 08_PROPOSALS_AND_RECOMMENDATIONS.md | docs/research/ | propuestas v1.1 (encabezado de estado v1.2 añadido) |
| MVP Trading Cuantitativo en Python.pdf · Marco de investigación a fondo.pdf | docs/source_material/ | material fuente del usuario; hashes idénticos al baseline tras el movimiento |

Sin fusiones ni archivados nuevos en v1.2 (los archivados v1.1 permanecen en `_archive_deprecated_20260712_013625/`). Nada destruido.

## 4. Estructura

- **Antes:** 17 Markdown + 2 PDF + bib en la raíz.
- **Después:** raíz = `README.md`, `01`, `02`, `03`, `04`, `05`, `references.bib`, `.gitignore`, `.gitattributes` + carpetas (`docs/`, `bibliografia/`, respaldos). Verificado por el validador (conjunto exacto de .md de raíz).

## 5. Enlaces corregidos

`bibliografia/README.md` (validación → docs/audit/v1_2/), `01` (auditorías → docs/audit/), `04` (matrices → docs/research/, docs/architecture/), `README.md` reescrito con rutas nuevas, `08` (rutas relativas ../). Los documentos históricos movidos conservan su texto original (sus menciones a rutas antiguas describen el estado de su época).

## 6. Bibliografía: local vs redistribuible

- **NO se versiona (local):** los 25 PDF de `bibliografia/open_access/` y `official_documents/` (copyright de editoriales/autores/organismos; sin licencias de redistribución declaradas) y todo `user_provided/` — reconstruibles vía URLs+SHA-256 del manifest, que SÍ se versiona. Política: `bibliografia/REDISTRIBUTION_POLICY.md`.
- **SÍ se versiona:** manifests, notas, políticas, validador, documentación canónica, `docs/` completo, PDF originales del usuario en `docs/source_material/` (material propio; repo debe permanecer privado).

## 7. Ignorados por Git (`.gitignore`)

Secretos (`.env*`, llaves, tokens, wallets), PDFs bibliográficos no redistribuibles, `user_provided/` (excepto `inbox/README.md`), datos de mercado/outputs/logs/modelos/cachés, entornos Python, IDE/OneDrive temporales, y los cuatro directorios de respaldo local `_*/`. `.gitattributes`: LF por defecto, CRLF para .ps1/.bat, binarios marcados.

## 8. Secretos

Escaneo con 9 familias de patrones (api_key, secret, token, private key, password, AWS, mnemonic, webhook, credenciales de exchange) + nombres de archivo sospechosos sobre 32 archivos de texto activos: **0 hallazgos**. El validador v1.2 repite un subconjunto de estos patrones en cada corrida. No existen `.env`, credenciales ni endpoints live configurados; no hay más `.py` que el validador (read-only).

## 9. Archivos grandes

Mayores activos: He et al. arXiv 5.2 MB, Pseudo-Mathematics 3.0 MB, BIS FX 2.9 MB, Hurst 2.75 MB — todos PDFs bibliográficos **fuera de Git** por política. Dentro del árbol versionable, los mayores son los PDF originales del usuario (0.56 MB y 0.14 MB): aceptables.

## 10. Validación y pendientes antes de `git init`

- Validación v1.2: **PASS** — `52 BibTeX; 52 citadas; 25 descargas; 19 ADR; 6 notas P0; 20 filas de decisión (6 resueltas)`; detalles en `VALIDATION_REPORT_RESEARCH_V1_2.md`.
- **Pendientes antes del primer commit (todos humanos):** (1) revisar este reporte y el handoff; (2) decidir visibilidad del repo (**recomendación: privado**, por los PDF de `docs/source_material/`); (3) ejecutar `git init`, `git add .`, commit inicial con mensaje sugerido `investigación v1.2 — expediente congelado pre-implementación` y tag `v1.2`; (4) opcional: ratificar G1 antes o después del commit, indistinto.
- **Recomendación de commit:** SÍ, el expediente está listo; ningún agente lo ejecutará por tratarse de una acción con autoridad del usuario.
