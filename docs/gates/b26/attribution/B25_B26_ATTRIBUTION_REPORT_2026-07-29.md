# Atribución económica completa B25 → B26 (2026-07-29)

**Estado:** `B25_B26_ATTRIBUTION_COMPLETE`

**Fase:** 3 de `INTRADAY_ALPHA_DISCOVERY`

**Split:** `WARMUP+TRAIN`; WARMUP sólo para causalidad de features

**Control:** B25 reproducido, `B25-H4-HIERARCHICAL-FULL`

**Tratamiento:** B26 terminal, `B26-C4-ORTHOGONAL-REGIME-MOE`

**No autoriza:** promoción, B27, sleeves, modelos nuevos, VALIDATION, TEST,
shadow, Demo, órdenes ni dinero real

## 1. Respuesta causal

B26 terminó **551.105014 USDT peor en net** que B25. No fue porque gastara más:
redujo el costo total en **1 180.534363 USDT**, pero destruyó
**1 731.639377 USDT de gross**, una pérdida de borde 1.47 veces mayor que el
ahorro de costos. El principal daño aislado fue el router aprendido
(−581.074045 USDT frente al mismo core simple); después aparecen costos de
ejecución (−297.550580 USDT causalmente, con respuesta endógena de trades) y
competing hazards (−127.258155 USDT).

La reducción de turnover, operaciones y drawdown de B26 es real, pero no
preserva economía: se obtuvo junto con PF < 1, expectancy negativa, net
aislado −504.791825 USDT y capital continuo −490.971853 USDT.

## 2. Diseño preregistrado e integridad

La preregistración
[`B25_B26_ATTRIBUTION_PREREGISTRATION_2026-07-29.json`](B25_B26_ATTRIBUTION_PREREGISTRATION_2026-07-29.json)
(SHA-256 `eede4ac5…bca962`) fija antes de comparar:

- dataset `b24_multiyear_c5837d35e1ebe8836e05`, 40 símbolos, 187 104 barras
  incluyendo WARMUP y siete outer folds;
- `ReplayConfig` `1f55a4e5…b85e01`, política `c3021aea…1ee4a9` y escenario de
  ejecución `c5192198…a4c29`;
- fits deterministas y seeds `20260728` para inferencia por bootstrap;
- el único factor o bloque modificado en cada contraste;
- los 40 hashes de fuentes económicas B25/B26. Incluye explícitamente
  `b26engine/replay.py` = `3aa808af…9974ed`, aunque no estaba en
  `B26_ECONOMIC_SOURCES`.

Cada control se ejecutó dos veces antes de su comparación. Los once controles
usados dieron `PASS_DELTA_ZERO`: Δ net 0, firma idéntica y ledger idéntico. La
reproducción fresca de B25 y B26 coincide exactamente con sus resultados
terminales en todas las métricas económicas (máximo delta absoluto 0).

El primer `ATTR-FLAT` con `mu=0` fue rechazado: la política sensible a funding
abrió 11 round trips. El control corregido declara `mu`, `se_mu` y `sigma` no
disponibles; dos ejecuciones dieron 0 trades, gross, costos y net, con ledger
vacío `e3b0c442…b855`. E6 y E8, sin señal OOF ejecutable, quedan
`INCONCLUSIVE`, no neutrales.

Los hashes terminales permanecieron intactos:

| Evidencia | SHA-256 |
|---|---|
| B25 protocol freeze | `20bb9c78…dea92` |
| B25 TRAIN result | `286ac92c…bc1a` |
| B26 Confirmation 2 protocol freeze | `31b06f4b…a5b95` |
| B26 Confirmation 2 TRAIN result | `211f98cf…055a581` |

VALIDATION, TEST y OOS no se abrieron; `sealed_splits_opened=[]`.

## 3. Endpoint completo

Funding negativo es un crédito. `Costo total = fees + slippage/ejecución +
funding`.

| Métrica | B25 control | B26 tratamiento | B26 − B25 |
|---|---:|---:|---:|
| Gross (USDT) | 1 510.722134 | −220.917243 | **−1 731.639377** |
| Fees | 1 170.047338 | 253.018434 | −917.028904 |
| Slippage/ejecución | 382.737715 | 80.527222 | −302.210493 |
| Funding | −88.376108 | −49.671074 | +38.705034 |
| Costo total | 1 464.408946 | 283.874583 | **−1 180.534363** |
| Net (USDT) | 46.313189 | −504.791825 | **−551.105014** |
| Profit factor | 1.003876 | 0.790480 | −0.213396 |
| Expectancy/trade | 0.009862 | −0.489139 | −0.499002 |
| Round trips | 4 696 | 1 032 | −3 664 |
| Turnover/equity | 467.939638 | 101.265126 | −366.674512 |
| Max drawdown | 0.243340 | 0.074275 | −0.169065 |
| Folds positivos | 3/7 | 2/7 | −1 |
| Mediana de fold (USDT) | −41.431366 | −15.759527 | +25.671839 |
| Net capital continuo | −12.559080 | −490.971853 | **−478.412773** |

Ledger aislado B25: `c1e6774e…dd965`; B26:
`bc03f042…173752b`. Los 23 brazos tienen auditoría de ledger válida. El detalle
completo por brazo está en
[`B25_B26_ATTRIBUTION_ARM_METRICS_2026-07-29.csv`](B25_B26_ATTRIBUTION_ARM_METRICS_2026-07-29.csv).

## 4. Tabla de contribuciones

Los deltas son contrastes causales preregistrados, no una descomposición Shapley:
no deben sumarse entre sí porque varios usan controles distintos y existen
interacciones.

| Orden | Componente / contraste | Δ gross | Δ costo total | Δ net USDT | Clasificación |
|---:|---|---:|---:|---:|---|
| 1 | Dataset, universo, panel y folds | 0 | 0 | 0 | `ECONOMICALLY_NEUTRAL` |
| 1 | E4/E8 ortogonal bajo router estructural | −2.425 | −0.024 | −2.402 | `INTERACTION_DEPENDENT` |
| 2 | E1: trend/residual + targets multi-horizonte, standalone | +118.243 | −5.271 | +123.514 | `ECONOMICALLY_HELPFUL` |
| 2 | E2 standalone | −27.100 | +774.153 | −801.253 | `ECONOMICALLY_HARMFUL` |
| 2 | E3 standalone | +122.598 | +352.599 | −230.001 | `ECONOMICALLY_HARMFUL` |
| 2 | E4 standalone | +95.080 | +162.482 | −67.402 | `ECONOMICALLY_HARMFUL` |
| 2 | E5 standalone | −188.458 | +111.408 | −299.866 | `ECONOMICALLY_HARMFUL` |
| 2 | E6 standalone, sin OOF ejecutable | 0 | 0 | 0 | `INCONCLUSIVE` |
| 2 | E7 standalone | −203.059 | +432.610 | −635.670 | `ECONOMICALLY_HARMFUL` |
| 2 | E8 standalone, sin OOF ejecutable | 0 | 0 | 0 | `INCONCLUSIVE` |
| 2 | Agregación de targets E1 multi-horizonte vs H92 | +259.234 | −229.373 | +488.607 | `INTERACTION_DEPENDENT` |
| 3 | Agregación estructural: promedio simple vs mejor experto fijo | +99.668 | −321.957 | +421.625 | `ECONOMICALLY_HELPFUL` |
| 3 | Router aprendido del core vs core simple | −353.113 | +227.961 | **−581.074** | `ECONOMICALLY_HARMFUL` |
| 3 | Exclusión del inner-best por fold | +1.514 | +2.763 | −1.249 | `ECONOMICALLY_HARMFUL` |
| 4 | Competing-hazard survival shrinkage | −216.496 | −89.237 | −127.258 | `ECONOMICALLY_HARMFUL` |
| 4 | Máscara de elegibilidad de régimen | 0 | 0 | 0 | `ECONOMICALLY_NEUTRAL` |
| 5 | Sizing/portfolio realmente ejecutado | 0 | 0 | 0 | `ECONOMICALLY_NEUTRAL` |
| 5 | Mean-CVaR/greedy propuesto, no ejecutado | — | — | — | `INCONCLUSIVE` |
| 6 | Fees + spread/slippage + impacto | +27.601 | +325.152 | −297.551 | `ECONOMICALLY_HARMFUL` |
| 6 | Semántica terminal B26, modo aislado | 0 | 0 | 0 | `ECONOMICALLY_NEUTRAL` |
| 6 | Semántica terminal B26, capital continuo | −17.767 | −2.622 | −15.145 | `ECONOMICALLY_HARMFUL` |
| 6 | Capital continuo vs fold aislado en C4 | — | — | +13.820 | `ECONOMICALLY_HELPFUL` |
| 7 | E4/E8 dentro del router aprendido | +15.820 | −3.311 | +19.130 | `INTERACTION_DEPENDENT` |

### 4.1 Datos, universo y panel

B25 y B26 consumen el mismo dataset B24, universo y fronteras de folds. No hay
un delta económico atribuible a cambiar observaciones. La disponibilidad
ortogonal se separó como bloque: es levemente perjudicial con el router
estructural (−2.402), pero útil dentro del aprendido (+19.130); por eso es una
interacción, no un efecto de datos puro.

### 4.2 Features y targets

Sólo E1 fue útil standalone (+123.514). E2, E3, E4, E5 y E7 destruyeron net;
E3 y E4 incluso tuvieron gross positivo que los costos convirtieron en pérdida.
E6/E8 no son evaluables.

El multi-horizonte E1 mejora +488.607 frente al H92 preregistrado. Sin embargo,
H48 standalone alcanzó net +289.053, PF 2.3967 y 5/7 folds positivos, mejor que
E1 multi. H48 es uno de 19 intentos y no fue el brazo seleccionado: se registra
como señal exploratoria, **sin promoción ni tuning posterior**.

### 4.3 Modelo, señales y abstención

El promedio estructural convirtió C1 −366.875 en C2 +54.750, principalmente al
reducir 1 015 operaciones y 321.957 USDT de costo. El core simple fue también
positivo (+57.152). Al sustituir esa regla por el router aprendido, C3 cayó a
−523.922: perdió 353.113 de gross, añadió 227.961 de costo y 680 operaciones.
Es el mayor destructor aislado.

Excluir el experto elegido por inner validation cambió apenas −1.249 net: la
selección inner-best aportó una ayuda local pequeña, insuficiente para rescatar
el tratamiento.

### 4.4 Régimen y selección

Competing hazards redujo trades y costos, pero destruyó más gross del que ahorró:
−127.258 net. La máscara de elegibilidad de régimen fue redundante: señales
finitas ya sólo aparecían en regímenes operables, con ledger y todas las
métricas exactamente iguales.

### 4.5 Sizing y construcción de cartera

El terminal ejecuta el `ReplayConfig` de B25 sin cambios. Las funciones
`robust_mean_cvar_select` y `greedy_select` de `b26engine/portfolio.py` no son
importadas ni llamadas por campaign, campaign2, model o replay. El sizing
ejecutado es neutral; la construcción mean-CVaR propuesta es `INCONCLUSIVE`,
no una causa demostrada del resultado.

### 4.6 Ejecución, costos y contabilidad

Contra el brazo de costos de ejecución cero, habilitar fees, spread/slippage e
impacto empeora net −297.551. El delta no equivale mecánicamente a los
283.875 USDT contables del terminal porque quitar costos altera entradas y
trades: el brazo cero-coste hizo 3 212 round trips y terminó −207.241 net.

La atribución controlada de semánticas terminales ya aislada en
[`B25_B26_TERMINAL_SEMANTICS_ATTRIBUTION_2026-07-29.md`](../../b25/reproduction/B25_B26_TERMINAL_SEMANTICS_ATTRIBUTION_2026-07-29.md)
es neutral en fold aislado y −15.145 net en capital continuo; corrige fills no
ejecutables y no cambia ningún PASS/FAIL. La contabilidad continua propia de C4
recupera +13.820 frente al agregado aislado, pero permanece muy negativa.

### 4.7 Interacciones materiales

El bloque ortogonal cambia de signo: −2.402 bajo la regla estructural y +19.130
dentro del router aprendido. E4 standalone pierde −67.402 y E8 no ejecuta, de
modo que el pequeño beneficio conjunto no justifica conservarlos como expertos
independientes. La interacción tampoco compensa los −581.074 del router.

## 5. Multiplicidad e incertidumbre

| Familia | Trials | PBO | DSR seleccionado | Reality Check p | SPA p |
|---|---:|---:|---:|---:|---:|
| B25 congelado | 6 | 0.757143 | 0.270938 | 0.829 | no implementado |
| Atribución B26 | 19 | 0.142857 | 0.000000104 | 0.542 | 0.0305 |

Para C4, el bootstrap temporal da media −0.448305 USDT/día, intervalo
[−0.863095, −0.097874] y probabilidad de media positiva 0.014. El Reality Check
no rechaza la familia. SPA sí detecta al menos una alternativa en la familia,
pero **no identifica ni valida C4**: C4 tiene DSR prácticamente cero y resultado
negativo. El candidato visible H48 no puede promoverse tras 19 intentos.

E6 y E8 son columnas de varianza cero. SPA emitió dos `RuntimeWarning` de
división inválida al studentizar esas columnas; no hubo excepción y se
mantuvieron como intentos no ejecutables para no reducir retrospectivamente el
denominador de multiplicidad.

## 6. Recomendación concreta

**Conservar**

- B25 congelado como control económico y su contrato de replay/costos/ledger.
- La adquisición pública, durabilidad, locks, hashes, manifests y recuperación
  de B26; esta atribución no cuestiona esa baseline de datos.
- El promedio estructural simple y E1 sólo como componentes de investigación
  preregistrada: mostraron economía positiva aislada, no una estrategia
  promovible.

**Descartar como componentes económicos de la siguiente campaña**

- C4 terminal y el router aprendido actual.
- Competing hazards con su calibración actual.
- E2, E3, E4, E5 y E7 como expertos standalone.
- La exclusión inner-best: añadió complejidad sin beneficio.

**Reutilizar sólo bajo un nuevo contraste preregistrado**

- E4/E8 como bloque de interacción, nunca como efecto independiente; E8 exige
  primero un brazo OOF ejecutable.
- La idea multi-horizonte de E1, tomando el promedio estructural como control.
  H48 queda como observación exploratoria, no como elección retrospectiva.
- Mean-CVaR/greedy únicamente si una campaña futura prueba que se ejecuta; no
  atribuirle el daño ni adjudicarle mejora con el terminal actual.

La siguiente campaña debería partir del core simple/promedio estructural,
mantener exactamente el evaluador B25 y modificar **un solo bloque por vez**.
Este reporte no inicia esa campaña ni FASE 4.

## 7. Artefactos

- Resultado machine-readable:
  [`B25_B26_ATTRIBUTION_RESULT_2026-07-29.json`](B25_B26_ATTRIBUTION_RESULT_2026-07-29.json).
- Métricas de los 23 brazos:
  [`B25_B26_ATTRIBUTION_ARM_METRICS_2026-07-29.csv`](B25_B26_ATTRIBUTION_ARM_METRICS_2026-07-29.csv)
  (SHA-256 `d9fb0534…d39add`).
- Resultado runtime primario: SHA-256 `c189dd17…01979de`.
- Resultado corregido del control plano: SHA-256 `ab35a8f9…3336d`.
- Preregistración y 40 hashes económicos:
  [`B25_B26_ATTRIBUTION_PREREGISTRATION_2026-07-29.json`](B25_B26_ATTRIBUTION_PREREGISTRATION_2026-07-29.json).

Ningún freeze, manifest ni resultado terminal fue modificado. No se abrió
material sellado y no se accedió a credenciales.
