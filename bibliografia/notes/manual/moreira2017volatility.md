# Nota de lectura — `moreira2017volatility`

1. **Identidad.** Alan Moreira y Tyler Muir, *Volatility-Managed Portfolios*, Journal of Finance 72(4), 2017, 1611–1644.
2. **Archivo/SHA-256.** `open_access/Moreira_Muir_2017_Volatility_Managed_Portfolios.pdf`; `6C93EFCA2D8B7342F8221EE714D02C7D1A79F74678ED3E6C0341B11E661AF00A`.
3. **Procedencia.** Manuscrito de workshop alojado por Yale; copyright editorial retenido.
4. **Estado real.** `DIRECTED_READING`: construcción, teoría, costos, robustez y conclusión.
5. **Cobertura.** Secciones centrales y tablas de pesos/costos; no cada apéndice.
6. **Pregunta.** ¿Escalar exposición inversamente a varianza rezagada mejora el trade-off retorno-riesgo?
7. **Hipótesis.** Si la volatilidad varía más que los retornos esperados, reducir riesgo en alta volatilidad puede elevar Sharpe/utilidad.
8. **Definiciones.** Portfolio gestionado `f^σ`; varianza realizada mensual de retornos diarios previos; constante `c` normaliza volatilidad incondicional.
9. **Notación.** `f^σ_(t+1)=c/σ̂_t²(f) · f_(t+1)`; regresión `f^σ=α+βf+e`.
10. **Ecuaciones importantes.** Escalado inverso a varianza y alpha de spanning; teoría relaciona alpha con covarianza entre retorno esperado/varianza y varianza.
11. **Unidades/timing.** Pesos mensuales usando varianza del mes previo; retornos mensuales.
12. **Supuestos.** Varianza estimada disponible sin leakage; apalancamiento y trading realizables; costos aproximables.
13. **Datos.** Factores y portfolios estadounidenses, muestras largas (principalmente 1926–2015 según serie).
14. **Metodología.** Portfolios escalados, spanning, utilidad, real-time y sensibilidades con caps/costos.
15. **Resultados.** Reporta mejoras para varias series; pesos pueden ser altos (percentiles aproximados 75=1.6, 90=2.6, 99=6.4) y se estudian caps 1/1.5.
16. **Limitaciones.** Activos/frecuencia ajenos a cripto; costos estilizados; apalancamiento, colas y liquidación no equivalentes.
17. **Riesgos de interpretación.** Fijar target/ventana desde el paper o ignorar contraevidencia OOS de Cederburg et al.
18. **Utilidad.** Candidato de sizing sujeto a hard caps y ablación, no señal.
19. **Qué NO demuestra.** No prueba mejora robusta ni implementable en perpetuos 4h.
20. **Decisiones.** Informa O-11/O-16; no fija objetivo ni leverage.
21. **Módulos futuros.** `risk_scaler`, `ablation`, `cost_model`.
22. **Pruebas futuras.** Con/sin escalado, lag estricto, caps, turnover, funding y liquidación; reproducir también Cederburg.
23. **Contradicciones.** C1: resultado favorable vs degradación/implementabilidad OOS crítica.
24. **Preguntas pendientes.** ¿La relación retorno-volatilidad existe en perpetuos 4h después de costos?
25. **Próxima acción.** Mantener como variante preregistrada solo si el usuario la autoriza en G2.
