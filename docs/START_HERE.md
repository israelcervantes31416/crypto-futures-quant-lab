# Inicio canónico

**Estado:** ACTIVE_CANONICAL
**Autoridad:** consolidación intradía 2026-07-28
**Lectura obligatoria inicial:** sólo este documento

## Qué es este repositorio

Es el repositorio canónico del proyecto personal de investigación y
automatización intradía de futuros cripto. No existe una estrategia rentable
demostrada y no hay autorización para dinero real, mainnet autenticado,
órdenes, margen o apalancamiento.

## Estado en una frase

B21.3.4 es la baseline técnica de runtime; B25 es la baseline estadística
`NO_PASS`; B26 conserva el colector público y la durabilidad, pero su propuesta
económica terminó `B26_TRAIN_NO_PASS`.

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

- No ejecutar TRAIN, backtests, búsqueda, tuning ni campañas económicas.
- No abrir o reutilizar VALIDATION/TEST/OOS.
- No ejecutar shadow de estrategia ni Demo.
- No usar endpoints de órdenes, credenciales mainnet o dinero real.
- No cambiar D-20…D-40, freezes, manifests o resultados terminales.
- No afirmar que B26 mejora B25.
- El colector B26 permitido es público, GET/WebSocket de mercado, sin
  credenciales ni transmisión de órdenes.

## Validación focal habitual

```powershell
python .\bibliografia\validate_research.py --mode repo
python -m unittest tests.test_canonical_docs
git diff --check
```

Elegir pruebas adicionales únicamente desde la superficie afectada. La suite
completa no es un ritual de inicio.
