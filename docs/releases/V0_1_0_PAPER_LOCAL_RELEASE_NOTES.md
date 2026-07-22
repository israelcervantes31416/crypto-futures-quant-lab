# Release v0.1.0-paper-local

**Estado:** ACTIVE_CANONICAL
**Canónico para:** alcance, inclusiones y exclusiones de la release candidate v0.1.0 paper local
**Autoridad:** auditoría independiente final B6 y mandato USER de release 2026-07-22
**Última revisión:** 2026-07-22
**Sustituye:** ninguno
**No contiene:** tag, merge, estrategia rentable, autorización OOS, testnet, live, producción ni capital real
**Release state:** `RELEASE_CANDIDATE_v0.1.0-paper-local`
**Alcance aprobado:** investigación reproducible e infraestructura paper local
**Resultado económico:** estrategia rentable no demostrada

## Incluye

- datos públicos históricos reproducibles y sus controles de identidad;
- backtester causal reutilizado por el track intradía;
- cierre B5 `CLOSED_NO_PASS` (6/6) y B5.1 `CLOSED_NO_PASS` (3/3), con nueve
  candidatos consumidos y cero `TRAIN_SCREEN_PASS`;
- motor `B6-PAPER-LOCAL-V1`;
- broker simulado, portfolio paper y costos simulados;
- límites operativos de riesgo, forced-flat y kill switch;
- journal encadenado, checkpoint atómico y recuperación determinista;
- reconciliación fail-closed;
- replay determinista sobre barras TRAIN reales fijadas;
- diez escenarios end-to-end de infraestructura;
- auditoría independiente final y guards históricos PR #6/#7 basados en OID
  inmutable.

## No incluye

- estrategia rentable ni afirmación de alpha;
- acceso o consumo de `VALIDATION`, `TEST` u `OOS`;
- testnet, shadow conectado o live;
- órdenes reales, endpoints autenticados o dinero real;
- autorización de producción;
- autorización automática de un gate posterior.

Esta versión está cerrada exclusivamente para investigación e infraestructura paper local. No autoriza operar capital.
