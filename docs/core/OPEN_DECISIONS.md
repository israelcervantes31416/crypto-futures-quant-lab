# Decisiones abiertas que cambian el diseño

**Estado:** ACTIVE_CANONICAL
**Canónico para:** registro de pendientes Track B y preguntas O-xx históricas resueltas
**Autoridad:** usuario; los agentes no resuelven filas abiertas
**Última revisión:** 2026-07-18
**Sustituye:** `04_OPEN_DECISIONS.md`
**No contiene:** desarrollo completo de alternativas ni decisiones D-xx

**Versión:** B1 formalizado — elegibilidad confirmada y B2 abierto — 2026-07-18
**Autoridad final:** usuario, como matemático aplicado.
**Regla:** no se contestan por defecto ni mediante parámetros heredados. Las resueltas conservan su ID como historia y remiten al ADR que las registra.
**Estado de transición:** realineado a **Track B intradía (principal)**;
**Track A (TSMOM 4h, G0–G6) PAUSADO**. G5 cerrado INCONCLUSIVE (N=1 consumido);
G6 con contrato v1.1 y semántica D-35 auditados, sin resultado válido ni
autorización. Ninguna O-xx histórica queda abierta. B1 está ratificado;
B1-EXT-01 fue resuelto por el acto USER 2026-07-18 y los únicos pendientes
vivos de Track B son los detalles expresamente `DEFERRED_TO_B2`.

## Cierre B1 — Track B intradía

Las preguntas B1-01…B1-08 quedaron resueltas por el acto USER 2026-07-17 y
`B1-ADR-01…B1-ADR-05`; su autoridad narrativa única es
`../specs/INTRADAY_B1_SPEC.md`:

| ID | Resolución | Registro |
|---|---|---|
| B1-01 | RESUELTA: 15m primaria, 5m challenger, 1m base | B1-ADR-01 |
| B1-02 | RESUELTA: mínimo 15m, time stop 4h provisional, máximo 6h | B1-ADR-02 |
| B1-03 | RESUELTA: UTC; schedule 19:45/23:45/00:15 provisional | B1-ADR-01/B1-ADR-02 |
| B1-04 | RESUELTA: máximo 4 entradas nuevas/día; reversal cuenta | B1-ADR-02 |
| B1-05 | RESUELTA: riesgo, DD, exposición y leverage del contrato B1 | B1-ADR-02 |
| B1-06 | RESUELTA: BTC discovery; ETH locked replication | B1-ADR-01 |
| B1-07 | RESUELTA: familias, benchmarks y presupuesto 6 | B1-ADR-04 |
| B1-08 | RESUELTA: media diaria neta OOS, intervalo trivalente y pausa | B1-ADR-05 |

## Estado de pendientes — Track B

| ID | Estado | Pregunta o detalle | Efecto |
|---|---|---|---|
| B1-EXT-01 | RESOLVED | Verificación manual USER de elegibilidad Binance desde México, Futures y API de la cuenta | Resuelto por el [registro de apertura B2 del 2026-07-18](../gates/b2/authorizations/B2_OPENING_2026-07-18.md); `b2_authorized=true`, `next_allowed_gate="B2"`, datos públicos autorizados |
| B2-DEF-01 | DEFERRED_TO_B2 | Necesidad/cobertura L2 bajo los triggers ratificados | No cambia el baseline L1 ni habilita maker |
| B2-DEF-02 | DEFERRED_TO_B2 | Umbrales técnicos de stale/gaps/clock/spread-IS/conectividad/reconciliación | Deben fijarse antes del motor que los consuma |
| B2-DEF-03 | DEFERRED_TO_B2 | Folds/vecindad de estabilidad y recalibración causal de schedule/ATR/slippage/latencia | Deben congelarse antes de evaluación; nunca después del test |

## Resueltas para G6 (acto USER 2026-07-16; histórico Track A)

| ID | Pregunta | Resolución | Registro |
|---|---|---|---|
| O-22 | ¿Se ratifica el preregistro G6? | RESUELTA: ratificado y congelado como contrato v1.0 | D-36 |
| O-23 | ¿Presupuesto experimental G6? | RESUELTA: validation=1 y test_opening=1, sin reservar; independientes del N=1 consumido | D-37 |
| O-24 | ¿Cobertura causal de mark? | RESUELTA: solo datos causales point-in-time con procedencia y hash; sin proxies/mark=last/backfills; si no alcanza, NON_EVALUABLE sin abrir test | D-38 |
| O-25 | ¿Apertura única del test? | RESUELTA: solo tras validation con ≥12 bloques, mismas reglas congeladas, cero acceso anticipado, cero tuning y auditoría BLOCKER=0/MATERIAL=0 | D-39 |
| O-26 | ¿Cierre de G6 que habilita G7? | RESUELTA: solo PASS final con auditoría post-resultado válida; FAIL/NON_EVALUABLE/INCONCLUSIVE mantienen G7 bloqueado | D-40 |

## Resueltas

### En v1.2 (decisión directa del usuario, 2026-07-12)

| ID | Pregunta | Resolución | Registro |
|---|---|---|---|
| O-01 | ¿Qué clases de activo son elegibles? | RESUELTA: derivados/futuros de criptomonedas; LONG/SHORT/FLAT | D-15 |
| O-02 | ¿Residencia/jurisdicción? | RESUELTA como declaración: México; verificación oficial fechada por venue | D-17 |
| O-03 | ¿Presupuesto de datos/herramientas? | RESUELTA: ≤ 1,000 MXN/mes; libros aparte | D-18 |
| O-04 | ¿Cortos/derivados/apalancamiento en simulación? | RESUELTA: permitidos; apalancamiento sin cifra (vive en O-16) | D-19, D-15 |
| O-05 | ¿Horizonte y tiempo disponible? | RESUELTA: ≈40 h/semana; producción condicionada a G9/G10 | D-19 |
| O-19 | ¿Alcance del «ignora esto» histórico? | RESUELTA: solo descartaba aquella propuesta concreta | D-15 |

### En G1 (ratificación del usuario, 2026-07-12; evidencia histórica enlazada desde `DECISIONS.md`)

| ID | Pregunta | Resolución | Registro |
|---|---|---|---|
| O-20 | ¿Subtipo de contrato del MVP? | RESUELTA: **perpetuo lineal USDT-margined, isolated margin** conceptual; alternativa documentada USDC | D-20 |
| O-18 | ¿Venue, API y datos? | RESUELTA: **Binance principal CONDICIONADO** a verificación manual de elegibilidad MX (fallback automático: **OKX**); datos oficiales gratuitos del venue como fuente primaria; auditoría cruzada OKX/Bybit/Deribit; Tardis solo post-G4/G5 | D-21 |
| O-09 | ¿Frecuencia? | RESUELTA: **4h primaria, daily secundaria**; 1h/15m/5m/scalping excluidas del MVP; scalping solo reabrible en v2 bajo condiciones estrictas | D-22 |

**Evidencia de la condición D-21 (no es una decisión nueva):** el acceso práctico autenticado del usuario desde México quedó documentado para investigación en `docs/evidence/BINANCE_USDM_AUTHENTICATED_ACCESS_2026-07-13.md`. No constituye elegibilidad legal general; Binance sigue condicionado, se revalida antes de G7/G9 y, si falla, OKX pasa a principal sin nueva ratificación.

### En G2 (ratificación y freeze v1.0, 2026-07-15 UTC)

| ID | Pregunta | Resolución | Registro |
|---|---|---|---|
| O-06 | ¿Qué familia se investigará primero? | RESUELTA: TSMOM de precio 90 días LONG/SHORT/FLAT; funding solo como cashflow | D-23 |
| O-07 | ¿Cuál es la hipótesis y qué la falsaría? | RESUELTA: contrato 90/30 con `b(i,t)`, `delta_k`, ponderación inversa a volatilidad y clasificación trivalente | D-24 |
| O-08 | ¿Universo elegible point-in-time? | RESUELTA: BTCUSDT+ETHUSDT point-in-time del venue activo D-21 | D-25 |
| O-10 | ¿Qué benchmarks y controles? | RESUELTA: conjunto cerrado, benchmark sin banda con sizing idéntico y control determinista | D-26 |
| O-11 | ¿Objetivo, métricas y umbrales? | RESUELTA: objetivo neto 30d, moving-block bootstrap 180×4h y POSITIVO/NEGATIVO/INCONCLUSO | D-27 |
| O-12 | ¿Particiones y control del test final? | RESUELTA: 60/20/20 cronológico, expanding, purga/embargo y una apertura humana en G6 | D-28 |
| O-13 | ¿Presupuesto y taxonomía de ensayos? | RESUELTA: un `selection_trial` y `TrialRegistry` append-only | D-29 |
| O-14 | ¿Modelo de costos y estrés? | RESUELTA: costos point-in-time base/adverso/stress y único fallback `CONSERVATIVE_FEE_BACKFILL` | D-30 |

### En G4 (decisión directa del usuario, 2026-07-15)

| ID | Pregunta | Resolución | Registro |
|---|---|---|---|
| O-15 | ¿Capital hipotético y unidades de exposición? | RESUELTA: 10,000 USDT simulados; unidad bruta=100 % equity previa; rounding/minimums conservadores | D-31 |
| O-16 | ¿Límites finales de riesgo y leverage? | RESUELTA: exposición efectiva≤1×; margin setting 2×; buffers 25 %/4.0/25 %; caps DD 10/15/20 % | D-32 |
| O-17 | ¿Qué fallos degradan, pausan o cierran? | RESUELTA: máquina cerrada, fail-closed crítico, kill switch sin fill presumido y rearme humano | D-33 |

### En G2 v2 (ratificación directa del usuario, 2026-07-16)

| ID | Pregunta | Resolución | Registro |
|---|---|---|---|
| O-21 | ¿Ratificar shortfall one-way fijo base 3 bps, adverse 6 bps y stress 12 bps, idéntico BTC/ETH y separado de fee/funding? | RESUELTA: 3/6/12 bps; fee 5 bps y funding G3 separados; perfil Decimal continuo; specs exactas G7 | D-34; `../gates/g2/ratifications/G2_V2_RATIFICATION_2026-07-16.md` |

## Decisiones que no están abiertas

- [RATIFICADA] Dinero real prohibido en esta fase; live trading prohibido; producción solo con gate G9/G10 y mandato explícito (D-19). **Ningún venue está aprobado para live trading** (D-21).
- [RATIFICADA] Clase de activo (D-15), contrato (D-20), venue/datos condicionados (D-21), frecuencia (D-22) y protocolo G2 (D-23…D-30).
- [RATIFICADA] Evaluación reproducible, neta de costos incluido funding, auditable; estrategia/riesgo/ejecución separados; el usuario abre el test final.
- [RATIFICADA] D-35 gobierna la vía causal v2.1, sus 42 réplicas indivisibles,
  mark G3 no nulo, bundle físico, control atómico y cierre condicionado. Las
  correcciones de auditoría no reabren parámetros económicos.

## Secuencia operativa

Las O-xx de Track A están **resueltas** (O-06/O-07/O-08/O-10…O-17/O-21 por
D-23…D-34; O-22…O-26 por D-36…D-40) y son **snapshot histórico** de Track A
(pausado): no reabren ningún gate G2–G6 ni definen el siguiente paso global.
La transición documental **B1 → confirmación humana de elegibilidad → B2** quedó
cumplida por el acto USER 2026-07-18. B1-EXT-01 está resuelto; B2 está
**AUTORIZADO** para datos públicos y B2-DEF-01…03 permanecen
`DEFERRED_TO_B2`. No se vuelve a G2, G3, G5 ni G6: Track A está pausado y
preservado.
