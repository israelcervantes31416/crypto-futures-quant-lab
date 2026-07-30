# Inicio canónico

**Estado:** ACTIVE_CANONICAL
**Autoridad:** consolidación intradía, B27.2R operativo y cierre B30
**Lectura obligatoria inicial:** sólo este documento

## Qué es este repositorio

Es el repositorio canónico del proyecto personal de investigación y
automatización intradía de futuros cripto. No existe una estrategia rentable
demostrada y no hay autorización para dinero real, mainnet autenticado,
órdenes, margen o apalancamiento.

## Estado en una frase

B21.3.4 es la baseline técnica; B25, la economía B26, B28, B29 y B30 son
`NO_PASS`; B26 conserva el colector público y B27.2R continúa
prospectivamente sin cambios. No existe candidato B29 ni B30 para shadow o Demo.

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

- No ejecutar TRAIN, backtests, búsqueda, tuning ni campañas económicas fuera
  del alcance vigente de [`NEXT_MISSION.md`](NEXT_MISSION.md).
- No abrir o reutilizar VALIDATION/TEST/OOS.
- No ejecutar shadow salvo la época pública de cero órdenes autorizada
  explícitamente por B27.2R; B29 no autorizó shadow y Demo sigue bloqueado.
- No usar endpoints de órdenes, credenciales mainnet o dinero real.
- No cambiar D-20…D-40, freezes, manifests o resultados terminales.
- No afirmar que B26 mejora B25.
- El colector B26 permitido es público, GET/WebSocket de mercado, sin
  credenciales ni transmisión de órdenes.

## Operación única

- Estado del proyecto: `scripts/project_status.ps1`.
- Colector público: `scripts/collector_start.ps1`,
  `scripts/collector_status.ps1`, `scripts/collector_stop.ps1` y
  `scripts/collector_verify.ps1`.
- Protecciones locales: `scripts/install_git_hooks.ps1`.

No crear un worktree por experimento. Mantener una sola rama activa de
investigación, eliminarla al integrar o rechazar, no abrir B27
automáticamente y no ejecutar investigación desde `main`. El mantenimiento
pequeño puede usar una rama temporal corta.

## Validación focal habitual

```powershell
python .\bibliografia\validate_research.py --mode repo
python -m unittest tests.test_canonical_docs
git diff --check
```

Elegir pruebas adicionales únicamente desde la superficie afectada. La suite
completa no es un ritual de inicio.
