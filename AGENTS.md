# AGENTS.md — entrada operativa

## Objetivo

Laboratorio reproducible de investigación cuantitativa sobre futuros cripto en Python. El éxito es metodológico: evidencia trazable, simulación honesta, riesgo controlado y resultados positivos, negativos o inconclusos reproducibles. Nunca afirmar alpha ni rentabilidad.

## Estado de gates

| Gate | Estado |
|---|---|
| G0 | CERRADO |
| G1 | CERRADO Y RATIFICADO — D-20/D-21/D-22 |
| G2 | `G2_RATIFIED_PENDING_FREEZE`; D-23…D-30 ratificadas, sin freeze |
| G3 | BLOQUEADO; freeze de G2 no lo autoriza |
| G4–G8 | pendientes |
| G9/G10 | BLOQUEADOS; requieren mandato humano nuevo |

Fuente única del estado: `docs/core/CURRENT_STATE.md` y `docs/gates/g2/G2_PREREGISTRATION_STATUS.json`.

## Invariantes ratificados

- D-15: derivados/futuros cripto; LONG/SHORT/FLAT.
- D-20: perpetuo lineal USDT-margined, isolated margin conceptual.
- D-21: Binance condicionado a verificación México; fallback automático OKX; datos oficiales gratuitos primarios.
- D-22: 4h primaria, daily control; 1h/15m/5m/scalping fuera del MVP.
- D-23…D-30: TSMOM 90/30, BTCUSDT+ETHUSDT point-in-time, benchmarks/control, objetivo/bootstrap/clasificación, 60/20/20/test bloqueado, un trial y costos point-in-time ratificados.
- D-17: jurisdicción México. D-18: ≤1,000 MXN/mes, libros aparte. D-19: ~40 h/sem y producción condicionada.
- D-20…D-30 MUST NOT cambiar sin ADR humano nuevo; el validador protege D-20/D-21/D-22 contra `g1-ratified`.

## Prohibiciones

MUST NOT: dinero real; live trading; endpoints/adapters de órdenes; testnet antes de G7; credenciales/secretos; datos de mercado antes de G3 autorizado; backtests antes de G4; resultados antes de G5; optimización/modelos entrenados; resolver O-xx abiertas; alterar D-23…D-30; crear frozen/manifest G2; autorizar gates; inventar fees/límites; versionar binarios privados; tocar `_*/`; force-push o merge automático.

## Mapa mínimo

- `README.md`: mapa humano; `docs/DOCS_INDEX.md`: router completo.
- `docs/core/`: charter, estado, ADR, abiertas y roadmap.
- `docs/theory/`: dominio, métodos y evidencia.
- `docs/specs/`: contratos implementables y pruebas.
- `docs/gates/g2/`: readiness, paquete, plantilla y estado.
- `docs/references/`: bibliografía y ledger; notas/manifests viven en `bibliografia/`.
- `docs/workflows/`: protocolos reutilizables.
- `docs/archive/`: historia no operativa. **No leer salvo solicitud explícita o investigación de linaje.**

## Routing

| Tipo de tarea | Leer |
|---|---|
| Estado/gate | `docs/core/CURRENT_STATE.md` + `docs/core/OPEN_DECISIONS.md` |
| Datos | `docs/specs/DATA_CONTRACT.md` + `docs/theory/DOMAIN_MODEL.md` |
| Backtester | `docs/specs/BACKTEST_CONTRACT.md` + `docs/specs/COST_AND_FUNDING_MODEL.md` + `docs/specs/TEST_STRATEGY.md` |
| Riesgo | `docs/specs/RISK_POLICY.md` |
| Arquitectura | `docs/specs/SYSTEM_ARCHITECTURE.md` |
| Estadística | `docs/theory/RESEARCH_METHODS.md` + `docs/theory/EVIDENCE_MAP.md` |
| G2 | `docs/gates/g2/` |
| Bibliografía | `docs/references/BIBLIOGRAPHY.md` + `docs/references/READING_LEDGER.md` |

Para cambios científicos/especificaciones, usar `quant-research-change`. Antes de commit, usar `pre-commit-audit`.

## Validación

```powershell
python -m py_compile .\bibliografia\hash_preregistration.py
python -m py_compile .\bibliografia\validate_research.py
python -m unittest discover -s tests -v
python .\bibliografia\validate_research.py --mode repo
python .\bibliografia\validate_research.py --mode local-full
git diff --check
```

Repo debe dar PASS; local-full puede dar PASS WITH WARNINGS solo por procedencia Hull conocida. Failures nunca se degradan a warnings.

## Git

Trabajar en rama de tarea; nunca directo en `main`. Commits pequeños, PR con merge normal, sin rebase/force-push. No staged PDFs/imágenes/DOCX privados; solo los dos PDF históricos permitidos bajo `docs/archive/source_material/`. El entorno puede no autenticar push: intentar una vez y entregar comando manual.

## Definición de terminado

Canon/manifest/enlaces actualizados; requisito enlazado a decisión/evidencia/prueba; tests y ambos validadores aceptables; diff sin whitespace; gates intactos; cero secretos/endpoints/binarios privados; árbol limpio; limitaciones reportadas.

## Siguiente acción autorizada

Revisar la copia candidata y solicitar un acto humano separado de freeze. No generar hash, congelar ni implementar G3 sin esa autoridad. Tras el freeze, G3 seguirá bloqueado hasta otra autorización humana separada.
