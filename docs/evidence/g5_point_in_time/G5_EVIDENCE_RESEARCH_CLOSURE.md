# Cierre de la investigación point-in-time

**Estado:** ACTIVE_CANONICAL
**Canónico para:** registro de cierre de la subfase de evidencia G5
**Autoridad:** mandato USER de remediación de evidencia G5 (2026-07-16); frozen G2 y cierres G3/G4
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** señales, métricas económicas, P&L, clasificación de hipótesis ni reservas de trial

- **Autoridad:** USER (mandato de remediación 2026-07-16); **modelo:** Claude
  Code Fable 5.
- **Baseline G5:** `f5a416ab2757825814972b1e2962691c107c10d4`; **rama:**
  `research/g5-point-in-time-evidence` (apilada; PR #6 y `gate/g5-selection-trial`
  intactos).
- **Fuentes:** binance.com (announcements/FAQ), bucket oficial S3 de
  data.binance.vision; terceros solo como localizadores. Snapshots sellados:
  24 (verify-all OK); búsquedas registradas: 11 (positivas y
  negativas) con hash encadenado.
- **Verdictos:** BLK-001 `RESOLVED_WITHIN_FROZEN_V1` (backfill 0.0005); BLK-002
  `REQUIRES_HUMAN_PROTOCOL_DECISION`; BLK-003 `PARTIALLY_RESOLVED`. **Global:
  `G5_EVIDENCE_PARTIALLY_RESOLVED_HUMAN_DECISION_REQUIRED`** (hash `fd6756ab31cccab5cdf67c32241f3458d6b78e59a8b1e449181d5d549baaa2fc`).
- **Evidencia integrada:** paquete `g5evidence/` + registro/los entregables de
  esta carpeta; sin cambios en `g5eval/`, `g4sim/`, datos G3 ni frozen.
- **Cobertura:** ver `G5_TEMPORAL_COVERAGE_REPORT.md` (specs conjuntas 0 %,
  L1 13.5 %, bloques evaluables 0/43).
- **Confirmaciones:** N=1 intacto (sin TrialRegistry G5); G5 NO cerrado; G6 NO
  autorizado; validation/test bloqueados; cero señales, métricas económicas o
  P&L; cero payloads de mercado descargados.
- **Pruebas y validadores:** ver `G5_REMEDIATION_IMPLEMENTATION_REPORT.md` y el
  PR apilado (suite completa 3×, `validate_research` repo/local-full).
