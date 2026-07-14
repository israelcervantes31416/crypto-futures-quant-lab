> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/core/CURRENT_STATE.md`.

# Changelog — investigación v1.2

## 2026-07-12

### Protección

- Verificado el estado v1.1 completo antes de cambios (validador PASS reproducido; respaldos y PDF originales íntegros por SHA-256).
- Creado `_pre_v12_cleanup_20260712_081325/` (47 archivos + `PRE_V12_MANIFEST.txt` con hash/tamaño/fecha/categoría/estado). No se ejecutó `git init` ni commit alguno.

### Decisiones humanas registradas (2026-07-12)

- **D-15 (RATIFICADA):** clase de activo = derivados/futuros de criptomonedas; investigación LONG/SHORT/FLAT. **O-19 RESUELTA**: el «ignora esto» histórico solo descartaba aquella propuesta concreta — no excluía criptomonedas, exchanges, APIs, brokers ni derivados. Eliminado todo lenguaje de ambigüedad sobre cripto en documentos activos.
- **D-16 (PROPUESTA):** subtipo de contrato abierto (O-20); candidato de simulación más simple: perpetuo lineal.
- **D-17 (RATIFICADA):** jurisdicción declarada México; toda elegibilidad por venue se verifica con documentación oficial fechada; sin asesoría legal.
- **D-18 (RATIFICADA):** presupuesto ≤1,000 MXN/mes para datos/herramientas/infraestructura; libros aparte (dispuesto a comprarlos); conversiones de moneda solo con fuente y fecha (registrada: 17.4963 MXN/USD, open.er-api.com, 2026-07-12).
- **D-19 (RATIFICADA):** dedicación ≈40 h/semana; cortos/derivados/apalancamiento permitidos en investigación (apalancamiento sin cifra: O-16); producción como objetivo futuro condicionado a G9/G10 con mandato explícito; dinero real sigue PROHIBIDO.
- **D-08:** SUSTITUIDA por D-15/D-16 conservando su texto íntegro como historia.
- `04_OPEN_DECISIONS.md` reescrito: 6 resueltas (O-01…O-05, O-19), O-09 reformulada como comparación de frecuencias, nueva O-20 (subtipo de contrato); total 20 filas (14 abiertas).

### Estructura y pre-Git

- Raíz depurada de 17 a 6 Markdown: 11 movimientos a `docs/` (audit/v1, audit/v1_1, history, handoffs, architecture, research, source_material) con hash verificado antes/después (`docs/audit/v1_2/_moves_log.json`); PDF originales movidos a `docs/source_material/` con integridad confirmada contra baseline.
- Creados `.gitignore` (secretos, bibliografía no redistribuible, datos, outputs, entornos, respaldos) y `.gitattributes` (LF, binarios).
- Escaneo de secretos: 0 hallazgos; sin `.env`, credenciales ni endpoints live; único `.py` activo: el validador.
- Política de redistribución bibliográfica (`bibliografia/REDISTRIBUTION_POLICY.md`): los 25 PDF descargados permanecen locales; manifests/notas/documentación se versionan. Bandeja `bibliografia/user_provided/inbox/` con README (flujo de auditoría para libros aportados; nunca se publican).

### Investigación (fuentes oficiales, consulta 2026-07-12)

- **Contratos** (`docs/research/CRYPTO_FUTURES_DUE_DILIGENCE.md` §1): perpetuos vs dated, lineales vs inversos (convexidad con ejemplo oficial de Deribit), funding (fórmula Binance/OKX), mark/index/last, liquidación por tiers con mark price, ADL, insurance fund, modos de margen; matriz de complejidad de simulación (19 URLs oficiales).
- **Exchanges** (§2): Binance, Bybit, OKX, Kraken Futures, Bitget, Coinbase, Deribit evaluados para residente en México (elegibilidad con documento oficial o `NO VERIFICADO`, testnet, APIs, datos masivos, fees). Propuesta: Binance principal (pendiente confirmación formal MX por el usuario), OKX alterno (verificado directo), Bybit+Deribit auditoría cruzada, Coinbase descartado por ahora.
- **Datos** (§3): matriz de 8 proveedores; MVP viable a $0 (Binance Data Vision + Bybit/OKX, con funding y OI); hueco universal: liquidaciones históricas (solo Tardis ~$700/mes, fuera de presupuesto) → propuesta de recolector propio read-only desde G3; muestras gratuitas de Tardis (día 1 de mes) como verificación independiente.
- **Frecuencias y estrategias** (`docs/research/MVP_STRATEGY_AND_FREQUENCY.md`): comparación daily/4h/1h/15m/5m/scalping por datos-costos-operación; propuesta 4h primaria + daily secundaria; **scalping no recomendable para MVP** (solo condicionado a v2 con datos L2 propios); familias comparadas (momentum, breakout, reversión, carry/funding, transversal, estacionalidad, market making, order-flow, liquidaciones); propuesta de MVP: momentum L/S/F en perpetuo BTC a 4h con funding como costo de primer orden + 3 baselines + ablaciones registradas; alternativas de función objetivo para O-11 (win rate ≠ esperanza).
- **Arquitectura y riesgo:** `SYSTEM_BLUEPRINT.md` (21 componentes con invariantes/pruebas), `COST_MODEL_SPEC.md` (16 costos × granularidad de datos; por qué el scalping no se evalúa con velas), `LEVERAGE_AND_RISK_POLICY.md` (leverage como salida restringida del risk engine; comparación de 5 esquemas; sin ningún multiplicador numérico).
- **Roadmap** (`docs/roadmaps/ROADMAP.md`): G0–G10 con entregables/criterios/horas a 40 h/sem; planes acelerado/recomendado/conservador; producción (G9/G10) fuera de esta fase con mandato nuevo.

### Bibliografía

- +23 referencias de derivados cripto verificadas (Crossref/arXiv/SSRN/BIS/FSB/IOSCO): BibTeX 29 → 52; todas anotadas en `03_BIBLIOGRAPHY.md` §H con prioridad y cautelas (estacionalidad inestable, preprints ≠ versión editorial).
- +7 descargas legales (manifest 18 → 25): He et al. (arXiv), Angeris et al. (arXiv), Qin et al. (arXiv), Crypto Carry (BIS WP 1087), Scaillet et al. (arXiv, tras fallo TLS de la página del autor), BIS othp72, FSB P161025-1.
- Pendientes de descarga manual (gratuitas, bloqueadas a clientes automatizados): 10 preprints SSRN/ACM/IOSCO, listados en `ACQUISITION_REQUESTS.md`; restringidas: Alexander et al. 2020 (JFM), Gkillas–Katsiampa 2018, Katsiampa 2017.

### Validación

- Validador extendido a v1.2 (raíz limpia, 19 ADR, 20 filas de decisión con ≥6 resueltas, estructura docs/, .gitignore/.gitattributes, sin .git, sin .py extra, patrones de secretos, PDFs originales en su nueva ruta). Resultado: **PASS** técnico; veredicto documentado **PASS WITH WARNINGS** (advertencias en `docs/audit/v1_2/VALIDATION_REPORT_RESEARCH_V1_2.md`).

### Fuera de alcance (confirmado)

- Sin bot, backtester, adapters, órdenes, WebSocket de trading, credenciales, testnet conectado, modelos entrenados ni optimización de parámetros. Sin `git init`, sin commit, sin repositorio remoto.
