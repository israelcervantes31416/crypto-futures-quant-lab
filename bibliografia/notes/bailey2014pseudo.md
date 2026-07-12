# Bailey et al. (2014) - Pseudo-Mathematics and Financial Charlatanism

1. **Referencia verificada.** David H. Bailey, Jonathan M. Borwein, Marcos López de Prado y Qiji Jim Zhu, *Notices of the AMS* 61(5), 458-471. DOI `10.1090/noti1105`.
2. **Problema.** Mostrar por qué probar suficientes configuraciones produce un backtest atractivo aun bajo una nula sin habilidad.
3. **Resultado teórico.** El número de trials y la longitud del backtest están ligados; MinBTL es una condición necesaria, no suficiente, y el número de trials debe revelarse.
4. **Formulación matemática.** El artículo deriva el máximo Sharpe esperado bajo trials normales independientes y una cota de Minimum Backtest Length; la fórmula exacta está en pp. 461-462 (ecuaciones 3-6).
5. **Supuestos.** Ejemplos IID normales/ergódicos e independencia de trials para la aproximación básica; se discuten efectos de memoria y compensación por separado.
6. **Estimación.** Registrar `N`, longitud, frecuencia y Sharpe; estimar trials efectivos cuando configuraciones estén correlacionadas.
7. **Datos requeridos.** Historial completo de experimentos y resultados negativos, no solo el modelo publicado.
8. **Diagnósticos.** MinBTL, gap IS-OOS, sensibilidad al número de configuraciones y presencia de dependencia serial.
9. **Limitaciones.** MinBTL no certifica validez; el artículo es una advertencia y no un protocolo completo de backtesting.
10. **Riesgo de sobreajuste.** Incluye señal, ventanas, sizing, stops, costos y cualquier decisión adaptada después de mirar datos.
11. **Fallos OOS.** Sin memoria, selección puede regresar a desempeño nulo; con compensación/memoria puede quedar sistemáticamente peor.
12. **Aplicación.** Gobernanza: pre-especificación, registro de trials y publicación de negativos.
13. **Módulo futuro.** `research/trial_registry.py`, reportes y gates documentales.
14. **Pruebas para Codex.** Simulación nula que muestre crecimiento del máximo Sharpe con `N`; reporte que falle si falta el conteo de trials.
15. **Auditoría Claude Code.** Buscar grados de libertad ocultos, cambios manuales y exclusión de resultados.
16. **Ratificación del usuario.** Qué cuenta como trial independiente y cuándo se cierra el protocolo antes de evaluar.
17. **Páginas exactas.** pp. 458-460 (problema), 461-463 (MinBTL), 464-466 (degradación/compensación), 468-471 (ética y conclusiones).
18. **Estado.** **VERIFICADO** (auditoría v1.1 de Claude Code: eqs. 1–3 en p. 461, Proposición 1/eq. 4, eq. 5 y Teorema 2/MinBTL/eq. 6 en p. 462 cotejados contra el PDF oficial de AMS).

