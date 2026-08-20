# Política de datos locales y artefactos

**Estado:** ACTIVE_CANONICAL
**Canónico para:** qué se versiona, qué es local y cómo se restaura
**Autoridad:** realineación intradía 2026-07-17 + `.gitignore`
**Última revisión:** 2026-08-09
**Sustituye:** ninguno
**No contiene:** valores de secretos ni rutas de datos activas modificadas

## Categorías

| Categoría | Ejemplos | Git |
|---|---|---|
| Código versionado | `g3data/ g4sim/ g5eval/ g6eval/ tests/ bibliografia/*.py` | **SÍ** |
| Schemas / configs | `schemas/ configs/` | **SÍ** |
| Documentación canónica | `docs/**` (salvo PDFs no redistribuibles) | **SÍ** |
| Manifests / hashes | `*_STATUS.json`, `*.sha256`, split/errata | **SÍ** |
| Evidencia canónica sanitizada | `artifacts/g6/validation/{phase_a,closure,access_log}` | **SÍ** (preservada) |
| Datos de mercado | `data/**`, `*.parquet/*.feather/*.db` | **NO** (local) |
| Artefactos regenerables | `artifacts/g4/ artifacts/g5/ outputs/ results/ reports/generated/` | **NO** |
| Runtime económico | bundles bajo `**/results/`, `*.lock` | **NO** |
| Evidencia local | `evidence_local/ g3data outputs g5evidence outputs` | **NO** |
| Secretos | `.env* *.pem *.key *credential* *.token wallet*.json` | **NUNCA** |
| Entornos/caches | `.venv/ __pycache__/ .pytest_cache/ *.log` | **NO** |
| Respaldos legacy | `_baseline_* _pre_* _archive_*` | **NO** (retirados a copia externa 2026-07-17) |

## Reglas

- El código, tests, schemas, configs, documentación canónica y manifests que
  deben ser reproducibles **siempre** se versionan.
- Los datos de mercado point-in-time (G3) y los artefactos económicos
  regenerables permanecen **locales**; se reconstruyen desde el pipeline y se
  verifican por hash congelado (`G3_EXPECTED_ARTIFACTS`).
- Los secretos nunca se versionan ni se imprimen. Deny-by-default en
  `.gitignore`.
- La evidencia del intento G6 invalidado se conserva versionada como registro
  histórico (no es resultado científico válido; ver errata).

## Raíz externa canónica local

- Raíz global configurable: variable `TRADING_DATA_ROOT`; valor local actual
  `C:\Users\israe\Desktop\TradingData`.
- Contenedor legado indivisible (datos descargados, derivados y evidencia):
  `%TRADING_DATA_ROOT%\External\crypto-futures-quant-lab-data`.
- Datos mutables del antiguo `data/`:
  `%TRADING_DATA_ROOT%\External\crypto-futures-quant-lab-repository-local\data`.
- Artefactos locales G5:
  `%TRADING_DATA_ROOT%\External\crypto-futures-quant-lab-repository-local\artifacts\g5`.
- Evidencia local:
  `%TRADING_DATA_ROOT%\External\crypto-futures-quant-lab-repository-local\evidence_local`.
- No se montan junctions dentro del repo: `Path.resolve()` debe conservar los
  límites de confinamiento. Las tareas autorizadas deben recibir la raíz
  externa por configuración o argumento explícito; rutas ausentes fallan
  cerradas.
- La ruta histórica externa
  `C:\Users\israe\TradingData\crypto-futures-quant-lab-data` es una junction de
  compatibilidad hacia el contenedor legado. No se reescriben punteros ni
  evidencia congelada. `repository-local` no usa junction.
- El inventario mecánico está en
  `%TRADING_DATA_ROOT%\External\crypto-futures-quant-lab-repository-local\externalization_manifest.json`.
- Secretos reales, si aparecen, deben moverse sin lectura a
  `C:\Users\israe\TradingSecrets`; en el repo sólo se admite el ejemplo
  sanitizado rastreado.

## Restauración

- Datos G3: regenerar con el pipeline `g3data` y verificar byte-hash.
- Snapshot legacy 2026-07-17: retirado tras deduplicación; contenido local
  único en `C:\Users\israe\TradingData\archives\legacy_local_20260717` y
  manifest en
  `C:\Users\israe\TradingData\archives\legacy_local_20260717_manifest.json`.
- Estado del repo: tag `pre-intraday-realignment-20260717`.

Inventario operativo de la migración: [`../data/QUANT_LAB_DATA_INVENTORY.md`](../data/QUANT_LAB_DATA_INVENTORY.md).
