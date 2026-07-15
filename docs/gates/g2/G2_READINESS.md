# Brief de preparación para G2 — hipótesis, universo y protocolo

**Estado:** ACTIVE_CANONICAL
**Canónico para:** suficiencia documental y bloqueos entre ratificación G2, freeze y G3
**Autoridad:** evidencia, ledger y estado G2
**Última revisión:** 2026-07-14
**Sustituye:** `docs/knowledge/G2_READINESS_BRIEF.md`
**No contiene:** resultados, freeze ni permiso para abrir G3

**Actualizado:** 2026-07-14. Distingue preparación, ratificación humana, freeze y autorización separada. Complementa: `README.md`, `../../references/READING_LEDGER.md` y `../../theory/EVIDENCE_MAP.md`.

## 1. Qué sabemos (verificado)

Mecánica documentada del contrato ratificado (perp lineal USDT: funding, mark/index, tiers, liquidación parcial, ADL) con fuentes oficiales fechadas; cadena de datos $0 verificada documentalmente (sin descargar mercado); 16 costos inventariados; evidencia spot histórica de momentum/factores cripto con limitaciones de bootstrap, shorting y antigüedad; teoría dirigida de perpetuos; evidencia de basis/carry de futuros con vencimiento y su riesgo de margen; disciplina anti-multiplicidad (DSR/PBO/MinBTL) y política conceptual de leverage. Esto es preparación documental, no evidencia de alpha ni validación del sistema.

## 2. Qué NO sabemos

No conocemos cobertura real, valores point-in-time de fees/shortfall/funding, potencia efectiva, resultados ni capacidad nocional; se materializarían solo en gates posteriores autorizados y sin cambiar D-23…D-30. Siguen sin resolverse el capital y límites de riesgo O-15/O-16, la elegibilidad jurídica general Binance-MX y la permanencia futura del acceso (D-21 continúa condicionado).

## 3. Fuentes suficientes vs insuficientes

- **Cobertura útil ya disponible:** He (teoría dirigida de perpetuos); Bailey×3/Hansen (multiplicidad); Moskowitz/Hurst (TSMOM histórico); Liu×2 (spot cripto histórico, con notas y límites); Moreira/Cederburg (tensión de vol targeting); Harvey (contexto de múltiples tests); Qin/BIS (liquidación DeFi/contexto, no calibración CEX); due diligence propia.
- **No confundir:** Schmeling estudia principalmente basis de futuros con vencimiento, no funding perpetuo; Hull es contexto clásico local con procedencia pendiente, no autoridad sobre perpetuos; Gkillas está en metadatos solamente.
- **Insuficientes/pendientes:** White 2000, Soska 2021 y fuentes microestructurales; Tsay/López de Prado/Politis P0 para gates posteriores. Ninguna ausencia autoriza completar contenido por inferencia.
- **Material nuevo aportado por el usuario:** los dos Markdown de `bibliografia/user_provided/inbox/` fueron auditados como síntesis local-only. Ayudaron a inventariar alternativas y riesgos, pero no son canon ni promovieron fuentes nuevas. CME, acciones, opciones, Level 2, documentación comercial, Wikipedia y preprints 2026 no se extrapolaron a perpetuos cripto.

## 4. P0 bloqueantes (por gate, no todos bloquean G2)

| Fuente | Bloquea | Nota |
|---|---|---|
| Politis–Romano 1994 | G6 (protocolo bootstrap definitivo) | NO bloquea abrir G2 |
| Tsay caps. 1–3 | G3/G4 (convenciones finas de series) | NO bloquea preinscribir hipótesis |
| López de Prado caps. 7/11/12/14 | G6 (contraste de implementación del método temporal) | D-28 ya ratificó la regla de diseño; no se atribuye al libro ni se cambia tras resultados |
| Liu & Tsyvinski ×2 | resuelto para preparar G2 | NBER/Yale oficiales, SHA y notas dirigidas |

## 5. Familia primaria ratificada (D-23; resuelve O-06)

El usuario ratificó una única familia v1.0: TSMOM de precio LONG/SHORT/FLAT 4h, control daily, retorno rezagado 90 días, banda de fricción y ponderación inversa a volatilidad 30 días. Funding es cashflow, no señal. Breakout, reversión, carry, ML/DL, foundation models, market making, order-flow/Level 2, liquidaciones y estacionalidad quedan fuera; registrarlos no los convierte en challengers autorizados.

## 6. Baselines y universo ratificados

D-25 fija BTCUSDT+ETHUSDT point-in-time con reglas de listing/delisting, historia, completitud, liquidez rezagada y fallback D-21. D-26 ratifica FLAT, LONG permanente por activo, portafolio LONG, señal sin banda, control permutado determinista y control daily.

## 7. Datos requeridos en gates posteriores

Después de una autorización humana separada de G3: barras oficiales 4h/1d, specs/listing/delisting, funding settlements y fee schedules con checksums/lineage. Una muestra pública read-only L1/trades puede calibrar implementation shortfall; Level 2 y liquidaciones no son requisitos del MVP. No se descargó ni autorizó ningún dato en esta preparación.

## 8. Decisiones ratificadas en G2

O-06 (familia), O-07 (hipótesis y falsación), O-08 (universo/regla), O-10 (benchmarks), O-11 (función objetivo/umbrales), O-12 (particiones/una-apertura), O-13 (presupuesto y taxonomía completa de trials) y O-14 (modelo de costos calibrado y escenarios) fueron ratificadas por D-23…D-30. Ninguna puede posponerse a G3 ni tratarse como preliminar. Solo tras freeze y autorización separada, G3 podrá materializar detalles mediante reglas deterministas congeladas, sin observar desempeño.

## 9. Riesgos que siguen explícitos

Convertir resultados de spot/futuros tradicionales en expectativa actual; tratar 90/30, 60/20/20 o percentiles como hechos empíricos en vez de elecciones ratificadas ex ante; baja potencia con pocos bloques; calibración L1/fees históricos insuficiente; impacto fuera de capacidad; embargo no validado en implementación; ocultar variantes pese a `N=1`; confundir acceso autenticado con elegibilidad jurídica; o llamar funding al basis dated. Cualquiera puede producir resultado negativo/inconcluso y ninguno autoriza ajustar la especificación post hoc.

## 10. Estado posterior a la ratificación

Los prerrequisitos documentales están satisfechos: (a) evidencia y límites están trazados; (b) D-21 conserva condición Binance/fallback OKX; (c) D-23…D-30 registran la ratificación y existe una copia candidata versionada; (d) el material local nuevo fue auditado sin promoverlo a canon; (e) el validador comprueba coherencia y ausencia de resultados. **Estado actual: G2_RATIFIED_PENDING_FREEZE.** Ratificar y congelar son actos distintos; el digest se guardará fuera de una copia frozen y el manifest nunca se sobrescribe. Incluso tras el freeze, G3 solo puede autorizarse mediante otro registro humano explícito. Estado real: `ratified=true`, `frozen=false`, `g3_transition_authorized=false`, `next_allowed_gate=null`; G3 bloqueado.
