# AGENTS.md — entrada operativa

## Objetivo

Proyecto personal para construir un **bot de trading intradía automatizado** de
futuros cripto que busque **rentabilidad neta** ajustada por riesgo. La
investigación reproducible, el backtesting causal, los costos, la validación
fuera de muestra, los gates y las auditorías son **medios** para lograrlo y
proteger el capital, no un fin en sí. No se afirma alpha ni se promete
ganancia. Carta: [`docs/core/PROJECT_CHARTER.md`](docs/core/PROJECT_CHARTER.md).

## Tracks

- **Track A — TSMOM 4h (G0–G6): PAUSADO.** Benchmark e infraestructura
  reutilizable ([`docs/tracks/TRACK_A_TSMOM_STATUS.md`](docs/tracks/TRACK_A_TSMOM_STATUS.md)).
- **Track B — Intradía automatizado: PRINCIPAL** (B21 shadow operativo)
  ([`docs/tracks/TRACK_B_INTRADAY_CHARTER.md`](docs/tracks/TRACK_B_INTRADAY_CHARTER.md),
  [roadmap B0–B10](docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md)).

## Estado de gates (Track A, referencia)

| Gate | Estado |
|---|---|
| G0 | CERRADO |
| G1 | CERRADO Y RATIFICADO — D-20/D-21/D-22 |
| G2 | `G2_CLOSED_G3_AUTHORIZED`; ratificado y congelado v1.0 |
| G3 | `G3_CLOSED_G4_BLOCKED`; CERRADO |
| G4 | `G4_CLOSED_G5_BLOCKED`; CERRADO |
| G5 | CERRADO — INCONCLUSIVE; N=1 consumido |
| G6 | motor D-35 auditado/verificado sintéticamente; **sin resultado válido ni autorización**; presupuestos sin reservar |

Fuente única del estado: [`docs/core/CURRENT_STATE.md`](docs/core/CURRENT_STATE.md)
y los estados JSON en `docs/gates/`.

## Invariantes ratificados (Track A)

- D-15: derivados/futuros cripto; LONG/SHORT/FLAT.
- D-20: perpetuo lineal USDT-margined, isolated conceptual.
- D-21: Binance condicionado a México; fallback OKX; datos oficiales gratuitos.
- D-22: 4h primaria, daily control (Track A). Intradía (5m/15m) es Track B, OPEN.
- D-23…D-35: TSMOM, universo point-in-time, costos, riesgo, causalidad, v2.1.
- D-36…D-40: contrato G6, presupuestos, mark causal, apertura de test, gate G7.
- D-20…D-40 MUST NOT cambiar sin ADR humano nuevo; el validador protege
  D-20/D-21/D-22 contra `g1-ratified`.

## Prohibiciones

MUST NOT: dinero real; live trading; endpoints/adapters de órdenes; testnet
fuera de su gate; credenciales/secretos; reservar/consumir presupuestos sin
mandato; reejecutar corridas Track A; abrir validation/test; resolver
decisiones sin acto USER; alterar frozen/manifests o D-20…D-40; force-push o
merge automático; crear repositorio de producción sin motor estable.

## Índice canónico

- [`docs/core/PROJECT_CHARTER.md`](docs/core/PROJECT_CHARTER.md) — propósito, éxito, principios.
- [`docs/core/CURRENT_STATE.md`](docs/core/CURRENT_STATE.md) — estado vinculante.
- [`docs/core/REPOSITORY_MAP.md`](docs/core/REPOSITORY_MAP.md) — clasificación de rutas.
- [`docs/core/OPEN_DECISIONS.md`](docs/core/OPEN_DECISIONS.md) — decisiones abiertas.
- [`docs/core/LOCAL_DATA_AND_ARTIFACT_POLICY.md`](docs/core/LOCAL_DATA_AND_ARTIFACT_POLICY.md) — datos/artefactos/secretos.
- [`docs/theory/INTRADAY_THEORY_REUSE_MAP.md`](docs/theory/INTRADAY_THEORY_REUSE_MAP.md) — reutilización teórica.
- `docs/DOCS_INDEX.md` — router completo. `docs/specs/` — contratos.
- `docs/archive/` — historia; no leer salvo linaje.

## Reglas para Claude / Codex

- Leer 4–6 archivos relevantes al inicio; usar `rg`/índices antes de abrir
  documentos largos; no releer todo el canon.
- No crear subagentes por defecto; un objetivo por sesión; reporte corto.
- No ejecutar la suite completa repetidamente; validaciones focales una vez.
- No iniciar auditorías recursivas ni ciclos automáticos de fix/re-audit.
- Respetar gates irreversibles; **detenerse antes de consumir presupuestos sin
  mandato**. No abrir validation/test.
- Cambios científicos: skill `quant-research-change`. Antes de commit:
  `pre-commit-audit`.

## Validación focal

```powershell
python .\bibliografia\validate_research.py --mode repo
python -m unittest discover -s tests
git diff --check
```

Repo debe dar PASS; `local-full` puede dar PASS WITH WARNINGS solo por
procedencia Hull. Failures nunca se degradan a warnings.

## Git

Rama de tarea; nunca directo en `main`. Commits pequeños; PR con merge normal,
sin rebase/force-push. No versionar PDFs/binarios privados ni secretos.

## Siguiente acción autorizada

**B21 — acumular evidencia forward limpia en SHADOW**, tras la selección
prerregistrada de `R1-V02-RANKED-B13-ENSEMBLE`. B21 sólo puede leer datos
públicos y el journal público B13; no tiene transmisión de órdenes ni requests
autenticadas. B13 oficial, Demo72 y B20 shadow deben preservarse. Demo B21,
mainnet, dinero real y cualquier claim de rentabilidad siguen bloqueados hasta
un nuevo acto USER explícito.
