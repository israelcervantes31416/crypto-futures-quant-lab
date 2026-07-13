# Nota de lectura — `artzner1999coherent`

1. **Identidad.** Philippe Artzner, Freddy Delbaen, Jean-Marc Eber y David Heath, *Coherent Measures of Risk*, Mathematical Finance 9(3), 1999, 203–228.
2. **Archivo/SHA-256.** `open_access/Artzner_et_al_1999_Coherent_Measures_Risk.pdf`; `C401BA97CE2FE7E779CCF279942B310F9ECF32D30842F44F447DE579B91B03A3`.
3. **Procedencia.** Preprint de autor alojado por ETH; acceso público.
4. **Estado real.** `DIRECTED_READING`: secciones 2–5 y conclusiones pertinentes.
5. **Cobertura.** Axiomas, conjuntos de aceptación, representación por escenarios, problemas del cuantil y tail conditional measures.
6. **Pregunta.** ¿Qué propiedades debe cumplir una medida de riesgo monetaria coherente?
7. **Hipótesis.** Es un marco axiomático, no una hipótesis empírica.
8. **Definiciones.** Coherencia = invariancia por traslación, subaditividad, homogeneidad positiva y monotonicidad.
9. **Notación.** `ρ(X)` capital/riesgo de una posición neta `X`; conjunto de posiciones aceptables.
10. **Ecuaciones importantes.** `ρ(X+αr)=ρ(X)-α`; `ρ(X+Y)≤ρ(X)+ρ(Y)`; `ρ(λX)=λρ(X)` para `λ≥0`; monotonicidad.
11. **Unidades/timing.** Marco estático de un período; convención de signo de riqueza neta.
12. **Supuestos.** Espacio/escenarios definidos; condiciones técnicas de representación; posiciones comparables.
13. **Datos.** Ninguno; teoría.
14. **Metodología.** Axiomas, dualidad con escenarios y contraejemplos.
15. **Resultados.** VaR por cuantil no es subaditivo en general; medidas basadas en peores escenarios/colas pueden satisfacer coherencia bajo condiciones.
16. **Limitaciones.** No elige estimador, horizonte, nivel de confianza, límite de riesgo ni trata dinámica de liquidación.
17. **Riesgos de interpretación.** Confundir una propiedad axiomática con precisión estadística o prescripción operacional.
18. **Utilidad.** Justifica diversificación/subaditividad y separa medida de límite.
19. **Qué NO demuestra.** No demuestra que ES estimado con pocos datos capture colas cripto ni fija umbrales.
20. **Decisiones.** Informa O-11/O-16; no las resuelve.
21. **Módulos futuros.** `risk_metrics`, `risk_limits`, pruebas de propiedades.
22. **Pruebas futuras.** Monotonicidad, cash invariance, subaditividad en fixtures; sensibilidad de ES y error de estimación.
23. **Contradicciones.** Coherencia teórica vs inestabilidad empírica de colas y liquidación discreta.
24. **Preguntas pendientes.** ¿Qué medida/estimador y muestra admite el contrato 4h?
25. **Próxima acción.** Usar axiomas como tests conceptuales, no congelar límites.
