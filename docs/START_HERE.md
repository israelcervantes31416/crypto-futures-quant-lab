# Inicio canónico

**Estado:** ARCHIVED_LABORATORY
**Autoridad:** cierre final legado y export reproducible
**Lectura obligatoria inicial:** sólo este documento

## Qué es este repositorio

Es el archivo histórico del laboratorio de investigación cuantitativa de
futuros cripto. No es el repositorio activo de investigación u operación. No
existe una estrategia rentable demostrada y no hay autorización para dinero
real, mainnet autenticado, órdenes, margen o apalancamiento.

## Estado en una frase

El laboratorio está cerrado. No demostró una estrategia rentable; B27, B31 y
B32 son `NO_PASS`, B33 es `INCONCLUSIVE_REPLAY_DEFECTS`, no hay procesos de
campaña activos y no existe candidato económico para shadow o Demo. El estado
final se exportó en [`../artifacts/legacy_final_export/`](../artifacts/legacy_final_export/).

## Router mínimo

1. Estado vinculante: [`CURRENT_STATE.md`](CURRENT_STATE.md).
2. Siguiente alcance permitido: [`NEXT_MISSION.md`](NEXT_MISSION.md).
3. Capacidades que no se pueden perder:
   [`engineering/PRESERVED_CAPABILITIES.md`](engineering/PRESERVED_CAPABILITIES.md).
4. Superficie de código e imports:
   [`consolidation/ACTIVE_CODE_SURFACE.json`](consolidation/ACTIVE_CODE_SURFACE.json).
5. Índice por tema: [`DOCS_INDEX.md`](DOCS_INDEX.md).

No leer `docs/archive/`, cierres históricos ni el canon antiguo por defecto.
Consultar [`ARCHIVE_INDEX.md`](ARCHIVE_INDEX.md) sólo para linaje o recuperación.

## Límites duros

- No ejecutar TRAIN, backtests, búsqueda, tuning ni campañas económicas sin
  un nuevo mandato en [`NEXT_MISSION.md`](NEXT_MISSION.md).
- No abrir o reutilizar VALIDATION/TEST/OOS.
- No reiniciar colectores ni shadow legados; B27.2R está detenido y cerrado.
- No usar endpoints de órdenes, credenciales mainnet o dinero real.
- No cambiar D-20…D-40, freezes, manifests o resultados terminales.
- No afirmar que B26 mejora B25.
- No iniciar colectores, campañas, shadow, Demo o live desde este repositorio.

## Diagnóstico y recuperación

- Estado histórico: `scripts/project_status.ps1`.
- Export final: [`../artifacts/legacy_final_export/`](../artifacts/legacy_final_export/).
- Protecciones locales de mantenimiento: `scripts/install_git_hooks.ps1`.

No crear experimentos ni ramas de investigación en el laboratorio legado. El
mantenimiento documental pequeño puede usar una rama temporal corta y debe
cerrarla tras integrarla o rechazarla. No ejecutar investigación desde `main`.
Toda investigación nueva continúa en `crypto-futures-autonomous-alpha`.

## Validación focal habitual

```powershell
python .\bibliografia\validate_research.py --mode repo
python -m unittest tests.test_canonical_docs
git diff --check
```

Elegir pruebas adicionales únicamente desde la superficie afectada. La suite
completa no es un ritual de inicio.
