# Nota de lectura — `liu2022commonrisk`

1. **Identidad.** Yukun Liu, Aleh Tsyvinski y Xi Wu, *Common Risk Factors in Cryptocurrency*, Journal of Finance 77(2), 2022, 1133–1177; lectura del working paper Yale fechado 2019-04-15.
2. **Archivo/SHA-256.** `open_access/Liu_Tsyvinski_Wu_2019_Common_Risk_Factors_Cryptocurrency_Yale.pdf`; `3E5A8465395F800E6728EBA62ED6696B4FFB94E1BC2824E98213D6231BB913E7`.
3. **Procedencia.** PDF público en el dominio oficial de Yale; no se asume licencia de redistribución.
4. **Estado real.** `DIRECTED_READING`: cuerpo completo y apéndice tabular selectivo; no se leyó cada tabla del apéndice.
5. **Cobertura.** Datos, 25 factores, construcción CMKT/CSMB/CMOM, spanning, Fama–MacBeth, robustez de shorting y conclusión.
6. **Pregunta.** ¿Qué factores comunes explican la sección transversal de retornos cripto?
7. **Hipótesis.** Mercado, tamaño y momentum capturan covariación y spreads de estrategias en su muestra.
8. **Definiciones.** CMKT = exceso de mercado; CSMB = small minus big; CMOM = top minus bottom por momentum de tres semanas.
9. **Notación.** Portfolios value-weighted por quintiles; factores 30/40/30; regresiones de spanning y Fama–MacBeth.
10. **Ecuaciones importantes.** Modelo de tres factores `R_i,t=a_i+b_i CMKT_t+s_i CSMB_t+m_i CMOM_t+e_i,t`.
11. **Unidades/timing.** Retornos semanales, rebalance semanal; características calculadas con información previa.
12. **Supuestos.** CoinMarketCap representa el universo; filtros/winsorización son adecuados; portfolios son realizables; datos de monedas muertas son completos.
13. **Datos.** 1,707 monedas activas y desaparecidas, 2014–2018; filtros de precio, volumen y capitalización; capitalización mínima USD 1m; variables no-retorno winsorizadas 1/99 por semana.
14. **Metodología.** Ordenamientos univariados, factores 30/40/30, spanning de nueve estrategias y Fama–MacBeth.
15. **Resultados.** Spreads de momentum 1–4 semanas de aproximadamente 2.7%, 3.3%, 4.1% y 2.5% semanales; el horizonte de tres semanas fue elegido por el mayor spread. El modelo de tres factores abarca las estrategias estudiadas en esa muestra.
16. **Limitaciones.** Spot agregado y antiguo; iliquidez/listings; 25 candidatos; sin fees, funding, borrow, liquidación, venue point-in-time, 4h ni futuros.
17. **Riesgos de interpretación.** Selection bias del horizonte; asumir shorting factible. Al sustituir el short de monedas perdedoras por short BTC, varios retornos de momentum dejan de ser significativos; el efecto tampoco es significativo con observaciones Fama–MacBeth equal-weighted.
18. **Utilidad.** Benchmark de atribución y advertencia de que un retorno bruto puede ser exposición a mercado/tamaño/momentum.
19. **Qué NO demuestra.** No prueba alpha incremental, implementación short viable ni vigencia fuera de 2014–2018.
20. **Decisiones.** Informa O-10/O-11 y O-06/O-07; no las resuelve.
21. **Módulos futuros.** `benchmark`, `universe`, `reporting`, `trial_registry`.
22. **Pruebas futuras.** Factores reconstruidos point-in-time o benchmark declarado; ablar peso por capitalización, short viable, fees y funding.
23. **Contradicciones.** Resultado favorable vs multiplicidad/selección; spread académico vs restricción real de shorting.
24. **Preguntas pendientes.** ¿Existe cobertura histórica suficiente para un factor cripto actual sin sesgo de supervivencia?
25. **Próxima acción.** Tratarlo como vara de atribución propuesta en G2, no como factor congelado.
