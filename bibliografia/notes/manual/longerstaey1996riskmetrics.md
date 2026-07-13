# Nota de lectura — `longerstaey1996riskmetrics`

1. **Identidad.** Jacques Longerstaey y Martin Spencer, *RiskMetrics—Technical Document*, 4.ª ed., J.P. Morgan/Reuters, 1996.
2. **Archivo/SHA-256.** `official_documents/Longerstaey_Spencer_1996_RiskMetrics_Technical_Document.pdf`; `9AE51E8F9BBFA99B95DE9AA7D52969C742B7C2DECE437FEA856176F8BF5193C7`.
3. **Procedencia.** Documento oficial público alojado por MSCI; copyright retenido.
4. **Estado real.** `DIRECTED_READING`: cap. 4 (distribución), cap. 5 §§5.2–5.3 (EWMA) y advertencias; no documento completo.
5. **Cobertura.** Retornos condicionales, colas, estimación EWMA, recursión, decay factor y tamaño efectivo.
6. **Pregunta.** ¿Cómo pronosticar varianza/covarianza con ponderación exponencial para VaR paramétrico?
7. **Hipótesis.** Observaciones recientes contienen más información sobre volatilidad condicional que observaciones remotas.
8. **Definiciones.** `λ` decay factor; EWMA de cuadrados/productos; distribución normal condicional como proxy.
9. **Notación.** `σ²_(t+1|t)` es la varianza a un paso dada información hasta `t`.
10. **Ecuaciones importantes.** `σ²_(t+1|t)=λσ²_(t|t-1)+(1-λ)r_t²`; covarianza análoga con producto de retornos.
11. **Unidades/timing.** Retornos diarios/mensuales en el documento; forecast a un paso; λ depende de frecuencia.
12. **Supuestos.** Media aproximadamente cero, historia suficientemente larga, covarianza válida y normalidad condicional para el VaR básico.
13. **Datos.** Ejemplos de FX/acciones/tasas de la década de 1990 y universo RiskMetrics.
14. **Metodología.** Ponderación geométrica, forma recursiva y elección conjunta de λ por error de forecast.
15. **Resultados.** El documento adopta λ=0.94 diario y 0.97 mensual en su universo; reconoce elección sensible y que λ alto es más estable, no necesariamente más preciso.
16. **Limitaciones.** La normal infrapondera extremos; parámetros/universo/frecuencia históricos; no cripto, funding ni liquidación.
17. **Riesgos de interpretación.** Congelar 0.94 para barras 4h o usar VaR gaussiano como límite de liquidación.
18. **Utilidad.** Estimador candidato simple/reproducible para señal o scaling, sujeto a comparación.
19. **Qué NO demuestra.** No valida λ, normalidad, target de volatilidad ni cobertura de cola para el MVP.
20. **Decisiones.** Informa O-11/O-16; λ sigue abierto.
21. **Módulos futuros.** `volatility_estimator`, `risk_scaler`, tests de unidades.
22. **Pruebas futuras.** Forecast loss OOS, varios λ, warm-up, missing bars, shocks y comparación con colas empíricas.
23. **Contradicciones.** C4: proxy gaussiano/EWMA vs saltos y colas cripto.
24. **Preguntas pendientes.** ¿Qué λ/window minimiza una pérdida preregistrada sin data snooping?
25. **Próxima acción.** No congelar parámetro antes de G2/G4 y protocolo de comparación.
