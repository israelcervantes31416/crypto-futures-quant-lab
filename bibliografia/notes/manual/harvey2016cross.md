# Nota de lectura — `harvey2016cross`

1. **Identidad.** Campbell R. Harvey, Yan Liu y Heqing Zhu, *… and the Cross-Section of Expected Returns*, RFS 29(1), 2016, 5–68.
2. **Archivo/SHA-256.** `open_access/Harvey_Liu_Zhu_2016_Cross_Section_Expected_Returns.pdf`; `15E407E31867DCD5BAE6CF843200A85D1409180E1340322554AB3FCF88FB13BF`.
3. **Procedencia.** Copia publicada alojada por autor/Universidad de Duke; copyright retenido.
4. **Estado real.** `DIRECTED_READING`: catálogo, secciones 3–5, multiplicidad y conclusión.
5. **Cobertura.** Conteo de factores, tests múltiples (Bonferroni/Holm/BHY), tests no observados y recomendación de umbral.
6. **Pregunta.** ¿Cuánto eleva la búsqueda masiva la tasa de falsos descubrimientos en factores publicados?
7. **Hipótesis.** El umbral t≈2 es demasiado bajo cuando se han probado cientos de factores.
8. **Definiciones.** Family-wise error, false discovery rate, factor publicado y test no observado.
9. **Notación.** p-values/t-stats de una familia de hipótesis; número efectivo de ensayos incierto.
10. **Ecuaciones importantes.** Ajustes Bonferroni/Holm y Benjamini–Hochberg–Yekutieli; el detalle operativo debe seguir el paper.
11. **Unidades/timing.** Estadísticos de factores cross-sectional; catálogo hasta la fecha del estudio.
12. **Supuestos.** Universo/correlación de tests y estimación de investigaciones no publicadas.
13. **Datos.** 316 factores publicados catalogados; literatura de retornos esperados principalmente de acciones.
14. **Metodología.** Recuento histórico, simulación/ajustes de múltiple testing y escenarios de tests ocultos.
15. **Resultados.** Recomienda como regla contextual un t mayor a 3 para un factor nuevo; incluso eso puede ser insuficiente si hubo más búsquedas ocultas.
16. **Limitaciones.** Dominio equity cross-section, dependencia y universo de tests inciertos; no trata 4h/perpetuos/costos.
17. **Riesgos de interpretación.** Convertir `t>3` en constante universal o usarlo después de seleccionar el mejor trial.
18. **Utilidad.** Cultura de descubrimiento, TrialRegistry y umbrales preregistrados.
19. **Qué NO demuestra.** No valida ningún predictor cripto ni sustituye DSR/PBO/evidencia prospectiva.
20. **Decisiones.** Informa O-11/O-13; no fija umbral.
21. **Módulos futuros.** `trial_registry`, `reporting`, control de multiplicidad.
22. **Pruebas futuras.** Registrar cada variante y reportar sensibilidad a N/dependencia; no filtrar retroactivamente.
23. **Contradicciones.** Resultados favorables individuales vs búsqueda no observada/publication bias.
24. **Preguntas pendientes.** ¿Cuál es el universo completo de trials del proyecto? Debe definirse ex ante.
25. **Próxima acción.** Incorporar la advertencia, no un cutoff automático, en la plantilla G2.
