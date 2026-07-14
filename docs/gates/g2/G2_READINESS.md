# Brief de preparación para G2 — hipótesis, universo y protocolo

**Estado:** ACTIVE_CANONICAL
**Canónico para:** suficiencia documental y bloqueos previos a la ratificación G2
**Autoridad:** evidencia, ledger y estado G2
**Última revisión:** 2026-07-14
**Sustituye:** `docs/knowledge/G2_READINESS_BRIEF.md`
**No contiene:** decisiones humanas, resultados ni permiso para abrir G3

**Actualizado:** 2026-07-14. Distingue preparación, ratificación humana, freeze y autorización separada. Complementa: `README.md`, `../../references/READING_LEDGER.md` y `../../theory/EVIDENCE_MAP.md`.

## 1. Qué sabemos (verificado)

Mecánica documentada del contrato ratificado (perp lineal USDT: funding, mark/index, tiers, liquidación parcial, ADL) con fuentes oficiales fechadas; cadena de datos $0 verificada documentalmente (sin descargar mercado); 16 costos inventariados; evidencia spot histórica de momentum/factores cripto con limitaciones de bootstrap, shorting y antigüedad; teoría dirigida de perpetuos; evidencia de basis/carry de futuros con vencimiento y su riesgo de margen; disciplina anti-multiplicidad (DSR/PBO/MinBTL) y política conceptual de leverage. Esto es preparación documental, no evidencia de alpha ni validación del sistema.

## 2. Qué NO sabemos

La hipótesis concreta y su condición de falsación (O-07); el universo point-in-time y su regla ex ante (O-08); la función objetivo y umbrales (O-11); particiones/embargo definitivos (O-12, bloqueado parcialmente por López de Prado P0); presupuesto de ensayos (O-13); calibración numérica de costos del venue al día de la preinscripción (O-14); elegibilidad jurídica general Binance-MX y permanencia futura del acceso (D-21 continúa condicionado).

## 3. Fuentes suficientes vs insuficientes

- **Cobertura útil ya disponible:** He (teoría dirigida de perpetuos); Bailey×3/Hansen (multiplicidad); Moskowitz/Hurst (TSMOM histórico); Liu×2 (spot cripto histórico, con notas y límites); Moreira/Cederburg (tensión de vol targeting); Harvey (contexto de múltiples tests); Qin/BIS (liquidación DeFi/contexto, no calibración CEX); due diligence propia.
- **No confundir:** Schmeling estudia principalmente basis de futuros con vencimiento, no funding perpetuo; Hull es contexto clásico local con procedencia pendiente, no autoridad sobre perpetuos; Gkillas está en metadatos solamente.
- **Insuficientes/pendientes:** White 2000, Soska 2021 y fuentes microestructurales; Tsay/López de Prado/Politis P0 para gates posteriores. Ninguna ausencia autoriza completar contenido por inferencia.

## 4. P0 bloqueantes (por gate, no todos bloquean G2)

| Fuente | Bloquea | Nota |
|---|---|---|
| Politis–Romano 1994 | G6 (protocolo bootstrap definitivo) | NO bloquea abrir G2 |
| Tsay caps. 1–3 | G3/G4 (convenciones finas de series) | NO bloquea preinscribir hipótesis |
| López de Prado caps. 7/11/12/14 | G6 (purging/embargo definitivos) | O-12 puede preinscribirse como propuesta revisable pre-G6 |
| Liu & Tsyvinski ×2 | resuelto para preparar G2 | NBER/Yale oficiales, SHA y notas dirigidas |

## 5. Familias defendibles hoy (para O-06)

Familias que podrían presentarse al usuario como alternativas, sin recomendación ni apertura: momentum L/S/F 4h con funding como costo; breakout de volatilidad; carry de perpetuo como extensión que exige evidencia directa adicional y diseño de cola. No defendibles hoy: reversión intradía fina, market making, order-flow, liquidaciones como señal y estacionalidad principal.

## 6. Baselines y universo candidatos

Baselines obligatorios: FLAT; LONG permanente con funding; señal sin filtros; señal aleatorizada (control negativo). Universo candidato para O-08: BTCUSDT-perp solo, o BTC+ETH (panel mínimo); regla ex ante por liquidez/antigüedad de listado — decisión del usuario.

## 7. Datos requeridos para G2→G5 (todo $0, verificado)

Klines 4h/1d + fundingRate + mark/index/premium klines + metrics(OI) de Binance Data Vision con checksums; cruce con muestras Tardis día-1 y API REST; arranque del recolector propio de liquidaciones/top-of-book (decisión de VPS ≤ D-18 en G3).

## 8. Decisiones que debe ratificar el usuario en G2

O-06 (familia), O-07 (hipótesis y falsación), O-08 (universo/regla), O-10 (benchmarks), O-11 (función objetivo/umbrales), O-12 (particiones/una-apertura), O-13 (presupuesto y taxonomía completa de trials) y O-14 (modelo de costos calibrado y escenarios) deben ratificarse dentro de G2. Ninguna puede posponerse a G3 ni tratarse como preliminar. G3 solo puede materializar detalles mediante reglas deterministas ya congeladas, sin observar desempeño.

## 9. Riesgos de abrir G2 demasiado pronto

Convertir los resultados spot 2011/2014–2018 de Liu en expectativa actual → extrapolación indebida; definir O-12 fino sin López de Prado → embargo arbitrario; fijar O-11 mirando resultados → p-hacking; confundir acceso autenticado con elegibilidad legal general → falsa certeza; llamar “funding carry” al basis con vencimiento de Schmeling → mecanismo equivocado.

## 10. Criterio objetivo de "listo para G2"

Los prerrequisitos documentales están satisfechos: (a) Liu×2 tienen copia legal y nota; (b) existe evidencia sanitizada de acceso autenticado del usuario a Binance USDⓈ-M para investigación, manteniendo D-21 condicionado y fallback OKX; (c) existe plantilla editable, paquete de decisión, JSON y CLI de hash probado; (d) el validador comprueba coherencia y ausencia de resultados. **Estado actual: G2_READY_FOR_HUMAN_RATIFICATION / NO ABIERTO.** Falta resolver O-06/O-07/O-08/O-10…O-14. Ratificar y congelar son actos distintos; el digest se guarda fuera de la copia frozen versionada y el manifest nunca se sobrescribe. Incluso tras el freeze, G3 solo puede autorizarse mediante otro registro humano explícito. Estado real: `ratified=false`, `frozen=false`, `g3_transition_authorized=false`, `next_allowed_gate=null`; G3 bloqueado.
