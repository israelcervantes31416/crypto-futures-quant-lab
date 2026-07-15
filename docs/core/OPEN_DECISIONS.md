# Decisiones abiertas que cambian el diseño

**Estado:** ACTIVE_CANONICAL
**Canónico para:** registro único de preguntas O-xx, autoridad y evidencia requerida
**Autoridad:** usuario; los agentes no resuelven filas abiertas
**Última revisión:** 2026-07-14
**Sustituye:** `04_OPEN_DECISIONS.md`
**No contiene:** desarrollo completo de alternativas ni decisiones D-xx

**Versión:** Gate G1 cerrado y ratificado — 2026-07-13
**Autoridad final:** usuario, como matemático aplicado.
**Regla:** no se contestan por defecto ni mediante parámetros heredados. Las resueltas conservan su ID como historia y remiten al ADR que las registra.
**Próximo gate:** **G2_READY_FOR_HUMAN_RATIFICATION / NO ABIERTO** — existe una propuesta integral para O-06…O-08 y O-10…O-14; las ocho continúan abiertas hasta un único acto humano explícito.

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

## Gate G2 — Hipótesis, universo y protocolo falsable (bloqueantes ahora)

| ID | Pregunta bloqueante | Por qué cambia el diseño | Evidencia necesaria antes de ratificar |
|---|---|---|---|
| O-06 | ¿Qué familia se investigará primero (momentum/tendencia, breakout, reversión, funding/carry u otra)? | Cambia hipótesis nula, features, estadística, riesgos y benchmarks. | propuesta primaria TSMOM simple y alternativas auditadas en `docs/gates/g2/G2_DECISION_PACKET.md`; pendiente de ratificación |
| O-07 | ¿Cuál es la hipótesis económica o conductual, y qué observación la falsaría? | Evita que el backtest sea búsqueda retrospectiva de patrones. | propuesta operacional de 90 días, horizonte de 30 días y resultado trivalente; pendiente de ratificación |
| O-08 | ¿Universo elegible de contratos point-in-time (BTC solo, BTC+ETH, panel)? | Evita selection/survivorship bias; determina número real de ensayos. | propuesta BTCUSDT+ETHUSDT y regla ex ante de elegibilidad; pendiente de ratificación |
| O-10 | ¿Qué benchmarks corresponden a las exposiciones (BTC buy-and-hold, cash, señal permanente)? | Un único benchmark oculta beta cripto, funding y estacionalidad. | conjunto cerrado de benchmarks y control negativo determinista; pendiente de ratificación |
| O-11 | ¿Qué función objetivo, métricas y umbrales de aceptación/rechazo? | Cambia selección de modelos y riesgo de sobreajuste. | jerarquía neta, intervalo, margen económico y clasificación positivo/negativo/inconcluso; pendiente de ratificación |
| O-12 | ¿Particiones temporales y control del test final bloqueado? | Un test reutilizado deja de ser confirmatorio. | regla cronológica 60/20/20, evaluación expanding y una sola apertura humana; pendiente de ratificación |
| O-13 | ¿Presupuesto y taxonomía de ensayos antes de congelar protocolo? | DSR/PBO dependen del conjunto real de trials. | propuesta de un único trial de selección y TrialRegistry append-only; pendiente de ratificación |
| O-14 | ¿Modelo de costos calibrado y escenarios de estrés? | El desempeño bruto no informa viabilidad; el funding puede dominar. | regla point-in-time completa y escenarios base/adverso/estrés en `docs/specs/COST_AND_FUNDING_MODEL.md`; pendiente de ratificación |

## Gate G4+ — Riesgo y operación simulada

| ID | Pregunta bloqueante | Por qué cambia el diseño | Evidencia necesaria antes de ratificar |
|---|---|---|---|
| O-15 | ¿Capital hipotético y unidades de exposición? | Afecta redondeo (min notional/step), margen y relevancia de costos. | specs del contrato ratificado; no implica autorización real |
| O-16 | ¿Límites finales de riesgo, incluido apalancamiento numérico máximo? | Determina sizing, kill switches, distancia a liquidación y criterios de rechazo. | `docs/specs/RISK_POLICY.md` + tolerancias explícitas del usuario |
| O-17 | ¿Qué fallos obligan a degradación, pausa o cierre simulado? | Define máquina de estados, reconciliación y resiliencia. | taxonomía de fallos y recovery objectives |

## Decisiones que no están abiertas

- [RATIFICADA] Dinero real prohibido en esta fase; live trading prohibido; producción solo con gate G9/G10 y mandato explícito (D-19). **Ningún venue está aprobado para live trading** (D-21).
- [RATIFICADA] Clase de activo (D-15), contrato (D-20), venue/datos condicionados (D-21), frecuencia (D-22).
- [RATIFICADA] Evaluación reproducible, neta de costos incluido funding, auditable; estrategia/riesgo/ejecución separados; el usuario abre el test final.

## Secuencia recomendada

El paquete `docs/gates/g2/G2_DECISION_PACKET.md` permite ratificar O-06/O-07/O-08/O-10…O-14 en una sola revisión. Todas siguen abiertas hoy. Solo después de la ratificación se crea una copia versionada y se registra su hash externo; incluso entonces G3 permanece bloqueado hasta una autorización humana separada. O-15…O-17 se ratifican en G4+ antes de su uso. No se congela ningún protocolo mientras O-06…O-14 sigan abiertas.
