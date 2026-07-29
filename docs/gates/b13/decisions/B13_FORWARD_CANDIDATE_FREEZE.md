# B13 — Freeze del candidato forward (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** freeze inmutable del candidato `B13-ENS-DAYMOM-VCB-V1`,
análisis de exposición y gate forward precongelado.
**Autoridad:** mandato USER 2026-07-23; selección
[`B13_CANDIDATE_SELECTION_2026-07-23.md`](B13_CANDIDATE_SELECTION_2026-07-23.md).
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** resultados forward ni autorización de órdenes.

## Clasificación: `FORWARD_CANDIDATE_FROZEN`

Config congelado: [`configs/track_b/b13_forward_candidate_v1.0.json`](../../../../configs/track_b/b13_forward_candidate_v1.0.json).
El SHA-256 del config y el commit exacto quedan sellados en el marker de
inicio de shadow (`evidence/B13_FORWARD_SHADOW_START.jsonl`), que el bot
escribe de forma append-only antes del primer evento del período forward.

Después del freeze y durante todo el período de evaluación forward:

- no se ajustan parámetros ni señales;
- no se eliminan períodos negativos ni se seleccionan horarios
  retrospectivamente;
- no se reinicia el contador por un mal comienzo;
- la regla de universo está congelada (la lista se recomputa
  determinísticamente el día 1 de cada mes UTC y se journalea);
- cualquier cambio exige cerrar el período como `FORWARD_SHADOW_FAIL` o
  `FORWARD_SHADOW_INVALID_TECHNICAL` y un freeze nuevo.

## Identidad del candidato

Ensemble 50/50, exposición 1×, TAKER only, cero overnight:

- **DAYMOM**: `DAY_TSMOM` hora 16 UTC, z≥1.25, peso 0.125, ambos lados,
  máx. 4/lado, tenencia hasta el cierre diario.
- **VCB**: `VOL_COMPRESSION_BREAKOUT` rv24 < 0.6×media 30d, ruptura del rango
  trailing 24h desplazado, horas 4–20 UTC, peso 0.125, ambos lados, máx.
  4/lado, tenencia hasta el cierre diario.
- Peso efectivo por posición 0.0625; peso máximo por símbolo 0.125; gross ≤ 1.

Métricas de desarrollo (conocidas, no OOS): neto BASE +0.324 / ADVERSE +0.301
sobre 568 d, Sharpe 2.07, MaxDD 0.045, 26 símbolos positivos, concentración
0.128, tramos TRAIN/VAL/TEST +0.157/+0.142/+0.003 (slot DEV-06).

## Análisis de exposición (Fase 8) — simulación, no promesa

Sobre la serie diaria conocida del candidato a 1× (568 días, media +5.1
bps/d, σ 45.7 bps/d, peor día −1.49 %, ES5 −0.70 %, racha perdedora máx. 6 d):

| Exposición | Log-growth anual | MaxDD diario histórico |
|---|---|---|
| 0.5× | 0.091 | 0.016 |
| 1.0× | 0.181 | 0.032 |
| 2.0× | 0.354 | 0.064 |
| 3.0× | 0.520 | 0.095 |
| 5.0× | 0.832 | 0.155 |

- El Kelly no restringido (~media/varianza ≈ 24×) **se descarta**: supone que
  la distribución conocida es la verdadera. El TEST de E14 demostró que el
  edge decae entre regímenes (68→22 bps/u).
- Recomendación conservadora (haircut severo ≈ 1/10 Kelly, techo por error de
  modelo y régimen adverso): **exposición máxima recomendada 2×; el shadow
  corre obligatoriamente a 1×** y registra retorno sin apalancamiento, sizing
  recomendado y sensibilidad hipotética.
- Binance Demo, si se autoriza tras el gate, comenzaría con la **exposición
  mínima compatible con los filtros del exchange** (MIN_NOTIONAL), nunca con
  la exposición que maximice el backtest.

## Gate forward precongelado (Fase 10)

Definido en `shadow_gate` del config congelado; resumen: ≥28 días naturales y
≥60 decisiones de entrada evaluadas y ≥30 trades simulados; neto BASE y
ADVERSE > 0; MaxDD ≤ 0.08; edge bruto > 10 bps/u; ≥50 % de semanas netas
positivas y ninguna semana < −4 %; concentración por símbolo ≤ 0.35; paridad
de señal offline/realtime ≥ 99.5 %; cero gaps sin recuperar, duplicados
aplicados u overnight; drill de recovery exitoso; reconciliación diaria;
disponibilidad de barras ≥ 97 %; cero errores críticos sin manejar. **El gate
no depende solo de la duración y no se debilita durante el shadow.**

Clasificaciones posibles: `FORWARD_SHADOW_RUNNING`, `FORWARD_SHADOW_PASS`,
`FORWARD_SHADOW_FAIL`, `FORWARD_SHADOW_INVALID_TECHNICAL`. Un PASS habilita
únicamente **solicitar** autorización Demo mediante acto USER; no envía
órdenes.

## Notas operativas (HECHO)

- **Cold start intradía:** una corrida nueva que arranca a mitad del día UTC
  adopta el libro teórico del día en su primera decisión (entra tarde a
  posiciones cuya barra de entrada ya pasó). Es determinista y queda
  journalado; el primer día parcial no es representativo y el gate de ≥28
  días lo diluye. Un reinicio con checkpoint NO sufre esto: el catch-up
  procesa por REST los slots perdidos con los mismos targets (continuidad
  causal exacta).
- **Interrupciones:** el período forward NO se reinicia. `start` con el
  checkpoint presente reanuda la misma corrida (marker exact-once); klines
  cerradas son historia inmutable, por lo que el catch-up reproduce
  exactamente lo que la corrida ininterrumpida habría contabilizado.
- **Comandos:** ver [`b13bot/README.md`](../../../../b13bot/README.md).
