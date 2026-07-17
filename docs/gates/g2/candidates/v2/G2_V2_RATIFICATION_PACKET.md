# Paquete de ratificación humana de v2

**Estado:** READY_FOR_HUMAN_REVIEW
**Canónico para:** decisión humana pendiente sobre shortfall v2
**Autoridad:** candidata v2 y acto USER de transición
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** una ratificación emitida ni autorización de trial

**Disposición 2026-07-16:** la pregunta fue respondida afirmativamente por el
USER sin resultados observados. La autoridad vigente es
`../../ratifications/G2_V2_RATIFICATION_2026-07-16.md`; este paquete conserva
la deliberación pre-ratificación y no autoriza el trial.

## Propuesta principal

Ratificar implementation shortfall one-way fijo, idéntico para BTCUSDT y
ETHUSDT: base `0.0003` (3 bps), adverse `0.0006` (6 bps), stress `0.0012`
(12 bps). Fee 0.0005 y funding G3 son componentes separados. El perfil usa
cantidades continuas y no afirma venue-exactness.

## Consecuencias conocidas

- Fricción explícita one-way fee+shortfall: 8/11/17 bps antes de funding.
- Aproximación round-trip simétrica: 16/22/34 bps, sin funding y antes de
  interacción de precios entre legs.
- Stress rebasa ligeramente el extremo one-way (11.255 bps) derivado del rango
  de effective spread de la literatura base.
- No hay ajuste por símbolo, régimen, participación o turnover; se acepta como
  modelo fijo de investigación para órdenes taker pequeñas respecto al mercado.

## Alternativas solo deliberativas — no ejecutables

1. 2/5/10 bps: descartada como principal porque stress queda por debajo del
   extremo one-way de la evidencia académica usada.
2. 5/10/20 bps: más conservadora, pero duplica la zona alta sin evidencia
   comparable específica de BTC/ETH perpetual y aumenta riesgo de sobrecosteo.

No existen estas alternativas en config, CLI ni pruebas económicas; no son un
grid.

## Pregunta exacta

**¿Ratifica el USER, sin haber observado resultados v2, el conjunto de
implementation shortfall one-way base `0.0003` (3 bps), adverse `0.0006`
(6 bps) y stress `0.0012` (12 bps), idéntico para BTCUSDT y ETHUSDT y separado
de la fee `0.0005` y del funding G3, como único conjunto de
`research_continuous_v2`; y autoriza preparar —sin ejecutar ni reservar el
selection trial— el freeze v2 para una auditoría independiente posterior?**

Una respuesta afirmativa futura debe materializarse según
`schemas/g5/g5_v2_ratification.schema.json`. No debe editarse este paquete para
simular el acto.
