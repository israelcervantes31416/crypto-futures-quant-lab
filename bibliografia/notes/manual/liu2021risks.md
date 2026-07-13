# Nota de lectura — `liu2021risks`

1. **Identidad.** Yukun Liu y Aleh Tsyvinski, *Risks and Returns of Cryptocurrency*, RFS 34(6), 2021, 2689–2727; lectura de NBER WP 24877 (2018).
2. **Archivo/SHA-256.** `open_access/Liu_Tsyvinski_2018_Risks_Returns_Cryptocurrency_NBER_WP24877.pdf`; `C59EDE546D32C6C2D5215CF7600C6F8642406083FC37952B27D6EE5FA9F364F2`.
3. **Procedencia.** PDF oficial público de NBER; copyright de los autores/NBER, sin permiso de redistribución asumido.
4. **Estado real.** `DIRECTED_READING`: cuerpo, tablas centrales y conclusión; apéndice solo para comprobaciones puntuales.
5. **Cobertura.** WP pp. 1–39; datos, factores tradicionales, momentum/atención (especialmente pp. 20–23), robustez y conclusión.
6. **Pregunta.** ¿Qué exposiciones y predictores explican retornos de criptomonedas en la muestra histórica?
7. **Hipótesis estudiada.** Factores de activos tradicionales no explican bien cripto; momentum y atención específicos del mercado sí tienen poder predictivo in-sample.
8. **Definiciones.** Retorno spot diario/semanal; momentum temporal = retorno pasado del mismo activo; atención = búsquedas, Twitter y proxies afines.
9. **Notación.** Regresiones predictivas de retorno futuro a horizonte `k` sobre retorno o predictor observado en `t` y controles.
10. **Ecuaciones importantes.** Forma general `R_(t,t+k)=a+bX_t+e_(t+k)`; la inferencia reporta t convencional y bootstrap.
11. **Unidades/timing.** Retornos spot diarios y semanales; horizontes diarios 1–7 y semanales 1–4, entre otros; predictor disponible antes del retorno objetivo.
12. **Supuestos.** Calidad de CoinDesk y proxies de atención; estabilidad temporal; bootstrap adecuado a la dependencia; tradabilidad no modelada.
13. **Datos.** BTC 2011-01-01–2018-05-31; XRP desde 2013-08-04; ETH desde 2015-08-07; CoinDesk y fuentes de atención.
14. **Metodología.** Regresiones predictivas, ordenamientos por cuantiles y robusteces de submuestra/cortes fijados con período inicial.
15. **Resultados.** Momentum semanal BTC es positivo a 1–3 semanas con t bootstrap aproximadamente 2.17–2.73; la evidencia diaria se debilita al usar bootstrap (p. ej., horizonte 1 día: t convencional 2.96, bootstrap 1.22). XRP/ETH no reproducen uniformemente el patrón.
16. **Limitaciones.** Tres monedas, spot antiguo, muchos predictores/horizontes, sin fees, funding, shorting, liquidación, 4h ni evaluación prospectiva moderna.
17. **Riesgos de interpretación.** Confundir significancia in-sample con persistencia, ignorar multiplicidad, o trasladar spot semanal a perpetuos 4h.
18. **Utilidad.** Evidencia cripto-específica para definir una hipótesis de momentum que deba ser falsada y para exigir controles de atención/multiplicidad.
19. **Qué NO demuestra.** No demuestra alpha actual, rentabilidad neta ni validez en Binance/OKX, perpetuos, 4h o posiciones cortas.
20. **Decisiones.** Informa O-06/O-07; no resuelve ni ratifica ninguna O-xx.
21. **Módulos futuros.** `strategy_candidate`, `trial_registry`, `cost_model`, `reporting`.
22. **Pruebas futuras.** Réplica point-in-time 4h/daily, subperíodo reciente, funding/fees, control FLAT/LONG y corrección por todos los trials.
23. **Contradicciones.** Tensión C2 con evidencia secular de TSMOM y con posible degradación post-publicación; t convencional vs bootstrap cambia la lectura.
24. **Preguntas pendientes.** ¿Sobrevive el efecto en período posterior, universo ex ante y retorno neto de perpetuo?
25. **Próxima acción.** Usar solo al redactar alternativas de preinscripción G2; no fijar señal ni ventana todavía.
