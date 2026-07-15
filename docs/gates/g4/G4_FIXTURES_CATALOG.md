# Catálogo de fixtures G4

**Estado:** ACTIVE_CANONICAL
**Canónico para:** inventario y cobertura de fixtures/golden G4
**Autoridad:** `g4sim/fixtures.py`, oráculos y mapa de requisitos
**Última revisión:** 2026-07-15
**Sustituye:** ningún catálogo G4 previo
**No contiene:** datos o resultados de mercado

**Versión:** `g4.fixture.v1` · **Cantidad:** 60 · **Golden:** 12 · **Datos:** 100 % sintéticos.

La autoridad ejecutable versionada es [`g4sim/fixtures.py`](../../../g4sim/fixtures.py). Cada definición contiene input, expected output, oracle manual independiente (`engine_generated=false`), eventos/asientos/estado/errores esperados, IDs de requisito y hash SHA-256 lógico. Los 12 golden incluyen acciones, valores y fórmula manual explícita. Hash del catálogo: `999e08afd464c0da4cc87ce2af0abd37375694f2b5c275972e811b8499ac0773`.

| IDs | Cobertura |
|---|---|
| G4-FX-001…007 | long/short, hold/close, flips, partial close/fill y rechazo |
| G4-FX-008…011 | zero-return sin/con fee, shortfall y funding |
| G4-FX-012…018 | funding long/short/flat, duplicado y restart |
| G4-FX-019…023 | mark≠last, liquidación long/short, tier y fee posterior |
| G4-FX-024…028 | tick/step/min-notional y no amplificación por redondeo |
| G4-FX-029…038 | drawdown, gross/symbol/correlación y buffers simultáneos |
| G4-FX-039…046 | stale/missing, orden/duplicado, ledger/hash y venue mix |
| G4-FX-047…052 | gate/selection/real data/kill/rearm/retry |
| G4-FX-053…060 | prefijo/determinismo/audit hash/atomicidad/registry/orphan/path/endpoint |

Golden: `001`, `002`, `003`, `004`, `005`, `009`, `011`, `012`, `020`, `021`, `024`, `025`.

Los expected outputs no se generaron con el motor. Los cálculos manuales independientes viven en [`tests/g4_oracles.py`](../../../tests/g4_oracles.py); las pruebas inyectan fallos reales en eventos, ledger, registry, artefactos y gates.
