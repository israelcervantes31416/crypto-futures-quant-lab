# Preregistro G6 v1.0 — CONTRATO CONGELADO

**Estado:** FROZEN_CANONICAL
**Canónico para:** contrato inmutable del gate G6, ratificado por D-36…D-40
**Autoridad:** USER 2026-07-16 + ROADMAP §G6 + D-27/D-28 + cierre G5
**Última revisión:** 2026-07-16
**Sustituye:** ninguno; el draft `../G6_PREREGISTRATION_DRAFT.md` queda como linaje
**No contiene:** resultados, código del motor G6, apertura de particiones ni autorización de G7

Ratificación: `../ratifications/G6_RATIFICATION_2026-07-16.md` (O-22…O-26 →
D-36…D-40). Config final: `configs/g6/g6_final.json`. Este documento es
inmutable; cambios exigen nueva versión, ADR humano y re-freeze.

## 0. Punto de partida reconocido

- G5 cerró **válido pero INCONCLUSIVE** (regla D-27 congelada): solo **2** de los
  **≥12** bloques 30d completos requeridos fueron evaluables.
- **No existe afirmación de alpha** ni de rentabilidad.
- El límite dominante fue **disponibilidad causal de mark** (`causal_mark_unavailable`
  en 7,856 intervalos de development).
- **G5 no puede repetirse**: N=1 consumido (`budget_remaining=0`), rerun prohibido.
- Validation y test permanecen cerrados hasta que este preregistro sea
  ratificado, congelado y auditado.

## 1. Objetivo único

Conforme al canon vigente (ROADMAP §G6 «Validación y test bloqueado»), G6 NO
revalida libremente la estrategia: ejecuta **diagnósticos de
multiplicidad/sensibilidad cuando se cumplan los supuestos** y administra **una
única apertura autorizada del test reservado** (D-28). Dado el INCONCLUSIVE de
G5, G6 antepone una fase de **evaluabilidad no económica** que decide si la
partición validation puede sostener el estimando D-27 antes de gastar
cualquier apertura.

## 2. Hipótesis y criterio de éxito

Mismo estimando congelado D-27 (única autoridad): media aritmética del retorno
simple neto 30d de portafolio vs FLAT=0, evaluada primero en validation y —
solo tras PASS y acto humano — una única vez en test. Criterio de éxito del
gate: producir una clasificación reproducible y auditada en validation, y solo
abrir test si validation clasifica POSITIVE.

## 3. Entradas permitidas

Exclusivamente el linaje G3 sellado y point-in-time ya congelado (bundle
extendido a validation solo tras ratificación+freeze+auditoría G6); prohibido
adquirir series nuevas o alterar G3 sin decisión humana previa (ver packet).

## 4. Particiones

- **Fase A (evaluabilidad, no económica):** metadatos de cobertura causal de
  mark sobre los límites temporales de validation; sin retornos ni señales.
- **Fase B (validation):** solo `validation` expanding con purga/embargo D-28.
- **Fase C (test):** una única apertura humana con timestamp y log (D-28).
- **Prohibido siempre:** test antes de Fase C; cualquier acceso fuera de la
  fase vigente; development como evidencia nueva (ya consumido por G5).

## 5. Relación exacta con G5

G6 hereda por hash el protocolo v2.1 congelado (`2c85d00b…`), config final
(`7a02fea9…`), costos D-34, riesgo D-31/D-32/D-33 y la implementación causal
auditada (source `9a7bd90…`). El resultado G5 (`INCONCLUSIVE`, trial
`g5-v2.1-3e6d0e548c830666ddd6`, manifest `e8080c30…`) es evidencia inmutable
de linaje, no input de selección.

## 6. Tratamiento del INCONCLUSIVE de G5

INCONCLUSIVE ≠ negativo: fue no-evaluabilidad técnica (cobertura de mark), no
evidencia contra la hipótesis. Por ello la Fase A es precondición dura: si la
proyección de bloques evaluables en validation es <12, G6 termina
NON_EVALUABLE **sin abrir validation económica ni test**, preservando la
apertura única.

## 7. Métricas

- **Primaria:** estimando D-27 en validation (media 30d neta, bloques no
  solapados, bootstrap IC95 congelado).
- **Secundarias (diagnóstico, no decisión):** sensibilidad base/adverse/stress
  D-34; controles congelados (flat, long-only, no-band, permanent-long,
  negative control D-26); conteo de bloques evaluables y cobertura de mark.

## 8. Umbrales (clasificación congelada, idéntica a v2.1)

- **PASS (POSITIVE):** ≥12 bloques evaluables y regla D-27 POSITIVE.
- **FAIL (NEGATIVE):** ≥12 bloques evaluables y regla D-27 NEGATIVE.
- **INCONCLUSIVE:** regla D-27 INCONCLUSIVE con experimento válido.
- **NON_EVALUABLE:** Fase A proyecta <12 bloques o el experimento es inválido;
  el test no se abre.

## 9. No evaluabilidad

Idénticas a v2.1: mark causal ausente, gaps, riesgo pendiente de reducción,
flags de invalidez. Ningún intervalo no evaluable se convierte en FLAT
favorable.

## 10. Costos, funding y riesgo

Sin cambios: fee 0.0005 por lado, shortfall one-way 0.0003/0.0006/0.0012,
funding G3 exact-once misma serie en todos los escenarios, capital 10,000
USDT, gross ≤1× equity, isolated 2× conceptual, liquidación v2.1.

## 11. Causalidad y point-in-time

Sin cambios respecto de v2.1/D-35: `decision_time=available_time`, features
solo con barras cerradas, fill posterior con shortfall único, mark causal del
funding_settlement, funding exact-once, particiones físicas, accesos
hash-chained.

## 12. Presupuesto de ejecuciones (candidato, NO reservado)

- `validation_budget_total=1` y `test_budget_total=1` (la apertura única D-28).
- Independientes del N=1 de G5, que queda consumido y no se reutiliza.
- Cada consumo exige acto humano previo y registro atómico tipo TrialRegistry.
- Pendiente de ratificación USER; este draft no reserva ni ejecuta nada.

## 13. Anti-tuning y selección adaptativa

Prohibido: cambiar parámetros/estrategia/umbral tras observar cualquier
resultado; segunda evaluación en la misma partición; previews económicos;
elegir escenario/intervalo/variante ex post. Cualquier cambio exige nueva
versión de protocolo, refreeze y auditoría independiente antes de consumir
presupuesto.

## 14. Artefactos obligatorios

Reporte de evaluabilidad Fase A; run manifest; réplicas y resúmenes con
conteos; log de acceso a particiones hash-chained; clasificación reproducible;
auditoría post-resultado; registro de apertura de test (si ocurre) con
timestamp/log; cierre G6.

## 15. Máquina de estados (candidata)

`G6_DRAFT → G6_HUMAN_RATIFIED → G6_FROZEN → G6_INDEPENDENT_AUDIT_PASSED →
G6_EVALUABILITY_DIAGNOSED → G6_VALIDATION_AUTHORIZED → G6_VALIDATION_EXECUTED
→ G6_RESULTS_AUDITED → [G6_TEST_OPEN_AUTHORIZED → G6_TEST_EXECUTED →
G6_TEST_AUDITED] → G6_CLOSED`, con evidencia SHA-256 por transición y control
atómico único; la rama test solo existe tras POSITIVE en validation y acto
humano.

## 16. Condiciones necesarias para autorizar G7

G6_CLOSED con auditoría independiente PASS del gate; resultado de test
documentado (cualquier clasificación válida) si la Fase C ocurrió, o cierre
NON_EVALUABLE/negativo documentado; y mandato humano nuevo específico para
G7. Nada en G6 abre G7 automáticamente.

## 17. Bloqueos permanentes en G6

`testnet_authorized=false`, `live_authorized=false`,
`real_money_authorized=false` en todo estado G6. Sin órdenes, endpoints,
credenciales ni dinero real.

## 18. Decisiones que requieren ratificación humana

Ver `G6_DECISION_PACKET.md`: ratificar este preregistro; fijar el presupuesto
del punto 12; decidir la remediación de cobertura de mark (si procede) antes o
durante G6; autorizar cada fase económica y la apertura única de test.

## Contradicción registrada y resolución

`ROADMAP` (G6 = validación/test) podría leerse en tensión con la salida G5
«continuar, replantear o abandonar» ante un INCONCLUSIVE. Resolución por
precedencia del canon vigente: G6 sigue siendo el siguiente gate, pero su
Fase A convierte el límite observado (mark causal) en precondición de
evaluabilidad, y toda fase económica queda condicionada a actos humanos. No se
abrió investigación adicional ni se ejecutaron datos.
