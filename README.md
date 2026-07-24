# Sistema cuantitativo automatizado de futuros cripto

Proyecto personal orientado a desarrollar, validar y desplegar progresivamente
un sistema automatizado de trading intradía de futuros de criptomonedas, con
el objetivo de alcanzar rentabilidad neta sostenible y ajustada por riesgo.

El sistema busca realizar operaciones de minutos a pocas horas, cerrar
posiciones dentro del mismo día y evitar posiciones overnight por defecto.

La investigación reproducible, el backtesting causal, la gestión de costos,
la validación fuera de muestra y los controles operativos son medios para
evaluar y proteger la ventaja económica.

La rentabilidad no está garantizada y el sistema todavía no está autorizado
para operar en producción con dinero real.

## Propósito, misión y visión

- **Propósito:** identificar y explotar de forma disciplinada una ventaja
  económica real en futuros cripto intradía, protegiendo el capital.
- **Misión:** buscar rentabilidad neta mediante evidencia estadística,
  ejecución automatizada y control estricto del riesgo.
- **Visión:** una plataforma personal confiable de trading automatizado
  intradía, con track record verificable y escalamiento gradual y reversible.
- **Objetivo económico:** expectativa neta positiva después de comisiones,
  spread, slippage, funding y latencia, con drawdown y riesgo de ruina
  controlados. Carta completa: [PROJECT_CHARTER](docs/core/PROJECT_CHARTER.md).

## Estado actual

- **Track A — TSMOM 4h (G0–G6): PAUSADO.** Investigación histórica, benchmark
  e infraestructura reutilizable, conservada íntegra. G0–G4 cerrados;
  G5 cerrado **INCONCLUSIVE** (N=1 consumido); G6 con contrato v1.1 y semántica
  causal D-35 auditados, motor verificado sintéticamente, **sin resultado
  económico válido ni autorización**. Ver [Track A](docs/tracks/TRACK_A_TSMOM_STATUS.md)
  (registro de pausa en `docs/archive/TRACK_A_PAUSE_2026-07-17.md`).
- **Track B — Intradía automatizado: track principal (implementado hasta B13;
  B13A en desarrollo separado).**
  Datos públicos, backtester causal, paper local, realtime shadow y cinco
  campañas económicas ejecutadas. **B5 (6/6), B5.1 (3/3), B7 (3/3), B9 (17
  trials) y B10 (14 trials) cerraron `CLOSED_NO_PASS`**: ningún candidato
  superó su gate neto de costos; `profitable_strategy_demonstrated=false`.
  B8 cerró con Demo readonly PASS y canary exact-once
  `B8_DEMO_CANARY_CONSUMED_RECOVERED` (entrada FILLED, recuperación manual
  verificada, rerun prohibido). VALIDATION/TEST/OOS permanecen sellados; live,
  mainnet y dinero real bloqueados. Ver [Track B](docs/tracks/TRACK_B_INTRADAY_CHARTER.md)
  y el [roadmap B0–B11](docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md).
- **B11-A `B11_A_CLOSED_NO_EXECUTION_CASE` (2026-07-23)** — el reversal
  intradía cost-aware 2h–8h se ejecutó por mandato USER sólo sobre TRAIN del
  dataset B10: 9/18 trials y cierre anticipado por stop condition congelada;
  los 9 brutos negativos y el mejor candidato pierde −0.094 incluso sin costos.
  El IC del reversal decae de +0.029 (2h) a +0.005 (8h): no hay caso económico
  para investigar ejecución pasiva. **B11-B sigue `NOT_AUTHORIZED`.**
- Gates G0–G4 heredados: G1 CERRADO Y RATIFICADO; **G2_CLOSED_G3_AUTHORIZED**
  (G2 congelado v1.0); **G3 CERRADO** y autorizado en su día; G4 cerrado.

## Horizonte intradía y automatización

Operación de minutos a pocas horas, cierre en el mismo día, sin overnight por
defecto; LONG/SHORT/FLAT. No es HFT (no se compite por microsegundos). El bot
se diseña automatizado de extremo a extremo (señal → gestión → cierre); no hay
etapa obligatoria de trading discrecional manual. La supervisión humana es de
riesgo y autorización de gate, no decisión trade a trade.

## Ruta hacia producción

`backtest event-driven → validación fuera de muestra → testnet → shadow live →
capital real mínimo supervisado → producción autónoma limitada → escalamiento`
(B3–B10). Cada transición exige evidencia y acto humano; ningún PASS
metodológico equivale por sí mismo a rentabilidad.

## Estructura del repositorio

```text
docs/core/     propósito, estado, decisiones, charter, políticas, mapa
docs/tracks/   Track A (TSMOM 4h) y Track B (intradía)
docs/roadmap/  roadmap de automatización intradía B0–B10
docs/theory/   dominio, métodos, evidencia y mapa de reutilización intradía
docs/specs/    contratos de arquitectura, datos, backtest, costos, riesgo, tests
docs/gates/    superficies y estados de G2–G6 (Track A)
docs/archive/  historia no operativa (linaje, pausas, limpiezas)
g3data/ g4sim/ g5eval/ g6eval/   datos, motor causal, evaluación (reutilizables)
tests/         suites sintéticas
bibliografia/  notas, manifests, políticas y validadores
configs/ schemas/   configuración y contratos legibles por máquina
```

Mapa completo: [REPOSITORY_MAP](docs/core/REPOSITORY_MAP.md).

## Advertencia de riesgo

El trading de futuros cripto con apalancamiento puede producir pérdidas
totales. Este proyecto es experimental, personal y no constituye asesoría
financiera. El capital de necesidades familiares se mantiene separado del
capital experimental. No hay promesa de ingresos.

## Comandos básicos

```powershell
python .\bibliografia\validate_research.py --mode repo
python -m unittest discover -s tests
git diff --check
```

## Documentación principal

[CURRENT_STATE](docs/core/CURRENT_STATE.md) ·
[PROJECT_CHARTER](docs/core/PROJECT_CHARTER.md) ·
[DOCS_INDEX](docs/DOCS_INDEX.md) · [AGENTS](AGENTS.md) ·
[política de datos](docs/core/LOCAL_DATA_AND_ARTIFACT_POLICY.md).
`docs/archive/` conserva linaje y no es autoridad operativa.
