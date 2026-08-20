---
id: crypto-futures-quant-lab-legacy-final-state
type: authority
status: ARCHIVED
authority: derived
created: 2026-07-31
updated: 2026-08-20
sources: ["docs/missions/LEGACY_FINAL_FREEZE_AND_EXPORT.md", "artifacts/legacy_final_export/LEGACY_MANIFEST.json"]
related: ["01_KNOWLEDGE/INDEX.md"]
tags: ["archive", "legacy", "crypto-futures"]
aliases: ["Legacy Final State"]
---

# Crypto Futures Quant Lab — estado final legado

- Estado: `ARCHIVED_RESEARCH_AND_TOOLBOX_CANON`; campañas y procesos detenidos.
- `profitable_strategy_demonstrated = false`.
- B27: `NO_PASS`; muestra incompleta y reconciliación fallida.
- B31: `NO_PASS`; neto de confirmación `-7.196671783559847 USDT`.
- B32: `NO_PASS`; cero candidatos elegibles y CONFIRMATION sin abrir.
- B33: artefacto histórico `B33_ECONOMIC_NO_PASS_AFTER_NEW_INFORMATION_SEARCH`
  preservado; autoridad económica exacta `INCONCLUSIVE_REPLAY_DEFECTS` por
  latencia inoperante, doble costo y nulls contaminados. CONFIRMATION no abierta.
- Export: [`artifacts/legacy_final_export/`](../../../artifacts/legacy_final_export/).
- Datos: `C:\Users\israe\TradingData\crypto-futures-quant-lab-data\track_b`; preservados fuera de Git y descritos por `DATA_POINTERS.json`.
- Defectos principales: latencia no aplicada, posible doble conteo de costos, orden de funding no establecido, forced close defectuoso, controles nulos no confiables y causalidad/contabilidad por reverificar.
- Reutilizable: especificaciones exactas, configuración, punteros y checksums de datos, e interfaces contractuales inventariadas.
- No copiar: replay B33, resultados históricos como evidencia económica exacta,
  datasets, logs extensos ni el runtime completo.
- Continuación separada: [crypto-futures-autonomous-alpha](obsidian://open?vault=crypto-futures-autonomous-alpha).
- Commit final: objetivo inmutable del tag `legacy-final-freeze-2026-07-31` (`git rev-list -n 1 legacy-final-freeze-2026-07-31`).
- Tag final: `legacy-final-freeze-2026-07-31`.
- Tag terminal de consolidación: `archive-final-20260820`.
