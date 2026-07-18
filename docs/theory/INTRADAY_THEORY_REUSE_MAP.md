# Mapa de reutilización teórica para intradía (Track B)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** qué teoría/bibliografía/módulos de Track A sirven a Track B
**Autoridad:** realineación intradía 2026-07-17
**Última revisión:** 2026-07-17
**Sustituye:** ninguno
**No contiene:** bibliografía nueva ni ediciones a `references.bib`

## DIRECT_REUSE (aplican tal cual)

- `docs/theory/RESEARCH_METHODS.md` — estadística, bootstrap, validación,
  causalidad, overfitting, point-in-time, reproducibilidad.
- `docs/theory/EVIDENCE_MAP.md` — trazabilidad evidencia↔requisito.
- Módulos: bootstrap/clasificación (`g5eval`), validador
  (`bibliografia/validate_research.py`), oráculos y tests sintéticos.

## ADAPT_INTRADAY (reutilizar adaptando al horizonte de minutos)

- `docs/specs/BACKTEST_CONTRACT.md` → backtester **event-driven** (B3).
- `docs/specs/COST_AND_FUNDING_MODEL.md` → añadir spread, slippage por impacto,
  latencia y fills parciales.
- `docs/specs/DATA_CONTRACT.md` → datos 1m/microestructura (B2).
- `docs/specs/RISK_POLICY.md` → riesgo intradía, pérdida diaria, kill switch.
- `docs/specs/SYSTEM_ARCHITECTURE.md` → arquitectura de ejecución en vivo.
- `docs/theory/DOMAIN_MODEL.md` (perp lineal, funding) → válido; ajustar señal.
- Módulos `g4sim`/`g5eval` (ledger, sizing, particiones, benchmarks) → adaptar.

## TRACK_A_ONLY (específico TSMOM, no trasladar sin ratificar)

- Decisiones r90/sigma30/banda, bloques 30d, contratos frozen G2 v1/v2/v2.1,
  resultados G5/G6, semántica de mark 8h. Utilizables solo como benchmark o
  filtro de régimen, nunca como parámetros intradía por defecto.

## ARCHIVE (histórico no operativo)

- Auditorías G2–G6, cierres, erratas y `docs/archive/**`. Linaje, no autoridad.

## RESEARCH_GAP (falta teoría/fuente antes de B2–B6; sin buscar aún)

| Gap | Por qué importa | Componente futuro | Prioridad | Fuente |
|---|---|---|---|---|
| Microestructura / order book | fills y costo realistas | B2/B3 | Alta | libro/paper microestructura |
| Bid/ask spread y su dinámica intradía | costo dominante intradía | B2/B3 | Alta | datos venue + literatura |
| Market impact / adverse selection | slippage por tamaño | B3/B8 | Alta | modelos de impacto |
| Order flow / señales de flujo | posible edge intradía | B4 | Media | literatura order flow |
| Estacionalidad intradía | timing de señal/cierre | B1/B4 | Media | estudios intradía cripto |
| Latencia y fills parciales | brecha backtest↔live | B3/B6 | Alta | ingeniería de ejecución |
| Reconciliación de órdenes | integridad testnet/live | B6/B8 | Alta | práctica operativa |
| Riesgo intradía / kill switch | protección de capital | B1/B8 | Alta | gestión de riesgo |
| Ejecución event-driven | núcleo del motor | B3 | Alta | arquitectura de sistemas |
| VWAP / benchmarks de ejecución | medir calidad de fill | B3/B7 | Media | literatura ejecución |

Para cada gap: la investigación web/bibliográfica se hará en su gate (B1–B6),
no ahora.
