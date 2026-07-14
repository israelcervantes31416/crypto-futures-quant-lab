# Nota de lectura — `schmeling2023cryptocarry`

1. **Identidad.** Maik Schmeling, Andreas Schrimpf y Karamfil Todorov, *Crypto Carry*, BIS Working Paper 1087 (2023).
2. **Archivo/SHA-256.** `open_access/Schmeling_Schrimpf_Todorov_2023_Crypto_Carry_BIS_WP1087.pdf`; `232962B7A2452E4C80CE3337DEF74FBD3AE7BB12C5605B9A8E64E84A2EA6F162`.
3. **Procedencia.** PDF oficial público de BIS.
4. **Estado real.** `DIRECTED_READING`: cuerpo principal completo y apéndice online consultado de forma dirigida; no se declara artículo integral completo.
5. **Cobertura.** 26 pp. principales: datos, descomposición, límites de arbitraje, liquidaciones, ETF y conclusión.
6. **Pregunta.** ¿Por qué el basis/carry de futuros cripto con vencimiento es alto y qué riesgo compensa?
7. **Hipótesis.** Segmentación y restricciones de balance/margen sostienen carry positivo y vinculan su compresión a liquidaciones.
8. **Definiciones.** Carry = basis anualizado entre futuro de vencimiento y spot; convenience yield puede ser negativa.
9. **Notación.** `F_t=S_t exp((r_t+u_t-y_t)(T-t))`, con tasa, costo de tenencia y convenience yield.
10. **Ecuaciones importantes.** Descomposición cost-of-carry y regresiones predictivas de liquidación/DiD de ETF.
11. **Unidades/timing.** Carry anualizado; futuros de madurez constante 1 y 3 meses; predicción mensual.
12. **Supuestos.** Construcción constant-maturity, comparabilidad entre venues, medidas de liquidación y supuestos de tendencias del diseño ETF.
13. **Datos.** BTC/ETH spot, futuros y opciones, marzo 2019–julio 2024; varios CEX y CME, más tasas/posiciones/Google Trends.
14. **Metodología.** Descomposición, análisis de margen/liquidación, regresiones y diferencias-en-diferencias alrededor de ETF.
15. **Resultados.** Carry medio cercano a 7% anual, con episodios mucho mayores; un incremento estandarizado de 10% predice cerca de 22% más liquidaciones de venta/OI al mes siguiente; el acceso ETF reduce basis. La medida de liquidación mezcla cierres forzados y voluntarios.
16. **Limitaciones.** Principalmente futuros con vencimiento, no pagos de funding de perpetuos; BTC/ETH; eventos/venues históricos; inferencia causal y medidas imperfectas; costos operativos incompletos.
17. **Riesgos de interpretación.** Llamarlo “funding carry”; extrapolar el promedio; omitir que con 10x el leg de futuros habría sido liquidado en más de la mitad de los meses bajo su ejercicio.
18. **Utilidad.** Tensión entre carry, capital inmovilizado y margin spirals; evidencia para stress, no una estrategia heredada.
19. **Qué NO demuestra.** No prueba rentabilidad neta de una estrategia de funding perpetuo ni alpha.
20. **Decisiones.** Informa O-06/O-14/O-16; no las resuelve.
21. **Módulos futuros.** `basis`, `risk`, `liquidation_stress`, `reporting`.
22. **Pruebas futuras.** Separar basis de vencimiento y funding de perpetuo; stress de margin call, doble capital y salida anticipada.
23. **Contradicciones.** Carry grande vs liquidación; convergencia a vencimiento vs anclaje por funding.
24. **Preguntas pendientes.** ¿Hay evidencia equivalente y realizable para el contrato perpetuo lineal ratificado?
25. **Próxima acción.** Corregir toda etiqueta documental que lo presente como evidencia directa de funding de perpetuos.
