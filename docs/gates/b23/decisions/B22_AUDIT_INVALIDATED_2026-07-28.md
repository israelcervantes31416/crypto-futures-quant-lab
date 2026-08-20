# B23 — auditoría independiente de B22: `B22_AUDIT_INVALIDATED`

**Fecha:** 2026-07-28  
**Alcance:** TRAIN exclusivamente  
**Datos sellados abiertos:** ninguno  
**Dinero real / mainnet / órdenes:** no

## Veredicto

La aritmética publicada por B22 se reproduce exactamente y su dirección
`B22_NO_PASS` sigue siendo plausible. Sin embargo, B22 no puede utilizarse como
baseline económico promovido: la auditoría independiente encontró defectos
materiales en el contrato experimental.

1. El incumbent publicado se ejecutó sobre 22,820 barras contiguas, incluyendo
   los huecos entre folds; las candidatas sólo se evaluaron sobre 21,504 barras.
   El incumbent produjo 699 round trips, pero sólo 660 pertenecen a las
   ventanas comparables.
2. El escenario base abre en el cierre de la misma barra que origina la
   decisión (`entry_delay_bars = 0`). La ejecución next-bar se relegó a un
   escenario adverso, por lo que el contrato causal base no es el afirmado.
3. El veredicto de cada candidata no ejecuta varios criterios de promoción que
   el protocolo declaró congelados: ablations, perturbaciones, baselines,
   placebo/permutación y control de pruebas múltiples.
4. El sentinela independiente de etiquetas permutadas no reduce el IC medio por
   debajo de la tolerancia absoluta de 0.01.

Los componentes económicos sí reconciliaron por una segunda vía: cantidad
cuantizada, stop, fees, slippage, funding e identidad neta. El PBO independiente
por selección leave-one-fold-out fue 0.875, todavía peor que el 0.75 publicado.

## Consecuencia para B23

B23 no hereda un campeón promovido de B22. Congelará un protocolo corregido
antes de observar resultados: mismas ventanas, ejecución obligatoria en la
apertura de la barra siguiente, criterios efectivamente computados y evidencia
TRAIN-only. VALIDATION y TEST permanecen sellados.

Evidencia ejecutable:
[`../evidence/B22_INDEPENDENT_AUDIT.json`](../evidence/B22_INDEPENDENT_AUDIT.json).
