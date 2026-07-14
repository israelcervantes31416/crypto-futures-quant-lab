> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/DOCS_INDEX.md`.

# 00_AUDIT_REPORT.md - Auditoría documental inicial

**Versión:** 1.0  
**Fecha de auditoría:** 2026-07-11  
**Alcance:** seis archivos iniciales; revisión textual completa y revisión visual de 32 páginas PDF.  
**Estado:** [HECHO] FASE A completada antes de alterar los documentos principales.

## 1. Inventario y protección

El proyecto se localizó por nombre de archivo en `C:\Users\israe\OneDrive\Escritorio\Trading`. La carpeta no era un repositorio Git. No se inicializó Git. Antes de cualquier modificación se creó `_baseline_original_20260711_111802/` con copia íntegra de los seis originales.

| Archivo | Tamaño original | SHA-256 del respaldo | Propósito aparente |
|---|---:|---|---|
| `01_EXECUTIVE_SUMMARY.md` | 4,910 B | `B4555CD9071648471F24D84C03F54C7245EB7368D58D37AD75903B408C60A387` | Resumen del alcance y configuración propuesta |
| `02_DECISIONS.md` | 18,234 B | `BDB37D1FE19A87484D7BEC654B4D195F8332D20AD3CB6064EDE4CF693FF02DFA` | Registro de decisiones y parámetros del diseño |
| `03_BIBLIOGRAPHY.md` | 22,893 B | `465CDD8ACA40502EE8B156CB42FA39522267E02544941C55DB38460253CE1F7C` | Bibliografía comentada y asignación operativa |
| `references.bib` | 9,850 B | `AC3D0908692AA16E01BE4BE98CDA72571D7808BD571E2B52626F16631BFF249B` | Base BibTeX inicial no verificada en línea |
| `Marco de investigación a fondo.pdf` | 136,594 B | `6E2045FBBD47F8E10FB72E3E545D947AADA12A0E13CAF6C6831BEB42DA2A5207` | Plantilla genérica de investigación, no específica de trading |
| `MVP Trading Cuantitativo en Python.pdf` | 557,770 B | `2C78635B606E780579456278A84AD35BDF81B72CED5D1A64F852458AE16AC929` | Propuesta de MVP de pairs trading EWA/EWC con Alpaca |

[HECHO] Los PDF originales no se modificarán ni reemplazarán.

## 2. Calidad y madurez por documento

| Documento | Calidad | Madurez | Evaluación conservadora |
|---|---|---|---|
| `01_EXECUTIVE_SUMMARY.md` | Media-alta | Borrador avanzado | Claro y honesto sobre dinero real y sobreajuste, pero presenta una configuración de FX demasiado concreta para decisiones aún no ratificadas. |
| `02_DECISIONS.md` | Alta en estructura; media en evidencia | ADR incompleto | Excelente semilla de trazabilidad y reversión. Confunde propuestas, supuestos y decisiones; varios D-xx fijan mercado, broker, capital, riesgo y grid sin autoridad humana. |
| `03_BIBLIOGRAPHY.md` | Media-alta | Compilación no verificada | Buena selección inicial, pero contiene campos y ecuaciones pendientes, asigna prioridad P0 antes de comprobar acceso/contenido y omite cointegración/microestructura crítica. |
| `references.bib` | Media | No congelable | Sin duplicados evidentes a simple inspección, pero con numerosos `VERIFICAR`, URLs genéricas, campos web incompletos y falta de correspondencia formal con citas Markdown. |
| `Marco de investigación a fondo.pdf` | Baja para este proyecto | Plantilla genérica | Material fuera de dominio. Solo es rescatable la jerarquía de fuentes, la separación hecho/interpretación/recomendación y la planificación por alcance. Incluye Wikipedia como referencia institucional. |
| `MVP Trading Cuantitativo en Python.pdf` | Baja-media | Propuesta no auditable | Tiene arquitectura y revisión adversarial útiles, pero la base empírica es débil, abundan fuentes secundarias y parámetros sin derivación. No puede ser documento canónico. |

## 3. Matriz de contraste Markdown-PDF

| Tema | Markdown actual | PDF actual | Evidencia | Evaluación | Acción |
|---|---|---|---|---|---|
| Objetivo | Portafolio profesional, reproducibilidad, sin rentabilidad prometida | MVP funcional en siete días | Requisito del usuario | [DECISIÓN] Conservar el objetivo profesional | Hacerlo canónico en `01_EXECUTIVE_SUMMARY.md` |
| Dinero real | Excluido; G9 bloqueado | Sugiere una transición futura tras 90 días | Requisito del usuario | [RECHAZADO] La puerta a capital real no pertenece a esta fase ni se deriva de 90 días | Mantener bloqueo explícito sin criterio temporal de desbloqueo |
| Mercado | FX spot propuesto | ETFs estadounidenses | Ninguna ratificación humana aportada | [PENDIENTE DE RATIFICACIÓN] | Reabrir FX, futuros, ETF, acciones y otras alternativas |
| Estrategia | TSMOM provisional | Pairs trading/cointegración declarada principal | Literatura aún por comparar | [PENDIENTE DE RATIFICACIÓN] | Tratar ambas como candidatas; no congelar ninguna |
| Universo | Siete pares USD | EWA/EWC elegidos por historia aparente | Selección retrospectiva no demostrada | [RECHAZADO] EWA/EWC como selección canónica | Definir protocolo ex ante de selección después del mercado |
| Broker/datos | OANDA + Dukascopy; IBKR fallback | Alpaca/IEX | Documentación oficial pendiente y dependencia regional | [PENDIENTE DE RATIFICACIÓN] | Posponer hasta conocer mercado, residencia, datos y cortos |
| Frecuencia | Diaria 17:00 NY para FX | Daily adjusted close para ETF | La frecuencia depende del mercado y del reloj de ejecución | [PENDIENTE DE RATIFICACIÓN] Diaria es razonable para un MVP, no ratificada | Mantener como alternativa reversible |
| Benchmark | Cash, SMA-200, ablación | SPY buy-and-hold único | No existe benchmark universal | [RECHAZADO] SPY como único benchmark | Elegir benchmarks condicionados a mercado y objetivo |
| Costos | Spread medido + sensibilidad + financiación aproximada | 5 bps y 2% borrow fijos | Sin calibración ni datos point-in-time | [VERIFICAR] | Definir modelo y sensibilidad después de seleccionar mercado/datos |
| Validación | Walk-forward, embargo, DSR, PBO, bootstrap; grid 12 | Purging, embargo 1%, DSR/PBO | Fuentes primarias por verificar | Conservar principios; reabrir parámetros y aplicabilidad | No congelar grid, cortes ni umbrales |
| Riesgo | Vol targeting y límites numéricos semilla | ES, 1.5x bruto, 25% cash, kill a 10% | Parámetros no derivados | [PENDIENTE DE RATIFICACIÓN] | Conservar separación de riesgo; retirar límites finales |
| Arquitectura | Señal -> cartera -> riesgo -> ejecución | Separación strategy/risk/execution, DI, idempotencia | Buenas prácticas de ingeniería | [DECISIÓN] Conservar a nivel conceptual | Trazar a módulos y pruebas futuras sin implementar |
| Fallos operativos | Estado degradado y bloqueo por datos obsoletos | Reconciliación, UUID, desconexiones | Requisitos de seguridad operativa | [DECISIÓN] Conservar conceptos | Especificar propiedades, no APIs ni umbrales finales |
| Bibliografía | Predominan artículos, libros y docs oficiales | Predominan blogs, cursos, Wikipedia, Scribd y tutoriales | Política bibliográfica del usuario | [RECHAZADO] PDF como sustento | Sustituir cada fundamento por fuente primaria/oficial |

## 4. Afirmaciones no sustentadas o demasiado fuertes

### 4.1 En los Markdown

- [VERIFICAR] Que OANDA entregue la profundidad histórica, vela diaria y componentes bid/mid/ask requeridos para todos los instrumentos y regiones consideradas.
- [VERIFICAR] Que Dukascopy sea una auditoría cruzada legal, reproducible y comparable en zona horaria y convención de vela.
- [INFERENCIA] Que FX reduzca materialmente el riesgo de ingeniería frente a futuros en el contexto concreto del usuario.
- [INFERENCIA] Que el financiamiento sea de segundo orden frente al spread en una estrategia aún no escogida.
- [VERIFICAR] La afirmación de que los spreads pueden “anular” momentum FX debe acotarse al diseño, universo y periodo de Menkhoff et al.; además ese artículo estudia momentum transversal, no TSMOM.
- [LIMITACIÓN] El periodo 2021-2026 no es un test verdaderamente ciego: ya es conocido por el investigador, se mencionan episodios de 2022 y pudo influir en decisiones. Puede ser holdout operativo, no evidencia independiente perfecta.
- [VERIFICAR] La relación exacta entre embargo, lookback `L`, horizonte de etiqueta y solapamiento; `embargo >= L` no es una regla universal.
- [VERIFICAR] La aplicabilidad y estabilidad de PBO/CSCV con solo 12 configuraciones y el número de bloques propuesto.
- [VERIFICAR] La fórmula y convenciones del DSR: definición de skewness/kurtosis, varianza del Sharpe, frecuencia y tratamiento de `N=1`.
- [LIMITACIÓN] `B0 = cash/flat` no incorpora rendimiento de efectivo ni financiación; su definición dependerá del mercado y moneda de cuenta.

### 4.2 En el PDF de pairs trading

- [RECHAZADO] “EWA/EWC tienen alta cointegración histórica” como criterio de selección: no se presenta estudio point-in-time, universo de candidatos ni corrección por múltiples pruebas.
- [RECHAZADO] “Los ETF están sujetos a dinámicas macroeconómicas que tienden a revertir a la media” como propiedad general.
- [RECHAZADO] “Pairs trading es estrictamente determinista” como argumento de validez; un algoritmo determinista puede estar estadísticamente mal especificado.
- [RECHAZADO] “Market-neutral” y “dollar-neutral” como equivalentes. Neutralidad nominal no demuestra beta, factores, divisa, sector ni neutralidad dinámica.
- [RECHAZADO] SPY como único benchmark para una cartera long-short.
- [VERIFICAR] Afirmaciones sobre exactitud del paper trading de Alpaca, datos IEX gratuitos, fills y supuestos operativos; solo documentación oficial versionada puede sostenerlas.
- [RECHAZADO] Que inspección visual de residuos valide supuestos del ADF; se requieren diagnósticos formales y control de ruptura estructural.
- [RECHAZADO] `Adjusted Close` como solución universal: puede introducir revisiones y requiere datos point-in-time y política explícita de acciones corporativas.
- [VERIFICAR] La formulación de ES paramétrico normal y su idoneidad para colas financieras; Artzner et al. sustenta coherencia, no un estimador operativo universal.
- [RECHAZADO] La frase “validada en este reporte” para G0: la bibliografía del PDF no alcanza ese estándar.

## 5. Parámetros inventados o no justificados

Los siguientes valores no deben convertirse en configuración ni criterio final sin derivación, sensibilidad y ratificación humana:

| Parámetro | Documento | Evaluación |
|---|---|---|
| USD 100,000 de NAV | Markdown y PDF | [SUPUESTO] No es un “estándar institucional” demostrado |
| `lambda = 0.94` EWMA | Markdown | [HECHO] Convención RiskMetrics diaria; [PENDIENTE] idoneidad para el mercado elegido |
| Vol objetivo 10% | Markdown | [SUPUESTO] Requiere objetivo, universo y límites ratificados |
| Límites 3x/0.75x, -2%, -10%, -15%, 36 h | Markdown | [SUPUESTO] Sin calibración ni ratificación |
| Lookbacks 63/126/252, rolling 63, banda 0/0.25 | Markdown | [SUPUESTO] Grid prematuro; no pre-registrado válidamente |
| Cortes 2005/2007/2017/2021/2026 | Markdown | [SUPUESTO] Elegidos con conocimiento histórico; dependen de disponibilidad real |
| Sharpe > 0.3, PBO < 0.5, MaxDD < 2x | Markdown | [SUPUESTO] Criterios sin función de pérdida o potencia definida |
| 50 fechas y tolerancia 3 pips | Markdown | [SUPUESTO] Muestreo/tolerancia sin modelo de medición |
| Slippage 5-10 bps; borrow 2% | PDF | [RECHAZADO] Como cifras fijas no calibradas |
| Ventana 252; entrada z=2; salida z=0; half-life 45 | PDF | [RECHAZADO] Selección heurística no registrada |
| Embargo 1% | PDF | [RECHAZADO] No ligado al solapamiento informacional |
| DSR > 0.95 y ADF p<0.05 | PDF | [RECHAZADO] Umbrales aislados no constituyen criterio suficiente |
| ES95 <= 2.5%, bruto 1.5x, cash 25%, kill 10% | PDF | [RECHAZADO] Límites de riesgo sin autoridad humana |
| Datos obsoletos 60 s; 100% cobertura; 90 días | PDF | [RECHAZADO] No derivados del modo diario, riesgo ni evidencia estadística |

## 6. Riesgos metodológicos

### 6.1 Data snooping y selección

- Selección del mercado, universo, estrategia, señal, estimador de volatilidad, benchmark, ventanas, costes y métricas después de revisar literatura y episodios históricos.
- Selección retrospectiva EWA/EWC sin registrar el conjunto total de pares ensayados.
- Comparación narrativa de familias de estrategia sin protocolo de puntuación previo.
- Riesgo de contar solo las 12 corridas del grid e ignorar decisiones exploratorias anteriores, prototipos, literatura y análisis manuales como grados de libertad del investigador.
- Sesgo de supervivencia/selección actual incluso en FX o ETF: elección de instrumentos líquidos actuales, disponibilidad de series y cambios de composición del producto.
- Publicación y decay: resultados históricos conocidos pueden haber sido arbitrados después de publicarse.

### 6.2 Look-ahead, leakage y datos

- Uso del cierre de `t` con ejecución al mismo cierre; debe imponerse reloj de información y siguiente precio ejecutable.
- Ajustes corporativos revisados ex post, símbolos supervivientes y composición histórica de ETF/índices.
- Normalización, OLS, hedge ratio, volatilidad, covarianza y bandas calculadas con observaciones de evaluación.
- Selección de pares usando todo el periodo antes del walk-forward.
- Fugas por solapamiento entre formación de señal, horizonte de holding/etiqueta y folds.
- Datos corregidos por el proveedor después del snapshot y diferencias de zona horaria/DST.
- Imputación `ffill` de precios o variables que convierta cierres de mercado en observaciones artificiales.
- Uso de spread diario agregado para simular una ejecución puntual no observada.
- Conversión FX o financiación usando tipos publicados después del timestamp de decisión.

### 6.3 Inferencia y medición

- ADF/cointegración con selección múltiple, bajo poder, residuos estimados y rupturas estructurales.
- “Neutralidad” evaluada solo por nocional o hedge ratio estático.
- Sharpe anualizado con retornos dependientes/no normales, horizonte corto y selección múltiple.
- PBO, DSR y bootstrap presentados como salvaguardas suficientes; son diagnósticos condicionados a sus supuestos y al registro completo de trials.
- MaxDD y ES estimados con pocas crisis y sin intervalo de incertidumbre.
- Costos y capacidad no identificables con paper fills.

## 7. Referencias débiles, secundarias o no verificadas

El PDF de pairs trading usa como soporte principal o intermedio Scribd, Wikipedia, Medium, blogs, cursos comerciales, notebooks, ResearchGate, páginas SEO y documentación de terceros. Estas fuentes pueden ayudar a localizar originales, pero no se conservarán como fundamento. En particular se rechazan como soporte académico: Scribd; Wikipedia para DSR/ES; Quantt; IIQF; QuantConnect research; BacktestBase; Towards AI; Medium/Balaena; Quantdare; Grokipedia; QuantStart; QuantInsti; repositorios GitHub y PyPI para afirmaciones teóricas.

[LIMITACIÓN] En el estado auditado, `references.bib` no usaba todavía un mecanismo formal de citas desde los Markdown; por ello “entrada usada/no usada” no podía inferirse de una clave de cita. La fusión normaliza citas explícitas y produce un reporte de consistencia.

## 8. Decisiones conservables, reabribles y humanas

### 8.1 Conservar

- [DECISIÓN] Finalidad profesional y de portafolio; honestidad sobre resultados.
- [DECISIÓN] Solo backtesting, simulación, paper y shadow; dinero real bloqueado.
- [DECISIÓN] Separación conceptual `datos -> señal -> cartera -> riesgo -> ejecución -> reconciliación`.
- [DECISIÓN] Reproducibilidad, snapshots inmutables, hashes, versionado y reloj de información.
- [DECISIÓN] Costos netos obligatorios y análisis de sensibilidad.
- [DECISIÓN] Estados degradados, idempotencia, reconciliación, pruebas de desconexión y fallos operativos.
- [DECISIÓN] Evidencia/inferencia/supuesto/limitación diferenciados y revisión adversarial.
- [DECISIÓN] Test reservado que no se reutiliza para iterar, con la limitación de que no es ciego en sentido fuerte.

### 8.2 Reabrir

- Mercado, instrumentos, universo, frecuencia y calendario.
- Clase de estrategia; TSMOM y pairs trading quedan como alternativas, no elecciones.
- Fuente de datos, broker, disponibilidad regional, cortos y financiación.
- Benchmarks y función de comparación.
- Capital hipotético, vol objetivo y todos los límites de riesgo.
- Grid, número de trials, ventanas, splits, embargo y umbrales de aceptación.
- Backtester propio frente a librería de referencia; stack exacto y versiones.

### 8.3 Ratificación humana obligatoria

- Mercado y estrategia final.
- Capital hipotético y moneda de cuenta.
- Capacidad de cortos/apalancamiento y tolerancia de riesgo.
- Criterios de rechazo/aceptación y apertura del test reservado.
- Cualquier descarte definitivo de una alternativa importante.

## 9. Documento canónico recomendado por tema

| Tema | Documento canónico recomendado | Rol de los PDF |
|---|---|---|
| Alcance y objetivo | `01_EXECUTIVE_SUMMARY.md` | Ninguno salvo contexto histórico |
| Decisiones y reversión | `02_DECISIONS.md` | Fuente de propuestas auditadas, no autoridad |
| Preguntas bloqueantes | `04_OPEN_DECISIONS.md` | Ninguno |
| Política y selección bibliográfica | `03_BIBLIOGRAPHY.md` + `references.bib` | Solo pista para localizar fuentes primarias |
| Procedencia y acceso | `bibliografia/sources_manifest.csv` | Ninguno |
| Fuente -> resultado -> diseño -> prueba | `05_SOURCE_TRACEABILITY.md` | Rescatar semillas verificadas |
| Riesgos y contradicciones | `00_AUDIT_REPORT.md` | Evidencia histórica de decisiones rechazadas |
| Cambios de esta fase | `CHANGELOG_RESEARCH_V1.md` | Ninguno |

## 10. Conclusión de FASE A

[HECHO] Los seis documentos fueron auditados íntegramente. [DECISIÓN] Los Markdown serán la base de consolidación. [RECHAZADO] Ninguno de los PDF será fuente canónica. [PENDIENTE DE RATIFICACIÓN] No existe todavía mercado, instrumento, broker, estrategia, capital, grid ni límite final de riesgo. La siguiente fase debe verificar bibliografía primaria/oficial y registrar acceso, licencia y hash antes de reescribir los documentos principales.
