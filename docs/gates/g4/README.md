# G4 — Backtester causal mecánico

**Estado:** ACTIVE_CANONICAL — `G4_READY_FOR_FINAL_AUDIT` mientras se ejecuta la auditoría
**Canónico para:** routing, alcance y superficie documental G4
**Autoridad:** autorización USER G4, D-31/D-32/D-33 y `G4_STATUS.json`
**Última revisión:** 2026-07-15
**Sustituye:** ninguna superficie G4 anterior
**No contiene:** resultados de mercado, autorización G5 ni estrategia

El cierre solo es válido cuando `G4_STATUS.json` declare `G4_CLOSED_G5_BLOCKED` y exista el registro USER en `closures/`.

G4 implementa y verifica mecánica sintética: reloj lógico, eventos causales, sizing, asignación, riesgo, ejecución simulada, posiciones, ledger, costos, funding, margen, liquidación, TrialRegistry y artefactos. Todos sus resultados llevan `MECHANICAL_FIXTURE_ONLY`.

No ejecuta TSMOM, `r90`, barras reales, señales, selection trial, validation, test final, testnet, live ni dinero real. G5 permanece bloqueado.

## Superficie

- Estado machine-readable: [`G4_STATUS.json`](G4_STATUS.json).
- Autorización USER: [`authorizations/G4_AUTHORIZATION_2026-07-15.md`](authorizations/G4_AUTHORIZATION_2026-07-15.md).
- Contrato implementado: [`G4_IMPLEMENTATION_CONTRACT.md`](G4_IMPLEMENTATION_CONTRACT.md).
- Decisiones de riesgo: [`G4_RISK_DECISION_PACKET.md`](G4_RISK_DECISION_PACKET.md).
- Catálogo sintético: [`G4_FIXTURES_CATALOG.md`](G4_FIXTURES_CATALOG.md).
- Evidencia: [`G4_VALIDATION_REPORT.md`](G4_VALIDATION_REPORT.md).
- Límites: [`G4_LIMITATIONS.md`](G4_LIMITATIONS.md).
- Perfil: [`../../../configs/g4/g4_simulation_profile_v1.json`](../../../configs/g4/g4_simulation_profile_v1.json).
- Cobertura: [`../../../configs/g4/g4_requirement_test_map.json`](../../../configs/g4/g4_requirement_test_map.json).

## Uso seguro

```powershell
python -m g4sim.cli preflight
python -m g4sim.cli list-fixtures
python -m g4sim.cli self-check
```

Los comandos que escriben en `artifacts/g4/` exigen `--yes`; esa ruta es local-only e ignorada por Git.
