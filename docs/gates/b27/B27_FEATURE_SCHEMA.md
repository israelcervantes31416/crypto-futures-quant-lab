# B27 — esquema de features

**Estado:** ACTIVE_CONTRACT
**Canónico para:** definición, timestamp y regla de publicación de cada feature
**Autoridad implementada:** [`b27flow/features.py`](../../../b27flow/features.py)
**Última revisión:** 2026-07-29

Todas las features son deterministas y reconstruibles: la misma entrada, en
cualquier orden de llegada, produce los mismos valores. Una prueba invierte el
orden de las filas y compara igualdad exacta.

| Feature | Requerida | Definición | Timestamp que la sitúa | Regla de publicación |
|---|---:|---|---|---|
| `signed_aggressive_flow` | sí | suma de notional firmado de `aggTrade` en [t0−300 s, t0]; signo −1 si el comprador es maker (`m=true`), +1 si no | `T` del trade | disponible en t0 + 1 000 ms |
| `order_flow_imbalance` | sí | (notional comprador − vendedor) / (comprador + vendedor) | `T` del trade | disponible en t0 + 1 000 ms |
| `depth_imbalance` | sí | (notional bid top 20 − ask top 20) / suma, en el último `depthUpdate` no viejo ≤ t0 | `E` del depth | disponible en t0 + 1 000 ms |
| `pressure_to_capacity` | sí | `signed_aggressive_flow` / notional del lado contrario del top 20 | derivada | disponible en t0 + 1 000 ms |
| `relative_spread` | sí | (ask − bid) / mid del último `bookTicker` ≤ t0 | `T` del bookTicker | disponible en t0 + 1 000 ms |
| `volatility_state` | sí | desviación estándar de retornos log de mid por minuto en [t0−1800 s, t0] | `T` del bookTicker | disponible en t0 + 1 000 ms |
| `liquidation_intensity` | no | suma de `ap × q` de `forceOrder` en la ventana | `E` del forceOrder | ausente ⇒ marcada faltante, **no cero** |
| `open_interest_change` | no | último OI ≤ t0 dividido por el OI ≤ t0 − 900 s, menos 1 | `time` del poll REST | máx. 900 s de antigüedad |
| `funding_state` | no | `lastFundingRate` del último `premiumIndex` ≤ t0; `seconds_to_funding` como diagnóstico | `time` del poll REST | máx. 900 s de antigüedad |

## Normalización

Z-score causal expandido por símbolo y feature, con momentos de Welford. El
z-score de un evento se calcula **antes** de que ese mismo evento actualice los
momentos, así que ninguna decisión usa su propia observación. Warmup congelado:
500 eventos por símbolo antes de permitir una acción distinta de FLAT.

## Estado del mecanismo

`signed_aggressive_flow`, `order_flow_imbalance` y `pressure_to_capacity` dependen
de `aggTrade`, que hoy **no está en el registro durable** (ver la matriz de
capacidades). Mientras esa puerta no pase, todo evento se abstiene con
`INSUFFICIENT_TRADE_COVERAGE`. El esquema está implementado y probado con fixtures
sintéticas en el esquema exacto del colector; no se ha calculado ninguna feature
sobre datos prospectivos porque la colección prospectiva no ha comenzado.
