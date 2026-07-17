# Nota de lectura — `dyhrberg2018investible`

1. **Identidad.** Anne Haubo Dyhrberg, Sean Foley y Jiri Svec, *How Investible Is Bitcoin?*, Economics Letters 171, 2018, 140–143.
2. **Archivo/SHA-256.** Sin binario versionado; DOI `10.1016/j.econlet.2018.07.032` verificado.
3. **Procedencia.** Artículo/editorial consultados el 2026-07-16.
4. **Estado real.** `DIRECTED_READING`: diseño y magnitudes de spread relevantes.
5. **Cobertura.** Trades/quotes, quoted/effective spread y límites para tamaños retail.
6. **Pregunta.** ¿Qué liquidez y costos de transacción mostraban mercados BTC intradía?
7. **Hipótesis.** La investibilidad depende de liquidez y costos observados.
8. **Definiciones.** Quoted spread y effective spread de dos lados.
9. **Notación.** Effective spread se interpreta como métrica round-trip/dos lados.
10. **Ecuaciones importantes.** D-34 divide por dos para obtener magnitud one-way comparable; no replica una ecuación del paper.
11. **Unidades/timing.** Basis points sobre quotes/trades intradía.
12. **Supuestos.** Tamaños retail y mercados observados son representativos solo de su muestra.
13. **Datos.** Bitcoin spot en tres exchanges estadounidenses; no ETH/perpetual/Binance USD-M.
14. **Metodología.** Microestructura empírica con trades y quotes.
15. **Resultados.** Quoted spread medio 0.54–7.80 bps; effective spread medio 5.60–22.51 bps.
16. **Limitaciones.** Periodo, venue, producto y símbolo no coinciden con G3.
17. **Riesgos de interpretación.** Presentar 3/6/12 como percentiles o reconstrucción histórica exacta.
18. **Utilidad.** Ancla conservadora pre-data para una escalera única de política.
19. **Qué NO demuestra.** No calibra shortfall de BTCUSDT/ETHUSDT perpetual ni desempeño.
20. **Decisiones.** Informa D-34; D-35 preserva valores y límites.
21. **Módulos futuros.** Config de costos v2.1 y `PortfolioLedger.execute`.
22. **Pruebas futuras.** 3<6<12 bps, side adverse, fee/funding separados.
23. **Contradicciones.** La transferencia spot→perpetual es limitada y explícitamente no exacta.
24. **Preguntas pendientes.** ¿Cambian magnitudes con L1/L2 histórico oficial y participación conocida?
25. **Próxima acción.** No recalibrar tras resultados; reabrir solo con ADR/version nueva.
