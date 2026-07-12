# Decisiones abiertas que cambian el diseño

**Versión:** investigación v1.2 — reconciliación de decisiones humanas
**Fecha de corte:** 2026-07-12
**Autoridad final:** usuario, como matemático aplicado.
**Regla:** no se contestan por defecto ni mediante parámetros heredados. Las resueltas conservan su ID como historia y remiten al ADR que las registra.

## Resueltas (v1.2, por decisión directa del usuario, 2026-07-12)

| ID | Pregunta | Resolución | Registro |
|---|---|---|---|
| O-01 | ¿Qué clases de activo son elegibles? | RESUELTA: derivados/futuros de criptomonedas como clase objetivo; el sistema investigará LONG/SHORT/FLAT | D-15 |
| O-02 | ¿Residencia/jurisdicción para paper/shadow? | RESUELTA como declaración: México; toda elegibilidad por venue se verifica con documentación oficial fechada (sin asesoría legal) | D-17 |
| O-03 | ¿Presupuesto y licencias de datos aceptables? | RESUELTA: ≤ 1,000 MXN/mes para datos/herramientas/infraestructura; libros aparte, sujetos a solicitud | D-18 |
| O-04 | ¿Se permiten cortos, derivados o apalancamiento en simulación? | RESUELTA: sí, permitidos en investigación/simulación; el apalancamiento queda permitido conceptualmente **sin cifra ratificada** (la cifra vive en O-16) | D-19, D-15 |
| O-05 | ¿Horizonte operativo y tiempo humano disponible? | RESUELTA: dedicación de tiempo completo ≈ 40 h/semana; producción como objetivo estratégico posterior condicionado (G9/G10); dinero real sigue bloqueado | D-19 |
| O-19 | ¿El «ignora esto» descartaba solo aquella propuesta o toda la clase cripto? | RESUELTA: solo aquella propuesta concreta; no excluía criptomonedas, exchanges, APIs, brokers ni derivados | D-15 |

## Gate 1b — Concreción del mercado cripto

**[G1 en curso]** El paquete de decisión con matrices, recomendaciones y revalidación fechada está en `docs/decisions/G1_DECISION_PACKET.md`; la ratificación se registra en `docs/decisions/G1_RATIFICATION_TEMPLATE.md`. Nada queda ratificado hasta que el usuario firme la plantilla.

| ID | Pregunta bloqueante | Por qué cambia el diseño | Evidencia necesaria antes de ratificar |
|---|---|---|---|
| O-20 | ¿Qué subtipo de contrato usará el MVP: perpetuo o con vencimiento; lineal o inverso; margen en stablecoin o en cripto; aislado o cruzado? | Cambia P&L, colateral, funding, datos requeridos (mark price/funding history), riesgo de liquidación y complejidad del simulador. | **paquete G1 §5** (candidato: perpetuo lineal USDT, margen aislado) |
| O-18 | ¿Qué venue/exchange, API y proveedor(es) de datos, verificados para residentes de México? | Cambia elegibilidad, testnet, schemas, límites, fees, datos masivos y auditoría cruzada. | **paquete G1 §6 y §12** (candidato: Binance condicionado a verificación formal MX por el usuario; alterno OKX re-verificado hoy; datos: Data Vision $0 + auditoría Bybit/Tardis) |
| O-09 | ¿Qué frecuencia primaria y secundaria: daily, 4h, 1h, 15m, 5m o event-based/scalping? | Cambia número de observaciones, costos, microestructura, latencia, realismo de fills, riesgo de sobreajuste y tiempo de construcción. | **paquete G1 §7** (candidato: 4h primaria + daily control; scalping excluido del MVP con condición de reapertura); comparación ex ante, nunca por desempeño histórico |

## Gate 2 — Hipótesis y datos

| ID | Pregunta bloqueante | Por qué cambia el diseño | Evidencia necesaria antes de ratificar |
|---|---|---|---|
| O-06 | ¿Qué familia se investigará primero (tendencia/momentum, breakout, reversión, funding/carry, u otra)? | Cambia hipótesis nula, datos, estadística, riesgos y benchmarks. | comparación de familias para futuros cripto con falsabilidad, costos y complejidad |
| O-07 | ¿Cuál es la hipótesis económica o conductual, y qué observación la falsaría? | Evita que el backtest sea búsqueda retrospectiva de patrones. | preinscripción breve y resultado mínimo relevante |
| O-08 | ¿Cuál es el universo elegible de contratos/monedas y cómo se reconstruirá point-in-time (listados, delistings, cambios de spec)? | Evita selection/survivorship bias; determina número real de ensayos. | regla ex ante, historial de listados del venue y filtros auditables |

## Gate 3 — Protocolo de evaluación

| ID | Pregunta bloqueante | Por qué cambia el diseño | Evidencia necesaria antes de ratificar |
|---|---|---|---|
| O-10 | ¿Qué benchmarks corresponden a las exposiciones elegidas (p. ej. BTC buy-and-hold, cash, señal permanente long)? | Un único benchmark puede ocultar beta cripto, funding y estacionalidad. | descomposición de exposición y benchmarks simples/clase-específicos |
| O-11 | ¿Qué función objetivo, métricas y umbrales constituyen aceptación o rechazo? (win rate ≠ esperanza; considerar retorno neto, Sharpe/Sortino, drawdown, ES, riesgo de liquidación, log-growth, probabilidad de ruina) | Cambia selección de modelos y riesgo de sobreajuste; una métrica aislada no valida. | propuesta comparada de funciones objetivo; sin fijarlas después de ver el test |
| O-12 | ¿Cómo se particionará el tiempo y quién puede abrir el test final bloqueado? | Un test reutilizado deja de ser confirmatorio. | cronología, embargo/purga según solapamiento real, registro de acceso, una sola apertura |
| O-13 | ¿Cuántas familias/variantes se permitirán antes de congelar el protocolo? | DSR, PBO y similares dependen del conjunto real de ensayos. | registro completo de trials y presupuesto de investigación |
| O-14 | ¿Qué modelo de costos se exige y qué escenarios de estrés se probarán? | El desempeño bruto no informa viabilidad; en perpetuos el funding puede dominar. | inventario de costos (`docs/architecture/COST_MODEL_SPEC.md`) calibrado al venue elegido |

## Gate 4 — Riesgo y operación simulada

| ID | Pregunta bloqueante | Por qué cambia el diseño | Evidencia necesaria antes de ratificar |
|---|---|---|---|
| O-15 | ¿Qué capital hipotético y unidades de exposición se usarán? | Afecta redondeo (minimum notional/step size), liquidez, margen y relevancia de costos. | propósito de la simulación y especificaciones del contrato; no implica autorización real |
| O-16 | ¿Qué límites finales de riesgo son aceptables, **incluido el apalancamiento numérico máximo**? | Determina sizing, kill switches, distancia a liquidación, estrés y criterios de rechazo. | política conceptual de leverage (`docs/architecture/LEVERAGE_AND_RISK_POLICY.md`) + tolerancias explícitas del usuario |
| O-17 | ¿Qué fallos obligan a modo degradado, pausa o cierre simulado? | Define máquina de estados, reconciliación y pruebas de resiliencia. | taxonomía de fallos y recovery objectives |

## Decisiones que no están abiertas

- [RATIFICADA] No se usará dinero real en el alcance actual; la producción requiere gate independiente futuro (G9/G10) con mandato explícito (D-19).
- [RATIFICADA] Clase de activo: derivados/futuros de criptomonedas (D-15); cortos y derivados permitidos en investigación/simulación.
- [RATIFICADA] La evaluación debe ser reproducible, neta de costos (incluido funding) y auditable.
- [RATIFICADA] Estrategia, riesgo y ejecución serán responsabilidades separadas.
- [RATIFICADA] El usuario conserva la apertura del test final y la ratificación matemática.

## Secuencia recomendada

Responder O-20 y O-18 con las matrices de due diligence; en paralelo acotar O-09. Después O-06/O-07/O-08 (hipótesis y universo). Solo entonces preinscribir O-10…O-14. O-15…O-17 se ratifican antes de diseñar testnet/shadow. No se congela ningún grid mientras O-06…O-14 sigan abiertos.
