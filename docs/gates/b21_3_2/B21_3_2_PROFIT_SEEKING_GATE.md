# B21.3.2 — Autonomous profit-seeking Demo trading runtime

**Status:** en curso. Este documento se cierra con el resultado real del probe
de mantenimiento y del arranque persistente; hasta entonces no declara ningún
estado terminal.
**Canonical for:** los defectos P0/P1 corregidos en B21.3.2, su evidencia y la
vinculación de identidad de cualquier gate posterior.
**Authority:** mandato USER 2026-07-27 (autonomous profit-seeking Demo trading
runtime).
**Supersedes:** nada. B21.3, B21.3.1, PR #63 y PR #64 quedan intactos.
**No contiene:** ninguna afirmación de rentabilidad, ninguna autorización de
mainnet ni de dinero real, ningún consejo de inversión.

## Vinculación de identidad

| Campo | Valor |
|---|---|
| Worktree | `C:\Users\israe\OneDrive\Escritorio\Trading-b21-3-2` |
| Rama | `bot/b21-3-2-autonomous-profitable-demo-runtime` |
| HEAD base | `1241f14389fdb03e0efd02228e02647e9896b130` (B21.3.1) |
| Runtime root | `…\track_b\b21_3_2` (las raíces B21.3 y B21.3.1 quedan intactas) |
| Config congelado SHA-256 | `0fbdfad70e23c6a61204652fb5a7409ce69364687346181f0b8c6478b98208aa` (sin cambio) |
| Champion SHA-256 | `f7da639e917dd6fb6212c0e2411601a1373f666e71c6fb1a24094335f0e1188a` (sin cambio) |
| Contrato de runtime | `b21-3-2-autonomous-profitable-demo-runtime-v1` |
| Modelo de intenciones | `b21-3-2-intent-v2` |
| Cuenta | Binance Futures **Demo** exclusivamente, `https://demo-fapi.binance.com` |

El congelamiento económico sigue **sin cambios**: campeón, candidato, tabla de
apalancamiento y universo son idénticos byte a byte a B21.3. Lo que B21.3.2
versiona es el contrato **operativo**. Cualquier diferencia económica proviene
del runtime, no de una política retuneada en silencio.

## P0 — una entrada se ejecutaba aunque la intención la hubiera bloqueado

`_process_decision` iteraba `decision.entry_signals` y llamaba a
`_execute_signal` incluso cuando el resolver había asignado
`FLAT_NO_POSITION` a ese símbolo. El modelo de intenciones existía y decidía
correctamente; simplemente no era la autoridad. Había dos caminos hacia el
exchange y solo uno pasaba por los gates.

Reproducción sobre el HEAD base en
`evidence/B21_3_2_REPRODUCTION.json`.

Corrección: la única autoridad de entrada es `intent.new_entries`. La secuencia
es `decision → resolver de intención → gates duros de seguridad → gates de
riesgo → intent.new_entries → ejecución`, sin camino alternativo. Una señal no
autorizada se registra en el journal con su motivo y `intent_blocked_entries`
la cuenta. Un símbolo autorizado sin señal se rehúsa y se registra: la
autoridad no inventa entradas.

## P1 corregidos

| # | Defecto | Corrección |
|---|---|---|
| 1 | El gate duro evaluaba la beta del **candidato**, no la agregada de cartera | pasa `maximum_absolute_aggregate_beta_after` |
| 2 | La correlación viajaba a `permit_entry` y no se evaluaba nunca | límite duro congelado en 0.45 de fracción correlacionada |
| 3 | `RESIZE_DOWN` estaba declarado y no era ejecutable | reduceOnly parcial real, con stop reinstalado para el remanente |
| 4 | `SafetyContext` incompleto | diez condiciones medidas y cableadas de punta a punta |
| 5 | Política de stop/TP incoherente entre probe y estrategia | `MANDATORY_STOP_PLUS_INTENT_EXITS`; sin take-profit estratégico, con motivo |
| 6 | Paridad económica no establecida | `EconomicReplay` sobre el propio `EconomicLedger` y el propio sizer |
| 7 | La reparación de protección no era durable | identidad protectora persistida, journalizada e idempotente |
| 8 | Ventana de crash entre journal y checkpoint | `POSITION_ACTION` releído del journal, que gana sobre el ledger |

## Defectos encontrados durante el trabajo, no pedidos en el mandato

Ninguno de estos estaba en la auditoría recibida. Se registran porque callarlos
sería el fallo más grave de este gate.

1. **Un reinicio tras cualquier slot habría detenido el motor.** Las acciones
   de intención se journalizaban bajo el tipo `LIFECYCLE`, y
   `LifecycleBook.replay()` las leía como transiciones de estado de orden:
   `LifecycleError: journal lifecycle continuation lacks origin`. Corregido con
   el tipo dedicado `POSITION_ACTION` más un salto defensivo.

2. **La primera reparación real de protección habría lanzado
   `LifecycleError`.** `_persist_protection_repair` saltaba a `PROTECTED`
   desde `MANAGED` o desde `PROTECTED`, y la máquina de estados no permite
   ninguna de las dos. Todas las pruebas de reparación corrían sin registro de
   lifecycle, así que la rama estaba muerta en los tests. En vivo habría
   propagado fuera de `_manage_positions` con una posición abierta y sin
   protección. Ahora la pérdida de cobertura se registra antes de restaurarla y
   la legalidad se consulta en `LIFECYCLE_TRANSITIONS` en lugar de asumirse.

3. **El probe de B21.3.1 no podía demostrar mantenimiento.** Abría y cerraba
   dentro de un mismo slot, de modo que por construcción no podía haber
   detectado el P0 de cierre prematuro. Se añadió un probe que cruza cierres
   reales, sobrevive un reinicio real con la posición abierta, reduce de verdad
   y solo entonces cierra reduceOnly.

## Pruebas de mutación

18 mutaciones críticas, 18 detectadas
(`evidence/B21_3_2_MUTATION_VALIDATION.json`). Dos sobrevivieron en la primera
corrida y ambas revelaron pruebas que no eran portantes; una tercera sobrevivió
por redundancia real de defensa y se convirtió en mutación compuesta tras
verificar cláusula por cláusula.

18/18 no significa ausencia de defectos: significa que estas 18 propiedades
concretas están cubiertas por pruebas que fallan cuando la propiedad se rompe.

## Límites honestos

- No se afirma alpha ni rentabilidad. `profitable_strategy_demonstrated`
  permanece `false` mientras no exista muestra Demo suficiente.
- El replay económico corre sobre el split **TRAIN** de B10, que es de
  desarrollo. VALIDATION y TEST siguen sellados y no se abrieron. Un resultado
  positivo en TRAIN no es evidencia fuera de muestra.
- La paridad económica es **estructural**: el replay usa el propio
  `EconomicLedger` y el propio sizer del runtime, de modo que la aritmética no
  puede divergir por construcción. No es una comparación evento por evento
  contra una corrida Demo real, que requeriría muestra suficiente.
- El `quality_score` es un índice heurístico, no una probabilidad calibrada.
- No se afirma ausencia de defectos desconocidos.
