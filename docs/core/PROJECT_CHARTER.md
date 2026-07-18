# Carta del proyecto (PROJECT_CHARTER)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** propósito, éxito, principios, tracks y gobierno del proyecto
**Autoridad:** USER (realineación intradía 2026-07-17)
**Última revisión:** 2026-07-17
**Sustituye:** ninguno
**No contiene:** parámetros científicos, resultados ni estado de gate detallado

## 1. Propósito

Desarrollar un sistema automatizado de trading intradía de futuros cripto que
busque rentabilidad neta real, protegiendo el capital.

## 2. Misión

Buscar rentabilidad neta mediante evidencia estadística, ejecución disciplinada
y control estricto del riesgo.

## 3. Visión

Una plataforma personal confiable de trading automatizado intradía, con track
record verificable, capaz de escalar gradualmente hasta ser potencialmente una
fuente sostenible de ingresos.

## 4. Objetivo económico

Expectativa neta positiva tras comisiones, spread, slippage, funding y
latencia; drawdown y riesgo de ruina controlados; estabilidad fuera de muestra.

## 5. Definición de éxito (progresiva, no solo PASS científico)

Requiere acumulativamente: expectativa neta positiva; rendimiento después de
todos los costos; drawdown controlado; estabilidad fuera de muestra; riesgo de
ruina aceptable; ejecución correcta en tiempo real; track record testnet/shadow;
desempeño con capital real pequeño; y capacidad de escalar sin degradación
grave. Ningún PASS metodológico equivale por sí mismo a rentabilidad.

## 6. Principios

Rentabilidad neta y supervivencia del capital priman; investigación y auditoría
son medios; sin look-ahead, costos incompletos ni datos dudosos; no repetir un
resultado económico para obtener uno más favorable; bot automatizado desde el
inicio; intradía de minutos a horas (no HFT); capital familiar separado del
experimental; escalamiento progresivo y reversible; controles que protegen
capital, no burocracia.

## 7. Restricciones de riesgo

Overnight prohibido por defecto; límites de riesgo por trade, pérdida diaria,
exposición y apalancamiento a fijar en B1; kill switches y control de drawdown
obligatorios antes de capital real.

## 8. Política de automatización

Señal → sizing → ejecución → gestión → cierre, automatizado y event-driven. La
supervisión humana es de riesgo, autorización de gate y kill switch, no
decisión trade a trade. No hay fase obligatoria de trading discrecional manual.

## 9. Separación de capital

El capital de necesidades familiares se mantiene en libros aparte y nunca se
usa como capital experimental de trading.

## 10. Política de escalamiento

Progresivo y reversible: testnet → shadow → capital real mínimo → producción
limitada → escalamiento. Cada salto exige evidencia de desempeño neto y
estabilidad, y un acto humano; cualquier degradación revierte el nivel.

## 11. No objetivos

Trading discrecional manual como fase obligatoria; HFT de segundos/microsegundos;
prometer ingresos inmediatos; sobreapalancamiento; usar gastos familiares como
capital experimental; optimizar documentación como fin en sí; crear un segundo
repositorio antes de tener un motor de ejecución estable.

## 12. Tracks

- **Track A — TSMOM 4h (G0–G6):** PAUSADO; benchmark/infra reutilizable
  ([TRACK_A_TSMOM_STATUS](../tracks/TRACK_A_TSMOM_STATUS.md)).
- **Track B — Intradía automatizado:** principal
  ([TRACK_B_INTRADAY_CHARTER](../tracks/TRACK_B_INTRADAY_CHARTER.md)).

## 13. Gobierno técnico mínimo

Gates con criterios de entrada/salida; decisiones científicas ratificadas por
el USER; frozen inmutables; auditoría independiente antes de consumir
presupuestos irreversibles; validadores y tests como puerta de commit; sin
force-push a historia publicada.

## 14. Criterios para crear un repositorio de producción

Solo tras un motor de ejecución event-driven estable y auditado, track record
testnet+shadow positivo, controles de riesgo probados y un acto humano
explícito. No antes.
