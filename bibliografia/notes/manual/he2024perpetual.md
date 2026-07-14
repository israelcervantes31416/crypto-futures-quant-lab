# Nota de lectura — `he2024perpetual`

1. **Identidad.** Songrun He, Asaf Manela, Omri Ross y Victor von Wachter, *Fundamentals of Perpetual Futures*, arXiv:2212.06888 v6 (2024).
2. **Archivo/SHA-256.** `open_access/He_Manela_Ross_vonWachter_2024_Fundamentals_Perpetual_Futures_arxiv.pdf`; `678E233E60FE430AE8DD6ED3B0B2681D8F61736E5894847B1EDBFD01124BE1A6`.
3. **Procedencia.** arXiv oficial, acceso público.
4. **Estado real.** `DIRECTED_READING`: secciones 2–6 y apéndices pertinentes; no lectura integral de cada derivación/tablas.
5. **Cobertura.** Mecánica, pricing no-arbitrage, costos, datos, validación y estrategia de arbitraje del paper.
6. **Pregunta.** ¿Cómo puede valorarse un perpetuo y cómo lo ancla el funding al spot?
7. **Hipótesis.** Un mecanismo de funding proporcional al desvío produce una relación de no arbitraje y una banda con costos.
8. **Definiciones.** `S_t` spot; `F_t` perpetuo; `κ` intensidad continua de funding; `r` tasa cash; `r'` beneficio/costo de tenencia del subyacente.
9. **Notación.** Funding continuo aproximado `κ(F_t-S_t)dt`; vencimiento aleatorio como dispositivo teórico.
10. **Ecuaciones importantes.** Bajo supuestos: `F_t = κ/[κ-(r-r')] S_t`; con costo round-trip `C`, el desvío absoluto respecto del valor teórico queda acotado por `C`.
11. **Unidades/timing.** Aproximación continua; datos empíricos horarios y funding real cada 8h.
12. **Supuestos.** Tasas constantes, `κ>r`, desvío acotado/no bubble, salida aleatoria, acceso a spot/perp y costos representativos.
13. **Datos.** BTC, ETH, BNB, DOGE y ADA; Binance spot/perp horario, circa 2020–2024-03-11; tasas Aave y funding 8h.
14. **Metodología.** Proposiciones de no arbitraje, banda con fricción y estrategia empírica motivada por el modelo.
15. **Resultados.** El funding puede anclar el perpetuo y las fricciones amplían la banda; el paper reporta desempeño histórico favorable de arbitrajes bajo sus supuestos.
16. **Limitaciones.** Funding continuo simplificado; maker fills/fees institucionales; muestra/venue; borrow, transfer, margen, contrapartida, liquidación y riesgo operativo incompletos.
17. **Riesgos de interpretación.** Adoptar como default maker sin L2, confundir banda teórica con arbitraje libre o el desempeño del paper con alpha.
18. **Utilidad.** Fundamento académico del funding como flujo de primer orden y comprobación conceptual del anclaje.
19. **Qué NO demuestra.** No demuestra rentabilidad del MVP, ejecución realizable ni ausencia de liquidación.
20. **Decisiones.** Apoya contexto de D-20/D-22 y modelado O-14; no cambia decisiones ratificadas.
21. **Módulos futuros.** `contract_math`, `funding_ledger`, `cost_model`, `risk`.
22. **Pruebas futuras.** Golden datasets contra fórmulas oficiales del venue; timing 8h; sensibilidad taker/spread; stress de salida y margen.
23. **Contradicciones.** Modelo continuo vs reglas discretas/cambiantes; pricing limpio vs ejecución y cola.
24. **Preguntas pendientes.** ¿Qué convención exacta usa el venue elegido en la fecha G3/G7?
25. **Próxima acción.** Conservar teoría separada de las especificaciones fechadas de Binance/OKX.
