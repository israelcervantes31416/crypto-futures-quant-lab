# Bailey y López de Prado (2014) - Deflated Sharpe Ratio

1. **Referencia verificada.** David H. Bailey y Marcos López de Prado, “The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting, and Non-Normality”, *The Journal of Portfolio Management* 40(5), 94-107. DOI `10.3905/jpm.2014.40.5.094`; manuscrito de autor fechado 2014-07-31.
2. **Problema.** Un Sharpe seleccionado después de múltiples pruebas se infla aunque no exista habilidad; muestras cortas y retornos no normales añaden sesgo.
3. **Resultado teórico.** DSR es un PSR cuyo umbral nulo se eleva al máximo Sharpe esperado entre trials, incorporando multiplicidad y momentos de los retornos.
4. **Formulación matemática.** En el manuscrito, pp. 7-9, `SR0 = sqrt(V[SR_n]) * ((1-gamma) Phi^{-1}(1-1/N) + gamma Phi^{-1}(1-e^{-1}/N))` y `DSR = Phi(((SR-SR0)sqrt(T-1))/sqrt(1-gamma3*SR+((gamma4-1)/4)SR^2))`. `gamma` es Euler-Mascheroni; `gamma3` y `gamma4` son asimetría y curtosis, no exceso de curtosis.
5. **Supuestos.** Aproximación de máximo para `N >> 1` trials independientes con Sharpe aproximadamente normal dentro de una clase; estimación consistente de varianza entre trials y momentos de retornos.
6. **Estimación.** Requiere el Sharpe seleccionado, `T`, asimetría, curtosis, varianza entre Sharpe y número efectivo de trials independientes. Si hay dependencia, `N` debe ajustarse; el paper discute correlación/dimensión efectiva en pp. 14-15.
7. **Datos requeridos.** Serie completa de retornos de cada trial sincronizada, registro íntegro de trials y convención de Sharpe/risk-free explícita.
8. **Diagnósticos.** Sensibilidad a `N_eff`; diferencia entre kurtosis y exceso; frecuencia/anualización; correlación entre trials; estabilidad de `V[SR_n]`.
9. **Limitaciones.** No detecta look-ahead, costos falsos, errores de datos, ruptura estructural ni selección de mercado previa. La fórmula de máximo es asintótica y el propio paper documenta error para `N` pequeño.
10. **Riesgo de sobreajuste.** Subestimar `N` o excluir trials fallidos hace al DSR artificialmente favorable; usar DSR como objetivo de optimización crea una nueva capa de selección.
11. **Fallos OOS.** Cambios de régimen, costos, crowding o una hipótesis falsa pueden destruir desempeño aunque DSR sea alto.
12. **Aplicación.** Control de reporte y selección, nunca criterio único de aprobación.
13. **Módulo futuro.** `validation/dsr.py` y `research/trial_registry.py`.
14. **Pruebas para Codex.** Comparar con ejemplos del paper; validar dominio; separar `N=1` (PSR sin deflación) en vez de insertar `N=1` en cuantiles; monotonicidad frente a `N` y `V[SR_n]`; convenciones de curtosis.
15. **Auditoría Claude Code.** Cotejo símbolo por símbolo con pp. 7-9; revisión de anualización, independencia efectiva y procedencia del registro de trials.
16. **Ratificación del usuario.** Definición de trial, método de `N_eff`, nivel de decisión y uso de DSR como diagnóstico o gate.
17. **Páginas exactas.** Manuscrito pp. 7-9 (ecuaciones 1-2), 10-11 (implicaciones), 14-15 (trials dependientes).
18. **Estado.** **VERIFICADO** (auditoría v1.1 de Claude Code: ecuaciones 1–2 en pp. 7–8 del manuscrito cotejadas símbolo a símbolo, incluida la convención de curtosis no-exceso).

