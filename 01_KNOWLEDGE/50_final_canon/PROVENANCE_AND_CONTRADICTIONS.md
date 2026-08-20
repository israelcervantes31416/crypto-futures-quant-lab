---
id: quant-lab-provenance-contradictions
type: research
status: ARCHIVED
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/engineering/CODE_PROVENANCE.json", "docs/consolidation/PR_DISPOSITION.json", "docs/consolidation/WORKTREE_DISPOSITION.json"]
related: ["01_KNOWLEDGE/50_final_canon/EXPERIMENT_HISTORY_MAP.md", "01_KNOWLEDGE/50_final_canon/B33_ADVERSARIAL_AUDIT.md"]
tags: ["provenance", "contradictions", "git"]
aliases: ["Quant Lab Provenance"]
---

# Procedencia y contradicciones corregidas

## Historia Git recuperada

- B23: commit terminal `da5bc108a7c519ba886502c0420d70959038d8de`,
  cuatro commits únicos; PR #69 estaba cerrado sin merge. Se integró su historia
  completa. Los cinco JSON externos y versionados eran semánticamente idénticos;
  sólo CRLF/LF hacía fallar dos tests, ahora portables por comparación JSON.
- B33: la rama tenía dieciséis commits únicos y un cierre local no publicado.
  El cierre fue preservado en `6756f492c4e3e1ea1c6a12e77a86166ce180d9ae`,
  validado y publicado antes de integrarse.

## Contradicciones

| Afirmación previa | Evidencia primaria | Corrección |
|---|---|---|
| “B33 no tuvo cierre terminal” | `B33_FINAL_RESULT.json` y manifest local completos | sí emitió NO_PASS histórico |
| “B33 es NO_PASS económico exacto” | diagnósticos de latencia/costo/nulls | autoridad degradada a inconclusive |
| “B22 mostró candidatos robustos positivos” | auditoría B23 y next-open | comparabilidad/causalidad inválidas; B23 gross negativo |
| “B26 falló por optimización mean-CVaR” | búsqueda de call sites | las funciones mean-CVaR no fueron llamadas |
| “B30 encontró momentum high-vol” | panel B31 de 1,706 días | muestreo de 42 días extremos; efecto refutado |
| “Demo-ready implica candidato rentable” | resultados B12/B21–B26 | baseline técnica, no evidencia económica |
| “suite B23 evidencia distinta” | parse JSON de cinco pares | falso fallo por endings, no discrepancia científica |

## Límites de autoría y secretos

Todos los commits del cierre usan únicamente
`Israel Cervantes Juárez <israelcervantes31416@users.noreply.github.com>`. No se
versionan secretos, account metadata exacta, market tapes, signed bodies ni
runtime state. Los datos permanecen externos y se resuelven por manifest.

El grafo heredado contiene 166 líneas históricas `Co-Authored-By`. No fueron
añadidas por este cierre y se preservan porque borrarlas exigiría reescribir
hashes y force-push. El autor primario del historial sigue siendo el usuario;
esta limitación queda declarada en vez de ocultarse.
