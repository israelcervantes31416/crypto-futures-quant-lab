# Changelog — post-G1: auditoría bibliográfica fusionada y consolidación experta

## 2026-07-13 · Reconciliación final y validador de dos modos

- Se normalizó el estado como **G1 cerrado y ratificado**, distinguiendo el historial local de la publicación todavía pendiente en `origin/main`.
- D-08/D-10 quedan preservadas como texto histórico no vigente; D-15/D-20/D-21/D-22 y O-06…O-14 son las referencias actuales. FX queda como contexto no prioritario.
- El validador incorpora modos `repo` (reproducible desde clon limpio) y `local-full` (hashes/tamaños/materiales y respaldos locales), estados PASS/PASS WITH WARNINGS/FAIL y controles de notas, ledger, enlaces, frases obsoletas, secretos, endpoints y binarios rastreados.

## 2026-07-13 · Auditoría independiente y cierre de lectura prioritaria

- Se verificaron los commits `3eae7f7` y `07d6ab8`: no agregan binarios privados ni alteran D-20/D-21/D-22; el validador de la rama no debilitó controles, solo incorporó estructura esperada y excluyó el respaldo inmutable.
- Se obtuvieron legalmente Liu–Tsyvinski desde NBER y Liu–Tsyvinski–Wu desde Yale; ambos PDF, igual que todos los materiales locales, permanecen ignorados. Se registraron URL, tamaño, SHA-256 y notas dirigidas.
- Se añadieron 12 notas manuales: Liu×2, He, Schmeling, Hull, Moreira, Artzner, Kelly, Harvey, RiskMetrics, Qin y BIS 2023. Solo se declara `COMPLETE_ARTICLE` cuando corresponde; Hull no tiene capítulos completos.
- Correcciones adversariales: Schmeling trata principalmente basis de futuros con vencimiento, no funding perpetuo; Gkillas permanece metadata-only; Gregory/Diebold fallaron extracción normal; Hull no es autoridad de perpetuos y su procedencia local sigue pendiente.
- Se corrigieron estados obsoletos post-G1 en README/resumen, bibliografía, trazabilidad, ledger, dossier, playbook y brief. G2 queda **NO LISTO** hasta verificación Binance-MX/fallback explícito y plantilla de preinscripción; no se abrió el gate.
- El intento de validar `main` antes de su push falló porque su validador anterior inspecciona el respaldo `_pre_expert_consolidation_...`; no se tocó el respaldo y no se forzó el push.

## 2026-07-12 · Merge de `bibliografia/manual-audit` (Operación A)

- Revisión completa del diff (9 archivos de texto, +291/-0), manifests (20/20 hashes, sin SHA duplicados, inbox limpio), sin binarios privados en el índice; validación PASS.
- `gh` y `winget` no existen en el sistema → el PR de GitHub no pudo crearse; se ejecutó **merge real local `--no-ff`** con la revisión documentada (commit `3eae7f7`, "Merge bibliografía manual auditada para G2"). Sin rebase ni force-push. **Push a origin pendiente del usuario** (el credential manager exige prompt interactivo).

## 2026-07-12 · Rama `research/consolidation-expert-context` (Operación B)

### Conocimiento persistente creado
- `AGENTS.md` (raíz): contexto operativo neutral para Claude Code/Codex — gates, decisiones, prohibiciones, estructura, jerarquía de fuentes, flujo Git, significado de PASS.
- `docs/knowledge/`: `QUANT_CRYPTO_FUTURES_DOMAIN_DOSSIER.md` (dominio integrado con etiquetas epistémicas + glosario + matriz de 10 contradicciones C1–C10), `QUANT_RESEARCH_METHODS_PLAYBOOK.md` (metodología integrada; ninguna técnica como garantía), `READING_LEDGER.md` (cobertura REAL por fuente), `G2_READINESS_BRIEF.md` (criterio objetivo de apertura de G2).

### Lectura profunda (parcial — límite de sesión)
- Notas de 25 campos completadas en `bibliografia/notes/manual/`: **hansen2005spa, cederburg2020performance, moskowitz2012timeseries, hurst2017century** (artículos leídos completos).
- Los 5 lotes de lectura fueron interrumpidos por el límite de sesión de la cuenta (reset 11:40 pm): qin/bis2023 leídos sin nota; hull caps. 1–2 parcial; resto PARTIAL. Cobertura honesta y plan de reanudación en `READING_LEDGER.md` §2–§4. **Ninguna lectura está exagerada.**

### Reconciliación documental post-G1
- `02_DECISIONS.md` registró entonces el cierre local de D-20/D-21/D-22; `03_BIBLIOGRAPHY.md` dejó atrás la versión v1.1 (encabezado post-G1, 53 entradas); `05_SOURCE_TRACEABILITY.md` reflejó G1 ratificado; `01`, `README.md`, `ROADMAP` (G0/G1 CERRADOS), `MVP_STRATEGY_AND_FREQUENCY` (O-09 resuelta), `CRYPTO_FUTURES_DUE_DILIGENCE` (estado G1 cerrado), `G1_RATIFICATION_TEMPLATE` (cierre local), handoff v1.2 (nota). La publicación remota seguía pendiente.
- Respaldo local ignorado `_pre_expert_consolidation_20260712_193709/` (46 archivos + manifest SHA-256 con estado de versionado).
- Validador extendido: AGENTS.md + 4 docs de conocimiento + ≥4 notas manuales esperados; raíz incluye AGENTS.md; nuevo prefijo de respaldo excluido.

### Pendiente (reanudación tras el reset de cuota)
Completar las notas de lectura restantes (prioridad: he2024perpetual, schmeling2023cryptocarry, hull2015options caps. futuros/margen, moreira/artzner/kelly, luego dirigidas); push de `main` y de esta rama; PR y merge de consolidación.
