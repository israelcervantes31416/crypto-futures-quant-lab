# Laboratorio cuantitativo de futuros cripto

Investigación reproducible en Python sobre futuros de criptomonedas. No promete rentabilidad ni contiene trading implementado.

## Estado

G0 y G1 están cerrados. G2 quedó cerrado, ratificado mediante D-23…D-30 y congelado como v1.0 verificada (`G2_CLOSED_G3_AUTHORIZED`). El G3 autorizado read-only quedó cerrado tras adquisición y auditoría final (`G3_CLOSED_G4_BLOCKED`). G4 permanece bloqueado y no autorizado.

Estado detallado: [CURRENT_STATE](docs/core/CURRENT_STATE.md). Superficies de gate: [G2](docs/gates/g2/README.md) y [G3](docs/gates/g3/G3_README.md).

## Límites actuales

La corrida G3 adquirió datos oficiales local-only, siempre fuera de Git. Siguen prohibidos backtests, resultados, señales, apertura de validation/test final, testnet, dinero real, endpoints live y secretos. Binance sigue condicionado para México; OKX es fallback aislado. Frecuencia MVP: 4h + daily.

## Estructura

```text
docs/core/        propósito, estado, decisiones y roadmap
docs/theory/      dominio, métodos y evidencia
docs/specs/       contratos de arquitectura, datos, backtest, costos, riesgo y pruebas
docs/gates/g2/    readiness, decisiones, plantilla y estado JSON
docs/gates/g3/    contrato, reportes, cierre y estado JSON de datos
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
