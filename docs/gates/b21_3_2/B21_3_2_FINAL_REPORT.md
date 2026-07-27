# B21.3.2 — Informe final

**Autoridad:** mandato USER 2026-07-27 (autonomous profit-seeking Demo trading
runtime).
**No contiene:** ninguna afirmación de rentabilidad, ninguna garantía de
ganancia, ningún consejo de inversión.

## Identidad

| Campo | Valor |
|---|---|
| Worktree | `C:\Users\israe\OneDrive\Escritorio\Trading-b21-3-2` |
| Rama | `bot/b21-3-2-autonomous-profitable-demo-runtime` |
| HEAD base (B21.3.1) | `1241f14389fdb03e0efd02228e02647e9896b130` |
| Runtime root | `…\TradingData\crypto-futures-quant-lab-data\track_b\b21_3_2` |
| Config congelado | `0fbdfad70e23c6a61204652fb5a7409ce69364687346181f0b8c6478b98208aa` |
| Champion congelado | `f7da639e917dd6fb6212c0e2411601a1373f666e71c6fb1a24094335f0e1188a` |
| Contrato de runtime | `b21-3-2-autonomous-profitable-demo-runtime-v1` |
| Cuenta | Binance USDⓈ-M Futures **Demo**, host autenticado exacto Demo |
| Mainnet autenticado | no |
| Dinero real | no |

El congelamiento económico es idéntico byte a byte a B21.3: campeón, candidato,
tabla de apalancamiento y universo. Lo que B21.3.2 versiona es el contrato
**operativo**. Cualquier diferencia económica proviene del runtime, no de una
política retuneada en silencio.

## Contención verificada

- B21.3: supervisor y engine **muertos**; su raíz y evidencia intactas.
- B21.3.1: proceso **muerto**; su raíz y evidencia intactas.
- Autoarranque: la única entrada presente es la de B21.3, ya inhabilitada
  (`.disabled-by-b21-3-1`). No se destruyó ninguna entrada ajena.
- PR #63 y PR #64: sin tocar.
- Datos VALIDATION, TEST y OOS sellados: **no se abrieron**.
- B13 y Track A: **no se tocaron**.

## P0 corregido

`_process_decision` iteraba `decision.entry_signals` y llamaba a
`_execute_signal` aunque el resolver hubiera asignado `FLAT_NO_POSITION`. El
modelo de intenciones decidía bien; no era la autoridad. Había dos caminos al
exchange y sólo uno pasaba por los gates.

Ahora la única autoridad es `intent.new_entries`, con la secuencia
`decision → resolver → gates duros de seguridad → gates de riesgo →
intent.new_entries → ejecución`. Una señal no autorizada se journaliza con su
motivo; un símbolo autorizado sin señal se rehúsa, porque la autoridad no
inventa entradas.

## P1 corregidos

1. Gate duro evaluaba beta del **candidato** → ahora beta **agregada** de
   cartera.
2. Correlación transportada y nunca evaluada → límite duro congelado en 0.45.
3. `RESIZE_DOWN` declarado y no ejecutable → reducción parcial reduceOnly real
   con stop reinstalado para el remanente.
4. `SafetyContext` incompleto → diez condiciones medidas y cableadas.
5. Stop/TP incoherente → `MANDATORY_STOP_PLUS_INTENT_EXITS`, sin take-profit
   estratégico y con el motivo declarado.
6. Paridad económica no establecida → `EconomicReplay` sobre el propio
   `EconomicLedger` y el propio sizer del runtime.
7. Reparación de protección no durable → identidad protectora persistida,
   journalizada e idempotente.
8. Ventana de crash journal↔checkpoint → `POSITION_ACTION` releído del journal,
   que gana sobre el ledger.

## Defectos que nadie pidió arreglar

Ninguno estaba en la auditoría recibida. Se listan porque callarlos sería el peor
fallo de este trabajo.

1. **Un reinicio tras cualquier slot habría detenido el motor.** Las acciones de
   intención se journalizaban como `LIFECYCLE` y `LifecycleBook.replay()` las
   leía como transiciones de orden.
2. **La primera reparación real de protección habría lanzado `LifecycleError`.**
   Saltaba a `PROTECTED` desde `MANAGED` o `PROTECTED`, y la máquina no permite
   ninguna. Todas las pruebas de reparación corrían sin registro de lifecycle, de
   modo que la rama estaba muerta en los tests.
3. **Seis de las siete entradas del gate de seguridad no se escribían nunca.**
   Gates que no podían dispararse: el mismo defecto que la correlación que se
   transportaba sin evaluarse, cometido por mí al arreglar ese.
4. **Las ramas de rechazo podían convertir una anomalía en `StateError`**, porque
   `Journal.append` lanza ante un `event_id` duplicado y el mismo slot se
   reprocesa tras un reinicio.
5. **El autostart se llamaba igual en todos los gates**, así que instalar un
   sucesor reemplazaba en silencio lo que el anterior hubiera dejado arrancando.
6. **El gate Demo ligaba el commit de Git**, y el supervisor lo revalida en cada
   reinicio: commitear un documento invalidaba la autorización y habría dejado al
   bot incapaz de volver a arrancar.
7. **El replay ignoraba los stops entre salidas**, de modo que una posición podía
   mantenerse a través de su propio stop y liquidarse después a un precio más
   amable: inflaba todas las métricas.
8. **El replay consumía `RESIZE_DOWN` sin realizarlo**, así que la reducción no
   costaba nada y no protegía de nada.
9. **La equity del replay nunca se movía**, así que el estado de pérdida no
   registraba drawdown y el overlay de de-risk quedaba inerte.
10. **El probe llamaba `rest.positions(symbol)`, que no existe**, y mi propio
    doble de prueba sí aceptaba el argumento: un stub más permisivo que
    producción oculta justo los fallos que debería revelar.
11. **El precio de entrada podía quedar en 0.0** con `cumQuote` vacío, lo que
    habría colocado el stop protector en cero.
12. **Dos transiciones de lifecycle ilegales en el probe** y una excepción de
    transmisión ligada a un prefijo de intent hardcodeado de B21.3.
13. **Un parámetro `equity` ignorado** en el sizing del replay y una marca de
    tiempo perdida en la reducción parcial.

## Arquitectura y política

- **Entradas** sólo en vela cerrada confirmada, con `net_edge_lower_bound`
  positivo (edge bruto menos costo modelado menos término de incertidumbre).
  LONG y SHORT.
- **Salidas**: stop protector obligatorio; sin take-profit estratégico, con el
  motivo declarado (ningún replay evaluó un nivel de toma de ganancias).
  Realización por la máquina de intenciones: invalidación del edge, revisión
  central, horizonte ordinario máximo, plano forzado diario, tope duro de 23 h.
- **Duración** no fija: mínimo 1 h ordinario, revisión central ~4 h, máximo
  ordinario 8 h, tope duro 23 h, sin cruzar medianoche.
- **Riesgo**: tamaño por riesgo primero, luego topes de nocional, liquidez,
  bracket, mínimos del exchange, beta agregada, correlación, riesgo abierto
  total. Margen **ISOLATED**. Una pérdida sólo puede **bajar** el techo de
  apalancamiento.
- **De-risk en pérdida**: a la mitad de los umbrales letales congelados se reduce
  exposición con reduceOnly parcial. Declarado en el contrato, y declarado
  también que ningún replay lo evaluó.

## Economía (replay sobre TRAIN, in-sample)

30 días, 2 880 slots, universo íntegro de 35 símbolos, 31 round trips
(18 LONG / 13 SHORT):

| métrica | costo base | ×2 | ×3 |
|---|---|---|---|
| P&L neto (USDT) | +33.63 | +13.82 | −5.99 |
| expectancy | +1.085 | +0.446 | −0.193 |
| profit factor | 1.186 | 1.072 | 0.971 |
| acierto | 32 % | 29 % | 29 % |
| drawdown máx. | 2.3 % | 2.5 % | 2.8 % |
| Calmar | 0.295 | 0.110 | −0.044 |

**Hallazgo central: el edge es delgado y no sobrevive el triple de costos.** El
equilibrio está entre ×2 y ×3. Es in-sample y con n=31, de modo que **no**
sostiene ninguna afirmación de alpha; un negativo a ×3 sí es informativo.

**Decisión tomada con esa evidencia: no subir el apalancamiento.** El
apalancamiento escala por igual resultado y drawdown y no mejora la razón
edge/costo.

En esta ventana **ninguna** salida ocurrió por invalidación explícita del edge:
las dominan el plano forzado diario (17) y el horizonte ordinario máximo (10),
con 4 stops. La política de salida efectiva es temporal, no de deterioro de
señal.

## Validación

| Comprobación | Resultado |
|---|---|
| Validador repo | PASS |
| `compileall` | PASS |
| `git diff --check` | limpio |
| Barrido de secretos | 0 coincidencias |
| Barrido de endpoints | sólo el host **público** de datos de mercado |
| Stress 120 000 eventos (30 000 autenticados) | PASS, 0 órdenes |
| Mutaciones críticas | **29 / 29 detectadas** |
| Suites familia B21.3 | 267 PASS |
| Regresión B21.2 / B21.1 / B20 | 37 / 62 / 54 PASS |
| Suite completa | 2 251 tests; **0 fallos atribuibles a B21.3.2** |

Los 11 fallos de la suite completa se reprodujeron **idénticos** en el worktree
de rollback situado en el HEAD base: 5 preexistentes de B13 (que el mandato
prohíbe tocar) y 6 por datos locales ausentes en este worktree. Ninguno se
degradó a warning ni se silenció.

## Probe real de lifecycle y campaña

Esta sección se completa con el resultado real; hasta entonces no declara nada.

Historial honesto de intentos (todos conservados como evidencia, ninguno
promovido a PASS):

1. **FAIL — `Demo gate invalid`.** El gate ligaba el commit de Git y yo había
   commiteado un documento entre el preflight y el probe. Corregido: el gate liga
   el código, no el commit.
2. **FAIL — `new entries blocked: DEGRADED_NO_LIVE_DECISION_CYCLE`.** La
   excepción de transmisión previa a la primera decisión natural estaba ligada a
   un prefijo de intent hardcodeado de B21.3. Corregido conservando la misma
   estrechez.
3. **FAIL — `invalid lifecycle transition FILLED->FILLED`.** La entrada se llenó
   de verdad (0.0024 BTC) y el stream autenticado ya había movido el registro.
   Se descubrió además que `cumQuote` podía volver vacío y dejar el precio de
   entrada en 0.0, lo que habría colocado el stop protector en cero. El failsafe
   dejó la cuenta plana, verificado contra el exchange.
4. **Intento en curso** tras corregir ambos: entrada real 0.0024 BTCUSDT a
   64965.5 con stop reduceOnly real en 63016.5 (`algoStatus=NEW`), aislado, 2×.

## Límites que no se cruzan

- No se afirma rentabilidad ni alpha. `profitable_strategy_demonstrated=false`.
- Estado económico: `INSUFFICIENT_DEMO_SAMPLE`.
- El `quality_score` es un índice heurístico, no una probabilidad calibrada.
- La paridad económica es estructural, no evento por evento contra Demo real.
- **No se afirma ausencia de defectos desconocidos.**
