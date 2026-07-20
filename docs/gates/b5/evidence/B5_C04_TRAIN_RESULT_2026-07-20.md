# Resultado TRAIN B5-C04

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5-C04
**Autoridad:** acto USER 2026-07-20, config congelado y manifest local C04
**Última revisión:** 2026-07-20
**Sustituye:** evidencia PENDING del mismo incremento antes de la corrida
**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución

## Identidad y alcance

- candidato: `B5-C04-MR15-CUMVWAP20`; fingerprint `e751afd07a76a4369b879d9d410d2f00098cadb79d27c8be540579345bea6ab3`;
- execution commit: `ed890fb8a4b4791e96a62fac6ab2ddd3250388b2`;
- fuente: `b34_analytic_d2c50179e5ff5fcf61fa` (180d); split económico exclusivo `TRAIN` de 168 días;
- BTCUSDT discovery se ejecutó primero; ETHUSDT fue replicación `LOCKED_FROM_BTC`;
- C04 consumido `4/6`; VWAP_MEAN_REVERSION consumido `1/2`; cero retuning;
- H = 0.0020 exacto (round trip ADVERSE ETH = 2 × (0.0005 + 0.0005));
- máximo una entrada por símbolo/día; C01/C02/C03 intactos; VALIDATION/TEST sellados.

## Resultados por escenario

| Símbolo/escenario | Entradas | Días | Bruto | Fees | Slippage | Funding | Neto | Equity | MaxDD | Turnover |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT/BASE | 167 | 167 | 0.0297262869369821148676011934 | 0.167 | 0.0334 | 0.00001304 | -0.1600038255123226795143009872 | 0.8399961744876773204856990128 | 0.1830379021103134930480376398 | 334 |
| BTCUSDT/ADVERSE | 167 | 167 | 0.0297262869369821148676011934 | 0.167 | 0.1002 | 0.00001304 | -0.2143144114215600029581403202 | 0.7856855885784399970418596798 | 0.2247749064657390912124790624 | 334 |
| BTCUSDT/STRESS | 167 | 167 | 0.0297262869369821148676011934 | 0.167 | 0.2672 | 0.00001304 | -0.3352596231780958174940782025 | 0.6647403768219041825059217975 | 0.338907307213497706844305358 | 334 |
| ETHUSDT/BASE | 168 | 168 | 0.1471176258872141814141084348 | 0.168 | 0.0672 | -0.00035577 | -0.0892864397140480975944054413 | 0.9107135602859519024055945587 | 0.1556129186973584372447115914 | 336 |
| ETHUSDT/ADVERSE | 168 | 168 | 0.1471176258872141814141084348 | 0.168 | 0.168 | -0.00035577 | -0.1766518537779469436120113681 | 0.8233481462220530563879886319 | 0.1992841632010452606886419087 | 336 |
| ETHUSDT/STRESS | 168 | 168 | 0.1471176258872141814141084348 | 0.168 | 0.4032 | -0.00035577 | -0.3493666101611216385769559979 | 0.6506333898388783614230440021 | 0.3537200620073416636061764728 | 336 |

## Pantalla y controles

- pantalla predefinida BTC: **TRAIN_SCREEN_FAIL**; STRESS fue solo diagnóstico;
- actividad BTC: 167 entradas en 167 días UTC; turnover 334;
- holding BTC medio/máximo: 8.017964071856287425149700599/16 barras;
- holding ETH medio/máximo: 7.035714285714285714285714286/16 barras;
- reentradas bloqueadas BTC/ETH: 990/1021;
- overnight, infracciones técnicas y consumo OOS: 0;
- candidate manifest SHA-256: `d424e1b6c5b64dc66740bf5842f48060343a86fe71b9fc8b1ba21322639862df`.

Un PASS solo permite proponer un acto humano posterior para abrir VALIDATION de C04.
FAIL o actividad insuficiente mantienen C04 consumido; C05/C06 exigen actos separados.
B6, testnet, shadow, live, trading y dinero real siguen bloqueados.
