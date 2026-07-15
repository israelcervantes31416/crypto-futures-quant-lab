# Reporte de lineage y almacenamiento G3

**Estado:** ACTIVE_CANONICAL
**Canónico para:** conciliación raw↔manifest↔normalized y presupuesto de almacenamiento
**Autoridad:** corrida `g3run-2026-07-15-376ec39840` y sus manifests locales
**Última revisión:** 2026-07-15
**No contiene:** series de precios ni datos de mercado redistribuibles

- **run_id:** `g3run-2026-07-15-376ec39840`  
- **data_cutoff_utc:** `2026-07-15T16:00:00.000Z` (1784131200000 ms)  
- **venue activo:** binance_usdm (fallback okx_swap: solo evidencia de mapping)  
- **config_hash:** `9569571c079a717ef5dc9ac4a9b7f1e6078d836e1a523374bd8ba44d84a293eb`  
- **git_head al iniciar:** `61e4c635ab814793be2bb0057ba670cca654f0af`  
- **logical_summary_hash:** ver `status --run g3run-2026-07-15-376ec39840`


- raw snapshots verificados: **344**
- artefactos normalizados conciliados: **12**
- errores de conciliación: **0** → ok=True
- bytes raw locales: **5,130,023** (~5.1 MB)
- bytes normalized locales: **33,482,057** (~33.5 MB)
- presupuesto preflight (cota superior): ~12.5 MB + 5 MB muestra L1 → dentro de presupuesto.

Los datos son local-only (ignorados por Git); la reproducción usa las URLs
oficiales de cada `snapshot_manifest.json` y verifica `source_byte_hash`.
