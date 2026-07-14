# Trading cuantitativo de futuros de criptomonedas — expediente de investigación

**Versión activa:** investigación post-G1 (2026-07-13) — derivados/futuros de criptomonedas; contrato, venue/datos y frecuencia ratificados.
**Propósito de este archivo:** mapa operativo. El resumen vive en [01_EXECUTIVE_SUMMARY.md](01_EXECUTIVE_SUMMARY.md).

## Qué es

Fase de investigación previa a un sistema profesional de trading cuantitativo de futuros cripto en Python. El valor buscado es metodológico: evidencia trazable, backtests honestos (costos y funding incluidos), control de riesgo y capacidad de documentar resultados negativos. **No se promete rentabilidad.**

## Estado en una línea

**G0 cerrado; G1 cerrado y ratificado** (tags `v1.2` y `g1-ratified`): contrato = **perpetuo lineal USDT (isolated)**, venue = **Binance condicionado** con fallback **OKX**, datos oficiales gratuitos con auditoría cruzada, frecuencia = **4h + daily**. **Nada de trading implementado; dinero real y live trading prohibidos; producción condicionada a G9/G10.**

El estado de ramas y remotos, incluido `origin/main`, se consulta en Git y no forma parte del estado canónico de este expediente.

- **Ratificado:** D-01…D-07, D-14 (principios); D-15 clase de activo; D-17 México; D-18 presupuesto; D-19 dedicación/producción condicionada; **D-20 contrato, D-21 venue/datos condicionado (Binance con fallback OKX), D-22 frecuencia** — [docs/decisions/G1_RATIFICATION_TEMPLATE.md](docs/decisions/G1_RATIFICATION_TEMPLATE.md). El acceso autenticado para investigación quedó documentado sin sustituir futuras revalidaciones jurídicas/operativas. Registro: [02_DECISIONS.md](02_DECISIONS.md).
- **Abierto (11 preguntas):** hipótesis y universo (O-06/O-07/O-08) y protocolo (O-10…O-14) — Gate G2; capital/límites/apalancamiento numérico (O-15/O-16) y fallos (O-17) — G4+. Registro: [04_OPEN_DECISIONS.md](04_OPEN_DECISIONS.md).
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
│   ├── evidence/ (evidencia operativa sanitizada, sin capturas ni datos privados)
│   ├── preregistration/ (plantilla G2, paquete de decisión y estado legible por máquina)
│   ├── research/ (CRYPTO_FUTURES_DUE_DILIGENCE, MVP_STRATEGY_AND_FREQUENCY, propuestas v1.1)
│   ├── roadmaps/ROADMAP.md (G0–G10) · handoffs/ · history/ (changelogs)
│   └── source_material/ (2 PDF originales del usuario)
├── bibliografia/ (manifest 27 descargas · notes/ 6 P0 · REDISTRIBUTION_POLICY · user_provided/inbox/)
└── _baseline_original_* · _pre_claude_review_* · _archive_deprecated_* · _pre_v12_cleanup_*  (respaldos inmutables, fuera de Git)
```

## Documentos canónicos por tema

| Tema | Documento |
|---|---|
| Decisiones (ADR D-01…D-22) | [02_DECISIONS.md](02_DECISIONS.md) |
| Preguntas abiertas (O-xx) | [04_OPEN_DECISIONS.md](04_OPEN_DECISIONS.md) |
| Bibliografía anotada (53 refs) | [03_BIBLIOGRAPHY.md](03_BIBLIOGRAPHY.md) + [references.bib](references.bib) |
| Due diligence contratos/exchanges/datos | [docs/research/CRYPTO_FUTURES_DUE_DILIGENCE.md](docs/research/CRYPTO_FUTURES_DUE_DILIGENCE.md) |
| Frecuencia/estrategia/función objetivo (propuesta MVP) | [docs/research/MVP_STRATEGY_AND_FREQUENCY.md](docs/research/MVP_STRATEGY_AND_FREQUENCY.md) |
| Blueprint del sistema (21 componentes) | [docs/architecture/SYSTEM_BLUEPRINT.md](docs/architecture/SYSTEM_BLUEPRINT.md) |
| Apalancamiento y riesgo | [docs/architecture/LEVERAGE_AND_RISK_POLICY.md](docs/architecture/LEVERAGE_AND_RISK_POLICY.md) |
| Modelo de costos | [docs/architecture/COST_MODEL_SPEC.md](docs/architecture/COST_MODEL_SPEC.md) |
| Roadmap por gates | [docs/roadmaps/ROADMAP.md](docs/roadmaps/ROADMAP.md) |
| Preinscripción G2 y paquete de decisión | [docs/preregistration/README.md](docs/preregistration/README.md) |
| Evidencia autenticada Binance USDⓈ-M | [docs/evidence/BINANCE_USDM_AUTHENTICATED_ACCESS_2026-07-13.md](docs/evidence/BINANCE_USDM_AUTHENTICATED_ACCESS_2026-07-13.md) |
| Contexto para agentes | [AGENTS.md](AGENTS.md) |
| Base de conocimiento (dossier, playbook, ledger de lectura, brief G2) | [docs/knowledge/](docs/knowledge/QUANT_CRYPTO_FUTURES_DOMAIN_DOSSIER.md) |
| Política de redistribución bibliográfica | [bibliografia/REDISTRIBUTION_POLICY.md](bibliografia/REDISTRIBUTION_POLICY.md) |
| Validación vigente | [docs/audit/v1_2/VALIDATION_REPORT_RESEARCH_V1_2.md](docs/audit/v1_2/VALIDATION_REPORT_RESEARCH_V1_2.md) |
| Handoff vigente | [docs/handoffs/TRADING_RESEARCH_V1_2_HANDOFF.md](docs/handoffs/TRADING_RESEARCH_V1_2_HANDOFF.md) |

## Orden de lectura

- **Usuario:** `01` → `04` (decisiones abiertas de G2) → brief G2 → roadmap.
- **Codex (implementación futura):** handoff v1.2 → `02` → blueprint → cost model → roadmap G3–G4.
- **Revisor externo:** `01` → docs/audit/ (v1 → v1.1 → v1.2) → `03` → validación.

## Cómo repetir la validación

```powershell
$env:PYTHONIOENCODING='utf-8'
python .\bibliografia\validate_research.py --mode repo
python .\bibliografia\validate_research.py --mode local-full
```

## Próximo gate

**G2_READY_FOR_HUMAN_RATIFICATION / NO ABIERTO.** Existe evidencia autenticada sanitizada, plantilla editable, paquete de decisión, estado JSON y mecanismo de hash probado. O-06/O-07/O-08/O-10…O-14 siguen sin resolver; no existe ratificación, copia frozen ni hash final. Ratificar no equivale a congelar y congelar no autoriza G3: la transición requiere otro registro humano explícito. G3 permanece bloqueado. Ver [brief G2](docs/knowledge/G2_READINESS_BRIEF.md) y [paquete de preinscripción](docs/preregistration/README.md).
