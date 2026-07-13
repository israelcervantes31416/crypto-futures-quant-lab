# Nota de lectura — `kelly1956new`

1. **Identidad.** J. L. Kelly Jr., *A New Interpretation of Information Rate*, Bell System Technical Journal 35(4), 1956, 917–926.
2. **Archivo/SHA-256.** `open_access/Kelly_1956_New_Interpretation_Information_Rate.pdf`; `D422B93805694672F64A1DAACBC7396504D4718F55D115C45CD29AFBC5A477BB`.
3. **Procedencia.** Re-typesetting alojado por Princeton; declara reproducción autorizada; no es scan editorial.
4. **Estado real.** `COMPLETE_ARTICLE`.
5. **Cobertura.** Artículo completo, pp. 917–926.
6. **Pregunta.** ¿Cómo se relaciona la tasa de información de un canal con crecimiento logarítmico óptimo en apuestas repetidas?
7. **Hipótesis.** Con probabilidades/odds conocidos y repetición, maximizar crecimiento log conduce a una asignación ligada a la información.
8. **Definiciones.** `V_N` capital tras N apuestas; `G` crecimiento log asintótico; fracción apostada `ℓ`.
9. **Notación.** `G=lim_(N→∞)(1/N)log(V_N/V_0)`.
10. **Ecuaciones importantes.** Caso binario justo: `G=q log(1+ℓ)+p log(1-ℓ)`; óptimo `1+ℓ=2q`, `1-ℓ=2p`.
11. **Unidades/timing.** Crecimiento log por apuesta; reinversión repetida.
12. **Supuestos.** Símbolos/ruido independientes, probabilidades y odds estacionarios conocidos, apuestas repetibles, stake divisible y regla fija por señal.
13. **Datos.** Ejemplos analíticos; no datos financieros.
14. **Metodología.** Optimización del límite de log-riqueza y conexión con capacidad del canal.
15. **Resultados.** La regla maximiza crecimiento asintótico dentro de la clase de asignaciones fijas considerada.
16. **Limitaciones.** El propio cierre no prueba superioridad frente a estrategias dinámicas; no hay error de estimación, colas, drawdown, costos o liquidación.
17. **Riesgos de interpretación.** Tratar probabilidades estimadas como conocidas, usar Kelly pleno o confundir crecimiento asintótico con tolerancia humana al drawdown.
18. **Utilidad.** Cota teórica y análisis de sensibilidad al error; lenguaje para log-growth.
19. **Qué NO demuestra.** No prescribe sizing operativo ni leverage para el MVP.
20. **Decisiones.** Informa O-11/O-16; no las resuelve.
21. **Módulos futuros.** Simulación de sizing y error paramétrico, nunca default operativo.
22. **Pruebas futuras.** Fractional/capped Kelly solo como sensibilidad, con incertidumbre, colas, costs y probabilidad de liquidación.
23. **Contradicciones.** C3: óptimo con parámetros conocidos vs error de estimación/no estacionariedad cripto.
24. **Preguntas pendientes.** ¿Hay suficiente evidencia prospectiva para estimar edge? Hoy no.
25. **Próxima acción.** Mantener Kelly como cota teórica explícitamente no operativa.
