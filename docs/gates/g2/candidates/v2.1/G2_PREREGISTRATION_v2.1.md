# Prerregistro G2 v2.1 — research_continuous causal y exact-once

**Estado:** V2_1_HUMAN_RATIFIED_PENDING_TECHNICAL_FREEZE
**Canónico para:** candidato autosuficiente que corrige v2.0 sin modificarla
**Autoridad:** D-23…D-35 y ratificación USER v2.1
**Fecha:** 2026-07-16
**No contiene:** resultados, acceso validation/test, autorización G6/testnet/live

## 1. Linaje e inmutabilidad

V1 y v2.0 permanecen inmutables con SHA-256 respectivos
`4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b` y
`2ce3b43a942cd9b467daf4c3351579068ec3a487f061dfe510de0a880de8b73c`.
V2.0 conserva su dictamen FAIL. V2.1 no reinterpreta ese resultado: materializa
D-35 y resuelve cada hallazgo en rutas nuevas.

## 2. Hipótesis y objetivo — D-27 único

La hipótesis, nula, estimando, bootstrap y clasificación son exactamente D-27.
El objetivo económico único es la media aritmética de retornos simples netos de
portafolio en bloques consecutivos no solapados de 30 días frente a `FLAT=0`.
No es outperformance frente al benchmark sin banda.

- POSITIVE: límite inferior bootstrap 95 % base `>0`, media base observada
  `>=mean(delta_k)`, media adverse `>0` y al menos 12 bloques completos.
- NEGATIVE: límite superior bootstrap 95 % base `<=0`, siempre con insumos
  evaluables y mínimo de bloques satisfecho.
- INCONCLUSIVE: cualquier otro caso, incluido `<12` bloques, ausencia causal o
  cobertura insuficiente.

Bootstrap: moving-block sobre retornos simples netos 4h, longitud 180,
composición geométrica a 30 días, 10,000 réplicas, percentiles 2.5/97.5 y seed
`SHA-256("G2-CRYPTO-PERP-MVP|O-11|v0.2")` con `sha256-counter-v1`.
Cada retorno conserva timestamp. Ningún bloque observado ni ventana bootstrap
puede cruzar un intervalo no evaluable o no consecutivo; un hueco reinicia la
cadena de retornos.

## 3. Estrategia, universo y controles sin cambios

- TSMOM SIMPLE, LONG/SHORT/FLAT.
- BTCUSDT y ETHUSDT, perpetuos lineales USDT del venue activo G3.
- 4h primaria; daily es control obligatorio.
- `r90=ln(close_t/close_t-540)` en 4h y 90 barras daily.
- `sigma30`: 180 retornos 4h o 30 daily, `ddof=1`.
- Pesos inverse-vol entre estados activos, normalizados por gross.
- Banda primaria round-trip fija `b=2×(0.0005+0.0006)=0.0022`.
- Controles D-26 completos en el mismo trial: FLAT/cash, LONG permanente BTC,
  LONG permanente ETH, portafolio LONG BTC+ETH inverse-vol, `sign(r90)` sin
  banda y control negativo por permutación circular conjunta de los **pesos
  target primarios** en bloques completos y consecutivos de 30d. Requiere al
  menos dos bloques, fuerza offset circular no cero y usa seed material exacta
  `G2-CRYPTO-PERP-MVP|D-26|joint-target-weight-block-permutation|v2.1`, sin
  prefijo, sufijo ni wrapper heredado: `1 + int(SHA256(seed)) mod (B-1)`. El tail
  incompleto es no evaluable y no se recalcula inverse-vol con sigma
  contemporánea. Ninguno es objetivo ni variante seleccionable.
- Elegibilidad D-25 point-in-time: listing, delisting, endpoints exactos 90d,
  completitud >=99 % y liquidez diaria 30d estrictamente rezagada. El nocional
  target por símbolo no excede `0.0001×` la mediana diaria rezagada de quote
  volume. El perfil continuo no usa specs de rounding/minimums; esas siguen
  diferidas a G7.
- Capital hipotético inicial 10,000 USDT; hard gross máximo 1× equity.

## 4. Contrato temporal y precios causales

Cada barra conserva `event_time` y `available_time`. Solo una barra cerrada y
disponible (`available_time<=decision_time`) puede entrar en r90/sigma30.

| Concepto | Regla v2.1 |
|---|---|
| signal price | close de barra cerrada disponible; jamás OHLC posterior |
| decision time | `bar.available_time` del cierre que completa el vector causal |
| reference execution price | close del primer evento de barra del símbolo con `event_time>decision_time` |
| fill time | `available_time` de ese evento; nunca antes de reference event |
| fill price | reference multiplicado por `1+s` en buy o `1-s` en sell |
| mark-to-market | `funding_settlement.mark_price` G3 no nulo con mayor `event_time<=valuation_time` entre registros disponibles; un registro antiguo tardío no lo retrocede |
| liquidation mark | el mismo mark causal, sin proxy ni close futuro |

Same-close fill está prohibido. Si falta un precio requerido, el evento falla
cerrado. Antes del primer mark causal, no se emite riesgo y los intervalos son
no evaluables, nunca retornos FLAT favorables. El último mark conocido por
`event_time` puede seguir valorando mientras no exista uno posterior; nunca se
adelanta el futuro ni se retrocede por publicación tardía.

## 5. Datos, split y barrera física

La única fuente económica es G3 run
`g3run-2026-07-15-376ec39840`, logical hash
`e128b8b9968d73b3d689fea4b026b761fcdadc3f608ca492731a6bd5dfa0f2fe`.
El split real 60/20/20 conserva logical hash
`14c0b35a1759d70be08b5f4bb29a25253379f645dad7c30f8b56de75c50c33e5`.

El único input es el bundle local ya segregado con `input_id`
`0057d85f455adcc59975b53d9cb07f440f81cc962c881850287d46fe4d4221e2`,
manifest byte-hash `e8a38b7b…` y policy source byte-hash `f3ce36eb…`. El camino
ejecutable no contiene materializador ni puede abrir el monolito G3; si el
bundle falta, el trial falla cerrado y una eventual readquisición pública
sería un proceso separado y nuevamente auditado. Cada prefijo queda ligado al
run manifest G3 y a identidad lógica/byte/count/límites propios. El loader usa
la allowlist exacta y solo abre `warmup/*` y `development/*`; eligibility
listing/delisting queda dentro del policy efectivo `0e547578…`. Toda operación
no exacta, absoluta, traversal, validation o test se deniega antes del target y
queda en log persistente hash-chained durante readiness y ejecución, incluso al
lanzar excepción. Cada
ancestro, symlink/junction/reparse point, identidad pre/open/post, timestamp e
identidad de intervalo se valida; el caller no suministra paths ni particiones.

## 6. Funding y costos

Fee taker fija `0.0005` por lado, exact-once por fill. Shortfall one-way:
base `0.0003`, adverse `0.0006`, stress `0.0012`, igual BTC/ETH y aplicado solo
al fill price. Fee, shortfall y funding son disjuntos; no hay doble conteo.

Cada `funding_settlement` G3 se inserta como evento independiente. Usa la
posición inmediatamente anterior y `CF=-sign(qty)·abs(qty)·mark·rate`; se
procesa aunque no exista intent/fill. Un `record_id` se aplica exactamente una
vez. Base/adverse/stress consumen idéntica secuencia de settlements/rates/marks;
no hay funding stress, floors p90/p99 ni transformación de receipts.

## 7. Cartera continua, contabilidad y riesgo

Reloj global estable por `(available_time, event_type_priority, symbol,
record_id)`: MARK, FUNDING y BAR/fill/decision. Posiciones BTC/ETH son separadas;
cash, equity, margen, drawdown y gross son agregados. Quantity/notional son
`Decimal` continuos; tick, step, minQty, minNotional y rounding históricos no
se usan y siguen diferidos a G7.

Identidades exactas:

`wallet = 10000 + realized_price_pnl - fees + signed_funding`

`equity = wallet + sum_symbol(qty·(mark-average_entry))`

Cada fill conserva reference/fill, side, qty, fee, shortfall, realized y posición
antes/después. Flip son cierre y apertura explícitos. Risk solo reduce/veta;
same-direction pyramiding se suprime. Antes de cada fill se simula exactamente
fee, fill price, entry, equity y gross bajo precisión Decimal 34; la cantidad se
recorta para satisfacer simultáneamente hard gross 1×, cap de drawdown vigente,
free collateral >=25 % y liquidation distance >=25 %. Se revalida post-fill.
Todo fill —apertura, aumento, reducción, flip o liquidación— pasa por preview y
revalidación post-fill. Drift por mark/funding crea targets exclusivos de
reducción total en el primer precio estrictamente posterior elegible, nunca un
fill retroactivo ni riesgo nuevo.

Perfil de margen: isolated conceptual 2×, sin cross. Para no inventar tiers,
maintenance de investigación es cero; `isolated_equity=abs(qty)·entry/2+UPnL`.
Si es `<=0`, incluso inmediatamente después de un fill, se emite liquidación
total con decision time igual al `available_time` del mark/fill causal y se
llena en el primer evento estrictamente posterior con shortfall stress. No hay claim de réplica venue,
ADL, partial liquidation ni liquidation fee histórica.

## 8. Runner, artefactos y determinismo

Existe un único runner sin overrides, preview ni economic dry-run. Verifica
hashes, abre solo inputs allowlisted y ejecuta dentro del mismo `trial_id`:
strategy + los seis controles D-26 × base/adverse/stress × 4h/daily: 42
réplicas indivisibles. Produce exactamente ocho artefactos: `run_manifest`,
`classification`, `replica_summary`, `decisions`, `fills`, `funding`, `equity`
y `partition_access_log`. Los cinco mapas por réplica contienen exactamente las
42 claves `variant__scenario__interval`; sus conteos e identidades se verifican
contra los outputs. Produce JSON canónico, Decimal como string, SHA-256 por
artefacto y manifest raíz. Antes de `COMPLETED`, el registro vuelve a calcular
la clasificación D-27 desde `replica_summary`, verifica el run manifest y la
cadena persistente de accesos, y exige igualdad exacta. `COMPLETED` exige que
el bundle/manifest real exista y verifique byte-hash, contenido y paths.
Escritura mediante staging, fsync y rename; no sobrescribe ni presenta parciales
como finales.

State machine y TrialRegistry viven en un solo `control.json`; reserva N=1 y
transición `N1_RESERVED`, así como resultado y `TRIAL_EXECUTED`, son una única
sustitución atómica. Se registran inicio/fin/exit/error. Wall-clock es metadata de
auditoría; decisiones, eventos, ledger, métricas, bootstrap y clasificación
dependen solo de inputs congelados.

## 9. N=1, readiness y retry

Presupuesto total: exactamente un `selection_trial`. La reserva se deriva
internamente de frozen/config/ratificación/auditoría PASS/pretrial/autorización,
source commit y árbol limpio, hashes de datos/manifests/schemas/tests y budget=1.
No existe parámetro READY. Reserva CAS atómica con lock, temp+fsync+replace y
hash chain; budget 1→0 antes del primer input económico.

La auditoría PASS queda ligada al commit/tree exacto que pretrial declara como
source. El pin de implementación usa todos los blobs recursivos; el refreeze
auditado solo puede diferir por metadata allowlisted y todo cambio posterior al
commit auditado vuelve a limitarse al control plane pretrial. Ningún commit
económico posterior es admisible. La state machine canónica gobierna
efectivamente reserva y ejecución.

Un segundo reserve o execute falla. Se admite como máximo un technical retry
del mismo `trial_id` solo si el intento termina `FAILED_CLOSED` por
`TechnicalFailure` emitido exclusivamente por I/O del result store después de
verificar todos los inputs y antes de cualquier
salida económica, no existe bundle/directorio visible y
commit/readiness/hashes son idénticos. Un bundle válido visible tras rename se
reconcilia como éxito; uno visible inválido queda no-retryable. No queda claim
huérfano si falla su persistencia inicial; esa clase de fallo cero-output
permite el único retry técnico del mismo trial. No reserva otro N ni permite
cambiar código/datos/config. Si existe cualquier
salida económica, no hay retry.

## 10. State machine y gates

Cadena única exact-once:

`V2_1_DRAFT → V2_1_HUMAN_RATIFIED → V2_1_FROZEN →
V2_1_INDEPENDENT_AUDIT_PASSED → V2_1_PRETRIAL_FROZEN →
V2_1_TRIAL_AUTHORIZED → V2_1_N1_RESERVED → V2_1_TRIAL_EXECUTED →
V2_1_RESULTS_AUDITED → G5_CLOSED`.

Cada arista exige hashes verificables y rechaza saltos/estado inyectado.
Validation no abre, test final permanece locked, G6 no se autoriza y testnet,
live y dinero real son siempre false.

## 11. Resultados y cierre

La clasificación se deriva solo de D-27. POSITIVE, NEGATIVE o INCONCLUSIVE
válido cierran G5 tras auditoría post-resultados cero BLOCKER/MATERIAL. Un
resultado/auditoría inválidos no se ocultan ni reejecutan y G6 sigue bloqueado.

## 12. Limitaciones ex ante

G3 no tiene mark bars histórico. `funding_settlement.mark_price` es no nulo
solo en el tramo final de development (verificación previa sin métricas: ambos
símbolos desde epoch-ms `1698739200000` hasta `1704729600000`, 209 eventos cada
uno). Por ello v2.1 puede tener menos de 12 bloques y ser INCONCLUSIVE. Esta
limitación fue conocida y ratificada antes de reservar N=1; no se imputa mark,
no se cambia G3 y no se adquiere una serie incompatible con su logical hash.
