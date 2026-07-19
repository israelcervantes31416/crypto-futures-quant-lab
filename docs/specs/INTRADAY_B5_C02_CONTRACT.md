# Contrato congelado B5-C02 — reversión del z-score del basis 32×15m

**Estado:** ACTIVE_CANONICAL
**Canónico para:** reglas, pantalla TRAIN y límites de consumo del candidato B5-C02
**Autoridad:** acto humano USER de congelación B5-C02 del 2026-07-18
**Última revisión:** 2026-07-18
**Sustituye:** ninguno; C01 permanece intacto y consumido
**No contiene:** VALIDATION, TEST, búsqueda, retuning ni autorización operativa

## Alcance e identidad

`B5-C02-MR15-BASISZ32` es el candidato 2/6 y el primer slot 15m de la
familia nueva `BASIS_MEAN_REVERSION` (1/2). El acto USER de esta congelación es
el acto humano que B1 exige para introducir una familia nueva; no recicla C01,
no amplía el presupuesto total de seis candidatos y no altera D-20…D-40.
BTCUSDT es discovery y se ejecuta primero. ETHUSDT es `LOCKED_FROM_BTC`, con la
misma huella, ventana y umbrales, sin retuning ni derecho a descarte.

Una corrida real que publique el manifest `COMPLETE` consume C02 cualquiera
que sea `PASS`, `FAIL` o `INSUFFICIENT`. Un defecto técnico anterior a ese
manifest no consume el slot y no autoriza una repetición automática.

La corrida real ya publicó el manifest `COMPLETE` y consumió C02. El estado
post-run congelado es `CANDIDATE_RUN_STATE = "CONSUMED"`: `run_c02` queda
cerrado permanentemente y toda invocación falla antes de verificar B34, leer
datos económicos, resolver o crear el directorio candidato y producir archivos.
El cierre no depende de `output_root`, de la presencia de artefactos locales,
de una unidad o equipo concretos ni admite override por parámetro, CLI, entorno
o flag de prueba. Solo `verify_candidate_manifest` permanece habilitado para
verificación read-only del paquete ya publicado.

Fuera de alcance: parámetros alternativos, optimización, búsqueda, C01,
aggTrades, WebSocket, VALIDATION, TEST, Track A, testnet, shadow, live, órdenes,
trading o dinero real.

## B5-C02-REQ-001 — Datos, basis y causalidad

La única fuente es el dataset B34
`b34_analytic_e1f02dbe8cd0daf30c3c`, verificado integralmente contra el manifest
SHA-256 `b15b8fd8b2e2807d67e92faed1003ab37048fc4f7f4053789516fe95d6b10997`.
VALIDATION y TEST se verifican solo estructuralmente y permanecen sellados; solo
las 1,728 barras TRAIN por símbolo entran a señales, ventanas o métricas.

La única variable de estrategia es
`basis_close = mark_close / index_close - 1`. Para la decisión de la barra
confirmada `t`, la media y sigma usan exactamente `t-32…t-1`; `t` se excluye de
su propia ventana y solo se compara con ella al cierre. El target decidido en
`t` se llena al open de `t+1`; same-bar y datos futuros están prohibidos.

## B5-C02-REQ-002 — Estadística y señal

Con aritmética decimal determinista de precisión fija:

- `mean_t = sum(basis[t-32:t]) / 32`;
- `variance_t = sum((basis_i - mean_t)^2) / 32` (poblacional);
- `sigma_t = sqrt(variance_t)`;
- `z_t = (basis_close_t - mean_t) / sigma_t`.

Las primeras 32 barras TRAIN son warmup. La ventana puede cruzar medianoche y
no se reinicia. Si `sigma_t=0`, la barra no produce señal. Long exige
estrictamente `z_t < -1.5`; short exige estrictamente `z_t > 1.5`; las
igualdades no entran. Un long sale con `z_t >= 0` y un short con `z_t <= 0`.

La posición persiste sin señales de salida. Señales repetidas no agregan
turnover. No hay pyramiding ni addons y la exposición pertenece a `{-1,0,1}`.
Un extremo opuesto puede pedir reversión para el open siguiente, con turnover
2 y una nueva entrada; si el límite diario la bloquea, la posición solo cierra.

## B5-C02-REQ-003 — Reloj y límites fail-closed

Las entradas ejecutables están entre 00:15 y 19:45 UTC inclusive, máximo cuatro
por símbolo/día; una reversión cuenta como entrada y una salida flat no. Una
señal bloqueada no se aplaza. Salidas siempre se permiten. A las 23:45 se fuerza
flat y el día siguiente comienza flat; overnight debe ser cero.

Después de exactamente ocho barras ejecutadas se pide flat para el open
siguiente. Ninguna posición puede superar 16 barras; cualquier exceso es
`TECHNICALLY_INVALID`. La precedencia mecánica es forced-flat → warmup/sigma
cero → time stop → salida/reversal estructural → entrada/mantenimiento. Un time
stop coincidente solicita flat, no reversión.

## B5-C02-REQ-004 — Motor, escenarios y costos

La estrategia solo produce targets causales. `b34.backtester` es la única
autoridad de P&L: mark-to-market, equity multiplicativa, funding real, turnover,
fee y slippage. Fee taker fijo 0.0005 por lado; maker, rebates, BNB y VIP son
false. Fee, slippage y funding permanecen separados.

Slippage por lado (bps): BASE BTC/ETH 1/2, ADVERSE 3/5 y STRESS 8/12. Los tres
escenarios usan señales y exposiciones idénticas; solo cambia slippage. BTC y
sus tres escenarios se completan antes de ETH. El config y su fingerprint se
verifican inmutables antes y después de la réplica.

## B5-C02-REQ-005 — Pantalla TRAIN predefinida

La precedencia es `TECHNICALLY_INVALID` → `TRAIN_INSUFFICIENT_ACTIVITY` →
`TRAIN_SCREEN_PASS` → `TRAIN_SCREEN_FAIL`. BTC obtiene PASS solo si satisface
simultáneamente cero infracciones técnicas, al menos 10 entradas, al menos cinco
días UTC activos, neto BASE >0, neto ADVERSE >0, MaxDD BASE <0.06 y overnight
cero. Menor actividad produce INSUFFICIENT; actividad suficiente con fallo
económico o de riesgo produce FAIL. STRESS es diagnóstico y ETH no decide.

La invalidez técnica se deriva desde signals y ledgers y precede a retornos:
causalidad/integridad, same-bar, exposición, horario, límite diario, holding,
forced-flat, overnight, retuning, igualdad de escenarios, fingerprint BTC/ETH
y cualquier consumo de VALIDATION/TEST. Esta clasificación es TRAIN, no OOS.

## B5-C02-REQ-006 — Artefactos y exact-once

El directorio local ignorado usa candidato/fingerprint SHA-256 y publica
exactamente 17 artefactos: snapshot del config, referencia de fuente, pantalla,
dos signals, seis ledgers y seis summaries, más un manifest no autorreferente.
Los paths son relativos y seguros; cada archivo lleva SHA-256 y tamaño; las
escrituras son atómicas y overwrite está prohibido. El manifest aparece último.

El verificador exige igualdad exacta contrato=manifest=filesystem, sin paths
duplicados, faltantes, extras o inseguros. Recalcula ventanas, targets, métricas,
pantalla y hashes desde signals y ledgers, y en la corrida real vuelve a
conciliar `basis_close` contra las barras TRAIN B34 verificadas.

Después del manifest `COMPLETE` y del consumo del slot, el estado post-run
`CONSUMED` es irreversible: la corrida económica no puede repetirse aunque se
elija otro output root, falte el directorio local o los artefactos se eliminen
accidentalmente. La verificación read-only no consume datos ni slots.

## Trazabilidad

| Requisito | Decisión/evidencia | Prueba directa |
|---|---|---|
| B5-C02-REQ-001 | acto USER C02 + manifest B34 | `ConfigIdentityAndCausalityTests` y guard TRAIN-only |
| B5-C02-REQ-002 | congelación C02 | `RollingStatisticsTests` y `SignalStateTests` |
| B5-C02-REQ-003 | congelación C02 | `TimingHoldingAndActivityTests` y regresiones técnicas |
| B5-C02-REQ-004 | B34 + costos USER | `CostsScenariosAndScreenTests` |
| B5-C02-REQ-005 | pantalla USER previa | tests PASS/FAIL/INSUFFICIENT/TECHNICALLY_INVALID |
| B5-C02-REQ-006 | política local + exact-once | `BundleAndCliTests` y `BundleCorruptionTests` |

La evidencia de la corrida única se registra en
[`../gates/b5/evidence/B5_C02_TRAIN_RESULT_2026-07-18.md`](../gates/b5/evidence/B5_C02_TRAIN_RESULT_2026-07-18.md).
