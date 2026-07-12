# Politis y Romano (1994) - The Stationary Bootstrap

1. **Referencia verificada.** Dimitris N. Politis y Joseph P. Romano, “The Stationary Bootstrap”, *Journal of the American Statistical Association* 89(428), 1303-1313. DOI `10.1080/01621459.1994.10476870`.
2. **Problema.** Construir errores estándar e intervalos para estadísticas de observaciones estacionarias débilmente dependientes.
3. **Resultado teórico relevante.** El resumen del publisher confirma un remuestreo estacionario para regiones de confianza bajo dependencia débil.
4. **Formulación matemática.** [VERIFICAR] Longitudes de bloque aleatorias con distribución geométrica y media controlada por un parámetro de continuación; no se congelará una fórmula de implementación hasta leer el artículo.
5. **Supuestos.** Estacionariedad y condiciones de dependencia débil; deben verificarse contra el teorema original.
6. **Estimación.** Parámetro de longitud media de bloque pendiente; no usar “20 días” por defecto.
7. **Datos requeridos.** Serie de retornos netos, orden temporal preservado y longitud suficiente.
8. **Diagnósticos.** ACF, estabilidad por longitud de bloque, cobertura en procesos sintéticos y sensibilidad de colas/drawdown.
9. **Limitaciones.** No vuelve estacionaria una serie, no repara rupturas y la selección de longitud de bloque afecta cobertura.
10. **Riesgo de sobreajuste.** Elegir el bloque que produzca el intervalo deseado es una prueba adicional.
11. **Fallos OOS.** Rupturas, no estacionariedad o colas/regímenes no representados.
12. **Aplicación.** Intervalos para estadísticas de retornos; MaxDD requiere justificación adicional por ser funcional no suave.
13. **Módulo futuro.** `validation/stationary_bootstrap.py`.
14. **Pruebas para Codex.** Reproducibilidad por semilla, preservación marginal, distribución de longitudes, cobertura en AR(1) bajo varios `phi` y sensibilidad.
15. **Auditoría Claude Code.** Cotejar condiciones teóricas, parametrización y aplicabilidad de cada estadístico.
16. **Ratificación del usuario.** Regla de bloque, estadísticos cubiertos y nivel de confianza.
17. **Páginas exactas.** **PENDIENTES**: el publisher devolvió HTTP 403; se requiere el artículo completo de 11 páginas. [v1.1] Reintentado sin éxito: la página de Politis (UCSD) no enlaza este PDF y la de Romano (Stanford) no resuelve. Como apoyo de lectura se descargó la revisión abierta del propio Politis (2003), *Statistical Science* 18(2), 219–230 [@politis2003impact] — **no** sustituye al primario: ninguna fórmula de implementación se congela desde la revisión.
18. **Estado.** **PENDIENTE** de lectura legal; metadatos **VERIFICADOS** (recomprobados contra Crossref por Claude Code, 2026-07-11).
