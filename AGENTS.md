# AGENTS.md — entrada operativa canónica

## Inicio obligatorio

Leer sólo `docs/START_HERE.md` al comenzar. Seguir sus enlaces según la tarea;
no cargar todo el canon ni `docs/archive/` por defecto.

## Gate global de prior art

Antes de cualquier mantenimiento, reactivación propuesta o implementación:

1. Leer `~/research-workspace/00_HOME.md` y
   `~/research-workspace/Global/00_MASTER_INDEX.md`.
2. Buscar Alpha Map, Negative Knowledge, Open Hypotheses, Underused Assets, Data
   Assets, Capability Registry y Experiment Registry.
3. Seguir sólo enlaces locales relevantes, verificar decisiones materiales en
   artefactos/código y buscar implementación existente en los cuatro repositorios.
4. Registrar `PREWORK`: conocimiento, fallos, código, datos y tests reutilizados,
   incertidumbre abierta y necesidad del trabajo propuesto.

Nada puede llamarse nuevo ni implementarse antes de cerrar el gate. Este archivo no
queda reactivado: investigación económica nueva pertenece exclusivamente a
`external-research` y requiere mandato explícito.

Las rutas `~/research-workspace` y el repositorio `external-research` son
privados del mantenedor. Si no existen en el entorno, registrar
`NOT_AVAILABLE_IN_PUBLIC_CHECKOUT` y continuar sólo con mantenimiento público según
`CONTRIBUTING.md`; no recrearlos ni iniciar investigación.

## Objetivo

Preservar y mantener una plataforma reproducible para investigación y
automatización intradía, sin afirmar alpha ni rentabilidad.

## Estado vinculante

- Repositorio: `ARCHIVED_RESEARCH_AND_TOOLBOX_CANON`; sin campañas activas.
- B21.3.4: `CANONICAL_TECHNICAL_RUNTIME_BASELINE`, inactiva.
- B25: `CANONICAL_STATISTICAL_RESEARCH_BASELINE`, `B25_TRAIN_NO_PASS`.
- B26: `DATA_COLLECTOR_AND_DURABILITY_BASELINE`; economía
  `B26_TRAIN_NO_PASS`.
- B33: artefacto NO_PASS histórico preservado; autoridad económica exacta
  `INCONCLUSIVE_REPLAY_DEFECTS`.
- `profitable_strategy_demonstrated=false`.
- VALIDATION/TEST, estrategia shadow, Demo, mainnet autenticado, órdenes y
  dinero real están bloqueados.

## Prohibiciones

MUST NOT:

- ejecutar TRAIN, backtests, búsqueda o tuning fuera del alcance vigente
  declarado en `docs/NEXT_MISSION.md`;
- abrir/reutilizar VALIDATION/TEST/OOS;
- ejecutar shadow de estrategia o Demo;
- transmitir órdenes, usar margen/apalancamiento o dinero real;
- cambiar D-20…D-40, freezes, manifests o resultados terminales;
- presentar B26 como mejora de B25;
- crear B27 o nuevas capacidades cuantitativas sin mandato USER;
- tocar material local excluido por instrucción explícita del usuario.

## Cambios permitidos

- trabajo dentro del alcance vigente de `docs/NEXT_MISSION.md`;
- mantenimiento y pruebas focales;
- documentación/procedencia;
- inspección/recuperación del colector B26, sin reiniciarlo;
- recuperación por tags/bundle.

## Reglas de trabajo

- Un objetivo por sesión; no subagentes por defecto.
- Usar `rg` y rutas explícitas; no escanear archivos excluidos.
- No suites completas repetidas. Suite completa sólo si se elimina código
  ejecutable o cambia una superficie transversal.
- Cambios científicos: skill `quant-research-change`.
- Antes de commit: skill `pre-commit-audit`.
- Rama de tarea y PR; nunca cambios directos en `main`.
- Sin force-push, rebase destructivo, squash genealógico o merge automático.

## Política de ramas y worktrees

- No crear un worktree por experimento.
- Mantener una sola rama activa de investigación y, sólo si es imprescindible,
  una rama adicional de recuperación.
- Una rama económica nueva requiere autorización USER explícita.
- Cerrar y eliminar cada rama al integrarla o rechazarla.
- No abrir B27 automáticamente ni ejecutar investigación desde `main`.
- Mantenimiento pequeño puede usar una rama temporal corta y debe cerrarla.

## Operación local

- Estado breve: `scripts/project_status.ps1`.
- Colector: `collector_start.ps1`, `collector_status.ps1`,
  `collector_stop.ps1` y `collector_verify.ps1`, todos bajo `scripts/`.
- Instalar protecciones: `scripts/install_git_hooks.ps1`.
- El bypass temporal `ALLOW_CANONICAL_MAIN_PUSH=1` requiere una acción
  consciente; no permite force-push ni eliminar `main`.

## Validación focal base

```powershell
python .\bibliografia\validate_research.py --mode repo
python -m unittest tests.test_canonical_docs
git diff --check
```

La fuente de estado es `docs/CURRENT_STATE.md`; el canon anterior en
`docs/core/CURRENT_STATE.md` es histórico.

## Knowledge routing

- `docs/START_HERE.md` sigue siendo la entrada canónica;
  `00_HOME/START_HERE.md` es sólo el portal del workspace y Obsidian.
- Antes de tareas históricas, científicas, arquitectónicas, de investigación
  o evaluación de campañas, leer `01_KNOWLEDGE/INDEX.md`.
- No recorrer toda la bóveda por defecto: usar índices, manifests y `rg`, y
  leer sólo las páginas necesarias.
- Tratar `01_KNOWLEDGE/` como capa derivada: no inventar hechos internos,
  completarlos con web, mezclar campañas/datasets/splits/configuraciones,
  abrir datos sellados ni leer datasets grandes sin petición explícita.
- No promover wiki derivada a canon sin aprobación humana. Tras una ingestión
  aprobada, actualizar `INDEX.md` y `LOG.md` y ejecutar lint de enlaces y
  contradicciones.
