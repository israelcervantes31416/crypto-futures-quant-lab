> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/gates/g2/G2_DECISION_PACKET.md`.

# Frecuencias, familias de estrategia y propuesta de MVP

**Versión:** v1.2 · 2026-07-12 · **Estado:** análisis y PROPUESTA. **[Actualización post-G1]** O-09 quedó RATIFICADA (D-22: 4h primaria, daily control; scalping fuera del MVP); siguen abiertas O-06/O-07 (familia/hipótesis) y O-11 (función objetivo) — este documento es el insumo de esa preinscripción en G2.
**Insumos:** `CRYPTO_FUTURES_DUE_DILIGENCE.md` (contratos/datos), `../architecture/COST_MODEL_SPEC.md` (qué costo exige qué dato).
**Regla anti-circularidad:** la frecuencia se elige por costos, datos y capacidad operativa — **no** por desempeño histórico de ninguna señal; optimizar la frecuencia sobre el mismo histórico que luego evaluará la estrategia es una capa extra de selección que invalida el test.

## 1. Comparación de frecuencias

Cualitativa, basada en disponibilidad de datos verificada (matriz de proveedores) y en el inventario de costos. "Obs./año" para un contrato: aproximación aritmética.

| Criterio | Daily | 4h | 1h | 15m | 5m | Event/scalping |
|---|---|---|---|---|---|---|
| Observaciones/año | ~365 | ~2,190 | ~8,760 | ~35,040 | ~105,120 | ~10⁶+ eventos |
| Datos $0 suficientes (klines+funding) | SÍ | SÍ | SÍ | parcial (costos ya dudosos) | NO honesto | NO |
| Datos mínimos honestos | OHLCV+funding | ídem + supuesto conservador de slippage | ídem + trades deseable | trades necesarios | trades + top of book | L2 + latencia medida |
| Peso del costo por trade vs señal | bajo | bajo-medio | medio | alto | muy alto | dominante |
| Sensibilidad a latencia | nula | nula | baja | media | alta | crítica |
| Realismo de fills simulables hoy | alto | alto | medio-alto | medio | bajo | muy bajo (cola/impacto) |
| Riesgo de sobreajuste (grados de libertad por año de historia) | medio* | medio | medio-alto | alto | muy alto | extremo |
| Exigencia de infraestructura | mínima | mínima | baja | media (jobs continuos) | alta | 24/7 dedicada |
| Tiempo de construcción del MVP | mínimo | mínimo+ | medio | alto | muy alto | inviable como primer sistema |
| Compatible con revisión humana de cada decisión | sí | sí | parcial | no | no | no |

\* Daily tiene pocas observaciones (365/año): mitigable con panel multi-contrato y con historia larga (BTCUSDT perp desde dic-2019), pero limita la potencia estadística; 4h sextuplica observaciones manteniendo costos modelables con datos $0.

**Propuesta (pendiente O-09):** frecuencia **primaria 4h**, **secundaria daily**. Razones: (a) ambas son honestas con el plan de datos $0 (klines+funding de archivos oficiales); (b) 4h da ~6× más observaciones que daily sin entrar al régimen donde spread/cola dominan y las velas mienten; (c) el funding de 8h se alinea naturalmente con barras de 4h (dos barras por intervalo de funding); (d) deja al MVP operable con jobs discretos, sin infraestructura 24/7. **Scalping: NO recomendable para el MVP y solo condicionado como v2**: exige L2 histórico (~$700/mes, fuera de presupuesto D-18), simulación de cola/latencia aún no verificable y su P&L es indistinguible del modelo de fills — se reevalúa en v2 solo si el recolector propio de order book (G3) acumula meses de datos y hay evidencia de que la infraestructura lo soporta. 15m/5m quedan como extensión posterior si G5 muestra que la señal sobrevive costos crecientes.

## 2. Familias de estrategia para futuros cripto

Evaluación por criterios fijos; evidencia citada solo como motivación falsable, nunca como promesa ([@liu2021risks; @liu2022commonrisk] documentan momentum y factores en cripto; [@schmeling2023cryptocarry] documenta carry de funding/basis con su riesgo asociado; [@baur2019timeofday; @caporale2019dayofweek] muestran estacionalidad **inestable** — cautela).

| Familia | Hipótesis económica | Falsable con datos $0 | Necesita short | Sensibilidad a fees/funding | Riesgo específico | Complejidad MVP | Multiplicidad (variantes "naturales") |
|---|---|---|---|---|---|---|---|
| Time-series momentum / trend | continuación por adopción/atención/flujos [@liu2021risks] | SÍ (klines+funding) | sí (simétrico L/S) | media; funding puede comer el carry del lado largo | whipsaws en rangos; crowding | **baja** | media (lookback, banda) |
| Breakout / volatility breakout | rupturas informativas tras compresión | SÍ | sí | media-alta (más trades) | falsas rupturas; dependencia de stops | baja-media | media-alta |
| Mean reversion (intradía/swing) | sobre-reacción y reversión local | parcial (a 15m+ exige trades) | sí | alta (turnover) | colas: recoger centavos ante aplanadora; saltos [@scaillet2020jumps] | media | alta |
| Funding/carry | cobrar funding persistente; prima por segmentación y límites de arbitraje [@schmeling2023cryptocarry; @he2024perpetual] | SÍ (funding history oficial) | sí (lado corto frecuente) | baja por trade, exposición a reversiones violentas del funding | margin spirals; el carry compensa riesgo de crash | baja-media | baja (regla simple) |
| Cross-sectional momentum (panel de monedas) | rotación relativa [@liu2022commonrisk] | SÍ con universo point-in-time | sí | media | correlación de bloque (todo cae junto) | media (universo/delistings) | media |
| Estacionalidad horaria/semanal | patrones de actividad por husos | SÍ | sí | media | anomalías frágiles/decaídas [@baur2019timeofday; @caporale2019dayofweek] | baja | **muy alta** (cada ventana es un trial) |
| Market making | capturar spread | NO con datos $0 (exige L2) | n/a | crítica | inventario/selección adversa | alta | alta |
| Order-flow imbalance | presión informada de flujo [@scaillet2020jumps] | NO honesto sin trades/L2 densos | sí | alta | infraestructura; no replicable a 4h | alta | alta |
| Señales de liquidaciones | cascadas forzadas crean dislocación [@soska2021bitmex; @qin2021defiliquidations] | NO histórico $0 (feed descontinuado); SÍ hacia adelante con recolector propio | sí | media | dataset propio corto al inicio | media | media |

**Propuesta de MVP (pendiente O-06/O-07):**
- **Familia primaria:** time-series momentum LONG/SHORT/FLAT sobre el contrato perpetuo más líquido (BTC; ETH como segundo si O-08 lo admite), a 4h, **con el funding contabilizado como costo de primer orden** — la hipótesis se preinscribe en G2 con su condición de falsación.
- **Baseline obligatoria:** (i) FLAT permanente (cash), (ii) LONG permanente con funding pagado, (iii) la misma señal sin filtros. Toda mejora se mide contra estas tres netas de costos.
- **Ablación:** señal con/sin filtro de régimen de volatilidad; con/sin filtro horario — cada variante cuenta en el TrialRegistry (la estacionalidad NO entra al MVP como señal, solo como ablación controlada, por su fragilidad documentada).
- **Alternativa futura (v2):** funding/carry como segunda familia — es la más "nativa" de perpetuos y complementa a momentum (suele ser corta cuando momentum es largo); exige diseño de riesgo de cola propio antes de evaluarse.

## 3. Función objetivo — alternativas (para O-11; sin selección)

"Probabilidad de éxito" ≠ win rate: una estrategia con win rate 30% y payoff 4:1 tiene esperanza positiva; una con win rate 70% y payoff 1:4 la tiene negativa. Alternativas a ratificar:

| Candidata | Qué optimiza/reporta | Ventaja | Riesgo si es LA métrica |
|---|---|---|---|
| Esperanza neta por trade + IC | media de P&L neto | directa, auditable | ignora varianza/colas y capacidad |
| Sharpe/Sortino neto | retorno por unidad de riesgo (total/bajista) | comparable; base de DSR | manipulable con suavizado; frágil con colas y dependencia |
| Log-growth (Kelly-consistente) | crecimiento compuesto | penaliza ruina naturalmente [@kelly1956new] | hipersensible a colas estimadas con error |
| Drawdown máx./Calmar | dolor de trayectoria | operativamente relevante | muestra única; alta varianza del estimador |
| Expected Shortfall + prob. de liquidación | cola y evento contractual [@artzner1999coherent; @gkillas2018evt] | específico de futuros | difícil de estimar; requiere colas empíricas |
| Multi-criterio preinscrito | umbrales simultáneos (p. ej. esperanza>0 con IC, DD<X, ES<Y, PBO<Z como diagnóstico) | evita optimizar un solo número | si se define DESPUÉS de ver resultados, es p-hacking |

**Recomendación conceptual:** función de REPORTE multi-criterio preinscrita en G2 (no una sola cifra a optimizar), con DSR/PBO como diagnósticos de multiplicidad, drawdown y distancia a liquidación como restricciones, y la esperanza neta con intervalo como criterio primario de continuar/parar. El usuario ratifica en O-11.

**Paquete de decisión vigente:** `../preregistration/G2_DECISION_PACKET.md` compara O-06/O-07/O-08/O-10…O-14 sin resolverlas. El estado es `G2_READY_FOR_HUMAN_RATIFICATION`; no hay estrategia ratificada ni G2 abierto.
