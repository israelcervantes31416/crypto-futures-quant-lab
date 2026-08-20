---
id: preserved-capabilities-index
type: index
status: ACTIVE
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/engineering/PRESERVED_CAPABILITIES.md", "artifacts/legacy_final_export/RUNTIME_CONTRACTS.json", "docs/engineering/CANONICAL_BASELINES.md"]
related: ["01_KNOWLEDGE/20_wiki/RESEARCH_PIPELINE.md", "01_KNOWLEDGE/20_wiki/execution/EXECUTION_INDEX.md"]
tags: ["capabilities", "execution", "entrypoint"]
aliases: ["Preserved Capabilities", "Capacidades preservadas"]
---

# Índice de capacidades preservadas

Lo que el laboratorio sí produjo. Ninguna de estas capacidades demuestra alpha;
todas resuelven problemas operativos reales que un sistema autónomo debe resolver
igualmente.

La autoridad canónica es
[`PRESERVED_CAPABILITIES.md`](../../../docs/engineering/PRESERVED_CAPABILITIES.md);
sus contratos exactos están en
[`RUNTIME_CONTRACTS.json`](../../../artifacts/legacy_final_export/RUNTIME_CONTRACTS.json).

## Decisión e intención

- `IntentResolver`: resolución explícita de intención de trading.
- autoridad explícita de intents.
- señal ausente interpretada como `HOLD`, nunca como cierre implícito.
- `entry_targets` como contrato de entrada.

## Posición y ciclo de vida

- `PositionBook`.
- lifecycle de órdenes y posiciones.
- ejecución `reduceOnly`.
- aislamiento de posiciones.
- cierre exacto de exposición.

## Protección

- stops y protección de órdenes.
- reinstalación de stops tras reinicio.
- realizaciones parciales.

## Contabilidad y reconciliación

- accounting de fees.
- reconciliación de posiciones.
- reconciliación de ledgers.
- separación entre ledger técnico y estratégico.

## Durabilidad

- journal con semántica exactly-once.
- recuperación después de reinicios.
- colector público con locks, hashes y manifests (baseline B26).

## Regla de reutilización

Estas capacidades se conservan **como referencia**. No deben copiarse
automáticamente al núcleo científico del proyecto sucesor: su valor está en los
contratos y en los problemas que documentan, no en su código literal. El replay
económico legado explícitamente no se reutiliza.

Baseline técnica: B21.3.4, `CANONICAL_TECHNICAL_RUNTIME_BASELINE`, inactiva.

Ver también: [ejecución](../execution/EXECUTION_INDEX.md),
[contabilidad](../accounting/ACCOUNTING_INDEX.md),
[arquitectura](../architecture/SYSTEM_MAP.md) y
[pipeline de investigación](../RESEARCH_PIPELINE.md).
