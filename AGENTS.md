# AGENTS.md — contexto operativo para agentes (Claude Code, Codex y futuros)

**Actualizado:** 2026-07-14 (post-G1; G1 cerrado y ratificado). Punto de entrada operativo único para cualquier agente; léelo completo antes de actuar.

## 1. Qué es este proyecto

Investigación previa a un sistema profesional de trading cuantitativo de **futuros de criptomonedas** en Python. El valor es metodológico (reproducibilidad, honestidad estadística, control de riesgo, resultados negativos documentados). **No se promete rentabilidad y ningún documento puede afirmar que existe alpha.**

## 2. Estado de gates

| Gate | Estado |
|---|---|
| G0 (repo) | CERRADO — repo privado, `main`, tags `v1.2` y `g1-ratified` |
| G1 (contrato/venue/datos/frecuencia) | **CERRADO Y RATIFICADO** (D-20/D-21/D-22; `docs/decisions/G1_RATIFICATION_TEMPLATE.md`) |
| G2 (hipótesis/universo/protocolo) | **G2_READY_FOR_HUMAN_RATIFICATION / NO ABIERTO** — paquete sin ratificar ni congelar en `docs/preregistration/` |
| G3 | **BLOQUEADO** — incluso después del freeze de G2 exige autorización humana separada y registrada |
| G4–G8 | pendientes (`docs/roadmaps/ROADMAP.md`) |
| G9/G10 (producción) | BLOQUEADOS: exigen mandato humano nuevo |

## 3. Decisiones ratificadas (no se alteran sin ADR nuevo firmado por el usuario)

Clase de activo: derivados/futuros cripto, investigación LONG/SHORT/FLAT (D-15). Contrato MVP: **perpetuo lineal USDT-margined, isolated margin conceptual** (D-20). Venue: **Binance condicionado** a verificación manual de elegibilidad de México por el usuario; **fallback automático OKX**; datos oficiales gratuitos como fuente primaria (D-21). Frecuencia: **4h primaria, daily control**; 1h/15m/5m/scalping fuera del MVP (D-22). Jurisdicción declarada: México (D-17). Presupuesto: ≤1,000 MXN/mes, libros aparte (D-18). Dedicación ~40 h/sem; producción condicionada (D-19). Registro completo: `02_DECISIONS.md` (D-01…D-22).

## 4. Prohibiciones vigentes (para TODO agente)

Dinero real; live trading; conexión a APIs de trading; testnet conectado (hasta G7); credenciales/secretos; descargas masivas de datos de mercado (hasta G3); backtests y optimización (hasta G4/G5); entrenar modelos; versionar PDFs privados, libros del usuario o imágenes; copiar texto extenso de fuentes protegidas; ratificar decisiones del usuario (O-xx abiertas); `git push --force`; borrar archivos únicos; tocar respaldos `_*/`.

## 5. Estructura y documentos canónicos (una sola fuente por tema)

```
README.md            → índice operativo          02_DECISIONS.md      → ADR (decisiones)
01_EXECUTIVE_SUMMARY → resumen                   04_OPEN_DECISIONS.md → preguntas abiertas O-xx
03_BIBLIOGRAPHY.md   → bibliografía anotada      05_SOURCE_TRACEABILITY.md → fuente→decisión→módulo→prueba
references.bib       → BibTeX canónico           AGENTS.md            → este archivo
docs/research/       → due diligence + estrategia/frecuencia (CRYPTO_FUTURES_DUE_DILIGENCE, MVP_STRATEGY_AND_FREQUENCY)
docs/architecture/   → SYSTEM_BLUEPRINT (21 componentes), COST_MODEL_SPEC, LEVERAGE_AND_RISK_POLICY
docs/roadmaps/ROADMAP.md · docs/decisions/ (G1) · docs/audit/ (v1, v1.1, v1.2, g1, bibliography_manual)
docs/knowledge/      → DOSSIER de dominio, PLAYBOOK metodológico, READING_LEDGER, G2_READINESS_BRIEF
docs/evidence/       → evidencia sanitizada     docs/preregistration/ → paquete y estado G2
docs/history/        → changelogs, handoffs y propuestas superadas; nunca estado operativo
docs/source_material/ → 2 PDF históricos permitidos
bibliografia/        → manifest de descargas (SHA-256), notes/ (P0) y notes/manual/ (por fuente), REDISTRIBUTION_POLICY
bibliografia/user_provided/ → material local del usuario (NUNCA versionado salvo README/manifests)
_*/                  → respaldos locales inmutables (ignorados)
```

## 6. Jerarquía de fuentes

1) Artículos académicos primarios verificados (Crossref/DOI); 2) libros canónicos; 3) working papers institucionales (BIS/NBER/SSRN/arXiv identificables); 4) documentación oficial de venues (SIEMPRE fechada: cambia); 5) informes oficiales (BIS/FSB/IOSCO). **Nunca autoridad:** blogs, cursos, videos, Telegram/Reddit, chartismo comercial, material sin autor. Los PDFs locales del usuario son local-only; su procedencia debe estar declarada antes de usarlos como contenido. Toda afirmación importante se etiqueta: HECHO / DECISIÓN / INFERENCIA / SUPUESTO / LIMITACIÓN / PENDIENTE.

## 7. Git y flujo de trabajo

- Rama por tarea: `gate/<nombre>`, `bibliografia/<nombre>`, `research/<nombre>`. Nunca trabajar directo en `main`.
- Commit con mensaje imperativo corto; PR a `main`; merge normal (`--merge`), sin rebase ni force-push; borrar rama remota tras merge.
- **Limitación conocida del entorno:** los `git push` desde sesiones de agente fallan (el credential manager exige prompt interactivo). Deja commits locales listos y pide al usuario ejecutar `git push`. `gh` no está instalado y `winget` no está disponible: los PR se crean con el enlace `https://github.com/israelcervantes31416/crypto-futures-quant-lab/pull/new/<rama>`.
- Antes de cada commit: ejecutar `python .\bibliografia\validate_research.py --mode repo` y, cuando existan materiales locales, `--mode local-full`; ambos deben dar PASS o PASS WITH WARNINGS documentado. `git diff --cached --name-only` no debe contener PDFs/imágenes/DOCX privados.

## 8. Validación

`PASS` del validador significa: BibTeX consistente (claves/DOIs únicos, sin huérfanas ni entradas sin uso), manifests con SHA-256 correctos, ADR y notas completos, decisiones abiertas coherentes, estructura esperada presente, sin secretos ni `.py` de trading, raíz limpia. **PASS ≠ corrección metodológica ni contenido leído**: eso vive en auditorías y en `READING_LEDGER.md`.

## 9. Qué leer antes de actuar (orden mínimo)

1) Este archivo; 2) `README.md`; 3) `02_DECISIONS.md` y `04_OPEN_DECISIONS.md`; 4) el documento canónico del tema que vayas a tocar; 5) para G2: `docs/knowledge/G2_READINESS_BRIEF.md` + `MANUAL_BIBLIOGRAPHY_G2_RECOMMENDATIONS.md`.

## 10. Acciones que requieren autorización humana explícita

Resolver cualquier O-xx abierta; cambiar una decisión D-xx ratificada; congelar una preinscripción; **autorizar la transición a G3 mediante un registro separado** (ratificar/freeze no basta); abrir el test bloqueado (una sola vez, G6); pasar a testnet (G7), shadow (G8) o producción (G9/G10); gastar dinero (datos, VPS, libros); publicar cualquier contenido; `git push`/merge cuando la autenticación lo exija.

## 11. "No implementar trading todavía" significa

Hasta que el roadmap lo habilite gate a gate: nada de señales operativas, órdenes, adapters de exchange, WebSockets de trading ni ejecución simulada conectada. El primer código permitido (G3) es read-only: descarga verificada de datos, golden datasets sintéticos y validadores. El backtester llega en G4 con auditoría adversarial; la estrategia se evalúa en G5; el test bloqueado en G6.

**Siguiente acción:** revisión y ratificación humana del paquete G2. No reabrir G0/G1 ni implementar G3 mientras no exista autorización separada.
