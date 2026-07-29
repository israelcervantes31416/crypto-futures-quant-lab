# Baselines canónicas

## `CANONICAL_TECHNICAL_RUNTIME_BASELINE`

B21.3.4, commit `ba79b8b8dc43254f81bae61b9edee792eb18a88c`.
Preserva single-writer, identidad de proceso, journal durable, checkpoint,
recovery, scheduler, reconciliación y servicio. Es capacidad técnica inactiva:
no autoriza Demo, estrategia ni órdenes.

Recuperación: `archive/claude-b21-3-4-resilience`.

## `CANONICAL_STATISTICAL_RESEARCH_BASELINE`

B25, commit `d642cb2cffa6dcb1145f1a86255febac7cab083b`.
Preserva folds purgados, replay causal, costos, modelos probabilísticos,
calibración, CSCV/PBO, DSR, reality check, bootstrap, sentinels y auditoría.
Su veredicto sigue `B25_TRAIN_NO_PASS`; no demuestra rentabilidad.

Recuperación: `archive/claude-b25-statistical-engine`.

## `DATA_COLLECTOR_AND_DURABILITY_BASELINE`

B26 collector/durable, commit `4b9be7d1556bf236e490477e476ed9d5e9ef3a2d`.
Preserva recolección pública, allowlist GET, WebSocket de mercado, lock de
instancia, segmentos gzip rotativos, flush/fsync, rename atómico, SHA-256,
manifest, quality snapshots, gaps, resync y conservación de parciales.

Recuperación: `archive/b26-data-collector-durability`.

## Históricos preservados

B22 queda como tooling histórico; B24 como investigación multiyear `NO_PASS`.
B26 económico no reemplaza B25 y sus componentes rechazados no forman una
baseline. Ver [`REJECTED_ECONOMIC_COMPONENTS.md`](REJECTED_ECONOMIC_COMPONENTS.md).
