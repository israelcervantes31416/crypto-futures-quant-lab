# Reporte de particiones y bloqueo técnico (G5)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** materialización real del split 60/20/20 y evidencia del candado de particiones
**Autoridad:** frozen §10 (D-28) y `G5_EVALUATION_CONTRACT.md` (G5-001/G5-002)
**Sustituye:** ninguno
**Última revisión:** 2026-07-15
**No contiene:** precios, retornos, volúmenes ni ningún dato económico de las particiones

## Materialización (solo timestamps e índices)

Fuente: retícula temporal de los artefactos normalizados cerrados de G3
(`g3run-2026-07-15-376ec39840`, cutoff `2026-07-15T16:00:00Z`). El manifest
legible por máquina es
[`pretrial/G5_SPLIT_MANIFEST.json`](pretrial/G5_SPLIT_MANIFEST.json)
(`split_manifest_hash =
14c0b35a1759d70be08b5f4bb29a25253379f645dad7c30f8b56de75c50c33e5`), generado
con `generated_from = timestamps_and_indices_only` y recomputable de forma
idéntica (prueba `RealSplitManifestTests`).

| Partición | Inicio (incl.) | Fin (excl.) | Barras 4h por símbolo | Acceso G5 |
|---|---|---|---|---|
| warmup | 2020-01-01T00:00:00Z (`1577836800000`) | 2020-03-31T00:00:00Z (`1585612800000`) | 539 | estado, no puntuable |
| development | 2020-03-31T00:00:00Z (`1585612800000`) | 2024-01-09T00:00:00Z (`1704758400000`) | 8 274 | **AUTORIZADA** |
| validation | 2024-01-09T00:00:00Z (`1704758400000`) | 2025-04-13T00:00:00Z (`1744502400000`) | 2 760 | **BLOQUEADA** |
| test | 2025-04-13T00:00:00Z (`1744502400000`) | 2026-07-15T16:00:00.001Z (`1784131200001`) | 2 753 | **BLOQUEADA** (`test_final_locked=true`) |

Reglas aplicadas del frozen §10: warm-up común de 90 días desde la primera
barra 4h común; fronteras 60 %/80 % elevadas al primer 00:00 UTC no anterior al
percentil; ambas fronteras son medianoche UTC exacta. Cada partición registra
en el manifest: límites, conteo de filas por dataset/símbolo/intervalo,
primer/último `event_time` y `timestamp_sequence_sha256` (hash de
`event_time:record_id`, sin precios). Campos accesibles declarados:
`event_time`, `interval_start`, `interval_end`, `available_time`, `record_id`.

## Barrera técnica

`g5eval/partitions.py::PartitionGuard` falla cerrado (`PartitionLocked`) ante
cualquier acceso a `validation`/`test`, y `assert_within_allowed` rechaza toda
fila fuera de warmup∪development antes de exponerla. El loader
(`g5eval/dataio.py`) solo entrega filas dentro de las particiones permitidas y
únicamente tras verificación de byte hash + hash lógico + venue + cutoff.

## Access log append-only

Cada acceso (concedido o denegado) queda en un JSONL con hash encadenado
(`AccessLog`): timestamp, proceso, trial_id, dataset, partición, símbolo,
campos, rango temporal, propósito, resultado y hash del registro. La edición
de cualquier línea rompe la cadena (probado). Ubicación local-only:
`artifacts/g5/access/` (ignorada por Git).

## Evidencia de FAILED_CLOSED (pruebas)

- `GuardTests.test_locked_partition_fails_closed_and_is_logged` — intento de
  apertura de `validation` y `test` ⇒ `PartitionLocked` + registro
  `DENIED_FAILED_CLOSED` en el log.
- `GuardTests.test_event_outside_allowed_partitions_fails` — timestamps de la
  partición test rechazados.
- `GuardTests.test_access_log_chain_detects_tampering` — log inviolable.
- `RealSplitManifestTests.test_split_manifest_contains_no_prices` — el manifest
  versionado no contiene ningún campo de precio/volumen.
- `GateStatusGuardTests.test_g5_status_invariants` — `test_final_locked=true`.
