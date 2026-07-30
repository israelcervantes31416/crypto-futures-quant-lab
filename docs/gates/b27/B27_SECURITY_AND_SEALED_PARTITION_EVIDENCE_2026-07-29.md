# B27 — evidencia de seguridad y de particiones selladas (2026-07-29)

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** ausencia de red, credenciales y órdenes en B27, y estado de las
particiones selladas
**Última revisión:** 2026-07-29

## 1. Superficie de red, credenciales y órdenes

`b27flow` se escanea estáticamente en sus 7 módulos contra 17 tokens prohibidos:
clientes de socket, `urllib`, `http.client`, `requests` y WebSocket; los esquemas
de URL http y ws seguros; cabeceras y parámetros de credencial (clave de API,
`X-MBX-APIKEY`, listen key, parámetro de firma); y las rutas REST de órdenes,
leverage y tipo de margen de la API de futuros, además del parámetro de orden
nueva. Los tokens se ensamblan por fragmentos en
`b27flow.reader.FORBIDDEN_SOURCE_TOKENS` para que ningún literal de endpoint de
órdenes entre al repositorio ni siquiera dentro del propio escáner. Resultado:
**limpio**, cero hallazgos (`b27flow.reader.network_and_order_free_report`).

`ShadowRunner` no expone ningún método invocable cuyo nombre contenga `send`,
`submit`, `transmit`, `place`, `cancel`, `order`, `sign`, `auth`, `credential` o
`apikey`. Cada fila de decisión y de ledger lleva `orders_transmitted: 0` y
`authenticated_calls: 0`, y la contabilidad diaria repite ambos contadores.

Hashes de los módulos auditados:

| Módulo | SHA-256 |
|---|---|
| `b27flow/__init__.py` | `9f5c5e7c4f26a83f23f20e2cbced3d3f81a432dd4c21d13fb2a14fbf5cc162f1` |
| `b27flow/contracts.py` | `719fbc376710d8b3723118f9ae0765a10fa1352134af15113b16bb1caa5a3153` |
| `b27flow/coverage.py` | `70b97ef8456973ec0ae8648f251a72d71eef65d44274bef062649609ec5dd757` |
| `b27flow/decision.py` | `9c72064ade9c68f52f096f9e7e33adc1ee629a402c36f64f67fd16987ff016a3` |
| `b27flow/features.py` | `c9f12303af2fde7070d4bbe3735d7fec1ca1779ee7b6104c7eb62d163a2bd564` |
| `b27flow/reader.py` | `73d64fd1a2c94d16f362fccf4f22e6c3abfd1a3eb5f878a1d13502ae091e5743` |
| `b27flow/shadow.py` | `ca229a4c8f964c3648abc6192f2e6b8d2661e6e5af8b163fb56c97c3506d5e16` |

## 2. Colector: sólo lectura

La auditoría de cobertura leyó segmentos y logs del colector y **no escribió nada**
en su raíz. No se abrió ninguna conexión: los eventos provienen del registro que el
colector ya había persistido. La instancia en ejecución sigue declarando
`public_only=true`, `credentials_used=false`, `order_transmission=false`.

No se ejecutó `collector_start.ps1` ni `collector_stop.ps1`; la instancia única y
su lock no fueron tocados.

## 3. Particiones selladas

| Partición | Estado verificado |
|---|---|
| Confirmación prospectiva B27 (2026-08-28T04:00Z → 2026-09-25T04:00Z) | **SELLADA E INTACTA**; el lector lanza `B27SealedPartitionError` ante cualquier fila con `exchange_time_ms` dentro del intervalo; no existe registro de apertura |
| VALIDATION / TEST / OOS de B24-B25 | no leídos por B27; `sealed_splits_opened=[]` en la evidencia terminal, sin registro de unseal |
| Evidencia terminal B25 | `B25_PROTOCOL_FREEZE.json` `20bb9c78…`, `B25_TRAIN_RESULT.json` `286ac92c…` sin cambios |
| Evidencia terminal B26 | `confirmation_2/B26_PROTOCOL_FREEZE.json` `31b06f4b…`, `B26_CONFIRMATION_2_TRAIN_RESULT.json` `211f98cf…` sin cambios |
| Fuentes económicas congeladas B25 | 21 de 21 coinciden con `code_hashes`; el gate canónico lo verifica en cada corrida |

Pruebas que fijan estos hechos: `tests/test_b27_prospective_foundation.py`
(`SealedPartitionTests`), `tests/test_frozen_sources.py`.

## 4. Lo que esta misión no hizo

- No transmitió órdenes ni abrió Demo o mainnet.
- No leyó credenciales ni usó endpoints autenticados.
- No modificó el runtime B21.3.4.
- No modificó `b26engine/collector.py` ni ninguna evidencia congelada B25/B26.
- No abrió la partición prospectiva de confirmación ni ningún split sellado.
