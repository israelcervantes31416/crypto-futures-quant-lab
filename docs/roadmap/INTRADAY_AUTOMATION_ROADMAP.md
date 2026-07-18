# Roadmap de automatización intradía (Track B)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** único roadmap operativo principal (Track B): secuencia de gates B0–B10 del track intradía
**Autoridad:** realineación intradía 2026-07-17 y apertura B2 2026-07-18 (USER)
**Última revisión:** 2026-07-18
**Sustituye:** ninguno
**No contiene:** implementación, parámetros congelados ni autorización de gates posteriores

Cada gate: objetivo · entregables · entrada · salida · riesgo · evidencia ·
decisión humana · prohibido. B1 sigue siendo una formalización documental. La
apertura B2 autoriza datos públicos, no motor, backtests ni ejecución.

**Estado de gates (B2, 2026-07-18):** **B0 COMPLETADO** · **B0.1 COMPLETADO** ·
**B1 COMPLETADO** · **B2 ACTUAL / AUTORIZADO** para datos públicos ·
**B3–B10 PENDIENTES**. Este es el **único roadmap operativo
principal**; `docs/core/ROADMAP.md` (gates G0–G10) es **histórico de Track A**,
no operativo.

## B0 — Realineación y limpieza — **COMPLETADO**
- **Objetivo:** reorientar el repo a intradía; preservar Track A; limpiar ruido.
- **Entregables:** README/charter/tracks/roadmap/mapas; ramas y snapshots
  archivados; índices actualizados.
- **Entrada:** main limpio, Track A pausado y preservado.
- **Salida:** este mandato fusionado; próximo paso B1.
- **Riesgo:** perder evidencia. **Evidencia:** tags/archive, validator PASS.
- **Decisión humana:** aprobar realineación. **Prohibido:** implementar motor.

## B0.1 — Consolidación canónica — **COMPLETADO**
- **Objetivo:** eliminar ambigüedad entre el roadmap histórico Track A y Track B.
- **Entregables:** canon, índices, estado y guard focal coherentes.
- **Entrada:** B0. **Salida:** B1 como única transición de diseño.
- **Riesgo:** reactivar gates históricos. **Evidencia:** guard B0.1.
- **Decisión humana:** aprobar canon. **Prohibido:** alterar el snapshot Track A.

## B1 — Especificación de mercado, horizonte y riesgo — **COMPLETADO**
- **Objetivo:** fijar frecuencia, horizonte, universo y límites de riesgo.
- **Entregables:** spec/config/schema focales, ratificación y B1-ADR-01…05.
- **Entrada:** B0/B0.1 hechos. **Salida:** contrato B1 formalizado por acto USER.
- **Riesgo:** sobreajustar el diseño a intuiciones. **Evidencia:** ADR nuevas.
- **Decisión humana:** completada 2026-07-17. **Prohibido:** usar datos para
  elegir parámetros tras observar desempeño o interpretar B1 como autorización B2.

## B2 — Datos intradía y microestructura — **ACTUAL / AUTORIZADO**
- **Objetivo:** datos 1m point-in-time, spread/funding/velas, calidad y gaps.
- **Entregables:** contrato de datos intradía, adquisición local, manifests/hash.
- **Entrada:** SATISFECHA por B1 formalizado + focal PASS + acto USER 2026-07-18
  que confirmó elegibilidad Binance-MX/Futures/API y abrió B2.
- **Salida:** dataset verificado por hash, fuera de Git.
- **Riesgo:** look-ahead/survivorship. **Evidencia:** cobertura y calidad.
- **Decisión humana:** completada 2026-07-18 para Binance y datos públicos.
  **Prohibido:** proxies o backfills favorables, backtests, señales o ejecución.
- **Progresión B2:** **B2.1** REST foundation (COMPLETADO) · **B2.2**
  historical bars and continuity (IMPLEMENTADO Y DATASET LOCAL VERIFICADO:
  43,200+43,200 barras, 44+44 páginas, cero gaps/duplicados) · **B2.3a**
  mark/index/funding + snapshots bookTicker/premiumIndex (COMPLETADO Y DATASET
  LOCAL VERIFICADO: cuatro series de 43,200, funding válido para ambos símbolos,
  cuatro snapshots y cero gaps/duplicados mark/index) · **B2.3b** aggTrades
  (ACTUAL/PENDIENTE; B2.3 global NO completado) · **B2.4** live public streams
  and quality closure (PENDIENTE, no actual). B3–B10 sin cambios.

## B3 — Backtester event-driven — **PENDIENTE**
- **Objetivo:** simulador causal por evento (órdenes, fills, latencia, costos).
- **Entregables:** motor event-driven + oráculos sintéticos + tests.
- **Entrada:** B2. **Salida:** paridad sintética y no-look-ahead auditados.
- **Riesgo:** fills irreales. **Evidencia:** tests de causalidad/costos.
- **Decisión humana:** supuestos de ejecución. **Prohibido:** economía real.

## B4 — Estrategias candidatas y benchmarks — **PENDIENTE**
- **Objetivo:** familias de señal intradía y benchmarks (incl. Track A régimen).
- **Entregables:** catálogo de estrategias y benchmarks preinscritos.
- **Entrada:** B3. **Salida:** hipótesis preinscritas. **Riesgo:** p-hacking.
- **Evidencia:** preinscripción. **Decisión humana:** hipótesis primaria.
- **Prohibido:** seleccionar tras ver resultados.

## B5 — Selección y validación fuera de muestra — **PENDIENTE**
- **Objetivo:** evaluar en development, validar OOS, test bloqueado.
- **Entregables:** protocolo de partición/validación intradía, clasificación.
- **Entrada:** B4. **Salida:** clasificación reproducible y auditada.
- **Riesgo:** fuga de test. **Evidencia:** auditoría independiente.
- **Decisión humana:** apertura del test. **Prohibido:** repetir por resultado.

## B6 — Testnet automatizado — **PENDIENTE**
- **Objetivo:** ejecución automatizada en testnet, reconciliación.
- **Entregables:** adapter testnet, catálogo de divergencias, sin secretos en Git.
- **Entrada:** B5 PASS. **Salida:** reconciliación estable. **Riesgo:** drift
  backtest/testnet. **Evidencia:** logs reconciliados. **Decisión humana:**
  habilitar testnet. **Prohibido:** dinero real.

## B7 — Shadow live — **PENDIENTE**
- **Objetivo:** decisiones en vivo sin órdenes, comparadas con mercado real.
- **Entregables:** track record shadow con costos imputados.
- **Entrada:** B6. **Salida:** desempeño shadow documentado. **Riesgo:**
  latencia/quotes. **Evidencia:** calendario preinscrito. **Decisión humana:**
  iniciar shadow. **Prohibido:** enviar órdenes.

## B8 — Capital real mínimo supervisado — **PENDIENTE**
- **Objetivo:** operar capital muy pequeño con kill switch.
- **Entregables:** controles de riesgo en vivo, límites duros, bitácora.
- **Entrada:** B7 positivo. **Salida:** desempeño neto con capital mínimo.
- **Riesgo:** pérdida real. **Evidencia:** P&L neto auditable. **Decisión
  humana:** autorizar capital + monto. **Prohibido:** escalar sin evidencia.

## B9 — Producción autónoma limitada — **PENDIENTE**
- **Objetivo:** operación autónoma con límites y supervisión de riesgo.
- **Entregables:** despliegue con monitoreo, alertas y kill switch.
- **Entrada:** B8 estable. **Salida:** operación limitada estable. **Riesgo:**
  fallo operativo. **Evidencia:** uptime/PnL/drawdown. **Decisión humana:**
  autorizar producción limitada. **Prohibido:** sobreapalancar.

## B10 — Escalamiento y retiros controlados — **PENDIENTE**
- **Objetivo:** escalar capital de forma reversible y retirar ganancias.
- **Entregables:** política de escalamiento/retiro y separación de capital.
- **Entrada:** B9 con track record. **Salida:** escalamiento gradual. **Riesgo:**
  degradación al escalar. **Evidencia:** desempeño por nivel. **Decisión
  humana:** cada salto de tamaño. **Prohibido:** usar capital familiar.

## Estado contractual B1

La autoridad narrativa es `../specs/INTRADAY_B1_SPEC.md`; el estado legible por
máquina es `../../configs/track_b/b1_v1.0.json`. Las decisiones B1 están
cerradas. El acto USER 2026-07-18 resolvió B1-EXT-01; permanecen vivos solo los
detalles `DEFERRED_TO_B2` registrados en `../core/OPEN_DECISIONS.md`:
`b2_authorized=true`,
`next_allowed_gate="B2"` y `data_acquisition_authorized=true`. B2 debe comenzar
con endpoints públicos; backtests y ejecución no están autorizados. B3–B10
continúan pendientes.
