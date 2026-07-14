# Roadmap por gates — trading cuantitativo de futuros cripto

**Versión:** v1.2 · 2026-07-12 · **Capacidad planificada:** ~40 h/semana (D-19).
**Regla:** ningún gate se salta ni se cierra sin sus criterios de salida; la velocidad se gana en paralelo dentro del gate, no eliminando compuertas. Horas = esfuerzo estimado, no promesa de calendario.

## Vista general

| Gate | Objetivo | Autoridad de cierre | Horas est. (rec.) |
|---|---|---|---|
| G0 | Expediente v1.2 congelado y primer commit | usuario | **CERRADO** (repo privado, tag `v1.2`) |
| G1 | Contrato, venue/datos y frecuencia ratificados | usuario | **CERRADO** (2026-07-12; D-20/D-21/D-22; fusionado a `main`, tag `g1-ratified`) |
| G2 | **READY_FOR_HUMAN_RATIFICATION / NO ABIERTO**: paquete preparado; hipótesis/universo/protocolo sin ratificar ni congelar | usuario | 20–30 |
| G3 | **BLOQUEADO**: datos verificados + golden datasets + contratos temporales; requiere autorización humana separada después del cierre/freeze de G2 | Claude Code audita; usuario autoriza | 40–60 |
| G4 | Backtester con costos/funding/liquidación verificado | auditoría adversarial | 60–90 |
| G5 | Baseline + hipótesis primaria evaluadas (exploratorio) | usuario | 40–60 |
| G6 | Validación (multiplicidad, sensibilidad) + test bloqueado de una apertura | usuario (única apertura) | 30–50 |
| G7 | Testnet: simulador vs testnet reconciliados | usuario | 30–50 |
| G8 | Shadow prospectivo firmado (sin órdenes) | usuario | 20–30 + calendario |
| G9 | Revisión de producción (seguridad, límites, procedimientos) | **mandato humano nuevo** | fuera de esta fase |
| G10 | Producción limitada | **proyecto separado autorizado** | fuera de esta fase |

## Detalle por gate

### G0 — Expediente y repositorio (ahora)
- **Entradas:** expediente v1.2 validado. **Entregables:** este expediente + `.gitignore`/`.gitattributes` + política bibliográfica; el usuario ejecuta `git init` + primer commit (los agentes no lo hacen: decisión humana).
- **Pruebas:** validador v1.2 PASS; escaneo de secretos limpio. **Salida:** commit inicial etiquetado. **Rollback:** respaldos `_pre_*`. **Riesgo:** subir material no redistribuible → mitigado por `.gitignore` y política.

### G1 — Mercado concreto (O-20, O-18, O-09)
- **Entradas:** matrices de `docs/research/CRYPTO_FUTURES_DUE_DILIGENCE.md` y comparación de frecuencias. **Entregables:** ADR de contrato (D-16 cerrada), venue primario+alterno, plan de datos $0, frecuencia primaria/secundaria.
- **Pruebas:** verificación fechada de elegibilidad para México del venue elegido. **Salida:** tres ADR ratificados por el usuario. **Riesgos:** elegir venue sin testnet utilizable; términos cambiantes → revalidar antes de G7.

### G2 — Hipótesis y universo (O-06, O-07, O-08)
- **Entradas:** comparación de familias; bibliografía cripto. **Entregables:** UNA hipótesis falsable preinscrita (documento con hash), universo point-in-time por regla, presupuesto inicial de trials (O-13 preliminar).
- **Estado 2026-07-14:** plantilla y paquete preparados sin resultados. Ratificación, freeze versionado y autorización de G3 son actos separados; solo el último, mediante registro humano externo, permite la transición. G3 permanece bloqueado.
- **Pruebas:** la preinscripción especifica qué observación falsaría la hipótesis. **Salida:** ratificación del usuario. **Riesgo:** hipótesis vaga que todo lo explica → rechazo en revisión adversarial.

### G3 — Datos y fixtures (primer código; read-only)
- **Entregables:** descarga masiva verificada por checksums (Data Vision + fuente de auditoría cruzada), esquema/contratos temporales documentados, golden datasets sintéticos (PR-07), recolector en vivo de liquidaciones/top-of-book (read-only, sin órdenes) si se ratifica su VPS (≤ presupuesto D-18).
- **Pruebas:** completeness, duplicados, orden, UTC, huecos documentados; cruce Binance-bulk vs API; muestras Tardis del día 1 como verificación independiente. **Salida:** informe de calidad de datos. **Rollback:** datos regenerables desde fuentes. **Riesgo:** huecos históricos de funding/OI → documentar cobertura real antes de G5.

### G4 — Backtester honesto
- **Entregables:** motor con reloj único, costos (`COST_MODEL_SPEC.md`), funding por intervalo oficial, liquidación por mark price y tiers, TrialRegistry append-only.
- **Pruebas:** golden datasets (estrategia nula termina en −Σcostos; sin lookahead; liquidaciones replican ejemplos oficiales del venue); parity test contra una implementación de referencia simple. **Salida:** auditoría adversarial del motor. **Riesgo:** fills optimistas → simulador conservador por defecto.

### G5 — Baseline e hipótesis (exploratorio)
- **Entregables:** baselines (cash, buy-and-hold BTC, señal permanente), hipótesis primaria evaluada neta de costos/funding, ablaciones registradas como trials.
- **Pruebas:** identidad P&L; sensibilidad a costos y ventanas; subperiodos. **Salida:** decisión del usuario: continuar/replantear/abandonar (un resultado negativo bien documentado también cierra el gate). **Riesgo:** iterar contra el mismo histórico sin registrar → TrialRegistry obligatorio.

### G6 — Validación y test bloqueado
- **Entregables:** análisis de multiplicidad (DSR/PBO con N del registro, si sus supuestos aplican), protocolo confirmatorio congelado con hash, test reservado de UNA apertura autorizada por el usuario.
- **Pruebas:** el test no se reutiliza; log de acceso. **Salida:** informe confirmatorio (positivo o negativo). **Riesgo:** holdout contaminado — reconocido: la historia es conocida; el shadow (G8) aporta la evidencia genuinamente prospectiva.

### G7 — Testnet
- **Entregables:** adapter de testnet (primer código con I/O de venue; credenciales de testnet fuera del repo), reconciliación simulador↔testnet, catálogo de divergencias (fills, latencia, rechazos).
- **Pruebas:** desconexión, duplicados, reinicio, datos stale (O-17). **Salida:** informe de fidelidad del simulador. **Riesgo:** testnet poco representativo → documentar diferencias conocidas del venue.

### G8 — Shadow prospectivo
- **Entregables:** registro firmado (hash+timestamp) de decisiones simuladas ANTES de observar resultados, sin enviar órdenes; N semanas definidas ex ante por el usuario.
- **Salida:** evidencia prospectiva evaluada contra lo esperado. **Riesgo:** parar el reloj cuando va mal → calendario preinscrito.

### G9/G10 — Producción (fuera de esta fase)
- Requieren mandato humano nuevo, revisión de seguridad independiente, límites ratificados (O-16), procedimientos operativos, credenciales segregadas y despliegue deny-by-default (D-19). Ningún trabajo de G0–G8 los autoriza implícitamente.

## Tres planes (mismas compuertas, distinto paralelismo)

- **Acelerado (~9–11 semanas hasta fin de G6):** solapa G3/G4 y corre G5 con una sola hipótesis; riesgo: deuda de pruebas si G4 se apresura — los criterios de salida no se relajan.
- **Recomendado (~12–16 semanas hasta fin de G6, +4–8 para G7–G8):** G1–G2 en la primera quincena; G3–G4 secuenciales con auditoría; G5–G6 con presupuesto de trials cerrado.
- **Conservador (~18–22 semanas):** añade réplica independiente del backtester (parity doble) y ventana de shadow más larga antes de cualquier conversación de G9.

**Dependencias duras:** G1→G2→G3→G4→G5→G6→G7→G8; nada de G7+ empieza sin cerrar G6.
