# B12-E14 — Acta de freeze de validación única (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** acto de congelamiento del protocolo de VALIDATION de E14, previo a la apertura.
**Autoridad:** mandato USER 2026-07-23 — autoriza abrir VALIDATION exclusivamente para E14 y consumir irreversiblemente su presupuesto; NO autoriza TEST/OOS/shadow/Demo/órdenes/mainnet/dinero real ni modificar E14 tras observar VALIDATION.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** resultados.

## DECISIÓN — Congelado antes de abrir

1. **Candidato único e inmutable:** `B12-E14-DAY_TSMOM-SYM-H16-Z125`
   (spec_sha256 `adfc4d9e…9585c`, extraído del registry versionado, hash
   verificado contra los const del config; discrepancia = detención).
2. **Protocolo y gate:** los del config
   [`b12_e14_validation_v1.0.json`](../../../../configs/track_b/b12_e14_validation_v1.0.json)
   (schema fail-closed) y el
   [contrato](../../../specs/INTRADAY_B12_E14_VALIDATION_CONTRACT.md):
   una sola corrida económica, exposición 1×, TAKER_BASE/ADVERSE, forced-flat,
   8 bloques temporales, gate de 16 criterios, cierres
   `PASS`/`FAIL`/`INVALID_TECHNICAL`.
3. **Exact-once:** marker append-only versionado con la línea OPENED escrita
   antes del primer byte sellado; `attempts_started=1`, `rerun_allowed=false`;
   reanudación permitida solo ante apertura interrumpida con el mismo
   `config_sha256`; la línea COMPLETED sella el resultado y bloquea toda
   segunda corrida.
4. **Snapshot pre-apertura:** metadata de los 70 archivos sellados (nombres,
   tamaños, hashes declarados) persistida sin leer barras.
5. **Prohibiciones vinculadas:** cero tuning, cero variantes (ni E14b, ni
   otros horarios, ni otros umbrales), cero benchmarks adaptativos tras ver
   E14, cero maker, cero apalancamiento como criterio, TEST/OOS sellados; los
   resultados de VALIDATION no ajustan ningún parámetro; los gates no se
   debilitan tras observar resultados; el cierre histórico B12 no cambia.
