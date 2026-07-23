# Runbook — B10 shadow multi-activo (sólo con TRAIN PASS)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** operación del shadow paper local del candidato B10, si existe.
**Autoridad:** mandato USER B10 2026-07-23; contrato B10.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** autorización de Demo/mainnet/dinero real ni de VALIDATION/TEST.

## Precondición dura (HECHO)

El shadow económico B10 sólo puede ejecutarse si existe
`B10_TRAIN_PASS_SHADOW_ONLY` con candidato congelado (config, universo, señales,
pesos, costos, thresholds, seeds, hashes, portfolio constructor y candidate_id).
Con `B10_CLOSED_NO_PASS` **no se ejecuta ningún smoke económico**.

## Cadena (DECISIÓN)

```
public market data (fapi público, sin credenciales)
  → causal universe (mensual point-in-time)
  → features cross-sectional causales
  → ranks → portfolio target (beta-neutral, límites congelados)
  → risk → local paper execution → journal → checkpoint → reconciliation
```

Nunca conectar a Binance Demo. Nunca enviar órdenes a exchange. Smoke mínimo
60 minutos. Registrar: universo, ranks, señales, target weights, beta,
gross/net exposure, abstenciones, turnover, paper orders/fills, posiciones
paper, P&L paper, latencia, stale data, gaps y reconciliación.

## Obligatorio al cierre

`exchange_orders=0`; `authenticated_requests=0`; `real_money=false`;
`exchange_positions=0`; reconciliación final PASS. Artefactos bajo
`TradingData/track_b/b10/shadow/` (gitignored).

## Riesgo paper

Los límites congelados del contrato aplican sin excepción: gross ≤ 1.0,
|net| ≤ 0.05, leverage simulado 1, peso ≤ 0.15, 4+4/2+2, forced-flat diario,
sin overnight, sin martingale/averaging/pyramid/add-on.
