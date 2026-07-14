# Decisiones abiertas que cambian el diseño

**Versión:** Gate G1 cerrado y ratificado — 2026-07-13
**Autoridad final:** usuario, como matemático aplicado.
**Regla:** no se contestan por defecto ni mediante parámetros heredados. Las resueltas conservan su ID como historia y remiten al ADR que las registra.
**Próximo gate:** **G2_READY_FOR_HUMAN_RATIFICATION / NO ABIERTO** — el paquete presenta O-06…O-08 y O-10…O-14 sin resolverlas.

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

### En G1 (ratificación del usuario, 2026-07-12; `docs/decisions/G1_RATIFICATION_TEMPLATE.md`)

| ID | Pregunta | Resolución | Registro |
|---|---|---|---|
| O-20 | ¿Subtipo de contrato del MVP? | RESUELTA: **perpetuo lineal USDT-margined, isolated margin** conceptual; alternativa documentada USDC | D-20 |
| O-18 | ¿Venue, API y datos? | RESUELTA: **Binance principal CONDICIONADO** a verificación manual de elegibilidad MX (fallback automático: **OKX**); datos oficiales gratuitos del venue como fuente primaria; auditoría cruzada OKX/Bybit/Deribit; Tardis solo post-G4/G5 | D-21 |
| O-09 | ¿Frecuencia? | RESUELTA: **4h primaria, daily secundaria**; 1h/15m/5m/scalping excluidas del MVP; scalping solo reabrible en v2 bajo condiciones estrictas | D-22 |

**Evidencia de la condición D-21 (no es una decisión nueva):** el acceso práctico autenticado del usuario desde México quedó documentado para investigación en `docs/evidence/BINANCE_USDM_AUTHENTICATED_ACCESS_2026-07-13.md`. No constituye elegibilidad legal general; Binance sigue condicionado, se revalida antes de G7/G9 y, si falla, OKX pasa a principal sin nueva ratificación.

## Gate G2 — Hipótesis, universo y protocolo falsable (bloqueantes ahora)

| ID | Pregunta bloqueante | Por qué cambia el diseño | Evidencia necesaria antes de ratificar |
|---|---|---|---|
| O-06 | ¿Qué familia se investigará primero (momentum/tendencia, breakout, reversión, funding/carry u otra)? | Cambia hipótesis nula, features, estadística, riesgos y benchmarks. | comparación de familias (`docs/research/MVP_STRATEGY_AND_FREQUENCY.md` §2); propuesta vigente: momentum L/S/F con funding como costo |
| O-07 | ¿Cuál es la hipótesis económica o conductual, y qué observación la falsaría? | Evita que el backtest sea búsqueda retrospectiva de patrones. | preinscripción breve con hash (G2) y resultado mínimo relevante |
| O-08 | ¿Universo elegible de contratos point-in-time (BTC solo, BTC+ETH, panel)? | Evita selection/survivorship bias; determina número real de ensayos. | regla ex ante sobre listados/delistings del venue ratificado (D-21) |
| O-10 | ¿Qué benchmarks corresponden a las exposiciones (BTC buy-and-hold, cash, señal permanente)? | Un único benchmark oculta beta cripto, funding y estacionalidad. | descomposición de exposición; factores cripto como vara |
| O-11 | ¿Qué función objetivo, métricas y umbrales de aceptación/rechazo? | Cambia selección de modelos y riesgo de sobreajuste. | alternativas comparadas (`MVP_STRATEGY_AND_FREQUENCY.md` §3); congeladas ANTES del test |
| O-12 | ¿Particiones temporales y control del test final bloqueado? | Un test reutilizado deja de ser confirmatorio. | cronología con embargo según solapamiento real; una sola apertura autorizada |
| O-13 | ¿Presupuesto de ensayos (familias/variantes) antes de congelar protocolo? | DSR/PBO dependen del conjunto real de trials. | TrialRegistry (G4) y presupuesto explícito |
| O-14 | ¿Modelo de costos calibrado y escenarios de estrés? | El desempeño bruto no informa viabilidad; el funding puede dominar. | `COST_MODEL_SPEC.md` calibrado a specs de perp lineal USDT del venue ratificado |

## Gate G4+ — Riesgo y operación simulada

| ID | Pregunta bloqueante | Por qué cambia el diseño | Evidencia necesaria antes de ratificar |
|---|---|---|---|
| O-15 | ¿Capital hipotético y unidades de exposición? | Afecta redondeo (min notional/step), margen y relevancia de costos. | specs del contrato ratificado; no implica autorización real |
| O-16 | ¿Límites finales de riesgo, incluido apalancamiento numérico máximo? | Determina sizing, kill switches, distancia a liquidación y criterios de rechazo. | `LEVERAGE_AND_RISK_POLICY.md` + tolerancias explícitas del usuario |
| O-17 | ¿Qué fallos obligan a degradación, pausa o cierre simulado? | Define máquina de estados, reconciliación y resiliencia. | taxonomía de fallos y recovery objectives |

## Decisiones que no están abiertas

- [RATIFICADA] Dinero real prohibido en esta fase; live trading prohibido; producción solo con gate G9/G10 y mandato explícito (D-19). **Ningún venue está aprobado para live trading** (D-21).
- [RATIFICADA] Clase de activo (D-15), contrato (D-20), venue/datos condicionados (D-21), frecuencia (D-22).
- [RATIFICADA] Evaluación reproducible, neta de costos incluido funding, auditable; estrategia/riesgo/ejecución separados; el usuario abre el test final.

## Secuencia recomendada

El paquete `docs/preregistration/G2_DECISION_PACKET.md` permite al usuario responder O-06/O-07/O-08/O-10…O-14. Solo después se completa, ratifica y hashea la plantilla; hasta entonces G2 no está abierto y G3 permanece bloqueado. O-15…O-17 se ratifican antes de diseñar testnet/shadow (G4+). No se congela ningún grid mientras O-06…O-14 sigan abiertas.
