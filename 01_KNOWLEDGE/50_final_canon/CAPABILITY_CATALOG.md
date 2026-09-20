---
id: quant-lab-capability-catalog
type: component
status: ARCHIVED
authority: derived
created: 2026-08-20
updated: 2026-09-19
sources: ["docs/engineering/PRESERVED_CAPABILITIES.md", "docs/engineering/CODE_PROVENANCE.json", "docs/consolidation/ACTIVE_CODE_SURFACE.json"]
related: ["01_KNOWLEDGE/50_final_canon/DATA_ASSETS.md", "01_KNOWLEDGE/50_final_canon/PROVENANCE_AND_CONTRADICTIONS.md"]
tags: ["capabilities", "toolbox", "reuse"]
aliases: ["Quant Lab Capability Catalog"]
---

# Catálogo de capacidades recuperadas

| Capacidad | Superficie | Valor reutilizable | Límite |
|---|---|---|---|
| Motor estadístico | `b25engine/` | CSCV/PBO, DSR, Reality Check, bootstrap, calibración, sentinels | no heredar candidatos/resultados |
| Auditoría causal B23 | `b23lab/` | next-open, nueve ledgers, costos dinámicos, baseline/ablations | TRAIN histórico; NO_PASS |
| Colector durable público | `b26engine/`, scripts B26 | segmentos, checksums, reanudación y durabilidad | sin credenciales; no economía |
| Runtime técnico | B21.3.4 surfaces | locks, supervisor, journal, reconciliación, recuperación | supersedido por seguridad del flagship |
| Replay/eventos B29 | paquete B29 | agregación de 5 s, intensidad y event windows | 42 días extremos; no generalizar |
| Escala/volatilidad B30 | paquete B30 | pronóstico de distribución/escala | no aporta dirección |
| High-power falsification B31 | paquete B31 | panel 1m, fill posterior, stop intrabar, refutación de sampling | candidato NO_PASS |
| B32 campaign harness | paquete B32 | presupuesto de búsqueda, finalistas, estabilidad/ruina | no abrir CONFIRMATION |
| B33 data gate | `b33flow/acquire.py`, `datagate.py`, `panel.py` | inventario oficial OI/funding/ratios y ausencia documentada | replay económico defectuoso |
| Knowledge validation | `scripts/validate_knowledge.py` | front matter, enlaces, contradicciones | Wiki derivada, no autoridad primaria |

## Transferencia recomendada

- Reutilizar interfaces y tests, no copiar paquetes completos sin mapear
  equivalencia semántica con el harness exacto del flagship.
- B25 aporta el mayor valor metodológico inmediato.
- B26 aporta el mayor valor de adquisición/durabilidad.
- B23 aporta una prueba de regresión causal útil: un motor que vuelve a same-bar
  debe fallar.
- B33 aporta data plumbing y falsaciones; `replay.py` no es una baseline exacta.
- La seguridad venue/runtime del flagship sustituye la autoridad operativa de
  B21.3.x.
