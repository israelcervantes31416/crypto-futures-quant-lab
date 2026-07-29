# B13 — Selección del candidato forward (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** dictamen de selección del candidato único para forward shadow.
**Autoridad:** mandato USER 2026-07-23; registro `B13_DEVELOPMENT_REGISTRY.md`;
evidencia `evidence/B13_DEVELOPMENT_RUNS.jsonl` (10/12 slots consumidos, 2 sin usar).
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** afirmación de rentabilidad ni evidencia OOS.

## Candidato seleccionado (DECISIÓN)

**`B13-ENS-DAYMOM-VCB-V1`** — ensemble 50/50 de dos familias internas
independientes, ambas netas positivas sobre el histórico conocido:

1. **Continuación intradía tardía** (`DAY_TSMOM`, hora 16 UTC, z≥1.25,
   peso 0.125, ambos lados) — único efecto tri-muestra neto positivo del
   proyecto (B12→E14: TRAIN/VAL/TEST netos +0.526/+0.402/+0.064).
2. **Ruptura post-compresión de volatilidad** (`VOL_COMPRESSION_BREAKOUT`,
   rv24 < 0.6× media 30d, ambos lados, peso 0.125, horas 4–20 UTC) —
   8/8 folds brutos positivos en TRAIN, robusta a 0.5×/0.7×, ambas piernas
   positivas por separado (E09/E17–E21).

Cada sleeve se escala 0.5: peso efectivo por posición 0.0625, máximo 4
posiciones por lado por sleeve, gross total ≤ 1.0, una entrada por símbolo y
día por sleeve, cierre forzoso diario (cero overnight), abstención por defecto.

## Métricas sobre histórico conocido — `KNOWN_HISTORICAL_DEVELOPMENT` (HECHO)

Ventana canónica 568d [2025-01-01, 2026-07-23), motor B10/B12, TAKER only, 1×
(slot DEV-06, pnl sha256 `7f8302a9485515547d707051e888dfef…` verificado):

| Métrica | Valor |
|---|---|
| Bruto / Neto BASE / Neto ADVERSE | +0.3671 / +0.3244 / +0.3014 |
| Sharpe (neto BASE) | 2.07 |
| MaxDD (neto BASE) | 0.045 |
| Turnover / trades | 113 / 844 |
| Edge bruto por unidad de turnover | 32.5 bps (≈8× el costo por unidad) |
| Piernas L/S (bruto) | +0.209 / +0.158 |
| Bloques positivos (16) / meses (19) | 12/16 / 15/19 |
| Concentración máx. símbolo / mes | 0.128 / 0.163 |
| Símbolos con contribución positiva | 26 |
| Tramos TRAIN / VAL / TEST (neto BASE) | +0.1565 / +0.1420 / +0.0028 |
| Peor día / ES5 diario / racha perdedora | −1.49 % / −0.70 % / 6 días |
| Overnight / leakage | 0 / 0 |

## Robustez (HECHO)

- **DEV-07** sin el símbolo dominante (PIPPINUSDT): neto BASE +0.264,
  ADVERSE +0.243, Sharpe 1.81 — el edge no depende de un símbolo.
- **DEV-08** z 1.25→1.10: neto BASE +0.326, tres tramos positivos — sin cliff.
- **DEV-09** compresión 0.60→0.65: neto BASE +0.330, Sharpe 1.93; tramo TEST
  −0.018 (LIMITACIÓN: sensibilidad menor del sleeve VCB en el régimen
  reciente; magnitud pequeña).
- **DEV-10** costos ×1.5 en ambos escenarios: neto BASE +0.315, ADVERSE
  +0.281 — baja sensibilidad a costos.
- Paridad de motor verificada byte a byte contra la serie sellada de E14
  (netB +0.063604, 123 trades, `allclose=True`).

## Por qué este candidato y no otros (DECISIÓN)

- Frente a E14 exacto: E14 fue **rechazado** por el gate final (concentración
  0.358, SHORT muerta, 6 símbolos, Sharpe 0.702 en TEST). El ensemble ataca
  exactamente esos modos de fallo **en la construcción**: concentración por
  símbolo ≤0.125 estructural, dos drivers independientes, ambas piernas
  positivas, DD 3× menor.
- Frente a momentum-solo diversificado (DEV-02): el ensemble domina en DD
  (0.045 vs 0.078), amplitud (26 vs 24 símbolos) y estabilidad; el sleeve VCB
  aporta pierna SHORT cuando la continuación muere (TEST).
- Frente a variante z1.0 (DEV-05): inferior en Sharpe (1.67), ADVERSE y
  concentración (0.174). Se mantiene z≥1.25 con robustez demostrada a 1.10.
- 50/50 es el prior sin ajuste; cualquier ponderación distinta sería tuning
  retrospectivo hacia el régimen reciente.

## Limitaciones (LIMITACIÓN)

- Todo lo anterior es desarrollo sobre datos conocidos; **no existe OOS
  histórico**. La única prueba válida es forward shadow desde el freeze.
- El tramo TEST del ensemble es apenas positivo (+0.0028): el régimen
  reciente es el más difícil para ambas familias; el PBO 0.429 de la búsqueda
  B12 original sólo está mitigado, no eliminado.
- Los costos son modelados (spread por ADV + impacto); la ejecución real
  puede diferir — el gate forward exige comparación offline/realtime.
- `profitable_strategy_demonstrated=false` se mantiene.

## Erratum de ventanas (HECHO)

DEV-01..05 corrieron con fronteras desplazadas −4 días (tomadas de la prosa
del closeout E14, no del config sellado). Quedan selladas tal cual y el
erratum está registrado en el JSONL; DEV-06+ usa las fronteras canónicas del
config sellado (VAL [2025-12-08, 2026-04-01), TEST [2026-04-01, 2026-07-23)).
Las conclusiones cualitativas no cambian; los números canónicos del candidato
son los de DEV-06.
