# Limitaciones G4

**Estado:** ACTIVE_CANONICAL
**Canónico para:** límites epistemológicos y operativos de G4
**Autoridad:** autorización USER G4 y D-31/D-32/D-33
**Última revisión:** 2026-07-15
**Sustituye:** ninguna declaración G4 anterior
**No contiene:** autorización de transición ni resultados de estrategia

G4 valida corrección mecánica con fixtures sintéticos; no valida desempeño, alpha, realismo de fills de mercado ni elegibilidad operativa.

- No existe DirectionModel/TSMOM, `r90`, EntryExitPolicy económica ni cálculo de señales.
- No se cargaron barras, funding, fees, L1 ni manifests reales en el motor.
- Shortfall base/adverse/stress son interfaces y fixtures, no calibración de mercado.
- Margin/liquidation es venue-agnostic lineal; un tier no soportado se pausa/falla, no se inventa ADL ni partial liquidation.
- La CLI de artefactos registra verificación mecánica/contractual; los bundles no son resultados de estrategia.
- La reproducibilidad byte-level requiere mismo environment lock; el hash lógico excluye campos de auditoría documentados.
- Testnet/live/órdenes/credenciales/endpoints privados no existen en G4.
- Binance continúa condicionado para México; este gate no revalida elegibilidad jurídica.

G5, selection trial, validation y test final permanecen bloqueados y requieren acto humano posterior explícito.
