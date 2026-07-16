# Limitaciones ex ante de G5 v2.1

**Estado:** ACTIVE_CANONICAL
**Canónico para:** límites conocidos antes de N=1
**Autoridad:** frozen v2.1, D-34/D-35 y cierres G3/G4
**Sustituye:** limitaciones v1/G4 como autoridad ejecutable; conserva su linaje
**Última revisión:** 2026-07-16
**No contiene:** resultados ni degradación de fallos

1. **Cobertura de mark escasa.** G3 no adquirió mark bars. V2.1 no usa
   `mark=last` ni close como proxy: solo `funding_settlement.mark_price` no nulo
   causal. En development hay 209 marks por símbolo entre epoch-ms
   `1698739200000` y `1704729600000`; por ello pueden quedar menos de 12
   bloques y la clasificación válida ser INCONCLUSIVE.

2. **Perfil continuo, no venue-exact.** Quantity/notional son Decimal
   continuos. Tick/step/minQty/minNotional/rounding y specs históricas se
   difieren a G7 testnet; no se afirma reconstrucción contractual histórica.

3. **Margen conceptual.** Isolated 2×, maintenance de investigación cero y
   liquidación total son un perfil conservador ratificado. No modela tiers,
   ADL, partial liquidation ni liquidation fee histórica.

4. **Fricción como supuesto.** Fee 5 bps y shortfall 3/6/12 bps por lado son
   supuestos humanos ex ante, no calibración Binance/ETH/perpetual ni lectura
   de desempeño. Funding permanece separado y exact-once.

5. **Capacidad sin L2.** El cap target `0.0001×` mediana diaria rezagada de
   quote volume reduce extrapolación, pero no demuestra capacidad ejecutable,
   impacto ni queue/partial fills.

6. **Resolución temporal.** Las señales/fills se observan en 4h y daily; cruces
   intra-bar no son observables. Riesgo por drift solo puede reducir en el
   primer evento de precio estrictamente posterior elegible.

7. **Bootstrap numérico.** Ledger, fills y retornos se conservan en Decimal;
   percentiles del bootstrap usan la misma conversión float determinista ya
   declarada por el protocolo.

8. **Bundle local sellado.** La vía ejecutable no reconstruye desde el
   monolito G3. Si falta el bundle `0057d85…`, se falla cerrado; readquirirlo
   exigiría proceso público segregado y nueva auditoría antes de N=1.

9. **Test histórico conocido.** Validation/test siguen físicamente bloqueados;
   aun una futura apertura no sería ceguera genuina. Nada en G5 autoriza G6.

10. **Sin afirmación económica.** POSITIVE/NEGATIVE/INCONCLUSIVE describen la
    regla preinscrita de un único trial; ninguna clasificación afirma alpha,
    persistencia, rentabilidad futura ni autorización operativa.
