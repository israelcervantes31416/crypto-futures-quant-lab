> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/specs/COST_AND_FUNDING_MODEL.md`.

# Especificación del modelo de costos — futuros de criptomonedas

**Versión:** v1.2 · 2026-07-12 · **Estado:** especificación conceptual; sin parámetros ratificados.
**Propósito:** inventario de costos que el futuro backtester DEBE modelar, qué datos exige cada uno y con qué granularidad puede simularse honestamente. Ningún número de este documento es una calibración; toda cifra se calibrará contra el venue elegido (O-18) y se ratificará en O-14.

## 1. Inventario de costos

| # | Costo | Descripción | Se modela con | Riesgo si se omite |
|---|---|---|---|---|
| 1 | Maker fee | comisión por orden pasiva (a veces negativa/rebate por tier) | tabla de fees del venue, fechada | sobreestimar viabilidad de estrategias pasivas |
| 2 | Taker fee | comisión por orden agresiva; en perps suele ser el costo dominante por trade | ídem | inflar retorno neto de estrategias activas |
| 3 | Spread | mitad del bid–ask al cruzar | top of book; con OHLCV solo aproximable con supuestos conservadores | subestimar costo en monedas ilíquidas y horas muertas |
| 4 | Slippage | deslizamiento entre precio de decisión y fill | trades/L2; con OHLCV requiere supuesto de estrés declarado | fills imposibles en velas de baja liquidez |
| 5 | Market impact | mover el libro con tamaño propio | L2 + volumen; irrelevante a tamaño hipotético pequeño, obligatorio declarar el umbral | capacidad ficticia |
| 6 | Queue position | probabilidad de fill de órdenes pasivas | L2 con secuencia de eventos; NO simulable con velas | maker fills optimistas (mirar §4) |
| 7 | Latencia | retraso decisión→orden→fill | timestamps propios + supuesto; crítico ≤5m | lookahead operativo |
| 8 | Partial fills / rechazos | fills parciales, rechazos por límites | reglas del venue + L2 | P&L de trades que no habrían existido |
| 9 | **Funding** | pago periódico entre longs y shorts en perpetuos; puede dominar el P&L de posiciones mantenidas | funding history oficial del venue (por intervalo) | error de primer orden en perps: estrategia "rentable" que paga funding constantemente |
| 10 | Basis / roll | en futuros con vencimiento: convergencia y costo de rolar | precios de contratos consecutivos | P&L fantasma al empalmar contratos |
| 11 | Costo de oportunidad del colateral | colateral inmovilizado no rinde; en coin-margined el colateral mismo es volátil | tasa de referencia declarada + precio del colateral | comparaciones bruto/neto inconsistentes |
| 12 | Liquidation fee | fee punitiva al liquidarse | specs del venue | subestimar la cola de pérdidas |
| 13 | Maintenance margin | margen mínimo; define distancia a liquidación | specs por tier de tamaño | riesgo de ruina invisible |
| 14 | ADL | auto-deleveraging: cierre forzoso contra tu posición ganadora | reglas del venue; solo modelable como escenario | cola de riesgo no modelada |
| 15 | Costos de conversión | entrar/salir del colateral (MXN→stablecoin, spot↔margen) | fees de conversión del venue | fricción real del ciclo completo |
| 16 | Downtime / rate limits | ventanas sin poder operar; throttling de API | histórico de incidentes + límites documentados | estrategias que exigen disponibilidad perfecta |

## 2. Qué puede modelarse honestamente con cada granularidad de datos

| Datos disponibles | Costos modelables con honestidad | Costos NO modelables (requieren supuesto declarado o datos mejores) |
|---|---|---|
| OHLCV (klines) + funding history | 1, 2, 9, 10, 13 (con specs), 11 | 3–8 solo con supuestos conservadores fijos; 6 imposible |
| + trades (tick) | añade 3 (spread efectivo aproximado), 4 (slippage contra trades reales), 7 parcial | 6 sigue no confiable |
| + top of book (L1) | añade 3 exacto en el timestamp, 4 mejor | 5, 6 aproximados |
| + L2 order book | añade 5, 6, 8 con modelo de cola | riesgo de sobre-ingeniería en MVP |
| + liquidations feed | escenarios de cascada y estrés de 12–14 | — |

**Regla derivada (para O-09/O-14):** una frecuencia solo es elegible si TODOS sus costos de primer orden son modelables con los datos presupuestados. Con OHLCV+funding (costo $0) son honestamente evaluables señales diarias y probablemente 4h con supuestos conservadores; 15m/5m exigen trades como mínimo; **el scalping no puede evaluarse honestamente solo con velas OHLCV** porque su P&L depende del spread instantáneo, la posición en cola, la latencia y los fills parciales — información que las velas destruyen por agregación (§1 filas 3–8).

## 3. Requisitos para el backtester (D-12, futuro)

1. Todo costo es una **interfaz versionada** con parámetros explícitos y fechados (nunca constantes enterradas).
2. Identidad contable obligatoria: `P&L_neto = P&L_bruto − Σ costos_i`, verificable por prueba automática.
3. Sensibilidad obligatoria: reportar resultados bajo al menos costo base / adverso / estrés (multiplicadores ratificados en O-14).
4. Funding se contabiliza por intervalo oficial del venue en el timestamp correcto, no prorrateado por vela arbitraria.
5. Doble conteo prohibido: spread y slippage deben definirse de forma disjunta y documentada.
6. Golden datasets (PR-07) incluyen casos de costos: estrategia de retorno bruto cero debe terminar con P&L = −Σ costos exactamente.
