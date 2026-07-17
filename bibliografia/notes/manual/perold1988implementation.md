# Nota de lectura — `perold1988implementation`

1. **Identidad.** André F. Perold, *The Implementation Shortfall: Paper versus Reality*, Journal of Portfolio Management 14(3), 1988, 4–9.
2. **Archivo/SHA-256.** Sin binario versionado; DOI `10.3905/jpm.1988.409150` verificado.
3. **Procedencia.** Editorial/DOI consultados el 2026-07-16.
4. **Estado real.** `PARTIAL`: definición y marco paper-versus-reality.
5. **Cobertura.** Concepto central; no se declara lectura exhaustiva de tablas/apéndices.
6. **Pregunta.** ¿Cómo medir la diferencia entre una decisión de cartera y su implementación real?
7. **Hipótesis.** Los costos de implementación separan el resultado de papel del ejecutado.
8. **Definiciones.** Implementation shortfall como distancia entre referencia de decisión y ejecución.
9. **Notación.** No se importa notación operativa propia del artículo.
10. **Ecuaciones importantes.** Ninguna magnitud se adopta directamente en v2.1.
11. **Unidades/timing.** La referencia precede causalmente al fill; unidades dependen del activo.
12. **Supuestos.** Referencia y ejecución son observables y comparables.
13. **Datos.** No se usa su muestra para calibrar cripto.
14. **Metodología.** Comparación paper-versus-reality.
15. **Resultados.** No se atribuyen resultados cuantitativos en este proyecto.
16. **Limitaciones.** No es cripto, perpetual, Binance ni el periodo G3.
17. **Riesgos de interpretación.** Convertir el marco en bps universales o sumar dos veces sus componentes.
18. **Utilidad.** Define la frontera reference→fill de D-34/D-35.
19. **Qué NO demuestra.** No fija 3/6/12 bps ni prueba liquidez/rentabilidad.
20. **Decisiones.** Informa D-34; D-35 conserva sus límites.
21. **Módulos futuros.** `g5eval/v2_1/portfolio.py`, result cost decomposition.
22. **Pruebas futuras.** Fee/shortfall disjuntos, buy/sell y no-double-count.
23. **Contradicciones.** Ninguna; magnitudes provienen de otra ancla con transferencia limitada.
24. **Preguntas pendientes.** ¿Qué distribución tendría el shortfall con L1/L2 point-in-time completo?
25. **Próxima acción.** Mantener como marco, no como calibración ni claim de venue.
