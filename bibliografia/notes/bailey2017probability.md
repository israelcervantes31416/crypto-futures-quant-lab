# Bailey et al. (2017) - Probability of Backtest Overfitting

1. **Referencia verificada.** David H. Bailey, Jonathan M. Borwein, Marcos López de Prado y Qiji Jim Zhu, “The Probability of Backtest Overfitting”, *The Journal of Computational Finance* 20(4), 39-69. DOI `10.21314/JCF.2016.322`.
2. **Problema.** Estimar si el proceso que escoge la mejor configuración in-sample tiende a seleccionar configuraciones que quedan bajo la mediana out-of-sample.
3. **Resultado teórico.** CSCV construye pares IS/OOS simétricos y obtiene una distribución de rangos/logits; PBO es la masa de logits negativos.
4. **Formulación matemática.** Para cada combinación, escoger `n*` por desempeño IS; calcular rango relativo OOS `omega_c = rank_OOS(n*)/(N+1)` y `lambda_c = log(omega_c/(1-omega_c))`; `PBO = P(lambda_c < 0)`. Véanse definición 2.2 y algoritmo 2.3, pp. 10-13.
5. **Supuestos.** Matriz `M` de orden `T x N` con PnL sincronizado; métrica estimable en subsamples; partición en número par `S`; el dataset debe representar estados futuros relevantes.
6. **Estimación.** Dividir filas en `S` bloques; formar todas las combinaciones de `S/2`; cada combinación y su complemento son IS/OOS; agregar logits.
7. **Datos requeridos.** PnL neto de **todos** los trials razonables, misma frecuencia e índice; no solo los ganadores ni pasos intermedios de una búsqueda guiada.
8. **Diagnósticos.** Distribución completa de logits, degradación IS-OOS, probabilidad de pérdida, dominancia; sensibilidad a `S`, tamaño de bloque, autocorrelación y `N`.
9. **Limitaciones.** No verifica corrección del backtest, costos, datos point-in-time ni look-ahead; no ve rupturas fuera de la muestra; simetría puede ser inadecuada; autocorrelación fuerte puede quedar distorsionada.
10. **Riesgo de sobreajuste.** Ocultar o añadir trials artificialmente sesga PBO. Usar PBO como función objetivo invalida su rol de diagnóstico.
11. **Fallos OOS.** Un régimen no observado puede invalidar la selección; estrategias todas buenas y similares pueden producir PBO alto; PBO bajo no prueba edge económico.
12. **Aplicación.** Diagnóstico complementario una vez que exista un conjunto de trials defendible.
13. **Módulo futuro.** `validation/pbo.py` y registro inmutable de trials.
14. **Pruebas para Codex.** Reproducir algoritmo con `S=4`; invariancia determinista; complementos correctos; ranks/ties documentados; alerta por `N` bajo. El paper señala que para resolver `PBO < 0.1`, `N >> 10`; por ello `N=12` es marginal, no base para un gate fino.
15. **Auditoría Claude Code.** Verificar que IS significa selección entre configuraciones, no ventana de calibración del modelo; revisar sincronía, costos y completitud de columnas.
16. **Ratificación del usuario.** Métrica de ranking, `S`, tratamiento de ties, universo de trials y cualquier umbral. No conservar `PBO < 0.5` del borrador.
17. **Páginas exactas.** pp. 10-13 (definición/algoritmo), 20-22 (`S`, `N`, `T`), 23-25 (limitaciones y mal uso). [Aclaración v1.1] La paginación corresponde al manuscrito de autor descargado (versión revisada, feb. 2015), no a la maquetación de *Journal of Computational Finance* 20(4).
18. **Estado.** **VERIFICADO** (auditoría v1.1 de Claude Code: Definición 2.2 p. 10, Algoritmo 2.3 p. 11, ω̄_c = r̄ᶜ/(N+1), logit λ_c y la advertencia «para φ < 1/10 se requiere N ≫ 10» en p. 22 cotejados contra el PDF).

