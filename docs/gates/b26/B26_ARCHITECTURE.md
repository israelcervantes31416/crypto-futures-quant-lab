# B26 — arquitectura implementada

**Estado:** ACTIVE_CANONICAL
**Canónico para:** arquitectura real de datos ortogonales, régimen y mixture of
experts B26
**Autoridad:** implementación B26, protocolo de Confirmación 1
`8052b262…b82bdc2` y mandato USER B26 RECOVERY
**Última revisión:** 2026-07-28
**Sustituye:** arquitectura candidata B25, preservando su núcleo económico
**No contiene:** resultado económico válido ni autorización de promoción sin
gate

```mermaid
flowchart TD
  A["Panel B24 causal (40 símbolos, WARMUP+TRAIN)"] --> C["69 features registradas"]
  B["Métricas futures + BVOL oficiales y causales"] --> C
  C --> R["Posterior de 8 regímenes, mismo horizonte"]
  C --> E["8 expertos con predicción OOF propia"]
  R --> M["Router OOF régimen×horizonte"]
  E --> M
  M --> D["Distribución conjunta 4/8/12/23 h"]
  D --> S["Hazards competitivos y valor HOLD/EXIT"]
  S --> P["Replay B25: FLAT/OPEN/HOLD/EXIT + costos"]
  P --> G["TRAIN gate fail-closed"]
  M --> T["Máscaras ejecutables 4/8/12/23 h"]
  T --> D
  P --> Q["Persistencia durable STAGE 0–8"]
  Q --> G
```

## Implementación observable

- **Régimen:** ocho estados no degenerados. Sobre el universo activo se
  observaron `TREND_UP` 115 974, `TREND_DOWN` 78 917, `RANGE` 1 855 877,
  `BREAKOUT` 360 460, `VOLATILITY_EXPANSION` 84 079, `STRESS` 651 622,
  `TRANSITION` 31 648 y `UNKNOWN` 2 891. Error máximo de suma de probabilidad
  `4.44e-16`; share operable `0.7924`.
- **Features:** 69 arrays causales con fórmula/unidad/horizonte/disponibilidad/
  mecanismo/grupo de redundancia. SHA-256 del registro
  `c480f0f61450026ea7ced649be455485fbb060aa7368f9eb0986a970e470d4d0`.
- **Expertos:** state-space, trend/breakout, reversion, derivados, order-flow
  agregado, nonlinear tabular, factor cross-asset y BVOL. Deep sequential,
  neural graph y libro/cola no se promovieron por ausencia de evidencia o
  cobertura suficiente.
- **Router:** pesos inner-validation OOF, compatibilidad estructural, temperatura
  1.5, shrinkage 0.20 y cero para `TRANSITION`/`UNKNOWN`. El dry-run anterior
  al freeze confirmó 51 441 residuos de calibración en fold 0 y error de suma
  de pesos multihorizonte `3.33e-16`.
- **Distribución:** media ridge, `se_mu` sandwich por semanas, escala HAR y ley
  empírica por fold. No hay elección de un único horizonte.
- **Survival:** hazards monotónicos de stop, decaimiento de edge, cambio de
  régimen, ruptura de liquidez y tiempo; la supervivencia modula la media.
- **Cartera:** enumeración mean-CVaR exacta implementada y probada, pero no
  promovida al replay por falta de victoria económica inner-OOF.
- **Ejecución:** taker conservador promocional; híbrido sólo stress. No hay
  método de órdenes, proveedor de credenciales ni endpoint autenticado B26.

## Frontera de fallo y recuperación

La reclamación exact-once ajustó expertos/routers y completó los dos replays de
los cinco comparadores registrados. Al iniciar calibración, la última decisión
del fold final produjo `rows + 1 == panel.bars`; el acceso lanzó `IndexError`.
El defecto está en `b26engine/evaluation.py:135` del código congelado.

**HECHO:** ninguna cifra económica sobrevivió en un artefacto durable.
**CLASIFICACIÓN SUPERSEDENTE:**
`B26_CONFIRMATION_1_TECHNICAL_ABORT`, no `NO_PASS` económico.

El mandato USER de recuperación separa una Confirmación 2. `terminal.py`
impide índices fuera de panel y formaliza las cuatro máscaras. El replay
clasifica señales e intents terminales y conserva forced-flat, fees, funding y
ledger causal. `durable.py` publica artefactos mediante temp+flush+fsync+rename,
encadena etapas y sólo permite resume con hashes idénticos. Ninguno de estos
cambios altera features, expertos, router, parámetros, costos, riesgo, stress o
criterios de PASS. VALIDATION/TEST siguen sellados hasta un PASS completo.
