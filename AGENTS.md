# AGENTS.md — entrada operativa

## Objetivo

Laboratorio reproducible de investigación cuantitativa sobre futuros cripto en Python. El éxito es metodológico: evidencia trazable, simulación honesta, riesgo controlado y resultados positivos, negativos o inconclusos reproducibles. Nunca afirmar alpha ni rentabilidad.

## Estado de gates

| Gate | Estado |
|---|---|
| G0 | CERRADO |
| G1 | CERRADO Y RATIFICADO — D-20/D-21/D-22 |
| G2 | `G2_CLOSED_G3_AUTHORIZED`; CERRADO, RATIFICADO Y CONGELADO en v1.0 |
| G3 | `G3_CLOSED_G4_BLOCKED`; CERRADO tras auditoría final y acto USER |
| G4 | `G4_CLOSED_G5_BLOCKED`; CERRADO tras implementación sintética, auditoría final y acto USER |
| G5 | `G5_V2_FROZEN_INDEPENDENT_AUDIT_FAILED_N1_INTACT_G6_BLOCKED`; v2.0 frozen falló auditoría independiente; N=1 intacto, trial/G6 bloqueados |
| G6–G8 | BLOQUEADOS o pendientes según roadmap; G6 no autorizado |
| G9/G10 | BLOQUEADOS; requieren mandato humano nuevo |

Fuente única del estado: `docs/core/CURRENT_STATE.md` y los estados JSON de `docs/gates/g2/`, `docs/gates/g3/`, `docs/gates/g4/` y `docs/gates/g5/`.

## Invariantes ratificados

- D-15: derivados/futuros cripto; LONG/SHORT/FLAT.
- D-20: perpetuo lineal USDT-margined, isolated margin conceptual.
- D-21: Binance condicionado a verificación México; fallback automático OKX; datos oficiales gratuitos primarios.
- D-22: 4h primaria, daily control; 1h/15m/5m/scalping fuera del MVP.
- D-23…D-30: TSMOM 90/30, BTCUSDT+ETHUSDT point-in-time, benchmarks/control, objetivo/bootstrap/clasificación, 60/20/20/test bloqueado, un trial y costos point-in-time ratificados.
- D-31…D-33: capital simulado/unidades, límites y margen, drawdown y máquina de fallos/rearme G4.
- D-17: jurisdicción México. D-18: ≤1,000 MXN/mes, libros aparte. D-19: ~40 h/sem y producción condicionada.
- D-20…D-30 MUST NOT cambiar sin ADR humano nuevo; el validador protege D-20/D-21/D-22 contra `g1-ratified`.

## Prohibiciones

MUST NOT: dinero real; live trading; endpoints/adapters de órdenes; testnet antes de G7; credenciales/secretos; datos reales como input económico mientras falten auditoría independiente y autorización separada del trial; TSMOM/`r90`, señales/resultados de mercado; reservar o consumir N=1; optimización/modelos entrenados; abrir validation o test final/G6; resolver O-xx sin acto USER; alterar D-23…D-34; modificar o reemplazar los frozen/manifests G2 v1/v2; presentar fee/shortfall/specs como reconstrucción histórica exacta; autorizar gates sin acto humano; versionar binarios privados; tocar `_*/`; force-push o merge automático.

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
| G2/v2 | `docs/gates/g2/` + `docs/gates/g2/candidates/v2/` |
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

La auditoría independiente v2.0 cerró FAIL con BLOCKER científicos y técnicos. No integrar PR6/7/8, crear pretrial freeze, reservar N=1 ni ejecutar trial. Cualquier continuación exige versión de protocolo nueva gobernada por USER, freeze nuevo y auditoría independiente nueva; no abrir validation/test/G6.
