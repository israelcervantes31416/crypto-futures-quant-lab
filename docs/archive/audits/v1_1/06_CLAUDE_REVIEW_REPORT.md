> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/DOCS_INDEX.md`.

# Reporte de revisión independiente de Claude Code

**Versión:** investigación v1.1 — revisión independiente de Claude Code
**Fecha:** 2026-07-11/12
**Alcance:** verificación adversarial de todo lo reportado por Codex en la fase v1; corrección de errores documentales, bibliográficos y de autoridad; adquisición legal de fuentes; reorganización documental. Sin implementación de trading.
**Correcciones aplicadas:** `07_REMEDIATION_LOG.md`. **Validación reproducible:** `VALIDATION_REPORT_RESEARCH_V1_1.md`.

## 1. Estado recibido e inventario

Directorio confirmado: `C:\Users\israe\OneDrive\Escritorio\Trading`, sin repositorio Git (no se inicializó). Inventario real al inicio: 8 Markdown de raíz, `references.bib`, 2 PDF originales, `_baseline_original_20260711_111802/` (6 archivos) y `bibliografia/` con 15 PDF, manifest, 6 notas, solicitudes de adquisición y dos archivos **no mencionados** en el reporte de Codex: `bibliografia/validate_research.py` y `bibliografia/BIBLIOGRAPHY_CONSISTENCY_REPORT.md`. No existía handoff, índice principal ni documento de propuestas. `bibliografia/user_provided/` estaba vacía.

Protección previa a cualquier cambio: respaldo íntegro en `_pre_claude_review_20260711_202904/` (37 archivos) con `PRE_REVIEW_MANIFEST.txt` (SHA-256, tamaño y fecha por archivo).

## 2. Verificación de las afirmaciones de Codex

| Afirmación de Codex | Método de comprobación | Resultado | Estado |
|---|---|---|---|
| 4 documentos canónicos reconstruidos | inventario + diff conceptual contra baseline | `01`, `02`, `03`, `references.bib` reconstruidos; originales intactos en baseline | CONFIRMADA |
| 5 documentos de auditoría y gobierno | inventario | `00_AUDIT_REPORT`, `00_RESEARCH_MERGE_PLAN`, `04`, `05`, `CHANGELOG_V1`; además creó 5+ archivos no reportados (validador, reporte de consistencia, README de bibliografía, solicitudes, notas) | CONFIRMADA con subregistro |
| 28 referencias verificadas y normalizadas | recomprobación independiente contra Crossref/editoriales (28/28 en línea) | 27 correctas; 1 con error real (BIS: "Final results" era la publicación preliminar de sep. 2025; título inexacto) | PARCIALMENTE REFUTADA (1/28) |
| 0 duplicados BibTeX / 0 DOI duplicados | script propio con regex distinta a la de Codex | 28 claves únicas; 23 DOI únicos | CONFIRMADA |
| 0 citas huérfanas / 0 entradas sin usar | script propio | 28/28 citadas, 0 huérfanas | CONFIRMADA |
| 15 PDF descargados legalmente | hash+tamaño+cabecera independientes; auditoría de contenido de los 15 (12 por agentes, 3 directa) | 15/15 íntegros y de procedencia defendible; 4 con clasificación de versión imprecisa (ver H-05) | CONFIRMADA con matices |
| procedencia, tamaño y SHA-256 por descarga | recomputo SHA-256 completo | 15/15 coinciden; correspondencia manifest↔disco 1:1 | CONFIRMADA |
| 6 notas P0 con 18 campos | lectura íntegra de las 6 | campos 1–18 presentes en todas | CONFIRMADA |
| 14 ADR / 18 decisiones abiertas | conteo directo | D-01…D-14 con 13 rótulos c/u; O-01…O-18 | CONFIRMADA |
| respaldo reversible + 2 PDF originales preservados | SHA-256 raíz vs baseline | hashes idénticos | CONFIRMADA |
| validación `PASS: 28;28;15;14;6` repetible | re-ejecución de `validate_research.py` | reproduce exactamente, exit 0 | CONFIRMADA |

**Veredicto sobre Codex:** trabajo de alta calidad. Todas las afirmaciones numéricas se confirmaron; no se detectó ninguna referencia, ecuación o licencia inventada. Los errores reales fueron: un error bibliográfico sustantivo (BIS), una conclusión sin autoridad (criptoactivos), inconsistencias de estado/prioridad entre documentos y clasificaciones de versión imprecisas en 4 descargas.

## 3. Hallazgos

### Críticos

- **H-01 · CRÍTICO · autoridad.** Criptoactivos declarados rechazados definitivamente sin autoridad suficiente. Evidencia: `01_EXECUTIVE_SUMMARY.md` («[RECHAZADO] La línea previa de criptoactivos queda fuera del proyecto»), `02_DECISIONS.md` D-08 («excepto cripto, que fue descartado explícitamente»), `04_OPEN_DECISIONS.md` («[RATIFICADA] No se incorporará la línea descartada de criptoactivos»), `00_RESEARCH_MERGE_PLAN.md` §4 y `BIBLIOGRAPHY_CONSISTENCY_REPORT.md`. El «ignora esto» histórico respondía a una propuesta concreta (cripto/exchanges/estrategia), no demostradamente a la clase de activo. Impacto: cierre indebido del espacio de decisión de O-01. Corrección: estado `[PENDIENTE DE RATIFICACIÓN — AMBIGÜEDAD DEL HISTORIAL]` en los tres documentos activos, cripto incluido en las clases elegibles de O-01/D-08, nueva pregunta O-19, y archivo de los dos documentos v1 que contenían la frase. **CORREGIDO** (la pregunta queda abierta para el usuario; esta corrección no selecciona cripto).

### Altos

- **H-02 · ALTO · bibliográfico.** `bis2025fx` etiquetado «Final results» siendo la publicación **preliminar** de septiembre de 2025 (portada del PDF; la página del BIS remite los datos finales al *BIS Quarterly Review* de diciembre de 2025); título BibTeX inexacto («Triennial Central Bank Survey 2025:…» en lugar de «Triennial Central Bank Survey: OTC Foreign Exchange Turnover in April 2025») y nombre de archivo `..._Final.pdf` engañoso. Impacto: una cifra de mercado podría citarse como definitiva siendo revisable. Corrección: BibTeX, `03`, manifest y renombrado del archivo a `..._September_2025_Preliminary.pdf`. **CORREGIDO** (obtener la revisión final de dic. 2025 queda propuesto en `08`).

### Medios

- **H-03 · MEDIO · consistencia.** Estados de verificación contradictorios: `03` declaraba VERIFICADO donde el manifest decía PARTIAL (RiskMetrics, Kelly, Artzner) y usaba estados híbridos ambiguos «PARCIAL/VERIFICADO» (Moskowitz, Gatev, Gregory–Hansen, Diebold–Mariano, Harvey). Corrección: normalización al estado más conservador con motivo explícito. **CORREGIDO**
- **H-04 · MEDIO · consistencia.** Prioridad del BIS contradictoria: P1 en `03`, P2 en manifest. Corrección: P2, con ascenso condicional a P1 solo si FX queda elegible tras O-01. **CORREGIDO**
- **H-05 · MEDIO · clasificación de versiones.** Cuatro descargas con versión/condición imprecisa: Menkhoff es copia de repositorio **pre-publicación** que puede diferir de JFE 106(3) (advertencia de paginación añadida); Hurst es reimpresión maquetada del editor alojada por AQR, no «author copy»; Kelly es una recomposición LaTeX con permiso declarado de AT&T (condición de acceso precisada, favorable); Moskowitz y Cederburg son versiones del editor alojadas en páginas de autor — práctica académica habitual pero técnicamente zona gris de la política editorial (observación, no ilegalidad; no procede cuarentena). **CORREGIDO en manifest/03**

### Bajos

- **H-06 · BAJO · reporte.** El reporte final de Codex omitió archivos que sí creó (validador, reporte de consistencia, README de bibliografía, solicitudes, notas) y no dejó handoff, índice ni propuestas. Corrección: creados en v1.1. **CORREGIDO**
- **H-07 · BAJO · notas.** La nota PBO citaba páginas del manuscrito de autor (feb. 2015) sin aclarar que no son las de la revista. **CORREGIDO** (aclaración añadida; ídem verificación de la nota DSR).
- **H-08 · BAJO · proceso.** El validador v1 barría también los directorios de respaldo al contar citas y tenía conteos rígidos sin verificación de decisiones abiertas ni de archivo controlado. **CORREGIDO** (extendido a v1.1, sigue siendo read-only).

### Observaciones (sin corrección)

- **H-09.** El DOI de Gregory–Hansen (`10.1016/0304-4076(69)41685-7`) parece erróneo por el segmento «(69)», y fue mi principal sospecha bibliográfica; la verificación en Crossref **refutó la sospecha**: es el DOI oficialmente registrado (identificador PII anómalo heredado de Elsevier). Se conserva tal cual.
- **H-10.** Crossref registra el PBO con año online-first 2016; la cita impresa (JCF 20(4), 39–69, 2017) del `.bib` es la convención correcta.
- **H-11.** El PDF de Gregory–Hansen es un escaneo sin capa de texto; título/autores no verificables por extracción automática, pero la procedencia (página oficial de Bruce Hansen, `users.ssc.wisc.edu/~behansen/papers/joe_96.pdf`) y la estructura (28 páginas) son consistentes con la cita.
- **H-12 · metodológica.** El expediente v1 mantiene correctamente las distinciones clave: test reservado ≠ experimento ciego; DSR/PBO/RC/SPA como diagnósticos, no garantías; medida de riesgo ≠ límite de riesgo; embargo ≠ lookback automático; paper trading ≠ validación económica. No se hallaron errores metodológicos críticos; los parámetros heredados siguen correctamente marcados como no ratificados.

## 4. Auditoría matemática de las notas P0 (FASE D)

Cotejo directo contra los PDF descargados:

- **DSR** (`bailey2014deflated`): ecuaciones 1–2 verificadas símbolo a símbolo en pp. 7–8 del manuscrito, incluida la convención de γ̂₄ como curtosis (no exceso) y el tratamiento separado de N=1. Fiel.
- **PBO/CSCV** (`bailey2017probability`): Definición 2.2 (p. 10), Algoritmo 2.3 (p. 11, matriz T×N, S par, combinaciones S/2), ω̄_c = r̄ᶜ/(N+1), logit y PBO = masa de logits ≤ 0 verificados; la advertencia «para resolver φ < 1/10 se requiere N ≫ 10» está textualmente en p. 22. Fiel.
- **MinBTL** (`bailey2014pseudo`): eqs. 1–3 (p. 461), Proposición 1 (eq. 4), eq. 5 y Teorema 2/MinBTL (eq. 6, p. 462) verificados, incluida la cota `< 2·ln N / E[max_N]²` y su carácter de condición necesaria. Fiel.
- **Tsay, López de Prado, Politis–Romano**: las notas PENDIENTE se abstienen correctamente de inferir contenido no leído; ninguna ecuación rellenada por deducción.

## 5. Bibliografía y descargas

- 28/28 referencias v1 recomprobadas en línea (Crossref, editoriales, BIS, Wiley/Princeton/OTexts): 27 correctas, 1 corregida (H-02). Verificación de los grupos que los agentes caídos dejaron pendientes completada directamente por Claude Code.
- 15/15 descargas v1 con SHA-256, tamaño y cabecera PDF recomputados e íntegros.
- **3 descargas legales nuevas** (18 filas de manifest): Hansen SPA (manuscrito aceptado, repositorio institucional UNC), Cederburg et al. (versión editorial JFE 138(1):95–117 alojada por el coautor Yan en Lehigh) y Politis 2003 (revisión de bootstrap, copia del autor en UCSD; abierta en Project Euclid) — esta última como compañía explícitamente no sustitutiva del primario de 1994.
- Sin copia legal posible (documentado en `ACQUISITION_REQUESTS.md`): Politis–Romano 1994 (único P0 de artículo sin texto), White 2000, Engle–Granger 1987, Roll 1984 (Wiley "Free Access" pero 402/403 a descargas automatizadas; probable descarga manual gratuita), Ledoit–Wolf 2004 (URL legal de UZH verificada; descarga automatizada agotó tiempo de espera).

## 6. Decisiones y gobierno

- D-01…D-07 y D-14 (RATIFICADAS) son principios metodológicos u obligaciones del encargo: autoridad suficiente; se conservan.
- D-08…D-13 (PROPUESTA/PENDIENTE) correctamente abiertas; D-08 corregido por H-01.
- Decisiones abiertas: 18 → 19 (nueva O-19, ambigüedad cripto). Ninguna pregunta v1 estaba resuelta, duplicada ni mal formulada; se conserva la partición Gate 1–4.
- Ninguna decisión humana fue ratificada por esta revisión; ningún mercado, estrategia, broker, capital, límite, grid ni split quedó seleccionado.

## 7. Arquitectura documental y contradicciones

Comparación y decisión en `DOCUMENTATION_ARCHITECTURE_PROPOSAL.md` (Alternativa A conservadora adoptada). Documentos archivados con hash y manifest en `_archive_deprecated_20260712_013625/`: `00_RESEARCH_MERGE_PLAN.md` (SUPERSEDED) y `BIBLIOGRAPHY_CONSISTENCY_REPORT.md` (SUPERSEDED). Matriz de contradicciones:

| ID | Contradicción | Archivos | Impacto | Resolución | Estado |
|---|---|---|---|---|---|
| C-01 | cripto «rechazado» vs autoridad inexistente | 01, 02, 04, plan de fusión, reporte de consistencia | crítico | H-01 | RESUELTA (pregunta O-19 abierta) |
| C-02 | VERIFICADO vs PARTIAL por fuente | 03 vs manifest | medio | H-03 | RESUELTA |
| C-03 | BIS P1 vs P2 | 03 vs manifest | medio | H-04 | RESUELTA |
| C-04 | «resultados finales» vs publicación preliminar | 03, .bib, manifest, nombre de archivo | alto | H-02 | RESUELTA |
| C-05 | estados híbridos «PARCIAL/VERIFICADO» | 03 | bajo | H-03 | RESUELTA |
| C-06 | dos reportes de validación compitiendo por canónico | reporte v1 vs v1.1 | bajo | archivo controlado | RESUELTA |

Contradicciones que permanecen abiertas por requerir decisión humana: únicamente O-19 (alcance del descarte histórico de cripto) y las 18 preguntas heredadas de diseño.

## 8. Limitaciones de esta revisión (honestidad metodológica)

- 12 de 23 subagentes de verificación fallaron por límite de sesión de la cuenta; el trabajo pendiente se completó directamente en el bucle principal (grupo Bailey/Brockwell vía Crossref; Gatev/Gregory–Hansen/Harvey por inspección local; consistencia cruzada manual). La cobertura declarada arriba refleja lo efectivamente comprobado, no lo planificado.
- Las URL de procedencia de Gatev, Gregory–Hansen y Harvey no fueron recomprobadas en línea en v1.1 (los hashes y el contenido sí); condición de acceso heredada de v1 para esas tres.
- La verificación del contenido de libros sin texto (Tsay, López de Prado, Hamilton, Brockwell) sigue limitada a metadatos e índices oficiales.

## 9. Riesgo residual

1. Politis–Romano 1994 (P0) sin texto: el protocolo de bootstrap no puede congelarse hasta acceso legal (usuario: biblioteca o compra).
2. Tsay caps. 1–3 y López de Prado caps. 7/11/12/14 requieren adquisición; bloquean convenciones y purging/embargo definitivos.
3. El holdout 2021–2026 nunca será ciego en sentido fuerte; el expediente ya lo reconoce y debe seguir recordándolo.
4. Riesgo de sobre-documentación: el valor marginal de más prosa es decreciente; el siguiente paso de valor es la ratificación humana del Gate 1, no más escritura.

## 10. Veredicto y próximo gate

**Veredicto:** la fase v1 de Codex se **confirma en lo esencial** (números exactos, sin invenciones, metodología sana) y queda **corregida** en autoridad (cripto), exactitud bibliográfica (BIS), consistencia de estados y clasificación de versiones. El expediente v1.1 es apto como base para la ratificación humana.

**Próximo gate:** sesión de ratificación del usuario sobre `04_OPEN_DECISIONS.md` Gate 1 (O-01…O-05 **más O-19**), apoyada por la matriz comparativa propuesta en `08_PROPOSALS_AND_RECOMMENDATIONS.md` (PR-02). No debe comenzar implementación de trading antes de ese gate.
