# Ledger de lectura — cobertura REAL por fuente

**Estado:** ACTIVE_CANONICAL
**Canónico para:** grado real de lectura y uso permitido por fuente
**Autoridad:** notas versionadas, manifests y verificación de procedencia
**Última revisión:** 2026-07-14
**Sustituye:** `docs/knowledge/READING_LEDGER.md`
**No contiene:** bibliografía completa, decisiones ni afirmación de cobertura total

**Actualizado:** 2026-07-13 (auditoría independiente post-G1) · **Regla:** ninguna fuente se declara leída más allá de lo registrado aquí. Estados: `COMPLETE_ARTICLE` · `RELEVANT_CHAPTERS_COMPLETE` · `DIRECTED_READING` · `PARTIAL` · `UNREADABLE` · `ACCESS_PENDING` · `VERIFIED_METADATA_ONLY`.

## 1. Lectura documentada con nota

| Clave | P | Estado real | Cobertura / nota |
|---|---:|---|---|
| bailey2014deflated | P0 | COMPLETE_ARTICLE | manuscrito completo; `notes/bailey2014deflated.md` |
| bailey2017probability | P0 | COMPLETE_ARTICLE | manuscrito completo; `notes/bailey2017probability.md` |
| bailey2014pseudo | P0 | COMPLETE_ARTICLE | pp. 458–471; `notes/bailey2014pseudo.md` |
| hansen2005spa | P1 | COMPLETE_ARTICLE | 16 pp. manuscrito aceptado; `notes/manual/hansen2005spa.md` |
| cederburg2020performance | P1 | COMPLETE_ARTICLE | 23 pp. versión editorial; `notes/manual/cederburg2020performance.md` |
| moskowitz2012timeseries | P1 | COMPLETE_ARTICLE | 23 pp. versión editorial; `notes/manual/moskowitz2012timeseries.md` |
| hurst2017century | P1 | COMPLETE_ARTICLE | reimpresión completa; `notes/manual/hurst2017century.md` |
| schmeling2023cryptocarry | P1 | DIRECTED_READING | cuerpo principal 26 pp.; apéndice online dirigido; `notes/manual/schmeling2023cryptocarry.md` |
| kelly1956new | P1 | COMPLETE_ARTICLE | pp. 917–926; `notes/manual/kelly1956new.md` |
| qin2021defiliquidations | P2 | COMPLETE_ARTICLE | cuerpo y apéndice relevante; `notes/manual/qin2021defiliquidations.md` |
| bis2023cryptoecosystem | P2 | COMPLETE_ARTICLE | informe principal 19 pp.; referencias selectivas; `notes/manual/bis2023cryptoecosystem.md` |
| liu2021risks | P1 | DIRECTED_READING | cuerpo/tablas centrales; apéndice puntual; `notes/manual/liu2021risks.md` |
| liu2022commonrisk | P1 | DIRECTED_READING | cuerpo y apéndice tabular selectivo; `notes/manual/liu2022commonrisk.md` |
| he2024perpetual | P1 | DIRECTED_READING | §§2–6 y apéndices pertinentes; `notes/manual/he2024perpetual.md` |
| hull2015options | P1 | DIRECTED_READING | índice/prefacio y secciones de caps. 1, 2, 3 y 5; **ningún capítulo completo**; `notes/manual/hull2015options.md` |
| moreira2017volatility | P1 | DIRECTED_READING | construcción, teoría, costos y conclusión; `notes/manual/moreira2017volatility.md` |
| artzner1999coherent | P1 | DIRECTED_READING | §§2–5; `notes/manual/artzner1999coherent.md` |
| harvey2016cross | P1 | DIRECTED_READING | §§3–5 y conclusión; `notes/manual/harvey2016cross.md` |
| longerstaey1996riskmetrics | P1 | DIRECTED_READING | cap. 4 y cap. 5 §§5.2–5.3; `notes/manual/longerstaey1996riskmetrics.md` |
| tsay2010analysis | P0 | ACCESS_PENDING | metadatos/índice; `notes/tsay2010analysis.md` |
| lopezdeprado2018advances | P0 | ACCESS_PENDING | metadatos/índice; `notes/lopezdeprado2018advances.md` |
| politis1994stationary | P0 | ACCESS_PENDING | metadatos; `notes/politis1994stationary.md` |
| perold1988implementation | P1 | PARTIAL | definición y marco paper-versus-reality; `notes/manual/perold1988implementation.md` |
| dyhrberg2018investible | P1 | DIRECTED_READING | diseño y rangos de quoted/effective spread relevantes; `notes/manual/dyhrberg2018investible.md` |

## 2. Texto local procesado sin nota completa

| Clave | P | Estado real | Razón / acción |
|---|---:|---|---|
| angeris2023primer | P2 | PARTIAL | texto extraído; lectura dirigida inicial; He cubre la necesidad P1 inmediata |
| politis2003impact | P2 | PARTIAL | revisión consultada; no sustituye primario 1994 |
| scaillet2020jumps | P2 | PARTIAL | lectura dirigida; muestra Mt.Gox 2011–2013 limita magnitudes |
| fsb2025thematicreview | P2 | PARTIAL | contexto regulatorio dirigido; no base metodológica |
| bis2025fx · menkhoff2012currency · gatev2006pairs | P2/degradada | PARTIAL | post-G1, clase de activo ajena o familia no priorizada |
| pascucci2012financial · rosazzagianin2013mathfinance · petters2016mathfinance · flachaire2021econml | P2/práctica | PARTIAL | materiales locales no necesarios para preparar G2; no usados como fundamento |

## 3. Ilegibles o sin acceso legal

| Clave | Estado | Motivo / acción |
|---|---|---|
| gregory1996residual | UNREADABLE | extracción normal produjo solo 28 bytes; escaneo; OCR diferido por prioridad post-G1 |
| brzezniak1999stochastic | UNREADABLE | escaneo sin capa útil; OCR no justificado para G2 |
| diebold1995comparing | UNREADABLE | extracción normal produjo solo 35 bytes; buscar versión textual legal antes de implementar |
| white2000realitycheck | ACCESS_PENDING | paywall; mirrors no autorizados rechazados |
| makarov2020trading · soska2021bitmex · baur2019* · alexander2020* · aleti2021 · borri2019 · caporale2019 | ACCESS_PENDING | acceso manual/SSRN/ACM; no se inventa contenido |
| gkillas2018evt | VERIFIED_METADATA_ONLY | texto restringido; no usar para ecuaciones, magnitudes o conclusiones |
| iosco2023recommendations · iosco2025thematic | ACCESS_PENDING | descarga manual desde fuente oficial |

## 4. Resultado de cobertura

Se cerró la interrupción prioritaria de P1 y las notas solicitadas de Qin/BIS. Permanecen accesos P0 que bloquean gates posteriores y P2 no prioritarios; impiden afirmar cobertura bibliográfica total. Liu×2 ya no está `ACCESS_PENDING`. G2 está **listo para ratificación humana y NO ABIERTO**; el criterio completo vive en `../gates/g2/G2_READINESS.md`.
