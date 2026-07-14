> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/DOCS_INDEX.md`.

# Reporte de validación — fase G1 (paquete de decisión)

**Fecha:** 2026-07-12 · **Rama:** `gate/g1-market-contract-venue` · **Commit base:** `429516f` (tag `v1.2`; HEAD igual a `main` y a `origin/*` al iniciar) · **Sin commits nuevos en esta fase** (el commit del gate lo hará el usuario).

## Verificación inicial

- `git branch --show-current` → `gate/g1-market-contract-venue` ✔ · árbol limpio al iniciar ✔ · `git log -3` → HEAD = `429516f` con tag `v1.2` ✔
- Validador al iniciar: FAIL por un único check propio obsoleto («no debe existir `.git`», escrito en la era pre-commit). Corregido a su inverso (G0 cerrado ⇒ el repo DEBE existir); tras el ajuste: **PASS** reproducible:
  `PASS: 52 BibTeX entries; 52 cited keys; 25 downloads; 19 ADR; 6 P0 notes; 20 decision rows (6 resolved)`

## Archivos creados

- `docs/decisions/G1_DECISION_PACKET.md` — matrices O-20/O-18/O-09, recomendación principal + alternativas conservadora/agresiva, riesgos, fuentes con vigencia, impactos, checklist G1→G2.
- `docs/decisions/G1_RATIFICATION_TEMPLATE.md` — plantilla que solo el usuario puede llenar/firmar.
- `docs/audit/g1/G1_VALIDATION_REPORT.md` — este reporte.

## Archivos modificados (ninguno ratifica decisiones)

- `04_OPEN_DECISIONS.md` — filas O-20/O-18/O-09 ahora referencian el paquete G1; nota "[G1 en curso]".
- `README.md` — sección "Próximo gate" apunta al paquete y la plantilla; registra G0 cerrado.
- `docs/history/TRADING_RESEARCH_V1_2_HANDOFF.md` — nota histórica de rama, archivada tras G1.
- `bibliografia/validate_research.py` — único cambio: check de `.git` invertido (obsoleto tras G0). Sigue read-only.
- `02_DECISIONS.md` — **intencionalmente sin tocar** (solo se actualiza tras la plantilla firmada).

## Revalidación con fuentes oficiales (2026-07-12)

- **Re-verificado directo hoy:** OKX Risk & Compliance Disclosure (MX no restringido; derivados AU/KR/UK; el texto difiere de la matriz v1.2 → confirma riesgo de cambio y obligación de revalidar); Binance testnet USDS-M (`demo-fapi.binance.com` / `demo-fstream.binance.com`); Binance Data Vision vía API S3, carpeta a carpeta (`klines`, `trades`, `aggTrades`, `markPriceKlines`, `indexPriceKlines`, `premiumIndexKlines`, `fundingRate` mensual, `metrics`, `bookDepth`, `bookTicker`).
- **Bloqueado hoy → VERIFICACIÓN HEREDADA de v1.2 (fechada):** Bybit restricted countries (ECONNRESET), Deribit restricted/fees (403), Binance fee schedule (exige login). Todas marcadas para revalidación al ratificar y antes de G7/G9.
- **Sin verificar formalmente (tarea del usuario):** aceptación de México en la lista oficial de países prohibidos de Binance (requiere sesión).

## Cumplimiento de restricciones

- Sin código de trading (único `.py`: validador read-only, verificado por el propio validador) ✔ · sin credenciales/secretos (escaneo del validador: 0) ✔ · sin conexión API de trading, sin descargas masivas, sin backtest/testnet/optimización ✔ · sin `git commit`/merge/PR ✔ · `02_DECISIONS.md` sin ratificaciones ✔

## Estado de git al cierre de la preparación del paquete

Rama `gate/g1-market-contract-venue`; el paquete quedó commiteado por el usuario como `1e53fff` y pusheado a `origin`.

---

# Complemento — Ratificación formal G1 (2026-07-12)

**Autoridad:** el usuario (Israel Cervantes) revisó el paquete y autorizó expresamente registrar la ratificación en esta rama. **Commit base:** `1e53fff`.

## Decisiones ratificadas

- **O-20 → D-20:** perpetuo lineal USDT-margined, isolated margin conceptual; alternativa documentada USDC.
- **O-18 → D-21:** Binance principal **condicionado** a verificación manual de elegibilidad MX (fallback automático: OKX); datos oficiales gratuitos como fuente primaria; auditoría cruzada OKX/Bybit/Deribit; Tardis solo post-G4/G5.
- **O-09 → D-22:** 4h primaria, daily secundaria; 1h/15m/5m/scalping excluidas del MVP; scalping solo reabrible en v2 (datos propios ≥3–6 meses + presupuesto + microestructura realista + G5 cerrado + nueva ratificación).

## Archivos modificados en la ratificación

`docs/decisions/G1_RATIFICATION_TEMPLATE.md` (llenada y firmada), `02_DECISIONS.md` (D-20/D-21/D-22 nuevos; D-16 cerrada; lista de pendientes actualizada), `04_OPEN_DECISIONS.md` (O-20/O-18/O-09 → RESUELTAS; O-06…O-14 reagrupadas hacia G2; próximo gate G2), `README.md` (estado G0 cerrado/G1 ratificado en rama; próximo gate G2), `01_EXECUTIVE_SUMMARY.md` (consistencia), `docs/roadmaps/ROADMAP.md` (G0 CERRADO, G1 RATIFICADO EN RAMA), `docs/history/TRADING_RESEARCH_V1_2_HANDOFF.md` (nota histórica), `bibliografia/validate_research.py` (esperados: 22 ADR, ≥9 resueltas), este reporte.

## Cumplimiento

Sin código de trading, sin credenciales, sin endpoints live, sin datos masivos, sin tocar respaldos, sin tocar `main`, sin merge/PR. **Ningún venue aprobado para live trading; dinero real prohibido.**

## Validación final y git

- Validador: `PASS: 52 BibTeX entries; 52 cited keys; 25 downloads; 22 ADR; 6 P0 notes; 20 decision rows (9 resolved)`.
- Commit de ratificación: `G1: ratificar contrato venue datos y frecuencia` en `gate/g1-market-contract-venue` (hash: ver `git log -1`).
- **Push: PENDIENTE de ejecución por el usuario.** Tres intentos automatizados se colgaron porque el remoto HTTPS exige el prompt interactivo del credential manager de Windows, no disponible en sesión no interactiva (diagnóstico: `fatal: could not read Username for 'https://github.com'` con prompts desactivados). Comando para el usuario desde su terminal: `git push`. Merge/PR a `main`: pendiente, decisión del usuario.
