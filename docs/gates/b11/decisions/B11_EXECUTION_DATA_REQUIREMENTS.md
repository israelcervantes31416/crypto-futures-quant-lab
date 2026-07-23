# B11-B — Requisitos de datos de ejecución pasiva (previo a cualquier autorización)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** requisitos de disponibilidad de datos que condicionan la etapa B11-B.
**Autoridad:** mandato USER B11 2026-07-23; contrato B11.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** autorización de B11-B, descargas, modelos ni resultados.

## DECISIÓN — Comprobación previa obligatoria

Antes de autorizar o implementar B11-B se **comprobará la disponibilidad real
de datos** para estimar, con base empírica y point-in-time, cada uno de:

1. **fill probability** (probabilidad de ejecución de una orden pasiva);
2. **time-to-fill** (distribución del tiempo hasta el fill);
3. **partial fills** (fills parciales y su fracción);
4. **cancelaciones** (tasas y latencia de cancel/replace);
5. **adverse selection** (movimiento adverso condicionado al fill);
6. **spread** (distribución real, no proxy fijo);
7. **queue uncertainty** (incertidumbre de posición en cola).

## LIMITACIÓN — Lo que NO es estimable con lo que hay

- **No** se estimarán esos elementos sólo con barras 15m (el dataset B10 no
  contiene libro ni trades individuales).
- **No** se afirmará posición exacta de cola sin datos **Level 3** (order-by-
  order), que no están disponibles públicamente; cualquier modelo de cola será
  explícitamente aproximado y conservador.

## PENDIENTE — Fuentes por evaluar (disponibilidad, cobertura, costo de adquisición)

| Fuente | Aporta | Estado |
|---|---|---|
| aggTrades | trades agregados con lado agresor → adverse selection, intensidad | por evaluar |
| bookTicker | mejor bid/ask → spread real, mid, touch | por evaluar |
| depth snapshots | profundidad L2 → colas aproximadas, impacto | por evaluar |
| mark price | referencia de valoración/funding | disponible (B10) |
| trades | tape fino → time-to-fill vía cruce de precio | por evaluar |
| barras 1m | granularidad intermedia → cotas de fill por rango | por evaluar |

## DECISIÓN — Elementos obligatorios del futuro modelo B11-B

El modelo de ejecución pasiva, cuando se autorice, deberá considerar:

- post-only rejection (orden rechazada por cruzar);
- no-fill (la orden nunca ejecuta dentro del horizonte);
- partial fill (ejecución fraccionaria);
- timeout (expiración de la intención);
- cancel/replace (re-cotización con costo y latencia);
- adverse selection (fills sesgados hacia movimientos en contra);
- fallback taker **limitado** (con su costo completo y presupuesto acotado);
- fees/rebates **point-in-time** (sin asumir tiers no vigentes);
- spread realista (distribución empírica, no constante optimista);
- oportunidad perdida (P&L de las señales no ejecutadas).

## Regla dura

**Un escenario maker optimista nunca podrá producir PASS.** Cualquier PASS
futuro exigirá que el caso base incluya no-fill, adverse selection y fallback
taker limitado con parámetros congelados antes de observar resultados.
