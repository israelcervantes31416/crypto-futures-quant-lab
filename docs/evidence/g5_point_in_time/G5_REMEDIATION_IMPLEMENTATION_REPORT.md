# Implementación de la remediación

**Estado:** ACTIVE_CANONICAL
**Canónico para:** qué se implementó, qué se integró y qué quedó fuera (con causa)
**Autoridad:** mandato USER de remediación de evidencia G5 (2026-07-16); frozen G2 y cierres G3/G4
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** señales, métricas económicas, P&L, clasificación de hipótesis ni reservas de trial

## Implementado en esta rama

- Paquete `g5evidence/` (15 módulos, stdlib): allowlist oficial fail-closed
  (`sources.py`), cliente GET verificado (`httpsafe.py`), snapshots inmutables
  content-addressed con manifests (`snapshots.py`), listados S3 oficiales
  (`s3listing.py`, `acquire.py`), search log encadenado (`searchlog.py`),
  modelos de evidencia sin afirmaciones huérfanas (`feehistory.py`,
  `specshistory.py`, `shortfallmeta.py`), cobertura por metadata
  (`coverage.py`), verdictos deterministas con hash (`verdicts.py`), registro
  tracked (`registry.py`) y CLI de 15 comandos (`cli.py`) con
  `calibrate-shortfall-development` bloqueado fail-closed.
- 24 snapshots sellados en `evidence_local/g5_point_in_time/`
  (ignorado por Git), verify-all OK.
- Entregables documentales completos y estado machine-readable.

## Deliberadamente NO implementado (con causa)

- **Integración en `g5eval`/preflight:** el mandato la autoriza solo para
  evidencia RESUELTA y, en el alcance original de PR #7, ordenaba conservar
  `G5_BLOCKED_BEFORE_SELECTION_TRIAL`
  mientras quede un blocker; quedan dos (BLK-002/003), así que el gate y su
  preflight no se tocan. La consumición de la evidencia de tarifas quedará
  para la fase que siga al acto humano.
- **Calibración de shortfall:** bloqueada fail-closed (metodología no
  preinscrita); cero descargas de payloads de mercado.
- **Descarga masiva de bookTicker:** superaría el límite de 15 GB y no la
  exige el canon; plan reproducible: adquirir por CHECKSUM oficial los días de
  2023-05-16→2023-11-09 tras un acto humano que fije metodología v2.
