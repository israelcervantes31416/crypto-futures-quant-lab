# Nota de lectura — `hull2015options`

1. **Identidad.** John C. Hull, *Options, Futures, and Other Derivatives*, 9.ª ed., Pearson, 2015.
2. **Archivo/SHA-256.** `user_provided/accepted_p1/Hull_2015_OptionsFuturesOtherDerivatives_9ed.pdf`; `7FECA358324F69BFDC5DCB18F8A2299E05311964E5C38EA45637BE5DD5370445`.
3. **Procedencia.** Ejemplar local del usuario; página legal verificada, pero procedencia legal del archivo aún no confirmada. Nunca redistribuir ni versionar.
4. **Estado real.** `DIRECTED_READING`; no libro ni capítulos completos.
5. **Cobertura.** Índice/prefacio; cap. 1 (introducción/resumen); cap. 2 §2.4 y resumen; cap. 3 basis/hedging/stack-and-roll y resumen; cap. 5 §§5.4–5.14 y resumen.
6. **Pregunta.** ¿Qué mecánica y relaciones de valuación de futuros tradicionales sirven como contexto?
7. **Hipótesis.** No formula una hipótesis del MVP; expone no arbitraje y reducción de riesgo de contratos con vencimiento.
8. **Definiciones.** Initial/maintenance/variation margin, daily settlement, basis, hedge ratio, cost of carry, convenience yield.
9. **Notación.** `S_0`, `F_0`, tasa `r`, vencimiento `T`, yield/carry según el caso.
10. **Ecuaciones importantes.** Para activo de inversión sin ingresos `F_0=S_0 e^(rT)`; extensiones por ingreso/yield y cost of carry.
11. **Unidades/timing.** Tasas y tiempo coherentes con capitalización; settlement diario y convergencia a vencimiento.
12. **Supuestos.** No arbitraje, acceso a borrowing/lending/short, fricciones según modelo y contrato tradicional con expiry.
13. **Datos.** Texto teórico y ejemplos; no dataset cripto.
14. **Metodología.** Argumentos de cash-and-carry, mecánica de margen y cobertura por basis.
15. **Resultados.** Clarifica convergencia, margen y relación spot-futuro bajo supuestos; stack-and-roll introduce basis/roll risk.
16. **Limitaciones.** No cubre funding de perpetuos, mark/index cripto, tiers, liquidación parcial, insurance fund ni ADL.
17. **Riesgos de interpretación.** Transferir expiry, delivery, convergence o roll a un perpetuo; equiparar margin call clásico con liquidación automática del CEX.
18. **Utilidad.** Formación conceptual y terminología; no autoridad de implementación del MVP.
19. **Qué NO demuestra.** No demuestra pricing, ejecución ni rentabilidad de perpetuos cripto.
20. **Decisiones.** Contexto de D-20; no altera D-20/D-22.
21. **Módulos futuros.** `market_due_diligence`, documentación conceptual y pruebas de unidades.
22. **Pruebas futuras.** Ninguna fórmula operativa directa; golden datasets deben provenir del venue y literatura de perpetuos.
23. **Contradicciones.** Futuro tradicional con vencimiento/roll vs perpetuo con funding continuo (C5).
24. **Preguntas pendientes.** Confirmar procedencia legal del ejemplar; decidir si se adquiere una copia verificable.
25. **Próxima acción.** Mantener sus afirmaciones fuera del canon hasta confirmación de procedencia; conservar la referencia bibliográfica.
