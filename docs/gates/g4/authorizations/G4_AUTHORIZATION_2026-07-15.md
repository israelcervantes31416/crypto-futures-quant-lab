# Autorización humana de G4 — 2026-07-15 UTC

**Estado:** HUMAN_GATE_AUTHORIZATION_RECORD
**Canónico para:** apertura de G4 y resolución humana de O-15/O-16/O-17
**Autoridad:** USER
**Última revisión:** 2026-07-15
**Sustituye:** bloqueo previo de G4, únicamente dentro del alcance aquí descrito
**No contiene:** autorización de G5, evaluación de mercado, validation, test final, testnet, live ni dinero real

## Acto y baseline

El usuario autorizó explícitamente abrir y ejecutar G4 de extremo a extremo el
2026-07-15. Timestamp del registro: `2026-07-15T20:07:56.5547673Z`.

- Baseline `main`: `de84ac3a1ed7c6c57a801f3a2a7a8d574adc99b4`.
- Cierre G3: `docs/gates/g3/closures/G3_CLOSURE_2026-07-15.md`.
- Frozen G2: `4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b`.
- Rama autorizada: `gate/g4-backtester-foundation`.

## Decisiones humanas

- **O-15 → D-31:** capital hipotético inicial 10,000 USDT; wallet inicial sin
  posiciones ni cashflows; una unidad bruta equivale a 100 % de la equity
  reconciliada previa; qty hacia cero y mínimos nunca elevan exposición.
- **O-16 → D-32:** exposición efectiva y suma bruta máximas 1.00× equity;
  isolated leverage setting 2.00× sin autorizar más nocional; free collateral
  mínimo 25 %, coverage mínimo 4.0, distancia a liquidación mínima 25 %;
  caps de drawdown 1.00/0.75/0.50/0.00 en 10/15/20 %.
- **O-17 → D-33:** máquina READY/RUNNING/DEGRADED/PAUSED/FAILED_CLOSED/COMPLETED;
  fallos críticos cierran; kill switch emite intención sin presumir fill; rearme
  exige causa, corrección, verificación, autoridad humana y nuevo registro.

Los valores íntegros viven en `docs/core/DECISIONS.md`, la política de riesgo y
`configs/g4/g4_simulation_profile_v1.json`; este registro no crea copias
normativas alternativas.

## Alcance autorizado

Se autoriza construir y auditar reloj causal, eventos, sizing, allocation,
RiskEngine, costos, funding, margen, liquidación, ejecución simulada, Ledger,
posiciones, TrialRegistry, artefactos, BacktestEngine mecánico y CLI, usando solo
intents y datos sintéticos versionados. G3 solo puede inspeccionarse como estado,
schema, manifest o metadata; sus datos reales no pueden entrar al motor económico.

## Prohibiciones vinculantes

MUST NOT abrir G5; ejecutar TSMOM o `r90`; generar señales; ejecutar datos reales;
reservar `selection_trial`; calcular resultados de mercado; abrir validation o el
test final; optimizar; conectar testnet; enviar órdenes; usar secretos/endpoints
privados; habilitar live o dinero real. El resultado permitido es exclusivamente
`MECHANICAL_FIXTURE_ONLY`.
