# ARCHIVED LABORATORY

This repository preserves historical evidence, NO_PASS results,
datasets and reusable runtime knowledge.

It is not the active alpha-research repository.

New research continues in `crypto-futures-autonomous-alpha`.

# Crypto Futures Quant Lab

Repositorio canónico del proyecto personal de investigación y automatización
intradía de futuros cripto.

No existe una estrategia rentable demostrada. No hay autorización para dinero
real, mainnet autenticado, órdenes, margen o apalancamiento.

## Inicio

La única lectura obligatoria inicial es
[`docs/START_HERE.md`](docs/START_HERE.md). Desde allí se enrutan estado,
siguiente misión, capacidades, código activo y archivo.

## Estado resumido

- B21.3.4: baseline técnica de runtime, preservada e inactiva.
- B25: baseline estadística, `B25_TRAIN_NO_PASS`.
- B26: colector público/durabilidad preservados; propuesta económica
  `B26_TRAIN_NO_PASS`.
- B26 no mejora B25: gross −220.92 USDT, costos 283.87, net −504.79,
  PF 0.7905 y 2/7 folds positivos.
- B28–B32: campañas económicas cerradas `NO_PASS`; B32 no abrió
  CONFIRMATION y no existe nueva misión económica autorizada.
- B27.2R continúa únicamente como shadow público congelado de cero órdenes.
- VALIDATION/TEST sellados; shadow de estrategia, Demo, live y dinero real
  bloqueados.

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
