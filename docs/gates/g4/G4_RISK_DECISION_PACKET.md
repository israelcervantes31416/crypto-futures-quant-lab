# Paquete de decisiones de riesgo G4

**Estado:** ACTIVE_CANONICAL — RATIFIED_BY_USER
**Canónico para:** resumen operativo del perfil de capital, riesgo y fallos G4
**Autoridad:** D-31/D-32/D-33 y acto USER G4
**Última revisión:** 2026-07-15
**Sustituye:** propuestas O-15/O-16/O-17
**No contiene:** límites testnet/live ni autorización G5

**Perfil:** `G4-SIM-RISK-v1.0`.

## D-31 — capital y unidades

Capital hipotético 10,000 USDT, wallet inicial sin posiciones/cashflows/deuda/interés. Una unidad bruta equivale a 100 % de la equity reconciliada previa. `target_qty=target_notional/(executable_price×contract_multiplier)`; qty se redondea hacia cero, precio adverso al side, y minQty/minNotional jamás justifican aumentar exposición. No representa capital real.

## D-32 — exposición, margen y drawdown

- Gross, net absoluto, símbolo y suma BTC+ETH: máximo `1.00×equity`; correlación stress uno y cero crédito de diversificación.
- Leverage efectivo máximo `1.00×`; setting conceptual de isolated margin `2.00×`, sin cross margin.
- Después de propuesta: free collateral `≥25 % equity`, maintenance coverage `≥4.0` y liquidation distance desde mark `≥25 %`, con fee estimada/funding adverso conocido.
- Caps por drawdown reconciliado: `<10 %=1.00×`, `[10,15)=0.75×`, `[15,20)=0.50×`, `≥20 %=0`, `PAUSED`, intención de salida y rearme USER.
- Riesgo solo reduce/veta, conserva signo, prohíbe pyramiding, martingale, Kelly operativo y exposure fuera de BTCUSDT/ETHUSDT.

## D-33 — fallos y rearme

Estados: `READY`, `RUNNING`, `DEGRADED`, `PAUSED`, `FAILED_CLOSED`, `COMPLETED`. Metadata opcional puede degradar; cualquier requisito crítico ausente pausa o falla cerrado. Hash/gate/evento/ledger/Decimal/modelo/registry/path/secret/endpoint/real-data inválido falla cerrado.

Kill switch bloquea nuevas intenciones y puede emitir exit intent, pero nunca presume fill ni borra exposición. Rearme exige causa documentada, corrección, suite completa, registro USER y nuevo trial/`technical_retry` con parent; no existe auto-rearm.

## Hash ratificado

El perfil completo está en [`../../../configs/g4/g4_simulation_profile_v1.json`](../../../configs/g4/g4_simulation_profile_v1.json), SHA-256 `05b9112f26e4ad075dca4433466a26f15b8af78b31fb91b8458e409341c73a20`.
