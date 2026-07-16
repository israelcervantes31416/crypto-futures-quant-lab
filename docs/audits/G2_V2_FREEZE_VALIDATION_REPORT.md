# Validación interna del freeze G2 v2.0

**Estado:** ACTIVE_VALIDATION_RECORD
**Canónico para:** evidencia de ingeniería posterior al freeze y previa a auditoría independiente
**Autoridad:** comandos reproducibles, tests, validators y hashes del commit de freeze
**Última revisión:** 2026-07-16
**Sustituye:** ninguno
**No contiene:** auditoría independiente aprobatoria, autorización de trial ni resultados económicos

## Alcance

Validación read-only de ratificación, config final, frozen/manifest, schemas,
guards, canon y preservación de gates. No se cargaron datos reales como input
económico; no se calcularon señales, métricas ni P&L.

## Identidades verificadas

| Artefacto | SHA-256 |
|---|---|
| Config draft ligada al acto USER | `a22a0f6ab88ace54f87b3b2df2378f6831322553402b094717c3179f88915229` |
| Registro JSON de ratificación | `69f4ad91a57d7c14a90bb74f1dcc48bab91c064b251187c877d6a9a67d375fbc` |
| Config final | `5f30576faf8515f9277947f30be7a5ae9bfd431968eecc5d2c47a61a41dcd7b1` |
| Frozen G2 v2.0 | `2ce3b43a942cd9b467daf4c3351579068ec3a487f061dfe510de0a880de8b73c` |

El frozen v1 también verificó PASS con
`4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b`.

## Resultados

- `py_compile`: PASS para 109 archivos Python tracked.
- Suite completa: 460 tests en 14.440 s, OK, `skipped=3` por red opt-in.
- Suite enfocada v2/estado/evidencia: 112 tests, OK.
- Suite v2: 60 tests, OK.
- `validate_research.py --mode repo`: PASS; 34 ADR, 21/21 O-xx resueltas.
- `validate_research.py --mode local-full`: PASS WITH WARNINGS únicamente por
  procedencia Hull histórica conocida.
- Ambos manifests v1/v2: PASS sobre bytes exactos.
- `git diff --check`: PASS.
- Escaneos canónicos: cero secretos, endpoints privados ejecutables, binarios
  privados nuevos, datos económicos tracked, TrialRegistry, señales o P&L.

## Guards y estado

Las ocho acciones protegidas continúan bloqueadas:
`freeze-pretrial`, reserva/ejecución, validation/test, G6, testnet y live.
Después de registrar esta validación, los requisitos faltantes son únicamente
`independent_audit` y `separate_trial_authorization`.

`selection_trial_budget_remaining=1`, reserva/ejecución false,
`validation_open=false`, `test_final_locked=true`, `g6_authorized=false`.
Este reporte es interno y no satisface la independencia requerida.
