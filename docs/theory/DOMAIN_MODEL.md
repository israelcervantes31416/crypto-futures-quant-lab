# Modelo de dominio de futuros cripto

**Estado:** ACTIVE_CANONICAL
**Canónico para:** mecánica económica y contractual del dominio
**Autoridad:** literatura primaria indicada, documentación oficial fechada y D-20/D-21/D-22
**Última revisión:** 2026-07-14
**Sustituye:** dossier de dominio, due diligence y partes estables de estrategia/frecuencia y costos
**No contiene:** tarifas vigentes, parámetros ratificados, señales ni elegibilidad jurídica permanente

## Alcance y etiquetas

Este documento distingue `[MECANISMO]` estable, `[VENUE]` mutable, `[DECISIÓN]`, `[INFERENCIA]`, `[LIMITACIÓN]` y `[PENDIENTE]`. Toda regla de venue MUST revalidarse point-in-time antes de calibrar O-14, G7 o G9. Spot MAY motivar una hipótesis, pero MUST NOT tratarse como evidencia directa del perpetuo.

## Instrumentos y liquidación contractual

- `[MECANISMO]` Spot intercambia el activo y no tiene vencimiento, funding ni liquidación por margen del derivado.
- `[MECANISMO]` Un futuro fechado converge al índice/spot al settlement y exige roll para exposición continua. Basis y roll son propios de esa estructura.
- `[MECANISMO]` Un perpetuo no vence; el funding transfiere efectivo entre lados para favorecer el anclaje. Funding no es basis: el primero es flujo discreto/continuo del perpetuo; el segundo es diferencia de precios `F-S`.
- `[DECISIÓN D-20]` El MVP usa perpetuo lineal USDT-margined con isolated margin conceptual.

### Lineal, inverso y moneda de margen

En un contrato lineal, cantidad se expresa en activo base y P&L en moneda de cotización/margen. En uno inverso, el tamaño suele expresarse en USD y el P&L en moneda base; su relación es no lineal y el colateral puede depreciarse a la vez que una posición long pierde. USDT y USDC reducen esa doble exposición, pero conservan riesgo de contraparte/depeg. Las especificaciones de símbolo, multiplier, tick y moneda MUST proceder del snapshot del venue.

## Modos de margen

- **Isolated:** el colateral asignado limita el alcance directo de la posición; transferencias y reglas de liquidación son del venue.
- **Cross:** el balance elegible respalda múltiples posiciones; una pérdida puede consumir margen compartido.
- **Portfolio margin:** reconoce offsets mediante un modelo de riesgo mutable. MUST NOT aproximarse como isolated/cross sin contrato específico.

La simulación MVP MUST usar isolated conceptual y MUST NOT inferir reglas cross/portfolio.

## Precios y tiempo de observabilidad

- **Index price:** cesta spot según metodología del venue. Su composición y filtros son `[VENUE]`.
- **Mark price:** precio justo derivado de índice/premium/base; gobierna P&L no realizado y liquidación según venue.
- **Last price:** último trade; MAY determinar fill o P&L realizado, pero MUST NOT sustituir mark en liquidación.

Cada observación MUST tener `event_time`, `available_time`, fuente y versión. Una barra solo es utilizable después de su cierre y publicación; una revisión posterior no existía en el reloj original.

## Funding

Funding positivo normalmente implica que longs pagan shorts; el signo MUST verificarse en la fuente del venue. Solo una posición abierta en el timestamp oficial genera el flujo. Intervalo, cap, componentes y redondeo cambian por símbolo. El backtester MUST aplicar el evento una vez, con la tasa conocida según `available_time`, sin prorratearlo por conveniencia ni contarlo como fee.

He et al. [@he2024perpetual] aporta teoría del anclaje perpetuo; documentación oficial aporta la fórmula operativa fechada. Schmeling et al. [@schmeling2023cryptocarry] estudia principalmente basis/carry de vencimiento y margin spirals: MUST NOT usarse como autoridad del funding perpetuo.

## Basis

`basis = precio_futuro - precio_spot` y, si se anualiza, requiere convención de días y vencimiento. En perpetuos puede observarse premium/descuento, pero no existe convergencia por vencimiento. MUST reportarse separado del funding y de cualquier retorno de estrategia.

## Margen, tiers y liquidación

Maintenance margin depende de tiers de nocional, no solo del leverage elegido. El motor futuro MUST seleccionar el tier con reglas point-in-time y evaluar el estado con mark price. Si el margen elegible cae bajo el requerido, el venue puede reducir parcialmente, liquidar totalmente y cobrar una fee. Insurance fund absorbe déficits según reglas; ADL puede cerrar posiciones contrarias rentables. Liquidación parcial/total, fee, bankruptcy price y ranking ADL son `[VENUE]`, no constantes universales.

## Open interest y microestructura

Open interest es contratos/posición abierta agregada; unidades, frecuencia y tratamiento de expiraciones difieren por endpoint. No equivale a volumen. Trades, bid/ask, L1 y L2 tienen información creciente: OHLCV destruye secuencia, cola y spread intrabar. Maker fills, impacto y queue position MUST NOT inferirse de velas.

## Frecuencia 4h/daily

`[DECISIÓN D-22]` 4h es primaria y daily control. Barras 4h se alinean en UTC `00/04/08/12/16/20`; los eventos de funding se insertan por timestamp real, no porque “caigan dentro” de una vela. Esta frecuencia permite modelar OHLCV/funding con datos gratuitos, pero spread y slippage siguen siendo supuestos conservadores hasta contar con quotes. 1h/15m/5m/scalping están fuera del MVP.

## Riesgos 24/7 y diferencias de venue

No existe cierre nocturno clásico, pero sí saltos, degradación 24/7, mantenimientos, outages, depeg, cambios de reglas y liquidaciones en cascada. Correlación cripto puede acercarse a uno en estrés. Binance y OKX son mercados distintos: precios, funding, índices y tiers no deben compararse como igualdad; un segundo venue sirve como plausibilidad o fallback, no como réplica exacta.

## Registro de ecuaciones implementables

Cada fila es un contrato de conocimiento; si la fuente operativa mutable no está versionada, la implementación queda bloqueada.

| ID | Ecuación | Fuente y localizador | Símbolos/unidades/signo | Observabilidad y supuestos | Casos límite | Prueba futura |
|---|---|---|---|---|---|---|
| EQ-DOM-01 | `PnL_long=(P_out-P_in)·q` | spec lineal oficial: sección PnL + snapshot `PENDING_G3`; Hull [@hull2015options], caps. 2–3 dirigidos, solo contexto | `P`: USDT/base; `q`: base; resultado USDT; long positivo si sube | precios de fill disponibles al evento; multiplier=1 o explícito | short, multiplier, redondeo, partial fills | `T-BT-PNL-LINEAR` replica ejemplos versionados y simetría long/short |
| EQ-DOM-02 | `PnL_long_USDsize=N·(1/P_in-1/P_out)` | spec oficial “Inverse contract P&L”; URL/sección/snapshot `PENDING_G3` | `N`: USD; `P`: USD/base; resultado base; signo long | fills observados; contrato inverso exacto | `P≤0`, multiplier, conversión de colateral | `T-DOM-INVERSE` reproduce golden oficial; no se usa en MVP |
| EQ-DOM-03 | `basis=F-S` | Hull [@hull2015options], cap. 3 (basis/hedging); página exacta no registrada, por lo que no es fórmula operativa del MVP | `F,S`: misma moneda/base y timestamp; resultado cotización | precios sincronizados; instrumento fechado identificado | mercados/as-of distintos, anualización | `T-DATA-BASIS-ALIGN` rechaza timestamps/unidades incompatibles |
| EQ-DOM-04 | `CF_funding=-s·q·P_mark·r` | He [@he2024perpetual], §§2–6 (mecanismo, no convención discreta) + spec oficial funding/signo `PENDING_G3` | `s=+1` long/`-1` short; `q` base; `P` USDT/base; `r` decimal; flujo USDT | posición inmediatamente antes del timestamp; convención de signo versionada | posición cero, cambio exacto en timestamp, cap/redondeo | `T-COST-FUNDING-SIGN` y `T-COST-FUNDING-TIME` |
| EQ-DOM-05 | `equity=wallet+UPnL+cashflows_accrued` | spec oficial de margen/equity; URL/sección/snapshot `PENDING_G3` | todos los términos en moneda de margen; fees/funding con signo | mark y balance del mismo as-of | multiasset, transferencias, depeg | `T-BT-EQUITY-IDENTITY` reconcilia cada evento |
| EQ-DOM-06 | `margin_ratio=maintenance_margin/equity_eligible` | definición conceptual; fórmula/sección operativa del venue `PENDING_G3` | ambos en USDT; mayor ratio implica menor buffer | tier, mark y collateral haircut point-in-time | equity≤0, tier boundary, partial liquidation | `T-RISK-MARGIN-TIER` replica ejemplos oficiales antes de G4 |
| EQ-DOM-07 | `net=gross-fees-spread-slippage+funding_CF-other_CF` | D-06, campo **Decisión**; `../specs/COST_AND_FUNDING_MODEL.md`, § “Identidad y signos” | moneda de margen; cada término firmado y disjunto | todos los eventos registrados una vez | rebates, funding recibido, liquidation fee | `T-BT-NET-IDENTITY` exige reconciliación exacta |

## Límites de extrapolación

MUST NOT extrapolar: futuros tradicionales→perpetuos; spot→futuros; otro venue→Binance/OKX; daily→4h; testnet→live; paper favorable→persistencia. Cualquier transferencia se etiqueta `[INFERENCIA]`, declara diferencias y exige réplica.

## Decisiones abiertas y referencias

O-14 fijará parámetros de costos; O-15/O-16 fijarán capital y riesgo; O-17 fallos. Fuentes y nivel de lectura viven en [`EVIDENCE_MAP.md`](EVIDENCE_MAP.md), [`../references/BIBLIOGRAPHY.md`](../references/BIBLIOGRAPHY.md) y [`../references/READING_LEDGER.md`](../references/READING_LEDGER.md).
