# Ratificación humana de la preinscripción G2 v2.0

**Estado:** HUMAN_RATIFICATION_RECORDED
**Canónico para:** acto USER que fija el único conjunto de shortfall de `research_continuous_v2`
**Autoridad:** USER
**Última revisión:** 2026-07-16
**Sustituye:** decisión pendiente O-21
**No contiene:** autorización de trial, pretrial freeze G5, auditoría independiente ni resultados

## Declaración vinculante

El USER ratificó formalmente el 2026-07-16, sin haber observado resultados
económicos de v2, un único conjunto de implementation shortfall one-way,
idéntico para BTCUSDT y ETHUSDT:

| Escenario | Fracción por lado | Basis points por lado |
|---|---:|---:|
| base | `0.0003` | 3 bps |
| adverse | `0.0006` | 6 bps |
| stress | `0.0012` | 12 bps |

La fee taker permanece fija y separada en `0.0005` (5 bps) por lado. Funding
permanece separado y exact-once según G3. El shortfall se aplica únicamente al
precio de fill; fee, funding y shortfall no se contabilizan dos veces.

El perfil `research_continuous_v2` conserva quantities y notionals continuos
mediante `Decimal`. No afirma reconstrucción exacta de specs históricas. Tick
size, step size, minQty, minNotional y rounding exactos quedan diferidos a G7
testnet. Estrategia, universo, frecuencia, `r90`, `sigma30`, inverse-vol,
benchmark, split, clasificación y presupuesto N=1 no cambian.

## Alcance autorizado

El USER autorizó únicamente versionar esta ratificación; convertir el draft
ratificado en una versión candidata final; generar el documento frozen v2 y
su SHA-256; actualizar configuración, schemas, guards, estado y trazabilidad;
ejecutar pruebas/validadores; y publicar para una auditoría independiente
separada.

## Prohibiciones preservadas

No se autoriza crear pretrial freeze G5, reservar ni ejecutar el
`selection_trial`, calcular señales/métricas/P&L, abrir validation o test final,
abrir G6, usar testnet, operar live ni fusionar PR #6, #7 o #8.

La ratificación queda ligada a la config draft exacta
`configs/g5/v2/g5_evaluation_v2_candidate.json`, SHA-256
`a22a0f6ab88ace54f87b3b2df2378f6831322553402b094717c3179f88915229`.
Su representación machine-readable es
`G2_V2_RATIFICATION_2026-07-16.json`.
