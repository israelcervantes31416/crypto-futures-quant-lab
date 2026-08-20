---
id: quant-lab-near-misses
type: research
status: ARCHIVED
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/gates/b12/evidence/B12_E14_FINAL_TEST_RESULT_2026-07-23.json", "docs/gates/b25/evidence/B25_FINAL_VALIDATION_2026-07-28.json", "docs/missions/B32_RESULT.md"]
related: ["01_KNOWLEDGE/50_final_canon/MECHANISM_AND_FAILURE_MAP.md", "01_KNOWLEDGE/50_final_canon/UNDERUSED_ASSETS_AND_OPEN_QUESTIONS.md"]
tags: ["near-miss", "negative-evidence"]
aliases: ["Quant Lab Near Misses"]
---

# Registro de near-misses

Un near-miss se preserva para explicar distancia al gate, no para promocionarlo.

| Caso | Cercanía observada | Por qué falló | ¿Cambió el blocker? |
|---|---|---|---|
| B7-C01 | gross +0.0443; net BASE +0.0064 | ADVERSE −0.0056 | no; fricción sigue vinculante |
| B12-E14 | TRAIN 16/17; VALIDATION PASS; TEST base +0.0636 y adverso +0.0495 | Sharpe 0.702, 3/8 bloques, 6 símbolos positivos, concentración 0.358 | no; TEST consumido, jamás retunear |
| B22 H1–H4 | todos positivos netos en replay publicado | same-bar/comparabilidad defectuosos; sólo 25–50% folds positivos, PBO 0.75–0.875 | B23 corrigió causalidad y murió gross negativo |
| B25-H4 | gross +12.91 bps, costo 12.52, net +46, PF 1.0039 | sólo 2021; leave-2021 −559, PBO .757, DSR .271, RC p .829 | no |
| B26-E1 | standalone +123.5 | no seleccionado; campaña global NO_PASS | no evidencia limpia adicional |
| B26 average/core-simple | +54.75 / +57.15 | exploratorio dentro de búsqueda múltiple | no |
| B26-H48 | +289, PF 2.397, 5/7 folds | 1 de 19, no seleccionado | multiplicidad no resuelta |
| B29 adaptive stop | base +7.89, adverso +6.85 | dependencia de ETH; actividad/robustez insuficiente | no |
| B31 reversión alta vol | +20.81 bps gross | costo ~18.26; excursión adversa −274 bps; stop destruye | no |
| B32 trend | +16,057 adverso, PF 1.473 | 4/8 trimestres, DD 8,194, ES 802, ruina 19.1% | no; CONFIRMATION sigue sin abrir |
| B33 forced unwind | celdas +25…+57 bps | incremental pequeño/inestable y replay no exacto | datos receive-time futuros podrían cambiar identificabilidad, no el resultado B33 |

## Regla terminal

- E14 es el near-miss histórico más fuerte, pero su final TEST ya es evidencia
  expuesta y negativa para promoción.
- H48 y E1 son generadores de hipótesis, no candidatos heredables.
- Los outputs B33 no pueden ordenarse por PnL exacto hasta usar un motor causal
  independiente; no se repara B33 dentro de este archivo.
