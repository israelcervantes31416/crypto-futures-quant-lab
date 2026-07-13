# Brief de preparación para G2 — hipótesis, universo y protocolo

**Actualizado:** 2026-07-12 (post-G1) · **Propósito:** decir con honestidad si el expediente está listo para abrir G2 y qué falta. Complementa: `../audit/bibliography_manual/MANUAL_BIBLIOGRAPHY_G2_RECOMMENDATIONS.md` (plan de lectura) y `READING_LEDGER.md` (cobertura real).

## 1. Qué sabemos (verificado)

Mecánica completa del contrato ratificado (perp lineal USDT: funding, mark/index, tiers, liquidación parcial, ADL) con fuentes oficiales fechadas; cadena de datos $0 verificada carpeta a carpeta (klines+funding+mark/index+OI, BTCUSDT desde dic-2019); costos modelables por granularidad (16 costos inventariados); evidencia académica de momentum cripto y de carry de funding con sus riesgos; disciplina anti-multiplicidad operativa (DSR/PBO/MinBTL con ecuaciones cotejadas contra los papers); política de leverage conceptual completa.

## 2. Qué NO sabemos

La hipótesis concreta y su condición de falsación (O-07); el universo point-in-time y su regla ex ante (O-08); la función objetivo y umbrales (O-11); particiones/embargo definitivos (O-12, bloqueado parcialmente por López de Prado P0); presupuesto de ensayos (O-13); calibración numérica de costos del venue al día de la preinscripción (O-14); elegibilidad formal Binance-MX (condición D-21).

## 3. Fuentes suficientes vs insuficientes

- **Suficientes para abrir G2:** he2024perpetual, schmeling2023cryptocarry (funding/carry); bailey×3 (multiplicidad, ecuaciones verificadas); moskowitz2012/hurst2017 (construcción TSMOM como referencia metodológica, con la advertencia de clase de activo); cederburg/moreira (vol targeting con contraevidencia); harvey2016 (umbral); hull2015 (formación de mecánica clásica); due diligence propia (contrato/datos/costos).
- **Insuficientes/pendientes:** liu2021risks y liu2022commonrisk **aún sin PDF local** (SSRN manual; son la evidencia cripto-específica de momentum y la vara de factores) — conviene descargarlos ANTES de preinscribir O-06/O-07; White 2000 (texto); soska2021 (ACM, manual).

## 4. P0 bloqueantes (por gate, no todos bloquean G2)

| Fuente | Bloquea | Nota |
|---|---|---|
| Politis–Romano 1994 | G6 (protocolo bootstrap definitivo) | NO bloquea abrir G2 |
| Tsay caps. 1–3 | G3/G4 (convenciones finas de series) | NO bloquea preinscribir hipótesis |
| López de Prado caps. 7/11/12/14 | G6 (purging/embargo definitivos) | O-12 puede preinscribirse como propuesta revisable pre-G6 |
| Liu & Tsyvinski ×2 (descarga manual gratuita) | **G2 en la práctica** | 10 min del usuario en SSRN |

## 5. Familias defendibles hoy (para O-06)

1) **Momentum L/S/F 4h con funding como costo** (propuesta primaria: falsable con datos $0, complejidad baja, multiplicidad media); 2) breakout de volatilidad (variante, más trades/costos); 3) **funding/carry** (v2: nativa de perpetuos, requiere diseño de cola propio). No defendibles hoy: reversión intradía fina, market making, order-flow, liquidaciones (datos), estacionalidad (fragilidad documentada — solo como ablación).

## 6. Baselines y universo candidatos

Baselines obligatorios: FLAT; LONG permanente con funding; señal sin filtros; señal aleatorizada (control negativo). Universo candidato para O-08: BTCUSDT-perp solo, o BTC+ETH (panel mínimo); regla ex ante por liquidez/antigüedad de listado — decisión del usuario.

## 7. Datos requeridos para G2→G5 (todo $0, verificado)

Klines 4h/1d + fundingRate + mark/index/premium klines + metrics(OI) de Binance Data Vision con checksums; cruce con muestras Tardis día-1 y API REST; arranque del recolector propio de liquidaciones/top-of-book (decisión de VPS ≤ D-18 en G3).

## 8. Decisiones que debe ratificar el usuario en G2

O-06 (familia), O-07 (hipótesis y falsación), O-08 (universo/regla), y al cierre de G2/G3: O-10 (benchmarks), O-11 (función objetivo/umbrales), O-12 (particiones/una-apertura), O-13 (presupuesto de trials), O-14 (modelo de costos calibrado y escenarios).

## 9. Riesgos de abrir G2 demasiado pronto

Preinscribir sin la evidencia cripto-específica local (Liu×2) → hipótesis apoyada en clases de activo ajenas (violación del anti-extrapolación); definir O-12 fino sin López de Prado → embargo arbitrario que habría que re-ratificar; fijar umbrales O-11 mirando datos ya explorados → p-hacking de diseño; arrancar código de datos (G3) sin cerrar la verificación Binance-MX → riesgo de rehacer contra OKX (bajo, la arquitectura es por puertos).

## 10. Criterio objetivo de "listo para G2"

G2 puede abrirse cuando: (a) Liu×2 estén locales y con nota; (b) el usuario confirme Binance-MX o active el fallback OKX; (c) exista plantilla de preinscripción con hash (hipótesis, falsación, universo, baselines, presupuesto inicial de trials); (d) validador PASS. **Estado actual: LISTO SALVO (a) y (b)** — ambos son acciones del usuario de <30 minutos. Los P0 de compra (Tsay/LdP/Politis) NO bloquean la apertura de G2, sí el cierre de G3–G6.
