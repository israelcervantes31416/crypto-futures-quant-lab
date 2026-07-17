# Auditoría independiente G2 v2.1 — ronda 3

**Estado:** ACTIVE_AUDIT_RECORD

**Canónico para:** evidencia FAIL de la tercera ronda independiente v2.1 antes de N=1

**Autoridad:** cuatro contextos fresh/read-only sobre commit exacto

**Última revisión:** 2026-07-16

**Sustituye:** ninguno; el audit final PASS se versionará por separado

**No contiene:** resultados económicos, reserva, autorización de trial ni apertura de G6

**Commit auditado:** `b26864ca22304d63e8b3fa97f2c07c3e7fab7413`

**Git tree:** `e27b0edd55f4f27dd70bf0e7f7b43e840c9d1b35`

**Tree lógico observado:** `e6f3c4e7189908eeb353dd697d37b6effd69744b0851fe332ae341e5b75bd6db`

**Fecha:** 2026-07-16
**Efecto:** detiene integración, pretrial y N=1; exige corrección, nuevo freeze y otra auditoría fresh/read-only.

Cuatro contextos fresh y read-only revisaron causalidad/particiones,
costos/portfolio/riesgo, protocolo/trazabilidad y runner/registry. No editaron el
commit auditado, no abrieron validation/test, no ejecutaron datos económicos y
no crearon control ni resultados.

## Dictamen consolidado

**FAIL — 5 BLOCKER, 8 MATERIAL y 2 MINOR únicos.** Los conteos de cada auditor
no se suman porque varios hallazgos fueron detectados de forma independiente.

### BLOCKER

| ID | Hallazgo reproducible |
|---|---|
| R3-B01 | `commit_tree_hash` usa `git ls-tree` sin recursión y omite implementación/configs/schemas/tests; readiness tampoco exige que el source del pretrial coincida con el pin frozen. |
| R3-B02 | El delta real `4bc0a59… → b26864c…` es rechazado por la allowlist de readiness, por lo que el refreeze no puede alcanzar reserva/ejecución usando su propia fuente declarada. |
| R3-B03 | Registry/state aceptan `COMPLETED`/`TRIAL_EXECUTED` con un SHA-256 sintáctico cuyo manifest no existe. |
| R3-B04 | Un fallo después del rename puede dejar el bundle final visible, pero registrar `economic_output_present=false` y retryable. |
| R3-B05 | El schema bundle selló bytes CRLF del working tree (`4bea3e18…`), mientras el commit limpio normalizado LF reproduce `8545236d…`. |

### MATERIAL

| ID | Hallazgo reproducible |
|---|---|
| R3-M01 | `TOTAL_LIQUIDATION` ejecuta directo sin el preview pre-fill exigido para todo fill. |
| R3-M02 | El control negativo D-26 permite offset cero; con la cobertura posible (uno o dos bloques) degenera en identidad y su material de seed no está sellado. |
| R3-M03 | Un mark antiguo publicado tarde puede sustituir un mark con `event_time` posterior ya conocido. |
| R3-M04 | Un gap crítico agrega invalidez global y aborta el runner en vez de segmentar/reiniciar y concluir `INCONCLUSIVE` por cobertura insuficiente. |
| R3-M05 | Readiness abre manifest/policy con `AccessRecorder()` sin ruta persistente. |
| R3-M06 | La ratificación contiene `ratified_at_utc`, pero su schema cerrado no define ese campo. |
| R3-M07 | El requirement map referencia `CanonicalDocsTests`, clase inexistente. |
| R3-M08 | El mapa, resolución y canon conservan textos `PENDING_REFREEZE` después del refreeze. |

### MINOR

- R3-m01: el validator revisa `trial_registry.jsonl`, no el `control.json`
  canónico.
- R3-m02: falta versionar el adversarial que muta volumen futuro D-25, aunque
  el auditor fresh confirmó que las decisiones anteriores no cambian.

## Evidencia positiva preservada

- Frozen/config/ratificación y hashes protegidos v1/v2.0/G4 fueron verificados.
- Fee 5 bps, shortfall 3/6/12 bps, funding exact-once y contabilidad Decimal
  multisímbolo pasaron inspección y oráculos enfocados.
- La barrera física básica, DENY persistente y CAS/lock pasaron fixtures
  sintéticos; el skip de symlink fue únicamente por privilegio Windows.
- Validator repo: PASS. Local-full: PASS WITH WARNINGS solo por Hull histórico.

## Efecto sobre gates

No existe auditoría PASS, pretrial, autorización técnica, reserva, ejecución ni
resultado. `selection_trial_budget_remaining=1`; validation/test/G6 permanecen
bloqueados. Esta ronda no puede usarse como evidencia de readiness.
