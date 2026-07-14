> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/core/DECISIONS.md`.

# Ratificación del Gate G1 — REGISTRADA

**Estado:** **RATIFICADO Y FUSIONADO A MAIN** (merge `7957aa4`, tag `g1-ratified`)
**Fecha:** 2026-07-12
**Rama:** `gate/g1-market-contract-venue` · **Commit base del paquete:** `1e53fff` (sobre tag `v1.2`, `429516f`)
**Usuario:** Israel Cervantes
**Insumo revisado:** `G1_DECISION_PACKET.md` (matrices O-20/O-18/O-09, revalidación fechada 2026-07-12, riesgos y alternativas)
**Registro derivado:** ADR D-20, D-21 y D-22 en `02_DECISIONS.md`; O-20/O-18/O-09 → RESUELTAS en `04_OPEN_DECISIONS.md`.

---

## O-20 — Contrato

- **Subtipo de contrato elegido:** Perpetuo lineal.
- **Moneda de margen:** USDT.
- **Modo de margen inicial:** Isolated margin, para simulación/backtesting conceptual (revisable en G4 con evidencia).
- **Justificación:** P&L lineal; sin roll de vencimiento; compatible con LONG/SHORT/FLAT; menor complejidad que los contratos inversos; datos históricos oficiales disponibles y verificados; mejor trazabilidad para golden datasets; el funding se trata como costo explícito de primer orden.
- **Alternativa documentada:** USDC-margined, si el usuario decide reducir exposición operativa al emisor USDT o si el venue/datos lo hacen más conveniente.

## O-18 — Venue, API y datos

- **Venue principal:** **Binance, CONDICIONADO** a verificación manual final de elegibilidad para México desde fuente oficial o sesión del usuario.
- **Venue alternativo:** OKX (elegibilidad re-verificada en documento oficial el 2026-07-12).
- **Regla de fallback:** si Binance no queda verificable oficialmente para México, **OKX pasa a venue principal sin cambiar la arquitectura general del MVP** (adapter por puerto).
- **Fuente primaria de datos:** datos oficiales gratuitos del venue; si Binance queda confirmado, Binance Data Vision + endpoints oficiales (cadena klines/mark/index/premium/funding/metrics verificada carpeta a carpeta el 2026-07-12).
- **Auditoría cruzada:** OKX, Bybit o Deribit según disponibilidad de datos equivalentes (mercados distintos: plausibilidad, no igualdad). **Tardis.dev queda como opción futura posterior a G4/G5, no como dependencia inicial.**
- **Scalping y datos:** las velas OHLCV NO cubren scalping; requeriría trades, order book/L2, datos propios, latencia medida, spreads/fills y presupuesto adicional.

## O-09 — Frecuencia

- **Primaria del MVP:** 4h.
- **Secundaria (control de robustez):** daily.
- **Excluidas del MVP:** 1h, 15m, 5m y scalping/event-based.
- **Condición para reabrir scalping (solo v2):** datos propios de trades/L2 durante ≥3–6 meses + presupuesto ampliado + simulación de microestructura más realista + G5 cerrado + **nueva ratificación humana**.

## Elementos explícitamente descartados en G1

- **Contratos:** perpetuo inverso coin-margined; futuros con vencimiento (lineales e inversos) — para el MVP.
- **Venues:** Coinbase (elegibilidad MX de derivados no verificable; sandbox institucional); Bitget sin ventaja diferencial; Kraken solo como demo de respaldo.
- **Frecuencias:** 1h/15m/5m/scalping para el MVP.
- **Dependencias de pago:** ningún proveedor de datos de pago en el MVP.

## Riesgos aceptados

1. Exposición al emisor USDT como colateral (alternativa USDC documentada).
2. Funding como costo dominante en posiciones sostenidas (se modela como costo de primer orden con escenarios de estrés, O-14).
3. Ausencia de liquidaciones históricas a costo $0 (limitación explícita del MVP; recolector propio read-only desde G3).
4. Datos gratuitos del venue como fuente primaria (mitigado con checksums y auditoría cruzada independiente).

## Riesgos pendientes (no aceptados, con acción)

1. **Elegibilidad formal de México en Binance:** pendiente de verificación manual del usuario; hasta entonces la condición de fallback a OKX permanece activa.
2. Cambios de términos/fees de los venues (Deribit anuncia nuevo esquema 2026-08-01; OKX mostró texto distinto intra-día): revalidación fechada obligatoria antes de G7 y G9.

## Restricciones de seguridad (sin cambio)

- **Dinero real: PROHIBIDO en esta fase.**
- **Live trading: PROHIBIDO en esta fase.** Binance/OKX quedan ratificados solo como fuente de datos y futuro testnet (G7); **ningún venue queda aprobado para live trading**.
- **Producción:** solo objetivo futuro condicionado a G9/G10 con mandato humano nuevo.
- Esta ratificación habilita únicamente G2 (hipótesis/universo/protocolo) y G3 (datos y golden datasets) del roadmap.

## Firma

- **Fecha:** 2026-07-12
- **Usuario:** Israel Cervantes — ratificación autorizada expresamente para registro en la rama `gate/g1-market-contract-venue` (merge a `main` pendiente, decisión del usuario).
