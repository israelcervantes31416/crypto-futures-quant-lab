---
id: quant-lab-mechanism-failure-map
type: research
status: ARCHIVED
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/engineering/REJECTED_ECONOMIC_COMPONENTS.md", "docs/missions/B31_RESULT.md", "docs/missions/B32_RESULT.md", "docs/missions/B33_RESULT.md"]
related: ["01_KNOWLEDGE/50_final_canon/NEAR_MISSES.md", "01_KNOWLEDGE/50_final_canon/B33_ADVERSARIAL_AUDIT.md"]
tags: ["mechanisms", "failure", "economics"]
aliases: ["Quant Lab Mechanism Map"]
---

# Mapa de mecanismos y clases de fallo

| Mecanismo | Evidencia positiva recuperada | Fallo vinculante | Estado durable |
|---|---|---|---|
| Breakout/momentum intradía | B5-C04 bruto positivo | costos; adverso negativo | cost-killed |
| Reversión intradía | B7-C01 neto base positivo; B11 raw positivo | adverso/costos; construcción de cartera | no monetizable |
| Reversión cross-sectional | rank IC positivo en B10 | turnover y costos | predictivo, no económico |
| Evento E14 | positivo en TRAIN, VALIDATION y TEST | baja estabilidad, pocos símbolos, concentración | near-miss terminal, no retunear |
| Ensemble post-B12 | positivo sobre historia conocida | construido tras exponer TRAIN/VAL/TEST | desarrollo conocido, no OOS |
| Order flow agresor | algunas celdas/eventos positivos | cobertura prospectiva incompleta y reconciliación; B28 sin gross | no promocionable |
| Regímenes/mixture-of-experts | E1 y promedios simples B26 positivos | router destruyó gross; selección múltiple | componentes exploratorios |
| Trend multiday | B32 adverso positivo | 4/8 trimestres, DD/ES/ruina, DSR/RC | punto rentable, producto inestable |
| Volatilidad-first | R² OOS de escala 0.62–0.66 | no aporta signo; selección sobre 42 días extremos | capacidad de riesgo, no alpha |
| Reversión post-shock | +20.8 bps brutos B31 | ~18.3 bps de costo y −274 bps de excursión; stop mata edge | geometría inviable |
| Open interest/forced unwind | +25…+57 bps en celdas; 30.7 bps/campaña histórica | incremento 1.9…4.4 bps, inestabilidad y replay B33 defectuoso | hipótesis futura, evidencia no exacta |
| Funding/basis/crowding | señales aisladas | no incremental; replay B33 defectuoso | no promocionable |

## Taxonomía de fallos

- **Costo/turnover:** B5, B7, B9, B10, B11, B24, B25, B28, B31.
- **Inestabilidad temporal/transversal:** B12-E14, B22, B25, B29, B32, B33.
- **Construcción/riesgo destruye gross:** B11, B26, B31.
- **Selección/multiplicidad:** B13, B22, B25, B26, B30, B32, B33.
- **Replay/causalidad no exactos:** B22 same-bar; B24 hard-cap/funding gap;
  B33 latencia/costo/nulls/funding.
- **Datos/cobertura:** B27.2R incompleto; B29/B30 sólo 42 días extremos; B33
  sin liquidaciones USD-M públicas ni L2 secuenciado histórico.
- **Operación técnica ≠ economía:** B21.3.x llegó a Demo-ready, pero sus
  reparaciones prueban durabilidad, no rentabilidad.

No renombrar una familia rechazada para resetear su historial. Una reparación
posterior a resultado es un candidato nuevo bajo autoridad del flagship.
