---
id: b27-prospective-foundation
type: research
status: UNVERIFIED
authority: derived
created: 2026-07-29
updated: 2026-07-30
sources: ["docs/gates/b27/B27_IMPLEMENTATION_REPORT_2026-07-29.md", "docs/gates/b27/B27_COLLECTOR_CAPABILITY_MATRIX_2026-07-29.md", "docs/gates/b27/B27_PROSPECTIVE_PREREGISTRATION_2026-07-29.json", "docs/gates/b27/B27_CODEX_VERIFICATION_HANDOFF.md"]
related: ["01_KNOWLEDGE/40_research/RESEARCH_INDEX.md", "01_KNOWLEDGE/40_research/B25_B26_TERMINAL_SEMANTICS.md"]
tags: ["research", "b27", "prospective", "order-flow"]
aliases: ["B27 Prospective Foundation"]
---

# B27 — fundación prospectiva de order flow en cuartos de hora

Página derivada y `UNVERIFIED`: nada aquí es canon hasta que Codex lo confirme.
Autoridad primaria:
[`docs/gates/b27/B27_IMPLEMENTATION_REPORT_2026-07-29.md`](../../docs/gates/b27/B27_IMPLEMENTATION_REPORT_2026-07-29.md).

## Qué se construyó

Fundación prospectiva para **un** mecanismo: presión de flujo agresivo alrededor
de los bordes de cuarto de hora UTC con horizonte primario de cuatro horas.
Incluye preregistración congelada (`89f72e2a…f47545c`), matriz vinculante del
colector, contratos de datos, eventos y features, protocolo shadow de cero
órdenes, 33 pruebas focales y el handoff de verificación.

## Estado real

`B27_PROSPECTIVE_FOUNDATION_READY_WITH_RESERVATIONS`.

- La colección prospectiva **no ha comenzado**.
- `aggTrade` está suscrito por el colector público pero ausente de su registro
  durable: sin trades agregados no hay flujo firmado y el mecanismo no es medible
  (`B27-BLOCK-1`). `markPriceUpdate` y `forceOrder` también faltan
  (`B27-BLOCK-2`).
- No se modificó el colector: la corrección exige una sonda pública en vivo y una
  decisión sobre reiniciar la instancia única.
- Partición prospectiva de confirmación 2026-08-28T04:00Z → 2026-09-25T04:00Z:
  sellada e intacta, con fallo cerrado en el lector.
- Cero órdenes, cero endpoints autenticados, cero credenciales, verificado por
  escaneo estático y pruebas.

## B27.1 (2026-07-30)

Colector reparado: los trades agregados se persisten vía /fapi/v1/aggTrades
porque la superficie WebSocket de este entorno no entrega ggTrade,
markPriceUpdate ni orceOrder. Sonda de 8 minutos: 16 313 trades, 0 huecos.
Economía sobre 100 eventos de un solo día: los tres candidatos pierden después de
costos (mejor gross +0.73 bps/trade contra 13 bps de costo); ningún piso de
promoción se alcanza, shadow no se activó y Demo no es alcanzable. Muestra
insuficiente para declarar NO_PASS. Estado:
B27_1_COLLECTOR_FIXED_ALPHA_NOT_YET_PROVEN.

## Lo que esta página no afirma

No hay alpha demostrado, ni resultado económico, ni promoción. E1, H48 y el
promedio averaging siguen siendo pistas de la atribución, no estrategias.
`profitable_strategy_demonstrated=false`.
