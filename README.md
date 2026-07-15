# Laboratorio cuantitativo de futuros cripto

Investigación reproducible en Python sobre futuros de criptomonedas. No promete rentabilidad ni contiene trading implementado.

## Estado

G0 y G1 están cerrados. G2 quedó cerrado, ratificado mediante D-23…D-30 y congelado como v1.0 verificada (`G2_CLOSED_G3_AUTHORIZED`). G3 autorizado pero todavía no iniciado: su alcance se limita a fundación y adquisición oficial read-only de datos. G4 permanece bloqueado.

Estado detallado: [CURRENT_STATE](docs/core/CURRENT_STATE.md). Paquete humano: [G2](docs/gates/g2/README.md).

## Límites actuales

Todavía no hay datos de mercado adquiridos. Sin backtests, resultados, señales, apertura de validation/test final, testnet, dinero real, endpoints live ni secretos. Binance sigue condicionado para México; OKX es fallback. Frecuencia MVP: 4h + daily.

## Estructura

```text
docs/core/        propósito, estado, decisiones y roadmap
docs/theory/      dominio, métodos y evidencia
docs/specs/       contratos de arquitectura, datos, backtest, costos, riesgo y pruebas
docs/gates/g2/    readiness, decisiones, plantilla y estado JSON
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
