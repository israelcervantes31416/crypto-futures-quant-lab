# Roadmap de automatización intradía (Track B)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** único roadmap operativo principal (Track B): secuencia de gates B0–B10 del track intradía
**Autoridad:** realineación intradía 2026-07-17 (USER)
**Última revisión:** 2026-07-17
**Sustituye:** ninguno
**No contiene:** implementación, parámetros congelados ni autorizaciones

Cada gate: objetivo · entregables · entrada · salida · riesgo · evidencia ·
decisión humana · prohibido. Nada se implementa en esta tarea (documental).

**Estado de gates (B0.1, 2026-07-17):** **B0 COMPLETADO** · **B1 ACTUAL /
SIGUIENTE** · **B2–B10 PENDIENTES** (cada uno bloqueado hasta cerrar el gate
previo). Este es el **único roadmap operativo principal**; `docs/core/ROADMAP.md`
(gates G0–G10) es **histórico de Track A**, no operativo.

## B0 — Realineación y limpieza — **COMPLETADO**
- **Objetivo:** reorientar el repo a intradía; preservar Track A; limpiar ruido.
- **Entregables:** README/charter/tracks/roadmap/mapas; ramas y snapshots
  archivados; índices actualizados.
- **Entrada:** main limpio, Track A pausado y preservado.
- **Salida:** este mandato fusionado; próximo paso B1.
- **Riesgo:** perder evidencia. **Evidencia:** tags/archive, validator PASS.
- **Decisión humana:** aprobar realineación. **Prohibido:** implementar motor.

## B1 — Especificación de mercado, horizonte y riesgo — **ACTUAL / SIGUIENTE**
- **Objetivo:** fijar frecuencia, horizonte, universo y límites de riesgo.
- **Entregables:** especificación ratificada y decisiones abajo cerradas.
- **Entrada:** B0 hecho. **Salida:** spec congelada por acto USER.
- **Riesgo:** sobreajustar el diseño a intuiciones. **Evidencia:** ADR nuevas.
- **Decisión humana:** ratificar cada parámetro. **Prohibido:** usar datos para
  elegir parámetros tras observar desempeño.

## B2 — Datos intradía y microestructura
- **Objetivo:** datos 1m point-in-time, spread/funding/velas, calidad y gaps.
- **Entregables:** contrato de datos intradía, adquisición local, manifests/hash.
- **Entrada:** B1. **Salida:** dataset verificado por hash, fuera de Git.
- **Riesgo:** look-ahead/survivorship. **Evidencia:** cobertura y calidad.
- **Decisión humana:** fuente/venue. **Prohibido:** proxies o backfills favorables.

## B3 — Backtester event-driven
- **Objetivo:** simulador causal por evento (órdenes, fills, latencia, costos).
- **Entregables:** motor event-driven + oráculos sintéticos + tests.
- **Entrada:** B2. **Salida:** paridad sintética y no-look-ahead auditados.
- **Riesgo:** fills irreales. **Evidencia:** tests de causalidad/costos.
- **Decisión humana:** supuestos de ejecución. **Prohibido:** economía real.

## B4 — Estrategias candidatas y benchmarks
- **Objetivo:** familias de señal intradía y benchmarks (incl. Track A régimen).
- **Entregables:** catálogo de estrategias y benchmarks preinscritos.
- **Entrada:** B3. **Salida:** hipótesis preinscritas. **Riesgo:** p-hacking.
- **Evidencia:** preinscripción. **Decisión humana:** hipótesis primaria.
- **Prohibido:** seleccionar tras ver resultados.

## B5 — Selección y validación fuera de muestra
- **Objetivo:** evaluar en development, validar OOS, test bloqueado.
- **Entregables:** protocolo de partición/validación intradía, clasificación.
- **Entrada:** B4. **Salida:** clasificación reproducible y auditada.
- **Riesgo:** fuga de test. **Evidencia:** auditoría independiente.
- **Decisión humana:** apertura del test. **Prohibido:** repetir por resultado.

## B6 — Testnet automatizado
- **Objetivo:** ejecución automatizada en testnet, reconciliación.
- **Entregables:** adapter testnet, catálogo de divergencias, sin secretos en Git.
- **Entrada:** B5 PASS. **Salida:** reconciliación estable. **Riesgo:** drift
  backtest/testnet. **Evidencia:** logs reconciliados. **Decisión humana:**
  habilitar testnet. **Prohibido:** dinero real.

## B7 — Shadow live
- **Objetivo:** decisiones en vivo sin órdenes, comparadas con mercado real.
- **Entregables:** track record shadow con costos imputados.
- **Entrada:** B6. **Salida:** desempeño shadow documentado. **Riesgo:**
  latencia/quotes. **Evidencia:** calendario preinscrito. **Decisión humana:**
  iniciar shadow. **Prohibido:** enviar órdenes.

## B8 — Capital real mínimo supervisado
- **Objetivo:** operar capital muy pequeño con kill switch.
- **Entregables:** controles de riesgo en vivo, límites duros, bitácora.
- **Entrada:** B7 positivo. **Salida:** desempeño neto con capital mínimo.
- **Riesgo:** pérdida real. **Evidencia:** P&L neto auditable. **Decisión
  humana:** autorizar capital + monto. **Prohibido:** escalar sin evidencia.

## B9 — Producción autónoma limitada
- **Objetivo:** operación autónoma con límites y supervisión de riesgo.
- **Entregables:** despliegue con monitoreo, alertas y kill switch.
- **Entrada:** B8 estable. **Salida:** operación limitada estable. **Riesgo:**
  fallo operativo. **Evidencia:** uptime/PnL/drawdown. **Decisión humana:**
  autorizar producción limitada. **Prohibido:** sobreapalancar.

## B10 — Escalamiento y retiros controlados
- **Objetivo:** escalar capital de forma reversible y retirar ganancias.
- **Entregables:** política de escalamiento/retiro y separación de capital.
- **Entrada:** B9 con track record. **Salida:** escalamiento gradual. **Riesgo:**
  degradación al escalar. **Evidencia:** desempeño por nivel. **Decisión
  humana:** cada salto de tamaño. **Prohibido:** usar capital familiar.

## Decisiones OPEN que B1 debe dejar preparadas

5m vs 15m; datos base 1m; holding típico; holding máximo; hora/regla de cierre;
nº máximo de trades diarios; riesgo por trade; pérdida diaria máxima; exposición
máxima; apalancamiento máximo; universo; familias de estrategia; benchmark;
criterio de rentabilidad; criterio de abandono. **Todas OPEN**; ninguna se
congela en esta tarea.
