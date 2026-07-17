# Limitaciones restantes

**Estado:** ACTIVE_CANONICAL
**Canónico para:** limitaciones honestas tras la subfase de evidencia
**Autoridad:** mandato USER de remediación de evidencia G5 (2026-07-16); frozen G2 y cierres G3/G4
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** señales, métricas económicas, P&L, clasificación de hipótesis ni reservas de trial

1. Capturas de announcements/FAQ: el GET directo devuelve HTTP 202 vacío (WAF),
   por lo que la evidencia probatoria es texto renderizado por navegador,
   hasheado y verificable en la URL, no bytes de servidor reproducibles.
2. La fecha del cambio taker 0.04 %→0.05 % no tiene announcement localizable;
   sin ella, ningún fill es verificable por intervalo y el fallback cubre el
   100 % del turnover (INCONCLUSO por construcción si se ejecutara v1).
3. El FAQ vigente etiqueta sus cifras como «hypothetical fee rates»; la Fee
   Rate Table oficial exige login (no capturable sin credenciales, prohibido).
4. tick_size/step_size/min_qty: sin historia oficial; queda prohibido presumir
   estabilidad. Cobertura conjunta de specs = 0 %.
5. El intervalo min_notional=5 USDT tiene extremos oficiales pero Binance
   advirtió por escrito que puede ajustar el umbral sin anuncio: certeza
   condicionada registrada en el claim.
6. bookTicker oficial nace 2023-05-16: aunque una v2 determine metodología L1,
   ≈86.5 % de development carecerá de L1 oficial.
7. Wayback/copias archivadas no se usaron como base de decisiones críticas.
