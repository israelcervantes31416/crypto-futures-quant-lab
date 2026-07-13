# Nota de lectura — `qin2021defiliquidations`

1. **Identidad.** Kaihua Qin et al., *An Empirical Study of DeFi Liquidations: Incentives, Risks, and Instabilities*, IMC 2021, 336–350.
2. **Archivo/SHA-256.** `open_access/Qin_et_al_2021_DeFi_Liquidations_arxiv.pdf`; `A113D79AC6B01F1A8647E50263CED0ECCA6B77C22F3C91B5FCC6074191B07BE9`.
3. **Procedencia.** arXiv oficial; versión de IMC con aviso de copyright.
4. **Estado real.** `COMPLETE_ARTICLE` (cuerpo de 15 pp. y apéndice relevante).
5. **Cobertura.** Mecanismos, medición on-chain, riesgos, comparación, estrategia óptima, mitigación y conclusión.
6. **Pregunta.** ¿Cómo incentivan y distribuyen pérdidas los mecanismos de liquidación DeFi?
7. **Hipótesis.** Fixed-spread incentiva liquidadores pero puede vender colateral excesivo y amplificar pérdida del prestatario.
8. **Definiciones.** Liquidation threshold, spread, close factor, auction/fixed-spread, bad debt.
9. **Notación.** Beneficios del liquidador y probabilidad/poder minero `α` en estrategia de dos bloques.
10. **Ecuaciones importantes.** `E[close]=α·profit_c`; `E[optimal]=α·profit_o1+α²·profit_o2`; condición derivada para preferir la segunda.
11. **Unidades/timing.** USD/on-chain blocks; ventana post-liquidación de 1,440 bloques (~6h).
12. **Supuestos.** Decodificación correcta de contratos/oráculos; precios USD; historia observada representa protocolos.
13. **Datos.** MakerDAO, Aave, Compound y dYdX; más de dos años, 28,138 eventos, 2,011 liquidadores y USD 807.46m de proceeds.
14. **Metodología.** Reconstrucción completa on-chain, taxonomía de mecanismos, stress de colateral y caso ejecutado sobre estado histórico.
15. **Resultados.** 73.97% paga fee de transacción superior al promedio; se observan deudas incobrables y mecanismos que favorecen al liquidador; un shock ETH de -43% implicaría USD 1.07bn liquidable en MakerDAO en su snapshot.
16. **Limitaciones.** DeFi lending, no CEX futures; parámetros/protocolos 2019–2021; oráculos/gas/MEV y settlement diferentes.
17. **Riesgos de interpretación.** Trasladar magnitudes o ecuaciones a liquidation tiers/ADL de Binance/OKX.
18. **Utilidad.** Evidencia cualitativa de cascadas, congestión, incentives y no linealidad; contexto adversarial.
19. **Qué NO demuestra.** No calibra probabilidad de liquidación de un perpetuo CEX ni justifica una señal.
20. **Decisiones.** Informa O-16/O-17; no las resuelve.
21. **Módulos futuros.** `liquidation_stress`, `failure_taxonomy`, `reporting`.
22. **Pruebas futuras.** Scenarios sintéticos específicos del venue con mark price, tiers, fee, insurance/ADL.
23. **Contradicciones.** Protección automática del prestamista vs fire sales/congestión y pérdida del prestatario.
24. **Preguntas pendientes.** ¿Qué historial legal de liquidaciones CEX estará disponible prospectivamente?
25. **Próxima acción.** Mantener solo como analogía explícita, no calibración del MVP.
