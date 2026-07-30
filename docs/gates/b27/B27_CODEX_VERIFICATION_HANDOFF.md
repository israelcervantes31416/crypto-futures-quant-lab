# B27 — handoff de verificación para Codex

**Estado:** ACTIVE_HANDOFF
**Canónico para:** qué debe reproducir, auditar y refutar Codex
**Autor del trabajo verificado:** Claude Code
**Verificador:** Codex
**Última revisión:** 2026-07-29

Claude Code se detiene aquí. Nada de lo siguiente ha sido verificado de forma
independiente y nada puede promoverse a canon antes de esa verificación.

## 1. Qué cambió

| Archivo | Cambio |
|---|---|
| `docs/missions/B27_PROSPECTIVE_QUARTER_HOUR_ORDER_FLOW_ALPHA_FOUNDATION.md` | misión incorporada al repositorio |
| `docs/gates/b27/B27_PROSPECTIVE_PREREGISTRATION_2026-07-29.json` | preregistración congelada, SHA-256 `89f72e2a807df1362254e399692ce2b8e25e99256c7641b2012b3a98df47545c` |
| `docs/gates/b27/B27_COLLECTOR_CAPABILITY_MATRIX_2026-07-29.{md,json}` | matriz vinculante del colector; JSON SHA-256 `5949df33ec7fd07bb097b6a108552507ff26c5eb32b254ade1f92e4e36f77bb8` |
| `docs/gates/b27/B27_DATA_CONTRACT.md`, `B27_EVENT_CONTRACT.md`, `B27_FEATURE_SCHEMA.md`, `B27_SHADOW_PROTOCOL.md` | contratos |
| `docs/gates/b27/B27_TEST_EVIDENCE_2026-07-29.md`, `B27_SECURITY_AND_SEALED_PARTITION_EVIDENCE_2026-07-29.md`, `B27_IMPLEMENTATION_REPORT_2026-07-29.md` | evidencia |
| `b27flow/` (7 módulos) | implementación nueva, sin red ni órdenes |
| `tests/test_b27_prospective_foundation.py` | 33 pruebas focales |
| `bibliografia/validate_research.py` | allowlist de los 8 archivos Python nuevos |
| `docs/NEXT_MISSION.md`, `docs/CURRENT_STATE.md`, `docs/DOCS_INDEX.md`, `docs/CANONICAL_DOCS.json`, `docs/consolidation/ACTIVE_CODE_SURFACE.json` | actualización canónica mínima |
| `01_KNOWLEDGE/INDEX.md`, `01_KNOWLEDGE/LOG.md`, `01_KNOWLEDGE/40_research/{RESEARCH_INDEX,B27_PROSPECTIVE_FOUNDATION}.md` | actualización mínima de Obsidian |

## 2. Qué NO cambió

- `b26engine/collector.py` y cualquier otro módulo de B26.
- El runtime B21.3.4.
- Toda la evidencia congelada B25/B26, con hashes reverificados.
- Los splits sellados VALIDATION/TEST/OOS.
- La partición prospectiva de confirmación B27, que nunca se abrió.
- La instancia única del colector, su lock y su configuración.

## 3. Hipótesis exacta

`B27-H1-QUARTER-HOUR-FLOW-PRESSURE`: el flujo agresivo firmado medido en los
300 s que terminan en un borde de cuarto de hora UTC contiene información
prospectiva sobre el retorno del mid en las cuatro horas siguientes, neto de
costos taker conservadores. Falsación declarada: net ≤ 0, IC indistinguible de
cero, o gates no cumplidos al final del desarrollo.

## 4. Parámetros congelados

Todos en la preregistración; los relevantes para reproducir decisiones:

- variantes θ ∈ {0.75, **1.0** (primaria `B27-V2`), 1.25};
- score `0.5·z(order_flow_imbalance) + 0.5·z(pressure_to_capacity)`;
- warmup 500 eventos por símbolo, z-score causal expandido;
- ventana 300 s, retardo de publicación 1 000 ms, horizonte 14 400 s;
- spread máximo 0.0005, cobertura mínima de trades 0.9, frescura 2 s libro / 900 s REST;
- costos: 5 bps por lado de fee, medio spread observado, 1 bp slippage, 0.5 bp impacto;
- notional 250 USDT, leverage 1×, sin fills maker;
- forced-flat en el segundo 86 340 del día UTC, sin overnight.

## 5. Datos de confirmación intactos

Intervalo sellado: **2026-08-28T04:00:00Z → 2026-09-25T04:00:00Z**.
`b27flow.contracts.ProspectiveWindows.assert_readable` lanza
`B27SealedPartitionError` para cualquier instante dentro de él y el lector lo
invoca en cada fila. No existe registro de unseal. Verificar con
`SealedPartitionTests` y buscando cualquier lectura que puentee el lector.

## 6. Comandos exactos para reproducir

```powershell
git log --oneline -3
python -m unittest tests.test_b27_prospective_foundation
python -m unittest tests.test_frozen_sources tests.test_canonical_docs
python .\bibliografia\validate_research.py --mode repo
python .\scripts\validate_knowledge.py
git diff --check
```

Reproducir la matriz de cobertura sobre el registro durable (read-only):

```powershell
python -c "import json,sys; sys.path.insert(0,'.'); from b27flow import coverage; from b27flow.reader import segment_paths; from pathlib import Path; root=Path(r'C:\Users\israe\TradingData\crypto-futures-quant-lab-data\track_b\b26_shadow'); s=segment_paths(root); print(json.dumps(coverage.capability_matrix(coverage.audit_segments(s[:3], rows_per_segment=50000), coverage.read_operational_logs(root))['missing_required_streams']))"
```

Verificar el hash de la preregistración:

```powershell
python -c "import hashlib,pathlib; print(hashlib.sha256(pathlib.Path('docs/gates/b27/B27_PROSPECTIVE_PREREGISTRATION_2026-07-29.json').read_bytes()).hexdigest())"
```

## 7. Qué intentar refutar

1. **Fuga temporal**: buscar cualquier ruta donde un dato con
   `exchange_time_ms > t0` alcance una feature, o donde el reloj de recepción
   decida pertenencia a la ventana.
2. **Timing de la preregistración**: confirmar por historial de Git que el freeze
   precede a cualquier cómputo de features u outcomes, y que no hay ningún número
   económico en este PR.
3. **El hallazgo del colector**: refutar o confirmar que `aggTrade`,
   `markPriceUpdate` y `forceOrder` faltan en el registro durable; ampliar la
   muestra a los 23 segmentos completos si hace falta, y diagnosticar la causa con
   una sonda pública si se autoriza.
4. **Determinismo**: recomputar features y decisiones desde las mismas fixtures y
   comparar bytes; barajar el orden de entrada.
5. **Cero órdenes / cero credenciales**: auditar imports, tokens y atributos.
6. **Sello de confirmación**: intentar leer el intervalo sellado por cualquier vía.
7. **Coherencia código-freeze**: comprobar que ningún umbral vive sólo en el código.

## 8. Limitaciones conocidas

- La colección prospectiva **no ha comenzado**; no hay ni un evento evaluado.
- `B27-BLOCK-1` (sin trades agregados) bloquea el mecanismo entero.
- `B27-BLOCK-2`: sin liquidaciones ni mark price en el registro.
- Sin medición de deriva de reloj.
- Muestra de cobertura: 5 de 23 segmentos, 120 000 filas por segmento.
- Sin integración con el runtime B21.3.4.

## 9. Afirmaciones que Claude no está autorizado a hacer

- Que exista alpha en los bordes de cuarto de hora.
- Que el mecanismo sea rentable, neto o bruto.
- Que la fundación sea suficiente para promover una estrategia.
- Que B26 pueda reutilizarse económicamente más allá de su colector y durabilidad.
- Que E1, H48 o el promedio estructural estén promovidos: no lo están.
- Que la puerta de cobertura pase: **falla** hoy.

## 10. Clasificación pedida a Codex

`PASS`, `PASS_WITH_RESERVATIONS` o `BLOCKED`, con evidencia. Sólo los hechos que
Codex confirme pueden promoverse a Obsidian y al estado canónico.
