> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/DOCS_INDEX.md`.

# Reporte de validación — investigación v1.1

**Fecha:** 2026-07-12
**Resultado global:** **PASS WITH WARNINGS**
**Validador reproducible:** `bibliografia/validate_research.py` (v1.1, read-only)

## Cómo reproducir

```powershell
$env:PYTHONIOENCODING='utf-8'
python .\bibliografia\validate_research.py
```

Salida obtenida (código 0):

```
PASS: 29 BibTeX entries; 29 cited keys; 18 downloads; 14 ADR; 6 P0 notes; 19 open decisions
```

## Controles automáticos (validador v1.1)

| Control | Resultado |
|---|---:|
| entradas BibTeX | 29 |
| claves duplicadas | 0 |
| DOI duplicados | 0 |
| campos obligatorios ausentes por tipo | 0 |
| claves citadas distintas en Markdown activos | 29 |
| citas huérfanas | 0 |
| entradas sin usar | 0 |
| filas del manifest de descargas | 18 |
| archivos de descarga ausentes / tamaño / SHA-256 / cabecera PDF | 0 fallos |
| archivos iniciales en baseline | 6/6 |
| PDF originales idénticos al baseline | 2/2 |
| ADR completos (13 rótulos) | 14/14 |
| notas P0 con campos 1–18 | 6/6 |
| decisiones abiertas (O-xx únicas) | 19 |
| archivos archivados aún activos | 0 |
| respaldos con manifest (pre-review y archivo) | presentes |

## Controles independientes adicionales (no delegados al script)

| Control | Método | Resultado |
|---|---|---|
| SHA-256 y tamaño de las 18 descargas | recomputo con script ad hoc distinto | 18/18 |
| Integridad del respaldo pre-revisión | recomputo de los 37 hashes de `PRE_REVIEW_MANIFEST.txt` | 37/37 |
| Conteo de citas/duplicados | regex independiente de la del validador | idéntico (29/0/0) |
| Metadatos de las 29 referencias | Crossref/editoriales/BIS en línea (28 v1 + 1 nueva) | 28 correctas tras corregir `bis2025fx`; `politis2003impact` verificada al crearse |
| Contenido de las 18 descargas | título/autores/versión por inspección (12 por agentes, 6 directa) | coincidentes; clasificaciones corregidas donde procedía |
| Ecuaciones de las notas P0 verificadas | cotejo contra PDF (DSR pp. 7–8; PBO pp. 10–13, 22; MinBTL pp. 461–462) | fieles |
| PDF originales intactos | SHA-256 raíz vs baseline | 2/2 |
| Documentos archivados | hash + sustituto en `ARCHIVE_MANIFEST.md` | 2/2 |
| Estructura final | inventario contra `README.md` | coincide (21 Markdown activos) |

## Advertencias (por qué no es un PASS limpio)

1. **Politis–Romano (1994), P0, sigue sin texto.** Sin ese artículo el protocolo de bootstrap no puede congelarse. Adquisición manual requerida (`bibliografia/manual_acquisition/ACQUISITION_REQUESTS.md`).
2. **Condición de acceso heredada en 3 descargas v1** (Gatev, Gregory–Hansen, Harvey): sus URL de procedencia no fueron recomprobadas en línea durante v1.1 (los hashes y el contenido sí). Marcar como `VERIFICACIÓN HEREDADA — NO RECOMPROBADA POR CLAUDE` en lo que respecta únicamente a la vigencia del enlace.
3. **Gregory–Hansen es un escaneo sin capa de texto:** título/autores no verificables por extracción automática; verificado por procedencia (página oficial de B. Hansen) y estructura.
4. **Libros (Tsay, López de Prado, Hamilton, Brockwell):** verificación limitada a metadatos e índices oficiales; contenido pendiente de adquisición legal.
5. **Zona gris editorial declarada:** Moskowitz y Cederburg son versiones del editor alojadas en páginas de autores (práctica académica habitual; sin retirada de autoridad, documentado en `06` H-05).
6. **Menkhoff:** la copia de repositorio puede diferir de la versión publicada en JFE; ninguna cita de página debe asumir la paginación editorial.

Ninguna advertencia bloquea el siguiente gate (ratificación humana); las advertencias 1–4 bloquean fases posteriores (congelación de protocolo e implementación).

## Cobertura del validador (límites)

El script comprueba consistencia estructural y criptográfica; **no** sustituye la verificación editorial de metadatos (hecha en línea en esta revisión), ni la lectura humana de contenido, ni detecta afirmaciones sin autoridad (auditadas manualmente en `06`).
