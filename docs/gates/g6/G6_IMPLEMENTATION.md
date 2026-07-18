# Implementación del motor G6 (contrato v1.1)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** mapa de módulos del motor G6 y decisiones técnicas restrictivas
**Autoridad:** contrato congelado v1.1 (`e27f92bb…`) + D-36…D-40; verificación solo sintética
**Última revisión:** 2026-07-16
**Sustituye:** ninguno
**No contiene:** resultados, autorizaciones, datos reales ni aperturas

## Módulos (`g6eval/`)

| Módulo | Responsabilidad |
|---|---|
| `protocol.py` | pines frozen/config/linaje G5 y `verify_frozen` fail-closed |
| `evaluability.py` | Fase A no económica: cobertura causal de mark y proyección de bloques 30d |
| `data_access.py` | particiones deny-by-default por fase; log de acceso hash-chained |
| `guards.py` | attestation D-39 de apertura de test, gate D-40 de G7, anti-tuning, actos humanos |
| `classification.py` | mapa cerrado D-27→{PASS,FAIL,INCONCLUSIVE}+NON_EVALUABLE |
| `state_machine.py` | 12 estados, evidencia SHA-256, edges únicos, appends transaccionales |
| `registry.py` | control atómico único con presupuestos independientes validation/test_opening (1 c/u) |
| `result_writer.py` | bundles content-addressed con inventario exacto de 8 artefactos |
| `engine.py` | Fase B reutiliza el motor causal v2.1; verifica pines de costos D-34 |

Trazabilidad requisito→módulo→prueba: `G6_REQUIREMENT_TEST_MAP.json`
(15 requisitos, todos con función y prueba reales). 47 pruebas sintéticas en
`tests/test_g6_*.py`; cero datos reales, cero economía real.

## Decisiones técnicas restrictivas (sin tocar el frozen)

1. **Cobertura de mark causal D-35 literal (correcciones G6R-M01 y G6P-M01):**
   la Fase A aplica exactamente la semántica congelada D-35 —el último
   `mark_price` no nulo con disponibilidad `available_time <= valuation_time`,
   **carry-forward ilimitado, sin cota de staleness, expiración ni ventana
   máxima**, idéntico al resolver del motor v2.1 (`self.marks` retiene el
   último valor; no evaluable solo si un símbolo nunca tuvo mark). Un
   `event_time` con offset de milisegundos del venue es irrelevante (la
   disponibilidad la gobierna `available_time`); un mark futuro nunca cubre un
   slot anterior. La no cobertura ocurre únicamente antes del primer mark
   causal de un símbolo o si el símbolo no tiene ninguno. Esto sustituye tanto
   la ventana half-open exact-grid original (frágil al jitter, G6R-M01) como
   la guarda de staleness de 1.5 periodos —un parámetro no canónico que la
   reauditoría rechazó (G6P-M01)—. La intersección por símbolo (G6E-M01) se
   conserva.
1b. **Intersección por símbolo (corrección G6E-M01):** la evaluabilidad se
   calcula por símbolo y un intervalo solo cuenta si CADA símbolo del
   universo congelado (BTCUSDT+ETHUSDT) tiene mark causal; prohibidos la
   unión, el préstamo y la compensación entre símbolos; un gap en un solo
   símbolo invalida el bloque para todo el universo; símbolos no declarados
   se ignoran y no sustituyen a un símbolo congelado.
1c. **Attestation verificada internamente (corrección G6E-m01):**
   `enter_phase("C")` exige el objeto attestation canónico y ejecuta
   `verify_test_opening_attestation` por sí mismo; ningún booleano del
   llamador puede abrir la fase C, y un fallo no toca presupuestos ni
   estados.
2. **Control real fail-closed:** `G6Control` rechaza operar sobre la raíz
   real mientras `g6_authorized=false`; las pruebas sintéticas usan raíces
   temporales y no existe `docs/gates/g6/runtime/` real.
3. **Appends transaccionales:** una transición rechazada no muta la cadena.
4. **Cierre temprano restringido:** desde `G6_EVALUABILITY_DIAGNOSED` solo se
   puede cerrar con clasificación `NON_EVALUABLE`.
5. **Reserva = acto humano:** toda reserva exige hash SHA-256 de un acto
   USER y el estado de gate exacto (`G6_VALIDATION_AUTHORIZED` /
   `G6_TEST_OPEN_AUTHORIZED`).

## Lo que NO existe todavía

Runner de fases sobre datos reales, autorización de G6, apertura de
particiones, consumo de presupuestos, auditoría independiente de esta
implementación. `g6_authorized=false`, `g7_authorized=false`.
