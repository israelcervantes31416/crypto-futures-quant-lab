# Contrato B25 — Intraday Stochastic Alpha Engine

**Estado:** ACTIVE_CANONICAL
**Canónico para:** horizonte intradía, costos y participación, labels
ejecutables, incertidumbre separada, procesos estocásticos, política de acción,
riesgo y evaluación en dos modos
**Autoridad:** mandato USER B25 2026-07-28
**Última revisión:** 2026-07-28
**Sustituye:** contrato B24 como autoridad del motor intradía
**No contiene:** resultados, autorización de VALIDATION/TEST, credenciales ni
rutas de ejecución de órdenes

Estado: **TRAIN ejecutado una vez bajo protocolo pre-congelado.** VALIDATION y
TEST sellados. Sin mainnet, sin dinero real, sin transmisión de órdenes en el
paquete `b25engine`.

Sistema: **bot intradía**, uno de los tres previstos. El bot de horizonte
corto/scalping y el bot swing no se implementan en esta misión y no comparten
economía con este contrato.

## 1. Ámbito y horizonte

| Concepto | Valor |
|---|---|
| Mercado | perpetuos lineales USDT-margined, isolated conceptual (D-20) |
| Dirección | LONG / SHORT / FLAT (D-15) |
| Barra primaria | 15 min |
| Rejilla de decisión | cierre confirmado que cae en hora exacta |
| Ejecución mínima | `open[t+1]` |
| Mínimo ordinario de tenencia | 1 h |
| Núcleo | 4 h / 8 h / 12 h |
| Tope absoluto | 23 h, sobre reloj de exchange, con backstop incondicional |
| Overnight | prohibido por el tope de 23 h; `flat` opcional a medianoche UTC desactivado por defecto |
| Leverage económico | 1× en investigación; máximo 2× si se autorizara Demo; 3×/5×/6× desactivados |

## 2. Datos

Se consume **de sólo lectura** el dataset multianual congelado por B24
(`b24_multiyear_c5837d35e1ebe8836e05`): 40 símbolos, 5 feeds oficiales, 14 046
archivos mensuales verificados por SHA-256, WARMUP 2019-09…2019-12, TRAIN
2020…2024, VALIDATION 2025 sellado, TEST H1-2026 sellado. No se vuelve a
descargar: repetir la adquisición no cambiaría nada y arriesgaría un split
sellado.

El panel es una **rejilla regular completa** de 15 min; `NaN` significa
*nunca observado*, nunca «rellenar». El universo es point-in-time mensual con
selección por liquidez rezagada y salida natural de contratos deslistados.

Acceso a splits sellados: `b25engine.data.assert_split_accessible` exige un
registro de desellado en disco que nombre el gate que lo autorizó. No existe
ruta de código que abra VALIDATION o TEST sin ese registro.

## 3. Costos y participación

Un único modelo de costo, una única secuencia de dimensionamiento, compartida
por la decisión y por el fill:

```
riesgo (fracción de equity)      → notional por riesgo
                                 → límite de exposición
                                 → límite de liquidez
                                 → cuantización al step del exchange
                                 → notional cuantizado
                                 → volumen quote causal
participación = notional / volumen quote de la barra
costo por lado = mult · (fee + max(slippage_min, spread·k/2) + impacto·√participación)
```

`participation_of()` es la **única** fuente de participación y rechaza entradas
que no sean volumen en quote: una fracción de equity ya no puede alcanzar el
término de impacto. La liquidez pre-trade es la media geométrica móvil de 24 h
del volumen quote (geométrica, no aritmética: un pico de liquidaciones
inflaría la estimación y subestimaría la participación, que es precisamente la
dirección que favorece a un backtest).

Escenarios de ejecución:

| Escenario | Promocional | Notas |
|---|---|---|
| `BASE_TAKER_EXECUTABLE` | **sí** | taker 5 bps/lado, slippage mínimo 1.5 bps, impacto 15 bps·√p |
| `HYBRID_MAKER_TAKER_EXECUTABLE` | no | fill pasivo determinista p=0.45, timeout 2 barras, fallback taker, selección adversa 2.5 bps |
| `ADVERSE_EXECUTABLE` | no | spread ×1.5, impacto 25 bps·√p, cap de liquidez a la mitad, 1 de cada 13 fills perdido |

El escenario promocional se congeló **antes** de seleccionar candidato. Maker
no puede justificar promoción.

## 4. Labels ejecutables

Todo objetivo es `open[t+1] → open[t+1+h]` para `h ∈ {16, 32, 48, 92}` barras
(4/8/12/23 h). El camino intrabar —MFE, MAE, primer toque del stop, barras
hasta invalidación— se toma de `e..e+h` inclusive, porque la posición existe
desde el open de `e`. Los labels netos descuentan costo esperado y funding
esperado **causales**; el funding realizado y el costo realizado se usan sólo
para puntuar y auditar, nunca como feature.

## 5. Incertidumbre

Dos objetos distintos, nunca intercambiables:

| Objeto | Estimador | Uso |
|---|---|---|
| `se_mu` | sandwich cluster-robusto, clusters = semana calendario | admisibilidad de entrada (límite inferior sobre la **media condicional**) |
| `sigma` + ley empírica | escala HAR sobre `log(residuo²)` calibrada a varianza unitaria; conformal split sobre ventana interna | probabilidades, riesgo de stop, CVaR, sizing |

Clusters temporales, no por símbolo: en un timestamp los 40 perpetuos comparten
el factor de mercado, y los labels de 23 h solapan. Un cluster temporal absorbe
ambas dependencias.

Prohibido: usar `RMSE/√n` como intervalo predictivo de una operación nueva.

## 6. Procesos estocásticos

- **Estado latente de mercado y de activo**: DLM conmutado (Kalman) con betas
  BTC/ETH como camino aleatorio, varianza de observación EWMA adaptativa con
  conmutación markoviana de dos estados, y DLM de nivel local sobre la
  innovación idiosincrática. No es una regresión móvil y el contrato lo declara
  explícitamente.
- **Volatilidad condicional**: EWMA como baseline, HAR-RV como challenger;
  la comparación es por pérdida QLIKE y por calibración condicional, no por
  narrativa.
- **Ruptura y régimen**: Page-Hinkley bilateral online más el posterior de
  turbulencia. `TRANSITION` y `UNKNOWN` **no son operables**.

## 7. Política de decisión

Para cada estado se valoran las acciones y se toma la mejor; el valor de no
hacer nada es cero y compite de verdad.

Entrada sólo si se cumplen **todas**:

1. `LCB(media neta esperada) > 0` con `z = 1.0`;
2. `P(retorno neto > 0) > 0.520` con probabilidad calibrada;
3. `U(OPEN) > U(FLAT) = 0`, con `U = μ_net − 0.06·max(0, −ES₅%)`;
4. probabilidad de stop ≤ 0.55;
5. régimen operable;
6. posterior de turbulencia ≤ 0.85 e intensidad de ruptura ≤ 0.55.

Un pronóstico puntual positivo **no** abre una operación.

Salida por: deterioro del valor de mantener frente a salir, stop protectivo,
kill de riesgo, tope de 23 h, o frontera de fold (artefacto de evaluación, nunca
regla de alpha).

## 8. Riesgo y cartera

| Límite | Valor |
|---|---|
| Riesgo por posición | 0.35 % del equity |
| Notional máximo por posición | 12.5 % del equity |
| Posiciones simultáneas | 3 |
| Máximo en la misma dirección | 2 |
| Beta absoluta agregada | 2.5 × equity |
| Drawdown kill | 20 % (**terminal**) |
| Pérdida diaria kill | 4 % (**expira en el rollover UTC**) |
| Racha de pérdidas | 8 (enfriamiento hasta el rollover UTC) |
| Stop | obligatorio, 0.8 × volatilidad diaria, acotado a [1.2 %, 7.0 %] |

Prohibido y no implementado: martingale, promediar a la baja, añadir a
perdedoras, redimensionar al alza, grid sin stop, aumentar leverage para
recuperar.

## 9. Evaluación

Dos modos con el mismo núcleo económico:

- `FOLD_ISOLATED` — cada fold arranca con equity, peak, drawdown, estado diario,
  racha, kills, posiciones, intents y ledger propios. Mide **generalización**.
- `CONTINUOUS_CAPITAL` — el capital y los estados persisten cronológicamente.
  Mide **supervivencia operativa**.

Nunca se usa un kill global para calcular `positive_fold_share` ni la mediana
por fold.

Anidamiento: siete ventanas rolling-origin de seis meses; purga de 100 barras
(23 h de horizonte máximo + 8 de embargo); ventana interna de 120 días purgada
del ajuste, donde se eligen la escala, la ley conformal y **el horizonte**. La
ventana de evaluación no participa en ninguna elección.

## 10. Multiplicidad

Todos los intentos —cuatro candidatos, dos ablaciones, dos centinelas— entran en
el registro y en la deflación: CSCV PBO (Bailey–Borwein–López de Prado–Zhu),
Deflated Sharpe Ratio, White Reality Check con bootstrap circular de bloques e
intervalo bootstrap del neto diario. Si CSCV no puede calcularse correctamente,
la función **lanza excepción** en lugar de renombrar un proxy.

## 11. Auditoría

La auditoría reconstruye gross, fees, costo de ejecución, funding, participación
y neto desde **primitivas del panel**, y verifica además que el precio de entrada
sea exactamente `open[entry_index]`. Comprobar sólo `entry_index > signal_index`
no impide que el precio venga del cierre de la señal.

Suite de mutaciones; todas deben morir: propagar el kill entre folds, sustituir
participación por fracción de equity, omitir funding en huecos, congelar el
reloj en huecos, ejecutar close-to-close, relajar la cuantización.

## 12. Estados terminales autorizados

`B25_REPLAY_REPAIR_FAILED`, `B25_TRAIN_NO_PASS`, `B25_VALIDATION_FAIL`,
`B25_TEST_FAIL`, `B25_SHADOW_CANDIDATE_RUNNING`, `B25_DEMO_CANDIDATE_RUNNING`.

`profitable_strategy_demonstrated` permanece `false`.
