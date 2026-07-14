> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/DOCS_INDEX.md`.

# Reporte de validación — investigación v1.2

**Fecha:** 2026-07-12 · **Resultado global:** **PASS WITH WARNINGS**
**Validador:** `bibliografia/validate_research.py` (v1.2, read-only). Reproducir:

```powershell
$env:PYTHONIOENCODING='utf-8'
python .\bibliografia\validate_research.py
```

Salida obtenida (código 0):

```
PASS: 52 BibTeX entries; 52 cited keys; 25 downloads; 19 ADR; 6 P0 notes; 20 decision rows (6 resolved)
```

## Controles automáticos

| Control | Resultado |
|---|---:|
| entradas BibTeX / claves duplicadas / DOI duplicados / campos obligatorios | 52 / 0 / 0 / 0 fallos |
| claves citadas en Markdown activos / huérfanas / sin usar | 52 / 0 / 0 |
| filas de manifest; existencia+tamaño+SHA-256+cabecera PDF | 25; 0 fallos |
| PDF originales (docs/source_material/) idénticos al baseline | 2/2 |
| ADR completos (13 rótulos) | 19/19 |
| notas P0 con campos 1–18 | 6/6 |
| filas de decisión únicas / resueltas | 20 / 6 (O-01…O-05, O-19) |
| archivados fuera del árbol activo / respaldos con manifest | sí / 4 respaldos |
| raíz limpia (set exacto de 6 .md) / .gitignore / .gitattributes / sin .git | sí |
| estructura docs/ esperada (11 rutas clave) | presente |
| código Python distinto del validador / patrones de secretos / archivos .env | 0 / 0 / 0 |

## Controles manuales de esta fase

- Movimientos con hash verificado antes/después: 11/11 (`_moves_log.json`).
- Respaldo `_pre_v12_cleanup_20260712_081325/`: 47 archivos con manifest categorizado.
- Nuevas descargas (7) verificadas por cabecera %PDF y SHA-256 registrado al crearse la fila.
- Metadatos de las 23 referencias cripto verificados en Crossref/arXiv/SSRN/BIS/FSB/IOSCO por el agente curador (2026-07-12) antes de entrar al BibTeX.

## Advertencias (por qué no es PASS limpio)

1. **Heredadas de v1.1 (sin cambio):** Politis–Romano 1994 (P0) sin texto; Tsay y López de Prado pendientes de compra; tres descargas v1 con URL de procedencia no recomprobada (hashes sí); Gregory–Hansen es escaneo sin capa de texto.
2. **Verificación formal de México en Binance** no confirmable de forma automatizada (la lista oficial de países prohibidos no renderiza sin sesión): el candidato principal de O-18 queda condicionado a esa confirmación manual del usuario; OKX quedó verificado directamente como alterno.
3. **10 preprints cripto (SSRN/ACM/IOSCO) pendientes de descarga manual** — gratuitos pero bloqueados a clientes automatizados; listados en `ACQUISITION_REQUESTS.md`.
4. **Cifras de fees/planes de datos son instantáneas del 2026-07-12** (Deribit ya anunció cambio de esquema para 2026-08-01): deben revalidarse con fecha en G1 y antes de G7.
5. Los PDF originales del usuario en `docs/source_material/` hacen recomendable un repositorio **privado** hasta decisión contraria.

Ninguna advertencia bloquea el commit inicial (G0) ni la ratificación de G1; las 1 y 3 bloquean fases posteriores (congelación de protocolo en G2 y lecturas dirigidas).
