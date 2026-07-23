# B13 — Nota técnica de investigación externa (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** fuentes externas revisadas para el diseño del candidato forward B13 y decisiones de diseño derivadas.
**Autoridad:** mandato USER 2026-07-23 (bot autónomo para forward shadow).
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** resultados de evaluación, freeze del candidato ni afirmación de rentabilidad.

## Alcance

Investigación web focal (9 fuentes relevantes, límite 12) para generar hipótesis
falsables. Ninguna fuente externa se usa como evidencia de rentabilidad; solo la
evidencia interna B5–B12 y las evaluaciones de desarrollo B13 deciden.

## Fuentes revisadas

1. **Shen, Urquhart & Wang — «Bitcoin intraday time-series momentum»**
   (U. Reading / IRFA). Horizonte intradía, media-hora; LONG/SHORT. El retorno
   de la primera media hora predice la última; usar la penúltima media hora
   para operar la última rinde ≈17.3 % anualizado (bruto). Limitación: solo
   BTC spot, sin costos taker realistas.
2. **Wen, Bouri, Xu & Zhao — «Intraday return predictability in the
   cryptocurrency markets: momentum, reversal, or both»** (SSRN 4080253 /
   NAJEF). Coexisten momentum y reversal intradía en BTC/ETH/LTC/XRP; el
   patrón depende de saltos, anuncios FOMC y liquidez. Confirma dependencia
   de régimen: exige gates de estabilidad multi-régimen.
3. **Concretum Group — «Seasonality in Bitcoin Intraday Trend Trading»**
   (2018–2025). Ensemble trend-following HF vol-targeted 20 %: Sharpe bruto
   ≈1.6 vs 0.8 pasivo; el efecto se concentra en ventanas horarias concretas
   (apertura Asia del lunes). Patrón: efectos intradía por hora existen y se
   intensificaron post-2020; riesgo: dependencia de horario exacto.
4. **MDPI IJFS — microestructura de perpetuos (nov 2025–ene 2026, 26
   exchanges, 812 símbolos)**. Patrones intradía/día-de-semana en funding
   ligados al mecanismo de liquidación, estadísticamente significativos.
   Nuestro intento interno de carry de funding (B12-E10/E11) fue bruto
   negativo: se mantiene rechazado.
5. **Binance Copy Trading / leaderboard futuros** (blog oficial + guías).
   Líderes con ROI alto muestran MaxDD ~30 % y vida media corta; ranking por
   ROI sin ajustar riesgo; sesgo de supervivencia estructural. Rechazado como
   evidencia de estrategia; útil como recordatorio de que ROI≠calidad.
6. **Freqtrade (open source, lógica inspeccionable)**. Sistemas dry-run/live
   con brecha reconocida backtest→live; estrategias educativas sin evidencia
   forward verificable. Patrón útil: dry-run largo antes de dinero; rechazo:
   optimización por hyperopt sin control de overfitting.
7. **TTM/BBKC squeeze (FMZQuant, PyQuantLab)**. La compresión de volatilidad
   precede expansión; fallos conocidos: falsos breakouts en rangos, chop
   prolongado, sensibilidad paramétrica. Coincide con nuestra familia
   VOL_COMPRESSION_BREAKOUT (B12-E09/E21, robusta a 0.5×/0.7× internamente).
8. **Binance USDⓈ-M Futures — documentación oficial WebSocket/REST**
   (`wss://fstream.binance.com`; klines/markPrice/bookTicker/aggTrade).
   Base técnica del bot; ya integrada y probada en B8.
9. **arXiv 2605.04004 — falsificación sistemática de señales OHLCV intradía
   (MNQ)**. La mayoría de señales OHLCV simples no sobreviven costos ni
   régimen: refuerza el protocolo de falsificación con presupuesto limitado.

## Patrones comunes extraídos

- El momentum intradía de continuación hacia el cierre está documentado
  externamente (fuentes 1–3) y coincide con el único efecto interno
  tri-muestra neto positivo (DAY_TSMOM H16, B12→E14).
- Los efectos son dependientes de régimen y de horario; los sistemas que
  sobreviven imponen diversificación (símbolos, señales) y sizing por vol.
- Alto ROI publicado sin ajuste por riesgo carece de valor probatorio.
- La compresión de volatilidad como precondición de breakout es un patrón
  clásico con fallos conocidos (chop); mitigación: pocas señales por día,
  cierre intradía y costos taker siempre incluidos.

## Decisiones que SÍ se incorporan

- Ensemble de dos familias internas independientes y netas positivas
  (continuación tardía + ruptura post-compresión), no una señal única.
- Diversificación estructural: peso por posición 0.125 (8 slots), ambos
  lados, cap de concentración implícito por construcción.
- Cierre intradía forzoso (cero overnight) y abstención por defecto.
- Costos TAKER_BASE/ADVERSE en toda cifra; ninguna suposición maker.
- Shadow forward pre-congelado como única evidencia fuera de muestra.

## Prácticas que se RECHAZAN

- Copiar reglas de leaderboards o "top traders" (sesgo de supervivencia).
- Carry de funding intradía (bruto negativo interno, B12-E10/E11).
- Optimización de win rate, apalancamiento para rescatar estrategias,
  selección retrospectiva de horarios, hyperopt sin presupuesto.
- Listicles afiliados y ROI sin ajuste por riesgo como evidencia.
