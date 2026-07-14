# Evidencia de acceso autenticado a Binance USDⓈ-M — 2026-07-13

**Estado:** ACTIVE_CANONICAL
**Canónico para:** observación autenticada y limitada de acceso Binance USDⓈ-M del 2026-07-13
**Autoridad:** atestación del usuario y observación sanitizada; no autoridad jurídica
**Última revisión:** 2026-07-14
**Sustituye:** ninguna
**No contiene:** capturas, credenciales, autorización de trading ni elegibilidad legal general

**Clasificación:** evidencia operativa aportada por el usuario; sin captura, saldo, identificador de cuenta ni dato personal versionado.
**Alcance:** investigación y preparación de gates. No es asesoría jurídica ni autorización para operar.

## HECHOS

- [HECHO · USER_ATTESTED] El usuario declaró residir en México, haber iniciado sesión en Binance y contar con KYC/uso previo de la cuenta.
- [HECHO · AUTHENTICATED_UI_OBSERVATION] La interfaz autenticada mostró saldo en Spot y acceso visible a **USDⓈ-M Futures**, incluido **BTCUSDT Perpetual**, mark price, index price, funding y panel LONG/SHORT.
- [HECHO · AUTHENTICATED_UI_OBSERVATION] UM Futures aparecía inactivo porque los activos estaban en Spot; la interfaz ofrecía reactivarlo.
- [HECHO · SCREENSHOTS_REVIEWED_OUTSIDE_REPOSITORY] Las capturas fueron revisadas fuera del repositorio. No se conservan, enlazan, identifican ni hashean aquí.

## DECISIÓN VIGENTE

- [DECISIÓN] D-21 no cambia: Binance continúa como venue principal **condicionado** y OKX como fallback automático; esto no aprueba live trading.
- [DECISIÓN] D-20 no cambia: perpetuo lineal USDT-margined con isolated margin conceptual.
- [DECISIÓN] D-22 no cambia: 4h primaria y daily de control.

## INFERENCIA

- [INFERENCIA] La observación autenticada confirma acceso práctico del usuario al producto para preparar investigación. No demuestra por sí sola elegibilidad legal general, permanencia futura del acceso ni disponibilidad para todas las personas residentes en México.

## LIMITACIONES

- [LIMITACIÓN] No se verificó una lista jurídica general de elegibilidad por país ni se solicitó interpretación legal.
- [LIMITACIÓN] La disponibilidad, términos, comisiones, filtros y funding cambian; deben revalidarse en fuente oficial fechada.
- [LIMITACIÓN] Los valores visuales **Cross** y **20x** pertenecían a la interfaz observada y **no son parámetros del proyecto**. No existe apalancamiento numérico ratificado; O-16 permanece abierta.
- [LIMITACIÓN] No se registra el monto del saldo, identificadores, correo, KYC, historial ni credenciales.

## PROHIBICIONES

- [PROHIBICIÓN] No reactivar UM Futures, transferir fondos, seleccionar apalancamiento, colocar órdenes, crear claves API ni conectar live/testnet como consecuencia de esta evidencia.
- [PROHIBICIÓN] No tratar la presencia del panel LONG/SHORT como evidencia de ejecución, alpha o rentabilidad.

## REVALIDACIÓN FUTURA

- Antes de G7: revalidar acceso, términos aplicables, entorno de testnet y controles operativos, con autorización humana expresa.
- Antes de G9: revalidar elegibilidad jurídica/contractual, producto, comisiones y mandato humano nuevo. G9/G10 continúan bloqueados.

## Fuentes oficiales de contexto consultadas

Consulta: 2026-07-13. Estas fuentes describen el producto y parámetros técnicos cambiantes; no sustituyen la observación autenticada ni prueban elegibilidad legal para México.

- [Binance Developer Docs — USDⓈ-M Futures, Introduction](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/Introduction).
- [Binance Developer Docs — API catalog, Futures (USDⓈ-M)](https://developers.binance.com/en/docs/catalog).
- [Binance Developer Docs — Public endpoints/common definitions](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/common-definition): tipos de contrato, intervalos y filtros devueltos por `exchangeInfo`; los valores deben consultarse point-in-time.
