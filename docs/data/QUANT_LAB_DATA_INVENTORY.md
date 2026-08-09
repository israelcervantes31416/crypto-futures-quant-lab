# Inventario de datos locales de quant-lab

**Estado:** registro de migración
**Fecha:** 2026-08-09
**Método:** nombres, tamaños, manifests/checksums y hashes focales; sin abrir
VALIDATION/TEST/OOS ni interpretar datasets sellados.

## Totales y migración

| Árbol | Archivos | Bytes antes | Destino | Resultado |
|---|---:|---:|---|---|
| `crypto-futures-quant-lab-data` | 58,658 | 41,396,607,648 | `TradingData\External\crypto-futures-quant-lab-data` | movido; conteo/tamaño idénticos |
| `repository-local` | 3,134 | 585,534,953 | `TradingData\External\crypto-futures-quant-lab-repository-local` | movido; conteo/tamaño idénticos |
| **Total** | **61,792** | **41,982,142,601** | `C:\Users\israe\Desktop\TradingData` | **sin pérdida; mismo total después** |

La ruta antigua del primer árbol quedó como junction, por lo que no constituye
una segunda copia física. El segundo árbol no tiene junction por el contrato de
confinamiento de rutas.

Verificación post-migración: coincidieron con los fingerprints congelados el
manifest B24 (`4d93e958...`), el manifest del colector B26 (`2d1d0542...`), el
data gate B33 (`f3b9cca9...`) y el panel report B33 (`b89844fa...`).

## Datasets y clases principales

| Superficie | Tamaño / archivos | Fuente, cobertura y formato | Clase / fingerprint |
|---|---:|---|---|
| B2 aggTrades | 8,776,987,927 B / 99 | Binance USD-M, BTC/ETH, archivos ZIP oficiales y CSV 1m derivados | raw + curado; `b2_aggtrades_180d_edc849c445b1de26` |
| B24 multiyear | 1,363,475,667 B / 14,238 | Binance USD-M, 40 símbolos, 15m, 2020-01..2026-06 | raw + panel; `b24_multiyear_c5837d35e1ebe8836e05`; VALIDATION/TEST sellados |
| B26 raw | 649,728,885 B / 15,092 | Binance metrics y BVOL públicos, ZIP/JSONL.GZ | raw; manifests B26 preservados |
| B26 collector | 15,751,913,406 B / 92 | streams públicos BTC/ETH/SOL/BNB, segmentos JSONL.GZ | evidencia raw única; manifest SHA-256 `2d1d0542...` |
| B27.2R | 35,569,610 B / 31 | decisiones/ledger más cuarentenas, 2026-07-30..31 | evidencia única defectuosa; `B27.2R-20260730T034500Z-12655b2bdb4d` |
| B29 event panel | 3,870,961,329 B / 531 | Binance público, BTC/ETH, 42 días de 2026, raw + panel 5s | `b29_event_5s_a4aa3c39ed7fa465`; source SHA-256 `07e45564...` |
| B31 isolated panel | 348,639,620 B / 133 | Binance, BTC/ETH, 1m/funding, 2019-09..2024-12 | raw + panel; source SHA-256 `b23129f3...` |
| B33 futures panel | 1,004,744,797 B / 18,961 | Binance, 10 símbolos, 5m, 2021-12..2026-06 | raw + NPZ; `b33_public_futures_panel_2021-12_2026-06` |
| `repository-local/data` | 488,784,607 B / 3,055 | Binance USD-M y muestras OKX; raw, normalized y derivados Track A | mixto; manifests de snapshot/lineage preservados |

Los demás bytes son caches, ledgers, resultados, runtime y evidencia generada;
no se clasificaron como descargas compartibles ni se borraron.

## Duplicados y preservación

- Comparación SHA-256 focal B26/B33, métricas Binance 2021-2024: 11,270
  pares exactos, 129,707,135 bytes redundantes, 0 discrepancias.
- No se eliminaron: ambos árboles están ligados a manifests, rutas y conteos
  congelados. Deduplicarlos o convertirlos en hardlinks alteraría evidencia para
  una ganancia pequeña frente al riesgo de reconstrucción.
- No se borró ningún dataset. Splits sellados, datos 2026, cuarentenas, archivos
  parciales, caches y elementos de procedencia incierta se preservaron.
- `Trading_Antigravity_Audit_20260729_175945` se preservó fuera del repo: no es
  Git, contiene 61 archivos / 349,802 bytes de auditoría potencialmente valiosa.

Referencias de procedencia: `artifacts/legacy_final_export/DATA_POINTERS.json` y
los manifests dentro de cada superficie migrada.
