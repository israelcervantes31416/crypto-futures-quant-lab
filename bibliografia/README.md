# Bibliografía del expediente

- **Versión:** investigación v1.1 — revisión independiente documentada en `docs/engineering/`.
- **Corte:** 2026-07-12; conteos reverificados 2026-08-20.
- **Política:** fuentes primarias, editoriales, autores, repositorios institucionales y documentación oficial. No se descargan copias que eludan paywalls ni archivos de procedencia dudosa.

## Estructura

- `open_access/`: artículos o manuscritos puestos a disposición por autores, universidades, sociedades académicas o repositorios institucionales (23 archivos).
- `official_documents/`: informes y documentos técnicos publicados por organismos o titulares oficiales (4 archivos).
- `user_provided/`: reservado para material que el usuario aporte legalmente.
- `manual_acquisition/`: solicitudes de libros o artículos restringidos y rutas legales de acceso.
- `notes/`: extracción operativa de las fuentes P0 (6 notas) y `notes/manual/` para el material aportado (18 notas).
- `sources_manifest.csv`: procedencia, acceso, hash, tamaño, prioridad y uso de cada descarga (27 filas).
- `validate_research.py`: comprobación read-only de BibTeX/citas, manifest, respaldo, ADR, notas P0, decisiones abiertas, estructura y ausencia de secretos.
- `REDISTRIBUTION_POLICY.md`: qué se versiona en Git y qué permanece local (los PDF descargados NO se versionan).
- `user_provided/inbox/`: bandeja para libros aportados por el usuario (ver su README; excluida de Git).
- La validación vigente se ejecuta con `validate_research.py`; los reportes antiguos son archivo histórico y no autoridad operativa.

## Los PDF viven ahora en la biblioteca global

Los 52 PDF que estaban bajo `open_access/`, `official_documents/` y
`user_provided/` se consolidaron en:

```
C:\Users\israe\Desktop\TradingArchive\GlobalKnowledge\00_RAW_SOURCES
```

Cada uno se copio primero, se releyo y se volvio a hashear en destino, y solo
despues se elimino de este arbol. Ninguno estaba versionado en Git, de modo que
la historia del repositorio no cambia y nada se reescribio.

Lo que permanece aqui es el trabajo propio del repositorio y es lo que hace
reconstruible la biblioteca: `sources_manifest.csv` con procedencia, URL, hash y
tamano de cada fuente; las notas de lectura en `notes/`; la politica de
redistribucion; y `validate_research.py`.

El ledger del movimiento esta en
`GlobalKnowledge\40_MANIFEST\MOVE_LEDGER.jsonl` y el manifiesto canonico en
`GlobalKnowledge\40_MANIFEST\SOURCE_MANIFEST.json`.

Las cuentas de la tabla "Estado verificable" de mas abajo describen el estado
del 2026-08-20, antes de la consolidacion. Se conservan como registro historico.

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

## Estado verificable

Reverificado el 2026-08-20 contra el árbol y el manifest:

| Magnitud | Valor |
|---|---|
| filas de `sources_manifest.csv` | 27 |
| PDF en `open_access/` (locales, no versionados) | 23 |
| PDF en `official_documents/` (locales, no versionados) | 4 |
| notas P0 en `notes/` | 6 |
| notas manuales en `notes/manual/` | 18 |
| entradas BibTeX en `references.bib` | 57 |
| claves citadas | 57 |

Los PDF no forman parte del producto y no se versionan; se reconstruyen desde
las URL del manifest verificando SHA-256. Comprobación:

```powershell
python .ibliografiaalidate_research.py --mode repo
```
