# Reporte de validación G4

**Estado:** ACTIVE_CANONICAL — FINAL_AUDIT_PASSED
**Canónico para:** evidencia de pruebas, validadores y auditoría final G4
**Autoridad:** suites, validadores y cierre USER condicionado
**Última revisión:** 2026-07-15
**Sustituye:** ninguna evidencia G4 previa
**No contiene:** resultados económicos de mercado ni autorización G5

**Clasificación:** `MECHANICAL_FIXTURE_ONLY`.

## Resultado final

- 60 fixtures sintéticos, 12 golden, oráculos manuales independientes.
- Mapa exacto de 55 requisitos en [`../../../configs/g4/g4_requirement_test_map.json`](../../../configs/g4/g4_requirement_test_map.json).
- Suites unitarias, integración, golden/property determinista, metamórficas, fault injection, restart, atomicidad, path safety, dependency graph y gate/security.
- Frozen G2 esperado: `4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b`.
- Config G4: `05b9112f26e4ad075dca4433466a26f15b8af78b31fb91b8458e409341c73a20`.
- Commit auditado: `6b3b0fff408b2daa996de54b54229064e2ab1e90`.
- Suite completa, tres ejecuciones: `249 PASS / 3 SKIP` en 4.791 s, 4.659 s y 4.722 s. Los skips son dos smoke tests G3 de red opt-in y un symlink Windows sin privilegio; cero skips G4.
- `validate_research.py --mode repo`: `PASS`.
- `validate_research.py --mode local-full`: `PASS WITH WARNINGS`, solo procedencia local histórica de Hull.
- `py_compile`, `git diff --check`, self-check G4, ledger/registry, dependency/security/gates: `PASS`.
- Cero datos reales o `artifacts/g4/` tracked; cero binarios privados cambiados; cero archivos cambiados >1 MiB.
- Cero red, ejecución real, señales, resultados de mercado, selection trial, validation, test final, testnet o live.

## Auditoría adversarial

| Severidad | Hallazgo | Resolución |
|---|---|---|
| BLOCKER | ninguno | — |
| MATERIAL | intent se registraba antes de risk a igual timestamp | orden corregido a margin→risk→intent→order |
| MATERIAL | funding/margen/liquidación no estaban enlazados en engine | integración exact-once, snapshot pre-breach y fee post-fill |
| MATERIAL | cashflow podía carecer de vínculo explícito a event log | `verify_event_links` y IDs causales |
| MATERIAL | cap ignoraba posición actual y caso extremo iterativo | exposición final, no-pyramiding y cap analítico |
| MATERIAL | revisión concurrente stale podía alcanzar replace | revisión esperada validada dentro del lock |
| MATERIAL | golden tenían contrato pero no números manuales | 12 golden con acciones, expected y fórmula independiente |
| MATERIAL | overflow int64 solo se comprobaba al iniciar reloj | comprobación también en cada avance |
| FALSE_POSITIVE | `withdraw` en campo configurado `false` activó scan | campo renombrado; blocklist no se relajó; hash actualizado |
| NON_BLOCKING | procedencia local Hull pendiente | warning histórico, sin relación con G4 |

## Reconciliación

Ledger: 7 pruebas específicas más integración de funding/liquidación; double-entry, hash chain, exact-once, equity y vínculo a eventos PASS. TrialRegistry: 10 pruebas específicas; reserva previa, estados, parent retry, hash chain, truncamiento, edición, lock y atomicidad PASS. El mapa de 55 requisitos es exacto y no contiene filas vacías.

La evidencia demuestra mecánica sintética, no desempeño. G5 permanece bloqueado.
