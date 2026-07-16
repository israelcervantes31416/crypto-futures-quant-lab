# Laboratorio cuantitativo de futuros cripto

Investigación reproducible en Python sobre futuros de criptomonedas. No promete rentabilidad ni contiene trading implementado.

## Estado

G0/G1 están cerrados; G2 v1.0 sigue ratificado y frozen (`G2_CLOSED_G3_AUTHORIZED`); G3/G4 están cerrados. La auditoría de G5 determinó que v1 no es científicamente ejecutable con la evidencia oficial disponible y la cerró pretrial con N=1 intacto. Existe una v2 candidata (`research_continuous_v2`) con fee taker fija 0.0005, cantidades continuas y shortfall propuesto 3/6/12 bps, aún sin ratificación ni freeze. Estado: `G5_V2_CANDIDATE_PENDING_HUMAN_RATIFICATION_G6_BLOCKED`; ver `docs/gates/g5/README.md`.

Estado detallado: [CURRENT_STATE](docs/core/CURRENT_STATE.md). Superficies de gate: [G2](docs/gates/g2/README.md), [G3](docs/gates/g3/G3_README.md) y [G4](docs/gates/g4/README.md).

## Límites actuales

La corrida G3 adquirió datos oficiales local-only, siempre fuera de Git. G4 solo usa fixtures e intents sintéticos etiquetados `MECHANICAL_FIXTURE_ONLY`; la v2 solo tiene pruebas sintéticas de mecánica. Siguen prohibidos TSMOM/`r90` sobre datos reales, selection trial, resultados de mercado, señales, apertura de validation/test final, G6, testnet, dinero real, endpoints live y secretos. Binance sigue condicionado para México; OKX es fallback aislado. Frecuencia MVP: 4h + daily.

## Estructura

```text
docs/core/        propósito, estado, decisiones y roadmap
docs/theory/      dominio, métodos y evidencia
docs/specs/       contratos de arquitectura, datos, backtest, costos, riesgo y pruebas
docs/gates/g2/    readiness, decisiones, plantilla y estado JSON
docs/gates/g3/    contrato, reportes, cierre y estado JSON de datos
docs/gates/g4/    implementación mecánica, fixtures, validación y estado JSON
docs/gates/g5/    cierre v1, candidata v2, barreras y estado JSON
g4sim/            motor causal sintético, ledger, riesgo y CLI offline
g5eval/v2/        adaptación continua y guardias de candidata, sin trial
docs/references/  bibliografía anotada y cobertura real
docs/workflows/   protocolos reutilizables
docs/archive/     historia no operativa
bibliografia/     notas, manifests, políticas y validadores
```

## Ruta de lectura

1. Agentes: [AGENTS.md](AGENTS.md) → [DOCS_INDEX](docs/DOCS_INDEX.md) → ruta asignada.
2. Usuario G2: [CURRENT_STATE](docs/core/CURRENT_STATE.md) → [OPEN_DECISIONS](docs/core/OPEN_DECISIONS.md) → [G2_READINESS](docs/gates/g2/G2_READINESS.md) → [G2_DECISION_PACKET](docs/gates/g2/G2_DECISION_PACKET.md).
3. Implementación futura: contrato temático en `docs/specs/` + teoría/evidencia indicada.

## Validación

```powershell
python -m unittest discover -s tests -v
python .\bibliografia\validate_research.py --mode repo
python .\bibliografia\validate_research.py --mode local-full
```

`docs/archive/` conserva linaje y no es autoridad operativa.
