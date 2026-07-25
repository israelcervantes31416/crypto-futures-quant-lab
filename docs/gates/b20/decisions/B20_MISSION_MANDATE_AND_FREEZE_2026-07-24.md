# B20 — mandato humano y freeze técnico inicial

**Estado:** HUMAN_GATE_AUTHORIZATION_RECORD
**Canónico para:** alcance autorizado de B20 y fronteras que permanecen bloqueadas
**Autoridad:** mandato USER «B20 AUTONOMOUS MARKET INTELLIGENCE SYSTEM» de 2026-07-24
**Última revisión:** 2026-07-24
**Sustituye:** siguiente acción B13A cerrada
**No contiene:** resultados B20, alpha demostrado ni autorización mainnet
**Base:** `bot/b13a-aggressive-demo@76f651c091520d0aa48397e647eba123eb0416ce`

## Decisiones

| ID | Decisión humana vinculante |
|---|---|
| B20-D01 | Construir B20 como sistema nuevo; B13/B13A se preservan como linaje y fuente de infraestructura. |
| B20-D02 | Datos de mercado públicos reales; toda llamada autenticada queda limitada a `https://demo-fapi.binance.com`. |
| B20-D03 | Implementar exactamente ocho familias de alpha, con microestructura sin historia suficiente como challenger shadow. |
| B20-D04 | Horizonte económico central 2–8 h, cercano a 4 h; microestructura se usa para timing y ejecución, no HFT. |
| B20-D05 | Riesgo Demo dentro de los límites expresos del mandato; prohibidos martingala, grid, adds perdedores y overnight por defecto. |
| B20-D06 | B20 puede operar órdenes únicamente en Binance Futures Demo después de preflight, conciliación y exclusividad del account arbiter. |
| B20-D07 | Mientras exista una campaña incompatible B13/B13A activa, B20 sólo puede ejecutar `shadow`; no puede apropiarse, cancelar ni cerrar órdenes/posiciones ajenas. |
| B20-D08 | `profitable_strategy_demonstrated=false` hasta evidencia económica suficiente; histórico reutilizado se etiqueta `KNOWN_HISTORICAL_DEVELOPMENT`. |

## Autoridad delegada y parámetros de ingeniería

El mandato delega la construcción técnica continua y pide no solicitar
autorización entre componentes rutinarios. Los valores exactos dentro de rangos
expresamente autorizados se congelan en
`configs/track_b/b20_autonomous_market_intelligence_v1.0.json`. Son defaults de
ingeniería conservadores, no evidencia de optimalidad ni tuning posterior.

## Gate operativo

Estado inicial: `B20_BUILD_AUTHORIZED_SHADOW_ONLY_WHILE_ACCOUNT_BUSY`.

Para cambiar a `DEMO_ENABLED`, el mismo proceso MUST verificar de forma
fail-closed:

1. host autenticado Demo exacto;
2. credenciales del proveedor externo aprobado;
3. cuenta one-way y equity ficticio positivo;
4. cero órdenes desconocidas;
5. posiciones reconciliadas y atribuibles;
6. lock global de cuenta B20 adquirido;
7. ausencia de campañas incompatibles activas;
8. prefijo `b20-` y scope de símbolos sin colisión;
9. journal, checkpoint, kill switch y forced-flat disponibles.

La campaña B13 Demo observada activa al inicio bloquea el punto 7. No se
autoriza detenerla, reiniciarla ni modificarla. B20 debe quedar `shadow-running`
si ese bloqueo persiste.

## Prohibiciones preservadas

Mainnet autenticado, dinero real, transferencias, retiros, endpoints de órdenes
de producción, exposición de secretos, uso de resultados de stress como alpha,
auto-promoción económica por ventana pequeña, abrir de nuevo splits consumidos
y presentar B20 como rentable.
