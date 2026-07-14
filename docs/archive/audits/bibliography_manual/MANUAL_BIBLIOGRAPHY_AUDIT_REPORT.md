> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/DOCS_INDEX.md`.

# Auditoría de bibliografía manual (inbox del usuario)

**Fecha:** 2026-07-12 · **Rama:** `bibliografia/manual-audit` (base: `main` = `7957aa4`, tag `g1-ratified`)
**Alcance:** 20 archivos depositados en `bibliografia/user_provided/inbox/`. Registro por archivo (27 columnas, con SHA-256): `bibliografia/user_provided/manifests/manual_bibliography_manifest.csv`; renombrados: `manifests/rename_log.json`.

## 1. Resumen ejecutivo

De 20 archivos: **1 aceptado P1** (Hull 9.ª ed., único que entra a la bibliografía canónica), **4 aceptados P2** (textos Springer de matemática financiera/procesos, locales, aún no canónicos), **1 práctico** (diapositivas académicas de ML), **4 secundarios** (contexto sin autoridad), **1 duplicado** (Hull Fundamentals 6e, solapado con la 9.ª), **5 rechazados** (chartismo comercial, motivacional, irrelevantes), **3 no bibliográficos** (temarios/capturas de cursos) y **1 pendiente de identificación** (escaneo sin texto). Nada del inbox aporta autoridad sobre perpetuos cripto, funding o validación — la bibliografía canónica de v1.2 sigue siendo la base de G2. **Ningún PDF/imagen se versiona**; solo manifests y reportes.

## 2. Inventario inicial

20 archivos (≈206 MB): 17 PDF (11 con texto, 6 escaneados sin capa de texto), 2 JPG, 1 DOCX. Fechas de origen 2022–2025. Sin archivos de procedencia (`.provenance.txt`): **ningún archivo declaró procedencia**, requisito del README del inbox — véase §12.

## 3–4. Cantidades por tipo y categoría

| Categoría | n | Archivos |
|---|---|---|
| CANÓNICA P1 | 1 | Hull_2015_OptionsFuturesOtherDerivatives_9ed |
| CANÓNICA P2 | 4 | Pascucci_Runggaldier_2012 · RosazzaGianin_Sgarra_2013 · Petters_Dong_2016 · Brzezniak_Zastawniak_1999 |
| PRÁCTICA | 1 | Flachaire_2021_EconometricsMachineLearning |
| SECUNDARIA | 4 | Murphy_AnalisisTecnico_ES · Anon_ProcesosRamificacion · UppsalaUUDM_2018_GBM_Tesis · Anon_TeoriaDeLaSubasta |
| DUPLICADA | 1 | Hull_2007_Fundamentals_6ed (solapado con OFOD 9e; posible copia incompleta: 288 págs) |
| RECHAZADA | 5 | Gallofre_ManualDeChartismo · Anon_SoportesYResistencias · Douglas_TradingEnLaZona_ES · MJoSHT_2021_Nestle · Anon_MathematicsOfInvestment |
| NO BIBLIOGRÁFICA | 3 | Course_EaglesEyes_2022_Temario.jpg · Course_CryptoNova_2022_TemarioTelegram.jpg · Course_SinIdentificar_Liquidez_Modulo2 |
| PENDIENTE | 1 | TheoryOfInterest_3ed_PorIdentificar (escaneo; probable Kellison, sin confirmar) |

## 5. Fuentes P0/P1/P2 recomendadas

- **P0: ninguna.** Nada del inbox desbloquea G2/G3 (los P0 reales siguen siendo Politis–Romano 1994, Tsay caps. 1–3 y López de Prado caps. 7/11/12/14, pendientes de compra desde v1.1).
- **P1: Hull 9e** — mecánica de futuros/margen/valuación como formación previa a G2; verificado contra su página legal (© 2015 Pearson, ISBN 978-0-13-345631-8; el nombre del archivo decía "2014"). **Único añadido a `references.bib` y `03_BIBLIOGRAPHY.md`.**
- **P2 (locales, no canónicos aún):** los 4 Springer, todos con DOI/ISBN verificados (Crossref o página legal del ejemplar, 2026-07-12).

## 6. Material práctico útil

Flachaire (Aix-Marseille, 2021), diapositivas de econometría y ML: material académico serio pero de curso; útil solo si ML entra en v2 con contrato de validación previo (regla del blueprint). No es autoridad metodológica primaria.

## 7. Rechazados y motivo

Chartismo comercial sin metodología verificable (Manual de Chartismo — bolsaytrading.com; Soportes y Resistencias — sin autor); trading motivacional con procedencia dudosa impresa en portada (Trading en la Zona — grupo Yahoo); utilidad marginal ajena al dominio (artículo GBM/Nestlé de revista menor); irrelevante para G2–G5 (Mathematics of Investment, matemática de anualidades escaneada). Nada se borró: todo vive en `rejected/`.

## 8. Duplicados

Hull Fundamentals 6e (2007) vs Hull OFOD 9e (2015): la Fundamentals es la versión introductoria y edición antigua del mismo autor; se conserva en `duplicates/` y se usa la 9e.

## 9. Imágenes/cursos

Dos temarios de cursos comerciales (Eagle's Eyes Trading; Crypto Nova Indicators, captura de Telegram) y un módulo escaneado ("Liquidez"). Clasificados como formación/contexto **no bibliográfico**: Telegram/cursos comerciales están explícitamente excluidos como autoridad por la política de evidencia.

## 10. Pendientes

`TheoryOfInterest_3ed_PorIdentificar.pdf` (659 págs, escaneo sin texto): probable Kellison 3e, sin confirmar sin OCR. Acción: el usuario confirma autor/edición (portada visible al abrirlo) o se reclasifica; utilidad esperada baja para el MVP en cualquier caso.

## 11. Renombrados

20/20 renombrados a convención estable (sin espacios/acentos), con SHA-256 verificado antes y después de cada movimiento; log completo en `manifests/rename_log.json`. El inbox quedó con solo su `README.md`.

## 12. Riesgos de licencia

**Ningún archivo llegó con procedencia declarada.** Seis son escaneos y dos PDFs de Hull muestran señales de copias en circulación (metadatos de terceros, "(1)" en el nombre). Todo el material queda **local-only e ignorado por Git** (`.gitignore` actualizado: solo README del inbox y manifests se versionan). Los textos Springer podrían proceder de acceso institucional legítimo (no verificable desde aquí). Ninguna copia local se usa como fuente canónica de contenido hasta que el usuario declare procedencia; las **referencias** bibliográficas (metadatos verificados) sí son citables.

## 13. Qué debe comprar/verificar el usuario

1. Declarar procedencia de Hull 9e (o adquirirlo legalmente — Pearson) si va a usarse como lectura de G2.
2. Confirmar autor/edición del escaneo "Theory of Interest".
3. Siguen pendientes de compra los P0 de v1.1: Politis–Romano 1994, Tsay 3e (caps. 1–3), López de Prado (caps. 7/11/12/14) — estos SÍ bloquean G2/G3, el inbox no los cubre.

## 14. Qué entra a bibliografía canónica

Solo `hull2015options` (P1), citado en `03_BIBLIOGRAPHY.md` §H y trazado en `05_SOURCE_TRACEABILITY.md`. Los 4 P2 quedan como candidatos registrados en el manifest, para incorporarse cuando un documento los use de verdad.

## 15. Qué NO debe usarse como evidencia

Todo lo clasificado como práctica/secundaria/rechazada/no-bibliográfica: chartismo (incluido Murphy, que es contexto de género, no evidencia), cursos, capturas, apuntes sin autor, tesis de estudiante y psicología de trading. En particular, ninguna "estrategia de curso" (order blocks, Wyckoff, Fibonacci, market cipher) puede entrar a O-06/O-07 sin reformularse como hipótesis falsable con costos y protocolo — y hoy no hay ninguna fuente que lo sustente.

## 16. Impacto en G2

Neutro-positivo: Hull 9e refuerza la formación sobre la mecánica del contrato ratificado (D-20) pero **no cambia ninguna decisión**: la hipótesis primaria propuesta (momentum L/S/F con funding como costo) sigue sustentada por la bibliografía cripto de v1.2. El inbox no aporta nada sobre perpetuos, funding, microestructura cripto ni validación — como era de esperar de material de cursos de 2022.

## 17. Próximos pasos

(1) Usuario: revisar PR de esta rama y decidir merge; (2) usuario: procedencias de §13; (3) G2 según `MANUAL_BIBLIOGRAPHY_G2_RECOMMENDATIONS.md`; (4) opcional: OCR del escaneo pendiente si el usuario quiere identificarlo sin abrirlo.
