# Limitaciones registradas de G5

**Estado:** ACTIVE_CANONICAL
**Canónico para:** limitaciones honestas de la implementación G5 frozen pendiente de auditoría
**Autoridad:** `G5_EVALUATION_CONTRACT.md` y cierres G3/G4
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** resultados ni degradación de fallos a warnings

1. **V1 no ejecutable; v2 frozen pero no auditada independientemente.**
   G5-BLK-001/002/003 cerraron la ejecutabilidad de v1 sin consumir N=1. D-34
   ratificó 3/6/12 bps y v2.0 quedó frozen, pero no puede ejecutarse sin
   auditoría independiente y autorización USER separada del trial.

2. **Frontera del motor G4 para datos reales.** El motor cerrado exige intents
   `synthetic_fixture`/`MECHANICAL_FIXTURE_ONLY`, aplica settlements de funding
   solo si `funding_time == decision_time` del intent del MISMO símbolo, y su
   log de eventos exige orden causal estricto (dos símbolos no pueden decidir
   en el mismo timestamp). El funding real tiene jitter de milisegundos
   (±47 ms alrededor de 00/08/16 UTC) y ocurre también en barras sin órdenes:
   la vía real requiere una extensión auditada del motor (intents de
   evaluación etiquetados, settlements a su timestamp contractual real sin
   intent portador, y equity multi-símbolo en el snapshot). Ese trabajo es
   pre-freeze de un mandato futuro; no se realizó aquí porque el preflight ya
   bloquea el trial.

3. **Serialización de símbolos (TD-03).** Por el orden causal del log G4, las
   decisiones de un mismo cierre se serializan alfabéticamente con 2 000 ms de
   separación. No altera señales (todas usan el mismo cierre); sí desplaza
   marginalmente los timestamps de fills respecto de un venue real.

4. **Composición D-32 (sin pyramiding).** El perfil ratificado veta incrementos
   de exposición en la misma dirección; la implementación los suprime y
   registra (`SUPPRESSED_D32`). Consecuencia determinista: mientras una
   posición está abierta, su tamaño solo puede reducirse o cerrarse; los pesos
   realizados pueden quedar por debajo del target congelado tras subidas de
   equity o caídas de sigma. Todo queda trazado por decisión.

5. **Dos perfiles no intercambiables.** V1/G4 conserva su mecánica de mínimos
   para fixtures. `research_continuous_v2` no aplica mínimos ni rounding
   históricos; `venue_realistic_testnet_g7` permanece bloqueado. Ninguno
   demuestra fills venue-exact.

6. **Mark = last (proxy).** No existe historia oficial de mark price en el
   dataset cerrado (G3 no la adquirió). La valoración usa el cierre 4h como
   proxy de mark, y el funding usaría el mark del settlement o ese proxy;
   DOMAIN_MODEL exige mark para liquidación — limitación heredada que la
   futura vía real debe declarar o resolver con adquisición adicional.

7. **Liquidación monitoreada por decisión.** Con barras 4h, los cruces
   intra-barra de mantenimiento no son observables; el motor evalúa margen en
   cada paso. Con caps ≤1× y margen 2× la distancia de liquidación es ≥25 %
   por construcción, pero la limitación queda declarada.

8. **Bootstrap en float64.** La estadística de remuestreo usa IEEE-754 double
   (declarado, determinista); la contabilidad permanece en Decimal.

9. **Suite sintética.** Toda la paridad G5→G4 se probó con fixtures
   sintéticos; ningún precio real entró al motor. La cobertura real de la
   tubería completa solo podrá demostrarse tras el desbloqueo.

10. **Daily control.** El control daily (r90 con 90 barras diarias) está
    especificado e implementado a nivel de fórmulas; su corrida como reporte
    de control pertenece a la ejecución del trial (bloqueada).
