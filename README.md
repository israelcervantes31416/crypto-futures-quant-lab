# Trading cuantitativo de futuros de criptomonedas — expediente de investigación

**Versión activa:** investigación v1.2 (2026-07-12) — dirección ratificada: **derivados/futuros de criptomonedas**; expediente depurado y listo para primer commit.
**Propósito de este archivo:** mapa operativo. El resumen vive en [01_EXECUTIVE_SUMMARY.md](01_EXECUTIVE_SUMMARY.md).

## Qué es

Fase de investigación previa a un sistema profesional de trading cuantitativo de futuros cripto en Python. El valor buscado es metodológico: evidencia trazable, backtests honestos (costos y funding incluidos), control de riesgo y capacidad de documentar resultados negativos. **No se promete rentabilidad.**

## Estado en una línea

Clase de activo ratificada (futuros cripto, LONG/SHORT/FLAT); due diligence de contratos/exchanges/datos completada con fuentes oficiales fechadas; MVP propuesto (momentum 4h en perpetuo lineal, pendiente de ratificación); **nada de trading implementado; dinero real bloqueado; producción condicionada a un gate futuro (G9/G10)**.

- **Ratificado:** D-01…D-07, D-14 (principios metodológicos); D-15 clase de activo; D-17 jurisdicción declarada México; D-18 presupuesto ≤1,000 MXN/mes (libros aparte); D-19 dedicación 40 h/sem y producción condicionada. Registro: [02_DECISIONS.md](02_DECISIONS.md).
- **Abierto (14 preguntas):** subtipo de contrato (O-20), venue/API/datos (O-18), frecuencia (O-09), hipótesis y universo (O-06/O-07/O-08), protocolo (O-10…O-14), capital/límites/apalancamiento numérico (O-15/O-16), fallos (O-17). Registro: [04_OPEN_DECISIONS.md](04_OPEN_DECISIONS.md).
- **Prohibido en esta fase:** bot, backtester completo, adapters, órdenes, testnet conectado, credenciales, rutas live, optimización de parámetros.

## Estructura

```
Trading/
├── README.md · 01_EXECUTIVE_SUMMARY.md · 02_DECISIONS.md · 03_BIBLIOGRAPHY.md
├── 04_OPEN_DECISIONS.md · 05_SOURCE_TRACEABILITY.md · references.bib
├── .gitignore · .gitattributes
├── docs/
│   ├── audit/v1/ (auditoría Codex) · audit/v1_1/ (revisión Claude) · audit/v1_2/ (limpieza+validación)
│   ├── architecture/ (SYSTEM_BLUEPRINT, LEVERAGE_AND_RISK_POLICY, COST_MODEL_SPEC, propuesta documental)
│   ├── research/ (CRYPTO_FUTURES_DUE_DILIGENCE, MVP_STRATEGY_AND_FREQUENCY, propuestas v1.1)
│   ├── roadmaps/ROADMAP.md (G0–G10) · handoffs/ · history/ (changelogs)
│   └── source_material/ (2 PDF originales del usuario)
├── bibliografia/ (manifest 25 descargas · notes/ 6 P0 · REDISTRIBUTION_POLICY · user_provided/inbox/)
└── _baseline_original_* · _pre_claude_review_* · _archive_deprecated_* · _pre_v12_cleanup_*  (respaldos inmutables, fuera de Git)
```

## Documentos canónicos por tema

| Tema | Documento |
|---|---|
| Decisiones (ADR D-01…D-19) | [02_DECISIONS.md](02_DECISIONS.md) |
| Preguntas abiertas (O-xx) | [04_OPEN_DECISIONS.md](04_OPEN_DECISIONS.md) |
| Bibliografía anotada (52 refs) | [03_BIBLIOGRAPHY.md](03_BIBLIOGRAPHY.md) + [references.bib](references.bib) |
| Due diligence contratos/exchanges/datos | [docs/research/CRYPTO_FUTURES_DUE_DILIGENCE.md](docs/research/CRYPTO_FUTURES_DUE_DILIGENCE.md) |
| Frecuencia/estrategia/función objetivo (propuesta MVP) | [docs/research/MVP_STRATEGY_AND_FREQUENCY.md](docs/research/MVP_STRATEGY_AND_FREQUENCY.md) |
| Blueprint del sistema (21 componentes) | [docs/architecture/SYSTEM_BLUEPRINT.md](docs/architecture/SYSTEM_BLUEPRINT.md) |
| Apalancamiento y riesgo | [docs/architecture/LEVERAGE_AND_RISK_POLICY.md](docs/architecture/LEVERAGE_AND_RISK_POLICY.md) |
| Modelo de costos | [docs/architecture/COST_MODEL_SPEC.md](docs/architecture/COST_MODEL_SPEC.md) |
| Roadmap por gates | [docs/roadmaps/ROADMAP.md](docs/roadmaps/ROADMAP.md) |
| Política de redistribución bibliográfica | [bibliografia/REDISTRIBUTION_POLICY.md](bibliografia/REDISTRIBUTION_POLICY.md) |
| Validación vigente | [docs/audit/v1_2/VALIDATION_REPORT_RESEARCH_V1_2.md](docs/audit/v1_2/VALIDATION_REPORT_RESEARCH_V1_2.md) |
| Handoff vigente | [docs/handoffs/TRADING_RESEARCH_V1_2_HANDOFF.md](docs/handoffs/TRADING_RESEARCH_V1_2_HANDOFF.md) |

## Orden de lectura

- **Usuario:** `01` → `04` (ratificar G1: O-20/O-18/O-09) → due diligence → estrategia/frecuencia → roadmap.
- **Codex (implementación futura):** handoff v1.2 → `02` → blueprint → cost model → roadmap G3–G4.
- **Revisor externo:** `01` → docs/audit/ (v1 → v1.1 → v1.2) → `03` → validación.

## Cómo repetir la validación

```powershell
$env:PYTHONIOENCODING='utf-8'
python .\bibliografia\validate_research.py
```

## Próximo gate

**G1 — Mercado concreto (EN CURSO, rama `gate/g1-market-contract-venue`):** el paquete de decisión está listo en [docs/decisions/G1_DECISION_PACKET.md](docs/decisions/G1_DECISION_PACKET.md); el usuario ratifica O-20/O-18/O-09 llenando [docs/decisions/G1_RATIFICATION_TEMPLATE.md](docs/decisions/G1_RATIFICATION_TEMPLATE.md). G0 (repo + tag `v1.2`) quedó cerrado por el usuario. Roadmap completo: [docs/roadmaps/ROADMAP.md](docs/roadmaps/ROADMAP.md).
