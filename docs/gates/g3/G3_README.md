# G3 — Fundación y adquisición controlada de datos

**Estado:** ACTIVE_CANONICAL
**Canónico para:** superficie documental del gate G3 (índice, reproducción, readiness y criterios de cierre)
**Autoridad:** autorización humana `../g2/authorizations/G3_AUTHORIZATION_2026-07-15.md`; contratos de `docs/specs/`
**Sustituye:** ninguno (superficie nueva del gate)
**Última revisión:** 2026-07-15
**No contiene:** señales, backtests, P&L, resultados de estrategia ni autorización de G4

## Índice de la superficie G3

| Documento | Contenido |
|---|---|
| `G3_ACQUISITION_CONTRACT.md` | fuentes oficiales, corte reproducible, layout local-only, política Git, limitaciones |
| `G3_FIXTURES_CATALOG.md` | 35 casos sintéticos exigidos y su cobertura de prueba |
| `G3_STATUS.json` | estado del gate legible por máquina (invariantes de seguridad incluidos) |
| `reports/G3_ACQUISITION_REPORT.md` | inventario real adquirido: datasets, rangos, filas, hashes |
| `reports/G3_COVERAGE_QUALITY_REPORT.md` | cobertura, gaps clasificados, calidad y schedule de funding observado |
| `reports/G3_LINEAGE_STORAGE_REPORT.md` | conciliación raw↔normalized y almacenamiento |
| Código | `g3data/` (paquete), `configs/g3/` (config sin secretos), `tests/test_g3_*.py` |

## Procedimiento de reproducción

```powershell
# 1. Inventario y verificación previa (sin red)
python -m g3data.cli inventory
python -m g3data.cli preflight

# 2. Suite offline completa (sin red, obligatoria en verde)
python -m unittest discover -s tests -v

# 3. Smoke de red opt-in (2 requests públicas read-only)
python -m g3data.cli netsmoke --yes

# 4. Adquisición completa autorizada (muestra plan y exige --yes)
python -m g3data.cli fetch-all --cutoff <ISO-UTC-del-run-original> --yes

# 5. Verificación posterior
python -m g3data.cli verify        # hashes de todos los snapshots raw
python -m g3data.cli lineage       # conciliación raw<->normalized
python -m g3data.cli reproduce --run <run_id>   # reproduce por manifest
python -m g3data.cli status --run <run_id>
```

Mismo `--cutoff` ⇒ mismo conjunto lógico (`logical_summary_hash` idéntico), salvo
revisión del venue, que produce snapshot nuevo versionado y diff explicable.

## Checklist de readiness (estado en `G3_STATUS.json`)

- [x] Adapters Binance USD-M y OKX implementados y separados (una corrida, un venue).
- [x] Suite offline completa en verde; pruebas de red opt-in y acotadas.
- [x] Fixtures sintéticos y golden datasets completos (catálogo 35/35).
- [x] Raw snapshots inmutables con hash verificado; manifests conciliados.
- [x] Normalización determinista, idempotente y con estabilidad de prefijo.
- [x] Adquisición principal completada hasta `data_cutoff_utc` (ver reportes) o bloqueo real documentado.
- [x] Cobertura y gaps clasificados; funding sin interpolación; specs sin retroactividad.
- [x] Datos reales fuera de Git; cero secretos; cero endpoints privados.
- [x] Frozen G2 intacto (hash verificado al inicio y al final).
- [x] Sin señales, sin backtests, sin P&L, sin métricas de estrategia.

## Criterios de cierre de G3 (para la auditoría final independiente)

1. Todos los puntos del checklist verificables desde el repo + corrida local reproducible.
2. `python .\bibliografia\hash_preregistration.py verify docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.sha256` = PASS.
3. `python -m unittest discover -s tests` = OK; ambos modos de `validate_research.py` aceptables.
4. Reportes de `reports/` consistentes con los manifests locales (`reproduce` PASS).
5. Cierre administrativo y transición a G4 requieren auditoría externa (Codex) y acto humano; **este gate no los autoriza**.
