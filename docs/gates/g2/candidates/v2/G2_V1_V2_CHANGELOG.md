# Changelog G2 v1→v2 ratificada/frozen

**Estado:** ACTIVE_FROZEN_CHANGE_RECORD
**Canónico para:** diferencias científicas y mecánicas exactas entre v1 y v2
**Autoridad:** actos USER de transición y ratificación 2026-07-16; D-34
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** autorización de trial ni resultados

| Área | v1 frozen | v2 candidata | Tipo |
|---|---|---|---|
| Fee | point-in-time + fallback máximo documentado | taker fija 0.0005 por lado | cambio autorizado |
| Shortfall | calibración development incompletamente determinada | valores fijos pre-data 0.0003/0.0006/0.0012 ratificados por D-34 | cambio ratificado |
| Specs históricas | obligatorias por fill; ausencia invalida | no requeridas en perfil research continuo | cambio autorizado |
| Quantity/notional | filtros y rounding venue point-in-time | Decimal continuo, sin rounding histórico | cambio autorizado |
| Venue exactness | pretendida pero no ejecutable por evidencia | explícitamente research-grade/no venue-exact | aclaración material |
| Specs exactas | G5 | diferidas a G7 testnet | frontera autorizada |

Permanecen idénticos: instrumento, venues separados, universo, 4h/daily,
TSMOM, r90, sigma30, banda, LONG/SHORT/FLAT, inverse-vol, 1× equity, 10,000
USDT, benchmark sin banda, split 60/20/20, objetivo 30d, bootstrap,
clasificación trivalente, funding G3, causalidad, riesgo, ledger, un único trial
y final test bloqueado. No se cambia ningún parámetro de estrategia.
