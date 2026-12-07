# Política de bibliografía y redistribución

**Versión:** v1.2 · 2026-07-12
**Principio:** poseer legalmente una copia local no autoriza redistribuirla. Un repositorio Git (incluso privado) cuenta como redistribución potencial; la política es conservadora por defecto.

**Candidato de distribución:** los dos PDF históricos se conservan en el
archivo privado. La copia saneada conserva sus identificadores y checksums
para procedencia, sujetos a las restricciones originales.

## Clasificación por carpeta

| Contenido | Clasificación | ¿Se versiona en Git? |
|---|---|---|
| `sources_manifest.csv`, `notes/*.md`, `README.md`, `validate_research.py`, esta política, `manual_acquisition/*.md` | metadatos y trabajo propio | **SÍ** |
| `open_access/*.pdf` | copias de autor/repositorio/working papers: el copyright lo retienen editoriales o autores; el acceso público no implica licencia de redistribución | **NO** (local; recuperable vía URL del manifest + SHA-256) |
| `official_documents/*.pdf` | documentos oficiales (BIS, RiskMetrics/MSCI) con copyright del emisor | **NO** (local; misma regla) |
| `user_provided/**` (incl. libros comprados) | material licenciado personalmente al usuario | **NO**, nunca; excepción única: `inbox/README.md` |

## Clasificación por fuente descargada (27 filas del manifest)

- **Redistribución NO asumida (todas las descargas actuales):** las 23 de `open_access/` y las 4 de `official_documents/`. Ninguna declara una licencia abierta de redistribución (CC-BY o equivalente); permanecen locales.
- **Reconstrucción:** cualquier clon del repo puede reconstruir la biblioteca local ejecutando las URLs del manifest y verificando SHA-256 (el manifest y los hashes SÍ están versionados).
- Si en el futuro una fuente tiene licencia explícita de redistribución (p. ej. CC-BY en Project Euclid/arXiv), puede pasarse a versionable añadiendo la evidencia de licencia a su fila del manifest; hasta entonces, no.

## Reglas operativas

1. Nuevas descargas: siempre registrar procedencia, condición de acceso, SHA-256 y tamaño en `sources_manifest.csv` antes de citarlas.
2. Libros comprados: flujo de `user_provided/inbox/README.md`; jamás preparados para publicación.
3. Los dos PDF históricos permitidos viven en `docs/archive/source_material/`: son material propio del usuario y exigen repositorio **privado** mientras el usuario no autorice publicación. Ningún otro PDF privado se versiona.
4. Datos de mercado descargados en fases futuras: NO se versionan (ver `.gitignore`); se versionan sus manifests/hashes/schemas.
