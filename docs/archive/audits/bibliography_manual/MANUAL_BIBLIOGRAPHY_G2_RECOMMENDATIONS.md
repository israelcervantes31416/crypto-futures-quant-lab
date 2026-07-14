> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/DOCS_INDEX.md`.

# Recomendaciones bibliográficas para G2 (tras la auditoría del inbox)

**Fecha:** 2026-07-12 · **Complementa a:** `MANUAL_BIBLIOGRAPHY_AUDIT_REPORT.md` (clasificación) y `03_BIBLIOGRAPHY.md` (canon).
**Principio:** G2 se sustenta en la bibliografía canónica v1.2 (cripto/derivados + anti-sobreajuste); el material del inbox solo complementa formación. Ninguna lectura sustituye la preinscripción falsable.

## 1. Qué leer ANTES de cerrar G2 (orden sugerido)

1. **Hull 9e** [@hull2015options] — caps. de mecánica de futuros, margen y cobertura (formación sobre el contrato D-20; leer selectivamente, no completo).
2. **He et al.** [@he2024perpetual] — anclaje del perpetuo y funding (la diferencia clave entre el futuro clásico de Hull y el contrato real del MVP).
3. **Schmeling et al.** [@schmeling2023cryptocarry] — magnitud y riesgo del funding/carry: imprescindible para no confundir carry con alpha en O-06.
4. **Liu & Tsyvinski** [@liu2021risks] y **Liu, Tsyvinski & Wu** [@liu2022commonrisk] — momentum y factores cripto: base de la hipótesis primaria y de los benchmarks (O-10).
5. Notas P0 de DSR/PBO/MinBTL (`bibliografia/notes/`) — disciplina de multiplicidad antes de registrar el primer trial (O-13).

## 2. Fuentes por decisión de G2

| Decisión | Usar | No usar |
|---|---|---|
| O-06 (familia) | [@liu2021risks; @schmeling2023cryptocarry; @moskowitz2012timeseries] (contexto no-cripto) | cursos/chartismo del inbox; Murphy; Douglas |
| O-07 (hipótesis falsable) | [@liu2021risks] + notas P0 (falsación/multiplicidad) | intuiciones de "order blocks"/Wyckoff sin reformular como hipótesis con costos |
| O-08 (universo point-in-time) | [@liu2022commonrisk] (construcción de panel); due diligence §2 (listados del venue) | — |
| O-10 (benchmarks) | [@liu2022commonrisk] (factores como vara); baselines del MVP | SPY-style benchmark único (rechazado desde v1) |
| O-14 (costos) | `COST_MODEL_SPEC.md` + [@he2024perpetual] (funding) + fees oficiales fechados del venue | cifras de cursos o foros |
| O-16 (riesgo, más adelante) | [@gkillas2018evt; @borri2019tailrisk]; Rosazza Gianin–Sgarra 2013 (ejercicios de medidas de riesgo, local P2) | — |

## 3. Solo prácticas / contexto (jamás evidencia)

Flachaire 2021 (ML: solo si v2 lo ratifica con contrato de validación); Murphy (contexto del género chartista); Teoría de la subasta/volume profile (intuición de microestructura sin trazabilidad); tesis GBM de Uppsala; Pascucci–Runggaldier, Petters–Dong y Brzeźniak–Zastawniak (fundamento matemático P2 de consulta, no bloqueante).

## 4. Compras que SÍ bloquean (heredadas de v1.1, sin cambio)

Politis–Romano 1994 (protocolo bootstrap, G6), Tsay 3e caps. 1–3 (convenciones de series, G3–G4), López de Prado caps. 7/11/12/14 (purging/embargo, G6). El inbox no las cubre; detalle en `bibliografia/manual_acquisition/ACQUISITION_REQUESTS.md`.

## 5. Regla de cierre

Si una fuente no está en el canon (`03_BIBLIOGRAPHY.md`/`references.bib`) o en `accepted_p*` con metadatos verificados, no puede aparecer citada en la preinscripción de G2.
