# Roadmap por gates — trading cuantitativo de futuros cripto

**Estado:** ACTIVE_CANONICAL (histórico Track A; no operativo)
**Canónico para:** secuencia histórica de gates G0–G10 de **Track A** (solo referencia; no operativo; no autoriza acciones)
**Autoridad:** decisiones D-01…D-33 y actos humanos de cierre (histórico Track A; subordinado a `../tracks/TRACK_A_TSMOM_STATUS.md`)
**Última revisión:** 2026-07-17
**Sustituye:** `docs/roadmaps/ROADMAP.md`
**No contiene:** calendario comprometido, estado detallado ni parámetros científicos abiertos

> **HISTÓRICO — TRACK A (no operativo).** Describe la secuencia de gates
> **G0–G10 de Track A (TSMOM 4h)**, que está **PAUSADO**.
> **No es el roadmap operativo principal actual** y **no autoriza acciones**.
> Sus estados G0–G10 son **históricos de Track A** y quedan **subordinados a
> [`../tracks/TRACK_A_TSMOM_STATUS.md`](../tracks/TRACK_A_TSMOM_STATUS.md)** para
> su interpretación histórica.
> **No debe usarse para decidir el siguiente paso global** del proyecto.
> El roadmap operativo principal es
> [`../roadmap/INTRADAY_AUTOMATION_ROADMAP.md`](../roadmap/INTRADAY_AUTOMATION_ROADMAP.md)
> (Track B); el siguiente paso global es **B1**.

**Capacidad planificada:** ~40 h/semana (D-19), no promesa de calendario.
**Regla:** ningún gate se salta ni se cierra sin criterios de salida y acto de autoridad. Un artefacto técnico no autoriza por sí solo el gate siguiente.

## Vista general

| Gate | Objetivo | Autoridad de cierre | Estado |
|---|---|---|---|
| G0 | Expediente y repositorio | usuario | **CERRADO** |
| G1 | Contrato, venue/datos y frecuencia | usuario | **CERRADO Y RATIFICADO** (D-20/D-21/D-22) |
| G2 | Hipótesis, universo y protocolo | usuario | **CERRADO, RATIFICADO Y CONGELADO** (D-23…D-30; v1.0) |
| G3 | Datos verificados, contratos temporales y golden fixtures | autorización humana separada post-freeze | **CERRADO — `G3_CLOSED_G4_BLOCKED`** |
| G4 | Backtester con costos/funding/liquidación verificado | autorización y auditoría adversarial | **CERRADO — `G4_CLOSED_G5_BLOCKED`** |
| G5 | Baseline + hipótesis primaria evaluados | usuario | **`G5_V2_FROZEN_INDEPENDENT_AUDIT_FAILED_N1_INTACT_G6_BLOCKED`**; cero trial |
| G6 | Multiplicidad/sensibilidad + test bloqueado de una apertura | usuario | pendiente |
| G7 | Testnet: simulador vs testnet reconciliados | usuario | pendiente |
| G8 | Shadow prospectivo firmado, sin órdenes | usuario | pendiente |
| G9 | Revisión de producción | mandato humano nuevo | **BLOQUEADO** |
| G10 | Producción limitada | proyecto separado autorizado | **BLOQUEADO** |

## Detalle por gate

### G0 — Expediente y repositorio (CERRADO)

- **Salida:** repositorio privado, políticas bibliográficas/Git y validación reproducible.
- **Control vigente:** material no redistribuible fuera de Git; secretos y binarios escaneados.

### G1 — Mercado concreto (CERRADO Y RATIFICADO)

- **Salida:** D-20 perpetuo lineal USDT/isolated conceptual; D-21 Binance condicionado con fallback OKX y fuentes oficiales gratuitas; D-22 4h primaria/daily control.
- **Riesgo:** términos, elegibilidad, fees y specs cambian; MUST revalidarse antes de G7/G9.

### G2 — Hipótesis, universo y protocolo (CERRADO, RATIFICADO Y CONGELADO)

- **Entradas:** paquete de decisión, teoría, evidencia y contratos canónicos.
- **Entregables ratificados:** familia, hipótesis/falsación, universo point-in-time, benchmarks, métricas/umbrales, particiones/test bloqueado, presupuesto y taxonomía completa de trials, costos/escenarios (D-23…D-30).
- **Freeze completado:** v1.0 inmutable con hash externo verificado. El manifest nunca se sobrescribe. O-13 no es preliminar.
- **Salida:** protocolo científico cerrado; la transición read-only a G3 quedó autorizada por un acto humano posterior y separado.
- **Riesgo:** definición vaga o discrecional se rechaza; G3 solo materializa cifras/fechas por reglas deterministas frozen.

### G3 — Datos y fixtures (estado vinculante: `../gates/g3/G3_STATUS.json`; superficie: `../gates/g3/G3_README.md`)

- **Precondición:** satisfecha por registro humano separado posterior al freeze.
- **Entregables:** ingesta read-only según `../specs/DATA_CONTRACT.md`, manifests/checksums, schemas, snapshots de universo y golden datasets sintéticos.
- **Pruebas:** completitud, duplicados, orden, UTC, huecos, linaje, idempotencia y causalidad.
- **Salida:** auditoría final satisfactoria y cierre humano en `../gates/g3/closures/G3_CLOSURE_2026-07-15.md`; G4 continúa bloqueado.
- **Prohibido:** órdenes, testnet, señales, selección por desempeño y modificación discrecional de G2.

### G4 — Backtester honesto

- **Precondición:** autorización USER registrada; O-15/O-16/O-17 resueltas por D-31/D-32/D-33.
- **Entregables implementados:** motor según `../specs/BACKTEST_CONTRACT.md`, costos/funding, mark/tiers, riesgo y TrialRegistry append-only, solo fixtures sintéticos.
- **Pruebas:** zero-return termina en cashflows firmados; sin look-ahead/same-close; liquidación snapshot/fee posterior; oráculos independientes.
- **Salida:** implementación y auditoría adversarial completas; cierre USER condicionado registrado. G5 bloqueado.
- **Prohibido:** evaluar hipótesis o reportar resultados económicos antes de G5.

### G5 — Baseline e hipótesis (exploratorio; estado vinculante: `../gates/g5/G5_STATUS.json`)

- **Entregables:** baselines y única hipótesis preinscrita, netos de costos/funding; todas las ablaciones registradas.
- **Salida:** continuar, replantear o abandonar. Un resultado negativo bien documentado es válido.
- **Estado:** v1 cerrada pretrial como no ejecutable con frozen y N=1 intactos.
  V2.0 quedó ratificada/frozen, pero la auditoría independiente falló por
  contradicciones científicas y ausencia de trayectoria ejecutable causal.
  N=1 sigue intacto; requiere versión nueva antes de otro freeze/auditoría.

### G6 — Validación y test bloqueado

- **Entregables:** diagnósticos de multiplicidad/sensibilidad cuando cumplan supuestos y una sola apertura autorizada del test reservado.
- **Riesgo:** el holdout es reservado, no ciego; G8 aporta evidencia prospectiva.

### G7 — Testnet

- **Entregables:** adapter solo testnet, credenciales fuera del repo, reconciliación y catálogo de divergencias/fallos.
- **Limitación:** testnet no prueba fills ni economía live.

### G8 — Shadow prospectivo

- **Entregables:** decisiones simuladas registradas antes de resultados, calendario preinscrito y cero órdenes.

### G9/G10 — Producción (fuera de alcance)

Requieren mandato humano nuevo, revisión de seguridad independiente, límites ratificados y procedimientos deny-by-default. Nada de G0–G8 los autoriza implícitamente.

## Dependencias duras

G1→G2→autorización separada→G3→G4→G5→G6→G7→G8. Las estimaciones históricas están archivadas y no son compromisos.
