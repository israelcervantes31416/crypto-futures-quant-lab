# López de Prado (2018) - Advances in Financial Machine Learning

1. **Referencia verificada.** Marcos López de Prado, *Advances in Financial Machine Learning*, Wiley, 2018. Hardcover ISBN `978-1-119-48208-6`; e-book ISBN `978-1-119-48210-9`.
2. **Problema.** Validación financiera con observaciones/etiquetas solapadas, peligros de backtesting y estadísticos de reporte.
3. **Resultado teórico relevante.** [VERIFICAR] La tabla de contenido oficial confirma los capítulos; la aplicabilidad a una regla no-ML debe justificarse, no asumirse.
4. **Formulación matemática.** Pendiente de caps. 7, 11, 12 y 14.
5. **Supuestos.** Purging/embargo dependen del intervalo informacional o de etiqueta; no equivalen automáticamente al lookback de una señal.
6. **Estimación.** Pendiente de la especificación de eventos, holdings y solapamiento.
7. **Datos requeridos.** Timestamps de decisión, disponibilidad y resultado; registro de folds y trials.
8. **Diagnósticos.** Solapamiento, leakage, multiplicidad, estabilidad por fold y reporte íntegro.
9. **Limitaciones.** Parte del material está orientado a ML/labeling y puede ser innecesario para reglas deterministas.
10. **Riesgo de sobreajuste.** Convertir purging/embargo/CPCV en ritual sin modelar el reloj real.
11. **Fallos OOS.** Regímenes no representados y decisiones humanas no registradas.
12. **Aplicación.** Diseño del protocolo, no implementación inmediata.
13. **Módulo futuro.** `validation/splits.py`, `research/trial_registry.py`.
14. **Pruebas para Codex.** Folds sin solapamiento informacional, invariancia ante perturbación futura y trazabilidad de índices excluidos.
15. **Auditoría Claude Code.** Verificar que purga/embargo corresponden al intervalo real, no a un porcentaje arbitrario.
16. **Ratificación del usuario.** Definición de evento, horizonte y regla de apertura del test reservado.
17. **Páginas exactas.** Pendientes; capítulos requeridos 7, 11, 12 y 14.
18. **Estado.** **PENDIENTE** de adquisición; metadatos y capítulos **VERIFICADOS**.
