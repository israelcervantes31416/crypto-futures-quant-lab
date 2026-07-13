# Playbook metodológico — investigación cuantitativa honesta

**Actualizado:** 2026-07-12 (post-G1) · **Propósito:** reglas de juego estadísticas del proyecto, integradas y accionables. Ninguna técnica es garantía; todas son diagnósticos condicionados a sus supuestos. Detalle por fuente: `bibliografia/notes/` y `notes/manual/`.

## 1. Retornos y series

- Log-retornos para agregación temporal; simples para agregación transversal; convención única documentada en G3 (contratos temporales). Reloj UTC; barras 4h alineadas EXACTAMENTE con timestamps de funding (00/04/08/12/16/20).
- [HECHO] Series cripto: colas pesadas, vol clustering, saltos agrupados ⇒ nada de inferencia gaussiana ingenua; dependencia ⇒ errores estándar HAC o bootstrap por bloques. [PENDIENTE P0] Las convenciones finas se congelan cuando Tsay caps. 1–3 esté disponible.

## 2. Validación temporal

- Solo splits cronológicos; sin CV aleatoria. Purging/embargo según el solapamiento REAL entre información de la señal y horizonte del label (embargo ≠ lookback automático). [PENDIENTE P0] Formulación exacta al obtener López de Prado caps. 7/11/12.
- **Test bloqueado:** una sola apertura autorizada por el usuario (O-12); el holdout es reservado, NO ciego (la historia es conocida); la evidencia genuinamente prospectiva es el shadow (G8).
- Threat model de leakage: ffill, revisiones del proveedor, timezone/DST, universo con información futura, benchmark elegido ex post, cortes fijados mirando la historia, features con timestamps de disponibilidad falsos.

## 3. Multiplicidad (la regla central)

- **TrialRegistry append-only desde el PRIMER experimento** (G4): cada configuración probada —incluso descartada a mano— cuenta. N sale del registro, no de memoria [bailey2014pseudo].
- **DSR** [bailey2014deflated]: deflacta el Sharpe por selección entre N trials y no-normalidad; exige N_eff, T, skew, curtosis (no exceso), varianza entre Sharpe. Diagnóstico, no gate único; N=1 → PSR.
- **MinBTL** [bailey2014pseudo]: longitud mínima de backtest dada la multiplicidad — condición NECESARIA, no suficiente.
- **PBO/CSCV** [bailey2017probability]: matriz T×N sincronizada de TODOS los trials, S par, combinaciones simétricas; φ<0.1 exige N≫10; jamás usar PBO como función objetivo.
- **Reality Check / SPA** [white2000realitycheck; hansen2005spa]: solo con universo de reglas preinscrito y pérdida definida; SPA studentiza y reduce la influencia de reglas malas. [PENDIENTE] texto de White.
- **Umbral elevado por data mining** [harvey2016cross]: un t≈2 es insuficiente tras décadas de búsqueda colectiva; usar como contexto del criterio, no como número mágico.

## 4. Inferencia bajo dependencia

- **Stationary bootstrap** [politis1994stationary — P0 SIN TEXTO todavía; companion politis2003impact]: bloques de longitud geométrica para series débilmente dependientes; la longitud esperada de bloque es un parámetro sensible; no repara no-estacionariedad ni rupturas. Prohibido congelar la implementación hasta leer el primario.
- **Diebold–Mariano** [diebold1995comparing]: compara precisión predictiva con UNA pérdida y forecasts bien definidos; no es un ranking genérico de estrategias.

## 5. Costos y funding (netos, siempre)

- Identidad contable verificable: `neto = bruto − Σ costos` (prueba automática en G4). Reportar bruto y neto; sensibilidad base/adverso/estrés (O-14).
- En perpetuos, **funding es costo de primer orden** [he2024perpetual; schmeling2023cryptocarry]: se aplica por intervalo oficial en su timestamp exacto; una estrategia larga con funding positivo persistente paga carry continuamente.
- Maker fills NO se asumen sin L2; taker fee + spread conservador es el default honesto del MVP.

## 6. Métricas y función objetivo (O-11, abierta)

- **win rate ≠ esperanza**: WR 30% con payoff 4:1 es positivo; WR 70% con 1:4 es negativo. Prohibido reportar WR sin payoff/esperanza.
- Candidatas y fallos típicos: esperanza neta+IC (ignora colas), Sharpe/Sortino (manipulable, frágil con dependencia; base del DSR), log-growth (Kelly-consistente; hipersensible a colas estimadas [kelly1956new + error paramétrico]), MaxDD/Calmar (muestra única), ES+prob. de liquidación (correcto para futuros; difícil de estimar [artzner1999coherent; gkillas2018evt]), prob. de ruina.
- Recomendación vigente (propuesta): reporte multi-criterio PREINSCRITO en G2; DSR/PBO como diagnósticos; drawdown y distancia de liquidación como restricciones; esperanza neta con IC como criterio primario de continuar/parar.

## 7. Riesgo y sizing

- Medida ≠ límite [artzner1999coherent]. EWMA [longerstaey1996riskmetrics] es candidato de estimación con λ NO ratificado; límites de riesgo con colas empíricas, no gaussianas.
- Vol targeting: evidencia mixta — mejora en spanning [moreira2017volatility] vs no-implementabilidad OOS robusta [cederburg2020performance] ⇒ solo acotado por límites duros y con ablación con/sin (contradicción C1 del dossier).
- Kelly: cota teórica, jamás sizing operativo (C3). Leverage = salida restringida del risk engine (política dedicada; números en O-16).

## 8. Baselines y benchmarks (O-10)

Obligatorios en G5: FLAT permanente; LONG permanente CON funding pagado; la señal sin filtros. Benchmarks por exposición (no un índice único); factores cripto como vara de alfa incremental [liu2022commonrisk]. Controles negativos: señal aleatorizada y datos sintéticos sin señal (el pipeline no debe "encontrar" nada).

## 9. Golden datasets (G3, previo a todo backtest)

Random walk (resultado neto = −Σ costos), AR(1) con φ conocido, serie con saltos programados, huecos/duplicados/DST, ejemplos OFICIALES de P&L y liquidación del venue replicados exactamente. El backtester que no pasa esto no evalúa nada.

## 10. Registro de ecuaciones

Toda ecuación que entre al código futuro exige: fuente + página, símbolos y unidades, timing (cuándo es observable cada insumo), supuestos, casos límite y prueba asociada. Las notas de `bibliografia/notes/manual/` son el origen; el código las referenciará.

## 11. Anti-extrapolaciones (prohibidas sin marca INFERENCIA + réplica)

futuros tradicionales→perpetuos · BTC spot→futuros · otros venues→Binance/OKX · daily→4h · equities/FX→cripto · backtest→futuro · testnet→live · correlación→causalidad · win rate→esperanza · paper favorable→persistencia.
