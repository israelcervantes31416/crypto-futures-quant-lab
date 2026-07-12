# Bibliografía del expediente

**Versión:** investigación v1.1 — revisión independiente de Claude Code  
**Corte:** 2026-07-12  
**Política:** fuentes primarias, editoriales, autores, repositorios institucionales y documentación oficial. No se descargan copias que eludan paywalls ni archivos de procedencia dudosa.

## Estructura

- `open_access/`: artículos o manuscritos puestos a disposición por autores, universidades, sociedades académicas o repositorios institucionales (16 archivos: 13 de v1 + 3 añadidos en v1.1).
- `official_documents/`: informes y documentos técnicos publicados por organismos o titulares oficiales (2 archivos).
- `user_provided/`: reservado para material que el usuario aporte legalmente.
- `manual_acquisition/`: solicitudes de libros o artículos restringidos y rutas legales de acceso.
- `notes/`: extracción operativa de las fuentes P0.
- `sources_manifest.csv`: procedencia, acceso, hash, tamaño, prioridad y uso de cada descarga (18 filas).
- `validate_research.py`: comprobación read-only de BibTeX/citas, manifest, respaldo, ADR, notas P0, decisiones abiertas, estructura y ausencia de secretos.
- `REDISTRIBUTION_POLICY.md`: qué se versiona en Git y qué permanece local (los PDF descargados NO se versionan).
- `user_provided/inbox/`: bandeja para libros aportados por el usuario (ver su README; excluida de Git).
- El último resultado de validación vive en `../docs/audit/v1_2/VALIDATION_REPORT_RESEARCH_V1_2.md`; los históricos en `../docs/audit/` y `../_archive_deprecated_20260712_013625/`.

## Reglas de uso

1. La presencia de un PDF no implica que el resultado sea aplicable: debe leerse su nota, supuestos y limitaciones.
2. `autor/institución, acceso público` describe la condición observada; no equivale a una licencia abierta para redistribuir.
3. Cada archivo descargado se identifica por SHA-256. Una versión nueva debe añadirse como archivo nuevo, no sobreescribirse silenciosamente.
4. Las fuentes de mercado, estrategia y broker son candidatas hasta ratificación humana.
5. Blogs, Wikipedia, Scribd, Medium, cursos, notebooks y repositorios de código no se usan como fundamento académico.

## Estado de lectura

- `VERIFICADO`: metadatos y contenido relevante contrastados con la fuente.
- `PARCIAL`: metadatos verificados y lectura dirigida incompleta.
- `PENDIENTE`: metadatos verificados, pero falta acceso legal al contenido requerido.
