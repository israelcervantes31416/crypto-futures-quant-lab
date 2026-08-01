---
title: "B33 — FUTURES FLOW, POSITIONING & MICROSTRUCTURE ALPHA"
status: AUTHORIZED
project: crypto-futures-quant-lab
date: 2026-07-30
execution_mode: autonomous_end_to_end
---

# B33 — FUTURES FLOW, POSITIONING & MICROSTRUCTURE ALPHA

## 1. Mandato

Encontrar, construir y evaluar de extremo a extremo un único candidato cuantitativo de **futuros cripto** cuya ventaja provenga de información materialmente nueva frente a B1–B32:

- flujo de órdenes;
- liquidez y microestructura;
- interés abierto y posicionamiento;
- liquidaciones y flujo forzado;
- funding, premium y basis entre instrumentos de futuros;
- desalineaciones causales entre mercados de futuros.

El sistema final debe poder operar 24/7 y decidir causalmente:

- cuándo permanecer `FLAT`;
- cuándo abrir `LONG` o `SHORT`;
- qué contrato operar;
- cuánto riesgo asumir;
- si ejecutar maker o taker;
- cuándo mantener, reducir, cerrar o revertir;
- cuánto tiempo conservar una posición sin imponer un horizonte fijo.

Esta misión no busca otra combinación de OHLCV, medias, indicadores, stops o ventanas. Debe probar si existe alpha adicional y monetizable en **flujo, posicionamiento y estructura de derivados**.

La misión es económica. Debe terminar con un candidato confirmado y shadow, o con un NO_PASS honesto. No puede detenerse en una opinión, un inventario de datos, una revisión bibliográfica, un framework, un dashboard o un plan.

## 2. Objetivo económico y comercial

Encontrar un único motor de alpha de futuros que, antes de apalancamiento comercial, demuestre:

1. PnL neto positivo bajo costos adversos;
2. expectativa neta positiva;
3. profit factor defendible;
4. estabilidad cronológica y por régimen;
5. drawdown, Expected Shortfall y riesgo de ruina compatibles con supervivencia;
6. ausencia de dependencia material del mejor trade, evento, día, semana, mes, trimestre o símbolo;
7. fills causales y ejecutables;
8. capacidad de operar 24/7 sin intervención manual ordinaria;
9. posibilidad posterior de distribuirse como bot, señal, copy trading o licencia;
10. compatibilidad posterior con perfiles máximos de 2x, 3x, 5x y 10x sin modificar el alpha.

El objetivo no es producir una curva atractiva. El objetivo es encontrar una transferencia de PnL económicamente explicable y repetible.

## 3. Cambio obligatorio respecto de B32

B32 terminó en:

`B32_ECONOMIC_NO_PASS_AFTER_HORIZON_AGNOSTIC_SEARCH`

Hechos heredados:

- 1,600 trials en DEVELOPMENT;
- 636 supervivientes;
- 10 finalistas;
- cero elegibles en SELECTION;
- CONFIRMATION no se abrió;
- trend, cross-sectional y relative value basados principalmente en precios no produjeron estabilidad comercial;
- algunos candidatos tuvieron PnL adverso positivo, pero con concentración, drawdowns de 53–108% del capital, ES diario de 6–9%, solo 3–4 de 8 trimestres positivos y/o riesgo de ruina.

B33 no puede rescatar B32 mediante:

- otra ventana;
- más parámetros;
- otro stop;
- menor notional;
- leverage;
- más indicadores;
- selección retrospectiva;
- otro modelo sobre las mismas variables sin información nueva.

La hipótesis de B33 debe depender de mecanismos ausentes o insuficientemente representados en B32.

## 4. Restricciones no negociables

- Ejecución exclusivamente en futuros cripto.
- No posiciones spot.
- No pata spot.
- No estrategia cash-and-carry que requiera comprar o vender spot.
- LONG, SHORT y FLAT permitidos.
- Overnight permitido.
- Sin cierre diario obligatorio.
- Sin duración fija obligatoria.
- No mainnet ni capital real.
- Demo requiere autorización humana explícita.
- No leverage para rescatar alpha negativo.
- No llenar órdenes al precio de la misma observación que generó la decisión.
- No reconstruir libro, cola, liquidaciones, open interest o fills con supuestos optimistas cuando los datos no lo permiten.
- No imputar eventos faltantes como si fueran ausencia real de eventos.
- No promover al mejor candidato de una familia perdedora.
- No abrir CONFIRMATION si ningún candidato supera íntegramente la selection floor.
- No reabrir CONFIRMATION.
- No retuning silencioso del champion.
- No ocultar trials ni campañas fallidas.
- No convertir la misión en un model zoo, una campaña documental o una adquisición infinita de datos.

## 5. Inicio operativo y aislamiento

1. Leer, en orden:
   - `AGENTS.md`
   - `docs/START_HERE.md`
   - `docs/NEXT_MISSION.md`
   - esta misión completa
   - `01_KNOWLEDGE/INDEX.md`
2. Verificar en modo lectura:
   - estado observable de B27.2R;
   - `origin/main`;
   - integridad del checkout principal;
   - evidencia final de B31 y B32.
3. No hacer `git pull`, cambio de rama, commit ni modificación en el checkout principal mientras permanezca protegido.
4. Crear un worktree aislado:
   - rama: `b33/futures-flow-positioning-alpha`
   - ruta: `~\OneDrive\Escritorio\archived-worktree-B33`
5. Copiar esta misión al mismo path dentro del worktree y versionarla allí.
6. Trabajar exclusivamente en `archived-worktree-B33`.
7. Completar commit, push, PR, merge y limpieza dentro de la misma misión.

## 6. Opinión independiente primero; ejecución inmediata después

Antes de implementar, formar una opinión científica y económica breve, independiente y falsificable sobre:

- qué actor o restricción del mercado podría transferir PnL al bot;
- qué variable nueva contiene información no absorbida por OHLCV;
- qué horizonte natural tiene el mecanismo;
- qué costos y riesgos probablemente lo destruyen;
- qué datos son indispensables para probarlo honestamente;
- qué resultado falsaría la hipótesis.

Después ejecutar inmediatamente esa recomendación. No pedir autorización intermedia y no detenerse en el plan.

## 7. Gate de datos verificables

No iniciar una campaña económica seria hasta completar un gate de datos. El gate debe responder qué información existe realmente, con qué cobertura y qué se puede reconstruir causalmente.

### 7.1 Datos prioritarios de futuros

Investigar, reutilizar o adquirir únicamente fuentes públicas, autorizadas y reproducibles para categorías como:

- trades o aggregate trades con lado agresor cuando sea observable;
- best bid/ask, spread y top-of-book;
- snapshots y/o deltas de profundidad L2 cuando exista secuencia verificable;
- volumen por lado o proxies causales de order-flow imbalance;
- open interest y cambios de open interest;
- funding histórico exacto;
- premium index, mark price e index price;
- basis entre perpetual y futuros fechados;
- liquidaciones o forced orders cuando exista historial verificable;
- volumen y posición entre contratos de futuros;
- datos equivalentes de otros mercados de futuros solo si tienen timestamps y metodología reproducibles.

No asumir que una categoría existe históricamente. Verificar disponibilidad oficial o primaria antes de diseñar la estrategia alrededor de ella.

### 7.2 Cobertura mínima

Para una familia basada en trades, posicionamiento o funding:

- preferencia: al menos 365 días consecutivos;
- mínimo defendible: 180 días consecutivos;
- BTC y ETH obligatorios cuando la fuente lo permita;
- ampliar a contratos líquidos solo cuando la cobertura e integridad sean comparables.

Para una familia que dependa de libro de órdenes o cola:

- preferencia: al menos 180 días consecutivos;
- mínimo excepcional: 90 días consecutivos;
- cobertura intradía suficientemente densa;
- secuencia, snapshots y deltas reconciliables;
- huecos y reinicios explícitos;
- ninguna inferencia de queue position sin evidencia suficiente.

Una muestra menor solo puede usarse como DEVELOPMENT exploratorio; no puede sostener CONFIRMATION comercial.

### 7.3 Manifiesto obligatorio

Toda fuente nueva debe registrar:

- proveedor y endpoint o archivo;
- términos de uso aplicables;
- símbolos y contratos;
- fecha inicial/final;
- timezone;
- resolución;
- timestamps de evento y disponibilidad;
- hashes o checksums;
- tamaño;
- gaps;
- duplicados;
- orden y secuencia;
- cobertura;
- reglas de alineación;
- transformaciones;
- limitaciones conocidas.

### 7.4 Estado de bloqueo legítimo

Si los datos necesarios no existen, no son accesibles, no tienen cobertura suficiente o no permiten fills causales, terminar en el estado de bloqueo autorizado. No fabricar microestructura con velas ni convertir ausencia de datos en resultado económico.

## 8. División cronológica y autoridad de evidencia

Antes de explorar resultados finales, declarar y congelar:

- `DEVELOPMENT`
- `SELECTION`
- `CONFIRMATION`

Reglas:

- frecuencia natural y días consecutivos;
- no seleccionar eventos porque fueron espectaculares;
- no usar CONFIRMATION para diseñar features, thresholds o familias;
- hashes de datos, código, configuración y criterios;
- CONFIRMATION de una sola apertura;
- autoridad: artefactos reproducibles y ledgers > resúmenes narrativos.

Si una fuente tiene distinta cobertura por variable, usar el intervalo común causal o declarar explícitamente familias con datasets separados. No mezclar silenciosamente muestras incompatibles.

## 9. Familias económicas autorizadas

Explorar como máximo tres familias principales. Elegirlas después del gate de datos y justificar por qué la información es nueva.

### Familia A — Order flow, liquidez, absorción y resiliencia

Hipótesis posibles:

- desequilibrio persistente entre compras y ventas agresoras;
- absorción de flujo sin desplazamiento proporcional de precio;
- agotamiento después de impacto transitorio;
- replenishment o retirada asimétrica de liquidez;
- expansión de spread y recuperación;
- impacto por unidad de volumen;
- cambio de régimen de liquidez;
- interacción entre order flow, volatilidad y profundidad.

Debe distinguir causalmente entre:

- continuación posterior al flujo;
- reversión por agotamiento;
- adverse selection;
- simple correlación contemporánea sin valor ejecutable.

### Familia B — Posicionamiento, open interest y flujo forzado

Construir estados económicos combinando, cuando sea verificable:

- precio;
- cambio de open interest;
- volumen;
- funding;
- premium;
- liquidaciones;
- volatilidad;
- dirección y magnitud del movimiento.

Investigar mecanismos como:

- acumulación de nuevas posiciones;
- short covering;
- long liquidation;
- crowded longs/shorts;
- cascadas;
- continuación inmediatamente posterior;
- reversión después de agotamiento;
- persistencia o ruptura del estado.

No tratar las etiquetas económicas como verdad observada si los datos solo permiten proxies. Medir incertidumbre de clasificación.

### Familia C — Funding, premium, basis y dislocaciones entre futuros

Sin usar spot como pata operativa, investigar:

- extremos persistentes de funding;
- cambios y aceleración del funding;
- premium/discount del perpetual;
- basis entre perpetual y contratos fechados;
- desalineaciones entre contratos o exchanges de futuros;
- crowding y posterior unwind;
- dispersión cross-sectional de funding y posicionamiento;
- oportunidades direccionales o relativas ejecutadas únicamente con futuros.

No revivir carry o basis que ya falló sin un mecanismo nuevo, datos nuevos y tratamiento explícito del riesgo de cola.

## 10. Estudios de mecanismo antes de modelos complejos

Para cada familia seleccionada:

1. construir eventos causales;
2. medir frecuencia natural;
3. estudiar la distribución futura de paths;
4. separar gross edge y costos;
5. medir monotonicidad, estabilidad y concentración;
6. comparar contra eventos placebo y periodos normales;
7. declarar qué actor o restricción podría sostener la transferencia de PnL;
8. matar rápidamente la familia si el mecanismo no supera baselines.

No entrenar un modelo complejo para rescatar un estudio de eventos sin gross edge o sin mecanismo estable.

## 11. Targets y decisión sin horizonte fijo

El sistema no debe limitarse a UP/DOWN ni a un hold predefinido.

Cuando sea útil, estimar por símbolo, dirección y horizonte:

- retorno neto esperado;
- cuantiles de retorno;
- probabilidad de cubrir costos;
- MFE y MAE;
- tiempo hasta movimiento favorable o adverso;
- probabilidad de TP antes de SL;
- duración esperada del estado de flujo o posicionamiento;
- probabilidad de continuación, agotamiento o reversal;
- costo esperado maker/taker;
- probabilidad y fracción de fill;
- funding esperado;
- riesgo de liquidación;
- Expected Shortfall;
- incertidumbre aleatoria, epistemológica y estructural.

Horizontes candidatos pueden abarcar desde minutos hasta varios días. La operación dura mientras el edge neto y el riesgo lo justifiquen.

## 12. Modelado permitido

Usar complejidad de forma incremental:

1. reglas y baselines transparentes;
2. modelos lineales o monotónicos;
3. árboles/boosting y modelos de cuantiles;
4. survival o duración cuando el target lo requiera;
5. estados latentes o change-point cuando demuestren valor;
6. ensembles solo cuando mejoren economía neta fuera de muestra.

Secuencias profundas, redes neuronales o arquitecturas costosas solo se permiten si:

- el volumen de datos lo justifica;
- superan baselines simples;
- no sustituyen causalidad con complejidad;
- caben en el cómputo disponible;
- su contribución económica puede aislarse.

No usar reinforcement learning en B33. Un simulador todavía imperfecto permitiría reward hacking y no constituye nueva evidencia de alpha.

## 13. Política 24/7

El motor debe reevaluar acciones como:

- `OPEN_LONG`
- `OPEN_SHORT`
- `HOLD`
- `ADD`
- `REDUCE`
- `CLOSE`
- `REVERSE`
- `FLAT`

Toda entrada requiere:

1. mecanismo activo;
2. edge bruto suficiente;
3. neto esperado positivo bajo costos adversos;
4. incertidumbre tolerable;
5. riesgo de cola aceptable;
6. ejecución causal viable;
7. exposición agregada dentro de límites;
8. superioridad frente a permanecer FLAT.

La salida puede ocurrir por:

- agotamiento del flujo;
- normalización de liquidez;
- cambio de open interest o funding;
- fin de cascada;
- invalidación del estado;
- cambio estructural;
- costo creciente;
- riesgo o correlación agregada;
- stop protector;
- kill switch;
- aparición de una acción superior.

Debe existir un stop catastrófico independiente del modelo.

## 14. Ejecución y costos

Evaluar por separado:

- taker entry/exit;
- maker cuando los datos permiten estimar fill y adverse selection;
- mixed maker/taker;
- fees por notional;
- spread sin doble conteo;
- slippage dependiente de volatilidad y liquidez;
- latencia;
- partial fills;
- cancel/replace;
- resize;
- funding por timestamp, signo y dirección;
- margen y liquidación;
- costo de oportunidad de no-fill;
- impacto estimado y capacidad.

Escenarios obligatorios:

- `BASE_COST`
- `ADVERSE_COST`
- `SEVERE_COST`

### 14.1 Regla maker

No considerar maker como gratis ni garantizado.

Una orden maker solo puede contarse como fill cuando el dataset y el modelo permiten justificar:

- precio visible después de la decisión;
- latencia;
- profundidad disponible;
- volumen ejecutado contra el nivel;
- posición o prioridad aproximada en cola, o una cota conservadora;
- partial fill;
- cancelación;
- adverse selection después del fill.

Si no puede justificarse, usar taker o marcar la familia como no evaluable.

## 15. Experimentación masiva con límites

Los históricos deben utilizarse agresivamente, pero sin convertir la búsqueda en p-hacking.

Límites orientativos:

- hasta 5,000 configuraciones en screening barato de DEVELOPMENT;
- replay exacto para los mejores candidatos económicos, no solo estadísticos;
- máximo 50 candidatos en replay exacto de DEVELOPMENT;
- máximo 12 finalistas en SELECTION;
- un único candidato congelado para CONFIRMATION.

Mantener un `trial_registry` completo con:

- familia y mecanismo;
- dataset y hashes;
- features;
- parámetros;
- modelos;
- seeds;
- costos;
- resultados brutos y netos;
- concentración;
- riesgo;
- motivo de descarte;
- número efectivo de pruebas.

No cambiar límites ni criterios después de observar SELECTION.

## 16. Controles nulos y falsificación

Incluir, según proceda:

- timestamps desplazados;
- signos de order flow aleatorios;
- eventos permutados dentro de bloques temporales;
- labels permutadas;
- misma frecuencia y risk manager con entradas aleatorias;
- flujo futuro usado solo como prueba de fuga, nunca como feature;
- señales invertidas;
- eventos falsos con igual distribución horaria;
- controles sin open interest/funding/liquidaciones;
- ablation de cada fuente nueva.

Aplicar cuando sea interpretable:

- Deflated Sharpe Ratio;
- PBO;
- White Reality Check o SPA;
- block bootstrap;
- corrección por múltiples comparaciones;
- leave-best-period-out;
- perturbaciones de costo, latencia y missingness.

La nueva fuente de datos debe demostrar valor incremental; no basta con que el modelo completo sea positivo.

## 17. Baselines obligatorios

Comparar contra:

- `FLAT`;
- random entry con igual frecuencia, dirección y riesgo;
- política basada solo en OHLCV equivalente;
- regla simple del mismo mecanismo;
- fixed hold;
- salida simple con stop catastrófico;
- taker-only;
- maker-only solo si es evaluable;
- política sin capas avanzadas;
- política sin cada fuente nueva.

B33 solo justifica continuidad si flujo, posicionamiento o microestructura aportan valor económico incremental frente a la versión OHLCV.

## 18. Selection floor obligatoria e inmutable

Codificar la floor antes de ejecutar SELECTION. Ningún waiver posterior.

Un candidato solo puede abrir CONFIRMATION si cumple todos los criterios aplicables:

- `adverse_cost_net_pnl > 0`;
- `adverse_profit_factor >= 1.15`;
- `adverse_net_expectancy > 0`;
- muestra suficiente: preferencia `>=100` campañas cerradas; mínimo excepcional `>=60` con justificación y bootstrap;
- positivo en ambas mitades cronológicas de SELECTION;
- positivo en al menos 6 de 8 trimestres cuando la cobertura lo permita, o regla proporcional predeclarada;
- max drawdown base <= 20% del capital de referencia a exposición base;
- Expected Shortfall diario 97.5% <= 2.5% del capital de referencia;
- riesgo de ruina anual bootstrap < 1%;
- leave-best-trade/day/week/month no vuelve negativo el resultado adverso;
- ningún mes explica más de 35% del PnL neto total;
- sin dependencia oculta de un solo símbolo, salvo especialización declarada antes de SELECTION;
- causalidad e integridad PASS;
- superioridad ajustada por múltiples pruebas frente a controles nulos;
- gross edge claramente superior al error razonable del modelo de ejecución.

`SEVERE_COST` puede ser diagnóstico, pero una estrategia que colapsa ante una perturbación pequeña y plausible debe rechazarse.

Si ningún candidato cumple todo, terminar NO_PASS sin abrir CONFIRMATION.

## 19. CONFIRMATION de una sola apertura

Antes de abrir CONFIRMATION:

- congelar código;
- congelar datos;
- congelar parámetros;
- congelar features;
- congelar universo;
- congelar política de ejecución;
- congelar costos;
- congelar risk manager;
- congelar selection/confirmation criteria;
- registrar hashes.

Abrir CONFIRMATION una sola vez.

Después:

- no retuning;
- no cambio de universo;
- no cambio de thresholds;
- no selección de subperiodos;
- no sustitución de modelo;
- no reapertura;
- no redefinición de éxito.

Preservar artefactos, métricas y trade ledger antes del análisis causal.

La confirmación solo pasa si mantiene, como mínimo:

- neto adverso positivo;
- profit factor superior a 1;
- expectativa neta positiva;
- riesgo y drawdown dentro de límites congelados;
- ausencia de una violación de integridad;
- comportamiento compatible con el mecanismo económico declarado.

## 20. Apalancamiento y perfiles comerciales

No evaluar leverage comercial antes de confirmar el alpha a exposición base.

Solo después de CONFIRMATION PASS:

1. derivar envolturas `MAX_LEVERAGE_2X`, `3X`, `5X` y `10X`;
2. mantener idénticas señales y política de alpha;
3. recalcular fees, funding, margen, liquidación, stops, drawdown, ES y riesgo de ruina;
4. permitir leverage dinámico inferior al máximo;
5. rechazar perfiles inseguros.

No es obligatorio autorizar 5x o 10x. Deben quedar como `NOT_ELIGIBLE` cuando no preserven supervivencia. El atractivo comercial no prevalece sobre el riesgo de ruina.

## 21. Shadow, Demo y runtime

Si CONFIRMATION pasa:

- integrar el candidato con el runtime existente;
- iniciar shadow 24/7 cuando sea seguro;
- registrar eventos, features, estado, decisiones, abstenciones, órdenes simuladas, fills, no-fills, partials, funding, stops, PnL y salud;
- mantener champion congelado;
- mantener challengers separados;
- recuperar estado tras reinicio;
- reconciliar posición y órdenes;
- impedir mainnet.

Demo solo puede quedar elegible y esperando autorización explícita. No activarla por cuenta propia.

## 22. Monitor de salud del edge

Estados mínimos:

- `HEALTHY`
- `WATCH`
- `DEGRADING`
- `STRUCTURAL_BREAK_SUSPECTED`
- `DISABLED`

El monitor puede reducir riesgo, bloquear nuevas entradas, cerrar de forma segura o dejar el sistema FLAT.

No puede:

- retunear el champion;
- aumentar leverage para recuperar pérdidas;
- autoeditar la estrategia;
- reactivar automáticamente tras ruptura estructural;
- pasar a Demo o mainnet.

## 23. Métricas económicas y atribuibilidad

Reportar como mínimo:

- gross PnL;
- net PnL BASE/ADVERSE/SEVERE;
- profit factor;
- expectancy;
- Sharpe, Deflated Sharpe y Sortino cuando sean interpretables;
- max drawdown;
- Calmar;
- Expected Shortfall;
- riesgo de ruina;
- peor día, semana, mes y trimestre;
- tiempo de recuperación;
- operaciones y eventos por mes;
- holding-time distribution;
- turnover;
- fees, spread, slippage, funding y no-fill por separado;
- maker/taker mix;
- fill ratio y partial-fill ratio;
- PnL por familia, símbolo, dirección, régimen, evento y horizonte realizado;
- leave-best-trade/event/day/week/month/quarter/symbol-out;
- contribución incremental de cada fuente nueva;
- PnL evitado y sacrificado por abstenciones;
- capacidad estimada;
- capital mínimo operativo;
- compatibilidad de perfiles 2x/3x/5x/10x.

No anualizar de forma engañosa una muestra corta.

## 24. Entregables mínimos

Crear únicamente artefactos útiles y atribuibles:

- implementación del motor B33;
- manifiesto y loaders de datos nuevos;
- gate de datos;
- estudios de mecanismo;
- trial registry;
- ejecución y costos;
- DEVELOPMENT/SELECTION/CONFIRMATION;
- resultados reproducibles;
- trade/event ledger;
- pruebas focales;
- `docs/missions/B33_RESULT.md`;
- `docs/evidence/B33_FINAL_RESULT.json`;
- `docs/evidence/B33_ARTIFACT_MANIFEST.json`;
- actualización mínima del conocimiento acumulado;
- actualización de `docs/NEXT_MISSION.md`;
- integración shadow si pasa;
- ficha comercial preliminar si pasa.

No duplicar el canon ni producir documentación ornamental.

## 25. Pruebas mínimas

Incluir pruebas para demostrar:

- no look-ahead;
- timestamps de evento, disponibilidad, decisión y fill correctos;
- fill posterior a la decisión;
- secuencia de libro reconciliada cuando aplique;
- no-fill y partial fill correctos;
- fees sobre notional;
- spread no duplicado;
- funding correcto;
- open interest y liquidaciones alineados causalmente;
- gaps no tratados como cero eventos;
- LONG/SHORT/FLAT;
- add/reduce/close/reverse seguros;
- stop catastrófico;
- veto de riesgo;
- selection floor;
- confirmación single-use;
- champion congelado;
- leverage wrappers sin cambiar alpha;
- no mainnet;
- restart/reconciliation compatible con runtime.

## 26. Criterio de parada

B33 es una campaña de información nueva, no el inicio de otra secuencia infinita.

Si B33 termina NO_PASS:

- no crear automáticamente B34 para retocar las mismas familias;
- no repetir con más parámetros o leverage;
- no reabrir SELECTION o CONFIRMATION;
- registrar si el fracaso fue falta de datos, falta de gross edge, costos, inestabilidad o riesgo;
- `docs/NEXT_MISSION.md` debe recomendar explícitamente una de tres decisiones: recolectar datos prospectivos verdaderamente faltantes, cambiar a un mecanismo/mercado materialmente distinto, o pausar el desarrollo económico del bot.

## 27. Git y cierre

Completar:

- worktree aislado;
- rama autorizada;
- commits claros;
- pruebas focales;
- validadores canónicos;
- auditoría de secretos y endpoints;
- diff controlado;
- PR;
- revisión;
- merge;
- eliminación de rama y worktree;
- checkout principal intacto mientras permanezca protegido.

No dejar cambios sin versionar ni PR abierto sin decisión.

## 28. Estados terminales autorizados

Terminar exactamente en uno:

- `B33_CONFIRMED_AND_SHADOW_RUNNING`
- `B33_CONFIRMED_SHADOW_BLOCKED`
- `B33_DEMO_ELIGIBLE_AWAITING_AUTHORIZATION`
- `B33_ECONOMIC_NO_PASS_AFTER_NEW_INFORMATION_SEARCH`
- `B33_BLOCKED_BY_REQUIRED_EVENT_DATA_OR_COMPUTE`

No inventar un estado intermedio como resultado final.

## 29. Criterio final de honestidad

La misión es exitosa si encuentra un candidato económicamente defendible o si determina con evidencia que flujo, posicionamiento y microestructura no producen alpha monetizable bajo los datos disponibles.

No fabricar éxito mediante:

- leverage;
- fills maker garantizados;
- libro sintético optimista;
- eventos seleccionados retrospectivamente;
- costos subestimados;
- omisión de no-fills;
- exclusión de peores periodos;
- cambio de objetivo;
- promoción del menos malo;
- reapertura de CONFIRMATION.

El resultado debe poder sostenerse ante un operador, una plataforma, un cliente y capital real futuro.
