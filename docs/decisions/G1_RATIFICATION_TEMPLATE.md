# Plantilla de ratificación — Gate G1

**Instrucciones:** llena cada campo tachando lo que no aplique o escribiendo tu elección. Este documento, una vez completado y firmado por ti, es la autoridad para que un agente actualice `02_DECISIONS.md` y `04_OPEN_DECISIONS.md`. Si dejas un campo vacío, esa decisión sigue ABIERTA. Insumo: `G1_DECISION_PACKET.md` (mismas opciones, evidencia y riesgos).

---

## O-20 — Contrato

- **Subtipo de contrato elegido:** ☐ Perpetuo lineal ☐ Perpetuo inverso ☐ Futuro con vencimiento lineal ☐ Futuro con vencimiento inverso
  → Elección: ______________________________________
- **Moneda de margen:** ☐ USDT ☐ USDC ☐ Moneda base (coin-margined) ☐ Otra: ________
- **Modo de margen inicial para investigación/simulación:** ☐ Aislado ☐ Cruzado
  (recomendación del paquete: aislado; puede revisarse en G4 con evidencia)

## O-18 — Venue y datos

- **Venue principal (datos + futuro testnet):** ☐ Binance ☐ OKX ☐ Otro: ________
  - Si eliges Binance: **confirmo que verifiqué personalmente que México no está en su lista oficial de países prohibidos** (fecha de mi verificación: ____________ ; método: ______________________)
- **Venue alternativo:** ☐ OKX ☐ Binance ☐ Otro: ________
- **Fuente primaria de datos históricos:** ☐ Binance Data Vision ☐ Portal OKX ☐ Otra: ________
- **Auditoría cruzada de datos:** ☐ Bybit (bulk) + muestras Tardis (día 1 de mes) ☐ Otra: ______________
- **Recolector propio read-only de liquidaciones/top-of-book desde G3:** ☐ Sí (VPS ≤ presupuesto D-18) ☐ No ☐ Decidir en G3

## O-09 — Frecuencia

- **Frecuencia primaria del MVP:** ☐ 4h ☐ Daily ☐ Otra: ________
- **Frecuencia secundaria (control de robustez):** ☐ Daily ☐ 4h ☐ Otra: ________
- **Excluidas del MVP (confirmar):** ☐ 1h ☐ 15m ☐ 5m ☐ Scalping/event-based
- **Condición para reabrir scalping en v2:** ☐ Acepto la condición del paquete (§7) ☐ La modifico así: ______________________________________

## Elementos explícitamente descartados en G1

(lo que quede aquí NO se rediscute sin nueva decisión formal)

- Contratos descartados: ______________________________________
- Venues descartados: ______________________________________
- Frecuencias descartadas: ______________________________________

## Cierre

- **Justificación breve de mis elecciones (2–5 líneas):**

  ______________________________________________________________________
  ______________________________________________________________________

- **Entiendo que:** esta ratificación no autoriza dinero real ni trading en vivo; solo habilita G2 (hipótesis) y G3 (datos/golden datasets) del roadmap; toda cifra de fees/términos se revalidará con fecha antes de G7/G9.

- **Fecha:** ____________
- **Nombre/firma del usuario:** ______________________________

---

*Uso por agentes: al recibir esta plantilla completa, (1) actualizar D-16 → RATIFICADA con la elección exacta y crear los ADR de venue/datos/frecuencia; (2) marcar O-20/O-18/O-09 → RESUELTAS con referencia a este archivo; (3) registrar la fecha de revalidación de fees; (4) dejar el commit y merge del gate al usuario.*
