# B25 — Intraday Stochastic Alpha Engine: arquitectura

**Estado:** ACTIVE_CANONICAL
**Canónico para:** verificación en código de los defectos auditados de B24 y
arquitectura jerárquica del motor intradía B25
**Autoridad:** lectura directa de `b24alpha/*` e implementación de `b25engine/*`
**Última revisión:** 2026-07-28
**Sustituye:** ninguno
**No contiene:** resultados económicos, autorización de gate ni promoción

Ámbito: **bot intradía** (uno de los tres sistemas previstos). El bot de
horizonte corto/scalping y el bot swing **no** se implementan aquí.

Horizonte: mínimo ordinario 1 h, núcleo 4/8/12 h, tope absoluto 23 h. En un
mercado de perpetuos 24/7 no existe un cierre de sesión; la garantía operativa
de "sin overnight" es el tope absoluto de 23 h, que impide que una posición
sobreviva un día completo. Existe además un `flat` opcional a medianoche UTC,
desactivado por defecto porque truncaría la banda núcleo 4–12 h por accidente
de reloj.

## 1. Qué se reparó antes de investigar

La Fase 1 es un gate: sin ella, cualquier número posterior es literatura. Los
nueve hallazgos de la auditoría de B24 se verificaron **en el código**, no por
confianza. Resultado de la verificación:

| # | Hallazgo | Verificado | Reparación |
|---|---|---|---|
| 1 | Kill switch persistente entre folds | **Confirmado** — `killed` es una variable única inicializada antes del bucle global (`b24alpha/replay.py:197`) y nunca se reinicia; `equity`, `peak` y `day_start_equity` tampoco | Dos modos: `FOLD_ISOLATED` (equity, peak, drawdown, estado diario, racha, kills, posiciones, intents y ledger propios por fold) y `CONTINUOUS_CAPITAL` |
| 2 | Participación mal dimensionada en el costo pre-trade | **Confirmado** — `participation = config.maximum_notional_fraction` (0.125, fracción de *equity*) entra al término de impacto (`b24alpha/replay.py:523`) | `participation_of()` es la única fuente de participación y **rechaza** entradas que no sean volumen en quote; la secuencia riesgo→notional→exposición→liquidez→cuantización→participación→costo es una sola función compartida por decisión y fill |
| 3 | Límite inferior predictivo no calibrado | **Confirmado** — `sigma = 1.2816·MAD(3 predicciones) + median(RMSE/√n)` con n≈3·10⁵ (`b24alpha/forecast.py:258-262`); el segundo término es el error estándar de una media incondicional y es numéricamente ~0, el primero mide desacuerdo entre ventanas, no dispersión de un retorno futuro. `lower = |μ| − σ ≈ |μ|` | Se separan dos objetos: `se_mu` (error de estimación de la **media condicional**, sandwich cluster-robusto por semanas) y `sigma` + ley empírica de residuos estandarizados (dispersión **predictiva**, conformal split sobre ventana interna) |
| 4 | Labels close-to-close vs economía next-open | **Confirmado** — `forward_return(close, h)` (`b24alpha/forecast.py:52`) mientras la ejecución es `open[t+1]` | Todo label es `open[t+1] → open[t+1+h]`, con camino intrabar (MAE/MFE, primer toque de stop, tiempo a invalidación) tomado de `e..e+h` |
| 5 | Hard cap tardío en huecos | **Confirmado** — el intent de salida se descarta silenciosamente si `open` es NaN (`b24alpha/replay.py:281`) y la posición sobrevive | Edad en milisegundos de exchange (`age_ms`), reintento obligatorio y **backstop incondicional**: si la edad alcanza 23 h se cierra al último precio observado con `exit_price_source` explícito |
| 6 | Funding omitido en huecos | **Confirmado** — el devengo está dentro del bloque protegido por `isfinite(high) & isfinite(low)` (`b24alpha/replay.py:385-406`) | El funding se cobra por *timestamp de liquidación*, con hueco o sin él; los devengos en hueco se cuentan en diagnósticos |
| 7 | Falso positivo de cuantización | **Confirmado y ampliado** — existe el falso positivo (p. ej. notional 497.31426728481154 / precio 15.515077813399182 → 32.053, que al re-flooring cae a 32.052), y además existe un **falso negativo sistemático** peor: la `rtol=1e-5` por defecto de `np.isclose` tolera 1 paso a cantidad 100 y 100 pasos a cantidad 10 000, de modo que una violación real de medio paso se acepta en silencio | `steps_off_grid()` mide distancia a la rejilla **en pasos**, escala-invariante; `quantize_down()` repara el error binario redondeando al paso más cercano antes de truncar |
| 8 | PBO no equivalente a CSCV | **Confirmado** — método `LEAVE_ONE_FOLD_OUT_SELECTION_RANK` reportado en el campo `probability_of_backtest_overfitting_proxy` | CSCV de Bailey–Borwein–López de Prado–Zhu implementado como se especifica (C(8,4)=70 combinaciones); si sus requisitos estructurales no se cumplen, **lanza excepción** en vez de renombrar un proxy. Se añaden Deflated Sharpe Ratio y White Reality Check con bootstrap de bloques |
| 9 | "Dynamic factor" era beta rolling | **Confirmado** — `beta_common_30d = rolling_beta(..., 2880 barras)` (`b24alpha/features.py:152`), una OLS móvil sin ecuación de estado | Modelo de espacio de estados real: DLM conmutado con betas BTC/ETH como camino aleatorio, varianza de observación EWMA adaptativa con conmutación markoviana de 2 estados, y un segundo DLM de nivel local sobre la innovación idiosincrática |

Dos defectos adicionales no listados en la auditoría recibida:

- **La identidad contable de B24 era tautológica.** `net` e `identity` son la
  misma expresión literal (`b24alpha/replay.py:228-229`), de modo que
  `accounting_error_max` es exactamente 0 por construcción y no puede fallar.
  La auditoría de B25 reconstruye cada componente desde **primitivas del panel**
  (precios, cantidad, tarifario del escenario, serie de funding, volúmenes
  observados) y sólo entonces compara.
- **El precio de entrada no se verificaba contra el contrato.** Comprobar
  `entry_index > signal_index` no impide que el *precio* venga del cierre de la
  señal. La auditoría de B25 exige `entry_price == open[entry_index]`. Esta
  comprobación se añadió porque la mutación `close_to_close_execution`
  sobrevivió a la primera versión de la auditoría.

Adicionalmente, el límite de pérdida diaria de B24 nunca se liberaba: un
`daily_kill` permanente es un límite de drawdown con otro nombre. En B25 el
kill diario y el enfriamiento por racha expiran en el rollover UTC; sólo el kill
por drawdown es terminal.

### Defectos propios de B25, encontrados por sus propias pruebas

Las reparaciones introdujeron código nuevo, y ese código tuvo sus propios
defectos. Todos se encontraron por prueba antes de que existiera cualquier
resultado de evaluación:

1. **Escala condicional sin corrección de `E[log χ²]`** (prueba unitaria de
   Fase 3). La regresión de `log(residuo²)` estima `log(σ²) − 1.2704`, de modo
   que `exp(0.5·ajuste)` subestimaba σ ≈ 47 %. Corregido fijando el término para
   que los residuos estandarizados tengan varianza unitaria por construcción.
   Este hallazgo forzó el descarte del primer congelamiento de protocolo.
2. **Funding de la barra de salida, dependiente del orden** (auditoría sobre
   datos reales). Una liquidación de funding se asienta en el *cierre* de su
   barra; una posición cerrada en el `open` de la barra `e` nunca llega a ese
   cierre. El devengo por barra cobraba la liquidación a las salidas por stop y
   no a las discrecionales. Refactorizado a una única suma en rebanada
   `[entrada, salida)` calculada al cerrar, independiente del orden dentro del
   bucle. Fue el **único** componente que no reconciliaba; tras la corrección
   todos los errores de recomputación son exactamente 0.
3. **`quantize_down` no idempotente y capaz de redondear hacia arriba** (pruebas
   de propiedades). Una tolerancia absoluta de `1e-9` en «unidades de paso» es
   demasiado estricta cuando las unidades llegan a 10⁸ —el error de
   representación es ~3·10⁻⁸— y una tolerancia relativa de `1e-12` es demasiado
   laxa cuando llegan a 6·10¹⁰: absorbía un resto genuino de 0.045 pasos y
   devolvía una cantidad **mayor** que el presupuesto del llamador. Un floor de
   exchange nunca debe redondear al alza. Corregido con presupuesto relativo
   `unidades·10⁻¹⁴` acotado a 0.01 pasos, y se añadió el predicado escala-libre
   `on_step_grid()`.
4. **Identidad del ledger sin el cierre terminal forzado** (pruebas de
   propiedades, panel con apagones adversarios). El equity de cierre del último
   fold se leía antes del cierre terminal, dejando la identidad corta
   exactamente por esas operaciones. Corregido reordenando y corrigiendo la
   última muestra de la curva.

## 2. Arquitectura

```
panel 15m (rejilla regular completa; NaN = nunca observado)
   │
   ├─ estado latente de mercado ── DLM conmutado (Kalman)
   │     betas BTC/ETH, incertidumbre de estado, posterior de turbulencia
   │
   ├─ estado latente del activo ── innovación idiosincrática + DLM de nivel local
   │     drift residual y su varianza posterior, z de innovación
   │
   ├─ volatilidad condicional ── EWMA (baseline) vs HAR-RV (challenger)
   │     vol-of-vol, semivol a la baja, compresión, probabilidad de stop
   │
   ├─ ruptura y régimen ── Page-Hinkley bilateral + posterior de conmutación
   │     TREND_UP / TREND_DOWN / RANGE / TRANSITION / UNKNOWN
   │     TRANSITION y UNKNOWN no son operables
   │
   ├─ pronóstico distribucional multi-horizonte (4/8/12/23 h)
   │     μ           media condicional (ridge agrupado, ventana de ajuste interna)
   │     se_μ        error estándar cluster-robusto por semanas
   │     sigma       escala condicional HAR sobre log(residuo²), calibrada a
   │                 varianza unitaria de residuos estandarizados
   │     ley         cuantiles conformal split de la ventana interna
   │
   ├─ motor de valor de acción
   │     U(OPEN)   = μ_net − λ·max(0, −ES) ;  compite contra U(FLAT)=0
   │     U(HOLD)   = μ_restante − funding − riesgo de stop − intensidad de ruptura
   │     U(EXIT)   = −costo de salida
   │     entrada exige: LCB(media neta) > 0  Y  P(neto>0) > umbral  Y  U(OPEN)>0
   │
   ├─ sizing riesgo-primero y límites de cartera
   │     riesgo → notional → exposición → liquidez → cuantización
   │     máx. posiciones, máx. misma dirección, beta agregada, kills
   │
   └─ ejecución
         BASE_TAKER_EXECUTABLE (promocional, congelado antes de seleccionar)
         HYBRID_MAKER_TAKER_EXECUTABLE (fill pasivo probabilístico determinista,
              timeout, fallback taker, selección adversa) — no promocional
         ADVERSE_EXECUTABLE (spread e impacto peores, fills perdidos)
```

## 3. Por qué la separación de incertidumbres cambia la economía

Con la corrección, los números observados en la ventana interna son del orden
de `se_mu ≈ 2–25 bps` y `sigma ≈ 160–840 bps`. Son objetos distintos por dos
órdenes de magnitud:

- Un límite inferior sobre el **resultado** requeriría ~1.64·sigma, es decir
  260–1380 bps. Ninguna señal intradía de cripto produce una media condicional
  de ese tamaño, de modo que el criterio "cuantil inferior del retorno > costo"
  **nunca** abriría una operación. Sería un gate vacío en la dirección opuesta.
- Un límite inferior sobre la **media condicional** requiere ~1·se_mu, es decir
  2–25 bps, comparable al costo de ida y vuelta (~13–15 bps). Ese es el objeto
  correcto para decidir admisibilidad.

La consecuencia honesta es que el edge intradía, si existe, es pequeño frente
al ruido: la rentabilidad tendría que venir de muchas apuestas de expectativa
positiva pequeña, no de operaciones individuales de alta confianza. La
probabilidad calibrada `P(neto > 0)` por operación se sitúa apenas por encima
de 0.5, y el umbral congelado (0.520) refleja esa realidad en lugar de fingir
certeza.

## 4. Anidamiento

- **Externo**: ventanas de evaluación rolling-origin de seis meses dentro de
  TRAIN (2021-07 → 2025-01, siete folds contiguos).
- **Purga**: 100 barras = 25 h ≥ horizonte máximo de label (23 h) + embargo de
  8 barras. Ningún label de calibración solapa una barra de evaluación.
- **Interno**: los últimos 120 días de la calibración, purgados del ajuste.
  La media condicional se ajusta **sólo** en la ventana de ajuste interna; la
  escala condicional, la ley conformal y **la elección de horizonte** salen de
  la ventana interna. La ventana de evaluación no interviene en ninguna
  elección.

B24 elegía el horizonte por observación como `argmax` sobre tres horizontes de
la misma cantidad que después sometía al test de admisibilidad, es decir un
máximo tomado sobre el propio estadístico de prueba.

## 5. Control de multiplicidad

Todos los intentos registrados —cuatro candidatos, dos ablaciones, dos
centinelas— entran en el registro y en la deflación. Se reportan CSCV PBO,
Deflated Sharpe Ratio (que penaliza explícitamente el número de intentos),
White Reality Check con bootstrap circular de bloques, e intervalo bootstrap de
bloques del P&L neto diario.

Centinelas pre-registrados:

- **Permutación de labels por bloques**: el target de ajuste se permuta en
  bloques de ~4 días. No debe producir edge.
- **Desplazamiento futuro**: las features se desplazan una barra hacia el
  futuro. **Debe** producir un edge grande; si no lo hiciera, el arnés sería
  incapaz de detectar fuga y ningún resultado positivo sería creíble.

## 6. Estado

VALIDATION y TEST siguen sellados. `b25engine.data.assert_split_accessible`
exige un registro de desellado en disco que nombre el gate que lo autorizó.
Sin PASS de TRAIN no se abre VALIDATION; sin PASS de VALIDATION no se abre
TEST. `profitable_strategy_demonstrated` permanece `false`.
