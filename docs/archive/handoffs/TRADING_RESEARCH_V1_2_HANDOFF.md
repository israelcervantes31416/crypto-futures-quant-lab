> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `AGENTS.md`.

# Handoff — investigación v1.2 (expediente listo para primer commit)

> **HISTÓRICO / SUPERADO.** Conservado como evidencia de entrega v1.2. Sus próximos pasos ya no son vigentes; el estado operativo vive en `AGENTS.md` y el paquete G2 en `docs/preregistration/`.

**Fecha:** 2026-07-12 · **Autosuficiente:** se entiende sin el chat. Proyecto: `C:\Users\israe\OneDrive\Escritorio\Trading`.

> **Nota posterior (misma fecha):** G0 cerrado; **G1 RATIFICADO y FUSIONADO a `main`** (tag `g1-ratified`); auditoría bibliográfica manual fusionada; consolidación experta en `research/consolidation-expert-context` (handoff más reciente: `docs/history/CHANGELOG_POST_G1.md`). Nota original de rama (D-20 perpetuo lineal USDT · D-21 Binance condicionado/OKX fallback · D-22 4h+daily), pendiente de merge/PR a `main` por decisión del usuario. Ratificación: `../decisions/G1_RATIFICATION_TEMPLATE.md`; paquete: `../decisions/G1_DECISION_PACKET.md`.

## 1. Qué es este proyecto y dónde está

Investigación previa a un sistema de trading cuantitativo de **futuros de criptomonedas** en Python (valor: metodología, reproducibilidad, riesgo controlado; sin promesa de rentabilidad). Tras v1 (Codex), v1.1 (revisión independiente) y v1.2 (esta fase), el expediente queda: decisiones humanas registradas, carpeta depurada y preparada para Git, due diligence de mercado completada y roadmap por gates. **Sin trading implementado; dinero real bloqueado; producción condicionada a G9/G10.**

## 2. Estado recibido y verificación

v1.1 verificado íntegro antes de cambios (PASS reproducido: 29 refs, 18 descargas, 14 ADR, 6 notas, 19 abiertas; respaldos y PDF originales con hash correcto; sin Git).

## 3. Decisiones humanas registradas (2026-07-12) — registro canónico en `02_DECISIONS.md`

| ADR | Contenido | Estado |
|---|---|---|
| D-15 | clase de activo = derivados/futuros cripto; LONG/SHORT/FLAT; **O-19 resuelta** (el «ignora esto» no excluía cripto/exchanges/APIs) | RATIFICADA |
| D-16 | subtipo de contrato (perp/dated, lineal/inverso, margen) | ABIERTA (O-20); candidato: perpetuo lineal |
| D-17 | jurisdicción declarada: México; verificación oficial fechada por venue; sin asesoría legal | RATIFICADA |
| D-18 | presupuesto ≤1,000 MXN/mes (≈57 USD al 17.4963 MXN/USD de 2026-07-12); libros aparte | RATIFICADA |
| D-19 | 40 h/semana; producción solo con gate futuro y mandato explícito; dinero real prohibido ahora | RATIFICADA |
| D-08 | antigua decisión de mercado | SUSTITUIDA por D-15/D-16 (texto conservado) |

## 4. Resultados de la investigación v1.2 (consulta 2026-07-12)

- **Contratos:** matriz completa en `docs/research/CRYPTO_FUTURES_DUE_DILIGENCE.md` §1; el perpetuo lineal minimiza la complejidad de simulación honesta (sin roll/convexidad; funding discreto descargable); liquidaciones se evalúan con mark price.
- **Exchanges (residente MX):** §2 — Binance principal propuesto (única verificación formal pendiente: lista oficial de países requiere sesión → tarea del usuario), OKX alterno (elegibilidad MX verificada directo), Bybit+Deribit para auditoría cruzada de datos, Kraken demo de respaldo, Coinbase descartado por ahora (elegibilidad no verificada). Fees base típicos 0.02/0.05; Deribit cambia esquema 2026-08-01.
- **Datos:** §3 — MVP a $0 con Binance Data Vision (+Bybit/OKX) incluyendo funding/OI; hueco: liquidaciones históricas (solo Tardis ~$700/mes) → recolector propio read-only propuesto desde G3; auditoría cruzada con muestras gratuitas de Tardis (día 1 de mes).
- **Frecuencia:** `docs/research/MVP_STRATEGY_AND_FREQUENCY.md` — propuesta 4h primaria + daily secundaria; scalping NO para MVP (requiere L2 fuera de presupuesto), reevaluable en v2 con dataset propio.
- **Estrategia (propuesta, no ratificada):** momentum L/S/F sobre perpetuo BTC 4h con funding como costo de primer orden; baselines FLAT/LONG-permanente/señal-sin-filtros; ablaciones registradas; carry/funding como familia v2. Función objetivo: alternativas comparadas para O-11 (win rate ≠ esperanza).
- **Arquitectura:** blueprint de 21 componentes (`docs/architecture/SYSTEM_BLUEPRINT.md`), modelo de costos (16 costos × datos), política de leverage (salida restringida del risk engine; **ningún multiplicador numérico fijado**).
- **Roadmap:** `docs/roadmaps/ROADMAP.md` G0–G10 con horas a 40 h/sem y tres planes; G9/G10 fuera de esta fase.

## 5. Carpeta y Git

- Raíz: 6 Markdown canónicos + `references.bib` + `.gitignore`/`.gitattributes`; histórico en `docs/`; 11 movimientos con hash (log en `docs/audit/v1_2/_moves_log.json`); nada destruido; 4 respaldos inmutables (`_baseline_original_*`, `_pre_claude_review_*`, `_archive_deprecated_*`, `_pre_v12_cleanup_20260712_081325/`).
- Secretos: 0; sin credenciales, `.env` ni endpoints live; único `.py`: el validador read-only.
- Bibliografía: 52 refs BibTeX; 25 descargas locales con SHA-256 (los PDF **no** entran a Git; política en `bibliografia/REDISTRIBUTION_POLICY.md`); bandeja `user_provided/inbox/` para libros del usuario con flujo de auditoría.
- **`git init` y primer commit: acción del usuario** (recomendado: repo privado; mensaje sugerido `investigación v1.2 — expediente congelado pre-implementación`, tag `v1.2`). Ningún agente lo ejecuta. Checklist completo: `docs/audit/v1_2/PRE_COMMIT_CLEANUP_REPORT.md`.

## 6. Validación (reproducible)

```powershell
$env:PYTHONIOENCODING='utf-8'
python .\bibliografia\validate_research.py
```
Esperado: `PASS: 52 BibTeX entries; 52 cited keys; 25 downloads; 19 ADR; 6 P0 notes; 20 decision rows (6 resolved)` (código 0). Veredicto documentado: **PASS WITH WARNINGS** — advertencias en `docs/audit/v1_2/VALIDATION_REPORT_RESEARCH_V1_2.md` (Politis-1994/Tsay/LdP pendientes de compra; confirmación formal de Binance-MX manual; 10 preprints de descarga manual; fees = instantánea 2026-07-12).

## 7. Lo que el usuario debe hacer ahora (en orden)

1. **Ratificar G1** en `04_OPEN_DECISIONS.md`: O-20 (contrato; candidato: perpetuo lineal USDT), O-18 (venue+datos; candidato: Binance con confirmación formal MX, alterno OKX; plan de datos $0), O-09 (frecuencia; candidato: 4h+daily).
2. `git init` + primer commit (privado) según checklist pre-commit.
3. Descargas manuales gratuitas (10 preprints SSRN/ACM/IOSCO → `bibliografia/user_provided/inbox/`) y compras P0 pendientes de v1.1: Politis–Romano 1994, Tsay caps. 1–3, López de Prado caps. 7/11/12/14.
4. Después de G1: G2 (hipótesis preinscrita) → G3 (datos+golden datasets; primer código read-only) según roadmap.

## 8. Reglas que ningún agente puede romper

Dinero real prohibido; producción solo con mandato nuevo (G9/G10); ninguna decisión de usuario se ratifica por agentes (contrato, venue, frecuencia, estrategia, capital, límites, apalancamiento numérico, grid, splits, apertura del test); respaldos y `docs/source_material/` intocables; toda verificación factual de venue/fees/elegibilidad se fecha y se revalida antes de G7/G9.
