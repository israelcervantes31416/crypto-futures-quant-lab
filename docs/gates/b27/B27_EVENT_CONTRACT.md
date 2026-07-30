# B27 — contrato de eventos

**Estado:** ACTIVE_CONTRACT
**Canónico para:** definición del evento de cuarto de hora y de su ventana causal
**Autoridad implementada:** [`b27flow/contracts.py`](../../../b27flow/contracts.py),
[`b27flow/features.py`](../../../b27flow/features.py)
**Última revisión:** 2026-07-29

## 1. Definición del evento

Un evento es un **borde de cuarto de hora UTC**: minuto ∈ {00, 15, 30, 45},
segundo 0, microsegundo 0, en el reloj del exchange. `quarter_hour_boundaries`
alinea cualquier intervalo a esa rejilla y no inventa bordes fuera de ella.

## 2. Ventana de observación

```text
[t0 − 300 s, t0]   flujo agresivo, profundidad, liquidaciones
[t0 − 1800 s, t0]  estado de volatilidad (retornos de mid por minuto)
[t0 − 1800 s, t0]  muestras REST de open interest y premium index
```

Toda entrada con `exchange_time_ms > t0` queda fuera por construcción. Una prueba
inyecta un trade gigante en `t0 + 1 ms` y verifica que **ninguna** feature cambia.

## 3. Retardo de publicación y sello temporal de la decisión

- Retardo de publicación congelado: 1 000 ms.
- Sello de decisión: `t0 + 1 000 ms`.
- Las features se calculan con datos ≤ t0 y sólo se consideran disponibles en el
  sello de decisión. Ninguna decisión puede fecharse antes.

## 4. Referencias de ejecución

| Referencia | Regla |
|---|---|
| Entrada | primer `bookTicker` con `exchange_time_ms ≥` sello de decisión |
| Salida primaria | primer `bookTicker` con `exchange_time_ms ≥ t0 + 14 400 s` |
| Diagnósticos | horizontes 3 600 s y 7 200 s, sólo diagnóstico |

Si alguna referencia no existe en el registro, el round trip queda
`UNSETTLED_MISSING_REFERENCE`: no se interpola ni se asume fill.

## 5. Elegibilidad del evento

Un evento es elegible sólo si, a la vez:

1. el horizonte primario termina antes del buffer de forced-flat del mismo día UTC
   (segundo 86 340) — si no, `HORIZON_CROSSES_DAY_BOUNDARY`;
2. el libro del símbolo es válido (sin gap de secuencia pendiente);
3. `bookTicker` y `depthUpdate` no exceden 2 000 ms de antigüedad;
4. la cobertura de trades en la ventana es ≥ 0.9 de sus segundos;
5. el spread relativo en el borde es ≤ 0.0005;
6. todas las features requeridas son finitas.

Cada fallo produce una razón de abstención explícita, no un valor por defecto.

## 6. Sin overnight

El contrato prohíbe cruzar el fin del día UTC: los bordes desde las 20:00Z en
adelante se abstienen para el horizonte de cuatro horas. La integración futura en
runtime hereda esa regla; ninguna posición puede quedar abierta al cierre del día
operativo.

## 7. Sincronización entre streams

Cada feature usa la **última muestra causal de su propio stream**, nunca una
muestra futura de otro. Los relojes no se mezclan: la comparación de antigüedad
siempre se hace contra `t0` en el reloj del exchange.
