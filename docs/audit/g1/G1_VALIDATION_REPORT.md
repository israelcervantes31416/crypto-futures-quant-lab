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
- `docs/handoffs/TRADING_RESEARCH_V1_2_HANDOFF.md` — nota de rama.
- `bibliografia/validate_research.py` — único cambio: check de `.git` invertido (obsoleto tras G0). Sigue read-only.
- `02_DECISIONS.md` — **intencionalmente sin tocar** (solo se actualiza tras la plantilla firmada).

## Revalidación con fuentes oficiales (2026-07-12)

- **Re-verificado directo hoy:** OKX Risk & Compliance Disclosure (MX no restringido; derivados AU/KR/UK; el texto difiere de la matriz v1.2 → confirma riesgo de cambio y obligación de revalidar); Binance testnet USDS-M (`demo-fapi.binance.com` / `demo-fstream.binance.com`); Binance Data Vision vía API S3, carpeta a carpeta (`klines`, `trades`, `aggTrades`, `markPriceKlines`, `indexPriceKlines`, `premiumIndexKlines`, `fundingRate` mensual, `metrics`, `bookDepth`, `bookTicker`).
- **Bloqueado hoy → VERIFICACIÓN HEREDADA de v1.2 (fechada):** Bybit restricted countries (ECONNRESET), Deribit restricted/fees (403), Binance fee schedule (exige login). Todas marcadas para revalidación al ratificar y antes de G7/G9.
- **Sin verificar formalmente (tarea del usuario):** aceptación de México en la lista oficial de países prohibidos de Binance (requiere sesión).

## Cumplimiento de restricciones

- Sin código de trading (único `.py`: validador read-only, verificado por el propio validador) ✔ · sin credenciales/secretos (escaneo del validador: 0) ✔ · sin conexión API de trading, sin descargas masivas, sin backtest/testnet/optimización ✔ · sin `git commit`/merge/PR ✔ · `02_DECISIONS.md` sin ratificaciones ✔

## Estado de git al cierre

Rama `gate/g1-market-contract-venue`; cambios **sin commitear** (working tree con los archivos listados arriba), a la espera de revisión humana. Siguiente comando sugerido para el usuario tras revisar: `git add . && git commit -m "G1: paquete de decisión contrato/venue/datos/frecuencia (sin ratificar)"`.
