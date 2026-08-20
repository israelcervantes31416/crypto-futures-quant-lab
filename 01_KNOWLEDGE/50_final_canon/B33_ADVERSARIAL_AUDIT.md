---
id: b33-adversarial-audit
type: research
status: ARCHIVED
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["b33flow/replay.py", "b33flow/economics.py", "docs/evidence/B33_FINAL_RESULT.json", "docs/missions/B33_RESULT.md"]
related: ["01_KNOWLEDGE/50_final_canon/PROVENANCE_AND_CONTRADICTIONS.md", "01_KNOWLEDGE/50_final_canon/NEAR_MISSES.md"]
tags: ["B33", "audit", "replay"]
aliases: ["B33 Final Adversarial Audit"]
---

# B33 — auditoría adversarial final

## Dos niveles de verdad

- **Artefacto histórico:** `B33_ECONOMIC_NO_PASS_AFTER_NEW_INFORMATION_SEARCH`,
  2,664 trials, 40 survivors, 12 finalistas, cero elegibles; CONFIRMATION sin
  abrir. Este hecho y sus hashes se preservan.
- **Autoridad económica:** `INCONCLUSIVE_REPLAY_DEFECTS`. El resultado no mide
  exactamente la economía declarada y no se repara después de observarlo.

## Defectos reproducidos

1. **Latencia declarada, no aplicada.** El replay encola en la decisión y liquida
   siempre en la barra siguiente. Cambiar `latency_bars` de 1 a 9 produjo 79
   campañas idénticas en el diagnóstico sintético.
2. **Costo duplicado.** `fill_price` ya incorpora spread, slippage e impacto en
   la pierna gross; `reference_cost` vuelve a acumularlos y se resta otra vez.
   En mid plano, gross ya perdió ~4.0624 y el ledger restó otros ~4.0632.
3. **Null controls contaminados.** Se reemplaza `signals.entry`, pero se
   conservan `active`, `flip` y `usable` del candidato original.
4. **Funding ambiguo.** El cargo de la barra puede ocurrir tras el fill de
   apertura y no usa una marca contemporánea probada.
5. **Forced close.** La salida terminal hereda el doble cargo y no resuelve la
   causalidad anterior.
6. **Control OHLCV.** Se calibran seis sigmas sobre SELECTION para igualar
   frecuencia; esto puede sobredimensionar el comparador.

## Qué sobrevive

- El gate de datos, checksums y ausencias públicas demostradas.
- La falsación de estabilidad del mecanismo primario dentro del replay
  histórico.
- El hecho de que los finalistas emitidos fallaron DSR/multiplicidad y
  concentración, aunque sus magnitudes dependen de economía defectuosa.
- La prioridad científica de medir valor **incremental** sobre OHLCV.

## Qué no sobrevive

- PnL, costos, frecuencia y ventaja relativa como magnitudes exactas.
- La afirmación fuerte “la información nueva restó” como conclusión causal
  definitiva.
- Cualquier promoción, ranking o leverage basado en ese replay.

No abrir CONFIRMATION y no ejecutar una “B33 reparada”. Si el mecanismo revive,
debe ser otra hipótesis preregistrada en el flagship y en un motor independiente.
