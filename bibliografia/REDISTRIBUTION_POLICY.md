# Política de bibliografía y redistribución

**Versión:** v1.3 · 2026-12-22
**Principio:** poseer legalmente una copia local no autoriza redistribuirla. Un repositorio Git (incluso privado) cuenta como redistribución potencial; la política es conservadora por defecto.

**Distribución pública:** los dos PDF históricos no forman parte de las ramas,
los tags ni las releases públicas. Siguen accesibles en las referencias que
GitHub conserva de los pull requests antiguos. El usuario autorizó
que sigan disponibles ahí el 2026-12-22.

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
3. Los dos PDF históricos son material propio del usuario. Estuvieron en `docs/archive/source_material/` cuando el repositorio era privado. La autorización del 2026-12-22 cubre las copias que quedan en las referencias de pull requests antiguos; no los reincorpora al árbol ni cambia las reglas para material de terceros. Ningún PDF se versiona.
4. Datos de mercado descargados en fases futuras: NO se versionan (ver `.gitignore`); se versionan sus manifests/hashes/schemas.
