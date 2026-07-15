# Decisiones abiertas que cambian el diseño

**Estado:** ACTIVE_CANONICAL
**Canónico para:** registro único de preguntas O-xx, autoridad y evidencia requerida
**Autoridad:** usuario; los agentes no resuelven filas abiertas
**Última revisión:** 2026-07-14
**Sustituye:** `04_OPEN_DECISIONS.md`
**No contiene:** desarrollo completo de alternativas ni decisiones D-xx

**Versión:** post-ratificación G2 — pendiente de freeze — 2026-07-14
**Autoridad final:** usuario, como matemático aplicado.
**Regla:** no se contestan por defecto ni mediante parámetros heredados. Las resueltas conservan su ID como historia y remiten al ADR que las registra.
**Próximo estado:** **G2_RATIFIED_PENDING_FREEZE** — O-06…O-08 y O-10…O-14 fueron resueltas por el usuario; G3 permanece bloqueado.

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

### En G2 (ratificación del usuario, 2026-07-15 UTC; pendiente de freeze)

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

## Gate G4+ — Riesgo y operación simulada

| ID | Pregunta bloqueante | Por qué cambia el diseño | Evidencia necesaria antes de ratificar |
|---|---|---|---|
| O-15 | ¿Capital hipotético y unidades de exposición? | Afecta redondeo (min notional/step), margen y relevancia de costos. | specs del contrato ratificado; no implica autorización real |
| O-16 | ¿Límites finales de riesgo, incluido apalancamiento numérico máximo? | Determina sizing, kill switches, distancia a liquidación y criterios de rechazo. | `docs/specs/RISK_POLICY.md` + tolerancias explícitas del usuario |
| O-17 | ¿Qué fallos obligan a degradación, pausa o cierre simulado? | Define máquina de estados, reconciliación y resiliencia. | taxonomía de fallos y recovery objectives |

## Decisiones que no están abiertas

- [RATIFICADA] Dinero real prohibido en esta fase; live trading prohibido; producción solo con gate G9/G10 y mandato explícito (D-19). **Ningún venue está aprobado para live trading** (D-21).
- [RATIFICADA] Clase de activo (D-15), contrato (D-20), venue/datos condicionados (D-21), frecuencia (D-22) y protocolo G2 (D-23…D-30).
- [RATIFICADA] Evaluación reproducible, neta de costos incluido funding, auditable; estrategia/riesgo/ejecución separados; el usuario abre el test final.

## Secuencia recomendada

O-06/O-07/O-08/O-10…O-14 fueron ratificadas en una sola revisión y se preparó una copia versionada candidata. El próximo acto de G2 es un freeze separado con hash externo; incluso después, G3 permanece bloqueado hasta una autorización humana adicional. O-15…O-17 se ratifican en G4+ antes de su uso.
