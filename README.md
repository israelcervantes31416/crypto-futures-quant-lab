# ARCHIVED LABORATORY

This repository preserves historical evidence, NO_PASS results,
datasets and reusable runtime knowledge.

It is not the active alpha-research repository.

New research continues in `crypto-futures-autonomous-alpha`.

# Crypto Futures Quant Lab

Archivo histórico del laboratorio de investigación cuantitativa de futuros
cripto. No es una superficie activa de investigación u operación.

No existe una estrategia rentable demostrada. No hay autorización para dinero
real, mainnet autenticado, órdenes, margen o apalancamiento.

## Inicio

La única lectura obligatoria inicial es
[`docs/START_HERE.md`](docs/START_HERE.md). Desde allí se enrutan estado,
siguiente misión, capacidades preservadas y archivo.

## Estado resumido

- `profitable_strategy_demonstrated = false`.
- B27: `NO_PASS`, detenido y sin procesos activos.
- B31: `NO_PASS`.
- B32: `NO_PASS`.
- B33: `INCONCLUSIVE_REPLAY_DEFECTS`.
- No hay campañas, shadow, Demo, live ni nueva misión activa.
- Toda investigación nueva continúa en `crypto-futures-autonomous-alpha`.

## Superficies canónicas

- Estado: [`docs/CURRENT_STATE.md`](docs/CURRENT_STATE.md)
- Siguiente alcance: [`docs/NEXT_MISSION.md`](docs/NEXT_MISSION.md)
- Capacidades: [`docs/engineering/PRESERVED_CAPABILITIES.md`](docs/engineering/PRESERVED_CAPABILITIES.md)
- Código/imports: [`docs/consolidation/ACTIVE_CODE_SURFACE.json`](docs/consolidation/ACTIVE_CODE_SURFACE.json)
- Router: [`docs/DOCS_INDEX.md`](docs/DOCS_INDEX.md)
- Recuperación: [`docs/ARCHIVE_INDEX.md`](docs/ARCHIVE_INDEX.md)

## Validación

```powershell
python .\bibliografia\validate_research.py --mode repo
python -m unittest tests.test_canonical_docs
git diff --check
```

Usar pruebas focales adicionales según la superficie modificada. No ejecutar
TRAIN/backtest/search/VALIDATION/TEST/shadow/Demo como parte de mantenimiento.

## Riesgo

Los futuros cripto pueden producir pérdidas totales. Este repositorio es
experimental, personal y no constituye asesoría financiera.
