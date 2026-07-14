> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/DOCS_INDEX.md`.

# Propuestas y recomendaciones — v1.1

> **HISTÓRICO / SUPERADO.** Se conserva para trazabilidad; no usar sus “próximos pasos” como instrucciones actuales. Consultar `AGENTS.md`, `04_OPEN_DECISIONS.md` y `docs/preregistration/`.

**Estado v1.2 (2026-07-12):** documento histórico de la fase v1.1, conservado por trazabilidad. Estado de sus propuestas: PR-01/PR-02 **RESUELTAS** (el usuario ratificó la clase de activo = futuros cripto, D-15; la matriz comparativa ahora es `CRYPTO_FUTURES_DUE_DILIGENCE.md`); PR-05 parcialmente resuelta (BIS reclasificado; descargar la revisión final de dic-2025 sigue propuesto); PR-04→G1/O-18, PR-06→G2, PR-07/PR-08→G3–G4, PR-09→`../architecture/SYSTEM_BLUEPRINT.md` (hecho), PR-10→G4, PR-11→G8, PR-12→O-16, PR-13→O-17, PR-14→G5, PR-15 vigente. La recomendación principal de v1.1 (sesión de Gate 1) **se ejecutó** el 2026-07-12; la vigente vive en `../roadmaps/ROADMAP.md` (G1).

**Autoridad:** ninguna. Este documento no ratifica decisiones; toda propuesta requiere decisión humana explícita salvo que se indique lo contrario.
**Convención por propuesta:** problema → propuesta → beneficio → esfuerzo/costo → riesgos y cómo podría fallar → condición de descarte → decisión humana requerida → prioridad. Todas son reversibles salvo indicación.

## A. Próximo gate

**PR-01 · Sesión de ratificación del Gate 1 · P0**
- **Problema:** todo el diseño (datos, estrategia, costos, riesgo) está bloqueado por O-01…O-05 y O-19; más documentación no lo desbloquea.
- **Propuesta:** una sesión única (~30–60 min) donde el usuario responda por escrito las seis preguntas del Gate 1, registrándose como ADR con fecha.
- **Beneficio:** convierte 19 incógnitas en un espacio de trabajo concreto; evita que un agente elija por defecto.
- **Esfuerzo/costo:** 1 hora del usuario; $0.
- **Riesgos / cómo falla:** respuestas vagas («lo que sea mejor») reabren la ambigüedad; mitigación: PR-02 como insumo estructurado.
- **Descarte:** no aplica; sin este paso el proyecto no avanza con rigor.
- **Decisión humana:** todas las del Gate 1.

**PR-02 · Matriz comparativa de clases de activo · P0 (insumo de PR-01)**
- **Problema:** O-01 pide elegir entre forex, futuros, ETF, acciones, cripto u otras sin una comparación estructurada; hoy la elección sería por familiaridad, el sesgo que el propio expediente prohíbe.
- **Propuesta:** documento de una página por clase con criterios fijos y verificables: disponibilidad de datos point-in-time y su costo, survivorship/delistings, calendario y horario, shorting/apalancamiento permitido, costos típicos (spread/comisión/financiación), acceso paper/shadow desde la jurisdicción del usuario (O-02), riesgos regulatorios, y qué familias de hipótesis habilita. Cripto entra como columna con la etiqueta de ambigüedad O-19.
- **Beneficio:** decisión de Gate 1 informada y auditable; deja rastro de por qué se descartó cada alternativa.
- **Esfuerzo/costo:** 1 sesión de agente con verificación web; $0.
- **Riesgos / cómo falla:** la matriz puede sesgarse hacia datos gratuitos convenientes; mitigación: separar «lo que existe» de «lo que es gratis».
- **Descarte:** si el usuario ya tiene una restricción dura (p. ej. «solo ETF»), la matriz se reduce a esa fila y su due diligence.
- **Decisión humana:** ninguna para construirla; todas para usarla.

## B. Clases de activo

**PR-03 · Regla de descarte documentado · P1** — Problema: v1 mostró lo fácil que una clase (cripto) queda «rechazada» sin autoridad. Propuesta: toda exclusión futura de clase/instrumento exige una fila en `02_DECISIONS.md` con evidencia y firma del usuario; prohibido excluir por omisión. Beneficio: previene repetir H-01. Esfuerzo: nulo (regla). Falla si: se ignora por prisa. Descarte: n/a. Decisión humana: adoptar la regla.

## C. Mercado y datos

**PR-04 · Protocolo de due diligence de proveedor de datos · P1 (tras Gate 1)**
- **Problema:** O-18/O-03 exigen evaluar proveedores sin criterio definido; los datos gratuitos suelen fallar en survivorship, revisiones y timestamps.
- **Propuesta:** checklist reproducible por proveedor: cobertura histórica y point-in-time real, política de revisiones/ajustes, timestamps y zona horaria, huecos, licencia (¿permite almacenar snapshots?), costo, API/rate limits, y un mini-test de calidad automatizable (duplicados, orden, DST, cierres faltantes).
- **Beneficio:** convierte «me suena que Yahoo sirve» en una decisión medida.
- **Esfuerzo/costo:** plantilla en 1 sesión; ejecutar por proveedor ~1–2 h; costo de suscripciones según Gate 1 (puede ser $0–50 USD/mes).
- **Falla si:** el mini-test usa la propia fuente como verdad; mitigación: contraste cruzado entre ≥2 fuentes.
- **Descarte:** si el usuario aporta datos institucionales ya auditados.
- **Decisión humana:** presupuesto (O-03) y proveedor final (O-18).

**PR-05 · Descargar la revisión final del BIS (dic. 2025) · P2** — Problema: el expediente tiene la publicación preliminar de sep. 2025 (H-02). Propuesta: cuando FX sea relevante (o de una vez, costo ≈ 0), descargar del BIS los datos finales publicados con el *Quarterly Review* de dic. 2025, añadir fila al manifest y nota de diferencias. Beneficio: elimina el riesgo de citar cifras revisadas. Falla si: se cita la preliminar como final (ya mitigado por renombrado). Descarte: FX descartado en O-01. Decisión humana: ninguna.

## D. Hipótesis

**PR-06 · Criterios de selección de hipótesis (antes de ver datos) · P1**
- **Problema:** O-06/O-07 piden una hipótesis falsable; elegirla después de explorar datos contamina el proceso (grados de libertad del investigador, ya señalados en `00_AUDIT_REPORT.md`).
- **Propuesta:** fijar por escrito, antes de descargar datos del mercado elegido, los criterios de puntuación: mecanismo económico plausible, falsabilidad concreta (qué observación la mata), datos alcanzables con presupuesto, sensibilidad esperada a costos, complejidad de implementación, y riesgo de multiplicidad (cuántas variantes «naturales» tiene).
- **Beneficio:** la elección entre tendencia/pairs/otra deja de depender de la familiaridad del agente.
- **Esfuerzo/costo:** 1 sesión; $0. **Falla si:** los criterios se redactan ya conociendo al candidato favorito; mitigación: escribirlos antes de PR-02 si es posible.
- **Descarte:** n/a. **Decisión humana:** pesos de los criterios y elección final (O-06/O-07).

## E. Backtesting

**PR-07 · Golden datasets sintéticos · P1 (previo a cualquier backtester)**
- **Problema:** un backtester defectuoso «encuentra» alpha; D-12 exige semántica temporal correcta pero no hay forma de probarla sin referencia.
- **Propuesta:** suite de series sintéticas con propiedades conocidas: random walk (el backtester no debe hallar ventaja neta de costos), AR(1) con φ conocido, par cointegrado sintético con ruptura programada, serie con hueco/DST/corporate action simulada. Toda herramienta de backtest (propia o librería) debe pasar la suite antes de tocar datos reales.
- **Beneficio:** detecta lookahead, off-by-one y fills imposibles con costo casi nulo; es el «parity test» que D-12 pide.
- **Esfuerzo/costo:** 1–2 sesiones de implementación (es código de validación permitido, no trading); $0.
- **Falla si:** la suite solo cubre casos felices; mitigación: incluir casos adversos (huecos, duplicados, retornos extremos).
- **Descarte:** n/a. **Decisión humana:** ninguna para construirla; D-12 sigue abierto para el stack.

**PR-08 · Registro de trials append-only · P1** — Problema: DSR/PBO son insalvables si el conteo de trials es incompleto (notas P0). Propuesta: diseño (no implementación aún) de un trial registry con hash encadenado: cada configuración probada, incluso descartada a mano, queda registrada con timestamp, config, semilla y resultado; el N de DSR/MinBTL sale de ahí, no de memoria. Beneficio: multiplicidad auditable. Esfuerzo: diseño 1 sesión. Falla si: los análisis exploratorios "informales" se hacen fuera del registro; mitigación: regla de que todo notebook cuenta. Descarte: n/a. Decisión humana: presupuesto de ensayos (O-13).

## F. Arquitectura

**PR-09 · Mapa de puertos y adaptadores mínimo · P1** — Problema: D-03/D-07 fijan principios sin un mapa concreto; el riesgo es sobre-abstraer antes de conocer el mercado. Propuesta: un diagrama de una página: núcleo puro (señal→cartera→riesgo) sin I/O; puertos de datos, reloj, ejecución simulada y persistencia; adaptadores que se deciden tras O-18. Nada de código productivo. Beneficio: Codex podrá implementar sin reinterpretar. Esfuerzo: 1 sesión. Falla si: el diagrama congela interfaces prematuramente; mitigación: marcar cada puerto como borrador hasta Gate 2. Descarte: n/a. Decisión humana: ninguna aún.

## G. Validación

**PR-10 · Threat model de leakage · P1**
- **Problema:** el expediente lista riesgos de leakage dispersos (auditoría §6.2); no existe una lista de verificación única que el protocolo confirmatorio deba superar.
- **Propuesta:** documento corto enumerando cada vector con su prueba: ffill sobre cierres, ajustes ex post, revisiones del proveedor, timezone/DST, selección de universo con información futura, solapamiento label/feature, benchmark elegido ex post, cortes fijados mirando la historia. Cada vector → prueba automatizable o control de proceso.
- **Beneficio:** convierte las advertencias en compuertas verificables del futuro protocolo.
- **Esfuerzo/costo:** 1 sesión; $0. **Falla si:** se convierte en ritual sin ejecución; mitigación: cada vector referencia la prueba concreta que lo cubre.
- **Descarte:** n/a. **Decisión humana:** ninguna.

**PR-11 · Separación exploratorio/confirmatorio con evidencia prospectiva · P2** — Problema: el holdout 2021–2026 no es ciego y ya se reconoce como tal. Propuesta: además del test reservado, definir shadow mode como registro prospectivo firmado (hash + timestamp de cada decisión simulada antes de observar el resultado); es la única evidencia genuinamente fuera de la historia conocida. Beneficio: evidencia incremental barata y honesta. Esfuerzo: diseño 1 sesión; ejecución continua. Falla si: se interpreta como validación económica (no lo es; sigue sin costos reales de ejecución). Descarte: n/a. Decisión humana: O-12 y apertura del test (usuario).

## H. Riesgo

**PR-12 · Plantilla de límites con unidades y procedencia · P2** — Problema: D-11 retiró los números heredados; cuando el usuario fije límites, el error típico es mezclar unidades (vol diaria vs anualizada; bruto vs neto). Propuesta: plantilla que obliga a declarar, por límite: métrica, estimador, ventana, unidades, signo, frecuencia de evaluación, acción al violarse y procedencia de la cifra. Beneficio: previene los errores de signo/unidad que la auditoría §13.5 anticipa. Esfuerzo: media sesión. Falla si: se llena con valores por defecto (prohibido: cada celda exige justificación). Descarte: n/a. Decisión humana: los valores (O-15/O-16).

## I. Paper/shadow

**PR-13 · Taxonomía de fallos operativos antes de elegir broker · P2** — Problema: O-17 pide definir degradación/pausa sin haber elegido proveedor; hacerlo después acopla la seguridad a una API concreta. Propuesta: taxonomía abstracta (datos obsoletos, duplicados, desconexión, reloj desviado, estado inconsistente, fill parcial simulado) con respuesta segura por defecto (pausar y reconciliar), que luego se mapea al proveedor elegido. Beneficio: D-07 se vuelve implementable sin reinterpretación. Esfuerzo: 1 sesión. Falla si: la taxonomía omite fallos específicos del venue real; mitigación: revisión tras O-18. Decisión humana: tolerancias (O-17).

## J. Portafolio profesional

**PR-14 · Resultados negativos como entregable de primera clase · P2** — Problema: D-01 promete publicar trials fallidos, pero sin formato definido acabarán en un log ilegible. Propuesta: plantilla de "informe de resultado negativo" (hipótesis, protocolo, resultado, por qué se rechaza, qué se aprendió) y un índice de experimentos en el README. Beneficio: es exactamente lo que diferencia un portafolio profesional de un backtest bonito. Esfuerzo: media sesión. Falla si: nadie la usa; mitigación: el gate de cierre de cada experimento exige el informe. Decisión humana: ninguna.

## K. Extensiones v2/v3

**PR-15 · Diferido explícitamente · P2:** Reality Check/SPA solo cuando exista un universo de reglas preinscrito (sus insumos hoy no existen); shrinkage de covarianza (Ledoit–Wolf) solo si el portafolio es multiactivo; modelo de impacto (Almgren–Chriss) solo con mercado y escala definidos; cualquier ML solo con contrato de validación previo. Beneficio: evita completitud ornamental. Decisión humana: ninguna hasta que las precondiciones existan.

---

## RECOMENDACIÓN PRINCIPAL DE CLAUDE CODE

**El mejor siguiente paso no es escribir más documentos ni programar: es la sesión de ratificación del Gate 1 (PR-01), alimentada por la matriz comparativa de clases de activo (PR-02), resolviendo en la misma sesión la ambigüedad de criptoactivos (O-19).**

Razones: (1) las 19 preguntas abiertas bloquean toda decisión de datos, costos, riesgo y estrategia — ningún agente puede resolverlas sin usurpar autoridad; (2) el costo es una hora del usuario frente a semanas de trabajo condicionado; (3) el expediente ya alcanzó el punto de rendimientos decrecientes de la documentación (riesgo residual §9.4 de `06`); (4) mientras tanto, las únicas tareas de agente con valor no bloqueado son PR-02 (matriz), PR-07 (golden datasets) y la adquisición manual de Politis–Romano 1994/Tsay/López de Prado por parte del usuario.

Esto es una propuesta; no ratifica ninguna decisión.
